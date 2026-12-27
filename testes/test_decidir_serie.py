# DECIDIR A SERIE (docs/PLANO SERIES.md, Fase 4): cada linha das tabelas 9.1 a 9.7 com sinais inventados, sem ffmpeg e sem Claude.
# Metade destes testes e sobre o que NAO pode sair: perder jogo e o pior erro.
import random

import pytest

from autoedit import decidir_serie as ds
from videos_longos import categorias

SIM = {"tirar_saidas": True, "tirar_esperas": True, "resumir_farm": True}


def acontece(a, b, tipo="jogando", conf="alta", **mais):
    return {"inicio": a, "fim": b, "tipo": tipo, "o_que": "", "cartao": "", "confianca": conf, "mudou": "", **mais}


def fala(*pedacos):
    """Uma palavra por segundo em cada pedaco (a, b)."""
    return [(t, t + 0.4) for a, b in pedacos for t in range(int(a), int(b))]


def bloco(a, b, papel="progresso", interesse=5, **mais):
    return {
        "id": f"b{a}",
        "inicio": a,
        "fim": b,
        "papel": papel,
        "interesse": interesse,
        "resumo": "r",
        "lugar": "",
        "cartao": "",
        "depende_de": [],
        **mais,
    }


def live(categoria="farm", dur=1200.0, acont=(), **mais):
    leitura = {
        "blocos": mais.pop("blocos", []),
        "objetivo_em": mais.pop("objetivo_em", None),
        "silencios": mais.pop("silencios", []),
    }
    return {"duracao": dur, "categoria": categorias.da(categoria), "pedido": SIM, "acontecimentos": list(acont) or [acontece(0, dur)],
            "leitura": leitura, "introducao": None, "eventos": [], "presenca": None, "avisos": [], "palavras": [], "parado": [],
            "mostra": 30, **mais}  # fmt: skip


def saem(m, motivo=None):
    return [(c["inicio"], c["fim"]) for c in ds.decidir(m)["cortes"] if c["teria"] and motivo in (None, c["motivo"])]


def sugere(m):
    return [(c["motivo"], c["inicio"], c["fim"]) for c in ds.decidir(m)["cortes"] if not c["teria"]]


def aviso(a, texto="já volto", tipo="saida"):
    return {"inicio": a, "fim": a + 1.0, "tipo": tipo, "frase": texto, "texto": texto}


def vazio(a, b, conf="alta"):
    return {"inicio": a, "fim": b, "confianca": conf}


# ------------------------------------------------------------------ 9.2 a espera antes de comecar
def test_espera_do_comeco_sai_ate_o_jogo_andar():
    m = live(acont=[acontece(0, 300, "espera"), acontece(300, 1200)], palavras=fala((310, 330)))
    assert saem(m) == [(0, pytest.approx(300, abs=1))]
    m["introducao"] = (
        100.0,
        130.0,
    )  # com introducao: ela fica, e sai o que vem depois dela (e a tela de espera de antes)
    assert saem(m) == [(0, 100), (pytest.approx(130, abs=1), pytest.approx(300, abs=1))]


def test_o_comeco_para_antes_da_primeira_fala_que_abre():
    m = live(
        acont=[acontece(0, 300, "espera"), acontece(300, 1200)],
        palavras=fala((200, 260)),
        blocos=[bloco(200, 260, "contexto")],
    )
    assert saem(m, "espera_inicio") == [(0, pytest.approx(197, abs=0.1))]


def test_menu_do_civilization_ja_e_jogo():
    m = live("estrategia", acont=[acontece(0, 300, "menu"), acontece(300, 1200)])
    assert saem(m) == []


@pytest.mark.parametrize("acont", [
    [acontece(0, 1200)],  # comecou jogando
    [acontece(0, 1200, "menu")],  # so menu: nunca andou um minuto
    [acontece(0, 300, "espera", "media"), acontece(300, 1200)],  # sem certeza da espera
    [acontece(0, 300, "espera"), acontece(300, 1200, conf="baixa")],  # sem certeza do jogo
])  # fmt: skip
def test_comeco_sem_certeza_nao_corta(acont):
    assert saem(live("plataforma", acont=acont), "espera_inicio") == []


def test_o_objetivo_dito_na_espera_fica():
    m = live(
        acont=[acontece(0, 300, "espera"), acontece(300, 1200)],
        introducao=(0.0, 20.0),
        objetivo_em=100.0,
        palavras=fala((100, 110)),
    )
    assert all(b <= 95.1 or a >= 114.9 for a, b in saem(m))


