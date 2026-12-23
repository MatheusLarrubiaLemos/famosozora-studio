# A RETENCAO EM CIMA DOS CORTES (canal/retencao.py e canal/partes.py): achar as quedas e os picos de verdade (e nao os do
# acaso) e dizer o que estava passando ali em cada tipo de video. Sem internet e sem ffmpeg.
import json
import random
from fractions import Fraction
from pathlib import Path

import pytest

from canal import partes, retencao
from publicacao import rascunhos  # noqa: F401 (guarda a pasta dos projetos ao abrir: tem que ser antes da troca)
from videos_longos import serie_melhores  # noqa: F401

CURVA = [[(k + 1) / 100, 0.9 * 0.988**k + 0.3 * 0.6**k, 0.5] for k in range(100)]  # um video comum: cai muito no comeco


def _com(mudancas: dict) -> list:
    """A curva comum, com gente saindo (0.1 = 10% de quem assistia) ou voltando (-0.1) nestes pontos."""
    out, fator = [], 1.0
    for k, (r, y, rel) in enumerate(CURVA):
        fator *= 1 - mudancas.get(k, 0)
        out.append([r, y * fator, rel])
    return out


# ------------------------------------------------------------------ as quedas e os picos
def test_video_comum_nao_tem_queda_nenhuma():
    assert retencao.acontecimentos(CURVA, 1800, 5000) == []


def test_acha_a_queda_e_o_pico_no_lugar_certo():
    achou = retencao.acontecimentos(_com({40: 0.15, 70: -0.25, 73: 0.18}), 1800, 5000)
    assert [(a["tipo"], a["de"], a["ate"]) for a in achou] == [("queda", 720, 738), ("pico", 1260, 1314)]
    q = achou[0]
    assert (
        q["ate"] == 738 and 7 < q["pontos"] < 10 and q["pessoas"] == round(q["pontos"] * 50)
    )  # o ponto 41 vai de 40% a 41%
    assert next(a for a in achou if a["tipo"] == "pico")["de"] == 1260
    for onde in (12, 40, 80):  # dois ou tres pontos seguidos sao uma queda so, sem pico falso do lado
        for quantos in (2, 3):
            achou = retencao.acontecimentos(_com({onde + k: 0.1 for k in range(quantos)}), 1800, 5000)
            assert [(a["tipo"], a["de"], a["ate"]) for a in achou] == [("queda", 18 * onde, 18 * (onde + quantos))]


def test_quem_pulou_nao_saiu():
    # a curva afunda em 40, fica embaixo e volta em 44: pularam aquele pedaco (nao e uma queda e depois um pico)
    achou = retencao.acontecimentos(_com({40: 0.2, 44: -0.24}), 1800, 5000)
    assert [(a["tipo"], a["de"], a["ate"]) for a in achou] == [("pulo", 720, 792)] and 9 < achou[0]["pontos"] < 12
    # voltou aos poucos, em tres pontos: continua um pulo so
    aos_poucos = retencao.acontecimentos(_com({40: 0.2, 44: -0.08, 45: -0.08, 46: -0.07}), 1800, 5000)
    assert [(a["tipo"], a["de"], a["ate"]) for a in aos_poucos] == [("pulo", 720, 828)]
    # quase ninguem voltou, ou voltou muito depois: sairam mesmo
    assert [a["tipo"] for a in retencao.acontecimentos(_com({40: 0.2, 44: -0.05}), 1800, 5000)][0] == "queda"
    assert [a["tipo"] for a in retencao.acontecimentos(_com({40: 0.2, 60: -0.24}), 1800, 5000)] == ["queda", "pico"]


def test_depois_do_pico_so_conta_quem_saiu_a_mais():
    # subiu 25% e desceu 40%: 20% voltam ao normal, e o resto saiu de verdade
    achou = retencao.acontecimentos(_com({60: -0.25, 63: 0.4}), 1800, 5000)
    assert [(a["tipo"], a["de"]) for a in achou] == [("pico", 1080), ("queda", 1134)]
    assert achou[1]["pontos"] == pytest.approx(25 * CURVA[62][1], abs=1.5)
    # pularam ate a parte boa e reviram: o pulo e o pico sao contados do normal, nao um do outro
    achou = retencao.acontecimentos(_com({30: 0.2, 34: -0.625, 37: 0.231}), 1800, 5000)
    assert [a["tipo"] for a in achou] == ["pulo", "pico"] and achou[1]["pontos"] == pytest.approx(
        30 * CURVA[34][1], abs=2
    )


