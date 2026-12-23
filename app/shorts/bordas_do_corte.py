# Onde o corte de um Short comeca e termina, so com conta (nada de Claude): comeca numa pausa, nunca no meio de uma
# palavra, com a situacao ja andando; tem pelo menos 3 s antes da virada; nunca corta uma risada no meio (vai ate o fim
# dela e mais um respiro de 0,5 a 1,2 s); e cabe no tamanho do Short. O que esta DENTRO do corte nao e mexido: a pausa
# que faz a graca fica.
from bisect import bisect_left, bisect_right

from autoedit import bordas
from autoedit.eventos import REACOES, na_janela
from shorts import duracao as tamanho
from shorts.material import Material

PREPARO_MINIMO = 3.0  # segundos antes da virada: menos que isso ninguem entende o que aconteceu
SOBRA = (0.5, 1.2)  # respiro depois da reacao
SILENCIO_NO_COMECO = 1.0  # mais que isso sem fala nem som no comeco do corte: comeca mais perto da acao
RESPIRO = 0.3  # quanto antes da primeira palavra o corte comeca
ESPERA_DA_REACAO = 1.5  # a risada que comeca ate isso depois do fim ainda e deste lance
SILENCIO_NO_FIM = 2.0  # depois da virada, mais que isso sem fala nem reacao e tempo morto: o corte acaba antes


def ajustar(inicio: float, fim: float, virada: float, mat: Material, cfg: dict) -> tuple:
    """(inicio, fim) do corte nas bordas certas. A virada fica sempre dentro."""
    ideal, limite = tamanho.limites_do_corte(cfg)
    ultimo = mat.fim or float("inf")
    a = bordas.inicio(min(max(0.0, inicio), max(0.0, virada - PREPARO_MINIMO)), mat.pausas)
    a = max(a, min(_comeco_da_acao(a, mat), max(0.0, virada - PREPARO_MINIMO)))
    # a reacao pode ir ate onde o corte ainda cabe comecando 3 s antes da virada
    b = min(ultimo, _fim_da_reacao(max(fim, virada), virada, virada - PREPARO_MINIMO + ideal, mat, ultimo))
    if b - a > ideal:
        a = _comecar_depois(a, b, virada, ideal, mat)
    if b - a > limite:  # nem comecando depois coube: termina na ultima pausa que cabe, sempre depois da virada
        b = max(virada + SOBRA[0], bordas.fim(a + limite - 1, mat.pausas))
        b = min(b, a + limite)
    return round(max(0.0, a), 2), round(b, 2)


def _comeco_da_acao(a: float, mat: Material) -> float:
    """O corte comeca em silencio? Vai para perto da primeira fala (ou do primeiro som) que vem depois."""
    k = bisect_left(mat.comecos, a)
    fala = mat.comecos[k] if k < len(mat.comecos) else float("inf")
    som = min((e["inicio"] for e in na_janela(mat.eventos, a, a + 30, REACOES)), default=float("inf"))
    primeiro = min(fala, som)
    return primeiro - RESPIRO if primeiro - a > SILENCIO_NO_COMECO and primeiro - a < 30 else a


def _fim_da_reacao(b: float, virada: float, limite: float, mat: Material, ultimo: float) -> float:
    """Vai ate o fim da frase da virada e da reacao que esta acontecendo (ou que comeca logo depois), mais o respiro. O
    respiro nunca entra na fala seguinte."""
    fim = max(bordas.fim(b, mat.pausas), _fim_da_frase(virada, mat))
    reagiu = 0.0
    for e in na_janela(mat.eventos, virada, limite, REACOES):  # em ordem: uma risada puxa a outra
        if e["inicio"] <= fim + ESPERA_DA_REACAO and e["fim"] <= limite:
            fim, reagiu = max(fim, float(e["fim"])), max(reagiu, float(e["fim"]))
    k = bisect_right(mat.comecos, fim) - 1  # a palavra dita durante a risada tambem termina
    while k >= 0 and mat.comecos[k] > fim - 3:
        if mat.palavras[k][0] < fim < mat.palavras[k][1]:
            fim = mat.palavras[k][1]
        k -= 1
    k = bisect_left(mat.comecos, fim)
    proxima = mat.comecos[k] if k < len(mat.comecos) else ultimo
    ouvido = max([reagiu, virada, *(f for _, f, _ in mat.palavras[max(0, k - 3) : k])])  # a ultima coisa que se ouve
    fim = min(fim, ouvido + SILENCIO_NO_FIM)
    sobra = SOBRA[1] if fim - ouvido < SOBRA[0] else SOBRA[0]  # ja ficou um respiro depois da fala: basta o minimo
    return max(fim, min(fim + sobra, proxima - 0.05))


def _fim_da_frase(t: float, mat: Material) -> float:
    """Onde acaba a frase que esta sendo dita em t (a proxima pausa, ate 8 s adiante). Ninguem falando em t: o proprio t."""
    aqui = mat.pausas.dentro(t + 0.05)
    if aqui and aqui[1] - aqui[0] >= bordas.PAUSA_BOA:
        return t
    for a, b in mat.pausas.lista[bisect_right(mat.pausas.inicios, t) :]:
        if a > t + bordas.ESTENDER_MAX:
            break
        if b - a >= bordas.PAUSA_BOA:
            return a
    return t


def _comecar_depois(a: float, b: float, virada: float, ideal: float, mat: Material) -> float:
    """Corte comprido: comeca numa frase mais para a frente, a primeira que faz ele caber (3 s antes da virada, pelo
    menos)."""
    ate = virada - PREPARO_MINIMO
    k0, k1 = bisect_left(mat.pausas.fins, max(a, b - ideal)), bisect_right(mat.pausas.inicios, ate)
    for x, y in mat.pausas.lista[k0:k1]:
        novo = max(x, y - RESPIRO)
        if y - x >= bordas.PAUSA_BOA and b - ideal <= novo <= ate:
            return novo
    return a
