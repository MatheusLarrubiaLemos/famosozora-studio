# OS VIDEOS DO CANAL: a lista inteira pela playlist de envios (como o YouTube recomenda; a busca gasta outra cota e
# esquece video), com titulo, data em que foi ao ar, duracao, formato (Short, longo ou live) e situacao.
# Fica em <pasta de trabalho>\canal\videos.json. O titulo e a descricao vieram da API: pela regra do YouTube, valem no
# maximo 30 dias sem renovar (limpar_vencidos apaga).
import re
from datetime import UTC, date, datetime, timedelta

from canal import api
from nucleo.comum import gravar_json, ler_json

ARQUIVO = "videos.json"
PARTES = "snippet,contentDetails,statistics,status,liveStreamingDetails,fileDetails"
SHORT_MAX_S = 180
FORMATOS = {"SHORTS": "short", "LIVE_STREAM": "live", "VIDEO_ON_DEMAND": "longo"}  # como o Analytics chama cada um
VALE_DIAS = 30
_DURACAO = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")


def segundos(iso8601) -> int:
    """ "PT1H2M3S" -> 3723."""
    achado = _DURACAO.fullmatch(str(iso8601 or ""))
    if not achado:
        return 0
    d, h, m, s = (int(x or 0) for x in achado.groups())
    return ((d * 24 + h) * 60 + m) * 60 + s


def quando(texto) -> datetime | None:
    try:
        return datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except ValueError:
        return None


def dia_no_youtube(texto) -> date | None:
    """O dia do video para o Analytics, que conta os dias no horario da California (UTC-8, sem o horario de verao)."""
    q = quando(texto)
    return (q.astimezone(UTC) - timedelta(hours=8)).date() if q else None


def _de_pe(v: dict) -> bool | None:
    """O video enviado e vertical? None = o YouTube nao diz mais (arquivo antigo)."""
    fluxos = (v.get("fileDetails") or {}).get("videoStreams") or []
    try:
        largura, altura = int(fluxos[0]["widthPixels"]), int(fluxos[0]["heightPixels"])
    except (IndexError, KeyError, TypeError, ValueError):
        return None
    if fluxos[0].get("rotation") in ("clockwise", "counterClockwise"):
        largura, altura = altura, largura
    return altura >= largura


def formato(v: dict, do_youtube: str = "", do_studio: str = "") -> str:
    """short, longo ou live. Vale primeiro o que o proprio YouTube diz (Analytics); depois a transmissao, o tamanho da
    imagem e, por fim, o que o Studio publicou."""
    if do_youtube in FORMATOS:
        return FORMATOS[do_youtube]
    if v.get("liveStreamingDetails"):
        return "live"
    curto = segundos((v.get("contentDetails") or {}).get("duration")) <= SHORT_MAX_S
    de_pe = _de_pe(v)
    if curto and (de_pe or (de_pe is None and do_studio == "short")):
        return "short"
    return "longo"


def _numero(estatisticas: dict, chave: str) -> int | None:
    """None = o YouTube nao mandou (o dono pode esconder as curtidas, por exemplo)."""
    valor = str(estatisticas.get(chave) or "")
    return int(valor) if valor.isdigit() else None


def _limpo(v: dict, no_ar: str, tipo: str) -> dict:
    s, e, st = v.get("snippet") or {}, v.get("statistics") or {}, v.get("status") or {}
    c = v.get("contentDetails") or {}
    return {"codigo": v["id"], "titulo": str(s.get("title") or ""), "descricao": str(s.get("description") or ""),
            "tags": list(s.get("tags") or []), "no_ar": no_ar, "duracao": segundos(c.get("duration")), "formato": tipo,
            "situacao": str(st.get("privacyStatus") or ""), "vai_ao_ar": str(st.get("publishAt") or ""),
            "capa": str(((s.get("thumbnails") or {}).get("medium") or {}).get("url") or ""),
            "capa_propria": bool(c.get("hasCustomThumbnail")), "views": _numero(e, "viewCount"),
            "curtidas": _numero(e, "likeCount"), "comentarios": _numero(e, "commentCount")}  # fmt: skip


def _tipos_do_youtube(hoje: date) -> dict:
    """{codigo: "SHORTS"...} dos 200 mais vistos, num pedido so. Sem isso, o Studio decide pela imagem."""
    try:
        linhas = api.numeros(
            "views", "2019-01-01", hoje.isoformat(), "video,creatorContentType", ordem="-views", maximo=200
        )
    except api.ErroCanal:
        return {}  # canal sem numeros ainda, ou relatorio que o YouTube mudou: nao e motivo para parar
    return {str(x.get("video")): str(x.get("creatorContentType")) for x in linhas}


def _do_studio() -> dict:
    """{codigo: "short"/"longo"} do que o proprio Studio agendou."""
    from publicacao import fila
    from publicacao.relacionado import codigo_do_video

    return {codigo_do_video(i.get("link")): str(i.get("tipo") or "") for i in fila.itens() if i.get("link")}