def test_pouca_gente_nao_prova_nada():
    curva = _com({40: 0.05})
    assert retencao.acontecimentos(curva, 1800, 60) == []  # 60 views
    assert retencao.acontecimentos(curva, 1800, 150) == []  # umas 4 pessoas
    assert retencao.acontecimentos(curva, 1800, 5000)
    assert retencao.acontecimentos([], 1800, 5000) == [] and retencao.acontecimentos(curva, 0, 5000) == []


def test_comeco_e_fim_do_video_nao_contam():
    assert retencao.acontecimentos(_com({98: 0.6, 99: 0.5}), 1800, 5000) == []  # a tela final sempre despenca
    assert not [a for a in retencao.acontecimentos(_com({1: 0.3}), 600, 5000) if a["de"] < 30]
    assert [a["de"] for a in retencao.acontecimentos(_com({12: 0.3}), 40, 5000)] == [
        4.8
    ]  # Short: so o 1o decimo fica fora


def test_publico_sorteado_quase_nunca_acusa_a_toa():
    r, falsos = random.Random(3), 0
    for _ in range(60):
        dentro, curva = 400, []
        for k in range(100):
            dentro -= sum(r.random() < 0.10 * 0.67**k + 0.012 for _ in range(dentro))
            curva.append([(k + 1) / 100, dentro / 400, 0.5])
        falsos += len(retencao.acontecimentos(curva, 1800, 400))
    assert falsos <= 30  # menos de um a cada dois videos


def test_quanto_ainda_assistia():
    curva = [[0.25, 0.8, 0.5], [0.5, 0.6, 0.5], [1.0, 0.2, 0.5]]
    assert retencao.aos(curva, 100, 25) == 0.8 and retencao.aos(curva, 100, 37.5) == 0.7
    assert retencao.aos(curva, 100, 5) == 0.8 and retencao.aos(curva, 100, 100) == 0.2
    assert retencao.aos(curva, 100, 101) is None and retencao.aos([], 100, 5) is None


# ------------------------------------------------------------------ o que passava ali
def _gravar(arq: Path, dados):
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(dados), encoding="utf-8")


def test_capitulos_da_descricao():
    texto = "A live de ontem!\n\n00:00 Começo\n04:30 - A ponte\n(1:02:03) O chefe\nsobe no 12:00 em ponto\n1:01:00 fora de ordem\n9:00:00 depois do fim"
    p = partes.da_descricao(texto, 7200)
    assert [(x["de"], x["ate"], x["nome"]) for x in p] == [
        (0, 270, "Começo"),
        (270, 3723, "A ponte"),
        (3723, 7200, "O chefe"),
    ]
    assert (
        partes.da_descricao("às 12:00 tem vídeo\n12:00 sem capítulos", 7200) == []
        and partes.da_descricao(None, 10) == []
    )


def test_mapa_do_episodio_bate_com_a_conta_dos_tempos():
    from videos_longos import episodios

    plano = {
        "fps": Fraction(30),
        "trechos": [(300, 600), (1200, 900), (3000, 300)],
        "velocidades": {1: 1.5},
        "inseridos": {0: 150, 2: 75},
    }
    mapa, final = episodios.mapa_do_video(plano), episodios.tempo_final(plano)
    assert (
        mapa[0] == [5.0, 20.0, 10.0, 1.0] and mapa[1] == [25.0, 20.0, 40.0, 1.5] and mapa[2] == [47.5, 10.0, 100.0, 1.0]
    )
    for no_video, dura, na_live, vel in mapa:
        for parte in (0.1, 0.5, 0.9):
            assert final(na_live + dura * vel * parte) == pytest.approx(no_video + dura * parte, abs=0.04)


