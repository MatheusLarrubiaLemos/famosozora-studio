# Balao de informacao (o "tooltip"): deixe o mouse PARADO em cima de um botao ou texto por uns 3 segundos e abre
# um balao explicando o que ele faz. Assim a tela fica limpa: as explicacoes nao ficam escritas o tempo todo.
# Uso:
#   dica(widget, "Toca o video (Espaco)")  -> balao num botao (o botao continua igual)
#   info(rotulo, "O que isso quer dizer")  -> balao num TEXTO; o texto fica sublinhado, para mostrar que tem balao
#   dica(widget, [("silencio", cor), ...]) -> balao com varias linhas, cada uma com a sua cor
# Chamar de novo no mesmo widget so troca o texto do balao. Ele some ao tirar o mouse ou clicar.
import tkinter as tk
from tkinter import font as tkfont

from interface import tema

ESPERA_MS = 3000  # quanto tempo o mouse fica parado ate o balao abrir (o dono pediu uns 3 s)
LARGURA = 360  # largura maxima do texto do balao (quebra a linha depois disso)


class _Dica:
    def __init__(self, widget, texto):
        self.widget, self.texto = widget, texto
        self.janela = None
        self._id = None
        widget.bind("<Enter>", self._agendar, add="+")
        widget.bind("<Motion>", self._agendar, add="+")  # o mouse mexeu: conta os 3 s de novo (tem que ficar parado)
        widget.bind("<Leave>", self._esconder, add="+")
        widget.bind("<ButtonPress>", self._esconder, add="+")

    def _agendar(self, _e=None):
        if self.janela is not None:
            return  # o balao ja esta aberto: mexer o mouse dentro do widget nao fecha
        self._cancelar()
        try:
            self._id = self.widget.after(ESPERA_MS, self._mostrar)
        except tk.TclError:
            self._id = None

    def _cancelar(self):
        if self._id:
            try:
                self.widget.after_cancel(self._id)
            except tk.TclError:
                pass
            self._id = None

    def linhas(self) -> list:
        """O texto do balao como [(texto, cor)]."""
        if isinstance(self.texto, str):
            return [(self.texto, tema.TEXTO)] if self.texto else []
        return [(t, cor or tema.TEXTO) for t, cor in (self.texto or [])]

    def _mostrar(self):
        self._id = None
        linhas = self.linhas()
        if self.janela or not linhas:
            return
        try:
            self.janela = tk.Toplevel(self.widget)
            self.janela.wm_overrideredirect(True)
            try:
                self.janela.attributes("-topmost", True)
            except tk.TclError:
                pass
            caixa = tk.Frame(self.janela, bg=tema.BALAO, highlightbackground=tema.BALAO_BORDA, highlightthickness=1)
            caixa.pack()
            for texto, cor in linhas:
                tk.Label(caixa, text=texto, bg=tema.BALAO, fg=cor, font=tema.F_TEXTO, justify="left", anchor="w",
                         wraplength=LARGURA).pack(fill="x", padx=10, pady=(4 if texto is linhas[0][0] else 0, 4))  # fmt: skip
            self.janela.update_idletasks()
            # embaixo do widget; se nao cabe na tela, em cima (e nunca para fora pela direita)
            largura, altura = self.janela.winfo_reqwidth(), self.janela.winfo_reqheight()
            x = min(self.widget.winfo_pointerx() + 12, self.widget.winfo_screenwidth() - largura - 8)
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            if y + altura > self.widget.winfo_screenheight() - 8:
                y = self.widget.winfo_rooty() - altura - 6
            self.janela.wm_geometry(f"+{max(0, x)}+{max(0, y)}")
        except tk.TclError:
            self.janela = None

    def _esconder(self, _e=None):
        self._cancelar()
        if self.janela is not None:
            try:
                self.janela.destroy()
            except tk.TclError:
                pass
            self.janela = None


def dica(widget, texto):
    """Liga o balao no widget (ou troca o texto dele) e devolve o proprio widget (para usar em cadeia).
    texto: uma frase, ou uma lista de (frase, cor) para um balao com varias linhas coloridas."""
    atual = getattr(widget, "_balao", None)
    if atual is None:
        widget._balao = _Dica(widget, texto)
    else:
        atual.texto = texto
    widget.texto_da_dica = texto if isinstance(texto, str) else "\n".join(t for t, _ in texto)  # (os testes leem)
    return widget


def info(rotulo, texto):
    """Balao num texto (tk.Label): o texto fica sublinhado, que e o sinal de "pare o mouse aqui para saber mais".
    Texto vazio tira o sublinhado (nao tem nada para mostrar)."""
    dica(rotulo, texto)
    try:
        f = tkfont.Font(font=rotulo.cget("font"))
        f.configure(underline=bool(texto))
        rotulo._fonte_sublinhada = f  # (guarda a fonte: o Tk perde ela se ninguem segurar)
        rotulo.configure(font=f)
    except tk.TclError:
        pass
    return rotulo
