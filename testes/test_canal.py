# A LIGACAO COM O CANAL (app/canal/): login, chamadas, lista de videos e numeros, contra um Google de mentira
# (google_de_mentira.py) que confere o que o Studio manda. Sem internet, sem ffmpeg e sem conta de verdade.
import json
from datetime import date, datetime, timedelta

import pytest
from google_de_mentira import RENOVAR, SEGREDO, GoogleDeMentira, video

from canal import alcance, api, cofre, coletar, login, numeros, videos

HOJE = date(2026, 12, 23)


@pytest.fixture
def google(monkeypatch, tmp_path):
    from nucleo import comum

    monkeypatch.setattr(cofre, "DADOS_APP", tmp_path / "app")
    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path / "trabalho")
    g = GoogleDeMentira()
    g.ligar(monkeypatch)
    yield g
    g.fechar()


@pytest.fixture
def credencial(tmp_path):
    arq = tmp_path / "client_secret_123.json"
    arq.write_text(json.dumps({"installed": {"client_id": "123.apps.googleusercontent.com", "client_secret": SEGREDO}}))
    return arq


@pytest.fixture
def ligado(google, credencial):
    login.guardar_credencial(credencial)
    login.entrar(abrir=google.navegador())
    google.pedidos.clear()
    return google


# ------------------------------------------------------------------ o cofre e o login
def test_cofre_guarda_e_nao_abre_o_que_esta_estragado(google):
    cofre.guardar("acesso", {"renovar": "é segredo"})
    assert cofre.ler("acesso") == {"renovar": "é segredo"}
    arq = cofre.pasta() / "acesso.cofre"
    assert not list(cofre.pasta().glob("*.gravando"))
    arq.write_bytes(arq.read_bytes()[:-8])
    assert cofre.ler("acesso") is None
    arq.write_bytes(b"qualquer coisa")
    assert cofre.ler("acesso") is None and cofre.ler("nunca existiu") is None


@pytest.mark.skipif("os.name != 'nt'", reason="a cifra e do Windows")
def test_no_windows_o_arquivo_sai_cifrado(google):
    cofre.guardar("acesso", {"renovar": "minha-chave"})
    conteudo = (cofre.pasta() / "acesso.cofre").read_bytes()
    assert conteudo.startswith(cofre.MARCA_WINDOWS) and b"minha-chave" not in conteudo


def test_credencial_errada_explica(google, tmp_path):
    arq = tmp_path / "c.json"
    for conteudo, frase in (("isto não é json", "Não consegui ler"), ('{"web": {}}', "App para computador"), ('{"a": 1}', "não é a credencial"),
                            ('["installed"]', "não é a credencial"), ('{"installed": {"client_id": "x"}}', "não é a credencial")):  # fmt: skip
        arq.write_text(conteudo, encoding="utf-8")
        with pytest.raises(ValueError, match=frase):
            login.guardar_credencial(arq)
    assert not login.situacao()["credencial"]
    with pytest.raises(login.PrecisaEntrar, match="credencial"):
        login.entrar(abrir=lambda _u: None)


def test_login_do_jeito_do_google(google, credencial):
    login.guardar_credencial(credencial)
    r = login.entrar(abrir=google.navegador())
    assert r["ligado"] and not r["pode_publicar"] and not r["problema"]
    pedido = next(p[2] for p in google.pedidos if p[0] == "ABRIU")
    assert pedido["code_challenge_method"] == "S256" and pedido["response_type"] == "code"
    assert pedido["redirect_uri"].startswith("http://127.0.0.1:") and len(pedido["state"]) >= 24
    assert pedido["scope"].split() == list(login.LER)  # so leitura: enviar e outra permissao, pedida a parte
    assert login.acesso() == "acesso-1"  # ainda vale: nao pede outro
    assert login.entrar(publicar=True, abrir=google.navegador())["pode_publicar"]


