# A TELA CANAL, a parte das contas: comparar cada video com os parecidos (canal/comparar.py) e o que fazer hoje
# (canal/hoje.py). Sem internet: os numeros sao inventados.
from datetime import datetime, timedelta

from canal import comparar, hoje
from publicacao.horario import BRASILIA

AGORA = datetime(2026, 12, 23, 15, 0, tzinfo=BRASILIA)


def _canal(views_por_video: dict, formato="short", janela=7):
    videos = [{"codigo": c, "formato": formato} for c in views_por_video]
    return videos, {c: {"janelas": {str(janela): {"views": v}}} for c, v in views_por_video.items()}


# ------------------------------------------------------------------ comparar com os parecidos
def test_compara_com_a_mediana_dos_parecidos_sem_ele_mesmo():
    videos, numeros = _canal({"a": 5000, "b": 100, "c": 120, "d": 80, "e": 110, "f": 30})
    r = comparar.tudo(videos, numeros)
    assert r["a"]["mediana"] == 100 and r["a"]["vezes"] == 50 and r["a"]["lado"] == "acima" and r["a"]["de"] == 5
    assert r["b"]["mediana"] == 110 and r["b"]["lado"] == "normal"  # o que explodiu nao puxa a regua
    assert r["f"]["mediana"] == 110 and r["f"]["lado"] == "abaixo"


def test_poucos_parecidos_nao_compara():
    videos, numeros = _canal({"a": 5000, "b": 100, "c": 120, "d": 80, "e": 110})
    r = comparar.tudo(videos, numeros)["a"]  # so 4 parecidos
    assert r["lado"] == "" and "mediana" not in r and r["views"] == 5000


def test_nao_mistura_formato_nem_idade():
    shorts, n1 = _canal({f"s{k}": 100 for k in range(6)})
    longos, n2 = _canal({f"l{k}": 10 for k in range(6)}, "longo")
    novo = {"codigo": "novo", "formato": "short"}  # so tem os 3 primeiros dias; os outros so tem 7
    r = comparar.tudo([novo, *shorts, *longos], {**n1, **n2, "novo": {"janelas": {"3": {"views": 60}}}})
    assert r["s0"]["mediana"] == 100 and r["l0"]["mediana"] == 10
    assert r["novo"]["janela"] == 3 and r["novo"]["lado"] == ""


def test_vale_a_maior_janela_e_o_video_velho_nao_entra_na_regua():
    videos, numeros = _canal({f"v{k}": 100 for k in range(comparar.ULTIMOS)})
    videos += [{"codigo": f"velho{k}", "formato": "short"} for k in range(50)]
    numeros.update({f"velho{k}": {"janelas": {"7": {"views": 9000}}} for k in range(50)})
    numeros["v0"]["janelas"]["28"] = {"views": 400, "media_pct": 80.5}
    r = comparar.tudo(videos, numeros)
    assert r["v1"]["mediana"] == 100 and r["velho3"]["mediana"] == 100 and r["velho3"]["de"] == comparar.ULTIMOS
    assert r["v0"]["janela"] == 28 and r["v0"]["lado"] == "" and r["v0"]["media_pct"] == 80.5
    assert (
        comparar.janela_de(numeros["v0"]) == 28
        and comparar.janela_de({}) is None
        and comparar.janela_de({"janelas": {"3": {}}}) is None
    )


# ------------------------------------------------------------------ o que fazer hoje
def _codigos(lista):
    return [(i["codigo"], i["nivel"]) for i in lista]


def test_short_de_hoje_e_estoque():
    cheio = hoje.do_short({"prontos": 5, "ate": ""}, [])
    assert _codigos(cheio) == [("estoque", "bom")] and "5 dias" in cheio[0]["detalhe"]
    falta = hoje.do_short({"prontos": 2, "ate": "qua 30/12"}, ["hoje", "sex 25/12"])
    assert _codigos(falta) == [("sem_short", "agora"), ("estoque", "logo")]
    assert falta[0]["ir"] == {"acao": "publicar_todos"} and "qua 30/12" in falta[1]["detalhe"]
    nada = hoje.do_short({"prontos": 0, "ate": ""}, ["sex 25/12"])
    assert _codigos(nada) == [("sem_short", "logo")] and "fraco" in nada[0]["detalhe"]  # nunca baixar a regua


