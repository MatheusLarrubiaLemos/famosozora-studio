# Tema do FamosoZora Studio: TODAS as cores, fontes e estilos da interface ficam aqui.
# Para mudar o visual do programa inteiro, mude so este arquivo.
# Visual (1.18.0): modo escuro em CINZA com o destaque LARANJA-FOGO (#FF9F1C); letra branca / cinza claro para ler bem.
# Nenhum outro arquivo escreve cor ("#RRGGBB") nem fonte ("Segoe UI", n): usam os nomes daqui.
import os
import tkinter as tk
from tkinter import ttk

# REGRA DAS CORES (1.13.0), para a tela falar sempre a mesma lingua:
#   DESTAQUE = acao principal (laranja-fogo, letra escura em cima) (o botao do proximo passo, a aba ativa, a barra de progresso)
#   VERDE    = deu certo / feito
#   VERMELHO = erro e excluir
#   AMARELO  = atencao (aviso de verdade). Desde a 1.18.0 e um vermelho bem claro (salmao), para nao confundir com o
#              laranja do destaque; o nome ficou AMARELO para nao mexer no resto do codigo. Nunca usar so para enfeitar.
# Todo texto precisa de contraste de pelo menos 4,5:1 com o fundo (o teste testes/test_1_13_0.py confere os pares
# de PARES_DE_CONTRASTE). BORDA e so para linhas e bordas: nunca e cor de texto.

# ------------------------------------------------------------------ cores
FUNDO = "#161616"  # fundo da janela
PAINEL = "#202020"  # paineis, barra lateral, cartoes
PAINEL_2 = "#272727"  # linha dentro de um cartao (o "Depois" do Inicio)
BORDA = "#323232"  # bordas e linhas divisorias (NUNCA cor de texto)
CAMPO = "#0F0F0F"  # caixas de texto (um pouco mais escuro que o fundo)
TEXTO = "#EDEDED"  # texto principal
TEXTO_2 = "#B4B4B4"  # texto secundario (dicas, legendas pequenas)
DESTAQUE = "#FF9F1C"  # destaque (laranja-fogo): botao principal, aba ativa, barra de progresso (fundo)
DESTAQUE_TEXTO = "#FFFFFF"  # LETRA de destaque em cima do fundo escuro (titulo de secao, % grande, etapa da vez)
DESTAQUE_HOVER = "#FFB54D"  # destaque quando o mouse passa por cima (laranja mais claro)
BOTAO = "#2C2C2C"  # botoes discretos
BOTAO_HOVER = "#3A3A3A"  # botao discreto com o mouse em cima
SELECAO = "#3B3B3B"  # linha selecionada nas listas (cinza um pouco mais claro)
VERDE = "#8CBF76"  # deu certo
VERMELHO = "#F38B86"  # erro (letra)
VERMELHO_FUNDO = "#A93A36"  # fundo do botao de excluir (letra branca em cima)
VERMELHO_FUNDO_HOVER = "#BF4540"
AMARELO = "#F7B2A8"  # atencao (sem ser erro): vermelho bem claro, mais claro que o VERMELHO
INCERTO = "#5C4A1A"  # fundo da palavra que o Claude marcou como incerta
TEXTO_ESCURO = "#161616"  # texto em cima do DESTAQUE, do verde e do amarelo
# nomes antigos (o destaque ja foi laranja, depois cinza, e voltou a ser laranja na 1.18.0): continuam valendo
LARANJA, LARANJA_TEXTO, LARANJA_HOVER, LARANJA_ESCURO = DESTAQUE, DESTAQUE_TEXTO, DESTAQUE_HOVER, SELECAO
BALAO = "#2A2A2A"  # fundo do balao de informacao (interface/dica.py)
BALAO_BORDA = "#5A5A5A"  # borda do balao (so linha, nunca letra)
BORDA_TEXTO = "#5A5A5A"  # tracinho e bolinha de etapa que ainda nao chegou (enfeite, nunca letra para ler)
BRANCO = "#FFFFFF"  # texto em cima do vermelho
PRETO = "#000000"  # fundo do video (player)
AZUL = "#6FA8DC"  # o que esta tocando agora / introducao (letra e contorno)
AZUL_FUNDO = "#2F5F8F"  # fundo da linha que o video esta tocando agora

