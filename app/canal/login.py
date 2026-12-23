# LOGIN DO CANAL: o Google pergunta ao dono, no navegador dele, se o Studio pode ler (e, se ele quiser, publicar). A senha
# e digitada na pagina do Google: o Studio nunca ve. Jeito oficial para programa de computador (OAuth 2.0): o Google
# devolve a resposta para um endereco que so existe neste PC (127.0.0.1), e so quem pediu consegue usar (PKCE).
# Duas coisas ficam no cofre.py: a "credencial" (o arquivo que o dono baixa do Google Cloud) e o "acesso" (a autorizacao).
import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from canal import cofre

ENTRAR = "https://accounts.google.com/o/oauth2/v2/auth"
TROCAR = "https://oauth2.googleapis.com/token"
SAIR = "https://oauth2.googleapis.com/revoke"
_BASE = "https://www.googleapis.com/auth/"
LER = (_BASE + "youtube.readonly", _BASE + "yt-analytics.readonly")
PUBLICAR = (_BASE + "youtube.force-ssl",)  # enviar, thumb, playlist e corrigir descricao: uma permissao so
CREDENCIAL, ACESSO = "credencial", "acesso"
ESPERAR = 300  # segundos para o dono terminar no navegador
FOLGA = 90  # renova o acesso quando falta menos que isto para vencer
_trava = threading.RLock()


class PrecisaEntrar(RuntimeError):
    """Falta ligar o canal, ou a autorizacao venceu: so o dono resolve, entrando de novo."""


class Cancelado(RuntimeError):
    pass


# --------------------------------------------------------------------------- a credencial (o arquivo do Google Cloud)


def guardar_credencial(arquivo) -> None:
    """Le o arquivo .json que o dono baixou do Google Cloud e guarda no cofre so o que precisa. Da ValueError com a
    explicacao se nao for o arquivo certo."""
    try:
        dados = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("Não consegui ler esse arquivo. Escolha o .json que o Google Cloud baixou.") from None
    if isinstance(dados, dict) and "web" in dados:
        raise ValueError("Essa credencial é do tipo “Aplicativo da Web”. Crie outra do tipo “App para computador”.")
    c = dados.get("installed") if isinstance(dados, dict) else None
    if not isinstance(c, dict) or not str(c.get("client_id") or "").endswith(".apps.googleusercontent.com"):
        raise ValueError("Esse arquivo não é a credencial do Google Cloud (tipo “App para computador”).")
    with _trava:
        velha = cofre.ler(CREDENCIAL) or {}
        cofre.guardar(CREDENCIAL, {"id": str(c["client_id"]), "chave": str(c.get("client_secret") or "")})
        if velha.get("id") not in (None, c["client_id"]):
            cofre.apagar(ACESSO)  # a autorizacao antiga era da outra credencial


def _credencial() -> dict:
    c = cofre.ler(CREDENCIAL)
    if not c or not c.get("id"):
        raise PrecisaEntrar("Falta a credencial do Google Cloud. O guia “LIGAR O CANAL” mostra como criar.")
    return c


# --------------------------------------------------------------------------- entrar


