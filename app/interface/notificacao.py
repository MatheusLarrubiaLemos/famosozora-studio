# Notificacoes discretas no canto de baixo da janela ("Short renderizado", "Agendado para 18/11 as 12:00").
# Aparecem por alguns segundos e somem sozinhas, sem travar a tela como as janelas de aviso.
# Desde a 1.13.0 os ultimos 30 avisos ficam guardados (so na memoria, somem ao fechar o Studio): o sino da barra
# lateral mostra quantos nao foram lidos e abre a lista (interface/janela_avisos.py).
import tkinter as tk
import weakref
from collections import deque
from datetime import datetime

from interface import tema

CORES = {"ok": tema.VERDE, "info": tema.DESTAQUE, "aviso": tema.AMARELO, "erro": tema.VERMELHO}
_abertas = weakref.WeakKeyDictionary()  # janela -> notificacoes visiveis (para empilhar uma em cima da outra)
MAXIMO_GUARDADO = 30
HISTORICO = deque(maxlen=MAXIMO_GUARDADO)  # [{texto, tipo, hora, lido}], o mais novo no fim
_OUVINTES = []  # funcoes chamadas quando a lista muda (o sino)


def guardar(texto: str, tipo: str = "ok", hora: datetime | None = None):
    """Guarda o aviso na lista do sino (os ultimos 30)."""
    HISTORICO.append({"texto": texto, "tipo": tipo if tipo in CORES else "info", "hora": hora or datetime.now(),
                      "lido": False})  # fmt: skip
    _avisar()


def nao_lidos() -> int:
    return sum(1 for a in HISTORICO if not a["lido"])


def tem_erro_nao_lido() -> bool:
    return any(a["tipo"] == "erro" and not a["lido"] for a in HISTORICO)


def marcar_lidos():
    """Abriu a lista: tudo vira lido (os erros tambem, porque agora voce viu)."""
    for a in HISTORICO:
        a["lido"] = True
    _avisar()


def limpar_historico():
    HISTORICO.clear()
    _avisar()


def ao_mudar(funcao):
    _OUVINTES.append(funcao)


def _avisar():
    for f in list(_OUVINTES):
        try:
            f()
        except tk.TclError:
            _OUVINTES.remove(f)  # a tela do sino ja fechou


def _existe(w) -> bool:
    try:
        return bool(w.winfo_exists())
    except tk.TclError:
        return False


def notificar(janela: tk.Misc, texto: str, tipo: str = "ok", segundos: float = 4.5):
    """Mostra uma notificacao no canto de baixo, a direita, da janela (a principal ou outra)."""
    guardar(texto, tipo)
    try:
        raiz = janela.winfo_toplevel()
    except tk.TclError:
        return None
    lista = _abertas.setdefault(raiz, [])
    caixa = tk.Frame(raiz, bg=tema.PAINEL, highlightbackground=CORES.get(tipo, tema.DESTAQUE), highlightthickness=1)
    tk.Frame(caixa, bg=CORES.get(tipo, tema.DESTAQUE), width=4).pack(side="left", fill="y")
    tk.Label(caixa, text=texto, bg=tema.PAINEL, fg=tema.TEXTO, font=tema.F_TEXTO, justify="left", anchor="w",
             wraplength=360, padx=12, pady=10).pack(side="left")  # fmt: skip
    fechar = tk.Label(caixa, text="✕", bg=tema.PAINEL, fg=tema.TEXTO_2, font=tema.F_PEQUENA, padx=8, cursor="hand2")
    fechar.pack(side="right", anchor="n", pady=4)
    lista.append(caixa)

    def arrumar():
        y = -16
        lista[:] = [c for c in lista if _existe(c)]
        for c in reversed(lista):
            c.update_idletasks()
            c.place(relx=1.0, rely=1.0, x=-16, y=y, anchor="se")
            c.lift()
            y -= c.winfo_reqheight() + 8

    def sumir(_evento=None):
        if caixa in lista:
            lista.remove(caixa)
        if _existe(caixa):
            caixa.destroy()
        if _existe(raiz):
            arrumar()

    fechar.bind("<Button-1>", sumir)
    arrumar()
    espera = raiz.after(int(segundos * 1000), sumir)

    def ao_fechar(_evento=None):  # a janela fechou antes: cancela o "sumir" agendado
        try:
            raiz.after_cancel(espera)
        except tk.TclError:
            pass

    caixa.bind("<Destroy>", ao_fechar, add="+")
    return caixa
