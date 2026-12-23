# PACOTE DA LIVE (publicacao/pacote_live.py) e ACABAMENTO do video que ja saiu (publicacao/acabamento.py): o titulo so fala do
# que o dono escreveu, a fila de depois da live e a lista do que so se faz no site do YouTube.
import json
from datetime import timedelta
from pathlib import Path

import pytest

from canal import hoje
from interface_web import acoes
from interface_web import embalagem as tela
from nucleo import claude_local
from publicacao import acabamento, embalagem, fila, ligacoes, pacote_live, revisor, thumbs
from publicacao.horario import agora, iso
from videos_longos import serie_melhores  # noqa: F401 (guarda a pasta dos projetos ao abrir)

PEDIDO = {"jogo": "Mina Azul", "desafio": "zerar em 3 horas sem poção", "com": ""}
CERTO = {"titulos": [{"titulo": "Mina Azul: zerar em 3 horas sem usar poção"}, {"titulo": "Mina Azul com 200 pessoas me caçando"},
                     {"titulo": "LIVE DE HOJE"}, {"titulo": "Será que dá pra zerar sem poção?"},
                     {"titulo": "Sem nenhuma poção até o fim de Mina Azul"}],
         "resumo": "Hoje em Mina Azul eu tento zerar em 3 horas sem poção.", "thumbs": [{"momento": "M01", "texto": "sem poção"}]}  # fmt: skip


@pytest.fixture
def cfg(monkeypatch, tmp_path):
    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "configuracoes")
    monkeypatch.setattr(revisor, "titulos_do_canal", lambda menos=(): [])
    monkeypatch.setattr(acoes, "_tarefas", {})
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    from autoedit import banco_momentos, base

    momentos = [{"projeto": f"Live {k // 5}", "pasta": tmp_path, "video": video, "fonte": "claude", "pico": 10.0 + k, "inicio": 0,
                 "fim": 20, "nota": 9, "titulo": f"Cena {k}"} for k in range(10)]  # fmt: skip
    pedidos = []
    monkeypatch.setattr(banco_momentos, "consultar", lambda **k: pedidos.append(k) or momentos)
    monkeypatch.setattr(base, "areas_do_projeto", lambda pasta, cfg=None: ([0, 0.75, 0.25, 0.25], [0, 0, 1, 1]))
    monkeypatch.setattr(
        thumbs, "montar", lambda m, texto, destino, ident, etiqueta="": bool(Path(destino).write_bytes(b"png"))
    )
    monkeypatch.setattr(thumbs, "melhor_instante", lambda video, t, camera=None: t)
    monkeypatch.setattr(thumbs, "desenho", lambda imagem: [])
    return pedidos


def test_titulo_da_live_so_fala_do_que_o_dono_escreveu(cfg):
    mat = pacote_live.material(PEDIDO)
    assert cfg[0]["jogo"] == "Mina Azul" and cfg[0]["so_com_video"]
    assert [m["live"] for m in mat["momentos"]] == ["Live 0"] * 3 + ["Live 1"] * 3
    erros = " | ".join(pacote_live.validar(mat)(CERTO))
    assert "200 não está" in erros and "LIVE DE HOJE" in erros and "não fala o jogo" in erros
    r = pacote_live.fazer(PEDIDO, pedir=lambda *a: CERTO, avisar=lambda t: None)
    assert [t["titulo"] for t in r["titulos"]] == [
        "Mina Azul: zerar em 3 horas sem usar poção",
        "Sem nenhuma poção até o fim de Mina Azul",
    ]
    assert len(r["thumbs"]) == 3 and r["thumbs"][0]["texto"] == "sem poção" and "Só 2 de 5" in r["aviso"]
    assert r["descricao"].startswith("Hoje em Mina Azul") and pacote_live.guardado()["jogo"] == "Mina Azul"


def test_resumo_que_inventa_numero_ou_claude_fora_do_ar(cfg):
    r = pacote_live.fazer(
        PEDIDO, pedir=lambda *a: {**CERTO, "resumo": "Valendo 500 reais em Mina Azul."}, avisar=lambda t: None
    )
    assert r["descricao"].startswith("Mina Azul: zerar em 3 horas")

    def cair(*a):
        raise claude_local.ErroClaude("sem internet")

    r = pacote_live.fazer(PEDIDO, pedir=cair, avisar=lambda t: None)
    assert not r["titulos"] and len(r["thumbs"]) == 3 and "sem internet" in r["aviso"]


