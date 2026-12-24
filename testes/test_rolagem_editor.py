# A barra de rolagem embaixo da trilha do editor, num navegador de verdade: arrastar, clicar, rodinha, e a trilha não
# voltar sozinha para o ponto do vídeo quando ele está tocando.
import shutil
from pathlib import Path

import pytest

DURACAO = 53311.0  # 14h48min31s


@pytest.fixture
def editor():
    sync = pytest.importorskip("playwright.sync_api")
    from interface_web import servidor
    from nucleo.comum import PASTA_SHORTS, gravar_json

    pasta = PASTA_SHORTS / "Live da rolagem"
    (pasta / "analise").mkdir(parents=True, exist_ok=True)
    gravar_json(pasta / "projeto.json", {"video": str(pasta / "nao_existe.mp4"), "duracao": DURACAO})
    trechos = [{"inicio": k * 900 + 60, "fim": k * 900 + 700, "acao": "cortar", "motivo": "silencio", "origem": "auto"}
               for k in range(59)]  # fmt: skip
    gravar_json(pasta / "edicao.json", {"versao": 3, "remover": [], "capitulos": [], "trechos": trechos,
                                        "marcadores": []})  # fmt: skip
    motor = servidor.iniciar()
    with sync.sync_playwright() as p:
        chromium = Path("/opt/pw-browsers/chromium")
        nav = p.chromium.launch(**({"executable_path": str(chromium)} if chromium.exists() else {"channel": "msedge"}))
        pag = nav.new_page(viewport={"width": 1440, "height": 860})
        pag.goto(f"http://127.0.0.1:{motor.server_address[1]}/?p=Live%20da%20rolagem")
        pag.wait_for_function("window.app && app.editor && app.editor.linha.duracao > 50000")
        yield pag
        nav.close()
    motor.shutdown()
    shutil.rmtree(pasta, ignore_errors=True)


def _ini(pag):
    pag.wait_for_timeout(80)
    return pag.evaluate("app.editor.linha.ini")


@pytest.mark.lento
def test_barra_de_rolagem_da_trilha(editor):
    pag, barra, pega = editor, "#linha-rolagem", "#linha-rolagem-pega"
    pag.wait_for_timeout(200)
    b, p = pag.locator(barra).bounding_box(), pag.locator(pega).bounding_box()
    assert abs(p["width"] - b["width"]) < 1, "a live inteira aparece: a pega ocupa a barra toda"
    for larg, alt in ((1440, 860), (1100, 660)):  # a menor janela que o Studio deixa tambem mostra a barra
        pag.set_viewport_size({"width": larg, "height": alt})
        pag.wait_for_timeout(80)
        b = pag.locator(barra).bounding_box()
        assert b["y"] + b["height"] <= alt and b["x"] + b["width"] <= larg
    pag.set_viewport_size({"width": 1440, "height": 860})

    pag.evaluate("app.editor.linha.definirZoom(0.6)")
    assert _ini(pag) == 0
    b, p = pag.locator(barra).bounding_box(), pag.locator(pega).bounding_box()
    assert 36 <= p["width"] < b["width"] / 2
    y, x = p["y"] + p["height"] / 2, p["x"] + p["width"] / 2
    pag.mouse.move(x, y)
    pag.mouse.down()
    pag.mouse.move(b["x"] + b["width"] / 2, y, steps=5)
    pag.mouse.up()
    assert abs(_ini(pag) / DURACAO - 0.5) < 0.05, "arrastou para o meio"

    # tocando no comeco da live: a trilha fica onde voce deixou, e volta a seguir quando voce escolhe um ponto
    meio = _ini(pag)
    pag.evaluate("app.editor.linha.definirTempo(5, true)")
    assert _ini(pag) == meio
    pag.evaluate("app.editor.pular(5); app.editor.linha.definirTempo(5.1, true)")
    assert _ini(pag) < 10

    pag.mouse.click(b["x"] + b["width"] * 0.6, y)  # clicar na barra leva para aquele ponto
    ponto = _ini(pag)
    assert abs(ponto / DURACAO - 0.6) < 0.05
    pag.mouse.wheel(0, 500)  # a rodinha em cima da barra tambem anda
    assert _ini(pag) > ponto
    pag.mouse.click(b["x"] + 2, y)
    assert _ini(pag) == 0


@pytest.mark.lento
def test_salvar_oferece_a_revisao(editor):
    pag = editor
    pag.evaluate("window.pediu = null; app.janelas.revisarEpisodio = (nome) => { window.pediu = nome; }")
    pag.evaluate("app.editor.definirAcao(0, 'manter')")
    pag.wait_for_function("!document.querySelector('#ed-salvar').disabled")
    pag.click("#ed-salvar")
    botao = pag.locator(".aviso-canto.ok button", has_text="Revisar e gerar")
    botao.click()
    assert pag.evaluate("window.pediu") == "Live da rolagem"
    pag.evaluate("app.editor.definirAcao(0, 'cortar')")
    pag.wait_for_function("!document.querySelector('#ed-salvar').disabled")
    pag.wait_for_timeout(300)
    antes = pag.locator(".aviso-canto.ok").count()
    pag.evaluate("app.editor.salvar(true)")  # a propria revisao mandou salvar: nao oferece de novo
    assert pag.locator(".aviso-canto.ok").count() == antes and pag.inner_text("#ed-salvar") == "Salvo"
