# RETENCAO EM CIMA DOS TRECHOS: a curva do YouTube (100 pontos; 1 = todo mundo assistindo) ligada ao que estava passando:
# "aqui cairam 8 pontos: era a conversa sobre a conta de luz"; "aqui voltaram para ver de novo: a queda da ponte".
# A curva sempre desce um pouco: so conta o que sai do ritmo dela, e so se for gente bastante para nao ser acaso (com 60
# views, 3 pessoas saindo juntas nao querem dizer nada). Cada ponto cobre 1% do video: serve para achar a regiao, nao o
# quadro exato. E correlacao nao e causa: isto e pista para olhar, nao sentenca.
from bisect import bisect_right
from statistics import median

RITMO = 9  # pontos de cada lado para saber quanto a curva costuma descer ali
MINIMO = 0.02  # menos de 2% de quem estava assistindo nao e acontecimento
CERTEZA = 3.0  # quantas vezes o "balanco" esperado do acaso
POUCAS_VIEWS = 100  # com menos que isso, o Studio mostra a curva mas nao tira conclusao
MAXIMO = 6  # acontecimentos de cada tipo na tela
FIM = 2  # os ultimos pontos: na tela final a curva sempre despenca, e isso nao ensina nada
COMECO_S = 30.0  # o comeco tem conta propria: todo video perde gente ali


def aos(pontos: list, duracao: float, segundo: float) -> float | None:
    """Quanto do publico ainda assistia no segundo pedido (0.42 = 42%), entre os dois pontos vizinhos."""
    if not pontos or duracao <= 0 or segundo > duracao:
        return None
    r = segundo / duracao
    k = bisect_right([p[0] for p in pontos], r)
    if k == 0:
        return round(float(pontos[0][1]), 4)
    if k == len(pontos):
        return round(float(pontos[-1][1]), 4)
    (a, ya, *_), (b, yb, *_) = pontos[k - 1], pontos[k]
    return round(float(ya + (yb - ya) * (r - a) / (b - a)), 4)


def _ritmo(muda: list, i: int) -> float:
    """Quanto a curva costuma descer perto do ponto i. No comeco ela desce depressa e vai acalmando: por isso conta tambem
    o caminho entre os vizinhos dos dois lados (senao a descida normal do comeco pareceria uma queda)."""
    fim = len(muda) - FIM  # a despedida do final nao e ritmo de nada
    largo = [muda[j] for j in range(max(1, i - RITMO), min(fim, i + RITMO + 1)) if j != i]
    antes, depois = muda[max(1, i - 3) : i], muda[i + 1 : min(fim, i + 4)]
    caminho = (median(antes) + median(depois)) / 2 if antes and depois else 0.0
    return max(median(largo), caminho)


def _nao_e_acaso(a_mais: float, esperadas: float) -> bool:
    """Tanta gente a mais (ou a menos) que o esperado aconteceria por sorte? Pela raiz da contagem: com pouca gente a
    conta comum (desvio padrao) acharia queda em todo video pequeno."""
    if a_mais > 0:
        return (esperadas + a_mais) ** 0.5 - max(0.0, esperadas) ** 0.5 > CERTEZA / 2
    return -a_mais > CERTEZA * max(abs(esperadas), 1.0) ** 0.5


def acontecimentos(pontos: list, duracao: float, views: int, comeco: float | None = None) -> list:
    """[{"tipo": "queda"|"pico", "de", "ate" (segundos), "pontos" (% do publico), "pessoas"}], os maiores primeiro.
    comeco: os primeiros segundos que ficam de fora (padrao: 30, ou um decimo do video curto)."""
    y, n = [max(0.0, float(p[1])) for p in pontos], len(pontos)
    if n < 20 or views < POUCAS_VIEWS or duracao <= 0:
        return []
    fora = min(COMECO_S, duracao / 10) if comeco is None else comeco
    passo = duracao / n
    muda = [0.0] + [(y[i - 1] - y[i]) / y[i - 1] if y[i - 1] > 0.01 else 0.0 for i in range(1, n)]  # > 0 = saiu gente
    achados = []
    for i in range(1, n - FIM):
        if i * passo < fora:
            continue
        ritmo, gente = _ritmo(muda, i), max(1.0, views * y[i - 1])
        extra = muda[i] - ritmo
        if abs(extra) < MINIMO or not _nao_e_acaso(extra * gente, ritmo * gente):
            continue
        tipo, tamanho = "queda" if extra > 0 else "pico", 100 * abs(extra) * y[i - 1]
        ultimo = achados[-1] if achados else None
        if ultimo and ultimo["tipo"] == tipo and ultimo["ate"] == round(i * passo, 1):  # continua no ponto seguinte
            ultimo.update(ate=round((i + 1) * passo, 1), pontos=ultimo["pontos"] + tamanho)
        else:
            achados.append(
                {"tipo": tipo, "de": round(i * passo, 1), "ate": round((i + 1) * passo, 1), "pontos": tamanho}
            )
    for a in achados:
        a["pontos"] = round(a["pontos"], 1)
        a["pessoas"] = round(a["pontos"] / 100 * views)
    achados.sort(key=lambda a: -a["pontos"])
    return [a for tipo in ("queda", "pico") for a in [x for x in achados if x["tipo"] == tipo][:MAXIMO]]