PAGINA = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>FamosoZora Studio</title>
<body style="font-family:Segoe UI,sans-serif;background:#1c1d20;color:#f2f2f2;display:grid;place-items:center;height:100vh;margin:0">
<div style="text-align:center"><h1>{titulo}</h1><p>{texto}</p></div></body></html>"""


class _Resposta(BaseHTTPRequestHandler):
    """A pagina de volta: so aceita a resposta do pedido que o Studio acabou de fazer (o "estado" sorteado)."""

    def do_GET(self):  # noqa: N802 (nome exigido pela biblioteca)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        um = {k: v[0] for k, v in q.items() if v}
        if not secrets.compare_digest(um.get("state", ""), self.server.estado) or not ("code" in um or "error" in um):
            return self._pagina(404, "Página errada", "Volte ao Studio e tente de novo.")
        self.server.resposta = um
        if "code" in um:
            return self._pagina(
                200, "Pronto!", "O Studio recebeu a autorização. Pode fechar esta aba e voltar para ele."
            )
        return self._pagina(200, "Não deu certo", "O Google não autorizou. Volte ao Studio para ver o motivo.")

    def _pagina(self, codigo: int, titulo: str, texto: str):
        corpo = PAGINA.format(titulo=titulo, texto=texto).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *_):
        pass  # o endereco leva o codigo de autorizacao: nunca vai para lugar nenhum


def _trocar(campos: dict) -> dict:
    """Fala com o endereco de autorizacao do Google. O erro nunca leva o que foi mandado."""
    from canal import api

    c = _credencial()
    campos = {"client_id": c["id"], **({"client_secret": c["chave"]} if c["chave"] else {}), **campos}
    return api.pedir("POST", TROCAR, formulario=campos)


def entrar(publicar: bool = False, abrir=None, esperar: float = ESPERAR, cancelar=lambda: False) -> dict:
    """Abre o navegador na pagina do Google e espera o dono decidir. publicar=True pede tambem a permissao de enviar.
    Devolve situacao(). Da PrecisaEntrar (com o motivo em portugues) se nao deu certo e Cancelado se o dono desistiu."""
    if abrir is None:
        import webbrowser

        abrir = webbrowser.open
    credencial = _credencial()
    prova = secrets.token_urlsafe(64)  # PKCE: sem esta frase, o codigo que volta nao serve para ninguem
    resumo = base64.urlsafe_b64encode(hashlib.sha256(prova.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    servidor = HTTPServer(("127.0.0.1", 0), _Resposta)
    try:
        servidor.estado, servidor.resposta, servidor.timeout = secrets.token_urlsafe(24), None, 0.5
        volta = f"http://127.0.0.1:{servidor.server_port}"
        pedir = LER + (PUBLICAR if publicar else ())
        abrir(ENTRAR + "?" + urllib.parse.urlencode({
            "client_id": credencial["id"], "redirect_uri": volta, "response_type": "code", "scope": " ".join(pedir),
            "code_challenge": resumo, "code_challenge_method": "S256", "state": servidor.estado,
            "access_type": "offline", "prompt": "consent"}))  # fmt: skip
        fim = time.monotonic() + esperar
        while servidor.resposta is None:
            servidor.handle_request()
            if cancelar():
                raise Cancelado("Você cancelou. O canal continua como estava.")
            if servidor.resposta is None and time.monotonic() > fim:
                raise PrecisaEntrar("O tempo acabou sem resposta do Google. Clique em Ligar o canal e tente de novo.")
        r = servidor.resposta
    finally:
        servidor.server_close()
    if "code" not in r:
        if r.get("error") == "access_denied":
            raise PrecisaEntrar("O Google disse que a permissão não foi dada. Se você escolheu “Cancelar”, é só tentar de "
                                "novo. Se apareceu “acesso bloqueado”, ponha o seu e-mail em Usuários de teste.")  # fmt: skip
        raise PrecisaEntrar(f"O Google não autorizou ({r.get('error')}).")
    novo = _trocar(
        {"grant_type": "authorization_code", "code": r["code"], "code_verifier": prova, "redirect_uri": volta}
    )
    escopos = str(novo.get("scope") or " ".join(pedir)).split()
    faltou = [e for e in LER if e not in escopos]
    if faltou or not novo.get("refresh_token"):
        raise PrecisaEntrar("Faltou marcar uma das permissões na página do Google. Tente de novo e marque todas."
                            if faltou else "O Google não mandou a autorização completa. Tente de novo.")  # fmt: skip
    with _trava:
        cofre.guardar(ACESSO, {"renovar": novo["refresh_token"], "acesso": novo["access_token"], "escopos": escopos,
                               "vence": time.time() + float(novo.get("expires_in") or 0), "desde": time.time()})  # fmt: skip
    return situacao()


# --------------------------------------------------------------------------- usar


def acesso(renovar: bool = False) -> str:
    """A chave que vai em cada pedido (vale uma hora; o Studio renova sozinho). renovar=True: a atual foi recusada."""
    with _trava:
        a = cofre.ler(ACESSO)
        if not a or not a.get("renovar"):
            raise PrecisaEntrar("O canal ainda não está ligado ao Studio.")
        if a.get("acesso") and not renovar and float(a.get("vence") or 0) - time.time() > FOLGA:
            return a["acesso"]
        from canal import api

        try:
            novo = _trocar({"grant_type": "refresh_token", "refresh_token": a["renovar"]})
        except api.ErroCanal as e:
            if e.motivo in ("invalid_grant", "invalid_client", "unauthorized_client"):
                a["problema"] = "O Google pediu para entrar de novo."
                cofre.guardar(ACESSO, {**a, "acesso": "", "vence": 0})
                raise PrecisaEntrar(
                    "O Google pediu para entrar de novo. Se isso acontece toda semana, o app está em modo de teste: "
                    "o passo 3 do guia LIGAR O CANAL mostra como acabar com isso."
                ) from None
            raise
        a.update(acesso=novo["access_token"], vence=time.time() + float(novo.get("expires_in") or 0))
        a["renovar"] = novo.get("refresh_token") or a["renovar"]
        if novo.get("scope"):
            a["escopos"] = str(novo["scope"]).split()
        a.pop("problema", None)
        cofre.guardar(ACESSO, a)
        return a["acesso"]


def situacao() -> dict:
    """Sem internet: {"credencial", "ligado", "pode_publicar", "desde", "problema"}. Nunca leva as chaves."""
    a = cofre.ler(ACESSO) or {}
    return {"credencial": bool((cofre.ler(CREDENCIAL) or {}).get("id")), "ligado": bool(a.get("renovar")),
            "pode_publicar": bool(a.get("renovar")) and all(e in (a.get("escopos") or []) for e in PUBLICAR),
            "desde": a.get("desde"), "problema": str(a.get("problema") or "")}  # fmt: skip


def sair() -> bool:
    """Desliga: pede ao Google para cancelar a autorizacao e apaga a daqui. False = o Google nao respondeu (a daqui foi
    apagada mesmo assim; da para tirar o acesso em myaccount.google.com/permissions)."""
    from canal import api

    with _trava:
        a = cofre.ler(ACESSO) or {}
        cofre.apagar(ACESSO)
    if not a.get("renovar"):
        return True
    try:
        api.pedir("POST", SAIR, formulario={"token": a["renovar"]})
        return True
    except (api.ErroCanal, OSError):
        return False
