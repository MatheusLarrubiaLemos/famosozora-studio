# Testes da RETROSPECTIVA DO ANO (1.21.0) no motor da serie: nomes e selos, cena repetida, duracao e teto por jogo, a
# conferencia da resposta do Claude, a revisao, o plano do video, as lives que estao no PC, a criacao e as telas. O teste
# "lento" gera um video de verdade com tres jogos gravados em tamanhos e quadros por segundo diferentes.
import json
import random
from pathlib import Path

import pytest

from videos_longos import retrospectiva as retro
from videos_longos import revisao_serie as rev
from videos_longos import roteiro_melhores as rm
from videos_longos import roteiro_retrospectiva as rr

TIPOS = ["fail", "clutch", "virada", "chefe", "susto", "risada", "historia", "tentativas", "descoberta"]
CLIMAS = ["engracado", "caotico", "epico", "tenso", "emocionante", "calmo"]
FORA_DO_ROTEIRO = ("outro do canal", "música", "vídeos das lives")  # itens do checklist que dependem do PC


def _momento(ep, inicio, dur, nota, tipo="fail", **mais):
    return {"id": "x", "ep": ep, "inicio": float(inicio), "pico": inicio + dur * 0.7, "fim": float(inicio + dur),
            "nota": nota, "tipo": tipo, "clima": "engracado", "titulo": f"lance {ep} {inicio}", "progresso": True,
            "reacao_forte": False, "por_que": "", "contexto_tela": "", "tentativas": [], "por_que_longo": "",
            "fonte": "claude", **mais}  # fmt: skip


