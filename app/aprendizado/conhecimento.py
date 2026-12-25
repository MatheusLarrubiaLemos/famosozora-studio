# JUNTA o que cada video de referencia ensinou (1.33.0), um conhecimento por formato. So contas, sem arquivo:
#   - precisa de 5 videos; todos de um canal so valem metade; cada canal pesa no maximo 40%;
#   - vale a mediana: um video fora da curva nao muda nada; se os videos discordam muito, nao se aprende;
#   - video antigo perde peso aos poucos (metade em 12 meses); nada passa da faixa do tecnicas.py;
#   - o que os numeros do proprio canal disserem vence o das referencias.
from datetime import datetime

from aprendizado import tecnicas

MINIMO = 5
TETO_DO_CANAL = 0.40
MEIA_VIDA_DIAS = 365.0
FOLGA = 0.15  # quanto o meio dos videos pode ficar fora da faixa (em partes dela) e ainda ensinar
DISCORDAM = 0.5  # metade do meio dos videos espalhada por mais que isto da faixa


def _idade(em: str, agora: datetime) -> float:
    try:
        return min(3650.0, max(0.0, (agora - datetime.fromisoformat(str(em))).total_seconds() / 86400))
    except (TypeError, ValueError):
        return MEIA_VIDA_DIAS


def pesos(videos: list, agora: datetime) -> list:
    """O peso de cada video: pela idade, e com o teto de cada canal (com 3 canais ou mais; com 2, metade cada um)."""
    brutos = [0.5 ** (_idade(v.get("em"), agora) / MEIA_VIDA_DIAS) for v in videos]
    por_canal = {}
    for v, p in zip(videos, brutos):
        por_canal[v.get("canal") or ""] = por_canal.get(v.get("canal") or "", 0.0) + p
    if len(por_canal) < 2:
        return brutos
    teto = max(TETO_DO_CANAL, 1 / len(por_canal))
    total, presos = dict(por_canal), set()
    while True:  # prende no teto quem passa dele, ate ninguem passar
        livres = sum(p for c, p in por_canal.items() if c not in presos)
        soma = livres / max(1e-9, 1 - teto * len(presos)) if livres else 1.0
        total = {c: teto * soma if c in presos else p for c, p in por_canal.items()}
        passam = {c for c, p in total.items() if c not in presos and p > teto * soma + 1e-9}
        if not passam or len(presos) + len(passam) >= len(por_canal):
            if passam:  # so com 2 canais: dividem por igual
                total = dict.fromkeys(por_canal, 1.0)
            break
        presos |= passam
    return [p * total[v.get("canal") or ""] / por_canal[v.get("canal") or ""] for v, p in zip(videos, brutos)]


def quantil(valores: list, pesos_: list, q: float) -> float:
    """O valor em que q do peso ficou para tras (q = 0,5: a mediana)."""
    pares = sorted(zip(valores, pesos_))
    alvo, soma = q * sum(pesos_), 0.0
    for v, p in pares:
        soma += p
        if soma >= alvo - 1e-12:
            return v
    return pares[-1][0]


def juntar(
    registros: list, agora: datetime | None = None, do_canal: dict | None = None, antes: dict | None = None
) -> dict:
    """{"short": [tecnicas], "longo": [...]}. registros = [{"id", "formato", "canal", "em", "tecnicas": {codigo: numero}}];
    do_canal = {(formato, tecnica): numero} quando o canal ja respondeu; antes = o conhecimento de antes (a situacao continua).
    """
    agora, unicos = agora or datetime.now(), {}
    for r in registros:
        unicos[r["id"]] = r  # o mesmo arquivo duas vezes conta uma
    out = {}
    for formato in (tecnicas.SHORT, tecnicas.LONGO):
        velhas = {x["tecnica"]: x for x in (antes or {}).get(formato) or []}
        lista = []
        for t in tecnicas.do_formato(formato):
            videos = [
                r for r in unicos.values() if r["formato"] == formato and _numero((r.get("tecnicas") or {}).get(t))
            ]
            meu = (do_canal or {}).get((formato, t))
            um = _uma(t, formato, videos, agora)
            if um is None and not _numero(meu):
                continue
            um = um or {
                "tecnica": t,
                "formato": formato,
                "faixa_vista": [meu, meu],
                "videos": 0,
                "canais": 0,
                "peso": 1.0,
                "origem": [],
            }
            if _numero(meu):
                um.update(valor=tecnicas.na_faixa(t, formato, meu), peso=1.0, origem=[*um["origem"], "canal"])
            velha = velhas.get(t) or {}
            mudou = velha.get("valor") != um["valor"]
            um["situacao"] = velha.get("situacao") or "candidata"
            um["mudou_em"] = agora.isoformat(timespec="seconds") if mudou else velha.get("mudou_em")
            lista.append(um)
        out[formato] = lista
    return out


def _numero(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def _uma(t: str, formato: str, videos: list, agora: datetime) -> dict | None:
    if len(videos) < MINIMO:
        return None
    vistos, p = [float(v["tecnicas"][t]) for v in videos], pesos(videos, agora)
    a, b = tecnicas.faixa(t, formato)
    folga = FOLGA * (b - a)
    dentro = sum(q for v, q in zip(vistos, p) if a - folga <= v <= b + folga)
    if not a - folga <= quantil(vistos, p, 0.5) <= b + folga or dentro < 0.6 * sum(p):
        return None  # a maioria faz outra coisa: prender na borda da faixa seria aprender o contrario do que eles fazem
    presos = [min(b, max(a, v)) for v in vistos]  # uma referencia maluca nao conta como discordancia maior que a faixa
    if quantil(presos, p, 0.75) - quantil(presos, p, 0.25) > DISCORDAM * (b - a):
        return None
    canais = {v.get("canal") for v in videos if v.get("canal")}
    return {"tecnica": t, "formato": formato, "valor": tecnicas.na_faixa(t, formato, quantil(vistos, p, 0.5)),
            "faixa_vista": [round(min(vistos), 3), round(max(vistos), 3)], "videos": len(videos), "canais": len(canais),
            "peso": 1.0 if len(canais) >= 2 else 0.5, "origem": ["referencias"]}  # fmt: skip
