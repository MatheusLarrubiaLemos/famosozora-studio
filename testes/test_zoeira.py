# Testes do NIVEL DE ZOEIRA (leve, normal, doido) e dos CORTES MELHORES dos melhores momentos e da retrospectiva: os tetos contados no
# plano do video, o que o pedido do dono liga e desliga, onde cada momento comeca e termina, e o teste cego do corte antigo x novo.
import json
import math
import random

import pytest
from testes.amostra_escolha import gravar_eventos
from testes.test_qualidade import dono, sem_ffmpeg  # noqa: F401

from nucleo import efeitos_video as ev
from nucleo import memes, pedido
from videos_longos import roteiro_melhores as rm
from videos_longos.dois_sinais import Sons

TIPOS = ["fail", "clutch", "risada", "susto", "tentativas", "virada"]


def _sons(pasta, eventos):
    """O que o detector ouviu neste episodio (o Studio so acredita se o arquivo for deste mesmo video)."""
    video = pasta / "video.mp4"
    video.write_bytes(b"video")
    (pasta / "projeto.json").write_text(json.dumps({"video": str(video)}), encoding="utf-8")
    gravar_eventos(pasta, eventos, video)


def _confirmar(pasta, zoeira="normal", tipo="melhores", **mais):
    certo = {"tipo": tipo, "serie": "Série", "jogo": "Jogo", "episodios": [1, 2], "zoeira": zoeira, "top10": False, "shorts": True,
             "ano": 2026, "lives": ["a"], "observacao_nenhuma": True, "corretor": True, "numero": 1, "duracao_min": 20,
             "confirmado_em": "2026-12-01T10:00:00", **mais}  # fmt: skip
    pedido.gravar(pasta, certo)
    assert pedido.confirmado(pedido.ler(pasta)), pedido.faltam(pedido.ler(pasta))


@pytest.fixture
def pasta_dos_memes(tmp_path, monkeypatch):
    """Uma pasta de memes com 3 arquivos por categoria, sem ffmpeg: o tamanho e a conferencia sao de mentira."""
    monkeypatch.setattr(memes, "PASTA", tmp_path / "memes")
    monkeypatch.setattr(memes, "ARQ_USADOS", tmp_path / "memes_usados.json")
    memes.preparar_pasta()
    for c in memes.CATEGORIAS:
        for k in range(3):
            (tmp_path / "memes" / c / f"{k}.gif").write_bytes(b"x")
    ficha = {"dura": 1.5, "som": False, "largura": 200, "altura": 200, "alfa": False}
    monkeypatch.setattr(memes, "_sondar", lambda arq: dict(ficha))
    monkeypatch.setattr(memes, "por_que_nao", lambda ficha: "")


def _serie(raiz, n_eps=4, por_ep=14, dur=50.0):
    """Episodios com muitos momentos e uma reacao ouvida a cada 8 s dentro de cada um: sobra lugar para efeito."""
    eps, sorteio = [], random.Random(3)
    for ep in range(1, n_eps + 1):
        pasta, momentos, sons = raiz / f"ep{ep}", [], []
        (pasta / "analise").mkdir(parents=True)
        for k in range(por_ep):
            a = 60.0 + k * 200
            momentos.append({"id": f"ep{ep:02d}_{k + 1:02d}", "ep": ep, "inicio": a, "pico": a + 25, "fim": a + dur,
                             "nota": 8 + k % 3 / 2, "tipo": sorteio.choice(TIPOS), "clima": "engracado", "titulo": f"m{ep}.{k}",
                             "progresso": True, "reacao_forte": True, "por_que": ""})  # fmt: skip
            sons += [{"tipo": "risada", "inicio": a + 1 + 8 * x, "fim": a + 2 + 8 * x} for x in range(6)]
        (pasta / "analise" / "momentos_v2.json").write_text(json.dumps({"momentos": momentos}), encoding="utf-8")
        _sons(pasta, sons)
        eps.append({"ep": ep, "titulo": f"t{ep}", "pasta": pasta, "duracao": 3000.0, "fim_util": 2990.0})
    return eps


