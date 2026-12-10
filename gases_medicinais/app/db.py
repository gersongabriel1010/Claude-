"""Camada de acesso ao banco de dados (SQLite em arquivo único).

Decisões importantes para funcionar bem em pasta de rede compartilhada,
com múltiplos computadores acessando o mesmo arquivo (uso revezado, não
simultâneo pesado):

- journal_mode = DELETE (não WAL). O modo WAL depende de memória
  compartilhada (mmap) que costuma falhar ou se corromper em
  compartilhamentos de rede (SMB/CIFS). O modo DELETE é o tradicional do
  SQLite e é seguro em rede.
- synchronous = FULL, para reduzir o risco de corrupção em caso de queda de
  energia/rede no meio de uma gravação.
- busy_timeout alto, para que, se dois computadores tentarem gravar quase
  ao mesmo tempo, o segundo espere alguns segundos em vez de falhar na hora.
- Conexões de curta duração: cada operação abre e fecha sua própria conexão,
  em vez de manter uma conexão aberta o tempo todo. Isso evita segurar
  bloqueios/handles de arquivo de rede por longos períodos.
- Erros de bloqueio (`database is locked`) e de indisponibilidade da pasta
  de rede são convertidos em exceções amigáveis, tratadas na interface.
"""
from __future__ import annotations

import re
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable, Optional

BUSY_TIMEOUT_MS = 8000
MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 1.5

CATEGORIAS_PADRAO = [
    "Fluxômetro",
    "Manômetro",
    "Regulador de Cilindro",
    "Válvula",
    "Cilindro",
    "Umidificador",
    "Outro",
]

UNIDADES_PADRAO = ["unidade", "cilindro", "peça", "kit"]

TIPOS_MOVIMENTACAO = ("ENTRADA", "SAIDA", "INVENTARIO")
TIPOS_LABEL = {"ENTRADA": "Entrada", "SAIDA": "Saída", "INVENTARIO": "Inventário"}

# Versão do esquema do banco (PRAGMA user_version).
# 0/1 = versão 1.0/1.1 do programa; 2 = versão 1.2 (OS Arkmeds, inventário,
# estorno e registro de alterações).
SCHEMA_VERSION = 2

# Campos de uma movimentação que podem ser alterados depois de registrada.
# Data/hora e responsável pelo registro ficam travados de propósito.
CAMPOS_EDITAVEIS = ("tipo", "item_id", "quantidade", "solicitante", "setor",
                    "numero_serie", "os_arkmeds", "observacao")


class BancoIndisponivelError(Exception):
    """A pasta/arquivo do banco de dados não pôde ser acessado."""


class BancoBloqueadoError(Exception):
    """O arquivo do banco está sendo usado por outro computador no momento."""


@dataclass
class Item:
    id: int
    nome: str
    categoria: str
    unidade_medida: str
    estoque_minimo: float
    ativo: bool


@dataclass
class Movimentacao:
    id: int
    tipo: str
    item_id: int
    item_nome: str
    quantidade: float
    solicitante: str
    setor: str
    numero_serie: str
    responsavel_registro: str
    data_hora: str
    observacao: str
    os_arkmeds: str = ""
    estornado: bool = False
    estornado_em: str = ""
    estornado_por: str = ""
    motivo_estorno: str = ""
    editado_em: str = ""

    @property
    def tipo_label(self) -> str:
        return TIPOS_LABEL.get(self.tipo, self.tipo)

    @property
    def sem_os(self) -> bool:
        """Saída válida (não estornada) que ainda não tem OS Arkmeds."""
        return self.tipo == "SAIDA" and not self.estornado and not self.os_arkmeds.strip()


@dataclass
class SaldoItem:
    """Situação do estoque de um item.

    contado=False significa que o item nunca teve um inventário (contagem
    física) registrado: o sistema não sabe quantas peças existem, então não
    há saldo (saldo=None). Depois do primeiro inventário, o saldo é a última
    contagem + entradas - saídas registradas depois dela.
    """
    item_id: int
    contado: bool
    saldo: Optional[float]
    data_inventario: str
    total_entradas: float
    total_saidas: float


