"""Aba de registro de entrada/saída de materiais."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from app import db
from app.ui.context import AppContext


def _fmt(valor: float) -> str:
    valor = float(valor)
    return str(int(valor)) if valor.is_integer() else f"{valor:.2f}".rstrip("0").rstrip(".")


class MovimentacaoTab(ttk.Frame):
    def __init__(self, parent, ctx: AppContext):
        super().__init__(parent, padding=16)
        self.ctx = ctx
        ctx.subscribe(self._on_dados_alterados_externamente)
        self._itens_ativos: list[db.Item] = []

        ttk.Label(self, text="Registrar Entrada, Saída ou Inventário de Material",
                  font=("TkDefaultFont", 13, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        linha = 1

        ttk.Label(self, text="Tipo de movimentação *").grid(row=linha, column=0, sticky="w")
        self.var_tipo = tk.StringVar(value="ENTRADA")
        frame_tipo = ttk.Frame(self)
        frame_tipo.grid(row=linha, column=1, sticky="w")
        ttk.Radiobutton(frame_tipo, text="Entrada", variable=self.var_tipo, value="ENTRADA",
                         command=self._atualizar_rotulo_setor).pack(side="left", padx=(0, 12))
        ttk.Radiobutton(frame_tipo, text="Saída", variable=self.var_tipo, value="SAIDA",
                         command=self._atualizar_rotulo_setor).pack(side="left", padx=(0, 12))
        ttk.Radiobutton(frame_tipo, text="Inventário (contagem física)", variable=self.var_tipo,
                         value="INVENTARIO", command=self._atualizar_rotulo_setor).pack(side="left")
        linha += 1

        ttk.Label(self, text="Item *").grid(row=linha, column=0, sticky="w", pady=(10, 0))
        self.var_item = tk.StringVar()
        self.combo_item = ttk.Combobox(self, textvariable=self.var_item, width=45, state="readonly")
        self.combo_item.grid(row=linha, column=1, sticky="w", pady=(10, 0))
        self.combo_item.bind("<<ComboboxSelected>>", lambda _e: self._atualizar_saldo_item())
        linha += 1

        self.label_saldo_item = ttk.Label(self, text="", foreground="gray")
        self.label_saldo_item.grid(row=linha, column=1, sticky="w")
        linha += 1

        self.label_quantidade = ttk.Label(self, text="Quantidade *")
        self.label_quantidade.grid(row=linha, column=0, sticky="w", pady=(10, 0))
        self.var_quantidade = tk.StringVar()
        ttk.Entry(self, textvariable=self.var_quantidade, width=20).grid(row=linha, column=1, sticky="w", pady=(10, 0))
        linha += 1

        self.label_os = ttk.Label(self, text="OS Arkmeds *")
        self.label_os.grid(row=linha, column=0, sticky="w", pady=(10, 0))
        self.var_os = tk.StringVar()
        self.entry_os = ttk.Entry(self, textvariable=self.var_os, width=20)
        self.entry_os.grid(row=linha, column=1, sticky="w", pady=(10, 0))
        linha += 1

        self.label_solicitante = ttk.Label(self, text="Quem solicitou/retirou *")
        self.label_solicitante.grid(row=linha, column=0, sticky="w", pady=(10, 0))
        self.var_solicitante = tk.StringVar()
        self.combo_solicitante = ttk.Combobox(self, textvariable=self.var_solicitante, width=45)
        self.combo_solicitante.grid(row=linha, column=1, sticky="w", pady=(10, 0))
        linha += 1

        self.label_setor = ttk.Label(self, text="Setor de destino")
        self.label_setor.grid(row=linha, column=0, sticky="w", pady=(10, 0))
        self.var_setor = tk.StringVar()
        self.combo_setor = ttk.Combobox(self, textvariable=self.var_setor, width=45)
        self.combo_setor.grid(row=linha, column=1, sticky="w", pady=(10, 0))
        linha += 1

        ttk.Label(self, text="Nº de série / patrimônio (opcional)").grid(row=linha, column=0, sticky="w", pady=(10, 0))
        self.var_serie = tk.StringVar()
        ttk.Entry(self, textvariable=self.var_serie, width=45).grid(row=linha, column=1, sticky="w", pady=(10, 0))
        linha += 1

        ttk.Label(self, text="Responsável pelo registro *").grid(row=linha, column=0, sticky="w", pady=(10, 0))
        self.var_responsavel = tk.StringVar()
        self.combo_responsavel = ttk.Combobox(self, textvariable=self.var_responsavel, width=45)
        self.combo_responsavel.grid(row=linha, column=1, sticky="w", pady=(10, 0))
        linha += 1

        ttk.Label(self, text="Data/hora (automática)").grid(row=linha, column=0, sticky="w", pady=(10, 0))
        self.label_data_hora = ttk.Label(self, text="")
        self.label_data_hora.grid(row=linha, column=1, sticky="w", pady=(10, 0))
        linha += 1

        ttk.Label(self, text="Observação").grid(row=linha, column=0, sticky="nw", pady=(10, 0))
        self.texto_obs = tk.Text(self, width=45, height=4)
        self.texto_obs.grid(row=linha, column=1, sticky="w", pady=(10, 0))
        linha += 1

        ttk.Button(self, text="Registrar Movimentação", command=self._registrar).grid(
            row=linha, column=1, sticky="w", pady=(16, 0))

        ttk.Label(self, text="* campos obrigatórios", foreground="gray").grid(
            row=linha + 1, column=1, sticky="w", pady=(4, 0))

        self._atualizar_rotulo_setor()
        self._atualizar_relogio()
        self._carregar_listas()

    def _atualizar_relogio(self) -> None:
        self.label_data_hora.config(text=datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
        self.after(1000, self._atualizar_relogio)

    def _atualizar_rotulo_setor(self) -> None:
        tipo = self.var_tipo.get()
        if tipo == "ENTRADA":
            self.label_setor.config(text="Setor/fornecedor de origem")
            self.label_solicitante.config(text="Quem solicitou/entregou *")
            self.label_quantidade.config(text="Quantidade *")
        elif tipo == "SAIDA":
            self.label_setor.config(text="Setor de destino *")
            self.label_solicitante.config(text="Quem solicitou/retirou *")
            self.label_quantidade.config(text="Quantidade *")
        else:
            self.label_setor.config(text="Local da contagem")
            self.label_solicitante.config(text="Quem fez a contagem *")
            self.label_quantidade.config(text="Quantidade contada *")
        if tipo == "SAIDA":
            self.label_os.grid()
            self.entry_os.grid()
        else:
            self.label_os.grid_remove()
            self.entry_os.grid_remove()

    def _item_selecionado(self) -> db.Item | None:
        indice = self.combo_item.current()
        if 0 <= indice < len(self._itens_ativos):
            return self._itens_ativos[indice]
        return None

    def _atualizar_saldo_item(self) -> None:
        item = self._item_selecionado()
        if item is None:
            self.label_saldo_item.config(text="")
            return
        try:
            situacao = db.saldo_item(self.ctx.db_path, item.id)
        except Exception:
            self.label_saldo_item.config(text="")
            return
        if situacao.contado:
            data = situacao.data_inventario[:10].split("-")
            self.label_saldo_item.config(
                text=f"Saldo atual: {_fmt(situacao.saldo)} {item.unidade_medida}"
                     f"  (última contagem em {'/'.join(reversed(data))})")
        else:
            self.label_saldo_item.config(
                text="Item ainda não contado: o saldo só aparece depois de um Inventário")

    def preparar_inventario(self, item_id: int) -> None:
        """Deixa o formulário pronto para registrar o inventário de um item."""
        self.var_tipo.set("INVENTARIO")
        self._atualizar_rotulo_setor()
        for indice, item in enumerate(self._itens_ativos):
            if item.id == item_id:
                self.combo_item.current(indice)
                break
        self._atualizar_saldo_item()

    def _on_dados_alterados_externamente(self) -> None:
        self._carregar_listas()

    def _carregar_listas(self) -> None:
        try:
            self._itens_ativos = db.list_itens(self.ctx.db_path, somente_ativos=True)
            self.combo_item["values"] = [f"{i.nome} ({i.categoria})" for i in self._itens_ativos]
            self.combo_solicitante["values"] = db.list_distinct_values(self.ctx.db_path, "solicitante")
            self.combo_responsavel["values"] = db.list_distinct_values(self.ctx.db_path, "responsavel_registro")
            self.combo_setor["values"] = db.list_distinct_values(self.ctx.db_path, "setor")
        except Exception as exc:
            messagebox.showerror("Erro ao carregar dados", str(exc))
            return
        self._atualizar_saldo_item()

    def _registrar(self) -> None:
        if not self._itens_ativos:
            messagebox.showwarning("Nenhum item cadastrado",
                                    "Cadastre ao menos um item na aba 'Cadastro de Itens' antes de registrar movimentações.")
            return
        item = self._item_selecionado()
        if item is None:
            messagebox.showwarning("Item obrigatório", "Selecione o item.")
            return

        tipo = self.var_tipo.get()
        qtd_txt = self.var_quantidade.get().strip().replace(",", ".")
        try:
            quantidade = float(qtd_txt)
            if quantidade < 0 or (quantidade == 0 and tipo != "INVENTARIO"):
                raise ValueError
        except ValueError:
            if tipo == "INVENTARIO":
                messagebox.showwarning("Quantidade inválida",
                                        "Informe a quantidade contada (zero ou mais).")
            else:
                messagebox.showwarning("Quantidade inválida",
                                        "Informe uma quantidade numérica maior que zero.")
            return

        solicitante = self.var_solicitante.get().strip()
        responsavel = self.var_responsavel.get().strip()
        setor = self.var_setor.get().strip()
        os_arkmeds = self.var_os.get().strip() if tipo == "SAIDA" else ""

        if not solicitante:
            if tipo == "INVENTARIO":
                messagebox.showwarning("Campo obrigatório", "Informe quem fez a contagem.")
            else:
                messagebox.showwarning("Campo obrigatório", "Informe quem solicitou/retirou o material.")
            return
        if not responsavel:
            messagebox.showwarning("Campo obrigatório", "Informe o responsável pelo registro.")
            return
        if tipo == "SAIDA" and not os_arkmeds:
            messagebox.showwarning("Campo obrigatório",
                                    "Informe a OS Arkmeds: ela é obrigatória em toda saída.")
            return
        if tipo == "SAIDA" and not setor:
            messagebox.showwarning("Campo obrigatório", "Informe o setor de destino da saída.")
            return

        try:
            situacao = db.saldo_item(self.ctx.db_path, item.id)
        except Exception as exc:
            messagebox.showerror("Erro ao consultar estoque", str(exc))
            return

        if tipo == "SAIDA" and situacao.contado and quantidade > situacao.saldo:
            prosseguir = messagebox.askyesno(
                "Saldo insuficiente",
                f"Pelo controle há {_fmt(situacao.saldo)} {item.unidade_medida} de "
                f"'{item.nome}', e você está registrando a saída de {_fmt(quantidade)}.\n\n"
                "Se o material realmente saiu, a contagem anterior provavelmente "
                "estava errada. Registre a saída e depois faça um novo Inventário "
                "deste item para corrigir o saldo.\n\n"
                "Registrar a saída mesmo assim?",
            )
            if not prosseguir:
                return

        observacao = self.texto_obs.get("1.0", "end").strip()

        try:
            db.add_movimentacao(
                self.ctx.db_path, tipo=tipo, item_id=item.id, quantidade=quantidade,
                solicitante=solicitante, setor=setor, numero_serie=self.var_serie.get().strip(),
                responsavel_registro=responsavel, observacao=observacao,
                os_arkmeds=os_arkmeds,
            )
        except Exception as exc:
            messagebox.showerror("Erro ao registrar movimentação", str(exc))
            return

        if tipo == "INVENTARIO":
            if situacao.contado and situacao.saldo != quantidade:
                diferenca = quantidade - situacao.saldo
                messagebox.showinfo(
                    "Inventário registrado",
                    f"Inventário registrado. O sistema indicava {_fmt(situacao.saldo)}; "
                    f"a contagem encontrou {_fmt(quantidade)} "
                    f"(diferença de {'+' if diferenca > 0 else ''}{_fmt(diferenca)}).\n\n"
                    "O saldo do item agora é o valor contado.")
            else:
                messagebox.showinfo("Inventário registrado",
                                    f"Inventário registrado. Saldo de '{item.nome}': {_fmt(quantidade)}.")
        else:
            messagebox.showinfo("Sucesso", "Movimentação registrada com sucesso.")
        self._limpar_formulario()
        self.ctx.notify_data_changed()

    def _limpar_formulario(self) -> None:
        self.var_quantidade.set("")
        self.var_serie.set("")
        self.var_setor.set("")
        self.var_os.set("")
        self.texto_obs.delete("1.0", "end")
        self.combo_item.set("")
        self.label_saldo_item.config(text="")
