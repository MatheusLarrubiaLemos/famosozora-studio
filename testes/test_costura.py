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


def test_tempo_escrito_no_edicao_volta_igual():
    """12,997 virava "00:00:12" (1 em cada 229 tempos voltava quase 1 s antes): o corte comecava no lugar errado."""
    from nucleo.comum import ler_tempo
    from videos_longos.pedido_edicao import fmt_tempo

    assert [fmt_tempo(t) for t in (12.997, 59.996, 3599.9971, 12.3, 0, 61)] == [
        "00:00:13", "00:01:00", "01:00:00", "00:00:12.30", "00:00:00", "00:01:01"]  # fmt: skip
    rnd = random.Random(3)
    for _ in range(20000):
        t = round(rnd.uniform(0, 40000), 3)
        assert abs(ler_tempo(fmt_tempo(t)) - t) <= 0.0051


# ------------------------------------------------------------------ cartoes


def test_cartao_diz_o_que_aconteceu_no_salto():
    d = leitura(bloco("b1", 0, 100), bloco("b2", 100, 1300, "tempo_morto", cartao="procurando a chave"),
                bloco("b3", 1300, 2000, lugar="castelo"))  # fmt: skip
    p = costurar(plano_de((0, 100), (1300, 1500)), material(d))
    assert p["cartoes"][1]["texto"] == "20 minutos procurando a chave depois..."
    # sem descricao que cubra metade do salto: so o tempo
    vago = leitura(
        bloco("b1", 0, 100), bloco("b2", 100, 300, "tempo_morto", cartao="no banheiro"), bloco("b3", 300, 2000)
    )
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


def test_cada_escolha_do_dono_vale_para_uma_emenda_so():
    """Duas emendas a menos de 3 s uma da outra: o cartao escrito numa delas aparecia nas duas."""
    p, d = plano_de((0, 100), (300, 301.5), (302, 400)), leitura(bloco("b1", 0, 2000))
    dados = {"costura": {"cartoes": [{"tempo": 302.0, "texto": "Voltei", "ativo": True}]}}
    r = costurar(p, material(d, dados=dados), episodio_cartoes=False)
    assert {k: c["texto"] for k, c in r["cartoes"].items()} == {2: "Voltei"}


def test_a_hora_do_cartao_conta_o_que_entrou_antes():
    """A tela mostra a que horas o cartao aparece no video pronto: contam a recapitulacao e os cartoes de antes."""
    m = material(leitura(bloco("b1", 0, 5000)), dados={"introducao": {"inicio": 0, "fim": 30.0}}, recap=_clipes((10, 20)))
    r = costurar(plano_de((0, 100), (1300, 1400), (3000, 3100)), m, episodio_cartao_cada_min=0)
    primeiro, segundo = r["lugares_de_cartao"]
    assert primeiro["ativo"] and primeiro["no_video"] == pytest.approx(110, abs=0.06)
    assert segundo["no_video"] == pytest.approx(210 + r["cartoes"][primeiro["k"]]["seg"], abs=0.06)


def test_texto_do_cartao_cabe_e_nao_vira_comando():
    from videos_longos.pecas_episodio import ass_cartao
    from videos_longos.transicoes import esc_ass, identidade

    assert esc_ass(r"casa\Nova {\b1}") == "casa/Nova (/b1)"  # a barra quebrava a linha e as chaves mudavam o estilo

    def letra(texto):
        return int(ass_cartao(texto, 2.0, 1920, 1080, identidade()).split("Style: Cartao,")[1].split(",")[1])

    assert letra("Vila dos Kweebec") == 81 and letra("20 minutos procurando a chave depois...") == 81
    enorme = "A" + "h" * 60  # palavra que nao quebra em linhas: a letra diminui ate ela caber na largura
    assert 22 <= letra(enorme) <= 1920 * 0.8 / (0.7 * len(enorme)) + 1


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


