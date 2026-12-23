# Janela principal do FamosoZora Studio: a barra lateral (Inicio, Shorts, Videos longos, Publicacao,
# Configuracoes) e a tela escolhida ao lado. Abre sempre maximizada no monitor onde estava; F11 = tela cheia.
#   Inicio         -> interface/pagina_inicio.py
#   Shorts         -> interface/aba_shorts.py
#   Videos longos  -> interface/aba_videos_longos.py
#   Publicacao     -> interface/pagina_publicacao.py
#   Reels e TikTok -> interface/pagina_redes_sociais.py  (redes sociais 1.12.0; some com "redes_sociais_ativo": false)
#   Configuracoes  -> interface/pagina_configuracoes.py
# Da para arrastar videos para a janela: cada um vira um projeto (o Studio comeca a transcrever).
import gc
import subprocess
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

from interface import animacao, notificacao, reportar_bug, telas, tema
from interface.aba_shorts import AbaShorts
from interface.aba_videos_longos import AbaVideosLongos
from interface.aviso_atualizacao import AvisoAtualizacao, avisar_codigo_novo
from interface.dica import dica
from interface.janela_texto import JanelaTexto
from interface.notificacao import notificar
from interface.pagina_configuracoes import PaginaConfiguracoes
from interface.pagina_inicio import PaginaInicio
from interface.pagina_publicacao import PaginaPublicacao
from interface.utilidades import (
    ARQ_DIRETRIZES,
    ARQ_NOVIDADES,
    BAT_DEV,
    PY_JANELA,
    abrir,
    achar_git,
    em_segundo_plano,
    gpu_baixada,
    janela_ja_aberta,
    lembrar_janela,
    rodar_script,
    tem_nvidia,
)
from nucleo import relato_bug
from nucleo.atualizacao import buscar_release, eh_mais_nova, situacao_git
from nucleo.comum import (
    APP_INSTALADO,
    EXTENSOES_VIDEO,
    FERRAMENTAS,
    PASTA_APP,
    PASTA_CANAL,
    PASTA_VIDEOS,
    REPO_URL,
    carregar_config,
    ler_ajustes,
    ler_json,
    preparar_pasta_trabalho,
    salvar_ajustes,
    salvar_config,
)
from nucleo.projetos import listar_projetos
from nucleo.registro import registrar
from versao import VERSAO

# redes sociais (1.12.0): a aba "Reels e TikTok" e importada protegida: se der erro ao carregar, o Studio abre sem ela
try:
    from interface.pagina_redes_sociais import PaginaRedesSociais
except Exception as _erro:  # noqa: BLE001
    PaginaRedesSociais = None
    registrar("redes sociais: a aba Reels e TikTok nao carregou (o Studio abre sem ela)", _erro)

# com o Studio aberto o dia todo, procura versao nova de hora em hora (antes da 1.11.5 era so ao abrir)
PROCURAR_ATUALIZACAO_A_CADA_MS = 60 * 60 * 1000

# barra lateral (1.16.0): aberta / fechada (so os simbolos); a animacao fica em interface/animacao.py
LARGURA_LATERAL = 220
LARGURA_LATERAL_FECHADA = 70  # cabe o botao ☰ inteiro

# (codigo, texto, simbolo) dos itens da barra lateral
TELAS = [("inicio", "Início", "⌂"), ("longos", "Vídeos longos", "▤"), ("shorts", "Shorts", "▶"),
         ("publicacao", "Publicação", "◷"), ("configuracoes", "Configurações", "⚙")]  # fmt: skip
TELA_REDES = ("redes", "Reels e TikTok", "♪")  # redes sociais (1.12.0)


def telas_da_barra() -> list:
    """Os itens da barra lateral. redes sociais (1.12.0): "Reels e TikTok" entre Publicacao e Configuracoes, so com
    "redes_sociais_ativo" ligado e a pagina carregada (Ctrl+5 = Reels e TikTok, Ctrl+6 = Configuracoes)."""
    try:
        ativo = PaginaRedesSociais is not None and carregar_config().get("redes_sociais_ativo", True) is not False
    except Exception:
        ativo = False
    return TELAS[:4] + [TELA_REDES] + TELAS[4:] if ativo else list(TELAS)


def criar_janela_raiz():
    """A janela principal. Com a biblioteca tkinterdnd2 ela aceita arrastar e soltar arquivos;
    sem ela (ou se der erro), abre normal, so sem o arrastar."""
    try:
        from tkinterdnd2 import TkinterDnD

        return TkinterDnD.Tk(), True
    except Exception:
        return tk.Tk(), False


def area_das_telas():
    """(x, y, largura, altura) de todos os monitores juntos (Windows). None se nao der para saber."""
    try:
        import ctypes

        m = ctypes.windll.user32.GetSystemMetrics
        return m(76), m(77), m(78), m(79)
    except Exception:
        return None


