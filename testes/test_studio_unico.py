# Testes da versao 1.30.0, em que o Studio de antes (Tkinter) saiu e tudo passou para as telas novas: atualizar sem
# sair da tela, a primeira vez, pessoas e cores, marcar a camera, regras dos cortes, reportar bug e o lote de Shorts.
# Os rapidos chamam o motor; os lentos clicam de verdade num navegador (FOTOS=pasta guarda uma foto de cada tela).
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from nucleo.comum import PASTA_CANAL, PASTA_SHORTS, gravar_json, ler_ajustes, salvar_ajustes

RAIZ = Path(__file__).resolve().parent.parent


def acao(botao, **dados):
    from interface_web import acoes

    return acoes.executar(botao, dados)


def _esperar(condicao, segundos=10):
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.05)
    return False


@pytest.fixture
def sem_tarefas():
    from interface_web import acoes, lote

    acoes._tarefas.clear()  # outro teste do mesmo processo pode ter deixado uma tarefa terminada
    yield acoes
    acoes.parar_todas()
    acoes.desistiu_de_fechar()
    acoes._tarefas.clear()
    acoes.JANELA.update(webview=None, pode_fechar=False)
    lote._atual.update(rodar=None, inicio=0.0, dispensado=False)


@pytest.fixture
def dois_projetos():
    """Dois projetos ja transcritos, um com Shorts prontos."""
    pastas = []
    for nome, pronto in (("Lote A", False), ("Lote B", True)):
        pasta = PASTA_SHORTS / nome
        (pasta / "prontos").mkdir(parents=True, exist_ok=True)
        gravar_json(pasta / "projeto.json", {"video": str(pasta / "v.mp4"), "duracao": 100})
        gravar_json(pasta / "transcricao.json", {"segmentos": []})
        (pasta / "transcricao_para_claude.txt").write_text("oi", encoding="utf-8")
        gravar_json(pasta / "cortes.json", {"cortes": [{"inicio": 10, "fim": 30, "titulo": "Um", "nota": 8}]})
        if pronto:
            (pasta / "prontos" / "01 - Um.mp4").write_bytes(b"x")
        pastas.append(pasta)
    yield pastas
    for p in pastas:
        shutil.rmtree(p, ignore_errors=True)


# ------------------------------------------------------------------ o Studio de antes saiu
def test_nao_sobrou_nada_do_studio_de_antes():
    """Nenhum arquivo do programa usa Tkinter nem fala em abrir "o Studio de antes"."""
    app = RAIZ / "app"
    assert not (app / "interface").exists() or not list((app / "interface").glob("*.py"))
    achados = []
    for arq in [*app.rglob("*.py"), *app.rglob("*.js"), *app.rglob("*.html"), app / "requirements.txt"]:
        texto = arq.read_text(encoding="utf-8")
        for proibido in ("import tkinter", "from tkinter", "from interface.", "studio_classico", "--classico", "tkinterdnd2"):
            if proibido in texto:
                achados.append(f"{arq.relative_to(RAIZ)}: {proibido}")
    assert not achados


# ------------------------------------------------------------------ atualizar
def test_atualizar_baixa_aqui_abre_o_instalador_e_fecha(monkeypatch, sem_tarefas, tmp_path):
    from interface_web import programa
    from nucleo import atualizacao, comum

    feito = []

    class Janela:
        def destroy(self):
            feito.append("fechou")

    def baixar(r, andou):
        for k in range(0, 101, 10):
            andou(k, 100)
        return tmp_path / "x.exe"

    monkeypatch.setattr(comum, "APP_INSTALADO", True)
    monkeypatch.setattr(atualizacao, "buscar_release", lambda: {"versao": "9.9.9", "url_instalador": "u"})
    monkeypatch.setattr(atualizacao, "baixar_instalador", baixar)
    monkeypatch.setattr(atualizacao, "abrir_instalador", lambda a: feito.append(a.name))
    monkeypatch.setattr(programa, "fechar_janela", lambda espera=1: Janela().destroy())
    r = acao("atualizar")
    assert _esperar(lambda: "fechou" in feito) and feito == ["x.exe", "fechou"]  # primeiro o instalador, depois fecha
    t = sem_tarefas.tarefa(r["tarefa"])
    assert _esperar(lambda: t.fim == 0) and any("Baixando a versão 9.9.9 50%" in x for x in t.linhas)


