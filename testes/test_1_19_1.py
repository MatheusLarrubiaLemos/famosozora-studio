# Testes da versao 1.19.1: a PONTE para o Claude (interface_web/automacao.py: pedidos e respostas por arquivo na pasta
# automacao, o estado.json, juntar uma pasta inteira, gravar os cortes que o Claude escolheu, acoes bloqueadas), o
# nome do video juntado pelo trecho comum das partes, o "juntar e transcrever" que encadeia a transcricao e a ultima
# pasta lembrada na escolha de arquivos.
import json
import re
import time
from pathlib import Path

import pytest


@pytest.fixture
def ponte(tmp_path, monkeypatch):
    """A pasta automacao num lugar temporario (cada teste com a sua)."""
    from interface_web import automacao

    pasta = tmp_path / "automacao"
    for nome, valor in {"PASTA": pasta, "PEDIDOS": pasta / "pedidos", "RESPOSTAS": pasta / "respostas",
                        "PARA_O_CLAUDE": pasta / "para_o_claude", "ESTADO": pasta / "estado.json",
                        "LEIA_ME": pasta / "LEIA-ME PARA O CLAUDE.md"}.items():  # fmt: skip
        monkeypatch.setattr(automacao, nome, valor)
    automacao.preparar_pasta()
    return automacao


def _pedir(ponte, nome: str, acao: str, **dados) -> dict:
    arq = ponte.PEDIDOS / f"{nome}.json"
    arq.write_text(json.dumps({"acao": acao, "dados": dados}), encoding="utf-8")
    ponte.olhar_uma_vez()
    assert not arq.exists(), "o pedido atendido sai da pasta de pedidos"
    return json.loads((ponte.RESPOSTAS / f"{nome}.json").read_text(encoding="utf-8"))


@pytest.fixture
def projeto():
    from nucleo.comum import PASTA_SHORTS, gravar_json

    pasta = PASTA_SHORTS / "Live da ponte 1.19.1"
    pasta.mkdir(parents=True, exist_ok=True)
    gravar_json(pasta / "projeto.json", {"video": str(pasta / "v.mp4"), "duracao": 600})
    gravar_json(pasta / "transcricao.json", {"segmentos": []})
    (pasta / "transcricao_para_claude.txt").write_text("[00:00:01-00:00:05] oi galera\n", encoding="utf-8")
    return pasta


# ------------------------------------------------------------------ nome do video juntado
def test_nome_das_partes_usa_o_trecho_comum():
    from videos_longos.juntar import nome_das_partes

    partes = [f"{k:02d} - ESSE JOGO {k} É BOM DEMAIS #{k} - Crash Bandicoot N. Sane Trilogy.mp4" for k in range(1, 13)]
    assert nome_das_partes(partes) == "Crash Bandicoot N. Sane Trilogy (completa)"
    assert (
        nome_das_partes(["Live de sábado - parte 1.mp4", "Live de sábado - parte 2.mp4"]) == "Live de sábado (completa)"
    )
    assert nome_das_partes(["2077 Cyberpunk 01.mkv", "2077 Cyberpunk 02.mkv"]) == "2077 Cyberpunk (completa)"
    # nada em comum: fica o nome da 1a parte (como antes)
    assert nome_das_partes(["abc - 2.mp4", "xyz - 1.mp4"]) == "xyz (completa)"


# ------------------------------------------------------------------ a ponte: pedidos e respostas
def test_pedido_vira_resposta_e_estado(ponte, projeto):
    r = _pedir(ponte, "001", "estado")
    assert r["ok"] and r["acao"] == "estado" and r["pedido"] == "001"
    nomes = [p["nome"] for p in r["estado"]["shorts"]]
    assert projeto.name in nomes
    item = next(p for p in r["estado"]["shorts"] if p["nome"] == projeto.name)
    assert item["acao_do_proximo_passo"] == "cortes" and item["pasta"] == f"shorts/{projeto.name}"
    ponte.gravar_estado()
    estado = json.loads(ponte.ESTADO.read_text(encoding="utf-8"))
    assert estado["studio_aberto"] is True and "tarefas" in estado and "videos_soltos" in estado
    ponte.gravar_estado(aberto=False)
    assert json.loads(ponte.ESTADO.read_text(encoding="utf-8"))["studio_aberto"] is False


