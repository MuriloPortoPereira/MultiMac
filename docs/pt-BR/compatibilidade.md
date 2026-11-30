# Compatibilidade

## Versões suportadas

| macOS | Versão | Arquitetura | Tipo de Mídia |
|-------|--------|-------------|----------------|
| Sierra | 10.12.6 | Intel | InstallESD.dmg |
| High Sierra | 10.13.6 | Intel | InstallESD.dmg |
| Mojave | 10.14.6 | Intel | InstallESD.dmg |
| Catalina | 10.15.7 | Intel | InstallESD.dmg |
| Big Sur | 11.x | Universal | SharedSupport.dmg |
| Monterey | 12.x | Universal | SharedSupport.dmg |
| Ventura | 13.x | Universal | SharedSupport.dmg |
| Sonoma | 14.x | Universal | SharedSupport.dmg |
| Sequoia | 15.x | Universal | SharedSupport.dmg |

## Notas por versão

- **Sierra → Catalina**: inicializam apenas em Macs Intel. O instalador precisa estar completo no formato `.app`.
- **Big Sur → Sequoia**: inicializam em Intel e Apple Silicon. Usam o formato `SharedSupport.dmg` com verificação de chunklist.
- **Tahoe / Golden Gate**: tamanhos de partição definidos no código, mas suporte depende da Apple disponibilizar `createinstallmedia`.

## Compatibilidade do host (Mac onde o MultiMac é executado)

| Host | GUI | CLI | Notas |
|------|-----|-----|-------|
| Intel macOS 12+ | ✅ | ✅ | Sem correções especiais |
| Apple Silicon macOS 27 | ✅* | ✅ | *GUI pode mostrar Erro 251; use CLI |

## Correções aplicadas automaticamente

| Instalador | Correção |
|-----------|----------|
| Sierra | `--applicationpath` + Info.plist 12.6.03 |
| Catalina | Re-assinatura do IAESD.framework |
| Todos | `caffeinate -dims`, staging APFS |
