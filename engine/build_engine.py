import math
import os
import pwd
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional

from engine.config import (
    LOG_FILE,
    get_free_space_bytes,
    get_iso_output_dir,
    get_temp_dir,
    verify_directory_writable,
)
from engine.installer_scanner import compute_directory_size, scan_all_installers
from engine.logger import write_log as _central_write_log

LOG_PATH = str(LOG_FILE)


def write_log(message: str, level: str = "INFO"):
    return _central_write_log(message, level=level)


@dataclass
class BuildResult:
    success: bool
    error: Optional[str] = None


class BuildEngine:
    """
    MultiMac Build Engine
    ---------------------
    Runs safely as the normal logged-in user by default.
    Requests macOS Administrator elevation via native Authorization prompt
    (osascript `with administrator privileges`) ONLY when executing privileged
    disk operations (USB partitioning / createinstallmedia).
    """

    def __init__(
        self,
        installers: Optional[List] = None,
        drive: Optional[dict] = None,
        on_progress: Optional[Callable[[str, int], None]] = None,
        on_complete: Optional[Callable[[], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
        on_engine_event: Optional[Callable[[dict], None]] = None,
    ):
        self.installers = installers or []
        self.device = drive.get("device") if drive else None

        self.on_progress = on_progress or (lambda msg, pct: None)
        self.on_complete = on_complete or (lambda: None)
        self.on_error = on_error or (lambda msg: None)
        self.on_log = on_log or (lambda msg: None)
        self.on_installer_done = lambda name: None
        self.on_engine_event = on_engine_event

    def get_installers(self):
        return scan_all_installers()

    def write_log(self, msg: str, level: str = "INFO"):
        write_log(msg, level=level)

    # ---------------------------------------------------------
    # On-demand macOS privilege elevation helper (never permanent root)
    # ---------------------------------------------------------
    def _run_privileged_script(self, script_lines: List[str], prompt_title: str = "MultiMac") -> str:
        """
        Execute privileged macOS disk/installer commands using a temporary script.
        If already root (euid == 0), runs directly; otherwise invokes macOS's native
        Authorization Services prompt via osascript `with administrator privileges`
        so the user only authorizes this specific build operation.
        """
        # Use /tmp for the elevated script/log so macOS TCC never blocks root/authorizationhost
        # from reading files inside ~/Desktop/
        priv_tmp = Path("/tmp")
        script_path = priv_tmp / f"multimac_priv_{os.getpid()}_{int(time.time())}.sh"
        stream_log = priv_tmp / f"multimac_priv_{os.getpid()}_{int(time.time())}.log"

        full_script = "#!/bin/zsh\nset -e\n" + "\n".join(script_lines) + "\n"
        script_path.write_text(full_script, encoding="utf-8")
        os.chmod(script_path, 0o700)
        stream_log.write_text("", encoding="utf-8")

        try:
            if os.geteuid() == 0:
                return self._run(["/bin/zsh", str(script_path)])

            self.on_log("Solicitando autorização de administrador do macOS para a operação de disco...")
            write_log(f"[Auth] Solicitando elevação sob demanda ({prompt_title})")

            shell_cmd = f"/bin/zsh {shlex.quote(str(script_path))} >> {shlex.quote(str(stream_log))} 2>&1"
            escaped_cmd = shell_cmd.replace("\\", "\\\\").replace('"', '\\"')
            applescript = (
                f'do shell script "{escaped_cmd}" '
                f'with prompt "{prompt_title} precisa de autorização de administrador para gravar no disco/imagem." '
                f"with administrator privileges"
            )

            proc = subprocess.Popen(
                ["/usr/bin/osascript", "-e", applescript],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )

            # Stream output lines from stream_log while elevated script runs
            read_offset = 0
            collected: List[str] = []
            while proc.poll() is None:
                if stream_log.is_file():
                    with open(stream_log, "r", encoding="utf-8", errors="replace") as lf:
                        lf.seek(read_offset)
                        chunk = lf.read()
                        read_offset = lf.tell()
                    for line in chunk.splitlines():
                        s = line.strip()
                        if s:
                            collected.append(s)
                            self.on_log(s)
                            write_log(s)
                            if s.startswith("__MULTIMAC_STEP__:"):
                                parts = s.split(":", 2)
                                if len(parts) == 3 and parts[1].isdigit():
                                    self._progress(parts[2], int(parts[1]))
                            elif s.startswith("__MULTIMAC_DONE__:"):
                                done_name = s.split(":", 1)[1].strip()
                                self.on_installer_done(done_name)
                time.sleep(0.3)

            # Flush remaining log lines
            if stream_log.is_file():
                with open(stream_log, "r", encoding="utf-8", errors="replace") as lf:
                    lf.seek(read_offset)
                    for line in lf.read().splitlines():
                        s = line.strip()
                        if s:
                            collected.append(s)
                            self.on_log(s)
                            write_log(s)
                            if s.startswith("__MULTIMAC_DONE__:"):
                                done_name = s.split(":", 1)[1].strip()
                                self.on_installer_done(done_name)

            stdout_out, stderr_out = proc.communicate()
            if proc.returncode != 0:
                err_detail = (stderr_out or "").strip()
                if "User canceled" in err_detail or "-128" in err_detail:
                    raise RuntimeError("Operação cancelada pelo usuário na janela de autenticação.")
                tail = "\n".join(collected[-25:])
                combined = f"{err_detail}\n{tail}"
                if "Code=513" in combined or "Operation not permitted" in combined:
                    raise RuntimeError(
                        "O macOS bloqueou o acesso de gravação ao volume removível (TCC / Operation not permitted).\n"
                        "Para autorizar com segurança:\n"
                        "1. Abra Ajustes do Sistema → Privacidade e Segurança → Acesso Total ao Disco.\n"
                        "2. Clique em '+' e adicione /Applications/MultiMac.app (e ative a chave).\n"
                        "3. Reabra o MultiMac e clique em Iniciar novamente.\n\n"
                        f"Detalhe técnico:\n{tail}"
                    )
                raise RuntimeError(
                    f"A operação privilegiada falhou (código {proc.returncode}).\n"
                    f"Detalhe: {err_detail}\n{tail}"
                )

            return "\n".join(collected)
        finally:
            for p in (script_path, stream_log):
                try:
                    if p.exists():
                        p.unlink()
                except OSError:
                    pass

    def _stage_installer_app(self, installer_path: str, stage_root: Path) -> str:
        """
        Zero-copy APFS clone of an installer .app into /Users/Shared/ so elevated
        createinstallmedia processes never hit ~/Desktop TCC/iCloud FileProvider locks,
        and legacy 2020 frameworks (e.g. Catalina IAESD on macOS 27 Apple Silicon)
        can be prepared in-place without modifying the original official installer.
        """
        stage_root.mkdir(parents=True, exist_ok=True)
        os.chmod(stage_root, 0o755)

        src = os.path.realpath(installer_path)
        app_name = os.path.basename(src)
        dst = stage_root / app_name

        if dst.exists():
            shutil.rmtree(dst, ignore_errors=True)

        self.on_log(f"Preparando cópia APFS temporária (sem espaço extra) de {app_name}…")
        cp_res = subprocess.run(["/bin/cp", "-cR", src, str(dst)], capture_output=True, text=True)
        if cp_res.returncode != 0:
            cp_res = subprocess.run(["/bin/cp", "-R", src, str(dst)], capture_output=True, text=True)
            if cp_res.returncode != 0:
                raise RuntimeError(f"Falha ao preparar staging de {app_name}: {cp_res.stderr.strip()}")

        # Strip iCloud/Finder/quarantine extended attributes on the staged copy only
        subprocess.run(["/usr/bin/xattr", "-cr", str(dst)], capture_output=True)

        # Ensure Apple's Sierra 10.12.6 Info.plist version fix (12.6.03)
        if "sierra" in app_name.lower() and "high" not in app_name.lower():
            info_plist = dst / "Contents" / "Info.plist"
            if info_plist.is_file():
                subprocess.run(
                    [
                        "/usr/bin/plutil",
                        "-replace",
                        "CFBundleShortVersionString",
                        "-string",
                        "12.6.03",
                        str(info_plist),
                    ],
                    capture_output=True,
                )

        # Compatibility check: on newer macOS (e.g. macOS 27 Apple Silicon), Catalina's 2020
        # IAESD.framework (CodeDirectory v=20100) may fail dyld code signature validation.
        # If createinstallmedia --help fails with 'code signature invalid', ad-hoc re-sign
        # ONLY the staged Frameworks & createinstallmedia binary (original .app stays untouched).
        cim = dst / "Contents" / "Resources" / "createinstallmedia"
        probe = subprocess.run([str(cim), "--help"], capture_output=True, text=True)
        probe_out = (probe.stdout or "") + "\n" + (probe.stderr or "")
        if "code signature invalid" in probe_out.lower():
            self.on_log(
                f"Aplicando compatibilidade de assinatura macOS Apple Silicon na cópia temporária de {app_name}…"
            )
            write_log(f"[Stage] Re-signing staged frameworks for {app_name} (legacy CodeDirectory compatibility)")
            fw_dir = dst / "Contents" / "Frameworks"
            if fw_dir.is_dir():
                for root_dir, _dirs, files in os.walk(fw_dir):
                    for fname in files:
                        fpath = os.path.join(root_dir, fname)
                        if not os.path.islink(fpath) and os.access(fpath, os.X_OK):
                            subprocess.run(
                                ["/usr/bin/codesign", "--force", "--sign", "-", fpath],
                                capture_output=True,
                            )
            subprocess.run(
                ["/usr/bin/codesign", "--force", "--sign", "-", str(cim)],
                capture_output=True,
            )

        return str(dst)

    # ---------------------------------------------------------
    # Public entry point (USB multi-installer build)
    # ---------------------------------------------------------
    def run(self) -> BuildResult:
        write_log("=== MultiMac Build Started ===")
        write_log(f"Installers: {[i.name for i in self.installers]}")
        write_log(f"Target device: {self.device}")

        try:
            if not self.installers:
                raise RuntimeError("Nenhum instalador selecionado.")

            if not self.device:
                raise RuntimeError("Nenhum pendrive de destino selecionado.")

            if not self.device.startswith("/dev/"):
                self.device = f"/dev/{self.device}"

            # Validate createinstallmedia and SharedSupport payload exist for every selected installer
            for inst in self.installers:
                cim = os.path.join(inst.path, "Contents", "Resources", "createinstallmedia")
                if not os.path.isfile(cim):
                    raise RuntimeError(
                        f"O instalador '{inst.name}' em '{inst.path}' não possui "
                        f"'Contents/Resources/createinstallmedia'."
                    )
                ss_dir = os.path.join(inst.path, "Contents", "SharedSupport")
                has_payload = (
                    os.path.isfile(os.path.join(ss_dir, "SharedSupport.dmg"))
                    or os.path.isfile(os.path.join(ss_dir, "InstallESD.dmg"))
                )
                if not has_payload:
                    raise RuntimeError(
                        f"O instalador '{inst.name}' em '{inst.path}' está incompleto "
                        f"(SharedSupport.dmg / InstallESD.dmg ausente em Contents/SharedSupport)."
                    )
                # Ensure Apple's Sierra 10.12.6 Info.plist version fix (12.6.03) is applied
                if inst.name == "Sierra":
                    info_plist = os.path.join(inst.path, "Contents", "Info.plist")
                    if os.path.isfile(info_plist):
                        subprocess.run(
                            [
                                "/usr/bin/plutil",
                                "-replace",
                                "CFBundleShortVersionString",
                                "-string",
                                "12.6.03",
                                info_plist,
                            ],
                            capture_output=True,
                        )

            # Preflight: ensure disk is large enough
            self._check_disk_size()
            self._progress("Preparando disco de destino…", 2)

            stage_root = Path(f"/Users/Shared/MultiMac_Stage_{os.getpid()}")
            staged_paths = {}
            try:
                for inst in self.installers:
                    staged_paths[inst.name] = self._stage_installer_app(inst.path, stage_root)

                if os.geteuid() == 0:
                    self._progress("Apagando disco e criando tabela GPT…", 5)
                    self._erase_disk()
                    self._progress("Criando partições dos instaladores…", 15)
                    self._create_partitions()
                    total = len(self.installers)
                    for index, installer in enumerate(self.installers, start=1):
                        pct = 15 + int((index / total) * 80)
                        self._progress(f"Gravando instalador {installer.name}…", pct)
                        self._run_cim(installer, staged_app_path=staged_paths[installer.name])
                else:
                    # Single native macOS admin prompt for the entire USB build pipeline
                    lines: List[str] = [
                        'echo "__MULTIMAC_STEP__:5:Apagando disco e criando tabela GPT…"',
                        f"diskutil unmountDisk force {shlex.quote(self.device)} || true",
                        f"diskutil eraseDisk JHFS+ MultiMac GPT {shlex.quote(self.device)}",
                        'echo "__MULTIMAC_STEP__:15:Criando partições dos instaladores…"',
                        f"diskutil eraseVolume Free unused {shlex.quote(self.device + 's2')}",
                    ]
                    part_cmd = ["diskutil", "partitionDisk", self.device, "GPT"]
                    total_inst = len(self.installers)
                    for idx, installer in enumerate(self.installers):
                        size_arg = "0" if idx == total_inst - 1 else f"{self._partition_size_for(installer)}g"
                        part_cmd += ["JHFS+", installer.name, size_arg]
                    lines.append(" ".join(shlex.quote(c) for c in part_cmd))
                    lines.append("sleep 3")

                    total = len(self.installers)
                    for index, installer in enumerate(self.installers, start=1):
                        pct = 15 + int((index / total) * 80)
                        staged_app_path = staged_paths[installer.name]
                        cim_path = os.path.join(
                            staged_app_path, "Contents", "Resources", "createinstallmedia"
                        )
                        volume_path = f"/Volumes/{installer.name}"
                        lines.append(f'echo "__MULTIMAC_STEP__:{pct}:Gravando instalador {installer.name}…"')
                        if installer.name == "Sierra":
                            cim_cmd = [
                                "/usr/bin/caffeinate", "-dims",
                                cim_path,
                                "--volume", volume_path,
                                "--applicationpath", staged_app_path,
                                "--nointeraction",
                            ]
                        else:
                            cim_cmd = [
                                "/usr/bin/caffeinate", "-dims",
                                cim_path,
                                "--volume", volume_path,
                                "--nointeraction",
                            ]
                        lines.append(" ".join(shlex.quote(c) for c in cim_cmd))
                        lines.append(f'echo "__MULTIMAC_DONE__:{installer.name}"')

                    self._run_privileged_script(lines, prompt_title="MultiMac USB Builder")
            finally:
                if stage_root.exists():
                    shutil.rmtree(stage_root, ignore_errors=True)

            self._progress("Finalizando criação do pendrive…", 95)
            self._progress("Criação concluída com sucesso.", 100)
            write_log("=== MultiMac Build Complete ===")
            self.on_complete()
            return BuildResult(success=True)

        except Exception as e:
            write_log("ENGINE ERROR: " + str(e), level="ERROR")
            write_log(traceback.format_exc(), level="ERROR")
            msg = str(e)
            self.on_error(msg)
            return BuildResult(success=False, error=msg)

    # ---------------------------------------------------------
    # Preflight checks
    # ---------------------------------------------------------
    def _partition_size_for(self, installer_or_name) -> int:
        """
        Return optimal partition size in decimal GB (matching `diskutil partitionDisk` units):
        actual installer size + ~2.6 GB headroom for boot files & HFS+ journal, with safe minimums.
        """
        name = installer_or_name if isinstance(installer_or_name, str) else getattr(installer_or_name, "name", "")
        size_bytes = 0 if isinstance(installer_or_name, str) else (getattr(installer_or_name, "size_bytes", 0) or 0)

        min_table = {
            "Sierra": 8,
            "High Sierra": 8,
            "Mojave": 9,
            "Catalina": 11,
            "Big Sur": 15,
            "Monterey": 15,
            "Ventura": 15,
            "Sonoma": 16,
            "Sequoia": 18,
            "Tahoe": 21,
            "Golden Gate": 21,
        }
        min_gb = min_table.get(name, 16)
        if size_bytes > 0:
            dynamic_gb = int(math.ceil((size_bytes / 1_000_000_000) + 2.6))
            return max(min_gb, dynamic_gb)
        return min_gb

    def _check_disk_size(self):
        info = subprocess.check_output(["/usr/sbin/diskutil", "info", self.device], text=True)
        size_bytes = None

        for line in info.splitlines():
            if "Disk Size" in line and "Bytes" in line:
                part = line.split("(")[1].split(" ")[0]
                size_bytes = int(part)
                break

        if size_bytes is None:
            raise RuntimeError("Não foi possível determinar o tamanho do disco selecionado.")

        required_gb = sum(self._partition_size_for(i) for i in self.installers)
        # diskutil partitionDisk uses decimal GB (10^9) + ~300 MB for GPT/EFI partition
        required_bytes = (required_gb * 1_000_000_000) + 300_000_000

        if size_bytes < required_bytes:
            actual_gb = round(size_bytes / 1_000_000_000, 1)
            raise RuntimeError(
                f"O pendrive de destino é pequeno demais ({actual_gb} GB). "
                f"Necessário ao menos {required_gb:.0f} GB para os instaladores selecionados."
            )

    # ---------------------------------------------------------
    # Internal helpers
    # ---------------------------------------------------------
    def _progress(self, message: str, percent: int):
        try:
            if percent is None:
                return
            if not hasattr(self, "_last_percent"):
                self._last_percent = 0
            if percent < self._last_percent:
                return
            self._last_percent = percent
            self.on_progress(message, percent)
        except Exception:
            pass

    def _run(self, cmd: List[str]) -> str:
        self.on_log("[CMD] " + " ".join(cmd))
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        output_lines = []
        for line in proc.stdout:
            if line.strip():
                line_stripped = line.strip()
                output_lines.append(line_stripped)
                self.on_log(line_stripped)
                write_log(line_stripped)
        proc.wait()
        output = "\n".join(output_lines)
        if proc.returncode != 0:
            raise RuntimeError(
                f"Command failed: {' '.join(cmd)}\nExit code: {proc.returncode}\nOutput:\n{output}"
            )
        return output

    def _event(self, name: str):
        if hasattr(self, "on_engine_event") and self.on_engine_event:
            try:
                self.on_engine_event({"event": name})
            except Exception:
                pass

    # ---------------------------------------------------------
    # Step 1-3 (Direct root path when already euid == 0)
    # ---------------------------------------------------------
    def _erase_disk(self):
        out = self._run(["/usr/sbin/diskutil", "eraseDisk", "JHFS+", "MultiMac", "GPT", self.device])
        if out.strip():
            write_log(out)

    def _create_partitions(self):
        if not self.device.startswith("/dev/"):
            self.device = f"/dev/{self.device}"
        self._run(["/usr/sbin/diskutil", "eraseVolume", "Free", "unused", f"{self.device}s2"])
        args = ["/usr/sbin/diskutil", "partitionDisk", self.device, "GPT"]
        total_inst = len(self.installers)
        for idx, installer in enumerate(self.installers):
            size_arg = "0" if idx == total_inst - 1 else f"{self._partition_size_for(installer)}g"
            args += ["JHFS+", installer.name, size_arg]
        self._run(args)
        time.sleep(3)

    def _run_cim(self, installer, staged_app_path: Optional[str] = None):
        app_path = staged_app_path or installer.path
        cim_path = os.path.join(app_path, "Contents", "Resources", "createinstallmedia")
        volume_path = f"/Volumes/{installer.name}"
        self._progress(f"Preparing {installer.name} installer…", 0)
        self.on_log("Preparing createinstallmedia…")
        if installer.name == "Sierra":
            cmd = [cim_path, "--volume", volume_path, "--applicationpath", app_path, "--nointeraction"]
        else:
            cmd = [cim_path, "--volume", volume_path, "--nointeraction"]
        out = self._run(cmd)
        if out.strip():
            self.on_log(out)
        self.on_installer_done(installer.name)

    # ---------------------------------------------------------
    # ISO conversion path (saves to ~/Desktop/MultiMac/Instaladores/ISO by default)
    # ---------------------------------------------------------
    def convert_installer_to_iso(self, installer_path: str, output_dir: Optional[str] = None) -> str:
        out_path = Path(os.path.expanduser(output_dir)) if output_dir else get_iso_output_dir()
        out_path = out_path.resolve()

        # Normalize /var/root back to real user home if ever launched with sudo
        real_home = pwd.getpwuid(os.getuid()).pw_dir
        if str(out_path).startswith("/var/root"):
            out_path = Path(str(out_path).replace("/var/root", real_home, 1))

        verify_directory_writable(out_path)

        createinstallmedia = os.path.join(
            installer_path, "Contents", "Resources", "createinstallmedia"
        )
        if not os.path.isfile(createinstallmedia):
            raise RuntimeError(
                f"Este instalador não é compatível com conversão para ISO "
                f"(Contents/Resources/createinstallmedia não encontrado em '{installer_path}')."
            )

        name = os.path.basename(installer_path).replace(".app", "")
        safe = name.replace(" ", "_")
        temp_dir = get_temp_dir()
        temp_sparse = str(temp_dir / f"{safe}.sparseimage")
        iso_cdr = str(out_path / f"{safe}.iso.cdr")
        final_iso = str(out_path / f"{safe}.iso")

        # Dynamic sparseimage size: installer size + 4 GB overhead (supports Tahoe/macOS 27 > 16 GB!)
        inst_bytes = compute_directory_size(installer_path)
        sparse_gb = max(16, int(inst_bytes / (1024 ** 3)) + 4)

        # Space check (need space for sparseimage + final ISO)
        free_bytes = get_free_space_bytes(out_path)
        needed_bytes = sparse_gb * 2 * (1024 ** 3)
        if free_bytes < needed_bytes:
            raise RuntimeError(
                f"Espaço livre insuficiente para converter '{name}' para ISO.\n"
                f"Necessário aproximadamente {sparse_gb * 2} GB; disponível: "
                f"{round(free_bytes / (1024 ** 3), 1)} GB."
            )

        build_mount = "/Volumes/install_build"
        install_mount = f"/Volumes/Install {name}"
        base_mount = "/Volumes/OS X Base System"

        def detach_all():
            for mp in [install_mount, base_mount, build_mount]:
                if os.path.isdir(mp):
                    subprocess.run(["/usr/bin/hdiutil", "detach", "-force", mp], capture_output=True)

        detach_all()
        if os.path.exists(temp_sparse):
            try:
                os.remove(temp_sparse)
            except OSError:
                pass

        # Create sparseimage (does not need root)
        self._run([
            "/usr/bin/hdiutil", "create",
            "-o", temp_sparse,
            "-size", f"{sparse_gb}g",
            "-layout", "SPUD",
            "-fs", "HFS+J",
        ])
        self._event("SPARSEIMAGE_CREATED")

        stage_root = Path(f"/Users/Shared/MultiMac_ISO_Stage_{os.getpid()}")
        staged_app_path = self._stage_installer_app(installer_path, stage_root)
        staged_cim = os.path.join(staged_app_path, "Contents", "Resources", "createinstallmedia")

        try:
            # Attach sparseimage
            self._run([
                "/usr/bin/hdiutil", "attach", temp_sparse,
                "-noverify", "-nobrowse",
                "-mountpoint", build_mount,
            ])

            is_sierra = ("sierra" in name.lower() and "high" not in name.lower()) or ("10.12" in name)
            self._event("CIM_STARTED")

            if is_sierra:
                cim_cmd = [
                    "/usr/bin/caffeinate", "-dims",
                    staged_cim,
                    "--volume", build_mount,
                    "--applicationpath", staged_app_path,
                    "--nointeraction",
                ]
            else:
                cim_cmd = [
                    "/usr/bin/caffeinate", "-dims",
                    staged_cim,
                    "--volume", build_mount,
                    "--nointeraction",
                ]

            if os.geteuid() == 0:
                self._run(cim_cmd)
            else:
                self._run_privileged_script(
                    [" ".join(shlex.quote(c) for c in cim_cmd)],
                    prompt_title="MultiMac ISO Converter",
                )

            self._event("CIM_FINISHED")

            # Detach cleanly
            detach_all()
            for _ in range(2):
                info = subprocess.run(["/usr/bin/hdiutil", "info"], capture_output=True, text=True).stdout
                for line in info.splitlines():
                    if build_mount in line or name in line:
                        disk = line.split()[0]
                        if disk.startswith("/dev/disk"):
                            subprocess.run(["/usr/bin/hdiutil", "detach", "-force", disk], capture_output=True)

            # Convert to ISO (UDTO creates genuine ISO/CD master; UDZO fallback supported)
            self._event("ISO_CONVERT_STARTED")
            if os.path.exists(iso_cdr):
                os.remove(iso_cdr)
            self._run([
                "/usr/bin/hdiutil", "convert", temp_sparse,
                "-format", "UDTO",
                "-o", iso_cdr,
                "-quiet",
            ])
            self._event("ISO_CONVERT_FINISHED")

            base = iso_cdr[:-4]
            candidates = [iso_cdr, base + ".cdr", base, base + ".iso", base + ".dmg"]
            actual = next((c for c in candidates if os.path.exists(c)), None)
            if actual is None:
                raise RuntimeError("Conversão para ISO falhou: nenhum arquivo de saída foi gerado.")

            if os.path.exists(final_iso) and os.path.realpath(actual) != os.path.realpath(final_iso):
                os.remove(final_iso)
            os.replace(actual, final_iso)
            os.chmod(final_iso, 0o644)

            write_log(f"[ISO] ISO criado com sucesso: {final_iso}")
            return final_iso

        finally:
            detach_all()
            if os.path.exists(temp_sparse):
                try:
                    os.remove(temp_sparse)
                except OSError:
                    pass
            if stage_root.exists():
                shutil.rmtree(stage_root, ignore_errors=True)
