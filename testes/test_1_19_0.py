# Testes da versao 1.19.0: o Studio abre na interface nova (HTML, desenho "Grafite + Foco"). Confere, com um motor de
# verdade (so neste PC, porta livre), os botoes das telas novas pelo /api/acao (fila, configuracoes, revisar a legenda
# de um Short, excluir, espaco, retrospectiva), que a tela so entrega arquivos da pasta de trabalho, a escolha entre a
# interface nova e o Studio de antes (main.py) e que o HTML carrega todas as telas e janelas.
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "app" / "interface_web" / "web"


@pytest.fixture
def motor():
    from interface_web import servidor

    s = servidor.iniciar()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


def _acao(motor, acao, **dados):
    pedido = urllib.request.Request(motor + "/api/acao", data=json.dumps({"acao": acao, **dados}).encode("utf-8"),
                                    headers={"Content-Type": "application/json"}, method="POST")  # fmt: skip
    with urllib.request.urlopen(pedido, timeout=30) as r:
        return json.loads(r.read())


@pytest.fixture
def projeto_com_shorts():
    """Um projeto com 2 Shorts gerados (a legenda original de cada um guardada, como a geracao faz)."""
    from nucleo.comum import PASTA_SHORTS, gravar_json
    from shorts import revisao

    pasta = PASTA_SHORTS / "Live de teste 1.19"
    (pasta / "prontos").mkdir(parents=True, exist_ok=True)
    gravar_json(pasta / "projeto.json", {"video": str(pasta / "v.mp4"), "duracao": 100})
    gravar_json(pasta / "transcricao.json", {"segmentos": []})
    cortes = [
        {"inicio": 10.0, "fim": 20.0, "titulo": "Um", "nota": 7},
        {"inicio": 30.0, "fim": 40.0, "titulo": "Dois", "nota": 9},
    ]
    gravar_json(pasta / "cortes.json", {"cortes": cortes})
    shorts = []
    for n, c in enumerate(cortes, 1):
        arq = f"{n:02d} - {c['titulo']}.mp4"
        (pasta / "prontos" / arq).write_bytes(b"x")
        palavras = [
            {"i": c["inicio"] + k, "f": c["inicio"] + k + 0.5, "p": p}
            for k, p in enumerate("oi galera tudo bem".split())
        ]
        revisao.salvar_original(pasta, n, arq, c["inicio"], c["fim"], palavras)
        shorts.append({"n": n, "arquivo": arq, "duracao": 10.0, "postado": {"youtube": False},
                       "textos": {"youtube": {"titulo": c["titulo"], "descricao": "", "tags": []}}})  # fmt: skip
    gravar_json(pasta / "prontos" / "publicacao.json", {"projeto": pasta.name, "shorts": shorts})
    return pasta


# ------------------------------------------------------------------ telas: Publicacao e Configuracoes
def test_fila_e_configuracoes_pela_tela_nova(motor):
    r = _acao(motor, "fila")
    assert r["ok"] and set(r) >= {"itens", "escondidos", "modo"}
    r = _acao(motor, "config")
    assert r["ok"] and r["versao"] and "interface_classica" in r
    assert _acao(motor, "config_salvar", chave="interface_classica", valor=True)["ok"]
    from nucleo.comum import ler_ajustes, salvar_ajustes

    assert ler_ajustes()["interface_classica"] is True
    salvar_ajustes({"interface_classica": False})
    r = _acao(motor, "config_salvar", chave="nao_existe", valor=1)
    assert not r["ok"] and "não existe" in r["aviso"]  # erro vira aviso em portugues, nada quebra


def test_acao_desconhecida_responde_erro(motor):
    r = _acao(motor, "acao_que_nao_existe")
    assert not r["ok"]


# ------------------------------------------------------------------ revisar a legenda de um Short
def test_revisar_legenda_mudar_desfazer_e_salvar(motor, projeto_com_shorts, config_temporaria):
    nome = projeto_com_shorts.name
    lista = _acao(motor, "shorts_do_projeto", p=nome)
    assert [s["n"] for s in lista["shorts"]] == [2, 1]  # o de nota maior primeiro
    aberto = _acao(motor, "legenda_abrir", p=nome, n=1)
    assert aberto["linhas"] and aberto["linhas"][0]["texto"] == "oi galera tudo bem"
    assert aberto["linhas"][0]["t"] == 0  # tempo dentro do Short (para o player destacar a fala)
    mudado = _acao(motor, "legenda_mudar", p=nome, n=1, palavras=aberto["palavras"], censurar=False, op="texto", k=0,
                   valor="oi galera tudo certo")  # fmt: skip
    assert mudado["linhas"][0]["texto"] == "oi galera tudo certo"
    salvo = _acao(motor, "legenda_salvar", p=nome, n=1, palavras=mudado["palavras"], censurar=False)
    assert salvo["ok"]
    from shorts import revisao

    assert [w["p"] for w in revisao.ler_editada(projeto_com_shorts, 1)["palavras"]][-1] == "certo"
    original = _acao(motor, "legenda_original", p=nome, n=1)
    assert original["linhas"][0]["texto"] == "oi galera tudo bem"


# ------------------------------------------------------------------ excluir, espaco, retrospectiva
def test_opcoes_de_excluir_e_espaco(motor, projeto_com_shorts):
    r = _acao(motor, "excluir_opcoes", p=projeto_com_shorts.name, tela="shorts")
    modos = [o["modo"] for o in r["opcoes"]]
    assert "tudo" in modos and all(o["tamanho"] for o in r["opcoes"])
    r = _acao(motor, "espaco")
    nomes = [p["nome"] for p in r["espaco"]["projetos"]]
    assert projeto_com_shorts.name in nomes
    r = _acao(motor, "espaco_conta", marcados=[{"nome": projeto_com_shorts.name, "cat": "shorts"}])
    assert r["ok"] and "texto" in r


