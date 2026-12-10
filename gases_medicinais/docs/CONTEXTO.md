# Contexto e memória do desenvolvimento

Arquivo vivo: registra decisões, estado atual e pendências do projeto
"Controle de Gases Medicinais". Atualizado a cada etapa da conversa.
Última atualização: 2026-12-10 (análise do .exe em uso).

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
| 1.1 | + Dashboard (matplotlib: entradas x saídas, top itens, consumo por setor, KPI abaixo do mínimo) + categorias/unidades personalizadas memorizadas | **É a versão em uso.** Código restaurado no GitHub em 2026-12-10 |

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

## Pedido atual (melhorias v1.2) — em discussão, NÃO implementar ainda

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

- [ ] Registro de alterações e estorno: sim/não?
- [ ] Aprovar a proposta "Não contado / Inventário" para o estoque negativo.
- [ ] Saídas antigas sem OS: aceitar como estão e destacar "sem OS" no histórico
      para completar depois? (a obrigatoriedade vale para saídas novas e edições)
- [ ] Gerar o próximo .exe em ambiente limpo (venv) para reduzir de 120 MB?

## Respostas e decisões do usuário

- Linguagem/GUI: Tkinter mantido (usuário dispensou trocar por PyQt).
- Gráficos do Dashboard: matplotlib (escolha do usuário).
- **OS Arkmeds é OBRIGATÓRIA em toda saída** (2026-12-10). Consequência:
  saídas antigas sem OS precisarão ser completadas pela edição de lançamento
  (o banco atual tem 10 saídas sem OS).
- Versão em uso confirmada: v1.1 com Dashboard (2026-12-10).
- Estoque: há itens cuja quantidade é desconhecida; saídas devem continuar
  sendo registráveis sem saber o total (2026-12-10).

## Notas técnicas para quem for implementar

- Branch de trabalho: `claude/hospital-medical-gas-inventory-1iyinw`.
- Testes: `tests/test_app_flow.py` (pytest, precisa de display — usar Xvfb no
  Linux; messagebox é substituído nos testes).
- Ao alterar o esquema, a migração deve rodar em `init_db` e ser segura para
  um banco compartilhado já em uso.
