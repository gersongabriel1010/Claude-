"""Aba de indicadores (dashboard) do estoque de gases medicinais."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from app import db
from app.ui.context import AppContext

PERIODOS = {
    "Últimos 7 dias": 7,
    "Últimos 30 dias": 30,
    "Últimos 90 dias": 90,
    "Todo o período": None,
}


class DashboardTab(ttk.Frame):
    def __init__(self, parent, ctx: AppContext):
        super().__init__(parent, padding=10)
        self.ctx = ctx
        ctx.subscribe(self.refresh)

        topo = ttk.Frame(self)
        topo.pack(fill="x", pady=(0, 8))
        ttk.Label(topo, text="Dashboard", font=("TkDefaultFont", 13, "bold")).pack(side="left")

        ttk.Label(topo, text="Período:").pack(side="left", padx=(20, 4))
        self.var_periodo = tk.StringVar(value="Últimos 30 dias")
        combo_periodo = ttk.Combobox(topo, textvariable=self.var_periodo, width=16,
                                      state="readonly", values=list(PERIODOS.keys()))
        combo_periodo.pack(side="left")
        combo_periodo.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        ttk.Button(topo, text="Atualizar", command=self.refresh).pack(side="right")

        self.label_kpi = ttk.Label(self, text="", font=("TkDefaultFont", 11, "bold"))
        self.label_kpi.pack(fill="x", pady=(0, 8))

        self.figure = Figure(figsize=(11, 4.2), dpi=90)
        self.ax_entradas_saidas = self.figure.add_subplot(1, 3, 1)
        self.ax_top_itens = self.figure.add_subplot(1, 3, 2)
        self.ax_setores = self.figure.add_subplot(1, 3, 3)

        self.canvas = FigureCanvasTkAgg(self.figure, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

        self.refresh()

    def refresh(self) -> None:
        dias = PERIODOS[self.var_periodo.get()]
        try:
            qtd_abaixo_minimo = db.contar_itens_abaixo_minimo(self.ctx.db_path)
            qtd_nao_contados = db.contar_itens_nao_contados(self.ctx.db_path)
            qtd_sem_os = db.contar_saidas_sem_os(self.ctx.db_path)
            totais = db.totais_por_tipo(self.ctx.db_path, dias)
            top_itens = db.top_itens_saida(self.ctx.db_path, dias, limite=5)
            consumo_setores = db.consumo_por_setor(self.ctx.db_path, dias, limite=6)
        except Exception as exc:
            messagebox.showerror("Erro ao carregar indicadores", str(exc))
            return

        partes = []
        if qtd_abaixo_minimo > 0:
            partes.append(f"⚠ {qtd_abaixo_minimo} item(ns) abaixo do estoque mínimo")
        else:
            partes.append("Nenhum item contado abaixo do estoque mínimo")
        if qtd_sem_os > 0:
            partes.append(f"{qtd_sem_os} saída(s) sem OS Arkmeds")
        if qtd_nao_contados > 0:
            partes.append(f"{qtd_nao_contados} item(ns) ainda não contado(s)")
        cor_kpi = "#c0392b" if (qtd_abaixo_minimo or qtd_sem_os) else "#1e7e34"
        self.label_kpi.config(text="   ·   ".join(partes), foreground=cor_kpi)

        self._plotar_entradas_saidas(totais)
        self._plotar_top_itens(top_itens)
        self._plotar_consumo_setores(consumo_setores)
        self.figure.tight_layout()
        self.canvas.draw()

    def _plotar_entradas_saidas(self, totais: dict) -> None:
        ax = self.ax_entradas_saidas
        ax.clear()
        categorias = ["Entradas", "Saídas"]
        valores = [totais.get("ENTRADA", 0), totais.get("SAIDA", 0)]
        ax.bar(categorias, valores, color=["#2e86c1", "#c0392b"])
        ax.set_title("Entradas x Saídas")
        for i, valor in enumerate(valores):
            ax.text(i, valor, f"{valor:g}", ha="center", va="bottom", fontsize=8)

    def _plotar_top_itens(self, top_itens: list[tuple[str, float]]) -> None:
        ax = self.ax_top_itens
        ax.clear()
        ax.set_title("Top itens em saída")
        if not top_itens:
            ax.text(0.5, 0.5, "Sem saídas no período", ha="center", va="center", fontsize=9)
            ax.set_xticks([])
            ax.set_yticks([])
            return
        nomes = [nome for nome, _ in reversed(top_itens)]
        valores = [valor for _, valor in reversed(top_itens)]
        ax.barh(nomes, valores, color="#8e44ad")
        ax.tick_params(axis="y", labelsize=8)

    def _plotar_consumo_setores(self, consumo: list[tuple[str, float]]) -> None:
        ax = self.ax_setores
        ax.clear()
        ax.set_title("Consumo por setor")
        if not consumo:
            ax.text(0.5, 0.5, "Sem saídas no período", ha="center", va="center", fontsize=9)
            ax.set_xticks([])
            ax.set_yticks([])
            return
        nomes = [nome for nome, _ in reversed(consumo)]
        valores = [valor for _, valor in reversed(consumo)]
        ax.barh(nomes, valores, color="#16a085")
        ax.tick_params(axis="y", labelsize=8)
