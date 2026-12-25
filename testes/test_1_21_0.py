# Testes da 1.21.0 (docs/PLANO QUALIDADE.md): a duracao da serie (minutos por hora, quantos momentos pedir, tetos por
# episodio, momentos leves), as duas duracoes para o dono comparar e o nome dos arquivos com titulo comprido.
import json
import re
import shutil
from pathlib import Path

import pytest


# ------------------------------------------------------------------ duracao: tudo combina (diagnostico 14)
def test_quantos_momentos_pedir_acompanha_a_duracao():
    from autoedit import momentos_v2 as mv

    assert mv.por_hora(2) == (6, 10)  # a duracao da 1.20.0 continua pedindo o que pedia
    assert mv.por_hora(6) == (14, 20)
    assert mv.config_momentos({})["por_hora"] == (14, 20) and mv.config_momentos({})["maximo"] == 120
    # o que o Claude marca tem que sobrar para jogar os mornos fora: pelo menos 1,5x o que cabe no video
    for minutos in (0.5, 1, 2, 3, 6, 9, 15):
        de, ate = mv.por_hora(minutos)
        assert de * mv.MOMENTO_TIPICO >= 1.5 * minutos * 60 and ate > de, minutos
    assert mv.minutos_por_hora({"mm_min_por_hora": 40}) == 15 and mv.minutos_por_hora({"mm_min_por_hora": "x"}) == 6


def test_o_pedido_leva_a_quantidade_certa_mesmo_dividido():
    from autoedit import momentos_v2 as mv

    def faixa(cfg, **k):
        texto = mv.pedido("[00:00:01-00:00:12] oi", {"ep": 1}, {}, [], [], 4 * 3600.0, cfg=cfg, **k)
        return tuple(int(x) for x in re.search(r"de (\d+) a (\d+) candidatos", texto).groups())

    assert faixa({}) == (56, 80) and faixa({"mm_min_por_hora": 2}) == (24, 40)
    assert faixa({}, parte=1, total=2) == (28, 40)  # antes cada parte pedia a quantidade do episodio inteiro


def test_momentos_guardados_valem_para_video_mais_curto():
    """Diminuir a duracao nao pergunta de novo ao Claude; aumentar, sim (faltariam candidatos)."""
    from autoedit import momentos_v2 as mv

    ajustes = {"modelo": "sonnet", "limites": [12, 120], "por_hora": 20}
    guardado = {"momentos": [], "ajustes": dict(ajustes)}
    assert mv._ainda_vale(guardado, {**ajustes, "por_hora": 10}) is guardado
    assert mv._ainda_vale(guardado, ajustes) is guardado
    assert mv._ainda_vale(guardado, {**ajustes, "por_hora": 30}) is None
    assert mv._ainda_vale(guardado, {**ajustes, "modelo": "opus"}) is None
    antigo = {"momentos": [], "ajustes": {"modelo": "sonnet", "limites": [12, 120]}}  # da 1.20.0: eram ate 10
    assert mv._ainda_vale(antigo, {**ajustes, "por_hora": 10}) is antigo
    assert mv._ainda_vale(antigo, ajustes) is None and mv._ainda_vale(None, ajustes) is None


def test_duracao_escrita_no_perfil_pede_mais_momentos():
    from videos_longos import serie_melhores as sm

    assert sm.config_da_marcacao({}, {}, 10)["mm_min_por_hora"] == 6
    assert sm.config_da_marcacao({}, {"duracao_alvo_min": 120}, 10)["mm_min_por_hora"] == 12  # 2 h de video em 10 h
    assert sm.config_da_marcacao({"mm_min_por_hora": 2}, {"duracao_alvo_min": 20}, 10)["mm_min_por_hora"] == 2
    assert sm.config_da_marcacao({}, {"duracao_alvo_min": "x"}, 0)["mm_min_por_hora"] == 6


def _serie(horas_por_ep, por_hora=17, dur=40.0):
    """Momentos falsos espalhados: notas de 10 a 4 repetindo."""
    out = []
    for ep, horas in enumerate(horas_por_ep, 1):
        n = round(por_hora * horas)
        for k in range(n):
            a = 60.0 + k * (horas * 3600 - 120) / max(1, n)
            out.append({"id": f"ep{ep:02d}_{k + 1:02d}", "ep": ep, "inicio": a, "pico": a + 25, "fim": a + dur,
                        "nota": float(10 - (k * 5) % 7), "tipo": "fail", "clima": "epico", "titulo": f"{ep}.{k}",
                        "progresso": True, "reacao_forte": True, "por_que": "x"})  # fmt: skip
    return out