# tela Tarefa: o texto do programa (estilo terminal, dentro de "Ver detalhes")
TERMINAL_FUNDO = "#0C0C0C"
TERMINAL_TEXTO = "#D8D8D8"

# linha do tempo do editor (editor/timeline.py e a do Short em interface/editor_legendas.py)
TL_MANTIDO = "#4F7A3F"  # trecho que fica
TL_CORTE = "#5A2523"  # trecho que sai
TL_CORTE_LINHA = "#A04040"  # risco do trecho que sai
TL_ACELERA = "#3D6E9E"  # trecho acelerado
TL_INTRO = "#2F5F8F"  # introducao
TL_INTRO_TEXTO = "#CFE2F3"
TL_ONDA = "#6B8FB3"  # onda do som
TL_COMO_FICOU = "#6FA8DC"  # o que fica no resultado / contorno da selecao
TL_MARCADOR = "#C9A6F2"  # marcadores (Short, capitulo, nota, troca de musica, efeito)
TL_SEM_COR = "#888888"  # sugestao de motivo desconhecido
TL_FALA = "#3E4A5C"  # fala da legenda (Short)
TL_MUSICA = "#2E5E3E"  # trecho com musica (Short)
# faixa de episodios (uma live, varios episodios): cada episodio com uma cor, em rodizio; letra = TEXTO
TL_EPISODIOS = ["#3B4F6B", "#5A4370", "#3F5F55", "#6B5236"]
TL_EPISODIO_DIVISA = "#F2E6C9"  # a divisa entre dois episodios (arrastavel)
TL_EPISODIO_SUGERIDA = AMARELO  # lugar bom para dividir (sem o Claude), so de dica
# cor de cada motivo de corte sugerido pelo Auto-Edit
TL_SUGESTAO = {"silencio": "#D9534F", "sem_jogo": "#8A8A8A", "sem_acao": "#9B6BD6", "papo_fora": "#E0B050",
               "duvida": "#E0B050", "fora_melhores": "#5B6E86", "tentativas": "#4FA3A5",
               "manual": DESTAQUE}  # fmt: skip

# cores sugeridas para a legenda de cada pessoa (janela Pessoas). Sao cores do VIDEO, nao da tela.
FALANTES = ["#8CE6FF", "#FF96C8", "#96FF9B", "#FFB46E", "#C8A0FF", "#5AB4FF", "#FF6464"]
FALANTE_1, FALANTE_2, FALANTE_3, FALANTE_4, FALANTE_5, FALANTE_6, FALANTE_7 = FALANTES

# marcar a camera (interface/marcar_camera.py): o retangulo e o aviso em cima do quadro do video
CAMERA_CONTORNO = "#00E5FF"
CAMERA_AVISO = "#FFD400"

# ------------------------------------------------------------------ fontes (escala unica: use SO estas)
# Windows 11 tem a "Segoe UI Variable" (mais nitida e moderna); no Windows 10 fica a "Segoe UI" de sempre.
FONTE = ("Segoe UI Variable Text" if os.path.exists(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts",
                                                                   "SegUIVar.ttf")) else "Segoe UI")  # fmt: skip
FONTE_MONO = "Consolas"
F_LOGO = (FONTE, 17, "bold")  # "FamosoZora" na barra lateral
F_TITULO = (FONTE, 22, "bold")  # titulo de cada tela (1.18.1: maior, como no desenho)
F_TITULO_2 = (FONTE, 15, "bold")  # titulo de uma tela pequena / caixa de aviso
F_SUBTITULO = (FONTE, 12, "bold")  # titulo de cartao e de secao grande
F_GRANDE = (FONTE, 13)
F_GRANDE_NEGRITO = (FONTE, 13, "bold")
F_MAIOR = (FONTE, 11)  # itens da barra lateral, listas
F_MAIOR_NEGRITO = (FONTE, 11, "bold")  # botao principal
F_TEXTO = (FONTE, 10)
F_TEXTO_NEGRITO = (FONTE, 10, "bold")
F_PEQUENA = (FONTE, 9)  # a MENOR letra do app (nada abaixo de 9)
F_PEQUENA_NEGRITO = (FONTE, 9, "bold")
F_SECAO = F_PEQUENA_NEGRITO
F_NUMERO = (FONTE, 26, "bold")  # numeros grandes: % e tempo que falta
F_PASSO = (FONTE, 24, "bold")  # o "Proximo passo" do Inicio (1.18.1), em letra grande
F_MONO = (FONTE_MONO, 10)  # so para o texto que o programa escreve
TAMANHO_MINIMO = 9