def _ano(semente, jogos=None, lives=None, por_live=None, raiz=Path("nao_existe")):
    """Um ano inventado: varios jogos, lives e momentos, sempre igual para a mesma semente."""
    r = random.Random(semente)
    n_jogos = jogos or r.randint(1, 14)
    n_lives = lives or r.randint(n_jogos, 80)
    nomes, fontes, dia = [f"Jogo {chr(65 + k)}" for k in range(n_jogos)], [], 0
    for ep in range(1, n_lives + 1):
        jogo = nomes[ep - 1] if ep <= n_jogos else r.choice(nomes)
        dia = min(364, dia + r.randint(0, max(1, 700 // n_lives)))
        data, ms, t = f"2026-{1 + dia * 12 // 365:02d}-{1 + dia % 28:02d}", [], 60.0
        for _ in range(por_live if por_live is not None else r.randint(0, 14)):
            t += r.uniform(30, 600)
            d = r.uniform(12, 90)
            ms.append(_momento(ep, round(t, 2), round(d, 2), r.choice([5, 6, 6.5, 7, 7, 7.5, 8, 8, 8.5, 9, 9.5, 10]),
                               r.choice(TIPOS), clima=r.choice(CLIMAS), progresso=r.random() < 0.7))  # fmt: skip
            t += d
        fontes.append({"ep": ep, "jogo": jogo, "data": data, "rotulo": rr.rotulo(jogo, data, "2026"), "duracao": t + 60,
                       "pasta": raiz / f"live {ep}", "momentos": ms})  # fmt: skip
    return fontes


PROJETO = {"ano": "2026", "serie": "Retrospectiva 2026", "agradecimento": "Obrigado por 2026!"}


@pytest.fixture
def sem_claude(monkeypatch):
    from nucleo import claude_local

    monkeypatch.setattr(claude_local, "disponivel", lambda: False)


def _contexto(pasta, perfil=None):
    from nucleo.comum import carregar_config

    cfg = carregar_config()
    return {
        "cfg": cfg,
        "conf": rr.config_retrospectiva(cfg, perfil or {}),
        "perfil": perfil or {},
        "eps": {},
        "pasta": pasta,
    }


def _erros(rot, c):
    return [x for x in rev.checklist(rot, c) if not x["ok"] and not any(p in x["texto"] for p in FORA_DO_ROTEIRO)]


# ------------------------------------------------------------------ nomes, meses e jogos


def test_selo_e_cartela_de_cada_jogo():
    assert rr.rotulo("Hytale", "2026-03-14", "2026") == "Hytale · março"
    assert rr.rotulo("Hytale", "2025-12-30", "2026") == "Hytale · dezembro de 2025"
    assert rr.rotulo("Hytale", "") == "Hytale"  # data incerta: nada de mes chutado
    assert rr.rotulo("", "2026-03-14", "2026") == "março"
    assert rr.jogo_curto("The Legend of Zelda: Tears of the Kingdom") == "The Legend of Zelda"
    assert len(rr.jogo_curto("Um nome de jogo comprido demais sem subtítulo")) <= rr.NOME_MAX
    assert rr.periodo(["2026-03-02", "2026-03-20"], "2026") == "março"
    assert rr.periodo(["2026-04-02", "2026-03-20"], "2026") == "março e abril"
    assert rr.periodo(["2026-11-02", "2026-03-20", "2026-07-01"], "2026") == "março a novembro"
    assert rr.periodo(["", None, "2026-13-01"]) == ""
    assert (
        rr.cartela_do_jogo("Hytale", ["2026-03-20"], "2026", "a primeira noite") == "Hytale · março · a primeira noite"
    )


def test_jogos_na_ordem_da_primeira_live():
    fontes = [{"ep": 1, "jogo": "Zelda", "data": "2026-01-05"}, {"ep": 2, "jogo": "Hytale", "data": ""},
              {"ep": 3, "jogo": "ZELDA ", "data": "2026-05-01"}, {"ep": 4, "jogo": "Zelda", "data": "2026-06-01"}]  # fmt: skip
    jogos = rr.jogos_do_ano(fontes)
    assert [(j["n"], j["jogo"], j["eps"]) for j in jogos] == [(1, "Zelda", [1, 3, 4]), (2, "Hytale", [2])]
    assert jogos[0]["datas"] == ["2026-01-05", "2026-05-01", "2026-06-01"] and jogos[1]["datas"] == []


# ------------------------------------------------------------------ a mesma cena duas vezes, duracao e teto por jogo


def test_a_live_e_o_episodio_dela_nao_repetem_a_cena():
    fala = "eu juro que essa ponte nao aguenta nem uma galinha e eu vou passar correndo por cima dela".split()
    outra = "olha o tamanho desse bicho gente do ceu corre corre que ele viu a gente aqui atras da pedra".split()

    def palavras(t0, textos):
        return [(t0 + 0.4 * k, t0 + 0.4 * k + 0.3, p) for k, p in enumerate(textos)]

    live, ep, longe = _momento(1, 100, 30, 8), _momento(2, 40, 30, 9), _momento(3, 200, 30, 7)
    ficam, sairam = rr.sem_repetidos(
        [live, ep, longe], {1: palavras(101, fala), 2: palavras(41, fala), 3: palavras(201, outra)}
    )
    assert ficam == [ep, longe] and sairam == 1  # fica a de maior nota
    mesma_live = [_momento(1, 100, 30, 8), _momento(1, 400, 30, 9)]  # repetir a frase na mesma live nao e a mesma cena
    ficam, sairam = rr.sem_repetidos(mesma_live, {1: palavras(101, fala) + palavras(401, fala)})
    assert sairam == 0 and ficam == mesma_live


def test_bordao_repetido_nao_junta_cenas_diferentes():
    """ "Nao acredito, mano, olha isso" em 20 lives e so um bordao: nenhuma sai."""
    bordao = "nao acredito mano olha isso aqui velho".split()
    momentos = [_momento(ep, 100, 30, 8) for ep in range(1, 21)]
    palavras = {ep: [(100 + k, 100.5 + k, p) for k, p in enumerate(bordao)] for ep in range(1, 21)}
    ficam, sairam = rr.sem_repetidos(momentos, palavras)
    assert sairam == 0 and len(ficam) == 20


def test_duracao_e_metade_do_material_bom_com_teto_por_jogo():
    conf = _contexto(Path("."))["conf"]

    def duracao(minutos_por_jogo, **perfil):
        ms, k = [], 0
        for n, minutos in enumerate(minutos_por_jogo, 1):
            for _ in range(minutos):
                k += 1
                ms.append({**_momento(k, 100, 60, 8), "bloco_jogo": n})
        return rr.duracao_alvo(ms, 50.0, {**conf, **perfil}, {1: "Hytale"})

    d = duracao([20] * 5)  # 100 min bons: metade
    assert d["alvo"] == pytest.approx(3000, abs=2) and d["teto_jogo"] == 0.3 and not d["avisos"]
    assert duracao([60] * 8)["alvo"] == 3600  # nunca passa de 60 min sozinho
    assert duracao([60] * 8, alvo_perfil=90)["alvo"] == 5400  # ... a nao ser que o dono peca
    assert duracao([3, 3, 4])["alvo"] == pytest.approx(600, abs=2)  # pouco material: nao estica com o que nao ha
    so_um = duracao([80, 5, 5])  # quase tudo e de um jogo: o teto afrouxa so o necessario e avisa
    assert so_um["alvo"] == pytest.approx(1800, abs=5) and so_um["teto_jogo"] > 0.6
    assert "Hytale" in so_um["avisos"][0]


@pytest.mark.parametrize("semente", range(0, 60, 3))
def test_sem_o_claude_o_roteiro_passa_na_propria_conferencia(tmp_path, sem_claude, semente):
    """Anos inventados (de 1 a 14 jogos e ate 80 lives): o roteiro do Studio nao pode reprovar no checklist, e refazer
    as contas logo depois nao pode mudar nada."""
    rot = rr.montar(tmp_path, _ano(semente), {}, PROJETO)
    c = _contexto(tmp_path)
    if not rot["ordem"]:
        return
    assert _erros(rot, c) == []
    igual = rev.refazer(rot, c["conf"])
    for campo in ("ordem", "climax", "musica", "top10", "capitulos", "duracao_video", "blocos", "blocos_base"):
        assert igual[campo] == rot[campo], campo
    assert rot["ordem"] == rm.guardado(tmp_path)["ordem"]


# ------------------------------------------------------------------ o pedido e a resposta do Claude


def _resposta(fontes):
    """Uma resposta certa do Claude para um ano inventado (a partir do roteiro que o Studio faria)."""
    conf = _contexto(Path("."))["conf"]
    jogos = rr.jogos_do_ano(fontes)
    nomes = {j["n"]: j["jogo"] for j in jogos}
    todos = rr.candidatos_das_fontes(fontes, jogos, "2026")
    duracao = rr.duracao_alvo(todos, 50.0, conf, nomes)
    cands, _avisos = rr.pre_selecionar(todos, duracao, conf, nomes)
    rot = rr.pelo_studio(cands, duracao, jogos, {}, "Retrospectiva 2026", conf, "2026")
    grupos = {}
    for i in rot["ordem"]:
        grupos.setdefault(rot["bloco_do"][i], []).append(i)
    texto = {"capitulo": "Capítulo", "capitulo_en": "Chapter", "clima_musica": "epico"}
    resposta = {
        "abertura": {"id": grupos[rr.N_ABERTURA][0], "capitulo": "Começou assim", "capitulo_en": "How it began"},
        "blocos": [{"jogo": n, "ids": ids, "chamada": "a primeira noite", **texto} for n, ids in grupos.items()
                   if n not in (rr.N_ABERTURA, rr.N_FINAL)],
        "final": {"ids": grupos[rr.N_FINAL], "chamada": "O melhor do ano", **texto}, "climax": [rot["ordem"][-1]],
        "efeitos": [], "top10": rot["top10"], "titulo": "RETROSPECTIVA 2026", "titulo_en": "2026 REWIND",
        "descricao": "O ano inteiro.", "descricao_en": "The whole year.", "thumbs": rot["thumbs"],
    }  # fmt: skip
    return resposta, cands, jogos, rr.validador(cands, duracao, jogos, conf, "2026"), duracao, conf


def test_pedido_ao_claude_diz_as_regras_e_os_candidatos():
    fontes = _ano(7, jogos=6, lives=20)
    _r, cands, jogos, _v, duracao, conf = _resposta(fontes)
    texto = rr.pedido(cands, jogos, duracao, {}, conf, "2026")
    assert "RETROSPECTIVA 2026" in texto and "27% do vídeo" in texto and all(m["id"] in texto for m in cands)
    assert "## Jogo 1: Jogo A" in texto and "até 2 blocos de TEMA" in texto


def test_conferencia_da_resposta_aceita_a_certa_e_barra_cada_erro():
    fontes = _ano(7, jogos=6, lives=20)
    certa, cands, _j, validar, _d, _c = _resposta(fontes)
    assert validar(certa) == []
    por_id = {m["id"]: m for m in cands}

    def errada(mexer):
        d = json.loads(json.dumps(certa))
        mexer(d)
        return " | ".join(validar(d))

    fora = next(m["id"] for m in cands if m["id"] not in json.dumps(certa))
    fraco = min(cands, key=lambda m: m["nota"])["id"]
    blocos = certa["blocos"]
    de_outro = blocos[1]["ids"][0]

    def trocar(d, campo, valor):
        d[campo] = valor

    assert "não estão nos candidatos" in errada(lambda d: d["blocos"][0]["ids"].append("f999_01"))
    assert "vezes" in errada(lambda d: d["blocos"][0]["ids"].append(d["abertura"]["id"]))
    assert "a abertura" in errada(lambda d: d["abertura"].update(id=fraco))
    assert "outro jogo" in errada(lambda d: (d["blocos"][0]["ids"].append(de_outro), d["blocos"][1]["ids"].pop(0)))
    assert "ordem da lista" in errada(lambda d: d["blocos"].reverse())
    assert "número" in errada(lambda d: trocar(d, "titulo", "2026: 500 MORTES"))
    assert "número" in errada(lambda d: d["blocos"][0].update(chamada="as 37 quedas"))
    assert "chamada passa" in errada(lambda d: d["blocos"][0].update(chamada="x" * 60))
    assert "capitulo" in errada(lambda d: d["blocos"][0].update(capitulo=""))
    assert "climax" in errada(lambda d: trocar(d, "climax", [fora]))
    assert "não apareceram" in errada(lambda d: d["blocos"].pop(0))
    assert "somam" in errada(lambda d: trocar(d, "blocos", [{**b, "ids": b["ids"][:1]} for b in d["blocos"]]))
    assert "final" in errada(lambda d: d["final"].update(ids=[]))
    assert "abertura" in errada(lambda d: d.pop("abertura"))
    # um tema precisa de 3 momentos, de 2 jogos, e fica no meio
    soltos = [m["id"] for m in cands if m["id"] not in json.dumps(certa) and m["nota"] >= 7][:3]
    tema = {
        "tema": "Caindo de lugar alto",
        "ids": soltos,
        "clima_musica": "caotico",
        "capitulo": "Quedas",
        "capitulo_en": "Falls",
    }
    if len({por_id[i]["bloco_jogo"] for i in soltos}) > 1:
        assert "tema fica no meio" in errada(lambda d: d["blocos"].insert(0, tema))
    assert "3 ou mais momentos" in errada(lambda d: d["blocos"].insert(1, {**tema, "ids": soltos[:2]}))


def test_montar_com_o_claude_tem_abertura_blocos_tema_e_final(tmp_path):
    fontes = _ano(7, jogos=6, lives=20)
    certa, cands, _j, _v, _d, _c = _resposta(fontes)
    usados = json.dumps(certa)
    soltos = []
    for m in sorted(cands, key=lambda m: m["fim"] - m["inicio"]):  # curtos: o tema nao estoura a duracao
        if m["id"] not in usados and m["nota"] >= 7 and m["bloco_jogo"] not in [x["bloco_jogo"] for x in soltos]:
            soltos.append(m)
    tema = {"tema": "Caindo de lugar alto", "ids": [m["id"] for m in soltos[:3]], "clima_musica": "caotico",
            "capitulo": "Quedas", "capitulo_en": "Falls"}  # fmt: skip
    certa["blocos"].insert(2, tema)

    def pedir(_texto, validar):
        assert validar(certa) == []
        return certa

    rot = rr.montar(tmp_path, fontes, {}, PROJETO, pedir=pedir)
    assert rot["fonte"] == "claude" and rot["modo"] == "retrospectiva" and rot["shorts"] == []
    papeis = [b["papel"] for b in rot["blocos"]]
    assert papeis[0] == rm.ABERTURA and papeis[-1] == rr.FINAL and papeis.count(rr.TEMA) == 1
    assert rot["blocos"][0]["cartela"] == ""  # o video comeca direto na acao
    do_tema = next(b for b in rot["blocos"] if b["papel"] == rr.TEMA)
    assert do_tema["ep"] == rr.N_TEMA and do_tema["cartela"] == "Caindo de lugar alto"
    um_jogo = next(b for b in rot["blocos"] if b["papel"] == rr.JOGO)
    assert um_jogo["cartela"].startswith("Jogo A · ") and um_jogo["cartela"].endswith("· a primeira noite")
    assert rot["capitulos"][0]["tempo"] == 0 and rot["climax"][-1] == rot["ordem"][-1]
    assert rot["agradecimento"] == "Obrigado por 2026!"
    assert _erros(rot, _contexto(tmp_path)) == []


def test_claude_falhou_o_studio_monta(tmp_path):
    def pedir(_texto, _validar):
        raise RuntimeError("limite de uso")

    rot = rr.montar(tmp_path, _ano(7, jogos=6, lives=20), {}, PROJETO, pedir=pedir)
    assert rot["fonte"] == "studio" and rot["ordem"] and any("limite de uso" in a for a in rot["avisos"])


def test_ano_sem_nenhum_momento_bom_avisa(tmp_path, sem_claude):
    rot = rr.montar(tmp_path, _ano(3, jogos=3, lives=4, por_live=0), {}, PROJETO)
    assert rot["ordem"] == [] and "Nenhum momento bom" in rot["avisos"][-1]


# ------------------------------------------------------------------ a revisao (os botoes da tela)


@pytest.fixture
def revisada(tmp_path, sem_claude):
    rot = rr.montar(tmp_path, _ano(7, jogos=6, lives=20), {}, PROJETO)
    return tmp_path, rot, _contexto(tmp_path)


def _do_jogo(rot, n):
    por_id = {m["id"]: m for m in rot["candidatos"]}
    return [i for i in rot["ordem"] if por_id[i]["bloco"] == n]


def test_tirar_o_jogo_inteiro_e_por_de_volta_recria_o_bloco(revisada):
    _pasta, rot, c = revisada
    antes = next(b for b in rot["blocos"] if b["ep"] == 2)
    novo = rot
    for i in _do_jogo(rot, 2):
        novo = rev.mudar(novo, "tirar", c, i)
    assert 2 not in [b["ep"] for b in novo["blocos"]]
    volta = rev.mudar(novo, "por", c, _do_jogo(rot, 2)[0])
    assert next(b for b in volta["blocos"] if b["ep"] == 2)["cartela"] == antes["cartela"]
    numeros = [b["ep"] for b in volta["blocos"]]
    assert numeros == sorted(numeros)  # voltou para o lugar dele: depois do jogo 1 e antes do 3


def test_momento_so_muda_para_um_bloco_que_combina(revisada):
    _pasta, rot, c = revisada
    do_2 = _do_jogo(rot, 2)[-1]
    lugar_do_4 = rot["ordem"].index(_do_jogo(rot, 4)[0])
    with pytest.raises(ValueError, match="Jogo B"):
        rev.mudar(rot, "mover", c, do_2, lugar_do_4)
    novo = rev.mudar(rot, "mover", c, do_2, len(rot["ordem"]) - 1)  # para o final, pode
    assert novo["ordem"][-1] == do_2 and novo["climax"][-1] == do_2
    assert next(m for m in novo["candidatos"] if m["id"] == do_2)["bloco"] == rr.N_FINAL


def test_trocar_por_um_de_outro_jogo_vai_para_o_bloco_dele(revisada):
    _pasta, rot, c = revisada
    reserva = next(m for m in rot["candidatos"] if m["id"] not in rot["ordem"] and m["bloco_jogo"] == 3)
    sai = _do_jogo(rot, 1)[0]
    novo = rev.mudar(rot, "trocar", c, sai, reserva["id"])
    assert sai not in novo["ordem"] and reserva["id"] in _do_jogo(novo, 3)
    na_abertura = rev.mudar(rot, "trocar", c, rot["ordem"][0], reserva["id"])  # a abertura aceita qualquer jogo
    assert na_abertura["ordem"][0] == reserva["id"] and na_abertura["blocos"][0]["papel"] == rm.ABERTURA


def test_frase_do_fim_muda_apaga_e_desfaz(revisada):
    pasta, rot, c = revisada
    novo = rev.gravar(pasta, rot, rev.mudar(rot, "agradecimento", c, "", "Valeu demais, galera!"))
    vazio = rev.gravar(pasta, novo, rev.mudar(novo, "agradecimento", c, "", ""))
    assert vazio["agradecimento"] == ""
    assert rev.desfazer(pasta, vazio)["agradecimento"] == "Valeu demais, galera!"


def test_live_que_so_passou_pela_triagem_nao_vira_short(revisada):
    _pasta, rot, c = revisada
    ident = rot["ordem"][1]
    ep = next(m["ep"] for m in rot["candidatos"] if m["id"] == ident)
    c["eps"] = {ep: {"projeto": f"Retrospectiva 2026/{rr.PASTA_LEVES}/live 1"}}
    with pytest.raises(ValueError, match="não tem projeto"):
        rev.mudar(rot, "short", c, ident)


# ------------------------------------------------------------------ o plano do video


def _planejar(rot, outro=None, sinais=None):
    from nucleo.comum import carregar_config
    from videos_longos import render_melhores as r
    from videos_longos import transicoes

    cfg = carregar_config()
    fontes = {
        m["ep"]: {"video": f"live{m['ep']}.mp4", "duracao": 9e5, "fim_util": 9e5, "zonas": []}
        for m in rot["candidatos"]
    }
    return r.planejar(rot, fontes, transicoes.identidade({}, cfg), cfg, sinais, outro=outro)


def test_plano_comeca_na_acao_e_termina_no_agradecimento(revisada):
    _pasta, rot, _c = revisada
    outro = {"video": "outro.mp4", "duracao": 12.0, "tem_audio": True}
    pecas = _planejar(rot, outro)
    assert pecas[0]["tipo"] == "trecho" and pecas[0]["id"] == rot["ordem"][0]  # sem cartela antes do 1o momento
    cartelas = [p["texto"] for p in pecas if p["tipo"] == "cartela"]
    assert cartelas == [b["cartela"] for b in rot["blocos"] if b["cartela"]]
    fim = pecas[-1]
    assert fim["tipo"] == "fim" and fim["texto"] == "Obrigado por 2026!" and fim["dur"] == pytest.approx(2.5 + 12)
    assert [p for p in pecas if p["tipo"] == "final"] == []  # o outro entra uma vez so, dentro do fim
    rot["agradecimento"] = ""
    assert _planejar(rot, outro)[-1]["tipo"] == "final"


def test_emenda_entre_duas_lives_sabe_as_duas(revisada):
    _pasta, rot, _c = revisada
    ep_de = {m["id"]: m["ep"] for m in rot["candidatos"]}
    emendas = [p for p in _planejar(rot) if p["tipo"] == "emenda"]
    assert emendas
    for p in emendas:
        assert (p.get("ep_b") or p["ep"]) == ep_de[p["id_b"]] and ("ep_b" in p) == (
            ep_de[p["id_a"]] != ep_de[p["id_b"]]
        )


def test_o_som_do_fim_para_antes_da_proxima_palavra(revisada):
    _pasta, rot, _c = revisada
    ultimo = next(m for m in rot["candidatos"] if m["id"] == rot["ordem"][-1])
    sinais = {
        ultimo["ep"]: {"palavras": [(ultimo["fim"] + 0.4, ultimo["fim"] + 0.9)], "volume": [0.5] * 10, "passo": 0.1}
    }
    from videos_longos.render_melhores import CAUDA_DO_FIM

    sinais[ultimo["ep"]]["palavras"][0] = (ultimo["fim"] + CAUDA_DO_FIM / 2, ultimo["fim"] + 0.9)
    assert _planejar(rot)[-1]["cauda"] == CAUDA_DO_FIM  # sem fala por perto: o som some devagar
    assert _planejar(rot, sinais=sinais)[-1]["cauda"] == pytest.approx(CAUDA_DO_FIM / 2, abs=0.02)


def test_formato_comum_de_videos_diferentes(monkeypatch):
    from fractions import Fraction

    from nucleo import video
    from videos_longos import pedido_edicao
    from videos_longos import render_melhores as r

    medidas = {"a": (1280, 720, 30), "b": (1920, 1080, 60), "c": (1440, 1080, 30)}
    monkeypatch.setattr(video, "dimensoes_video", lambda v: medidas[v][:2])
    monkeypatch.setattr(pedido_edicao, "fps_fracao", lambda v: Fraction(medidas[v][2]))
    largura, altura, fps, tamanhos = r._formato({1: "a", 2: "b", 3: "c"}, {1: 100, 2: 300, 3: 50})
    assert (largura, altura, fps) == (1920, 1080, 60) and tamanhos[3] == (1440, 1080)
    assert r._formato({1: "a", 2: "a"}, {1: 1, 2: 1})[:3] == (1280, 720, 30)  # todos iguais: nada muda
    # a camera de um video 4:3 fica mais para dentro por causa das barras dos lados
    assert r.area_na_tela([0, 0, 0.2, 0.2], (1440, 1080), 1920, 1080) == pytest.approx([0.125, 0, 0.15, 0.2])
    assert r.area_na_tela([0, 0, 0.2, 0.2], (1280, 720), 1920, 1080) == [0, 0, 0.2, 0.2]


# ------------------------------------------------------------------ as lives que estao no PC e o projeto


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """Um PC de mentira: dois projetos do Studio, videos soltos, uma live em partes, uma playlist e lixo no caminho."""
    from autoedit import momentos_v2
    from nucleo.comum import gravar_json as gravar
    from videos_longos import compilacao, perfil_serie, serie_melhores
    from videos_longos import render_melhores as r

    def gravar_json(arq, dados):
        arq.parent.mkdir(parents=True, exist_ok=True)
        gravar(arq, dados)

    shorts, videos, fora = tmp_path / "shorts", tmp_path / "videos", tmp_path / "hd" / "Playlists"
    for nome, valor in (("PASTA_SHORTS", shorts), ("PASTA_VIDEOS", videos), ("PASTA_PUBLICAR", tmp_path / "publicar"),
                        ("PASTA_OUTRO", tmp_path / "outro"), ("PASTA_FILA", tmp_path / "fila")):  # fmt: skip
        for modulo in (retro, compilacao, serie_melhores, r):
            if hasattr(modulo, nome):
                monkeypatch.setattr(modulo, nome, valor)
    monkeypatch.setattr(perfil_serie, "PASTA_PERFIS", tmp_path / "perfis", raising=False)
    duracoes = {}

    def video(arq, minutos, conteudo=b""):
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_bytes(conteudo or arq.name.encode() * 3)
        duracoes[arq.name] = minutos * 60.0
        return arq

    monkeypatch.setattr(retro, "medir", lambda v: {"duracao": duracoes.get(Path(v).name, 0.0), "gravado_em": ""})
    a = video(videos / "2026-03-14 20-00-01.mp4", 180)
    b = video(videos / "2026-01-10 21-00-00.mkv", 200)
    for nome, arq, mais in (("Live A", a, {"serie": {"nome": "Hytale"}}), ("Live B", b, {"jogo": "Elden Ring"})):
        gravar_json(shorts / nome / "projeto.json", {"video": str(arq), "duracao": 60, **mais})
        gravar_json(shorts / nome / "transcricao.json", {"segmentos": []})
    gravar_json(shorts / "Live A" / "analise" / momentos_v2.ARQUIVO, {"momentos": [{"id": "x"}]})
    gravar_json(shorts / "Sumiu" / "projeto.json", {"video": str(videos / "apagado.mp4")})
    gravar_json(shorts / "Retro velha" / "projeto.json", {"tipo": "compilacao", "video": str(a)})
    video(videos / "live hytale parte final.mp4", 90)
    video(videos / "curtinho.mp4", 1)
    video(videos / "_temp" / "x.mp4", 90)
    video(videos / "junta" / "Parte 1.mp4", 60)
    video(videos / "junta" / "Parte 2.mp4", 60)
    juntado = video(videos / "junta" / "Noite inteira.mp4", 120)
    gravar_json(juntado.with_name(juntado.name + ".partes.json"),
                {"partes": [{"arquivo": "Parte 1.mp4", "inicio": 0}, {"arquivo": "Parte 2.mp4", "inicio": 3600}]})  # fmt: skip
    for k in (1, 2):
        video(fora / "Stardew Valley" / f"{k:02d} - A fazenda.mp4", 40 + k)
    video(fora / "Stardew Valley" / "Stardew Valley (completa).mp4", 83)
    video(fora / a.name, 180, a.read_bytes())  # copia da mesma live no HD
    video(shorts / "Live A" / "episodio" / "episodio.mp4", 100)
    return tmp_path, fora


def test_lista_as_lives_do_pc_com_data_e_jogo(pc):
    raiz, fora = pc
    lista = {x["nome"]: x for x in retro.lives_do_pc()}
    assert set(lista) == {"2026-03-14 20-00-01", "2026-01-10 21-00-00", "live hytale parte final", "Noite inteira"}
    a = lista["2026-03-14 20-00-01"]
    assert (a["data"], a["data_certa"], a["jogo"], a["projeto"], a["situacao"]) == (
        "2026-03-14",
        True,
        "Hytale",
        "Live A",
        "pronta",
    )
    assert (
        lista["2026-01-10 21-00-00"]["jogo"] == "Elden Ring"
        and lista["2026-01-10 21-00-00"]["situacao"] == "transcrita"
    )
    solta = lista["live hytale parte final"]  # o jogo veio do nome; a data, so do Windows
    assert solta["jogo"] == "Hytale" and not solta["data_certa"] and solta["situacao"] == "nova"
    assert [x["nome"] for x in retro.lives_do_pc()][0] == "2026-01-10 21-00-00"  # em ordem de data
    com_hd = {x["nome"]: x for x in retro.lives_do_pc([fora])}
    assert set(com_hd) - set(lista) == {"01 - A fazenda", "02 - A fazenda"}  # sem a copia e sem o "(completa)"
    assert com_hd["01 - A fazenda"]["jogo"] == "Stardew Valley" and not com_hd["01 - A fazenda"]["data_certa"]
    assert retro.sem_o_video() == ["Sumiu"]


def test_data_guardada_dentro_do_video_so_vale_para_gravacao():
    gravada, baixada = Path("minha live.mp4"), Path("01 - A fazenda.mp4")
    assert retro.data_da_live(gravada, {}, "2026-05-02") == ("2026-05-02", "video")
    assert retro.data_da_live(baixada, {}, "2026-05-02") == ("", "")  # a do download nao diz quando a live foi feita
    assert retro.data_da_live(gravada, {"data": "2026-04-01"}, "2026-05-02") == ("2026-04-01", "anotada")
    publicado = {"episodio_publicado": {"horario": "2026-04-09T12:00:00-03:00"}}
    assert retro.data_da_live(gravada, publicado, "") == ("2026-04-09", "publicacao")
    assert retro._dia("1970-01-01T00:00:00Z") == "" and retro._dia("nada") == ""


def test_criar_guarda_as_lives_em_ordem_e_o_que_o_dono_conferiu(pc):
    raiz, fora = pc
    escolhidas = retro.lives_do_pc([fora])
    for x in escolhidas:
        if x["nome"] == "2026-03-14 20-00-01":
            x["data"], x["jogo"] = "2026-02-20", "Hytale Beta"
        if x["nome"] == "Noite inteira":
            x["jogo"] = ""
    pasta = retro.criar("2026", escolhidas, duracao_min=45)
    projeto = json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))
    assert (
        pasta.name == "Retrospectiva 2026"
        and projeto["modo"] == "retrospectiva"
        and projeto["tipo"] == "melhores_serie"
    )
    assert projeto["agradecimento"] == "Obrigado por 2026!" and retro.e_retrospectiva(pasta)
    fontes = projeto["fontes"]
    assert [f["ep"] for f in fontes] == list(range(1, 7)) and [f["data"] for f in fontes] == sorted(
        f["data"] for f in fontes
    )
    por_nome = {f["titulo_ep"]: f for f in fontes}
    assert por_nome["2026-03-14 20-00-01"]["rotulo"] == "Hytale Beta · fevereiro"
    assert por_nome["Noite inteira"]["jogo"] == "Outras lives" and por_nome["Noite inteira"]["rotulo"] == ""
    assert por_nome["01 - A fazenda"]["rotulo"] == "Stardew Valley"  # data incerta: sem o mes
    assert por_nome["01 - A fazenda"]["projeto"] == "Retrospectiva 2026/_fontes/01 - A fazenda"
    assert por_nome["2026-01-10 21-00-00"]["projeto"] == "Live B" and rr.e_leve(por_nome["01 - A fazenda"])
    anotado = json.loads((raiz / "shorts" / "Live A" / "projeto.json").read_text(encoding="utf-8"))
    assert (
        anotado["jogo"] == "Hytale Beta" and anotado["data"] == "2026-02-20" and anotado["serie"] == {"nome": "Hytale"}
    )
    assert retro.criar("2026", escolhidas).name == "Retrospectiva 2026 (2)"  # nunca por cima
    assert "Retrospectiva 2026" not in [x["projeto"] for x in retro.lives_do_pc()]
    with pytest.raises(ValueError, match="ano"):
        retro.criar("26", escolhidas)
    with pytest.raises(ValueError, match="pelo menos uma"):
        retro.criar("2026", [])
    with pytest.raises(ValueError, match="Não achei"):
        retro.criar("2026", [{"arquivo": str(raiz / "shorts" / "Live A" / "projeto.json")}])  # so video entra


def test_quem_lista_lives_nao_ve_a_retrospectiva_como_live(pc):
    from videos_longos import compilacao

    retro.criar("2026", retro.lives_do_pc())
    assert "Retrospectiva 2026" not in [f["nome"] for f in compilacao.todas_as_lives()]


# ------------------------------------------------------------------ as telas (interface nova)


@pytest.fixture
def telas(pc, monkeypatch):
    """As acoes da interface nova, com a tarefa pesada so anotada."""
    import sys
    import types

    from interface_web import dados as dados_da_lista
    from interface_web import retrospectiva as tela
    from interface_web import serie as tela_serie

    rodou = []
    for modulo in (tela, tela_serie):
        monkeypatch.setattr(modulo, "rodar_script", lambda *a, **k: rodou.append(a) or types.SimpleNamespace(id="t1"))
        if hasattr(modulo, "PASTA_SHORTS"):
            monkeypatch.setattr(modulo, "PASTA_SHORTS", pc[0] / "shorts")
    triagem = types.ModuleType("videos_longos.triagem")
    triagem.estimar = lambda fontes, cfg=None: {"lives": len(fontes), "texto": f"{len(fontes)} lives: umas 3 h"}
    triagem.triar = _triar
    monkeypatch.setitem(sys.modules, "videos_longos.triagem", triagem)
    monkeypatch.setattr("videos_longos.triagem", triagem, raising=False)
    return pc, rodou, dados_da_lista


def _triar(fontes, raiz, **_k):
    """A triagem de mentira: 8 momentos por live, todos bons."""
    prontas = []
    for f in fontes:
        momentos = [
            _momento(f["ep"], 100 + 200 * k, 40, 7 + (f["ep"] + k) % 3, TIPOS[k], clima=CLIMAS[k % 6]) for k in range(8)
        ]
        prontas.append(
            {
                "ep": f["ep"],
                "pasta": Path(f["pasta"]),
                "duracao": f["duracao"],
                "fim_util": f["duracao"],
                "modo": "pronto",
                "janelas": [],
                "momentos": momentos,
                "fonte": "claude",
                "aviso": "a live 2 está sem som" if f["ep"] == 2 else "",
            }
        )
    return {"fontes": prontas, "horas": {"escutadas": 9, "transcritas": 1}, "avisos": []}


def test_acoes_da_janela_de_criar(telas, monkeypatch):
    from interface_web import extras

    (raiz, fora), rodou, _dados = telas
    r = extras.executar("retro_lives", {"ano": "2026"})
    assert len(r["lives"]) == 4 and r["sem_video"] == ["Sumiu"] and "Hytale" in r["jogos"]
    assert r["lives"][0]["duracao_txt"] == "03:20:00"
    com_hd = extras.executar("retro_lives", {"ano": "2026", "pastas": [str(fora)]})
    assert len(com_hd["lives"]) == 6
    assert "umas 3 h" in extras.executar("retro_estimar", {"ano": "2026", "lives": r["lives"]})["estimativa"]["texto"]
    novo = extras.executar("retro_nova", {"ano": "2026", "lives": r["lives"], "duracao_min": "45", "top10": False,
                                          "agradecimento": "", "nome": ""})  # fmt: skip
    assert novo["projeto"] == "Retrospectiva 2026" and rodou[-1][0] == "videos_longos.retrospectiva"
    projeto = json.loads((raiz / "shorts" / "Retrospectiva 2026" / "projeto.json").read_text(encoding="utf-8"))
    assert projeto["agradecimento"] == "" and projeto["top10"] is False and len(projeto["fontes"]) == 4


def test_ponte_faz_a_retrospectiva_sem_a_tela(telas, sem_claude, monkeypatch):
    """O Claude do PC lista as lives, confere as datas, cria, revisa e manda gerar so pelos arquivos da ponte."""
    from interface_web import automacao
    from interface_web import serie as tela_serie
    from videos_longos import serie_melhores

    (raiz, fora), rodou, _dados = telas
    for modulo in (automacao, tela_serie):
        monkeypatch.setattr(modulo, "PASTA_SHORTS", raiz / "shorts", raising=False)
    monkeypatch.setattr(automacao, "PASTA_CANAL", raiz)
    r = automacao.executar("retrospectiva_do_ano", {"fazer": "lives", "ano": "2026", "pastas": ["hd/Playlists"]})
    assert r["ok"] and len(r["lives"]) == 6 and "videos/2026-01-10 21-00-00.mkv" in [x["arquivo"] for x in r["lives"]]
    incerta = next(x for x in r["lives"] if not x["data_certa"])
    lives = [{**x, "data": "2026-07-01", "data_certa": True} if x is incerta else x for x in r["lives"]]
    r = automacao.executar("retrospectiva_do_ano", {"fazer": "criar", "ano": "2026", "lives": lives})
    assert r["ok"] and r["projeto"] == "Retrospectiva 2026" and r["resultado_em"].endswith("Retrospectiva 2026.json")
    pasta = raiz / "shorts" / "Retrospectiva 2026"
    assert "2026-07-01" in [
        f["data"] for f in json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))["fontes"]
    ]
    r = automacao.executar("retrospectiva_do_ano", {"fazer": "gerar", "p": pasta.name})
    assert not r["ok"] and "não terminou" in r["aviso"]
    serie_melhores.analisar(pasta)
    r = automacao.executar("retrospectiva_do_ano", {"fazer": "gerar", "p": pasta.name, "mesmo_assim": True})
    assert r["ok"] and rodou[-1][0] == "videos_longos.render_melhores"
    assert not automacao.executar("retrospectiva_do_ano", {"fazer": "gerar", "p": "Live A"})["ok"]
    assert not automacao.executar("retrospectiva_do_ano", {"fazer": "criar", "ano": "2026"})["ok"]
    assert "não funciona pela automação" in automacao.executar("retro_pasta", {})["aviso"]  # abre janela do Windows
    manual = Path(__file__).resolve().parents[1] / "docs" / "AUTOMACAO.md"
    assert "`retrospectiva_do_ano`" in manual.read_text(encoding="utf-8")