def test_atualizar_sem_internet_explica_e_nao_fecha(monkeypatch, sem_tarefas):
    from interface_web import programa
    from nucleo import atualizacao, comum

    fechou = []
    monkeypatch.setattr(comum, "APP_INSTALADO", True)
    monkeypatch.setattr(atualizacao, "buscar_release", lambda: None)
    monkeypatch.setattr(programa, "fechar_janela", lambda *_: fechou.append(1))
    t = sem_tarefas.tarefa(acao("atualizar")["tarefa"])
    assert _esperar(lambda: t.fim == 1) and "página do download" in t.erro and not fechou


def test_atualizacao_que_falha_no_fim_devolve_a_edicao_automatica(monkeypatch, sem_tarefas, tmp_path):
    """O instalador nao abriu: o Studio continua aberto, entao a edicao automatica nao pode ficar segurada."""
    from automatico import motor
    from interface_web import programa
    from nucleo import atualizacao, comum

    segurava = []

    def abrir(_arq):
        segurava.append(motor.motor().segurar)
        raise OSError("o antivírus barrou")

    monkeypatch.setattr(comum, "APP_INSTALADO", True)
    monkeypatch.setattr(atualizacao, "buscar_release", lambda: {"versao": "9.9.9", "url_instalador": "u"})
    monkeypatch.setattr(atualizacao, "baixar_instalador", lambda r, andou: tmp_path / "x.exe")
    monkeypatch.setattr(atualizacao, "abrir_instalador", abrir)
    monkeypatch.setattr(programa, "fechar_janela", lambda *_: pytest.fail("não era para fechar"))
    t = sem_tarefas.tarefa(acao("atualizar")["tarefa"])
    assert _esperar(lambda: t.fim == 1) and segurava == [True] and not motor.motor().segurar


# ------------------------------------------------------------------ primeira vez e pasta
def test_primeira_vez_pergunta_a_pasta(sem_tarefas):
    antes = ler_ajustes()["pasta_trabalho"]
    try:
        salvar_ajustes({"pasta_trabalho": ""})
        assert acao("primeira_vez")["perguntar"] == {"pasta": str(PASTA_CANAL)}
        assert acao("config_pasta_padrao")["ok"]
        assert ler_ajustes()["pasta_trabalho"] == str(PASTA_CANAL) and PASTA_SHORTS.exists()
        assert acao("primeira_vez")["perguntar"] is None
    finally:
        salvar_ajustes({"pasta_trabalho": antes})


def test_mudar_a_pasta_abre_o_studio_de_novo(monkeypatch, sem_tarefas, tmp_path):
    from interface_web import acoes, programa

    antes, abriu = ler_ajustes()["pasta_trabalho"], []
    monkeypatch.setattr(programa, "reabrir", lambda: abriu.append(1))
    try:
        monkeypatch.setattr(acoes, "escolher_pasta", lambda: None)
        assert acao("config_mudar_pasta")["mudou"] is False and not abriu
        monkeypatch.setattr(acoes, "escolher_pasta", lambda: tmp_path)
        assert acao("config_mudar_pasta")["mudou"] and abriu and ler_ajustes()["pasta_trabalho"] == str(tmp_path)
    finally:
        salvar_ajustes({"pasta_trabalho": antes})


