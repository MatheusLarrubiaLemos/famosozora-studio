# AS CHAMADAS DO YOUTUBE: um lugar so para falar com o Google. Poe a autorizacao em cada pedido, tenta de novo quando o
# problema e passageiro, conta a cota do dia e traduz os erros para portugues simples.
# Os enderecos e os campos foram conferidos no documento de descoberta oficial do Google (revisao de 21/12/2026).
# A autorizacao NUNCA aparece num erro, na tela ou no studio.log.
import http.client
import json
import random
import re
import time
import urllib.error
import urllib.parse
from datetime import UTC, datetime, timedelta

from nucleo import comum
from nucleo.comum import gravar_json, ler_json
from nucleo.trava import trava

YOUTUBE = "https://youtube.googleapis.com/youtube/v3/"
ENVIO = "https://youtube.googleapis.com/upload/youtube/v3/"
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
RELATORIOS = "https://youtubereporting.googleapis.com/v1/"
TENTATIVAS = 4
PASSAGEIROS = ("rateLimitExceeded", "userRateLimitExceeded", "backendError", "internalError", "processingFailure",
               "RESOURCE_EXHAUSTED", "UNAVAILABLE")  # fmt: skip
COTA_DO_DIA = 10_000  # o padrao de um projeto novo
ENVIOS_POR_DIA = 100  # o envio de video tem uma conta propria (nao gasta da outra)
# quanto cada pedido gasta (o que nao esta aqui gasta 1); as chamadas de numeros (Analytics) tem outra conta
CUSTOS = {("POST", "thumbnails/set"): 50, ("POST", "playlistItems"): 50, ("PUT", "videos"): 50,
          ("POST", "playlists"): 50, ("POST", "captions"): 400, ("GET", "liveChat/messages"): 5}  # fmt: skip
_dormir = time.sleep  # os testes trocam

EXPLICA = {
    "quotaExceeded": "A cota de hoje da API do YouTube acabou. Ela volta de madrugada (meia-noite no horário da Califórnia).",
    "dailyLimitExceeded": "A cota de hoje da API do YouTube acabou. Ela volta de madrugada (meia-noite no horário da Califórnia).",
    "uploadLimitExceeded": "O canal chegou ao limite de vídeos enviados por dia. Tente de novo amanhã.",
    "youtubeSignupRequired": "Essa conta do Google não tem canal no YouTube. Entre com a conta do canal.",
    "accessNotConfigured": "Falta ligar esta API no seu projeto do Google Cloud. O guia LIGAR O CANAL mostra onde (passo 2).",
    "SERVICE_DISABLED": "Falta ligar esta API no seu projeto do Google Cloud. O guia LIGAR O CANAL mostra onde (passo 2).",
    "invalidPublishAt": "O YouTube não aceitou a data. Escolha um horário daqui para a frente.",
    "invalidTitle": "O YouTube não aceitou o título (vazio, comprido demais ou com < ou >).",
    "invalidDescription": "O YouTube não aceitou a descrição (comprida demais ou com < ou >).",
    "invalidTags": "O YouTube não aceitou as tags (juntas elas passam de 500 letras).",
    "videoNotFound": "O YouTube não achou esse vídeo no canal.",
    "playlistNotFound": "O YouTube não achou essa playlist no canal.",
    "duplicate": "O YouTube diz que esse vídeo já está no canal.",
    "invalidImage": "O YouTube não aceitou a imagem da thumb (use .jpg ou .png, de até 50 MB).",
    "uploadTooLarge": "O arquivo é grande demais para o YouTube.",
}  # fmt: skip


class ErroCanal(RuntimeError):
    """O pedido nao deu certo. codigo: HTTP (0 = sem internet). motivo: o nome do erro no Google."""

    def __init__(self, texto: str, codigo: int = 0, motivo: str = ""):
        super().__init__(texto)
        self.codigo, self.motivo = codigo, motivo


# --------------------------------------------------------------------------- a cota do dia


def _dia_da_cota() -> str:
    """A cota vira a meia-noite da California. (UTC-8 o ano todo: no verao de la erra 1 hora, e e so uma conta para a tela.)"""
    return (datetime.now(UTC) - timedelta(hours=8)).date().isoformat()


