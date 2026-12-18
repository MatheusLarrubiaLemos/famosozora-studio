# Tela "Juntar vídeos" (1.13.0): junta as partes de uma live num video so, dentro do Studio (era a janela
# juntar_videos_gui.ps1, de tema claro, fora do Studio). Lista das partes com miniatura e duracao, arrastar (ou
# ↑ ↓) para acertar a ordem (a lista rola e as linhas sao criadas uma vez so: mudar a ordem e rapido), o nome do arquivo final, a duracao total e o botao laranja "Juntar".
# Quem junta de verdade e o videos_longos/juntar.py (rodando por rodar_script: aparece em "Abertas agora"); no fim
# a tela Tarefa oferece "Transcrever e analisar agora" (ou ja transcreve sozinha, se a caixinha estiver marcada).
# Tambem aqui: a pergunta "São partes da mesma live?" quando voce solta 2 ou mais videos na aba Videos longos.
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from interface import tema
from interface.dica import dica
from interface.telas import nova_janela
from interface.utilidades import em_segundo_plano, imagem_do_video, janela_ja_aberta, lembrar_janela, rodar_script
from nucleo.comum import EXTENSOES_VIDEO, PASTA_VIDEOS, tempo_txt
from nucleo.progresso import texto_tempo

MINI = (96, 54)  # miniatura de cada parte (deitada)