def test_login_que_nao_deu_certo(google, credencial):
    login.guardar_credencial(credencial)
    with pytest.raises(login.PrecisaEntrar, match="permissão não foi dada"):
        login.entrar(abrir=google.navegador("nao"))
    with pytest.raises(login.PrecisaEntrar, match="marcar uma das permissões"):
        login.entrar(abrir=google.navegador(escopos=login.LER[0]))  # o dono desmarcou uma caixinha
    with pytest.raises(login.PrecisaEntrar, match="tempo acabou"):  # outra pagina tentou responder no lugar do Google
        login.entrar(abrir=google.navegador("errado"), esperar=0.6)
    with pytest.raises(login.Cancelado):
        login.entrar(abrir=lambda _u: None, cancelar=lambda: True)
    assert not login.situacao()["ligado"]


def test_acesso_vencido_renova_e_o_cancelado_pede_para_entrar(ligado):
    a = cofre.ler("acesso")
    cofre.guardar("acesso", {**a, "vence": 0})
    assert login.acesso() == "acesso-2" and ligado.renovacoes == 1
    ligado.vale = 9  # o Google deixou de aceitar antes da hora: renova uma vez e segue
    assert videos.canal_do_dono()["nome"] == "Canal de Teste" and ligado.renovacoes == 2
    ligado.cancelada = True  # o dono tirou o acesso na conta do Google (ou passaram 7 dias em modo de teste)
    cofre.guardar("acesso", {**cofre.ler("acesso"), "vence": 0})
    with pytest.raises(login.PrecisaEntrar, match="modo de teste"):
        login.acesso()
    assert "entrar de novo" in login.situacao()["problema"]
    ligado.cancelada = False
    login.entrar(abrir=ligado.navegador())
    assert not login.situacao()["problema"]


def test_sair_cancela_no_google_e_apaga_daqui(ligado):
    assert login.sair() and ligado.cancelada and not login.situacao()["ligado"]
    assert login.situacao()["credencial"]  # a credencial fica: ligar de novo e so um clique
    with pytest.raises(login.PrecisaEntrar, match="não está ligado"):
        login.acesso()


# ------------------------------------------------------------------ as chamadas
def test_problema_passageiro_tenta_de_novo_e_o_definitivo_nao(ligado):
    ligado.falhas = [("channels", 503, {}), ("channels", 403, ligado._erro(403, "userRateLimitExceeded"))]
    assert videos.canal_do_dono()["codigo"] == "UCdono"
    ligado.falhas = [("channels", 403, ligado._erro(403, "quotaExceeded", "The request cannot be completed"))]
    ligado.pedidos.clear()
    with pytest.raises(api.ErroCanal, match="cota de hoje") as e:
        videos.canal_do_dono()
    assert e.value.motivo == "quotaExceeded" and len(ligado.pedidos) == 1  # insistir nao adianta
    desligada = {"error": {"code": 403, "message": "YouTube Analytics API has not been used in project 123456789012 before",
                           "status": "PERMISSION_DENIED", "details": [{"@type": "x", "reason": "SERVICE_DISABLED"}]}}  # fmt: skip
    ligado.falhas = [("reports", 403, desligada)]
    with pytest.raises(api.ErroCanal, match="passo 2"):
        api.numeros("views", "2026-01-01", "2026-01-02")
    ligado.falhas = [
        ("reports", 400, {"error": {"code": 400, "message": "Bad thing in project 123456789012 see https://x.y/z"}})
    ]
    with pytest.raises(api.ErroCanal) as e:
        api.numeros("views", "2026-01-01", "2026-01-02")
    assert "123456789012" not in str(e.value) and "https" not in str(e.value)


