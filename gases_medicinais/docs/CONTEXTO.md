# Contexto e memória do desenvolvimento

Arquivo vivo: registra decisões, estado atual e pendências do projeto
"Controle de Gases Medicinais". Atualizado a cada etapa da conversa.
Última atualização: 2026-12-10 (v1.2 implementada e .exe entregue).

## O que é o programa

- App desktop Windows (Python + Tkinter/ttk), banco SQLite único em pasta
  local ou de rede, caminho configurável pelo usuário. Sem internet.
- 2 a 5 usuários se revezam; conexões curtas, `journal_mode=DELETE`,
  `busy_timeout` e nova tentativa automática quando o banco está bloqueado.
- Configuração local por máquina: `%APPDATA%\ControleGasesMedicinais\config.json`
  (guarda só o caminho do banco).
- Estoque é **calculado** a partir do histórico (entradas − saídas), não
  armazenado.
- Itens nunca são apagados, só desativados.
- O .exe é gerado no Windows com `build_windows.bat` (PyInstaller, arquivo
  único). O .exe pode ficar em qualquer pasta; o banco fica em UM lugar
  compartilhado — nunca copiar o .db para cada PC.

## Versões

| Versão | Conteúdo | Situação |
|---|---|---|
| 1.0 (original) | Cadastro de itens, movimentação, estoque atual, histórico com filtros e exportação CSV/Excel, configuração do banco | Commit `1d49ca8` (enviada pelo usuário) |
| 1.1 | + Dashboard (matplotlib: entradas x saídas, top itens, consumo por setor, KPI abaixo do mínimo) + categorias/unidades personalizadas memorizadas | Versão em uso até 2026-12-10. Código restaurado no GitHub |
| 1.2 | + OS Arkmeds obrigatória, Inventário / "Não contado", edição com registro de alterações, estorno, migração automática com backup, build em venv limpo | **Implementada e .exe entregue em 2026-12-10** (42 MB). Usuário ainda precisa instalar em todos os PCs |

Como a v1.1 foi confirmada (2026-12-10): o usuário enviou o .exe em uso.
O código Python foi extraído do .exe sem executá-lo. A v1.1 foi reconstruída
a partir do histórico da conversa e comparada módulo a módulo com o .exe:
mesmas funções, nomes e textos. Diferenças: nenhuma.

Tamanho do .exe em uso: 120 MB. Ele foi gerado com Python 3.14 num ambiente
com muitos pacotes extras instalados (PyQt5, jedi, cryptography etc., típico
de Anaconda), e o PyInstaller empacotou tudo junto. Gerando num ambiente
limpo (venv só com requirements.txt) o .exe deve cair para ~50 MB.

## Situação do banco real do usuário (lido em 2026-12-10, sem alterar)

- 34 itens; 14 movimentações (3 entradas, 11 saídas).
- Itens com saldo negativo (saídas sem estoque inicial lançado):
  Tomada Dupla de Oxigênio (-3), Válvula Reguladora de Oxigênio para Rede (-2),
  Tomada Dupla de Ar-Comprimido (-2), Reguladores de Pressão Cilindro
  Nitrogênio (-2), Válvula Reguladora de Nitrogênio para rede (-1).
- A OS é hoje anotada no campo Nº Série/Patrimônio (ex.: mov. 12 = "OS 1051").

## Melhorias v1.2 — IMPLEMENTADAS (2026-12-10)

1. **Estoque negativo**
   - O usuário às vezes não sabe quantas peças existem; precisa registrar
     saída mesmo assim → bloquear saída NÃO serve.
   - Proposta apresentada: itens "Não contado" x "contado".
     - Não contado: saída livre; Estoque Atual mostra "Não contado" (+ total
       que saiu) em vez de número negativo; fora do alerta de mínimo.
     - Novo lançamento **Inventário** (quantidade absoluta contada) vira o
       ponto de partida: saldo = última contagem + entradas − saídas
       posteriores.
     - Item contado: saída acima do saldo gera aviso, permite confirmar e
       sugere novo inventário.
   - Questão em aberto: entrada sem inventário conta como ponto de partida?
     (padrão proposto: não, continua "Não contado").
2. **Campo OS Arkmeds** nas saídas: coluna nova `os_arkmeds` (migração
   automática com ALTER TABLE, compatível com banco existente); no formulário,
   no histórico (coluna + filtro) e nas exportações. Opção de migrar "OS 1051"
   do lançamento 12. Todos os PCs devem usar o .exe novo.
3. **Editar lançamento depois de registrado**: duplo clique no Histórico →
   janela de edição. Recomendado: registro de alterações (quem, quando,
   antes/depois); campos livres (OS, observação, solicitante, setor, nº série);
   item/tipo/quantidade com revalidação; data/hora travada ou com justificativa;
   estorno em vez de exclusão.

