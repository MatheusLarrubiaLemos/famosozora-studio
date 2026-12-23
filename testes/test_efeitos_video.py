# Catalogo unico de efeitos (Plano Qualidade): quando um efeito pode entrar, os tetos, os sons e o filtro do ffmpeg.
# Os testes "lento" rodam o ffmpeg de verdade: o zoom nao pode tremer e cada efeito so mexe na janela dele.
import json

import numpy as np
import pytest

from nucleo import efeitos_video as ev


@pytest.fixture
def cat():
    return ev.catalogo()


def _palavras(texto: str, inicio: float = 100.0, passo: float = 0.4) -> list:
    return [(inicio + k * passo, inicio + k * passo + 0.35, w) for k, w in enumerate(texto.split())]


# ------------------------------------------------------------------ o catalogo
def test_catalogo_tem_tudo_que_cada_efeito_precisa(cat):
    assert {"raiva", "tristeza", "susto", "vitoria", "falha", "silencio", "suspense", "ironia", "risada", "confusao",
            "contexto", "zoom"} <= set(cat["efeitos"])  # fmt: skip
    for tipo, e in cat["efeitos"].items():
        assert e["nome"] and e["modo"] in ev.MODOS and e["foco"] in ev.FOCOS and "ligado" in e, tipo
        assert e.get("cor", "vinheta") in ev.CORES and e["a_cada_min"] >= 1, tipo
        assert -12 <= e["som_db"] <= -4 or not e["som"], f"{tipo}: o som fica de 4 a 12 dB abaixo da voz"
    assert cat["efeitos"]["risada"]["som"] == ""  # a risada e o som
    assert cat["geral"]["sinais_minimos"] == 2


def test_o_que_o_dono_mudou_vale_e_numero_errado_nao_estraga(tmp_path, monkeypatch):
    fabrica = ev.catalogo()
    monkeypatch.setattr(ev, "PASTA_CONFIG", tmp_path)
    ev.salvar({"efeitos": {"raiva": {"zoom": 1.4, "ligado": False}}})
    ev.salvar({"geral": {"short_efeitos": 1}, "efeitos": {"raiva": {"dura": 2}, "nao_existe": {"zoom": 2}}})
    cat = ev.catalogo()
    assert cat["efeitos"]["raiva"]["zoom"] == 1.4 and cat["efeitos"]["raiva"]["dura"] == 2
    assert not cat["efeitos"]["raiva"]["ligado"] and cat["efeitos"]["raiva"]["cor"] == "vermelho"
    assert cat["geral"]["short_efeitos"] == 1 and "nao_existe" not in cat["efeitos"]
    (tmp_path / ev.ARQUIVO).write_text(json.dumps({"efeitos": {"susto": {"zoom": 90, "dura": "x", "modo": "voa"}}}))
    cat = ev.catalogo()
    assert cat["efeitos"]["susto"]["zoom"] == 2.0
    assert {k: cat["efeitos"]["susto"][k] for k in ("dura", "modo")} == {k: fabrica["efeitos"]["susto"][k] for k in ("dura", "modo")}
    # o arquivo todo errado: vale o que vem com o Studio, e o catalogo continua servindo para montar um efeito
    for estranho in ("{quebrado", "[1, 2]", '{"efeitos": [1], "geral": "x"}', '{"efeitos": {"zoom": [1]}}',
                     '{"geral": {"entrada": "x", "sinais_minimos": null, "short_sons": "dois"}}'):  # fmt: skip
        (tmp_path / ev.ARQUIVO).write_text(estranho)
        assert ev.catalogo() == fabrica, estranho
    (tmp_path / ev.ARQUIVO).write_text(json.dumps({"efeitos": {"zoom": {"dura": 0.01, "saida": 9}}}))
    f = ev.montar("zoom", 1.0, ev.catalogo(), 9.0)
    assert round(f["b"] - f["a"], 3) == ev.DURA_MIN and f["sai"] == 0.1  # o mais curto que ainda da para ver