def test_analisar_junta_tudo_e_a_revisao_abre(telas, sem_claude, capsys):
    from interface_web import serie as tela_serie

    (_raiz, fora), rodou, dados_da_lista = telas
    pasta = retro.criar("2026", retro.lives_do_pc([fora]))
    r = retro.analisar(pasta)
    assert r["pct"] == 100 and r["roteiro"]["momentos"] == len(rm.guardado(pasta)["ordem"]) > 20
    assert "a live 2 está sem som" in " ".join(r["avisos"]) and [e["ep"] for e in r["episodios"]] == [1, 2, 3, 4, 5, 6]
    assert "total" in capsys.readouterr().out  # a barra anda
    d = json.loads(json.dumps(tela_serie.executar("serie_abrir", {"p": pasta.name})["dados"]))  # como chega na tela
    assert d["modo"] == "retrospectiva" and d["agradecimento"] == "Obrigado por 2026!"
    assert {m["rotulo"] for m in d["momentos"]} >= {"Hytale · março", "Elden Ring · janeiro"}
    assert all("EP" not in m["rotulo"] for m in d["momentos"] + d["reservas"])
    assert d["blocos"][str(rr.N_ABERTURA)]["papel"] == rm.ABERTURA and d["momentos"][0]["bloco"] == rr.N_ABERTURA
    leves = {
        f["ep"] for f in json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))["fontes"] if rr.e_leve(f)
    }
    assert {m["sem_short"] for m in d["momentos"] if m["ep"] in leves} == {True}
    d = tela_serie.executar("serie_mudar", {"p": pasta.name, "op": "agradecimento", "id": "", "valor": "Valeu!"})
    assert d["dados"]["agradecimento"] == "Valeu!"
    # o dono mexeu no roteiro: antes de montar outro por cima, a tela pergunta
    r = tela_serie.executar("serie_analisar", {"p": pasta.name})
    assert "perguntar" in r and "tarefa" not in r and not rodou
    tela_serie.executar("serie_analisar", {"p": pasta.name, "mesmo_assim": True})
    assert rodou[-1][0] == "videos_longos.retrospectiva"
    # analisar pelo motor da serie (a ponte antiga, "Gerar os videos" que analisa antes) cai no lugar certo
    from videos_longos import serie_melhores

    antes = rm.guardado(pasta)
    assert serie_melhores.analisar(pasta)["modo"] == "retrospectiva"
    # e se ele se arrepender, o Desfazer volta ao que ele tinha revisado (a frase nova nem precisou: ela ficou)
    novo = tela_serie.executar("serie_abrir", {"p": pasta.name})["dados"]
    assert novo["agradecimento"] == "Valeu!" and "Desfazer" in novo["avisos"][0] and not rm.guardado(pasta)["revisado"]
    tela_serie.executar("serie_mudar", {"p": pasta.name, "op": "desfazer"})
    volta = rm.guardado(pasta)
    assert volta["revisado"] and all(volta.get(k) == antes.get(k) for k in rev.MUDAM)