def test_lives_para_retrospectiva(motor, projeto_com_shorts, monkeypatch):
    from videos_longos import retrospectiva

    video = projeto_com_shorts / "live.mp4"
    video.write_bytes(b"x")
    projeto = json.loads((projeto_com_shorts / "projeto.json").read_text(encoding="utf-8"))
    (projeto_com_shorts / "projeto.json").write_text(json.dumps({**projeto, "video": str(video)}), encoding="utf-8")
    monkeypatch.setattr(retrospectiva, "medir", lambda v: {"duracao": 3600.0, "gravado_em": ""})
    r = _acao(motor, "retro_lives")
    assert projeto_com_shorts.name in [f["projeto"] for f in r["lives"]]


# ------------------------------------------------------------------ seguranca: so arquivos da pasta de trabalho
def test_midia_so_entrega_arquivos_da_pasta_de_trabalho(motor, projeto_com_shorts):
    dentro = projeto_com_shorts / "prontos" / "01 - Um.mp4"
    with urllib.request.urlopen(motor + "/midia/arq?c=" + urllib.parse.quote(str(dentro)), timeout=10) as r:
        assert r.read() == b"x"
    fora = Path(__file__).resolve()  # um arquivo de fora da pasta de trabalho
    for caminho in (str(fora), str(projeto_com_shorts / ".." / ".." / ".." / "x")):
        with pytest.raises(urllib.error.HTTPError) as erro:
            urllib.request.urlopen(motor + "/midia/arq?c=" + urllib.parse.quote(caminho), timeout=10)
        assert erro.value.code in (403, 404)


# ------------------------------------------------------------------ abrir: interface nova ou Studio de antes
def test_main_escolhe_a_interface(monkeypatch):
    import sys
    import types

    import main
    from nucleo import comum

    monkeypatch.setitem(sys.modules, "webview", types.ModuleType("webview"))  # finge que o pywebview esta instalado
    monkeypatch.setattr(sys, "argv", ["main.py"])
    monkeypatch.setattr(comum, "ler_ajustes", lambda: {"pasta_trabalho": "x"})
    assert main.usar_interface_nova()
    monkeypatch.setattr(sys, "argv", ["main.py", "--classico"])
    assert not main.usar_interface_nova()  # o botao "Studio de antes"
    monkeypatch.setattr(sys, "argv", ["main.py"])
    monkeypatch.setattr(comum, "ler_ajustes", lambda: {"pasta_trabalho": "x", "interface_classica": True})
    assert not main.usar_interface_nova()  # Configuracoes > "Abrir sempre no Studio de antes"
    monkeypatch.setattr(comum, "ler_ajustes", lambda: {})
    assert not main.usar_interface_nova()  # primeira vez: o Studio de antes pergunta a pasta de trabalho
    monkeypatch.setattr(comum, "ler_ajustes", lambda: {"pasta_trabalho": "x"})
    monkeypatch.setitem(sys.modules, "webview", None)  # sem pywebview: cai no Studio de antes
    assert not main.usar_interface_nova()


def test_abertura_sem_internet_nem_novidades(motor, monkeypatch):
    from nucleo.comum import salvar_ajustes

    salvar_ajustes({"verificar_atualizacoes": False})
    try:
        r = _acao(motor, "abertura")
    finally:
        salvar_ajustes({"verificar_atualizacoes": True})
    assert r["ok"] and r["atualizacao"] is None and r["sem_pasta"] is False
    assert _acao(motor, "abertura")["novidades"] == ""  # so mostra uma vez


def test_novidades_so_das_versoes_novas(monkeypatch, tmp_path):
    from interface import utilidades
    from interface_web import abertura
    from nucleo import comum

    log = tmp_path / "CHANGELOG.md"
    log.write_text("# Log\n\n## [2.0.0] - x\n- novo\n\n## [1.0.0] - y\n- velho\n", encoding="utf-8")
    monkeypatch.setattr(utilidades, "ARQ_NOVIDADES", log)
    ajustes = {"ultima_versao_vista": "1.0.0"}
    monkeypatch.setattr(comum, "ler_ajustes", lambda: dict(ajustes))
    monkeypatch.setattr(comum, "salvar_ajustes", lambda m: ajustes.update(m))
    texto = abertura._novidades()
    assert "novo" in texto and "velho" not in texto


# ------------------------------------------------------------------ o HTML carrega tudo
def test_html_carrega_todas_as_telas_e_janelas():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for arq in re.findall(r'(?:src|href)="([^"]+\.(?:js|css))"', html):
        assert (WEB / arq).exists(), arq
    for tela in ("inicio", "shorts", "longos", "publicacao", "redes", "tarefas", "config", "editor"):
        assert f'id="tela-{tela}"' in html, tela
    js = "".join((WEB / a).read_text(encoding="utf-8") for a in ("app.js", "comum.js", "telas.js", "janelas.js", "serie.js", "retrospectiva.js", "mesa.js"))
    for id_ in set(re.findall(r'\$\("([a-z0-9-]+)"\)', js)):
        assert f'id="{id_}"' in html, id_
    for metodo in ("revisarShorts", "publicar", "juntar", "excluir", "espaco", "novaRetrospectiva", "retrospectiva",
                   "contasDoRobo", "novaSerie", "revisarSerie", "perfilDaSerie", "retencaoDaSerie"):  # fmt: skip
        assert f"  {metodo}(" in js or f"  async {metodo}(" in js, metodo