# ------------------------------------------------------------------ quando pode entrar
def test_so_entra_com_dois_sinais_de_acordo(cat):
    grito = [{"tipo": "grito", "inicio": 101.0, "fim": 102.0}]
    fala = _palavras("não acredito que essa ponte caiu de novo")
    pedido = {"tipo": "raiva", "tempo": 101.0, "prova": "essa ponte caiu de novo"}
    ok, nao = ev.aprovar([pedido], {"eventos": grito, "palavras": fala}, cat)
    assert ok[0]["sinais"] == ["som", "fala"] and not nao and "_t" not in ok[0]
    ok, nao = ev.aprovar([pedido], {"eventos": grito}, cat)
    assert not ok and nao[0]["motivo"] == "só um sinal confirma"
    ok, nao = ev.aprovar([pedido], {}, cat)
    assert not ok and nao[0]["motivo"] == "nada confirma este momento"
    risada = [{"tipo": "risada", "inicio": 101.0, "fim": 102.0}]  # risada nao confirma raiva
    assert not ev.aprovar([pedido], {"eventos": risada, "palavras": fala}, cat)[0]
    tela = [{"tempo": 100.0, "visivel": True}]
    assert ev.aprovar([pedido], {"eventos": grito, "tela": tela}, cat)[0][0]["sinais"] == ["som", "tela"]


def test_marcador_do_dono_vale_por_dois_e_violencia_nunca(cat):
    pedido = {"tipo": "susto", "tempo": 50.0}
    assert ev.aprovar([pedido], {"marcadores": [10.0, 55.0]}, cat)[0]
    assert not ev.aprovar([pedido], {"marcadores": [10.0, 80.0]}, cat)[0]
    ok, nao = ev.aprovar([pedido], {"marcadores": [55.0], "tela": [{"tempo": 51, "violencia": True}]}, cat)
    assert not ok and "violência" in nao[0]["motivo"]


def test_frase_inventada_nao_e_prova():
    fala = _palavras("não acredito que essa ponte caiu de novo")
    assert ev.fala_perto("Essa PONTE caiu de novo!", fala, 101.0)
    assert not ev.fala_perto("morri para o dragão gigante", fala, 101.0)
    assert not ev.fala_perto("essa ponte caiu de novo", fala, 160.0)  # dita em outro momento
    assert not ev.fala_perto("", fala, 101.0)


def test_tetos_por_tipo_distancia_e_limite_do_short(cat):
    ctx = {"marcadores": [float(t) for t in range(0, 3000, 5)]}
    pedidos = [{"tipo": "raiva", "tempo": t} for t in (0.0, 100.0, 239.0, 241.0)]
    ok, nao = ev.aprovar(pedidos, ctx, cat)
    assert [p["tempo"] for p in ok] == [0.0, 241.0] and all("1 a cada 4 min" in p["motivo"] for p in nao)
    ok, nao = ev.aprovar([{"tipo": "raiva", "tempo": 10}, {"tipo": "risada", "tempo": 12}], ctx, cat)
    assert len(ok) == 1 and nao[0]["motivo"] == "muito perto de outro efeito"
    # os tetos contam no video final, nao na live
    juntos = [
        {"tipo": "raiva", "tempo": 0.0, "tempo_video": 0.0},
        {"tipo": "raiva", "tempo": 2000.0, "tempo_video": 30.0},
    ]
    assert len(ev.aprovar(juntos, ctx, cat)[0]) == 1
    curtos = [{"tipo": t, "tempo": 10.0 * k} for k, t in enumerate(("raiva", "susto", "risada", "raiva"))]
    ok, nao = ev.aprovar(curtos, ctx, cat, "short")
    assert len(ok) == 2 and "já tem 2 efeitos" in nao[0]["motivo"]


def test_efeito_desligado_ou_que_nao_existe(cat):
    cat["efeitos"]["ironia"]["ligado"] = False
    ok, nao = ev.aprovar([{"tipo": "ironia", "tempo": 1}, {"tipo": "explosao", "tempo": 9}], {"marcadores": [1.0]}, cat)
    assert not ok and [p["motivo"] for p in nao] == ["este efeito está desligado", "efeito que não existe no catálogo"]


