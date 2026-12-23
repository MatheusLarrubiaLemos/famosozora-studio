# Fase 4 (1.23.0): a costura do episodio (videos_longos/costura.py) e os pedacos que vao para o ffmpeg
# (videos_longos/pecas_episodio.py). Aqui so contas, com live inventada: cartao quando pula tempo ou lugar, som que
# atravessa a emenda sem trazer palavra cortada, recapitulacao so depois da introducao, efeitos com parcimonia, contador
# das tentativas e a duracao/capitulos contando tudo isso. O video de verdade e medido em test_ponta_a_ponta_episodio.py.
import random
from fractions import Fraction

import pytest
from testes.test_papeis import bloco, leitura

FPS = Fraction(30)


def plano_de(*ficam, fps=FPS, secas=(), velocidades=None):
    """Plano com os trechos (inicio, fim) em segundos."""
    trechos = [(round(a * fps), round((b - a) * fps)) for a, b in ficam]
    vel = dict(velocidades or {})
    quadros = sum(Fraction(n) / Fraction(vel.get(k, 1)).limit_denominator(100) for k, (_, n) in enumerate(trechos))
    return {"cortes": [], "trechos": trechos, "secas": set(secas), "velocidades": vel, "fade_audio": 0.01,
            "autoedit": {"n": 0, "segundos": 0}, "pausas": {"n": 0, "segundos": 0.0}, "abertura": None, "fps": fps,
            "dur_original": 9999.0, "dur_final": float(quadros / fps)}  # fmt: skip


def material(d=None, palavras=(), **mais):
    base = {"dados": {}, "cfg": {}, "leitura": d or leitura(bloco("b1", 0, 5000)), "eventos": [], "marcadores": [],
            "palavras": [(a, b, "fala") for a, b in palavras], "recap": None, "camera": None, "numero": None}  # fmt: skip
    return {**base, **mais}


def costurar(plano, m=None, **cfg):
    from videos_longos import costura

    m = m or material()
    return costura.costurar(plano, {**m, "cfg": {**m["cfg"], **cfg}})


# ------------------------------------------------------------------ textos e numeros


def test_numero_do_episodio():
    from videos_longos.costura import numero_na_serie as num

    assert num({"serie": {"nome": "Hytale", "episodio": 7}}, "Hytale #3") == 7
    assert num({}, "O CASTELO CAIU | Hytale #12") == 12
    assert num({}, "", "Hytale ep 4") == 4 and num({}, "Hytale episódio 9") == 9
    assert num({}, "Zerei em 3 horas", "live 2026-12-01") is None  # numero solto nao e numero de episodio


def test_quanto_tempo_se_diz():
    from videos_longos.costura import destaque, segundos_do_cartao, tempo_falado

    assert [tempo_falado(s) for s in (20, 125, 1130, 3590, 4800, 7200, 3600)] == [
        "1 minuto", "2 minutos", "19 minutos", "1 hora", "1h20", "2 horas", "1 hora"]  # fmt: skip
    assert destaque("20 minutos procurando a chave depois...") == ("20 minutos", "procurando a chave depois...")
    assert destaque("1h20 depois...") == ("1h20", "depois...")
    assert destaque("Vila dos Kweebec") == ("", "Vila dos Kweebec")
    assert 1.6 <= segundos_do_cartao("oi") < segundos_do_cartao("20 minutos procurando a chave depois...") <= 3.0


# ------------------------------------------------------------------ cartoes