def test_serie_de_10_horas_chega_perto_de_uma_hora():
    """O pedido do dono: 44 min foi pouco para muitas horas. Com 10 h de jogo e material bom, da ~60 min."""
    from videos_longos import roteiro_melhores as rm

    conf = rm.config_roteiro({}, {})
    momentos = _serie([1.0] * 10)
    d = rm.duracao_alvo(momentos, 10, conf)
    assert d["alvo"] == 60 * 60 and d["partes_sugeridas"] == 1
    cand, _ = rm.pre_selecionar(momentos, d["alvo"], conf, {ep: 1.0 for ep in range(1, 11)})
    total = sum(m["fim"] - m["inicio"] for m in cand)
    assert total >= 1.5 * d["alvo"] * 0.95  # antes (5 por episodio x 40 s) nao passava de 33 min
    r = rm.pelo_studio(cand, d["alvo"], {}, {}, "S", conf)
    fica = sum(m["fim"] - m["inicio"] for m in cand if m["id"] in set(r["ordem"]))
    assert 50 * 60 <= fica <= 70 * 60 and rm.validador(cand, d["alvo"], conf)(r) == []


def test_material_morno_nao_estica_o_video():
    from videos_longos import roteiro_melhores as rm

    conf = rm.config_roteiro({}, {})
    momentos = [{**m, "nota": 8.0 if k % 10 == 0 else 5.0} for k, m in enumerate(_serie([1.0] * 10))]
    bons = sum(m["fim"] - m["inicio"] for m in momentos if m["nota"] >= 7)
    assert rm.duracao_alvo(momentos, 10, conf)["alvo"] == bons < 15 * 60


def test_episodio_grande_pode_ter_mais_momentos_que_o_pequeno():
    from collections import Counter

    from videos_longos import roteiro_melhores as rm

    conf = rm.config_roteiro({}, {})
    horas = {1: 4.0, 2: 1.0, 3: 1.0, 4: 1.0, 5: 1.0}
    cand, _ = rm.pre_selecionar(_serie(horas.values()), 48 * 60.0, conf, horas)
    por_ep = Counter(m["ep"] for m in cand)
    assert por_ep[1] > 2 * por_ep[2] and min(por_ep.values()) >= 5
    tempo = {ep: n * 40 for ep, n in por_ep.items()}
    assert tempo[1] <= 0.75 * 2 * 48 * 60  # 1,5x a parte justa dele (metade das horas)
    so5, _ = rm.pre_selecionar(_serie(horas.values()), 48 * 60.0, {**conf, "por_ep_max": 5}, horas)
    assert max(Counter(m["ep"] for m in so5).values()) == 5  # o numero que o dono escreveu vale


def test_momento_leve_e_so_o_fraco_sem_progresso():
    from videos_longos import roteiro_melhores as rm

    def m(k, nota, progresso):
        return {"id": f"ep01_{k:02d}", "ep": 1, "inicio": 100.0 * k, "fim": 100.0 * k + 40, "nota": nota,
                "progresso": progresso, "tipo": "fail", "clima": "epico", "titulo": str(k)}  # fmt: skip

    assert rm.leve(m(1, 7, False)) and not rm.leve(m(1, 9, False)) and not rm.leve(m(1, 7, True))
    assert [rm.maximo_de_leves(n) for n in (1, 4, 7, 8, 12)] == [1, 1, 1, 2, 3]
    bloco = [m(1, 9, True), m(2, 7, False), m(3, 7.5, False), m(4, 9.5, False), m(5, 8, True)]
    ids = rm._sem_leves_demais(bloco)
    assert ids == ["ep01_01", "ep01_03", "ep01_04", "ep01_05"]  # sai o leve de menor nota; a piada forte fica
    conf = rm.config_roteiro({}, {})
    cand = [m(k, 9 if k == 1 else 7, k == 1) for k in range(1, 6)]
    r = rm.pelo_studio(cand[:1], 40, {}, {}, "S", conf)
    r["ordem"] = [x["id"] for x in cand[:4]]
    r["blocos"][0]["abre_com"] = "ep01_01"
    assert any("3 momentos leves" in e for e in rm.validador(cand, 160, conf)(r))


