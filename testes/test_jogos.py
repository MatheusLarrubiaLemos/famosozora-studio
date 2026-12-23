# QUE JOGO GRAVAR (canal/jogos.py e a janela da tela Canal): a nota, o que falta responder, os pesos, a previsao que nao muda e
# a comparacao depois de 28 dias.
from datetime import date, datetime, timedelta

import pytest

from autoedit import banco_momentos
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
    monkeypatch.setattr(banco_momentos, "_completar", lambda: None)  # so as lives daqui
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


# ================================================================== provas de quem tentou quebrar (cada uma ja foi um defeito)
@pytest.fixture
def isolado(tmp_path, monkeypatch):
    from canal import api
    from nucleo import comum

    monkeypatch.setattr(api, "pasta_dados", lambda: tmp_path / "canal")
    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path)
    monkeypatch.setattr("canal.comparar.ligadas", lambda cfg=None: False)
    (tmp_path / "canal").mkdir(exist_ok=True)
    return tmp_path / "canal"


def _ja_prevista(jogo="Bully", respostas=MELHORES, hoje=HOJE):
    return jogos.prever(jogos.guardar("", jogo, "", respostas, hoje), hoje)


def test_previsao_depois_do_fato_nao_conta(isolado):
    """Video que saiu 60 dias ANTES da "previsao", com o resultado ja conhecido."""
    i = _ja_prevista()
    with pytest.raises(ValueError):
        jogos.anotar(i, "", (HOJE - timedelta(days=60)).isoformat(), "acima", "", HOJE)


def test_dois_jogos_no_mesmo_video(isolado, monkeypatch):
    from canal import comparar, numeros, videos

    a, b = _ja_prevista("Bully"), _ja_prevista("Hytale")
    for i in (a, b):
        jogos.anotar(i, "abcdefghijk", HOJE.isoformat(), "", "", HOJE)
    monkeypatch.setattr(comparar, "ligadas", lambda cfg=None: True)
    monkeypatch.setattr(videos, "guardados", lambda: {"videos": []})
    monkeypatch.setattr(numeros, "ler", lambda: {"videos": {}})
    monkeypatch.setattr(comparar, "tudo", lambda *a: {"abcdefghijk": {"lado": "acima", "views": 9, "janela": 28}})
    assert set(jogos.do_canal(jogos.ler()["previsoes"])) == {a, b}


@pytest.mark.parametrize("campo,valor", [("ideias", {"id": "a"}), ("ideias", {"id": "a", "jogo": "X", "respostas": ["x"]}),
                                         ("previsoes", {"id": "a", "jogo": "X", "resultado": {"lado": "acima"}, "em": "2026-01-01"}),
                                         ("ideias", {"id": "a", "jogo": None})])  # fmt: skip
def test_item_incompleto_nao_derruba_a_janela(isolado, campo, valor):
    gravar_json(isolado / "jogos.json", {"versao": 1, campo: [valor]})
    r = acoes.executar("jogos", {})
    assert r["ok"]


@pytest.mark.parametrize("acao,dados", [("jogos_guardar", {"jogo": "X", "respostas": {"amigos": ["juntos"]}}),
                                        ("jogos_pesos", {"pesos": dict.fromkeys(jogos.PARTES, float("inf"))})])
def test_dado_torto_vira_aviso(isolado, acao, dados):
    r = acoes.executar(acao, dados)
    assert not r["ok"] and r.get("aviso"), r


def test_nada_se_perde_quando_so_se_tira_a_ideia(isolado):
    """Duas previsoes; tirar uma nao mexe na outra."""
    a, b = _ja_prevista("A"), _ja_prevista("B")
    jogos.tirar(a)
    assert [p["id"] for p in jogos.ler()["previsoes"]] == [b]


def test_normal_nao_e_acerto_de_nota_alta(isolado):
    """"Todo video fica no normal": a nota nao previu nada, mas a frase diz que as altas "foram bem"."""
    p = [{"id": str(n), "nota": 90 if n < 4 else 20, "resultado": {"lado": "normal"}} for n in range(8)]
    t = jogos.acertos(p, {})["texto"]
    assert "não está separando" in t


def _live(con, projeto, jogo):
    con.execute("INSERT INTO lives (projeto, pasta, jogo, duracao) VALUES (?, ?, ?, 3600)", (projeto, projeto, jogo))
    return con.execute("SELECT id FROM lives WHERE projeto = ?", (projeto,)).fetchone()[0]


def test_uma_retrospectiva_de_3_lives_e_um_video(isolado, monkeypatch):
    with banco_momentos._aberto(gravar=True) as con:
        colunas = [c[1] for c in con.execute("PRAGMA table_info(usos)")]
        for n in range(3):
            live = _live(con, f"l{n}", "Bully")
            dados = {"live": live, "inicio": 0, "fim": 9, "tipo": "retrospectiva", "video": "Retro/m1", "titulo": "", "quando": "", "link": "x"}
            dados = {k: v for k, v in dados.items() if k in colunas}
            extra = {c: "Retro" for c in colunas if c not in dados and c not in ("id", "live")}
            dados.update(extra)
            con.execute(f"INSERT INTO usos ({','.join(dados)}) VALUES ({','.join('?' * len(dados))})", tuple(dados.values()))
    assert banco_momentos.por_jogo()["bully"]["videos"] == 1


def test_primeira_vez_com_o_banco_vazio(isolado, monkeypatch):
    """Banco apagado ou novo: a janela diz "Jogo novo no canal" sem ter olhado os projetos."""
    chamou = []
    monkeypatch.setattr(banco_momentos, "_completar", lambda: chamou.append(1))
    banco_momentos.por_jogo()
    assert chamou


def test_resposta_do_dono_sobre_do_canal(isolado):
    i = _ja_prevista()
    jogos.anotar(i, "", HOJE.isoformat(), "abaixo", "", HOJE + timedelta(days=28))
    assert jogos.acertos(jogos.ler()["previsoes"], {i: {"lado": "acima"}})["altas"] == [0, 1]


def test_previsao_sem_data_do_video_e_cobrada_um_dia(isolado):
    """Disse "vou gravar" ha 6 meses e nunca pos o video: o Studio lembra?"""
    from canal import hoje

    _ja_prevista()
    assert hoje._previsoes(datetime.combine(HOJE + timedelta(days=180), datetime.min.time()))


def test_arquivo_estragado_nao_derruba_a_lista_de_hoje(isolado):
    from canal import hoje

    (isolado / "jogos.json").write_text("{quebrado", encoding="utf-8")
    fonte = open(hoje.__file__, encoding="utf-8").read()
    assert 'juntar("previsões", lambda: _previsoes(agora))' in fonte  # protegido por juntar (try)
    with pytest.raises(ValueError):
        hoje._previsoes(datetime(2026, 12, 23))
    assert ler_json(isolado / "jogos.json", None) is None
