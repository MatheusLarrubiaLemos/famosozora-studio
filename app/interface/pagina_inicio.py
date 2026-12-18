# Tela "Inicio" no layout "Grafite + Foco" (1.18.1, o desenho aprovado): em cima a busca (Ctrl+K); o que da para
# CONTINUAR (lote parado, episodio pela metade, versao nova); o PROXIMO PASSO em letra grande, com as etapas da live e
# o botao de fazer; lado a lado o que vem DEPOIS e o que esta RODANDO AGORA; embaixo os PROXIMOS 7 DIAS.
# A ordem dos passos e a mesma da interface nova (interface_web/inicio.py: do mais perto de ir ao ar para o mais
# longe). Clicar num passo leva direto para a tela certa, com o projeto ja selecionado.
import tkinter as tk
from tkinter import messagebox, ttk

from interface import tema
from interface.menus import ligar_botao_direito, montar_menu
from interface.utilidades import mostrar_na_pasta
from interface_web.inicio import proximos_passos
from nucleo.projetos import videos_sem_projeto  # noqa: F401  (mora em nucleo/projetos.py desde a 1.18.0)
from publicacao.semana import dias_da_semana  # noqa: F401  (mora em publicacao/semana.py desde a 1.18.0)

MAXIMO_DEPOIS = 3  # quantos passos aparecem no "Depois"
# o texto do botao de cada passo (tipo, codigo) -> rotulo
BOTOES = {("shorts", "revisar"): "Revisar os Shorts", ("shorts", "gerar"): "Gerar os Shorts",
          ("shorts", "cortes"): "Escolher os cortes", ("shorts", "transcrever"): "Transcrever",
          ("longo", "revisar"): "Revisar a edição", ("longo", "publicar"): "Publicar",
          ("video", "transcrever"): "Transcrever"}  # fmt: skip


def proximos_agendamentos() -> list:
    """Itens da fila de publicacao que ainda vao sair: [(quando, texto)]."""
    try:
        from publicacao import fila
    except Exception:
        return []
    try:
        return [(item["horario"], item) for item in fila.proximos()]
    except Exception:
        return []


