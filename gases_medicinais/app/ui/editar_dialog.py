"""Janelas para alterar ou estornar um lançamento já registrado.

Toda alteração fica gravada no registro de alterações (quem, quando, valor
antigo e valor novo). Data/hora e responsável pelo registro original não
podem ser alterados.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from app import db
from app.ui.context import AppContext

TIPO_POR_LABEL = {"Entrada": "ENTRADA", "Saída": "SAIDA"}
ACAO_LABEL = {"EDICAO": "Edição", "ESTORNO": "Estorno", "MIGRACAO": "Atualização automática"}
CAMPO_LABEL = {
    "tipo": "Tipo", "item_id": "Item", "quantidade": "Quantidade",
    "solicitante": "Solicitante", "setor": "Setor", "numero_serie": "Nº Série/Patrim.",
    "os_arkmeds": "OS Arkmeds", "observacao": "Observação",
}


def _fmt(valor: float) -> str:
    valor = float(valor)
    return str(int(valor)) if valor.is_integer() else f"{valor:.2f}".rstrip("0").rstrip(".")


def _data_br(iso: str) -> str:
    if not iso:
        return ""
    data, _, hora = iso.partition("T")
    return "/".join(reversed(data.split("-"))) + (f" {hora}" if hora else "")


def _avisar_saldo_negativo(parent, ctx: AppContext, mov_id: int | None, novo: dict | None) -> bool:
    """Se a mudança deixar algum item contado com saldo negativo, pergunta se
    deve continuar. Retorna True para seguir em frente."""
    try:
        simulado = db.simular_saldos(ctx.db_path, mov_id, novo)
        nomes = {i.id: i.nome for i in db.list_itens(ctx.db_path)}
    except Exception as exc:
        messagebox.showerror("Erro ao consultar estoque", str(exc), parent=parent)
        return False
    negativos = [(nomes.get(i, str(i)), s.saldo) for i, s in simulado.items()
                 if s.contado and s.saldo < 0]
    if not negativos:
        return True
    linhas = "\n".join(f"• {nome}: ficaria com {_fmt(saldo)}" for nome, saldo in negativos)
    return messagebox.askyesno(
        "Saldo ficaria negativo",
        f"Com esta mudança, o saldo ficaria negativo:\n{linhas}\n\n"
        "Se a informação estiver certa, confirme e depois faça um novo "
        "Inventário do item para corrigir o saldo.\n\nContinuar mesmo assim?",
        parent=parent,
    )


class _JanelaBase(tk.Toplevel):
    def __init__(self, parent, titulo: str):
        super().__init__(parent)
        self.title(titulo)
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.after_idle(self._tentar_modal)

    def _tentar_modal(self) -> None:
        try:
            self._centralizar()
            self.grab_set()
            self.focus_set()
        except tk.TclError:
            pass

    def _centralizar(self) -> None:
        """Posiciona a janela no meio da janela principal."""
        self.update_idletasks()
        principal = self.master.winfo_toplevel()
        x = principal.winfo_rootx() + (principal.winfo_width() - self.winfo_reqwidth()) // 2
        y = principal.winfo_rooty() + (principal.winfo_height() - self.winfo_reqheight()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")


class EditarMovimentacaoDialog(_JanelaBase):
    def __init__(self, parent, ctx: AppContext, mov: db.Movimentacao, on_saved=None):
        super().__init__(parent, f"Editar lançamento nº {mov.id}")
        self.ctx = ctx
        self.mov = mov
        self.on_saved = on_saved
        self.eh_inventario = mov.tipo == "INVENTARIO"

        frame = ttk.Frame(self, padding=14)
        frame.pack(fill="both", expand=True)
        linha = 0

        info = (f"Registrado em {_data_br(mov.data_hora)} por {mov.responsavel_registro}"
                "  (data/hora e responsável não podem ser alterados)")
        ttk.Label(frame, text=info, foreground="gray").grid(row=linha, column=0, columnspan=2, sticky="w")
        linha += 1

        ttk.Label(frame, text="Tipo").grid(row=linha, column=0, sticky="w", pady=(10, 0))
        self.var_tipo = tk.StringVar(value=mov.tipo_label)
        if self.eh_inventario:
            ttk.Label(frame, text="Inventário (contagem física)").grid(row=linha, column=1, sticky="w", pady=(10, 0))
        else:
            combo_tipo = ttk.Combobox(frame, textvariable=self.var_tipo, state="readonly", width=14,
                                      values=list(TIPO_POR_LABEL))
            combo_tipo.grid(row=linha, column=1, sticky="w", pady=(10, 0))
            combo_tipo.bind("<<ComboboxSelected>>", lambda _e: self._atualizar_campos())
        linha += 1

        ttk.Label(frame, text="Item *").grid(row=linha, column=0, sticky="w", pady=(8, 0))
        try:
            itens = db.list_itens(ctx.db_path)
        except Exception as exc:
            messagebox.showerror("Erro ao carregar itens", str(exc), parent=self)
            itens = []
        self._itens = [i for i in itens if i.ativo or i.id == mov.item_id]
        self.var_item = tk.StringVar()
        self.combo_item = ttk.Combobox(frame, textvariable=self.var_item, state="readonly", width=45,
                                       values=[f"{i.nome} ({i.categoria})" for i in self._itens])
        self.combo_item.grid(row=linha, column=1, sticky="w", pady=(8, 0))
        for indice, item in enumerate(self._itens):
            if item.id == mov.item_id:
                self.combo_item.current(indice)
        linha += 1

        ttk.Label(frame, text="Quantidade contada *" if self.eh_inventario else "Quantidade *").grid(
            row=linha, column=0, sticky="w", pady=(8, 0))
        self.var_quantidade = tk.StringVar(value=_fmt(mov.quantidade))
        ttk.Entry(frame, textvariable=self.var_quantidade, width=14).grid(row=linha, column=1, sticky="w", pady=(8, 0))
        linha += 1

        self.label_os = ttk.Label(frame, text="OS Arkmeds *")
        self.label_os.grid(row=linha, column=0, sticky="w", pady=(8, 0))
        self.var_os = tk.StringVar(value=mov.os_arkmeds)
        self.entry_os = ttk.Entry(frame, textvariable=self.var_os, width=14)
        self.entry_os.grid(row=linha, column=1, sticky="w", pady=(8, 0))
        linha += 1

        ttk.Label(frame, text="Quem fez a contagem *" if self.eh_inventario else "Solicitante/retirou *").grid(
            row=linha, column=0, sticky="w", pady=(8, 0))
        self.var_solicitante = tk.StringVar(value=mov.solicitante)
        ttk.Entry(frame, textvariable=self.var_solicitante, width=48).grid(row=linha, column=1, sticky="w", pady=(8, 0))
        linha += 1

        self.label_setor = ttk.Label(frame, text="Setor")
        self.label_setor.grid(row=linha, column=0, sticky="w", pady=(8, 0))
        self.var_setor = tk.StringVar(value=mov.setor)
        ttk.Entry(frame, textvariable=self.var_setor, width=48).grid(row=linha, column=1, sticky="w", pady=(8, 0))
        linha += 1

        ttk.Label(frame, text="Nº série / patrimônio").grid(row=linha, column=0, sticky="w", pady=(8, 0))
        self.var_serie = tk.StringVar(value=mov.numero_serie)
        ttk.Entry(frame, textvariable=self.var_serie, width=48).grid(row=linha, column=1, sticky="w", pady=(8, 0))
        linha += 1

        ttk.Label(frame, text="Observação").grid(row=linha, column=0, sticky="nw", pady=(8, 0))
        self.texto_obs = tk.Text(frame, width=48, height=3)
        self.texto_obs.insert("1.0", mov.observacao)
        self.texto_obs.grid(row=linha, column=1, sticky="w", pady=(8, 0))
        linha += 1

        ttk.Separator(frame).grid(row=linha, column=0, columnspan=2, sticky="ew", pady=12)
        linha += 1

        ttk.Label(frame, text="Alterado por *").grid(row=linha, column=0, sticky="w")
        self.var_usuario = tk.StringVar()
        try:
            responsaveis = db.list_distinct_values(ctx.db_path, "responsavel_registro")
        except Exception:
            responsaveis = []
        ttk.Combobox(frame, textvariable=self.var_usuario, width=45, values=responsaveis).grid(
            row=linha, column=1, sticky="w")
        linha += 1

        ttk.Label(frame, text="Motivo da alteração").grid(row=linha, column=0, sticky="w", pady=(8, 0))
        self.var_motivo = tk.StringVar()
        ttk.Entry(frame, textvariable=self.var_motivo, width=48).grid(row=linha, column=1, sticky="w", pady=(8, 0))
        linha += 1

        botoes = ttk.Frame(frame)
        botoes.grid(row=linha, column=1, sticky="e", pady=(14, 0))
        ttk.Button(botoes, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(botoes, text="Salvar alterações", command=self._salvar).pack(side="right", padx=(0, 6))
        linha += 1

        alteracoes = ttk.LabelFrame(frame, text="Alterações anteriores deste lançamento", padding=6)
        alteracoes.grid(row=linha, column=0, columnspan=2, sticky="ew", pady=(14, 0))
        colunas = ("quando", "quem", "acao", "campo", "antes", "depois")
        self.tree_alt = ttk.Treeview(alteracoes, columns=colunas, show="headings", height=4)
        for col, titulo, largura in (("quando", "Quando", 120), ("quem", "Quem", 120), ("acao", "Ação", 80),
                                     ("campo", "Campo", 90), ("antes", "Antes", 110), ("depois", "Depois", 110)):
            self.tree_alt.heading(col, text=titulo)
            self.tree_alt.column(col, width=largura, anchor="w")
        self.tree_alt.pack(fill="x")
        try:
            for alt in db.list_alteracoes(ctx.db_path, mov.id):
                self.tree_alt.insert("", "end", values=(
                    _data_br(alt.data_hora), alt.usuario, ACAO_LABEL.get(alt.acao, alt.acao),
                    CAMPO_LABEL.get(alt.campo, alt.campo), alt.valor_anterior, alt.valor_novo))
        except Exception:
            pass

        self._atualizar_campos()

    def _tipo_escolhido(self) -> str:
        if self.eh_inventario:
            return "INVENTARIO"
        return TIPO_POR_LABEL.get(self.var_tipo.get(), self.mov.tipo)

    def _atualizar_campos(self) -> None:
        tipo = self._tipo_escolhido()
        if tipo == "SAIDA":
            self.label_os.grid()
            self.entry_os.grid()
            self.label_setor.config(text="Setor de destino *")
        else:
            self.label_os.grid_remove()
            self.entry_os.grid_remove()
            self.label_setor.config(text="Local da contagem" if tipo == "INVENTARIO" else "Setor/fornecedor de origem")

    def _salvar(self) -> bool:
        tipo = self._tipo_escolhido()
        indice = self.combo_item.current()
        if indice < 0:
            messagebox.showwarning("Item obrigatório", "Selecione o item.", parent=self)
            return False
        item = self._itens[indice]
        try:
            quantidade = float(self.var_quantidade.get().strip().replace(",", "."))
            if quantidade < 0 or (quantidade == 0 and tipo != "INVENTARIO"):
                raise ValueError
        except ValueError:
            messagebox.showwarning("Quantidade inválida", "Informe uma quantidade válida.", parent=self)
            return False
        if not self.var_solicitante.get().strip():
            messagebox.showwarning("Campo obrigatório", "Informe o solicitante / quem fez a contagem.", parent=self)
            return False
        if tipo == "SAIDA" and not self.var_os.get().strip():
            messagebox.showwarning("Campo obrigatório",
                                   "Informe a OS Arkmeds: ela é obrigatória em toda saída.", parent=self)
            return False
        if tipo == "SAIDA" and not self.var_setor.get().strip():
            messagebox.showwarning("Campo obrigatório", "Informe o setor de destino da saída.", parent=self)
            return False
        if not self.var_usuario.get().strip():
            messagebox.showwarning("Campo obrigatório", "Informe quem está fazendo a alteração.", parent=self)
            return False

        novos = {
            "tipo": tipo, "item_id": item.id, "quantidade": quantidade,
            "solicitante": self.var_solicitante.get(), "setor": self.var_setor.get(),
            "numero_serie": self.var_serie.get(),
            "os_arkmeds": self.var_os.get() if tipo == "SAIDA" else "",
            "observacao": self.texto_obs.get("1.0", "end").strip(),
        }
        afeta_saldo = (tipo != self.mov.tipo or item.id != self.mov.item_id
                       or quantidade != self.mov.quantidade)
        if afeta_saldo and not _avisar_saldo_negativo(
                self, self.ctx, self.mov.id, {"tipo": tipo, "item_id": item.id, "quantidade": quantidade}):
            return False

        try:
            mudancas = db.editar_movimentacao(self.ctx.db_path, self.mov.id, self.var_usuario.get(),
                                              self.var_motivo.get(), novos)
        except Exception as exc:
            messagebox.showerror("Não foi possível salvar", str(exc), parent=self)
            return False

        if not mudancas:
            messagebox.showinfo("Nada alterado", "Nenhum campo foi modificado.", parent=self)
            return False
        nomes = ", ".join(CAMPO_LABEL.get(c, c) for c in mudancas)
        messagebox.showinfo("Lançamento alterado", f"Alteração salva ({nomes}).", parent=self)
        self.destroy()
        self.ctx.notify_data_changed()
        if self.on_saved:
            self.on_saved()
        return True


class EstornarMovimentacaoDialog(_JanelaBase):
    def __init__(self, parent, ctx: AppContext, mov: db.Movimentacao, on_saved=None):
        super().__init__(parent, f"Estornar lançamento nº {mov.id}")
        self.ctx = ctx
        self.mov = mov
        self.on_saved = on_saved

        frame = ttk.Frame(self, padding=14)
        frame.pack(fill="both", expand=True)
        resumo = (f"{mov.tipo_label} de {_fmt(mov.quantidade)} — {mov.item_nome}\n"
                  f"Registrado em {_data_br(mov.data_hora)} por {mov.responsavel_registro}")
        ttk.Label(frame, text=resumo).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(frame, text=("O lançamento não é apagado: continua no histórico marcado como "
                               "ESTORNADO e deixa de contar no estoque e no dashboard."),
                  foreground="gray", wraplength=420).grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 10))

        ttk.Label(frame, text="Estornado por *").grid(row=2, column=0, sticky="w")
        self.var_usuario = tk.StringVar()
        try:
            responsaveis = db.list_distinct_values(ctx.db_path, "responsavel_registro")
        except Exception:
            responsaveis = []
        ttk.Combobox(frame, textvariable=self.var_usuario, width=36, values=responsaveis).grid(
            row=2, column=1, sticky="w")

        ttk.Label(frame, text="Motivo *").grid(row=3, column=0, sticky="w", pady=(8, 0))
        self.var_motivo = tk.StringVar()
        ttk.Entry(frame, textvariable=self.var_motivo, width=39).grid(row=3, column=1, sticky="w", pady=(8, 0))

        botoes = ttk.Frame(frame)
        botoes.grid(row=4, column=1, sticky="e", pady=(14, 0))
        ttk.Button(botoes, text="Cancelar", command=self.destroy).pack(side="right")
        ttk.Button(botoes, text="Confirmar estorno", command=self._confirmar).pack(side="right", padx=(0, 6))

    def _confirmar(self) -> bool:
        if not self.var_usuario.get().strip():
            messagebox.showwarning("Campo obrigatório", "Informe quem está fazendo o estorno.", parent=self)
            return False
        if not self.var_motivo.get().strip():
            messagebox.showwarning("Campo obrigatório", "Informe o motivo do estorno.", parent=self)
            return False
        if not _avisar_saldo_negativo(self, self.ctx, self.mov.id, None):
            return False
        try:
            db.estornar_movimentacao(self.ctx.db_path, self.mov.id, self.var_usuario.get(),
                                     self.var_motivo.get())
        except Exception as exc:
            messagebox.showerror("Não foi possível estornar", str(exc), parent=self)
            return False
        messagebox.showinfo("Estornado", "Lançamento estornado.", parent=self)
        self.destroy()
        self.ctx.notify_data_changed()
        if self.on_saved:
            self.on_saved()
        return True