# ------------------------------------------------------------------ pessoas, regras e bug
def test_pessoas_e_cores(config_temporaria, monkeypatch):
    from shorts import pessoas

    monkeypatch.setattr(pessoas, "PASTA_CONFIG", config_temporaria)
    n = len(acao("pessoas")["pessoas"])
    r = acao("config_pessoa", op="adicionar", nome="Convidado", cor="#8CE6FF")
    assert len(r["pessoas"]) == n + 1
    assert "Já existe" in acao("config_pessoa", op="adicionar", nome="convidado")["aviso"]
    acao("config_pessoa", op="cor", nome="Convidado", cor="#101010")
    r = acao("config_pessoa", op="renomear", nome="Convidado", novo="Amigo")
    assert next(p for p in r["pessoas"] if p["nome"] == "Amigo")["dificil"]
    r = acao("config_pessoa", op="padrao", nome="Amigo")
    assert "não pode ser excluída" in acao("config_pessoa", op="excluir", nome="Amigo")["aviso"]
    r = acao("config_pessoa", op="padrao", nome="FamosoZora")
    assert len(acao("config_pessoa", op="excluir", nome="Amigo")["pessoas"]) == n


def test_regras_dos_cortes(config_temporaria):
    r = acao("regras")
    longo = next(t for t in r["tipos"] if t["tipo"] == "longo")
    assert {"silencio_min", "nao_cortar_palavra"} <= {c["chave"] for c in longo["campos"]}
    assert "não é um número" in acao("config_regras", tipo="longo", regras={"silencio_min": "abc"})["aviso"]
    r = acao("config_regras", tipo="longo", regras={"silencio_min": "3,5"})
    valor = lambda r: next(c for c in r["tipos"][0]["campos"] if c["chave"] == "silencio_min")["valor"]  # noqa: E731
    assert valor(r) == 3.5
    assert valor(acao("config_regras", tipo="longo", voltar=True)) != 3.5


def test_reportar_bug_abre_o_github_sem_nada_pessoal(monkeypatch, tmp_path):
    from urllib.parse import unquote_plus

    from interface_web import programa
    from nucleo import relato_bug

    abertos = []
    monkeypatch.setattr(programa.webbrowser, "open", abertos.append)
    monkeypatch.setattr(relato_bug, "PASTA_BUGS", tmp_path)
    assert "Escreva" in acao("reportar_bug", descricao=" ")["aviso"]
    acao("reportar_bug", descricao="O botão travou", contexto={"Tela aberta": "shorts"}, log=False,
         cliques=[["10:00:00", 'clicou em "Gerar"']], erros=[["10:00:01", "erro em fulano@exemplo.com"]])  # fmt: skip
    texto = unquote_plus(abertos[0])
    assert "O botão travou" in texto and 'clicou em "Gerar"' in texto and relato_bug.MARCA in texto
    assert "fulano@exemplo.com" not in texto and list(tmp_path.glob("*.md"))


# ------------------------------------------------------------------ lote
def test_lote_pelas_telas(monkeypatch, sem_tarefas, dois_projetos):
    """Escolher, comecar, aparecer no Rodando agora, terminar; o que ja tem Shorts so entra com "gerar de novo"."""
    from interface_web import lote
    from nucleo import claude_local
    from shorts import lote as motor

    monkeypatch.setattr(claude_local, "disponivel", lambda: False)  # (os dois ja tem cortes: nao precisa do Claude)
    solta = []

    def renderizar(self, v, cancelar, progresso):
        progresso(0.5)
        assert _esperar(lambda: solta or cancelar.is_set())
        if cancelar.is_set():
            raise motor.Cancelado()
        (Path(v["pasta"]) / "prontos" / "01 - Um.mp4").write_bytes(b"x")
        return 0

    monkeypatch.setattr(motor.Etapas, "renderizar", renderizar)
    d = {v["nome"]: v for v in acao("lote_opcoes")["videos"]}
    assert d["Lote A"]["shorts"] == 0 and d["Lote B"]["shorts"] == 1 and not d["Lote A"]["claude"]
    assert "Todos esses já têm Shorts" in acao("lote_comecar", nomes=["Lote B"])["aviso"]
    assert acao("lote_comecar", nomes=["Lote A", "Lote B"])["lote"]["acabou"] is False
    assert "Já tem um lote" in acao("lote_comecar", nomes=["Lote A"])["aviso"]
    assert sem_tarefas.rodando_alguma()
    assert _esperar(lambda: "renderizando" in sem_tarefas.tarefas()[0]["frase"])
    solta.append(1)
    assert _esperar(lambda: acao("lote_estado")["lote"]["acabou"])
    r = acao("lote_estado")["lote"]
    assert (r["shorts"], r["erros"]) == (1, 0) and [v["etapa"] for v in r["videos"]] == ["pronto", "pulado"]
    assert sem_tarefas.tarefas()[0]["situacao"] == "ok"
    acao("dispensar", id=lote.ID)
    assert not sem_tarefas.tarefas()