def test_nada_secreto_aparece_em_lugar_nenhum(ligado, capsys, monkeypatch):
    """Nem na tela, nem no registro, nem no texto de um erro (que vai junto no relato de bug)."""
    from nucleo import registro

    vistos = []
    monkeypatch.setattr(registro, "registrar", lambda texto, erro=None: vistos.append(f"{texto} {erro!r}"))
    ligado.videos = {"a" * 11: video("a" * 11)}
    ligado.numeros["a" * 11] = lambda q: [[1] * len(q["metrics"].split(","))] if not q.get("dimensions") else []
    coletar.coletar(HOJE)
    for quebra in (("videos", 500, {}), ("channels", 401, {}), ("trocar", 400, {"error": "invalid_grant"})):
        ligado.falhas = [quebra] * 9
        if quebra[0] == "trocar":
            cofre.guardar("acesso", {**cofre.ler("acesso"), "vence": 0})
        try:
            coletar.coletar(HOJE)
        except (api.ErroCanal, login.PrecisaEntrar) as e:
            vistos.append(repr(e))
    ligado.falhas = []
    monkeypatch.setattr(api.comum, "abrir_url", lambda *a, **k: (_ for _ in ()).throw(ValueError(f"cabecalho {a} {k}")))
    with pytest.raises(api.ErroCanal) as e:
        api.pedir("GET", api.YOUTUBE + "x", cabecalhos={"Authorization": "Bearer acesso-1"})
    vistos.append(repr(e.value))
    tudo = capsys.readouterr().out + "\n".join(vistos) + json.dumps(login.situacao())
    dados = "\n".join(p.read_text(encoding="utf-8") for p in api.pasta_dados().glob("*.json"))
    for segredo in (SEGREDO, RENOVAR, "acesso-1", "acesso-2", "codigo-de-uma-vez"):
        assert segredo not in tudo and segredo not in dados


# ------------------------------------------------------------------ os videos
def test_lista_de_videos(ligado):
    ligado.videos = {
        "short000001": video("short000001", "Um Short", segundos=45),
        "deitado0001": video("deitado0001", "Curto, mas deitado", segundos=45, largura=1920, altura=1080),
        "girado00001": video("girado00001", "Gravado de lado", segundos=20, largura=1920, altura=1080),
        "longo000001": video("longo000001", "Episódio 1", segundos=3723, largura=1920, altura=1080),
        "live0000001": video("live0000001", "A live", segundos=9000, liveStreamingDetails={"actualStartTime": "2026-12-01T00:00:00Z"}),
        "agora000001": video("agora000001", "Ao vivo agora", snippet={"liveBroadcastContent": "live"}),
        "marcado0001": video("marcado0001", "Vai sair", privado=True, sair="2026-12-30T15:00:00Z"),
        "antigo00001": video("antigo00001", "Sem os dados do arquivo", segundos=50, fileDetails={"videoStreams": []}),
    }  # fmt: skip
    ligado.videos["girado00001"]["fileDetails"]["videoStreams"][0]["rotation"] = "clockwise"
    ligado.videos["short000001"]["publicado"] = "2026-12-05T15:00:00Z"  # enviado no dia 1, no ar no dia 5
    ligado.videos["longo000001"]["contentDetails"]["duration"] = "PT1H2M3S"
    ligado.tipos = {"antigo00001": "SHORTS"}  # o Analytics sabe
    d = videos.atualizar(lambda _t: None, HOJE)
    por = {v["codigo"]: v for v in d["videos"]}
    assert {c: v["formato"] for c, v in por.items()} == {
        "short000001": "short", "deitado0001": "longo", "girado00001": "short", "longo000001": "longo", "live0000001": "live",
        "marcado0001": "short", "antigo00001": "short"}  # fmt: skip
    assert por["short000001"]["no_ar"].startswith("2026-12-05") and por["longo000001"]["duracao"] == 3723
    assert por["marcado0001"]["situacao"] == "private" and por["marcado0001"]["vai_ao_ar"] == "2026-12-30T15:00:00Z"
    assert videos.guardados()["canal"]["inscritos"] == 1234
    assert not any(p[1].endswith("/search") for p in ligado.pedidos)


def test_canal_grande_vai_de_50_em_50_e_conta_a_cota(ligado):
    ligado.videos = {f"v{k:010d}": video(f"v{k:010d}") for k in range(120)}
    assert len(videos.atualizar(lambda _t: None, HOJE)["videos"]) == 120
    caminhos = [p[1].rsplit("/", 1)[1] for p in ligado.pedidos]
    assert caminhos.count("playlistItems") == 3 and caminhos.count("videos") == 3 and caminhos.count("channels") == 1
    assert api.cota()["usou"] == 7


