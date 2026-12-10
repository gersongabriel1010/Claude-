# Controle de Gases Medicinais

Aplicativo desktop (Python + Tkinter + SQLite) para controle de entrada e
saída de materiais de gases medicinais em um hospital. Veja o manual de
uso completo em [`docs/MANUAL.md`](docs/MANUAL.md).

## Stack

- **Python 3.11+** com **Tkinter** (interface gráfica nativa, sem
  dependências pesadas).
- **SQLite** (`sqlite3`, embutido no Python) como banco de dados em
  arquivo único, configurável para pasta local ou de rede.
- **openpyxl** para exportação em Excel.
- **matplotlib** para os gráficos do Dashboard.
- **PyInstaller** para gerar o executável.

## Estrutura

```
gases_medicinais/
├── app/
│   ├── main.py            # ponto de entrada
│   ├── config.py          # configuração local (caminho do banco)
│   ├── db.py               # acesso ao banco de dados (SQLite)
│   ├── export.py          # exportação CSV/Excel
│   └── ui/                # telas (Tkinter); editar_dialog.py = edição/estorno
├── tests/
│   └── test_app_flow.py   # testes funcionais de ponta a ponta
├── run_app.py              # script de entrada (dev e PyInstaller)
├── gases_medicinais.spec  # configuração do PyInstaller
├── build_windows.bat      # gera o .exe no Windows
├── build_linux.sh         # gera o executável no Linux (dev/teste)
└── requirements.txt
```

## Versão 1.2 (dezembro/2026)

- Campo **OS Arkmeds**, obrigatório nas saídas, com filtro no histórico e
  destaque das saídas antigas que ainda não têm OS.
- **Inventário** (contagem física). Itens sem inventário aparecem como
  "Não contado" e nunca ficam com estoque negativo. O saldo de um item
  contado é a última contagem + entradas − saídas registradas depois dela.
- **Edição de lançamentos**, com registro de alterações (tabela
  `movimentacoes_alteracoes`), e **estorno** em vez de exclusão.
- Migração automática do banco 1.0/1.1, com cópia de segurança antes
  (`PRAGMA user_version` = 2).
- `build_windows.bat` usa um ambiente virtual limpo (`.venv-build`), e o
  `.exe` cai de ~120 MB para ~42 MB.

## Rodando em modo desenvolvimento

```bash
pip install -r requirements.txt
python run_app.py
```

## Rodando os testes

```bash
pip install -r requirements.txt pytest
python -m pytest tests/ -v
```

(em ambiente Linux sem interface gráfica, use `xvfb-run -a` antes do
comando de teste)

## Gerando o executável

No Windows, veja a seção 1 do [manual de uso](docs/MANUAL.md). Em
resumo: instale o Python e rode `build_windows.bat`.