def _plano(raiz, roteiro, cfg, perfil=None):
    """O plano do render (pecas com fx, memes e transicoes), como o render_melhores._um_video faz."""
    from videos_longos import imagem_melhores, render_melhores, transicoes

    conf = rm.config_do_projeto(rm.config_roteiro(cfg, perfil), raiz, perfil, cfg)
    roteiro = rm.efeitos_do_nivel(roteiro, conf)
    fontes = {
        m["ep"]: {"video": f"ep{m['ep']}.mp4", "duracao": 9e5, "fim_util": 9e5, "zonas": []}
        for m in roteiro["candidatos"]
    }
    pecas = render_melhores.planejar(roteiro, fontes, transicoes.identidade(perfil or {}, cfg), cfg)
    inicios = render_melhores.tempos_das_pecas(pecas, 30)
    imagem_melhores.enfeitar(pecas, inicios, roteiro, cfg, conf, {ep: [0.0, 0.0, 0.25, 0.3] for ep in fontes},
                             memes.Escolha("Projeto"))  # fmt: skip
    return pecas, inicios


def _contar(pecas, inicios):
    """{tipo: [instantes no video final]} de tudo o que o nivel limita."""
    out = {"zoom": [], "camera": [], "falha": [], "meme": [], "transicao": []}
    for p, t in zip(pecas, inicios):
        for f in p.get("fx") or []:
            out[f["tipo"]].append(t + f["a"])
        if p.get("meme"):
            out["meme"].append(t + p["meme"]["a"])
        if p["tipo"] == "emenda" and p["trans"] in ("flash", "whip"):
            out["transicao"].append(t)
    return out


# por nivel: de quantos em quantos minutos, no minimo (None = nenhum). A tabela da secao 10.1 do plano
TABELA = {"leve": {"zoom": 2, "falha": 10, "meme": None, "transicao": None},
          "normal": {"zoom": 1, "falha": 6, "meme": 4},
          "doido": {"zoom": 1 / 3, "falha": 3, "meme": 1.5}}  # fmt: skip


def test_o_mesmo_roteiro_nos_tres_niveis_respeita_a_tabela(tmp_path, pasta_dos_memes):
    """O mesmo roteiro, pedindo tudo em todo lugar: o que segura e o teto de cada nivel, contado no plano do render."""
    raiz = tmp_path / "serie"
    eps = _serie(raiz)
    _confirmar(raiz, "doido")
    cfg = {"mm_video_inteiro": False}
    rot = rm.montar(raiz, eps, {"jogo": "Jogo"}, "Série", cfg=cfg)
    por_id = {m["id"]: m for m in rot["candidatos"]}
    # o roteiro mais guloso possivel: em cada reacao, de tudo
    rot["efeitos"] = [{"id": i, "tipo": t, "tempo": float(s), "categoria": "risada"} for i in rot["ordem"]
                      for s, tipos in ((3, ("zoom", "meme")), (13, ("falha",)), (23, ("zoom",)), (33, ("camera", "meme")))
                      for t in tipos if por_id[i]["inicio"] + s < por_id[i]["fim"]]  # fmt: skip
    rot["efeitos"] += [
        {"id": i, "tipo": t, "tempo": 0.0} for k, i in enumerate(rot["ordem"]) for t in (("flash", "whip")[k % 2],)
    ]
    quantos = {}
    for nivel, tetos in TABELA.items():
        _confirmar(raiz, nivel)
        pecas, inicios = _plano(raiz, rot, cfg)
        minutos, usou = inicios[-1] / 60, _contar(pecas, inicios)
        assert minutos > 30
        for tipo, cada in tetos.items():
            tempos = usou[tipo]
            if cada is None:
                assert tempos == [], (nivel, tipo)
                continue
            assert len(tempos) <= math.ceil(minutos / cada), (nivel, tipo, len(tempos), minutos)
            assert all(y - x >= cada * 60 - 0.01 for x, y in zip(tempos, tempos[1:])), (nivel, tipo)
        if nivel != "leve":
            nomes = [p["meme"]["arquivo"] for p in pecas if p.get("meme")]
            assert len(set(nomes[:3])) == 3  # nao repete enquanto tem outro
        quantos[nivel] = {t: len(x) for t, x in usou.items()}
    print("\nefeitos por nível:", round(minutos), "min", quantos)
    for tipo in ("zoom", "falha"):
        assert quantos["leve"][tipo] < quantos["normal"][tipo] < quantos["doido"][tipo], quantos
    assert 0 == quantos["leve"]["meme"] < quantos["normal"]["meme"] < quantos["doido"]["meme"]
    assert quantos["doido"]["transicao"] > quantos["normal"]["transicao"] > 0


