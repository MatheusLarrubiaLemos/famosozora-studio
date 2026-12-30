# 1.34.1: o Short que esta no canal e nao na fila deste Studio conta no "Sem Short: hoje", na semana e nos dias livres.
from datetime import datetime

import pytest

from canal import api, videos
from canal.hoje import do_short
from nucleo.comum import gravar_json
from publicacao import fila, semana
from publicacao.horario import BRASILIA, dias_para_o_estoque

HOJE = datetime(2026, 12, 30, 12, 41, tzinfo=BRASILIA)


def _v(codigo, titulo, tipo="short", situacao="public", no_ar="2026-12-30T15:00:00Z", vai=""):
    return {"codigo": codigo, "titulo": titulo, "formato": tipo, "situacao": situacao, "no_ar": no_ar, "vai_ao_ar": vai}


@pytest.fixture
def canal(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "pasta_dados", lambda: tmp_path)
    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "configuracoes")
    return lambda *lista: gravar_json(tmp_path / videos.ARQUIVO, {"videos": list(lista)})


def _vazios():
    return [d["rotulo"] for d in semana.dias_da_semana(HOJE) if not d["shorts"]]


def test_short_do_canal_conta_mesmo_fora_da_fila(canal):
    assert _vazios()[:2] == ["hoje", "amanhã"]
    canal(_v("aaaaaaaaaaa", "O bicho no teto"),  # saiu ao meio-dia de hoje
          _v("bbbbbbbbbbb", "O pinguim", situacao="private", no_ar="2026-12-29T10:00:00Z", vai="2026-12-31T15:00:00Z"),
          _v("ccccccccccc", "Rascunho", situacao="private", no_ar="2027-01-01T15:00:00Z"),  # privado e sem data: nao conta
          _v("ddddddddddd", "Live", tipo="live", no_ar="2027-01-02T15:00:00Z"),
          _v("eeeeeeeeeee", "De madrugada", no_ar="2027-01-04T01:00:00Z"))  # fmt: skip
    vazios = _vazios()
    assert vazios[:2] == ["sex 01/01", "sáb 02/01"] and "dom 03/01" not in vazios  # 22 h de domingo em Brasilia
    assert "hoje" not in do_short({"prontos": 0}, vazios)[0]["titulo"]
    # e o proximo Short pronto nao cai em cima deles
    assert f"{dias_para_o_estoque(fila.horarios_de_shorts(), 1, '12:00', HOJE)[0]:%d/%m}" == "01/01"


def test_o_que_esta_na_fila_nao_conta_duas_vezes(canal, tmp_path):
    com_link = fila.novo_item("short", "p", tmp_path / "a.mp4", "Antes", "2026-12-30T12:00:00-03:00", status="agendado")
    com_link["link"] = "https://youtu.be/aaaaaaaaaaa"
    enviando = fila.novo_item("short", "p", tmp_path / "b.mp4", "O pinguim", "2026-12-31T12:00:00-03:00", status="enviando")
    fila.adicionar([com_link, enviando])
    canal(_v("aaaaaaaaaaa", "Titulo que mudei no YouTube"), _v("bbbbbbbbbbb", "O pinguim", situacao="private", vai="2026-12-31T15:00:00Z"))
    assert [len(d["shorts"]) for d in semana.dias_da_semana(HOJE)[:3]] == [1, 1, 0]
    assert len(fila.itens()) == 2  # nada do canal foi gravado na fila


def test_canal_estragado_ou_desligado_vale_a_fila(canal, monkeypatch):
    assert fila.com_os_do_canal() == []
    monkeypatch.setattr(videos, "fora_da_fila", lambda _i: 1 / 0)
    assert fila.com_os_do_canal() == []