@dataclass
class Alteracao:
    id: int
    movimentacao_id: int
    data_hora: str
    usuario: str
    acao: str
    campo: str
    valor_anterior: str
    valor_novo: str
    motivo: str


def normalizar_os(texto: str) -> str:
    """'OS 1051', 'os: 1051', 'O.S. nº 1051' -> '1051'. Outros textos ficam como foram digitados."""
    texto = (texto or "").strip()
    m = re.fullmatch(r"(?i)o\.?\s*s\.?\s*(?:n[º°o]?\.?)?\s*[:#\-]?\s*(\d+)", texto)
    return m.group(1) if m else texto


def _translate_error(exc: sqlite3.OperationalError, db_path: Path) -> Exception:
    msg = str(exc).lower()
    if "locked" in msg or "busy" in msg:
        return BancoBloqueadoError(
            "O arquivo de banco de dados está sendo usado por outro "
            "computador neste momento. Aguarde alguns segundos e tente "
            "novamente."
        )
    if "unable to open database file" in msg or "disk i/o error" in msg or "no such file or directory" in msg:
        return BancoIndisponivelError(
            f"Não foi possível acessar o banco de dados em:\n{db_path}\n\n"
            "Verifique se a pasta compartilhada de rede está disponível "
            "(computador ligado, cabo de rede conectado, unidade mapeada) "
            "e tente novamente. Você também pode ajustar o caminho em "
            "Configurações."
        )
    return exc


@contextmanager
def get_connection(db_path: Path):
    db_path = Path(db_path)
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise BancoIndisponivelError(
            f"Não foi possível acessar a pasta do banco de dados:\n{db_path.parent}\n\n"
            f"Detalhe: {exc}"
        ) from exc

    last_exc: Optional[Exception] = None
    for attempt in range(MAX_RETRIES):
        try:
            conn = sqlite3.connect(str(db_path), timeout=BUSY_TIMEOUT_MS / 1000)
            conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
            conn.execute("PRAGMA journal_mode = DELETE")
            conn.execute("PRAGMA synchronous = FULL")
            conn.execute("PRAGMA foreign_keys = ON")
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
            return
        except sqlite3.OperationalError as exc:
            last_exc = _translate_error(exc, db_path)
            if isinstance(last_exc, BancoBloqueadoError) and attempt < MAX_RETRIES - 1:
                time.sleep(RETRY_BACKOFF_SECONDS)
                continue
            raise last_exc
    if last_exc:
        raise last_exc


SCHEMA = """
CREATE TABLE IF NOT EXISTS itens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    categoria TEXT NOT NULL,
    unidade_medida TEXT NOT NULL,
    estoque_minimo REAL NOT NULL DEFAULT 0,
    ativo INTEGER NOT NULL DEFAULT 1,
    criado_em TEXT NOT NULL
);

"""

SQL_TABELA_MOVIMENTACOES = """
CREATE TABLE IF NOT EXISTS {nome} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT NOT NULL CHECK (tipo IN ('ENTRADA', 'SAIDA', 'INVENTARIO')),
    item_id INTEGER NOT NULL REFERENCES itens(id),
    quantidade REAL NOT NULL CHECK (quantidade >= 0),
    solicitante TEXT NOT NULL,
    setor TEXT NOT NULL DEFAULT '',
    numero_serie TEXT NOT NULL DEFAULT '',
    responsavel_registro TEXT NOT NULL,
    data_hora TEXT NOT NULL,
    observacao TEXT NOT NULL DEFAULT '',
    os_arkmeds TEXT NOT NULL DEFAULT '',
    estornado INTEGER NOT NULL DEFAULT 0,
    estornado_em TEXT NOT NULL DEFAULT '',
    estornado_por TEXT NOT NULL DEFAULT '',
    motivo_estorno TEXT NOT NULL DEFAULT '',
    editado_em TEXT NOT NULL DEFAULT '',
    CHECK (tipo = 'INVENTARIO' OR quantidade > 0)
);
"""