@pytest.mark.parametrize("nivel", list(TABELA))
def test_o_roteiro_do_studio_ja_sai_no_teto_do_nivel_e_so_com_reacao(tmp_path, pasta_dos_memes, nivel):
    raiz = tmp_path / "serie"
    eps = _serie(raiz)
    _confirmar(raiz, nivel)
    cfg = {"mm_video_inteiro": False}
    rot = rm.montar(raiz, eps, {}, "Série", cfg=cfg)
    pecas, inicios = _plano(raiz, rot, cfg)
    usou, minutos = _contar(pecas, inicios), inicios[-1] / 60
    for tipo, cada in TABELA[nivel].items():
        assert len(usou[tipo]) <= (math.ceil(minutos / cada) if cada else 0), (tipo, usou[tipo])
    por_id, sons = {m["id"]: m for m in rot["candidatos"]}, Sons(eps)
    for e in rot["efeitos"]:
        if e["tipo"] != "whip":
            assert sons.confirma(por_id[e["id"]], por_id[e["id"]]["inicio"] + e["tempo"]), e
    assert any(e["tipo"] == "whip" for e in rot["efeitos"]) == (nivel == "doido")
    assert any(e["tipo"] == "meme" for e in rot["efeitos"]) == (nivel != "leve")


def test_sem_reacao_no_som_nada_da_zoeira_entra(tmp_path, pasta_dos_memes):
    raiz = tmp_path / "serie"
    eps = _serie(raiz, 2, 6)
    _confirmar(raiz, "doido")
    for e in eps:
        _sons(e["pasta"], [])

    def claude(_pedido, _validar):
        return None

    rot = rm.montar(raiz, eps, {}, "Série", pedir=claude, cfg={"mm_video_inteiro": False})
    assert rot["efeitos"] == []
    conf = {**rm.config_do_projeto(rm.config_roteiro({}, {}), raiz, {}, {})}
    por_id = {m["id"]: m for m in rot["candidatos"]}
    pediu = [{"id": i, "tipo": t, "tempo": 5.0, "categoria": "falha"} for i in rot["ordem"] for t in ("meme", "falha")]
    assert rm.efeitos_da_zoeira(pediu, rot["ordem"], por_id, conf, Sons(eps)) == []


# ------------------------------------------------------------------ de onde vem o nivel
def test_de_onde_vem_o_nivel(tmp_path):
    assert ev.nivel_da_zoeira(tmp_path, {}, {}) == "normal"
    assert ev.nivel_da_zoeira(tmp_path, {"zoeira": "leve"}, {}) == "leve"
    assert ev.nivel_da_zoeira(tmp_path, {"zoeira": "doido"}, {}) == "normal"  # doido so quando o dono pede no projeto
    _confirmar(tmp_path, "doido")
    assert ev.nivel_da_zoeira(tmp_path, {"zoeira": "leve"}, {}) == "doido"
    assert ev.nivel_da_zoeira(tmp_path, {}, {"pedido_ligado": False}) == "normal"
    pedido.gravar(tmp_path, {**pedido.ler(tmp_path), "tipo": "episodio"})
    assert ev.nivel_da_zoeira(tmp_path, {}, {}) == "normal"


def test_a_tela_recebe_os_niveis_com_a_frase():
    niveis = ev.niveis_de_zoeira()
    assert [n["nivel"] for n in niveis] == list(pedido.ZOEIRA) and all(n["frase"] and n["nome"] for n in niveis)
    assert [n["nivel"] for n in niveis if n["padrao"]] == ["normal"]
    assert "doido" not in [n["nivel"] for n in ev.niveis_de_zoeira(episodio=True)]