def test_titulo_da_api_sai_depois_de_30_dias(ligado):
    videos.atualizar(lambda _t: None, HOJE)
    lido = videos.quando(videos.guardados()["atualizado_em"])
    assert not videos.limpar_vencidos(lido + timedelta(days=29)) and videos.guardados()["canal"]
    assert videos.limpar_vencidos(lido + timedelta(days=31)) and not videos.guardados()["canal"]


def test_tempos():
    assert [videos.segundos(x) for x in ("PT45S", "PT1H2M3S", "P1DT1S", "P0D", None, "besteira")] == [
        45,
        3723,
        86401,
        0,
        0,
        0,
    ]
    # 12:00 de Brasilia ainda e o mesmo dia na California; 03:00 de Brasilia ainda e o dia anterior
    assert videos.dia_no_youtube("2026-12-05T15:00:00Z") == date(2026, 12, 5)
    assert videos.dia_no_youtube("2026-12-05T06:00:00Z") == date(2026, 12, 4)
    assert videos.dia_no_youtube("") is None


# ------------------------------------------------------------------ os numeros
def _responde(chamadas):
    """Um Analytics que devolve views = quantos dias foram pedidos, para conferir as janelas."""

    def responder(q):
        dias = (date.fromisoformat(q["endDate"]) - date.fromisoformat(q["startDate"])).days + 1
        chamadas.append((q.get("dimensions"), q["startDate"], dias))
        if q.get("dimensions") == "insightTrafficSourceType":
            return [["SHORTS", 80], ["SHORTS_CONTENT_LINKS", 3]]
        if q.get("dimensions") == "elapsedVideoTimeRatio":
            return [[k / 100, 1.2 - k / 100, 0.5] for k in range(1, 101)]
        return [[dias] * len(q["metrics"].split(","))]

    return responder


def test_janelas_de_3_7_e_28_dias_uma_vez_so(ligado):
    codigo, chamadas = "v0000000001", []
    ligado.videos = {codigo: video(codigo, no_ar="2026-12-01T15:00:00Z")}
    ligado.numeros[codigo] = _responde(chamadas)
    assert coletar.coletar(date(2026, 12, 5), lambda _t: None)["novos"] == 0  # os 3 dias fecharam, mas o numero atrasa
    r = coletar.coletar(date(2026, 12, 6), lambda _t: None)
    assert r == {"videos": 1, "novos": 1, "erros": 0} and chamadas == [(None, "2026-12-01", 3)]
    coletar.coletar(date(2026, 12, 9), lambda _t: None)
    assert len(chamadas) == 1  # nada novo para pedir
    coletar.coletar(date(2026, 12, 10), lambda _t: None)
    assert chamadas[1:] == [
        (None, "2026-12-01", 7),
        ("insightTrafficSourceType", "2026-12-01", 7),
        ("elapsedVideoTimeRatio", "2026-12-01", 7),
    ]
    coletar.coletar(date(2026, 12, 31), lambda _t: None)
    v = numeros.ler()["videos"][codigo]
    assert [v["janelas"][n]["views"] for n in ("3", "7", "28")] == [3, 7, 28] and v["janelas"]["28"]["inscritos"] == 28
    assert v["origem"] == {"dias": 28, "fontes": {"SHORTS": 80, "SHORTS_CONTENT_LINKS": 3}}
    assert (
        v["curva"]["dias"] == 28 and len(v["curva"]["pontos"]) == 100 and v["curva"]["pontos"][0] == [0.01, 1.19, 0.5]
    )
    antes = len(chamadas)
    coletar.coletar(date(2027, 3, 1), lambda _t: None)
    assert len(chamadas) == antes


def test_video_agendado_ou_sem_views(ligado):
    ligado.videos = {
        "v0000000001": video("v0000000001", privado=True, sair="2026-12-30T15:00:00Z"),
        "v0000000002": video("v0000000002"),
    }
    assert coletar.coletar(HOJE, lambda _t: None)["novos"] == 1  # o privado nao tem numero nenhum
    v = numeros.ler()["videos"]
    assert list(v) == ["v0000000002"] and v["v0000000002"]["janelas"] == {"3": {}, "7": {}}  # o YouTube nao mandou nada