# ------------------------------------------------------------------ espacos (padx / pady)
ESP_P = 4
ESP_M = 8
ESP_G = 16
ESP_XG = 24
ESPACO = ESP_G  # nomes antigos (continuam valendo)
ESPACO_PEQUENO = ESP_M

# ------------------------------------------------------------------ icones (emoji) dos menus de botao direito
# Emoji so nos menus de botao direito, e sempre o MESMO para a mesma acao. Use com_icone("pasta", "Abrir pasta").
# situacao de cada Short na lista do editor de Shorts (1.13.0)
SITUACAO_SHORT = {"editado": "✎", "mudou": "⟳", "agendado": "📅"}
SINO = "🔔"  # o sino dos avisos na barra lateral (desenho, nao botao de acao)
ICONES = {
    "pasta": "📁",  # abrir pasta / mostrar na pasta
    "excluir": "🗑",  # excluir / tirar da lista
    "link": "🔗",  # link / abrir no YouTube
    "copiar": "📋",  # copiar ou colar texto
    "agendar": "📅",  # publicar / agendar
    "enviar": "📤",  # mandar para o Claude
    "feito": "✓",  # marcar como feito
    "claude": "✨",  # pedir ao Claude (cortes, edicao, analise)
    "de_novo": "🔁",  # pedir de novo
    "gerar": "⚙",  # gerar / renderizar
    "editar": "✏",  # editar / revisar
    "editor": "🎬",  # abrir no editor de video
    "assistir": "▶",  # assistir
    "transcrever": "🎙",  # transcrever
    "cortar": "✂",  # cortar / remover trecho
    "manter": "✓",  # manter trecho
    "voltar": "↺",  # voltar ao original
    "falante": "🗣",  # trocar quem fala
    "censura": "🔇",  # censurar
    "inserir": "➕",  # inserir linha
    "trocar": "🔄",  # trocar arquivo
    "sortear": "🎲",  # sortear outra
    "volume": "🔊",  # volume
    "limpar": "🧹",  # limpar a lista
    "short": "⭐",  # mandar para Shorts
    "capitulo": "📑",  # capitulo
    "nota": "📝",  # nota
    "bug": "🐞",  # reportar bug
}


def com_icone(acao: str, texto: str) -> str:
    """Texto de item de menu com o emoji da acao na frente (ex.: com_icone("pasta", "Abrir pasta"))."""
    return f"{ICONES[acao]}  {texto}"


# ------------------------------------------------------------------ contraste (conferido pelo teste)
SUPERFICIES = (FUNDO, PAINEL, PAINEL_2, CAMPO, BOTAO, BORDA, SELECAO, BALAO)
CORES_DE_LETRA = (TEXTO, TEXTO_2, DESTAQUE_TEXTO, VERDE, VERMELHO, AMARELO)
PARES_DE_CONTRASTE = (
    [(letra, fundo) for letra in CORES_DE_LETRA for fundo in SUPERFICIES]
    + [(TEXTO, BOTAO_HOVER), (TEXTO_2, BOTAO_HOVER), (TEXTO_ESCURO, DESTAQUE), (TEXTO_ESCURO, DESTAQUE_HOVER),
       (TEXTO_ESCURO, VERDE), (TEXTO_ESCURO, AMARELO), (BRANCO, VERMELHO_FUNDO), (BRANCO, VERMELHO_FUNDO_HOVER),
       (TERMINAL_TEXTO, TERMINAL_FUNDO), (TEXTO, AZUL_FUNDO), (TL_INTRO_TEXTO, TL_INTRO), (TL_MARCADOR, CAMPO),
       (AZUL, FUNDO), (AZUL, PAINEL), (TEXTO, TL_FALA), (TEXTO, TL_MUSICA)]
    + [(TEXTO, cor) for cor in TL_EPISODIOS]
)  # fmt: skip