def test_normal_nao_muda_nenhum_numero():
    conf = rm.config_roteiro({}, {})
    normal = ev.com_zoeira(conf, "normal")
    assert {k: v for k, v in normal.items() if k in conf and k != "piada_min"} == {
        k: v for k, v in conf.items() if k != "piada_min"
    }
    assert ev.com_zoeira(conf, "qualquer coisa") == normal


def test_projeto_antigo_sem_pedido_e_sem_memes_fica_como_era(tmp_path, monkeypatch):
    """Nada do que e novo aparece no pedido ao Claude nem no plano (a prova contra o codigo de antes esta no relatorio da fase)."""
    monkeypatch.setattr(memes, "PASTA", tmp_path / "memes")
    raiz, pedidos = tmp_path / "serie", []
    eps = _serie(raiz, 2, 8)
    rot = rm.montar(raiz, eps, {}, "Série", pedir=lambda p, v: pedidos.append(p), cfg={})
    assert "meme" not in pedidos[0].split("Candidatos (")[1] and "do tipo falha" not in pedidos[0]
    assert {e["tipo"] for e in rot["efeitos"]} <= set(rm.EFEITOS) and rot["efeitos"]
    assert not any("corte_antigo" in m or "respiro" in m for m in rot["candidatos"])
    assert (tmp_path / "memes" / "risada").is_dir() and "Use SO" in (tmp_path / "memes" / "LEIA-ME.txt").read_text(
        encoding="utf-8"
    )


def test_o_claude_so_pode_pedir_o_que_foi_oferecido(tmp_path, pasta_dos_memes):
    conf = rm.config_do_projeto(rm.config_roteiro({}, {}), tmp_path, {}, {})
    m = {"id": "a", "ep": 1, "inicio": 0.0, "fim": 30.0, "pico": 20.0}
    pedir = [{"id": "a", "tipo": "meme", "tempo": 5, "categoria": "risada"}]
    sem = rm._validar_efeitos(pedir, {"a": m}, {"a"}, 30.0, {**conf, "ofertas": (), "memes": []})
    com, _ = rm.com_ofertas(conf, {})
    assert sem and not rm._validar_efeitos(pedir, {"a": m}, {"a"}, 30.0, com)
    errado = rm._validar_efeitos([{**pedir[0], "categoria": "../../x"}], {"a": m}, {"a"}, 30.0, com)
    assert errado and "categoria" in errado[0]
    assert "meme" in rm.regra_da_zoeira(com) and "risada" in rm.regra_da_zoeira(com)


# ------------------------------------------------------------------ os cortes melhores
CONF = {"respiro": 0.6, "ordem_por_episodio": True, "inteiro": False}


def _live(pasta, palavras=(), sons=(), blocos=(), vistos=None):
    (pasta / "analise").mkdir(parents=True, exist_ok=True)
    (pasta / "transcricao.json").write_text(json.dumps({"segmentos": [{"palavras": [
        {"i": a, "f": b, "p": "oi"} for a, b in palavras]}]}), encoding="utf-8")  # fmt: skip
    _sons(pasta, list(sons))
    if blocos:
        (pasta / "analise" / "fala.json").write_text(json.dumps({"blocos": list(blocos)}), encoding="utf-8")
    if vistos is not None:
        (pasta / "analise" / "acontecimentos.json").write_text(json.dumps(vistos), encoding="utf-8")
    return {"ep": 1, "pasta": pasta, "duracao": 1000.0, "zonas": []}


def _m(i="a", a=100.0, b=130.0, **mais):
    return {"id": i, "ep": 1, "inicio": a, "pico": (a + b) / 2, "fim": b, "nota": 8, "tipo": "fail", "clima": "caotico",
            "titulo": i, "progresso": False, "reacao_forte": False, **mais}  # fmt: skip


def _bloco(i, a, b, papel, depende=()):
    return {"id": i, "inicio": a, "fim": b, "papel": papel, "depende_de": list(depende), "interesse": 3, "resumo": ""}