def test_lista_dos_videos_longos_fala_em_retrospectiva(telas, sem_claude):
    from interface_web import dados as dados_da_lista
    from nucleo import projetos

    pasta = retro.criar("2026", retro.lives_do_pc())
    item = dados_da_lista.item_longo(projetos.info_projeto(pasta))
    assert item["do_ano"] and item["edicao"] == "retrospectiva"
    assert "Retrospectiva de 2026: 4 live(s) de" in item["linhas"][0]["texto"] if isinstance(item["linhas"][0], dict) else (
        "Retrospectiva de 2026: 4 live(s) de" in item["linhas"][0])  # fmt: skip
    retro.analisar(pasta)
    item = dados_da_lista.item_longo(projetos.info_projeto(pasta))
    assert item["situacao"].startswith("Retrospectiva:") and "série" not in item["botao"]["texto"].lower()


@pytest.fixture
def ouvidos(monkeypatch, sem_ffprobe):
    """O detector de sons, o Whisper e o outro do canal de mentira, para a triagem de VERDADE rodar sem ffmpeg nem modelo.
    Devolve {nome do video: o que soa nele} (vazio = so o jogo baixinho) e a lista do que foi transcrito."""
    import numpy as np
    from test_triagem import WhisperFalso, leitura

    from autoedit import eventos
    from nucleo import transcrever
    from videos_longos import outro

    sons, transcritos = {}, []

    def som(video, inicio, segundos):
        transcritos.append((Path(video).name, segundos))
        return np.zeros(int(segundos * 16000), np.float32)

    monkeypatch.setattr(eventos, "_faixas_de_som", lambda v: (1, retro.medir(v)["duracao"]))
    monkeypatch.setattr(eventos, "_carregar_modelo", lambda: object())
    monkeypatch.setattr(eventos, "_escutar",
                        lambda _m, v, *_a: leitura(int(retro.medir(v)["duracao"]), **sons.get(Path(v).name, {})))  # fmt: skip
    monkeypatch.setattr(transcrever, "modelo_whisper", WhisperFalso)
    monkeypatch.setattr(transcrever, "extrair_audio", som)
    monkeypatch.setattr(outro, "achar_outro", lambda: None)
    return sons, transcritos