def test_configuracao_aceita_a_duracao_nova_na_tela(monkeypatch):
    from interface_web import paginas
    from interface_web.acoes import Aviso

    gravou = {}
    monkeypatch.setattr(paginas, "salvar_config", gravou.update)
    for chave, valor in (("mm_min_por_hora", "6,5"), ("mm_piso_min", 90), ("mm_teto_parte", 300), ("mm_por_ep_max", 0)):
        paginas._salvar_melhores(chave, valor)
    assert gravou == {"mm_min_por_hora": 6.5, "mm_piso_min": 90, "mm_teto_parte": 300, "mm_por_ep_max": 0}
    with pytest.raises(Aviso):
        paginas._salvar_melhores("mm_min_por_hora", 20)
    paginas._salvar_melhores("mm_comparar_duracao", False)
    assert gravou["mm_comparar_duracao"] is False


def test_bloco_comprido_abre_no_primeiro_forte_e_conta_a_historia_em_ordem():
    """Antes o de maior nota abria sempre: num bloco de muitos momentos, a vitoria aparecia antes das tentativas."""
    from videos_longos import roteiro_melhores as rm

    notas = {1: [7.5, 8, 7, 9, 7.2, 10], 2: [7, 7.5, 7.2], 3: [9, 8, 9.5]}
    cand = [{"id": f"ep{ep:02d}_{k:02d}", "ep": ep, "inicio": 100.0 * k, "fim": 100.0 * k + 40, "pico": 100.0 * k + 30,
             "nota": float(n), "titulo": "x", "tipo": "fail", "clima": "epico", "progresso": True}
            for ep, ns in notas.items() for k, n in enumerate(ns, 1)]  # fmt: skip
    conf = rm.config_roteiro({"mm_video_inteiro": False}, {})
    r = rm.pelo_studio(cand, 12 * 40.0, {}, {}, "S", conf)
    por_id = {m["id"]: m for m in cand}
    blocos = dict(rm.blocos_da_ordem(r["ordem"], por_id))
    assert blocos[1] == ["ep01_02", "ep01_01", "ep01_03", "ep01_04", "ep01_05", "ep01_06"]  # abre no 1o de nota 8+
    assert blocos[2][0] == "ep02_02"  # sem nenhum forte: o melhor dele
    assert blocos[3] == ["ep03_01", "ep03_02", "ep03_03"] and rm.validador(cand, 12 * 40.0, conf)(r) == []


def test_nunca_estica_com_momento_morno():
    from videos_longos import roteiro_melhores as rm

    conf = rm.config_roteiro({"mm_video_inteiro": False}, {})
    cand = [{"id": f"ep01_{k:02d}", "ep": 1 + k // 6, "inicio": 100.0 * k, "fim": 100.0 * k + 40, "pico": 100.0 * k + 30,
             "nota": 8.0 if k % 2 else 6.0, "titulo": "x", "tipo": "fail", "clima": "epico", "progresso": True}
            for k in range(12)]  # fmt: skip
    r = rm.pelo_studio(cand, 480.0, {}, {}, "S", conf)
    por_id = {m["id"]: m for m in cand}
    assert len(r["ordem"]) == 6 and all(por_id[i]["nota"] >= 7 for i in r["ordem"])
    assert not [e for e in rm.validador(cand, 480.0, conf)(r) if "somam" in e]  # e o Claude nao e cobrado por mais
    texto = rm.pedido(cand, {1: "a", 2: "b"}, rm.duracao_alvo(cand, 10, conf), {}, "S", conf, [])
    assert "Nota abaixo de 7 só entra" in texto and "primeiro momento forte" in texto


# ------------------------------------------------------------------ titulo comprido e nome do arquivo
def test_titulo_comprido_nao_junta_dois_videos_no_mesmo_arquivo():
    from videos_longos import kit_serie as ks
    from videos_longos import render_melhores as r

    comprido = "CRASH BANDICOOT: " + "OS MOMENTOS MAIS INSANOS DA SÉRIE INTEIRA " * 3
    titulos = [ks.com_fim(comprido, fim) for fim in ("(Parte 1)", "(Parte 2)", "(versão curta)")]
    assert all(len(t) <= 100 for t in titulos) and len(set(titulos)) == 3
    nomes = [r.nome_do_arquivo(t) for t in [comprido[:100], *titulos]]
    assert len(set(nomes)) == 4 and all(len(n) <= 90 for n in nomes)  # ate a 1.20.0 a Parte 2 gravava por cima da 1
    assert nomes[2].endswith("(Parte 2)") and nomes[3].endswith("(versão curta)")
    assert r.nome_do_arquivo("Curto (Parte 2)") == "Curto (Parte 2)" and ks.com_fim("", "(Parte 1)") == ""


