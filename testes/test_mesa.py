# A tela da trilha (1.28.0, interface_web/mesa.py + web/mesa.js): a live e a serie na mesma tela. O que se confere: o que vai
# para o video e o que ficou de fora batem com a geracao, o lugar em que um pedaco de fora ENTRA e o lugar em que ele entra
# mesmo, por e tirar voltam ao que era, e, num navegador de verdade, clicar, ver onde entra, por, tirar, desfazer e tocar.
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from testes.test_tela_episodio import DUR, editar, live, trecho, ver  # noqa: F401  (live = a fixture)

MOMENTOS = [
    {"inicio": 155.0, "fim": 185.0, "nota": 9, "titulo": "o moleque do pão"},
    {"inicio": 325.0, "fim": 345.0, "nota": 8, "titulo": "a jangada afunda"},
    {"inicio": 415.0, "fim": 440.0, "nota": 6, "titulo": "a conta de luz"},
    {"inicio": 895.0, "fim": 915.0, "nota": 9.5, "titulo": "abre o portão"},
]


def mesa(acao, nome, tipo="live", **dados):
    from interface_web import acoes

    r = acoes.executar(acao, {"p": nome, "tipo": tipo, **dados})
    assert r["ok"], r
    return r


@pytest.fixture
def melhores(live, monkeypatch):  # noqa: F811
    """A live de 20 min na versao "Melhores momentos": ficaram o pao e o portao; a jangada e a conta de luz sairam."""
    from autoedit import melhores_momentos

    monkeypatch.setattr(melhores_momentos, "guardados", lambda _p: MOMENTOS)
    ficam = [(155, 185), (895, 915)]
    pontas = [0, *(t for par in ficam for t in par), DUR]
    editar(
        live,
        versao_edicao="melhores",
        trechos=[trecho(a, b, motivo="fora_melhores") for a, b in zip(pontas[::2], pontas[1::2])],
    )
    return live


def titulos(lista):
    return [p["titulo"] for p in lista]


def test_live_mostra_o_que_vai_o_que_ficou_e_onde_entra(melhores):
    d = mesa("mesa_abrir", melhores.name)
    assert titulos(d["pecas"]) == ["o moleque do pão", "abre o portão"]
    assert titulos(d["fora"]) == ["a jangada afunda", "a conta de luz"]  # do melhor para o pior
    assert [p["entra"] for p in d["fora"]] == [1, 1]
    assert d["duracao"] == pytest.approx(ver(melhores)["duracao"]) and "deixei" in d["fiz"][0]


def test_live_por_entra_onde_a_tela_disse_e_tirar_volta(melhores):
    antes = mesa("mesa_abrir", melhores.name)
    for quer in list(antes["fora"]):
        d = mesa("mesa_mudar", melhores.name, op="por", **{c: quer[c] for c in ("id", "inicio", "fim")})
        assert titulos(d["pecas"])[quer["entra"]] == quer["titulo"], titulos(d["pecas"])
        assert d["duracao"] > antes["duracao"] + 0.7 * quer["segundos"]
        p = d["pecas"][quer["entra"]]
        d = mesa("mesa_mudar", melhores.name, op="tirar", **{c: p[c] for c in ("id", "inicio", "fim")})
        assert titulos(d["pecas"]) == titulos(antes["pecas"]) and quer["titulo"] in titulos(d["fora"])
        for _ in range(2):
            d = mesa("mesa_mudar", melhores.name, op="desfazer")
        assert d["duracao"] == antes["duracao"] and not d["desfazer"]


def test_live_ajustar_as_pontas_e_exato_e_nao_corta_palavra(melhores):
    p = mesa("mesa_abrir", melhores.name)["pecas"][0]
    d = mesa("mesa_mudar", melhores.name, op="ajustar", inicio=p["inicio"], fim=p["fim"], valor=[-1, 0])["pecas"][0]
    assert d["inicio"] == pytest.approx(p["inicio"] - 1, abs=0.1) and d["fim"] == pytest.approx(p["fim"], abs=0.05)
    e = mesa("mesa_mudar", melhores.name, op="ajustar", inicio=d["inicio"], fim=d["fim"], valor=[0, -1])["pecas"][0]
    assert e["fim"] == pytest.approx(d["fim"] - 1, abs=0.1) and e["inicio"] == pytest.approx(d["inicio"], abs=0.05)
    from interface_web import acoes

    r = acoes.executar("mesa_mudar", {"p": melhores.name, "tipo": "live", "op": "ajustar", "inicio": 155, "fim": 185,
                                      "valor": [29, 0]})  # fmt: skip
    assert not r["ok"] and "menos de 3 segundos" in r["aviso"]