def test_comeca_na_preparacao_e_termina_depois_da_reacao(tmp_path):
    palavras = [(92.0, 93.0), (93.1, 94.0), (100.2, 101.0), (128.0, 129.5), (129.7, 131.0)]
    fonte = _live(tmp_path, palavras, [{"tipo": "risada", "inicio": 129.0, "fim": 134.0}],
                  [_bloco("b1", 92, 95, "preparacao"), _bloco("b2", 95, 135, "desfecho", ["b1"])])  # fmt: skip
    (m,) = rm.cortes_melhores([_m()], fonte, CONF, {})
    assert m["inicio"] == pytest.approx(91.85) and m["fim"] == pytest.approx(134.6)
    assert m["corte_antigo"] == [100.0, 130.0] and m["respiro"] == 0.6


def test_no_maximo_12_segundos_antes(tmp_path):
    fonte = _live(tmp_path, [(x, x + 0.5) for x in range(40, 140)], (),
                  [_bloco("b1", 40, 95, "preparacao"), _bloco("b2", 95, 135, "desfecho", ["b1"])])  # fmt: skip
    (m,) = rm.cortes_melhores([_m()], fonte, CONF, {})
    assert 88.0 <= m["inicio"] < 100.0


def test_nunca_encurta_nem_entra_em_zona_vizinho_ou_passa_do_maximo(tmp_path):
    """Mil lives sorteadas: o que ja estava no momento continua nele, e nada passa por cima do que nao pode."""
    limite = rm.momentos_v2.config_momentos({})["maximo"]
    for s in range(300):
        r = random.Random(s)
        t, palavras = 0.0, []
        while t < 990:
            t += r.choice([0.05, 0.1, 0.5, 2.0, 6.0])
            palavras.append((round(t, 2), round(t + 0.3, 2)))
            t += 0.3
        momentos, zonas, t = [], [], 30.0
        for k in range(6):
            t += r.uniform(0.1, 60)
            if r.random() < 0.3:
                zonas.append({"inicio": t, "fim": t + 10, "tipo": "intro"})
                t += 10 + r.uniform(0, 5)
            d = r.uniform(12, limite)
            momentos.append(_m(f"m{k}", round(t, 2), round(t + d, 2)))
            t += d
        momentos = [m for m in momentos if m["fim"] < 990]
        sons = [{"tipo": "risada", "inicio": x, "fim": x + r.uniform(1, 20)} for x in range(20, 980, 25)]
        fonte = {**_live(tmp_path / str(s), palavras, sons), "zonas": zonas}
        depois = rm.cortes_melhores(momentos, fonte, CONF, {})
        assert [m["id"] for m in depois] == [m["id"] for m in momentos]
        for m, n in zip(momentos, depois):
            assert (
                n["inicio"] <= m["inicio"]
                and n["fim"] >= m["fim"]
                and m["inicio"] - n["inicio"] <= rm.PREPARACAO_MAX + 0.01
            )
            assert n["fim"] - n["inicio"] <= max(limite, m["fim"] - m["inicio"]) + 0.01 and n["fim"] <= 1000
            assert not any(z["inicio"] < n["fim"] - 0.01 and z["fim"] > n["inicio"] + 0.01 for z in zonas)
        assert all(x["fim"] <= y["inicio"] + 0.01 for x, y in zip(depois, depois[1:]))


def test_acontecimentos_viram_candidatos_e_arquivo_ruim_nao_atrapalha(tmp_path):
    vistos = [{"inicio": 500, "fim": 530, "tipo": "conquista", "o_que": "matou o chefe", "confianca": 0.9},
              {"inicio": 600, "fim": 620, "tipo": "derrota", "o_que": "caiu no buraco", "confianca": 0.2},
              {"inicio": 105, "fim": 120, "tipo": "conquista", "o_que": "abriu a porta", "confianca": 0.9},
              {"inicio": "x", "fim": 3}, "lixo", {"inicio": 9, "fim": 5, "tipo": "conquista"}]  # fmt: skip
    for dados in (vistos, {"acontecimentos": vistos}):
        saiu = rm.cortes_melhores([_m()], _live(tmp_path, vistos=dados), CONF, {})
        assert len(saiu) == 2 and saiu[0]["progresso"]  # a que ja era um momento so marca que a historia anda
        novo = saiu[1]
        assert novo["id"].startswith("ep01_a") and novo["titulo"] == "matou o chefe"
        assert novo["inicio"] <= 500 and novo["fim"] >= 530 and novo["inicio"] <= novo["pico"] <= novo["fim"]
    for ruim in ({}, "texto", 5, {"acontecimentos": "x"}):
        assert [m["id"] for m in rm.cortes_melhores([_m()], _live(tmp_path, vistos=ruim), CONF, {})] == ["a"]