def test_fechar_no_meio_guarda_o_lote_para_continuar(monkeypatch, sem_tarefas, dois_projetos):
    from interface_web import inicio, lote
    from shorts import lote as motor

    def renderizar(self, v, cancelar, progresso):
        cancelar.wait(20)
        raise motor.Cancelado()

    monkeypatch.setattr(motor.Etapas, "renderizar", renderizar)
    acao("lote_comecar", nomes=["Lote A"])
    assert _esperar(lambda: any(v["etapa"] == "renderizando" for v in acao("lote_estado")["lote"]["videos"]))
    sem_tarefas.parar_todas()  # e o que o X da janela faz
    assert not lote.rodando() and inicio._lote_parado([])["botao"] == "Continuar o lote"
    assert acao("lote_descartar")["ok"] and inicio._lote_parado([]) is None


# ------------------------------------------------------------------ no navegador, clicando de verdade
@pytest.fixture
def navegador(monkeypatch, sem_tarefas):
    sync = pytest.importorskip("playwright.sync_api")
    from interface_web import abertura, servidor

    monkeypatch.setattr(abertura, "_novidades", lambda: "")
    monkeypatch.setattr(abertura, "codigo_daqui", lambda: "")
    monkeypatch.setattr(abertura, "procurar_atualizacao", lambda manual=False: {"atualizacao": None, "situacao": "igual"})
    motor = servidor.iniciar()
    with sync.sync_playwright() as p:
        chromium = Path("/opt/pw-browsers/chromium")
        nav = p.chromium.launch(**({"executable_path": str(chromium)} if chromium.exists() else {"channel": "msedge"}))
        pag = nav.new_page(viewport={"width": 1366, "height": 768})
        pag.set_default_timeout(12000)
        erros = []
        pag.on("pageerror", lambda e: erros.append(str(e)))
        pag.goto(f"http://127.0.0.1:{motor.server_address[1]}/")
        pag.wait_for_function("window.app && app.janelas && app.projetos")
        yield pag
        nav.close()
    motor.shutdown()
    assert not erros


def _foto(pag, nome):
    if os.environ.get("FOTOS"):
        pag.wait_for_timeout(500)
        pag.screenshot(path=f"{os.environ['FOTOS']}/{nome}.png")


