"""Teste funcional de ponta a ponta, exercitando a interface real (Tkinter)
como um usuário faria: cadastrar item, registrar entrada/saída, conferir
estoque e histórico, e exportar CSV.

Executar com um display (real ou Xvfb):
    xvfb-run -a python3 -m pytest tests/test_app_flow.py -v
"""
import sys
import tkinter as tk
import tkinter.messagebox as messagebox
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# As telas usam tkinter.messagebox para avisos/confirmações. Em um teste
# automatizado não há usuário para clicar nesses popups (o que travaria a
# execução), então eles são substituídos por versões que não bloqueiam.
messagebox.showinfo = lambda *a, **k: None
messagebox.showwarning = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: print("ERRO (messagebox):", a, k)
PERGUNTAS = []  # títulos das perguntas sim/não exibidas (askyesno)
RESPOSTA_PERGUNTA = [True]


def _askyesno(titulo, *a, **k):
    PERGUNTAS.append(titulo)
    return RESPOSTA_PERGUNTA[0]


messagebox.askyesno = _askyesno

from app import db
from app.ui.context import AppContext
from app.ui.dashboard_tab import DashboardTab
from app.ui.estoque_tab import EstoqueTab
from app.ui.historico_tab import HistoricoTab
from app.ui.itens_tab import ItensTab
from app.ui.movimentacao_tab import MovimentacaoTab