def test_cartao_diz_o_que_aconteceu_no_salto():
    d = leitura(bloco("b1", 0, 100), bloco("b2", 100, 1300, "tempo_morto", cartao="procurando a chave"),
                bloco("b3", 1300, 2000, lugar="castelo"))  # fmt: skip
    p = costurar(plano_de((0, 100), (1300, 1500)), material(d))
    assert p["cartoes"][1]["texto"] == "20 minutos procurando a chave depois..."
    # sem descricao que cubra metade do salto: so o tempo
    vago = leitura(bloco("b1", 0, 100), bloco("b2", 100, 300, "tempo_morto", cartao="no banheiro"), bloco("b3", 300, 2000))
    assert costurar(plano_de((0, 100), (1300, 1500)), material(vago))["cartoes"][1]["texto"] == "20 minutos depois..."
    # salto pequeno, mas mudou de lugar: o cartao diz onde
    d = leitura(bloco("b1", 0, 100, lugar="vila"), bloco("b2", 100, 400, lugar="caverna de gelo"))
    assert costurar(plano_de((0, 95), (160, 400)), material(d))["cartoes"][1]["texto"] == "Caverna de gelo"
    # corte de pausa e salto curto no mesmo lugar: nada na tela
    d = leitura(bloco("b1", 0, 400))
    assert costurar(plano_de((0, 95), (100, 200), (260, 400), secas=[1]), material(d))["cartoes"] == {}


def test_cartoes_nao_ficam_um_em_cima_do_outro():
    # saltos de 3, 9 e 5 minutos com 60 s de jogo entre eles: so o maior (os outros estao perto dele no video)
    p = plano_de((0, 60), (240, 300), (840, 900), (1200, 1700))
    r = costurar(p, material(leitura(bloco("b1", 0, 2000))))
    assert list(r["cartoes"]) == [2]
    motivos = {c["k"]: c["motivo"] for c in r["lugares_de_cartao"]}
    assert motivos[1] and motivos[3] and not motivos[2]  # os outros aparecem para o dono, com o porque
    assert len(costurar(p, material(leitura(bloco("b1", 0, 2000))), episodio_cartao_cada_min=0)["cartoes"]) == 3
    assert costurar(p, material(leitura(bloco("b1", 0, 2000))), episodio_cartoes=False)["cartoes"] == {}


def test_a_escolha_do_dono_vale_mais():
    p, d = plano_de((0, 60), (240, 300), (840, 900), (1200, 1700)), leitura(bloco("b1", 0, 2000))
    dados = {"costura": {"cartoes": [{"tempo": 240.4, "texto": "  Depois  do almoço ", "ativo": True},
                                     {"tempo": 840, "texto": "", "ativo": False}]}}  # fmt: skip
    r = costurar(p, material(d, dados=dados))
    assert r["cartoes"][1]["texto"] == "Depois do almoço" and 2 not in r["cartoes"]
    # cartao que o dono escreveu numa emenda pequena tambem entra, mesmo com os automaticos desligados
    dados = {"costura": {"cartoes": [{"tempo": 100, "texto": "Voltamos", "ativo": True}]}}
    r = costurar(plano_de((0, 90), (100, 200)), material(d, dados=dados), episodio_cartoes=False)
    assert r["cartoes"][1]["texto"] == "Voltamos"


# ------------------------------------------------------------------ som que atravessa a emenda


def test_l_cut_e_j_cut_nunca_trazem_palavra_cortada():
    d = leitura(bloco("b1", 0, 400))
    # depois do trecho 1 ha 1 s sem fala: o som dele continua por cima do proximo
    r = costurar(plano_de((0, 60), (100, 200)), material(d, [(50, 59.5), (61.0, 62.0), (99.9, 101)]))
    assert r["emendas"][1] == {"tipo": "l", "seg": 0.4}
    # so ha espaco antes do trecho 2: o som dele entra antes da imagem
    r = costurar(plano_de((0, 60), (100, 200)), material(d, [(50, 60.0), (60.1, 62.0), (95, 99.4), (100.2, 101)]))
    assert r["emendas"][1] == {"tipo": "j", "seg": 0.4}
    # fala encostada nos dois lados: fica o fade curto de sempre
    r = costurar(plano_de((0, 60), (100, 200)), material(d, [(50, 60.0), (60.1, 62.0), (95, 99.9), (100, 101)]))
    assert r["emendas"] == {}


