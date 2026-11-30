# Solução de Erros — Registro Real de Problemas e Soluções

Este documento registra todos os erros reais encontrados durante o desenvolvimento e uso do MultiMac no ambiente macOS 27.2 (Darwin 27.2.0) Apple Silicon, com as soluções que efetivamente funcionaram.

---

## Índice

1. [Erro 251 — TCC bloqueia escrita em volumes removíveis](#1-erro-251--tcc-bloqueia-escrita-em-volumes-removíveis)
2. [Catalina — code signature invalid no IAESD.framework](#2-catalina--code-signature-invalid-no-iaesdframework)
3. [Sierra — An error occurred installing macOS](#3-sierra--an-error-occurred-installing-macos)
4. [Processo interrompido no meio da gravação](#4-processo-interrompido-no-meio-da-gravação)
5. [Diretório de staging deixado para trás](#5-diretório-de-staging-deixado-para-trás)
6. [Desktop TCC lock — iCloud FileProvider bloqueia o instalador original](#6-desktop-tcc-lock--icloud-fileprovider-bloqueia-o-instalador-original)
7. [Atributos estendidos e quarentena (xattr)](#7-atributos-estendidos-e-quarentena-xattr)
8. [Identificador de disco muda entre sessões](#8-identificador-de-disco-muda-entre-sessões)
9. [Partição não montada após criação](#9-partição-não-montada-após-criação)
10. [Aviso fzf no terminal (cosmético)](#10-aviso-fzf-no-terminal-cosmético)

---

## 1. Erro 251 — TCC bloqueia escrita em volumes removíveis

### Sintoma
```
The copy of the installer app failed.
createinstallmedia: exit code 251
```

### Contexto
Ocorreu quando a interface gráfica do MultiMac tentou gravar o primeiro instalador (Sierra) após criar as 9 partições no pendrive. As partições foram criadas com sucesso, mas a gravação falhou imediatamente.

### Causa raiz
No macOS 27 (Apple Silicon), o `osascript with administrator privileges` usa o `security_authtrampoline` internamente. Esse mecanismo perde a permissão de escrita em `/Volumes/*` (volumes removíveis), mesmo com **Acesso Total ao Disco** ativado para o MultiMac.app nas configurações de Privacidade e Segurança.

O `createinstallmedia` tenta montar e escrever no pendrive, e o macOS rejeita a operação com código 251 porque o processo foi elevado via osascript (não via sudo nativo).

### O que não funcionou
- Adicionar MultiMac.app em Ajustes do Sistema → Privacidade e Segurança → Acesso Total ao Disco
- Reiniciar o app após conceder permissão
- Tentar novamente pela interface gráfica

### Solução que funcionou
Usar o CLI com `sudo` direto no Terminal ou iTerm2 (método oficial da Apple para `createinstallmedia`):

```bash
sudo ~/Desktop/MultiMac/Ferramentas/MultiMac-src/.venv/bin/python \
  ~/Desktop/MultiMac/Ferramentas/MultiMac-src/cli_usb_build.py \
  --device /dev/disk14 \
  --skip-partition
```

A flag `--skip-partition` reaproveita as partições já criadas pela interface gráfica, evitando reformatar o pendrive.

### Por que funciona
O `sudo` no Terminal herda permissões completas de disco, incluindo volumes removíveis. Não passa pelo `security_authtrampoline` do osascript.

---

## 2. Catalina — code signature invalid no IAESD.framework

### Sintoma
```
[MultiMac] Aplicando compatibilidade de assinatura macOS Apple Silicon na cópia temporária de Install macOS Catalina.app…
[Stage] Re-signing staged frameworks for Install macOS Catalina.app (legacy CodeDirectory compatibility)
```
Sem esse tratamento, o `createinstallmedia --help` retorna "code signature invalid" e a gravação falha antes de começar.

### Causa raiz
O Catalina (lançado em 2019) usa o `IAESD.framework` compilado com **CodeDirectory v=20100** (formato legado de 2020). No macOS 27 Apple Silicon, o dyld rejeita esse formato de assinatura ao carregar o binário.

### Solução implementada
O engine detecta automaticamente o problema executando `createinstallmedia --help` na cópia staged. Se a saída contiver "code signature invalid", re-assina todos os binários do framework com ad-hoc signing:

```bash
codesign --force --sign - <framework_binary>
codesign --force --sign - <createinstallmedia>
```

A re-assinatura acontece **apenas na cópia staged** em `/Users/Shared/`. O instalador original em `~/Desktop/MultiMac/Instaladores/APP/` nunca é modificado.

### Resultado no log real
```
[2026-11-29 17:10:03] [Stage] Re-signing staged frameworks for Install macOS Catalina.app
[2026-11-29 17:28:52] [4/9] CONCLUÍDO: Install macOS Catalina gravado com sucesso!
```

---

## 3. Sierra — An error occurred installing macOS

### Sintoma
Sem o tratamento, o `createinstallmedia` do Sierra falha silenciosamente ou retorna erro de instalação.

### Causa raiz
O `createinstallmedia` do macOS Sierra (10.12) requer dois elementos que versões mais novas não precisam:

1. **Flag `--applicationpath`**: aponta explicitamente para o `.app` do instalador
2. **Versão exata no Info.plist**: o campo `CFBundleShortVersionString` precisa ser exatamente `12.6.03`

### Solução implementada
O engine aplica automaticamente:

```bash
# Corrige a versão no Info.plist da cópia staged
plutil -replace CFBundleShortVersionString -string 12.6.03 \
  "/Users/Shared/MultiMac_Stage_<pid>/Install macOS Sierra.app/Contents/Info.plist"

# Usa a flag correta ao chamar createinstallmedia
createinstallmedia \
  --volume /Volumes/Install\ macOS\ Sierra \
  --applicationpath "/Users/Shared/MultiMac_Stage_<pid>/Install macOS Sierra.app" \
  --nointeraction
```

### Resultado no log real
```
[2026-11-29 16:42:39] [1/9] CONCLUÍDO: Install macOS Sierra gravado com sucesso!
```

---

## 4. Processo interrompido no meio da gravação

### Sintoma
O Sierra estava sendo gravado (aproximadamente 92% — 4,3 GB dos 4,7 GB) quando a aba do iTerm2 foi fechada acidentalmente. O processo `createinstallmedia` foi encerrado sem completar.

### O que ficou no disco
- As 9 partições no pendrive: **intactas** (não foram afetadas)
- `/Volumes/Install macOS Sierra`: partição apagada e parcialmente gravada (inútil, mas não corrompida)
- `/Users/Shared/MultiMac_Stage_<pid>`: diretório de staging do Sierra ainda presente

### Solução
Limpar o staging residual e reiniciar **sem reformatar o pendrive** usando `--skip-partition`:

```bash
sudo rm -rf /Users/Shared/MultiMac_Stage_* && \
sudo ~/Desktop/MultiMac/Ferramentas/MultiMac-src/.venv/bin/python \
  ~/Desktop/MultiMac/Ferramentas/MultiMac-src/cli_usb_build.py \
  --device /dev/disk14 \
  --skip-partition
```

O `createinstallmedia` apaga e recria cada partição individualmente antes de gravar — então a partição do Sierra foi limpa e regravada do zero.

### Lição aprendida
Nunca feche a aba do terminal enquanto a gravação estiver em andamento. Para proteção contra acidentes, use `nohup` ou `screen`:

```bash
# Opção com nohup (continua mesmo se o terminal fechar)
sudo nohup ~/Desktop/MultiMac/Ferramentas/MultiMac-src/.venv/bin/python \
  ~/Desktop/MultiMac/Ferramentas/MultiMac-src/cli_usb_build.py \
  --device /dev/disk14 --skip-partition \
  > /tmp/multimac_nohup.log 2>&1 &
```

---

## 5. Diretório de staging deixado para trás

### Sintoma
```
ls /Users/Shared/
MultiMac_Stage_61940/   MultiMac_Stage_67009/
```

### Causa
Processos interrompidos (Ctrl+C, fechamento de aba, erro fatal) podem deixar as cópias staged dos instaladores em `/Users/Shared/`.

### Verificar
```bash
ls -la /Users/Shared/ | grep MultiMac
du -sh /Users/Shared/MultiMac_Stage_*/
```

### Solução
```bash
sudo rm -rf /Users/Shared/MultiMac_Stage_*/
sudo rm -rf /Users/Shared/MultiMac_ISO_Stage_*/
```

> **Nota:** O engine faz limpeza automática ao término normal. Os resíduos só aparecem em interrupções anormais.

---

## 6. Desktop TCC lock — iCloud FileProvider bloqueia o instalador original

### Sintoma
O `createinstallmedia` falha ao tentar operar diretamente sobre o instalador em `~/Desktop/MultiMac/Instaladores/APP/`.

### Causa
Pastas dentro de `~/Desktop/` em Macs com iCloud Drive ativado são gerenciadas pelo iCloud FileProvider. Processos com privilégios elevados (via osascript ou sudo) podem não ter permissão de leitura/execução sobre arquivos nessas pastas devido a restrições de TCC.

### Solução implementada
O engine cria uma cópia APFS (clone sem custo de espaço em disco) do instalador em `/Users/Shared/` antes de qualquer operação privilegiada:

```python
# Clonagem APFS via cp -cR (zero espaço extra em filesystems APFS)
subprocess.run(["/bin/cp", "-cR", src, dst])
# Fallback para cópia normal se não for APFS
subprocess.run(["/bin/cp", "-R", src, dst])
```

A pasta `/Users/Shared/` não está sob controle do iCloud FileProvider e é acessível por processos root.

---

## 7. Atributos estendidos e quarentena (xattr)

### Sintoma
Instaladores baixados pelo browser ou transferidos de outro Mac podem ter o atributo de quarentena `com.apple.quarantine`, fazendo o macOS exibir alertas de segurança ou bloquear a execução.

### Verificar
```bash
xattr -l "/Applications/Install macOS Sequoia.app" | grep quarantine
```

### Solução implementada
O engine remove automaticamente todos os atributos estendidos da cópia staged:

```bash
xattr -cr "/Users/Shared/MultiMac_Stage_<pid>/Install macOS Sequoia.app"
```

O instalador original não é modificado.

---

## 8. Identificador de disco muda entre sessões

### Sintoma
O pendrive que era `/dev/disk14` em uma sessão pode aparecer como `/dev/disk9` ou outro número depois de desconectar e reconectar, ou após reiniciar o Mac.

### Como verificar o identificador correto
```bash
diskutil list external
```

Procure o disco pelo tamanho e nome (ex.: `128 GB`, `MultiMac`):

```
/dev/disk14 (external, physical):
   #:                       TYPE NAME                    SIZE       IDENTIFIER
   0:      GUID_partition_scheme                        *128.0 GB   disk14
   1:                        EFI EFI                     209.7 MB   disk14s1
   2:                  Apple_HFS Install macOS Sierra    7.9 GB     disk14s2
   ...
```

### Verificação de segurança no CLI
O `cli_usb_build.py` **bloqueia automaticamente** se o dispositivo não for classificado como externo:

```
BLOQUEADO POR SEGURANÇA: /dev/disk0 NÃO é um disco externo!
```

Nunca passe o disco interno do Mac (`disk0` ou `disk1`) como destino.

---

## 9. Partição não montada após criação

### Sintoma
```
RuntimeError: Partição /dev/disk14s3 (High Sierra) não está montada.
```

### Causa
O macOS às vezes demora para montar automaticamente as partições recém-criadas.

### Solução
O CLI tenta montar automaticamente e aguarda 2 segundos. Se ainda assim falhar:

```bash
diskutil mount /dev/disk14s3
# Ou montar todas de uma vez:
diskutil mountDisk /dev/disk14
```

---

## 10. Aviso fzf no terminal (cosmético)

### Sintoma
```
/Users/muriloportopereira/.zshrc:17: command not found: fzf
```

### Causa
O `.zshrc` referencia o `fzf` (ferramenta de busca fuzzy) que não está instalado no sistema.

### Solução (opcional)
```bash
brew install fzf
```
Ou remover/comentar a linha 17 do `.zshrc`. Não afeta o funcionamento do MultiMac.

---

## Resumo dos erros e soluções

| Erro | Versão afetada | Causa | Solução |
|------|---------------|-------|---------|
| Erro 251 | macOS 27 Apple Silicon | TCC bloqueia osascript em /Volumes | CLI com sudo |
| code signature invalid | Catalina no macOS 27 | IAESD.framework CodeDirectory v=20100 | Re-assinatura automática na cópia staged |
| --applicationpath ausente | Sierra em qualquer macOS | createinstallmedia legado | Flag e Info.plist corrigidos automaticamente |
| Processo interrompido | Qualquer | Fechamento acidental do terminal | --skip-partition + limpar staging |
| Staging residual | Qualquer | Interrupção anormal | sudo rm -rf /Users/Shared/MultiMac_Stage_* |
| Desktop TCC lock | macOS com iCloud Drive | FileProvider bloqueia processos root | Clone em /Users/Shared/ |
| Quarentena xattr | Qualquer | Instalador baixado pelo browser | xattr -cr automático na cópia staged |
| Disco muda de ID | Qualquer | Reconexão/reboot | diskutil list external antes de executar |

---

## Validação real — 29/11/2026

Após aplicar todas as correções acima, 9/9 instaladores foram gravados com sucesso em um pendrive de 128 GB via CLI com sudo:

```
Início:    16:30:43
Conclusão: 20:31:47
Duração:   4 horas, 1 minuto e 4 segundos
```

Ver registro completo em [`../validation/test-2026-11-29.md`](../validation/test-2026-11-29.md).
