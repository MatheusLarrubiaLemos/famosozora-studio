# Editor de legendas: revisar cada Short antes de postar.
# Aba "Legenda": a legenda em linhas (inicio, fim, quem fala, texto), destaca em amarelo o que o Claude marcou
# como incerto e sublinha possiveis erros de portugues. Duplo clique edita o texto ou o tempo ali mesmo
# (Enter salva, Esc cancela); o botao direito abre o menu da linha (ouvir, editar, trocar quem fala, censurar,
# inserir e excluir linha). Atalhos: Ctrl+S salvar, Ctrl+Z desfazer, Espaco tocar/parar, Delete, F2.
# Na lista de Shorts (esquerda), a tecla Delete exclui o Short selecionado.
# Aba "Falantes": liga cada voz detectada a uma pessoa do cadastro (nome e cor).
# Aba "Audio e edicao": musica tema e efeitos sonoros do Short (botao direito: ouvir, trocar, volume, excluir).
# Lista de Shorts (esquerda), botao direito: abrir, renderizar de novo, publicar, abrir pasta, excluir.
# Embaixo ficam so os botoes principais: Salvar, Renderizar e Publicar.
# Tela limpa (1.16.0): as explicacoes ficam nos baloes (mouse parado 3 s em cima de um texto sublinhado).
# Legenda ao vivo (1.16.0): clicar numa fala leva o video ate ela, e o que voce digita na caixa (ou na lista)
# aparece na hora em cima do video, antes mesmo do Enter.
# Abrir pelo EditorLegendas.abrir(): se o editor daquele video ja esta aberto, so traz a janela para a frente
# (clicar varias vezes nao abre varias janelas).
import copy
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from interface import tema
from interface.dica import dica, info
from interface.janela_pessoas import nova_pessoa
from interface.menus import abrir_menu, ligar_botao_direito, montar_menu
from interface.notificacao import notificar
from interface.painel_audio import PainelAudio
from interface.painel_falantes import NOVA, PainelFalantes
from interface.telas import nova_janela
from interface.utilidades import COR_FUNDO, COR_TEXTO, abrir, em_segundo_plano, mostrar_na_pasta, rodar_script
from nucleo import tocador
from nucleo.comum import DADOS_APP, ler_json, ler_tempo, tempo_txt
from nucleo.ortografia import Corretor
from nucleo.registro import registrar
from nucleo.video import achar_programa
from shorts import edicao as edicao_short
from shorts import pessoas, revisao
from shorts.censura import adicionar_a_lista, indices_da_lista, ler_censura, mascarar
from shorts.cortes import clima_do, ler_cortes, nota_do

COR_INCERTO = tema.INCERTO  # fundo amarelo escuro: palavra que o Claude marcou como [[incerta]]
AUTOMATICO = "(voz detectada)"
ESPERA_PREVIA_MS = 150  # digitando: espera esse tanto sem tecla nova para redesenhar a legenda do video