## Perguntas aguardando resposta do usuário

(nenhuma — em 2026-12-10 o usuário aceitou integralmente todas as sugestões
e pediu o .exe pronto)

## Respostas e decisões do usuário

- Linguagem/GUI: Tkinter mantido (usuário dispensou trocar por PyQt).
- Gráficos do Dashboard: matplotlib (escolha do usuário).
- **OS Arkmeds é OBRIGATÓRIA em toda saída** (2026-12-10). Consequência:
  saídas antigas sem OS precisarão ser completadas pela edição de lançamento
  (o banco atual tem 10 saídas sem OS).
- **Aceitas integralmente (2026-12-10):** proposta "Não contado / Inventário";
  edição de lançamento com registro de alterações; estorno em vez de apagar;
  saídas antigas sem OS ficam destacadas para completar depois; build do .exe
  em ambiente limpo para reduzir tamanho. Usuário quer receber o .exe pronto.
- Versão em uso confirmada: v1.1 com Dashboard (2026-12-10).
- Estoque: há itens cuja quantidade é desconhecida; saídas devem continuar
  sendo registráveis sem saber o total (2026-12-10).

## Como a v1.2 ficou (decisões de implementação)

- Banco: tabela `movimentacoes` recriada (o SQLite não altera um CHECK), com
  tipo `INVENTARIO`, quantidade >= 0 só para inventário, colunas
  `os_arkmeds`, `estornado`, `estornado_em`, `estornado_por`,
  `motivo_estorno` e `editado_em`. Tabela nova `movimentacoes_alteracoes`
  (ações EDICAO, ESTORNO, MIGRACAO). `PRAGMA user_version = 2`.
- Migração em `db.init_db`: backup via API de backup do SQLite →
  `<nome>.backup-antes-v1.2-AAAAMMDD-HHMMSS.db`, depois BEGIN IMMEDIATE,
  cópia com os mesmos ids. "OS 1051" no nº de série vira os_arkmeds="1051".
- OS é guardada normalizada: "OS 1051" → "1051" (`db.normalizar_os`).
- Saldo: `db._calcular_saldos`. Sem inventário = não contado (saldo None).
  Com inventário = última contagem + entradas − saídas posteriores
  (ordem por data_hora, id). Estornados nunca contam.
- Edição: data/hora e responsável travados; "Alterado por" obrigatório,
  motivo opcional; inventário não vira entrada/saída. Saldo negativo de
  item contado → aviso com confirmação (`db.simular_saldos`).
- Saída maior que saldo de item contado → aviso com confirmação; item não
  contado → sem aviso.
- Tela: Estoque com botão/duplo clique "Registrar inventário" →
  `ctx.abrir_inventario` → aba Nova Movimentação preenchida.
- Testes: 17 em `tests/test_app_flow.py` (9 novos da v1.2), todos passando.
- Teste no banco real do usuário (cópia): migração ok, integridade ok,
  14 lançamentos preservados, 10 saídas sem OS, 33 itens não contados.

## Como o .exe da v1.2 foi gerado (sem Windows)

Gerado no Linux da sessão com Wine 9.0 + Python 3.14.11 oficial (pacote
NuGet `python`), com wheels win_amd64 do PyPI. python.org e WineHQ estão
bloqueados pelo proxy da sessão. Detalhes que deram trabalho:
- Wine trava com o ambiente desta máquina → rodar com `env -i`.
- O pacote NuGet não traz o Tkinter → `_tkinter.pyd`, `tcl86t.dll`,
  `tk86t.dll`, `zlib1.dll`, os dados do Tcl/Tk e o pacote `tkinter` foram
  extraídos do .exe v1.1 do próprio usuário (também 3.14).
- O NumPy chama `crealf`, que o ucrtbase do Wine 9.0 não implementa → DLL
  "ucrtbase" intermediária (mingw) que repassa tudo ao ucrtbase do Wine e
  implementa as funções complexas. Só no ambiente de build, NÃO vai no .exe.
- Wine: saída de console precisa ir por pipe (`| cat > log`), não `> log`.
- Testado rodando o .exe no Wine + Xvfb com cópia do banco real. Caixas de
  diálogo às vezes aparecem pretas só no Wine sem gerenciador de janelas.

## Notas técnicas para quem for implementar

- Branch de trabalho: `claude/hospital-medical-gas-inventory-1iyinw`.
- Testes: `tests/test_app_flow.py` (pytest, precisa de display — usar Xvfb no
  Linux; messagebox é substituído nos testes).
- Ao alterar o esquema, a migração deve rodar em `init_db` e ser segura para
  um banco compartilhado já em uso.
