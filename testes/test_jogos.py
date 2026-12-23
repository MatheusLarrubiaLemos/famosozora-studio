# QUE JOGO GRAVAR (canal/jogos.py e a janela da tela Canal): a nota, o que falta responder, os pesos, a previsao que nao muda e
# a comparacao depois de 28 dias.
from datetime import date, timedelta

import pytest

from canal import api, guarda, jogos
from interface_web import acoes, automacao
from nucleo.comum import gravar_json, ler_json

HOJE = date(2026, 12, 23)
MELHORES = {c: max(o, key=lambda k: o[k][1]) for c, _p, _t, _onde, o in jogos.PERGUNTAS}
PIORES = {c: min(o, key=lambda k: o[k][1]) for c, _p, _t, _onde, o in jogos.PERGUNTAS}


@pytest.fixture(autouse=True)
def pasta(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "pasta_dados", lambda: tmp_path / "canal")
    return tmp_path / "canal"


def test_a_nota_vai_do_pior_ao_melhor_e_segue_os_pesos():
    assert sum(jogos.PESOS.values()) == 100 and set(jogos.PESOS) == set(jogos.PARTES)
    boa, ruim = jogos.nota(MELHORES, jogos.PESOS), jogos.nota(PIORES, jogos.PESOS)
    assert boa["nota"] == 100 and ruim["nota"] < 30 and boa["de"] == boa["ate"] == 100
    # so o encaixe e bom: com o encaixe valendo tudo, a nota e 100
    misto = {**PIORES, **{c: MELHORES[c] for c, p, *_ in jogos.PERGUNTAS if p == "encaixe"}}
    assert jogos.nota(misto, dict(jogos.PESOS, espaco=0, procura=0, momento=0))["nota"] == 100
    assert ruim["nota"] < jogos.nota(misto, jogos.PESOS)["nota"] < 100


def test_sem_resposta_nao_inventa_nota():
    n = jogos.nota({}, jogos.PESOS)
    assert n["nota"] is None and (n["de"], n["ate"]) == (0, 100) and len(n["faltam"]) == len(jogos.PERGUNTAS)
    meia = {c: MELHORES[c] for c in ("pequenos", "amigos", "gente", "rumo")}
    n = jogos.nota(meia, jogos.PESOS)
    assert n["nota"] == 100 and n["de"] < 60 and n["ate"] == 100  # a faixa mostra o quanto falta saber
    # parte com peso zero nao precisa de resposta
    assert jogos.nota({"pequenos": "um"}, {"espaco": 10, "encaixe": 0, "procura": 0, "momento": 0})["nota"] == 60


def test_a_nota_fica_sempre_dentro_da_faixa():
    import random

    r = random.Random(1)
    for _ in range(400):
        ditas = {c: r.choice(list(o)) for c, _p, _t, _onde, o in jogos.PERGUNTAS if r.random() < 0.7}
        pesos = {k: r.randint(0, 60) for k in jogos.PARTES}
        pesos["espaco"] += 1
        n = jogos.nota(ditas, pesos)
        assert 0 <= n["de"] <= n["ate"] <= 100 and (n["nota"] is None or n["de"] - 1 <= n["nota"] <= n["ate"] + 1)


def test_previsao_nao_muda_com_os_pesos_e_so_diz_o_resultado_depois_de_28_dias():
    i = jogos.guardar("", "  Hytale ", "zerar  sem poção", MELHORES, HOJE)
    assert jogos.ler()["ideias"][0]["jogo"] == "Hytale"
    jogos.prever(i, HOJE)
    d = jogos.ler()
    assert not d["ideias"] and d["previsoes"][0]["nota"] == 100
    jogos.mudar_pesos({"espaco": 5, "encaixe": 5, "procura": 5, "momento": 5})
    assert jogos.ler()["previsoes"][0]["pesos"] == jogos.PESOS
    saiu = HOJE + timedelta(days=1)
    with pytest.raises(ValueError, match="ainda não chegou"):
        jogos.anotar(i, "", saiu.isoformat(), "", "", HOJE)
    with pytest.raises(ValueError, match="Espere 28 dias"):
        jogos.anotar(i, "", saiu.isoformat(), "acima", "", saiu + timedelta(days=27))
    jogos.anotar(i, "https://youtu.be/abcdefghijk?si=x", saiu.isoformat(), "", "", saiu)
    assert jogos.esperando(jogos.ler()["previsoes"], {}, saiu + timedelta(days=27)) == []
    assert len(jogos.esperando(jogos.ler()["previsoes"], {}, saiu + timedelta(days=28))) == 1
    jogos.anotar(i, "abcdefghijk", saiu.isoformat(), "acima", "12.345", saiu + timedelta(days=28))
    p = jogos.ler()["previsoes"][0]
    assert p["video"] == "abcdefghijk" and p["resultado"]["views"] == 12345


