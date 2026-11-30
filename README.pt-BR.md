🇧🇷 Português | [🇺🇸 English](README.md)

# MultiMac

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Licença](https://img.shields.io/badge/licença-MIT-green)
![macOS](https://img.shields.io/badge/macOS-Sierra%20→%20Sequoia-lightgrey)
![Validado](https://img.shields.io/badge/validado-9%2F9%20instaladores-brightgreen)

**Criador de pendrive multiboot macOS** — grave um único pendrive bootável em qualquer versão do macOS, do Sierra (10.12) ao Sequoia (15).

> **Fork de [MultiMac por KantBStoppd](https://github.com/KantBStoppd/MultiMac)**  
> Este fork preserva o histórico, a licença e os créditos do autor original. Todas as modificações estão documentadas em [CHANGELOG.md](CHANGELOG.md).

---

## Índice

1. [Sobre este Fork](#sobre-este-fork)
2. [Funcionalidades](#funcionalidades)
3. [Diferenças em Relação ao Original](#diferenças-em-relação-ao-original)
4. [Requisitos](#requisitos)
5. [Instalação](#instalação)
6. [Compilação a partir do Código-Fonte](#compilação-a-partir-do-código-fonte)
7. [Uso pela Interface Gráfica](#uso-pela-interface-gráfica)
8. [Uso pela CLI](#uso-pela-cli)
9. [Compatibilidade por Versão do macOS](#compatibilidade-por-versão-do-macos)
10. [Planejamento de Armazenamento](#planejamento-de-armazenamento)
11. [Segurança e Permissões](#segurança-e-permissões)
12. [Solução de Problemas](#solução-de-problemas)
13. [Perguntas Frequentes](#perguntas-frequentes)
14. [Validação Real](#validação-real)
15. [Licença](#licença)

---

## Sobre este Fork

O MultiMac original é uma excelente ferramenta para criação de pendrives multiboot com instaladores do macOS. Este fork foi criado para corrigir problemas de compatibilidade identificados no **macOS 27 Apple Silicon** (versão do macOS em uso durante o desenvolvimento) e para adicionar um modo CLI que contorna uma restrição do TCC do macOS que impede a interface gráfica de gravar em volumes removíveis.

**Créditos:** Projeto original por [KantBStoppd](https://github.com/KantBStoppd) — https://github.com/KantBStoppd/MultiMac

**Objetivos do fork:**
- Corrigir o Erro 251 (`The copy of the installer app failed`) no macOS 27 Apple Silicon
- Restaurar a compatibilidade com os instaladores do Sierra e do Catalina no Apple Silicon
- Adicionar um modo CLI funcional executável via `sudo`
- Melhorar o log e o tratamento de erros
- Adicionar documentação bilíngue (inglês + português)

---

## Funcionalidades

| Funcionalidade | GUI | CLI |
|----------------|-----|-----|
| Seleção de instaladores (Sierra → Sequoia) | ✅ | ✅ |
| Download de instaladores dos servidores Apple | ✅ | — |
| Particionamento automático do pendrive (GPT/HFS+) | ✅ | ✅ |
| Reutilização de partições existentes | — | ✅ (`--skip-partition`) |
| Simulação sem gravação | — | ✅ (`--dry-run`) |
| Staging APFS (sem espaço extra) | ✅ | ✅ |
| Correção do Sierra (`--applicationpath`) | ✅ | ✅ |
| Re-assinatura do IAESD.framework do Catalina | ✅ | ✅ |
| Caffeinate (impede suspensão) | ✅ | ✅ |
| Log em tempo real | ✅ | ✅ |
| Verificação de disco externo | ✅ | ✅ |
| Conversão para ISO | ✅ | — |

---

## Diferenças em Relação ao Original

| Área | MultiMac original | Este fork |
|------|-------------------|-----------|
| Elevação de privilégio | `osascript with administrator privileges` | Suporta também `sudo` nativo via CLI |
| TCC no macOS 27 | Erro 251 em volumes removíveis | Corrigido via modo CLI |
| Sierra | Pode falhar no Apple Silicon | Corrigido (`--applicationpath` + Info.plist 12.6.03) |
| Catalina | Pode falhar no Apple Silicon | Corrigido (re-assinatura do IAESD.framework) |
| Staging APFS | ❌ | ✅ (`/Users/Shared/`, sem espaço extra) |
| Prevenção de suspensão | ❌ | ✅ (`caffeinate -dims`) |
| Logs | Básico | Centralizado, com timestamp e rotação |
| Modo CLI | ❌ | ✅ |
| URLs não-Apple | Presentes (algumas inativas) | Removidas — apenas servidores oficiais da Apple |
| Documentação | Somente inglês | Inglês + português |

---

## Requisitos

- **macOS** 12 Monterey ou superior (testado no macOS 27 Apple Silicon)
- **Python** 3.10+
- **wxPython** 4.3+ (para a interface gráfica)
- **PyInstaller** 6.x (para compilar o .app)
- Arquivos `.app` dos instaladores do macOS em `~/Desktop/MultiMac/Instaladores/APP/`
- Pendrive com capacidade adequada (veja [Planejamento de Armazenamento](#planejamento-de-armazenamento))

### Dependências

```
wxPython==4.3.2
pyinstaller==6.22.3
numpy==2.5.5
```

Instale com:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## Instalação

### Opção A: Usar o .app pré-compilado

Baixe o `.app` mais recente na página de Releases, mova para `/Applications` e abra.

### Opção B: Executar a partir do código-fonte

```bash
git clone https://github.com/MuriloPortoPereira/MultiMac.git
cd MultiMac
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

---

## Compilação a partir do Código-Fonte

```bash
source .venv/bin/activate
pyinstaller MultiMac.spec
# Saída: dist/MultiMac.app
```

> No Apple Silicon, compile nativamente para obter um binário universal.

---

## Uso pela Interface Gráfica

1. Abra o `MultiMac.app`
2. Conceda **Acesso Total ao Disco** em Ajustes do Sistema → Privacidade e Segurança → Acesso Total ao Disco
3. Selecione os instaladores do macOS que deseja gravar no pendrive
4. Selecione o pendrive de destino
5. Clique em **Iniciar** e digite a senha de administrador quando solicitado

Se ocorrer o Erro 251 (TCC do macOS 27 bloqueando a gravação em volumes removíveis via osascript), use o modo CLI.

---

## Uso pela CLI

O modo CLI executa o `createinstallmedia` diretamente via `sudo`, usando o método oficial da Apple e contornando o bloqueio do TCC que afeta a interface gráfica no macOS 27.

### Uso básico

```bash
sudo python cli_usb_build.py --device /dev/diskN
```

### Reutilizar partições existentes (criadas pela interface gráfica)

```bash
sudo python cli_usb_build.py --device /dev/diskN --skip-partition
```

### Simulação sem gravação

```bash
python cli_usb_build.py --device /dev/diskN --dry-run
```

### Selecionar instaladores específicos

```bash
sudo python cli_usb_build.py --device /dev/diskN \
  --installers Sierra "High Sierra" Mojave Catalina
```

### Monitorar o progresso em tempo real

```bash
# Em um segundo terminal
tail -f /tmp/multimac_cli_live.log
```

### Exemplo completo (9 instaladores, partições existentes)

```bash
sudo python cli_usb_build.py --device /dev/disk14 --skip-partition
```

> **Segurança:** A CLI recusa a execução se o dispositivo de destino não for um disco externo.

---

## Compatibilidade por Versão do macOS

| macOS | Versão | Arquitetura | Tipo de Instalador | Partição | Observações |
|-------|--------|-------------|--------------------|----------|-------------|
| Sierra | 10.12 | Somente Intel | InstallESD.dmg | 8 GB | Requer correção `--applicationpath` |
| High Sierra | 10.13 | Somente Intel | InstallESD.dmg | 8 GB | |
| Mojave | 10.14 | Somente Intel | InstallESD.dmg | 9 GB | |
| Catalina | 10.15 | Somente Intel | InstallESD.dmg | 11 GB | Requer re-assinatura do IAESD no host Apple Silicon |
| Big Sur | 11 | Universal | SharedSupport.dmg | 15 GB | Primeiro instalador compatível com Apple Silicon |
| Monterey | 12 | Universal | SharedSupport.dmg | 15 GB | |
| Ventura | 13 | Universal | SharedSupport.dmg | 15 GB | |
| Sonoma | 14 | Universal | SharedSupport.dmg | 16 GB | |
| Sequoia | 15 | Universal | SharedSupport.dmg | 18 GB | |

**Tipos de instaladores:**
- **InstallESD.dmg**: formato legado usado do Sierra ao Catalina. O `.app` precisa estar completo (≥ 4 GB).
- **SharedSupport.dmg**: formato moderno usado a partir do Big Sur. Contém uma imagem verificada por chunklist.
- **InstallAssistant.pkg**: bootstrap mínimo distribuído pela Mac App Store. Precisa ser expandido para obter o `.app` completo.
- **Imagem de recuperação**: instalador reduzido para recuperação via internet. Não serve para criação de pendrive.

**Download dos instaladores:**
- **Big Sur → Sequoia**: disponíveis no painel de download do MultiMac (obtidos do catálogo de atualização de software da Apple).
- **Catalina e anteriores**: não estão mais no catálogo da Apple. Precisam ser obtidos pela Mac App Store em um Mac compatível ou pela página de downloads legados da Apple.
- Os instaladores proprietários da Apple **não são redistribuídos** neste repositório.

---

## Planejamento de Armazenamento

Os tamanhos abaixo são medições reais pós-gravação da [validação](#validação-real).

| macOS | Usado no Pendrive |
|-------|-------------------|
| Sierra | 4,7 GiB |
| High Sierra | 4,9 GiB |
| Mojave | 5,7 GiB |
| Catalina | 7,8 GiB |
| Big Sur | 12 GiB |
| Monterey | 13 GiB |
| Ventura | 13 GiB |
| Sonoma | 14 GiB |
| Sequoia | 16 GiB |

> **Atenção:** GB (10⁹) ≠ GiB (2³⁰). Um pendrive de 128 GB tem ~119 GiB utilizáveis. Cada partição também precisa de ~2 GiB de margem para metadados HFS+ e arquivos de boot.

### Configurações recomendadas

| Dispositivo | Configuração | Total |
|-------------|--------------|-------|
| 16 GB | Apenas Sierra | ~7 GiB |
| 32 GB | Sierra + High Sierra + Mojave | ~18 GiB |
| 64 GB | Sierra → Big Sur | ~48 GiB |
| 128 GB | **Sierra → Sequoia (todos os 9)** | ~91 GiB ✅ |
| 2 × 128 GB | Coleção legada + Coleção moderna | distribuído |
| 256 GB | Coleção completa + espaço para futuras versões | ~91 GiB usados |
| 512 GB | Coleção completa × 2 + espaço extra | confortável |

**Desempenho:**
- Pendrive USB 2.0/3.0 convencional: ~6–8 MB/s de escrita; 9 instaladores levam ~4 horas.
- USB 3.2 Gen 2 / enclosure NVMe: ~200–400 MB/s; 9 instaladores em ~15–30 minutos.
- SSD externo (USB-C): recomendado para uso frequente e boot mais confiável.

---

## Segurança e Permissões

**Por que o `sudo`?**  
O `createinstallmedia` precisa de acesso root para gravar o setor de boot HFS+ em um volume removível. No macOS 27, o TCC (Transparência, Consentimento e Controle) bloqueia processos elevados via `osascript with administrator privileges` de escrever em `/Volumes/*` — mesmo com Acesso Total ao Disco concedido. Executar via `sudo` no Terminal usa o método oficial da Apple e não é bloqueado pelo TCC.

**O que a CLI NÃO faz:**
- Não modifica a instalação do macOS no host
- Não escreve em nenhum caminho além do dispositivo USB de destino
- Não realiza downloads
- Recusa a execução se o destino não for um disco externo

**Antes de executar:**
```bash
# Sempre verifique o identificador do disco primeiro
diskutil list
# Confirme que aparece "External" antes de prosseguir
diskutil info /dev/diskN | grep "Device Location"
```

---

## Solução de Problemas

### Erro 251 — "The copy of the installer app failed"

**Causa:** O TCC do macOS 27 bloqueia processos elevados via `osascript` de escrever em volumes removíveis.  
**Correção:** Use o modo CLI com `sudo`:
```bash
sudo python cli_usb_build.py --device /dev/diskN --skip-partition
```

### "code signature invalid" no Catalina

**Causa:** O `IAESD.framework` do Catalina tem um CodeDirectory legado (v=20100) que o dyld rejeita no Apple Silicon com macOS 27.  
**Correção:** Aplicada automaticamente — o engine re-assina o framework em uma cópia temporária antes de invocar o `createinstallmedia`. Nenhuma ação necessária.

### Sierra falha com "An error occurred installing macOS"

**Causa:** O `createinstallmedia` do Sierra exige o parâmetro `--applicationpath` e uma string de versão específica no `Info.plist`.  
**Correção:** Aplicada automaticamente — o engine corrige `CFBundleShortVersionString` para `12.6.03` e adiciona `--applicationpath`.

### "BLOQUEADO POR SEGURANÇA: /dev/diskN NÃO é um disco externo"

**Causa:** A verificação de segurança da CLI rejeitou o dispositivo.  
**Correção:** Verifique o identificador correto com `diskutil list`. Nunca passe um disco interno.

### Partição não montada

```bash
diskutil mount /dev/diskNsX
```

### Pasta de staging deixada para trás

```bash
sudo rm -rf /Users/Shared/MultiMac_Stage_*/
```

---

## Perguntas Frequentes

**P: Posso usar isso em um Mac Intel?**  
R: Sim. A interface gráfica e a CLI funcionam no Intel. Os instaladores do Sierra ao Catalina inicializam apenas Macs Intel. Os instaladores do Big Sur em diante são universais.

**P: Posso adicionar mais versões do macOS depois?**  
R: Não em um pendrive multiboot existente (cada versão precisa de sua própria partição, dimensionada com antecedência). Seria necessário reparticionar.

**P: Funciona com macOS Tahoe ou versões mais novas?**  
R: A tabela de tamanhos de partições inclui entradas para Tahoe/Golden Gate. O suporte real depende da Apple disponibilizar o `createinstallmedia` para essas versões.

**P: O MultiMac.app original ainda é necessário?**  
R: O app com interface gráfica é útil para particionar e selecionar os instaladores visualmente. O modo CLI (`cli_usb_build.py`) consegue realizar toda a criação do pendrive de forma independente se as partições já existirem.

**P: Como obter instaladores antigos (Sierra, High Sierra, Mojave, Catalina)?**  
R: Esses instaladores não estão mais no catálogo de atualização de software da Apple. Precisam ser obtidos pela Mac App Store em um Mac compatível, ou pela página de downloads legados da Apple (requer ID Apple).

---

## Validação Real

O teste a seguir foi realizado em **29/11/2026** usando o modo CLI deste fork em um pendrive de 128 GB (`/dev/disk14`).

| macOS | Partição | Usado | Disponível |
|-------|----------|-------|------------|
| Sierra | disk14s2 | 4,7 GiB | 2,6 GiB |
| High Sierra | disk14s3 | 4,9 GiB | 2,4 GiB |
| Mojave | disk14s4 | 5,7 GiB | 2,6 GiB |
| Catalina | disk14s5 | 7,8 GiB | 2,4 GiB |
| Big Sur | disk14s6 | 12 GiB | 2,5 GiB |
| Monterey | disk14s7 | 13 GiB | 2,0 GiB |
| Ventura | disk14s8 | 13 GiB | 1,3 GiB |
| Sonoma | disk14s9 | 14 GiB | 1,7 GiB |
| Sequoia | disk14s10 | 16 GiB | 6,0 GiB |

**Início:** 16:30:43 · **Término:** 20:31:47 · **Total:** 4 h 01 min 04 s  
**Resultado:** 9/9 instaladores gravados — o `createinstallmedia` reportou `Install media now available` para cada um.

> Essa validação confirma que o `createinstallmedia` concluiu sem erros. O teste físico de boot (iniciar a partir de cada partição) não foi realizado nesta execução.

Log completo: [docs/validation/test-2026-11-29.md](docs/validation/test-2026-11-29.md)

---

## Licença

Este projeto está licenciado sob a **Licença MIT** — veja o arquivo [LICENSE](LICENSE).

Trabalho original © KantBStoppd. Modificações do fork © 2026 MuriloPortoPereira.
