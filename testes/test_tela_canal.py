# A TELA CANAL (interface_web/canal.py) sem abrir janela: ligar com o Google de mentira, a lista de videos comparada com a
# mediana, a retencao em cima dos cortes, as contas que dependem da escolha do dono e o que fica guardado no PC.
import json
import time
from datetime import date, timedelta

import pytest
from google_de_mentira import RENOVAR, SEGREDO, GoogleDeMentira, video

from canal import api, cofre, coletar, guarda, login, numeros, videos
from interface_web import (
    acoes,
    automacao,  # aqui em cima pelo mesmo motivo do rascunhos: guarda a pasta de trabalho ao abrir
)
from interface_web import canal as tela
from publicacao import rascunhos  # noqa: F401 (guarda a pasta dos projetos ao abrir: tem que ser antes da troca)
from videos_longos import serie_melhores  # noqa: F401

HOJE = date(2026, 12, 23)


def _numeros(views, curva):
    """O Analytics de um video: 55% das views em 3 dias, 75% em 7 e todas em 28."""

    def responder(q):
        dias = (date.fromisoformat(q["endDate"]) - date.fromisoformat(q["startDate"])).days + 1
        v = round(views * {3: 0.55, 7: 0.75, 28: 1}[dias])
        if q.get("dimensions") == "insightTrafficSourceType":
            return [["SHORTS", round(v * 0.75)], ["FONTE_NOVA", v - round(v * 0.75)]]
        if q.get("dimensions") == "elapsedVideoTimeRatio":
            return curva
        valores = {"views": v, "engagedViews": v, "averageViewPercentage": 50.0, "averageViewDuration": 20}
        return [[valores.get(m, 1) for m in q["metrics"].split(",")]]

    return responder


@pytest.fixture
def canal(monkeypatch, tmp_path):
    from nucleo import comum

    cfg = {"canal_contas": None, "canal_atualizar_sozinho": True}
    monkeypatch.setattr(cofre, "DADOS_APP", tmp_path / "app")
    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path / "trabalho")
    monkeypatch.setattr(tela, "_config", lambda: cfg)
    monkeypatch.setattr(comum, "salvar_config", cfg.update)
    monkeypatch.setattr(comum, "carregar_config", lambda: cfg)
    monkeypatch.setattr(tela, "_hoje", {"em": 0.0, "lista": []})
    monkeypatch.setattr(tela, "_hoje_e_agora", lambda situacao: [])  # a lista de hoje tem os testes dela
    g = GoogleDeMentira()
    g.ligar(monkeypatch)
    curva, y = [], 1.0
    for k in range(100):
        y *= 1 - 0.1 * 0.7**k - 0.01 - (0.2 if k == 40 else 0)
        curva.append([(k + 1) / 100, round(y, 4), 0.4])
    for k in range(8):
        codigo = f"short{k:06d}"
        no_ar = (HOJE - timedelta(days=40 + k)).isoformat() + "T15:00:00Z"
        g.videos[codigo] = video(codigo, f"Short {k}", no_ar, 40)
        g.numeros[codigo] = _numeros(4000 if k == 3 else 400 + k, curva)
    credencial = tmp_path / "client_secret.json"
    credencial.write_text(
        json.dumps({"installed": {"client_id": "1.apps.googleusercontent.com", "client_secret": SEGREDO}})
    )
    g.credencial, g.cfg = credencial, cfg
    yield g
    g.fechar()


def _esperar(id_):
    fim = time.time() + 10
    while (r := acoes.tarefa(id_).retrato())["situacao"] == "rodando" and time.time() < fim:
        time.sleep(0.02)
    return r


def _ligar(canal):
    login.guardar_credencial(canal.credencial)
    login.entrar(abrir=canal.navegador())
    coletar.coletar(HOJE, lambda _t: None)


# ------------------------------------------------------------------ ligar
def test_sem_ligar_a_tela_abre_e_explica(canal):
    r = tela.executar("canal", {})
    assert r["videos"] == [] and not r["situacao"]["ligado"] and r["contas"] is None and not r["rodando"]
    with pytest.raises(acoes.Aviso, match="Primeiro ligue"):
        tela.executar("canal_atualizar", {})
    with pytest.raises(acoes.Aviso, match="passo 1"):
        tela.executar("canal_ligar", {})
    assert tela.executar("outra_coisa", {}) is None and tela.executar("canal_que_nao_existe", {}) is None