def test_live_completa_mostra_cada_corte_embaixo(live):  # noqa: F811
    editar(live, trechos=[trecho(200, 255), trecho(500, 890, motivo="papo_fora")])
    d = mesa("mesa_abrir", live.name)
    assert len(d["pecas"]) >= 3 and all(b["inicio"] > a["fim"] for a, b in zip(d["pecas"], d["pecas"][1:]))
    grande = max(d["fora"], key=lambda p: p["segundos"])
    assert grande["porque"] and d["pecas"][grande["entra"]]["inicio"] >= grande["fim"] - 0.1


def test_serie_cada_reserva_entra_no_lugar_prometido(serie_na_tela):
    p = serie_na_tela.name
    d = mesa("mesa_abrir", p, "serie")
    assert len(d["pecas"]) == 9 and len(d["fora"]) == 3 and d["ordenar"] and "Escolhi 9 momentos" in d["fiz"][0]
    for quer in d["fora"]:
        novo = mesa("mesa_mudar", p, "serie", op="por", id=quer["id"])
        assert novo["pecas"][quer["entra"]]["id"] == quer["id"]
        mesa("mesa_mudar", p, "serie", op="desfazer")
    k = d["pecas"][0]["id"]
    zoom = next(
        e
        for e in mesa("mesa_mudar", p, "serie", op="efeito", id=k, tempo="camera")["pecas"][0]["efeitos"]
        if e["id"] == "camera"
    )
    assert zoom["ligado"] != next(e for e in d["pecas"][0]["efeitos"] if e["id"] == "camera")["ligado"]
    novo = mesa("mesa_mudar", p, "serie", op="mover", id=k, valor=1)
    assert novo["pecas"][1]["id"] == k


def test_avisos_iguais_viram_um_so():
    from interface_web.serie import _avisos

    iguais = [
        f"Episódio {k}: Não achei o outro no fim do vídeo (parecido 14%): tirei os últimos 31 s por garantia."
        for k in range(1, 30)
    ]
    r = _avisos({"avisos": [*iguais, "outra coisa"], "analise": {}})
    assert r[0] == "outra coisa" and len(r) == 2 and "Em 29 episódios" in r[1]


@pytest.fixture
def navegador(monkeypatch, tmp_path):
    sync = pytest.importorskip("playwright.sync_api")
    if not shutil.which("ffmpeg"):
        pytest.skip("precisa do ffmpeg")
    from interface_web import abertura, acoes, episodio, servidor

    filme = tmp_path / "live.webm"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=96x54:r=2", "-t", str(DUR), "-g", "4",
                    "-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8", str(filme)], check=True)  # fmt: skip
    monkeypatch.setattr(abertura, "_novidades", lambda: "")  # a janelinha de novidades abre por cima na primeira vez
    monkeypatch.setattr(episodio, "_video", lambda _p: str(filme))
    monkeypatch.setattr(acoes, "_arquivo_permitido", lambda c: filme)
    motor = servidor.iniciar()
    with sync.sync_playwright() as p:
        chromium = Path("/opt/pw-browsers/chromium")
        nav = p.chromium.launch(
            ignore_default_args=["--hide-scrollbars"],
            **({"executable_path": str(chromium)} if chromium.exists() else {"channel": "msedge"}),
        )
        pag = nav.new_page(viewport={"width": 1440, "height": 860})
        pag.erros = []
        pag.on("pageerror", lambda e: pag.erros.append(str(e)))
        pag.goto(f"http://127.0.0.1:{motor.server_address[1]}/")
        pag.wait_for_function("window.app && app.janelas")
        yield pag
        nav.close()
    motor.shutdown()
    assert not pag.erros


def _foto(pag, nome):
    if os.environ.get("FOTOS"):
        pag.wait_for_timeout(500)
        pag.screenshot(path=f"{os.environ['FOTOS']}/{nome}.png")


TEMPO = "document.querySelector('[data-video]').currentTime"