@pytest.mark.parametrize("semente", range(25))
def test_som_da_emenda_em_lives_sorteadas(semente):
    """Em qualquer live: o pedaco de som que atravessa nao encosta em nenhuma palavra que saiu, e cabe no trecho."""
    rnd = random.Random(semente)
    palavras, t = [], 0.0
    while t < 1500:
        t += rnd.choice([0.05, 0.1, 0.3, 0.8, 2.0]) * rnd.random() * 2
        dur = 0.1 + 0.5 * rnd.random()
        palavras.append((round(t, 2), round(t + dur, 2)))
        t += dur
    ficam, t = [], 0.0
    while t < 1400:
        a = t + rnd.random() * 90
        b = a + 0.5 + rnd.random() * 60
        ficam.append((a, b))
        t = b + 0.2
    p = plano_de(*ficam)
    r = costurar(p, material(leitura(bloco("b1", 0, 1500)), palavras))
    for k, e in r["emendas"].items():
        (qa, na), (qb, nb) = r["trechos"][k - 1], r["trechos"][k]
        fim, comeco = float((qa + na) / FPS), float(qb / FPS)
        sobra = e.get("sobra", e["seg"] if e["tipo"] == "l" else 0.0)
        entra = e.get("entra", e["seg"] if e["tipo"] == "j" else 0.0)
        assert not sobra or not any(fim - 0.05 < i < fim + sobra for i, _ in palavras)
        assert not entra or not any(i < comeco - 1e-6 and f > comeco - entra for i, f in palavras)
        if e["tipo"] in ("l", "j"):
            assert 0.2 <= e["seg"] <= 0.5 and e["seg"] <= float((nb if e["tipo"] == "l" else na) / FPS) / 3 + 1e-3


def test_fim_de_capitulo_escurece():
    dados = {"capitulos": [{"inicio": "00:00:00", "titulo": "a"}, {"inicio": "00:01:40", "titulo": "b"}]}
    r = costurar(plano_de((0, 60), (100, 200), (240, 300)), material(leitura(bloco("b1", 0, 400)), dados=dados))
    assert r["emendas"][1]["tipo"] == "escuro" and r["emendas"][2]["tipo"] != "escuro"


# ------------------------------------------------------------------ recapitulacao


def _clipes(*tempos, video="anterior.mp4"):
    return {"clipes": [{"a": a, "b": b, "video": video, "texto": "x"} for a, b in tempos]}


def test_recapitulacao_entra_depois_da_introducao():
    dados = {"introducao": {"inicio": 0, "fim": 30.0}}
    m = material(palavras=[(5, 29.5), (30.6, 40)], dados=dados, recap=_clipes((10, 18), (50, 57.5), (90, 99)))
    r = costurar(plano_de((0, 300)), m)
    k = r["recap"]["antes_de"]
    assert k == 1 and len(r["trechos"]) == 2  # o trecho foi dividido na pausa depois da introducao
    corte = float(sum(r["trechos"][0]) / FPS)
    assert 29.5 <= corte <= 30.6 and r["trechos"][1][0] == sum(r["trechos"][0])
    assert sum(n for _, n in r["trechos"]) == 300 * 30  # nenhum quadro se perde
    assert r["recap"]["quadros"] == round(24.5 * 30) and r["dur_final"] == pytest.approx(324.5)
    assert r["musica"][0]["motivo"] == "recapitulacao"
    assert r["musica"][0]["fim"] - r["musica"][0]["inicio"] == pytest.approx(24.5)


