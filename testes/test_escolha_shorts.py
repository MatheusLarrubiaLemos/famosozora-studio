# Testes da escolha dos Shorts em passos: os sinais viram pontos, o Claude (de mentira, em amostra_escolha.py) le e
# aponta os candidatos, a nota com criterio, os vetos, o juiz, os textos, a retomada, o cortes.json versao 4 e as
# funcoes das telas. Nenhum teste rapido daqui chama o Claude, o ffmpeg nem a internet.
import json
from pathlib import Path

import pytest

from shorts import cortes as ct


def _gravar(arq: Path, dados):
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def _ler(arq: Path):
    return json.loads(arq.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fila_vazia(tmp_path, monkeypatch):
    """A fila de publicacao destes testes fica numa pasta so deles."""
    from publicacao import fila

    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "fila")


# ------------------------------------------------------------------ cortes.json versao 4
def _da_serie(k, **mais):
    return {"inicio": 100.0 * k, "fim": 100.0 * k + 30, "titulo": f"s{k}", "nota": 9, "origem": ct.DA_SERIE, **mais}


@pytest.mark.parametrize("versao", [1, 2, 3])
def test_migracao_poe_as_sugestoes_da_serie_para_esperar_a_nota(tmp_path, versao):
    """Da serie e ninguem mexeu: "avaliar". Do dono, publicado, na fila ou editado: continua valendo como estava."""
    from publicacao import fila
    from publicacao.horario import agora

    p = tmp_path / "ep 3"
    cortes = [{"inicio": 10, "fim": 40, "titulo": "do dono", "nota": 7}, *(_da_serie(k) for k in range(1, 7)),
              _da_serie(7, descartado=True)]  # fmt: skip
    antigo = cortes if versao == 1 else {"versao": versao, "correcoes": {"a": "b"}, "cortes": cortes}
    _gravar(p / "cortes.json", antigo)
    _gravar(p / "prontos" / "publicacao.json", {"shorts": [{"n": 2, "arquivo": "x", "postado": {"youtube": True}}]})
    _gravar(p / "legendas" / "03_editada.json", {"n": 3})
    _gravar(p / "edicao_shorts" / "04_edicao.json", {"corte": {}})
    fila.adicionar([fila.novo_item("short", p.name, p / "a.mp4", "t", agora(), n=5)])
    (p / "prontos" / "06 - s5.mp4").write_bytes(b"x")  # so gerado: ninguem mexeu, entao espera a nota

    lido = ct.ler_cortes(p, gravar_migracao=False)
    assert _ler(p / "cortes.json") == antigo  # so olhar (a lista do Studio, a cada 4 s) nao grava nada
    assert ct.ler_cortes(p) == lido == _ler(p / "cortes.json")
    assert lido["versao"] == 4 and lido["correcoes"] == ({} if versao == 1 else {"a": "b"})
    assert [n for n, c in enumerate(lido["cortes"], 1) if ct.esperando(c)] == [6, 7]
    assert ct.escolhidos(lido["cortes"], None) == {1, 2, 3, 4, 5}
    assert _ler(p / "cortes.bak.json") == antigo
    # as copias de antes nunca sao trocadas: a nova ganha outro nome
    for k, nome in ((1, "cortes.v3.bak.json"), (2, "cortes.v3.bak2.json")):
        outro = {"versao": 3, "correcoes": {}, "cortes": [{"inicio": k, "fim": k + 20}]}
        _gravar(p / "cortes.json", outro)
        ct.ler_cortes(p)
        assert _ler(p / nome) == outro and _ler(p / "cortes.bak.json") == antigo


def test_dono_mexeu_na_sugestao_ela_volta_a_valer(tmp_path):
    p = tmp_path / "ep"
    _gravar(p / "cortes.json", {"versao": 4, "correcoes": {}, "cortes": [_da_serie(1, situacao="avaliar")]})
    assert ct.escolhidos(ct.ler_cortes(p)["cortes"], None) == set()
    _gravar(p / "edicao_shorts" / "01_autoedit.json", {"n": 1})
    assert ct.escolhidos(ct.ler_cortes(p)["cortes"], None) == {1}
    assert "situacao" not in _ler(p / "cortes.json")["cortes"][0]


def test_projeto_so_com_sugestoes_continua_pedindo_os_cortes(tmp_path, monkeypatch):
    from nucleo import projetos
    from shorts import lote

    p = tmp_path / "ep 1"
    _gravar(p / "projeto.json", {"fonte_baixada": True})
    _gravar(p / "transcricao.json", {"segmentos": []})
    (p / "transcricao_para_claude.txt").write_text("[00:00:00-00:00:05] oi", encoding="utf-8")
    assert projetos.so_video_longo(projetos.info_projeto(p))
    _gravar(p / "analise" / ct.ARQ_SUGERIDOS, {"versao": 1, "sugestoes": [{"id": "a", "inicio": 1, "fim": 30}]})
    _gravar(p / "cortes.json", {"versao": 3, "correcoes": {}, "cortes": [_da_serie(1)]})
    i = projetos.info_projeto(p)
    assert (i["n_cortes"], i["tem_cortes"], i["n_sugestoes"], i["proximo"]) == (0, False, 2, "cortes")
    assert not projetos.so_video_longo(i) and lote.precisa_cortes(p) and lote.n_cortes(p) == 0
    _gravar(p / "cortes.json", {"versao": 4, "correcoes": {}, "cortes": []})  # escolheu e nada passou
    assert projetos.info_projeto(p)["tem_cortes"] and not lote.precisa_cortes(p)
    _gravar(p / "cortes.json", {"versao": 4, "cortes": [{"inicio": 1, "fim": 20}, _da_serie(1, situacao="avaliar")]})
    assert projetos.info_projeto(p)["n_cortes"] == 1 and not lote.precisa_cortes(p)


def test_nota_de_0_a_100_e_teto(tmp_path):
    assert ct.nota_do({"nota100": 84}) == 8.4 and ct.nota100_do({"nota": 7}) == 70 and ct.nota100_do({}) == 50
    cortes = [{"nota": 8.4, "nota100": 84}, {"nota": 8.4, "nota100": 84.4}, {"nota": 9, "situacao": "avaliar"},
              {"nota": 10, "descartado": True}, {"nota": 6}]  # fmt: skip
    assert ct.escolhidos(cortes, 1) == {2} and ct.escolhidos(cortes, None) == {1, 2, 5}