# ------------------------------------------------------------------ 9.3 a saida
def saida(**mais):
    """Avisa aos 100, a tela para de 105 a 200 e ele volta falando aos 200."""
    base = {
        "avisos": [aviso(100)],
        "palavras": fala((60, 100), (200, 260)) + [(100.0, 100.4), (100.5, 101.0)],
        "parado": [(105.0, 200.0)],
    }
    return live("plataforma", **{**base, **mais})


PAUSA = [acontece(0, 102), acontece(102, 200, "espera", o_que="jogo pausado"), acontece(200, 1200)]


def test_dois_sinais_a_saida_sai_com_a_frase():
    (corte,) = saem(saida(acont=PAUSA))
    assert corte == (pytest.approx(100, abs=0.7), pytest.approx(200, abs=0.6))
    (corte,) = saem(saida(avisos=[], presenca=[vazio(110, 195)]))
    assert corte == (pytest.approx(110, abs=0.1), pytest.approx(195, abs=0.1))
    c = ds.decidir(saida(presenca=[vazio(110, 195)]))["cortes"][0]
    assert c["confianca"] == "alta" and len(c["sinais"]) == 3


def test_ja_volto_aqui_nessa_fase_e_gameplay():
    assert saem(saida(parado=[])) == [] and sugere(saida(parado=[])) == []


def test_o_amigo_continua_jogando_ou_falando():
    jogando = saida(parado=[], presenca=[vazio(105, 200)])
    assert saem(jogando) == [] and [x[0] for x in sugere(jogando)] == ["saida"]
    assert saem(saida(palavras=fala((60, 260)))) == []


def test_sem_avisar_e_sem_camera_fica_com_sugestao():
    m = saida(avisos=[])
    assert saem(m) == [] and sugere(m) == [("saida", pytest.approx(105, abs=1), pytest.approx(200, abs=1))]


def test_pessoa_imovel_lendo_fica():
    """A camera viu alguem (presenca vazia): so a tela parada nao tira nada."""
    assert saem(saida(avisos=[], presenca=[])) == []


def test_saida_curta_e_saida_sem_fim_ficam():
    assert saem(saida(parado=[(105.0, 109.0)], palavras=fala((60, 100), (107, 260)))) == []
    longa = live("farm", 9000.0, avisos=[aviso(100)], parado=[(105.0, 8000.0)])
    assert saem(longa) == []


def test_ultimas_palavras_antes_de_levantar_ficam():
    m = saida(palavras=fala((60, 107), (200, 260)), acont=PAUSA)
    ((a, b),) = saem(m)
    assert a >= 106.4 and b <= 200.1


def test_conquista_no_meio_da_saida_fica():
    m = saida(acont=[acontece(0, 150), acontece(150, 152, "conquista"), acontece(152, 1200)], presenca=[vazio(104, 200)])
    assert all(b <= 130.1 or a >= 159.9 for a, b in saem(m)) and saem(m)


# ------------------------------------------------------------------ 9.4 esperando um amigo
def lobby(categoria="farm", a=300, b=400, conf="alta", **mais):
    return live(categoria, acont=[acontece(0, a), acontece(a, b, "espera", conf), acontece(b, 1200)], **mais)


def test_lobby_mudo_sai_e_o_curto_fica():
    assert saem(lobby()) == [(pytest.approx(300, abs=0.1), pytest.approx(400, abs=0.1))]
    assert saem(lobby(b=325)) == []
    assert saem(lobby(conf="baixa")) == [] and sugere(lobby(conf="baixa"))


def test_papo_na_espera():
    papo = {"palavras": fala((310, 390))}
    bom, fraco = [bloco(300, 400, "conversa", 8)], [bloco(300, 400, "conversa", 2)]
    assert saem(lobby(blocos=bom, **papo)) == []
    assert saem(lobby(blocos=fraco, **papo)) == [(pytest.approx(300, abs=1), pytest.approx(400, abs=1))]
    assert saem(lobby("plataforma", blocos=fraco, **papo)) == [] and sugere(lobby("plataforma", blocos=fraco, **papo))
    assert saem(lobby(**papo)) == []  # sem a leitura do Claude ninguem sabe se o papo e bom


def test_jogo_pausado_sozinho_nao_e_esperar_amigo():
    m = live(acont=[acontece(0, 300), acontece(300, 400, "espera", o_que="jogo pausado"), acontece(400, 1200)])
    assert saem(m) == [] and [x[0] for x in sugere(m)] == ["saida"]