@pytest.mark.parametrize("link,codigo", [
    ("https://www.youtube.com/watch?v=abcdefghijk&t=3", "abcdefghijk"), ("https://youtube.com/shorts/abc-ef_hijk", "abc-ef_hijk"),
    ("https://studio.youtube.com/video/abcdefghijk/edit", "abcdefghijk"), ("https://exemplo.com", ""), ("", ""),
])  # fmt: skip
def test_codigo_do_video(link, codigo):
    assert jogos.codigo_do_video(link) == codigo


def test_acertos_so_fala_com_resultados_bastantes():
    def p(nota, lado, n):
        return {"id": str(n), "nota": nota, "resultado": {"lado": lado} if lado else None}

    poucas = [p(80, "acima", n) for n in range(5)]
    assert "Por enquanto: 5" in jogos.acertos(poucas, {})["texto"]
    assert "mesmo lado" in jogos.acertos([*poucas, p(70, "abaixo", 6)], {})["texto"]
    certas = jogos.acertos([*poucas, p(30, "abaixo", 6), p(20, None, 7)], {"7": {"lado": "normal"}})
    assert certas["altas"] == [5, 5] and certas["baixas"] == [1, 2] and "não está separando" not in certas["texto"]
    ruins = [p(80, "abaixo", n) for n in range(4)] + [p(30, "acima", 5), p(30, "normal", 6)]
    assert "não está separando" in jogos.acertos(ruins, {})["texto"]


def test_resposta_velha_pede_para_olhar_de_novo():
    i = jogos.guardar("", "Bully", "", MELHORES, HOJE - timedelta(days=20))
    velhas = jogos.velhas(jogos.ler()["ideias"][0], HOJE)
    assert set(velhas) == {"gente", "videos", "novidade", "rumo"}  # o encaixe nao vence
    jogos.guardar(i, "Bully", "", {**MELHORES, "rumo": "caindo"}, HOJE)  # so a que mudou conta como vista hoje
    assert set(jogos.velhas(jogos.ler()["ideias"][0], HOJE)) == {"gente", "videos", "novidade"}
    jogos.conferi(i, HOJE)
    assert jogos.velhas(jogos.ler()["ideias"][0], HOJE) == []


def test_arquivo_estragado_nao_e_apagado_nem_derruba_a_tela(pasta):
    jogos.guardar("", "Bully", "", {}, HOJE)
    (pasta / "jogos.json").write_text("{quebrado", encoding="utf-8")
    r = acoes.executar("jogos", {})
    assert not r["ok"] and "estragado" in r["aviso"]
    assert not acoes.executar("jogos_guardar", {"jogo": "X"})["ok"]
    assert (pasta / "jogos.json").read_text(encoding="utf-8") == "{quebrado"


def test_a_janela_do_comeco_ao_fim(monkeypatch):
    abriu = []
    monkeypatch.setattr("webbrowser.open", abriu.append)
    monkeypatch.setattr("canal.comparar.ligadas", lambda cfg=None: False)
    r = acoes.executar("jogos_guardar", {"jogo": "Jogo & Cia", "respostas": {"amigos": "juntos"}})
    assert r["ok"] and r["ideias"][0]["nota"] is None and r["ideias"][0]["partes"]["encaixe"] == 100
    assert "cada parte" in acoes.executar("jogos_prever", {"id": r["id"]})["aviso"]
    assert (
        acoes.executar("jogos_guardar", {"id": r["id"], "jogo": "Jogo & Cia", "respostas": MELHORES})["ideias"][0][
            "nota"
        ]
        == 100
    )
    acoes.executar("jogos_pesquisar", {"jogo": "Jogo & Cia", "onde": "youtube"})
    assert abriu == ["https://www.youtube.com/results?search_query=Jogo+%26+Cia"]
    assert not acoes.executar("jogos_pesquisar", {"jogo": "x", "onde": "file:///etc"})["ok"]
    assert acoes.executar("jogos_prever", {"id": r["id"]})["previsoes"][0]["nota"] == 100
    for errado in ({"jogo": ""}, {"jogo": "a", "respostas": {"amigos": "talvez"}}, {"jogo": "a", "id": "sumiu"}):
        assert not acoes.executar("jogos_guardar", errado)["ok"]
    for pesos in ({"espaco": 1}, dict.fromkeys(jogos.PARTES, 0), dict.fromkeys(jogos.PARTES, -1), "x"):
        assert not acoes.executar("jogos_pesos", {"pesos": pesos})["ok"]
    assert acoes.executar("jogos_pesos", {"pesos": None})["de_fabrica"]