SQL_POS_MIGRACAO = """
CREATE TABLE IF NOT EXISTS movimentacoes_alteracoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    movimentacao_id INTEGER NOT NULL,
    data_hora TEXT NOT NULL,
    usuario TEXT NOT NULL,
    acao TEXT NOT NULL,
    campo TEXT NOT NULL DEFAULT '',
    valor_anterior TEXT NOT NULL DEFAULT '',
    valor_novo TEXT NOT NULL DEFAULT '',
    motivo TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_mov_item ON movimentacoes(item_id);
CREATE INDEX IF NOT EXISTS idx_mov_data ON movimentacoes(data_hora);
CREATE INDEX IF NOT EXISTS idx_alt_mov ON movimentacoes_alteracoes(movimentacao_id);
"""

COLUNAS_ANTIGAS = ("id, tipo, item_id, quantidade, solicitante, setor, numero_serie, "
                   "responsavel_registro, data_hora, observacao")


def _precisa_migrar(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'movimentacoes'"
    ).fetchone()
    return row is not None and "INVENTARIO" not in row[0]


def _fazer_backup(conn: sqlite3.Connection, db_path: Path) -> Path:
    """Cópia de segurança do banco antes da migração, na mesma pasta."""
    carimbo = datetime.now().strftime("%Y%m%d-%H%M%S")
    destino = db_path.with_name(f"{db_path.stem}.backup-antes-v1.2-{carimbo}{db_path.suffix}")
    copia = sqlite3.connect(str(destino))
    try:
        conn.backup(copia)
    finally:
        copia.close()
    return destino


def _migrar_para_v2(conn: sqlite3.Connection, db_path: Path) -> None:
    """Converte um banco da versão 1.0/1.1 para a 1.2, sem perder dados.

    A tabela de movimentações é recriada (o SQLite não permite alterar a
    regra CHECK de uma tabela existente) e os dados são copiados com os
    mesmos números (id). Antes disso, uma cópia de segurança é gravada.
    Também move para o campo novo as OS que estavam anotadas no campo
    Nº Série/Patrimônio (ex.: "OS 1051"), registrando isso no histórico de
    alterações.
    """
    _fazer_backup(conn, db_path)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("BEGIN IMMEDIATE")
    try:
        if not _precisa_migrar(conn):  # outro computador migrou nesse meio-tempo
            conn.execute("ROLLBACK")
            return
        conn.execute(SQL_TABELA_MOVIMENTACOES.format(nome="movimentacoes_v2"))
        conn.execute(
            f"INSERT INTO movimentacoes_v2 ({COLUNAS_ANTIGAS}) "
            f"SELECT {COLUNAS_ANTIGAS} FROM movimentacoes"
        )
        conn.execute("DROP TABLE movimentacoes")
        conn.execute("ALTER TABLE movimentacoes_v2 RENAME TO movimentacoes")
        for stmt in SQL_POS_MIGRACAO.split(";"):
            if stmt.strip():
                conn.execute(stmt)

        agora = datetime.now().isoformat(timespec="seconds")
        rows = conn.execute(
            "SELECT id, numero_serie FROM movimentacoes "
            "WHERE tipo = 'SAIDA' AND os_arkmeds = '' AND numero_serie != ''"
        ).fetchall()
        for row in rows:
            os_num = normalizar_os(row[1])
            # só move quando o texto é claramente uma OS ("OS 1051"); um número
            # solto pode ser um nº de série de verdade e fica onde está.
            if os_num.isdigit() and os_num != row[1].strip():
                conn.execute("UPDATE movimentacoes SET os_arkmeds = ?, numero_serie = '' WHERE id = ?",
                             (os_num, row[0]))
                conn.execute(
                    "INSERT INTO movimentacoes_alteracoes "
                    "(movimentacao_id, data_hora, usuario, acao, campo, valor_anterior, valor_novo, motivo) "
                    "VALUES (?, ?, 'Sistema', 'MIGRACAO', 'os_arkmeds', ?, ?, ?)",
                    (row[0], agora, f"Nº Série: {row[1]}", os_num,
                     "OS movida do campo Nº Série/Patrimônio para o campo OS Arkmeds na atualização para a versão 1.2"),
                )
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def init_db(db_path: Path) -> None:
    db_path = Path(db_path)
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA)
        conn.executescript(SQL_TABELA_MOVIMENTACOES.format(nome="movimentacoes"))
        if _precisa_migrar(conn):
            conn.commit()
            conn.isolation_level = None  # transação controlada manualmente
            try:
                _migrar_para_v2(conn, db_path)
            finally:
                conn.isolation_level = ""
        conn.executescript(SQL_POS_MIGRACAO)
        if conn.execute("PRAGMA user_version").fetchone()[0] < SCHEMA_VERSION:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


