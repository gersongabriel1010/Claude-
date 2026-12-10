# Controle de Gases Medicinais — Manual de Uso

Sistema desktop para controle de entrada e saída de materiais de gases
medicinais (fluxômetros, manômetros, reguladores de cilindro e
equipamentos correlatos), com estoque calculado automaticamente e
histórico auditável.

## 0. Atualizando da versão 1.0/1.1 para a 1.2

A versão aparece no título da janela ("versão 1.2.0").

1. **Feche o programa em todos os computadores.**
2. Substitua o `ControleGasesMedicinais.exe` antigo pelo novo em **todos**
   os computadores. Um computador com a versão antiga ainda consegue abrir
   o banco, mas não vê o campo OS Arkmeds, os inventários nem os estornos,
   e mostra o estoque de forma diferente.
3. Abra o programa novo em **um** computador. Na primeira abertura ele
   atualiza o banco sozinho:
   - antes de mexer em qualquer coisa, grava uma **cópia de segurança** na
     mesma pasta do banco, com o nome
     `gases_medicinais.backup-antes-v1.2-AAAAMMDD-HHMMSS.db`;
   - mantém todos os lançamentos, com os mesmos números;
   - move para o campo novo **OS Arkmeds** as OS que estavam anotadas no
     campo Nº Série/Patrimônio no formato "OS 1051" (essa mudança fica no
     registro de alterações do lançamento).
4. Guarde a cópia de segurança por um tempo. Se algo der errado, basta
   apagar o `gases_medicinais.db` e renomear a cópia para
   `gases_medicinais.db` (e voltar a usar o .exe antigo).

## 1. Como gerar o executável (.exe) no Windows

Normalmente você recebe o `.exe` pronto. Se precisar gerá-lo de novo a
partir do código-fonte (por exemplo, depois de uma alteração no
programa), faça isso **uma única vez** em um computador Windows. É um
processo rápido e não exige conhecimento técnico:

1. Instale o [Python 3.11 ou superior](https://www.python.org/downloads/)
   em qualquer computador Windows (marque a opção **"Add Python to
   PATH"** durante a instalação). Isso só precisa ser feito uma vez, no
   computador onde o `.exe` será gerado — os demais computadores do
   hospital **não** precisam ter Python instalado, só usam o `.exe`
   pronto.
2. Copie a pasta `gases_medicinais` (código-fonte) para esse computador.
3. Dê duplo clique no arquivo `build_windows.bat` dentro da pasta.
4. Aguarde a mensagem "Pronto!". O executável estará em
   `dist\ControleGasesMedicinais.exe`.
5. Copie esse `.exe` para os demais computadores que forem usar o
   programa (ele é um arquivo único, não precisa de instalador).

> **Nota sobre o tamanho do arquivo:** o `build_windows.bat` cria um
> ambiente Python separado (pasta `.venv-build`) só com o que o programa
> usa. Assim o `.exe` fica com cerca de 40–45 MB, mesmo que o computador
> tenha Anaconda ou outros pacotes instalados. Sem esse cuidado, o
> PyInstaller embutia esses pacotes extras e o `.exe` chegava a 120 MB.

## 2. Primeira configuração: pasta compartilhada do banco de dados

Todo o sistema é um único arquivo de banco de dados
(`gases_medicinais.db`). Para que **todos os computadores** do setor
enxerguem os mesmos dados, esse arquivo precisa ficar em uma pasta de
rede acessível por todos (ex.: um HD de rede, ou uma pasta compartilhada
do servidor do hospital, mapeada como uma unidade de rede tipo `Z:\`).

**No primeiro computador (quem vai criar o banco):**
1. Abra o programa.
2. Vá até a aba **Configurações**.
3. Clique em **"Criar novo banco em uma pasta..."**.
4. Selecione a pasta de rede compartilhada (ex.: `Z:\Gases Medicinais`).
5. O programa cria o arquivo `gases_medicinais.db` dentro dela.

**Nos demais computadores:**
1. Abra o programa.
2. Vá até a aba **Configurações**.
3. Clique em **"Usar banco existente (arquivo .db)..."**.
4. Navegue até a mesma pasta de rede e selecione o arquivo
   `gases_medicinais.db` que já foi criado no passo anterior.

Use o botão **"Testar Conexão"** a qualquer momento para confirmar que o
computador está enxergando o banco de dados corretamente.

> **Importante:** se a pasta de rede ficar indisponível (computador
> desligado, cabo de rede solto, etc.), o programa avisa com uma mensagem
> amigável em vez de travar ou corromper dados. Basta reconectar a rede e
> tentar novamente, ou ajustar o caminho em Configurações.

## 3. Abas do sistema

### Dashboard
Mostra um resumo visual da situação atual. A linha de alertas traz:
- quantos itens contados estão abaixo do estoque mínimo;
- quantas saídas ainda estão sem OS Arkmeds;
- quantos itens ainda não foram contados.

Abaixo vêm o gráfico de entradas x saídas, o ranking dos itens mais
retirados e o ranking de consumo por setor. Um seletor de período (7, 30
ou 90 dias, ou todo o histórico) ajusta a janela dos gráficos.
Lançamentos estornados não entram em nenhum número.

### Estoque Atual — itens "contados" e "não contados"
O programa só mostra um saldo quando sabe de onde partir, ou seja,
depois que alguém **contou** o item fisicamente e registrou um
**Inventário**.

- **Não contado** (linha azul-clara): o item nunca teve inventário, então
  o programa não sabe quantas peças existem. As saídas são registradas
  normalmente, sem bloqueio, e a coluna Situação mostra quanto já entrou
  e saiu. O item **nunca aparece com estoque negativo** e fica fora do
  alerta de estoque mínimo.
- **Contado**: o saldo é a quantidade da última contagem, mais as entradas
  e menos as saídas registradas depois dela. A coluna "Última Contagem"
  mostra a data. Itens abaixo do mínimo ficam em vermelho.

Para contar um item, selecione a linha e clique em **"Registrar inventário
do item selecionado"** (ou dê dois cliques na linha). O programa abre a
aba Nova Movimentação já pronta para o inventário.

Vale fazer um novo inventário sempre que a contagem física não bater com
o sistema: o valor contado passa a ser o saldo.

### Nova Movimentação
Tela para registrar uma **Entrada**, uma **Saída** ou um **Inventário**
(contagem física):
- Selecione o item. Logo abaixo aparece o saldo atual dele, ou o aviso de
  que ainda não foi contado.
- Informe a quantidade (no inventário, a quantidade **encontrada** na
  contagem, que pode ser zero).
- **Saída: a OS Arkmeds é obrigatória.** Pode digitar só o número
  (`1051`) ou "OS 1051"; o programa guarda o número.
- Informe quem solicitou/retirou (na entrada, quem entregou; no
  inventário, quem contou).
- Informe o setor (destino, no caso de saída; origem/fornecedor, no caso
  de entrada).
- Número de série/patrimônio é opcional.
- Informe o responsável pelo registro (quem está digitando).
- Data e hora são preenchidas automaticamente.
- Se for uma saída maior que o saldo de um item **contado**, o programa
  avisa e pergunta se deseja registrar mesmo assim. Se o material
  realmente saiu, confirme e depois faça um novo inventário do item.

### Cadastro de Itens
Cadastre os equipamentos controlados (nome, categoria, unidade de
medida e estoque mínimo desejado). Itens podem ser editados ou
desativados (itens desativados saem das listas de nova movimentação, mas
o histórico deles é mantido para auditoria).

Os campos **Categoria** e **Unidade de Medida** já vêm com sugestões
padrão (Fluxômetro, Manômetro, unidade, cilindro, etc.), mas você pode
digitar livremente um valor novo que não esteja na lista. Uma vez usado,
esse valor novo passa a aparecer como sugestão também nos próximos
cadastros, em qualquer computador que use o mesmo banco de dados.

### Histórico
Lista todas as movimentações já registradas, com o número (Nº) de cada
lançamento e filtros por:
- item;
- tipo (Entrada, Saída, Inventário ou **Saídas sem OS**);
- período (data inicial e final);
- solicitante;
- número da OS Arkmeds.

**Saídas sem OS Arkmeds** (lançadas antes da versão 1.2) aparecem em
amarelo, com "PENDENTE" na coluna da OS. O rodapé mostra quantas faltam.
Para completar, use o filtro "Saídas sem OS" e edite cada uma.

**Editar um lançamento:** dê dois cliques na linha, ou selecione e clique
em "Editar lançamento selecionado". É possível alterar tipo
(entrada/saída), item, quantidade, OS Arkmeds, solicitante, setor, nº de
série e observação.
- É obrigatório informar **quem está alterando**. O motivo é opcional.
- A **data/hora** e o **responsável pelo registro original** não podem
  ser alterados.
- Uma saída editada continua exigindo a OS Arkmeds.
- Se a mudança deixar o saldo de um item contado negativo, o programa
  avisa antes de salvar.
- Toda alteração fica no **registro de alterações**: quem, quando, valor
  antigo e valor novo. Ele aparece na parte de baixo da janela de edição.

**Estornar (cancelar) um lançamento:** selecione a linha e clique em
"Estornar lançamento selecionado". Informe quem está estornando e o
motivo, os dois obrigatórios.
- O lançamento **não é apagado**: continua no histórico em cinza, marcado
  como "(ESTORNADO)".
- Deixa de contar no estoque e no Dashboard.
- Um lançamento estornado não pode mais ser editado. Se foi engano,
  registre-o de novo.
- A opção "Mostrar lançamentos estornados" esconde ou mostra esses
  lançamentos.

Os botões **Exportar CSV** e **Exportar Excel** salvam os registros
filtrados em arquivo, para fins de auditoria. A planilha inclui a OS
Arkmeds, a situação (OK, Saída sem OS ou Estornado), quem estornou, o
motivo e a data da última alteração.

### Configurações
Permite ver e alterar o caminho do arquivo de banco de dados, conforme
explicado na seção 2 acima.

## 4. Perguntas frequentes

**Dois computadores podem usar ao mesmo tempo?**
Sim, desde que o uso não seja constante e simultâneo o tempo todo. Se
duas pessoas tentarem gravar no exato mesmo instante, o programa espera
alguns segundos automaticamente; se ainda assim não conseguir, mostra um
aviso pedindo para tentar novamente em instantes — sem corromper os
dados.

**Perdi a conexão com a pasta de rede no meio do uso, e agora?**
O programa mostra uma mensagem explicando que não conseguiu acessar o
banco de dados. Verifique a conexão de rede e tente novamente, ou use a
aba Configurações para apontar para outro local, se necessário.

**Por que um item aparece como "Não contado" se eu registrei uma entrada
dele?**
Uma entrada diz quanto chegou, mas não quanto já havia na prateleira.
Por isso o saldo só passa a existir depois de um inventário (contagem
física). Para itens novos, que começam do zero, registre um inventário
com quantidade 0 antes da primeira entrada.

**Errei um lançamento. Apago ou edito?**
Nada é apagado. Se a informação estiver incompleta ou errada (OS,
quantidade, setor...), **edite**. Se o lançamento não deveria existir
(duplicado, item errado que não dá para corrigir), **estorne**.

**Como faço backup dos dados?**
Basta copiar o arquivo `gases_medicinais.db` da pasta configurada — ele
contém todo o histórico. Recomenda-se que a própria pasta de rede já
tenha uma rotina de backup do hospital.