def test_sem_introducao_nao_vira_trailer():
    m = material(recap=_clipes((10, 18)))
    assert costurar(plano_de((0, 300)), m)["recap"] is None  # abrir com ela seria um gancho, e video longo nao tem
    pediu = {**m, "dados": {"costura": {"recapitulacao": True}}}
    assert costurar(plano_de((0, 300)), pediu)["recap"]["antes_de"] == 0  # so se o dono pedir
    intro = {"introducao": {"inicio": 0, "fim": 30.0}}
    assert costurar(plano_de((0, 300)), {**m, "dados": {**intro, "costura": {"recapitulacao": False}}})["recap"] is None
    assert costurar(plano_de((0, 300)), {**m, "dados": intro}, episodio_recapitulacao=False)["recap"] is None


def test_recapitulacao_tem_ate_30_segundos():
    m = material(dados={"introducao": {"inicio": 0, "fim": 30.0}}, recap=_clipes((0, 10), (20, 30), (40, 50), (60, 70)))
    r = costurar(plano_de((0, 300)), m)
    assert len(r["recap"]["clipes"]) == 3 and r["recap"]["quadros"] == 900


# ------------------------------------------------------------------ efeitos, contador e avisos


def _reacao(t, tipo="susto", forca=0.9):
    return {"tipo": tipo, "inicio": t, "fim": t + 1, "pico": t + 0.3, "forca": forca}


def test_efeito_so_com_dois_sinais_e_dentro_do_trecho():
    d = leitura(bloco("b1", 0, 900), efeitos=[{"tempo": 50, "tipo": "susto", "prova": "ai meu deus"},
                                             {"tempo": 400, "tipo": "susto", "prova": "ai meu deus"},
                                             {"tempo": 700, "tipo": "susto", "prova": "ai meu deus"}])  # fmt: skip
    palavras = [(50.2, 50.5, "ai"), (50.5, 50.8, "meu"), (50.8, 51.2, "deus"),
                (400.2, 400.5, "ai"), (400.5, 400.8, "meu"), (400.8, 401.2, "deus"),
                (700.2, 700.5, "ai"), (700.5, 700.8, "meu"), (700.8, 701.2, "deus")]  # fmt: skip
    m = {**material(d), "palavras": palavras, "eventos": [_reacao(50), _reacao(700)]}  # em 400 o som nao confirma
    r = costurar(plano_de((0, 500), (690, 900)), m)
    assert [e["tempo"] for e in r["efeitos"]] == [50, 700]
    for e in r["efeitos"]:
        assert any(q / FPS <= e["a"] and e["b"] <= (q + n) / FPS for q, n in r["trechos"])
    tirou = {**m, "dados": {"costura": {"efeitos_fora": [700]}}}
    assert [e["tempo"] for e in costurar(plano_de((0, 500), (690, 900)), tirou)["efeitos"]] == [50]
    assert costurar(plano_de((0, 500), (690, 900)), m, episodio_efeitos=False)["efeitos"] == []
    # o momento caiu fora do episodio: sem efeito
    assert [e["tempo"] for e in costurar(plano_de((0, 500)), m)["efeitos"]] == [50]


def test_camera_em_destaque_uma_vez_a_cada_3_minutos():
    pedidos = [{"tempo": t, "tipo": "raiva", "prova": "puta merda"} for t in range(50, 850, 40)]
    palavras = [w for t in range(50, 850, 40) for w in ((t + 0.2, t + 0.5, "puta"), (t + 0.5, t + 0.9, "merda"))]
    m = {**material(leitura(bloco("b1", 0, 900), efeitos=pedidos)), "palavras": palavras,
         "eventos": [_reacao(t, "grito") for t in range(50, 850, 40)], "camera": [0.75, 0.7, 0.22, 0.25]}  # fmt: skip
    r = costurar(plano_de((0, 900)), m)
    tempos = [e["a"] for e in r["efeitos"] if e["fx"]["tipo"] == "camera"]
    assert tempos and all(b - a >= 175 for a, b in zip(tempos, tempos[1:]))