# ---------------------------------------------------------------------------
# Itens
# ---------------------------------------------------------------------------

def list_itens(db_path: Path, somente_ativos: bool = False) -> list[Item]:
    query = "SELECT id, nome, categoria, unidade_medida, estoque_minimo, ativo FROM itens"
    if somente_ativos:
        query += " WHERE ativo = 1"
    query += " ORDER BY nome COLLATE NOCASE"
    with get_connection(db_path) as conn:
        rows = conn.execute(query).fetchall()
    return [
        Item(row["id"], row["nome"], row["categoria"], row["unidade_medida"],
             row["estoque_minimo"], bool(row["ativo"]))
        for row in rows
    ]


def add_item(db_path: Path, nome: str, categoria: str, unidade_medida: str,
             estoque_minimo: float) -> int:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO itens (nome, categoria, unidade_medida, estoque_minimo, ativo, criado_em) "
            "VALUES (?, ?, ?, ?, 1, ?)",
            (nome.strip(), categoria.strip(), unidade_medida.strip(), estoque_minimo,
             datetime.now().isoformat(timespec="seconds")),
        )
        return cur.lastrowid


def update_item(db_path: Path, item_id: int, nome: str, categoria: str,
                 unidade_medida: str, estoque_minimo: float) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE itens SET nome = ?, categoria = ?, unidade_medida = ?, estoque_minimo = ? "
            "WHERE id = ?",
            (nome.strip(), categoria.strip(), unidade_medida.strip(), estoque_minimo, item_id),
        )


def set_item_ativo(db_path: Path, item_id: int, ativo: bool) -> None:
    with get_connection(db_path) as conn:
        conn.execute("UPDATE itens SET ativo = ? WHERE id = ?", (1 if ativo else 0, item_id))


# ---------------------------------------------------------------------------
# Movimentações
# ---------------------------------------------------------------------------

_SELECT_MOV = """
    SELECT m.id, m.tipo, m.item_id, i.nome AS item_nome, m.quantidade,
           m.solicitante, m.setor, m.numero_serie, m.responsavel_registro,
           m.data_hora, m.observacao, m.os_arkmeds, m.estornado, m.estornado_em,
           m.estornado_por, m.motivo_estorno, m.editado_em
    FROM movimentacoes m
    JOIN itens i ON i.id = m.item_id
"""


def _row_to_mov(row) -> Movimentacao:
    return Movimentacao(
        row["id"], row["tipo"], row["item_id"], row["item_nome"], row["quantidade"],
        row["solicitante"], row["setor"], row["numero_serie"], row["responsavel_registro"],
        row["data_hora"], row["observacao"], row["os_arkmeds"], bool(row["estornado"]),
        row["estornado_em"], row["estornado_por"], row["motivo_estorno"], row["editado_em"],
    )


def _validar_movimentacao(tipo: str, quantidade: float, os_arkmeds: str) -> None:
    if tipo not in TIPOS_MOVIMENTACAO:
        raise ValueError(f"Tipo de movimentação inválido: {tipo}")
    if tipo == "INVENTARIO":
        if quantidade < 0:
            raise ValueError("A quantidade contada não pode ser negativa.")
    elif quantidade <= 0:
        raise ValueError("A quantidade deve ser maior que zero.")
    if tipo == "SAIDA" and not os_arkmeds.strip():
        raise ValueError("Informe a OS Arkmeds: ela é obrigatória em toda saída.")


