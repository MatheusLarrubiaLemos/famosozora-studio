# Testes da versao 1.17.0: o motor da interface nova (app/interface_web/servidor.py) com um servidor de verdade
# (so neste PC, porta livre): lista de projetos, dados do editor, video aos pedacos (Range), seguranca dos caminhos,
# a conta dos cortes e a GRAVACAO do edicao.json (com a copia de antes). Tambem confere que a tela (HTML/JS) so usa
# ids que existem.
import base64
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "app" / "interface_web" / "web"


@pytest.fixture
def motor():
    from interface_web import servidor

    s = servidor.iniciar()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


@pytest.fixture
def projeto():
    from nucleo.comum import PASTA_SHORTS, gravar_json

    pasta = PASTA_SHORTS / "Live de teste 1.17"
    analise = pasta / "analise"
    (analise / "miniaturas").mkdir(parents=True, exist_ok=True)
    gravar_json(pasta / "projeto.json", {"video": str(pasta / "nao_existe.mp4"), "duracao": 600.0})
    gravar_json(pasta / "edicao.json", {
        "versao": 3, "remover": [{"inicio": "00:09:00", "fim": "00:09:30", "motivo": "do Claude"}], "capitulos": [],
        "trechos": [{"inicio": 100, "fim": 200, "acao": "cortar", "motivo": "silencio", "origem": "auto"}],
        "marcadores": [{"tempo": 50.0, "tipo": "nota", "texto": "oi"}]})  # fmt: skip
    gravar_json(analise / "som.json", {"onda_ms": 10, "onda": base64.b64encode(bytes(range(256)) * 4).decode()})
    # um MP4 inteiro (com o indice no fim) em que o byte da posicao N vale N, para conferir os pedacos
    enche = (10232).to_bytes(4, "big") + b"free" + (bytes(range(256)) * 40)[8:10232]
    (analise / "proxy.mp4").write_bytes(enche + b"\0\0\0\x08moov")
    gravar_json(analise / "miniaturas" / "miniaturas.json", {"a_cada": 5.0, "largura": 160, "altura": 90,
                                                             "colunas": 10, "linhas": 10, "folhas": ["folha_001.png"]})  # fmt: skip
    (analise / "miniaturas" / "folha_001.png").write_bytes(b"png")
    yield pasta
    import shutil

    shutil.rmtree(pasta, ignore_errors=True)


def _get(url, cabecalhos=None):
    with urllib.request.urlopen(urllib.request.Request(url, headers=cabecalhos or {}), timeout=10) as r:
        return r.status, r.read(), r.headers