def test_pedido_errado_e_bloqueado(ponte, projeto):
    assert "não funciona pela automação" in _pedir(ponte, "a", "excluir", p=projeto.name, modo="tudo")["aviso"]
    assert "não funciona pela automação" in _pedir(ponte, "b", "config_salvar")["aviso"]
    assert "Projeto não encontrado" in _pedir(ponte, "c", "pedido_cortes", p="não existe")["aviso"]
    assert projeto.exists()  # o excluir nao rodou
    # JSON quebrado: espera (pode estar sendo gravado); depois de um tempo, responde com o erro
    arq = ponte.PEDIDOS / "quebrado.json"
    arq.write_text('{"acao": "est', encoding="utf-8")
    assert ponte.atender(arq) is False and arq.exists()
    assert ponte.atender(arq, agora=time.time() + 60) is True
    r = json.loads((ponte.RESPOSTAS / "quebrado.json").read_text(encoding="utf-8"))
    assert r["ok"] is False and "JSON" in r["aviso"]


def test_pedido_de_cortes_e_salvar_cortes(ponte, projeto):
    r = _pedir(ponte, "1", "pedido_cortes", p=projeto.name)
    assert r["ok"] and r["transcricao"] == f"shorts/{projeto.name}/transcricao_para_claude.txt"
    texto = ponte.caminho_do_claude(r["pedido"]).read_text(encoding="utf-8")
    assert "salvar_cortes" in texto and "transcricao_para_claude.txt" in texto

    ruim = {"cortes": [{"inicio": "00:00:10", "fim": "00:00:12", "titulo": "curto"}]}
    r = _pedir(ponte, "2", "salvar_cortes", p=projeto.name, cortes=ruim)
    assert r["ok"] is False and "corte 1" in r["aviso"]
    assert not (projeto / "cortes.json").exists()

    bom = {"cortes": [{"inicio": "00:00:10", "fim": "00:00:35", "titulo": "Que jogada", "nota": 8}]}
    r = _pedir(ponte, "3", "salvar_cortes", p=projeto.name, cortes=bom)
    assert r["ok"] and r["cortes"] == 1
    salvo = json.loads((projeto / "cortes.json").read_text(encoding="utf-8"))
    assert salvo["cortes"][0]["titulo"] == "Que jogada" and "versao" in salvo


def test_juntar_uma_pasta_inteira_na_ordem(ponte, monkeypatch):
    from interface_web import acoes, extras
    from nucleo.comum import PASTA_VIDEOS

    pasta = PASTA_VIDEOS / "Crash"
    pasta.mkdir(parents=True, exist_ok=True)
    for k in (10, 2, 1):
        (pasta / f"{k:02d} - fase #{k} - Crash Bandicoot.mp4").write_bytes(b"x")
    (pasta / "Crash Bandicoot (completa).mp4").write_bytes(b"x")  # um juntado de antes: nao entra
    (pasta / "notas.txt").write_text("nao e video", encoding="utf-8")
    pedidos = []

    def falso(modulo, *args, projeto="", depois=None):
        pedidos.append((modulo, [str(a) for a in args], depois))
        return acoes.Tarefa("Juntar vídeos", projeto, modulo, args)

    monkeypatch.setattr(extras, "rodar_script", falso)
    r = _pedir(ponte, "j", "juntar", pasta="videos/Crash")
    assert r["ok"], r
    assert [Path(p).name for p in r["partes"]] == [f"{k:02d} - fase #{k} - Crash Bandicoot.mp4" for k in (1, 2, 10)]
    modulo, args, depois = pedidos[0]
    assert modulo == "videos_longos.juntar" and Path(args[0]).name == "Crash Bandicoot (completa)_2.mp4"
    assert depois is not None  # transcrever: true (o padrao) encadeia a transcricao
    assert r["projeto"] == "Crash Bandicoot (completa)_2"
    assert "preciso de pelo menos 2" in _pedir(ponte, "k", "juntar", partes=["videos/Crash/01 - fase #1 - Crash "
                                                                          "Bandicoot.mp4"])["aviso"]  # fmt: skip


