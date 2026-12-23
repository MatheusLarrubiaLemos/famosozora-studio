# RETENCAO EM CIMA DOS TRECHOS: a curva do YouTube (100 pontos; 1 = todo mundo assistindo) ligada ao que estava passando:
# "aqui cairam 8 pontos: era a conversa sobre a conta de luz"; "aqui voltaram para ver de novo: a queda da ponte".
# A curva sempre desce um pouco: so conta o que sai do ritmo dela, e so se for gente bastante para nao ser acaso (com 60
# views, 3 pessoas saindo juntas nao querem dizer nada). Tres coisas diferentes: QUEDA (sairam e nao voltaram), PULO (a
# curva afunda e volta: pularam aquele pedaco) e PICO (sobe e volta ao normal: reviram, ou foram direto para la).
# Cada ponto cobre 1% do video: serve para achar a regiao, nao o quadro exato. E correlacao nao e causa: isto e pista para
# olhar, nao sentenca.
from bisect import bisect_right
from math import ceil
from statistics import fmean, median

RITMO = 9  # pontos de cada lado para saber quanto a curva costuma descer ali
TIPOS = ("queda", "pulo", "pico")
MINIMO = 0.025  # menos de 2,5% de quem estava assistindo nao e acontecimento
CERTEZA = 3.0  # quantas vezes o "balanco" esperado do acaso
POUCAS_VIEWS = 100  # com menos que isso, o Studio mostra a curva mas nao tira conclusao
MAXIMO = 5  # acontecimentos de cada tipo na tela (os maiores)
FIM = 2  # os ultimos pontos: na tela final a curva sempre despenca, e isso nao ensina nada
COMECO_S = 30.0  # o comeco tem conta propria: todo video perde gente ali
ACALMA = 15  # ate este ponto (15% do video) a descida normal ainda esta acalmando


def da_curva(registro: dict) -> tuple:
    """(os 100 pontos, quantas views entraram neles) do registro de um video (numeros.json)."""
    curva = (registro or {}).get("curva") or {}
    janela = ((registro or {}).get("janelas") or {}).get(str(curva.get("dias"))) or {}
    return curva.get("pontos") or [], int(janela.get("views") or 0)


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
    """Quanto a curva costuma descer perto do ponto i: a media dos vizinhos sem os extremos (uma queda sozinha nao mexe
    nela). No comeco ela desce depressa e vai acalmando: ali vale tambem o meio do caminho entre os vizinhos dos dois lados
    (senao a descida normal do comeco pareceria uma queda)."""
    fim = len(muda) - FIM  # a despedida do final nao e ritmo de nada
    perto = sorted(muda[j] for j in range(max(1, i - RITMO), min(fim, i + RITMO + 1)) if j != i)
    fora = len(perto) // 6
    normal = fmean(perto[fora : len(perto) - fora])
    antes, depois = muda[max(1, i - 3) : i], muda[i + 1 : min(fim, i + 4)]
    if i > ACALMA or not antes or not depois:
        return normal
    return max(normal, (median(antes) + median(depois)) / 2)


def _nao_e_acaso(a_mais: float, esperadas: float, certeza: float = CERTEZA) -> bool:
    """Tanta gente a mais (ou a menos) que o esperado aconteceria por sorte? Pela raiz da contagem: com pouca gente a
    conta comum (desvio padrao) acharia queda em todo video pequeno."""
    if a_mais > 0:
        return (esperadas + a_mais) ** 0.5 - max(0.0, esperadas) ** 0.5 > certeza / 2
    return -a_mais > certeza * max(abs(esperadas), 1.0) ** 0.5


def _sentido(antes: float, agora: float, ritmo: float, views: int) -> int:
    """1 = saiu gente demais neste ponto, -1 = entrou, 0 = o de sempre (ou pouca gente para dizer)."""
    if antes <= 0.01:
        return 0
    a_mais, gente = (antes - agora) / antes - ritmo, max(1.0, views * antes)
    if abs(a_mais) < MINIMO or not _nao_e_acaso(a_mais * gente, ritmo * gente):
        return 0
    if a_mais > 0:
        return 1
    return -1 if agora > antes else 0  # descer mais devagar nao e subir


