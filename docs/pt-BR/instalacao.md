# Instalação

## Pré-requisitos

- macOS 12 Monterey ou superior
- Python 3.10+
- Instaladores do macOS em `~/Desktop/MultiMac/Instaladores/APP/`

## A partir do código-fonte

```bash
git clone https://github.com/MuriloPortoPereira/MultiMac.git
cd MultiMac
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

## Compilação do .app

```bash
source .venv/bin/activate
pyinstaller MultiMac.spec
# Saída: dist/MultiMac.app
```

Mova `MultiMac.app` para `/Applications`.

## Permissões necessárias

Após a primeira abertura, conceda **Acesso Total ao Disco**:

1. Ajustes do Sistema → Privacidade e Segurança → Acesso Total ao Disco
2. Clique em `+` e adicione `MultiMac.app`
3. Ative a chave correspondente
4. Reabra o MultiMac

Para o modo CLI com `sudo`, nenhuma configuração adicional de TCC é necessária.
