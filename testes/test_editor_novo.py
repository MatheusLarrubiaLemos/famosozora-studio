# O editor de video e a revisao dos Shorts nas telas novas (1.30.0): tudo o que so existia no Studio de antes. Os rapidos
# chamam o motor (interface_web/cortes.py e som_do_short.py); os lentos mexem de verdade num navegador, com um video de
# amostra (FOTOS=pasta guarda uma foto de cada tela).
import shutil

import pytest
from testes.amostra_autoedit import gerar
from testes.test_studio_unico import _foto, acao, navegador, sem_tarefas  # noqa: F401

from nucleo.comum import PASTA_SHORTS, gravar_json, ler_json

NOME = "Live do editor"


def _montar(pasta, video="nao_existe.mp4", palavras=None):
    """Um projeto com 3 sugestoes, uma fala por segundo e um Short pronto (de 5 a 25 s) com duas vozes."""
    (pasta / "prontos").mkdir(parents=True, exist_ok=True)
    gravar_json(pasta / "projeto.json", {"video": str(video), "duracao": 180})
    palavras = palavras or [{"i": k + 0.2, "f": k + 0.7, "p": f"fala{k}"} for k in range(180)]
    segs = [{"inicio": w["i"], "fim": w["f"], "texto": w["p"], "palavras": [w]} for w in palavras]
    gravar_json(pasta / "transcricao.json", {"segmentos": segs})
    trechos = [{"inicio": a, "fim": b, "acao": "cortar", "motivo": m, "origem": "auto"}
               for a, b, m in ((30, 60, "silencio"), (60, 80, "sem_jogo"), (115, 120, "papo_fora"))]  # fmt: skip
    gravar_json(pasta / "edicao.json", {"versao": 3, "remover": [], "capitulos": [], "trechos": trechos, "marcadores": []})
    gravar_json(pasta / "cortes.json", {"cortes": [{"n": 1, "inicio": 5, "fim": 25, "titulo": "Um", "nota": 8, "clima": "epico"}]})
    gravar_json(pasta / "prontos" / "publicacao.json", {"shorts": [{"n": 1, "arquivo": "01 - Um.mp4", "titulo": "Um", "duracao": 20}]})
    do_short = [{**w, "s": 0 if w["i"] < 15 else 1} for w in palavras if 5 <= w["i"] < 25]
    (pasta / "legendas").mkdir(exist_ok=True)
    gravar_json(pasta / "legendas" / "01_original.json", {"n": 1, "arquivo": "01 - Um.mp4", "inicio": 5, "fim": 25, "palavras": do_short})
    return pasta


@pytest.fixture
def live():
    pasta = _montar(PASTA_SHORTS / NOME)
    yield pasta
    shutil.rmtree(pasta, ignore_errors=True)


@pytest.fixture
def sons(monkeypatch, tmp_path):
    """Uma musica e um efeito de mentira na pasta deste PC."""
    from shorts import biblioteca

    pastas = {"musica": tmp_path / "musicas", "efeito": tmp_path / "efeitos"}
    for tipo, categoria in (("musica", "epico"), ("musica", "calmo"), ("efeito", "impacto")):
        (pastas[tipo] / categoria).mkdir(parents=True, exist_ok=True)
        (pastas[tipo] / categoria / f"som {categoria}.mp3").write_bytes(b"x")
    monkeypatch.setattr(biblioteca, "_bases", lambda tipo: [pastas[tipo]])
    monkeypatch.setattr(biblioteca, "preparar_pastas", lambda: None)
    return pastas


def _editor():
    from interface_web import servidor

    return servidor.dados_editor(PASTA_SHORTS / NOME)


def _mudar(est, op, **dados):
    r = acao("editor_mudar", p=NOME, estado=est, op=op, **dados)
    if "trechos" in r:
        est = {**est, **{k: r[k] for k in ("trechos", "marcadores", "introducao", "episodios")}}
    return est, r


