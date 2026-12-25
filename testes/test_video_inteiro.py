# Testes do "video inteiro" (1.29.0): a serie sai como um video so, na ordem, sem cartela nem texto, com corte e musica pelo
# ritmo de cada cena (app/videos_longos/video_inteiro.py).
from fractions import Fraction

import pytest


def _m(i, ep, a, b, clima="engracado", nota=8, **mais):
    return {"id": i, "ep": ep, "inicio": a, "fim": b, "pico": a + 5, "nota": nota, "clima": clima, "titulo": i, **mais}


def _roteiro():
    cand = [_m("a1", 1, 10, 40, "caotico"), _m("a2", 1, 100, 130, "tenso"), _m("b1", 2, 40, 70, "calmo")]
    return {"candidatos": cand, "ordem": ["a1", "a2", "b1"], "efeitos": [], "climax": [],
            "blocos": [{"ep": 1, "cartela": "EP 1 · a"}, {"ep": 2, "cartela": "EP 2 · b"}]}  # fmt: skip


FONTES = {e: {"video": f"{e}.mp4", "fim_util": 500, "zonas": []} for e in (1, 2)}


def test_um_video_so_sem_cartela_e_emendado_entre_os_episodios():
    from videos_longos import render_melhores as r
    from videos_longos import transicoes as tr

    pecas = r.planejar(_roteiro(), FONTES, tr.identidade({}, {}), {})
    assert [p["tipo"] for p in pecas] == ["trecho", "emenda", "trecho", "emenda", "trecho"]
    assert pecas[3]["ep"] == 1 and pecas[3]["ep_b"] == 2
    # a correria corta em cima; o drama deixa respirar
    assert pecas[1]["a"] + pecas[1]["j"] == pytest.approx(40.15) and pecas[3]["a"] + pecas[3]["j"] == pytest.approx(131)
    caps = r.capitulos_finais(pecas, r.tempos_das_pecas(pecas, Fraction(30)), _roteiro())
    assert [c["titulo"] for c in caps] == ["EP 1 · a", "EP 2 · b"]
    # a retrospectiva e quem desligou continuam com as cartelas
    for cfg, rot in (({"mm_video_inteiro": False}, _roteiro()), ({}, {**_roteiro(), "modo": "retrospectiva"})):
        assert [p["tipo"] for p in r.planejar(rot, FONTES, tr.identidade({}, {}), cfg)].count("cartela") == 2


def test_pausa_some_na_correria_e_fica_no_drama():
    from videos_longos import render_melhores as r
    from videos_longos import transicoes as tr

    palavras = [(10.0, 20.0), (23.0, 40.0), (100.0, 110.0), (113.0, 130.0)]  # 3 s de pausa em cada cena
    sinais = {
        1: {"palavras": palavras, "volume": [0.1] * 5000, "passo": 0.1},
        2: {"palavras": [(40.0, 70.0)], "volume": [0.1] * 5000, "passo": 0.1},
    }
    pecas = r.planejar(_roteiro(), FONTES, tr.identidade({}, {}), {}, sinais)
    quantos = [sum(p["tipo"] == "trecho" and p["id"] == i for p in pecas) for i in ("a1", "a2")]
    assert quantos == [2, 1]


def test_cenas_quase_coladas_viram_uma():
    from videos_longos import video_inteiro as vi

    c = [_m("a", 1, 10, 40), _m("b", 1, 55, 80), _m("c", 1, 90, 120), _m("d", 1, 300, 320), _m("e", 2, 330, 350)]
    junto = {m["id"]: m["fim"] for m in vi.juntar_cenas([m["id"] for m in c], c, {1: [{"inicio": 82, "fim": 85}]})}
    assert junto == {"a": 55, "b": 80, "c": 120, "d": 320, "e": 350}  # entre b e c tem uma zona proibida
    assert c[0]["fim"] == 40


def test_nenhum_texto_na_tela():
    from videos_longos import imagem_melhores as im
    from videos_longos import roteiro_melhores as rm

    rot = _roteiro()
    rot["candidatos"][0]["contexto_tela"] = "5ª tentativa"
    peca = {"tipo": "trecho", "id": "a1", "ep": 1, "a": 10.0, "b": 40.0, "dur": 30.0, "contador": 2}
    for cfg, tem in (({}, False), ({"mm_video_inteiro": False}, True)):
        p = dict(peca)
        im.enfeitar([p], [0.0], rot, cfg, rm.config_roteiro(cfg, {}), {}, {}, {})
        assert bool(p.get("textos")) is tem


def test_musica_entra_quando_o_ritmo_muda_e_depois_respira():
    from videos_longos import video_inteiro as vi

    por_id = {"a": {"clima": "caotico"}, "x": {"clima": "calmo"}, "b": {"clima": "tenso"}, "c": {"clima": "engracado"}}
    linhas = [(0, 200, "a", 1, 0, 1), (200, 210, "x", 1, 0, 1), (210, 260, "b", 1, 0, 1), (260, 400, "c", 1, 0, 1)]
    js = vi.janelas_da_musica(linhas, por_id, [(209.0, 212.0)])
    assert [(j["inicio"], j["fim"], j["clima"]) for j in js] == [
        (0, 90, "caotico"),
        (212.0, 260, "tenso"),
        (260, 300, "engracado"),
    ]


def test_roteiro_anda_na_ordem_e_o_pedido_fala_da_historia():
    from testes.test_1_20_0 import _momentos_serie

    from videos_longos import roteiro_melhores as rm

    conf = rm.config_roteiro({}, {})
    cand, _ = rm.pre_selecionar(_momentos_serie(), 480.0, conf)
    r = rm.pelo_studio(cand, 480.0, {}, {}, "S", conf)
    validar, por_id = rm.validador(cand, 480.0, conf), {m["id"]: m for m in cand}
    assert validar(r) == [], validar(r)
    tempos = [(por_id[i]["ep"], por_id[i]["inicio"]) for i in r["ordem"]]
    assert tempos == sorted(tempos) and not r["musica"]
    trocada = [r["ordem"][1], r["ordem"][0], *r["ordem"][2:]]
    assert "ordem em que os momentos aconteceram" in " ".join(validar({**r, "ordem": trocada}))
    duracao = {"alvo": 480.0, "texto": "x"}
    assert "UM VÍDEO INTEIRO" in rm.pedido(cand, {}, duracao, {}, "S", conf, [])
    antigo = rm.config_roteiro({"mm_video_inteiro": False}, {})
    assert "UM VÍDEO INTEIRO" not in rm.pedido(cand, {}, duracao, {}, "S", antigo, [])