# ------------------------------------------------------------------ duas duracoes
def _roteiro_grande(n_eps=6, por_ep=10, horas=10.0):
    cands = [{"id": f"ep{e:02d}_{k:02d}", "ep": e, "inicio": 100.0 * k, "fim": 100.0 * k + 60, "pico": 100.0 * k + 45,
              "nota": float(7 + (3 * e + 5 * k) % 4), "titulo": f"{e}.{k}", "clima": "epico", "tipo": "fail",
              "progresso": True} for e in range(1, n_eps + 1) for k in range(1, por_ep + 1)]  # fmt: skip
    ordem = [m["id"] for m in cands]
    return {"versao": 1, "candidatos": cands, "ordem": ordem, "ordem_original": list(ordem), "titulo": "MEU TÍTULO",
            "titulo_en": "MY TITLE", "descricao": "d", "descricao_en": "de", "duracao_video": 3660,
            "blocos": [{"ep": e, "cartela": f"EP {e} · x", "capitulo": f"EP {e} · x", "clima_musica": "epico",
                        "abre_com": f"ep{e:02d}_01"} for e in range(1, n_eps + 1)],
            "efeitos": [{"id": i, "tipo": "zoom", "tempo": 40} for i in ordem[::5]], "climax": [ordem[-1]],
            "top10": [{"posicao": k, "id": i} for k, i in enumerate(ordem[:10], 1)],
            "duracao": {"alvo": 3600.0, "material_bom": 3600.0, "horas": horas, "texto": "x"}}  # fmt: skip


def test_versao_curta_fica_com_os_melhores_na_ordem():
    from videos_longos import duas_duracoes as dd
    from videos_longos import kit_serie as ks
    from videos_longos import roteiro_melhores as rm

    conf = rm.config_roteiro({}, {})
    rot = _roteiro_grande()
    curta = dd.versao_curta(rot, conf)
    por_id = {m["id"]: m for m in rot["candidatos"]}
    ids = curta["ordem"]
    soma = sum(rm._dur(por_id[i]) for i in ids)
    assert dd.alvo_da_curta(rot) == 20 * 60 and 18 * 60 <= soma <= 22 * 60  # 10 h x 2 min
    assert ids[0] == rot["ordem"][0] and ids[-1] == rot["ordem"][-1]  # mesmo comeco e mesmo fim no auge
    assert [ep for ep, _ in rm.blocos_da_ordem(ids, por_id)] == [1, 2, 3, 4, 5, 6]
    fora = [por_id[i]["nota"] for i in rot["ordem"] if i not in ids]
    dentro = [por_id[i]["nota"] for i in ids[1:-1]]
    assert max(fora) <= min(dentro)  # nenhum forte ficou de fora para um mais fraco entrar
    assert {e["id"] for e in curta["efeitos"]} <= set(ids) and len(curta["blocos"]) == 6
    assert all(b["abre_com"] == b_ids[0] for b, (_e, b_ids) in zip(curta["blocos"], rm.blocos_da_ordem(ids, por_id)))
    assert rot["ordem"] == [m["id"] for m in rot["candidatos"]]  # o roteiro do completo nao muda
    v = ks.videos(rot, {**conf, "top10": True}, "Jogo", {}, comparar=True)
    assert [x["id"] for x in v] == ["completo", "curta", "top10"] and v[1]["titulo"] == "MEU TÍTULO (versão curta)"
    assert [x["id"] for x in ks.videos(rot, {**conf, "top10": True}, "Jogo", {})] == ["completo", "top10"]


def test_nao_oferece_duas_duracoes_a_toa():
    from videos_longos import duas_duracoes as dd
    from videos_longos import roteiro_melhores as rm

    conf = rm.config_roteiro({}, {})
    assert dd.convem_comparar(_roteiro_grande(), conf, {}) == {"completa": "1h01", "curta": "20 min"}
    assert dd.convem_comparar(_roteiro_grande(n_eps=2), conf, {}) is None  # 20 min de material: as duas seriam iguais
    assert dd.convem_comparar(_roteiro_grande(), conf, {"mm_comparar_duracao": False}) is None  # ele ja escolheu
    com_alvo = rm.config_roteiro({}, {"duracao_alvo_min": 45})
    assert dd.convem_comparar(_roteiro_grande(), com_alvo, {}) is None  # a duracao escrita no perfil vale


