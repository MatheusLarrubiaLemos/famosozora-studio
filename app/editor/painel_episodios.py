# Aba "Episodios" do editor (video longo): uma live grande pode virar VARIOS episodios.
# A lista mostra cada episodio com a duracao final (depois dos cortes), o titulo (editavel), o motivo que o Claude
# deu para dividir ali e se ja foi aprovado / gerado. Botoes: Assistir este episodio (toca o "Editado" so naquele
# intervalo), Aprovar, Juntar com o proximo, Dividir aqui (no ponto atual), Pedir de novo ao Claude, Gerar os
# episodios aprovados e Gerar so este. As contas ficam no editor/estado.py (com Ctrl+Z) e no
# videos_longos/episodios.py; quem gera e o videos_longos/editar_episodio.py (--episodio K), em outro processo.
# E uma "mistura" (mixin) da JanelaEditor: usa o estado, o player, o salvar e o resto da janela.
import tkinter as tk
from tkinter import messagebox, ttk

from interface import tema
from interface.dica import dica
from interface.utilidades import rodar_script
from nucleo.comum import tempo_txt
from videos_longos import episodios as eps

SITUACAO = {eps.GERADO: "gerado", eps.GERAR_DE_NOVO: "gerar de novo", eps.FALTA: ""}


def quando_pronto(funcao):
    """Botao apertado enquanto o editor ainda esta abrindo: so avisa (em vez de dar erro). Vale para todo o
    editor (a janela_editor.py tambem usa)."""

    def rodar(self, *a, **k):
        if self.estado is None or self.timeline is None:
            try:
                self.lbl_status.configure(text="Ainda abrindo o vídeo... espere um instante.")
            except tk.TclError:
                pass
            return None
        return funcao(self, *a, **k)

    rodar.__name__ = funcao.__name__
    rodar.__doc__ = funcao.__doc__
    return rodar