def pasta_dados():
    """<pasta de trabalho>\\canal: os numeros do canal deste dono (nunca as chaves, que ficam no cofre.py)."""
    return comum.PASTA_CANAL / "canal"


def cota() -> dict:
    """{"dia", "usou" (das 10.000), "envios" (dos 100)}: o que o Studio gastou hoje."""
    c = ler_json(pasta_dados() / "cota.json", {}) or {}
    c = c if isinstance(c, dict) and c.get("dia") == _dia_da_cota() else {"dia": _dia_da_cota(), "usou": 0}
    return {"envios": 0, **c}


def _gastar(metodo: str, url: str, recusado: bool = False):
    """Pedido recusado gasta 1 (o Google cobra pelo menos isso)."""
    if not url.startswith(YOUTUBE) and not url.startswith(ENVIO):
        return
    recurso = url.split("/v3/", 1)[1].split("?")[0].strip("/")
    try:
        with trava(pasta_dados() / "cota.trava", esperar=2):  # o envio e o chat rodam em processos diferentes
            c = cota()
            if recusado:
                c["usou"] += 1
            elif (metodo, recurso) == ("POST", "videos"):
                c["envios"] += 1
            else:
                c["usou"] += CUSTOS.get((metodo, recurso), 1)
            gravar_json(pasta_dados() / "cota.json", c, no_disco=False)
    except OSError:
        pass  # e so uma conta para a tela


# --------------------------------------------------------------------------- pedir


def abrir(metodo: str, url: str, dados: bytes | None = None, cabecalhos: dict | None = None, tempo: int = 60) -> tuple:
    """(codigo, cabecalhos, corpo). Resposta de erro do Google tambem volta assim; so falta de internet da ErroCanal."""
    try:
        with comum.abrir_url(url, tempo, cabecalhos, dados, metodo) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        with e:
            return e.code, e.headers, e.read()
    except (OSError, ValueError) as e:  # (ValueError: cabecalho estragado; o erro do Python mostraria a autorizacao)
        raise ErroCanal(
            f"Não consegui falar com o Google ({type(e).__name__}). Confira a internet e tente de novo."
        ) from None
    except http.client.HTTPException:  # depois do OSError: conexao que caiu e dos dois tipos, e vale como sem internet
        raise ErroCanal("A resposta do Google chegou cortada. Tente de novo.", 502) from None


def _motivo(corpo: bytes) -> tuple:
    """(nome do erro, frase do Google) da resposta. A frase sai sem numeros compridos (o do seu projeto, por exemplo)."""
    try:
        e = json.loads(corpo.decode("utf-8"))["error"]
    except (ValueError, KeyError, TypeError):
        return "", ""
    if isinstance(e, str):  # o endereco de login responde {"error": "invalid_grant", ...}
        return e, ""
    if not isinstance(e, dict):
        return "", ""
    detalhes = [d.get("reason") for d in e.get("details") or [] if isinstance(d, dict) and d.get("reason")]
    razoes = [d.get("reason") for d in e.get("errors") or [] if isinstance(d, dict) and d.get("reason")]
    frase = re.sub(r"<[^>]+>|https?://\S+|\d{6,}", "", str(e.get("message") or "")).strip()
    return str((detalhes or razoes or [e.get("status") or ""])[0]), frase[:200]


def erro_de(codigo: int, corpo: bytes) -> ErroCanal:
    """O erro do Google em portugues simples."""
    motivo, frase = _motivo(corpo)
    texto = EXPLICA.get(motivo) or f"O YouTube recusou o pedido (erro {codigo}{': ' + motivo if motivo else ''})." + (
        f" {frase}" if frase else ""
    )
    return ErroCanal(texto, codigo, motivo)


def passageiro(erro: ErroCanal) -> bool:
    """Vale a pena tentar de novo daqui a pouco?"""
    return erro.codigo in (0, 429, 500, 502, 503, 504) or erro.motivo in PASSAGEIROS


