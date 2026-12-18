# Tela "Inicio": o que esta pendente agora. Desde a 1.13.0: o que da para continuar (lote parado, episodio pela
# metade, versao nova), o que esta rodando agora, a faixa dos proximos 7 dias (o dia sem Short aparece vazio) e os
# cartoes de videos para transcrever, Shorts para fazer e videos longos em andamento.
# Clicar num item leva direto para a tela certa, com o projeto ja selecionado.
import tkinter as tk
from tkinter import messagebox, ttk

from interface import tema
from interface.menus import ligar_botao_direito, montar_menu
from interface.utilidades import mostrar_na_pasta
from nucleo.comum import EXTENSOES_VIDEO, PASTA_SHORTS, PASTA_VIDEOS, nome_seguro

MAXIMO_POR_CARTAO = 6


def videos_sem_projeto() -> list:
    """Videos da pasta videos\\ que ainda nao viraram projeto transcrito."""
    if not PASTA_VIDEOS.exists():
        return []
    soltos = []
    for v in sorted(PASTA_VIDEOS.iterdir(), key=lambda f: f.stat().st_mtime, reverse=True):
        if v.is_file() and v.suffix.lower() in EXTENSOES_VIDEO and not v.name.startswith(("_", ".")):
            if not (PASTA_SHORTS / nome_seguro(v.stem) / "transcricao.json").exists():
                soltos.append(v)
    return soltos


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
        topo = tema.quadro(self)
        topo.pack(fill="x", padx=tema.ESP_XG + tema.ESP_M, pady=(tema.ESP_XG, tema.ESP_G))
        tema.rotulo(topo, "Início", "titulo").pack(side="left")
        self.lbl_resumo = tema.rotulo(topo, "", "secundario")
        self.lbl_resumo.pack(side="left", pady=(tema.ESP_M, 0), padx=(tema.ESP_M + tema.ESP_P, 0))
        ttk.Button(topo, text="+  Adicionar live", style="Passo.TButton", command=studio.adicionar_video).pack(
            side="right"
        )
        corpo = tema.quadro(self)
        corpo.pack(fill="both", expand=True, padx=tema.ESP_XG + tema.ESP_M, pady=(0, tema.ESP_G))
        # cada parte fica num quadro proprio (vazio = some sem baguncar a ordem)
        self.area_continuar = tema.quadro(corpo)
        self.area_continuar.pack(fill="x")
        self.area_rodando = tema.quadro(corpo)
        self.area_rodando.pack(fill="x")
        self.area_dica = tema.quadro(corpo)
        self.area_dica.pack(fill="x")
        self.dica = tema.rotulo(self.area_dica, "Dica: arraste um vídeo para esta janela para criar um projeto.",
                                "secundario")  # fmt: skip
        self._montar_semana(corpo)
        self.grade = tema.quadro(corpo)
        self.grade.pack(fill="both", expand=True)
        for k in range(3):
            self.grade.columnconfigure(k, weight=1, uniform="col")
        self.grade.rowconfigure(0, weight=1)
        self.cartoes = {}
        for k, (codigo, titulo) in enumerate([("transcrever", "Vídeos para transcrever"),
                                              ("shorts", "Shorts para fazer e revisar"),
                                              ("longos", "Vídeos longos em andamento")]):  # fmt: skip
            c = tema.cartao(self.grade, padx=tema.ESP_G, pady=tema.ESP_G - 2)
            c.grid(row=0, column=k, sticky="nsew", padx=(0, tema.ESP_G if k < 2 else 0))
            cab = tk.Frame(c, bg=tema.PAINEL)
            cab.pack(fill="x")
            tema.rotulo(cab, titulo, "subtitulo", fundo=tema.PAINEL).pack(side="left")
            contador = tk.Label(cab, text="0", bg=tema.BORDA, fg=tema.TEXTO, font=tema.F_TEXTO_NEGRITO,
                                padx=tema.ESP_M)  # fmt: skip
            contador.pack(side="right")
            corpo_c = tk.Frame(c, bg=tema.PAINEL)
            corpo_c.pack(fill="both", expand=True, pady=(tema.ESP_M + 2, 0))
            self.cartoes[codigo] = (contador, corpo_c)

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
            return
        c = tema.cartao(self.area_rodando, padx=tema.ESP_G, pady=tema.ESP_M + 2)
        c.pack(fill="x", pady=(0, tema.ESP_G))
        tema.rotulo(c, "Rodando agora", "subtitulo", fundo=tema.PAINEL).pack(fill="x", pady=(0, tema.ESP_P))
        for t in tarefas:
            linha = tk.Frame(c, bg=tema.PAINEL, cursor="hand2")
            linha.pack(fill="x", pady=tema.ESP_P)
            nome = tk.Label(linha, text=t["nome"], bg=tema.PAINEL, fg=tema.TEXTO, font=tema.F_TEXTO_NEGRITO,
                            anchor="w", width=24, cursor="hand2")  # fmt: skip
            nome.pack(side="left")
            pct = "" if t["pct"] is None else f"{t['pct']:.0f}%"
            dir_ = tk.Label(linha, text=f"{pct}   {t['falta']}".strip(), bg=tema.PAINEL, fg=tema.DESTAQUE_TEXTO,
                            font=tema.F_TEXTO_NEGRITO, anchor="e", cursor="hand2")  # fmt: skip
            dir_.pack(side="right")
            barra = ttk.Progressbar(linha, mode="determinate", maximum=100, length=160,
                                    value=t["pct"] or 0)  # fmt: skip
            barra.pack(side="right", padx=tema.ESP_G)
            frase = tk.Label(linha, text=t["frase"], bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_TEXTO,
                             anchor="w", cursor="hand2")  # fmt: skip
            frase.pack(side="left", fill="x", expand=True)
            for w in (linha, nome, dir_, frase, barra):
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
            q.create_rectangle(2, 2, w - 2, h - 2, outline=tema.TEXTO_2, dash=(4, 3))
        else:
            q.create_rectangle(1, 1, w - 1, h - 1, fill=tema.FUNDO, outline=tema.BORDA)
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
            q.create_text(w / 2, y + MINI_A / 2 - 4, text="sem Short", fill=tema.AMARELO, font=tema.F_TEXTO_NEGRITO)
            y += MINI_A + 6
        for e in dia["longos"][:1]:
            q.create_text(8, y, text="Episódio: " + _curto(_titulo_na_lista(e), 30), anchor="nw",
                          fill=tema.DESTAQUE_TEXTO, font=tema.F_PEQUENA, width=w - 14)  # fmt: skip

    # ---------------------------------------------------------- preencher
    def preencher(self, projetos: dict):
        soltos = videos_sem_projeto()
        # a retrospectiva nao se transcreve; a live baixada e preparada pela retrospectiva (nem entra nos Shorts)
        projetos_live = {n: i for n, i in projetos.items() if i.get("tipo") != "compilacao"
                         and not i.get("fonte_baixada")}  # fmt: skip
        sem_transcricao = [i for i in projetos_live.values() if not i["transcrito"]]
        itens_t = [(f"{v.name}", "videos de", lambda v=v: self.studio.criar_projetos([v]),
                    [(tema.com_icone("transcrever", "Transcrever"), lambda v=v: self.studio.criar_projetos([v])),
                     (tema.com_icone("pasta", "Mostrar na pasta"), lambda v=v: mostrar_na_pasta(v)), None,
                     (tema.com_icone("excluir", "Excluir vídeo (Lixeira)..."), lambda v=v: self.excluir_video(v))]) for v in soltos]  # fmt: skip
        itens_t += [(i["nome"], "transcrever", lambda n=i["nome"]: self.studio.mostrar("shorts", n))
                    for i in sem_transcricao]  # fmt: skip
        self._cartao("transcrever", itens_t, "Nada para transcrever. Arraste um vídeo para cá ou clique em "
                     "Adicionar live.", "transcrever")  # fmt: skip

        textos = {"cortes": "escolher os cortes", "gerar": "gerar os Shorts", "revisar": "revisar os Shorts"}
        shorts = [i for i in projetos_live.values() if i["transcrito"] and i.get("proximo") in textos]
        self._cartao("shorts", [(i["nome"], textos[i["proximo"]], lambda n=i["nome"]: self.studio.mostrar("shorts", n))
                                for i in shorts], "Nenhum Short pendente.")  # fmt: skip

        textos_l = {"revisar": "revisar e gerar o episódio", "publicar": "publicar o episódio",
                    "retro_revisar": "revisar e gerar a retrospectiva"}  # fmt: skip
        longos = [i for i in projetos.values() if i.get("proximo_longo") in textos_l]
        def texto_longo(i):  # live separada em varios episodios: "publicar os episódios"
            if i.get("tipo") == "compilacao" and i["proximo_longo"] == "publicar":
                return "publicar a retrospectiva"
            varios = len((i.get("numeros_longo") or {}).get("episodios") or []) > 1
            return textos_l[i["proximo_longo"]].replace("o episódio", "os episódios") if varios else \
                textos_l[i["proximo_longo"]]

        self._cartao("longos", [(i["nome"], texto_longo(i),
                                 lambda n=i["nome"]: self.studio.mostrar("longos", n)) for i in longos],
                     "Nenhum vídeo longo esperando revisão ou publicação.")  # fmt: skip

        self.atualizar_semana()
        self.atualizar_continuar()
        # a dica de arrastar so aparece enquanto nao existe nenhum projeto
        if projetos or soltos:
            self.dica.pack_forget()
        elif not self.dica.winfo_manager():
            self.dica.pack(fill="x", pady=(0, tema.ESP_G))
        pendentes = len(itens_t) + len(shorts) + len(longos)
        self.lbl_resumo.config(text=f"{pendentes} coisa(s) pendente(s)" if pendentes else "Tudo em dia!")

    def excluir_video(self, video):
        if _excluir_video_confirmado(self, video):
            self.studio.atualizar()
            self.studio.notificar(f"{video.name} foi para a Lixeira.")

    def _cartao(self, codigo: str, itens: list, vazio: str, dica_padrao: str = ""):
        contador, corpo = self.cartoes[codigo]
        for w in corpo.winfo_children():
            w.destroy()
        contador.config(text=str(len(itens)), bg=tema.DESTAQUE if itens else tema.BORDA,
                        fg=tema.TEXTO_ESCURO if itens else tema.TEXTO)  # fmt: skip
        if not itens:
            tema.rotulo(corpo, vazio, "secundario", fundo=tema.PAINEL, wraplength=300).pack(fill="x", pady=tema.ESP_M)
            return
        for nome, detalhe, acao, *extra in itens[:MAXIMO_POR_CARTAO]:
            linha = tk.Frame(corpo, bg=tema.PAINEL, cursor="hand2")
            linha.pack(fill="x", pady=1)
            a = tk.Label(linha, text=_curto(nome, 34), bg=tema.PAINEL, fg=tema.TEXTO, font=tema.F_TEXTO, anchor="w",
                         cursor="hand2", width=1)  # width=1: o nome encolhe e nao passa por cima do texto do lado
            a.pack(side="left", fill="x", expand=True)
            b = tk.Label(linha, text=(dica_padrao if detalhe == "videos de" else detalhe) + "  ›", bg=tema.PAINEL,
                         fg=tema.TEXTO_2, font=tema.F_PEQUENA, cursor="hand2")  # fmt: skip
            b.pack(side="right")
            for w in (linha, a, b):
                w.bind("<Button-1>", lambda e, f=acao: f())
                if extra:
                    ligar_botao_direito(w, lambda e, it=extra[0]: montar_menu(self, it))
                w.bind("<Enter>", lambda e, ws=(linha, a, b): [x.config(bg=tema.BORDA) for x in ws])
                w.bind("<Leave>", lambda e, ws=(linha, a, b): [x.config(bg=tema.PAINEL) for x in ws])
        if len(itens) > MAXIMO_POR_CARTAO:
            tema.rotulo(corpo, f"... e mais {len(itens) - MAXIMO_POR_CARTAO}", "pequeno", fundo=tema.PAINEL).pack(
                fill="x", pady=(4, 0)
            )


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