def test_a_mesma_tentativa_nao_fica_separada(tmp_path):
    vistos = [{"inicio": 95, "fim": 190, "tipo": "tentativa", "confianca": 0.9}]
    momentos = [_m("a", 100, 120), _m("b", 160, 185, nota=9), _m("c", 300, 330)]
    saiu = rm.cortes_melhores(momentos, _live(tmp_path, vistos=vistos), CONF, {})
    assert [m["id"] for m in saiu] == ["b", "c"] and saiu[0]["inicio"] <= 100 and saiu[0]["fim"] >= 185
    longe = [_m("a", 100, 120), _m("b", 230, 260)]  # juntos passariam do maximo
    assert len(rm.cortes_melhores(longe, _live(tmp_path, vistos=[{**vistos[0], "fim": 270}]), CONF, {})) == 2


def test_troca_a_ordem_so_quando_o_dono_deixou():
    ms = {k: _m(k, 100 * n, 100 * n + 30, tipo=t) for n, (k, t) in enumerate(
        [("a", "clutch"), ("b", "fail"), ("c", "fail"), ("d", "risada"), ("e", "fail")], 1)}  # fmt: skip
    ordem = list(ms)
    assert rm.variar_a_graca(ordem, ms, CONF) == ordem
    livre = rm.variar_a_graca(ordem, ms, {**CONF, "ordem_por_episodio": False})
    assert livre == ["a", "b", "d", "c", "e"]
    ms["d"]["ep"] = 2  # outro bloco: nao atravessa
    assert rm.variar_a_graca(ordem, ms, {**CONF, "ordem_por_episodio": False}) == ordem


def test_so_o_pedido_confirmado_muda_os_cortes(tmp_path, monkeypatch):
    monkeypatch.setattr(memes, "PASTA", tmp_path / "memes")
    raiz = tmp_path / "serie"
    eps = _serie(raiz, 2, 6)
    for e in eps:  # fala emendada antes de cada momento
        palavras = [
            (60.0 + k * 200 - 8 + 0.5 * x, 60.0 + k * 200 - 8 + 0.5 * x + 0.4) for k in range(6) for x in range(20)
        ]
        (e["pasta"] / "transcricao.json").write_text(json.dumps({"segmentos": [{"palavras": [
            {"i": a, "f": b, "p": "oi"} for a, b in palavras]}]}), encoding="utf-8")  # fmt: skip
    cfg = {"mm_video_inteiro": False}
    antes = rm.montar(raiz, eps, {}, "Série", cfg=cfg)
    pedido.gravar(raiz, {"tipo": "melhores", "zoeira": "normal"})  # aberto, mas sem o clique do dono
    assert rm.montar(raiz, eps, {}, "Série", cfg=cfg)["candidatos"] == antes["candidatos"]
    _confirmar(raiz)
    depois = {m["id"]: m for m in rm.montar(raiz, eps, {}, "Série", cfg=cfg)["candidatos"]}
    assert all(depois[m["id"]]["inicio"] == pytest.approx(m["inicio"] - 8, abs=0.3) for m in antes["candidatos"])


def test_o_respiro_do_corte_novo_nao_soma_duas_vezes(tmp_path):
    from nucleo.comum import carregar_config
    from videos_longos import render_melhores, transicoes

    cfg = {**carregar_config(), "mm_video_inteiro": False}
    fontes = {1: {"video": "a.mp4", "duracao": 9e3, "fim_util": 9e3, "zonas": []}}

    def dura(**mais):
        ms = [_m("a", **mais), _m("b", 300, 330)]
        rot = {"candidatos": ms, "ordem": ["a", "b"], "blocos": [], "efeitos": []}
        return render_melhores.tempos_das_pecas(
            render_melhores.planejar(rot, fontes, transicoes.identidade({}, cfg), cfg), 30
        )[-1]

    respiro = rm.config_roteiro(cfg, {})["respiro"]
    assert dura() == pytest.approx(dura(b=130 + respiro, respiro=respiro), abs=0.05)