def _episodio(tmp_path, **mais):
    blocos = [{"id": "b1", "inicio": 0, "fim": 100, "papel": "preparacao", "resumo": "junta madeira"},
              {"id": "b2", "inicio": 100, "fim": 200, "papel": "conversa", "resumo": "conta da viagem"},
              {"id": "b3", "inicio": 210, "fim": 300, "papel": "desfecho", "resumo": "a ponte cai"}]  # fmt: skip
    _gravar(tmp_path / "analise" / "fala.json", {"blocos": blocos})
    info = {"duracao": 170, "mapa": [[0, 50, 20, 1], [50.4, 60, 120, 1.0], [115, 25, 180, 2.0], [140, 30, 260, 1]],
            "capitulos": [{"inicio": 0, "titulo": "Começo"}, {"inicio": 90, "titulo": "A ponte"}]}  # fmt: skip
    _gravar(tmp_path / "episodio" / "episodio.json", {**info, **mais})
    return tmp_path


def test_partes_do_episodio(tmp_path):
    p = partes.do_episodio(_episodio(tmp_path), "", 170.6)
    assert [(x["de"], x["ate"], x["nome"], x["papel"]) for x in p] == [
        (0, 50, "junta madeira", "preparacao"),
        (50.4, 110.4, "conta da viagem", "conversa"),
        (115, 125, "conta da viagem", "conversa"),  # 180 a 200 da live, em 2x (o cartao de 4,6 s ficou no meio)
        (125, 130, "", ""),  # 200 a 210: ninguem leu
        (130, 140, "a ponte cai", "desfecho"),
        (140, 170, "a ponte cai", "desfecho"),
    ] or [(x["de"], x["ate"]) for x in p][-1] == (130, 170)
    assert p[1]["trecho"] == [120, 180] and p[-1]["trecho"][1] == 290
    assert partes.do_episodio(tmp_path, "", 300) == []  # gerado de novo com outro tamanho: nao e mais este video
    assert partes.do_episodio(_episodio(tmp_path, id="ep-a"), "ep-b", 170) == []


def test_episodio_antigo_usa_os_capitulos(tmp_path):
    p = partes.do_episodio(_episodio(tmp_path, mapa=None), "", 170)
    assert [(x["de"], x["ate"], x["nome"]) for x in p] == [(0, 90, "Começo"), (90, 170, "A ponte")]


def test_partes_da_serie(tmp_path):
    m = {"id": "completo", "duracao": 60, "momentos": [{"id": "E1M1", "inicio_video": 1.2, "fim_video": 30, "titulo": "A queda",
                                                        "tipo": "fail", "trecho": [10, 38.8]},
                                                       {"id": "E1M2", "inicio_video": 31, "fim_video": 55}]}  # fmt: skip
    _gravar(tmp_path / "melhores.json", {"videos": [{**m, "id": "curta", "duracao": 20}, m]})
    _gravar(
        tmp_path / "roteiro.json",
        {"candidatos": [{"id": "E1M2", "titulo": "O susto", "tipo": "susto", "inicio": 50, "fim": 74}]},
    )
    p = partes.da_serie(tmp_path, "completo", 61)
    assert [(x["de"], x["ate"], x["nome"], x["papel"], x["trecho"]) for x in p] == [
        (1.2, 30, "A queda", "fail", [10, 38.8]), (31, 55, "O susto", "susto", [50, 74])]  # fmt: skip
    assert partes.da_serie(tmp_path, "completo", 90) == []


def _short(tmp_path, corte, **sug):
    _gravar(tmp_path / "cortes.json", {"versao": 4, "cortes": [corte]})
    _gravar(tmp_path / "edicao_shorts" / "01_sugestao.json",
            {"corte": {"inicio": 100, "fim": 130, "inicio_no_short": 2.0, "total": 35.5, **sug}})  # fmt: skip
    return tmp_path