def test_sons_nunca_em_cima_de_fala_nem_repetidos(cat):
    fala = [(10.0, 11.0, "olha"), (30.5, 31.0, "caiu")]
    aceitos = [{"tipo": "raiva", "tempo": t} for t in (10.2, 20.0, 30.0, 70.0, 85.0)] + [
        {"tipo": "risada", "tempo": 50.0}
    ]
    sons = ev.sons_dos_efeitos(sorted(aceitos, key=lambda p: p["tempo"]), fala, cat)
    assert [(s["tempo"], s["categoria"]) for s in sons] == [(20.0, "impacto"), (85.0, "impacto")]
    cat["geral"]["som_repete_s"] = 0
    muitos = [{"tipo": "raiva", "tempo": 40.0 + 2 * k} for k in range(8)]
    assert len(ev.sons_dos_efeitos(muitos, [], cat, "short")) == 3


# ------------------------------------------------------------------ o filtro
def test_onde_o_zoom_mira(cat):
    camera = [0.7, 0.0, 0.3, 0.4]
    assert ev.ponto("rosto", camera) == [0.85, 0.2]
    assert ev.ponto("rosto") == ev.ponto("centro") == ev.ponto("acao", camera) == [0.5, 0.5]
    assert ev.ponto("auto", camera, [0.2, 0.9], True) == [0.2, 0.9]  # alguem olhou a tela: vale a acao
    assert ev.ponto("auto", camera, None, True) == [0.85, 0.2] and ev.ponto("auto", camera) == [0.5, 0.5]
    assert ev.ponto("acao", None, [7, -3]) == [1.0, 0.0] and ev.ponto("acao", None, ["x", 1]) == [0.5, 0.5]


def test_efeito_montado_cabe_na_peca_e_so_vale_na_janela(cat):
    f = ev.montar("raiva", 5.0, cat, 5.6, camera=[0, 0, 0.2, 0.2])
    assert (f["a"], f["b"]) == (5.0, 5.6) and f["foco"] == [0.1, 0.1] and f["cor"] == "vermelho"
    assert ev.montar("raiva", 5.4, cat, 5.6) is None
    assert ev.montar("raiva", 5.0, cat, 20.0, forca=0.5)["zoom"] == 1.125
    texto = ev.grafo("a", "b", [f, ev.montar("tristeza", 8.0, cat, 20.0)], 1920, 1080, 30)
    assert texto.count("perspective=") == 2 and texto.count("enable='between(t,5.0000,5.5999)'") == 2
    assert "zoompan" not in texto and ev.grafo("a", "b", [], 1920, 1080, 30) == "[a]null[b]"
    assert "colorbalance" not in texto and "rgbashift" not in texto  # RGB estraga a cor da peca inteira
    so_cor = ev.grafo("a", "b", [ev.montar("falha", 1.0, cat, 9.0)], 1920, 1080, 30)
    assert "hue=s=0.000" in so_cor and "perspective" not in so_cor


def test_zoom_no_jogo_deixa_a_camera_parada(cat):
    camera = [0.7, 0.0, 0.3, 0.3]
    assert ev.montar("confusao", 1.0, cat, 9.0, camera=camera, acao=[0.3, 0.7])["fixa"] == camera
    assert "fixa" not in ev.montar("raiva", 1.0, cat, 9.0, camera=camera)  # o zoom e no proprio rosto
    assert "fixa" not in ev.montar("confusao", 1.0, cat, 9.0, acao=[0.3, 0.7])  # ninguem sabe onde esta a camera
    assert "fixa" not in ev.montar("confusao", 1.0, cat, 9.0, camera=[0, 0, 0.7, 0.7])  # "so conversando"
    assert "fixa" not in ev.montar("falha", 1.0, cat, 9.0, camera=camera)  # sem zoom: congela tudo junto
    cat["geral"]["camera_fixa"] = False
    assert "fixa" not in ev.montar("confusao", 1.0, cat, 9.0, camera=camera, acao=[0.3, 0.7])


def test_a_vinheta_clareia_o_foco_e_nao_o_meio(cat):
    f = ev.montar("tristeza", 1.0, cat, 9.0, camera=[0.7, 0.0, 0.3, 0.4])
    assert f["centro"] == pytest.approx([0.832, 0.224], abs=0.001)  # onde o rosto aparece depois do zoom
    assert ev.montar("tristeza", 1.0, cat, 9.0)["centro"] == [0.5, 0.5]