@pytest.mark.lento
def test_telas_do_programa(navegador, config_temporaria, monkeypatch, tmp_path):
    from interface_web import acoes, programa
    from nucleo import relato_bug
    from nucleo.comum import carregar_config
    from shorts import pessoas

    if not shutil.which("ffmpeg"):
        pytest.skip("precisa do ffmpeg")
    monkeypatch.setattr(pessoas, "PASTA_CONFIG", config_temporaria)
    monkeypatch.setattr(relato_bug, "PASTA_BUGS", tmp_path)
    pag, abertos = navegador, []
    monkeypatch.setattr(programa.webbrowser, "open", abertos.append)
    pag.click('[data-tela="config"]')
    pag.locator("text=Mudar pasta de trabalho").wait_for()
    assert "Studio de antes" not in pag.inner_text("body")
    _foto(pag, "config")
    # pessoas
    pag.click('[data-c="pessoas"]')
    pag.fill("[data-novo]", "Convidado")
    pag.click("#janela [data-b=adicionar]")
    pag.locator(".pessoa >> nth=1").wait_for()
    _foto(pag, "pessoas")
    pag.keyboard.press("Escape")
    # regras
    pag.click('[data-c="regras"]')
    pag.locator('[data-campo="silencio_min"]').fill("7,5")
    pag.click("#janela [data-b=salvar]")
    pag.locator("text=Regras salvas").wait_for()
    _foto(pag, "regras")
    pag.keyboard.press("Escape")
    # camera: arrasta os dois retangulos, ve a previa e salva
    filme = tmp_path / "live.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=10", "-t", "3", str(filme)], check=True)
    monkeypatch.setattr(acoes, "escolher_arquivos", lambda *a, **k: [str(filme)])
    pag.click('[data-c="camera"]')
    caixa = pag.locator("[data-imagem]")
    caixa.wait_for()
    pag.wait_for_function("document.querySelector('[data-imagem] img').naturalWidth > 0")
    b = caixa.bounding_box()
    for x, y in ((0.05, 0.05), (0.4, 0.2)):
        pag.mouse.move(b["x"] + b["width"] * x, b["y"] + b["height"] * y)
        pag.mouse.down()
        pag.mouse.move(b["x"] + b["width"] * (x + 0.3), b["y"] + b["height"] * (y + 0.3), steps=4)
        pag.mouse.up()
        _foto(pag, f"camera_{x}")
        pag.click(".janela-pe [data-b=ok]")
    pag.locator(".marcar-previa").wait_for()
    _foto(pag, "camera_previa")
    pag.click("[data-sim]")
    pag.locator("text=Câmera salva").wait_for()
    cfg = carregar_config()
    x, y, w, h = cfg["camera_area"]
    assert cfg["layout"] == "camera" and abs((w * 1280) / (h * 720) - 1.8) < 0.02 and abs(x - 0.05) < 0.01
    x, y, w, h = cfg["gameplay_area"]
    assert abs((w * 1280) / (h * 720) - 1080 / 1320) < 0.02
    # reportar bug pelo botao direito, com os cliques que eu dei
    pag.click(".tela-topo h1 >> visible=true", button="right")
    _foto(pag, "menu")
    pag.click("text=Reportar bug >> nth=-1")
    pag.fill(".dialogo-caixa textarea", "A tela ficou branca")
    _foto(pag, "bug")
    pag.click("[data-sim]")
    assert _esperar(lambda: abertos) and re.search("clicou", abertos[0])


@pytest.mark.lento
def test_tela_do_lote(navegador, dois_projetos, monkeypatch):
    from shorts import lote as motor

    solta = []

    def renderizar(self, v, cancelar, progresso):
        progresso(0.4)
        _esperar(lambda: solta or cancelar.is_set(), 30)
        (Path(v["pasta"]) / "prontos" / "01 - Um.mp4").write_bytes(b"x")
        return 0

    monkeypatch.setattr(motor.Etapas, "renderizar", renderizar)
    pag = navegador
    pag.click('[data-tela="shorts"]')
    pag.click("text=Gerar vários de uma vez")
    pag.locator(".lote-linha", has_text="Lote A").wait_for()
    _foto(pag, "lote_preparar")
    for k in range(pag.locator(".lote-linha").count()):  # (outros testes podem ter deixado projetos)
        linha = pag.locator(".lote-linha").nth(k)
        if linha.locator("strong").inner_text() != "Lote A" and linha.locator("[data-entra]").is_checked():
            linha.locator("[data-entra]").uncheck()
    pag.click(".janela-pe [data-b=ok]")
    pag.locator(".lote-linha.etapa-renderizando").wait_for()
    _foto(pag, "lote_rodando")
    pag.keyboard.press("Escape")
    pag.click('[data-tela="tarefas"]')
    pag.locator(".tarefa-nome >> text=Gerando os Shorts em lote").wait_for()
    solta.append(1)
    pag.locator("text=Ver o lote").click()
    pag.locator(".lote-linha .mono", has_text="1 Shorts").wait_for()
    _foto(pag, "lote_pronto")


