# GOOGLE DE MENTIRA: um servidor neste PC que responde como o Google responde ao Studio (login, videos, numeros, relatorio
# de cliques e envio), para testar a ligacao com o canal sem internet e sem conta. Os formatos sao os do documento de
# descoberta oficial. Tudo o que chega fica em `pedidos`, para os testes conferirem o que o Studio mandou de verdade.
import base64
import hashlib
import json
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SEGREDO, RENOVAR = "chave-secreta-do-app", "autorizacao-que-renova"  # nunca podem aparecer na tela nem no registro
JOBS = "channel_reach_basic_a1"


def video(codigo, titulo="Um vídeo", no_ar="2026-12-01T15:00:00Z", segundos=40, largura=1080, altura=1920, privado=False,
          sair="", **extra) -> dict:  # fmt: skip
    """Um video como a API devolve (videos.list), mais `videoPublishedAt` (que vem da playlist de envios)."""
    v = {"id": codigo, "snippet": {"title": titulo, "description": "", "tags": ["jogo"], "publishedAt": no_ar, "categoryId": "20",
                                   "liveBroadcastContent": "none", "thumbnails": {"medium": {"url": "https://i.ytimg.com/x.jpg"}}},
         "contentDetails": {"duration": f"PT{segundos // 60}M{segundos % 60}S", "hasCustomThumbnail": False},
         "statistics": {"viewCount": "100", "likeCount": "9", "commentCount": "1"},
         "status": {"privacyStatus": "private" if privado else "public", "uploadStatus": "processed", "embeddable": True,
                    "license": "youtube", "publicStatsViewable": True, "selfDeclaredMadeForKids": False},
         "fileDetails": {"videoStreams": [{"widthPixels": largura, "heightPixels": altura}]},
         "processingDetails": {"processingStatus": "succeeded"}, "publicado": "" if privado else no_ar}  # fmt: skip
    if sair:
        v["status"]["publishAt"] = sair
    for parte, campos in extra.items():
        v[parte] = {**v.get(parte, {}), **campos}
    return v