@pytest.fixture
def duas_prontas(serie_na_tela):
    """A serie da tela com o completo, a curta e o Top 10 gerados (videos de mentira)."""
    from nucleo.comum import gravar_json
    from videos_longos import duas_duracoes as dd
    from videos_longos import render_melhores as r

    pasta = serie_na_tela
    rot = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    curta = ["ep01_00", "ep02_00", "ep03_00", "ep03_03"]
    shutil.rmtree(pasta / "episodio", ignore_errors=True)
    (pasta / "episodio").mkdir()
    videos = []
    for ident, rotulo, ids in (
        ("completo", "Completo", rot["ordem"]),
        (dd.CURTA, dd.ROTULO, curta),
        ("top10", "Top 10", curta),
    ):
        arq = pasta / "episodio" / f"{ident}.mp4"
        arq.write_bytes(b"x")
        srt = pasta / "episodio" / f"{ident}.pt.srt"
        srt.write_text("1", encoding="utf-8")
        videos.append({"id": ident, "rotulo": rotulo, "arquivo": str(arq), "titulo": f"T {ident}", "descricao": "d",
                       "duracao": 37.0 * len(ids), "eps": [1, 2, 3], "legendas": [str(srt)], "capitulos": [],
                       "momentos": [{"id": i, "ep": int(i[2:4])} for i in ids]})  # fmt: skip
    gravar_json(pasta / "melhores.json", {"videos": videos, "assinatura": r.assinatura_do_roteiro(rot), "avisos": []})
    yield pasta
    shutil.rmtree(pasta / "episodio", ignore_errors=True)
    (pasta / "melhores.json").unlink(missing_ok=True)


def test_escolher_a_curta_vira_o_completo(duas_prontas, monkeypatch):
    from interface_web import acoes
    from nucleo import comum, projetos
    from publicacao import rascunhos
    from videos_longos import aprendizado_serie, duas_duracoes

    pasta, p = duas_prontas, duas_prontas.name
    mudou = {}
    monkeypatch.setattr(duas_duracoes, "salvar_config", mudou.update)
    info = projetos.info_projeto(pasta)
    assert info["proximo_longo"] == "serie_escolher" and "escolha" in info["passo_longo"]
    r = acoes.executar("publicar_episodio", {"p": p})
    assert not r["ok"] and "duas durações" in r["aviso"]  # nao publica sem voce escolher
    versoes = acoes.executar("serie_duracoes", {"p": p})["versoes"]
    assert [(v["id"], v["momentos"]) for v in versoes] == [("completo", 9), ("curta", 4)]
    antes = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    assert acoes.executar("serie_escolher", {"p": p, "qual": "curta", "sempre": True})["ok"]
    assert mudou == {"mm_comparar_duracao": False, "mm_min_por_hora": 2, "mm_piso_min": 20}
    final = comum.ler_json(pasta / "melhores.json", {})
    assert [(v["id"], Path(v["arquivo"]).name) for v in final["videos"]] == [
        ("completo", "curta.mp4"),
        ("top10", "top10.mp4"),
    ]
    assert final["videos"][0]["titulo"] == "T" and final["videos"][0]["rotulo"] == "Completo"
    guardados = sorted(a.name for a in (pasta / "episodio" / "antigos").rglob("*") if a.is_file())
    assert guardados == ["completo.mp4", "completo.pt.srt"]  # nada e apagado
    rot = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    assert rot["ordem"] == ["ep01_00", "ep02_00", "ep03_00", "ep03_03"] and len(rot["blocos"]) == 3
    info = projetos.info_projeto(pasta)
    assert info["proximo_longo"] == "publicar"  # os videos combinam com o roteiro: e so publicar
    itens = rascunhos.rascunhos_da_serie(info)
    assert [i["rotulo"] for i in itens] == ["Completo", "Top 10"]
    aprendizado_serie.registrar(rot, "Jogo Y", {})  # quem saiu pela duracao nao conta como "o dono nao gostou"
    assert aprendizado_serie.ler()["series"]["Jogo Y"]["tirou"] == []
    d = acoes.executar("serie_mudar", {"p": p, "op": "desfazer"})["dados"]  # o Desfazer da revisao volta tudo
    assert len(d["momentos"]) == 9
    volta = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    assert {k: volta.get(k) for k in ("ordem", "ordem_original", "duracao", "blocos")} == {
        k: antes.get(k) for k in ("ordem", "ordem_original", "duracao", "blocos")}  # fmt: skip


