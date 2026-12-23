# BORDAS DOS MOMENTOS (1.20.0, Fase 5): toda borda de momento (comeco e fim) vai para uma fronteira de palavra ou
# silencio, nunca no meio de uma palavra ou frase. Se nao houver pausa a ate 1 s, o momento ESTENDE ate a pausa
# mais perto (comeca antes / termina depois), no maximo ESTENDER_MAX segundos; mais longe que isso, vai so ate o
# comeco (ou o fim) da palavra.
# Usado nos melhores momentos de serie (momentos_v2) e nas bordas "fora dos melhores" do Auto-Edit antigo
# (pedido_edicao.montar_plano). Busca binaria nas pausas: nada de laco "cada borda contra todas as palavras".
from bisect import bisect_left, bisect_right

JANELA = 1.0  # procura uma pausa a ate 1 s da borda
PAUSA_BOA = 0.15  # pausa menor que isso e palavra emendada (so serve se nao tiver outra)
RESPIRO = 0.3  # a borda fica ate 0,3 s antes da 1a palavra (comeco) ou depois da ultima (fim)
ESTENDER_MAX = 8.0  # sem pausa perto: estende ate isso procurando uma
LONGE = 0.05  # borda que ja esta numa pausa fica pelo menos isso longe da palavra
PARA_DENTRO_MAX = 4.0  # borda empurrada por uma zona proibida: procura a pausa ate isso para dentro do momento


class Pausas:
    """As pausas entre palavras (inicio, fim), em ordem, prontas para a busca binaria."""

    def __init__(self, palavras):
        out, fim_ant = [], 0.0
        self.palavras = sorted((float(i), float(f)) for i, f in palavras or [])
        self.comecos = [i for i, _ in self.palavras]
        for i, f in self.palavras:
            if i > fim_ant:
                out.append((fim_ant, i))
            fim_ant = max(fim_ant, f)
        out.append((fim_ant, 1e9))
        self.lista = out
        self.inicios = [a for a, _ in out]
        self.fins = [b for _, b in out]

    def perto(self, t: float, janela: float) -> list:
        """As pausas que encostam em [t - janela, t + janela]."""
        k = bisect_left(self.fins, t - janela)
        fim = bisect_right(self.inicios, t + janela)
        return self.lista[k:fim]

    def dentro(self, t: float):
        """A pausa que contem t (ou None: t esta no meio de uma palavra)."""
        k = bisect_right(self.inicios, t) - 1
        if 0 <= k < len(self.lista) and self.lista[k][0] <= t <= self.lista[k][1]:
            return self.lista[k]
        return None

    def antes(self, t: float):
        """A ultima pausa boa que comeca antes de t."""
        k = bisect_right(self.inicios, t) - 1
        while k >= 0:
            a, b = self.lista[k]
            if b - a >= PAUSA_BOA:
                return a, b
            k -= 1
        return None

    def depois(self, t: float):
        """A primeira pausa boa que termina depois de t."""
        k = bisect_left(self.fins, t)
        while k < len(self.lista):
            a, b = self.lista[k]
            if b - a >= PAUSA_BOA:
                return a, b
            k += 1
        return None


def _palavra(pausas: Pausas, t: float):
    """A palavra (inicio, fim) em que t cai, ou None."""
    k = bisect_right(pausas.comecos, t) - 1
    while k >= 0 and k > bisect_right(pausas.comecos, t) - 4:  # palavras sobrepostas: olha as 3 de antes
        i, f = pausas.palavras[k]
        if i < t < f:
            return i, f
        k -= 1
    return None


def _melhor(pausas: list, t: float):
    def chave(p):
        a, b = p
        dist = 0.0 if a <= t <= b else min(abs(t - a), abs(t - b))
        return (b - a < PAUSA_BOA, dist)

    return min(pausas, key=chave) if pausas else None


def _no_comeco(p) -> float:
    """Ponto de comeco dentro da pausa p: ate RESPIRO antes da palavra que vem depois."""
    a, b = p
    return max(a, b - RESPIRO)


def _no_fim(p) -> float:
    """Ponto de fim dentro da pausa p: ate RESPIRO depois da palavra que acabou."""
    a, b = p
    return min(b, a + RESPIRO)


def inicio(t: float, pausas: Pausas, janela: float = JANELA) -> float:
    """O comeco do momento numa fronteira: a pausa mais perto (ate 'janela'); sem pausa, comeca ANTES."""
    p = pausas.dentro(t)
    if p and p[1] - p[0] >= PAUSA_BOA:  # ja esta numa pausa: fica (o setup sem fala e jogo), longe da palavra
        return min(max(t, p[0] + LONGE), p[1] - LONGE)
    p = _melhor(pausas.perto(t, janela), t)
    if p is None or p[1] - p[0] < PAUSA_BOA:
        p = pausas.antes(t)
        if p is None or t - p[1] > ESTENDER_MAX:  # fala sem pausa por muito tempo: so o comeco da palavra
            w = _palavra(pausas, t)
            return w[0] if w else t
    # pausa longa DEPOIS de t: fica no comeco dela (ir para perto da proxima fala comeria segundos de jogo)
    return max(0.0, min(_no_comeco(p), max(t, p[0] + LONGE)))