def test_da_lista_de_lives_ao_roteiro_com_a_triagem_de_verdade(pc, ouvidos, monkeypatch):
    """Sem simular a triagem: ela escuta as 6 lives do PC, transcreve so o que promete, o Claude (de mentira) marca os
    momentos, e o roteiro sai com os quatro jogos, na ordem do ano, com o ponto que o dono marcou na live."""
    import re

    from nucleo import claude_local, comum
    from nucleo.comum import ler_tempo

    raiz, fora = pc
    sons, transcritos = ouvidos
    monkeypatch.setattr(comum, "PASTA_SHORTS", raiz / "shorts")
    monkeypatch.setattr(comum, "PASTA_CANAL", raiz)
    monkeypatch.setattr(claude_local, "disponivel", lambda: False)  # o roteiro sai pela conta do Studio
    lives = retro.lives_do_pc([fora])
    for k, x in enumerate(lives):
        segundos = int(x["duracao"])
        sons[Path(x["arquivo"]).name] = {"risada": [t for t in range(400 + 37 * k, segundos - 400, 500)]}
    marcada = Path(next(x["arquivo"] for x in lives if x["jogo"] == "Elden Ring"))
    marcada.with_name(marcada.stem + ".marcas.txt").write_text("1:00:00;vitoria;o chefe caiu\n", encoding="utf-8")
    pedidos = []

    def claude(pedido, validar):
        pedidos.append(pedido)
        texto = pedido.split("=== TRANSCRIÇÃO ===")[1]
        pedacos = re.findall(r"\[=== PEDAÇO \d+: ([\d:]+) a ([\d:]+) ===\]", texto)
        ms = []
        for n, (a, b) in enumerate(pedacos):
            if ler_tempo(a) < 3592 < ler_tempo(b):  # o Claude "nao viu nada" no ponto que o dono marcou
                continue
            meio = (ler_tempo(a) + ler_tempo(b)) / 2
            ms.append({"inicio_setup": meio - 18, "pico": meio, "fim_reacao": meio + 14, "nota": 7 + n % 3,
                       "tipo": TIPOS[n % 9], "clima": CLIMAS[n % 6], "titulo": f"lance {n}", "por_que": "caiu",
                       "reacao_forte": True, "progresso": True})  # fmt: skip
        r = {"momentos": ms, "trechos_nao_usar": []}
        assert validar(r) == []
        return r

    pasta = retro.criar("2026", lives)
    r = retro.analisar(pasta, pedir=claude)
    assert r["pct"] == 100 and len(r["episodios"]) == 6 and len(pedidos) == 6
    horas = sum(x["duracao"] for x in lives) / 3600
    assert sum(s for _v, s in transcritos) / 3600 < 0.55 * horas  # transcreveu so o que promete
    rot = rm.guardado(pasta)
    usados = [next(m for m in rot["candidatos"] if m["id"] == i) for i in rot["ordem"]]
    assert {m["jogo"] for m in usados} >= {"Hytale", "Elden Ring", "Stardew Valley"}
    marcado = [m for m in rot["candidatos"] if m.get("marcado")]
    assert [m["titulo"] for m in marcado] == ["o chefe caiu"] and marcado[0]["nota"] >= 8
    # tudo o que o render precisa de cada live esta no lugar, e nenhum trecho passa do tamanho dela
    fontes = retro.fontes(pasta)
    assert all((Path(f["pasta"]) / "transcricao.json").exists() for f in fontes)
    duracoes = {f["ep"]: f["duracao"] for f in fontes}
    assert all(0 <= m["inicio"] < m["fim"] <= duracoes[m["ep"]] for m in usados)
    antes = len(transcritos)
    retro.analisar(pasta, pedir=claude)  # de novo: nada e escutado, transcrito nem perguntado outra vez
    assert len(transcritos) == antes and len(pedidos) == 6