def _volta(y: list, normal: list, ritmo: list, i: int, ultimo: int, views: int) -> int | None:
    """O ponto em que a curva volta para perto do normal (metade do caminho ou mais, e com gente bastante para nao ser
    acaso), ou None. i = onde ela saiu do normal; normal[0] e o ponto i."""
    lado = 1 if normal[ultimo - i] > y[ultimo] else -1
    falta = [lado * (certo - y[i + k]) for k, certo in enumerate(normal)]  # a que distancia do normal ela esta
    tamanho, sairiam, n = falta[ultimo - i], 0.0, len(normal)
    for k in range(ultimo + 1, i + n):
        sairiam += views * y[ultimo] * ritmo[k]
        if falta[k - i] > tamanho / 2 or not _nao_e_acaso(-lado * (tamanho - falta[k - i]) * views, sairiam):
            continue
        if lado > 0 and y[k] <= min(y[ultimo:k]):  # a curva nao subiu: ninguem voltou, so parou de sair tanta gente
            continue
        while k + 1 < i + n and falta[k - i] > 0 and falta[k - i] - falta[k + 1 - i] > tamanho / 10:
            k += 1  # ainda esta voltando: vai ate onde ela para
        return k
    return None


def acontecimentos(pontos: list, duracao: float, views: int, comeco: float | None = None) -> list:
    """[{"tipo": "queda"|"pulo"|"pico", "de", "ate" (segundos), "pontos" (% do publico), "pessoas"}], na ordem do video.
    comeco: os primeiros segundos que ficam de fora (padrao: 30, ou um decimo do video curto)."""
    y, n = [max(0.0, float(p[1])) for p in pontos], len(pontos)
    if n < 20 or views < POUCAS_VIEWS or duracao <= 0:
        return []
    fora, passo, fim = min(COMECO_S, duracao / 10) if comeco is None else comeco, duracao / n, n - FIM
    muda = [0.0] + [(y[i - 1] - y[i]) / y[i - 1] if y[i - 1] > 0.01 else 0.0 for i in range(1, n)]  # > 0 = saiu gente
    ritmo = [0.0] + [_ritmo(muda, i) for i in range(1, n)]
    achados, i = [], max(1, ceil(fora / passo - 0.001))
    while i < fim:
        lado = _sentido(y[i - 1], y[i], ritmo[i], views)
        if not lado:
            i += 1
            continue
        normal, ultimo = [y[i - 1] * (1 - ritmo[i])], i  # normal = como a curva estaria se nada tivesse acontecido
        while ultimo + 1 < fim and _sentido(y[ultimo], y[ultimo + 1], ritmo[ultimo + 1], views) == lado:
            ultimo += 1  # continua no ponto seguinte: e o mesmo acontecimento
            normal.append(normal[-1] * (1 - ritmo[ultimo]))
        for k in range(ultimo + 1, min(fim, ultimo + 1 + RITMO)):
            normal.append(normal[-1] * (1 - ritmo[k]))
        volta, tamanho = _volta(y, normal, ritmo, i, ultimo, views), abs(normal[ultimo - i] - y[ultimo])
        ate, tipo = volta or ultimo + 1, "pico" if lado < 0 else "pulo" if volta else "queda"
        achados.append({"tipo": tipo, "de": round(i * passo, 1), "ate": round(ate * passo, 1), "pontos": 100 * tamanho})
        if volta:  # a volta nao e outro acontecimento, a nao ser que passe do normal
            passou = lado * (normal[volta - i] - y[volta]) <= 0
            y[volta - 1] = normal[volta - 1 - i] if passou else y[volta] / (1 - ritmo[volta])
        i = ate
    for a in achados:
        a["pontos"] = round(a["pontos"], 1)
        a["pessoas"] = round(a["pontos"] / 100 * views)
    maiores = sorted(achados, key=lambda a: -a["pontos"])
    ficam = [a for tipo in TIPOS for a in [x for x in maiores if x["tipo"] == tipo][:MAXIMO]]
    return sorted(ficam, key=lambda a: a["de"])