def test_pelas_telas(cfg, monkeypatch):
    pedidos = []
    monkeypatch.setattr(
        tela, "rodar_script", lambda m, *a, projeto="": pedidos.append((m, a)) or type("T", (), {"id": "t1"})
    )
    assert "Escreva o jogo" in acoes.executar("live_pedir", {"jogo": "Mina Azul"})["aviso"]
    assert acoes.executar("live_pedir", PEDIDO)["tarefa"] == "t1"
    assert (
        pedidos[0][0] == "publicacao.pacote_live"
        and json.loads(Path(pedidos[0][1][0]).read_text(encoding="utf-8")) == PEDIDO
    )
    r = acoes.executar("live_ver", {})
    assert r["pacote"] == {} and isinstance(r["jogos"], list)


def test_depois_da_live():
    def info(nome, curto, longo, **mais):
        return {
            "nome": nome,
            "transcrito": True,
            "tipo": "",
            "fonte_baixada": False,
            "proximo": curto,
            "proximo_longo": longo,
            **mais,
        }

    r = pacote_live.depois_da_live([info("A", "cortes", "editar"), info("B", "pronto", "pronto"), info("C", "revisar", "pronto"),
                                    info("D", "transcrever", "transcrever", transcrito=False), info("E", "cortes", "editar", tipo="melhores_serie")])  # fmt: skip
    assert [(x["projeto"], x["falta"], x["tela"]) for x in r] == [("A", ["fazer o episódio", "escolher os Shorts"], "longos"),
                                                                 ("C", ["publicar os Shorts"], "shorts")]  # fmt: skip


# ------------------------------------------------------------------ o acabamento
def _longo(codigo, dias, status="publicado", **mais):
    i = fila.novo_item(
        "longo",
        "p",
        "x.mp4",
        f"Vídeo {codigo[0]}",
        iso(agora() - timedelta(days=dias)),
        link=f"https://youtu.be/{codigo}",
        **mais,
    )
    i["status"] = status
    return i


def test_o_que_falta_nos_videos_no_ar(cfg, monkeypatch, tmp_path):
    a, b = tmp_path / "1.png", tmp_path / "2.png"
    a.write_bytes(b"1"), b.write_bytes(b"2")
    monkeypatch.setattr(embalagem, "guardada", lambda p, ident: {"thumbs": [{"arquivo": str(b)}]})
    monkeypatch.setattr(ligacoes, "ler_ajustes", lambda: {"playlists_do_canal": {"mina azul": "PLmina"}})
    novo, velho = "aaaaaaaaaa1", "bbbbbbbbbb2"
    fila.adicionar(
        [_longo(novo, 3, thumb=str(a), playlist="Mina Azul"), _longo(velho, 90), _longo("cccccccccc3", -2, "agendado")]
    )
    r = acoes.executar("acabamento", {})["itens"]
    assert [i["codigo"] for i in r] == [novo] and [f["passo"] for f in r[0]["faltam"]] == ["tela_final", "comparar"]
    assert hoje._acabamento()[0]["ir"] == {"acao": "acabamento"}
    assert "Marque" in acoes.executar("acabamento_fazer", {"fazer": "pedir", "marcados": {novo: []}})["aviso"]
    r = acoes.executar("acabamento_fazer", {"fazer": "pedir", "marcados": {novo: ["comparar"]}, "so_arquivo": True})
    texto = Path(r["pedido"]).read_text(encoding="utf-8")
    assert str(a) in texto and str(b) in texto and "Tela final:" not in texto and "list=PLmina" not in texto
    acoes.executar("acabamento_fazer", {"fazer": "feito", "marcados": {novo: ["comparar"]}})
    assert [f["passo"] for f in acoes.executar("acabamento", {})["itens"][0]["faltam"]] == ["tela_final"]
    assert "list=PLmina" in acabamento.texto_pedido(acabamento.pendencias())
    acoes.executar("acabamento_fazer", {"fazer": "dispensado", "marcados": {novo: ["tela_final"]}})
    assert not acabamento.pendencias() and not hoje._acabamento()