# ================================================================== o editor
def test_cortar_dividir_aceitar_e_apagar(live):
    est = _editor()
    assert est["duracao_final"] == pytest.approx(180 - 55)
    est, r = _mudar(est, "cortar", a=100, b=90)  # de tras para a frente tambem vale
    meu = r["selecionado"]
    assert (est["trechos"][meu]["inicio"], est["trechos"][meu]["fim"], est["trechos"][meu]["origem"]) == (90, 100, "manual")
    assert r["duracao_final"] == pytest.approx(180 - 65)
    est, r = _mudar(est, "dividir", t=95)
    assert sorted(t["inicio"] for t in est["trechos"]) == [30, 60, 90, 95, 115]
    est, r = _mudar(est, "apagar", k=r["selecionado"])
    assert r["duracao_final"] == pytest.approx(180 - 60)
    k = next(k for k, t in enumerate(est["trechos"]) if t["motivo"] == "sem_jogo")
    est, r = _mudar(est, "acao", k=k, como="acelerar", velocidade=2)
    assert r["duracao_final"] == pytest.approx(180 - 50)
    est, r = _mudar(est, "recusar", k=k)
    assert r["duracao_final"] == pytest.approx(180 - 40)
    est, r = _mudar(est, "aceitar_tipo", motivo="papo_fora")
    assert next(t for t in est["trechos"] if t["motivo"] == "papo_fora")["revisado"] and "1 sugest" in r["recado"]
    assert "curto" in acao("editor_mudar", p=NOME, estado=est, op="cortar", a=1, b=1.01)["aviso"]
    assert ler_json(live / "edicao.json")["trechos"][1]["acao"] == "cortar", "nada e gravado antes do Salvar"


def test_introducao_protege_e_pergunta(live):
    est, r = _mudar(_editor(), "introducao", a=2, b=12)
    assert est["introducao"] and any(p["inicio"] <= 5 <= p["fim"] for p in r["protegidos"])
    _, r = _mudar(est, "cortar", a=4, b=8)
    assert "protegido" in r["pergunta"] and "trechos" not in r
    est, r = _mudar(est, "cortar", a=4, b=8, forcar=True)
    assert any(t["inicio"] == 4 for t in est["trechos"])


def test_marcadores_e_short_daqui(live):
    est, _ = _mudar(_editor(), "marcador", t=70, tipo="capitulo", texto="Boss")
    est, r = _mudar(est, "short", t=130)
    assert "Short 2 criado" in r["recado"] and len(ler_json(live / "cortes.json")["cortes"]) == 2
    assert [m["tipo"] for m in sorted(est["marcadores"], key=lambda m: m["tempo"])] == ["capitulo", "short"]
    from interface_web import servidor

    servidor.salvar(live, est["trechos"], est["marcadores"], "padrao")
    assert [c["titulo"] for c in ler_json(live / "edicao.json")["capitulos"]] == ["Boss"]
    est, _ = _mudar(est, "marcador_tirar", t=70)  # tirar o marcador tira o capitulo que veio dele
    servidor.salvar(live, est["trechos"], est["marcadores"], "padrao")
    assert ler_json(live / "edicao.json")["capitulos"] == []


def test_episodios_dividir_aprovar_e_gerar_so_os_aprovados(live, monkeypatch, sem_tarefas):  # noqa: F811
    from interface_web import acoes, servidor

    est, r = _mudar(_editor(), "ep_dividir", t=90)
    assert len(r["lista_episodios"]) == 2 and all(e["curto"] for e in r["lista_episodios"])
    assert sum(e["duracao"] for e in r["lista_episodios"]) == pytest.approx(r["duracao_final"], abs=0.01)
    servidor.salvar(live, est["trechos"], [], None, episodios=est["episodios"], serie=True)
    assert ler_json(live / "edicao.json")["serie"] is True and len(_editor()["lista_episodios"]) == 2
    assert "aprovado" in acao("episodios_gerar", p=NOME)["aviso"]
    est, _ = _mudar(est, "ep_titulo", k=1, titulo="O chefe")
    est, r = _mudar(est, "ep_aprovar", k=1, sim=True)
    assert r["lista_episodios"][1]["titulo"] == "O chefe"
    servidor.salvar(live, est["trechos"], [], None, episodios=est["episodios"])
    chamadas = []
    monkeypatch.setattr(acoes, "gerar_episodio", lambda *a: chamadas.append(a) or type("T", (), {"id": "t1"})())
    assert acao("episodios_gerar", p=NOME)["quantos"] == 1
    assert chamadas == [(NOME, "--episodio", "2")]
    assert any("introdução" in a for a in acao("episodios_antes", p=NOME, estado=_editor())["avisos"])
    est, r = _mudar(est, "ep_juntar", k=0)
    assert len(r["lista_episodios"]) == 1


def test_sem_analise_explica_e_sem_copia_leve_usa_o_original(live):
    d = _editor()
    assert d["analisado"] is False and d["tem_video"] is False
    assert "não foi analisada" in _mudar(d, "cortar_mais")[1]["aviso"]
    original = live / "original.mp4"
    original.write_bytes(b"x")
    gravar_json(live / "projeto.json", {"video": str(original), "duracao": 180})
    assert _editor()["tem_video"] is True