@pytest.mark.lento
def test_arrastar_colar_analisar_varias_e_atalhos(navegador, monkeypatch, tmp_path):
    from interface_web import acoes, do_claude
    from nucleo.comum import PASTA_SHORTS, gravar_json

    pasta = PASTA_SHORTS / "Live para colar"
    pasta.mkdir(parents=True, exist_ok=True)
    gravar_json(pasta / "projeto.json", {"video": str(tmp_path / "x.mp4"), "duracao": 600})
    gravar_json(pasta / "transcricao.json", {"segmentos": [{"inicio": 0, "fim": 500, "texto": "oi", "palavras": []}]})
    pedidos = []
    monkeypatch.setattr(acoes, "rodar_script", lambda *a, **k: pedidos.append(a) or acoes.Tarefa("teste"))
    monkeypatch.setattr(do_claude, "analisar_varias", lambda nomes, sem: pedidos.append((nomes, sem)) or acoes.Tarefa("teste"))
    pag = navegador
    try:
        pag.reload()
        pag.wait_for_function("window.app && app.janelas && app.projetos")
        # arrastar um video para a janela (o caminho vem da janela do Windows: janela.py)
        video = tmp_path / "nova.mkv"
        video.write_bytes(b"x")
        pag.evaluate("(c) => { window.app.soltou([c]); }", str(video))
        pag.wait_for_selector(".nv-parte")
        assert "nova" in pag.inner_text(".nv-parte") and pag.is_disabled('[data-b="fazer"]')
        assert not pedidos  # nada comeca antes de o dono preencher
        pag.click('.nv-pe [data-b="cancelar"]')
        # largar um arquivo na pagina nao troca o Studio pelo arquivo
        assert pag.evaluate("""() => { const d = new DataTransfer(); d.items.add(new File(["x"], "a.mp4"));
            const e = new DragEvent("drop", { dataTransfer: d, cancelable: true, bubbles: true });
            document.body.dispatchEvent(e); return e.defaultPrevented; }""")
        # Ctrl + numero: as telas na ordem do menu
        ordem = pag.evaluate("[...document.querySelectorAll('.menu-item[data-tela]')].map((b) => b.dataset.tela)")
        pag.keyboard.press(f"Control+{ordem.index('longos') + 1}")
        pag.locator('[data-b="mais"] >> visible=true').click()
        pag.click(".menu-direito >> text=Analisar várias")
        pag.locator("#janela .lote-linha", has_text="Live para colar").locator("input").check()
        pag.check("[data-sem-claude]")
        _foto(pag, "analisar_varias")
        pag.click('#janela [data-b="ok"]')
        pag.locator("text=Analisando as lives").wait_for()
        assert pedidos[-1] == (["Live para colar"], True)
        # colar a resposta do Claude
        pag.locator("#tela-longos >> text=Live para colar").first.click()
        pag.locator("#tela-longos >> text=Colar a resposta do Claude").click()
        pag.fill("textarea.campo", '{"cortes": [{"inicio": "00:01:00", "fim": "00:03:00", "motivo": "espera"}], "capitulos": []}')
        _foto(pag, "colar")
        pag.click("[data-sim]")
        pag.wait_for_timeout(800)
        assert (pasta / "edicao.json").exists()
        _foto(pag, "longos")
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


@pytest.mark.lento
def test_prontos_vazia_explica_e_deixa_escolher_o_video(navegador, monkeypatch):
    from interface_web import prontos

    pag, pedidos = navegador, []
    e = {**prontos.estado(), "ligado": True, "pasta": "D:\\Gravações", "outro_studio": False,
         "so_voce": [{**x, "feito": False} for x in prontos.so_voce({})]}  # fmt: skip
    monkeypatch.setattr(prontos, "estado", lambda: e)
    monkeypatch.setattr(prontos, "escolher_videos", lambda: pedidos.append(1) or {"texto": "Live entrou na fila."})
    pag.evaluate("app.telas.prontos.carregar()")
    pag.click('.menu-item[data-tela="prontos"]')
    pag.locator("#tela-prontos >> text=Como funciona").wait_for()
    assert pag.inner_text('.menu-item[data-tela="prontos"] span >> nth=0') == "Automático"
    assert pag.inner_text("#tela-prontos h1") == "Automático" and pag.locator(".pr-titulo").count() == 0
    _foto(pag, "prontos_vazia")
    pag.click("#tela-prontos >> text=Escolher vídeo >> nth=0")
    pag.locator("text=Live entrou na fila.").wait_for()
    assert pedidos == [1]
