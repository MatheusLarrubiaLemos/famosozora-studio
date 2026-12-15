# Tema do FamosoZora Studio: TODAS as cores, fontes e estilos da interface ficam aqui.
# Para mudar o visual do programa inteiro, mude so este arquivo (paleta cinza + laranja, estilo Claude).
# Nenhum outro arquivo escreve cor ("#RRGGBB") nem fonte ("Segoe UI", n): usam os nomes daqui.
import tkinter as tk
from tkinter import ttk

# REGRA DAS CORES (1.13.0), para a tela falar sempre a mesma lingua:
#   LARANJA  = acao principal (o botao do proximo passo, a aba ativa, a barra de progresso)
#   VERDE    = deu certo / feito
#   VERMELHO = erro e excluir
#   AMARELO  = atencao (aviso de verdade). Nunca usar amarelo so para enfeitar.
# Todo texto precisa de contraste de pelo menos 4,5:1 com o fundo (o teste testes/test_1_13_0.py confere os pares
# de PARES_DE_CONTRASTE). BORDA e so para linhas e bordas: nunca e cor de texto.

# ------------------------------------------------------------------ cores
FUNDO = "#1F1E1D"  # fundo da janela
PAINEL = "#2B2A28"  # paineis, barra lateral, cartoes
BORDA = "#3A3936"  # bordas e linhas divisorias (NUNCA cor de texto)
CAMPO = "#171615"  # caixas de texto (um pouco mais escuro que o fundo)
TEXTO = "#ECEAE4"  # texto principal
TEXTO_2 = "#B8B4AB"  # texto secundario (dicas, legendas pequenas)
LARANJA = "#D97757"  # destaque: botao principal, aba ativa, barra de progresso (fundo)
LARANJA_TEXTO = "#E58C70"  # laranja para LETRA em cima do fundo escuro (o LARANJA puro fica com pouco contraste)
LARANJA_HOVER = "#E08A6D"  # laranja quando o mouse passa por cima
BOTAO = "#383633"  # botoes discretos
BOTAO_HOVER = "#46433F"  # botao discreto com o mouse em cima
LARANJA_ESCURO = "#4A3128"  # linha selecionada nas listas (laranja bem apagado)
VERDE = "#8CBF76"  # deu certo
VERMELHO = "#F38B86"  # erro (letra)
VERMELHO_FUNDO = "#A93A36"  # fundo do botao de excluir (letra branca em cima)
VERMELHO_FUNDO_HOVER = "#BF4540"
AMARELO = "#E0B050"  # atencao (sem ser erro)
INCERTO = "#5C4A1A"  # fundo da palavra que o Claude marcou como incerta
TEXTO_ESCURO = "#1F1E1D"  # texto em cima do laranja, do verde e do amarelo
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
               "duvida": "#E0B050", "fora_melhores": "#5B6E86", "manual": LARANJA}  # fmt: skip

# cores sugeridas para a legenda de cada pessoa (janela Pessoas). Sao cores do VIDEO, nao da tela.
FALANTES = ["#8CE6FF", "#FF96C8", "#96FF9B", "#FFB46E", "#C8A0FF", "#5AB4FF", "#FF6464"]
FALANTE_1, FALANTE_2, FALANTE_3, FALANTE_4, FALANTE_5, FALANTE_6, FALANTE_7 = FALANTES

# marcar a camera (interface/marcar_camera.py): o retangulo e o aviso em cima do quadro do video
CAMERA_CONTORNO = "#00E5FF"
CAMERA_AVISO = "#FFD400"