# ================================================================== o Short
def test_ajustar_o_corte_do_short(live, monkeypatch):
    from autoedit import analisar

    original = live / "original.mp4"
    original.write_bytes(b"x")
    gravar_json(live / "projeto.json", {"video": str(original), "duracao": 180})
    monkeypatch.setattr(analisar, "analisar_janela", lambda *a: {"som": None})
    d = acao("corte_abrir", p=NOME, n=1)
    assert (d["inicio"], d["fim"], d["limites"], d["novo"]) == (0, 35, [5, 25], True) and d["falas"]
    est = {"trechos": d["trechos"], "limites": d["limites"], "marcadores": []}
    r = acao("corte_mudar", p=NOME, n=1, estado=est, op="limite", lado="fim", t=30, livre=True)
    assert r["limites"] == [5, 30]
    est.update(limites=r["limites"], trechos=r["trechos"])
    r = acao("corte_mudar", p=NOME, n=1, estado=est, op="cortar", a=10, b=14)
    assert r["duracao_final"] == pytest.approx(21, abs=0.1)
    est.update(trechos=r["trechos"])
    assert acao("corte_salvar", p=NOME, n=1, estado=est)["ok"]
    d = acao("corte_abrir", p=NOME, n=1)
    assert d["limites"] == [5, 30] and d["novo"] is False and len(d["trechos"]) == 1
    assert ler_json(live / "cortes.json")["cortes"][0]["titulo"] == "Um"


def test_quem_fala_e_som_so_gravam_no_salvar(live, sons, config_temporaria):
    from shorts import edicao, pessoas

    pessoas.adicionar("Pedro", "#FFAA00")
    d = acao("legenda_abrir", p=NOME, n=1)
    assert "Pedro" in d["pessoas"] and d["ligacoes"] == {}
    r = acao("legenda_mudar", p=NOME, n=1, palavras=d["palavras"], censurar=False, ligacoes={}, op="voz", k=0, valor={"voz": "1", "pessoa": "Pedro"})
    assert r["ligacoes"] == {"1": "Pedro"} and {x["quem"] for x in r["linhas"]} == {"FamosoZora", "Pedro"}
    r2 = acao("legenda_mudar", p=NOME, n=1, palavras=r["palavras"], censurar=False, ligacoes=r["ligacoes"], op="quem", k=0, valor="Pedro")
    assert r2["linhas"][0]["quem"] == "Pedro" and not r2["linhas"][0]["pela_voz"]

    s = acao("som_abrir", p=NOME, n=1, palavras=r2["palavras"], ligacoes=r2["ligacoes"])
    assert [(v["nome"], v["pessoa"]) for v in s["vozes"]] == [("Voz 1", "FamosoZora"), ("Voz 2", "Pedro")]

    def mudar(op, **mais):
        nonlocal s
        s = acao("som_mudar", p=NOME, n=1, edicao=s["edicao"], palavras=r2["palavras"], op=op, **mais)
        return s["som"]

    assert mudar("musica", arquivo="calmo/som calmo.mp3")["musica"]["arquivo"] == "calmo/som calmo.mp3"
    assert mudar("sortear")["musica"]["arquivo"] == "epico/som epico.mp3"  # a do clima do Short
    assert mudar("volume_musica", valor="30")["musica"]["volume"] == 30
    som = mudar("efeito_novo", arquivo="impacto/som impacto.mp3", no_video=10.3)
    assert som["efeitos"][0]["tempo"] == pytest.approx(5.3, abs=0.2) and som["efeitos"][0]["na_fala"] and som["avisos"]
    assert mudar("efeito_volume", k=0, valor=50)["efeitos"][0]["volume"] == 50
    assert "não é um número" in acao("som_mudar", p=NOME, n=1, edicao=s["edicao"], op="efeito_tempo", k=0, valor="oi")["aviso"]
    assert edicao.ler_edicao(live, 1) is None and pessoas.ler_ligacoes(live, 1) == {}

    assert acao("legenda_salvar", p=NOME, n=1, palavras=r2["palavras"], censurar=False, ligacoes=r2["ligacoes"], edicao=s["edicao"])["ok"]
    assert pessoas.ler_ligacoes(live, 1) == {"1": "Pedro"}
    assert edicao.ler_edicao(live, 1)["efeitos"][0]["volume"] == 0.5
    s = acao("som_mudar", p=NOME, n=1, edicao=s["edicao"], palavras=[], op="restaurar")
    acao("legenda_salvar", p=NOME, n=1, palavras=r2["palavras"], censurar=False, ligacoes={}, edicao=s["edicao"])
    assert edicao.ler_edicao(live, 1) is None, "igual a sugestao: nao guarda copia"