def contraste(cor1: str, cor2: str) -> float:
    """Contraste entre duas cores, do jeito da regra de acessibilidade (WCAG): 1 = igual, 21 = preto e branco."""

    def luz(cor):
        canais = [int(cor[k : k + 2], 16) / 255 for k in (1, 3, 5)]
        r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canais]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    a, b = sorted((luz(cor1), luz(cor2)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def aplicar(raiz: tk.Misc):
    """Aplica o tema nos estilos do ttk e nos menus. Chamar uma vez, logo depois de criar a janela principal."""
    estilo = ttk.Style(raiz)
    try:
        estilo.theme_use("clam")
    except tk.TclError:
        pass
    estilo.configure(".", background=FUNDO, foreground=TEXTO, font=F_TEXTO, bordercolor=BORDA,
                     darkcolor=PAINEL, lightcolor=PAINEL, troughcolor=CAMPO, fieldbackground=CAMPO,
                     selectbackground=SELECAO, selectforeground=TEXTO, focuscolor=DESTAQUE)  # fmt: skip
    # botoes: "Passo" = acao principal (laranja); "Extra" = discreto; "Perigo" = excluir
    estilo.configure("TButton", background=BOTAO, foreground=TEXTO, borderwidth=1, focusthickness=0,
                     padding=(10, 6), relief="flat")  # fmt: skip
    estilo.map("TButton", background=[("pressed", BORDA), ("active", BOTAO_HOVER)], bordercolor=[("focus", DESTAQUE)])
    estilo.configure("Extra.TButton", font=F_TEXTO, padding=(10, 5), background=BOTAO, foreground=TEXTO,
                     bordercolor=BOTAO, lightcolor=BOTAO, darkcolor=BOTAO)  # fmt: skip
    estilo.map("Extra.TButton", background=[("pressed", BORDA), ("active", BOTAO_HOVER)],
               bordercolor=[("active", BOTAO_HOVER)], lightcolor=[("active", BOTAO_HOVER)],
               darkcolor=[("active", BOTAO_HOVER)])  # fmt: skip
    estilo.configure("Passo.TButton", font=F_MAIOR_NEGRITO, padding=(14, 9), background=DESTAQUE,
                     foreground=TEXTO_ESCURO, bordercolor=DESTAQUE, lightcolor=DESTAQUE, darkcolor=DESTAQUE)  # fmt: skip
    estilo.map(
        "Passo.TButton",
        lightcolor=[("active", DESTAQUE_HOVER)],
        darkcolor=[("active", DESTAQUE_HOVER)],
        bordercolor=[("active", DESTAQUE_HOVER)],
    )
    estilo.map("Passo.TButton", background=[("disabled", BORDA), ("pressed", DESTAQUE), ("active", DESTAQUE_HOVER)],
               foreground=[("disabled", TEXTO_2)])  # fmt: skip
    # 1.18.1: o botao grande do "Proximo passo" (Inicio) e o discreto do lado dele, da mesma altura
    estilo.configure("Grande.Passo.TButton", font=F_GRANDE_NEGRITO, padding=(26, 14))
    estilo.configure("Grande.Extra.TButton", font=F_TEXTO, padding=(26, 10))
    # editor de video e tela do Short (1.9.1): botoes e letras menores, para caber o video e a timeline
    estilo.configure("Editor.TButton", font=F_PEQUENA, padding=(6, 2), background=BOTAO, foreground=TEXTO,
                     borderwidth=1, focusthickness=0)  # fmt: skip
    estilo.map("Editor.TButton", background=[("pressed", BORDA), ("active", BOTAO_HOVER)],
               bordercolor=[("focus", DESTAQUE)])  # fmt: skip
    estilo.configure("EditorPasso.TButton", font=F_TEXTO_NEGRITO, padding=(10, 4), background=DESTAQUE,
                     foreground=TEXTO_ESCURO, borderwidth=0, focusthickness=0)  # fmt: skip
    estilo.map("EditorPasso.TButton", background=[("disabled", BORDA), ("pressed", DESTAQUE), ("active", DESTAQUE_HOVER)],
               foreground=[("disabled", TEXTO_2)])  # fmt: skip
    estilo.configure("Editor.Treeview", rowheight=22, font=F_PEQUENA)
    estilo.configure("Editor.TCheckbutton", font=F_PEQUENA)
    estilo.configure("Editor.TRadiobutton", font=F_PEQUENA)
    estilo.configure("Perigo.TButton", font=F_MAIOR_NEGRITO, padding=(14, 9), background=VERMELHO_FUNDO,
                     foreground=BRANCO, bordercolor=VERMELHO_FUNDO)  # fmt: skip
    estilo.map("Perigo.TButton", background=[("active", VERMELHO_FUNDO_HOVER)])
    # listas
    estilo.configure("Treeview", background=PAINEL, fieldbackground=PAINEL, foreground=TEXTO, rowheight=30,
                     font=F_TEXTO, borderwidth=0)  # fmt: skip
    estilo.map("Treeview", background=[("selected", SELECAO)], foreground=[("selected", TEXTO)])
    estilo.configure("Treeview.Heading", background=PAINEL, foreground=TEXTO_2, font=F_SECAO, relief="flat",
                     borderwidth=0, padding=(6, 6))  # fmt: skip
    estilo.map("Treeview.Heading", background=[("active", BOTAO)])
    estilo.configure("Cartoes.Treeview", rowheight=64, font=F_MAIOR)
    estilo.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])  # sem a borda branca do clam
    # abas internas (ex.: Legenda / Falantes / Audio no editor)
    estilo.configure("TNotebook", background=FUNDO, borderwidth=0, tabmargins=(0, 0, 0, 0))
    estilo.configure("TNotebook.Tab", background=PAINEL, foreground=TEXTO_2, font=F_TEXTO_NEGRITO,
                     padding=(16, 7), borderwidth=0)  # fmt: skip
    estilo.configure("TNotebook.Tab", bordercolor=FUNDO, lightcolor=PAINEL, darkcolor=PAINEL)
    estilo.map("TNotebook.Tab", background=[("selected", DESTAQUE), ("active", BOTAO_HOVER)],
               foreground=[("selected", TEXTO_ESCURO)], lightcolor=[("selected", DESTAQUE)],
               darkcolor=[("selected", DESTAQUE)])  # fmt: skip
    # textos
    estilo.configure("TLabel", background=FUNDO, foreground=TEXTO)
    estilo.configure("Sec.TLabel", background=FUNDO, foreground=TEXTO_2, font=F_SECAO)
    # campos
    estilo.configure("TEntry", fieldbackground=CAMPO, foreground=TEXTO, insertcolor=TEXTO, bordercolor=BORDA)
    estilo.configure("TCombobox", fieldbackground=CAMPO, background=PAINEL, foreground=TEXTO, arrowcolor=TEXTO,
                     bordercolor=BORDA)  # fmt: skip
    estilo.map("TCombobox", fieldbackground=[("readonly", CAMPO)], foreground=[("readonly", TEXTO)],
               selectbackground=[("readonly", CAMPO)])  # fmt: skip
    raiz.option_add("*TCombobox*Listbox.background", PAINEL)
    raiz.option_add("*TCombobox*Listbox.foreground", TEXTO)
    raiz.option_add("*TCombobox*Listbox.selectBackground", DESTAQUE)
    raiz.option_add("*TCombobox*Listbox.selectForeground", TEXTO_ESCURO)
    for tipo in ("TCheckbutton", "TRadiobutton"):
        estilo.configure(tipo, background=FUNDO, foreground=TEXTO, indicatorbackground=CAMPO,
                         indicatorforeground=TEXTO_ESCURO, upperbordercolor=BORDA, lowerbordercolor=BORDA)  # fmt: skip
    estilo.map(
        "TCheckbutton",
        background=[("active", FUNDO)],
        indicatorbackground=[("selected", DESTAQUE)],
        foreground=[("disabled", TEXTO_2)],
    )
    estilo.map("TRadiobutton", background=[("active", FUNDO)], indicatorbackground=[("selected", DESTAQUE)])
    # barras
    for tipo in ("TScrollbar", "Vertical.TScrollbar", "Horizontal.TScrollbar"):
        estilo.configure(tipo, background=BOTAO, troughcolor=FUNDO, bordercolor=FUNDO, lightcolor=BOTAO,
                         darkcolor=BOTAO, arrowcolor=TEXTO_2, gripcount=0, arrowsize=12)  # fmt: skip
        estilo.map(tipo, background=[("active", BOTAO_HOVER), ("disabled", FUNDO)])
    estilo.configure("Horizontal.TScale", background=DESTAQUE, troughcolor=CAMPO, bordercolor=BORDA,
                     lightcolor=DESTAQUE, darkcolor=DESTAQUE, sliderlength=18)  # fmt: skip
    estilo.map("Horizontal.TScale", background=[("active", DESTAQUE_HOVER)])
    estilo.configure("Horizontal.TProgressbar", background=DESTAQUE, troughcolor=CAMPO, bordercolor=BORDA,
                     lightcolor=DESTAQUE, darkcolor=DESTAQUE)  # fmt: skip
    estilo.configure("TMenubutton", background=PAINEL, foreground=TEXTO)
    # menus (botao direito e o menu de cima)
    for chave, valor in (("background", PAINEL), ("foreground", TEXTO), ("activeBackground", DESTAQUE),
                         ("activeForeground", TEXTO_ESCURO), ("font", F_TEXTO), ("relief", "flat"),
                         ("borderWidth", 1), ("activeBorderWidth", 0), ("tearOff", 0)):  # fmt: skip
        raiz.option_add(f"*Menu.{chave}", valor)
    raiz.option_add("*Listbox.background", PAINEL)
    raiz.option_add("*Listbox.foreground", TEXTO)
    raiz.option_add("*Listbox.selectBackground", SELECAO)
    raiz.option_add("*Listbox.font", F_TEXTO)
    raiz.option_add("*Text.background", CAMPO)
    raiz.option_add("*Text.foreground", TEXTO)
    raiz.option_add("*Text.insertBackground", TEXTO)
    raiz.option_add("*Entry.background", CAMPO)
    raiz.option_add("*Entry.foreground", TEXTO)
    raiz.option_add("*Entry.insertBackground", TEXTO)
    raiz.option_add("*Toplevel.background", FUNDO)
    # 1.18.1: versoes "de cartao" (fundo PAINEL) dos textos e caixas de marcar, usadas por virar_cartao
    estilo.configure("Cartao.TFrame", background=PAINEL)
    estilo.configure("Cartao.TNotebook", background=PAINEL, borderwidth=0, tabmargins=(0, 0, 0, 0))
    estilo.configure("Cartao.TLabel", background=PAINEL, foreground=TEXTO)
    estilo.configure("Cartao.Sec.TLabel", background=PAINEL, foreground=TEXTO_2, font=F_SECAO)
    for tipo in ("TCheckbutton", "TRadiobutton"):
        estilo.configure("Cartao." + tipo, background=PAINEL)
        estilo.map("Cartao." + tipo, background=[("active", PAINEL)])
    estilo.configure("Cartao.Editor.TCheckbutton", background=PAINEL, font=F_PEQUENA)
    estilo.configure("Cartao.Editor.TRadiobutton", background=PAINEL, font=F_PEQUENA)
    try:  # o que aparece depois dentro de um cartao (linhas novas de uma lista) ganha o fundo do cartao sozinho
        raiz.bind_all("<Map>", _ao_aparecer, add="+")
    except tk.TclError:
        pass


