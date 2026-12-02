# Tela "Juntar vídeos" (1.13.0): junta as partes de uma live num video so, dentro do Studio (era a janela
# juntar_videos_gui.ps1, de tema claro, fora do Studio). Lista das partes com miniatura e duracao, arrastar (ou
# ↑ ↓) para acertar a ordem, o nome do arquivo final, a duracao total e o botao laranja "Juntar".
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
        self.lista = tk.Frame(q, bg=tema.FUNDO)
        self.lista.pack(fill="both", expand=True)
        self.linhas = []  # [(parte, quadro)] (os testes leem)

        baixo = tk.Frame(q, bg=tema.FUNDO)
        baixo.pack(fill="x", pady=(tema.ESP_G, 0))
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
        self.adicionar(videos)

    # ---------------------------------------------------------- a lista
    def adicionar(self, videos: list):
        novos = [Path(v) for v in videos if Path(v).suffix.lower() in EXTENSOES_VIDEO and Path(v) not in self.partes]
        self.partes += sorted(novos, key=lambda p: p.name.lower())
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
            self.desenhar()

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

    def remover(self, k: int):
        self.partes.pop(k)
        self.desenhar()

    def desenhar(self):
        for w in self.lista.winfo_children():
            w.destroy()
        self.linhas = []
        if not self.partes:
            tema.rotulo(self.lista, "Nenhum vídeo ainda: clique em “Adicionar vídeos...” ou solte os vídeos na aba "
                        "Vídeos longos.", "secundario").pack(anchor="w", pady=tema.ESP_G)  # fmt: skip
        for k, parte in enumerate(self.partes):
            self._linha(k, parte)
        self._resumo()

    def _linha(self, k: int, parte: Path):
        q = tk.Frame(self.lista, bg=tema.PAINEL)
        q.pack(fill="x", pady=(0, tema.ESP_P))
        alca = tk.Label(q, text="≡", bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_GRANDE, cursor="fleur", padx=8)
        alca.pack(side="left", fill="y")
        tk.Label(q, text=f"{k + 1}", bg=tema.PAINEL, fg=tema.LARANJA_TEXTO, font=tema.F_GRANDE_NEGRITO,
                 width=2).pack(side="left")  # fmt: skip
        imagem = imagem_do_video(self.jan, parte, *MINI, self.desenhar)
        mini = tk.Label(q, bg=tema.PRETO, image=imagem or "", width=MINI[0] if imagem else MINI[0] // 8,
                        height=MINI[1] if imagem else MINI[1] // 17)  # fmt: skip
        mini.imagem = imagem
        mini.pack(side="left", padx=tema.ESP_M, pady=tema.ESP_P)
        textos = tk.Frame(q, bg=tema.PAINEL)
        textos.pack(side="left", fill="x", expand=True)
        tk.Label(textos, text=parte.name, bg=tema.PAINEL, fg=tema.TEXTO, font=tema.F_TEXTO_NEGRITO,
                 anchor="w").pack(fill="x")  # fmt: skip
        info = self.infos.get(str(parte))
        detalhe = (f"{tempo_txt(info['duracao'])}  ·  {info['largura']}x{info['altura']}  ·  {info['fps']:g} fps"
                   if info else "medindo...")  # fmt: skip
        tk.Label(textos, text=detalhe, bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_PEQUENA, anchor="w").pack(fill="x")
        for texto, comando, d in (("✕", lambda: self.remover(k), "Tirar da lista"),
                                  ("↓", lambda: self.mover(k, k + 1), "Descer"),
                                  ("↑", lambda: self.mover(k, k - 1), "Subir")):  # fmt: skip
            b = ttk.Button(q, text=texto, width=3, style="Extra.TButton", command=comando)
            dica(b, d).pack(side="right", padx=(0, tema.ESP_P))
        for w in (alca,):
            w.bind("<ButtonPress-1>", lambda e, k=k: self._pegou(k))
            w.bind("<ButtonRelease-1>", self._soltou)
        self.linhas.append((parte, q))

    def _pegou(self, k):
        self._arrastando = k
        self.linhas[k][1].configure(bg=tema.BORDA)

    def _soltou(self, evento):
        """Soltou a alca: a parte vai para a linha que esta embaixo do mouse."""
        de, self._arrastando = self._arrastando, None
        if de is None:
            return
        y = evento.y_root
        para = de
        for k, (_, q) in enumerate(self.linhas):
            topo = q.winfo_rooty()
            if topo <= y < topo + q.winfo_height():
                para = k
                break
        else:
            if self.linhas and y >= self.linhas[-1][1].winfo_rooty() + self.linhas[-1][1].winfo_height():
                para = len(self.linhas) - 1
            elif self.linhas and y < self.linhas[0][1].winfo_rooty():
                para = 0
        if para == de:
            self.desenhar()
        else:
            self.mover(de, para)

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


def nome_sugerido(parte1: Path) -> str:
    """'Live de sábado - parte 1' -> 'Live de sábado (completa)'."""
    import re

    base = re.sub(r"[\s\-_]*(parte|part|pt)\s*\d+\s*$", "", parte1.stem, flags=re.IGNORECASE).strip() or parte1.stem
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