def test_excluir_um_short(live, monkeypatch):
    from nucleo import limpeza

    foi = []
    (live / "prontos" / "01 - Um.mp4").write_bytes(b"x")
    monkeypatch.setattr(limpeza, "mandar_para_lixeira", lambda arqs: foi.extend(arqs) or True)
    assert acao("short_excluir", p=NOME, n=1)["arquivo"] == "01 - Um.mp4" and not foi
    assert "Lixeira" in acao("short_excluir", p=NOME, n=1, fazer=True)["texto"]
    assert foi and ler_json(live / "prontos" / "publicacao.json")["shorts"] == []


# ================================================================== pedidos ao Claude e analisar varias
def test_colar_a_resposta_do_claude(live):
    from interface_web import servidor

    r = acao("claude_colar", p=NOME, tipo="edicao", texto='Aqui está: {"cortes": [{"inicio": "00:02:30", "fim": "00:02:50", "motivo": "pausa para o banheiro"}], "capitulos": []}')
    assert "gravada" in r.get("texto", ""), r
    assert (live / "edicao_anterior.json").exists()
    assert "Não achei a lista" in acao("claude_colar", p=NOME, tipo="cortes", texto="oi")["aviso"]
    assert "Cole a resposta" in acao("claude_colar", p=NOME, tipo="cortes", texto=" ")["aviso"]
    assert servidor.dados_editor(live)["duracao"] == 180


def test_analisar_varias_uma_depois_da_outra(live, monkeypatch, sem_tarefas):  # noqa: F811
    from testes.test_studio_unico import _esperar

    from shorts import lote

    feitas = []

    def rodar(args, cancelar, ao_ler):
        feitas.append(args)
        return (1, ["deu ruim"]) if len(feitas) == 1 else (0, [])

    monkeypatch.setattr(lote, "rodar_processo", rodar)
    r = acao("analisar_varias", nomes=[NOME, NOME], sem_claude=True)
    t = sem_tarefas._tarefas[r["tarefa"]]
    assert _esperar(lambda: t.fim is not None) and t.fim == 0
    assert len(feitas) == 2 and feitas[0][0] == "autoedit.analisar" and feitas[0][-1] == "--sem-claude"
    assert "1 de 2" in t.aviso_final and "deu ruim" in t.aviso_final


def test_soltar_so_aceita_video(tmp_path):
    video, texto = tmp_path / "live.mkv", tmp_path / "nota.txt"
    video.write_bytes(b"x")
    texto.write_text("x")
    assert acao("videos_soltos", caminhos=[str(video), str(texto)])["videos"] == [str(video)]
    assert "vídeos" in acao("videos_soltos", caminhos=[str(texto)])["aviso"]


# ================================================================== clicando de verdade
@pytest.fixture(scope="module")
def amostra(tmp_path_factory):
    return gerar(tmp_path_factory.mktemp("amostra") / "live.mp4")


@pytest.fixture
def live_de_verdade(amostra):
    from autoedit.analisar import analisar_longo

    pasta = _montar(PASTA_SHORTS / NOME, amostra["video"], amostra["palavras"])
    antes = (pasta / "edicao.json").read_bytes()
    analisar_longo(pasta, usar_claude=False, avisar=lambda *a: None)
    (pasta / "edicao.json").write_bytes(antes)
    shutil.copyfile(amostra["video"], pasta / "prontos" / "01 - Um.mp4")
    yield pasta
    shutil.rmtree(pasta, ignore_errors=True)


