# Testes da ORDEM DOS SHORTS (publicacao/ordem_shorts.py): no maximo 2 seguidos do mesmo jogo quando ha opcao, os dias
# que ficaram sem Short usam o estoque, e o que ja esta na fila nao se mexe. Sem internet, sem ffmpeg.
import itertools
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from publicacao import fila, horario  # noqa: E402
from publicacao import ordem_shorts as os_  # noqa: E402
from publicacao.ordem_shorts import LIVRE, intercalar  # noqa: E402


def _aplicar(jogos, calendario, ordem):
    vez = iter(ordem)
    return [(jogos[next(vez)], True) if j is LIVRE else (j, False) for j in calendario]


def _seguidos(jogos, calendario, maximo=2):
    return os_.maior_sequencia(_aplicar(jogos, calendario, intercalar(jogos, calendario, maximo)))[1]


def test_no_maximo_dois_seguidos_quando_ha_opcao():
    jogos = ["bully"] * 5 + ["hytale"] * 3 + ["zelda"]
    ordem = intercalar(jogos, [LIVRE] * 9)
    assert [jogos[k] for k in ordem][:3] == ["bully", "bully", "hytale"]  # a ordem que veio, so com o outro no meio
    assert _seguidos(jogos, [LIVRE] * 9) == 2
    assert sorted(ordem) == list(range(9))  # ninguem some, ninguem repete
    assert [k for k in ordem if jogos[k] == "bully"] == [0, 1, 2, 3, 4]  # dentro do jogo, a ordem de sempre


def test_o_unico_de_outro_jogo_vai_para_o_meio():
    """Com 1 de outro jogo e 4 do mesmo, gastar o outro no comeco deixaria 4 seguidos no fim."""
    assert _seguidos(["zelda", "bully", "bully", "bully", "bully"], [LIVRE] * 5) == 2


def test_conta_os_que_ja_estao_na_fila_antes_e_depois():
    na_fila = ["bully", "bully"]
    ordem = intercalar(["bully", "hytale"], na_fila + [LIVRE, LIVRE])
    assert ordem == [1, 0]
    # um dia que ficou vazio entre dois Bully: entra o outro jogo, e nao um terceiro Bully
    assert intercalar(["bully", "hytale"], ["bully", LIVRE, "bully", LIVRE]) == [1, 0]


def test_sem_opcao_repete_e_jogo_desconhecido_nao_conta():
    assert intercalar(["bully"] * 4, [LIVRE] * 4) == [0, 1, 2, 3]
    assert intercalar(["", "", "", "bully"], [LIVRE] * 4) == [0, 1, 2, 3]
    assert os_.maior_sequencia([("", True)] * 5) == ("", 0)


def test_desligado_fica_como_veio():
    assert intercalar(["a", "a", "a", "b"], [LIVRE] * 4, 0) == [0, 1, 2, 3]
    assert os_.maximo_seguidos({"shorts_seguidos_do_jogo": 0}) == 0
    assert os_.maximo_seguidos({"shorts_seguidos_do_jogo": "x"}) == os_.maximo_seguidos({}) == 2


def test_perto_da_melhor_ordem_possivel():
    """No fim da fila (o caso comum), com 2 seguidos, a conta acha a menor sequencia possivel em todos os casos."""
    sorteio = random.Random(5)
    for _ in range(300):
        jogos = [sorteio.choice("aabc") for _ in range(sorteio.randint(1, 6))]
        calendario = [sorteio.choice("abc") for _ in range(sorteio.randint(0, 3))] + [LIVRE] * len(jogos)
        melhor = min(os_.maior_sequencia(_aplicar(jogos, calendario, p))[1]
                     for p in set(itertools.permutations(range(len(jogos)))))  # fmt: skip
        assert _seguidos(jogos, calendario) <= max(2, melhor), (jogos, calendario)


def test_mil_shorts_num_instante():
    jogos = [f"jogo {k % 7}" for k in range(1000)]
    assert _seguidos(jogos, [LIVRE] * 1000) <= 2


# ------------------------------------------------------------------ datas
def _dia(texto):
    return horario.em_brasilia(f"{texto}T12:00")


def test_estoque_cobre_primeiro_os_dias_sem_short():
    ref = _dia("2026-12-01")
    ocupados = [_dia("2026-12-03"), _dia("2026-12-06")]
    vazios = horario.dias_sem_short(ocupados, "12:00", ref)
    assert [f"{d:%d}" for d in vazios] == ["02", "04", "05"]
    datas = horario.dias_para_o_estoque(ocupados, 5, "12:00", ref)
    assert [f"{d:%d}" for d in datas] == ["02", "04", "05", "07", "08"]
    assert [f"{d:%d}" for d in horario.dias_para_o_estoque(ocupados, 2, "12:00", ref)] == ["02", "04"]
    assert horario.dias_sem_short([], "12:00", ref) == []