# ------------------------------------------------------------------ o teste cego: corte antigo x corte novo
def test_teste_cego_do_corte_antigo_com_o_novo(sem_ffmpeg, dono, monkeypatch):  # noqa: F811
    """--cortes: o mesmo codigo e o mesmo material nos dois lados; so muda o --cortes antigos/novos."""
    from qualidade import comparar

    nome = dono["serie"].name
    (dono["trabalho"] / "memes" / "risada").mkdir(parents=True)
    (dono["trabalho"] / "memes" / "risada" / "a.gif").write_bytes(b"x")
    with pytest.raises(RuntimeError, match="uma coisa de cada vez"):
        comparar.montar_pedido(serie=nome, conhecimento=True, cortes=True)
    with pytest.raises(RuntimeError, match="só existem nos melhores momentos"):
        comparar.montar_pedido("Minha live", so=["shorts"], cortes=True)
    vistos, certo = [], comparar.rodar_lado

    def olha(raiz, codigo, args, avancar=None):
        vistos.append((raiz.name, args[0], [str(a) for a in args[1:]], codigo == comparar.comum.FERRAMENTAS))
        assert (raiz / "_t" / "memes" / "risada" / "a.gif").exists()
        return certo(raiz, codigo, args, avancar)

    monkeypatch.setattr(comparar, "rodar_lado", olha)
    pagina = comparar.comparar(comparar.montar_pedido(serie=nome, cortes=True))
    assert all(mesmo for *_, mesmo in vistos)
    trocas = [(lado, args[:2]) for lado, modulo, args, _ in vistos if modulo == "videos_longos.roteiro_melhores"]
    assert trocas == [("antes", ["--cortes", "antigos"]), ("depois", ["--cortes", "novos"])]
    assert "corte novo" in (pagina.parent / "numeros.json").read_text(encoding="utf-8")


def test_recortar_vai_e_volta(tmp_path, monkeypatch):
    """Antigos e novos saem do mesmo roteiro, e pedir "antigos" depois de "novos" devolve o corte de antes."""
    from videos_longos import revisao_serie

    raiz = tmp_path / "serie"
    monkeypatch.setattr(memes, "PASTA", tmp_path / "memes")
    eps, cfg = _serie(raiz, 2, 6), {"mm_video_inteiro": False}
    rot = rm.montar(raiz, eps, {}, "Série", cfg=cfg)
    c = {"cfg": cfg, "conf": rm.config_roteiro(cfg, {}), "eps": {e["ep"]: e for e in eps}, "perfil": {}, "pasta": raiz}
    monkeypatch.setattr(revisao_serie, "contexto", lambda _pasta: c)
    mudaram = rm.recortar(raiz, True)
    novo = rm.guardado(raiz)
    assert mudaram == len(rot["ordem"]) and novo["ordem"] == rot["ordem"]
    assert any(m.get("corte_antigo") for m in novo["candidatos"])
    rm.recortar(raiz, False)
    assert rm.guardado(raiz)["candidatos"] == rot["candidatos"]


@pytest.mark.lento
def test_teste_cego_dos_cortes_de_ponta_a_ponta(tmp_path, monkeypatch):
    """python -m qualidade.comparar --cortes --serie ..., de verdade: dois videos, o mesmo roteiro, cortes diferentes; o projeto do dono
    nao muda."""
    import os
    import subprocess
    import sys

    import amostra_playlist as ap
    from conftest import RAIZ

    from nucleo import claude_local
    from nucleo.comum import PASTA_CANAL
    from nucleo.video import duracao_video
    from videos_longos import perfil_serie
    from videos_longos import serie_melhores as sm

    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    pl = ap.gerar_playlist(tmp_path, 2, 120.0, "Série do Teste Cego")
    raiz = sm.criar(pl["pasta"], "Série do Teste Cego")
    perfil_serie.salvar(
        "Série do Teste Cego", {**perfil_serie.carregar("Série do Teste Cego"), "duracao_alvo_min": 1, "top10": False}
    )
    for f in sm.fontes(raiz):
        sm.anotar_episodio(f, "Série do Teste Cego")
        ap.gravar_transcricao(f["pasta"], f["video"], ap.palavras_do_episodio(120.0), 120.0)
    sm.analisar(raiz)
    antes = (raiz / "roteiro.json").read_bytes()
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-m", "qualidade.comparar", "--cortes", "--serie", raiz.name, "--nao-abrir"], cwd=RAIZ / "app",
                       env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)  # fmt: skip
    assert r.returncode == 0 and "PRONTO!" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]
    resultado = max((PASTA_CANAL / "qualidade").iterdir(), key=lambda p: p.stat().st_mtime)
    numeros = json.loads((resultado / "numeros.json").read_text(encoding="utf-8"))
    (material,) = numeros["materiais"]
    assert material["erros"] == {"antes": "", "depois": ""}
    par = material["pares"][0]
    dura = {lado: duracao_video(resultado / lado / par[lado]["arquivo"]) for lado in ("antes", "depois")}
    print("\nteste cego:", dura)
    assert dura["depois"] != dura["antes"] and all(
        (resultado / x / par[x]["arquivo"]).stat().st_size > 50_000 for x in dura
    )
    assert (raiz / "roteiro.json").read_bytes() == antes