def test_recapitulacao_nao_deixa_um_pisco_de_jogo():
    """O Claude cortou logo depois da introducao: sobrava 1 s de live entre ela e a recapitulacao, e o cartao daquele corte
    aparecia ligado na tela e nunca no video."""
    d = leitura(bloco("b1", 0, 30), bloco("b2", 30, 230, "tempo_morto", cartao="arrumando o som"), bloco("b3", 230, 900))
    m = material(d, [(5, 29.5), (30.4, 31.5), (240, 260)], dados={"introducao": {"inicio": 0, "fim": 30.0}},
                 recap=_clipes((10, 18)))  # fmt: skip
    r = costurar(plano_de((0, 31.6), (230, 500)), m)
    assert r["recap"]["antes_de"] == 1 and len(r["trechos"]) == 2  # entra no proprio corte, sem picar a live
    (lugar,) = r["lugares_de_cartao"]
    assert r["cartoes"] == {} and not lugar["ativo"] and "recapitulação entra aqui" in lugar["motivo"]
    # o cartao que o dono escreveu ali entra depois dela, e a cena que vem depois do cartao nao comeca escura
    m["dados"]["costura"] = {"cartoes": [{"tempo": 230, "texto": "Pulei o conserto do som", "ativo": True}]}
    r = costurar(plano_de((0, 31.6), (230, 500)), m)
    assert [_que(p) for p in _pedacos(r)] == ["cena", "recap", "cartao", "cena"] and _pedacos(r)[-1][2] == 0.0
    assert r["dur_final"] == pytest.approx(31.6 + 8 + r["cartoes"][1]["seg"] + 270, abs=0.1)
    assert r["lugares_de_cartao"][0]["no_video"] == pytest.approx(31.6 + 8, abs=0.1)


@pytest.mark.parametrize("ficam", [((60, 300),), ((0, 5), (22, 300)), ((0, 31),)])
def test_sem_a_introducao_ou_sem_jogo_depois_dela_a_recapitulacao_nao_entra(ficam):
    m = material(dados={"introducao": {"inicio": 0, "fim": 30.0}}, recap=_clipes((10, 18)))
    r = costurar(plano_de(*ficam), m)
    assert r["recap"] is None and r["inseridos"] == {}
    saiu = any("introdução saiu" in a for a in r["avisos"])
    assert saiu == (ficam[0] != (0, 31))  # tirar a introducao vira aviso (no canal ela fica)
    # a introducao de outro episodio da mesma live nao conta como tirada deste
    outro = {**plano_de((300, 500)), "intervalo": (290.0, 500.0)}
    assert not any("introdução saiu" in a for a in costurar(outro, m)["avisos"])


def _pedacos(plano, final=0.0):
    from videos_longos.pecas_episodio import partes

    return partes(plano, 0.2, 0, final)


def _que(pedaco):
    return (pedaco[7] if len(pedaco) > 7 else {}).get("tipo") or "cena"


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


def test_efeito_colado_no_corte_nao_aparece_antes_da_hora():
    """A risada em 99,7 pede 2 s de efeito. Ele pode comecar um pouco antes dela para caber no trecho, nunca muito antes."""
    d = leitura(bloco("b1", 0, 900), efeitos=[{"tempo": 99.7, "tipo": "risada", "prova": "que isso mano"}])
    palavras = [(99.2, 99.4, "que"), (99.4, 99.6, "isso"), (99.6, 99.9, "mano")]
    m = {**material(d), "palavras": palavras, "eventos": [_reacao(99.6, "risada")]}
    achados = {fim: [e["a"] for e in costurar(plano_de((0, fim)), m)["efeitos"]] for fim in (103, 100.7, 100)}
    assert achados == {103: [99.5], 100.7: [98.7], 100: []}
    assert costurar(plano_de((0, 103), velocidades={0: 1.7}), m)["efeitos"] == []  # em trecho acelerado ele nao aparece


# ------------------------------------------------------------------ o fim do episodio, com o outro


