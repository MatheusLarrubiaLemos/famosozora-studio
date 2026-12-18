# Revisao da RETROSPECTIVA (Fase 6), parecida com a tela "Juntar vídeos": a lista de clipes que o Claude (ou as
# notas) escolheu, cada um com a miniatura do momento, o episodio de origem, a nota e a duracao. Da para assistir o
# clipe, arrastar pela alca ≡ (ou ↑ ↓) para mudar a ordem, tirar, mexer no comeco/fim (2 s por clique), trocar por
# uma SOBRA (os momentos que nao entraram) e dar nome aos capitulos (botao direito). A duracao total fica sempre a
# vista. Cada mudanca e gravada na hora no compilacao.json. "Gerar" roda escondido o videos_longos/gerar_compilacao.
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

from interface import tema
from interface.dica import dica
from interface.menus import ligar_botao_direito, montar_menu
from interface.telas import nova_janela
from interface.utilidades import (
    abrir,
    em_segundo_plano,
    imagem_do_video,
    janela_ja_aberta,
    lembrar_janela,
    rodar_script,
)
from nucleo.comum import DADOS_APP, tempo_txt
from nucleo.progresso import texto_tempo

MINI = (96, 54)
PASSO = 2.0  # segundos de cada clique no comeco/fim


def ja_rodando(pasta: Path) -> bool:
    """Ja tem uma montagem ou geracao desta retrospectiva rodando? (duas ao mesmo tempo gravam por cima uma da
    outra)."""
    from interface import tela_tarefa

    modulos = ("videos_longos.compilacao", "videos_longos.gerar_compilacao")
    return any(any(m in t.cmd for m in modulos) and str(pasta) in t.cmd for t in tela_tarefa.rodando())