class GoogleDeMentira:
    def __init__(self):
        self.videos, self.relatorios, self.pedidos, self.numeros = {}, [], [], {}
        self.tipos, self.trabalhos, self.playlists = {}, [], {"Shorts": "PLshorts"}
        self.falhas = []  # [(parte do caminho, codigo, corpo)]: a proxima resposta desse caminho sai assim, uma vez
        self.vale, self.renovacoes, self.desafio, self.escopos = 0, 0, "", ""
        self.cancelada, self.envios, self.thumbs, self.nas_playlists = False, {}, {}, []
        self.playlists_novas, self.legendas = {}, []
        self.live, self.chat = None, []  # chat: uma lista de mensagens por leitura; depois da ultima, a live acabou
        self.parar_envio_em = None  # bytes: a conexao cai quando o envio passa daqui (uma vez)
        self.perder_a_resposta, self.sobe_como = False, ""  # a ultima resposta se perde; o YouTube deixa visivel sozinho
        meu = self

        class Pedido(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _atender(self):
                caminho = urllib.parse.urlsplit(self.path)
                q = {k: v[0] for k, v in urllib.parse.parse_qs(caminho.query, keep_blank_values=True).items()}
                corpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                meu.pedidos.append((self.command, caminho.path, q, corpo, dict(self.headers)))
                codigo, cabecalhos, resposta = meu.responder(self.command, caminho.path, q, corpo, self.headers)
                if codigo is None:  # a internet caiu no meio
                    self.close_connection = True
                    self.connection.close()
                    return
                dados = resposta if isinstance(resposta, bytes) else json.dumps(resposta).encode("utf-8")
                self.send_response(codigo)
                for k, v in {
                    "Content-Type": "application/json",
                    "Content-Length": str(len(dados)),
                    **cabecalhos,
                }.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(dados)

            do_GET = do_POST = do_PUT = do_DELETE = _atender  # noqa: N815 (nomes exigidos pela biblioteca)

            def log_message(self, *_):
                pass

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Pedido)
        self.servidor.daemon_threads = True
        self.raiz = f"http://127.0.0.1:{self.servidor.server_port}"
        threading.Thread(target=lambda: self.servidor.serve_forever(0.02), daemon=True).start()

    def ligar(self, monkeypatch):
        """Faz o Studio falar com este servidor no lugar do Google."""
        from canal import api, login

        monkeypatch.setattr(api, "YOUTUBE", self.raiz + "/youtube/v3/")
        monkeypatch.setattr(api, "ENVIO", self.raiz + "/upload/youtube/v3/")
        monkeypatch.setattr(api, "ANALYTICS", self.raiz + "/v2/reports")
        monkeypatch.setattr(api, "RELATORIOS", self.raiz + "/v1/")
        monkeypatch.setattr(api, "_dormir", lambda _s: None)
        for nome, caminho in (("ENTRAR", "/auth"), ("TROCAR", "/trocar"), ("SAIR", "/sair")):
            monkeypatch.setattr(login, nome, self.raiz + caminho)

    def fechar(self):
        self.servidor.shutdown()
        self.servidor.server_close()

    # ---------------------------------------------------------------- o navegador do dono
    def navegador(self, resposta="sim", escopos=None):
        """Uma funcao no lugar do webbrowser.open: o dono abre a pagina do Google e responde."""

        def abrir(url):
            q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
            self.pedidos.append(("ABRIU", urllib.parse.urlsplit(url).path, q, b"", {}))
            self.desafio, self.escopos = q["code_challenge"], escopos if escopos is not None else q["scope"]
            volta = {"sim": {"code": "codigo-de-uma-vez", "state": q["state"]}, "nao": {"error": "access_denied", "state": q["state"]},
                     "errado": {"code": "de-outra-pagina", "state": "outro"}}[resposta]  # fmt: skip

            def responder():
                try:
                    urllib.request.urlopen(q["redirect_uri"] + "/?" + urllib.parse.urlencode(volta), timeout=5).read()
                except OSError:
                    pass

            threading.Thread(target=responder, daemon=True).start()

        return abrir

    # ---------------------------------------------------------------- as respostas
    def responder(self, metodo, caminho, q, corpo, cab):
        for k, (parte, codigo, resposta) in enumerate(self.falhas):
            if parte in caminho:
                del self.falhas[k]
                return codigo, {}, resposta
        if caminho == "/trocar":
            return self._trocar(dict(urllib.parse.parse_qsl(corpo.decode())))
        if caminho == "/sair":
            self.cancelada = dict(urllib.parse.parse_qsl(corpo.decode())).get("token") == RENOVAR
            return 200, {}, {}
        if caminho.startswith("/sessao/"):  # o envio de um video em pedacos (o endereco da sessao ja autoriza)
            return self._pedaco(caminho.rsplit("/", 1)[1], corpo, cab)
        if cab.get("Authorization") != f"Bearer acesso-{self.vale}":
            return 401, {}, self._erro(401, "authError", "Invalid Credentials")
        recurso = caminho.split("/v3/")[-1]
        if caminho.startswith("/upload/"):
            return self._comecar_envio(recurso, q, corpo, cab)
        if caminho == "/v2/reports":
            return self._analytics(q)
        if caminho.startswith("/v1/"):
            return self._relatorio(metodo, caminho, q, corpo)
        return getattr(self, f"_{metodo.lower()}_{recurso.replace('/', '_')}")(q, corpo)

    def _erro(self, codigo, motivo, texto=""):
        return {"error": {"code": codigo, "message": texto or motivo, "errors": [{"reason": motivo, "message": texto}]}}

    def _trocar(self, f):
        if f.get("client_secret") != SEGREDO:
            return 401, {}, {"error": "invalid_client", "error_description": "The OAuth client was not found."}
        if f["grant_type"] == "authorization_code":
            resumo = (
                base64.urlsafe_b64encode(hashlib.sha256(f["code_verifier"].encode()).digest()).rstrip(b"=").decode()
            )
            if f["code"] != "codigo-de-uma-vez" or resumo != self.desafio:
                return 400, {}, {"error": "invalid_grant", "error_description": "Bad Request"}
        elif f.get("refresh_token") != RENOVAR or self.cancelada:
            return 400, {}, {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}
        else:
            self.renovacoes += 1
        self.vale += 1
        novo = {
            "access_token": f"acesso-{self.vale}",
            "expires_in": 3599,
            "scope": self.escopos,
            "token_type": "Bearer",
        }
        return 200, {}, {**novo, **({"refresh_token": RENOVAR} if f["grant_type"] == "authorization_code" else {})}

    def _get_channels(self, q, _):
        return 200, {}, {"items": [{"id": "UCdono", "snippet": {"title": "Canal de Teste"}, "statistics": {"subscriberCount": "1234"},
                                    "contentDetails": {"relatedPlaylists": {"uploads": "UUdono"}}}]}  # fmt: skip

    def _get_playlistItems(self, q, _):  # noqa: N802
        if "videoId" in q:  # este video ja esta nesta playlist?
            if q["playlistId"] not in self.playlists.values():
                return 404, {}, self._erro(404, "playlistNotFound")
            return 200, {}, {"items": [{"id": "item"}] if (q["playlistId"], q["videoId"]) in self.nas_playlists else []}
        codigos, k, n = list(self.videos), int(q.get("pageToken") or 0), int(q["maxResults"])
        r = {"items": [{"contentDetails": {"videoId": c, **({"videoPublishedAt": self.videos[c]["publicado"]} if self.videos[c]["publicado"] else {})}}
                       for c in codigos[k : k + n]]}  # fmt: skip
        return 200, {}, {**r, **({"nextPageToken": str(k + n)} if k + n < len(codigos) else {})}

    def _get_liveBroadcasts(self, q, _):  # noqa: N802
        assert q["broadcastStatus"] == "active" and "mine" not in q  # o de verdade so aceita um dos dois
        return 200, {}, {"items": [self.live] if self.live else []}

    def _get_liveChat_messages(self, q, _):  # noqa: N802
        assert 200 <= int(q["maxResults"]) <= 2000 and q["liveChatId"] == self.live["snippet"]["liveChatId"]
        k = int(q.get("pageToken") or 0)
        if k >= len(self.chat):
            return 403, {}, self._erro(403, "liveChatEnded")
        return 200, {}, {"items": self.chat[k], "nextPageToken": str(k + 1), "pollingIntervalMillis": 4000}

    def _get_videos(self, q, _):
        partes = {"id", *q["part"].split(",")}
        pedidos = q["id"].split(",")
        assert len(pedidos) <= 50
        return (
            200,
            {},
            {"items": [{k: v for k, v in self.videos[c].items() if k in partes} for c in pedidos if c in self.videos]},
        )

    def _get_playlists(self, q, _):
        return 200, {}, {"items": [{"id": v, "snippet": {"title": k}} for k, v in self.playlists.items()]}

    def _post_playlists(self, q, corpo):
        dados = json.loads(corpo)
        titulo = dados["snippet"]["title"]
        self.playlists[titulo] = f"PL{len(self.playlists)}"
        self.playlists_novas[titulo] = (dados.get("status") or {}).get("privacyStatus", "private")  # o padrao do de verdade
        return 200, {}, {"id": self.playlists[titulo]}

    def _post_playlistItems(self, q, corpo):  # noqa: N802
        s = json.loads(corpo)["snippet"]
        self.nas_playlists.append((s["playlistId"], s["resourceId"]["videoId"]))
        return 200, {}, {"id": "item"}

    def _put_videos(self, q, corpo):
        novo = json.loads(corpo)
        v = self.videos[novo["id"]]
        for parte in q["part"].split(","):  # como o de verdade: o que nao vier na parte e APAGADO
            v[parte] = {**({"uploadStatus": v[parte].get("uploadStatus")} if parte == "status" else {}), **novo.get(parte, {})}
        return 200, {}, {"id": novo["id"], **{p: v[p] for p in q["part"].split(",")}}

    def _analytics(self, q):
        dims, filtro = q.get("dimensions") or "", q.get("filters") or ""
        if dims == "video,creatorContentType":
            linhas = [[c, t, 100] for c, t in self.tipos.items()]
        else:
            r = self.numeros.get(filtro.split("==")[-1])
            linhas = r(q) if callable(r) else (r or {}).get(dims, [])
        nomes = [*(dims.split(",") if dims else []), *q["metrics"].split(",")]
        return 200, {}, {"columnHeaders": [{"name": n} for n in nomes], "rows": linhas}

    def _relatorio(self, metodo, caminho, q, corpo):
        if caminho == "/v1/jobs" and metodo == "POST":
            self.trabalhos.append({"id": f"job{len(self.trabalhos)}", **json.loads(corpo)})
            return 200, {}, self.trabalhos[-1]
        if caminho == "/v1/jobs":
            return 200, {}, {"jobs": self.trabalhos} if self.trabalhos else {}
        if caminho.endswith("/reports"):
            return 200, {}, {"reports": [{"id": str(k), "startTime": f"{d}T08:00:00Z", "createTime": c,
                                          "downloadUrl": f"{self.raiz}/v1/media/{k}"} for k, (d, c, _) in enumerate(self.relatorios)]}  # fmt: skip
        return 200, {"Content-Type": "text/csv"}, self.relatorios[int(caminho.rsplit("/", 1)[1])][2].encode("utf-8")

    def _comecar_envio(self, recurso, q, corpo, cab):
        if recurso == "thumbnails/set":
            self.thumbs[q["videoId"]] = corpo
            return 200, {}, {}
        if recurso == "captions":
            divisa = cab["Content-Type"].split("boundary=")[1].encode()
            _, dados, arquivo, fim = corpo.split(b"--" + divisa)
            assert q == {"uploadType": "multipart", "part": "snippet"} and fim.startswith(b"--")
            s = json.loads(dados.split(b"\r\n\r\n", 1)[1])["snippet"]
            self.legendas.append((s["videoId"], s["language"], arquivo.split(b"\r\n\r\n", 1)[1].removesuffix(b"\r\n")))
            return 200, {}, {"id": "legenda"}
        assert recurso == "videos" and q["uploadType"] == "resumable"
        sessao = f"s{len(self.envios)}"
        self.envios[sessao] = {
            "dados": json.loads(corpo),
            "partes": q["part"],
            "tamanho": int(cab["X-Upload-Content-Length"]),
            "bytes": b"",
            "q": q,
            "nome": cab.get("Slug"),
        }
        return 200, {"Location": f"{self.raiz}/sessao/{sessao}"}, {}

    def _pedaco(self, sessao, corpo, cab):
        e = self.envios.get(sessao)
        if e is None:
            return 404, {}, self._erro(404, "notFound")
        faixa = cab["Content-Range"].split(" ")[1]
        if not faixa.startswith("*"):
            inicio = int(faixa.split("-")[0])
            assert inicio == len(e["bytes"]), (inicio, len(e["bytes"]))
            if self.parar_envio_em is not None and inicio + len(corpo) > self.parar_envio_em:
                e["bytes"] += corpo[: self.parar_envio_em - inicio]
                self.parar_envio_em = None
                return None, {}, b""
            e["bytes"] += corpo
        if len(e["bytes"]) < e["tamanho"]:
            return 308, {"Range": f"bytes=0-{len(e['bytes']) - 1}"} if e["bytes"] else {}, b""
        codigo = f"envio{sessao:0>6}"
        d = e["dados"]
        if codigo not in self.videos:
            situacao = d.get("status", {}).get("privacyStatus", "public") if "status" in e["partes"] else "public"  # o perigo
            novo = video(codigo, d["snippet"]["title"], privado=situacao == "private", sair=d["status"].get("publishAt", ""),
                         snippet=d["snippet"], fileDetails={"fileSize": str(e["tamanho"]), "fileName": e["nome"]})  # fmt: skip
            novo["status"].update(d["status"], privacyStatus=self.sobe_como or situacao, uploadStatus="uploaded")
            self.videos = {codigo: novo, **self.videos}  # a playlist de envios vem do mais novo para o mais velho
        if self.perder_a_resposta:  # o video subiu, mas a internet caiu antes de o Studio saber
            self.perder_a_resposta = False
            return None, {}, b""
        return 200, {}, {"id": codigo, "status": self.videos[codigo]["status"]}