def add_movimentacao(db_path: Path, tipo: str, item_id: int, quantidade: float,
                      solicitante: str, setor: str, numero_serie: str,
                      responsavel_registro: str, observacao: str,
                      os_arkmeds: str = "") -> int:
    os_arkmeds = normalizar_os(os_arkmeds) if tipo == "SAIDA" else ""
    _validar_movimentacao(tipo, quantidade, os_arkmeds)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO movimentacoes "
            "(tipo, item_id, quantidade, solicitante, setor, numero_serie, "
            " responsavel_registro, data_hora, observacao, os_arkmeds) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (tipo, item_id, quantidade, solicitante.strip(), setor.strip(),
             numero_serie.strip(), responsavel_registro.strip(),
             datetime.now().isoformat(timespec="seconds"), observacao.strip(),
             os_arkmeds),
        )
        return cur.lastrowid


def get_movimentacao(db_path: Path, mov_id: int) -> Optional[Movimentacao]:
    with get_connection(db_path) as conn:
        row = conn.execute(_SELECT_MOV + " WHERE m.id = ?", (mov_id,)).fetchone()
    return _row_to_mov(row) if row else None


# ---------------------------------------------------------------------------
# Cálculo do estoque
# ---------------------------------------------------------------------------

def _calcular_saldos(movs: Iterable[tuple]) -> dict[int, SaldoItem]:
    """movs: tuplas (id, tipo, item_id, quantidade, data_hora) de movimentações
    NÃO estornadas. Regra: antes do primeiro inventário o item é "não contado"
    (sem saldo). A partir do último inventário, saldo = contagem + entradas -
    saídas registradas depois dele."""
    por_item: dict[int, list[tuple]] = {}
    for mov in movs:
        por_item.setdefault(mov[2], []).append(mov)
    resultado: dict[int, SaldoItem] = {}
    for item_id, lista in por_item.items():
        lista.sort(key=lambda m: (m[4], m[0]))
        entradas = sum(m[3] for m in lista if m[1] == "ENTRADA")
        saidas = sum(m[3] for m in lista if m[1] == "SAIDA")
        indice_inv = None
        for i, m in enumerate(lista):
            if m[1] == "INVENTARIO":
                indice_inv = i
        if indice_inv is None:
            resultado[item_id] = SaldoItem(item_id, False, None, "", entradas, saidas)
            continue
        inv = lista[indice_inv]
        saldo = inv[3]
        for m in lista[indice_inv + 1:]:
            if m[1] == "ENTRADA":
                saldo += m[3]
            elif m[1] == "SAIDA":
                saldo -= m[3]
        resultado[item_id] = SaldoItem(item_id, True, saldo, inv[4], entradas, saidas)
    return resultado


def _movs_para_calculo(conn, item_ids: Optional[Iterable[int]] = None) -> list[tuple]:
    query = ("SELECT id, tipo, item_id, quantidade, data_hora FROM movimentacoes "
             "WHERE estornado = 0")
    params: list = []
    if item_ids is not None:
        ids = list(item_ids)
        query += f" AND item_id IN ({','.join('?' * len(ids))})"
        params += ids
    return [tuple(r) for r in conn.execute(query, params).fetchall()]


def situacao_estoque(db_path: Path) -> dict[int, SaldoItem]:
    """{item_id: SaldoItem} para todos os itens cadastrados."""
    with get_connection(db_path) as conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM itens").fetchall()]
        saldos = _calcular_saldos(_movs_para_calculo(conn))
    for item_id in ids:
        saldos.setdefault(item_id, SaldoItem(item_id, False, None, "", 0, 0))
    return saldos


def estoque_atual(db_path: Path) -> dict[int, Optional[float]]:
    """{item_id: saldo}. Saldo None = item ainda não contado (sem inventário)."""
    return {item_id: s.saldo for item_id, s in situacao_estoque(db_path).items()}


def saldo_item(db_path: Path, item_id: int) -> SaldoItem:
    with get_connection(db_path) as conn:
        saldos = _calcular_saldos(_movs_para_calculo(conn, [item_id]))
    return saldos.get(item_id, SaldoItem(item_id, False, None, "", 0, 0))