def canal_do_dono() -> dict:
    """{"codigo", "nome", "inscritos", "envios" (a playlist com tudo)} de quem entrou."""
    itens = api.chamar("GET", api.YOUTUBE + "channels", {"part": "snippet,contentDetails,statistics", "mine": "true"})
    c = (itens.get("items") or [None])[0]
    if not c:
        raise api.ErroCanal(api.EXPLICA["youtubeSignupRequired"], motivo="youtubeSignupRequired")
    inscritos = str((c.get("statistics") or {}).get("subscriberCount") or "")
    return {"codigo": c["id"], "nome": str((c.get("snippet") or {}).get("title") or ""),
            "inscritos": int(inscritos) if inscritos.isdigit() else None,
            "envios": str(((c.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads") or "")}  # fmt: skip


def detalhes(codigos: list, partes: str = PARTES) -> list:
    """Os videos com estes codigos, de 50 em 50 (como o YouTube os devolve)."""
    saida = []
    for k in range(0, len(codigos), 50):
        r = api.chamar("GET", api.YOUTUBE + "videos", {"part": partes, "id": ",".join(codigos[k : k + 50])})
        saida += r.get("items") or []
    return saida


def atualizar(avisar=print, hoje: date | None = None) -> dict:
    """Le a lista inteira de novo e grava. Devolve o conteudo do videos.json."""
    hoje = hoje or date.today()
    canal = canal_do_dono()
    avisar(f"Canal: {canal['nome']}")
    no_ar = {}
    for i in api.paginas(
        api.YOUTUBE + "playlistItems", {"part": "contentDetails", "playlistId": canal["envios"], "maxResults": 50}
    ):
        c = i.get("contentDetails") or {}
        if c.get("videoId"):
            no_ar[c["videoId"]] = str(c.get("videoPublishedAt") or "")
    tipos, studio = _tipos_do_youtube(hoje), _do_studio()
    videos = []
    for v in detalhes(list(no_ar)):
        if (v.get("snippet") or {}).get("liveBroadcastContent") in ("live", "upcoming"):
            continue  # a live ainda vai acontecer (ou esta acontecendo): nao tem numero para comparar
        publicado = no_ar.get(v["id"]) or str((v.get("snippet") or {}).get("publishedAt") or "")
        videos.append(_limpo(v, publicado, formato(v, tipos.get(v["id"], ""), studio.get(v["id"], ""))))
    videos.sort(key=lambda v: v["no_ar"], reverse=True)
    dados = {
        "versao": 1,
        "atualizado_em": datetime.now(UTC).isoformat(timespec="seconds"),
        "canal": canal,
        "videos": videos,
    }
    api.pasta_dados().mkdir(parents=True, exist_ok=True)
    gravar_json(api.pasta_dados() / ARQUIVO, dados)
    por_tipo = {t: sum(v["formato"] == t for v in videos) for t in ("short", "longo", "live")}
    avisar(f"{len(videos)} vídeos: {por_tipo['short']} Shorts, {por_tipo['longo']} longos e {por_tipo['live']} lives.")
    return dados


def guardados() -> dict:
    """O videos.json, ou um vazio. Nunca da erro."""
    d = ler_json(api.pasta_dados() / ARQUIVO, None)
    d = d if isinstance(d, dict) and isinstance(d.get("videos"), list) else {}
    return {"atualizado_em": str(d.get("atualizado_em") or ""), "canal": d.get("canal") or {},
            "videos": [v for v in d.get("videos") or [] if isinstance(v, dict) and v.get("codigo")]}  # fmt: skip


def _videos_do_arquivo(_arq) -> list:
    return guardados()["videos"]


def fora_da_fila(itens: list) -> list:
    """Os Shorts e videos longos do canal (no ar ou agendados no YouTube) que a fila deste Studio nao tem: postados na mao, por
    outro computador, ou tirados da fila depois. No formato dos itens da fila, para a semana e os dias livres contarem com eles."""
    from nucleo.etapas import lido
    from publicacao.horario import em_brasilia
    from publicacao.relacionado import codigo_do_video

    def dia(texto):
        try:
            return em_brasilia(texto).date()
        except (TypeError, ValueError):
            return None

    codigos, iguais = set(), set()
    for i in itens:
        if i.get("status") == "erro":
            continue
        if i.get("link"):
            codigos.add(codigo_do_video(i["link"]))
        iguais.add((i.get("tipo"), str(i.get("titulo") or "").casefold(), dia(i.get("horario"))))  # ainda sem link: enviando
    out = []
    for v in lido(api.pasta_dados() / ARQUIVO, _videos_do_arquivo, []) or []:
        agendado, tipo = v.get("situacao") == "private", v.get("formato")
        quando_sai = v.get("vai_ao_ar") if agendado else v.get("no_ar") if v.get("situacao") == "public" else ""
        d = dia(quando_sai) if quando_sai else None  # privado sem data e nao listado nao contam como postado
        if not d or tipo not in ("short", "longo") or v["codigo"] in codigos:
            continue
        titulo = str(v.get("titulo") or "")
        if (tipo, titulo.casefold(), d) not in iguais:
            out.append({"tipo": tipo, "titulo": titulo, "horario": em_brasilia(quando_sai).isoformat(timespec="seconds"),
                        "status": "agendado" if agendado else "publicado", "do_canal": True})  # fmt: skip
    return out


def limpar_vencidos(agora: datetime | None = None) -> bool:
    """Regra do YouTube: titulo e descricao que vieram da API ficam no maximo 30 dias sem renovar. Os numeros ficam."""
    arq = api.pasta_dados() / ARQUIVO
    q = quando(guardados()["atualizado_em"])
    if not arq.exists() or (q and (agora or datetime.now(UTC)) - q <= timedelta(days=VALE_DIAS)):
        return False
    arq.unlink(missing_ok=True)
    return True
