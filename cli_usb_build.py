#!/usr/bin/env python3
"""
MultiMac CLI USB Builder — usa exatamente o BuildEngine oficial do MultiMac
com sudo direto no Terminal/iTerm2 (método oficial da Apple para createinstallmedia,
evitando o bloqueio de Volumes Removíveis do osascript no macOS 27).
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from engine.build_engine import BuildEngine
from engine.installer_scanner import scan_all_installers
from engine.logger import write_log

DEFAULT_ORDER = [
    "Sierra",
    "High Sierra",
    "Mojave",
    "Catalina",
    "Big Sur",
    "Monterey",
    "Ventura",
    "Sonoma",
    "Sequoia",
]


def get_mount_point(slice_dev: str) -> str:
    out = subprocess.check_output(["/usr/sbin/diskutil", "info", slice_dev], text=True)
    for line in out.splitlines():
        if "Mount Point:" in line:
            return line.split("Mount Point:", 1)[1].strip()
    return ""


def verify_external_disk(device: str) -> None:
    out = subprocess.check_output(["/usr/sbin/diskutil", "info", device], text=True)
    is_external = False
    for line in out.splitlines():
        if "Device Location:" in line and "External" in line:
            is_external = True
            break
    if not is_external:
        raise RuntimeError(f"BLOQUEADO POR SEGURANÇA: {device} NÃO é um disco externo!")


def main() -> int:
    parser = argparse.ArgumentParser(description="MultiMac CLI USB Builder")
    parser.add_argument("--device", required=True, help="Ex.: /dev/disk14")
    parser.add_argument(
        "--installers",
        nargs="+",
        default=DEFAULT_ORDER,
        help="Lista de instaladores na ordem das partições",
    )
    parser.add_argument(
        "--skip-partition",
        action="store_true",
        help="Reaproveita as partições já criadas no pendrive pelo MultiMac",
    )
    parser.add_argument("--dry-run", action="store_true", help="Apenas valida disco e instaladores")
    args = parser.parse_args()

    device = args.device if args.device.startswith("/dev/") else f"/dev/{args.device}"
    verify_external_disk(device)

    all_inst = {}
    for i in scan_all_installers():
        all_inst[i.name] = i
        short = i.name.replace("Install macOS ", "").replace("Install OS X ", "").strip()
        all_inst[short] = i
    selected = []
    for name in args.installers:
        if name not in all_inst:
            raise RuntimeError(f"Instalador '{name}' não encontrado em Instaladores/APP.")
        selected.append(all_inst[name])

    engine = BuildEngine(
        installers=selected,
        drive={"device": device},
        on_log=lambda m: print(f"[MultiMac] {m}", flush=True),
        on_progress=lambda m, p: print(f"[{p:3d}%] {m}", flush=True),
    )

    if args.dry_run:
        print(f"Disco externo validado: {device}")
        for idx, inst in enumerate(selected, start=2):
            slice_dev = f"{device}s{idx}"
            mp = get_mount_point(slice_dev) if args.skip_partition else f"/Volumes/{inst.name}"
            part_gb = engine._partition_size_for(inst)
            print(f"  {slice_dev:12s} | {inst.name:12s} | {inst.size_gb:4.1f} GiB -> part {part_gb:2d} GB | mount={mp}")
        return 0

    if os.geteuid() != 0:
        print("ERRO: execute com sudo no Terminal/iTerm2.", file=sys.stderr)
        return 1

    log_path = Path("/tmp/multimac_cli_live.log")

    def log(msg: str) -> None:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] {msg}"
        print(line, flush=True)
        write_log(msg)
        with open(log_path, "a", encoding="utf-8") as lf:
            lf.write(line + "\n")

    log_path.write_text("", encoding="utf-8")
    os.chmod(log_path, 0o644)

    log(f"=== MultiMac CLI Build iniciado em {device} ({len(selected)} instaladores) ===")
    stage_root = Path(f"/Users/Shared/MultiMac_Stage_{os.getpid()}")

    try:
        if not args.skip_partition:
            log("Formatando e particionando pendrive...")
            engine._check_disk_size()
            subprocess.run(["/usr/sbin/diskutil", "unmountDisk", "force", device], capture_output=True)
            engine._erase_disk()
            engine._create_partitions()

        for idx, inst in enumerate(selected, start=1):
            slice_dev = f"{device}s{idx + 1}"
            mp = get_mount_point(slice_dev)
            if not mp or not os.path.isdir(mp):
                subprocess.run(["/usr/sbin/diskutil", "mount", slice_dev], capture_output=True)
                time.sleep(2)
                mp = get_mount_point(slice_dev)
            if not mp or not os.path.isdir(mp):
                raise RuntimeError(f"Partição {slice_dev} ({inst.name}) não está montada.")

            log(f"--- [{idx}/{len(selected)}] Preparando staging APFS de {inst.name} ---")
            staged_app = engine._stage_installer_app(inst.path, stage_root)
            cim = os.path.join(staged_app, "Contents", "Resources", "createinstallmedia")

            is_sierra = "sierra" in inst.name.lower() and "high" not in inst.name.lower()
            if is_sierra:
                cmd = [
                    "/usr/bin/caffeinate", "-dims",
                    cim, "--volume", mp, "--applicationpath", staged_app, "--nointeraction",
                ]
            else:
                cmd = [
                    "/usr/bin/caffeinate", "-dims",
                    cim, "--volume", mp, "--nointeraction",
                ]

            log(f"[{idx}/{len(selected)}] Gravando {inst.name} em {mp} ({slice_dev})...")
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                txt = raw_line.strip()
                if txt:
                    log(f"  {txt}")
            proc.wait()

            # Clean up this installer's staging immediately after copying
            shutil.rmtree(staged_app, ignore_errors=True)

            if proc.returncode != 0:
                raise RuntimeError(f"Falha ao gravar {inst.name} (código {proc.returncode}).")

            log(f"[{idx}/{len(selected)}] CONCLUÍDO: {inst.name} gravado com sucesso!")

        log("=== TODOS OS 9 INSTALADORES GRAVADOS COM SUCESSO! ===")
        df_out = subprocess.check_output(["/bin/df", "-h"], text=True)
        for line in df_out.splitlines():
            if device.replace("/dev/", "") in line or line.startswith("Filesystem"):
                log(line)
        return 0
    finally:
        if stage_root.exists():
            shutil.rmtree(stage_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