@pytest.mark.parametrize("semente", range(40))
def test_com_outro_tudo_o_que_o_plano_promete_aparece(semente, monkeypatch):
    """Os ultimos 8 s viravam um pedaco so do outro, sem efeito nem contador, e a tela continuava prometendo os dois.
    Agora: o que esta no plano esta em algum pedaco, o pedaco do outro nao tem nada por cima e nenhum quadro se perde."""
    from videos_longos import costura

    rnd, ficam, t = random.Random(semente), [], 5.0
    for _ in range(rnd.randint(1, 4)):
        b = t + rnd.choice([1.5, 4, 8.5, 9.5, 14, 40]) + rnd.random()
        ficam.append((round(t, 3), round(b, 3)))
        t = b + rnd.choice([0.5, 20, 300])
    fim, contam = ficam[-1][1], []
    tempos = sorted(fim - x for x in rnd.sample([0.4, 1.4, 2.5, 4, 6, 8, 11, 20], 3))
    pedidos = [{"tempo": t, "tipo": "susto", "prova": "ai meu deus"} for t in tempos]
    palavras = [w for t in tempos for w in ((t + 0.1, t + 0.2, "ai"), (t + 0.2, t + 0.3, "meu"), (t + 0.3, t + 0.4, "deus"))]
    for a, b in ficam:
        x = round(a + rnd.random() * (b - a - 0.5), 3)
        contam.append({"a": x, "b": round(min(b, x + 2.5), 3), "texto": "tentativa", "grupo": 0})
    monkeypatch.setattr(costura, "contadores", lambda plano, leitura: list(contam))
    m = {**material(leitura(bloco("b1", 0, 9000), efeitos=pedidos)), "palavras": palavras, "outro": 0.6,
         "eventos": [_reacao(t) for t in tempos]}  # fmt: skip
    velocidades = {len(ficam) - 1: 1.7} if semente % 3 == 0 else None
    r = costurar(costura.fim_normal(plano_de(*ficam, velocidades=velocidades)), m)
    assert not r["velocidades"] and r["dur_final"] >= sum(b - a for a, b in ficam) - 0.1  # o outro entra em velocidade normal
    lista = _pedacos(r, costura.FINAL_SEG)
    cenas = [(p, p[7] if len(p) > 7 else {}) for p in lista if _que(p) == "cena"]
    assert sum(len(e.get("fx") or []) for _, e in cenas) == len(r["efeitos"])
    assert sum(len(e.get("textos") or []) for _, e in cenas) == len(r["contadores"])
    ultimo, por_cima = cenas[-1]
    assert not por_cima.get("fx") and not por_cima.get("textos") and not por_cima.get("antes")
    q, n = r["trechos"][-1]
    assert ultimo[0] + ultimo[1] == q + n and ultimo[1] >= min(n, 30)
    vistos = []  # os pedacos, juntos de novo, sao exatamente os trechos
    for p, _ in cenas:
        if vistos and p[5] and sum(vistos[-1]) == p[0]:
            vistos[-1] = (vistos[-1][0], vistos[-1][1] + p[1])
        else:
            vistos.append((p[0], p[1]))
    assert vistos == r["trechos"]


def test_o_pedaco_do_outro_guarda_o_som_da_primeira_palavra():
    """Trecho final curto: a primeira palavra esta colada no corte, e o fade de 0,2 s do som comia o comeco dela."""
    from videos_longos.editar_episodio import _parte_do_outro

    assert _parte_do_outro((900, 200, 0.2, 0.2, 1.7, False, False, {"som": [0.02, 0.0], "fx": [1]})) == (
        900, 200, 0.2, 0.0, 1.0, False, False, {"som": [0.02, 0.0]})  # fmt: skip
    assert _parte_do_outro((900, 200, 0.0, 0.2, 1.0, True, False)) == (900, 200, 0.0, 0.0, 1.0, True, False)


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
    d["depende_do_anterior"] = "ele perdeu a chave"  # o Claude nem sempre poe o ponto, e as duas frases grudavam
    assert "ele perdeu a chave. O vídeo está" in " ".join(costurar(plano_de((0, 900)), material(d, numero=5))["avisos"])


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


MELHORES = {"versao_edicao": "melhores", "introducao": {"inicio": 0, "fim": 30}}


def _ouviu(*quais):
    return [{"tipo": tipo, "inicio": t, "fim": t + 1.5, "forca": forca} for tipo, t, forca in quais]