class TestFluxoCompleto(unittest.TestCase):
    def setUp(self):
        import shutil
        self.tmp_dir = Path("/tmp/test_gases_" + self.id().split(".")[-1])
        shutil.rmtree(self.tmp_dir, ignore_errors=True)
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.tmp_dir / "teste.db"
        db.init_db(self.db_path)
        self.root = tk.Tk()
        self.ctx = AppContext(self.db_path)
        PERGUNTAS.clear()
        RESPOSTA_PERGUNTA[0] = True

    def tearDown(self):
        self.root.destroy()

    def test_cadastrar_item(self):
        aba = ItensTab(self.root, self.ctx)
        aba.var_nome.set("Fluxômetro de Parede 15L")
        aba.var_categoria.set("Fluxômetro")
        aba.var_unidade.set("unidade")
        aba.var_minimo.set("5")
        aba._salvar_novo()

        itens = db.list_itens(self.db_path)
        self.assertEqual(len(itens), 1)
        self.assertEqual(itens[0].nome, "Fluxômetro de Parede 15L")
        self.assertEqual(itens[0].estoque_minimo, 5)

    def test_registrar_entrada_e_saida_atualiza_estoque(self):
        item_id = db.add_item(self.db_path, "Manômetro O2", "Manômetro", "unidade", 3)
        self.ctx.notify_data_changed()

        mov_tab = MovimentacaoTab(self.root, self.ctx)
        mov_tab.var_tipo.set("INVENTARIO")
        mov_tab.combo_item.current(0)
        mov_tab.var_quantidade.set("0")
        mov_tab.var_solicitante.set("Maria Silva")
        mov_tab.var_responsavel.set("Maria Silva")
        mov_tab._registrar()
        self.assertEqual(db.estoque_atual(self.db_path)[item_id], 0)

        mov_tab.var_tipo.set("ENTRADA")
        mov_tab.combo_item.current(0)
        mov_tab.var_quantidade.set("10")
        mov_tab.var_solicitante.set("Almoxarifado Central")
        mov_tab.var_setor.set("Fornecedor XPTO")
        mov_tab.var_responsavel.set("Maria Silva")
        mov_tab._registrar()

        saldo = db.estoque_atual(self.db_path)[item_id]
        self.assertEqual(saldo, 10)

        mov_tab.var_tipo.set("SAIDA")
        mov_tab.combo_item.current(0)
        mov_tab.var_quantidade.set("4")
        mov_tab.var_solicitante.set("Enfermeiro João")
        mov_tab.var_setor.set("UTI Adulto")
        mov_tab.var_responsavel.set("Maria Silva")
        mov_tab.var_os.set("OS 2040")
        mov_tab._registrar()

        saldo = db.estoque_atual(self.db_path)[item_id]
        self.assertEqual(saldo, 6)
        self.assertEqual(PERGUNTAS, [])  # havia saldo suficiente: nenhum aviso

        movs = db.list_movimentacoes(self.db_path, item_id=item_id)
        self.assertEqual(len(movs), 3)
        self.assertEqual(movs[0].os_arkmeds, "2040")  # "OS 2040" é guardado só como número

    def test_estoque_abaixo_do_minimo_destacado(self):
        item_id = db.add_item(self.db_path, "Regulador de Cilindro", "Regulador de Cilindro", "unidade", 5)
        db.add_movimentacao(self.db_path, "INVENTARIO", item_id, 2, "Fulano", "",
                             "", "Maria Silva", "")
        self.ctx.notify_data_changed()

        estoque_tab = EstoqueTab(self.root, self.ctx)
        valores = estoque_tab.tree.item(estoque_tab.tree.get_children()[0])["values"]
        status = valores[-1]
        self.assertEqual(status, "ABAIXO DO MÍNIMO")
        tags = estoque_tab.tree.item(estoque_tab.tree.get_children()[0])["tags"]
        self.assertIn("abaixo_minimo", tags)

    def test_historico_com_filtros_e_exportacao_csv(self):
        item_id = db.add_item(self.db_path, "Cilindro de O2", "Cilindro", "unidade", 2)
        db.add_movimentacao(self.db_path, "ENTRADA", item_id, 20, "Fornecedor A", "Depósito Central",
                             "SN-001", "Maria Silva", "Compra mensal")
        db.add_movimentacao(self.db_path, "SAIDA", item_id, 3, "Téc. Carlos", "Pronto Socorro",
                             "", "Maria Silva", "Uso emergencial", os_arkmeds="777")
        self.ctx.notify_data_changed()

        hist_tab = HistoricoTab(self.root, self.ctx)
        hist_tab._filtrar()
        self.assertEqual(len(hist_tab._resultados), 2)

        hist_tab.var_tipo.set("Saída")
        hist_tab._filtrar()
        self.assertEqual(len(hist_tab._resultados), 1)
        self.assertEqual(hist_tab._resultados[0].setor, "Pronto Socorro")

        from app import export
        destino_csv = self.tmp_dir / "export.csv"
        export.export_csv(hist_tab._resultados, destino_csv)
        self.assertTrue(destino_csv.exists())
        conteudo = destino_csv.read_text(encoding="utf-8-sig")
        self.assertIn("Pronto Socorro", conteudo)

        destino_xlsx = self.tmp_dir / "export.xlsx"
        export.export_xlsx(hist_tab._resultados, destino_xlsx)
        self.assertTrue(destino_xlsx.exists())

    def test_historico_atualiza_sozinho_quando_movimentacao_e_criada_em_outra_aba(self):
        item_id = db.add_item(self.db_path, "Valvula de Fluxo", "Válvula", "unidade", 1)
        self.ctx.notify_data_changed()

        hist_tab = HistoricoTab(self.root, self.ctx)
        self.assertEqual(len(hist_tab._resultados), 0)

        mov_tab = MovimentacaoTab(self.root, self.ctx)
        mov_tab.var_tipo.set("ENTRADA")
        mov_tab.combo_item.current(0)
        mov_tab.var_quantidade.set("7")
        mov_tab.var_solicitante.set("Fulano")
        mov_tab.var_setor.set("Depósito")
        mov_tab.var_responsavel.set("Maria Silva")
        mov_tab._registrar()

        self.assertEqual(len(hist_tab._resultados), 1)
        self.assertEqual(hist_tab._resultados[0].item_id, item_id)

    def test_categoria_e_unidade_customizadas_viram_sugestao(self):
        aba = ItensTab(self.root, self.ctx)
        self.assertNotIn("Nebulizador", aba.combo_categoria["values"])
        self.assertNotIn("caixa", aba.combo_unidade["values"])

        aba.var_nome.set("Nebulizador Portatil")
        aba.var_categoria.set("Nebulizador")
        aba.var_unidade.set("caixa")
        aba.var_minimo.set("1")
        aba._salvar_novo()

        # a mesma aba já deve sugerir os novos valores digitados
        self.assertIn("Nebulizador", aba.combo_categoria["values"])
        self.assertIn("caixa", aba.combo_unidade["values"])

        # uma aba nova (outro computador/outra sessão) também deve ver a sugestão
        outra_aba = ItensTab(self.root, self.ctx)
        self.assertIn("Nebulizador", outra_aba.combo_categoria["values"])
        self.assertIn("caixa", outra_aba.combo_unidade["values"])

    def test_dashboard_calcula_indicadores_corretamente(self):
        item_a = db.add_item(self.db_path, "Regulador A", "Regulador de Cilindro", "unidade", 10)
        item_b = db.add_item(self.db_path, "Regulador B", "Regulador de Cilindro", "unidade", 1)
        db.add_movimentacao(self.db_path, "INVENTARIO", item_a, 0, "Maria Silva", "",
                             "", "Maria Silva", "")
        db.add_movimentacao(self.db_path, "ENTRADA", item_a, 5, "Fornecedor", "Deposito",
                             "", "Maria Silva", "")
        db.add_movimentacao(self.db_path, "ENTRADA", item_b, 20, "Fornecedor", "Deposito",
                             "", "Maria Silva", "")
        db.add_movimentacao(self.db_path, "SAIDA", item_b, 3, "Enfermeiro", "UTI",
                             "", "Maria Silva", "", os_arkmeds="1")
        db.add_movimentacao(self.db_path, "SAIDA", item_b, 2, "Enfermeiro", "Pronto Socorro",
                             "", "Maria Silva", "", os_arkmeds="2")
        self.ctx.notify_data_changed()

        # item_a: contado, saldo 5 < minimo 10 -> abaixo do minimo.
        # item_b: nunca contado -> nao entra na conta do minimo
        self.assertEqual(db.contar_itens_abaixo_minimo(self.db_path), 1)

        totais = db.totais_por_tipo(self.db_path)
        self.assertEqual(totais["ENTRADA"], 25)
        self.assertEqual(totais["SAIDA"], 5)

        top_itens = db.top_itens_saida(self.db_path)
        self.assertEqual(top_itens[0], ("Regulador B", 5))

        consumo = db.consumo_por_setor(self.db_path)
        self.assertIn(("UTI", 3), consumo)
        self.assertIn(("Pronto Socorro", 2), consumo)

        self.assertEqual(db.contar_itens_nao_contados(self.db_path), 1)

        dashboard = DashboardTab(self.root, self.ctx)
        self.assertIn("1 item", dashboard.label_kpi.cget("text"))
        self.assertIn("1 item(ns) ainda não contado", dashboard.label_kpi.cget("text"))

    def test_desativar_item_some_do_combo_de_movimentacao(self):
        item_id = db.add_item(self.db_path, "Item Antigo", "Outro", "unidade", 0)
        self.ctx.notify_data_changed()
        mov_tab = MovimentacaoTab(self.root, self.ctx)
        self.assertEqual(len(mov_tab._itens_ativos), 1)

        db.set_item_ativo(self.db_path, item_id, False)
        self.ctx.notify_data_changed()
        self.assertEqual(len(mov_tab._itens_ativos), 0)

    # ------------------------------------------------------------------
    # Versão 1.2: OS Arkmeds, itens não contados/inventário, edição, estorno
    # ------------------------------------------------------------------

    def _preencher_saida(self, mov_tab, qtd, os_arkmeds="1051"):
        mov_tab.var_tipo.set("SAIDA")
        mov_tab._atualizar_rotulo_setor()
        mov_tab.combo_item.current(0)
        mov_tab.var_quantidade.set(str(qtd))
        mov_tab.var_solicitante.set("Agleilson")
        mov_tab.var_setor.set("UTI")
        mov_tab.var_responsavel.set("Maria Silva")
        mov_tab.var_os.set(os_arkmeds)

    def test_saida_exige_os_arkmeds(self):
        item_id = db.add_item(self.db_path, "Tomada Dupla O2", "Oxigênio", "unidade", 1)
        self.ctx.notify_data_changed()
        mov_tab = MovimentacaoTab(self.root, self.ctx)
        self._preencher_saida(mov_tab, 1, os_arkmeds="")
        mov_tab._registrar()
        self.assertEqual(db.list_movimentacoes(self.db_path), [])
        with self.assertRaises(ValueError):
            db.add_movimentacao(self.db_path, "SAIDA", item_id, 1, "X", "UTI", "", "Maria", "")
        # campo OS só aparece para saída
        mov_tab.var_tipo.set("ENTRADA")
        mov_tab._atualizar_rotulo_setor()
        self.assertFalse(mov_tab.entry_os.winfo_manager())
        mov_tab.var_tipo.set("SAIDA")
        mov_tab._atualizar_rotulo_setor()
        self.assertEqual(mov_tab.entry_os.winfo_manager(), "grid")

    def test_item_nao_contado_aceita_saida_sem_aviso_e_nao_fica_negativo(self):
        item_id = db.add_item(self.db_path, "Tomada Dupla O2", "Oxigênio", "unidade", 10)
        self.ctx.notify_data_changed()
        mov_tab = MovimentacaoTab(self.root, self.ctx)
        self._preencher_saida(mov_tab, 3)
        mov_tab._registrar()
        self.assertEqual(PERGUNTAS, [])
        self.assertEqual(len(db.list_movimentacoes(self.db_path)), 1)
        self.assertIsNone(db.estoque_atual(self.db_path)[item_id])

        estoque_tab = EstoqueTab(self.root, self.ctx)
        valores = estoque_tab.tree.item(str(item_id))["values"]
        self.assertEqual(valores[3], "Não contado")
        self.assertIn("já saíram 3", valores[-1])
        self.assertIn("nao_contado", estoque_tab.tree.item(str(item_id))["tags"])
        self.assertEqual(db.contar_itens_abaixo_minimo(self.db_path), 0)

    def test_inventario_vira_ponto_de_partida_do_saldo(self):
        item_id = db.add_item(self.db_path, "Válvula O2", "Oxigênio", "unidade", 2)
        db.add_movimentacao(self.db_path, "SAIDA", item_id, 2, "A", "UTI", "", "Maria", "", os_arkmeds="1")
        db.add_movimentacao(self.db_path, "INVENTARIO", item_id, 7, "Maria", "", "", "Maria", "")
        db.add_movimentacao(self.db_path, "SAIDA", item_id, 2, "A", "UTI", "", "Maria", "", os_arkmeds="2")
        db.add_movimentacao(self.db_path, "ENTRADA", item_id, 1, "Forn", "", "", "Maria", "")
        situacao = db.saldo_item(self.db_path, item_id)
        self.assertTrue(situacao.contado)
        self.assertEqual(situacao.saldo, 6)  # 7 contados - 2 + 1; a saída anterior à contagem não conta
        # novo inventário substitui o anterior
        db.add_movimentacao(self.db_path, "INVENTARIO", item_id, 4, "Maria", "", "", "Maria", "")
        self.assertEqual(db.saldo_item(self.db_path, item_id).saldo, 4)

    def test_saida_maior_que_saldo_contado_avisa(self):
        item_id = db.add_item(self.db_path, "Regulador N2", "Nitrogênio", "unidade", 1)
        db.add_movimentacao(self.db_path, "INVENTARIO", item_id, 2, "Maria", "", "", "Maria", "")
        self.ctx.notify_data_changed()
        mov_tab = MovimentacaoTab(self.root, self.ctx)
        RESPOSTA_PERGUNTA[0] = False  # usuário desiste
        self._preencher_saida(mov_tab, 3)
        mov_tab._registrar()
        self.assertEqual(PERGUNTAS, ["Saldo insuficiente"])
        self.assertEqual(db.saldo_item(self.db_path, item_id).saldo, 2)
        RESPOSTA_PERGUNTA[0] = True  # usuário confirma
        self._preencher_saida(mov_tab, 3)
        mov_tab._registrar()
        self.assertEqual(db.saldo_item(self.db_path, item_id).saldo, -1)
        estoque_tab = EstoqueTab(self.root, self.ctx)
        self.assertIn("VERIFICAR", estoque_tab.tree.item(str(item_id))["values"][-1])

    def test_editar_lancamento_para_incluir_os_registra_alteracao(self):
        item_id = db.add_item(self.db_path, "Fluxômetro O2", "Oxigênio", "unidade", 1)
        # saída antiga (versão 1.1) sem OS
        with db.get_connection(self.db_path) as conn:
            conn.execute("INSERT INTO movimentacoes (tipo, item_id, quantidade, solicitante, setor, "
                         "numero_serie, responsavel_registro, data_hora, observacao) "
                         "VALUES ('SAIDA', ?, 2, 'Agleilson', 'UTI', '', 'Maria', '2026-11-01T10:00:00', '')",
                         (item_id,))
        self.ctx.notify_data_changed()
        hist_tab = HistoricoTab(self.root, self.ctx)
        self.assertEqual(db.contar_saidas_sem_os(self.db_path), 1)
        mov_id = hist_tab._resultados[0].id
        self.assertIn("sem_os", hist_tab.tree.item(str(mov_id))["tags"])
        self.assertEqual(hist_tab.tree.item(str(mov_id))["values"][5], "PENDENTE")

        hist_tab.var_tipo.set("Saídas sem OS")
        hist_tab._filtrar()
        self.assertEqual(len(hist_tab._resultados), 1)

        hist_tab.tree.selection_set(str(mov_id))
        dialogo = hist_tab._editar_selecionado()
        self.assertEqual(dialogo.var_tipo.get(), "Saída")

        dialogo.var_os.set("")
        dialogo.var_usuario.set("Gerson")
        self.assertFalse(dialogo._salvar())  # OS obrigatória também na edição

        dialogo.var_os.set("1051")
        dialogo.var_usuario.set("")
        self.assertFalse(dialogo._salvar())  # precisa informar quem alterou

        dialogo.var_usuario.set("Gerson")
        dialogo.var_motivo.set("Esqueci a OS")
        self.assertTrue(dialogo._salvar())

        mov = db.get_movimentacao(self.db_path, mov_id)
        self.assertEqual(mov.os_arkmeds, "1051")
        self.assertEqual(mov.data_hora, "2026-11-01T10:00:00")  # data/hora não muda
        self.assertTrue(mov.editado_em)
        alteracoes = db.list_alteracoes(self.db_path, mov_id)
        self.assertEqual(len(alteracoes), 1)
        self.assertEqual((alteracoes[0].campo, alteracoes[0].valor_anterior, alteracoes[0].valor_novo,
                          alteracoes[0].usuario, alteracoes[0].motivo),
                         ("os_arkmeds", "", "1051", "Gerson", "Esqueci a OS"))
        self.assertEqual(db.contar_saidas_sem_os(self.db_path), 0)
        self.assertEqual(len(hist_tab._resultados), 0)  # filtro "sem OS" atualizou sozinho

    def test_editar_quantidade_revalida_saldo(self):
        item_id = db.add_item(self.db_path, "Niple", "Rede de Gases", "unidade", 0)
        db.add_movimentacao(self.db_path, "INVENTARIO", item_id, 5, "Maria", "", "", "Maria", "")
        mov_id = db.add_movimentacao(self.db_path, "SAIDA", item_id, 1, "A", "UTI", "", "Maria", "", os_arkmeds="9")
        self.ctx.notify_data_changed()
        hist_tab = HistoricoTab(self.root, self.ctx)
        hist_tab.tree.selection_set(str(mov_id))
        dialogo = hist_tab._editar_selecionado()
        dialogo.var_quantidade.set("8")
        dialogo.var_usuario.set("Gerson")
        RESPOSTA_PERGUNTA[0] = False
        self.assertFalse(dialogo._salvar())
        self.assertEqual(PERGUNTAS, ["Saldo ficaria negativo"])
        self.assertEqual(db.saldo_item(self.db_path, item_id).saldo, 4)
        dialogo.var_quantidade.set("3")
        self.assertTrue(dialogo._salvar())
        self.assertEqual(db.saldo_item(self.db_path, item_id).saldo, 2)
        alt = db.list_alteracoes(self.db_path, mov_id)
        self.assertEqual([(a.campo, a.valor_anterior, a.valor_novo) for a in alt], [("quantidade", "1", "3")])

    def test_estorno_mantem_no_historico_e_tira_do_estoque(self):
        item_id = db.add_item(self.db_path, "Extensão", "Oxigênio", "metro", 0)
        db.add_movimentacao(self.db_path, "INVENTARIO", item_id, 10, "Maria", "", "", "Maria", "")
        mov_id = db.add_movimentacao(self.db_path, "SAIDA", item_id, 4, "A", "UTI", "", "Maria", "", os_arkmeds="5")
        self.ctx.notify_data_changed()
        self.assertEqual(db.saldo_item(self.db_path, item_id).saldo, 6)

        hist_tab = HistoricoTab(self.root, self.ctx)
        hist_tab.tree.selection_set(str(mov_id))
        dialogo = hist_tab._estornar_selecionado()
        dialogo.var_usuario.set("Gerson")
        self.assertFalse(dialogo._confirmar())  # motivo obrigatório
        dialogo.var_motivo.set("Lançado em duplicidade")
        self.assertTrue(dialogo._confirmar())

        self.assertEqual(db.saldo_item(self.db_path, item_id).saldo, 10)
        self.assertEqual(db.totais_por_tipo(self.db_path)["SAIDA"], 0)
        mov = db.get_movimentacao(self.db_path, mov_id)
        self.assertTrue(mov.estornado)
        self.assertEqual(mov.estornado_por, "Gerson")
        self.assertIn("ESTORNADO", hist_tab.tree.item(str(mov_id))["values"][2])
        self.assertIn("estornado", hist_tab.tree.item(str(mov_id))["tags"])
        with self.assertRaises(ValueError):
            db.editar_movimentacao(self.db_path, mov_id, "Gerson", "", {"os_arkmeds": "6"})
        hist_tab.tree.selection_set(str(mov_id))
        self.assertIsNone(hist_tab._editar_selecionado())
        hist_tab.var_mostrar_estornados.set(False)
        hist_tab._filtrar()
        self.assertEqual([m.id for m in hist_tab._resultados if m.id == mov_id], [])

        from app import export
        destino = self.tmp_dir / "export.csv"
        export.export_csv(db.list_movimentacoes(self.db_path), destino)
        conteudo = destino.read_text(encoding="utf-8-sig")
        self.assertIn("OS Arkmeds", conteudo)
        self.assertIn("Estornado", conteudo)
        self.assertIn("Lançado em duplicidade", conteudo)

    def test_botao_inventario_do_estoque_abre_formulario_preenchido(self):
        from app.ui.main_window import MainWindow
        db.add_item(self.db_path, "Item A", "Outro", "unidade", 0)
        item_b = db.add_item(self.db_path, "Item B", "Outro", "unidade", 0)
        janela = MainWindow(self.root, self.db_path)
        janela.estoque_tab.tree.selection_set(str(item_b))
        janela.estoque_tab._inventariar_selecionado()
        mov_tab = janela.movimentacao_tab
        self.assertEqual(mov_tab.var_tipo.get(), "INVENTARIO")
        self.assertEqual(mov_tab._item_selecionado().id, item_b)
        self.assertIn("ainda não contado", mov_tab.label_saldo_item.cget("text"))

    def test_migracao_de_banco_da_versao_anterior(self):
        import sqlite3
        antigo = self.tmp_dir / "antigo.db"
        conn = sqlite3.connect(antigo)
        conn.executescript("""
            CREATE TABLE itens (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL,
                categoria TEXT NOT NULL, unidade_medida TEXT NOT NULL,
                estoque_minimo REAL NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1,
                criado_em TEXT NOT NULL);
            CREATE TABLE movimentacoes (id INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo TEXT NOT NULL CHECK (tipo IN ('ENTRADA', 'SAIDA')),
                item_id INTEGER NOT NULL REFERENCES itens(id),
                quantidade REAL NOT NULL CHECK (quantidade > 0), solicitante TEXT NOT NULL,
                setor TEXT NOT NULL DEFAULT '', numero_serie TEXT NOT NULL DEFAULT '',
                responsavel_registro TEXT NOT NULL, data_hora TEXT NOT NULL,
                observacao TEXT NOT NULL DEFAULT '');
            INSERT INTO itens VALUES (1, 'Tomada Dupla O2', 'Oxigênio', 'unidade', 10, 1, '2026-11-01T08:00:00');
            INSERT INTO movimentacoes VALUES (1, 'SAIDA', 1, 3, 'Agleilson', 'UTI', '', 'Gerson', '2026-11-02T09:00:00', 'Agleilson levou');
            INSERT INTO movimentacoes VALUES (5, 'SAIDA', 1, 1, 'José', 'CC', 'OS 1051', 'Gerson', '2026-11-03T09:00:00', '');
            INSERT INTO movimentacoes VALUES (7, 'SAIDA', 1, 1, 'José', 'CC', 'PAT-123', 'Gerson', '2026-11-04T09:00:00', '');
        """)
        conn.close()

        db.init_db(antigo)
        db.init_db(antigo)  # rodar de novo não pode estragar nada

        backups = list(self.tmp_dir.glob("antigo.backup-antes-v1.2-*.db"))
        self.assertEqual(len(backups), 1)
        movs = {m.id: m for m in db.list_movimentacoes(antigo)}
        self.assertEqual(sorted(movs), [1, 5, 7])  # mesmos números
        self.assertEqual(movs[1].observacao, "Agleilson levou")
        self.assertEqual((movs[5].os_arkmeds, movs[5].numero_serie), ("1051", ""))
        self.assertEqual((movs[7].os_arkmeds, movs[7].numero_serie), ("", "PAT-123"))
        self.assertEqual(db.list_alteracoes(antigo, 5)[0].acao, "MIGRACAO")
        self.assertIsNone(db.estoque_atual(antigo)[1])  # antes mostrava -5; agora "não contado"
        novo_id = db.add_movimentacao(antigo, "INVENTARIO", 1, 4, "Gerson", "", "", "Gerson", "")
        self.assertGreater(novo_id, 7)
        self.assertEqual(db.saldo_item(antigo, 1).saldo, 4)
        with sqlite3.connect(antigo) as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], db.SCHEMA_VERSION)


if __name__ == "__main__":
    unittest.main()