def test_partes_do_short(tmp_path):
    corte = {"inicio": 100, "fim": 130, "virada": 122, "titulo": "x"}
    p = partes.do_short(_short(tmp_path, corte), 1, 35)
    assert [(x["de"], x["ate"], x["papel"]) for x in p] == [
        (0, 2, "gancho"), (2, 24, "preparacao"), (24, 32, "desfecho"), (32, 35, "final")]  # fmt: skip
    p = partes.do_short(_short(tmp_path, corte, internos=[[5, 10]], total=30.5), 1, 30)
    assert [(x["de"], x["ate"]) for x in p] == [(0, 2), (2, 19), (19, 27), (27, 30)]
    p = partes.do_short(_short(tmp_path, {"inicio": 100, "fim": 130}), 1, 35)
    assert [x["papel"] for x in p] == ["gancho", "progresso", "final"]
    assert partes.do_short(_short(tmp_path, corte), 1, 28) == []  # refeito com outro tamanho: nao e mais este
    p = partes.do_short(_short(tmp_path, corte, total=69), 1, 60)  # nao cabia em 60 s: saiu acelerado
    assert p[0]["ate"] == pytest.approx(2 / 1.15, abs=0.01) and p[-1]["ate"] == 60
    assert partes.do_short(tmp_path, 7, 35) == []


def test_ligar_a_queda_ao_pedaco():
    p = [{"de": 0, "ate": 50, "nome": "a"}, {"de": 50, "ate": 58, "nome": "b"}, {"de": 60, "ate": 100, "nome": "c"}]
    achados = [
        {"tipo": "queda", "de": 45, "ate": 63},
        {"tipo": "pico", "de": 58.2, "ate": 59},
        {"tipo": "queda", "de": 90, "ate": 108},
    ]
    assert [(x["parte"] or {}).get("nome") for x in partes.ligar(achados, p)] == ["b", None, "c"]
    assert partes.ligar(achados[:1], []) == [{**achados[0], "parte": None}]


# ------------------------------------------------------------------ de que projeto veio
def test_de_que_projeto_veio_cada_video(monkeypatch, tmp_path):
    from nucleo import comum
    from publicacao import fila

    monkeypatch.setattr(comum, "PASTA_SHORTS", tmp_path)
    itens = [fila.novo_item("short", "Live 1", tmp_path / "01 - a.mp4", "Um Short", "2026-12-01T12:00:00-03:00", n=1, status="publicado",
                            link="https://youtube.com/shorts/short000001"),
             fila.novo_item("longo", "Live 2", tmp_path / "b.mp4", "Ep", "2026-12-01T12:00:00-03:00", status="agendado",
                            link="https://youtu.be/longo000002", episodio={"id": "e2", "numero": 2, "total": 3})]  # fmt: skip
    monkeypatch.setattr(fila, "itens", lambda: itens)
    _gravar(
        tmp_path / "Serie" / "projeto.json",
        {"episodios_publicados": {"completo": {"link": "https://youtu.be/serie000001"}}},
    )
    _gravar(tmp_path / "Live 3" / "projeto.json", {"episodio_publicado": {"link": "https://youtu.be/longo000003"}})
    assert partes.projetos() == {
        "short000001": {"tipo": "short", "projeto": "Live 1", "id": "", "n": 1, "arquivo": "01 - a.mp4"},
        "longo000002": {"tipo": "longo", "projeto": "Live 2", "id": "e2", "n": None},
        "serie000001": {"tipo": "longo", "projeto": "Serie", "id": "completo", "n": None},
        "longo000003": {"tipo": "longo", "projeto": "Live 3", "id": "", "n": None}}  # fmt: skip


def test_arquivo_estragado_cai_na_descricao(monkeypatch, tmp_path):
    from nucleo import comum

    monkeypatch.setattr(comum, "PASTA_SHORTS", tmp_path)
    _gravar(tmp_path / "Live" / "melhores.json", {"videos": [{"duracao": "x"}]})
    video = {"duracao": 100, "descricao": "0:00 Um\n0:50 Dois"}
    onde = {"tipo": "longo", "projeto": "Live", "id": "", "n": None}
    assert [p["nome"] for p in partes.do_video(video, onde)] == ["Um", "Dois"]
    assert [p["nome"] for p in partes.do_video(video, None)] == ["Um", "Dois"]