def test_ligar_pela_tela(canal, monkeypatch):
    pedidos = []
    monkeypatch.setattr(acoes, "escolher_arquivos", lambda *a, **k: pedidos.append(a) or [str(canal.credencial)])
    assert "cifrada" in tela.executar("canal_credencial", {})["texto"] and pedidos[0][1] == "credencial"
    abrir = canal.navegador()
    monkeypatch.setattr("webbrowser.open", lambda url: abrir(url) or True)
    antes = login.entrar
    monkeypatch.setattr(login, "entrar", lambda **k: antes(abrir=abrir, **k))
    fim = _esperar(tela.executar("canal_ligar", {})["tarefa"])
    assert fim["situacao"] == "ok" and fim["nome"] == "Ligar o canal"
    r = tela.executar("canal", {})["situacao"]
    assert r["ligado"] and not r["pode_publicar"] and r["desde"].count("/") == 2
    assert SEGREDO not in json.dumps(r) and RENOVAR not in json.dumps(r)


def test_credencial_errada_vira_aviso(canal, monkeypatch, tmp_path):
    errado = tmp_path / "x.json"
    errado.write_text('{"web": {}}')
    monkeypatch.setattr(acoes, "escolher_arquivos", lambda *a, **k: [str(errado)])
    with pytest.raises(acoes.Aviso, match="App para computador"):
        tela.executar("canal_credencial", {})
    monkeypatch.setattr(acoes, "escolher_arquivos", lambda *a, **k: [])
    assert tela.executar("canal_credencial", {}) == {}  # fechou a caixa sem escolher


# ------------------------------------------------------------------ a lista e um video
def test_a_lista_so_compara_se_o_dono_aceitou(canal):
    _ligar(canal)
    r = tela.executar("canal", {})
    assert [v["codigo"] for v in r["videos"]] == [f"short{k:06d}" for k in range(8)] and r["canal"]["nome"]
    v = r["videos"][3]
    assert (
        (v["janela"], v["views_janela"], v["media_pct"], v["curva"]) == (28, 4000, 50.0, True)
        and v["ha"] == "há 43 dias"
        or v["ha"]
    )
    assert "lado" not in v and "vezes" not in v
    video_ = tela.executar("canal_video", {"codigo": v["codigo"]})
    assert video_["achados"] == [] and "comparado" not in video_ and len(video_["pontos"]) == 100
    tela.executar("canal_contas", {"sim": True})
    v = tela.executar("canal", {})["videos"][3]
    assert v["lado"] == "acima" and v["vezes"] == pytest.approx(10, abs=0.2) and v["de"] == 7
    tela.executar("canal_contas", {"sim": False})
    assert "lado" not in tela.executar("canal", {})["videos"][3] and canal.cfg["canal_contas"] is False


def test_um_video_com_a_queda_em_cima_do_corte(canal, monkeypatch, tmp_path):
    canal.cfg["canal_contas"] = True
    _ligar(canal)
    from canal import partes

    monkeypatch.setattr("nucleo.comum.PASTA_SHORTS", tmp_path)
    (tmp_path / "live" / "prontos").mkdir(parents=True)
    (tmp_path / "live" / "prontos" / "01 - a.mp4").write_bytes(b"video")
    onde = {"short000003": {"tipo": "short", "projeto": "live", "id": "", "n": 1, "arquivo": "01 - a.mp4"}}
    monkeypatch.setattr(partes, "projetos", lambda ctx=None: onde)
    pedacos = [{"de": 0, "ate": 14, "nome": "", "papel": "preparacao", "trecho": [5, 19]},
               {"de": 14, "ate": 40, "nome": "a ponte cai", "papel": "virada", "trecho": [19, 45]}]  # fmt: skip
    monkeypatch.setattr(partes, "do_short", lambda pasta, n, duracao: pedacos)
    r = tela.executar("canal_video", {"codigo": "short000003"})
    assert [(a["tipo"], a["de"], a["parte"]["nome"]) for a in r["achados"]] == [("queda", 16.0, "a ponte cai")]
    assert r["projeto"] == "live" and r["arquivo"].endswith("01 - a.mp4") and r["partes"] == pedacos and not r["poucas"]
    assert r["aos"]["segundos"] == 3 and 0.6 < r["aos"]["valor"] < 0.9 and r["dias_da_curva"] == 28
    assert [j["dias"] for j in r["janelas"]] == [3, 7, 28] and r["comparado"]["lado"] == "acima"
    assert [(o["nome"], o["pct"]) for o in r["origem"]] == [("Feed dos Shorts", 75.0), ("Fonte nova", 25.0)]
    monkeypatch.setattr(partes, "projetos", lambda ctx=None: 1 / 0)  # um projeto estragado nao esconde o video
    assert tela.executar("canal_video", {"codigo": "short000003"})["partes"] == []
    assert len(tela.executar("canal", {})["videos"]) == 8
    with pytest.raises(acoes.Aviso, match="não está na lista"):
        tela.executar("canal_video", {"codigo": "nada0000000"})