def _colorref(cor: str) -> int:
    """'#RRGGBB' -> o numero de cor do Windows (0x00BBGGRR)."""
    r, g, b = int(cor[1:3], 16), int(cor[3:5], 16), int(cor[5:7], 16)
    return (b << 16) | (g << 8) | r


def barra_de_titulo_escura(janela: tk.Misc):
    """Pinta a barra de titulo do Windows (a faixa de cima, com minimizar/maximizar/fechar) com as cores do
    Studio, no lugar do branco. Windows 11: cor exata do fundo; Windows 10: modo escuro do proprio Windows.
    Os botoes, arrastar e encaixar nas laterais continuam os do Windows. Em outro sistema, nao faz nada."""
    try:
        import ctypes

        janela.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(janela.winfo_id()) or janela.winfo_id()
        dwm = ctypes.windll.dwmapi

        def ligar(atributo: int, valor: int) -> bool:
            v = ctypes.c_int(valor)
            return dwm.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(v), ctypes.sizeof(v)) == 0

        if not ligar(20, 1):  # modo escuro (Windows 10 novo e 11)
            ligar(19, 1)  # Windows 10 antigo usava o numero 19
        ligar(35, _colorref(FUNDO))  # cor da barra (so Windows 11)
        ligar(36, _colorref(TEXTO))  # cor do titulo (so Windows 11)
    except Exception:
        pass