@pytest.mark.lento
def test_editor_no_navegador(live_de_verdade, navegador):  # noqa: F811
    pag = navegador
    pag.evaluate("app.carregarProjetos()")
    pag.evaluate(f"app.abrirEditor('{NOME}')")
    pag.wait_for_function("app.editor.dados && app.editor.trechos.length === 3")
    pag.wait_for_function("app.editor.video.readyState >= 2")
    _foto(pag, "editor")
    pag.set_viewport_size({"width": 1100, "height": 660})
    _foto(pag, "editor_pequeno")
    pag.set_viewport_size({"width": 1366, "height": 768})
    # I, O e X cortam o pedaco; Ctrl+Z volta
    pag.evaluate("app.editor.pular(90)")
    pag.keyboard.press("i")
    pag.evaluate("app.editor.pular(100)")
    pag.keyboard.press("o")
    _foto(pag, "editor_marcado")
    pag.keyboard.press("x")
    pag.wait_for_function("app.editor.trechos.length === 4")
    assert pag.evaluate("app.editor.trechos.some((t) => t.origem === 'manual' && Math.abs(t.inicio - 90) < 0.1)")
    pag.keyboard.press("Control+z")
    pag.wait_for_function("app.editor.trechos.length === 3")
    pag.keyboard.press("Control+y")
    pag.wait_for_function("app.editor.trechos.length === 4")
    # a proxima sugestao, aceitar com Enter
    pag.evaluate("app.editor.selecionado = -1; app.editor.pular(0)")
    pag.keyboard.press("n")
    pag.keyboard.press("Enter")
    pag.wait_for_function("app.editor.trechos.filter((t) => t.revisado && t.origem !== 'manual').length === 1")
    # menu do botao direito na linha do tempo
    c = pag.locator("#linha").bounding_box()
    pag.mouse.click(c["x"] + c["width"] * 0.5, c["y"] + 130, button="right")
    pag.wait_for_selector("text=Criar um Short daqui")
    _foto(pag, "editor_menu")
    pag.click("text=Dividir em episódios aqui")
    pag.wait_for_function("app.editor.listaEps.length === 2")
    pag.click("#lista-episodios [data-e=aprovar]")
    pag.wait_for_function("app.editor.listaEps[0].aprovado || app.editor.listaEps[1].aprovado")
    _foto(pag, "editor_episodios")
    pag.click("#ed-salvar")
    pag.wait_for_function("document.querySelector('#ed-salvar').disabled")
    d = ler_json(live_de_verdade / "edicao.json")
    assert len(d["episodios"]) == 2 and len(d["trechos"]) == 4
    # tocar so os cortes: pula para dentro do primeiro
    pag.click("[data-ver=cortes]")
    pag.evaluate("app.editor.pular(0); app.editor.video.play()")
    pag.wait_for_function("app.editor.video.currentTime >= 30")
    pag.evaluate("app.editor.video.pause()")
    pag.click("#ed-mais")
    pag.wait_for_selector("text=Refazer as sugestões")
    _foto(pag, "editor_mais")
    pag.click("text=Refazer as sugestões")
    pag.wait_for_function("app.editor.temMudancas()")
    pag.click("#ed-voltar")
    pag.wait_for_selector("text=Voltar sem salvar?")
    pag.click("#dialogo .botao.perigo")


@pytest.mark.lento
def test_revisar_o_short_no_navegador(live_de_verdade, sons, config_temporaria, navegador):  # noqa: F811
    pag = navegador
    pag.evaluate(f"app.janelas.revisarShorts('{NOME}')")
    pag.wait_for_selector(".rev-linha")
    _foto(pag, "short_legenda")
    pag.click('[data-aba="quem"]')
    pag.wait_for_selector("[data-voz]")
    _foto(pag, "short_quem")
    pag.click('[data-ouvir-voz="0"]')
    pag.wait_for_function("document.querySelector('.tocando-som')")
    pag.click('[data-aba="som"]')
    pag.click('[data-escolher="efeito_novo"]')
    pag.wait_for_selector("[data-usar]")
    _foto(pag, "short_escolher")
    pag.click("[data-usar]")
    pag.wait_for_selector(".som-efeito")
    _foto(pag, "short_som")
    pag.keyboard.press("Control+z")
    pag.wait_for_selector(".som-efeito", state="detached")
    pag.click('[data-escolher="musica"]')
    pag.locator("[data-usar]").last.click()  # a primeira e a do clima (a sugestao); troca por outra
    pag.wait_for_selector("text=som calmo · clima")
    pag.click('#janela [data-b="ajustar"]')  # salva e vai para a janela do corte
    pag.wait_for_selector(".ajuste canvas", timeout=60000)
    pag.wait_for_timeout(500)
    pag.click('[data-a="sugerir"]')
    pag.wait_for_timeout(500)
    _foto(pag, "short_corte")
    pag.evaluate("document.querySelector('.ajuste video').currentTime = 8")
    pag.wait_for_timeout(200)
    pag.click('[data-a="inicio"]')
    pag.wait_for_function("document.querySelector('[data-dura]').textContent.includes('não salvo')")
    pag.click('[data-a="salvar"]')
    pag.wait_for_function("!document.querySelector('[data-dura]').textContent.includes('não salvo')")
    pag.click("#janela [data-fechar]")
    pag.wait_for_selector(".rev-linha, [data-aba-som]:not(.escondida)")
    from shorts import edicao

    assert edicao.ler_edicao(live_de_verdade, 1)["musica"]["arquivo"] == "calmo/som calmo.mp3"
    assert ler_json(live_de_verdade / "edicao_shorts" / "01_autoedit.json")["limites"][0] == pytest.approx(8, abs=0.6)