def test_metrica_que_o_youtube_nao_aceita_mais(ligado):
    ligado.videos = {"v0000000001": video("v0000000001", no_ar="2026-12-15T15:00:00Z")}
    ligado.numeros["v0000000001"] = lambda q: [[5] * len(q["metrics"].split(","))]
    ligado.falhas = [
        ("v2/reports", 200, {}),  # (o primeiro pedido e o dos formatos)
        ("v2/reports", 400, ligado._erro(400, "badRequest", "The query is not supported")),
    ]
    coletar.coletar(HOJE, lambda _t: None)
    j = numeros.ler()["videos"]["v0000000001"]["janelas"]["3"]
    assert j["views"] == 5 and "curtidas" not in j


def test_queda_no_meio_continua_de_onde_parou(ligado):
    ligado.videos = {f"v{k:010d}": video(f"v{k:010d}", no_ar="2026-12-15T15:00:00Z") for k in range(5)}
    for c in ligado.videos:
        ligado.numeros[c] = lambda q: [[5] * len(q["metrics"].split(","))]
    ligado.numeros["v0000000003"] = lambda q: 1 / 0  # o servidor quebra neste
    ligado.falhas = []
    with pytest.raises(api.ErroCanal):
        coletar.coletar(HOJE, lambda _t: None)
    assert len(numeros.ler()["videos"]) == 3
    ligado.numeros["v0000000003"] = lambda q: [[5] * len(q["metrics"].split(","))]
    assert coletar.coletar(HOJE, lambda _t: None)["novos"] == 2


def test_video_apagado_no_canal_sai_e_autorizacao_velha_avisa(ligado):
    ligado.videos = {"v0000000001": video("v0000000001"), "v0000000002": video("v0000000002")}
    coletar.coletar(HOJE, lambda _t: None)
    del ligado.videos["v0000000001"]
    coletar.coletar(HOJE, lambda _t: None)
    d = numeros.ler()
    assert list(d["videos"]) == ["v0000000002"]
    conferido = datetime.fromisoformat(d["conferido_em"])
    assert not numeros.vencidos(conferido + timedelta(days=30)) and numeros.vencidos(conferido + timedelta(days=31))


# ------------------------------------------------------------------ os cliques na thumb
def test_relatorio_de_cliques(ligado):
    cab = "date,channel_id,video_id,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n"
    ligado.relatorios = [
        (f"2026-12-0{d}", f"2026-12-0{d + 1}T10:00:00Z", f"{cab}2026120{d},UCdono,v0000000001,{100 * d},0.0{d}\n")
        for d in range(1, 5)
    ]
    ligado.relatorios.append(
        ("2026-12-01", "2026-12-05T10:00:00Z", f"{cab}20261201,UCdono,v0000000001,300,0.05\n")
    )  # refeito
    assert alcance.atualizar(lambda _t: None) == 5 and ligado.trabalhos == [
        {"id": "job0", "reportTypeId": "channel_reach_basic_a1", "name": "FamosoZora Studio"}]  # fmt: skip
    assert alcance.atualizar(lambda _t: None) == 0 and len(ligado.trabalhos) == 1
    d = alcance.ler()
    r = alcance.do_video(d, "v0000000001", date(2026, 12, 1), 3)
    assert r["apareceu"] == 300 + 200 + 300 and r["ctr"] == pytest.approx((300 * 0.05 + 200 * 0.02 + 300 * 0.03) / 800)
    assert (
        alcance.do_video(d, "v0000000001", date(2026, 11, 28), 3) is None
    )  # o relatorio comecou depois: seria pela metade
    assert alcance.do_video(d, "v0000000001", date(2026, 12, 3), 3) is None  # a janela ainda nao fechou
    assert alcance.do_video(d, "outro", date(2026, 12, 1), 3) is None


def test_relatorio_que_ainda_nao_existe(ligado):
    frases = []
    assert alcance.atualizar(frases.append) == 0 and "2 dias" in frases[0]
    ligado.falhas = [("/reports", 404, ligado._erro(404, "notFound"))]
    ligado.trabalhos.clear()
    alcance.atualizar(frases.append)
    assert len(ligado.trabalhos) == 1  # apagado no Google: o Studio cria outro