class EditorLegendas:
    abertos = {}  # pasta do projeto -> editor aberto dela

    @classmethod
    def abrir(cls, studio, info: dict):
        """Abre o editor do projeto. Se ja tem um aberto para ele, so traz essa janela para a frente."""
        aberto = cls.abertos.get(str(info["pasta"]))
        if aberto is not None:
            try:
                if aberto.jan.winfo_exists():
                    aberto.jan.deiconify()  # se estava minimizada, volta
                    aberto.jan.lift()
                    aberto.jan.focus_force()
                    return aberto
            except tk.TclError:
                pass
            cls.abertos.pop(str(info["pasta"]), None)
        return cls(studio, info)

    def __init__(self, studio, info: dict):
        self.studio = studio
        self.info = info
        self.pasta = info["pasta"]
        self.video = Path((ler_json(self.pasta / "projeto.json", {}) or {}).get("video", ""))
        self.shorts = (ler_json(self.pasta / "prontos" / "publicacao.json", {}) or {}).get("shorts", [])
        dados = ler_cortes(self.pasta, gravar_migracao=False) or {"cortes": []}
        self.cortes = dados["cortes"] if isinstance(dados["cortes"], list) else []
        self.shorts.sort(key=lambda s: (-nota_do(self.corte_do(s["n"])), s["n"]))  # os mais fortes primeiro
        self.corretor = Corretor()
        self.n = None  # numero do Short aberto
        self.palavras = []  # legenda em edicao
        self.originais = []  # legenda como saiu da geracao
        self.linhas = []  # posicoes das palavras de cada linha
        self.ligacoes = {}  # voz detectada -> pessoa (so deste Short)
        self.edicao = edicao_short.vazia()  # musica, efeitos e nome de quem fala deste Short
        self.trecho = (None, None)  # inicio e fim do corte no video original
        self.quem = pessoas.QuemFala()
        self.desfazer_pilha = []
        self.mudou = False
        self._linha_na_caixa = None  # a fala que esta na caixa de edicao agora
        self._id_previa = None  # redesenho da legenda do video agendado (digitando)

        self.jan = nova_janela(studio.raiz)
        self.jan.title(f"Revisar legendas - {info['nome']}")
        largura, altura = self.jan.winfo_screenwidth(), self.jan.winfo_screenheight()
        self.jan.geometry(f"{min(1700, largura - 40)}x{min(1000, altura - 90)}+20+10")
        try:  # como o CapCut: abre ocupando a tela toda
            self.jan.state("zoomed") if self.jan.tk.call("tk", "windowingsystem") == "win32" else None
        except tk.TclError:
            pass
        self.jan.configure(bg=COR_FUNDO)
        self.jan.protocol("WM_DELETE_WINDOW", self.fechar)
        EditorLegendas.abertos[str(self.pasta)] = self
        self.jan.bind("<Destroy>", self._fechou, add="+")
        self.jan.bind("<FocusIn>", self.recarregar_se_chegou_legenda)
        self.censurar_lista = tk.BooleanVar(value=False)
        # tela estilo CapCut (1.9.1): Shorts a esquerda, video no meio, Legenda/Falantes/Audio a direita e a
        # timeline (video, LEGENDA, MUSICA) embaixo, na largura toda
        self.painel = None  # o video do Short (o editor de video do Studio, encaixado no meio desta janela)
        self._linha_tocando = None
        self.rodape = tema.virar_cartao(tk.Frame(self.jan, bg=COR_FUNDO))  # a timeline (empacotada antes: fica com a largura toda)
        self.rodape.pack(side="bottom", fill="x", padx=14, pady=(0, 10))
        self._montar_lista_de_shorts()
        self.painel_direito = tema.virar_cartao(tk.Frame(self.jan, bg=COR_FUNDO, width=min(560, max(420, largura // 3))))
        self.painel_direito.pack(side="right", fill="y", padx=(0, 14), pady=12)
        self.painel_direito.pack_propagate(False)
        self.coluna_video = tema.virar_cartao(tk.Frame(self.jan, bg=COR_FUNDO))  # o video (meio)
        self.coluna_video.pack(side="left", fill="both", expand=True, padx=14, pady=12)
        self._montar_editor()
        self._ligar_atalhos()
        self.editando = None  # caixinha de edicao aberta em cima da linha (duplo clique)
        if self.shorts:
            self.lista.selection_set(0)
            self.abrir_short()

    # ---------------------------------------------------------- montagem
    def _montar_lista_de_shorts(self):
        esquerda = tema.virar_cartao(tk.Frame(self.jan, bg=COR_FUNDO))  # 1.18.1: cada parte num cartao
        esquerda.pack(side="left", fill="y", padx=(14, 0), pady=12)
        si = tema.SITUACAO_SHORT
        titulo = tk.Label(esquerda, text="Shorts", bg=COR_FUNDO, fg=COR_TEXTO, font=tema.F_TEXTO_NEGRITO)
        titulo.pack(anchor="w")
        info(titulo, [("Os Shorts deste vídeo, os mais fortes primeiro ([8] = nota do Claude).", None),
                      ("Botão direito: abrir, renderizar, publicar, abrir pasta, excluir.  Delete exclui.", None),
                      (f"{si['editado']} editado   {si['mudou']} mudou depois de gerar (renderize de novo)   "
                       f"{si['agendado']} agendado", tema.TEXTO_2)])  # fmt: skip
        estreita = self.jan.winfo_screenwidth() <= 1500  # notebook: lista mais fina (o video ocupa a direita)
        self.lista = tk.Listbox(
            esquerda, width=20 if estreita else 30, font=tema.F_PEQUENA, activestyle="none", bg=tema.PAINEL, fg=COR_TEXTO,
            selectbackground=tema.SELECAO, selectforeground=tema.TEXTO, highlightthickness=0, borderwidth=0, exportselection=False,
        )  # fmt: skip
        self.lista.pack(fill="y", expand=True, pady=(6, 0))
        self._agenda = self._agenda_dos_shorts()
        for s in self.shorts:
            self.lista.insert("end", self.rotulo_na_lista(s))
        self.lista.bind("<<ListboxSelect>>", lambda e: self.abrir_short())
        self.lista.bind("<Double-1>", lambda e: self.assistir())
        ligar_botao_direito(self.lista, self.menu_do_short)

    def _montar_editor(self):
        direita = tk.Frame(self.painel_direito, bg=COR_FUNDO)
        direita.pack(fill="both", expand=True)
        self.lbl_titulo = tk.Label(
            direita, text="", bg=COR_FUNDO, fg=COR_TEXTO, font=tema.F_TEXTO_NEGRITO, anchor="w", justify="left",
            wraplength=500,
        )
        self.lbl_titulo.pack(fill="x")
        self.lbl_aviso = tk.Label(direita, text="", bg=COR_FUNDO, fg=tema.TEXTO_2, font=tema.F_PEQUENA, anchor="w",
                                  justify="left", wraplength=500)  # fmt: skip
        self.lbl_aviso.pack(fill="x", pady=(2, 6))

        self._montar_botoes_de_baixo(direita)  # antes das abas: os botoes ficam sempre a vista
        self.abas = ttk.Notebook(direita)
        self.abas.pack(fill="both", expand=True)
        aba_legenda = tk.Frame(self.abas, bg=COR_FUNDO)
        aba_falantes = tk.Frame(self.abas, bg=COR_FUNDO)
        aba_audio = tk.Frame(self.abas, bg=COR_FUNDO)
        self.abas.add(aba_legenda, text="  Legenda  ")
        self.abas.add(aba_falantes, text="  Falantes  ")
        self.abas.add(aba_audio, text="  Áudio e edição  ")
        self._montar_aba_legenda(aba_legenda)
        self.painel_falantes = PainelFalantes(aba_falantes, self)
        self.painel_audio = PainelAudio(aba_audio, self)

    def _montar_aba_legenda(self, direita):
        quadro = tk.Frame(direita, bg=COR_FUNDO)
        self._quadro_lista_legenda = quadro  # empacotado no fim (side=bottom antes): a caixa nunca fica escondida
        self.tree = ttk.Treeview(
            quadro, columns=("ini", "fim", "quem", "texto"), show="headings", selectmode="browse",
            style="Editor.Treeview",
        )
        for col, titulo, largura, lado in [("ini", "Início", 70, "center"), ("fim", "Fim", 70, "center"),
                                           ("quem", "Quem fala", 100, "w"), ("texto", "Legenda", 300, "w")]:  # fmt: skip
            self.tree.heading(col, text=titulo)
            self.tree.column(col, width=largura, anchor=lado, stretch=(col == "texto"))
        barra = ttk.Scrollbar(quadro, command=self.tree.yview)
        self.tree.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.tag_configure("incerto", background=tema.INCERTO)
        self.tree.tag_configure("erro", foreground=tema.AMARELO)
        self.tree.tag_configure("tocando", background=tema.AZUL_FUNDO)  # a fala que o video esta tocando agora
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.mostrar_linha())
        # duplo clique edita ali mesmo (texto ou tempo); botao direito abre o menu da linha
        self.tree.bind("<Double-1>", self.duplo_clique)
        ligar_botao_direito(self.tree, self.menu_da_linha)

        rotulo_linha = info(tk.Label(direita, text="Editar a fala", bg=COR_FUNDO, fg=tema.TEXTO_2, font=tema.F_SECAO,
                                     anchor="w"), [
            ("Digite aqui: a legenda muda no vídeo na hora. Enter confirma e vai para a próxima fala.", None),
            ("Clique numa fala da lista (ou na faixa LEGENDA embaixo) e o vídeo vai até ela.", None),
            ("Fundo amarelo = o Claude não teve certeza  ·  sublinhado = possível erro  ·  riscado = censurada",
             tema.TEXTO_2),
            ("Espaço toca · F2 ou duplo clique edita na lista · Delete exclui a linha · Ctrl+Z desfaz · Ctrl+S salva"
             " · botão direito: mais opções", tema.TEXTO_2),
        ])  # fmt: skip
        self.caixa = tk.Text(
            direita, height=2, wrap="word", font=tema.F_MAIOR, bg=tema.CAMPO, fg=COR_TEXTO, insertbackground=COR_TEXTO,
            relief="flat", padx=8, pady=6, undo=False, width=40,
        )  # fmt: skip
        self.caixa.tag_configure("incerto", background=COR_INCERTO)
        self.caixa.tag_configure("erro", underline=True, underlinefg=tema.VERMELHO)
        self.caixa.tag_configure("censurada", overstrike=True, foreground=tema.TEXTO_2)
        self.caixa.bind("<Return>", self.aplicar_linha)
        self.caixa.bind("<KeyRelease>", lambda e: (self.pintar_caixa(), self.agendar_previa_ao_vivo()))
        ligar_botao_direito(self.caixa, self.menu_da_caixa)

        quem = tk.Frame(direita, bg=COR_FUNDO)
        quem.pack(side="bottom", fill="x", pady=(6, 0))
        self.caixa.pack(side="bottom", fill="x")
        rotulo_linha.pack(side="bottom", fill="x", pady=(8, 2))
        quadro.pack(fill="both", expand=True)
        self.lbl_quem = tk.Label(quem, text="", bg=COR_FUNDO, fg=COR_TEXTO, font=tema.F_TEXTO)
        self.lbl_quem.pack(side="left")
        self.lbl_contraste = tk.Label(quem, text="", bg=COR_FUNDO, fg=tema.AMARELO, font=tema.F_PEQUENA)
        self.lbl_contraste.pack(side="left", padx=6)
        dica(ttk.Checkbutton(quem, text="Censurar a lista", variable=self.censurar_lista,
                             command=self.mudou_censura_lista),
             "Censura neste Short as palavras do censura.txt (a lista de palavras proibidas)").pack(side="right")  # fmt: skip

    def _montar_botoes_de_baixo(self, direita):
        """So os botoes principais. O resto esta no botao direito e nos atalhos."""
        linha2 = tk.Frame(direita, bg=COR_FUNDO)
        dica(ttk.Button(linha2, text="Salvar (Ctrl+S)", style="Editor.TButton", command=self.salvar),
             "Salva a legenda revisada deste Short").pack(side="left")  # fmt: skip
        dica(ttk.Button(linha2, text="Publicar", style="EditorPasso.TButton", command=self.publicar),
             "Agendar este Short no YouTube (você revisa antes)").pack(side="right")  # fmt: skip
        dica(ttk.Button(linha2, text="Renderizar", style="EditorPasso.TButton", command=self.renderizar),
             "Gera o Short de novo com a legenda, a música e os cortes desta tela").pack(side="right", padx=6)  # fmt: skip
        linha2.pack(side="bottom", fill="x", pady=(10, 0))

    def _ligar_atalhos(self):
        j = self.jan
        j.bind("<Control-s>", lambda e: (self.salvar(), "break")[1])
        j.bind("<Control-S>", lambda e: (self.salvar(), "break")[1])
        j.bind("<Control-z>", self._atalho(self.desfazer))
        j.bind("<Control-Z>", self._atalho(self.desfazer))
        self.tree.bind("<space>", self._atalho(self.tocar_ou_pausar))
        self.tree.bind("<Delete>", self._atalho(self.excluir_linha))
        self.tree.bind("<F2>", self._atalho(lambda: self.editar_celula("texto")))
        self.tree.bind("<Return>", self._atalho(lambda: self.editar_celula("texto")))
        self.lista.bind("<space>", self._atalho(self.tocar_ou_pausar))
        self.lista.bind("<Delete>", self._atalho(self.excluir_short))  # na lista de Shorts: exclui o Short

    def _atalho(self, funcao):
        """Atalho que nao atrapalha quando voce esta digitando numa caixa de texto."""

        def rodar(evento):
            if isinstance(evento.widget, (tk.Entry, ttk.Entry, tk.Text)) and evento.widget is not self.tree:
                return None
            funcao()
            return "break"

        return rodar

    # ---------------------------------------------------------- abrir um Short
    def ajustar_corte(self):
        """O video do Short (editor encaixado na coluna da direita): poe o foco nele e devolve o editor."""
        if self.painel and self.painel.timeline is not None:
            self.painel.timeline.focus_set()
        return self.painel

    def abrir_video(self):
        """Coluna da direita: o video do Short aberto, com a timeline e os cortes (o mesmo editor de video do Studio,
        so que encaixado aqui). Clicar numa fala leva o video ate ela; tocando, a fala da vez fica destacada."""
        from editor.janela_editor import JanelaEditor

        if self.painel is not None:
            self.painel.fechar()
            self.painel = None
        self._linha_tocando = None
        if not self.n:
            return
        self.painel = JanelaEditor(self.studio, self.info, "short", self.n, container=self.coluna_video,
                                   container_baixo=self.rodape)  # fmt: skip
        self.painel.ao_tique = self._video_andou
        self.painel.ao_carregar = self._faixas_da_timeline

    # ---------------------------------------------------------- faixas LEGENDA e MUSICA da timeline (estilo CapCut)
    def _faixas_da_timeline(self):
        if self.painel is None or self.painel.timeline is None:
            return
        self._legenda_na_previa()
        self.painel.timeline.definir_extras([
            {"nome": "LEGENDA", "altura": 22, "desenhar": self._desenhar_legenda, "clique": self._clicou_legenda},
            {"nome": "MÚSICA", "altura": 16, "desenhar": self._desenhar_musica, "clique": None},
        ])  # fmt: skip

    def _legenda_na_previa(self, palavras=None):
        """A legenda em cima do video da previa (1.11.4), no mesmo estilo do Short pronto: a mesma conta do render
        (montar_ass, censura, cor de cada pessoa), so que com os tempos do video original. Atualiza a cada edicao.
        palavras: a legenda a mostrar (padrao: a de agora); a previa ao vivo passa a legenda com o que esta sendo
        digitado, ainda sem guardar."""
        if getattr(self, "painel", None) is None or self.painel.player is None:
            return
        try:
            from shorts.censura import aplicar as censurar
            from shorts.legendas import montar_ass

            ws = censurar(copy.deepcopy(self.palavras if palavras is None else palavras),
                          bool(self.censurar_lista.get()))  # fmt: skip
            ws = [w for w in ws if str(w.get("p") or "").strip()]
            if not ws:
                self.painel.definir_legenda(None)
                return
            fim = max(w["f"] for w in ws) + 1.0
            texto = montar_ass([(0.0, ws, fim)], "", "", fim, None, quem=self.quem,
                               mostrar_nome=bool(self.edicao.get("mostrar_nome_falante")))  # fmt: skip
            self.painel.definir_legenda(texto)
        except Exception as e:
            registrar("revisar legendas: legenda da prévia", e)

    def _desenhar_legenda(self, tl, y0, y1):
        """Cada fala e um bloco (como as legendas no CapCut). A selecionada fica laranja; a que toca, azul."""
        a, b = tl.visivel()
        sel = self.linha_atual()
        for k, posicoes in enumerate(self.linhas):
            ws = [self.palavras[p] for p in posicoes]
            if not ws or ws[-1]["f"] < a or ws[0]["i"] > b:
                continue
            x0, x1 = tl.x_de(ws[0]["i"]), max(tl.x_de(ws[0]["i"]) + 3, tl.x_de(ws[-1]["f"]))
            cor = tema.DESTAQUE if k == sel else (tema.AZUL_FUNDO if k == self._linha_tocando else tema.TL_FALA)
            tl.create_rectangle(x0, y0 + 2, x1, y1 - 2, fill=cor, outline=tema.BORDA)
            if x1 - x0 > 30:
                texto = revisao.texto_da_linha(self.palavras, posicoes)
                largura_letras = max(1, int((x1 - x0 - 6) / 6))
                tl.create_text(x0 + 3, (y0 + y1) / 2, text=texto[:largura_letras], anchor="w",
                               fill=tema.TEXTO_ESCURO if k == sel else tema.TEXTO, font=tema.F_PEQUENA)  # fmt: skip

    def _clicou_legenda(self, t: float):
        """Clique num bloco da faixa LEGENDA: seleciona a fala na lista (e o video vai ate ela)."""
        for k, posicoes in enumerate(self.linhas):
            ws = [self.palavras[p] for p in posicoes]
            if ws and ws[0]["i"] - 0.1 <= t <= ws[-1]["f"] + 0.1:
                self.tree.selection_set(str(k))
                self.tree.see(str(k))
                self.mostrar_linha()
                return
        if self.painel:
            self.painel.pular(t)

    def _desenhar_musica(self, tl, y0, y1):
        """A musica do Short (e as trocas) e os efeitos sonoros, no tempo do video (aproximado: o Short comeca no
        comeco do corte)."""
        ini = self.trecho[0] if self.trecho[0] is not None else (self.painel.estado.limites or (0, 0))[0]
        fim = self.trecho[1] if self.trecho[1] is not None else (self.painel.estado.limites or (0, 0))[1]
        ed = self.edicao or {}
        musica = ed.get("musica") or {}
        if musica.get("ligada", True) and (musica.get("arquivo") or ed.get("trocas_musica")):
            tl.create_rectangle(tl.x_de(ini), y0 + 3, tl.x_de(fim), y1 - 3, fill=tema.TL_MUSICA, outline="")
            nome = Path(str(musica.get("arquivo") or "")).stem
            if nome:
                tl.create_text(tl.x_de(ini) + 40, (y0 + y1) / 2, text=nome[:40], anchor="w", fill=tema.TEXTO,
                               font=tema.F_PEQUENA)  # fmt: skip
            for troca in ed.get("trocas_musica") or []:
                x = tl.x_de(ini + float(troca.get("tempo", 0)))
                tl.create_line(x, y0, x, y1, fill=tema.TL_MARCADOR, width=2)
        if ed.get("efeitos_ligados", True):
            for e in ed.get("efeitos") or []:
                x = tl.x_de(ini + float(e.get("tempo", 0)))
                tl.create_text(x, (y0 + y1) / 2, text="♪", fill=tema.TL_MARCADOR, font=tema.F_PEQUENA_NEGRITO)

    def _video_andou(self, t: float, tocando: bool):
        """O video andou: destaca na lista a fala que esta passando."""
        k = None
        if tocando:
            for j, posicoes in enumerate(self.linhas):
                ws = [self.palavras[p] for p in posicoes]
                if ws and ws[0]["i"] - 0.05 <= t <= ws[-1]["f"] + 0.25:
                    k = j
                    break
        if k == self._linha_tocando:
            return
        try:
            if self._linha_tocando is not None and self.tree.exists(str(self._linha_tocando)):
                tags = [x for x in self.tree.item(str(self._linha_tocando), "tags") if x != "tocando"]
                self.tree.item(str(self._linha_tocando), tags=tags)
            if k is not None and self.tree.exists(str(k)):
                self.tree.item(str(k), tags=[*self.tree.item(str(k), "tags"), "tocando"])
                self.tree.see(str(k))
        except tk.TclError:
            return
        self._linha_tocando = k
        if self.painel and self.painel.timeline is not None:
            self.painel.timeline.desenhar()

    def _video_na_linha(self, k: int, antes: float = 0.3) -> bool:
        """Leva o video ate o comeco da fala k (antes = quantos segundos antes dela). False se o video nao abriu.
        Com antes negativo o video para DENTRO da fala: o quadro parado ja mostra a legenda dela."""
        p = self.painel
        if p is None or p.player is None or p.estado is None or not self.linhas or k >= len(self.linhas):
            return False
        p.pular(max(p.estado.inicio, self.palavras[self.linhas[k][0]]["i"] - antes))
        return True

    def _dentro_da_linha(self, k: int) -> bool:
        """O video parado esta dentro da fala k (a legenda dela aparece no quadro)?"""
        p = self.painel
        if p is None or p.player is None or k is None or k >= len(self.linhas):
            return False
        try:
            t = p.tempo()
        except Exception:
            return False
        ws = [self.palavras[x] for x in self.linhas[k]]
        return ws[0]["i"] <= t <= ws[-1]["f"]

    # ---------------------------------------------------------- legenda ao vivo (o que voce digita aparece no video)
    def agendar_previa_ao_vivo(self, ler_texto=None):
        """Digitou uma letra: daqui a pouco a legenda do video mostra o texto novo (espera parar de digitar um
        instante, para nao redesenhar a cada tecla). ler_texto: de onde vem o texto (padrao: a caixa da fala)."""
        self._cancelar_previa()
        self._id_previa = self.jan.after(ESPERA_PREVIA_MS, lambda: self.previa_ao_vivo(ler_texto))

    def _cancelar_previa(self):
        if self._id_previa:
            try:
                self.jan.after_cancel(self._id_previa)
            except tk.TclError:
                pass
            self._id_previa = None

    def previa_ao_vivo(self, ler_texto=None):
        """Mostra no video (e na lista) a fala selecionada com o texto que esta sendo digitado, sem guardar ainda.
        Guardar continua sendo no Enter (ou ao trocar de fala): o Ctrl+Z desfaz a fala inteira de uma vez."""
        self._id_previa = None
        k = self.linha_atual()
        if k is None or k >= len(self.linhas):
            return
        try:
            texto = ler_texto() if ler_texto else self.caixa.get("1.0", "end-1c")
        except tk.TclError:
            return
        novo = " ".join(texto.split())
        if not novo:
            return
        try:
            self.tree.set(str(k), "texto", novo)
        except tk.TclError:
            pass
        self._legenda_na_previa(revisao.trocar_texto_da_linha(self.palavras, self.linhas[k], novo))
        p = self.painel
        if p is not None and p.player is not None and not p.player.tocando() and not self._dentro_da_linha(k):
            self._video_na_linha(k, antes=-0.05)  # o quadro parado mostra a fala que voce esta mudando

    def corte_do(self, n: int) -> dict:
        """O corte do Claude (cortes.json) que virou o Short n."""
        return self.cortes[n - 1] if 0 < n <= len(self.cortes) and isinstance(self.cortes[n - 1], dict) else {}

    def rotulo_na_lista(self, s: dict) -> str:
        """'✎ ⟳ [8] 01 - titulo.mp4  📅 06/12': editado, mudou depois de gerar, nota do Claude, agendado para o dia."""
        si = tema.SITUACAO_SHORT
        editado = self.foi_editado(s["n"])
        marca = (si["editado"] if editado else " ") + " " + (si["mudou"] if editado and self.mudou_depois_de_gerar(s)
                                                              else " ")  # fmt: skip
        c = self.corte_do(s["n"])
        nota = f"[{nota_do(c):.0f}] " if "nota" in c else ""
        dia = getattr(self, "_agenda", {}).get(s.get("arquivo", ""))
        return f"{marca} {nota}{s['arquivo']}" + (f"  {si['agendado']} {dia}" if dia else "")

    def mudou_depois_de_gerar(self, s: dict) -> bool:
        """A legenda ou a edicao do Short foi salva DEPOIS do arquivo pronto: precisa renderizar de novo."""
        pronto = self.pasta / "prontos" / s.get("arquivo", "")
        if not pronto.exists():
            return False
        n = s["n"]
        arqs = [self.pasta / "legendas" / f"{n:02d}_editada.json", self.pasta / "edicao_shorts" / f"{n:02d}_edicao.json",
                self.pasta / "edicao_shorts" / f"{n:02d}_autoedit.json"]  # fmt: skip
        datas = [a.stat().st_mtime for a in arqs if a.exists()]
        return bool(datas) and max(datas) > pronto.stat().st_mtime + 1

    def _agenda_dos_shorts(self) -> dict:
        """{arquivo: 'dd/mm'} dos Shorts agendados (ou no ar) no YouTube ou na fila de publicacao."""
        from publicacao import fila
        from publicacao.horario import em_brasilia

        dias = {}
        try:
            itens = fila.itens()
        except Exception:
            itens = []
        for it in itens:
            if it.get("tipo") == "short" and it.get("projeto") == self.info.get("nome") and it.get("status") != "erro":
                dias[Path(str(it.get("video", ""))).name] = it.get("horario")
        for s in self.shorts:
            if s.get("agendado_para"):
                dias[s.get("arquivo", "")] = s["agendado_para"]
        saida = {}
        for arq, quando in dias.items():
            try:
                saida[arq] = em_brasilia(quando).strftime("%d/%m")
            except Exception:
                continue
        return saida

    def atual(self):
        sel = self.lista.curselection()
        return self.shorts[sel[0]] if sel else None

    def abrir_short(self):
        s = self.atual()
        if not s or s["n"] == self.n:
            return
        if self.mudou and not messagebox.askyesno(
            "Revisar legendas",
            "Você mudou este Short e não salvou.\nTrocar de Short e perder as mudanças?",
            parent=self.jan,
        ):
            self.lista.selection_clear(0, "end")
            self.lista.selection_set(next(k for k, x in enumerate(self.shorts) if x["n"] == self.n))
            return
        self.n = s["n"]
        original = revisao.ler_original(self.pasta, self.n)
        self.trecho = (original.get("inicio"), original.get("fim")) if original else (None, None)
        editada = revisao.editada_do_trecho(self.pasta, self.n, *self.trecho)  # editada de outro corte nao vale
        self.originais = original["palavras"] if original else []
        self.palavras = copy.deepcopy(editada["palavras"] if editada else self.originais)
        self.censurar_lista.set(bool(editada and editada.get("censurar_lista")))
        self.ligacoes = pessoas.ler_ligacoes(self.pasta, self.n, *self.trecho)
        self.edicao = self.ler_edicao_do_short()
        self.desfazer_pilha, self.mudou = [], False
        c = self.corte_do(self.n)
        detalhes = [f"nota {nota_do(c):.0f}/10" if "nota" in c else "", f"clima: {clima_do(c)}" if clima_do(c) else "",
                    f"por que prende: {c['motivo']}" if c.get("motivo") else ""]  # fmt: skip
        self.lbl_titulo.config(text=f"{s['arquivo']}   ({s.get('duracao', '?')} s)")
        info(self.lbl_titulo, "\n".join(x for x in detalhes if x))  # nota, clima e o porque: no balao
        self.redesenhar(manter=0)
        self.abrir_video()

    def sugestao_do_short(self) -> dict:
        """O que saiu da geracao (sugestao do Claude). Short sem sugestao guardada: tudo no padrao."""
        ini, fim = self.trecho
        sug = edicao_short.ler_sugestao(self.pasta, self.n)
        if sug is not None and (ini is None or edicao_short.mesmo_corte(sug, ini, fim)):
            return sug
        from shorts.gerar_shorts import sugestao_sem_render  # Short gerado antes da 1.4.0: monta a sugestao agora

        sug = sugestao_sem_render(self.pasta, self.n)
        if sug is not None and (ini is None or edicao_short.mesmo_corte(sug, ini, fim)):
            return sug
        return edicao_short.vazia(ini, fim)

    def ler_edicao_do_short(self) -> dict:
        ini, fim = self.trecho
        ed = edicao_short.ler_edicao(self.pasta, self.n)
        if ed is not None and (ini is None or edicao_short.mesmo_corte(ed, ini, fim)):
            return ed
        return copy.deepcopy(self.sugestao_do_short())

    def recarregar_se_chegou_legenda(self, evento=None):
        """Short antigo sem legenda guardada: depois de renderizar de novo, a legenda aparece sozinha."""
        if self.n is not None and not self.palavras:
            original = revisao.ler_original(self.pasta, self.n)
            if original:
                self.originais = original["palavras"]
                self.palavras = copy.deepcopy(self.originais)
                self.mostrar()

    def mostrar(self, manter=None):
        """Redesenha a lista de linhas. 'manter' = numero da linha que continua selecionada."""
        self.tree.delete(*self.tree.get_children())
        self.caixa.delete("1.0", "end")
        self._linha_na_caixa = None
        self._cancelar_previa()
        if not self.palavras:
            self.linhas = []
            self.lbl_aviso.config(
                fg=tema.AMARELO,
                text="Esse Short foi gerado numa versão antiga e não tem a legenda guardada.\n"
                'Clique em "Renderizar de novo só este Short" uma vez; depois dá para revisar.',
            )
            self._legenda_na_previa()
            return
        self.quem = pessoas.QuemFala(self.ligacoes)
        self.linhas = revisao.dividir_em_linhas(self.palavras)
        da_lista = indices_da_lista(self.palavras, ler_censura()) if self.censurar_lista.get() else set()
        incertas = erros = 0
        for k, posicoes in enumerate(self.linhas):
            ws = [self.palavras[p] for p in posicoes]
            tem_incerta = any(w.get("inc") for w in ws)
            tem_erro = any(self.corretor.parece_errada(w["p"]) for w in ws)
            incertas += tem_incerta
            erros += tem_erro
            texto = " ".join(
                mascarar(w["p"]) if (w.get("cx") or p in da_lista) else w["p"] for p, w in zip(posicoes, ws)
            )
            tags = ("incerto",) if tem_incerta else (("erro",) if tem_erro else ())
            valores = (self._tempo(ws[0]["i"]), self._tempo(ws[-1]["f"]), self.quem.pessoa(ws[0])["nome"], texto)
            self.tree.insert("", "end", iid=str(k), tags=tags, values=valores)
        estado = "editada à mão" if revisao.ler_editada(self.pasta, self.n) else "original (como saiu da geração)"
        partes = [f"{len(self.linhas)} falas"]
        if incertas:
            partes.append(f"{incertas} incerta" + ("s" if incertas > 1 else ""))
        if erros:
            partes.append(f"{erros} com possível erro")
        self.lbl_aviso.config(fg=tema.AMARELO if self.mudou else tema.TEXTO_2,
                              text="  ·  ".join(partes) + ("  ·  não salvo" if self.mudou else ""))  # fmt: skip
        info(self.lbl_aviso, f"Legenda {estado}." + ("" if self.corretor.disponivel else
                                                    "\nCorretor ortográfico indisponível neste PC."))  # fmt: skip
        if self.linhas:
            alvo = str(min(manter if manter is not None else 0, len(self.linhas) - 1))
            self.tree.selection_set(alvo)
            self.tree.see(alvo)
            self.mostrar_linha()  # enche a caixa na hora (sem esperar o aviso de selecao da lista)
        self._legenda_na_previa()  # toda edicao passa por aqui: a legenda da previa acompanha

    def _tempo(self, seg: float) -> str:
        return tempo_txt(seg, ms=True)[3:-2]  # MM:SS.d

    # ---------------------------------------------------------- linha selecionada
    def linha_atual(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def mostrar_linha(self):
        k = self.linha_atual()
        if self._guardar_o_digitado(k):
            return  # a lista foi redesenhada com o texto novo (e ja mostrou a fala escolhida)
        self.caixa.delete("1.0", "end")
        self._linha_na_caixa = k
        if k is None:
            self.lbl_quem.config(text="")
            return
        self.caixa.insert("1.0", revisao.texto_da_linha(self.palavras, self.linhas[k]))
        self.pintar_caixa()
        self.mostrar_quem_da_linha(k)
        if self.painel and self.painel.player and not self.painel.player.tocando() and not self._dentro_da_linha(k):
            self._video_na_linha(k, antes=-0.05)  # clicou na fala: o video vai ate ela e o quadro ja mostra a legenda
        if self.painel and self.painel.timeline is not None:
            self.painel.timeline.desenhar()

    def _guardar_o_digitado(self, k_novo) -> bool:
        """Trocou de fala com texto digitado e sem Enter na anterior: guarda esse texto (ele ja aparecia no video;
        perder sem avisar seria pior). True se guardou (a lista foi redesenhada)."""
        anterior = self._linha_na_caixa
        if anterior is None or anterior == k_novo or anterior >= len(self.linhas):
            return False
        try:
            digitado = " ".join(self.caixa.get("1.0", "end-1c").split())
        except tk.TclError:
            return False
        if not digitado or digitado == revisao.texto_da_linha(self.palavras, self.linhas[anterior]):
            return False
        self.guardar_para_desfazer()
        self.palavras = revisao.trocar_texto_da_linha(self.palavras, self.linhas[anterior], digitado)
        self.mostrar(manter=k_novo)
        return True

    # ---------------------------------------------------------- quem fala na linha
    def mostrar_quem_da_linha(self, k: int):
        """Lista de pessoas da linha e a cor da pessoa na caixa (previa da cor da legenda)."""
        w = self.palavras[self.linhas[k][0]]
        self.quem = pessoas.QuemFala(self.ligacoes, pessoas.ler_pessoas())
        pessoa = self.quem.pessoa(w)
        automatico = "s" in w and not w.get("pessoa")
        self.lbl_quem.config(text=f"Quem fala: {pessoa['nome']}" + ("  (voz detectada)" if automatico else ""),
                             fg=pessoa["cor"])  # fmt: skip
        self.caixa.configure(fg=pessoa["cor"])
        self.lbl_contraste.config(text="⚠ cor escura: difícil de ler" if pessoas.dificil_de_ler(pessoa["cor"]) else "")

    def opcoes_de_quem(self, k: int) -> list:
        """Quem pode falar na linha k: (voz detectada), as pessoas do cadastro e '+ nova pessoa...'."""
        w = self.palavras[self.linhas[k][0]]
        return ([AUTOMATICO] if "s" in w else []) + [p["nome"] for p in pessoas.ler_pessoas()] + [NOVA]

    def quem_esta_na_linha(self, k: int) -> str:
        w = self.palavras[self.linhas[k][0]]
        return w["pessoa"] if w.get("pessoa") else (AUTOMATICO if "s" in w else self.quem.pessoa(w)["nome"])

    def trocar_quem_da_linha(self, escolha: str):
        """Corrige o detector: grava a pessoa em cada palavra da linha (fica firme mesmo editando o texto)."""
        k = self.linha_atual()
        if k is None:
            return
        if escolha == NOVA:
            p = nova_pessoa(self.jan)
            if not p:
                self.mostrar_quem_da_linha(k)
                return
            escolha = p["nome"]
        self.aplicar_linha()
        posicoes = self.linhas[k]

        def aplicar():
            for pos in posicoes:
                w = self.palavras[pos]
                if escolha == AUTOMATICO:
                    w.pop("pessoa", None)
                else:
                    w["pessoa"] = escolha

        self.mudar(aplicar, manter=k)

    def pintar_caixa(self):
        """Pinta cada palavra da caixa: incerta (amarelo), possivel erro (sublinhado) e censurada (riscado)."""
        for tag in ("incerto", "erro", "censurada"):
            self.caixa.tag_remove(tag, "1.0", "end")
        k = self.linha_atual()
        if k is None:
            return
        texto = self.caixa.get("1.0", "end-1c")
        ws = [self.palavras[p] for p in self.linhas[k]]
        mesma_quantidade = len(texto.split()) == len(ws)
        pos = 0
        for j, token in enumerate(texto.split()):
            ini = texto.index(token, pos)
            pos = ini + len(token)
            a, b = f"1.0+{ini}c", f"1.0+{pos}c"
            if mesma_quantidade and ws[j].get("inc") and ws[j]["p"] == token:
                self.caixa.tag_add("incerto", a, b)
            if mesma_quantidade and ws[j].get("cx"):
                self.caixa.tag_add("censurada", a, b)
            if self.corretor.parece_errada(token):
                self.caixa.tag_add("erro", a, b)

    def palavra_sob_o_cursor(self):
        """Posicao (dentro da linha) da palavra onde esta o cursor da caixa, ou None."""
        texto = self.caixa.get("1.0", "end-1c")
        cursor = len(self.caixa.get("1.0", "insert"))
        pos = 0
        for j, token in enumerate(texto.split()):
            ini = texto.index(token, pos)
            pos = ini + len(token)
            if ini <= cursor <= pos:
                return j
        return None

    def estado(self, censurar=None) -> dict:
        """Foto de tudo o que da para mudar neste Short (para o Desfazer)."""
        return copy.deepcopy({
            "palavras": self.palavras, "censurar": self.censurar_lista.get() if censurar is None else censurar,
            "ligacoes": self.ligacoes, "edicao": self.edicao,
        })  # fmt: skip

    def guardar_para_desfazer(self, censurar=None):
        self.desfazer_pilha.append(self.estado(censurar))
        self.mudou = True

    def mudar(self, aplicar, manter=None):
        """Guarda a foto para o Desfazer, faz a mudanca e redesenha tudo."""
        self.guardar_para_desfazer()
        aplicar()
        self.redesenhar(manter)

    def redesenhar(self, manter=None):
        self.mostrar(manter=self.linha_atual() if manter is None else manter)
        self.painel_falantes.mostrar()
        self.painel_audio.mostrar()
        if getattr(self, "painel", None) is not None and self.painel.timeline is not None:
            self.painel.timeline.desenhar()  # faixas LEGENDA e MUSICA acompanham a edicao

    def aplicar_linha(self, evento=None):
        k = self.linha_atual()
        if k is None:
            return "break"
        novo = " ".join(self.caixa.get("1.0", "end-1c").split())
        if not novo and evento is None:
            return "break"  # caixa vazia sem voce ter apertado Enter: nao apaga a linha
        if novo != revisao.texto_da_linha(self.palavras, self.linhas[k]):
            if not novo and len(self.linhas) == 1:
                messagebox.showinfo("Revisar legendas", "A legenda não pode ficar vazia.", parent=self.jan)
                return "break"
            self.guardar_para_desfazer()
            self.palavras = revisao.trocar_texto_da_linha(self.palavras, self.linhas[k], novo)
            self.mostrar(manter=k + 1 if evento is not None else k)
        elif evento is not None and k + 1 < len(self.linhas):
            self.tree.selection_set(str(k + 1))
            self.tree.see(str(k + 1))
        return "break"

    # ---------------------------------------------------------- censura
    def censurar_palavra(self, ligar: bool, j=None):
        """Censura (ou tira a censura) da palavra j da linha. Sem j: a palavra onde esta o cursor da caixa."""
        k = self.linha_atual()
        if j is None:
            j = self.palavra_sob_o_cursor()
        else:
            self.mostrar_linha()  # a caixa volta para o texto da linha (o menu ja mostra as palavras certas)
        if k is None or j is None or j >= len(self.linhas[k]):
            messagebox.showinfo(
                "Censura", "Clique em cima da palavra, na caixa da linha selecionada, e tente de novo.", parent=self.jan
            )
            return
        self.aplicar_linha()  # se o texto da caixa mudou, vale o texto novo
        if j >= len(self.linhas[k]):
            return
        w = self.palavras[self.linhas[k][j]]
        if bool(w.get("cx")) == ligar:
            return
        self.guardar_para_desfazer()
        if ligar:
            w["cx"] = True
        else:
            w.pop("cx", None)
        self.mostrar(manter=k)

    def adicionar_sempre(self, j=None):
        k = self.linha_atual()
        j = self.palavra_sob_o_cursor() if j is None else j
        if k is None or j is None or j >= len(self.linhas[k]):
            messagebox.showinfo(
                "Censura", "Clique em cima da palavra, na caixa da linha, e tente de novo.", parent=self.jan
            )
            return
        palavra = self.palavras[self.linhas[k][j]]["p"]
        if not messagebox.askyesno(
            "Adicionar sempre à lista",
            f'Gravar "{palavra.strip(".,!?").lower()}" no censura.txt?\n\n'
            "Ela passa a ser censurada em todo Short em que a opção\n"
            '"Censurar as palavras da lista" estiver marcada.',
            parent=self.jan,
        ):
            return
        adicionar_a_lista(palavra)
        if not self.censurar_lista.get():
            self.guardar_para_desfazer()
            self.censurar_lista.set(True)
        self.mostrar(manter=k)

    def mudou_censura_lista(self):
        self.guardar_para_desfazer(censurar=not self.censurar_lista.get())
        self.mostrar(manter=self.linha_atual())

    # ---------------------------------------------------------- ouvir e assistir
    def ouvir(self):
        """Corta do video original so o trecho da linha (com meio segundo de folga) e abre no player."""
        k = self.linha_atual()
        if k is None:
            return
        if not self.video.exists():
            messagebox.showinfo("Ouvir trecho", f"Não achei o vídeo original:\n{self.video}", parent=self.jan)
            return
        ws = [self.palavras[p] for p in self.linhas[k]]
        self.tocar_trecho(max(0.0, ws[0]["i"] - 0.5), ws[-1]["f"] + 0.5, f"{k:03d}")

    def tocar_trecho(self, ini: float, fim: float, nome: str):
        """Corta o trecho do video original (ini e fim em segundos) e abre no player."""
        if not self.video.exists():
            messagebox.showinfo("Ouvir trecho", f"Não achei o vídeo original:\n{self.video}", parent=self.jan)
            return
        pasta = DADOS_APP / "temp"
        pasta.mkdir(parents=True, exist_ok=True)
        saida = pasta / f"trecho_{self.n:02d}_{nome}.mp4"
        comando = [achar_programa("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{ini:.3f}",
                   "-t", f"{fim - ini:.3f}", "-i", str(self.video), "-map", "0:v:0", "-map", "0:a:0", "-vf", "scale=-2:540",
                   "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26", "-c:a", "aac", str(saida)]  # fmt: skip
        self.rodar_e_abrir(comando, saida, "Ouvir trecho")

    def rodar_e_abrir(self, comando: list, saida: Path, titulo: str):
        """Roda o ffmpeg (corte ou previa de audio) em segundo plano e abre o resultado no player.
        Antes rodava na linha da tela: o editor ficava travado ("Não respondendo") enquanto o trecho era cortado."""
        if not self.video.exists():
            messagebox.showinfo(titulo, f"Não achei o vídeo original:\n{self.video}", parent=self.jan)
            return
        notificar(self.jan, "Preparando o trecho...", "info", 3)

        def rodar():
            return subprocess.run(
                comando, capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )

        def pronto(r):
            if isinstance(r, Exception) or r.returncode != 0 or not Path(saida).exists():
                detalhe = str(r) if isinstance(r, Exception) else (r.stderr or "")
                pai = self.jan if self.jan.winfo_exists() else self.studio.raiz
                messagebox.showerror(titulo, "Não consegui montar o trecho:\n" + detalhe[-300:], parent=pai)
                return
            abrir(saida)

        em_segundo_plano(self.studio.raiz, rodar, pronto)

    def abrir_arquivo(self, arquivo: Path):
        abrir(arquivo)

    def assistir(self):
        s = self.atual()
        if s and (self.pasta / "prontos" / s["arquivo"]).exists():
            abrir(self.pasta / "prontos" / s["arquivo"])
        else:
            messagebox.showinfo(
                "Assistir", "Esse Short não está na pasta (foi limpo?). Renderize de novo.", parent=self.jan
            )

    # ---------------------------------------------------------- salvar, desfazer, renderizar
    def desfazer(self):
        if not self.desfazer_pilha:
            return
        foto = self.desfazer_pilha.pop()
        self.palavras, self.ligacoes, self.edicao = foto["palavras"], foto["ligacoes"], foto["edicao"]
        self.censurar_lista.set(foto["censurar"])
        self.mudou = bool(self.desfazer_pilha)
        self.redesenhar()

    def voltar_ao_original(self):
        if not self.originais:
            return
        if not messagebox.askyesno(
            "Voltar ao original",
            "Descartar tudo o que foi editado neste Short e voltar à legenda original?",
            parent=self.jan,
        ):
            return
        revisao.apagar_editada(self.pasta, self.n)
        self.palavras = copy.deepcopy(self.originais)
        self.censurar_lista.set(False)
        self.desfazer_pilha, self.mudou = [], False
        self.marcar_na_lista()
        self.redesenhar()

    def salvar(self) -> bool:
        if self.n is None:
            return False
        if self.palavras:
            self.aplicar_linha()
            if self.palavras == self.originais and not self.censurar_lista.get():
                revisao.apagar_editada(self.pasta, self.n)  # igual ao original: nada para guardar
            else:
                revisao.salvar_editada(self.pasta, self.n, self.palavras, self.censurar_lista.get(), *self.trecho)
        pessoas.salvar_ligacoes(self.pasta, self.n, self.ligacoes, *self.trecho)
        if edicao_short.normalizar(self.edicao) == edicao_short.normalizar(self.sugestao_do_short()):
            edicao_short.restaurar_sugestao(self.pasta, self.n)  # igual a sugestao do Claude
        else:
            edicao_short.salvar_edicao(self.pasta, self.n, self.edicao)
        self.desfazer_pilha, self.mudou = [], False
        self.marcar_na_lista()
        self.oferecer_correcoes()
        self.redesenhar()
        return True

    def oferecer_correcoes(self):
        """Palavras trocadas a mao viram sugestao para o correcoes.txt (so grava se voce disser SIM)."""
        pares = [p for p in revisao.sugestoes_de_correcao(self.originais, self.palavras) if "*" not in p[1]]
        ja_perguntadas = getattr(self, "_perguntadas", set())
        pares = [p for p in pares if p not in ja_perguntadas]
        if not pares:
            return
        self._perguntadas = ja_perguntadas | set(pares)
        lista = "\n".join(f"   {errada}  →  {certa}" for errada, certa in pares[:12])
        if messagebox.askyesno(
            "Correções automáticas",
            "Você corrigiu estas palavras à mão:\n\n" + lista + "\n\n"
            "Quer gravar no correcoes.txt, para o erro não se repetir nos próximos vídeos?",
            parent=self.jan,
        ):
            n = revisao.gravar_correcoes(pares)
            messagebox.showinfo(
                "Correções automáticas", f"{n} correção(ões) gravada(s) no correcoes.txt.", parent=self.jan
            )

    def marcar_na_lista(self):
        sel = self.lista.curselection()
        if not sel:
            return
        s = self.shorts[sel[0]]
        self.lista.delete(sel[0])
        self.lista.insert(sel[0], self.rotulo_na_lista(s))
        self.lista.selection_set(sel[0])

    def foi_editado(self, n: int) -> bool:
        return bool(revisao.ler_editada(self.pasta, n) or edicao_short.arq_edicao(self.pasta, n).exists())

    def renderizar(self):
        if self.n is None:
            return
        if self.mudou:
            self.salvar()
        rodar_script("shorts.gerar_shorts", self.pasta, "--so", self.n)
        notificar(self.jan, "Renderizando este Short de novo (só ele) na janela preta que abriu.\n"
                  "Quando terminar, clique duas vezes no Short da lista para assistir.", "info", 7)  # fmt: skip

    # ---------------------------------------------------------- duplo clique: editar ali mesmo
    def duplo_clique(self, evento):
        linha, coluna = self.tree.identify_row(evento.y), self.tree.identify_column(evento.x)
        if not linha:
            return "break"
        self.tree.selection_set(linha)
        self.mostrar_linha()
        nome = {"#1": "ini", "#2": "fim", "#3": "quem"}.get(coluna, "texto")
        if nome == "quem":
            abrir_menu(evento, montar_menu(self.jan, self.itens_quem(int(linha))))
        else:
            self.editar_celula(nome)
        return "break"

    def editar_celula(self, coluna: str = "texto"):
        """Abre uma caixinha em cima da celula (texto, ini ou fim). Enter salva, Esc cancela."""
        k = self.linha_atual()
        if k is None:
            return None
        self.fechar_edicao(salvar=True)
        self.tree.see(str(k))
        self.tree.update_idletasks()
        caixa = self.tree.bbox(str(k), coluna)
        if not caixa:
            return None
        x, y, largura, altura = caixa
        ws = [self.palavras[p] for p in self.linhas[k]]
        valor = revisao.texto_da_linha(self.palavras, self.linhas[k]) if coluna == "texto" else self._tempo(
            ws[0]["i"] if coluna == "ini" else ws[-1]["f"])  # fmt: skip
        ent = tk.Entry(self.tree, font=tema.F_TEXTO, bg=tema.CAMPO, fg=tema.TEXTO, insertbackground=tema.TEXTO,
                       relief="flat", highlightthickness=1, highlightbackground=tema.DESTAQUE,
                       highlightcolor=tema.DESTAQUE)  # fmt: skip
        ent.insert(0, valor)
        ent.select_range(0, "end")
        ent.icursor("end")
        ent.place(x=x, y=y, width=max(largura, 110), height=altura)
        ent.focus_set()
        self.editando = (ent, k, coluna)
        for tecla in ("<Return>", "<KP_Enter>"):
            ent.bind(tecla, lambda e: (self.fechar_edicao(True), "break")[1])
        ent.bind("<Escape>", lambda e: (self.fechar_edicao(False), "break")[1])
        if coluna == "texto":  # digitando: a legenda do video muda na hora
            ent.bind("<KeyRelease>", lambda e: self.agendar_previa_ao_vivo(ent.get), add="+")
        ent.bind("<FocusOut>", lambda e: self.fechar_edicao(True))
        return ent

    def fechar_edicao(self, salvar: bool):
        if not self.editando:
            return
        ent, k, coluna = self.editando
        self.editando = None
        valor = ent.get().strip()
        ent.destroy()
        self._cancelar_previa()  # (a previa agendada leria a caixinha que acabou de sumir)
        nova = getattr(self, "_linha_nova", None)
        self._linha_nova = None
        if not salvar:
            if nova == k:  # cancelou a linha que acabou de inserir: ela some
                self.desfazer()
            elif coluna == "texto" and k < len(self.linhas):  # cancelou: a lista e o video voltam ao texto de antes
                self.tree.set(str(k), "texto", revisao.texto_da_linha(self.palavras, self.linhas[k]))
                self._legenda_na_previa()
            self.tree.focus_set()
            return
        if coluna == "texto":
            self.trocar_texto(k, valor)
        else:
            self.trocar_tempo(k, coluna, valor)
        if self.jan.winfo_exists():
            self.tree.focus_set()

    def trocar_texto(self, k: int, novo: str):
        novo = " ".join(novo.split())
        if not novo:
            self.excluir_linha(k)
            return
        if novo == revisao.texto_da_linha(self.palavras, self.linhas[k]):
            return
        self.guardar_para_desfazer()
        self.palavras = revisao.trocar_texto_da_linha(self.palavras, self.linhas[k], novo)
        self.mostrar(manter=k)

    def trocar_tempo(self, k: int, coluna: str, valor: str):
        ws = [self.palavras[p] for p in self.linhas[k]]
        ini, fim = ws[0]["i"], ws[-1]["f"]
        antes = ini if coluna == "ini" else fim
        try:
            t = ler_tempo(valor)
        except (TypeError, ValueError):
            messagebox.showinfo("Tempo", f'"{valor}" não é um tempo. Use minutos:segundos, ex.: 12:03.5',
                                parent=self.jan)  # fmt: skip
            return
        if ":" in valor and valor.count(":") == 1:  # a lista mostra MM:SS: a hora vem do tempo de antes
            t += int(antes // 3600) * 3600
        if abs(t - antes) < 0.01:
            return
        novo_ini, novo_fim = (t, fim) if coluna == "ini" else (ini, t)
        try:
            palavras = revisao.mudar_tempo_da_linha(self.palavras, self.linhas[k], novo_ini, novo_fim)
        except ValueError as e:
            messagebox.showinfo("Tempo", f"{e}\n\nO tempo não mudou.", parent=self.jan)
            return
        self.guardar_para_desfazer()
        self.palavras = palavras
        self.mostrar(manter=k)

    # ---------------------------------------------------------- inserir e excluir linha
    def inserir_linha(self):
        k = self.linha_atual()
        if k is None:
            return
        self.guardar_para_desfazer()
        self.palavras, pos = revisao.inserir_linha_depois(self.palavras, self.linhas[k])
        self.mostrar(manter=k)
        nova = next((i for i, linha in enumerate(self.linhas) if pos in linha), k + 1)
        self.tree.selection_set(str(nova))
        self.mostrar_linha()
        self.editar_celula("texto")
        self._linha_nova = nova

    def excluir_linha(self, k=None):
        k = self.linha_atual() if k is None else k
        if k is None:
            return
        try:
            palavras = revisao.excluir_linha(self.palavras, self.linhas[k])
        except ValueError as e:
            messagebox.showinfo("Excluir linha", str(e), parent=self.jan)
            return
        self.guardar_para_desfazer()
        self.palavras = palavras
        self.mostrar(manter=max(0, k - 1) if k >= len(self.linhas) - 1 else k)
        notificar(self.jan, "Linha excluída. Ctrl+Z desfaz.", "info", 3)

    # ---------------------------------------------------------- tocar (Espaco)
    def tocar_ou_pausar(self):
        """Espaco: toca o VIDEO a partir da fala selecionada (coluna da direita); se ja esta tocando, pausa.
        Sem o player de video: toca so o audio da linha, como antes."""
        from editor.player import PlayerMpv

        p = self.painel
        if p is not None and isinstance(p.player, PlayerMpv):
            if p.player.tocando():
                p.player.pausar()
            else:
                k = self.linha_atual()
                if k is not None:
                    self._video_na_linha(k)
                p.player.tocar()
            return
        if tocador.tocando():
            tocador.parar()
            return
        k = self.linha_atual()
        if k is None:
            return
        if not tocador.disponivel():  # fora do Windows: abre o trecho no player
            self.ouvir()
            return
        if not self.video.exists():
            messagebox.showinfo("Ouvir trecho", f"Não achei o vídeo original:\n{self.video}", parent=self.jan)
            return
        ws = [self.palavras[p] for p in self.linhas[k]]
        ini, fim = max(0.0, ws[0]["i"] - 0.3), ws[-1]["f"] + 0.3
        wav = DADOS_APP / "temp" / "ouvir_linha.wav"
        tocador.parar()
        if tocador.cortar_audio(achar_programa("ffmpeg"), self.video, ini, fim, wav):
            tocador.tocar(wav, fim - ini)

    # ---------------------------------------------------------- menus do botao direito
    def menu_da_linha(self, evento):
        linha = self.tree.identify_row(evento.y)
        if not linha:
            return None
        self.fechar_edicao(salvar=True)
        self.tree.selection_set(linha)
        self.tree.focus(linha)
        self.mostrar_linha()
        return montar_menu(self.jan, self.itens_da_linha(int(linha)))

    def itens_da_linha(self, k: int) -> list:
        return [
            (tema.com_icone("assistir", "Ouvir este trecho"), self.tocar_ou_pausar, "Espaço"),
            (tema.com_icone("assistir", "Assistir este trecho (vídeo)"), self.ouvir),
            None,
            (tema.com_icone("editar", "Editar texto"), lambda: self.editar_celula("texto"), "F2"),
            ("⏱  Editar tempo", [("Início", lambda: self.editar_celula("ini")),
                                 ("Fim", lambda: self.editar_celula("fim"))]),  # fmt: skip
            (tema.com_icone("falante", "Trocar quem fala"), self.itens_quem(k)),
            (tema.com_icone("censura", "Censurar palavra"), self.itens_censura(k)),
            (tema.com_icone("copiar", "Sempre censurar (pôr na lista)"), self.itens_lista(k)),
            None,
            (tema.com_icone("inserir", "Inserir linha abaixo"), self.inserir_linha),
            (tema.com_icone("excluir", "Excluir linha"), self.excluir_linha, "Delete"),
            None,
            ("↶  Desfazer", self.desfazer if self.desfazer_pilha else None, "Ctrl+Z"),
        ]

    def itens_quem(self, k: int) -> list:
        atual = self.quem_esta_na_linha(k)
        return [(nome, lambda n=nome: self.trocar_quem_da_linha(n), None, nome == atual) if nome != NOVA
                else (nome, lambda: self.trocar_quem_da_linha(NOVA)) for nome in self.opcoes_de_quem(k)]  # fmt: skip

    def itens_censura(self, k: int) -> list:
        ws = [self.palavras[p] for p in self.linhas[k]]
        return [(w["p"], lambda j=j, w=w: self.censurar_palavra(not w.get("cx"), j), None, bool(w.get("cx")))
                for j, w in enumerate(ws)]  # fmt: skip

    def itens_lista(self, k: int) -> list:
        ws = [self.palavras[p] for p in self.linhas[k]]
        return [(w["p"], lambda j=j: self.adicionar_sempre(j)) for j, w in enumerate(ws)]

    def menu_da_caixa(self, evento):
        """Botao direito na caixa da linha: censurar a palavra clicada."""
        if self.linha_atual() is None:
            return None
        self.caixa.mark_set("insert", f"@{evento.x},{evento.y}")
        return montar_menu(self.jan, [
            (tema.com_icone("censura", "Censurar esta palavra"), lambda: self.censurar_palavra(True)),
            ("Tirar a censura desta palavra", lambda: self.censurar_palavra(False)),
            (tema.com_icone("copiar", "Sempre censurar (pôr na lista)"), self.adicionar_sempre),
        ])  # fmt: skip

    def menu_do_short(self, evento):
        """Botao direito num Short da lista."""
        if not self.shorts:
            return None
        k = self.lista.nearest(evento.y)
        if self.atual() is not self.shorts[k]:
            self.lista.selection_clear(0, "end")
            self.lista.selection_set(k)
            self.abrir_short()
        return montar_menu(self.jan, self.itens_do_short())

    def itens_do_short(self) -> list:
        return [
            (tema.com_icone("assistir", "Abrir (assistir)"), self.assistir),
            ("⟳  Renderizar de novo", self.renderizar),
            (tema.com_icone("agendar", "Publicar"), self.publicar),
            (tema.com_icone("pasta", "Abrir pasta"), self.abrir_pasta_do_short),
            None,
            (tema.com_icone("voltar", "Voltar ao original (legenda)"), self.voltar_ao_original),
            None,
            (tema.com_icone("excluir", "Excluir este Short"), self.excluir_short),
        ]

    def abrir_pasta_do_short(self):
        s = self.atual()
        arq = self.pasta / "prontos" / s["arquivo"] if s else None
        if arq and arq.exists():
            mostrar_na_pasta(arq)
        else:
            abrir(self.pasta / "prontos")

    # ---------------------------------------------------------- publicar e excluir
    def publicar(self):
        s = self.atual()
        if not s:
            return
        if self.mudou:
            if not messagebox.askyesno("Publicar", "Você mudou este Short e não salvou.\n\nSalvar e renderizar de "
                                       "novo antes de publicar?", parent=self.jan):  # fmt: skip
                return
            self.renderizar()
            return
        self.studio.publicar_shorts(self.info, [s["n"]], parent=self.jan)

    def excluir_short(self):
        s = self.atual()
        if not s:
            return
        from nucleo.limpeza import excluir_short

        aviso = self.studio.aviso_da_fila([self.pasta / "prontos" / s["arquivo"]])
        if not messagebox.askyesno(
            "Excluir Short",
            f"Excluir o Short \"{s['arquivo']}\"?\n\n" + (aviso + "\n\n" if aviso else "")
            + "O vídeo vai para a Lixeira (dá para restaurar) e esse corte não é gerado de novo.\n"
            "A transcrição e os outros Shorts continuam.",
            icon="warning", parent=self.jan,
        ):  # fmt: skip
            return
        try:
            excluir_short(self.pasta, s["n"], s["arquivo"])
        except OSError as e:
            messagebox.showerror("Excluir Short", str(e), parent=self.jan)
            return
        k = self.shorts.index(s)
        self.shorts.pop(k)
        self.lista.delete(k)
        self.n, self.mudou, self.desfazer_pilha = None, False, []
        if self.shorts:
            self.lista.selection_set(min(k, len(self.shorts) - 1))
            self.abrir_short()
        self.studio.atualizar()
        notificar(self.jan, f"{s['arquivo']} foi para a Lixeira.", "ok")

    def _fechou(self, evento):
        """A janela foi fechada: tira da lista de editores abertos (o proximo clique abre um novo)."""
        if evento.widget is self.jan and EditorLegendas.abertos.get(str(self.pasta)) is self:
            EditorLegendas.abertos.pop(str(self.pasta), None)

    def fechar(self):
        tocador.parar()
        if self.mudou and not messagebox.askyesno(
            "Revisar legendas", "Você mudou este Short e não salvou.\nFechar e perder as mudanças?", parent=self.jan
        ):
            return
        if self.painel is not None:
            self.painel.fechar()  # salva os cortes do video e fecha o player antes da janela
            self.painel = None
        self.jan.destroy()