def dias_da_semana(referencia=None) -> list:
    """Os proximos 7 dias (hoje + 6): [{data, rotulo, hoje, shorts: [itens da fila], longos: [itens]}].
    Conta tudo o que tem horario nesse dia e nao deu erro (na fila, enviando, agendado ou ja no ar)."""
    from datetime import timedelta

    try:
        from publicacao import fila
        from publicacao.horario import DIAS_DA_SEMANA, agora, em_brasilia
    except Exception:
        return []
    hoje = (referencia or agora()).date()
    try:
        itens = [i for i in fila.itens() if i.get("status") != "erro" and i.get("horario")]
    except Exception:
        itens = []
    por_dia = {}
    for i in itens:
        try:
            por_dia.setdefault(em_brasilia(i["horario"]).date(), []).append(i)
        except Exception:
            continue
    dias = []
    for k in range(7):
        d = hoje + timedelta(days=k)
        do_dia = sorted(por_dia.get(d, []), key=lambda i: i.get("horario") or "")
        rotulo = "hoje" if k == 0 else "amanhã" if k == 1 else f"{DIAS_DA_SEMANA[d.weekday()]} {d:%d/%m}"
        dias.append({"data": d, "rotulo": rotulo, "hoje": k == 0,
                     "shorts": [i for i in do_dia if i.get("tipo") == "short"],
                     "longos": [i for i in do_dia if i.get("tipo") != "short"]})  # fmt: skip
    return dias


def texto_tempo(segundos) -> str:
    from nucleo.progresso import texto_tempo as t

    return t(segundos)


def _hora(horario) -> str:
    try:
        from publicacao.horario import em_brasilia

        return em_brasilia(horario).strftime("%H:%M")
    except Exception:
        return ""


def _curto(texto: str, n: int) -> str:
    texto = " ".join(str(texto or "").split())
    return texto if len(texto) <= n else texto[: n - 1].rstrip() + "…"


def _titulo_na_lista(item: dict) -> str:
    """O titulo do episodio com "Ep 2 de 4 · " na frente (live separada em varios episodios)."""
    from publicacao import fila

    return fila.titulo_na_lista(item)