def simular_saldos(db_path: Path, mov_id: Optional[int], novo: Optional[dict]) -> dict[int, SaldoItem]:
    """Calcula como ficaria o estoque se a movimentação `mov_id` fosse
    substituída por `novo` (dict com tipo, item_id, quantidade) ou removida
    (novo=None, ex.: estorno). Com mov_id=None, `novo` é uma movimentação
    nova, registrada agora. Retorna só os itens afetados."""
    with get_connection(db_path) as conn:
        original = None
        if mov_id is not None:
            original = conn.execute(
                "SELECT id, tipo, item_id, quantidade, data_hora FROM movimentacoes WHERE id = ?",
                (mov_id,)).fetchone()
        afetados = set()
        if original:
            afetados.add(original["item_id"])
        if novo:
            afetados.add(novo["item_id"])
        movs = [m for m in _movs_para_calculo(conn, afetados) if m[0] != mov_id]
    if novo:
        if original:
            movs.append((original["id"], novo["tipo"], novo["item_id"], novo["quantidade"], original["data_hora"]))
        else:
            movs.append((10**12, novo["tipo"], novo["item_id"], novo["quantidade"],
                         datetime.now().isoformat(timespec="seconds")))
    saldos = _calcular_saldos(movs)
    return {i: saldos.get(i, SaldoItem(i, False, None, "", 0, 0)) for i in afetados}


# ---------------------------------------------------------------------------
# Edição, estorno e registro de alterações
# ---------------------------------------------------------------------------

def _fmt_valor(campo: str, valor, nomes_itens: dict[int, str]) -> str:
    if campo == "item_id":
        return nomes_itens.get(valor, str(valor))
    if campo == "tipo":
        return TIPOS_LABEL.get(valor, str(valor))
    if campo == "quantidade":
        valor = float(valor)
        return str(int(valor)) if valor.is_integer() else str(valor)
    return "" if valor is None else str(valor)


def editar_movimentacao(db_path: Path, mov_id: int, usuario: str, motivo: str,
                        novos_valores: dict) -> list[str]:
    """Altera uma movimentação já registrada e grava cada mudança no
    registro de alterações. Retorna a lista de campos alterados."""
    usuario = usuario.strip()
    if not usuario:
        raise ValueError("Informe quem está fazendo a alteração.")
    desconhecidos = set(novos_valores) - set(CAMPOS_EDITAVEIS)
    if desconhecidos:
        raise ValueError(f"Campos não editáveis: {', '.join(sorted(desconhecidos))}")

    atual = get_movimentacao(db_path, mov_id)
    if atual is None:
        raise ValueError("Lançamento não encontrado (pode ter sido removido).")
    if atual.estornado:
        raise ValueError("Este lançamento foi estornado e não pode mais ser alterado.")

    valores = {campo: getattr(atual, campo) for campo in CAMPOS_EDITAVEIS}
    for campo, valor in novos_valores.items():
        valores[campo] = valor.strip() if isinstance(valor, str) else valor
    if (atual.tipo == "INVENTARIO") != (valores["tipo"] == "INVENTARIO"):
        raise ValueError("Um inventário não pode virar entrada/saída (nem o contrário). "
                         "Estorne o lançamento e registre de novo.")
    valores["os_arkmeds"] = normalizar_os(valores["os_arkmeds"]) if valores["tipo"] == "SAIDA" else ""
    valores["quantidade"] = float(valores["quantidade"])
    _validar_movimentacao(valores["tipo"], valores["quantidade"], valores["os_arkmeds"])

    mudancas = [c for c in CAMPOS_EDITAVEIS if valores[c] != getattr(atual, c)]
    if not mudancas:
        return []

    nomes_itens = {i.id: i.nome for i in list_itens(db_path)}
    agora = datetime.now().isoformat(timespec="seconds")
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE movimentacoes SET " + ", ".join(f"{c} = ?" for c in mudancas) +
            ", editado_em = ? WHERE id = ? AND estornado = 0",
            [valores[c] for c in mudancas] + [agora, mov_id],
        )
        for campo in mudancas:
            conn.execute(
                "INSERT INTO movimentacoes_alteracoes "
                "(movimentacao_id, data_hora, usuario, acao, campo, valor_anterior, valor_novo, motivo) "
                "VALUES (?, ?, ?, 'EDICAO', ?, ?, ?, ?)",
                (mov_id, agora, usuario, campo,
                 _fmt_valor(campo, getattr(atual, campo), nomes_itens),
                 _fmt_valor(campo, valores[campo], nomes_itens), motivo.strip()),
            )
    return mudancas