class JanelaRetrospectiva:
    @classmethod
    def abrir(cls, studio, pasta: Path):
        chave = ("retrospectiva", str(pasta))
        return janela_ja_aberta(chave) or lembrar_janela(chave, cls(studio, Path(pasta)))

    def __init__(self, studio, pasta: Path):
        from nucleo.comum import ler_json
        from videos_longos import compilacao

        self.studio = studio
        self.pasta = pasta
        self.dados = compilacao.ler(pasta) or {"clipes": [], "sobras": []}
        self.projeto = ler_json(pasta / "projeto.json", {}) or {}
        self._arrastando = None
        self._redesenho_marcado = False
        self.linhas = []  # [(clipe, quadro)] (os testes leem)
        self.jan = nova_janela(studio.raiz)
        self.jan.title(f"Retrospectiva: {pasta.name}")
        self.jan.configure(bg=tema.FUNDO)
        q = tk.Frame(self.jan, bg=tema.FUNDO)
        q.pack(fill="both", expand=True, padx=tema.ESP_XG, pady=tema.ESP_G)
        topo = tk.Frame(q, bg=tema.FUNDO)
        topo.pack(fill="x")
        tema.rotulo(topo, f"Retrospectiva: {self.projeto.get('nome') or pasta.name}", "titulo").pack(side="left")
        self.btn_claude = ttk.Button(topo, text="Montar de novo (Claude)", style="Extra.TButton",
                                     command=self.montar_de_novo)  # fmt: skip
        self.btn_claude.pack(side="right")
        linha = tema.virar_cartao(tk.Frame(q, bg=tema.FUNDO))  # 1.18.1: num cartao
        linha.pack(fill="x", pady=(tema.ESP_M, 0))
        tema.rotulo(linha, "TÍTULO", "secao").pack(side="left")
        self.titulo = ttk.Entry(linha, font=tema.F_GRANDE, width=70)
        self.titulo.insert(0, str(self.dados.get("titulo") or ""))
        self.titulo.pack(side="left", padx=tema.ESP_M)
        self.titulo.bind("<FocusOut>", lambda e: self.guardar_titulo())
        self.titulo.bind("<Return>", lambda e: self.guardar_titulo())
        self.lbl_total = tk.Label(q, text="", bg=tema.FUNDO, fg=tema.TEXTO, font=tema.F_GRANDE_NEGRITO, anchor="w")
        self.lbl_total.pack(fill="x", pady=(tema.ESP_M, 0))
        tema.rotulo(q, "Arraste pela alça ≡ (ou ↑ ↓) para mudar a ordem. Começo e fim: 2 s por clique. Botão direito "
                    "num clipe: capítulo, trocar por outro momento, assistir.", "secundario", wraplength=1000).pack(
            fill="x", pady=(tema.ESP_P, tema.ESP_M))  # fmt: skip

        # lista com rolagem (uma retrospectiva de 1 h pode ter 40 clipes)
        caixa = tk.Frame(q, bg=tema.FUNDO)
        caixa.pack(fill="both", expand=True)
        self.tela = tk.Canvas(caixa, bg=tema.FUNDO, highlightthickness=0)
        barra = ttk.Scrollbar(caixa, command=self.tela.yview)
        self.tela.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.tela.pack(side="left", fill="both", expand=True)
        self.lista = tk.Frame(self.tela, bg=tema.FUNDO)
        self._janela_lista = self.tela.create_window(0, 0, window=self.lista, anchor="nw")
        self.lista.bind("<Configure>", lambda e: self.tela.configure(scrollregion=self.tela.bbox("all")))
        self.tela.bind("<Configure>", lambda e: self.tela.itemconfigure(self._janela_lista, width=e.width))
        for w in (self.tela, self.lista):
            w.bind("<MouseWheel>", self._rolar)

        fim = tk.Frame(q, bg=tema.FUNDO)
        fim.pack(fill="x", pady=(tema.ESP_G, 0))
        self.lbl_aviso = tk.Label(fim, text="", bg=tema.FUNDO, fg=tema.AMARELO, font=tema.F_TEXTO, anchor="w")
        self.lbl_aviso.pack(side="left", fill="x", expand=True)
        self.btn_gerar = ttk.Button(fim, text="Gerar a retrospectiva", style="Passo.TButton", command=self.gerar)
        self.btn_gerar.pack(side="right")
        ttk.Button(fim, text="Fechar", style="Extra.TButton", command=self.fechar).pack(side="right", padx=tema.ESP_M)
        self.desenhar()

    def fechar(self):
        self.guardar_titulo()  # o titulo escrito e gravado mesmo sem sair da caixa
        self.jan.destroy()

    def _rolar(self, evento):
        self.tela.yview_scroll(-1 if evento.delta > 0 else 1, "units")

    # ---------------------------------------------------------- gravar
    def guardar_titulo(self):
        titulo = self.titulo.get().strip()
        if titulo and titulo != self.dados.get("titulo"):
            self.dados["titulo"] = titulo[:100]
            self._gravar()

    def _gravar(self):
        from videos_longos import compilacao

        compilacao.gravar(self.pasta, self.dados)
        self.studio.pedir_atualizacao()

    def _mudou(self, novos: dict):
        self.dados = novos
        self._gravar()
        self.desenhar()

    # ---------------------------------------------------------- mexer
    def mover(self, de: int, para: int):
        from videos_longos import compilacao

        if de != para and 0 <= de < len(self.dados["clipes"]) and 0 <= para < len(self.dados["clipes"]):
            self._mudou(compilacao.mover(self.dados, de, para))

    def tirar(self, k: int):
        from videos_longos import compilacao

        self._mudou(compilacao.tirar(self.dados, k))

    def ajustar(self, k: int, d_inicio: float = 0.0, d_fim: float = 0.0):
        from videos_longos import compilacao

        dur = self._duracao_da_live(self.dados["clipes"][k])
        self._mudou(compilacao.ajustar(self.dados, k, d_inicio, d_fim, dur))

    def _duracao_da_live(self, clipe: dict) -> float:
        from nucleo.comum import PASTA_SHORTS, ler_json

        try:
            return float((ler_json(PASTA_SHORTS / clipe["projeto"] / "projeto.json", {}) or {}).get("duracao") or 0)
        except (TypeError, ValueError):
            return 0.0

    def trocar(self, k: int, s: int):
        from videos_longos import compilacao

        self._mudou(compilacao.trocar_por_sobra(self.dados, k, s))

    def capitulo(self, k: int, titulo: str | None = None):
        """Da nome ao capitulo que comeca no clipe k ("" tira; o primeiro clipe sempre tem um)."""
        if titulo is None:
            titulo = simpledialog.askstring("Capítulo", "Nome do capítulo que começa neste clipe (vazio = sem "
                                            "capítulo):", initialvalue=self.dados["clipes"][k].get("capitulo") or "",
                                            parent=self.jan)  # fmt: skip
            if titulo is None:
                return
        clipes = list(self.dados["clipes"])
        clipes[k] = {**clipes[k], "capitulo": titulo.strip()[:100]}
        self._mudou({**self.dados, "clipes": clipes})

    # ---------------------------------------------------------- lista
    def desenhar(self):
        for w in self.lista.winfo_children():
            w.destroy()
        self.linhas = []
        clipes = self.dados["clipes"]
        if not clipes:
            tema.rotulo(self.lista, "Nenhum clipe ainda. Clique em \"Montar de novo (Claude)\" ou espere a "
                        "montagem terminar (em \"Abertas agora\").", "secundario").pack(anchor="w", pady=tema.ESP_G)  # fmt: skip
        for k, c in enumerate(clipes):
            self._linha(k, c)
        self._resumo()

    def _linha(self, k: int, c: dict):
        from videos_longos.compilacao import rotulo_ep

        q = tk.Frame(self.lista, bg=tema.PAINEL)
        q.pack(fill="x", pady=(0, tema.ESP_P))
        alca = tk.Label(q, text="≡", bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_GRANDE, cursor="fleur", padx=8)
        alca.pack(side="left", fill="y")
        tk.Label(q, text=f"{k + 1}", bg=tema.PAINEL, fg=tema.DESTAQUE_TEXTO, font=tema.F_GRANDE_NEGRITO,
                 width=3).pack(side="left")  # fmt: skip
        video = Path(str(c.get("video") or ""))
        meio = (float(c["inicio"]) + float(c["fim"])) / 2
        imagem = ""
        if video.exists():
            imagem = imagem_do_video(self.jan, video, *MINI, self._miniatura_pronta, segundo=round(meio))
        mini = tk.Label(q, bg=tema.PRETO, image=imagem or "", width=MINI[0] if imagem else MINI[0] // 8,
                        height=MINI[1] if imagem else MINI[1] // 17)  # fmt: skip
        mini.imagem = imagem
        mini.pack(side="left", padx=tema.ESP_M, pady=tema.ESP_P)
        textos = tk.Frame(q, bg=tema.PAINEL)
        textos.pack(side="left", fill="x", expand=True)
        cima = (
            f"{rotulo_ep(c.get('ep'))}  ·  nota {float(c.get('nota') or 0):g}  ·  {tempo_txt(c['fim'] - c['inicio'])}"
        )
        tk.Label(textos, text=cima + (f"  ·  {c['titulo']}" if c.get("titulo") else ""), bg=tema.PAINEL, fg=tema.TEXTO,
                 font=tema.F_TEXTO_NEGRITO, anchor="w").pack(fill="x")  # fmt: skip
        baixo = f"{tempo_txt(c['inicio'])} → {tempo_txt(c['fim'])} da live ({c['projeto']})"
        if c.get("capitulo"):
            baixo = f"Capítulo: {c['capitulo']}   ·   " + baixo
        tk.Label(textos, text=baixo, bg=tema.PAINEL, fg=tema.DESTAQUE_TEXTO if c.get("capitulo") else tema.TEXTO_2,
                 font=tema.F_PEQUENA, anchor="w").pack(fill="x")  # fmt: skip
        botoes = [("✕", lambda: self.tirar(k), "Tirar (volta para os momentos de reserva)"),
                  ("↓", lambda: self.mover(k, k + 1), "Descer"), ("↑", lambda: self.mover(k, k - 1), "Subir"),
                  ("+2", lambda: self.ajustar(k, 0, PASSO), "Fim 2 s depois"),
                  ("−2", lambda: self.ajustar(k, 0, -PASSO), "Fim 2 s antes"),
                  ("+2", lambda: self.ajustar(k, PASSO, 0), "Começo 2 s depois"),
                  ("−2", lambda: self.ajustar(k, -PASSO, 0), "Começo 2 s antes"),
                  ("▶", lambda: self.assistir(k), "Assistir o clipe")]  # fmt: skip
        for n, (texto, comando, d) in enumerate(botoes):
            if n == 3:
                tk.Label(q, text="fim", bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_PEQUENA).pack(side="right")
            b = ttk.Button(q, text=texto, width=3, style="Extra.TButton", command=comando)
            dica(b, d).pack(side="right", padx=(0, tema.ESP_P))
            if n == 6:
                tk.Label(q, text="começo", bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_PEQUENA).pack(side="right")
        alca.bind("<ButtonPress-1>", lambda e, k=k: self._pegou(k))
        alca.bind("<ButtonRelease-1>", self._soltou)
        for w in (q, textos, mini, *textos.winfo_children()):
            ligar_botao_direito(w, lambda e, k=k: self.menu(e, k))
            w.bind("<MouseWheel>", self._rolar)
        self.linhas.append((c, q))

    def _miniatura_pronta(self):
        """Uma miniatura ficou pronta: redesenha uma vez so para as que ficarem prontas juntas (e nao no meio de
        um arraste, que perderia o clipe pego)."""
        if self._redesenho_marcado:
            return
        self._redesenho_marcado = True

        def redesenhar():
            if self._arrastando is not None:
                self.jan.after(300, redesenhar)
                return
            self._redesenho_marcado = False
            self.desenhar()

        self.jan.after(300, redesenhar)

    def itens_do_menu(self, k: int) -> list:
        from videos_longos.compilacao import rotulo_ep

        itens = [(tema.com_icone("assistir", "Assistir o clipe"), lambda: self.assistir(k)),
                 (tema.com_icone("editar", "Nome do capítulo que começa aqui..."), lambda: self.capitulo(k))]  # fmt: skip
        if self.dados["clipes"][k].get("capitulo") and k > 0:
            itens.append((tema.com_icone("excluir", "Tirar o capítulo daqui"), lambda: self.capitulo(k, "")))
        sobras = self.dados.get("sobras") or []
        if sobras:
            itens.append(None)
            for s, m in enumerate(sobras[:12]):
                texto = (f"Trocar por: {rotulo_ep(m.get('ep'))} · nota {float(m.get('nota') or 0):g} · "
                         f"{tempo_txt(m['fim'] - m['inicio'])} · {m.get('titulo') or '(sem título)'}")  # fmt: skip
                itens.append((tema.com_icone("de_novo", texto[:90]), lambda s=s: self.trocar(k, s)))
        itens += [None, (tema.com_icone("excluir", "Tirar este clipe"), lambda: self.tirar(k))]
        return itens

    def menu(self, evento, k: int):
        return montar_menu(self.jan, self.itens_do_menu(k))

    def _pegou(self, k):
        self._arrastando = k
        self.linhas[k][1].configure(bg=tema.BORDA)

    def _soltou(self, evento):
        de, self._arrastando = self._arrastando, None
        if de is None:
            return
        y, para = evento.y_root, de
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
        from videos_longos.compilacao import duracao

        clipes = self.dados["clipes"]
        alvo = float(self.dados.get("alvo") or self.projeto.get("alvo") or 0)
        lives = len({c["projeto"] for c in clipes})
        texto = f"{len(clipes)} clipes de {lives} live(s)  ·  {texto_tempo(duracao(clipes))}"
        if alvo:
            texto += f"  (pedido: {texto_tempo(alvo)})"
        texto += "  ·  um pouco menos no vídeo: os silêncios de dentro dos clipes saem"
        self.lbl_total.configure(text=texto)
        sobras = len(self.dados.get("sobras") or [])
        self.lbl_aviso.configure(text=f"{sobras} momento(s) de reserva para trocar (botão direito num clipe)."
                                 if sobras else "")  # fmt: skip

    # ---------------------------------------------------------- assistir, montar, gerar
    def assistir(self, k: int):
        """Corta o clipe da live original (em segundo plano) e abre no player."""
        from nucleo.video import SEM_JANELA, achar_programa

        c = self.dados["clipes"][k]
        video = Path(str(c.get("video") or ""))
        if not video.exists():
            messagebox.showinfo("Assistir o clipe", f"Não achei o vídeo da live:\n{video}", parent=self.jan)
            return
        # o nome muda com o clipe: o player pode estar com o anterior aberto (o Windows nao deixa gravar por cima)
        saida = DADOS_APP / "temp" / f"clipe_retrospectiva_{video.stem[:40]}_{c['inicio']:.0f}_{c['fim']:.0f}.mp4"
        if saida.exists() and saida.stat().st_size > 0:
            abrir(saida)
            return
        comando = [achar_programa("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{c['inicio']:.3f}",
                   "-t", f"{c['fim'] - c['inicio']:.3f}", "-i", str(video), "-map", "0:v:0", "-map", "0:a:0?",
                   "-vf", "scale=-2:540", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26", "-c:a", "aac",
                   str(saida)]  # fmt: skip

        def cortar():
            import subprocess

            saida.parent.mkdir(parents=True, exist_ok=True)
            r = subprocess.run(comando, capture_output=True, creationflags=SEM_JANELA)
            if r.returncode == 0 and saida.exists():
                return saida
            saida.unlink(missing_ok=True)  # pela metade: na proxima vez corta de novo
            return None

        def pronto(arq):
            if isinstance(arq, Path):
                abrir(arq)
            else:
                self.studio.notificar("Não consegui cortar o clipe para assistir.", "aviso")

        self.studio.notificar("Preparando o clipe...", "info", 3)
        em_segundo_plano(self.jan, cortar, pronto)

    def montar_de_novo(self):
        if self.dados["clipes"] and not messagebox.askyesno(
            "Montar de novo", "O Claude escolhe os momentos de novo e a lista de agora (com o que você mexeu) é "
            "trocada.\n\nMontar de novo?", parent=self.jan):  # fmt: skip
            return None
        if ja_rodando(self.pasta):
            messagebox.showinfo("Montar de novo", "Esta retrospectiva já está sendo montada ou gerada (veja em "
                                "\"Abertas agora\").", parent=self.jan)  # fmt: skip
            return None
        proc = rodar_script("videos_longos.compilacao", self.pasta, "--preparar")
        self.studio.notificar("Montando de novo. Acompanhe em \"Abertas agora\"; depois abra a revisão de novo.",
                              "info", 6)  # fmt: skip
        self.jan.destroy()
        return proc

    def gerar(self):
        self.guardar_titulo()
        if not self.dados["clipes"]:
            messagebox.showinfo("Gerar", "A lista está vazia.", parent=self.jan)
            return None
        faltando = sorted({c["projeto"] for c in self.dados["clipes"] if not Path(str(c.get("video") or "")).exists()})
        if faltando:
            messagebox.showinfo("Gerar", "Não achei o vídeo destas lives (foram movidas ou apagadas?):\n"
                                + "\n".join(faltando[:6]), parent=self.jan)  # fmt: skip
            return None
        if ja_rodando(self.pasta):
            messagebox.showinfo("Gerar", "Esta retrospectiva já está sendo montada ou gerada (veja em \"Abertas "
                                "agora\").", parent=self.jan)  # fmt: skip
            return None
        proc = rodar_script("videos_longos.gerar_compilacao", self.pasta)
        self.studio.notificar('Gerando a retrospectiva. Acompanhe em "Abertas agora".', "info", 6)
        self.jan.destroy()
        return proc