def test_escolher_a_completa_guarda_a_curta(duas_prontas, monkeypatch):
    from interface_web import acoes
    from nucleo import comum, projetos
    from videos_longos import duas_duracoes

    pasta, p = duas_prontas, duas_prontas.name
    monkeypatch.setattr(duas_duracoes, "salvar_config", lambda _m: pytest.fail("sem 'sempre' nao muda o config"))
    antes = (pasta / "roteiro.json").read_text(encoding="utf-8")
    assert acoes.executar("serie_escolher", {"p": p, "qual": "completo"})["ok"]
    assert (pasta / "roteiro.json").read_text(encoding="utf-8") == antes
    final = comum.ler_json(pasta / "melhores.json", {})
    assert [v["id"] for v in final["videos"]] == ["completo", "top10"]
    assert projetos.info_projeto(pasta)["proximo_longo"] == "publicar"
    assert "aviso" in acoes.executar("serie_escolher", {"p": p, "qual": "curta"})  # ja escolheu
    assert "aviso" in acoes.executar("serie_duracoes", {"p": p})


def test_a_tela_pergunta_se_quer_as_duas(serie_na_tela, monkeypatch):
    from interface_web import automacao, serie
    from videos_longos import duas_duracoes

    rodou = []
    monkeypatch.setattr(serie, "rodar_script", lambda *a, **k: rodou.append(a) or type("T", (), {"id": "t1"})())
    monkeypatch.setattr(duas_duracoes, "PISO_MIN", 0.05)  # os momentos de mentira somam poucos minutos
    p = serie_na_tela.name
    r = serie.executar("serie_gerar", {"p": p, "mesmo_assim": True})
    assert not r["gerando"] and set(r["comparar"]) == {"completa", "curta"} and not rodou
    assert serie.executar("serie_gerar", {"p": p, "mesmo_assim": True, "comparar": True})["gerando"]
    assert "--comparar" in rodou[-1]
    assert serie.executar("serie_gerar", {"p": p, "mesmo_assim": True, "comparar": False})["gerando"]
    assert "--comparar" not in rodou[-1]
    # pela ponte nao tem a quem perguntar: so faz as duas se o pedido disser
    playlist = json.loads((serie_na_tela / "projeto.json").read_text(encoding="utf-8"))["pasta_playlist"]
    r = automacao.executar("melhores_momentos_serie", {"pasta": playlist, "serie": "Jogo Y", "fazer": "gerar",
                                                       "mesmo_assim": True})  # fmt: skip
    assert r["ok"] and "--comparar" not in rodou[-1]
    r = automacao.executar("melhores_momentos_serie", {"pasta": playlist, "serie": "Jogo Y", "fazer": "gerar",
                                                       "mesmo_assim": True, "comparar": True})  # fmt: skip
    assert r["ok"] and "--comparar" in rodou[-1] and "escolher" in r["texto"]


def test_todo_guia_com_botao_existe_e_vai_no_instalador(monkeypatch):
    """O botao "Guia: PUBLICAR" procurava um arquivo que nao existe (nome errado)."""
    from interface_web import acoes, paginas

    raiz = Path(__file__).resolve().parent.parent
    botoes = set(re.findall(r'b\("guia:(\w+)"', (raiz / "app/interface_web/web/telas.js").read_text(encoding="utf-8")))
    assert {"como_usar", "publicar", "diretrizes", "obs"} <= botoes <= set(paginas.GUIAS)
    pacote = (raiz / "build" / "montar_app.ps1").read_text(encoding="utf-8")
    abertos = []
    monkeypatch.setattr(acoes, "abrir", lambda p: abertos.append(Path(p).name) or True)
    for qual, nome in paginas.GUIAS.items():
        paginas.acao_config("config_guia", {"qual": qual})
        assert abertos[-1] == nome and f"\\{nome}" in pacote.replace('raiz "', 'raiz "\\'), nome