class PaginaInicio(tk.Frame):
    """Inicio (1.13.0), de cima para baixo: o que da para CONTINUAR (lote parado, episodio pela metade, versao
    nova: antes eram perguntas que pulavam sozinhas ao abrir), o que esta RODANDO AGORA, a faixa dos PROXIMOS 7 DIAS
    (o dia sem Short aparece vazio, com borda tracejada) e os cartoes do que esta pendente."""

    def __init__(self, studio, pai):
        super().__init__(pai, bg=tema.FUNDO)
        self.studio = studio
        self._sinal_rodando = None
        self._sinal_semana = None
        self.passos = []
        self.pulados = 0  # "Pular para o proximo" anda na lista sem mudar nada nos arquivos
        margem = tema.ESP_XG + tema.ESP_M
        # topo: busca (Ctrl+K) a esquerda, botoes discretos a direita
        topo = tema.quadro(self)
        topo.pack(fill="x", padx=margem, pady=(tema.ESP_XG, tema.ESP_G))
        self._montar_busca(topo)
        ttk.Button(topo, text="+  Adicionar live", style="Extra.TButton", command=studio.adicionar_video).pack(
            side="right"
        )
        # 1.18.0: o Inicio da interface nova (HTML no pywebview), numa janela a parte. Plano: docs/INTERFACE_NOVA.md
        ttk.Button(topo, text="Início novo (em teste)", style="Extra.TButton", command=self.abrir_inicio_novo).pack(
            side="right", padx=(0, tema.ESP_M)
        )
        self.lbl_resumo = tema.rotulo(topo, "", "secundario")
        self.lbl_resumo.pack(side="right", padx=tema.ESP_G)
        corpo = tema.quadro(self)
        corpo.pack(fill="both", expand=True, padx=margem, pady=(0, tema.ESP_G))
        # cada parte fica num quadro proprio (vazio = some sem baguncar a ordem)
        self.area_continuar = tema.quadro(corpo)
        self.area_continuar.pack(fill="x")
        self.area_dica = tema.quadro(corpo)
        self.area_dica.pack(fill="x")
        self.dica = tema.rotulo(self.area_dica, "Dica: arraste um vídeo para esta janela para criar um projeto.",
                                "secundario")  # fmt: skip
        self._montar_passo(corpo)
        duas = tema.quadro(corpo)
        duas.pack(fill="x", pady=(0, tema.ESP_G))
        duas.columnconfigure(0, weight=1, uniform="duas")
        duas.columnconfigure(1, weight=1, uniform="duas")
        self._montar_depois(duas)
        self._montar_rodando(duas)
        self._montar_semana(corpo)

    # ---------------------------------------------------------- busca (Ctrl+K)
    def _montar_busca(self, pai):
        caixa = tk.Frame(pai, bg=tema.PAINEL, highlightbackground=tema.BORDA, highlightthickness=1)
        caixa.pack(side="left")
        tk.Label(caixa, text="⌕", bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_GRANDE).pack(side="left", padx=(12, 4))
        self.busca = tk.Entry(caixa, bg=tema.PAINEL, fg=tema.TEXTO, insertbackground=tema.TEXTO, relief="flat",
                              font=tema.F_TEXTO, width=38, highlightthickness=0)  # fmt: skip
        self.busca.pack(side="left", ipady=9)
        tk.Label(caixa, text="Ctrl K", bg=tema.BOTAO, fg=tema.TEXTO_2, font=tema.F_PEQUENA, padx=6).pack(
            side="left", padx=10
        )
        self._dica_busca = "Buscar live, Short ou ação…"
        self._mostrar_dica_busca()
        self.busca.bind("<FocusIn>", lambda e: self._tirar_dica_busca())
        self.busca.bind("<FocusOut>", lambda e: (self._mostrar_dica_busca(), self.after(150, self._fechar_busca)))
        self.busca.bind("<KeyRelease>", self._ao_digitar)
        self.busca.bind("<Down>", lambda e: self._mover_busca(1))
        self.busca.bind("<Up>", lambda e: self._mover_busca(-1))
        self.busca.bind("<Return>", lambda e: self._escolher_busca())
        self.busca.bind("<Escape>", lambda e: (self._fechar_busca(), self.focus_set()))
        self.lista_busca = tk.Listbox(self, bg=tema.PAINEL, fg=tema.TEXTO, selectbackground=tema.SELECAO,
                                      selectforeground=tema.TEXTO, font=tema.F_TEXTO, relief="flat", activestyle="none",
                                      highlightthickness=1, highlightbackground=tema.BALAO_BORDA, height=8)  # fmt: skip
        self.lista_busca.bind("<ButtonRelease-1>", lambda e: self._escolher_busca())
        self._achados = []
        self.caixa_busca = caixa
        try:
            self.studio.raiz.bind("<Control-k>", self.abrir_busca, add="+")
            self.studio.raiz.bind("<Control-K>", self.abrir_busca, add="+")
        except (AttributeError, tk.TclError):
            pass

    def _mostrar_dica_busca(self):
        if not self.busca.get():
            self.busca.insert(0, self._dica_busca)
            self.busca.config(fg=tema.TEXTO_2)

    def _tirar_dica_busca(self):
        if self.busca.get() == self._dica_busca:
            self.busca.delete(0, "end")
        self.busca.config(fg=tema.TEXTO)

    def abrir_busca(self, evento=None):
        """Ctrl+K: vai para o Inicio e poe o cursor na busca (menos quando voce esta digitando em outro campo)."""
        foco = self.focus_get()
        if foco is not None and foco is not self.busca and foco.winfo_class() in ("Entry", "TEntry", "Text"):
            return None
        self.studio.mostrar("inicio")
        self.busca.focus_set()
        self._ao_digitar()
        return "break"

    def _opcoes_busca(self) -> list:
        """[(texto, onde, acao)]: os passos, as lives e as telas."""
        opcoes = [(p["titulo"], "próximo passo", lambda p=p: self.fazer(p)) for p in self.passos]
        for nome, i in sorted(getattr(self.studio, "projetos", {}).items()):
            aba = "longos" if i.get("tipo") == "compilacao" else "shorts"
            opcoes.append((nome, "live", lambda n=nome, a=aba: self.studio.mostrar(a, n)))
        for codigo, texto, _ in getattr(self.studio, "telas_barra", []):
            opcoes.append((texto, "tela", lambda c=codigo: self.studio.mostrar(c)))
        return opcoes

    def _ao_digitar(self, evento=None):
        if evento is not None and evento.keysym in ("Up", "Down", "Return", "Escape"):
            return
        texto = self.busca.get()
        texto = "" if texto == self._dica_busca else texto
        termos = _sem_acento(texto).split()
        self._achados = [o for o in self._opcoes_busca() if all(t in _sem_acento(o[0] + " " + o[1]) for t in termos)]
        self._achados = self._achados[:12]
        self.lista_busca.delete(0, "end")
        for titulo, onde, _ in self._achados:
            self.lista_busca.insert("end", f"  {_curto(titulo, 60)}   ·   {onde}")
        if not self._achados:
            self._fechar_busca()
            return
        self.lista_busca.selection_clear(0, "end")
        self.lista_busca.selection_set(0)
        self.update_idletasks()
        x = self.caixa_busca.winfo_rootx() - self.winfo_rootx()
        y = self.caixa_busca.winfo_rooty() - self.winfo_rooty() + self.caixa_busca.winfo_height() + 4
        self.lista_busca.config(height=min(10, len(self._achados)))
        self.lista_busca.place(x=x, y=y, width=max(self.caixa_busca.winfo_width(), 520))
        self.lista_busca.lift()

    def _mover_busca(self, passo: int):
        if not self._achados:
            return "break"
        atual = (self.lista_busca.curselection() or (0,))[0]
        novo = (atual + passo) % len(self._achados)
        self.lista_busca.selection_clear(0, "end")
        self.lista_busca.selection_set(novo)
        self.lista_busca.see(novo)
        return "break"

    def _escolher_busca(self):
        sel = self.lista_busca.curselection()
        if not self._achados or not sel:
            return
        acao = self._achados[sel[0]][2]
        self._fechar_busca()
        self.busca.delete(0, "end")
        self.focus_set()
        acao()

    def _fechar_busca(self):
        self.lista_busca.place_forget()

    # ---------------------------------------------------------- proximo passo (o "Foco")
    def _montar_passo(self, pai):
        c = tema.cartao(pai, padx=tema.ESP_XG + 4, pady=tema.ESP_XG)
        c.pack(fill="x", pady=(0, tema.ESP_G))
        botoes = tk.Frame(c, bg=tema.PAINEL)
        botoes.pack(side="right", padx=(tema.ESP_XG, 0))
        self.btn_passo = ttk.Button(botoes, text="Fazer", style="Grande.Passo.TButton",
                                    command=lambda: self.fazer(self.passo_atual()))  # fmt: skip
        self.btn_passo.pack(fill="x")
        self.btn_pular = ttk.Button(botoes, text="Pular para o próximo", style="Grande.Extra.TButton",
                                    command=self.pular)  # fmt: skip
        self.btn_pular.pack(fill="x", pady=(tema.ESP_M, 0))
        texto = tk.Frame(c, bg=tema.PAINEL)
        texto.pack(side="left", fill="both", expand=True)
        self.lbl_passo_rotulo = tema.rotulo(texto, "PRÓXIMO PASSO", "secao", fundo=tema.PAINEL)
        self.lbl_passo_rotulo.pack(fill="x")
        self.lbl_passo = tema.rotulo(texto, "", "passo", fundo=tema.PAINEL, wraplength=700)
        self.lbl_passo.pack(fill="x", pady=(tema.ESP_M, tema.ESP_P))
        self.lbl_passo_detalhe = tema.rotulo(texto, "", "secundario", fundo=tema.PAINEL)
        self.lbl_passo_detalhe.pack(fill="x")
        self.etapas = tk.Frame(texto, bg=tema.PAINEL)
        self.etapas.pack(fill="x", pady=(tema.ESP_M, 0))
        texto.bind("<Configure>", lambda e: self.lbl_passo.config(wraplength=max(300, e.width - 10)))

    def passo_atual(self):
        return self.passos[self.pulados % len(self.passos)] if self.passos else None

    def pular(self):
        self.pulados += 1
        self._desenhar_passo()

    def fazer(self, p):
        """O botao de um passo: leva para a tela certa com a live ja escolhida (ou transcreve o video novo)."""
        if not p:
            return
        if p["tipo"] == "video" and p.get("video"):
            from pathlib import Path

            self.studio.criar_projetos([Path(p["video"])])
        elif p["tipo"] == "longo":
            self.studio.mostrar("longos", p["projeto"])
        else:
            self.studio.mostrar("shorts", p["projeto"])

    def _desenhar_passo(self):
        p = self.passo_atual()
        for w in self.etapas.winfo_children():
            w.destroy()
        if not p:
            self.lbl_passo_rotulo.config(text="TUDO EM DIA")
            self.lbl_passo.config(text="Nada esperando por você")
            self.lbl_passo_detalhe.config(text="Clique em Adicionar live (ou arraste um vídeo para cá) para começar.")
            self.btn_passo.config(text="+  Adicionar live", command=self.studio.adicionar_video)
            self.btn_pular.state(["disabled"])
            return
        n = self.pulados % len(self.passos) + 1
        self.lbl_passo_rotulo.config(text=f"PRÓXIMO PASSO  ·  {n} DE {len(self.passos)}")
        self.lbl_passo.config(text=p["titulo"])
        self.lbl_passo_detalhe.config(text=p.get("detalhe") or "")
        self.btn_passo.config(text=BOTOES.get((p["tipo"], p["codigo"]), "Abrir") + "  →",
                              command=lambda: self.fazer(self.passo_atual()))  # fmt: skip
        self.btn_pular.state(["!disabled"] if len(self.passos) > 1 else ["disabled"])
        for k, e in enumerate(p.get("etapas") or []):
            if k:
                tk.Label(self.etapas, text="—", bg=tema.PAINEL, fg=tema.BORDA_TEXTO, font=tema.F_TEXTO).pack(
                    side="left", padx=4
                )
            cor_bola = tema.VERDE if e["feito"] else tema.DESTAQUE if e["vez"] else tema.BORDA_TEXTO
            tk.Label(self.etapas, text="○" if e["vez"] else "●", bg=tema.PAINEL, fg=cor_bola,
                     font=tema.F_TEXTO_NEGRITO if e["vez"] else tema.F_PEQUENA).pack(side="left")  # fmt: skip
            tk.Label(self.etapas, text=e["nome"], bg=tema.PAINEL, fg=tema.TEXTO if e["vez"] else tema.TEXTO_2,
                     font=tema.F_TEXTO_NEGRITO if e["vez"] else tema.F_TEXTO).pack(side="left", padx=(3, 0))  # fmt: skip

    # ---------------------------------------------------------- depois
    def _montar_depois(self, pai):
        c = tema.cartao(pai, padx=tema.ESP_G + 4, pady=tema.ESP_G)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, tema.ESP_G))
        cab = tk.Frame(c, bg=tema.PAINEL)
        cab.pack(fill="x", pady=(0, tema.ESP_M))
        tema.rotulo(cab, "Depois", "subtitulo", fundo=tema.PAINEL).pack(side="left")
        self.lbl_depois = tema.rotulo(cab, "", "secundario", fundo=tema.PAINEL)
        self.lbl_depois.pack(side="right")
        self.area_depois = tk.Frame(c, bg=tema.PAINEL)
        self.area_depois.pack(fill="both", expand=True)

    def _desenhar_depois(self):
        for w in self.area_depois.winfo_children():
            w.destroy()
        atual = self.passo_atual()
        outros = [p for p in self.passos if p is not atual][:MAXIMO_DEPOIS]
        resto = len(self.passos) - 1
        self.lbl_depois.config(text=f"{resto} pendente{'s' if resto != 1 else ''}" if resto > 0 else "")
        if not outros:
            tema.rotulo(self.area_depois, "Nada mais na fila.", "secundario", fundo=tema.PAINEL).pack(fill="x")
            return
        for p in outros:
            linha = tk.Frame(self.area_depois, bg=tema.PAINEL_2, padx=tema.ESP_G - 4, pady=tema.ESP_M)
            linha.pack(fill="x", pady=(0, tema.ESP_P + 2))
            ttk.Button(linha, text=BOTOES.get((p["tipo"], p["codigo"]), "Abrir"), style="Extra.TButton",
                       command=lambda p=p: self.fazer(p)).pack(side="right", padx=(tema.ESP_M, 0))  # fmt: skip
            textos = tk.Frame(linha, bg=tema.PAINEL_2)
            textos.pack(side="left", fill="x", expand=True)
            tk.Label(textos, text=_curto(p["titulo"], 60), bg=tema.PAINEL_2, fg=tema.TEXTO, font=tema.F_TEXTO_NEGRITO,
                     anchor="w").pack(fill="x")  # fmt: skip
            tk.Label(textos, text=p.get("detalhe") or "", bg=tema.PAINEL_2, fg=tema.TEXTO_2, font=tema.F_PEQUENA,
                     anchor="w").pack(fill="x")  # fmt: skip
            if p["tipo"] == "video" and p.get("video"):  # video novo: botao direito com transcrever/pasta/excluir
                from pathlib import Path

                v = Path(p["video"])
                itens = [(tema.com_icone("transcrever", "Transcrever"), lambda v=v: self.studio.criar_projetos([v])),
                         (tema.com_icone("pasta", "Mostrar na pasta"), lambda v=v: mostrar_na_pasta(v)), None,
                         (tema.com_icone("excluir", "Excluir vídeo (Lixeira)..."), lambda v=v: self.excluir_video(v))]  # fmt: skip
                for w in (linha, textos, *textos.winfo_children()):
                    ligar_botao_direito(w, lambda e, it=itens: montar_menu(self, it))

    # ---------------------------------------------------------- rodando agora (cartao fixo)
    def _montar_rodando(self, pai):
        c = tema.cartao(pai, padx=tema.ESP_G + 4, pady=tema.ESP_G)
        c.grid(row=0, column=1, sticky="nsew")
        tema.rotulo(c, "Rodando agora", "subtitulo", fundo=tema.PAINEL).pack(fill="x", pady=(0, tema.ESP_M))
        self.lbl_nada_rodando = tema.rotulo(c, "Nada rodando agora.", "secundario", fundo=tema.PAINEL)
        self.lbl_nada_rodando.pack(fill="x")
        self.area_rodando = tk.Frame(c, bg=tema.PAINEL)
        self.area_rodando.pack(fill="both", expand=True)

    def abrir_inicio_novo(self):
        from interface.utilidades import rodar_script

        rodar_script("interface_web.janela", console=False)

    def ao_mostrar(self):
        self.atualizar_continuar()
        self.atualizar_semana()
        self.atualizar_rodando()

    # ---------------------------------------------------------- continuar (lote parado, episodio, versao nova)
    def atualizar_continuar(self):
        """A faixa "Continuar": cada item com os seus botoes. Sem nada para continuar, ela some."""
        for w in self.area_continuar.winfo_children():
            w.destroy()
        try:
            itens = self.studio.itens_para_continuar()
        except Exception:
            itens = []
        self.itens_continuar = itens
        for item in itens:
            linha = tk.Frame(self.area_continuar, bg=tema.PAINEL, highlightbackground=tema.DESTAQUE,
                             highlightthickness=1)  # fmt: skip
            linha.pack(fill="x", pady=(0, tema.ESP_M))
            tk.Frame(linha, bg=tema.DESTAQUE, width=4).pack(side="left", fill="y")
            tk.Label(linha, text=item["texto"], bg=tema.PAINEL, fg=tema.TEXTO, font=tema.F_TEXTO_NEGRITO,
                     anchor="w", justify="left").pack(side="left", fill="x", expand=True, padx=tema.ESP_G,
                                                      pady=tema.ESP_M)  # fmt: skip
            for k, (rotulo, comando) in enumerate(reversed(item["botoes"])):
                estilo = "Passo.TButton" if k == 0 else "Extra.TButton"  # o ultimo da lista e o principal
                ttk.Button(linha, text=rotulo, style=estilo,
                           command=lambda c=comando: (c(), self.atualizar_continuar())).pack(
                    side="right", padx=(0, tema.ESP_M if k else tema.ESP_G - 4), pady=tema.ESP_M)  # fmt: skip

    # ---------------------------------------------------------- rodando agora
    def tarefas_rodando(self) -> list:
        """[{nome, frase, pct, falta, abrir}] das tarefas e do lote que estao rodando agora."""
        from interface import tela_tarefa

        saida = []
        if getattr(self.studio, "lote_atual", None) is not None and self.studio.lote_rodando():
            from shorts import lote as motor

            lote = self.studio.lote_atual.retrato()
            videos = [v for v in lote.get("videos", []) if v.get("etapa") != "pulado"]
            agora = next((v for v in videos if v.get("etapa") in motor.TRABALHANDO), None)
            feitos = sum(1 for v in videos if v.get("etapa") in ("pronto", "erro"))
            frase = f"vídeo {min(feitos + 1, len(videos))} de {len(videos)}"
            if agora:
                frase = f"{motor.ETAPAS[agora['etapa']][1].capitalize()} {agora['nome']} — {frase}"
            if lote.get("situacao") == "pausado":
                frase = "Pausado — " + frase
            falta = motor.tempo_restante(lote)
            saida.append({"nome": "Lote de Shorts", "frase": frase, "pct": 100 * motor.progresso_geral(lote),
                          "falta": f"falta {texto_tempo(falta)}" if falta is not None else "",
                          "abrir": self.studio.mostrar_lote})  # fmt: skip
        for t in tela_tarefa.rodando():
            r = t.andamento.retrato()
            saida.append({"nome": t.nome, "frase": r["frase"], "pct": r["pct"], "falta": r["texto_falta"],
                          "abrir": lambda t=t: self.studio.navegacao.mostrar(t.jan)})  # fmt: skip
        return saida

    def atualizar_rodando(self):
        """O cartao "Rodando agora" (some quando nao tem nada rodando). Com o Inicio na tela, confere a cada 1 s."""
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        tarefas = self.tarefas_rodando()
        sinal = [(t["nome"], t["frase"], None if t["pct"] is None else round(t["pct"]), t["falta"]) for t in tarefas]
        if sinal != self._sinal_rodando:
            self._sinal_rodando = sinal
            self._desenhar_rodando(tarefas)
        if self.winfo_ismapped():
            self._voltas = getattr(self, "_voltas", 0) + 1
            if self._voltas % 5 == 0:  # a fila de publicacao pode ter mudado (agendou um Short): a cada 5 s
                self.atualizar_semana()
            if getattr(self, "_laco", None):  # um laco so (o ao_mostrar chama de novo a cada vez que volta ao Inicio)
                self.after_cancel(self._laco)
            self._laco = self.after(1000, self._volta_do_laco)

    def _volta_do_laco(self):
        self._laco = None
        self.atualizar_rodando()

    def _desenhar_rodando(self, tarefas: list):
        for w in self.area_rodando.winfo_children():
            w.destroy()
        if not tarefas:
            if not self.lbl_nada_rodando.winfo_manager():
                self.lbl_nada_rodando.pack(fill="x", before=self.area_rodando)
            return
        self.lbl_nada_rodando.pack_forget()
        for k, t in enumerate(tarefas):
            bloco = tk.Frame(self.area_rodando, bg=tema.PAINEL, cursor="hand2")
            bloco.pack(fill="x", pady=(0 if k == 0 else tema.ESP_G, 0))
            numeros = tk.Frame(bloco, bg=tema.PAINEL)
            numeros.pack(fill="x")
            pct = "" if t["pct"] is None else f"{t['pct']:.0f}%"
            ws = [bloco, numeros]
            if pct:
                ws.append(tema.rotulo(numeros, pct, "numero", fundo=tema.PAINEL, cursor="hand2"))
                ws[-1].pack(side="left")
            ws.append(tema.rotulo(numeros, t["falta"], "secundario", fundo=tema.PAINEL, cursor="hand2"))
            ws[-1].pack(side="left", padx=(tema.ESP_M, 0), pady=(8, 0))
            ws.append(tema.rotulo(bloco, t["nome"], "negrito", fundo=tema.PAINEL, cursor="hand2"))
            ws[-1].pack(fill="x", pady=(2, 6))
            barra = ttk.Progressbar(bloco, mode="determinate", maximum=100, value=t["pct"] or 0)
            barra.pack(fill="x")
            ws.append(barra)
            ws.append(tema.rotulo(bloco, t["frase"], "secundario", fundo=tema.PAINEL, cursor="hand2"))
            ws[-1].pack(fill="x", pady=(6, 0))
            for w in ws:
                w.bind("<Button-1>", lambda e, f=t["abrir"]: f())

    # ---------------------------------------------------------- proximos 7 dias
    def _montar_semana(self, pai):
        c = tema.cartao(pai, padx=tema.ESP_G, pady=tema.ESP_M + 2)
        c.pack(fill="x", pady=(0, tema.ESP_G))
        cab = tk.Frame(c, bg=tema.PAINEL)
        cab.pack(fill="x", pady=(0, tema.ESP_M))
        tema.rotulo(cab, "Próximos 7 dias", "subtitulo", fundo=tema.PAINEL).pack(side="left")
        self.lbl_semana = tema.rotulo(cab, "", "pequeno", fundo=tema.PAINEL)
        self.lbl_semana.pack(side="left", padx=(tema.ESP_M + tema.ESP_P, 0), pady=(3, 0))
        dica = tema.rotulo(cab, "clique num dia para abrir a Publicação  ›", "pequeno", fundo=tema.PAINEL,
                           cursor="hand2")  # fmt: skip
        dica.pack(side="right")
        dica.bind("<Button-1>", lambda e: self.studio.mostrar("publicacao"))
        self.semana = tk.Frame(c, bg=tema.PAINEL)
        self.semana.pack(fill="x")
        self.dias = []
        for k in range(7):
            self.semana.columnconfigure(k, weight=1, uniform="dia")
            q = tk.Canvas(self.semana, bg=tema.PAINEL, width=60, height=ALTURA_DIA, highlightthickness=0, cursor="hand2")
            q.grid(row=0, column=k, sticky="nsew", padx=(0 if k == 0 else tema.ESP_P, 0))
            q.bind("<Configure>", lambda e, k=k: self._desenhar_dia(k))
            q.bind("<Button-1>", lambda e: self.studio.mostrar("publicacao"))
            self.dias.append(q)
        self._conteudo_dias = [None] * 7

    def atualizar_semana(self):
        dias = dias_da_semana()
        sinal = [(d["rotulo"], [(s.get("id"), s.get("titulo")) for s in d["shorts"]],
                  [(e.get("id"), e.get("titulo")) for e in d["longos"]]) for d in dias]  # fmt: skip
        if sinal == self._sinal_semana:
            return
        self._sinal_semana = sinal
        self._conteudo_dias = dias
        vazios = sum(1 for d in dias if not d["shorts"])
        self.lbl_semana.config(text=f"{vazios} dia(s) sem Short" if vazios else "um Short em cada dia",
                               fg=tema.AMARELO if vazios else tema.VERDE)  # fmt: skip
        for k in range(7):
            self._desenhar_dia(k)

    def _desenhar_dia(self, k: int):
        from interface.utilidades import imagem_do_video

        q, dia = self.dias[k], self._conteudo_dias[k]
        q.delete("all")
        if dia is None:
            return
        w, h = max(q.winfo_width(), 60), ALTURA_DIA
        vazio = not dia["shorts"] and not dia["longos"]
        if vazio:  # o buraco salta aos olhos: borda tracejada, sem fundo
            q.create_rectangle(2, 2, w - 2, h - 2, fill=tema.CAMPO, outline=tema.TEXTO_2, dash=(4, 3))
        else:  # hoje: borda laranja (como no desenho)
            q.create_rectangle(1, 1, w - 1, h - 1, fill=tema.CAMPO, outline=tema.DESTAQUE if dia["hoje"] else tema.BORDA)
        cor_dia = tema.DESTAQUE_TEXTO if dia["hoje"] else tema.TEXTO
        q.create_text(8, 7, text=dia["rotulo"], anchor="nw", fill=cor_dia, font=tema.F_TEXTO_NEGRITO)
        y = 30
        if dia["shorts"]:
            s = dia["shorts"][0]
            img = "" if getattr(self.studio, "sem_miniaturas", False) else imagem_do_video(
                self, s.get("video"), MINI_L, MINI_A, lambda k=k: self._desenhar_dia(k))  # fmt: skip
            if img:
                q.create_image(8, y, image=img, anchor="nw")
                q._img = img  # o tkinter precisa guardar a referencia
            else:
                q.create_rectangle(8, y, 8 + MINI_L, y + MINI_A, fill=tema.CAMPO, outline="")
            hora = _hora(s.get("horario"))
            q.create_text(14 + MINI_L, y, text=hora, anchor="nw", fill=tema.TEXTO_2, font=tema.F_PEQUENA)
            q.create_text(14 + MINI_L, y + 16, text=_curto(s.get("titulo", ""), 42), anchor="nw", fill=tema.TEXTO,
                          font=tema.F_PEQUENA, width=max(40, w - MINI_L - 20))  # fmt: skip
            if len(dia["shorts"]) > 1:
                q.create_text(14 + MINI_L, y + MINI_A - 2, text=f"+{len(dia['shorts']) - 1} Short(s)", anchor="sw",
                              fill=tema.TEXTO_2, font=tema.F_PEQUENA)  # fmt: skip
            y += MINI_A + 6
        else:
            q.create_text(w / 2, y + MINI_A / 2 - 4, text="sem Short", fill=tema.TEXTO_2, font=tema.F_TEXTO_NEGRITO)
            y += MINI_A + 6
        for e in dia["longos"][:1]:
            q.create_text(8, y, text="Episódio: " + _curto(_titulo_na_lista(e), 30), anchor="nw",
                          fill=tema.DESTAQUE_TEXTO, font=tema.F_PEQUENA, width=w - 14)  # fmt: skip

    # ---------------------------------------------------------- preencher
    def preencher(self, projetos: dict):
        soltos = videos_sem_projeto()
        atual = self.passo_atual()
        try:
            self.passos = proximos_passos(list(projetos.values()), soltos)
        except Exception:
            self.passos = []
        # o passo que estava na tela continua nela (a lista e refeita a cada 4 s)
        chaves = [(p["tipo"], p["codigo"], p["projeto"], p.get("video")) for p in self.passos]
        if atual is not None:
            chave = (atual["tipo"], atual["codigo"], atual["projeto"], atual.get("video"))
            self.pulados = chaves.index(chave) if chave in chaves else 0
        self._desenhar_passo()
        self._desenhar_depois()
        self.atualizar_semana()
        self.atualizar_continuar()
        # a dica de arrastar so aparece enquanto nao existe nenhum projeto
        if projetos or soltos:
            self.dica.pack_forget()
        elif not self.dica.winfo_manager():
            self.dica.pack(fill="x", pady=(0, tema.ESP_G))
        n = len(self.passos)
        self.lbl_resumo.config(text=f"{n} coisa(s) pendente(s)" if n else "Tudo em dia!")

    def excluir_video(self, video):
        if _excluir_video_confirmado(self, video):
            self.studio.atualizar()
            self.studio.notificar(f"{video.name} foi para a Lixeira.")