def fim(t: float, pausas: Pausas, janela: float = JANELA) -> float:
    """O fim do momento numa fronteira: a pausa mais perto (ate 'janela'); sem pausa, termina DEPOIS."""
    p = pausas.dentro(t)
    if p and p[1] - p[0] >= PAUSA_BOA:  # ja esta numa pausa: fica (a reacao pode ser sem fala), longe da palavra
        return max(min(t, p[1] - LONGE), p[0] + LONGE)
    p = _melhor(pausas.perto(t, janela), t)
    if p is None or p[1] - p[0] < PAUSA_BOA:
        p = pausas.depois(t)
        if p is None or p[0] - t > ESTENDER_MAX:  # fala sem pausa por muito tempo: so o fim da palavra
            w = _palavra(pausas, t)
            return w[1] if w else t
    # pausa longa ANTES de t: fica no fim dela (voltar para perto da fala anterior comeria a reacao)
    return max(_no_fim(p), min(t, p[1] - LONGE))


def ajustar(a: float, b: float, pausas: Pausas, duracao: float | None = None) -> tuple:
    """(comeco, fim) do momento nas fronteiras. Comeco no 0 e fim no fim do video ficam onde estao."""
    na = a if a <= 0.05 else inicio(a, pausas)
    nb = b if duracao is not None and b >= duracao - 0.05 else fim(b, pausas)
    if duracao is not None:
        nb = min(nb, duracao)
    return (na, nb) if nb > na else (a, b)


def para_dentro(a: float, b: float, pausas: Pausas, comeco: bool = True, fim_: bool = True,
                maximo: float = PARA_DENTRO_MAX) -> tuple:  # fmt: skip
    """1.21.0: as pontas que uma zona proibida empurrou, levadas para uma pausa (sem pausa perto, para a ponta da
    palavra) sempre para DENTRO do momento: voltar seria entrar na zona. comeco / fim_ = quais pontas mexer; maximo = ate quantos segundos procurar a pausa."""
    na, nb = a, b
    if comeco:
        p = pausas.dentro(a)
        if p is None or p[1] - p[0] < PAUSA_BOA:
            p = pausas.depois(a)
        if p and p[0] - a <= maximo:
            na = max(a, min(p[0] + LONGE, p[1] - LONGE))
        else:
            na = (_palavra(pausas, a) or (a, a))[1]
    if fim_:
        p = pausas.dentro(b)
        if p is None or p[1] - p[0] < PAUSA_BOA:
            p = pausas.antes(b)
        if p and b - p[1] <= maximo:
            nb = min(b, max(p[1] - LONGE, p[0] + LONGE))
        else:
            nb = (_palavra(pausas, b) or (b, b))[0]
    return (na, nb) if nb > na else (a, b)


def divisa(fim_a: float, comeco_b: float, pausas: Pausas) -> float:
    """1.21.0: onde um momento acaba e o vizinho comeca quando, ao procurar uma pausa, as bordas dos dois se cruzaram:
    no maior vao entre palavras perto de onde eles se encontravam (nada fica pela metade nem toca duas vezes)."""
    x, y = min(fim_a, comeco_b) - JANELA, max(fim_a, comeco_b) + JANELA
    meio = (x + y) / 2
    vaos = [(max(p[0], x), min(p[1], y)) for p in pausas.perto(meio, (y - x) / 2)]
    vaos = [v for v in vaos if v[1] > v[0]]
    if not vaos:  # palavras coladas uma na outra: na ponta de uma delas
        return (_palavra(pausas, meio) or (meio, meio))[1]
    a, b = max(vaos, key=lambda v: (min(v[1] - v[0], RESPIRO), -abs((v[0] + v[1]) / 2 - meio)))
    return (a + b) / 2


def na_ponta(t: float, pausas: Pausas, sentido: float) -> float:
    """Se t caiu no meio de uma palavra, vai para o fim dela (sentido > 0) ou para o comeco (sentido < 0)."""
    w = _palavra(pausas, t)
    return t if w is None else w[1] if sentido > 0 else w[0]


def corta_palavra(t: float, palavras) -> bool:
    """t cai no meio de alguma palavra? (para os testes e o checklist)"""
    return any(float(i) + 0.02 < t < float(f) - 0.02 for i, f in palavras)