def rotulo(pai, texto="", estilo="texto", cor=None, fundo=None, **k) -> tk.Label:
    """Um texto ja no tema. estilo: texto | negrito | secundario | secao | subtitulo | titulo | titulo_2 | pequeno |
    numero (% e tempo, bem grande)."""
    fontes = {"texto": F_TEXTO, "negrito": F_TEXTO_NEGRITO, "secundario": F_TEXTO, "secao": F_SECAO,
              "subtitulo": F_SUBTITULO, "titulo": F_TITULO, "titulo_2": F_TITULO_2, "pequeno": F_PEQUENA,
              "numero": F_NUMERO, "passo": F_PASSO}  # fmt: skip
    padrao = TEXTO_2 if estilo in ("secundario", "secao", "pequeno") else TEXTO
    k.setdefault("anchor", "w")
    k.setdefault("justify", "left")
    return tk.Label(pai, text=texto, bg=fundo or FUNDO, fg=cor or padrao, font=fontes.get(estilo, F_TEXTO), **k)


def quadro(pai, fundo=None, **k) -> tk.Frame:
    return tk.Frame(pai, bg=fundo or FUNDO, **k)


# ------------------------------------------------------------------ cartoes (1.18.1, desenho "Grafite + Foco")
# virar_cartao(quadro) transforma um quadro ja montado (de uma janela antiga, com tudo no fundo da janela) num cartao:
# fundo PAINEL, borda fina e margem por dentro. O que estava com o fundo da janela (FUNDO) dentro dele passa para o
# fundo do cartao, e os textos/caixas de marcar do ttk trocam para o estilo "Cartao.*". O que aparecer depois dentro
# dele (linhas novas) e pintado quando aparece na tela (_ao_aparecer).
_ESTILOS_CARTAO = {"TLabel": "Cartao.TLabel", "Sec.TLabel": "Cartao.Sec.TLabel", "TFrame": "Cartao.TFrame",
                   "TCheckbutton": "Cartao.TCheckbutton", "TRadiobutton": "Cartao.TRadiobutton",
                   "Editor.TCheckbutton": "Cartao.Editor.TCheckbutton",
                   "Editor.TRadiobutton": "Cartao.Editor.TRadiobutton", "TNotebook": "Cartao.TNotebook"}  # fmt: skip