@pytest.fixture
def canal(tmp_path, monkeypatch):
    """Tres projetos de jogos diferentes, com Shorts prontos, e uma fila com dois do mesmo jogo."""
    from nucleo import comum
    from nucleo.comum import gravar_json
    from videos_longos import retrospectiva

    pasta = tmp_path / "shorts"
    for modulo in (comum, retrospectiva):
        monkeypatch.setattr(modulo, "PASTA_SHORTS", pasta)
    monkeypatch.setattr(fila, "arquivo", lambda: tmp_path / "fila.json")
    monkeypatch.setattr(horario, "agora", lambda: _dia("2026-12-01"))
    for nome, jogo, quantos in (("live A", "Bully", 3), ("live B", "Hytale", 1), ("live C", "", 1)):
        prontos = pasta / nome / "prontos"
        prontos.mkdir(parents=True)
        gravar_json(pasta / nome / "projeto.json", {"video": f"C:/videos/{nome}.mp4", "jogo": jogo})
        shorts = [{"n": n, "arquivo": f"0{n}.mp4"} for n in range(1, quantos + 1)]
        for s in shorts:
            (prontos / s["arquivo"]).write_bytes(b"x")
        gravar_json(prontos / "publicacao.json", {"shorts": shorts})
    return pasta


def _rascunho(pasta, projeto, n, dia):
    return fila.novo_item("short", projeto, pasta / projeto / "prontos" / f"0{n}.mp4", f"{projeto} {n}", _dia(dia))


def test_organizar_troca_quem_vai_em_cada_dia_e_nao_mexe_na_fila(canal):
    fila.adicionar([_rascunho(canal, "live A", 1, "2026-12-02"), _rascunho(canal, "live A", 2, "2026-12-03")])
    antes = fila.itens()
    novos = [_rascunho(canal, "live A", 3, "2026-12-04"), _rascunho(canal, "live B", 1, "2026-12-05")]
    saida = os_.organizar(novos, {})
    assert [(i["projeto"], i["horario"][:10]) for i in saida] == [("live B", "2026-12-04"), ("live A", "2026-12-05")]
    assert fila.itens() == antes
    assert os_.aviso_de_sequencia(saida, {}) == ""


def test_aviso_diz_o_jogo_e_se_ha_com_que_intercalar(canal):
    tres = [_rascunho(canal, "live A", n, f"2026-12-0{n + 1}") for n in (1, 2, 3)]
    aviso = os_.aviso_de_sequencia(tres, {})
    assert "3 Shorts seguidos de Bully" in aviso and "2 Shorts de outros jogos" in aviso
    fila.adicionar([_rascunho(canal, "live B", 1, "2026-12-20"), _rascunho(canal, "live C", 1, "2026-12-21")])
    assert "Não há Short pronto de outro jogo" in os_.aviso_de_sequencia(tres, {})
    assert os_.aviso_de_sequencia(tres, {"shorts_seguidos_do_jogo": 0}) == ""


def test_estoque_conta_so_o_que_esta_sem_data(canal):
    assert os_.estoque() == {"prontos": 5, "ate": "", "vazios": []}
    fila.adicionar([_rascunho(canal, "live A", 1, "2026-12-02"), _rascunho(canal, "live B", 1, "2026-12-04")])
    assert os_.estoque() == {"prontos": 3, "ate": "sex 04/12", "vazios": ["03/12"]}


def test_publicar_todos_pela_tela_ja_vem_intercalado(canal, monkeypatch):
    from interface_web import paginas
    from nucleo import projetos

    monkeypatch.setattr(projetos, "listar_projetos", lambda: [
        {"nome": n, "pasta": canal / n, "tipo": ""} for n in ("live C", "live B", "live A")])  # fmt: skip
    rev = paginas.executar("publicar_todos", {})["revisao"]
    assert [i["projeto"] for i in rev["itens"]] == ["live A", "live A", "live B", "live A", "live C"]
    assert [i["horario"] for i in rev["itens"]] == [f"0{d}/12/2026 12:00" for d in (2, 3, 4, 5, 6)]
    assert rev["aviso"] == ""
    assert paginas.executar("estoque", {})["prontos"] == 5