def test_melhores_momentos_no_jeito_antigo_sai_so_com_os_recortes():
    r = costurar(plano_de((0, 60), (1300, 1500)), material(dados=MELHORES, recap=_clipes((0, 8)),
                 eventos=_ouviu(("grito", 20, 0.9))), episodio_melhores_editado=False)  # fmt: skip
    assert r["cartoes"] == {} and r["recap"] is None and r["avisos"] == [] and r["efeitos"] == [] and r["musica"] == []


def test_melhores_momentos_saem_editados():
    """1.27.0: cartao em cada pulo, efeito em cada reacao que o Studio ouviu e musica nas entradas."""
    sons = _ouviu(("grito", 20, 0.9), ("risada", 28, 0.5), ("risada", 50, 0.6), ("grito", 700, 1.0), ("susto", 1350, 0.7),
                  ("grito", 1400, 0.1), ("silencio", 1450, 0.9))  # fmt: skip
    m = material(dados=MELHORES, recap=_clipes((0, 8)), eventos=sons)
    p = plano_de((0, 60), (1300, 1500), (5000, 5030), (9000, 9200))
    r = costurar(p, m)
    assert r["recap"] is None and r["avisos"] == []
    # 28 fica perto demais do grito mais forte de 20; 700 foi cortado; 1400 e fraco demais; silencio nao e reacao
    assert [(e["tempo"], e["tipo"], e["ouvido"]) for e in r["efeitos"]] == [
        (20, "zoom", "grito"), (50, "risada", "risada"), (1350, "zoom", "susto")]  # fmt: skip
    assert r["efeitos"][0]["fx"]["zoom"] == pytest.approx(1.16)
    assert sorted(r["cartoes"]) == [1, 3]  # o segundo e o terceiro pulos ficam a 30 s um do outro: vai o maior
    ativos = [c["no_video"] for c in r["lugares_de_cartao"] if c["ativo"]]
    assert [x["inicio"] for x in r["musica"]] == [0.0, *ativos]
    assert all(8 <= x["fim"] - x["inicio"] <= 16 and x["fim"] <= r["dur_final"] - 8 for x in r["musica"])


def test_melhores_momentos_o_efeito_desligado_nao_abre_lugar_para_outro():
    sons = _ouviu(("grito", 20, 0.9), ("risada", 28, 0.5))
    r = costurar(plano_de((0, 60),), material(dados={**MELHORES, "costura": {"efeitos_fora": [20]}}, eventos=sons))
    assert r["efeitos"] == [] and [e["tempo"] for e in r["efeitos_desligados"]] == [20]


