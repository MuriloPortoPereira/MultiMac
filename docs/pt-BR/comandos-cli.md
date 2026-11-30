# Comandos CLI

## Referência

```
uso: cli_usb_build.py --device /dev/diskN [opções]

opções obrigatórias:
  --device /dev/diskN      Dispositivo USB de destino

opções opcionais:
  --installers [nomes...]  Instaladores na ordem das partições
                           Padrão: Sierra High Sierra Mojave Catalina
                                   "Big Sur" Monterey Ventura Sonoma Sequoia
  --skip-partition         Reutiliza as partições existentes no pendrive
  --dry-run                Valida disco e instaladores sem gravar nada
```

## Exemplos

### Gravação completa (9 instaladores)

```bash
sudo python cli_usb_build.py --device /dev/disk14
```

### Reutilizar partições existentes

```bash
sudo python cli_usb_build.py --device /dev/disk14 --skip-partition
```

### Simulação

```bash
python cli_usb_build.py --device /dev/disk14 --dry-run
```

### Apenas sistemas legados

```bash
sudo python cli_usb_build.py --device /dev/disk5 \
  --installers Sierra "High Sierra" Mojave Catalina
```

### Monitoramento em tempo real

```bash
tail -f /tmp/multimac_cli_live.log
```

## Localização dos logs

| Log | Caminho |
|-----|---------|
| Persistente | `~/Desktop/MultiMac/Logs/multimac.log` |
| Tempo real (CLI) | `/tmp/multimac_cli_live.log` |