def estornar_movimentacao(db_path: Path, mov_id: int, usuario: str, motivo: str) -> None:
    """Cancela um lançamento sem apagá-lo: ele continua no histórico, marcado
    como estornado, e deixa de contar no estoque e nos indicadores."""
    usuario, motivo = usuario.strip(), motivo.strip()
    if not usuario:
        raise ValueError("Informe quem está fazendo o estorno.")
    if not motivo:
        raise ValueError("Informe o motivo do estorno.")
    agora = datetime.now().isoformat(timespec="seconds")
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE movimentacoes SET estornado = 1, estornado_em = ?, estornado_por = ?, "
            "motivo_estorno = ? WHERE id = ? AND estornado = 0",
            (agora, usuario, motivo, mov_id),
        )
        if cur.rowcount == 0:
            raise ValueError("Lançamento não encontrado ou já estornado.")
        conn.execute(
            "INSERT INTO movimentacoes_alteracoes "
            "(movimentacao_id, data_hora, usuario, acao, campo, valor_anterior, valor_novo, motivo) "
            "VALUES (?, ?, ?, 'ESTORNO', '', '', '', ?)",
            (mov_id, agora, usuario, motivo),
        )


def list_alteracoes(db_path: Path, mov_id: int) -> list[Alteracao]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, movimentacao_id, data_hora, usuario, acao, campo, valor_anterior, "
            "valor_novo, motivo FROM movimentacoes_alteracoes WHERE movimentacao_id = ? "
            "ORDER BY data_hora, id", (mov_id,)).fetchall()
    return [Alteracao(*tuple(r)) for r in rows]


# ---------------------------------------------------------------------------
# Consulta do histórico
# ---------------------------------------------------------------------------

def list_movimentacoes(db_path: Path, item_id: Optional[int] = None,
                        tipo: Optional[str] = None,
                        data_inicio: Optional[str] = None,
                        data_fim: Optional[str] = None,
                        solicitante: Optional[str] = None,
                        os_arkmeds: Optional[str] = None,
                        somente_sem_os: bool = False,
                        incluir_estornados: bool = True) -> list[Movimentacao]:
    query = _SELECT_MOV + " WHERE 1 = 1"
    params: list = []
    if item_id:
        query += " AND m.item_id = ?"
        params.append(item_id)
    if tipo:
        query += " AND m.tipo = ?"
        params.append(tipo)
    if data_inicio:
        query += " AND m.data_hora >= ?"
        params.append(data_inicio)
    if data_fim:
        query += " AND m.data_hora <= ?"
        params.append(data_fim)
    if solicitante:
        query += " AND m.solicitante LIKE ?"
        params.append(f"%{solicitante}%")
    if os_arkmeds:
        query += " AND m.os_arkmeds LIKE ?"
        params.append(f"%{normalizar_os(os_arkmeds)}%")
    if somente_sem_os:
        query += " AND m.tipo = 'SAIDA' AND m.estornado = 0 AND TRIM(m.os_arkmeds) = ''"
    if not incluir_estornados:
        query += " AND m.estornado = 0"
    query += " ORDER BY m.data_hora DESC, m.id DESC"

    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_mov(row) for row in rows]


def contar_saidas_sem_os(db_path: Path) -> int:
    with get_connection(db_path) as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM movimentacoes "
            "WHERE tipo = 'SAIDA' AND estornado = 0 AND TRIM(os_arkmeds) = ''").fetchone()[0]


def list_distinct_values(db_path: Path, coluna: str) -> list[str]:
    assert coluna in ("solicitante", "responsavel_registro", "setor")
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT DISTINCT {coluna} FROM movimentacoes "
            f"WHERE {coluna} != '' ORDER BY {coluna} COLLATE NOCASE"
        ).fetchall()
    return [row[0] for row in rows]


