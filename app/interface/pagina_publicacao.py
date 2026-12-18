# Tela "Publicacao": a fila de publicacao. Mostra o que vai sair, quando, e a situacao de cada video
# (na fila, enviando para o Claude, agendado, publicado ou erro), com o link do YouTube.
# Botao direito num item: abrir o pacote, assistir, copiar o pedido para o Claude, mandar de novo,
# marcar como agendado/publicado a mao, abrir o link, tirar da fila.
# Botoes do topo: "Limpar a lista" (so esconde o que ja foi) e "Apagar tudo" (tira de vez tudo da fila).
# A cada poucos segundos confere se o Claude terminou (resultado.json no pacote) e avisa no canto da tela.
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

from interface import tema
from interface.menus import ligar_botao_direito, montar_menu
from interface.utilidades import abrir, em_segundo_plano, mostrar_na_pasta
from publicacao import claude_pc, fila
from publicacao.horario import texto_horario
from publicacao.pacote import texto_pedido

CORES = {"na fila": tema.TEXTO, "enviando": tema.DESTAQUE_TEXTO, "agendado": tema.VERDE, "publicado": tema.TEXTO_2,
         "erro": tema.VERMELHO}  # fmt: skip
TEXTO_STATUS = {"na fila": "na fila", "enviando": "com o Claude...", "agendado": "✓ agendado",
                "publicado": "✓ no ar", "erro": "⚠ erro"}  # fmt: skip