# ------------------------------------------------------------------ o que a revisao de fora achou
def test_doido_nao_volta_sozinho(tmp_path, monkeypatch):
    from nucleo.comum import gravar_json
    from videos_longos import serie_melhores as sm

    raiz = tmp_path / "serie"
    vistos = []
    monkeypatch.setattr(sm, "criar", lambda *a, **k: raiz)
    monkeypatch.setattr(sm, "analisar", lambda p: vistos.append(ev.nivel_da_zoeira(p, {}, {})) or {"episodios": [], "roteiro": {"momentos": 0}, "avisos": []})
    for do_pedido in (True, False):  # pela janela Novo video, vale; pelo menu ou por "fazer de novo", nao
        _confirmar(raiz, "doido")
        gravar_json(tmp_path / "fila.json", [{"pasta": "", "serie": "Série", "do_pedido": do_pedido}])
        sm.fila(tmp_path / "fila.json")
    assert vistos == ["doido", "normal"]
    pedido.lembrar("Jogo do Doido", {**pedido.ler(raiz), "serie": "Jogo do Doido", "zoeira": "leve"})
    pedido.lembrar("Jogo do Doido", {**pedido.ler(raiz), "serie": "Jogo do Doido", "zoeira": "doido"})
    assert pedido.da_serie("Jogo do Doido")["zoeira"] == "leve"


def test_na_revisao_da_para_tirar_o_meme_e_tirar_momentos_nao_trava(tmp_path, pasta_dos_memes):
    from videos_longos import revisao_serie as rev

    raiz = tmp_path / "serie"
    eps = _serie(raiz)
    _confirmar(raiz, "normal")
    rot = rm.montar(raiz, eps, {"jogo": "Jogo"}, "Série", cfg={"mm_video_inteiro": False})
    conf = rm.config_do_projeto(rm.config_roteiro({}, {}), raiz, {}, {})
    c = {"conf": conf, "eps": {}}
    ident = next(e["id"] for e in rot["efeitos"] if e["tipo"] == "meme")
    novo = rev.mudar(rot, "efeito", c, ident, "meme")
    assert not [e for e in novo["efeitos"] if e["id"] == ident and e["tipo"] == "meme"]
    with pytest.raises(ValueError):  # por um meme a mao nao tem: falta dizer qual
        rev.mudar(novo, "efeito", c, ident, "meme")
    muitos = [{"id": i, "tipo": t, "tempo": 1.0, "categoria": "risada"} for i in rot["ordem"] for t in ("meme", "falha")]
    assert rm._validar_efeitos(muitos, {}, set(rot["ordem"]), 60.0, conf) == []
    assert rm._validar_efeitos(muitos, {}, set(rot["ordem"]), 60.0, {**conf, "ofertas": ("meme", "falha")})
    com = {**rot, "candidatos": [{**m, "respiro": 0.7, "corte_antigo": [1, 2]} for m in rot["candidatos"]]}
    m = next(x for x in rev.mudar(com, "ajustar", c, ident, (0, -1))["candidatos"] if x["id"] == ident)
    assert "respiro" not in m and "corte_antigo" not in m
