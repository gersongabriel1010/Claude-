"""Aba de histórico de movimentações, com filtros e exportação."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from app import db, export
from app.ui.context import AppContext
from app.ui.editar_dialog import EditarMovimentacaoDialog, EstornarMovimentacaoDialog

TIPO_FILTRO = {"Entrada": "ENTRADA", "Saída": "SAIDA", "Inventário": "INVENTARIO"}
FILTRO_SEM_OS = "Saídas sem OS"


def _fmt(valor: float) -> str:
    valor = float(valor)
    return str(int(valor)) if valor.is_integer() else f"{valor:.2f}".rstrip("0").rstrip(".")


def _parse_data_br(texto: str, fim_do_dia: bool) -> str | None:
    texto = texto.strip()
    if not texto:
        return None
    try:
        dt = datetime.strptime(texto, "%d/%m/%Y")
    except ValueError:
        raise ValueError(f"Data inválida: '{texto}'. Use o formato DD/MM/AAAA.")
    if fim_do_dia:
        dt = dt.replace(hour=23, minute=59, second=59)
    return dt.isoformat(timespec="seconds")


class HistoricoTab(ttk.Frame):
    def __init__(self, parent, ctx: AppContext):
        super().__init__(parent, padding=10)
        self.ctx = ctx
        ctx.subscribe(self._on_dados_alterados)
        self._resultados: list[db.Movimentacao] = []
        self._itens: list[db.Item] = []

        filtros = ttk.LabelFrame(self, text="Filtros", padding=10)
        filtros.pack(fill="x", pady=(0, 10))

        ttk.Label(filtros, text="Item").grid(row=0, column=0, sticky="w")
        self.var_item = tk.StringVar(value="Todos")
        self.combo_item = ttk.Combobox(filtros, textvariable=self.var_item, width=28, state="readonly")
        self.combo_item.grid(row=1, column=0, sticky="w", padx=(0, 12))

        ttk.Label(filtros, text="Tipo").grid(row=0, column=1, sticky="w")
        self.var_tipo = tk.StringVar(value="Todos")
        ttk.Combobox(filtros, textvariable=self.var_tipo, width=14, state="readonly",
                     values=["Todos", *TIPO_FILTRO, FILTRO_SEM_OS]).grid(row=1, column=1, sticky="w", padx=(0, 12))

        ttk.Label(filtros, text="Data inicial (DD/MM/AAAA)").grid(row=0, column=2, sticky="w")
        self.var_data_ini = tk.StringVar()
        ttk.Entry(filtros, textvariable=self.var_data_ini, width=14).grid(row=1, column=2, sticky="w", padx=(0, 12))

        ttk.Label(filtros, text="Data final (DD/MM/AAAA)").grid(row=0, column=3, sticky="w")
        self.var_data_fim = tk.StringVar()
        ttk.Entry(filtros, textvariable=self.var_data_fim, width=14).grid(row=1, column=3, sticky="w", padx=(0, 12))

        ttk.Label(filtros, text="Solicitante").grid(row=0, column=4, sticky="w")
        self.var_solicitante = tk.StringVar()
        ttk.Entry(filtros, textvariable=self.var_solicitante, width=18).grid(row=1, column=4, sticky="w", padx=(0, 12))

        ttk.Label(filtros, text="OS Arkmeds").grid(row=0, column=5, sticky="w")
        self.var_os = tk.StringVar()
        ttk.Entry(filtros, textvariable=self.var_os, width=10).grid(row=1, column=5, sticky="w", padx=(0, 12))

        ttk.Button(filtros, text="Filtrar", command=self._filtrar).grid(row=1, column=6, sticky="w")
        ttk.Button(filtros, text="Limpar Filtros", command=self._limpar_filtros).grid(row=1, column=7, sticky="w", padx=(6, 0))

        self.var_mostrar_estornados = tk.BooleanVar(value=True)
        ttk.Checkbutton(filtros, text="Mostrar lançamentos estornados", variable=self.var_mostrar_estornados,
                        command=self._filtrar).grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))

        acoes = ttk.Frame(self)
        acoes.pack(fill="x", pady=(0, 6))
        ttk.Button(acoes, text="Editar lançamento selecionado", command=self._editar_selecionado).pack(side="left")
        ttk.Button(acoes, text="Estornar lançamento selecionado", command=self._estornar_selecionado).pack(
            side="left", padx=(6, 0))
        ttk.Label(acoes, text="(dica: dê dois cliques numa linha para editar)", foreground="gray").pack(
            side="left", padx=(10, 0))
        legenda = ttk.Frame(acoes)
        legenda.pack(side="right")
        tk.Label(legenda, text="  ", bg="#fff0a8").pack(side="left")
        ttk.Label(legenda, text=" Saída sem OS Arkmeds   ").pack(side="left")
        tk.Label(legenda, text="  ", bg="#e4e4e4").pack(side="left")
        ttk.Label(legenda, text=" Estornado").pack(side="left")

        tabela = ttk.Frame(self)
        tabela.pack(fill="both", expand=True)
        colunas = ("num", "data", "tipo", "item", "quantidade", "os", "solicitante", "setor",
                   "serie", "responsavel", "observacao")
        self.tree = ttk.Treeview(tabela, columns=colunas, show="headings", height=15, selectmode="browse")
        titulos = {
            "num": "Nº", "data": "Data/Hora", "tipo": "Tipo", "item": "Item", "quantidade": "Qtd.",
            "os": "OS Arkmeds", "solicitante": "Solicitante/Retirou", "setor": "Setor",
            "serie": "Nº Série/Patrim.", "responsavel": "Responsável Registro", "observacao": "Observação",
        }
        larguras = {"num": 40, "data": 125, "tipo": 110, "item": 150, "quantidade": 50, "os": 85,
                    "solicitante": 125, "setor": 105, "serie": 100, "responsavel": 125, "observacao": 160}
        for col in colunas:
            self.tree.heading(col, text=titulos[col])
            self.tree.column(col, width=larguras[col], minwidth=40,
                             anchor="center" if col in ("num", "tipo", "quantidade", "os") else "w")
        self.tree.tag_configure("sem_os", background="#fff0a8")
        self.tree.tag_configure("estornado", background="#e4e4e4", foreground="#808080")
        barra = ttk.Scrollbar(tabela, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda _e: self._editar_selecionado())

        rodape = ttk.Frame(self)
        rodape.pack(fill="x", pady=(8, 0))
        self.label_total = ttk.Label(rodape, text="0 registro(s)")
        self.label_total.pack(side="left")
        self.label_sem_os = ttk.Label(rodape, text="", foreground="#a05a00")
        self.label_sem_os.pack(side="left", padx=(16, 0))
        ttk.Button(rodape, text="Exportar CSV", command=self._exportar_csv).pack(side="right", padx=(6, 0))
        ttk.Button(rodape, text="Exportar Excel", command=self._exportar_xlsx).pack(side="right")

        self._carregar_itens_filtro()
        self._filtrar()

    def _on_dados_alterados(self) -> None:
        self._carregar_itens_filtro()
        self._filtrar()

    def _carregar_itens_filtro(self) -> None:
        try:
            self._itens = db.list_itens(self.ctx.db_path, somente_ativos=False)
        except Exception as exc:
            messagebox.showerror("Erro ao carregar itens", str(exc))
            self._itens = []
        nomes = ["Todos"] + [i.nome for i in self._itens]
        self.combo_item["values"] = nomes
        if self.var_item.get() not in nomes:
            self.var_item.set("Todos")

    def _limpar_filtros(self) -> None:
        self.var_item.set("Todos")
        self.var_tipo.set("Todos")
        self.var_data_ini.set("")
        self.var_data_fim.set("")
        self.var_solicitante.set("")
        self.var_os.set("")
        self.var_mostrar_estornados.set(True)
        self._filtrar()

    def _filtrar(self) -> None:
        item_id = None
        if self.var_item.get() != "Todos":
            item = next((i for i in self._itens if i.nome == self.var_item.get()), None)
            item_id = item.id if item else None

        tipo = TIPO_FILTRO.get(self.var_tipo.get())
        somente_sem_os = self.var_tipo.get() == FILTRO_SEM_OS

        try:
            data_inicio = _parse_data_br(self.var_data_ini.get(), fim_do_dia=False)
            data_fim = _parse_data_br(self.var_data_fim.get(), fim_do_dia=True)
        except ValueError as exc:
            messagebox.showwarning("Data inválida", str(exc))
            return

        try:
            self._resultados = db.list_movimentacoes(
                self.ctx.db_path, item_id=item_id, tipo=tipo,
                data_inicio=data_inicio, data_fim=data_fim,
                solicitante=self.var_solicitante.get().strip() or None,
                os_arkmeds=self.var_os.get().strip() or None,
                somente_sem_os=somente_sem_os,
                incluir_estornados=self.var_mostrar_estornados.get(),
            )
            total_sem_os = db.contar_saidas_sem_os(self.ctx.db_path)
        except Exception as exc:
            messagebox.showerror("Erro ao consultar histórico", str(exc))
            return

        for row in self.tree.get_children():
            self.tree.delete(row)
        for mov in self._resultados:
            data_fmt = mov.data_hora.replace("T", " ")
            tipo_label = mov.tipo_label + (" (ESTORNADO)" if mov.estornado else "")
            if mov.sem_os:
                os_label = "PENDENTE"
                tags = ("sem_os",)
            else:
                os_label = mov.os_arkmeds
                tags = ("estornado",) if mov.estornado else ()
            self.tree.insert("", "end", iid=str(mov.id), tags=tags, values=(
                mov.id, data_fmt, tipo_label, mov.item_nome, _fmt(mov.quantidade), os_label,
                mov.solicitante, mov.setor, mov.numero_serie, mov.responsavel_registro, mov.observacao,
            ))
        self.label_total.config(text=f"{len(self._resultados)} registro(s)")
        if total_sem_os:
            self.label_sem_os.config(
                text=f"⚠ {total_sem_os} saída(s) sem OS Arkmeds no banco — filtre por "
                     f"\"{FILTRO_SEM_OS}\" e edite para completar")
        else:
            self.label_sem_os.config(text="")

    def _mov_selecionada(self) -> db.Movimentacao | None:
        selecao = self.tree.selection()
        if not selecao:
            messagebox.showinfo("Selecione um lançamento", "Clique primeiro na linha do lançamento.")
            return None
        mov_id = int(selecao[0])
        return next((m for m in self._resultados if m.id == mov_id), None)

    def _editar_selecionado(self):
        mov = self._mov_selecionada()
        if mov is None:
            return None
        if mov.estornado:
            messagebox.showinfo("Lançamento estornado",
                                "Este lançamento foi estornado e não pode mais ser alterado.\n\n"
                                f"Estornado por {mov.estornado_por} em "
                                f"{mov.estornado_em.replace('T', ' ')}.\nMotivo: {mov.motivo_estorno}")
            return None
        return EditarMovimentacaoDialog(self, self.ctx, mov)

    def _estornar_selecionado(self):
        mov = self._mov_selecionada()
        if mov is None:
            return None
        if mov.estornado:
            messagebox.showinfo("Já estornado", "Este lançamento já foi estornado.")
            return None
        return EstornarMovimentacaoDialog(self, self.ctx, mov)

    def _exportar_csv(self) -> None:
        if not self._resultados:
            messagebox.showinfo("Nada para exportar", "Não há registros no filtro atual.")
            return
        destino = filedialog.asksaveasfilename(
            title="Exportar histórico para CSV", defaultextension=".csv",
            filetypes=[("Arquivo CSV", "*.csv")],
            initialfile="historico_movimentacoes.csv")
        if not destino:
            return
        try:
            export.export_csv(self._resultados, Path(destino))
        except Exception as exc:
            messagebox.showerror("Erro ao exportar", str(exc))
            return
        messagebox.showinfo("Exportado", f"Arquivo salvo em:\n{destino}")

    def _exportar_xlsx(self) -> None:
        if not self._resultados:
            messagebox.showinfo("Nada para exportar", "Não há registros no filtro atual.")
            return
        destino = filedialog.asksaveasfilename(
            title="Exportar histórico para Excel", defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")],
            initialfile="historico_movimentacoes.xlsx")
        if not destino:
            return
        try:
            export.export_xlsx(self._resultados, Path(destino))
        except ImportError:
            messagebox.showerror(
                "Recurso indisponível",
                "A biblioteca 'openpyxl' não está instalada. Use a exportação em CSV.")
            return
        except Exception as exc:
            messagebox.showerror("Erro ao exportar", str(exc))
            return
        messagebox.showinfo("Exportado", f"Arquivo salvo em:\n{destino}")