@pytest.mark.lento
def test_zoom_nao_treme_e_mira_onde_foi_pedido(tmp_path):
    import medir_zoom as mz

    img = tmp_path / "ponto.pgm"
    mz.imagem_com_ponto(img, 1503.4, 291.7)
    f = {"a": 0.0, "b": 2.0, "zoom": 1.10, "modo": "lento", "sobe": 2.0, "foco": [0.5, 0.5]}
    pos, _ = mz.acompanhar(ev.zoom_perspective(f, 30), 2.0, img)
    t = mz.tremor(pos, 1, 59)
    assert t["solavanco"] < 0.3 and t["volta"] == 0  # antes: 3 px de solavanco e o ponto voltava 1,3 px
    # mirando no proprio ponto, ele vai para o meio da tela ou fica o mais perto que da
    f = {"a": 0.5, "b": 1.5, "zoom": 1.5, "modo": "corte", "foco": [1503.4 / 1920, 291.7 / 1080]}
    pos, _ = mz.acompanhar(ev.zoom_perspective(f, 30), 2.0, img)
    assert np.abs(pos[:15] - [1503.4, 291.7]).max() < 1 and np.abs(pos[45:] - [1503.4, 291.7]).max() < 1
    esperado = [(1503.4 - (1920 - 1280)) * 1.5, 291.7 * 1.5]  # encostado no canto direito de cima
    assert np.abs(pos[15:45] - esperado).max() < 1.5


def test_so_o_zoom_leve_volta_macio(cat):
    """O zoom forte sai em corte seco (e o que da o impacto); o leve que sumia de uma vez parecia um erro."""
    macios = {t for t in cat["efeitos"] if "sai" in (ev.montar(t, 1.0, cat, 9.0) or {})}
    assert macios == {"zoom", "risada"}
    assert "sai" not in ev.montar("zoom", 1.0, cat, 3.0)  # acaba junto com a cena: o corte ja esconde a volta


@pytest.mark.lento
def test_a_volta_do_zoom_leve_nao_da_tranco(tmp_path, cat):
    import medir_zoom as mz

    img = tmp_path / "ponto.pgm"
    mz.imagem_com_ponto(img, 1503.4, 291.7)
    for tipo in ("zoom", "risada"):
        f = ev.montar(tipo, 0.4, cat, 9.0)
        pulo, longe = mz.tranco_da_saida(f, img)
        assert longe > 30 and pulo < longe / 4, (tipo, pulo, longe)
        pulo, longe = mz.tranco_da_saida({k: v for k, v in f.items() if k != "sai"}, img)
        assert pulo > longe * 0.9, (tipo, pulo, longe)  # sem a volta macia, some tudo num quadro so


@pytest.mark.lento
@pytest.mark.parametrize("fps", ["30", "30000/1001", "60"])
def test_todo_efeito_do_catalogo_roda_no_ffmpeg_sem_perder_quadro(tmp_path, cat, fps):
    import subprocess
    from fractions import Fraction

    quadros = round(3 * Fraction(fps))
    for tipo in cat["efeitos"]:
        f = ev.montar(tipo, 1.0, cat, 2.5, camera=[0.7, 0, 0.3, 0.3], acao=[0.3, 0.6], reacao=True)
        r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s=426x240:r={fps}:d=3", "-vf",
                            f"format=yuv420p,split[a][b];{ev.grafo('a', 'c', [f], 426, 240, fps)};"
                            "[c][b]blend=all_mode=difference",
                            "-f", "rawvideo", "-"], capture_output=True)  # fmt: skip
        assert r.returncode == 0, f"{tipo}: {r.stderr.decode()[-300:]}"
        dif = np.frombuffer(r.stdout, np.uint8).reshape(-1, 240 * 426 * 3 // 2).max(axis=1)  # brilho e cor
        assert len(dif) == quadros, tipo
        a, b = round(f["a"] * Fraction(fps)), round(f["b"] * Fraction(fps))
        assert dif[: a - 1].max() == 0 and dif[b + 1 :].max() == 0, f"{tipo} mexeu fora da janela"
        assert (dif[a + 5 : b - 2] > 8).all(), f"{tipo} nao mexeu dentro da janela"