class Studio:
    def __init__(self):
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self.raiz, self.arrastar = criar_janela_raiz()
        self.raiz.title(f"FamosoZora Studio {VERSAO}")
        self.raiz.minsize(1000, 600)
        self.raiz.configure(bg=tema.FUNDO)
        tema.aplicar(self.raiz)
        tema.barra_de_titulo_escura(self.raiz)  # a faixa de cima do Windows fica escura (nao branca)
        self.tela_atual = None
        self._precisa_atualizar = False
        self.projetos = {}
        self.telas_barra = telas_da_barra()  # redes sociais (1.12.0): a lista pode ter a aba nova
        self._montar_lateral()
        self._montar_telas()
        self._abrir_maximizada()
        self._ligar_atalhos()
        reportar_bug.iniciar(self)  # botao direito > "Reportar bug" em qualquer tela
        if self.arrastar:
            self._aceitar_arquivos(self.raiz)

        self._assinatura = None
        self.lote_atual = None  # o lote de Shorts rodando agora (shorts/lote.py), se tiver
        self.janela_lote = None
        self.lote_avisado = False
        self.item_atualizacao = None  # 1.13.0: versao nova vira um item do "Continuar" do Inicio (texto, comando)
        self.atualizacao_dispensada = None
        # espaco em disco (nucleo/espaco.py): passou do limite ou pouco espaco livre = item no "Continuar"
        self.espaco = None  # o ultimo retrato do espaco (conferir_espaco)
        self.espaco_avisado = False  # o aviso no sino sai uma vez por abertura
        self._conferindo_espaco = False
        self._depois_espaco = []
        self.atualizar()
        self.mostrar(ler_ajustes().get("ultima_tela") or "inicio")
        self.raiz.protocol("WM_DELETE_WINDOW", self.fechar)
        self.raiz.after(4000, self.auto_atualizar)
        self.raiz.after(600, self.boas_vindas)
        # 1.13.0: lote parado e episodio pela metade NAO perguntam mais sozinhos ao abrir: viram itens do
        # "Continuar" no topo do Inicio (itens_para_continuar)
        self.raiz.after(8000, self.limpar_pacotes_antigos)
        self.raiz.after(9000, self.conferir_espaco)
        # o modo desenvolvedor confere o GitHub antes de abrir (sincronizar_antes_de_abrir)
        if APP_INSTALADO and ler_ajustes().get("verificar_atualizacoes", True):
            self.raiz.after(2500, self.verificar_atualizacao)
        self.atualizacao_avisada = None  # o que ja foi avisado no canto (nao repete o aviso a cada hora)
        self.raiz.after(PROCURAR_ATUALIZACAO_A_CADA_MS, self.procurar_atualizacao_de_hora_em_hora)

    # ---------------------------------------------------------- janela: tela cheia e monitor
    def _abrir_maximizada(self):
        """Abre maximizada no monitor onde estava da ultima vez."""
        ajustes = ler_ajustes()
        x, y = ajustes.get("janela_x"), ajustes.get("janela_y")
        area = area_das_telas()
        if isinstance(x, int) and isinstance(y, int):
            dentro = area is None or (area[0] <= x < area[0] + area[2] and area[1] <= y < area[1] + area[3])
            if dentro:
                self.raiz.geometry(f"1200x760+{x}+{y}")
        else:
            self.raiz.geometry("1200x760")
        self.maximizar()

    def maximizar(self):
        try:
            self.raiz.state("zoomed")  # Windows
        except tk.TclError:
            try:
                self.raiz.attributes("-zoomed", True)  # Linux
            except tk.TclError:
                pass

    def tela_cheia(self, _evento=None):
        """F11: tela cheia sem bordas (e volta)."""
        cheia = not bool(self.raiz.attributes("-fullscreen"))
        self.raiz.attributes("-fullscreen", cheia)
        if cheia:
            self.notificar("Tela cheia. Aperte F11 ou Esc para sair.", "info", 3)
        return "break"

    def sair_tela_cheia(self, _evento=None):
        if self.raiz.attributes("-fullscreen"):
            self.raiz.attributes("-fullscreen", False)
            return "break"
        return None

    def _ligar_atalhos(self):
        self.raiz.bind("<F11>", self.tela_cheia)
        self.raiz.bind("<Control-b>", lambda e: self.alternar_lateral())  # abre / fecha o menu da esquerda
        self.raiz.bind("<Control-B>", lambda e: self.alternar_lateral())
        self.raiz.bind("<Escape>", self.sair_tela_cheia)
        self.raiz.bind("<Delete>", self.tecla_delete)  # excluir o projeto selecionado, onde estiver o foco
        for k, (codigo, _, _) in enumerate(self.telas_barra, 1):  # Ctrl+1 ... Ctrl+N trocam de tela (redes sociais 1.12.0: N = tamanho real)
            self.raiz.bind(f"<Control-Key-{k}>", lambda e, c=codigo: self.mostrar(c))

    def fechar(self, perguntar=True):
        """Ao fechar: lembra o monitor (a posicao) e a ultima tela aberta. Com um lote rodando, pergunta antes
        e para a etapa atual sem deixar arquivo quebrado (da para continuar quando abrir de novo).
        perguntar=False: ja perguntou antes (ex.: na hora de atualizar), so para as tarefas e fecha."""
        if self.lote_rodando():
            if perguntar and not messagebox.askyesno("Fechar o Studio", "Tem um lote de Shorts rodando.\n\nFechar mesmo assim? "
                                       "Quando abrir o Studio de novo, ele pergunta se quer continuar de onde parou.",
                                       parent=self.raiz):  # fmt: skip
                return
            self.lote_atual.parar_para_fechar()
            gc.enable()
        from interface import tela_tarefa

        tarefas = tela_tarefa.rodando()
        if tarefas:
            nomes = "\n".join(f"- {t.nome}" for t in tarefas)
            if perguntar and not messagebox.askyesno("Fechar o Studio", f"Ainda tem tarefa rodando:\n{nomes}\n\nFechar mesmo assim? "
                                       "O episódio continua de onde parou: quando abrir o Studio de novo, ele pergunta "
                                       "se quer continuar.", parent=self.raiz):  # fmt: skip
                return
            for t in tarefas:  # para direito (com o ffmpeg junto), para nao ficar nada rodando escondido
                t.parar()
        try:
            salvar_ajustes({"janela_x": self.raiz.winfo_x() + 40, "janela_y": self.raiz.winfo_y() + 40,
                            "ultima_tela": self.tela_atual})  # fmt: skip
        except Exception:
            pass
        self.raiz.destroy()

    # ---------------------------------------------------------- barra lateral e telas
    def _montar_lateral(self):
        self.lateral = lateral = tk.Frame(self.raiz, bg=tema.PAINEL, width=LARGURA_LATERAL)
        lateral.pack(side="left", fill="y")
        lateral.pack_propagate(False)
        # 1.16.0: o botao ☰ abre e fecha a barra (Ctrl+B). Fechada, fica so a coluna dos simbolos e a tela ao lado
        # cresce para a esquerda, deslizando.
        topo = tk.Frame(lateral, bg=tema.PAINEL)
        topo.pack(fill="x", pady=(14, 18))
        # um quadradinho com fundo e borda (destacado do resto da barra); fica mais claro com o mouse em cima
        self.btn_menu = tk.Button(topo, text="☰", relief="flat", bd=0, cursor="hand2", bg=tema.BOTAO,
                                  fg=tema.DESTAQUE_TEXTO, activebackground=tema.BOTAO_HOVER,
                                  activeforeground=tema.DESTAQUE_TEXTO, font=tema.F_TITULO_2, width=2, pady=2,
                                  highlightthickness=1, highlightbackground=tema.BALAO_BORDA,
                                  highlightcolor=tema.BALAO_BORDA, command=self.alternar_lateral)  # fmt: skip
        self.btn_menu.pack(side="left", anchor="n", padx=(10, 0))
        self.btn_menu.bind("<Enter>", lambda e: self.btn_menu.configure(bg=tema.BOTAO_HOVER), add="+")
        self.btn_menu.bind("<Leave>", lambda e: self.btn_menu.configure(bg=tema.BOTAO), add="+")
        dica(self.btn_menu, "Abrir / fechar o menu (Ctrl+B)")
        # 1.18.1 (desenho "Grafite + Foco"): quadradinho laranja "FZ" + o nome, e embaixo "Studio <versao>" em cinza
        self.logo = tk.Frame(topo, bg=tema.PAINEL)
        self.logo.pack(side="left", fill="x", padx=(10, 0))
        tk.Label(self.logo, text="FZ", bg=tema.DESTAQUE, fg=tema.TEXTO_ESCURO, font=tema.F_TEXTO_NEGRITO, width=3,
                 pady=6).pack(side="left")  # fmt: skip
        nome = tk.Frame(self.logo, bg=tema.PAINEL)
        nome.pack(side="left", fill="x", padx=(10, 0))
        tk.Label(nome, text="FamosoZora", bg=tema.PAINEL, fg=tema.TEXTO, font=tema.F_TEXTO_NEGRITO, anchor="w").pack(
            fill="x"
        )
        tk.Label(nome, text=f"Studio {VERSAO}", bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_PEQUENA, anchor="w").pack(
            fill="x"
        )
        self.lateral_aberta = True
        self.itens_lateral = {}
        for codigo, texto, simbolo in self.telas_barra:  # redes sociais (1.12.0): a lista calculada
            linha = tk.Frame(lateral, bg=tema.PAINEL)
            linha.pack(fill="x", pady=1)
            faixa = tk.Frame(linha, bg=tema.PAINEL, width=4)
            faixa.pack(side="left", fill="y")
            b = tk.Button(linha, text=f"  {simbolo}   {texto}", anchor="w", relief="flat", bd=0, cursor="hand2",
                          bg=tema.PAINEL, fg=tema.TEXTO_2, activebackground=tema.BORDA, activeforeground=tema.TEXTO,
                          font=tema.F_MAIOR, padx=12, pady=9, highlightthickness=0, command=lambda c=codigo: self.mostrar(c))  # fmt: skip
            b.pack(side="left", fill="x", expand=True)
            dica(b, f"{texto} (Ctrl+{len(self.itens_lateral) + 1})")  # com o menu fechado, so o simbolo aparece
            b.textos = (f"  {simbolo}   {texto}", f"  {simbolo}")  # (aberto, fechado)
            self.itens_lateral[codigo] = (b, faixa)
            self.linhas_lateral = getattr(self, "linhas_lateral", {})  # redes sociais (1.12.0): para tirar a aba
            self.linhas_lateral[codigo] = linha
        # "Abertas agora" (interface/telas.py) e, embaixo dela, o sino dos avisos (1.13.0). O sino fica no fundo do
        # bloco: a lista some e volta (pack) e ele continua sempre embaixo dela.
        self.bloco_lateral = bloco = tk.Frame(lateral, bg=tema.PAINEL)
        bloco.pack(fill="x")
        self.lista_abertas = tk.Frame(bloco, bg=tema.PAINEL)
        self._montar_sino(bloco)
        self.rodape_lateral = rodape = tk.Frame(lateral, bg=tema.PAINEL)
        rodape.pack(side="bottom", fill="x", padx=20, pady=16)
        # botao que so aparece quando tem versao nova (ou codigo novo no GitHub, no modo desenvolvedor)
        self.btn_atualizacao = tk.Button(rodape, text="", anchor="w", relief="flat", bd=0, cursor="hand2",
                                         bg=tema.DESTAQUE, fg=tema.TEXTO_ESCURO, activebackground=tema.DESTAQUE_HOVER,
                                         activeforeground=tema.TEXTO_ESCURO, font=tema.F_TEXTO_NEGRITO, padx=10, pady=7,
                                         highlightthickness=0)  # fmt: skip
        # 1.18.1: cartao "Espaco em disco" (como no desenho), atualizado junto com o resto a cada 4 s
        disco = tk.Frame(rodape, bg=tema.CAMPO, padx=12, pady=10)
        disco.pack(fill="x", pady=(0, 12))
        tk.Label(disco, text="ESPAÇO EM DISCO", bg=tema.CAMPO, fg=tema.TEXTO_2, font=tema.F_PEQUENA, anchor="w").pack(
            fill="x"
        )
        self.lbl_disco = tk.Label(disco, text="", bg=tema.CAMPO, fg=tema.TEXTO, font=tema.F_TEXTO_NEGRITO, anchor="w")
        self.lbl_disco.pack(fill="x", pady=(2, 6))
        self.barra_disco = ttk.Progressbar(disco, mode="determinate", maximum=100, value=0)
        self.barra_disco.pack(fill="x")
        self.atualizar_disco()
        self.lbl_versao = tk.Label(rodape, text=f"versão {VERSAO}", bg=tema.PAINEL, fg=tema.TEXTO_2,
                                   font=tema.F_PEQUENA, anchor="w")  # fmt: skip
        self.lbl_versao.pack(fill="x")
        # redes sociais (1.12.0): "Ctrl+1..N" com o tamanho real da lista
        self.lbl_atalhos = tk.Label(rodape, text=f"F11 tela cheia  ·  Ctrl+1..{len(self.telas_barra)} telas",
                                    bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_PEQUENA, anchor="w")  # fmt: skip
        self.lbl_atalhos.pack(fill="x")
        bug = tk.Label(rodape, text="Reportar bug", bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_PEQUENA,
                       anchor="w", cursor="hand2")  # fmt: skip
        bug.pack(fill="x", pady=(6, 0))
        bug.bind("<Button-1>", lambda e: reportar_bug.abrir(bug))
        if ler_ajustes().get("menu_lateral_fechado"):  # abre do jeito que ficou da ultima vez
            self.alternar_lateral(animar=False, lembrar=False)

    def alternar_lateral(self, animar: bool = True, lembrar: bool = True):
        """Abre ou fecha a barra lateral. Fechada: so os simbolos (o balao diz o nome) e o resto da tela ganha o
        espaco, deslizando para a esquerda."""
        self.lateral_aberta = not self.lateral_aberta
        if lembrar:
            salvar_ajustes({"menu_lateral_fechado": not self.lateral_aberta})
        if not self.lateral_aberta:  # fechando: o que nao cabe na coluna estreita sai antes de encolher
            for w in (self.logo, self.bloco_lateral, self.rodape_lateral):
                w.pack_forget()
            for b, _ in self.itens_lateral.values():
                b.configure(text=b.textos[1])
        alvo = LARGURA_LATERAL if self.lateral_aberta else LARGURA_LATERAL_FECHADA
        animacao.parar(self.lateral)  # clicou de novo no meio da animacao: a anterior acaba na hora
        inicio = int(self.lateral.cget("width"))

        def abriu():
            if self.lateral_aberta:  # abriu: o resto volta quando ja tem espaco
                self.logo.pack(side="left", fill="x", padx=(6, 0))
                self.bloco_lateral.pack(fill="x", after=list(self.linhas_lateral.values())[-1])
                self.rodape_lateral.pack(side="bottom", fill="x", padx=20, pady=16)
                for b, _ in self.itens_lateral.values():
                    b.configure(text=b.textos[0])

        # a tela ao lado (self.conteudo) desliza junto, sem ser redesenhada a cada passo (interface/animacao.py).
        # Ao abrir o Studio com o menu fechado, isto roda antes de a tela ao lado existir: ai vai sem vizinho.
        vizinho = getattr(self, "conteudo", None)
        animacao.deslizar(self.lateral, inicio, alvo, vizinho=vizinho, ao_terminar=abriu,
                          duracao_ms=None if animar else 0)  # fmt: skip
        return "break"

    def _montar_sino(self, pai):
        """O sino: quantos avisos nao foram lidos (vermelho se tem erro). Clicar abre a lista."""
        self.sino = tk.Label(pai, text="", bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_TEXTO, anchor="w",
                             cursor="hand2", padx=20, pady=6)  # fmt: skip
        self.sino.pack(side="bottom", fill="x", pady=(14, 0))
        self.sino.bind("<Button-1>", lambda e: self.abrir_avisos())
        dica(self.sino, "Os últimos avisos (o que apareceu no canto da tela)")
        notificacao.ao_mudar(lambda: self.raiz.after_idle(self.atualizar_sino))
        self.atualizar_sino()

    def atualizar_sino(self):
        n = notificacao.nao_lidos()
        erro = notificacao.tem_erro_nao_lido()
        self.sino.configure(text=f"{tema.SINO}  Avisos" + (f"  ({n} novo{'s' if n > 1 else ''})" if n else ""),
                            fg=tema.VERMELHO if erro else tema.DESTAQUE_TEXTO if n else tema.TEXTO_2,
                            font=tema.F_TEXTO_NEGRITO if n else tema.F_TEXTO)  # fmt: skip

    def abrir_avisos(self):
        from interface.janela_avisos import JanelaAvisos

        return JanelaAvisos.abrir(self)

    def _montar_telas(self):
        self.conteudo = tk.Frame(self.raiz, bg=tema.FUNDO)
        self.conteudo.pack(side="left", fill="both", expand=True)
        self.pagina_inicio = PaginaInicio(self, self.conteudo)
        self.aba_shorts = AbaShorts(self, self.conteudo)
        self.aba_longos = AbaVideosLongos(self, self.conteudo)
        self.pagina_publicacao = PaginaPublicacao(self, self.conteudo)
        self.pagina_configuracoes = PaginaConfiguracoes(self, self.conteudo)
        self.telas = {"inicio": self.pagina_inicio, "shorts": self.aba_shorts, "longos": self.aba_longos,
                      "publicacao": self.pagina_publicacao, "configuracoes": self.pagina_configuracoes}  # fmt: skip
        self._montar_aba_redes()  # redes sociais (1.12.0)
        # 1.9.2: as outras "janelas" (Revisar legendas, editor, Publicar, Excluir...) abrem aqui dentro
        self.navegacao = telas.Navegacao(self, self.conteudo, self.lista_abertas)
        telas.registrar_studio(self)

    def _montar_aba_redes(self):
        """redes sociais (1.12.0): cria a aba "Reels e TikTok". Se der erro, o Studio segue sem ela (e grava no log)."""
        self.pagina_redes = None
        if TELA_REDES[0] not in self.itens_lateral:
            return
        try:
            self.pagina_redes = PaginaRedesSociais(self, self.conteudo)
            self.telas[TELA_REDES[0]] = self.pagina_redes
        except Exception as e:
            registrar("redes sociais: a aba Reels e TikTok deu erro ao abrir (o Studio segue sem ela)", e)
            self.itens_lateral.pop(TELA_REDES[0], None)
            linha = getattr(self, "linhas_lateral", {}).pop(TELA_REDES[0], None)
            if linha is not None:
                linha.destroy()
            self.telas_barra = [t for t in self.telas_barra if t[0] != TELA_REDES[0]]
            self.lbl_atalhos.configure(text=f"F11 tela cheia  ·  Ctrl+1..{len(self.telas_barra)} telas")

    def esconder_paginas(self):
        for tela in self.telas.values():
            tela.pack_forget()

    def mostrar(self, codigo: str, projeto: str | None = None):
        """Mostra uma tela (e, se der, ja seleciona um projeto nela)."""
        if codigo not in self.telas:
            codigo = "inicio"
        self.navegacao.esconder()  # uma tela interna na frente continua aberta em "Abertas agora"
        for c, tela in self.telas.items():
            if c != codigo:
                tela.pack_forget()
        self.telas[codigo].pack(fill="both", expand=True)
        for c, (b, faixa) in self.itens_lateral.items():
            ativo = c == codigo
            b.config(fg=tema.DESTAQUE_TEXTO if ativo else tema.TEXTO_2, bg=tema.SELECAO if ativo else tema.PAINEL,
                     font=tema.F_MAIOR_NEGRITO if ativo else tema.F_MAIOR)  # fmt: skip
            faixa.config(bg=tema.DESTAQUE if ativo else tema.PAINEL)
        self.tela_atual = codigo
        relato_bug.anotar(f"abriu a tela {codigo}")
        tela = self.telas[codigo]
        if projeto and hasattr(tela, "tree") and tela.tree.exists(projeto):
            tela.tree.selection_set(projeto)
            tela.tree.see(projeto)
        if hasattr(tela, "ao_mostrar"):
            tela.ao_mostrar()

    def tecla_delete(self, evento):
        """Tecla Delete na janela principal: exclui o(s) projeto(s) selecionado(s) da tela Shorts ou Videos
        longos, mesmo que o foco do teclado nao esteja na lista (ex.: depois de clicar num botao).
        Se voce esta digitando numa caixa de texto, o Delete so apaga a letra, como sempre."""
        if isinstance(evento.widget, (tk.Entry, ttk.Entry, tk.Text, tk.Spinbox, ttk.Spinbox, ttk.Combobox)):
            return None
        if self.navegacao.visivel is not None:  # dentro de uma tela interna (editor...) o Delete e dela
            return None
        tela = self.telas.get(getattr(self, "tela_atual", ""))
        if tela is None or not hasattr(tela, "excluir") or not hasattr(tela, "selecionados"):
            return None
        if tela.selecionados():
            tela.excluir()
        return "break"

    # ---------------------------------------------------------- arrastar e soltar videos
    def _aceitar_arquivos(self, widget):
        """Deixa soltar arquivos em qualquer parte da janela."""
        try:
            from tkinterdnd2 import DND_FILES

            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<Drop>>", self.soltou_arquivos)
        except Exception:
            return
        for filho in widget.winfo_children():
            self._aceitar_arquivos(filho)

    def soltou_arquivos(self, evento):
        self.criar_projetos([Path(p) for p in self.raiz.tk.splitlist(evento.data)])
        return getattr(evento, "action", None)

    def criar_projetos(self, arquivos: list):
        """Cada video vira um projeto: o Studio abre a transcricao (que cria a pasta do projeto)."""
        videos = [a for a in arquivos if a.suffix.lower() in EXTENSOES_VIDEO and a.exists()]
        if not videos:
            if arquivos:
                self.notificar("Só dá para soltar vídeos (mp4, mkv, mov...).", "aviso")
            return
        longo = self.tela_atual == "longos"  # soltou na aba Videos longos: ja analisa a live depois de transcrever
        if longo and len(videos) >= 2:  # 1.13.0: podem ser partes da mesma live
            from interface.janela_juntar import perguntar_partes

            return perguntar_partes(self, videos)
        rodar_script("nucleo.transcrever", *(["--analisar"] if longo else []), *videos)
        nomes = videos[0].name if len(videos) == 1 else f"{len(videos)} vídeos"
        self.notificar(f"Transcrevendo {nomes}" + (" e depois analisando para sugerir os cortes" if longo else "")
                       + '. Acompanhe em "Abertas agora".', "info", 6)  # fmt: skip

    def adicionar_video(self):
        """Botao Adicionar video: escolhe um ou mais videos e comeca a transcrever."""
        from tkinter import filedialog

        tipos = [("Vídeos", " ".join(f"*{e}" for e in sorted(EXTENSOES_VIDEO))), ("Todos os arquivos", "*.*")]
        inicio = PASTA_VIDEOS if PASTA_VIDEOS.exists() else PASTA_CANAL
        escolhidos = filedialog.askopenfilenames(title="Escolha o vídeo (ou vários)", initialdir=str(inicio),
                                                 filetypes=tipos, parent=self.raiz)  # fmt: skip
        if escolhidos:
            self.criar_projetos([Path(a) for a in escolhidos])

    # ---------------------------------------------------------- publicar (Shorts e video longo)
    def janela_publicar(self, itens: list, parent=None):
        """Abre a revisao antes de publicar. So UMA de cada vez: com duas abertas, confirmar nas duas agendava o
        mesmo video duas vezes no YouTube. Se ja tem uma aberta, ela vem para a frente."""
        from interface.janela_publicar import JanelaPublicar

        aberta = janela_ja_aberta("publicar")
        if aberta is not None:
            self.notificar("Já tem uma revisão de publicação aberta. Confirme ou feche ela antes de abrir outra.",
                           "aviso", 6)  # fmt: skip
            return aberta
        return lembrar_janela("publicar", JanelaPublicar(self, itens, parent))

    def publicar_shorts(self, info: dict, numeros=None, parent=None):
        """Abre a revisao para publicar os Shorts 'numeros' do projeto (None = todos os prontos)."""
        from publicacao.rascunhos import rascunhos_de_shorts, shorts_prontos

        prontos = shorts_prontos(info)
        if numeros is None:
            numeros = prontos
        ja = [n for n in numeros if n not in prontos]
        numeros = [n for n in numeros if n in prontos]
        if not numeros:
            if ja:
                self.mostrar("publicacao")
            self.notificar("Nenhum Short para publicar: os prontos já foram publicados ou estão na fila "
                           "(veja na tela Publicação).", "aviso", 6)  # fmt: skip
            return None
        return self.janela_publicar(rascunhos_de_shorts(info, numeros), parent)

    def publicar_todos_os_shorts(self):
        """Todos os Shorts prontos de todos os projetos, um por dia, a partir do proximo dia livre."""
        return self.publicar_shorts_de_varios(list(self.projetos.values()))

    def publicar_shorts_de_varios(self, projetos: list, parent=None):
        """Os Shorts prontos de varios projetos numa revisao so, um por dia: primeiro os dias que ficaram sem Short.
        Os projetos mais antigos primeiro (a lista de projetos vem do mais novo para o mais antigo), intercalando os
        jogos (publicacao/ordem_shorts.py)."""
        from publicacao import fila, ordem_shorts
        from publicacao.horario import dias_para_o_estoque
        from publicacao.rascunhos import rascunhos_de_shorts, shorts_prontos

        ordem = {nome: k for k, nome in enumerate(self.projetos)}
        projetos = sorted(projetos, key=lambda i: ordem.get(i["nome"], -1), reverse=True)
        ocupados = fila.horarios_de_shorts()
        itens = []
        for info in projetos:
            numeros = shorts_prontos(info)
            if numeros:
                itens += rascunhos_de_shorts(info, numeros, ocupados + [i["horario"] for i in itens])
        if not itens:
            self.notificar("Nenhum Short pronto para publicar: todos já foram publicados ou estão na fila "
                           "(veja na tela Publicação).", "aviso", 6)  # fmt: skip
            return None
        datas = dias_para_o_estoque(ocupados, len(itens), ordem_shorts.hora_dos_shorts())
        return self.janela_publicar(ordem_shorts.organizar(itens, datas=datas), parent)

    def publicar_longo(self, info: dict, parent=None, pedir_textos=True):
        """Abre a revisao para publicar o episodio (video longo) do projeto. Sem titulo no edicao.json (episodio
        feito so no editor, sem a "Edicao do Claude"), pede antes ao Claude do PC o titulo, a descricao e as tags."""
        from publicacao import fila
        from publicacao.horario import texto_horario
        from publicacao.rascunhos import episodios_da_live, rascunho_longo, rascunhos_de_shorts, shorts_prontos

        if len(episodios_da_live(info["pasta"])) > 1:  # live separada em episodios: um rascunho por episodio
            return self._publicar_episodios(info, parent)
        retrospectiva = info.get("tipo") == "compilacao"  # os textos vem do compilacao.json (o Claude ja escreveu)
        if pedir_textos and not retrospectiva and self._pedir_textos_do_episodio(info, parent):
            return None
        item = rascunho_longo(info)
        if not item:
            self.notificar("Gere o episódio antes de publicar.", "aviso")
            return None
        ja = fila.na_fila(item["video"])
        if ja:
            self.mostrar("publicacao")
            self.notificar(f"Esse episódio já está na fila ({ja['status']}, {texto_horario(ja['horario'])}).", "aviso")
            return None
        itens = [item]
        prontos = shorts_prontos(info)
        if prontos and messagebox.askyesno(
            "Publicar os Shorts junto?",
            f"Este projeto tem {len(prontos)} Short(s) pronto(s).\n\nPublicar junto com o episódio? Assim cada Short "
            "sai com o link do vídeo longo na descrição, um por dia, depois do episódio.",
            parent=parent or self.raiz,
        ):
            itens += rascunhos_de_shorts(info, prontos, referencia=item["horario"])
        return self.janela_publicar(itens, parent)

    def _publicar_episodios(self, info: dict, parent=None):
        """Live separada em varios episodios: a revisao com um rascunho para cada episodio gerado e ainda nao
        publicado (um por dia, numeros de serie seguidos) e, se quiser, os Shorts prontos, cada um depois do
        episodio que tem o trecho dele (e com o link DESSE episodio)."""
        from publicacao.rascunhos import rascunhos_de_longos, rascunhos_de_shorts, shorts_prontos

        itens, avisos = rascunhos_de_longos(info)
        if not itens:
            self.notificar(" ".join(avisos) or "Nenhum episódio esperando publicação: gere os episódios no editor "
                           "(os já agendados estão na tela Publicação).", "aviso", 7)  # fmt: skip
            return None
        if avisos:
            self.notificar(" ".join(avisos), "aviso", 7)
        prontos = shorts_prontos(info)
        if prontos and messagebox.askyesno(
            "Publicar os Shorts junto?",
            f"Este projeto tem {len(prontos)} Short(s) pronto(s).\n\nPublicar junto com os episódios? Cada Short "
            "sai depois do episódio que tem o trecho dele, com o link desse episódio na descrição, um por dia.",
            parent=parent or self.raiz,
        ):
            depois_de = {i["episodio"]["id"]: i["horario"] for i in itens}
            itens += rascunhos_de_shorts(info, prontos, referencia=itens[0]["horario"], depois_de=depois_de)
        return self.janela_publicar(itens, parent)

    def _pedir_textos_do_episodio(self, info: dict, parent=None) -> bool:
        """Se o episodio esta pronto mas o edicao.json nao tem titulo, pede os textos ao Claude e depois abre a tela
        de publicar (dando certo ou nao). True = pediu (a tela de publicar abre quando o Claude terminar)."""
        from nucleo import claude_local
        from publicacao.rascunhos import episodio_do_projeto
        from videos_longos.pedido_edicao import para_interno

        pasta = info["pasta"]
        dados = para_interno(ler_json(pasta / "edicao.json", {}) or {}) or {}
        if str(dados.get("titulo") or "").strip() or not episodio_do_projeto(pasta):
            return False
        if not (pasta / "transcricao_para_claude.txt").exists() or not claude_local.disponivel():
            return False
        from interface.janela_claude import JanelaClaude
        from videos_longos.edicao_com_claude import salvar_textos, textos_longo

        cfg = carregar_config()

        def chegou(textos):
            salvar_textos(pasta, textos)
            self.publicar_longo(info, parent, pedir_textos=False)

        JanelaClaude(self, "Título do episódio", f'O episódio "{info["nome"]}" ainda não tem título nem descrição '
                     "(foi feito só no editor). O Claude está escrevendo a partir da transcrição; você revisa tudo "
                     "antes de publicar.", lambda c, p, a: textos_longo(pasta, info["nome"], cfg, c, p, a), chegou,
                     parent, se_falhar=lambda: self.publicar_longo(info, parent, pedir_textos=False))  # fmt: skip
        return True

    def limpar_pacotes_antigos(self):
        """Ao abrir: os pacotes de publicacao (pasta publicar\\) de videos que ja estao no ar ha mais de 7 dias vao
        para a Lixeira, em segundo plano ("publicar_limpar_pacotes_dias" no config.json; 0 = nunca)."""
        from nucleo.limpeza import tamanho_txt
        from publicacao import fila, pacote
        from videos_longos import retomar

        # os pedacos guardados dos episodios prontos que passaram do prazo
        em_segundo_plano(self.raiz, retomar.limpar_ao_abrir,
                         lambda r: registrar("limpar pedaços do episódio", r) if isinstance(r, Exception) else None)  # fmt: skip
        try:
            dias = carregar_config().get("publicar_limpar_pacotes_dias", pacote.DIAS_PARA_LIMPAR)
            pares = pacote.pacotes_para_limpar(fila.itens(), dias)
        except Exception as e:
            registrar("limpar pacotes: nao consegui ler a fila", e)
            return
        if not pares:
            return

        def pronto(resultado):
            if isinstance(resultado, Exception):
                registrar("limpar pacotes", resultado)
                return
            limpos = [id_ for id_, ok, _ in resultado if ok]
            pacote.marcar_pacotes_limpos(limpos)  # (a fila e anotada aqui, na linha da tela)
            if limpos:
                livre = sum(b for _, ok, b in resultado if ok)
                self.notificar(f"{len(limpos)} pacote(s) de publicação de vídeos que já estão no ar foram para a "
                               f"Lixeira ({tamanho_txt(livre)}).", "info", 7)  # fmt: skip

        em_segundo_plano(self.raiz, lambda: pacote.mandar_pacotes_para_lixeira(pares), pronto)

    # ---------------------------------------------------------- espaco em disco
    def projetos_rodando(self) -> set:
        """Pastas de projeto com tarefa rodando agora (Tarefa, lote, analise da live): nunca vao para a Lixeira."""
        from autoedit import analisar
        from interface import tela_tarefa
        from nucleo import espaco

        textos = " ".join(" ".join(map(str, t.cmd)) for t in tela_tarefa.rodando())
        if self.lote_rodando():
            textos += " " + " ".join(str(v.get("pasta")) for v in self.lote_atual.retrato().get("videos", []))
        pastas = [i["pasta"] for i in self.projetos.values()]
        rodando = espaco.pastas_rodando(pastas, textos)
        return rodando | {str(p) for p in pastas if analisar.andamento(p)}

    def conferir_espaco(self, depois=None):
        """Mede o espaco em segundo plano (nunca varre pasta na linha da tela). Ao abrir o Studio e quando uma
        tarefa pesada termina. Passou do limite ou pouco espaco livre: item no "Continuar" do Inicio e, uma vez por
        abertura, um aviso no sino. depois(retrato) e chamado na tela quando terminar."""
        from nucleo import espaco

        if depois:
            self._depois_espaco.append(depois)
        if self._conferindo_espaco:
            return  # ja esta medindo: quem pediu recebe o resultado da medida que esta rodando
        self._conferindo_espaco = True
        pastas = [i["pasta"] for i in self.projetos.values()]
        try:
            rodando = self.projetos_rodando()
        except Exception as e:
            registrar("espaço: tarefas rodando", e)
            rodando = set()

        def pronto(r):
            self._conferindo_espaco = False
            if isinstance(r, Exception):
                self._depois_espaco = []
                registrar("espaço: não consegui medir", r)
                return
            self.espaco = r
            if r["alerta"] and not self.espaco_avisado and not self.espaco_dispensado():
                self.espaco_avisado = True
                self.notificar(espaco.texto_do_aviso(r) + ". Veja no Início: \"Liberar espaço\".", "aviso", 8)
            inicio = self.telas.get("inicio")
            if inicio is not None and hasattr(inicio, "atualizar_continuar"):
                inicio.atualizar_continuar()
            chamar, self._depois_espaco = self._depois_espaco, []
            for funcao in chamar:
                try:
                    funcao(r)
                except Exception as e:
                    registrar("espaço: depois de medir", e)

        em_segundo_plano(self.raiz, lambda: espaco.retrato(pastas, rodando=rodando), pronto)

    def espaco_dispensado(self) -> bool:
        from nucleo import espaco

        return self.espaco is not None and espaco.dispensado(self.espaco, ler_ajustes().get("espaco_depois"))

    def espaco_depois(self):
        """ "Depois" do aviso de espaco: esconde ate o uso crescer mais 10% (anotado no ajustes.json)."""
        if self.espaco:
            salvar_ajustes({"espaco_depois": {"uso": self.espaco["total"], "livre": self.espaco["livre"]}})

    def liberar_espaco(self, projeto: str | None = None):
        """Abre a tela "Liberar espaco" (uma so). projeto = nome do projeto para mostrar primeiro (botao direito)."""
        from interface.janela_espaco import JanelaEspaco

        aberta = janela_ja_aberta("espaco")
        if aberta is not None:
            return aberta
        return lembrar_janela("espaco", JanelaEspaco(self, projeto))

    def aviso_da_fila(self, arquivos: list) -> str:
        """Aviso (em texto) se algum destes arquivos esta na fila de publicacao e ainda nao saiu."""
        from publicacao import fila
        from publicacao.horario import texto_horario

        pendentes = fila.pendentes_em(arquivos)
        if not pendentes:
            return ""
        nao_subiu = [i for i in pendentes if i["status"] in ("na fila", "enviando")]
        exemplo = pendentes[0]
        texto = (f"⚠ {len(pendentes)} vídeo(s) daqui estão na fila de publicação e ainda não saíram "
                 f"(ex.: \"{exemplo['titulo'][:40]}\", {texto_horario(exemplo['horario'])}).")  # fmt: skip
        if nao_subiu:
            texto += " Alguns ainda nem foram para o YouTube: o Claude usa a cópia do pacote, mas confira antes."
        return texto

    # ---------------------------------------------------------- lote (Shorts de varios videos de uma vez)
    def lote_rodando(self) -> bool:
        return self.lote_atual is not None and not self.lote_atual.terminou.is_set()

    def preparar_lote(self, selecionados: list):
        """Abre a janela "Preparar lote" com os videos escolhidos (ou a tela do lote, se ja tem um rodando)."""
        if self.lote_rodando():
            self.notificar("Já tem um lote rodando. Espere ele terminar para começar outro.", "aviso")
            return self.mostrar_lote()
        from interface.janela_preparar_lote import JanelaPrepararLote

        return JanelaPrepararLote(self, selecionados)

    def comecar_lote(self, lote: dict, janela=None):
        """Comeca o lote em segundo plano e abre a tela dele. Devolve o RodarLote (ou None se ja tinha outro)."""
        from shorts.lote import RodarLote

        if self.lote_rodando():
            self.notificar("Já tem um lote rodando. Espere ele terminar para começar outro.", "aviso")
            return None
        rodar = RodarLote(lote)
        if not rodar.iniciar():
            self.notificar("Já tem um lote rodando. Espere ele terminar para começar outro.", "aviso")
            return None
        self.lote_atual = rodar
        self.lote_avisado = False
        # Enquanto o lote roda, a limpeza automatica da memoria fica desligada e o Studio faz a limpeza pela
        # linha da tela (em _vigiar_lote). Se a linha do lote recolhesse uma janela ja fechada, o tkinter
        # reclamaria ("main thread is not in main loop") e a tela podia travar por alguns segundos.
        gc.disable()
        if janela is None:
            self.mostrar_lote()
        self.atualizar()
        self.raiz.after(1000, self._vigiar_lote)
        return rodar

    def mostrar_lote(self):
        """Abre (ou traz para frente) a tela do lote."""
        from interface.janela_lote import JanelaLote

        if self.lote_atual is None:
            return None
        if self.janela_lote is not None and self.janela_lote.jan.winfo_exists():
            self.janela_lote.jan.deiconify()
            self.janela_lote.jan.lift()
            return self.janela_lote
        self.janela_lote = JanelaLote(self, self.lote_atual)
        return self.janela_lote

    def _vigiar_lote(self):
        """Avisa no canto quando o lote termina (mesmo com a tela do lote fechada) e atualiza as listas."""
        from shorts.lote import texto_notificacao

        rodar = self.lote_atual
        if rodar is None or not self.raiz.winfo_exists():
            gc.enable()
            return
        gc.collect()  # (a lista se atualiza sozinha quando algo muda: o auto_atualizar compara a "assinatura")
        if not rodar.terminou.is_set():
            self.raiz.after(2000, self._vigiar_lote)
            return
        gc.enable()
        self.atualizar()
        lote = rodar.retrato()
        if not self.lote_avisado and lote.get("situacao") == "terminado":
            self.lote_avisado = True
            self.conferir_espaco()
            erros = any(v.get("etapa") == "erro" for v in lote["videos"])
            self.notificar(texto_notificacao(lote) + "\nNada foi publicado: revise antes de publicar.",
                           "aviso" if erros else "ok", 10)  # fmt: skip

    def itens_para_continuar(self) -> list:
        """O que da para continuar (faixa no topo do Inicio): [{chave, texto, botoes: [(rotulo, comando)]}].
        O ultimo botao de cada item e o principal (laranja)."""
        from interface import tela_tarefa
        from shorts import lote as motor
        from videos_longos import retomar

        itens = []
        r = getattr(self, "espaco", None)
        if r and r["alerta"] and not self.espaco_dispensado():
            from nucleo.espaco import texto_do_aviso

            itens.append({"chave": "espaco", "texto": texto_do_aviso(r),
                          "botoes": [("Depois", self.espaco_depois), ("Liberar espaço", self.liberar_espaco)]})  # fmt: skip
        if self.item_atualizacao and self.atualizacao_dispensada != self.item_atualizacao[0]:
            texto, comando = self.item_atualizacao
            itens.append({"chave": "atualizacao", "texto": texto,
                          "botoes": [("Depois", lambda: setattr(self, "atualizacao_dispensada", texto)),
                                     ("Ver e atualizar", comando)]})  # fmt: skip
        salvo = motor.carregar()
        if not self.lote_rodando() and motor.retomavel(salvo):
            faltam = len(motor.pendentes(salvo))
            itens.append({"chave": "lote", "texto": f"Lote de Shorts parado: {faltam} vídeo(s) faltando",
                          "botoes": [("Descartar", lambda: self.continuar_lote(False)),
                                     ("Continuar", lambda: self.continuar_lote(True))]})  # fmt: skip
        ja_respondidos = set(ler_ajustes().get("episodios_nao_retomar") or [])
        rodando = " ".join(" ".join(map(str, t.cmd)) for t in tela_tarefa.rodando())
        for nome, i in sorted(self.projetos.items()):
            if str(i["pasta"]) in rodando:
                continue  # o episodio esta sendo gerado agora: nao e "pela metade"
            metade = retomar.pela_metade(i["pasta"])
            marca = retomar.marca(i["pasta"])
            if not metade or marca in ja_respondidos:
                continue
            prontos, total = metade
            itens.append({"chave": f"episodio:{nome}",
                          "texto": f"Episódio pela metade: “{nome}” ({prontos} de {total} pedaço(s) prontos)",
                          "botoes": [("Descartar", lambda m=marca: self.nao_retomar_episodio(m)),
                                     ("Continuar", lambda i=i: rodar_script("videos_longos.editar_episodio",
                                                                            i["pasta"],
                                                                            *retomar.argumentos(i["pasta"])))]})  # fmt: skip
        return itens

    def continuar_lote(self, sim: bool):
        """Botao do "Continuar" do Inicio: continua o lote parado (sim) ou descarta (fica como cancelado)."""
        from shorts import lote as motor

        salvo = motor.carregar()
        if not motor.retomavel(salvo):
            return
        if sim:
            self.comecar_lote(salvo)
        else:
            salvo["situacao"] = "cancelado"
            motor.salvar(salvo)

    def nao_retomar_episodio(self, marca: str):
        ja = set(ler_ajustes().get("episodios_nao_retomar") or [])
        salvar_ajustes({"episodios_nao_retomar": sorted(ja | {marca})[-20:]})

    def perguntar_retomar_lote(self):
        """Ao abrir: se um lote parou no meio (app fechado, PC desligou), pergunta se quer continuar."""
        from shorts import lote as motor

        salvo = motor.carregar()
        if not motor.retomavel(salvo):
            return
        faltam = len(motor.pendentes(salvo))
        if messagebox.askyesno("Lote de Shorts", f"Um lote de Shorts parou no meio ({faltam} vídeo(s) faltando).\n\n"
                               "Continuar o lote de onde parou?", parent=self.raiz):  # fmt: skip
            self.comecar_lote(salvo)
        else:
            salvo["situacao"] = "cancelado"
            motor.salvar(salvo)

    def perguntar_retomar_episodio(self):
        """Ao abrir: se um episodio ficou pela metade (app fechado, PC desligou), pergunta se quer continuar.
        "Agora nao" nao pergunta de novo para essa mesma vez; o "Gerar" continua de onde parou do mesmo jeito."""
        from videos_longos import retomar

        ja_respondidos = set(ler_ajustes().get("episodios_nao_retomar") or [])
        for nome, i in sorted(self.projetos.items()):
            metade = retomar.pela_metade(i["pasta"])
            marca = retomar.marca(i["pasta"])
            if not metade or marca in ja_respondidos:
                continue
            prontos, total = metade
            if messagebox.askyesno("Episódio pela metade", f'O episódio de "{nome}" parou no meio ({prontos} de '
                                   f"{total} pedaço(s) prontos).\n\nContinuar de onde parou?", parent=self.raiz):  # fmt: skip
                rodar_script("videos_longos.editar_episodio", i["pasta"], *retomar.argumentos(i["pasta"]))
                return  # um episodio por vez (pesa no PC); os outros sao perguntados na proxima vez
            salvar_ajustes({"episodios_nao_retomar": sorted(ja_respondidos | {marca})[-20:]})

    def notificar(self, texto: str, tipo: str = "ok", segundos: float = 4.5):
        notificar(self.raiz, texto, tipo, segundos)

    # ---------------------------------------------------------- lista de projetos (igual em todas as telas)
    def atualizar(self, forcar=True):
        projetos = {i["nome"]: i for i in listar_projetos()}
        assinatura = [
            (n, i["transcrito"], i["n_cortes"], i["n_shorts"], i["postados"], i["n_pub"], i["passo"], i["passo_longo"],
             i["projeto"].get("link_video_completo"), i["episodio"], (i["pasta"] / "edicao.json").exists(),
             (i["pasta"] / "miniatura.png").exists(), i.get("etapas"), i.get("etapas_longo"), i.get("numeros"),
             i.get("numeros_longo"))
            for n, i in projetos.items()
        ]  # fmt: skip
        if not forcar and assinatura == self._assinatura:
            return
        self._assinatura = assinatura
        self.projetos = projetos
        for tela in self.telas.values():
            if hasattr(tela, "preencher"):
                tela.preencher(projetos)

    def pedir_atualizacao(self):
        """Pode ser chamado de outra linha (thread): a tela atualiza na proxima conferida."""
        self._precisa_atualizar = True

    def auto_atualizar(self):
        try:
            forcar, self._precisa_atualizar = self._precisa_atualizar, False
            self.atualizar(forcar=forcar)
            if hasattr(self.pagina_publicacao, "conferir"):
                self.pagina_publicacao.conferir()
            self.contar_o_que_roda()
            self.atualizar_disco()
        finally:
            self.raiz.after(4000, self.auto_atualizar)

    def atualizar_disco(self):
        """O cartao "Espaco em disco" da barra lateral: quanto sobra no disco da pasta de trabalho."""
        from interface_web.inicio import _disco

        d = _disco()
        if not d:
            self.lbl_disco.config(text="—")
            return
        self.lbl_disco.config(text=f"{d['livre_gb']} GB livres")
        self.barra_disco.config(value=d["usado_pct"])

    def contar_o_que_roda(self):
        """Grava o "Rodando agora" num arquivo pequeno para a interface nova (outro processo) mostrar no Inicio
        dela (nucleo/rodando_agora.py). So grava enquanto tem algo rodando, e uma vez quando para."""
        from nucleo import rodando_agora

        try:
            tarefas = self.pagina_inicio.tarefas_rodando()
        except Exception:
            tarefas = []
        if tarefas or getattr(self, "_contou_rodando", True):
            rodando_agora.gravar(tarefas)
        self._contou_rodando = bool(tarefas)

    # ---------------------------------------------------------- video longo (tambem usado pela janela de revisao)
    def pedir_edicao(self, i, parent=None):
        from videos_longos.pedido_edicao import info_video, texto_pedido

        _, dur = info_video(i["pasta"])
        self.copiar(texto_pedido(i["nome"], i["pasta"], ARQ_DIRETRIZES, dur))
        messagebox.showinfo(
            "Editar vídeo longo",
            "Pedido de edição copiado!\n\nAgora cole (Ctrl+V) na conversa com o Claude e envie.\n"
            "Quando ele avisar que salvou o edicao.json, selecione o vídeo e clique em "
            "3 - Editar vídeo longo de novo para revisar.\n\n"
            "Se a conversa não tiver acesso ao PC, copie o JSON que o Claude mandar e clique em "
            '"Colar edicao.json".',
            parent=parent or self.raiz,
        )

    def colar_edicao(self, i, parent=None):
        """Le o edicao.json da area de transferencia, valida e salva na pasta do projeto."""
        from videos_longos.edicao_com_claude import salvar_edicao
        from videos_longos.pedido_edicao import erro_json_amigavel, extrair_json, info_video, normalizar

        if not i:
            return False
        parent = parent or self.raiz
        try:
            texto = self.raiz.clipboard_get()
        except tk.TclError:
            texto = ""
        if not texto.strip():
            messagebox.showinfo(
                "Colar edicao.json",
                "A área de transferência está vazia.\nCopie o JSON que o Claude mandou e clique aqui de novo.",
                parent=parent,
            )
            return False
        try:
            bruto = extrair_json(texto)
        except Exception as e:
            messagebox.showerror("Colar edicao.json", erro_json_amigavel(e), parent=parent)
            return False
        _, dur = info_video(i["pasta"])
        dados, erros, avisos = normalizar(bruto, dur)
        if erros:
            messagebox.showerror(
                "Colar edicao.json",
                "O edicao.json tem problemas e NÃO foi salvo:\n\n- "
                + "\n- ".join(erros[:12])
                + "\n\nPeça pro Claude corrigir.",
                parent=parent,
            )
            return False
        arq = i["pasta"] / "edicao.json"
        if arq.exists():
            if not messagebox.askyesno(
                "Colar edicao.json",
                "Esse vídeo já tem um edicao.json.\n\n"
                "Substituir pelo que você copiou?\n(o atual vira edicao_anterior.json)",
                parent=parent,
            ):
                return False
        avisos = [*avisos, *salvar_edicao(i["pasta"], dados)]  # guarda o atual e aplica as regras da casa
        msg = f"edicao.json salvo com {len(dados.get('cortes', []))} cortes e {len(dados.get('capitulos', []))} capítulos."
        if avisos:
            msg += "\n\nAvisos:\n- " + "\n- ".join(avisos[:10])
        if avisos:
            messagebox.showinfo("Colar edicao.json", msg, parent=parent)
        else:
            self.notificar(msg)
        self.atualizar()
        return True

    # ---------------------------------------------------------- menu geral
    def maximo_de_shorts(self):
        from tkinter import simpledialog

        from shorts.cortes import maximo_de_shorts

        atual = maximo_de_shorts(carregar_config())
        r = simpledialog.askstring(
            "Máximo de Shorts por vídeo",
            "Teto de Shorts por vídeo (deixe vazio = sem limite).\n"
            "É só um teto, nunca uma meta: o Claude manda só os cortes que valem a pena.",
            initialvalue=str(atual or ""),
            parent=self.raiz,
        )
        if r is None:
            return
        r = r.strip()
        if r and not (r.isdigit() and int(r) > 0):
            messagebox.showinfo("Máximo de Shorts", "Use um número inteiro (ex.: 8) ou deixe vazio.", parent=self.raiz)
            return
        salvar_config({"maximo_shorts": int(r) if r else None})
        self.atualizar()

    def pessoas_e_cores(self):
        from interface.janela_pessoas import JanelaPessoas

        JanelaPessoas(self.raiz)

    def abrir_pasta_segura(self, pasta: Path):
        pasta.mkdir(parents=True, exist_ok=True)
        abrir(pasta)

    def instalar(self):
        if APP_INSTALADO:
            if not tem_nvidia() and not messagebox.askyesno(
                "Placa de vídeo", "Não achei uma placa NVIDIA neste computador. Tentar ativar mesmo assim?"
            ):
                return
            rodar_script("nucleo.ativar_gpu")
            return
        if BAT_DEV.exists():
            subprocess.Popen(["cmd", "/c", "start", "", str(BAT_DEV), "instalar"], cwd=str(PASTA_APP))

    def novidades(self):
        JanelaTexto(self.raiz, f"Novidades - FamosoZora Studio {VERSAO}", ARQ_NOVIDADES)

    def mudar_pasta_trabalho(self):
        from tkinter import filedialog

        nova = filedialog.askdirectory(
            title="Escolha a pasta de trabalho (vídeos e projetos)", initialdir=str(PASTA_CANAL)
        )
        if not nova or Path(nova) == PASTA_CANAL:
            return False
        salvar_ajustes({"pasta_trabalho": str(Path(nova))})
        messagebox.showinfo("Pasta de trabalho", f"Pronto! A pasta agora é:\n{nova}\n\nO Studio vai reabrir.")
        subprocess.Popen([str(PY_JANELA), str(FERRAMENTAS / "main.py")], cwd=str(FERRAMENTAS))
        self.raiz.destroy()
        return True

    def verificar_atualizacao(self, manual=False, sozinho=False):
        """Procura versao nova em segundo plano (a tela nao trava). manual=True: veio do Menu, sempre responde.
        sozinho=True: a procura de hora em hora, com o Studio aberto (avisa no canto, sem abrir tela nenhuma)."""

        if APP_INSTALADO:
            em_segundo_plano(self.raiz, buscar_release, lambda r: self._resultado_release(r, manual, sozinho))
        else:
            em_segundo_plano(self.raiz, lambda: situacao_git(achar_git()),
                             lambda s: self._resultado_git(s, manual, sozinho))  # fmt: skip

    def procurar_atualizacao_de_hora_em_hora(self):
        """O Studio fica aberto o dia todo: de hora em hora procura de novo (se "Procurar atualizações" estiver
        ligado nas Configurações). Achou = aviso no canto + botao "Atualizar" na barra da esquerda."""
        try:
            if ler_ajustes().get("verificar_atualizacoes", True):
                self.verificar_atualizacao(sozinho=True)
        except Exception as e:
            registrar("atualizacao: erro ao procurar de hora em hora", e)
        finally:
            self.raiz.after(PROCURAR_ATUALIZACAO_A_CADA_MS, self.procurar_atualizacao_de_hora_em_hora)

    def _mostrar_botao_atualizacao(self, texto, comando):
        """Mostra (ou troca) o botao de atualizar na barra da esquerda. Ele fica la ate atualizar."""
        self.btn_atualizacao.configure(text=texto, command=comando)
        if not self.btn_atualizacao.winfo_manager():  # ainda nao esta na barra
            self.btn_atualizacao.pack(fill="x", pady=(0, 10), before=self.lbl_versao)
        # 1.13.0: tambem vira um item do "Continuar" no topo do Inicio (no lugar da tela que abria sozinha)
        novo = (texto.replace("⬆  Atualizar para", "Versão nova do Studio:").replace("⬇", "").strip(), comando)
        if self.item_atualizacao is None or self.item_atualizacao[0] != novo[0]:
            self.item_atualizacao = novo
            self.pagina_inicio.atualizar_continuar()

    def _esconder_botao_atualizacao(self):
        self.btn_atualizacao.pack_forget()
        self.item_atualizacao = None
        self.pagina_inicio.atualizar_continuar()

    def _avisar_no_canto(self, chave, texto):
        """Aviso no canto da tela, uma vez so para cada versao nova (a procura de hora em hora nao repete)."""
        if self.atualizacao_avisada != chave:
            self.atualizacao_avisada = chave
            notificar(self.raiz, texto, "info", segundos=20)

    def abrir_aviso_atualizacao(self, release):
        """A tela com as novidades da versao nova e o "Atualizar agora" (uma so, mesmo clicando de novo)."""
        if janela_ja_aberta("atualizacao"):
            return
        aviso = AvisoAtualizacao(self.raiz, release, lambda: self.fechar(perguntar=False),
                                 antes_de_atualizar=self._pode_atualizar_agora)  # fmt: skip
        lembrar_janela("atualizacao", aviso)

    def _pode_atualizar_agora(self) -> bool:
        """Para atualizar, o Studio fecha. Com tarefa rodando (lote, Shorts, episodio...), pergunta antes."""
        from interface import tela_tarefa

        nomes = (["Lote de Shorts"] if self.lote_rodando() else []) + [t.nome for t in tela_tarefa.rodando()]
        if not nomes:
            return True
        lista = "\n".join(f"- {n}" for n in nomes)
        return messagebox.askyesno(
            "Atualizar",
            f"Ainda tem tarefa rodando:\n{lista}\n\nPara atualizar, o Studio fecha e para essas tarefas. O que já "
            "ficou pronto não se perde, e o lote e o episódio continuam de onde pararam quando você abrir de novo."
            '\n\nAtualizar agora mesmo assim?\n(NÃO = esperar terminar: o botão "Atualizar" continua na barra '
            "da esquerda.)",
            parent=self.raiz,
        )

    def _resultado_release(self, release, manual, sozinho=False):
        if isinstance(release, Exception):
            release = None
        if release and release["versao"] and eh_mais_nova(release["versao"], VERSAO):
            versao = release["versao"]
            self._mostrar_botao_atualizacao(
                f"⬆  Atualizar para {versao}", lambda: self.abrir_aviso_atualizacao(release)
            )
            if sozinho:
                self._avisar_no_canto(versao, f"Tem versão nova do Studio: {versao}!\n"
                                              'Clique em "Atualizar" na barra da esquerda quando puder.')  # fmt: skip
            elif manual:
                self.abrir_aviso_atualizacao(release)
            # ao abrir (sem ser manual): so o botao e o item do "Continuar" no Inicio, nenhuma tela pula sozinha
        elif sozinho:
            return
        elif manual and release:
            messagebox.showinfo("Procurar atualização", f"Você já está com a versão mais nova ({VERSAO}).")
        elif manual:
            webbrowser.open(REPO_URL + "/releases/latest")
            messagebox.showinfo(
                "Procurar atualização",
                f"Você está na versão {VERSAO}.\n\nNão consegui consultar o GitHub sozinho (sem internet, ou o "
                "repositório é privado). Abri a página no navegador: se lá tiver uma versão maior, baixe o "
                '"FamosoZora-Studio-Setup-....exe" e instale por cima.',
            )

    def _resultado_git(self, situacao, manual, sozinho=False):
        if isinstance(situacao, Exception):
            situacao = None
        if sozinho:  # de hora em hora: so avisa de codigo novo no GitHub (as mudancas daqui nao incomodam)
            if situacao and situacao["atras"]:
                self._mostrar_botao_atualizacao(
                    f"⬇  Código novo no GitHub ({situacao['atras']})",
                    lambda: avisar_codigo_novo(self.raiz, situacao, self._baixar_e_avisar),
                )
                self._avisar_no_canto(f"git:{situacao['atras']}", "Tem código novo no GitHub!\n"
                                      'Clique em "Código novo" na barra da esquerda para baixar.')  # fmt: skip
            return
        if situacao and (situacao["atras"] or situacao["mudancas"] or situacao["a_frente"]):
            avisar_codigo_novo(self.raiz, situacao, self._baixar_e_avisar)
        elif manual and situacao:
            messagebox.showinfo("Atualizar", "Esta pasta já está igual ao GitHub. Nada para baixar.")
        elif manual:
            messagebox.showinfo(
                "Atualizar",
                "Não consegui falar com o GitHub por aqui (sem internet ou sem login).\n\n"
                'Use o GitHub Desktop: "Fetch origin" e depois "Pull origin".',
            )

    def _baixar_e_avisar(self):
        if baixar_codigo(self.raiz):
            self._esconder_botao_atualizacao()
            messagebox.showinfo("Atualizar", "Código atualizado!\n\nFeche e abra o FamosoZora Studio de novo.")

    def atualizar_github(self):
        """Menu > Procurar atualizacao."""
        self.verificar_atualizacao(manual=True)

    # ---------------------------------------------------------- primeira abertura e avisos
    def boas_vindas(self):
        ajustes = ler_ajustes()
        if not ajustes.get("pasta_trabalho"):
            usar = messagebox.askyesno(
                "Bem-vindo ao FamosoZora Studio",
                f"Os vídeos e projetos em produção vão ficar nesta pasta:\n\n{PASTA_CANAL}\n\n"
                "SIM = usar essa pasta\nNÃO = escolher outra (por exemplo, a pasta que você já usa)",
            )
            if not usar and self.mudar_pasta_trabalho():
                return
            salvar_ajustes({"pasta_trabalho": str(PASTA_CANAL)})
            preparar_pasta_trabalho()
            self.atualizar()
        if ajustes.get("ultima_versao_vista") != VERSAO:
            salvar_ajustes({"ultima_versao_vista": VERSAO})
            if ajustes.get("ultima_versao_vista"):  # atualizou: mostra o que mudou
                self.novidades()
        if APP_INSTALADO and tem_nvidia() and not gpu_baixada() and not ajustes.get("perguntou_gpu"):
            salvar_ajustes({"perguntou_gpu": True})
            if messagebox.askyesno(
                "Placa de vídeo NVIDIA encontrada",
                "Quer ativar a placa de vídeo para transcrever MUITO mais rápido?\n\n"
                "Vai baixar cerca de 1 GB (só uma vez).",
            ):
                self.instalar()

    # ---------------------------------------------------------- utilidades
    def copiar(self, texto: str):
        self.raiz.clipboard_clear()
        self.raiz.clipboard_append(texto)
        self.raiz.update()

    def rodar(self):
        self.raiz.mainloop()