def test_risada_na_espera_fica():
    m = lobby(eventos=[{"inicio": 350, "fim": 352, "tipo": "risada"}])
    assert saem(m) == [(pytest.approx(300, abs=0.1), 345), (355, pytest.approx(400, abs=0.1))]


# ------------------------------------------------------------------ 9.5 o farm
def farm(categoria="farm", conf="alta", a=300, b=900, extra=(), **mais):
    partes = [acontece(0, a), acontece(a, b, "farm", conf, cartao="minerando ferro"), acontece(b, 1200)]
    for x in extra:  # corta o farm e poe outra coisa no meio
        k = next(k for k, p in enumerate(partes) if p["inicio"] < x["inicio"] < p["fim"])
        p = partes[k]
        partes[k : k + 1] = [{**p, "fim": x["inicio"]}, x, {**p, "inicio": x["fim"]}]
    return live(categoria, acont=partes, **mais)


def test_farm_mostra_o_comeco_e_o_fim():
    (c,) = ds.decidir(farm())["cortes"]
    assert (c["inicio"], c["fim"]) == (pytest.approx(330, abs=0.1), pytest.approx(885, abs=0.1))
    assert c["cartao"] == "minerando ferro" and c["teria"]


def test_estrela_no_meio_do_farm_vira_dois_pulos():
    m = farm(extra=[acontece(600, 605, "conquista")])
    assert saem(m, "farm") == [(330, 580), (pytest.approx(635, abs=0.1), 885)]
    m = farm(extra=[acontece(600, 605, "menu", "media")])  # abrir o inventario nao parte o farm
    assert saem(m, "farm") == [(330, 885)]


@pytest.mark.parametrize("m", [farm("plataforma"), farm("terror"), farm(conf="media"), farm(b=470),
                               farm(palavras=fala((400, 700)))])  # fmt: skip
def test_farm_que_fica(m):
    assert saem(m) == []


def test_papo_fraco_por_cima_do_farm_sai_junto_e_o_bom_fica():
    assert saem(farm(palavras=fala((400, 700)), blocos=[bloco(400, 700, "conversa", 2)])) == [(330, 885)]
    bons = saem(farm(palavras=fala((400, 700)), blocos=[bloco(400, 700, "conversa", 8)]))
    assert bons == [(330, pytest.approx(400, abs=1)), (pytest.approx(700, abs=1), 885)]


# ------------------------------------------------------------------ o pedido e as travas
@pytest.mark.parametrize("campo, m", [("tirar_saidas", saida(presenca=[vazio(110, 195)])), ("tirar_esperas", lobby()), ("resumir_farm", farm())])
def test_o_dono_disse_nao(campo, m):
    assert saem(m)
    assert ds.decidir({**m, "pedido": {**SIM, campo: False}})["cortes"] == []


def test_o_que_o_dono_mandou_manter_fica():
    assert saem(farm(manter=[(300, 900)])) == []


def test_passou_do_teto_vira_sugestao():
    m = lobby("plataforma", a=300, b=700)  # 400 s de 1200 = 33%, e o teto e 25%
    r = ds.decidir(m)
    assert saem(m) == [] and r["cortes"] and "demais" in r["aviso"]
    m = live("plataforma", acont=[acontece(0, 300), acontece(300, 500, "espera", "media"), acontece(500, 700), acontece(700, 900, "espera"),
                                  acontece(900, 1200)])  # fmt: skip
    assert saem(m) == [
        (pytest.approx(700, abs=0.1), pytest.approx(900, abs=0.1))
    ]  # o de certeza alta cabe; o outro vira sugestao


def test_desfecho_que_fica_leva_a_preparacao():
    m = farm(blocos=[bloco(400, 800, "preparacao"), bloco(900, 950, "desfecho", depende_de=["b400"])])
    assert all(b <= 770.1 or a >= 799.9 for a, b in saem(m))