def _post(url, dados):
    pedido = urllib.request.Request(url, data=json.dumps(dados).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(pedido, timeout=10) as r:
        return json.loads(r.read())


def _codigo(url):
    try:
        return _get(url)[0]
    except urllib.error.HTTPError as e:
        return e.code


def test_lista_os_projetos_e_os_dados_do_editor(motor, projeto):
    _, corpo, _ = _get(motor + "/api/projetos")
    nomes = {p["nome"]: p for p in json.loads(corpo)["projetos"]}
    assert nomes["Live de teste 1.17"]["analisado"] is True
    _, corpo, _ = _get(motor + "/api/editor?p=Live%20de%20teste%201.17")
    d = json.loads(corpo)
    assert d["duracao"] == 600 and d["tem_video"] and d["miniaturas"]["folhas"] == ["folha_001.png"]
    # 1.23.0: o corte do Claude (9:00 a 9:30) tambem aparece e conta (a geracao sempre tirou os dois; so a tela nao dizia)
    assert [(x["inicio"], x["fim"], x["acao"]) for x in d["resultado"]] == [(100, 200, "cortar"), (540, 570, "cortar")]
    assert d["duracao_final"] == pytest.approx(470) and d["cortes_do_claude"] == {"n": 1, "segundos": 30}
    assert d["marcadores"][0]["texto"] == "oi"


def test_video_aos_pedacos_para_o_player_pular(motor, projeto):
    status, corpo, cab = _get(motor + "/midia/video?p=Live%20de%20teste%201.17", {"Range": "bytes=10-19"})
    assert status == 206 and corpo == bytes(range(10, 20)) and cab["Content-Range"] == "bytes 10-19/10240"


def test_nao_sai_da_pasta_de_trabalho(motor, projeto):
    assert _codigo(motor + "/api/editor?p=..%2F..%2Fx") == 404
    assert _codigo(motor + "/api/editor?p=nao%20existe") == 404
    assert _codigo(motor + "/midia/folha?p=Live%20de%20teste%201.17&f=..%2Fsom.json") == 400
    assert _codigo(motor + "/../app.js") in (403, 404)
    assert _codigo(motor + "/index.html") == 200


def test_conta_dos_cortes_manual_vence_sugestao(motor, projeto):
    r = _post(motor + "/api/acao", {"acao": "editor_mudar", "op": "trechos", "p": "Live de teste 1.17", "estado": {"trechos": [
        {"inicio": 100, "fim": 200, "acao": "cortar", "motivo": "silencio", "origem": "auto"},
        {"inicio": 150, "fim": 250, "acao": "acelerar", "velocidade": 2, "origem": "manual"}]}})  # fmt: skip
    assert [(x["inicio"], x["fim"], x["acao"]) for x in r["resultado"]] == [
        (100, 150, "cortar"),
        (150, 250, "acelerar"),
        (540, 570, "cortar"),  # o do Claude
    ]
    assert r["duracao_final"] == pytest.approx(600 - 50 - 50 - 30)


def test_salvar_grava_o_edicao_json_e_guarda_o_de_antes(motor, projeto):
    novos = [{"inicio": 100, "fim": 200, "acao": "manter", "motivo": "silencio", "origem": "auto", "revisado": True},
             {"inicio": 300, "fim": 320, "acao": "cortar", "motivo": "manual", "origem": "manual"}]  # fmt: skip
    marcas = [{"tempo": 50.0, "tipo": "nota", "texto": "oi"}, {"tempo": 400, "tipo": "capitulo", "texto": "Boss"}]
    r = _post(motor + "/api/salvar", {"p": "Live de teste 1.17", "trechos": novos, "marcadores": marcas,
                                      "versao": "enxuto"})  # fmt: skip
    assert r["duracao_final"] == pytest.approx(580 - 30)
    dados = json.loads((projeto / "edicao.json").read_text(encoding="utf-8"))
    assert [(t["inicio"], t["acao"]) for t in dados["trechos"]] == [(100, "manter"), (300, "cortar")]
    assert dados["versao_edicao"] == "enxuto" and dados["versao"] == 3
    assert any(c.get("titulo") == "Boss" for c in dados["capitulos"])  # marcador de capitulo vira capitulo
    assert dados["remover"]  # o que o Claude mandou tirar continua la
    antes = json.loads((projeto / "edicao.anterior.json").read_text(encoding="utf-8"))
    assert antes["trechos"][0]["acao"] == "cortar"
    # a 2a gravacao nao troca a copia de antes (ela e a do arquivo de quando o editor abriu)
    _post(motor + "/api/salvar", {"p": "Live de teste 1.17", "trechos": [], "marcadores": [], "versao": None})
    antes = json.loads((projeto / "edicao.anterior.json").read_text(encoding="utf-8"))
    assert antes["trechos"][0]["acao"] == "cortar"


def test_a_tela_so_usa_ids_que_existem():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    ids = set(re.findall(r'id="([^"]+)"', html))
    usados = set()
    for arq in WEB.glob("*.js"):
        usados |= set(re.findall(r'\$\("([\w-]+)"\)', arq.read_text(encoding="utf-8")))
    faltam = {u for u in usados if u not in ids and not u.startswith("tela-")}
    assert not faltam, f"ids usados no JavaScript que não existem no index.html: {faltam}"
    for arq in re.findall(r'(?:src|href)="([\w.]+\.(?:js|css))"', html):
        assert (WEB / arq).exists(), arq

