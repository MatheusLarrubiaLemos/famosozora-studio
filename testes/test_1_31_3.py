# Testes da versao 1.31.3, na janela "Revisar antes de publicar": tirar um video da publicacao (issue 41) e escolher o
# dia no calendario (issue 42).
import pytest
from testes.test_studio_unico import _foto, navegador, sem_tarefas  # noqa: F401  (as duas ultimas sao fixtures)

from interface_web import acoes, paginas
from publicacao import fila


@pytest.fixture
def dois(tmp_path, monkeypatch):
    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "configuracoes")
    monkeypatch.setattr(paginas, "_revisoes", {})
    itens = []
    for nome, dia in (("Completo", "02"), ("Top 10", "03")):
        video = tmp_path / f"{nome}.mp4"
        video.write_bytes(b"x")
        itens.append(fila.novo_item("longo", "Dark Souls 2", video, nome, f"2099-01-{dia}T18:00:00-03:00"))
    return itens


def _campos(it, **muda):
    return {it["id"]: {"titulo": it["titulo"], "horario": "02/01/2099 18:00", **muda}}


def test_tirar_um_video_deixa_o_outro_e_nao_apaga_o_arquivo(dois):
    completo, top = dois
    rev = paginas.abrir_revisao(dois)
    r = acoes.executar("revisao_mudar", {"id": rev["id"], "campos": _campos(completo, titulo="Outro"), "tirar": top["id"]})
    assert [i["titulo"] for i in r["revisao"]["itens"]] == ["Outro"]
    assert paginas._revisoes[rev["id"]] == [completo]  # e o que o Confirmar manda
    assert paginas.Path(top["video"]).exists()


def test_nao_tira_o_ultimo_nem_quando_uma_data_esta_errada(dois):
    completo, top = dois
    rev = paginas.abrir_revisao(dois)
    r = acoes.executar("revisao_mudar", {"id": rev["id"], "campos": _campos(completo, horario="xx"), "tirar": top["id"]})
    assert r.get("aviso") and len(paginas._revisoes[rev["id"]]) == 2  # data errada: nada muda pela metade
    acoes.executar("revisao_mudar", {"id": rev["id"], "campos": {}, "tirar": top["id"]})
    r = acoes.executar("revisao_mudar", {"id": rev["id"], "campos": {}, "tirar": completo["id"]})
    assert "Cancelar" in r["aviso"] and paginas._revisoes[rev["id"]] == [completo]


@pytest.mark.lento
def test_calendario_e_tirar_na_tela(navegador, dois, monkeypatch):  # noqa: F811
    from interface_web import conferencia

    monkeypatch.setattr(conferencia, "medir", lambda itens, de_novo=False: "")
    pag = navegador
    rev = paginas.abrir_revisao(dois)
    pag.evaluate("(r) => { app.janelas.publicar(r); }", rev)
    pag.locator(".pub-item").nth(1).click()
    pag.locator(".pub-item.escolhido", has_text="Top 10").wait_for()
    pag.evaluate("HTMLInputElement.prototype.showPicker = function () { window.abriu = this.value; }")
    pag.click("[data-calendario]")
    assert pag.evaluate("window.abriu") == "2099-01-03"  # abre no dia que ja estava na caixa
    pag.evaluate("""() => { const d = document.querySelector("[data-dia-calendario]");
        d.value = "2099-01-15"; d.dispatchEvent(new Event("change", { bubbles: true })); }""")
    pag.locator(".pub-item.escolhido", has_text="15/01").wait_for()
    assert pag.input_value("[name=horario]") == "15/01/2099 18:00"  # a hora fica
    assert dois[1]["horario"].startswith("2099-01-15T18:00")
    _foto(pag, "revisar")
    pag.click("[data-tirar]")
    pag.locator(".pub-item").nth(1).wait_for(state="detached")
    assert pag.input_value("[name=titulo]") == "Completo" and pag.locator("[data-tirar]").count() == 0
    assert "vídeos" not in pag.inner_text(".janela-topo h2")
    assert paginas._revisoes[rev["id"]] == [dois[0]]


@pytest.mark.lento
def test_o_calendario_de_verdade_abre_sem_erro(navegador, dois, monkeypatch):  # noqa: F811
    """Com o showPicker do proprio navegador: ele recusa (erro na tela) se a caixa da data nao puder abrir."""
    from interface_web import conferencia

    monkeypatch.setattr(conferencia, "medir", lambda itens, de_novo=False: "")
    navegador.evaluate("(r) => { app.janelas.publicar(r); }", paginas.abrir_revisao(dois))
    navegador.click("[data-calendario]")
    navegador.wait_for_timeout(300)  # a fixture confere no fim que nao houve erro