def test_so_serve_os_videos_que_o_projeto_usa(pc, monkeypatch):
    from interface_web import acoes

    raiz, fora = pc
    monkeypatch.setattr(acoes, "PASTA_SHORTS", raiz / "shorts")
    pasta = retro.criar("2026", [x for x in retro.lives_do_pc([fora]) if x["nome"] == "01 - A fazenda"])
    assert acoes._arquivo_permitido(fora / "Stardew Valley" / "01 - A fazenda.mp4")
    assert not acoes._arquivo_permitido(fora / "Stardew Valley" / "02 - A fazenda.mp4")
    assert pasta.exists()


# ------------------------------------------------------------------ um video de verdade, do comeco ao fim

CORES = {"Hytale": (0x20, 0x40, 0xC0), "Peak": (0x20, 0xA0, 0x40), "Stardew Valley": (0xB0, 0x60, 0x20)}
CENAS_NO_FIM = 4.0  # os ultimos segundos de cada live de mentira sao "outro" (branco): nunca podem aparecer


def _live(ffmpeg, arq, cor, tamanho, fps, dur=60, despedida=CENAS_NO_FIM):
    """Uma live de mentira: a cor do jogo, um tom que muda a cada 10 s e o final branco (a despedida)."""
    import subprocess

    larg, alt = tamanho
    r = subprocess.run(
        [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x{'%02X%02X%02X' % cor}:s={larg}x{alt}:r={fps}:d={dur}",
         "-f", "lavfi", "-i", f"sine=frequency=330:sample_rate=48000:duration={dur}",
         "-vf", f"drawbox=x='mod(t*60,iw)':y=ih*0.7:w=iw/10:h=ih/10:color=yellow:t=fill,"
                f"drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='gte(t,{dur - despedida})'",
         "-af", "volume='0.15+0.35*mod(floor(t/10),2)':eval=frame", "-c:v", "libx264", "-preset", "ultrafast",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(arq)], capture_output=True, text=True)  # fmt: skip
    assert r.returncode == 0, r.stderr[-800:]