def test_com_as_contas_o_resultado_vem_do_canal_e_nao_e_gravado(monkeypatch, pasta):
    from canal import comparar, numeros, videos

    i = jogos.guardar("", "Bully", "", MELHORES, HOJE)
    jogos.prever(i, HOJE)
    jogos.anotar(i, "short000001", HOJE.isoformat(), "", "", HOJE)
    lista = [{"codigo": f"short{n:06d}", "formato": "longo"} for n in range(8)]
    dados = {v["codigo"]: {"janelas": {"28": {"views": 900 if n == 1 else 100 + n}}} for n, v in enumerate(lista)}
    monkeypatch.setattr(videos, "guardados", lambda: {"videos": lista})
    monkeypatch.setattr(numeros, "ler", lambda: {"videos": dados})
    for ligadas in (False, True):
        monkeypatch.setattr(comparar, "ligadas", lambda cfg=None, sim=ligadas: sim)
        r = jogos.do_canal(jogos.ler()["previsoes"])
        assert r == ({i: {"lado": "acima", "views": 900}} if ligadas else {})
    assert "900" not in (pasta / "jogos.json").read_text(encoding="utf-8")


def test_desligar_o_canal_nao_apaga_o_que_e_do_dono():
    jogos.guardar("", "Bully", "", MELHORES, HOJE)
    guarda.apagar_tudo()
    assert jogos.ler()["ideias"]


def test_a_ponte_le_e_guarda_mas_nao_decide():
    assert {"jogos", "jogos_guardar"} <= set(automacao.PERMITIDAS)
    assert not {"jogos_prever", "jogos_anotar", "jogos_tirar", "jogos_pesos"} & set(automacao.PERMITIDAS)


def test_hoje_pergunta_como_foi(monkeypatch):
    from datetime import datetime

    from canal import comparar, hoje

    monkeypatch.setattr(comparar, "ligadas", lambda cfg=None: False)
    i = jogos.guardar("", "Bully", "", MELHORES, HOJE)
    jogos.prever(i, HOJE)
    jogos.anotar(i, "", HOJE.isoformat(), "", "", HOJE)
    assert hoje._previsoes(datetime(2027, 1, 19)) == []
    assert "Bully" in hoje._previsoes(datetime(2027, 1, 20))[0]["titulo"]


def test_o_que_o_canal_ja_fez(tmp_path, monkeypatch):
    from autoedit import banco_momentos
    from nucleo import comum

    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path)
    with banco_momentos._aberto(gravar=True) as con:
        for n, jogo in enumerate(("Hytale", "HYTALE!", "Bully", "")):
            con.execute(
                "INSERT INTO lives (projeto, pasta, jogo, duracao) VALUES (?, ?, ?, 5400)", (f"l{n}", f"l{n}", jogo)
            )
    r = banco_momentos.por_jogo()
    assert r["hytale"]["lives"] == 2 and r["hytale"]["horas"] == 3.0 and len(r) == 2


def test_pesos_estranhos_no_arquivo_voltam_aos_de_fabrica(pasta):
    pasta.mkdir(exist_ok=True)
    gravar_json(pasta / "jogos.json", {"pesos": {"espaco": "muito", "outro": 3}, "ideias": [None, {"sem": "id"}]})
    d = jogos.ler()
    assert d["pesos"] == jogos.PESOS and d["ideias"] == [] and ler_json(pasta / "jogos.json", None)