def test_tarefa_encadeia_a_seguinte_quando_termina_bem():
    from interface_web import acoes

    seguinte = acoes.Tarefa("Transcrever")
    t = acoes.rodar_script("this", depois=lambda: seguinte)  # "python -m this" escreve um texto e termina bem
    fim = time.time() + 30
    while t.fim is None and time.time() < fim:
        time.sleep(0.05)
    assert t.fim == 0 and t.seguinte == seguinte.id and t.retrato()["seguinte"] == seguinte.id


def test_caminho_do_claude_relativo_ou_absoluto(ponte):
    from nucleo.comum import PASTA_CANAL

    assert ponte.caminho_do_claude("videos/a.mp4") == PASTA_CANAL / "videos" / "a.mp4"
    assert ponte.caminho_do_claude("videos\\a.mp4") == PASTA_CANAL / "videos" / "a.mp4"
    absoluto = str(PASTA_CANAL.parent / "outra pasta" / "a.mp4")  # no Windows, com a letra do disco (C:\\...)
    assert ponte.caminho_do_claude(absoluto) == Path(absoluto)
    assert ponte.relativo(PASTA_CANAL / "shorts" / "x") == "shorts/x"


def test_ultima_pasta_lembrada(tmp_path):
    from interface_web import acoes

    acoes.lembrar_pasta("video", tmp_path)
    assert acoes.ultima_pasta("video") == str(tmp_path)
    acoes.lembrar_pasta("video", tmp_path / "sumiu")
    assert acoes.ultima_pasta("video") != str(tmp_path / "sumiu")  # pasta que nao existe mais: volta para videos\


def test_adicionar_live_com_varios_videos_pergunta_se_junta(monkeypatch):
    from interface_web import acoes

    monkeypatch.setattr(acoes, "escolher_arquivos", lambda *a, **k: ["a.mp4", "b.mp4"])
    assert acoes.executar("adicionar_live", {"longo": False}) == {"ok": True, "partes": ["a.mp4", "b.mp4"]}


def test_manual_e_html():
    raiz = Path(__file__).resolve().parent.parent
    manual = (raiz / "docs" / "AUTOMACAO.md").read_text(encoding="utf-8")
    from interface_web import automacao

    for acao in ("juntar", "salvar_cortes", "escolher_versao", "publicar_confirmar", "transcrever_videos"):
        assert f"`{acao}`" in manual
    # a tabela do manual e a lista do codigo dizem a mesma coisa: botao novo na tela nao passa pela ponte sem querer
    tabela = manual.split("## Todas as ações")[1].split("**Só a pessoa faz")[0]
    linhas = [linha.split("|")[1] for linha in tabela.splitlines() if linha.startswith("| `")]
    assert {a for linha in linhas for a in re.findall(r"`([a-z_]+)`", linha)} == automacao.PERMITIDAS
    so_na_tela = manual.split("**Só a pessoa faz")[1]
    for acao in ("excluir", "fila_apagar_tudo", "revisao_confirmar", "redes_postar", "redes_apagar_login", "retro_pasta"):
        assert f"`{acao}`" in so_na_tela and "não funciona pela automação" in automacao.executar(acao, {})["aviso"]
    web = raiz / "app" / "interface_web" / "web"
    assert 'data-b="pasta"' in (web / "janelas.js").read_text(encoding="utf-8")
    assert "max-height" in (web / "telas.css").read_text(encoding="utf-8").split(".juntar-lista")[1].split("}")[0]
    assert "AUTOMACAO.md" in (raiz / "build" / "montar_app.ps1").read_text(encoding="utf-8")