def test_nao_corta_no_meio_da_palavra_e_repetir_da_o_mesmo():
    sorte = random.Random(7)
    for _ in range(60):
        t, acont = 0.0, []
        while t < 1200:
            n = min(1200.0, t + sorte.uniform(5, 300))
            acont.append(acontece(t, n, sorte.choice(["jogando", "farm", "espera", "menu", "conquista", "cena"]), sorte.choice(["alta", "media", "baixa"]),
                                  cartao="minerando"))  # fmt: skip
            t = n
        palavras = [(x, x + 0.8) for x in sorted(sorte.uniform(0, 1199) for _ in range(200))]
        parado = ds._juntar((x, x + sorte.uniform(8, 60)) for x in (sorte.uniform(0, 1100) for _ in range(6)))
        blocos = [
            bloco(k * 100, k * 100 + 100, sorte.choice(["conversa", "progresso", "tempo_morto"]), sorte.randint(0, 9))
            for k in range(12)
        ]
        m = live(sorte.choice(["farm", "plataforma", "historia"]), acont=acont, palavras=palavras, parado=parado, blocos=blocos,
                 avisos=[aviso(sorte.uniform(0, 1000))], presenca=[vazio(200, 300)], eventos=[{"inicio": 500, "fim": 501, "tipo": "susto"}])  # fmt: skip
        r = ds.decidir(m)
        assert r == ds.decidir(m)
        fixos, antes = ds.protegidos(m), 0.0
        for c in r["cortes"]:
            assert c["fim"] > c["inicio"] >= antes - 1e-6, "sem sobrepor"
            antes = c["fim"]
            assert not [
                w
                for w in palavras
                if w[0] < c["inicio"] - 1e-3 < w[1] - 2e-3
                and not any(v[0] <= c["inicio"] <= v[1] and v != w for v in palavras)
            ]
            assert sum(y - x for x, y in ds._dentro(fixos, c["inicio"], c["fim"])) < 0.01, "o que nunca sai"
        assert (
            sum(c["fim"] - c["inicio"] for c in r["cortes"] if c["teria"]) <= 1200 * m["categoria"]["corte_max"] + 1e-6
        )


def test_live_de_9_horas_e_rapida():
    import time

    dur = 9 * 3600.0
    acont = [
        acontece(t, t + 60, "farm" if t % 600 else "conquista", cartao="minerando") for t in range(0, int(dur), 60)
    ]
    m = live("farm", dur, acont=acont, palavras=[(t / 2, t / 2 + 0.3) for t in range(int(dur * 2))],
             parado=[(t, t + 20.0) for t in range(0, int(dur), 90)], presenca=[vazio(t, t + 15) for t in range(0, int(dur), 100)])  # fmt: skip
    t0 = time.time()
    ds.decidir(m)
    assert time.time() - t0 < 8


def test_tela_parada_ignora_o_escuro():
    mov = [0.0] * 40
    assert ds.tela_parada({"passo": 0.5, "movimento": mov, "brilho": [0.5] * 40}) == [(0.0, 20.0)]
    assert ds.tela_parada({"passo": 0.5, "movimento": mov, "brilho": [0.02] * 40}) == [] == ds.tela_parada(None)


# ------------------------------------------------------------------ o que a revisao de fora achou
def test_perai_com_a_tela_parada_ainda_pode_ser_jogo():
    """Mirando, lendo ou pensando num quebra-cabeca: "perai" e a tela parada nao bastam."""
    m = live("plataforma", avisos=[aviso(100, "peraí")], parado=[(103.0, 400.0)], palavras=fala((400, 410)))
    assert saem(m) == [] and [x[0] for x in sugere(m)] == ["saida"]
    assert saem({**m, "presenca": []}) == []  # e a camera viu alguem ali
    pausado = [acontece(0, 103), acontece(103, 400, "espera", o_que="jogo pausado"), acontece(400, 1200)]
    assert len(saem({**m, "acontecimentos": pausado}, "saida")) == 1  # aqui o Claude viu a pausa


def test_o_que_ele_jogou_entre_o_aviso_e_a_parada_fica():
    acont = [acontece(0, 120), acontece(120, 200, "espera", o_que="jogo pausado"), acontece(200, 1200)]
    m = live("plataforma", acont=acont, avisos=[aviso(100, "peraí")], palavras=fala((200, 210)))
    assert saem(m, "saida")[0][0] >= 120


@pytest.mark.parametrize(
    "categoria,tipo,conf",
    [("farm", "jogando", "baixa"), ("plataforma", "jogando", "baixa"), ("estrategia", "menu", "alta")],
)
def test_o_amigo_que_continua_jogando_fica(categoria, tipo, conf):
    acont = [acontece(0, 95), acontece(95, 250, tipo, conf), acontece(250, 1200)]
    m = live(categoria, acont=acont, avisos=[aviso(93)], presenca=[vazio(95, 250)], palavras=fala((250, 260)))
    assert saem(m) == []