def test_melhores_momentos_com_milhares_de_reacoes_e_rapido():
    import time

    rnd = random.Random(7)
    sons = _ouviu(*(("grito", t + rnd.random(), rnd.random()) for t in range(0, 53000, 5)))
    t0 = time.time()
    r = costurar(plano_de(*((k * 1000, k * 1000 + 300) for k in range(53))), material(dados=MELHORES, eventos=sons))
    assert time.time() - t0 < 3
    tempos = [e["tempo"] for e in r["efeitos"]]
    assert len(tempos) > 300 and all(b - a >= 19.9 or b // 1000 > a // 1000 for a, b in zip(tempos, tempos[1:]))


def test_live_de_9_horas_costurada_rapido():
    import time

    rnd = random.Random(4)
    ficam = [(t, t + 9 + rnd.random()) for t in range(0, 32400, 11)]
    palavras = [(t + 0.1, t + 0.4) for t in range(0, 32400)]
    blocos = [bloco(f"b{k}", k * 60, k * 60 + 60, lugar=f"lugar {k // 9}") for k in range(540)]
    t0 = time.time()
    r = costurar(plano_de(*ficam), material(leitura(*blocos), palavras))
    assert time.time() - t0 < 3 and r["emendas"]


# ------------------------------------------------------------------ o som da emenda respeita a palavra


def test_fade_do_som_nunca_come_uma_palavra():
    """A imagem some e aparece em 0,2 s; o som, so no tempo da pausa que existe ali (antes: 0,2 s sempre, por cima da fala)."""
    from videos_longos.pecas_episodio import proteger_palavras

    palavras = [(10.05, 10.4), (19.0, 19.9), (30.6, 31.0), (39.0, 39.3), (50.17, 50.5), (59.0, 59.75)]

    def comum(q, n, **extra):
        return (q * 30, n * 30, 0.2, 0.2, 1.0, False, False, *([extra] if extra else []))

    colada, folgada, meio = proteger_palavras([comum(10, 10), comum(30, 10), comum(50, 10)], FPS, palavras)
    assert colada == (300, 300, 0.2, 0.2, 1.0, False, False, {"som": [0.0, 0.0]})  # a imagem continua igual
    assert folgada == comum(30, 10)  # pausa de sobra: nada muda, e o pedaco ja pronto serve
    assert meio[7]["som"] == [0.07, 0.15]  # 0,17 s antes da fala e 0,25 s depois, menos a folga dos tempos do Whisper
    # som que atravessa a emenda (L): a fala da cena nova tambem nao pode nascer baixinha
    (l_cut,) = proteger_palavras([comum(50, 10, antes=[45.0, 0.4])], FPS, palavras)
    assert l_cut[7]["antes"] == [45.0, 0.4] and l_cut[7]["som"][0] == 0.07
    # pedacos do mesmo trecho, cartao e recapitulacao nao mudam; acelerado conta a pausa ja acelerada
    cola = (300, 300, 0.0, 0.0, 1.0, True, True)
    cartao = (299, 60, 0.0, 0.0, 1.0, False, False, {"tipo": "cartao", "texto": "oi"})
    assert proteger_palavras([cola, cartao], FPS, palavras) == [cola, cartao]
    (rapido,) = proteger_palavras([(1500, 300, 0.2, 0.0, 1.7, False, False)], FPS, palavras)
    assert rapido[7]["som"][0] == 0.0
    # a palavra que o corte pegou no meio (so acontece sem pausa nenhuma): o som entra inteiro, sem descer mais
    (cortada,) = proteger_palavras([(576, 324, 0.2, 0.0, 1.0, False, False)], FPS, palavras)
    assert cortada[7]["som"][0] == 0.0


def test_limite_do_som_chega_no_ffmpeg(tmp_path, monkeypatch):
    from pathlib import Path

    from videos_longos import editar_episodio as ed
    from videos_longos import outro, pecas_episodio

    pedidos = []
    monkeypatch.setattr(ed, "rodar_ffmpeg", lambda cmd, *a, **k: pedidos.append(" ".join(map(str, cmd))) or 0)
    ed.render_parte("ffmpeg", "v.mp4", 0, 300, FPS, tmp_path / "p", "x264", None, 0.2, 0.2, som=[0.0, 0.07])
    assert "fade=t=in:st=0:d=0.200" in pedidos[0] and "afade=t=in:st=0:d=0.015" in pedidos[0]
    assert "fade=t=out:st=9.8000:d=0.200" in pedidos[0] and "afade=t=out:st=9.9300:d=0.070" in pedidos[0]
    cena = {"largura": 640, "altura": 360, "ident": {}, "fade_audio": None, "lado": "esquerda"}
    recap = {"clipes": [{"a": 5.0, "b": 9.0, "video": "ontem.mp4", "folga": [0.05, 0.3], "quadros": 120}]}
    (clipe,) = pecas_episodio._clipes(recap)
    cmd = " ".join(pecas_episodio.comando("ffmpeg", "v.mp4", clipe, FPS, tmp_path / "p", ["-c:v", "libx264"], cena))
    assert (
        "fade=t=in:st=0:d=0.300" in cmd and "afade=t=in:st=0:d=0.015" in cmd and "afade=t=out:st=3.8000:d=0.200" in cmd
    )
    info = {"duracao": 5.0, "tem_audio": True}

    def fim(**k):
        return " ".join(map(str, outro.comando_com_outro("ffmpeg", Path("v.mp4"), 0.0, 300, FPS, Path("o.mp4"), info, 640, 360,
                                                         [], tmp_path / "u", 48000, 0.2, **k)[0]))  # fmt: skip

    assert "afade=t=in:st=0:d=0.200" in fim() and "afade=t=in:st=0:d=0.015" in fim(som_ini=0.0)


# ------------------------------------------------------------------ em volta do episodio


def test_antes_e_depois_conta_a_costura(tmp_path, monkeypatch):
    """A comparacao de qualidade sabe o que e cartao (quadro parado de proposito), recapitulacao e efeito, e que a divisa de um
    trecho longo em pedacos nao e uma emenda (contava como "palavra cortada")."""
    import json

    from qualidade import lado
    from videos_longos import costura
    from videos_longos import editar_episodio as ed

    previa = tmp_path / "episodio" / "_temp" / "previa" / "previa_10min.mp4"
    previa.parent.mkdir(parents=True)
    previa.write_bytes(b"x")
    falas = [{"i": 119.9, "f": 120.3, "p": "divisa"}, {"i": 250.0, "f": 251.0, "p": "saiu"}]
    (tmp_path / "transcricao.json").write_text(json.dumps({"segmentos": [{"palavras": falas}]}), encoding="utf-8")
    recap = {"clipes": [{"a": 0.0, "b": 5.0, "video": "v.mp4"}]}
    m = material(leitura(bloco("b1", 0, 200), bloco("b2", 200, 900, lugar="castelo"), introducao={"inicio": 0, "fim": 20}),
                 recap=recap)  # fmt: skip
    plano = costura.costurar(plano_de((0, 200), (400, 500)), m)
    ctx = {"fps": FPS, "plano": plano, "pasta": tmp_path, "cena": {"largura": 640}}
    monkeypatch.setattr(ed, "preparar", lambda pasta, modo: ctx)
    monkeypatch.setattr(ed, "com_costura", lambda c, perguntar: c)
    monkeypatch.setitem(ed.CFG, "episodio_pedaco_max_s", 120)
    (r,) = lado.contar_episodio(tmp_path, 600)
    assert r["extras"] == {"Palavras cortadas nas emendas": 0, "Fala que ficou de fora (min)": 0.0,
                           "Cartões e textos na tela": 1, "Recapitulação (s)": 5.0}  # fmt: skip
    parado = [e for e in r["esperados"] if e["tipo"] == "congelado"]
    assert len(parado) == 1 and 205 <= parado[0]["inicio"] < 205.1 and 1.5 < parado[0]["fim"] - parado[0]["inicio"] <= 3
    assert len(r["cortes"]) == 4  # a recapitulacao, a volta dela, o cartao e a cena nova


def test_pedacos_guardados_saem_sozinhos(monkeypatch):
    import json
    import shutil
    from datetime import datetime, timedelta

    from nucleo.comum import PASTA_SHORTS
    from publicacao import fila
    from videos_longos import retomar

    monkeypatch.setattr(retomar, "_pouco_disco", lambda *a: False)
    monkeypatch.setattr(fila, "itens", lambda: [{"tipo": "longo", "projeto": "Guarda publicado", "status": "publicado"},
                                                {"tipo": "short", "projeto": "Guarda novo", "status": "publicado"}])  # fmt: skip
    dias = {"novo": 1, "velho": 9, "publicado": 1, "metade": None}
    temps = {n: PASTA_SHORTS / f"Guarda {n}" / "episodio" / "_temp" / "episodio" for n in dias}
    try:
        for n, temp in temps.items():
            temp.mkdir(parents=True)
            pronto = {"pronto": (datetime.now() - timedelta(days=dias[n])).isoformat()} if dias[n] else {}
            (temp / "plano.json").write_text(json.dumps({"partes": [1], **pronto}), encoding="utf-8")
        assert retomar.limpar_ao_abrir() == 2
        assert {n for n, t in temps.items() if t.exists()} == {
            "novo",
            "metade",
        }  # o que parou no meio nunca sai sozinho
    finally:
        for n in dias:
            shutil.rmtree(PASTA_SHORTS / f"Guarda {n}", ignore_errors=True)
