"""Aba de visualização do estoque atual."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from app import db
from app.ui.context import AppContext


def _formatar_qtd(valor: float) -> str:
    if float(valor).is_integer():
        return str(int(valor))
    return f"{valor:.2f}".rstrip("0").rstrip(".")


class EstoqueTab(ttk.Frame):
    def __init__(self, parent, ctx: AppContext):
        super().__init__(parent, padding=10)
        self.ctx = ctx
        ctx.subscribe(self.refresh)

        topo = ttk.Frame(self)
        topo.pack(fill="x", pady=(0, 8))
        ttk.Label(topo, text="Estoque Atual", font=("TkDefaultFont", 13, "bold")).pack(side="left")
        ttk.Button(topo, text="Atualizar", command=self.refresh).pack(side="right")
        ttk.Button(topo, text="Registrar inventário do item selecionado",
                   command=self._inventariar_selecionado).pack(side="right", padx=(0, 6))

        legenda = ttk.Frame(self)
        legenda.pack(fill="x", pady=(0, 6))
        tk.Label(legenda, text="  ", bg="#f4b6b6").pack(side="left")
        ttk.Label(legenda, text=" Abaixo do estoque mínimo     ").pack(side="left")
        tk.Label(legenda, text="  ", bg="#dfe7f3").pack(side="left")
        ttk.Label(legenda, text=" Não contado: quantidade desconhecida até o primeiro inventário").pack(side="left")

        tabela = ttk.Frame(self)
        tabela.pack(fill="both", expand=True)
        colunas = ("nome", "categoria", "unidade", "atual", "minimo", "contagem", "status")
        self.tree = ttk.Treeview(tabela, columns=colunas, show="headings", height=18, selectmode="browse")
        titulos = {
            "nome": "Item", "categoria": "Categoria", "unidade": "Unidade",
            "atual": "Estoque Atual", "minimo": "Estoque Mínimo", "contagem": "Última Contagem",
            "status": "Situação",
        }
        larguras = {"nome": 230, "categoria": 130, "unidade": 80, "atual": 100,
                    "minimo": 100, "contagem": 110, "status": 220}
        for col in colunas:
            self.tree.heading(col, text=titulos[col])
            self.tree.column(col, width=larguras[col], anchor="center" if col != "nome" else "w")
        self.tree.tag_configure("abaixo_minimo", background="#f4b6b6")
        self.tree.tag_configure("nao_contado", background="#dfe7f3")
        barra = ttk.Scrollbar(tabela, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda _e: self._inventariar_selecionado())

        self.refresh()

    def refresh(self) -> None:
        for row in self.tree.get_children():
            self.tree.delete(row)
        try:
            itens = db.list_itens(self.ctx.db_path, somente_ativos=True)
            saldos = db.situacao_estoque(self.ctx.db_path)
        except Exception as exc:
            messagebox.showerror("Erro ao carregar estoque", str(exc))
            return
        for item in itens:
            situacao = saldos.get(item.id) or db.SaldoItem(item.id, False, None, "", 0, 0)
            if not situacao.contado:
                atual = "Não contado"
                contagem = "—"
                movimentos = []
                if situacao.total_entradas:
                    movimentos.append(f"entraram {_formatar_qtd(situacao.total_entradas)}")
                if situacao.total_saidas:
                    movimentos.append(f"já saíram {_formatar_qtd(situacao.total_saidas)}")
                status = "Não contado" + (f" ({', '.join(movimentos)})" if movimentos else "")
                tags = ("nao_contado",)
            else:
                atual = _formatar_qtd(situacao.saldo)
                contagem = "/".join(reversed(situacao.data_inventario[:10].split("-")))
                if situacao.saldo < 0:
                    status = "VERIFICAR: saldo negativo"
                    tags = ("abaixo_minimo",)
                elif situacao.saldo < item.estoque_minimo:
                    status = "ABAIXO DO MÍNIMO"
                    tags = ("abaixo_minimo",)
                else:
                    status = "Normal"
                    tags = ()
            self.tree.insert("", "end", iid=str(item.id), values=(
                item.nome, item.categoria, item.unidade_medida,
                atual, _formatar_qtd(item.estoque_minimo), contagem, status,
            ), tags=tags)

    def _inventariar_selecionado(self) -> None:
        selecao = self.tree.selection()
        if not selecao:
            messagebox.showinfo("Selecione um item", "Clique primeiro na linha do item que foi contado.")
            return
        if self.ctx.abrir_inventario is not None:
            self.ctx.abrir_inventario(int(selecao[0]))