_CLASSES_COM_FUNDO = ("Frame", "Label", "Checkbutton", "Radiobutton", "Canvas", "Listbox", "Message")


def virar_cartao(quadro, padx=ESP_M + 4, pady=ESP_M + 4):
    try:
        quadro.configure(bg=PAINEL, highlightbackground=BORDA, highlightcolor=BORDA, highlightthickness=1)
        if quadro.winfo_class() == "Frame":
            quadro.configure(padx=padx, pady=pady)
    except tk.TclError:
        return quadro
    quadro._cartao = True
    _pintar_tudo(quadro)
    return quadro


def _pintar(w):
    """Um widget dentro de um cartao: fundo da janela -> fundo do cartao."""
    try:
        if isinstance(w, ttk.Widget):
            estilo = str(w.cget("style")) or w.winfo_class()
            if estilo in _ESTILOS_CARTAO:
                w.configure(style=_ESTILOS_CARTAO[estilo])
        elif w.winfo_class() in _CLASSES_COM_FUNDO and str(w.cget("bg")).upper() == FUNDO:
            w.configure(bg=PAINEL)
            if w.winfo_class() in ("Checkbutton", "Radiobutton", "Label"):
                if str(w.cget("activebackground")).upper() == FUNDO:
                    w.configure(activebackground=PAINEL)
    except (tk.TclError, AttributeError):
        pass


def _pintar_tudo(w):
    for f in w.winfo_children():
        if getattr(f, "_cartao", False):  # cartao dentro de cartao: ja cuida de si
            continue
        _pintar(f)
        _pintar_tudo(f)


def _ao_aparecer(evento):
    w = evento.widget
    if not isinstance(w, tk.Misc) or getattr(w, "_cartao", False):
        return
    pai = getattr(w, "master", None)
    while pai is not None:  # so o que esta dentro de um cartao (sobe ate achar um, ou ate a janela)
        if getattr(pai, "_cartao", False):
            _pintar(w)
            return
        pai = getattr(pai, "master", None)


def cartao(pai, **k) -> tk.Frame:
    """Painel com fundo um pouco mais claro e borda fina."""
    return tk.Frame(pai, bg=PAINEL, highlightbackground=BORDA, highlightthickness=1, **k)