# ------------------------------------------------------------------ fontes (escala unica: use SO estas)
FONTE = "Segoe UI"
FONTE_MONO = "Consolas"
F_LOGO = (FONTE, 17, "bold")  # "FamosoZora" na barra lateral
F_TITULO = (FONTE, 18, "bold")  # titulo de cada tela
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
SUPERFICIES = (FUNDO, PAINEL, CAMPO, BOTAO, BORDA, LARANJA_ESCURO)
CORES_DE_LETRA = (TEXTO, TEXTO_2, LARANJA_TEXTO, VERDE, VERMELHO, AMARELO)
PARES_DE_CONTRASTE = (
    [(letra, fundo) for letra in CORES_DE_LETRA for fundo in SUPERFICIES]
    + [(TEXTO, BOTAO_HOVER), (TEXTO_2, BOTAO_HOVER), (TEXTO_ESCURO, LARANJA), (TEXTO_ESCURO, LARANJA_HOVER),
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
                     selectbackground=LARANJA_ESCURO, selectforeground=TEXTO, focuscolor=LARANJA)  # fmt: skip
    # botoes: "Passo" = acao principal (laranja); "Extra" = discreto; "Perigo" = excluir
    estilo.configure("TButton", background=BOTAO, foreground=TEXTO, borderwidth=1, focusthickness=0,
                     padding=(10, 6), relief="flat")  # fmt: skip
    estilo.map("TButton", background=[("pressed", BORDA), ("active", BOTAO_HOVER)], bordercolor=[("focus", LARANJA)])
    estilo.configure("Extra.TButton", font=F_TEXTO, padding=(10, 5), background=BOTAO, foreground=TEXTO,
                     bordercolor=BOTAO, lightcolor=BOTAO, darkcolor=BOTAO)  # fmt: skip
    estilo.map("Extra.TButton", background=[("pressed", BORDA), ("active", BOTAO_HOVER)],
               bordercolor=[("active", BOTAO_HOVER)], lightcolor=[("active", BOTAO_HOVER)],
               darkcolor=[("active", BOTAO_HOVER)])  # fmt: skip
    estilo.configure("Passo.TButton", font=F_MAIOR_NEGRITO, padding=(14, 9), background=LARANJA,
                     foreground=TEXTO_ESCURO, bordercolor=LARANJA, lightcolor=LARANJA, darkcolor=LARANJA)  # fmt: skip
    estilo.map(
        "Passo.TButton",
        lightcolor=[("active", LARANJA_HOVER)],
        darkcolor=[("active", LARANJA_HOVER)],
        bordercolor=[("active", LARANJA_HOVER)],
    )
    estilo.map("Passo.TButton", background=[("disabled", BORDA), ("pressed", LARANJA), ("active", LARANJA_HOVER)],
               foreground=[("disabled", TEXTO_2)])  # fmt: skip
    # editor de video e tela do Short (1.9.1): botoes e letras menores, para caber o video e a timeline
    estilo.configure("Editor.TButton", font=F_PEQUENA, padding=(6, 2), background=BOTAO, foreground=TEXTO,
                     borderwidth=1, focusthickness=0)  # fmt: skip
    estilo.map("Editor.TButton", background=[("pressed", BORDA), ("active", BOTAO_HOVER)],
               bordercolor=[("focus", LARANJA)])  # fmt: skip
    estilo.configure("EditorPasso.TButton", font=F_TEXTO_NEGRITO, padding=(10, 4), background=LARANJA,
                     foreground=TEXTO_ESCURO, borderwidth=0, focusthickness=0)  # fmt: skip
    estilo.map("EditorPasso.TButton", background=[("disabled", BORDA), ("pressed", LARANJA), ("active", LARANJA_HOVER)],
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
    estilo.map("Treeview", background=[("selected", LARANJA_ESCURO)], foreground=[("selected", TEXTO)])
    estilo.configure("Treeview.Heading", background=FUNDO, foreground=TEXTO_2, font=F_SECAO, relief="flat",
                     borderwidth=0, padding=(6, 6))  # fmt: skip
    estilo.map("Treeview.Heading", background=[("active", PAINEL)])
    estilo.configure("Cartoes.Treeview", rowheight=64, font=F_MAIOR)
    estilo.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])  # sem a borda branca do clam
    # abas internas (ex.: Legenda / Falantes / Audio no editor)
    estilo.configure("TNotebook", background=FUNDO, borderwidth=0, tabmargins=(0, 0, 0, 0))
    estilo.configure("TNotebook.Tab", background=PAINEL, foreground=TEXTO_2, font=F_TEXTO_NEGRITO,
                     padding=(16, 7), borderwidth=0)  # fmt: skip
    estilo.configure("TNotebook.Tab", bordercolor=FUNDO, lightcolor=PAINEL, darkcolor=PAINEL)
    estilo.map("TNotebook.Tab", background=[("selected", LARANJA), ("active", BOTAO_HOVER)],
               foreground=[("selected", TEXTO_ESCURO)], lightcolor=[("selected", LARANJA)],
               darkcolor=[("selected", LARANJA)])  # fmt: skip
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
    raiz.option_add("*TCombobox*Listbox.selectBackground", LARANJA)
    for tipo in ("TCheckbutton", "TRadiobutton"):
        estilo.configure(tipo, background=FUNDO, foreground=TEXTO, indicatorbackground=CAMPO,
                         indicatorforeground=TEXTO_ESCURO, upperbordercolor=BORDA, lowerbordercolor=BORDA)  # fmt: skip
    estilo.map(
        "TCheckbutton",
        background=[("active", FUNDO)],
        indicatorbackground=[("selected", LARANJA)],
        foreground=[("disabled", TEXTO_2)],
    )
    estilo.map("TRadiobutton", background=[("active", FUNDO)], indicatorbackground=[("selected", LARANJA)])
    # barras
    for tipo in ("TScrollbar", "Vertical.TScrollbar", "Horizontal.TScrollbar"):
        estilo.configure(tipo, background=BOTAO, troughcolor=FUNDO, bordercolor=FUNDO, lightcolor=BOTAO,
                         darkcolor=BOTAO, arrowcolor=TEXTO_2, gripcount=0, arrowsize=12)  # fmt: skip
        estilo.map(tipo, background=[("active", BOTAO_HOVER), ("disabled", FUNDO)])
    estilo.configure("Horizontal.TScale", background=LARANJA, troughcolor=CAMPO, bordercolor=BORDA,
                     lightcolor=LARANJA, darkcolor=LARANJA, sliderlength=18)  # fmt: skip
    estilo.map("Horizontal.TScale", background=[("active", LARANJA_HOVER)])
    estilo.configure("Horizontal.TProgressbar", background=LARANJA, troughcolor=CAMPO, bordercolor=BORDA,
                     lightcolor=LARANJA, darkcolor=LARANJA)  # fmt: skip
    estilo.configure("TMenubutton", background=PAINEL, foreground=TEXTO)
    # menus (botao direito e o menu de cima)
    for chave, valor in (("background", PAINEL), ("foreground", TEXTO), ("activeBackground", LARANJA),
                         ("activeForeground", TEXTO_ESCURO), ("font", F_TEXTO), ("relief", "flat"),
                         ("borderWidth", 1), ("activeBorderWidth", 0), ("tearOff", 0)):  # fmt: skip
        raiz.option_add(f"*Menu.{chave}", valor)
    raiz.option_add("*Listbox.background", PAINEL)
    raiz.option_add("*Listbox.foreground", TEXTO)
    raiz.option_add("*Listbox.selectBackground", LARANJA_ESCURO)
    raiz.option_add("*Listbox.font", F_TEXTO)
    raiz.option_add("*Text.background", CAMPO)
    raiz.option_add("*Text.foreground", TEXTO)
    raiz.option_add("*Text.insertBackground", TEXTO)
    raiz.option_add("*Entry.background", CAMPO)
    raiz.option_add("*Entry.foreground", TEXTO)
    raiz.option_add("*Entry.insertBackground", TEXTO)
    raiz.option_add("*Toplevel.background", FUNDO)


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
              "numero": F_NUMERO}  # fmt: skip
    padrao = TEXTO_2 if estilo in ("secundario", "secao", "pequeno") else TEXTO
    k.setdefault("anchor", "w")
    k.setdefault("justify", "left")
    return tk.Label(pai, text=texto, bg=fundo or FUNDO, fg=cor or padrao, font=fontes.get(estilo, F_TEXTO), **k)


def quadro(pai, fundo=None, **k) -> tk.Frame:
    return tk.Frame(pai, bg=fundo or FUNDO, **k)


def cartao(pai, **k) -> tk.Frame:
    """Painel com fundo um pouco mais claro e borda fina."""
    return tk.Frame(pai, bg=PAINEL, highlightbackground=BORDA, highlightthickness=1, **k)