def _excluir_video_confirmado(pai, video) -> bool:
    from nucleo.limpeza import mandar_para_lixeira, tamanho_dos_itens, tamanho_txt

    if not messagebox.askyesno(
        "Excluir vídeo",
        f"Mandar o vídeo para a Lixeira?\n\n{video}\n\n{tamanho_txt(tamanho_dos_itens([video]))} vão ser liberados. "
        "Dá para restaurar pela Lixeira do Windows.",
        icon="warning", parent=pai,
    ):  # fmt: skip
        return False
    if not mandar_para_lixeira([video]):
        messagebox.showerror("Excluir vídeo", "Não consegui mandar para a Lixeira. O vídeo está aberto no player?",
                             parent=pai)  # fmt: skip
        return False
    return True


def _quando(horario) -> str:
    try:
        from publicacao.horario import texto_horario

        return texto_horario(horario)
    except Exception:
        return str(horario)


# ------------------------------------------------------------------ proximos 7 dias
ALTURA_DIA = 136
MINI_L, MINI_A = 45, 80  # miniatura do Short (em pe, 9:16)


def texto_tempo(segundos) -> str:
    from nucleo.progresso import texto_tempo as t

    return t(segundos)


def _hora(horario) -> str:
    try:
        from publicacao.horario import em_brasilia

        return em_brasilia(horario).strftime("%H:%M")
    except Exception:
        return ""


def _sem_acento(texto: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn").lower()


def _curto(texto: str, n: int) -> str:
    texto = " ".join(str(texto or "").split())
    return texto if len(texto) <= n else texto[: n - 1].rstrip() + "…"


def _titulo_na_lista(item: dict) -> str:
    """O titulo do episodio com "Ep 2 de 4 · " na frente (live separada em varios episodios)."""
    from publicacao import fila

    return fila.titulo_na_lista(item)