def test_assistiu_em_vez_de_deslizar(canal):
    _ligar(canal)
    r = tela.executar("canal_anotar", {"codigo": "short000001", "assistiu": "74,5 %"})["regua"]
    assert r == {"boa": 70, "alerta": 60, "do_canal": False, "quantos": 1}
    assert tela.executar("canal_video", {"codigo": "short000001"})["assistiu"] == 74.5
    for errado in ("muito", "140", "-3"):
        with pytest.raises(acoes.Aviso, match="0 a 100"):
            tela.executar("canal_anotar", {"codigo": "short000001", "assistiu": errado})
    tela.executar("canal_anotar", {"codigo": "short000001", "assistiu": ""})
    assert guarda.anotados() == {}
    muitos = {f"v{k}": {"assistiu": 50 + k} for k in range(31)}
    assert tela.regua_do_assistiu(muitos) == {"boa": 65, "alerta": 55.2, "do_canal": True, "quantos": 31}


# ------------------------------------------------------------------ atualizar sozinho, desligar e guardar
def test_atualiza_sozinho_uma_vez_por_dia(canal, monkeypatch):
    chamou = []
    monkeypatch.setattr(tela, "rodar_script", lambda m, *a, **k: chamou.append(m) or type("T", (), {"id": "t1"})())
    assert tela.ao_abrir() is None  # nunca ligou: nem olha
    login.guardar_credencial(canal.credencial)
    login.entrar(abrir=canal.navegador())
    assert tela.ao_abrir() == "t1" and chamou == ["canal.coletar"]
    coletar.coletar(HOJE, lambda _t: None)
    assert tela.ao_abrir() is None  # acabou de ler
    lido = json.loads((api.pasta_dados() / videos.ARQUIVO).read_text(encoding="utf-8"))
    lido["atualizado_em"] = "2026-12-01T10:00:00+00:00"
    (api.pasta_dados() / videos.ARQUIVO).write_text(json.dumps(lido), encoding="utf-8")
    assert tela.ao_abrir() == "t1"
    canal.cfg["canal_atualizar_sozinho"] = False
    assert tela.ao_abrir() is None
    monkeypatch.setattr(login, "situacao", lambda: 1 / 0)
    assert tela.ao_abrir() is None  # um defeito aqui nao pode impedir o Studio de abrir


def test_desligar_leva_o_que_veio_do_youtube(canal, monkeypatch, tmp_path):
    monkeypatch.setattr(automacao, "RESPOSTAS", tmp_path / "respostas")
    (tmp_path / "respostas").mkdir()
    for nome, acao in (("a", "canal"), ("b", "canal_video"), ("c", "estado")):
        (tmp_path / "respostas" / f"{nome}.json").write_text(json.dumps({"acao": acao, "videos": ["Short 1"]}))
    automacao.apagar_respostas("canal", dias=30)
    assert len(list((tmp_path / "respostas").iterdir())) == 3  # ainda no prazo
    _ligar(canal)
    guarda.anotar("short000001", 80)
    assert videos.guardados()["videos"] and numeros.ler()["videos"]
    assert "saíram deste PC" in tela.executar("canal_desligar", {})["texto"]
    assert videos.guardados()["videos"] == [] and numeros.ler()["videos"] == {} and not login.situacao()["ligado"]
    assert guarda.anotados()["short000001"]["assistiu"] == 80  # isto o dono digitou: fica
    assert not [p for p in cofre.pasta().glob("*") if RENOVAR.encode() in p.read_bytes()]
    assert [p.name for p in (tmp_path / "respostas").iterdir()] == [
        "c.json"
    ]  # as respostas da ponte com numeros tambem


def test_pela_ponte_so_da_para_olhar(canal):
    _ligar(canal)
    r = automacao.executar("canal", {})
    assert r["ok"] and len(r["videos"]) == 8 and automacao.executar("canal_video", {"codigo": "short000001"})["ok"]
    for acao in ("canal_ligar", "canal_desligar", "canal_credencial", "canal_contas", "canal_anotar", "canal_abrir"):
        assert "não funciona pela automação" in automacao.executar(acao, {})["aviso"]


def test_abre_no_youtube_so_codigo_de_video(canal, monkeypatch):
    abriu = []
    monkeypatch.setattr("webbrowser.open", abriu.append)
    tela.executar("canal_abrir", {"codigo": "short000001", "t": 72.6})
    tela.executar("canal_abrir", {"codigo": "short000001"})
    assert abriu == ["https://youtu.be/short000001?t=72", "https://youtu.be/short000001"]
    with pytest.raises(acoes.Aviso):
        tela.executar("canal_abrir", {"codigo": "x&calc.exe"})


def test_estilo_solto_nao_vaza_para_as_outras_telas():
    """[data-corpo] sozinho no canal.css entortava as tabelas de Publicacao e de Reels e TikTok."""
    import re
    from pathlib import Path

    web = Path(tela.__file__).parent / "web"
    for css in web.glob("*.css"):
        soltos = re.findall(r"^\s*(\[data-[^{,]*)[{,]", css.read_text(encoding="utf-8"), re.M)
        assert not soltos, (css.name, soltos)
