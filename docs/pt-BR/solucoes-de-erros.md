# Solução de Erros

## Erro 251 — The copy of the installer app failed

**Causa:** TCC do macOS 27 bloqueia processos elevados via `osascript` de escrever em `/Volumes/*`.

**Solução:**
```bash
sudo python cli_usb_build.py --device /dev/diskN --skip-partition
```

## code signature invalid (Catalina)

**Causa:** `IAESD.framework` do Catalina tem CodeDirectory v=20100, rejeitado pelo dyld no Apple Silicon macOS 27.

**Solução:** Aplicada automaticamente pelo engine. Nenhuma ação necessária.

## Sierra — An error occurred installing macOS

**Causa:** `createinstallmedia` do Sierra requer `--applicationpath` e versão exata no `Info.plist`.

**Solução:** Aplicada automaticamente. Nenhuma ação necessária.

## BLOQUEADO POR SEGURANÇA: não é disco externo

**Causa:** A CLI rejeitou o dispositivo por não ser classificado como externo.

**Solução:** Verifique o identificador correto:
```bash
diskutil list
diskutil info /dev/diskN | grep "Device Location"
```

## Partição não montada

```bash
diskutil mount /dev/diskNsX
```

## Pasta de staging deixada para trás

```bash
sudo rm -rf /Users/Shared/MultiMac_Stage_*/
```

## Espaço insuficiente no disco de destino

Verifique a capacidade real com `diskutil info /dev/diskN` e consulte a tabela de [Planejamento de Armazenamento](../README.pt-BR.md#planejamento-de-armazenamento).