@pytest.mark.lento
def test_live_na_tela(melhores, navegador):
    pag = navegador
    pag.evaluate("(n) => { app.janelas.revisarEpisodio(n); }", melhores.name)
    pag.locator(".mesa-bloco").first.wait_for()
    assert pag.locator(".mesa-bloco").count() == 2 and "O que eu já fiz" in pag.inner_text(".mesa-lado")
    pag.wait_for_function(f"{TEMPO} > 154")
    _foto(pag, "live_1")
    pag.locator(".mesa-carta", has_text="jangada").click()  # de fora: mostra onde entra e toca o pedaco
    assert "Entre “o moleque do pão” e “abre o portão”" in pag.inner_text(".mesa-onde")
    x = [pag.locator(s).bounding_box()["x"] for s in (".mesa-bloco >> nth=0", ".mesa-vaga", ".mesa-bloco >> nth=1")]
    assert x == sorted(x)
    pag.wait_for_function(f"{TEMPO} > 325 && {TEMPO} < 346")
    _foto(pag, "live_2")
    pag.click('[data-b="emenda"]')  # os 3 s antes, o pedaco e os 3 s depois
    pag.wait_for_function(f"{TEMPO} > 181 && {TEMPO} < 186")
    pag.wait_for_function(f"{TEMPO} > 324 && {TEMPO} < 346", timeout=9000)
    pag.click('[data-b="por"]')
    pag.wait_for_function("document.querySelectorAll('.mesa-bloco').length === 3")
    assert "jangada" in pag.inner_text(".mesa-bloco.ativo") and "2 de 3" in pag.inner_text(".mesa-selo")
    pag.wait_for_function(f"Math.abs({TEMPO} - 325) < 1")  # o video vai para o pedaco que entrou
    assert "Pus no vídeo" in pag.inner_text("[data-recado]")
    _foto(pag, "live_3")
    pag.click('[data-b="tirar"]')
    pag.wait_for_function("document.querySelectorAll('.mesa-bloco').length === 2")
    pag.locator('.janela-pe [data-b="desfazer"]').click()
    pag.wait_for_function("document.querySelectorAll('.mesa-bloco').length === 3")
    for larg, alt in ((1100, 660), (1920, 1040)):  # na menor janela tudo continua a mao
        pag.set_viewport_size({"width": larg, "height": alt})
        _foto(pag, f"live_{larg}")
        for s in (".mesa-quadro", ".mesa-fora", '[data-b="gerar"]'):
            b = pag.locator(s).bounding_box()
            assert b["height"] > 30 and b["y"] + b["height"] <= alt, (s, larg, b)
    pag.click('[data-b="lista"]')
    pag.locator(".epi-lista").wait_for()
    pag.click('[data-b="trilha"]')
    pag.locator(".mesa-bloco").first.wait_for()


@pytest.mark.lento
def test_o_video_toca_um_pedaco_atras_do_outro(melhores, navegador):
    pag = navegador
    pag.evaluate("(n) => { app.janelas.revisarEpisodio(n); }", melhores.name)
    pag.locator(".mesa-bloco").first.wait_for()
    b = pag.locator(".mesa-bloco").first.bounding_box()
    pag.mouse.click(b["x"] + 10, b["y"] + 40)
    pag.wait_for_function("document.querySelector('.mesa-bloco.ativo')")
    pag.mouse.click(
        b["x"] + b["width"] * 0.95, b["y"] + 40
    )  # no pedaco ja escolhido, clicar no fim pula para o fim dele
    pag.wait_for_function(f"{TEMPO} > 182")
    pag.wait_for_function(f"{TEMPO} > 894", timeout=9000)  # acabou o primeiro: (cartao) e o segundo
    pag.wait_for_function("document.querySelector('[data-tocando]').textContent === 'abre o portão'")


@pytest.mark.lento
def test_serie_na_tela_nova(serie_na_tela, navegador):
    pag = navegador
    pag.evaluate("(n) => { app.janelas.revisarSerie(n); }", serie_na_tela.name)
    pag.locator(".mesa-bloco").first.wait_for()
    assert pag.locator(".mesa-bloco").count() == 9
    _foto(pag, "serie_1")
    pag.locator(".mesa-carta").first.click()
    pag.locator(".mesa-vaga").wait_for()
    _foto(pag, "serie_2")
    pag.locator(".mesa-vaga").click()  # clicar na vaga tambem poe
    pag.wait_for_function("document.querySelectorAll('.mesa-bloco').length === 10")
    nome = pag.inner_text(".mesa-lado h3")
    pag.click('[data-b="depois"]')
    pag.wait_for_function("document.querySelector('.mesa-selo') && !document.querySelector('.mesa-ocupada')")
    assert pag.inner_text(".mesa-lado h3") == nome
    _foto(pag, "serie_3")