def pedir(metodo: str, url: str, params: dict | None = None, formulario: dict | None = None, corpo=None,
          cabecalhos: dict | None = None, tentativas: int = TENTATIVAS, bruto: bool = False, quero: str = "",
          tempo: int = 60):  # fmt: skip
    """Um pedido, com novas tentativas quando o problema e passageiro. Devolve o JSON da resposta (bruto=True: os bytes;
    quero="Location": so esse cabecalho). formulario: campos do login; corpo: um dicionario, que vai como JSON, ou bytes (uma
    imagem), com o Content-Type nos cabecalhos."""
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    cabecalhos, dados = dict(cabecalhos or {}), None
    if formulario is not None:
        dados = urllib.parse.urlencode(formulario).encode("ascii")
        cabecalhos["Content-Type"] = "application/x-www-form-urlencoded"
    elif isinstance(corpo, bytes):
        dados = corpo
    elif corpo is not None:
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        cabecalhos["Content-Type"] = "application/json; charset=utf-8"
    elif metodo != "GET":
        dados = b""
    for k in range(1, tentativas + 1):
        try:
            codigo, cab, resposta = abrir(metodo, url, dados, cabecalhos, tempo)
        except ErroCanal:
            if k == tentativas:
                raise
            _dormir(2**k)
            continue
        if codigo < 300:
            _gastar(metodo, url)
            if bruto or quero:
                return str(cab.get(quero) or "") if quero else resposta
            try:
                return json.loads(resposta.decode("utf-8")) if resposta.strip() else {}
            except ValueError:
                raise ErroCanal("O Google respondeu de um jeito que o Studio não entendeu.", codigo) from None
        _gastar(metodo, url, recusado=True)
        erro = erro_de(codigo, resposta)
        if not passageiro(erro) or k == tentativas:
            raise erro
        try:
            pausa = min(60.0, float(cab.get("Retry-After") or 0))
        except ValueError:
            pausa = 0.0
        _dormir(max(pausa, 2 ** (k - 1) + random.random()))
    raise ErroCanal("Não consegui falar com o Google.")  # (nunca chega aqui: o laco sempre devolve ou da erro)


def chamar(metodo: str, url: str, params: dict | None = None, corpo=None, bruto: bool = False, cabecalhos=None, **como):
    """Um pedido em nome do canal (como: tentativas, quero e tempo do pedir). Autorizacao vencida: renova e tenta mais uma
    vez."""
    from canal import login

    for renovar in (False, True):
        chave = login.acesso(renovar)
        try:
            return pedir(metodo, url, params, corpo=corpo, bruto=bruto, **como,
                         cabecalhos={**(cabecalhos or {}), "Authorization": f"Bearer {chave}"})  # fmt: skip
        except ErroCanal as e:
            if e.codigo == 401 and not renovar:
                continue
            if e.codigo == 401 or e.motivo in ("insufficientPermissions", "ACCESS_TOKEN_SCOPE_INSUFFICIENT"):
                raise login.PrecisaEntrar("O Studio não tem permissão para isso no canal. Entre de novo em Canal > "
                                          "Ligar o canal e marque todas as permissões.") from None  # fmt: skip
            raise


def paginas(url: str, params: dict, chave: str = "items", maximo: int = 200):
    """Percorre todas as paginas de uma lista do YouTube (maximo: trava contra lista sem fim)."""
    params = dict(params)
    for _ in range(maximo):
        r = chamar("GET", url, params)
        yield from r.get(chave) or []
        if not r.get("nextPageToken"):
            return
        params["pageToken"] = r["nextPageToken"]


def numeros(metricas: str, inicio: str, fim: str, dimensoes: str | None = None, filtros: str | None = None,
            ordem: str | None = None, maximo: int | None = None) -> list:  # fmt: skip
    """Um relatorio do Analytics, como lista de dicionarios {coluna: valor}."""
    r = chamar("GET", ANALYTICS, {"ids": "channel==MINE", "metrics": metricas, "startDate": inicio, "endDate": fim,
                                  "dimensions": dimensoes, "filters": filtros, "sort": ordem, "maxResults": maximo})  # fmt: skip
    nomes = [c["name"] for c in r.get("columnHeaders") or []]
    return [dict(zip(nomes, linha)) for linha in r.get("rows") or []]
