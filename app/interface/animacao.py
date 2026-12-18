# Animacao dos paineis que abrem e fecham (o menu da esquerda, a lista de lives do editor...): um lugar so, para
# todos deslizarem do mesmo jeito.
#
# Por que assim: se a tela ao lado mudasse de tamanho a cada passo da animacao, o Windows teria que redesenhar
# tudo dela umas 15 vezes em 0,2 s, e nao da conta: sobram pedacos pretos e textos cortados. Entao, durante a
# animacao, a tela ao lado (o "vizinho") fica SOLTA por cima (place) com o tamanho fixo e so desliza junto com a
# borda do painel; mover e leve. O tamanho certo e acertado uma vez so (no comeco, ao fechar; no fim, ao abrir).
#
# Uso: deslizar(painel, de=220, para=58, vizinho=conteudo, ao_terminar=funcao)
#   painel  = Frame empacotado (pack) com pack_propagate(False): a largura dele e o que anima
#   vizinho = o que esta ao lado e ganha (ou perde) o espaco (empacotado com expand=True)
import time
import tkinter as tk

DURACAO_MS = 200  # quanto dura a animacao
QUADRO_MS = 12  # de quanto em quanto tempo desenha um passo (~80 por segundo, o que o PC der)
LIGADA = True  # False: abre e fecha na hora (sem deslizar)


def suave(t: float) -> float:
    """Comeca rapido e freia no fim (ease-out): t de 0 a 1 vira o quanto ja andou, de 0 a 1."""
    return 1 - (1 - t) ** 3


def animando(painel) -> bool:
    return getattr(painel, "_animacao", None) is not None


def _soltar(vizinho, largura: int):
    """Tira o vizinho do pack e poe solto (place) no mesmo lugar, com largura fixa. Devolve como repor no pack."""
    mestre = vizinho.nametowidget(vizinho.winfo_parent())
    irmaos = mestre.pack_slaves()
    k = irmaos.index(vizinho)
    info = {c: v for c, v in vizinho.pack_info().items() if c != "in"}
    if k > 0:
        info["after"] = irmaos[k - 1]
    elif len(irmaos) > 1:
        info["before"] = irmaos[1]
    x, y, altura = vizinho.winfo_x(), vizinho.winfo_y(), vizinho.winfo_height()
    vizinho.pack_forget()
    vizinho.place(x=x, y=y, width=largura, height=altura)
    vizinho.lift()
    return info, x


def parar(painel):
    """Se o painel esta animando, pula direto para o fim."""
    _terminar(painel)


def _terminar(painel):
    # a animacao fica guardada no proprio painel (e nao num dicionario pelo nome): o nome de um widget se repete
    # quando uma tela fecha e outra abre, e a animacao velha nao pode mexer na tela nova
    dados = getattr(painel, "_animacao", None)
    painel._animacao = None
    if not dados:
        return
    painel, vizinho = dados["painel"], dados["vizinho"]
    try:
        if dados.get("id"):
            painel.after_cancel(dados["id"])
    except tk.TclError:
        pass
    try:
        painel.configure(width=dados["para"])
        if vizinho is not None and dados.get("pack"):
            vizinho.place_forget()
            vizinho.pack(**dados["pack"])
    except tk.TclError:
        pass
    if dados.get("ao_terminar"):
        try:
            dados["ao_terminar"]()
        except tk.TclError:
            pass  # a tela fechou no meio da animacao: nao ha mais o que arrumar


def deslizar(painel, de: int, para: int, vizinho=None, ao_terminar=None, duracao_ms: int | None = None):
    """Anima a largura do painel de 'de' ate 'para' (o vizinho desliza junto). Sem tela ainda (janela nao
    desenhada), ou com a animacao desligada: vai direto para o fim."""
    _terminar(painel)  # uma animacao anterior do mesmo painel acaba na hora
    duracao = DURACAO_MS if duracao_ms is None else duracao_ms
    dados = {"painel": painel, "vizinho": vizinho, "para": int(para), "ao_terminar": ao_terminar}
    painel._animacao = dados
    try:
        visivel = painel.winfo_ismapped() and (vizinho is None or vizinho.winfo_ismapped())
    except tk.TclError:
        visivel = False
    if not LIGADA or duracao <= 0 or not visivel or de == para:
        _terminar(painel)
        return
    if vizinho is not None:
        try:
            largura_agora = vizinho.winfo_width()
            # fechando: o vizinho ja fica com o tamanho final (maior); abrindo: fica como esta e o fim acerta
            largura = largura_agora + max(0, int(de) - int(para))
            dados["pack"], dados["x0"] = _soltar(vizinho, largura)
        except (tk.TclError, ValueError):
            dados["pack"] = None
    inicio = time.monotonic()

    def passo():
        if painel._animacao is not dados:
            return
        t = min(1.0, (time.monotonic() - inicio) * 1000 / duracao)
        w = round(de + (para - de) * suave(t))
        try:
            painel.configure(width=w)
            if dados.get("pack"):
                vizinho.place_configure(x=dados["x0"] + (w - de))
            painel.update_idletasks()  # desenha este passo agora (sem acumular passos pela metade)
        except tk.TclError:
            painel._animacao = None  # a tela fechou no meio da animacao
            return
        if t >= 1.0:
            _terminar(painel)
            return
        dados["id"] = painel.after(QUADRO_MS, passo)

    passo()