class JanelaJuntar:
    @classmethod
    def abrir(cls, studio, videos: list | None = None, transcrever: bool = False):
        aberta = janela_ja_aberta("juntar")
        if aberta is not None:
            if videos:
                aberta.adicionar(videos)
            return aberta
        return lembrar_janela("juntar", cls(studio, videos or [], transcrever))

    def __init__(self, studio, videos: list, transcrever: bool = False):
        self.studio = studio
        self.partes: list[Path] = []
        self.infos: dict[str, dict] = {}  # caminho -> info_video (medido em segundo plano)
        self._arrastando = None
        self.jan = nova_janela(studio.raiz)
        self.jan.title("Juntar vídeos")
        self.jan.configure(bg=tema.FUNDO)
        q = tk.Frame(self.jan, bg=tema.FUNDO)
        q.pack(fill="both", expand=True, padx=tema.ESP_XG, pady=tema.ESP_G)
        topo = tk.Frame(q, bg=tema.FUNDO)
        topo.pack(fill="x")
        tema.rotulo(topo, "Juntar as partes da live", "titulo").pack(side="left")
        ttk.Button(topo, text="Adicionar vídeos...", style="Extra.TButton", command=self.escolher).pack(side="right")
        ttk.Button(topo, text="Limpar a lista", style="Extra.TButton", command=self.limpar).pack(
            side="right", padx=tema.ESP_M)
        tema.rotulo(q, "Arraste as partes pela alça ≡ (ou use ↑ ↓) para acertar a ordem. Os originais não são "
                    "tocados: o Studio cria um vídeo novo na mesma pasta da parte 1.", "secundario",
                    wraplength=900).pack(fill="x", pady=(tema.ESP_P, tema.ESP_M))  # fmt: skip
        # a parte de baixo entra ANTES da lista (side="bottom"): com muitas partes ela continua aparecendo
        baixo = tema.virar_cartao(tk.Frame(q, bg=tema.FUNDO))  # 1.18.1: num cartao
        baixo.pack(side="bottom", fill="x", pady=(tema.ESP_G, 0))
        tema.rotulo(baixo, "NOME DO ARQUIVO FINAL", "secao").pack(anchor="w")
        linha = tk.Frame(baixo, bg=tema.FUNDO)
        linha.pack(fill="x", pady=(tema.ESP_P, 0))
        self.nome = ttk.Entry(linha, font=tema.F_GRANDE, width=50)
        self.nome.pack(side="left")
        tema.rotulo(linha, ".mp4", "secundario").pack(side="left", padx=(tema.ESP_P, 0))
        self.lbl_total = tk.Label(baixo, text="", bg=tema.FUNDO, fg=tema.TEXTO, font=tema.F_GRANDE_NEGRITO,
                                  anchor="w")  # fmt: skip
        self.lbl_total.pack(fill="x", pady=(tema.ESP_M, 0))
        self.lbl_modo = tk.Label(baixo, text="", bg=tema.FUNDO, fg=tema.TEXTO_2, font=tema.F_TEXTO, anchor="w",
                                 justify="left", wraplength=900)  # fmt: skip
        self.lbl_modo.pack(fill="x")
        fim = tk.Frame(baixo, bg=tema.FUNDO)
        fim.pack(fill="x", pady=(tema.ESP_G, 0))
        self.transcrever = tk.BooleanVar(value=transcrever)
        ttk.Checkbutton(fim, text="Transcrever e analisar quando terminar", variable=self.transcrever).pack(side="left")
        self.btn_juntar = ttk.Button(fim, text="Juntar", style="Passo.TButton", command=self.juntar)
        self.btn_juntar.pack(side="right")
        ttk.Button(fim, text="Cancelar", style="Extra.TButton", command=self.jan.destroy).pack(
            side="right", padx=tema.ESP_M)
        # a lista das partes, com barra de rolagem (antes cortava depois da 13a parte)
        caixa = tk.Frame(q, bg=tema.FUNDO)
        caixa.pack(fill="both", expand=True)
        self.fundo = tk.Canvas(caixa, bg=tema.FUNDO, highlightthickness=0, yscrollincrement=20)
        barra = ttk.Scrollbar(caixa, command=self.fundo.yview)
        self.fundo.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.fundo.pack(side="left", fill="both", expand=True)
        self.lista = tk.Frame(self.fundo, bg=tema.FUNDO)
        janela = self.fundo.create_window(0, 0, window=self.lista, anchor="nw")
        self.lista.bind("<Configure>", lambda e: self.fundo.configure(scrollregion=self.fundo.bbox("all")))
        self.fundo.bind("<Configure>", lambda e: self.fundo.itemconfigure(janela, width=e.width))
        for w in (self.fundo, self.lista):
            self._rodinha(w)
        self.vazio = tema.rotulo(self.lista, "Nenhum vídeo ainda: clique em “Adicionar vídeos...” ou solte os vídeos "
                                 "na aba Vídeos longos.", "secundario")  # fmt: skip
        self.linhas = []  # [(parte, quadro)] na ordem da lista (os testes leem)
        self.widgets = {}  # str(parte) -> {quadro, numero, mini, detalhe}: cada linha e criada UMA vez so
        self.adicionar(videos)

    # ---------------------------------------------------------- a lista
    def adicionar(self, videos: list):
        novos = [Path(v) for v in videos if Path(v).suffix.lower() in EXTENSOES_VIDEO and Path(v) not in self.partes]
        self.partes += sorted(novos, key=ordem_natural)
        if self.partes and not self.nome.get().strip():
            self.nome.insert(0, nome_sugerido(self.partes[0]))
        self.desenhar()
        faltam = [p for p in self.partes if str(p) not in self.infos]
        if faltam:
            from videos_longos.juntar import info_video

            def medir():
                return {str(p): info_video(p) for p in faltam}

            em_segundo_plano(self.jan, medir, self._mediu)

    def _mediu(self, r):
        if isinstance(r, dict) and self.jan.winfo_exists():
            self.infos.update(r)
            for parte in self.partes:
                w = self.widgets.get(str(parte))
                if w:
                    w["detalhe"].configure(text=self._detalhe(parte))
            self._resumo()

    def escolher(self):
        tipos = [("Vídeos", " ".join(f"*{e}" for e in sorted(EXTENSOES_VIDEO))), ("Todos os arquivos", "*.*")]
        inicio = self.partes[0].parent if self.partes else (PASTA_VIDEOS if PASTA_VIDEOS.exists() else Path.home())
        arqs = filedialog.askopenfilenames(title="Escolha as partes da live", initialdir=str(inicio), filetypes=tipos,
                                           parent=self.jan)  # fmt: skip
        if arqs:
            self.adicionar(list(arqs))

    def limpar(self):
        self.partes = []
        self.desenhar()

    def mover(self, de: int, para: int):
        if de == para or not 0 <= de < len(self.partes) or not 0 <= para < len(self.partes):
            return
        self.partes.insert(para, self.partes.pop(de))
        self.desenhar()
        self._mostrar(para)

    def remover(self, k: int):
        self.partes.pop(k)
        self.desenhar()

    def desenhar(self):
        """Poe as linhas na ordem de self.partes. So cria a linha de uma parte nova: mudar a ordem so reorganiza as
        linhas que ja existem (antes apagava e recriava tudo, com as miniaturas, a cada clique: ficava lento)."""
        vivas = {str(p) for p in self.partes}
        for chave in [c for c in self.widgets if c not in vivas]:
            self.widgets.pop(chave)["quadro"].destroy()
        for w in self.widgets.values():
            w["quadro"].pack_forget()
        if self.partes:
            self.vazio.pack_forget()
        else:
            self.vazio.pack(anchor="w", pady=tema.ESP_G)
        self.linhas = []
        for k, parte in enumerate(self.partes):
            w = self.widgets.get(str(parte)) or self._criar_linha(parte)
            w["numero"].configure(text=f"{k + 1}")
            w["quadro"].pack(fill="x", pady=(0, tema.ESP_P))
            self.linhas.append((parte, w["quadro"]))
        self._resumo()

    def _detalhe(self, parte: Path) -> str:
        info = self.infos.get(str(parte))
        if not info:
            return "medindo..."
        return f"{tempo_txt(info['duracao'])}  ·  {info['largura']}x{info['altura']}  ·  {info['fps']:g} fps"

    def _criar_linha(self, parte: Path) -> dict:
        q = tk.Frame(self.lista, bg=tema.PAINEL, highlightthickness=2, highlightbackground=tema.PAINEL)
        alca = tk.Label(q, text="≡", bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_GRANDE, cursor="fleur", padx=8)
        alca.pack(side="left", fill="y")
        numero = tk.Label(q, text="", bg=tema.PAINEL, fg=tema.DESTAQUE_TEXTO, font=tema.F_GRANDE_NEGRITO, width=2)
        numero.pack(side="left")
        mini = tk.Label(q, bg=tema.PRETO, cursor="fleur")
        mini.pack(side="left", padx=tema.ESP_M, pady=tema.ESP_P)
        textos = tk.Frame(q, bg=tema.PAINEL, cursor="fleur")
        textos.pack(side="left", fill="x", expand=True)
        nome = tk.Label(textos, text=parte.name, bg=tema.PAINEL, fg=tema.TEXTO, font=tema.F_TEXTO_NEGRITO, anchor="w")
        nome.pack(fill="x")
        detalhe = tk.Label(textos, text=self._detalhe(parte), bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_PEQUENA,
                           anchor="w")  # fmt: skip
        detalhe.pack(fill="x")
        botoes = []
        for texto, comando, d in (("✕", lambda: self.remover(self.partes.index(parte)), "Tirar da lista"),
                                  ("↓", lambda: self._passo(parte, 1), "Descer"),
                                  ("↑", lambda: self._passo(parte, -1), "Subir")):  # fmt: skip
            b = ttk.Button(q, text=texto, width=3, style="Extra.TButton", command=comando)
            dica(b, d).pack(side="right", padx=(0, tema.ESP_P))
            botoes.append(b)
        # arrastar: pela alca, pela miniatura ou pelo nome (a linha acompanha o mouse enquanto arrasta)
        for w in (alca, numero, mini, textos, nome, detalhe, q):
            w.bind("<ButtonPress-1>", lambda e: self._pegou(parte))
            w.bind("<B1-Motion>", self._arrastou)
            w.bind("<ButtonRelease-1>", self._soltou)
        for w in (alca, numero, mini, textos, nome, detalhe, q, *botoes):
            self._rodinha(w)
        widgets = {"quadro": q, "numero": numero, "mini": mini, "detalhe": detalhe}
        self.widgets[str(parte)] = widgets
        self._por_miniatura(parte)
        return widgets

    def _por_miniatura(self, parte: Path):
        """Poe a miniatura na linha; se ainda nao existe, ela e feita em segundo plano e entra sozinha depois."""
        w = self.widgets.get(str(parte))
        if not w or not self.jan.winfo_exists():
            return
        imagem = imagem_do_video(self.jan, parte, *MINI, lambda: self._por_miniatura(parte))
        if imagem:
            w["mini"].configure(image=imagem, width=MINI[0], height=MINI[1])
        else:
            w["mini"].configure(width=MINI[0] // 8, height=MINI[1] // 17)
        w["mini"].imagem = imagem

    def _passo(self, parte: Path, direcao: int):
        k = self.partes.index(parte)
        self.mover(k, k + direcao)

    # ---------------------------------------------------------- rolar e arrastar
    def _rodinha(self, w):
        """A rodinha do mouse rola a lista em cima de qualquer parte da linha."""
        w.bind("<MouseWheel>", lambda e: self._rolar(-3 if e.delta > 0 else 3))
        w.bind("<Button-4>", lambda e: self._rolar(-3))  # (Linux)
        w.bind("<Button-5>", lambda e: self._rolar(3))

    def _rolar(self, unidades: int):
        if self.lista.winfo_height() > self.fundo.winfo_height():  # so rola se a lista nao cabe
            self.fundo.yview_scroll(unidades, "units")

    def _mostrar(self, k: int):
        """Rola o minimo para a linha k ficar a vista (depois de subir/descer com as setas)."""
        if not 0 <= k < len(self.linhas):
            return
        self.lista.update_idletasks()
        altura = self.lista.winfo_height()
        if altura <= self.fundo.winfo_height():
            return
        q = self.linhas[k][1]
        topo, fim = q.winfo_y(), q.winfo_y() + q.winfo_height()
        visto_de = self.fundo.canvasy(0)
        visto_ate = visto_de + self.fundo.winfo_height()
        if topo < visto_de:
            self.fundo.yview_moveto(topo / altura)
        elif k == len(self.linhas) - 1:  # a ultima parte: rola ate o fim (sem sobrar 1 pixel da margem de baixo)
            self.fundo.yview_moveto(1.0)
        elif fim > visto_ate:
            self.fundo.yview_moveto((fim - self.fundo.winfo_height()) / altura)

    def _pegou(self, parte: Path):
        self._arrastando = parte
        w = self.widgets.get(str(parte))
        if w:
            w["quadro"].configure(highlightbackground=tema.DESTAQUE_TEXTO)

    def _arrastou(self, evento):
        """Enquanto arrasta: assim que o mouse passa por cima de outra linha, a parte ja vai para la."""
        if self._arrastando is None or self._arrastando not in self.partes:
            return
        y = evento.y_root
        de = self.partes.index(self._arrastando)
        para = de
        for k, (_, q) in enumerate(self.linhas):
            topo = q.winfo_rooty()
            if topo <= y < topo + q.winfo_height():
                para = k
                break
        if para != de:
            self.partes.insert(para, self.partes.pop(de))
            self.desenhar()
            self.lista.update_idletasks()
        # perto da borda de cima ou de baixo: rola sozinha, para dar para levar a parte longe
        cima = self.fundo.winfo_rooty()
        if y < cima + 40:
            self._rolar(-1)
        elif y > cima + self.fundo.winfo_height() - 40:
            self._rolar(1)

    def _soltou(self, _evento=None):
        parte, self._arrastando = self._arrastando, None
        w = self.widgets.get(str(parte)) if parte else None
        if w:
            w["quadro"].configure(highlightbackground=tema.PAINEL)

    def _resumo(self):
        infos = [self.infos.get(str(p)) for p in self.partes]
        if len(self.partes) < 2:
            self.lbl_total.configure(text="Coloque pelo menos 2 vídeos.")
            self.lbl_modo.configure(text="")
            return
        if any(i is None for i in infos):
            self.lbl_total.configure(text=f"{len(self.partes)} partes  ·  medindo a duração...")
            self.lbl_modo.configure(text="")
            return
        total = sum(i["duracao"] for i in infos)
        self.lbl_total.configure(text=f"{len(self.partes)} partes  ·  duração total {texto_tempo(total)}")
        from videos_longos.juntar import todas_iguais

        if todas_iguais(infos):
            self.lbl_modo.configure(text="Modo rápido: as partes foram gravadas do mesmo jeito, só emenda (sem perder "
                                    "qualidade, leva poucos minutos).", fg=tema.TEXTO_2)  # fmt: skip
        else:
            self.lbl_modo.configure(text="As partes foram gravadas com configurações diferentes: vai RECODIFICAR no "
                                    "formato da parte 1 (pode levar de 30 min a algumas horas).", fg=tema.AMARELO)  # fmt: skip

    # ---------------------------------------------------------- juntar
    def juntar(self):
        from tkinter import messagebox

        from videos_longos.juntar import nome_livre

        if len(self.partes) < 2:
            messagebox.showinfo("Juntar vídeos", "Coloque pelo menos 2 vídeos na lista.", parent=self.jan)
            return None
        saida = nome_livre(self.partes[0].parent, self.nome.get())
        args = [saida, *self.partes] + (["--transcrever"] if self.transcrever.get() else [])
        proc = rodar_script("videos_longos.juntar", *args)
        self.studio.notificar(f"Juntando {len(self.partes)} partes em {saida.name}. Acompanhe em \"Abertas agora\".",
                              "info", 6)  # fmt: skip
        self.jan.destroy()
        return proc


def ordem_natural(parte: Path):
    """Ordem das partes ao adicionar: pelo ULTIMO numero do nome ("... - 02", "#13", "parte 3"), e nao por ordem
    alfabetica (que punha "#13" antes de "- 01" so por causa da primeira letra). Sem numero: no fim, pelo nome."""
    import re

    numeros = re.findall(r"\d+", parte.stem)
    return (0, int(numeros[-1]), parte.name.lower()) if numeros else (1, 0, parte.name.lower())


def nome_sugerido(parte1: Path) -> str:
    """'Live de sábado - parte 1' / 'Live - 01' / 'Live #13' -> 'Live de sábado (completa)'."""
    import re

    sem_numero = re.sub(r"[\s\-_]*(?:(?:parte|part|pt)\s*|[-_#]\s*)\d+\s*$", "", parte1.stem, flags=re.IGNORECASE)
    base = sem_numero.strip(" -_") or parte1.stem
    return f"{base} (completa)"


def perguntar_partes(studio, videos: list):
    """Soltou 2 ou mais videos na aba Videos longos: "São partes da mesma live?"."""
    jan = nova_janela(studio.raiz)
    jan.title("Vários vídeos")
    jan.configure(bg=tema.FUNDO)
    jan.geometry("620x300")
    q = tk.Frame(jan, bg=tema.FUNDO, padx=tema.ESP_XG, pady=tema.ESP_G)
    q.pack(fill="both", expand=True)
    tema.rotulo(q, "São partes da mesma live?", "subtitulo").pack(anchor="w")
    nomes = "\n".join(f"•  {Path(v).name}" for v in videos[:6]) + ("\n..." if len(videos) > 6 else "")
    tema.rotulo(q, nomes, "secundario", justify="left").pack(anchor="w", pady=(tema.ESP_M, tema.ESP_G))
    botoes = tk.Frame(q, bg=tema.FUNDO)
    botoes.pack(fill="x", side="bottom")

    def juntar():
        jan.destroy()
        JanelaJuntar.abrir(studio, videos, transcrever=True)

    def separados():
        jan.destroy()
        rodar_script("nucleo.transcrever", "--analisar", *videos)
        studio.notificar(f"Transcrevendo {len(videos)} vídeos e depois analisando. Acompanhe em \"Abertas agora\".",
                         "info", 6)  # fmt: skip

    jan.btn_juntar = ttk.Button(botoes, text="Juntar e transcrever", style="Passo.TButton", command=juntar)
    jan.btn_juntar.pack(side="right")
    jan.btn_separados = ttk.Button(botoes, text="Cada um é uma live", style="Extra.TButton", command=separados)
    jan.btn_separados.pack(side="right", padx=tema.ESP_M)
    return jan