class PaginaPublicacao(tk.Frame):
    def __init__(self, studio, pai):
        super().__init__(pai, bg=tema.FUNDO)
        self.studio = studio
        topo = tema.quadro(self)
        topo.pack(fill="x", padx=tema.ESP_XG + tema.ESP_M, pady=(tema.ESP_XG, tema.ESP_M))
        tema.rotulo(topo, "Publicação", "titulo").pack(side="left")
        tema.rotulo(topo, "   a fila do YouTube", "secundario").pack(side="left", pady=(8, 0))
        ttk.Button(topo, text="Publicar todos os Shorts prontos", style="Passo.TButton",
                   command=studio.publicar_todos_os_shorts).pack(side="right")  # fmt: skip
        ttk.Button(topo, text="Apagar tudo", command=self.apagar_tudo).pack(side="right", padx=(8, 0))
        ttk.Button(topo, text="Limpar a lista", command=self.limpar_lista).pack(side="right", padx=8)
        self.btn_escondidos = ttk.Button(topo, text="Mostrar os escondidos", command=self.mostrar_escondidos)
        self.lbl_modo = tema.rotulo(self, "", "secundario")
        self.lbl_modo.pack(fill="x", padx=tema.ESP_XG + tema.ESP_M)

        # 1.18.1 (desenho "Grafite + Foco"): a fila fica num cartao com borda fina
        quadro = tema.cartao(self, padx=tema.ESP_M, pady=tema.ESP_M)
        quadro.pack(fill="both", expand=True, padx=tema.ESP_XG + tema.ESP_M, pady=(tema.ESP_G, tema.ESP_XG))
        colunas = (("quando", "Quando (Brasília)", 170), ("tipo", "Tipo", 70), ("titulo", "Título", 380),
                   ("status", "Situação", 130), ("link", "Link", 200))  # fmt: skip
        self.tree = ttk.Treeview(quadro, columns=[c[0] for c in colunas], show="headings", selectmode="extended")
        for col, titulo, largura in colunas:
            self.tree.heading(col, text=titulo, anchor="w")
            self.tree.column(col, width=largura, anchor="w", stretch=(col == "titulo"))
        for status, cor in CORES.items():
            self.tree.tag_configure(status, foreground=cor)
        barra = ttk.Scrollbar(quadro, command=self.tree.yview)
        self.tree.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.abrir_item())
        self.tree.bind("<Delete>", lambda e: self.tirar_da_fila())
        # varios de uma vez: Ctrl + clique, Shift + clique, Ctrl + A (antes era um por vez)
        self.tree.bind("<Control-a>", lambda e: (self.tree.selection_set(self.tree.get_children()), "break")[1])
        self.tree.bind("<Control-A>", lambda e: (self.tree.selection_set(self.tree.get_children()), "break")[1])
        ligar_botao_direito(self.tree, self.menu_do_item)
        self.lbl_vazio = tk.Label(quadro, bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_GRANDE, justify="center",
                                  text="Nada na fila ainda.\nRevise um Short e clique em Publicar, ou use "
                                  '"Publicar todos os Shorts prontos".')  # fmt: skip
        self.lbl_erro = tk.Label(self, text="", bg=tema.FUNDO, fg=tema.VERMELHO, font=tema.F_TEXTO, anchor="w",
                                 justify="left", wraplength=900)  # fmt: skip
        self.lbl_erro.pack(fill="x", padx=tema.ESPACO * 2, pady=(0, tema.ESPACO))
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.mostrar_erro())
        self.atualizar_lista()

    # ---------------------------------------------------------- lista
    def preencher(self, _projetos=None):
        self.atualizar_lista()

    def ao_mostrar(self):
        self.conferir()
        self.atualizar_lista()

    def atualizar_lista(self):
        modo = claude_pc.modo_efetivo()
        self.lbl_modo.config(text="Shorts às 12:00 (Brasília), um por dia.   Vai por: "
                             + ("Claude Code + Claude in Chrome" if modo == "claude_code" else "Cowork / app do Claude")
                             + ".   Botão direito num vídeo: mais opções.")  # fmt: skip
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        todos = fila.ordenados()
        itens = [i for i in todos if not i.get("oculto")]
        escondidos = len(todos) - len(itens)
        if escondidos:
            self.btn_escondidos.configure(text=f"Mostrar os escondidos ({escondidos})")
            self.btn_escondidos.pack(side="right")
        else:
            self.btn_escondidos.pack_forget()
        ativos = [i for i in itens if i["status"] != "publicado"]
        no_ar = [i for i in itens if i["status"] == "publicado"][::-1]  # os mais recentes primeiro
        for i in ativos + no_ar:
            self.tree.insert("", "end", iid=i["id"], tags=(i["status"],), values=(
                texto_horario(i["horario"]), "Short" if i["tipo"] == "short" else "Longo", fila.titulo_na_lista(i),
                TEXTO_STATUS.get(i["status"], i["status"]), i.get("link") or ""))  # fmt: skip
        manter = [i for i in sel if self.tree.exists(i)]
        if manter:
            self.tree.selection_set(manter)
        if itens:
            self.lbl_vazio.place_forget()
        else:
            self.lbl_vazio.place(relx=0.5, rely=0.4, anchor="center")
        self.mostrar_erro()

    def selecionados(self) -> list:
        """Os itens selecionados na lista (pode ser mais de um)."""
        return [it for it in (fila.pegar(i) for i in self.tree.selection()) if it]

    def selecionado(self):
        sel = self.tree.selection()
        return fila.pegar(sel[0]) if sel else None

    def mostrar_erro(self):
        it = self.selecionado()
        self.lbl_erro.config(text=f"Erro em \"{it['titulo']}\": {it['erro']}" if it and it.get("erro") else "")

    def conferir(self):
        """Ve se o Claude terminou algum (resultado.json) e se algum ja entrou no ar. Avisa no canto."""
        from publicacao.rascunhos import marcar_no_projeto

        try:
            mudados = fila.conferir()
        except Exception:
            return
        for item, _antes in mudados:
            if item["status"] in ("agendado", "publicado"):
                marcar_no_projeto(item)
            if item["status"] == "agendado":
                self.studio.notificar(f"Agendado: {item['titulo'][:50]}\n{texto_horario(item['horario'])}", "ok", 7)
            elif item["status"] == "erro":
                self.studio.notificar(f"Erro ao publicar: {item['titulo'][:50]}\n{item['erro'][:120]}", "erro", 9)
        if mudados:
            self.atualizar_lista()
            self.studio.pedir_atualizacao()

    # ---------------------------------------------------------- botao direito
    def menu_do_item(self, evento):
        linha = self.tree.identify_row(evento.y)
        if not linha:
            return None
        if linha not in self.tree.selection():  # clicou fora da selecao: so ele
            self.tree.selection_set(linha)
        sel = self.selecionados()
        it = fila.pegar(linha)
        if not it:
            return None
        if len(sel) > 1:  # varios selecionados: as acoes valem para todos
            podem = [i for i in sel if i["status"] in ("na fila", "enviando", "erro")]
            return montar_menu(self, [
                (tema.com_icone("enviar", f"Mandar para o Claude de novo ({len(podem)})"), self.mandar_de_novo if podem else None),
                (tema.com_icone("feito", f"Marcar como publicados ({len(sel)})"), self.marcar_publicado),
                None,
                (tema.com_icone("excluir", f"Tirar da fila ({len(sel)})"), self.tirar_da_fila, "Delete"),
            ])  # fmt: skip
        pode_mandar = it["status"] in ("na fila", "enviando", "erro")
        return montar_menu(self, [
            (tema.com_icone("link", "Abrir no YouTube"), (lambda: webbrowser.open(it["link"])) if it.get("link") else None),
            (tema.com_icone("pasta", "Abrir o pacote"), (lambda: abrir(it["pacote"])) if it.get("pacote") else None),
            (tema.com_icone("assistir", "Assistir o vídeo"), lambda: abrir(it.get("video_pacote") or it["video"])),
            (tema.com_icone("pasta", "Mostrar o vídeo na pasta"), lambda: mostrar_na_pasta(Path(it["video"]))),
            None,
            (tema.com_icone("copiar", "Copiar pedido para o Claude"), self.copiar_pedido if it.get("pacote") else None),
            (tema.com_icone("enviar", "Mandar para o Claude de novo"), self.mandar_de_novo if pode_mandar else None),
            (tema.com_icone("enviar", "Mandar de novo todos os com erro ou parados"), self.mandar_de_novo_todos),
            None,
            (tema.com_icone("feito", "Marcar como agendado (já fiz)"), self.marcar_agendado if it["status"] != "publicado" else None),
            (tema.com_icone("feito", "Marcar como publicado"), self.marcar_publicado if it["status"] != "publicado" else None),
            None,
            (tema.com_icone("excluir", "Tirar da fila"), self.tirar_da_fila, "Delete"),
        ])  # fmt: skip

    def abrir_item(self):
        it = self.selecionado()
        if not it:
            return
        if it.get("link"):
            webbrowser.open(it["link"])
        elif it.get("pacote"):
            abrir(it["pacote"])

    def copiar_pedido(self):
        it = self.selecionado()
        if it:
            self.studio.copiar(texto_pedido([it]))
            self.studio.notificar("Pedido copiado. Cole (Ctrl+V) na conversa com o Claude.", "info")

    def mandar_de_novo(self):
        itens = [i for i in self.selecionados() if i["status"] in ("na fila", "enviando", "erro")]
        if not itens:
            return
        if any(i["status"] == "enviando" for i in itens) and not messagebox.askyesno(
            "Mandar de novo", "Algum desses vídeos já foi mandado para o Claude e ele pode estar trabalhando nele "
            "agora.\n\nMandar de novo mesmo assim? (Confira no YouTube Studio se ele já não foi agendado, para não "
            "subir duas vezes.)", parent=self):  # fmt: skip
            return
        self._mandar(itens)

    def mandar_de_novo_todos(self):
        """Todos os que deram erro ou ficaram parados "com o Claude..." de uma vez: os videos vao juntos para a
        pasta ENVIAR ESTES VIDEOS (voce arrasta todos de uma vez para o YouTube Studio)."""
        itens = [i for i in fila.ordenados() if i["status"] in ("erro", "enviando") and not i.get("oculto")]
        if not itens:
            self.studio.notificar("Nenhum vídeo com erro ou parado com o Claude.", "info")
            return
        if not messagebox.askyesno(
            "Mandar de novo", f"Mandar de novo os {len(itens)} vídeo(s) com erro ou parados \"com o Claude...\"?\n\n"
            "Antes, confira no YouTube Studio se algum já não foi agendado, para não subir duas vezes.", parent=self):  # fmt: skip
            return
        self._mandar(itens)

    def _mandar(self, itens: list):
        self.studio.notificar("Montando os pacotes de novo...", "info", 3)

        def pacotes_prontos(resultado):
            """Montar o pacote pode copiar o video inteiro (outro disco): por isso roda em segundo plano."""
            try:
                if isinstance(resultado, Exception):
                    raise resultado
                r = claude_pc.enviar(itens, copiar=self.studio.copiar)
            except (RuntimeError, OSError) as e:
                for it in itens:
                    fila.atualizar(it["id"], status="erro", erro=str(e))
                messagebox.showerror("Mandar de novo", str(e), parent=self)
                self.atualizar_lista()
                return
            self.atualizar_lista()
            if r["modo"] == "cowork":
                messagebox.showinfo("Mandar de novo", r["aviso"], parent=self)
            else:
                self.studio.notificar(r["aviso"], "info", 10)

        em_segundo_plano(self.studio.raiz, lambda: claude_pc.preparar(itens), pacotes_prontos)

    def marcar_agendado(self):
        from publicacao.rascunhos import marcar_no_projeto

        it = self.selecionado()
        if not it:
            return
        link = simpledialog.askstring("Marcar como agendado", "Link do vídeo no YouTube (pode deixar vazio):",
                                      initialvalue=it.get("link", ""), parent=self)  # fmt: skip
        if link is None:
            return
        it = fila.atualizar(it["id"], status="agendado", link=link.strip(), erro="")
        marcar_no_projeto(it)
        self.atualizar_lista()
        self.studio.pedir_atualizacao()

    def marcar_publicado(self):
        from publicacao.rascunhos import marcar_no_projeto

        for it in self.selecionados():
            if it["status"] != "publicado":
                marcar_no_projeto(fila.atualizar(it["id"], status="publicado", erro=""))
        self.atualizar_lista()
        self.studio.pedir_atualizacao()

    def limpar_lista(self):
        """Esconde os agendados, os no ar e os com erro (nada e apagado; veja fila.limpar_concluidos)."""
        n = sum(1 for i in fila.itens() if i["status"] in fila.CONCLUIDOS and not i.get("oculto"))
        if not n:
            self.studio.notificar("Nada para limpar: só ficaram vídeos ainda na fila ou com o Claude.", "info")
            return
        if not messagebox.askyesno("Limpar a lista", f"Tirar da lista os {n} vídeo(s) agendados, no ar ou com erro?"
                                   "\n\nNão cancela nada no YouTube. Os que ainda estão na fila ou com o Claude "
                                   "continuam aparecendo, e os dias já ocupados continuam valendo para os próximos "
                                   "Shorts. Dá para ver de novo em \"Mostrar os escondidos\".", parent=self):  # fmt: skip
            return
        fila.limpar_concluidos()
        self.atualizar_lista()
        self.studio.notificar(f"Lista limpa: {n} vídeo(s) escondidos.", "ok")

    def apagar_tudo(self):
        """Tira DE VEZ todos os videos da fila (inclusive os escondidos) e manda os pacotes deles para a Lixeira."""
        from nucleo.limpeza import tamanho_txt
        from publicacao import pacote

        n = len(fila.itens())
        if not n:
            self.studio.notificar("A fila já está vazia.", "info")
            return
        if not messagebox.askyesno("Apagar tudo", f"Apagar de vez os {n} vídeo(s) da fila, inclusive os escondidos, "
                                   "os agendados e os que ainda estão na fila?\n\n"
                                   "⚠ Não cancela nada no YouTube: se precisar, apague o agendamento no YouTube Studio."
                                   "\n⚠ Os dias desses Shorts deixam de contar como ocupados (o próximo Short pode cair "
                                   "num dia que já tem Short) e eles somem da aba Reels e TikTok."
                                   "\n\nOs pacotes de publicação vão para a Lixeira. Os vídeos em si continuam na pasta."
                                   "\n\nNão dá para desfazer.", parent=self, icon="warning"):  # fmt: skip
            return
        tirados = fila.apagar_tudo()
        pares = [(i["id"], pasta) for i in tirados if (pasta := pacote.pasta_segura(i))]
        self.atualizar_lista()
        self.studio.pedir_atualizacao()
        if not pares:
            self.studio.notificar(f"Fila apagada: {n} vídeo(s) tirados.", "ok")
            return

        def pronto(resultado):
            if isinstance(resultado, Exception):
                self.studio.notificar(f"Fila apagada, mas os pacotes não foram para a Lixeira: {resultado}", "erro", 9)
                return
            livre = sum(b for _, ok, b in resultado if ok)
            presos = sum(1 for _, ok, _ in resultado if not ok)
            texto = f"Fila apagada: {n} vídeo(s) tirados. Pacotes na Lixeira ({tamanho_txt(livre)})."
            if presos:
                texto += f"\n{presos} pacote(s) estavam em uso e ficaram na pasta publicar."
            self.studio.notificar(texto, "ok", 8)

        em_segundo_plano(self.studio.raiz, lambda: pacote.mandar_pacotes_para_lixeira(pares), pronto)

    def mostrar_escondidos(self):
        fila.mostrar_escondidos()
        self.atualizar_lista()

    def tirar_da_fila(self):
        itens = self.selecionados()
        if not itens:
            return
        aviso = ""
        if any(i["status"] in ("enviando", "agendado") for i in itens):
            aviso = ("\n\n⚠ Algum já foi para o Claude / YouTube. Tirar da fila NÃO cancela no YouTube: "
                     "se precisar, apague o agendamento no YouTube Studio.")  # fmt: skip
        nome = f"\"{itens[0]['titulo']}\"" if len(itens) == 1 else f"os {len(itens)} vídeos selecionados"
        if not messagebox.askyesno("Tirar da fila", f"Tirar {nome} da fila?{aviso}\n\n"
                                   "O vídeo e o pacote continuam na pasta.", parent=self):  # fmt: skip
            return
        for it in itens:
            fila.remover(it["id"])
        self.atualizar_lista()
        self.studio.pedir_atualizacao()
