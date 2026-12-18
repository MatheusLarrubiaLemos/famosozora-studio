# Tela "Nova retrospectiva" (Fase 6): escolher de onde vem a retrospectiva (uma serie, as lives que voce marcar, um
# periodo ou videos BAIXADOS do YouTube), conferir a lista de lives (numero do episodio, data, se ja tem os melhores
# momentos) e a duracao (20 / 40 / 60 min). "Montar" cria o projeto da retrospectiva e roda escondido
# "python -m videos_longos.compilacao <pasta> --preparar": prepara as lives que faltam (transcrever + melhores
# momentos) e o Claude escolhe os momentos. Depois, a revisao e na tela interface/janela_retrospectiva.py.
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from interface import tema
from interface.telas import nova_janela
from interface.utilidades import em_segundo_plano, janela_ja_aberta, lembrar_janela, rodar_script
from nucleo.comum import EXTENSOES_VIDEO, gravar_json

MODOS = [("serie", "Uma série"), ("lives", "Lives que eu marcar"), ("periodo", "Um período"),
         ("baixados", "Vídeos baixados do YouTube")]  # fmt: skip


class JanelaNovaRetrospectiva:
    @classmethod
    def abrir(cls, studio):
        return janela_ja_aberta("nova_retrospectiva") or lembrar_janela("nova_retrospectiva", cls(studio))

    def __init__(self, studio):
        from videos_longos import compilacao

        self.studio = studio
        self.lives = []  # infos (compilacao.info_fonte) das lives da pasta de trabalho (lidas em segundo plano)
        self.baixados = []  # [{video, serie, ep, data}] (preparar_fontes.sugerir_lista)
        self.fontes = []  # o que aparece na lista agora
        self.jan = nova_janela(studio.raiz)
        self.jan.title("Nova retrospectiva")
        self.jan.configure(bg=tema.FUNDO)
        q = tk.Frame(self.jan, bg=tema.FUNDO)
        q.pack(fill="both", expand=True, padx=tema.ESP_XG, pady=tema.ESP_G)
        tema.rotulo(q, "Nova retrospectiva", "titulo").pack(anchor="w")
        tema.rotulo(q, "Os melhores momentos de várias lives num vídeo só. O Studio usa os momentos que cada live já "
                    "tem (a nota do Claude): não analisa de novo.", "secundario", wraplength=900).pack(
            fill="x", pady=(tema.ESP_P, tema.ESP_M))  # fmt: skip

        linha = tk.Frame(q, bg=tema.FUNDO)
        linha.pack(fill="x")
        tema.rotulo(linha, "NOME", "secao").pack(side="left")
        self.nome = ttk.Entry(linha, font=tema.F_GRANDE, width=36)
        self.nome.pack(side="left", padx=(tema.ESP_M, tema.ESP_XG))
        tema.rotulo(linha, "DURAÇÃO", "secao").pack(side="left")
        self.duracao = ttk.Combobox(linha, values=[str(m) for m in compilacao.DURACOES_MIN], width=5,
                                    font=tema.F_GRANDE)  # fmt: skip
        self.duracao.set("40")
        self.duracao.pack(side="left", padx=(tema.ESP_M, tema.ESP_P))
        tema.rotulo(linha, "min (pode escrever outro número)", "secundario").pack(side="left")

        tema.rotulo(q, "DE ONDE VÊM OS MOMENTOS", "secao").pack(anchor="w", pady=(tema.ESP_G, tema.ESP_P))
        modos = tk.Frame(q, bg=tema.FUNDO)
        modos.pack(fill="x")
        self.modo = tk.StringVar(value="serie")
        for codigo, texto in MODOS:
            ttk.Radiobutton(modos, text=texto, value=codigo, variable=self.modo, command=self.trocou_modo).pack(
                side="left", padx=(0, tema.ESP_G)
            )
        self.opcoes = tk.Frame(q, bg=tema.FUNDO)
        self.opcoes.pack(fill="x", pady=(tema.ESP_M, tema.ESP_M))

        quadro = tema.virar_cartao(tk.Frame(q, bg=tema.FUNDO))  # 1.18.1: num cartao
        quadro.pack(fill="both", expand=True)
        cols = [("ep", "Ep", 60), ("live", "Live / vídeo", 420), ("data", "Data", 100), ("situacao", "Situação", 260)]
        self.lista = ttk.Treeview(quadro, columns=[c[0] for c in cols], show="headings", height=9,
                                  selectmode="extended")  # fmt: skip
        for c, titulo, largura in cols:
            self.lista.heading(c, text=titulo)
            self.lista.column(c, width=largura, anchor="w" if c in ("live", "situacao") else "center")
        barra = ttk.Scrollbar(quadro, command=self.lista.yview)
        self.lista.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.lista.pack(fill="both", expand=True)
        self.lista.bind("<<TreeviewSelect>>", lambda e: self._resumo())

        baixo = tk.Frame(q, bg=tema.FUNDO)
        baixo.pack(fill="x", pady=(tema.ESP_M, 0))
        self.lbl_resumo = tk.Label(baixo, text="", bg=tema.FUNDO, fg=tema.TEXTO, font=tema.F_TEXTO_NEGRITO,
                                   anchor="w", justify="left", wraplength=900)  # fmt: skip
        self.lbl_resumo.pack(fill="x")
        fim = tk.Frame(baixo, bg=tema.FUNDO)
        fim.pack(fill="x", pady=(tema.ESP_M, 0))
        self.btn_montar = ttk.Button(fim, text="Montar a retrospectiva", style="Passo.TButton", command=self.montar)
        self.btn_montar.pack(side="right")
        ttk.Button(fim, text="Cancelar", style="Extra.TButton", command=self.jan.destroy).pack(
            side="right", padx=tema.ESP_M
        )
        self.trocou_modo()
        em_segundo_plano(self.jan, compilacao.todas_as_lives, self._leu_lives)

    # ---------------------------------------------------------- de onde vem
    def _leu_lives(self, r):
        if isinstance(r, list) and self.jan.winfo_exists():
            self.lives = r
            self.trocou_modo()

    def series(self) -> list:
        return sorted({f["serie"] for f in self.lives if f["serie"]}, key=str.lower)

    def trocou_modo(self):
        for w in self.opcoes.winfo_children():
            w.destroy()
        modo = self.modo.get()
        if modo == "serie":
            tema.rotulo(self.opcoes, "Série:", "texto").pack(side="left")
            self.serie = ttk.Combobox(self.opcoes, values=self.series(), width=30, state="readonly", font=tema.F_TEXTO)
            self.serie.pack(side="left", padx=tema.ESP_M)
            if self.series():
                self.serie.set(self.series()[0])
            self.serie.bind("<<ComboboxSelected>>", lambda e: self.atualizar_lista())
            if not self.series():
                tema.rotulo(self.opcoes, "Nenhuma série ainda (marque \"Episódio de série\" ao publicar).",
                            "secundario").pack(side="left")  # fmt: skip
        elif modo == "lives":
            tema.rotulo(self.opcoes, "Marque as lives na lista (Ctrl + clique para várias). Ficam na ordem dos "
                        "episódios.", "secundario").pack(side="left")  # fmt: skip
        elif modo == "periodo":
            tema.rotulo(self.opcoes, "De", "texto").pack(side="left")
            self.de = ttk.Entry(self.opcoes, width=12, font=tema.F_TEXTO)
            self.de.pack(side="left", padx=tema.ESP_P)
            tema.rotulo(self.opcoes, "até", "texto").pack(side="left")
            self.ate = ttk.Entry(self.opcoes, width=12, font=tema.F_TEXTO)
            self.ate.pack(side="left", padx=tema.ESP_P)
            datas = sorted(f["data"] for f in self.lives if f["data"])
            if datas:
                self.de.insert(0, datas[0])
                self.ate.insert(0, datas[-1])
            tema.rotulo(self.opcoes, "(AAAA-MM-DD)", "secundario").pack(side="left", padx=tema.ESP_M)
            ttk.Button(self.opcoes, text="Procurar", style="Extra.TButton", command=self.atualizar_lista).pack(
                side="left"
            )
        else:
            ttk.Button(self.opcoes, text="Adicionar vídeos...", style="Extra.TButton",
                       command=self.escolher_videos).pack(side="left")  # fmt: skip
            ttk.Button(self.opcoes, text="Adicionar uma pasta...", style="Extra.TButton",
                       command=self.escolher_pasta).pack(side="left", padx=tema.ESP_M)  # fmt: skip
            tema.rotulo(self.opcoes, "Série:", "texto").pack(side="left", padx=(tema.ESP_G, 0))
            self.serie_baixados = ttk.Entry(self.opcoes, width=18, font=tema.F_TEXTO)
            self.serie_baixados.pack(side="left", padx=tema.ESP_P)
            tema.rotulo(self.opcoes, "Nº do selecionado:", "texto").pack(side="left", padx=(tema.ESP_G, 0))
            self.numero = ttk.Entry(self.opcoes, width=5, font=tema.F_TEXTO)
            self.numero.pack(side="left", padx=tema.ESP_P)
            self.numero.bind("<Return>", lambda e: self.trocar_numero())
            ttk.Button(self.opcoes, text="Trocar", style="Extra.TButton", command=self.trocar_numero).pack(side="left")
        self.atualizar_lista()

    def candidatas(self) -> list:
        """As lives que entram na retrospectiva (antes de marcar, no modo "lives": todas aparecem)."""
        from videos_longos import compilacao

        modo = self.modo.get()
        if modo == "serie":
            nome = self.serie.get().strip().lower() if self.series() else ""
            return compilacao.ordenar([f for f in self.lives if nome and f["serie"].strip().lower() == nome])
        if modo == "lives":
            return compilacao.ordenar(list(self.lives))
        if modo == "periodo":
            de, ate = self.de.get().strip(), self.ate.get().strip()
            lives = [f for f in self.lives if f["data"] and de <= f["data"] <= ate]
            return sorted(lives, key=lambda f: (f["data"], f["ep"] or 0, f["nome"]))
        return []

    def atualizar_lista(self):
        self.lista.delete(*self.lista.get_children())
        if self.modo.get() == "baixados":
            self.fontes = list(self.baixados)
            for k, e in enumerate(self.baixados):
                self.lista.insert("", "end", iid=str(k), values=(e["ep"] if e["ep"] else "?", Path(e["video"]).name,
                                                                 e.get("data") or "-", self._situacao_baixado(e)))  # fmt: skip
        else:
            self.fontes = self.candidatas()
            for k, f in enumerate(self.fontes):
                self.lista.insert("", "end", iid=str(k), values=(f["ep"] or "-", f["nome"], f["data"] or "-",
                                                                 self._situacao(f)))  # fmt: skip
            if self.modo.get() != "lives":
                self.lista.selection_set(self.lista.get_children())
        self._resumo()

    @staticmethod
    def _situacao(f: dict) -> str:
        if f["tem_melhores"]:
            return "pronta"
        if not f["video_existe"]:
            return "sem o vídeo: fica de fora"
        return "falta os melhores momentos" if f["transcrito"] else "falta transcrever + momentos"

    @staticmethod
    def _situacao_baixado(e: dict) -> str:
        from videos_longos.preparar_fontes import pasta_da_fonte

        pasta, erro = pasta_da_fonte(Path(e["video"]))
        if erro:
            return "outro vídeo já usa esse nome: renomeie"
        if (pasta / "analise" / "melhores.json").exists():
            return "pronta (já preparada antes)"
        return "falta transcrever + momentos"

    # ---------------------------------------------------------- videos baixados
    def adicionar_baixados(self, videos: list):
        from videos_longos.preparar_fontes import sugerir_lista

        ja = {e["video"] for e in self.baixados}
        novos = [str(v) for v in videos if Path(v).suffix.lower() in EXTENSOES_VIDEO and str(v) not in ja]
        serie = self.serie_baixados.get().strip() if self.modo.get() == "baixados" else ""
        self.baixados = sugerir_lista([e["video"] for e in self.baixados] + novos, serie)
        if not self.nome.get().strip() and serie:
            self.nome.insert(0, f"Retrospectiva {serie}")
        self.atualizar_lista()

    def escolher_videos(self):
        tipos = [("Vídeos", " ".join(f"*{e}" for e in sorted(EXTENSOES_VIDEO))), ("Todos os arquivos", "*.*")]
        arqs = filedialog.askopenfilenames(title="Escolha os vídeos baixados do YouTube", filetypes=tipos,
                                           parent=self.jan)  # fmt: skip
        if arqs:
            self.adicionar_baixados(list(arqs))

    def escolher_pasta(self):
        from videos_longos.preparar_fontes import videos_da_pasta

        pasta = filedialog.askdirectory(title="Escolha a pasta com os vídeos baixados", parent=self.jan)
        if pasta:
            self.adicionar_baixados(videos_da_pasta(Path(pasta)))

    def trocar_numero(self):
        sel = self.lista.selection()
        texto = self.numero.get().strip()
        if not sel or not texto.isdigit():
            return
        self.baixados[int(sel[0])]["ep"] = int(texto)
        self.baixados.sort(key=lambda e: (e["ep"] is None, e["ep"] or 0, Path(e["video"]).name.lower()))
        self.numero.delete(0, "end")
        self.atualizar_lista()

    # ---------------------------------------------------------- montar
    def escolhidas(self) -> list:
        """As lives marcadas (modo "lives") ou todas as da lista (os outros modos), na ordem da lista."""
        if self.modo.get() == "baixados":
            return list(self.baixados)
        if self.modo.get() == "lives":
            return [self.fontes[int(k)] for k in self.lista.selection()]
        return list(self.fontes)

    def minutos(self) -> float | None:
        try:
            m = float(self.duracao.get().replace(",", "."))
        except ValueError:
            return None
        return m if 1 <= m <= 600 else None

    def _resumo(self):
        escolhidas = self.escolhidas()
        if self.modo.get() == "baixados":
            sem_numero = sum(1 for e in escolhidas if not e["ep"])
            texto = f"{len(escolhidas)} vídeo(s) baixado(s)." + (
                f"  {sem_numero} sem número de episódio: selecione e escreva o número (ou fica na ordem da lista)."
                if sem_numero else "")  # fmt: skip
            texto += "  Cada um é transcrito e ganha os melhores momentos antes de montar (sem a análise completa)."
        else:
            prontas = sum(1 for f in escolhidas if f["tem_melhores"])
            texto = f"{len(escolhidas)} live(s) · {prontas} pronta(s)"
            if len(escolhidas) - prontas:
                texto += f" · {len(escolhidas) - prontas} a preparar antes (o Studio faz sozinho)"
        self.lbl_resumo.configure(text=texto)

    def montar(self):
        from videos_longos import compilacao
        from videos_longos.preparar_fontes import ARQ_BAIXADOS, pasta_da_fonte

        escolhidas = self.escolhidas()
        minutos = self.minutos()
        if not escolhidas:
            messagebox.showinfo("Nova retrospectiva", "Escolha pelo menos uma live.", parent=self.jan)
            return None
        if minutos is None:
            messagebox.showinfo("Nova retrospectiva", "Escreva a duração em minutos (ex.: 40).", parent=self.jan)
            return None
        modo = self.modo.get()
        serie = ""
        if modo == "baixados":
            erros = [Path(e["video"]).name for e in escolhidas if pasta_da_fonte(Path(e["video"]))[1]]
            if erros:
                messagebox.showinfo("Nova retrospectiva", "Outro vídeo já usa o nome destes (renomeie o arquivo "
                                    "baixado):\n" + "\n".join(erros[:6]), parent=self.jan)  # fmt: skip
                return None
            serie = self.serie_baixados.get().strip()
            for e in escolhidas:
                e["serie"] = serie
            fontes = [pasta_da_fonte(Path(e["video"]))[0] for e in escolhidas]
        else:
            if modo == "serie" and self.series():
                serie = self.serie.get().strip()
            sem_video = [f["nome"] for f in escolhidas if not f["tem_melhores"] and not f["video_existe"]]
            fontes = [f["pasta"] for f in escolhidas if f["nome"] not in sem_video]
            if not fontes:
                messagebox.showinfo("Nova retrospectiva", "Nenhuma destas lives tem os melhores momentos nem o "
                                    "vídeo no PC para preparar.", parent=self.jan)  # fmt: skip
                return None
        nome = self.nome.get().strip() or (f"Retrospectiva {serie}" if serie else "Retrospectiva")
        pasta = compilacao.criar(nome, fontes, minutos, modo, serie)
        if modo == "baixados":
            gravar_json(pasta / ARQ_BAIXADOS, escolhidas)
        proc = rodar_script("videos_longos.compilacao", pasta, "--preparar")
        self.studio.notificar(f"Montando \"{pasta.name}\": o Studio prepara as lives que faltam e o Claude escolhe os "
                              "momentos. Acompanhe em \"Abertas agora\".", "info", 7)  # fmt: skip
        self.jan.destroy()
        return proc