class EpisodiosDoEditor:
    # ================================================================ montagem
    def _montar_episodios(self, pai):
        topo = tk.Frame(pai, bg=tema.FUNDO)
        topo.pack(fill="x", pady=(6, 2))
        self.btn_separar = self._b(topo, "Separar em episódios", self.separar_episodios,
                                   "O Claude lê a live (já sem o que sai) e sugere onde dividir em episódios, com "
                                   "título e motivo. Sem o Claude no PC, o Studio marca lugares bons para dividir "
                                   "(pausas e cortes grandes) e você divide onde quiser.")  # fmt: skip
        self.btn_separar.pack(side="left")
        self.lbl_eps = tk.Label(pai, text="", bg=tema.FUNDO, fg=tema.TEXTO_2, font=tema.F_PEQUENA, anchor="w",
                                justify="left", wraplength=320)  # fmt: skip
        self.lbl_eps.pack(fill="x")
        dica(self.lbl_eps, "Para ajustar onde um episódio acaba, arraste a divisa na faixa de episódios (a última "
             "faixa da linha do tempo). Ela gruda na borda dos cortes.")  # fmt: skip
        self.lbl_eps_aviso = tk.Label(pai, text="", bg=tema.FUNDO, fg=tema.AMARELO, font=tema.F_PEQUENA, anchor="w",
                                      justify="left", wraplength=320)  # fmt: skip
        self.lbl_eps_aviso.pack(fill="x")
        baixo = tk.Frame(pai, bg=tema.FUNDO)  # os botoes ficam sempre a vista (em tela pequena, a lista encolhe)
        baixo.pack(side="bottom", fill="x")
        quadro = tk.Frame(pai, bg=tema.FUNDO)
        quadro.pack(fill="both", expand=True, pady=2)
        self.lista_eps = ttk.Treeview(quadro, columns=("ep", "dur", "titulo", "situacao"), show="headings",
                                      selectmode="browse", height=6, style="Editor.Treeview")  # fmt: skip
        for col, texto, larg in (("ep", "Ep", 30), ("dur", "Duração", 60), ("titulo", "Título", 120),
                                 ("situacao", "Situação", 96)):  # fmt: skip
            self.lista_eps.heading(col, text=texto)
            self.lista_eps.column(col, width=larg, anchor="w", stretch=col == "titulo")
        barra = ttk.Scrollbar(quadro, command=self.lista_eps.yview)
        self.lista_eps.configure(yscrollcommand=barra.set)
        self.lista_eps.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        self.lista_eps.bind("<<TreeviewSelect>>", self._clicou_episodio)

        self._linha_titulo_ep = linha = tk.Frame(baixo, bg=tema.FUNDO)
        linha.pack(fill="x", pady=(4, 0))
        tk.Label(linha, text="Título:", bg=tema.FUNDO, fg=tema.TEXTO, font=tema.F_PEQUENA).pack(side="left")
        self.var_titulo_ep = tk.StringVar()
        self.campo_titulo_ep = ttk.Entry(linha, textvariable=self.var_titulo_ep, font=tema.F_PEQUENA)
        self.campo_titulo_ep.pack(side="left", fill="x", expand=True, padx=(4, 0))
        dica(self.campo_titulo_ep, "Título deste episódio no YouTube (Enter para guardar). Vazio = o título da "
             "live com \"(parte N)\".")  # fmt: skip
        self.campo_titulo_ep.bind("<Return>", lambda e: self._guardar_titulo_ep())
        self.campo_titulo_ep.bind("<FocusOut>", lambda e: self._guardar_titulo_ep())
        self.lbl_motivo_ep = tk.Label(baixo, text="", bg=tema.FUNDO, fg=tema.TEXTO_2, font=tema.F_PEQUENA, anchor="w",
                                      justify="left", wraplength=320)  # fmt: skip
        self.lbl_motivo_ep.pack(fill="x", pady=(2, 0))
        for rotulo in (self.lbl_eps, self.lbl_eps_aviso, self.lbl_motivo_ep):  # a quebra de linha segue a largura
            rotulo.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(120, e.width - 4)))

        botoes = tk.Frame(baixo, bg=tema.FUNDO)
        botoes.pack(fill="x", pady=(4, 0))
        self.btn_assistir_ep = self._b(
            botoes,
            "▶ Assistir este episódio",
            self.assistir_episodio,
            "Toca o episódio como vai ficar (sem o que sai), do começo ao fim dele",
        )
        self.btn_assistir_ep.pack(side="left")
        self.btn_aprovar_ep = self._b(
            botoes,
            "Aprovar",
            self.aprovar_episodio,
            "Aprovado = pode gerar. Mudar a divisa tira a aprovação dos dois lados.",
        )
        self.btn_aprovar_ep.pack(side="left", padx=4)
        botoes2 = tk.Frame(baixo, bg=tema.FUNDO)
        botoes2.pack(fill="x", pady=(2, 0))
        self._b(botoes2, "Juntar com o próximo", self.juntar_episodio, "Este episódio e o seguinte viram um só").pack(
            side="left"
        )
        self._b(botoes2, "Dividir aqui", self.dividir_aqui, "Divide o episódio no ponto onde o vídeo está agora "
                "(gruda na pausa entre palavras mais perto)").pack(side="left", padx=4)  # fmt: skip
        gerar = tk.Frame(baixo, bg=tema.FUNDO)
        gerar.pack(fill="x", pady=(6, 4))
        self.btn_gerar_aprovados = self._b(gerar, "Gerar os aprovados", self.gerar_aprovados,
                                           "Gera, um de cada vez, os aprovados que ainda não foram gerados (ou que "
                                           "mudaram). Dá para continuar de onde parou.", principal=True)  # fmt: skip
        self.btn_gerar_aprovados.pack(side="left")
        self._b(gerar, "Gerar só este", self.gerar_este, "Gera só o episódio escolhido na lista").pack(
            side="left", padx=4
        )

    # ================================================================ mostrar
    def _ep_atual(self) -> int:
        e = self.estado
        n = len(e.lista_episodios())
        k = e.episodio_sel if e.episodio_sel is not None else e.episodio_em(self.tempo())
        return min(max(0, k), n - 1)

    def atualizar_episodios(self):
        """Refaz a lista de episodios (duracoes, situacao) e os textos do painel."""
        if not self.estado or self.tipo != "longo" or not hasattr(self, "lista_eps"):
            return
        e = self.estado
        lista = e.lista_episodios()
        duracoes = e.duracoes_episodios()
        try:
            gerados = eps.situacao_gerados(self.pasta, lista)
        except Exception:
            gerados = [eps.FALTA] * len(lista)
        self._gerados = gerados
        self.lista_eps.delete(*self.lista_eps.get_children())
        for k, (ep, dur, ger) in enumerate(zip(lista, duracoes, gerados)):
            situacao = "aprovado" if ep.get("aprovado") else "falta aprovar"
            if SITUACAO[ger]:
                situacao += " · " + SITUACAO[ger]
            self.lista_eps.insert("", "end", iid=str(k), values=(k + 1, tempo_txt(dur), ep.get("titulo") or "(sem título)",
                                                                 situacao))  # fmt: skip
        k = self._ep_atual()
        e.episodio_sel = k  # o que a lista mostra escolhido e o que os botoes usam (mesmo sem clicar)
        if self.lista_eps.exists(str(k)):
            self.lista_eps.selection_set(str(k))  # o aviso de "selecionou" chega depois: _clicou_episodio ignora
        ep = lista[k]
        if ep["id"] != getattr(self, "_titulo_ep_id", None) or str(self.focus_get_seguro()) != str(
            self.campo_titulo_ep
        ):
            self.var_titulo_ep.set(ep.get("titulo") or "")
            self._titulo_ep_id = ep["id"]  # de qual episodio e o texto do campo (a lista pode mudar no meio)
        motivo = ep.get("motivo") or ""
        self.lbl_motivo_ep.configure(text=f"Por que dividir aqui: {motivo}" if motivo and k > 0 else
                                     ("Motivo: " + motivo if motivo else ""))  # fmt: skip
        if motivo and not self.lbl_motivo_ep.winfo_manager():  # sem motivo, a linha some (sobra lugar para a lista)
            self.lbl_motivo_ep.pack(fill="x", pady=(2, 0), after=self._linha_titulo_ep)
        elif not motivo:
            self.lbl_motivo_ep.pack_forget()
        self.btn_aprovar_ep.configure(text="Desaprovar" if ep.get("aprovado") else "Aprovar")
        n = len(lista)
        if n <= 1:
            self.lbl_eps.configure(text="A live inteira é um episódio. Para separar em vários: \"Separar em "
                                   "episódios\", ou leve o vídeo até o ponto e clique em \"Dividir aqui\".")  # fmt: skip
        else:
            aprovados = sum(1 for x in lista if x.get("aprovado"))
            feitos = sum(1 for g in gerados if g == eps.GERADO)
            self.lbl_eps.configure(text=f"{n} episódios · {aprovados} aprovado(s) · {feitos} gerado(s)")
        avisos = []
        minimo = eps.duracao_minima(self.cfg)
        curtos = eps.curtos(duracoes, minimo)
        if curtos:
            avisos.append(f"Curto (menos de {int(minimo // 60)} min): " + ", ".join(f"Ep {k + 1}" for k in curtos)
                          + ". Que tal juntar com o vizinho?")  # fmt: skip
        if any(g == eps.GERAR_DE_NOVO for g in gerados):
            avisos.append("A divisão mudou depois de gerar: gere de novo os marcados (o antigo vai para antigos).")
        self.lbl_eps_aviso.configure(text="\n".join(avisos))
        self.btn_separar.configure(text="Pedir de novo ao Claude" if n > 1 else "Separar em episódios")
        if getattr(self, "btn_exportar", None) is not None:
            self.btn_exportar.configure(text="Gerar os episódios aprovados" if n > 1 else "Gerar o episódio")

    def focus_get_seguro(self):
        try:
            return self.jan.focus_get()
        except (KeyError, tk.TclError):
            return None

    @quando_pronto
    def escolher_episodio(self, k: int):
        """Clicou no episodio k (na lista ou na faixa da timeline)."""
        if not self.estado:
            return
        self._guardar_titulo_ep()
        self.estado.episodio_sel = k
        if hasattr(self, "abas_direita"):
            self.abas_direita.select(self.aba_episodios)
        self.atualizar_episodios()
        self.timeline.desenhar()

    def _clicou_episodio(self, _evento=None):
        sel = self.lista_eps.selection()
        if not sel or not self.estado:
            return
        k = int(sel[0])
        if k == self.estado.episodio_sel:
            return
        self._guardar_titulo_ep()
        self.estado.episodio_sel = k
        ep = self.estado.lista_episodios()[k]
        self.pular(ep["inicio"])
        self.timeline.seguir(ep["inicio"])
        self.atualizar_episodios()
        self.timeline.desenhar()

    # ================================================================ acoes
    def _guardar_titulo_ep(self):
        """Guarda o que foi digitado no campo Titulo no episodio de quem o campo era (pelo id: se a lista mudou
        e ele nao existe mais, nao grava em outro)."""
        if not self.estado or not hasattr(self, "var_titulo_ep") or not self._viva():
            return
        ids = [ep["id"] for ep in self.estado.lista_episodios()]
        dono = getattr(self, "_titulo_ep_id", None)
        if dono not in ids:
            return
        k = ids.index(dono)
        atual = self.estado.lista_episodios()[k].get("titulo") or ""
        novo = self.var_titulo_ep.get().strip()
        if novo != atual:
            self.estado.renomear_episodio(k, novo)
            self._mudou()

    @quando_pronto
    def assistir_episodio(self, k: int | None = None):
        """Toca o "Editado" so no intervalo do episodio (pula os cortes e para no fim dele)."""
        if not self.estado or not self.player:
            return
        k = self._ep_atual() if k is None else k
        ep = self.estado.lista_episodios()[k]
        self.estado.episodio_sel = k
        if self.ver.get() != "editado":
            self._ver_como_ficou(True)
        self.player.ir(ep["inicio"])
        self._parar_em = ep["fim"]
        self.player.tocar()
        self.lbl_status.configure(text=f"Tocando o episódio {k + 1} como vai ficar (para no fim dele).")

    @quando_pronto
    def aprovar_episodio(self, k: int | None = None):
        k = self._ep_atual() if k is None else k
        ep = self.estado.lista_episodios()[k]
        self.estado.aprovar_episodio(k, not ep.get("aprovado"))
        self._mudou()

    @quando_pronto
    def juntar_episodio(self, k: int | None = None):
        k = self._ep_atual() if k is None else k
        erro = self.estado.juntar_episodio(k)
        if erro:
            self.lbl_status.configure(text=erro)
            return
        self._mudou()
        self.lbl_status.configure(text=f"Episódios {k + 1} e {k + 2} viraram um só (Ctrl+Z desfaz).")

    @quando_pronto
    def dividir_aqui(self, t: float | None = None):
        t = self.tempo() if t is None else t
        erro = self.estado.dividir_episodio(t)
        if erro:
            self.lbl_status.configure(text=erro)
            return
        self._mudou()
        n = len(self.estado.lista_episodios())
        self.lbl_status.configure(text=f"Dividido: agora são {n} episódios (Ctrl+Z desfaz).")

    @quando_pronto
    def separar_episodios(self):
        """Pede a divisao ao Claude (com o Claude no PC); sem ele, marca os lugares bons para dividir."""
        from interface.utilidades import janela_ja_aberta, lembrar_janela
        from nucleo import claude_local

        if not self.estado:
            return
        if self.estado.mudou_desde_salvar:
            self.salvar()  # o Claude le os cortes do edicao.json
        if not claude_local.disponivel():
            self.sugerir_pelos_sinais()
            return
        chave = ("claude", "episodios", str(self.pasta))
        if janela_ja_aberta(chave):
            self.studio.notificar("O Claude já está separando essa live. Acompanhe na janela dele.", "info")
            return
        if self.estado.varios_episodios() and not messagebox.askyesno(
                "Separar em episódios", f"Essa live já está separada em {len(self.estado.episodios)} episódios.\n\n"
                "Pedir a divisão de novo ao Claude? (a atual volta com Ctrl+Z)", parent=self.jan):  # fmt: skip
            return
        from interface.janela_claude import JanelaClaude
        from videos_longos.dividir_com_claude import sugerir_com_claude

        pasta, nome, cfg = self.pasta, self.info.get("nome", ""), self.cfg

        def trabalho(cancelar, progresso, avisar):
            return sugerir_com_claude(pasta, nome, cfg, cancelar, progresso, avisar)

        lembrar_janela(chave, JanelaClaude(
            self.studio, "Separar em episódios", f'O Claude está lendo "{nome}" (já sem o que sai) e procurando onde '
            "dividir em episódios: fim de um objetivo, volta de pausa, mudança de assunto. Você revisa antes de gerar.",
            trabalho, self._episodios_chegaram, self.jan))  # fmt: skip

    def _episodios_chegaram(self, resultado):
        from videos_longos.dividir_com_claude import salvar_divisao

        lista, avisos = resultado
        if not self._viva() or not self.estado:  # fechou o editor enquanto o Claude pensava
            from interface.utilidades import janela_ja_aberta

            outro = janela_ja_aberta(("editor", "longo", str(self.pasta)))  # abriu de novo: entrega para o novo
            if outro is not None and outro is not self and getattr(outro, "estado", None) is not None:
                outro._episodios_chegaram(resultado)
            else:  # nenhum editor aberto: grava direto (senao o salvar do editor gravaria por cima)
                salvar_divisao(self.pasta, lista)
            return
        self.estado.trocar_episodios(lista)
        self.estado.divisas_sugeridas = []
        self._mudou()
        if hasattr(self, "abas_direita"):
            self.abas_direita.select(self.aba_episodios)
        n = len(self.estado.lista_episodios())
        self.studio.notificar(f"O Claude sugeriu {n} episódio(s). Confira cada um e aprove.", "ok", 6)
        if avisos:
            self.lbl_aviso.configure(text="  ".join(avisos))

    def sugerir_pelos_sinais(self):
        """Sem o Claude: os lugares bons para dividir aparecem em amarelo na faixa de episodios."""
        from interface.utilidades import em_segundo_plano
        from videos_longos.dividir_com_claude import sugestoes_pelos_sinais

        pasta, cfg = self.pasta, self.cfg
        self.lbl_status.configure(text="Procurando lugares bons para dividir...")

        def chegou(lista):
            if not self._viva() or not self.estado:
                return
            if isinstance(lista, Exception):
                self.lbl_status.configure(text=f"Não consegui procurar: {lista}")
                return
            self.estado.divisas_sugeridas = lista
            self.timeline.desenhar()
            if hasattr(self, "abas_direita"):
                self.abas_direita.select(self.aba_episodios)
            if not lista:
                self.lbl_status.configure(text="Não achei pausa grande para dividir. Leve o vídeo até o ponto e "
                                          "clique em \"Dividir aqui\".")  # fmt: skip
                return
            self.lbl_status.configure(text=f"{len(lista)} lugar(es) bom(ns) para dividir, em amarelo na faixa de "
                                      "episódios. Clique num, depois em \"Dividir aqui\".")  # fmt: skip

        def procurar():
            try:
                return sugestoes_pelos_sinais(pasta, cfg)
            except Exception as erro:
                return erro

        em_segundo_plano(self.studio.raiz, procurar, chegou)

    # ================================================================ gerar
    def _pode_gerar(self, titulo: str) -> bool:
        """As mesmas perguntas de antes de gerar um episodio (sem outro, serie sem introducao, live sem analise)."""
        from videos_longos import outro as outro_mod

        arq, _, texto, _ = outro_mod.situacao(True)
        if not arq and not messagebox.askyesno(titulo, f"{texto}\n\nGerar sem o outro?", parent=self.jan):
            return False
        if self.serie.get() and not self.estado.introducao and not messagebox.askyesno(
                titulo, "É episódio de série e não tem introdução marcada.\n\nGerar assim mesmo?",
                parent=self.jan):  # fmt: skip
            return False
        if not self.estado.trechos and not messagebox.askyesno(
                titulo, "Esta live ainda não foi analisada e não tem nenhum corte marcado.\n\n"
                "Sem a análise, só saem as pausas sem fala. Para o Studio sugerir os cortes (partes paradas, papo fora "
                "do jogo...), clique em \"Analisar a live\" antes.\n\nGerar assim mesmo?", parent=self.jan):  # fmt: skip
            return False
        return True

    @quando_pronto
    def gerar_aprovados(self):
        """Gera (um processo, um episodio de cada vez) os aprovados que faltam ou que mudaram depois de gerar."""
        if not self.estado:
            return
        if not self.estado.varios_episodios():
            self.exportar()
            return
        self._guardar_titulo_ep()
        lista = self.estado.lista_episodios()
        gerados = eps.situacao_gerados(self.pasta, lista)
        aprovados = [k for k, ep in enumerate(lista) if ep.get("aprovado")]
        if not aprovados:
            messagebox.showinfo("Gerar os episódios", "Nenhum episódio aprovado ainda.\n\nConfira cada um (▶ Assistir "
                                "este episódio) e clique em \"Aprovar\".", parent=self.jan)  # fmt: skip
            return
        fazer = [k for k in aprovados if gerados[k] != eps.GERADO]
        if not fazer:
            if not messagebox.askyesno("Gerar os episódios", "Todos os aprovados já foram gerados.\n\nGerar de novo?",
                                       parent=self.jan):  # fmt: skip
                return
            fazer = aprovados
        if not self._pode_gerar("Gerar os episódios"):
            return
        if self.estado.mudou_desde_salvar:
            self.salvar()
        rodar_script("videos_longos.editar_episodio", self.pasta, "--episodio", ",".join(str(k + 1) for k in fazer))
        self.studio.notificar(f"Gerando {len(fazer)} episódio(s), um de cada vez (andamento em \"Abertas agora\").",
                              "ok")  # fmt: skip

    @quando_pronto
    def gerar_este(self, k: int | None = None):
        if not self.estado:
            return
        if not self.estado.varios_episodios():
            self.exportar()
            return
        self._guardar_titulo_ep()
        k = self._ep_atual() if k is None else k
        if not self._pode_gerar("Gerar o episódio"):
            return
        if self.estado.mudou_desde_salvar:
            self.salvar()
        rodar_script("videos_longos.editar_episodio", self.pasta, "--episodio", str(k + 1))
        self.studio.notificar(f'Gerando o episódio {k + 1} (andamento em "Abertas agora").', "ok")

    # ================================================================ botao direito
    def itens_de_episodio(self, t: float) -> list:
        """Os itens de episodio do botao direito da timeline (no ponto t)."""
        e = self.estado
        k = e.episodio_em(t)
        n = len(e.lista_episodios())
        itens = [("Dividir em episódios aqui", lambda: self.dividir_aqui(t))]
        if n > 1:
            ep = e.lista_episodios()[k]
            itens += [(f"Assistir o episódio {k + 1}", lambda: self.assistir_episodio(k)),
                      (("Desaprovar" if ep.get("aprovado") else "Aprovar") + f" o episódio {k + 1}",
                       lambda: (self.escolher_episodio(k), self.aprovar_episodio(k)))]  # fmt: skip
            if k + 1 < n:
                itens.append((f"Juntar o episódio {k + 1} com o próximo", lambda: self.juntar_episodio(k)))
            itens.append((f"Gerar só o episódio {k + 1}", lambda: self.gerar_este(k)))
        itens.append((tema.com_icone("claude", "Separar em episódios (pedir ao Claude)"), self.separar_episodios))
        return itens