def _merge_com_usados(db_path: Path, coluna: str, presets: list[str]) -> list[str]:
    assert coluna in ("categoria", "unidade_medida")
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT DISTINCT {coluna} FROM itens "
            f"WHERE {coluna} != '' ORDER BY {coluna} COLLATE NOCASE"
        ).fetchall()
    usados = [row[0] for row in rows]
    vistos = set()
    resultado = []
    for valor in presets + usados:
        chave = valor.strip().lower()
        if chave not in vistos:
            vistos.add(chave)
            resultado.append(valor)
    return resultado


def list_categorias_sugeridas(db_path: Path) -> list[str]:
    """Categorias pré-definidas + categorias novas que o usuário já cadastrou."""
    return _merge_com_usados(db_path, "categoria", CATEGORIAS_PADRAO)


def list_unidades_sugeridas(db_path: Path) -> list[str]:
    """Unidades pré-definidas + unidades novas que o usuário já cadastrou."""
    return _merge_com_usados(db_path, "unidade_medida", UNIDADES_PADRAO)


# ---------------------------------------------------------------------------
# Indicadores (Dashboard)
# ---------------------------------------------------------------------------

def _filtro_periodo_sql(dias: Optional[int]) -> tuple[str, list]:
    if not dias:
        return "", []
    limite = (datetime.now() - timedelta(days=dias)).isoformat(timespec="seconds")
    return " AND m.data_hora >= ?", [limite]


def contar_itens_abaixo_minimo(db_path: Path) -> int:
    """Só considera itens já contados (com inventário): de um item não contado
    o sistema não sabe o saldo, então não dá para comparar com o mínimo."""
    saldos = situacao_estoque(db_path)
    itens = list_itens(db_path, somente_ativos=True)
    return sum(1 for item in itens
               if saldos[item.id].contado and saldos[item.id].saldo < item.estoque_minimo)


def contar_itens_nao_contados(db_path: Path) -> int:
    saldos = situacao_estoque(db_path)
    return sum(1 for item in list_itens(db_path, somente_ativos=True) if not saldos[item.id].contado)


def totais_por_tipo(db_path: Path, dias: Optional[int] = None) -> dict[str, float]:
    """Soma de quantidade por tipo (ENTRADA/SAIDA) no período informado (ou todo o histórico, se None)."""
    condicao, params = _filtro_periodo_sql(dias)
    query = f"""
        SELECT m.tipo, COALESCE(SUM(m.quantidade), 0) AS total
        FROM movimentacoes m
        WHERE m.estornado = 0 AND m.tipo IN ('ENTRADA', 'SAIDA') {condicao}
        GROUP BY m.tipo
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    totais = {"ENTRADA": 0.0, "SAIDA": 0.0}
    for row in rows:
        totais[row["tipo"]] = row["total"]
    return totais


def top_itens_saida(db_path: Path, dias: Optional[int] = None, limite: int = 5) -> list[tuple[str, float]]:
    """Itens com maior quantidade de saída no período, do maior para o menor."""
    condicao, params = _filtro_periodo_sql(dias)
    query = f"""
        SELECT i.nome AS item_nome, COALESCE(SUM(m.quantidade), 0) AS total
        FROM movimentacoes m
        JOIN itens i ON i.id = m.item_id
        WHERE m.tipo = 'SAIDA' AND m.estornado = 0 {condicao}
        GROUP BY m.item_id
        ORDER BY total DESC
        LIMIT ?
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(query, params + [limite]).fetchall()
    return [(row["item_nome"], row["total"]) for row in rows]


def consumo_por_setor(db_path: Path, dias: Optional[int] = None, limite: int = 8) -> list[tuple[str, float]]:
    """Total de saída agrupado por setor de destino, do maior para o menor."""
    condicao, params = _filtro_periodo_sql(dias)
    query = f"""
        SELECT COALESCE(NULLIF(m.setor, ''), '(não informado)') AS setor,
               COALESCE(SUM(m.quantidade), 0) AS total
        FROM movimentacoes m
        WHERE m.tipo = 'SAIDA' AND m.estornado = 0 {condicao}
        GROUP BY setor
        ORDER BY total DESC
        LIMIT ?
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(query, params + [limite]).fetchall()
    return [(row["setor"], row["total"]) for row in rows]