def baixar_codigo(parent=None) -> bool:
    """Modo desenvolvedor: git pull da main (so avanca, nunca mistura). Devolve True se baixou."""
    git = achar_git()
    if not git:
        messagebox.showinfo(
            "Atualizar",
            'Não achei o Git.\n\nAbra o GitHub Desktop e clique em "Fetch origin" e depois em "Pull origin".',
            parent=parent,
        )
        return False
    try:
        r = subprocess.run(
            [git, "-C", str(PASTA_APP), "pull", "--ff-only"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as e:
        messagebox.showerror("Atualizar", f"Não consegui atualizar:\n{e}", parent=parent)
        return False
    if r.returncode != 0:
        saida = (r.stdout + "\n" + r.stderr).strip()
        messagebox.showerror(
            "Atualizar",
            "Não consegui atualizar pelo Studio.\n"
            'Use o GitHub Desktop: "Fetch origin" → "Pull origin".\n\n' + saida[-800:],
            parent=parent,
        )
        return False
    return True


def sincronizar_antes_de_abrir():
    """Modo desenvolvedor: antes de abrir, confere se o GitHub tem codigo novo (de outro PC) ou se ha
    alteracoes daqui que ainda nao foram para o GitHub. Assim voce nao edita uma versao velha."""
    if APP_INSTALADO or not ler_ajustes().get("verificar_atualizacoes", True):
        return
    situacao = situacao_git(achar_git())
    if not situacao or not (situacao["atras"] or situacao["mudancas"] or situacao["a_frente"]):
        return
    raiz = tk.Tk()
    raiz.withdraw()
    baixou = []
    avisar_codigo_novo(raiz, situacao, lambda: baixou.append(baixar_codigo(raiz)))
    raiz.destroy()
    if any(baixou):  # o codigo mudou: abre o Studio de novo, ja com o codigo novo
        messagebox.showinfo("Atualizar", "Código novo baixado! O Studio vai abrir com ele.")
        subprocess.Popen([str(PY_JANELA), str(FERRAMENTAS / "main.py")], cwd=str(FERRAMENTAS))
        raise SystemExit(0)


def abrir_studio(atualizar: bool = False):
    """Abre a janela principal (chamado pelo main.py). atualizar=True: veio do botao "Atualizar" da interface nova
    (ja procura a versao nova e abre o aviso de atualizar)."""
    try:
        sincronizar_antes_de_abrir()
        if ler_ajustes().get("pasta_trabalho"):  # 1a vez: o Studio pergunta qual pasta usar
            preparar_pasta_trabalho()
        studio = Studio()
        if atualizar:
            studio.raiz.after(1200, lambda: studio.verificar_atualizacao(manual=True))
        studio.rodar()
    except SystemExit:
        pass
    except Exception as e:
        import traceback

        traceback.print_exc()
        registrar("erro ao abrir o Studio", e)
        try:
            messagebox.showerror("FamosoZora Studio - erro", f"{e}\n\nTire um print e mande pro Claude.")
        except Exception:
            pass


if __name__ == "__main__":
    abrir_studio()