def test_contador_das_tentativas():
    vezes = [[100, 200], [220, 320], [340, 440], [460, 560], [580, 680]]
    d = leitura(bloco("b1", 0, 900), tentativas=[{"o_que": "o chefe", "vezes": vezes, "deu_certo": 5}])
    # as do meio encurtadas: a 1a e a ultima inteiras
    p = plano_de((0, 200), (318, 320), (438, 440), (558, 560), (580, 900))
    r = costurar(p, material(d))
    assert [c["texto"] for c in r["contadores"]] == [f"tentativa nº {k}" for k in (2, 3, 4, 5)]
    assert [c["a"] for c in r["contadores"]] == [318, 438, 558, 580]
    # tudo ficou inteiro: nao ha montagem, entao nao ha contador
    assert costurar(plano_de((0, 900)), material(d))["contadores"] == []


def test_avisos_dos_primeiros_30_segundos():
    d = leitura(bloco("b1", 0, 900))
    dados = {"promessa": "00:05:00", "introducao": {"inicio": 0, "fim": 70}}
    avisos = " ".join(costurar(plano_de((0, 900)), material(d, dados=dados))["avisos"])
    assert "título promete" in avisos and "5:00" in avisos and "introdução ficou com 70" in avisos
    # o objetivo e dito cedo: a promessa pode demorar
    d["objetivo_em"] = 12
    assert "título promete" not in " ".join(costurar(plano_de((0, 900)), material(d, dados=dados))["avisos"])
    d.update(objetivo_em=None, depende_do_anterior="A espada quebrou no fim do episódio passado.")
    assert "episódio 1" in " ".join(costurar(plano_de((0, 900)), material(d, numero=1))["avisos"])
    assert "sem recapitulação" in " ".join(costurar(plano_de((0, 900)), material(d, numero=5))["avisos"])


# ------------------------------------------------------------------ o conjunto


def test_desligada_nada_muda():
    p = plano_de((0, 60), (1300, 1500))
    assert costurar(p, episodio_costura=False) is p


def test_capitulos_contam_os_cartoes():
    from videos_longos.pedido_edicao import capitulos_editados, original_para_editado

    p = costurar(plano_de((0, 100), (1300, 1600), (3000, 3100)), material(leitura(bloco("b1", 0, 4000))))
    seg = [p["cartoes"][k]["quadros"] / 30 for k in (1, 2)]
    assert original_para_editado(1300, p) == pytest.approx(100, abs=0.05)  # o capitulo do corte mostra o cartao
    assert original_para_editado(1310, p) == pytest.approx(110 + seg[0], abs=0.05)
    assert p["dur_final"] == pytest.approx(500 + sum(seg), abs=0.05)
    dados = {"capitulos": [{"inicio": "00:00:00", "titulo": "a"}, {"inicio": "00:21:50", "titulo": "b"},
                           {"inicio": "00:50:20", "titulo": "c"}]}  # fmt: skip
    caps, avisos = capitulos_editados(dados, p)
    assert [round(c[0]) for c in caps] == [0, round(110 + seg[0]), round(420 + sum(seg))] and avisos == []


def test_melhores_momentos_sem_cartao_nem_recapitulacao():
    dados = {"versao_edicao": "melhores", "introducao": {"inicio": 0, "fim": 30}}
    r = costurar(plano_de((0, 60), (1300, 1500)), material(dados=dados, recap=_clipes((0, 8))))
    assert r["cartoes"] == {} and r["recap"] is None and r["avisos"] == []


def test_live_de_9_horas_costurada_rapido():
    import time

    rnd = random.Random(4)
    ficam = [(t, t + 9 + rnd.random()) for t in range(0, 32400, 11)]
    palavras = [(t + 0.1, t + 0.4) for t in range(0, 32400)]
    blocos = [bloco(f"b{k}", k * 60, k * 60 + 60, lugar=f"lugar {k // 9}") for k in range(540)]
    t0 = time.time()
    r = costurar(plano_de(*ficam), material(leitura(*blocos), palavras))
    assert time.time() - t0 < 3 and r["emendas"]
