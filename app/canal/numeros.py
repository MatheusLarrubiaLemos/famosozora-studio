# OS NUMEROS DE CADA VIDEO em 3, 7 e 28 dias (views, views de quem ficou, tempo assistido, curtidas, inscritos), de onde o
# publico veio e a curva de retencao. Tudo do Analytics do YouTube, do jeito que ele manda. Cada janela e pedida uma vez
# so, depois de fechada: os numeros do YouTube demoram de 48 a 72 horas, por isso o Studio espera 3 dias.
# Fica em <pasta de trabalho>\canal\numeros.json, pelo codigo do video. Regra do YouTube: numero pode ficar guardado, mas
# pelo menos a cada 30 dias o Studio confirma que ainda tem a autorizacao (vencidos).
from datetime import UTC, date, datetime, timedelta

from canal import api
from canal.videos import dia_no_youtube, quando
from nucleo.comum import gravar_json, ler_json

ARQUIVO = "numeros.json"
JANELAS = (3, 7, 28)
ATRASO = 3  # dias ate o numero do YouTube ficar pronto
BASICAS = "views,engagedViews,estimatedMinutesWatched,averageViewDuration,averageViewPercentage"
COMPLETAS = BASICAS + ",likes,comments,shares,subscribersGained"
NOMES = {"views": "views", "engagedViews": "ficaram", "estimatedMinutesWatched": "minutos", "averageViewDuration": "media_s",
         "averageViewPercentage": "media_pct", "likes": "curtidas", "comments": "comentarios", "shares": "compartilhou",
         "subscribersGained": "inscritos"}  # fmt: skip
CURVA = "audienceWatchRatio,relativeRetentionPerformance"
CONFERIR_DIAS = 30


def ler() -> dict:
    """{"conferido_em", "videos": {codigo: {"no_ar", "janelas": {"3": {...}}, "origem": {...}, "curva": {...}}}}."""
    d = ler_json(api.pasta_dados() / ARQUIVO, None)
    d = d if isinstance(d, dict) else {}
    v = d.get("videos")
    return {"versao": 1, "conferido_em": str(d.get("conferido_em") or ""),
            "videos": {k: x for k, x in v.items() if isinstance(x, dict)} if isinstance(v, dict) else {}}  # fmt: skip


def gravar(dados: dict, no_disco: bool = True):
    api.pasta_dados().mkdir(parents=True, exist_ok=True)
    gravar_json(api.pasta_dados() / ARQUIVO, dados, no_disco)


def janelas_fechadas(no_ar: date, hoje: date) -> list:
    """As janelas que ja terminaram e ja tem numero: 3 dias = o dia em que saiu e os dois seguintes."""
    return [n for n in JANELAS if no_ar + timedelta(days=n - 1 + ATRASO) <= hoje]


def falta(video: dict, guardado: dict, hoje: date) -> list:
    """O que ainda precisa ser pedido deste video: ["3", "7", "28", "origem", "curva"]."""
    dia = dia_no_youtube(video.get("no_ar"))
    if not dia or video.get("situacao") == "private":
        return []
    fechadas = janelas_fechadas(dia, hoje)
    if not fechadas:
        return []
    out = [str(n) for n in fechadas if str(n) not in (guardado.get("janelas") or {})]
    maior = fechadas[-1]
    return out + [k for k in ("origem", "curva") if maior >= 7 and (guardado.get(k) or {}).get("dias", 0) < maior]


def _janela(codigo: str, inicio: date, fim: date) -> dict:
    """Os totais do video entre dois dias. {} = o YouTube nao tem nada (video quase sem views)."""
    for metricas in (COMPLETAS, BASICAS):
        try:
            linhas = api.numeros(metricas, inicio.isoformat(), fim.isoformat(), filtros=f"video=={codigo}")
        except api.ErroCanal as e:
            if e.codigo == 400 and metricas is COMPLETAS:
                continue  # o YouTube deixou de aceitar uma delas junto: as basicas bastam
            raise
        return {NOMES[k]: v for k, v in linhas[0].items() if k in NOMES and v is not None} if linhas else {}
    return {}


def buscar(video: dict, guardado: dict, hoje: date) -> dict:
    """Pede o que falta deste video e devolve o registro novo (o antigo nao e mexido)."""
    dia = dia_no_youtube(video["no_ar"])
    codigo, novo = video["codigo"], {
        **guardado,
        "no_ar": dia.isoformat(),
        "janelas": dict(guardado.get("janelas") or {}),
    }
    pedidos = falta(video, guardado, hoje)
    for n in (x for x in pedidos if x.isdigit()):
        novo["janelas"][n] = _janela(codigo, dia, dia + timedelta(days=int(n) - 1))
    if "origem" in pedidos or "curva" in pedidos:
        n = janelas_fechadas(dia, hoje)[-1]
        ini, fim = dia.isoformat(), (dia + timedelta(days=n - 1)).isoformat()
        if "origem" in pedidos:
            linhas = api.numeros("views", ini, fim, "insightTrafficSourceType", f"video=={codigo}", "-views")
            novo["origem"] = {"dias": n, "fontes": {str(x["insightTrafficSourceType"]): x["views"] for x in linhas}}
        if "curva" in pedidos:  # um video por pedido: e assim que o YouTube entrega
            linhas = api.numeros(CURVA, ini, fim, "elapsedVideoTimeRatio", f"video=={codigo}")
            novo["curva"] = {"dias": n, "pontos": [[x["elapsedVideoTimeRatio"], x["audienceWatchRatio"],
                                                    x.get("relativeRetentionPerformance")] for x in linhas]}  # fmt: skip
    return novo


def vencidos(agora: datetime | None = None) -> bool:
    """Faz mais de 30 dias que o YouTube confirmou a autorizacao? Entao os numeros guardados precisam sair."""
    d = ler()
    q = quando(d["conferido_em"])
    return bool(d["videos"]) and (q is None or (agora or datetime.now(UTC)) - q > timedelta(days=CONFERIR_DIAS))