@pytest.mark.lento
def test_ponta_a_ponta_retrospectiva_de_verdade(telas, sem_claude, tmp_path, monkeypatch):
    """Tres jogos gravados em 360p, 540p e 4:3, com quadros por segundo diferentes: sai um video so, no formato certo, sem a despedida de nenhuma live, com
    os capitulos dentro do arquivo, em -14 LUFS, som e imagem do mesmo tamanho e o outro do canal so no fim."""
    import re
    import subprocess

    from nucleo import comum
    from nucleo.comum import gravar_json
    from nucleo.video import achar_programa, dimensoes_video, duracao_video
    from videos_longos import render_melhores as r
    from videos_longos.pedido_edicao import fps_fracao

    (raiz, _fora), _rodou, _dados = telas
    ffmpeg = achar_programa("ffmpeg")
    pasta_lives = tmp_path / "lives de verdade"
    pasta_lives.mkdir()
    jeitos = {"Hytale": ((640, 360), 25), "Peak": ((960, 540), 30), "Stardew Valley": ((480, 360), 30)}
    lives = []
    for k, (jogo, mes) in enumerate([("Hytale", 2), ("Peak", 3), ("Hytale", 4), ("Stardew Valley", 6), ("Peak", 9)], 1):
        arq = pasta_lives / f"2026-{mes:02d}-10 20-00-0{k}.mp4"
        _live(ffmpeg, arq, CORES[jogo], *jeitos[jogo])
        lives.append({"arquivo": str(arq), "jogo": jogo, "data": f"2026-{mes:02d}-10", "data_certa": True})
    outro = raiz / "outro" / "outro.mp4"
    outro.parent.mkdir(exist_ok=True)
    _live(ffmpeg, outro, (0xE0, 0x20, 0xE0), (960, 540), 30, dur=5, despedida=-1)
    monkeypatch.setattr(comum, "PASTA_OUTRO", outro.parent)

    import videos_longos.triagem as triagem

    def triar(fontes, _raiz, **_k):
        prontas = []
        for f in fontes:
            ms = [_momento(f["ep"], 3 + 13 * k, 12, [9, 8, 7.5, 8.5][k], TIPOS[k]) for k in range(4)]
            prontas.append({"ep": f["ep"], "pasta": Path(f["pasta"]), "duracao": 60.0, "fim_util": 60 - CENAS_NO_FIM,
                            "modo": "pronto", "janelas": [], "momentos": ms, "fonte": "claude", "aviso": ""})  # fmt: skip
            gravar_json_com_pasta(Path(f["pasta"]) / "transcricao.json", {"segmentos": []})
        return {"fontes": prontas, "horas": {"escutadas": 0.1, "transcritas": 0.1}, "avisos": []}

    def gravar_json_com_pasta(arq, dados):
        arq.parent.mkdir(parents=True, exist_ok=True)
        gravar_json(arq, dados)

    triagem.triar = triar
    pasta = retro.criar("2026", lives, top10=False)
    retro.analisar(pasta)
    rot = rm.guardado(pasta)
    assert {m["jogo"] for m in rot["candidatos"] if m["id"] in rot["ordem"]} == set(CORES)
    feito = r.gerar(pasta)
    video = feito["videos"][0]
    arq = Path(video["arquivo"])
    dur = duracao_video(arq)
    assert dimensoes_video(arq) == (960, 540) and float(fps_fracao(arq)) == pytest.approx(30, abs=0.1)
    esperado = sum(min(12, m["fim"] - m["inicio"]) for m in rot["candidatos"] if m["id"] in rot["ordem"])
    assert esperado < dur < esperado * 1.6 + 30
    # som e imagem com o mesmo tamanho
    sonda = subprocess.run([achar_programa("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,duration", "-of",
                            "json", "-show_chapters", str(arq)], capture_output=True, text=True)  # fmt: skip
    dados = json.loads(sonda.stdout)
    tamanhos = {s["codec_type"]: float(s["duration"]) for s in dados["streams"]}
    assert tamanhos["video"] == pytest.approx(tamanhos["audio"], abs=0.06)
    capitulos = dados["chapters"]
    assert float(capitulos[0]["start_time"]) == 0 and len(capitulos) >= 3
    assert all(float(c["end_time"]) - float(c["start_time"]) >= 9.9 for c in capitulos)
    # volume e pico
    medida = subprocess.run([ffmpeg, "-hide_banner", "-i", str(arq), "-map", "0:a", "-af", "ebur128=peak=true", "-f", "null",
                             "-"], capture_output=True, text=True).stderr  # fmt: skip
    assert float(re.findall(r"I:\s+(-?[\d.]+) LUFS", medida)[-1]) == pytest.approx(-14, abs=1)
    assert float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", medida)[-1]) <= -1
    # as cores: um quadro por segundo, 16x9; o centro diz de que live veio
    bruto = subprocess.run([ffmpeg, "-v", "error", "-i", str(arq), "-vf", "fps=1,scale=16:9,format=rgb24", "-f", "rawvideo",
                            "-"], capture_output=True).stdout  # fmt: skip
    quadros = [bruto[k : k + 432] for k in range(0, len(bruto) - 431, 432)]
    centro = [tuple(q[(4 * 16 + 8) * 3 : (4 * 16 + 8) * 3 + 3]) for q in quadros]
    branco = [k for k, c in enumerate(centro) if min(c) > 215]
    assert not branco, f"a despedida de uma live apareceu nos segundos {branco[:5]}"
    roxo = [k for k, c in enumerate(centro) if c[0] > 170 and c[2] > 170 and c[1] < 90]
    assert roxo and min(roxo) >= len(quadros) - 7  # o outro do canal, uma vez so, no fim
    # rodar de novo aproveita as pecas prontas: nada e renderizado outra vez
    antes = {p.name: p.stat().st_mtime_ns for p in (pasta / "_temp" / "pecas").glob("*.mp4")}
    r.gerar(pasta)
    assert {p.name: p.stat().st_mtime_ns for p in (pasta / "_temp" / "pecas").glob("*.mp4")} == antes