def test_video_longo():
    dia = lambda n: AGORA - timedelta(days=n)  # noqa: E731
    assert hoje.do_longo([dia(30), dia(-2)], ["Live"], AGORA)[0]["nivel"] == "bom"  # ja tem um marcado
    r = hoje.do_longo([dia(40), dia(25)], [], AGORA)[0]
    assert r["nivel"] == "agora" and r["titulo"] == "25 dias sem vídeo longo"
    r = hoje.do_longo([dia(5)], ["Live A", "Live B"], AGORA)[0]
    assert r["nivel"] == "logo" and "“Live A” e mais 1" in r["titulo"] and "há 5 dias" in r["detalhe"]
    assert hoje.do_longo([dia(5)], [], AGORA) == [] and hoje.do_longo([], [], AGORA) == []


def test_serie_sem_episodio():
    series = {
        "Hytale": {"episodio": 4, "dia": 2},
        "Crash": {"episodio": 9, "dia": None},
        "Velha": {"episodio": 2},
        "Nova": {},
    }
    ultimos = {
        "Hytale": AGORA - timedelta(days=20),
        "Crash": AGORA - timedelta(days=16),
        "Velha": AGORA - timedelta(days=200),
    }
    r = hoje.das_series(series, ultimos, {"Crash"}, AGORA)
    assert (
        len(r) == 1
        and r[0]["titulo"] == "Hytale: 20 dias sem episódio"
        and r[0]["detalhe"] == "O próximo é o #5. Ela sai toda quarta."
    )


def test_tres_lives_com_o_mesmo_titulo():
    lives = [
        {"titulo": t, "formato": "live"} for t in ("LIVE DE HOJE! #12", "Live de hoje 🔴 #11", "live de hoje", "outra")
    ]
    assert _codigos(hoje.titulos_iguais(lives)) == [("titulo_igual", "logo")]
    assert hoje.titulos_iguais(lives[1:]) == [] and hoje.titulos_iguais([]) == []


def test_lista_sem_ligar_o_canal(monkeypatch, tmp_path):
    from publicacao import fila, ordem_shorts

    item = fila.novo_item("longo", "Live", tmp_path / "v.mp4", "Ep", (AGORA - timedelta(days=30)).isoformat(), status="publicado",
                          serie={"nome": "Hytale", "episodio": 3})  # fmt: skip
    monkeypatch.setattr(fila, "itens", lambda: [item])
    monkeypatch.setattr("publicacao.horario.agora", lambda: AGORA)
    monkeypatch.setattr("publicacao.series.todas", lambda: {"Hytale": {"episodio": 3, "dia": 2}})
    monkeypatch.setattr(ordem_shorts, "estoque", lambda: {"prontos": 1, "ate": ""})
    monkeypatch.setattr("nucleo.projetos.listar_projetos", lambda: 1 / 0)  # uma parte quebrada nao derruba as outras
    monkeypatch.setattr("publicacao.relacionado.pendencias", lambda: [{"estado": "no_ar", "pedido_em": ""}] * 3)
    r = hoje.lista()
    assert {i["codigo"] for i in r} == {"sem_short", "estoque", "serie", "sem_link"}
    assert [i["nivel"] for i in r] == sorted((i["nivel"] for i in r), key=["agora", "logo", "bom"].index)
    assert next(i for i in r if i["codigo"] == "sem_link")["titulo"].startswith("3 Shorts")


def test_avisos_dos_numeros(monkeypatch):
    from canal import videos

    guardado = {"atualizado_em": "", "videos": [], "canal": {}}
    monkeypatch.setattr(videos, "guardados", lambda: guardado)
    assert hoje._numeros({"ligado": False, "problema": ""}, AGORA) == []
    assert hoje._numeros({"ligado": True, "problema": "venceu"}, AGORA)[0]["codigo"] == "ligar"
    assert hoje._numeros({"ligado": True, "problema": ""}, AGORA)[0]["nivel"] == "agora"  # nunca buscou
    guardado["atualizado_em"] = (AGORA - timedelta(days=2)).isoformat()
    assert hoje._numeros({"ligado": True, "problema": ""}, AGORA) == []
    guardado["atualizado_em"] = (AGORA - timedelta(days=9)).isoformat()
    assert "9 dias atrás" in hoje._numeros({"ligado": True, "problema": ""}, AGORA)[0]["titulo"]
