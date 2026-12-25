# O CORRETOR do modo automatico (1.30.0). Primeiro as contas (problemas.py): um video estragado de proposito para cada linha da
# tabela da secao 6.2 do plano, e videos bons que tem que passar sem conserto. Depois os arquivos (corretor.py): consertar uma
# vez so, voltar quando piora, e nunca tocar no que e do dono. O render e o Claude aqui sao de mentira.
import copy
import os
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from autoedit import bordas
from automatico import corretor, diario, passos, problemas
from nucleo.comum import gravar_json, ler_json, ler_tempo
from shorts import plano_visual

CFG = {}


# ------------------------------------------------------------------ uma live de mentira
class Mat:
    """O que o problemas.py usa do shorts/material.Material."""

    def __init__(self, palavras, eventos=(), fim=600.0):
        self.palavras = sorted(palavras)
        self.comecos = [w[0] for w in self.palavras]
        self.eventos, self.fim = sorted(eventos, key=lambda e: e["inicio"]), fim
        self.pausas = bordas.Pausas([w[:2] for w in self.palavras])

    def palavras_em(self, a, b):
        return [w for w in self.palavras if a <= (w[0] + w[1]) / 2 <= b]


def _fala(a, b, passo=0.5):
    """Palavras de 0,3 s, com uma pausa boa entre uma e outra."""
    out, t = [], a
    while t + 0.3 <= b:
        out.append((round(t, 2), round(t + 0.3, 2), "palavra"))
        t += passo
    return out


def _risada(a, b):
    return {"tipo": "risada", "inicio": a, "fim": b, "forca": 1}


def _corte(ini, fim, virada, **mais):
    return {
        "inicio": str(ini),
        "fim": str(fim),
        "virada": str(virada),
        "titulo": "Caiu do nada",
        "prova": "caiu do nada",
        **mais,
    }


def _m(ini, fim, **mais):
    plano = {"enquadramento": {"usado": "reacao"}, "efeitos": [], "texto_tela": {"texto": "", "ligado": False}}
    return {"ini": ini, "fim": fim, "internos": [], "abertura": None, "D": 0.0, "congela": [], "velocidade": 1.0,
            "total_final": fim - ini, "plano": plano, **mais}  # fmt: skip


def _conserta(corte, m, lista, mat, camera=True):
    return problemas.consertar_short(corte, m, lista, mat, CFG, camera)


def _olho(tipo, tempo=1.0, certeza="alta"):
    return problemas.problema(tempo, tipo, certeza, "porque sim", "olho")


# ------------------------------------------------------------------ um estragado para cada linha da tabela
def test_comeco_lento_e_achado_e_avanca():
    mat = Mat(_fala(110, 135), [_risada(128, 130)])
    corte, m = _corte(104, 134, 127), _m(104.0, 134.0)
    lista = problemas.do_short(corte, m, mat)
    assert [p["tipo"] for p in lista] == ["comeco_lento"]
    r = _conserta(corte, m, lista, mat)
    a = ler_tempo(r["corte"]["inicio"])
    assert r["acao"] == "gerar" and 109 <= a <= 110 and ler_tempo(r["corte"]["fim"]) == 134
    assert problemas.do_short(r["corte"], _m(a, 134.0), mat) == []


def test_fim_cedo_deixa_a_risada_terminar():
    mat = Mat(_fala(100, 129), [_risada(128, 131)])
    corte, m = _corte(100, 129, 127), _m(100.0, 129.0)
    lista = problemas.do_short(corte, m, mat)
    assert [p["tipo"] for p in lista] == ["fim_cedo"]
    r = _conserta(corte, m, lista, mat)
    b = ler_tempo(r["corte"]["fim"])
    assert 131 <= b <= 132 and problemas.do_short(r["corte"], _m(100.0, b), mat) == []


def test_fim_arrastado_encurta_sem_passar_da_virada():
    mat = Mat(_fala(100, 125))
    corte, m = _corte(100, 130, 120), _m(100.0, 130.0)
    lista = problemas.do_short(corte, m, mat)
    assert [p["tipo"] for p in lista] == ["fim_arrastado"]
    r = _conserta(corte, m, lista, mat)
    b = ler_tempo(r["corte"]["fim"])
    assert 127 <= b < 130 and problemas.do_short(r["corte"], _m(100.0, b), mat) == []


def test_falta_contexto_comeca_antes_ou_descarta():
    mat = Mat([*_fala(80, 92, 0.4), *_fala(93, 99, 0.4), *_fala(100, 125, 0.4)])
    corte = _corte(100, 125, 118)
    r = _conserta(corte, _m(100.0, 125.0), [_olho("falta_contexto")], mat)
    a = ler_tempo(r["corte"]["inicio"])
    assert r["acao"] == "gerar" and 88 <= a <= 98 and mat.pausas.dentro(a)
    longo = _conserta(_corte(100, 170, 118), _m(100.0, 170.0), [_olho("falta_contexto")], mat)
    assert longo["acao"] == "descartar" and "1 minuto" in longo["feitos"][0]
    talvez = _conserta(_corte(100, 170, 118), _m(100.0, 170.0), [_olho("falta_contexto", certeza="media")], mat)
    assert talvez["acao"] == "nada"  # sem certeza, nada e descartado


def test_palavra_cortada_vai_para_a_pausa():
    from publicacao.conferencia import corta

    mat = Mat(_fala(90, 140))
    corte, m = _corte(100.15, 125.15, 118), _m(100.15, 125.15)
    pares = [w[:2] for w in mat.palavras]
    lista = problemas.das_emendas(pares, [(100.15, 0), (125.15, 25)], corta)
    assert [p["tipo"] for p in lista] == ["palavra_cortada"] * 2
    r = _conserta(corte, m, lista, mat)
    pontas = [(ler_tempo(r["corte"][k]), 0) for k in ("inicio", "fim")]
    assert problemas.das_emendas(pares, pontas, corta) == []


def test_efeito_sobrando_desliga_so_ele():
    efeitos = [{"id": "zoom-110.00", "nome": "Zoom", "ligado": True, "tempo": 110.0},
               {"id": "risada-120.00", "nome": "Risada", "ligado": True, "tempo": 120.0}]  # fmt: skip
    m = _m(100.0, 125.0)
    m["plano"]["efeitos"] = efeitos
    r = _conserta(_corte(100, 125, 118), m, [_olho("efeito_sobrando", 19.5)], Mat(_fala(100, 125)))
    assert r["corte"]["efeitos_desligados"] == ["risada-120.00"] and r["acao"] == "gerar"


def test_efeito_desligado_sai_mesmo_do_plano():
    corte = _corte(100, 130, 118, prova="palavra palavra palavra")
    sinais = {
        "palavras": _fala(100, 130),
        "eventos": [_risada(118.5, 121)],
        "camera": [0, 0, 0.2, 0.2],
    }
    m = {"n": 1, "ini": 100.0, "fim": 130.0, "dur": 30.0, "internos": [], "projeto": "x"}
    from nucleo.comum import carregar_config

    antes = plano_visual.montar(corte, m, sinais, carregar_config())["efeitos"]
    assert antes, "este corte precisa ter um efeito proposto"
    depois = plano_visual.montar({**corte, "efeitos_desligados": [antes[0]["id"]]}, m, sinais, carregar_config())[
        "efeitos"
    ]
    assert not depois[0]["ligado"]


def test_rosto_cortado_troca_o_enquadramento():
    mat, corte = Mat(_fala(100, 125)), _corte(100, 125, 118)
    assert (
        _conserta(corte, _m(100.0, 125.0), [_olho("rosto_ou_acao_cortados")], mat)["corte"]["enquadramento"] == "jogo"
    )
    so_jogo = _m(100.0, 125.0)
    so_jogo["plano"]["enquadramento"]["usado"] = "jogo"
    assert _conserta(corte, so_jogo, [_olho("rosto_ou_acao_cortados")], mat)["corte"]["enquadramento"] == "reacao"
    assert _conserta(corte, so_jogo, [_olho("rosto_ou_acao_cortados")], mat, camera=False)["acao"] == "nada"


@pytest.mark.parametrize("tipo", problemas.DO_TEXTO)
def test_texto_errado_so_mexe_no_texto(tipo):
    corte = _corte(100, 125, 118)
    r = _conserta(corte, _m(100.0, 125.0), [_olho(tipo)], Mat(_fala(100, 125)))
    assert r["texto"] and r["acao"] == "gerar" and r["corte"] == corte


@pytest.mark.parametrize("ident,tipo", [("volume", "volume"), ("preto", "preto"), ("sincronia", "som_fora")])
def test_defeito_do_arquivo_gera_de_novo(ident, tipo):
    achado = {"id": ident, "gravidade": "bloqueia", "texto": "ruim", "trechos": [{"inicio": 3.0, "fim": 4.0}]}
    lista = problemas.das_medidas([achado, {**achado, "gravidade": "avisa"}])
    assert [p["tipo"] for p in lista] == [tipo]
    corte = _corte(100, 125, 118)
    r = _conserta(corte, _m(100.0, 125.0), lista, Mat(_fala(100, 125)))
    assert r["acao"] == "gerar" and r["corte"] == corte


def test_sem_graca_so_descarta_com_certeza_alta():
    mat, corte, m = Mat(_fala(100, 125)), _corte(100, 125, 118), _m(100.0, 125.0)
    assert _conserta(corte, m, [_olho("sem_graca")], mat)["acao"] == "descartar"
    assert _conserta(corte, m, [_olho("sem_graca", certeza="media")], mat)["acao"] == "nada"


def test_trecho_parado_do_episodio_sai():
    palavras = [w[:2] for w in [*_fala(0, 100), *_fala(140, 300)]]
    mapa = [[0.0, 50.0, 0.0, 1.0], [50.0, 200.0, 60.0, 1.0]]
    achados = problemas.trechos_parados(mapa, palavras, [], [])
    assert len(achados) == 1
    a, b, v = achados[0]
    assert 99 <= a <= 101 and b == 140 and v == pytest.approx(50 + a - 60)
    r = problemas.consertar_episodio(problemas.do_episodio(achados), mapa, palavras)
    assert r["mudancas"] == [("tirar", pytest.approx(a + 1, abs=0.1), 139.0)]
    # acao no jogo ou uma risada no meio: nao esta parado
    assert problemas.trechos_parados(mapa, palavras, [_risada(118, 122)], []) == []
    assert problemas.trechos_parados(mapa, palavras, [], [(110, 130)]) == []
    # so o olho achou, a conta nao concorda: fica
    assert problemas.consertar_episodio([_olho("trecho_parado", 30)], mapa, palavras)["mudancas"] == []


def test_trechos_parados_aguenta_live_de_9_horas():
    import time

    palavras = [(t * 1.0, t + 0.3) for t in range(32400)]
    mapa = [[k * 10.0, 10.0, k * 10.0, 1.0] for k in range(3240)]
    inicio = time.perf_counter()
    assert problemas.trechos_parados(mapa, palavras, [], []) == []
    assert time.perf_counter() - inicio < 1.5


def test_so_refaz_o_pedaco_com_defeito():
    partes = [[0, 300], [400, 300], [900, 300], [2000, 300], [3000, 300]]  # 10 s cada um a 30 fps
    assert problemas.pedacos_com([25.0], partes, 30) == {2, 3, 4}
    assert problemas.pedacos_com([0.0], partes, 30) == {1, 2} and problemas.pedacos_com([999], partes, 30) == {4, 5}


# ------------------------------------------------------------------ os videos bons passam
def test_videos_bons_passam_sem_conserto():
    """As contas em 200 Shorts como o proprio Studio corta (bordas_do_corte): no maximo 1 alarme em cada 10. Sao falas e
    risadas sorteadas: prova que a conta nao implica com o corte do Studio, nao que o Claude nao vai errar."""
    from shorts import bordas_do_corte

    sorte, alarmes = random.Random(7), []
    for k in range(200):
        palavras, t = [], 60.0
        while t < 200:
            dura = sorte.uniform(0.15, 0.5)
            palavras.append((round(t, 2), round(t + dura, 2), "palavra"))
            t += dura + (sorte.uniform(0.02, 0.2) if sorte.random() < 0.8 else sorte.uniform(0.4, 3.0))
        virada = sorte.uniform(110, 130)
        eventos = [_risada(virada + sorte.uniform(0, 2), virada + sorte.uniform(3, 6))] if sorte.random() < 0.7 else []
        mat = Mat(palavras, eventos)
        a, b = bordas_do_corte.ajustar(virada - sorte.uniform(5, 30), virada + sorte.uniform(1, 6), virada, mat, CFG)
        if achou := problemas.do_short(_corte(a, b, virada), _m(a, b), mat):
            alarmes.append((k, achou))
    assert len(alarmes) <= 20, alarmes[:5]


# ------------------------------------------------------------------ a resposta do olho de editor
def test_resposta_do_olho_e_conferida():
    videos = [{"id": "1", "duracao": 30.0}]
    confere = problemas.validar(videos, problemas.DO_SHORT)
    certo = {"id": "1", "da_para_entender": True, "tem_graca_ou_tensao": True, "problemas": [
        {"tempo": 3, "tipo": "comeco_lento", "certeza": "alta", "por_que": "x"}]}  # fmt: skip
    assert confere({"videos": [certo]}) == []
    for errado in ([], {}, {"videos": []}, {"videos": [{**certo, "id": "2"}]}, {"videos": [{**certo, "da_para_entender": "sim"}]},
                   {"videos": [{**certo, "problemas": [{**certo["problemas"][0], "tipo": "apague_tudo"}]}]},
                   {"videos": [{**certo, "problemas": [{**certo["problemas"][0], "tempo": 99}]}]},
                   {"videos": [{**certo, "problemas": ["x"]}]}, {"videos": [{**certo, "problemas": None}]}):  # fmt: skip
        assert confere(errado), errado


def test_sem_graca_precisa_das_duas_respostas_de_acordo():
    um = {"id": "1", "da_para_entender": True, "tem_graca_ou_tensao": True,
          "problemas": [{"tempo": 1, "tipo": "sem_graca", "certeza": "alta"}, {"tempo": 1, "tipo": "falta_contexto", "certeza": "alta"}]}  # fmt: skip
    assert [p["certeza"] for p in problemas.do_olho({"videos": [um]})["1"]] == ["baixa", "baixa"]


def test_quem_confere_nao_ve_nota_nem_motivo():
    texto = problemas.pedido(
        [{"id": "1", "duracao": 20.0, "fala": "0.0  oi", "texto_tela": ""}], problemas.DO_SHORT, ["video 1.jpg"]
    )
    baixo = texto.lower()
    assert "nota" not in baixo and "motivo" not in baixo and "não" in baixo and "video 1.jpg" in texto


# ------------------------------------------------------------------ os arquivos: uma rodada, e a melhor versao fica
@pytest.fixture
def live(tmp_path, monkeypatch):
    """Um projeto com um Short pronto, o render de mentira e o olho respondendo o que o teste mandar."""
    monkeypatch.setattr(passos, "PASTA_SHORTS", tmp_path)
    p = tmp_path / "live"
    for d in ("prontos", "legendas", "edicao_shorts"):
        (p / d).mkdir(parents=True)
    corte = _corte(100, 125, 118)
    gravar_json(p / "projeto.json", {"video": str(tmp_path / "x.mp4"), "duracao": 600})
    gravar_json(p / "cortes.json", {"versao": 4, "cortes": [corte], "escolhido": True})
    gravar_json(p / "legendas" / "01_original.json", {"n": 1, "vez": "antes"})
    gravar_json(
        p / "prontos" / "publicacao.json", {"shorts": [{"n": 1, "arquivo": "01 - Caiu do nada.mp4", "vez": "antes"}]}
    )
    video = p / "prontos" / "01 - Caiu do nada.mp4"
    video.write_bytes(b"antes")
    os.utime(video, (1_700_000_000, 1_700_000_000))
    mundo = SimpleNamespace(
        p=p, video=video, corte=corte, respostas=[], gerou=[], falhar=False, item={"projeto": "live", "id": "a"}
    )

    def rascunhos(_item):
        from shorts.cortes import descartado, ler_cortes

        fora = descartado(ler_cortes(p)["cortes"][0]) or not video.exists()
        return [] if fora else [{"n": 1, "video": str(video), "titulo": "Caiu do nada", "projeto": "live"}]

    def gerar(modulo, *a, **k):
        mundo.gerou.append((modulo, a[1:]))
        if not mundo.falhar:
            video.write_bytes(f"versao {len(mundo.gerou)}".encode())
            gravar_json(p / "legendas" / "01_original.json", {"n": 1, "vez": "depois"})
            gravar_json(
                p / "prontos" / "publicacao.json", {"shorts": [{"n": 1, "arquivo": video.name, "vez": "depois"}]}
            )
        return SimpleNamespace(fim=0)

    monkeypatch.setattr(corretor, "_medir_corte", lambda p, n, c, cfg: _m(ler_tempo(c["inicio"]), ler_tempo(c["fim"])))
    monkeypatch.setattr(passos, "rascunhos_shorts", rascunhos)
    monkeypatch.setattr(passos, "rodar_modulo", gerar)
    monkeypatch.setattr(corretor, "_material", lambda *a: {"problemas": [], "duracao": 25.0, "fala": "0.0  oi", "texto_tela": "",
                                                           "quadros": [(1.0, "")]})  # fmt: skip
    monkeypatch.setattr("qualidade.medidas.folha_de_quadros", lambda v, q, destino: destino)
    monkeypatch.setattr(
        "nucleo.limpeza.mandar_para_lixeira", lambda c: [__import__("shutil").rmtree(x) for x in c] or True
    )

    def pedir(texto, validar, *a, **k):
        r = mundo.respostas.pop(0)
        assert validar(r) == []
        return r

    mundo.pedir = pedir
    return mundo


def _resposta(*lista, graca=True):
    return {"videos": [{"id": "1", "da_para_entender": True, "tem_graca_ou_tensao": graca,
                        "problemas": [{"tempo": 1, "tipo": t, "certeza": c, "por_que": "x"} for t, c in lista]}]}  # fmt: skip


def _estado(mundo):
    return corretor.estado(mundo.p)["short:1"]


def _corte_agora(mundo):
    return ler_json(mundo.p / "cortes.json", {})["cortes"][0]


def test_video_bom_nao_e_tocado(live):
    live.respostas = [_resposta(("fim_cedo", "baixa"))]
    corretor.olhar_agora(live.item, "short", pedir=live.pedir)
    assert (
        _estado(live)["fase"] == "bom"
        and not corretor.por_consertar(live.item, "short")
        and not corretor.por_olhar(live.item, "short")
    )
    assert live.video.read_bytes() == b"antes" and live.gerou == []


def test_conserto_que_melhora_fica(live):
    live.respostas = [_resposta(("rosto_ou_acao_cortados", "alta")), _resposta()]
    corretor.olhar_agora(live.item, "short", pedir=live.pedir)
    corretor.consertar(live.item, "short")
    assert live.gerou == [("shorts.gerar_shorts", ("--so", 1, "--do-zero"))]
    assert not corretor.por_consertar(live.item, "short") and corretor.por_comparar(live.item, "short") == ["short:1"]
    corretor.comparar_agora(live.item, "short", pedir=live.pedir)
    assert _estado(live)["resultado"] == "consertado" and live.video.read_bytes() == b"versao 1"
    assert not (live.p / "corretor" / "01").exists()
    # uma rodada so: nada mais a fazer
    assert not corretor.por_olhar(live.item, "short") and not corretor.por_consertar(live.item, "short")


@pytest.mark.parametrize(
    "segunda", [[("rosto_ou_acao_cortados", "alta")], [("rosto_ou_acao_cortados", "alta"), ("fim_cedo", "alta")]]
)
def test_conserto_que_nao_melhora_volta_inteiro(live, segunda):
    live.respostas = [_resposta(("rosto_ou_acao_cortados", "alta")), _resposta(*segunda)]
    corretor.olhar_agora(live.item, "short", pedir=live.pedir)
    corretor.consertar(live.item, "short")
    corretor.por_consertar(live.item, "short")
    assert _corte_agora(live) != live.corte
    corretor.comparar_agora(live.item, "short", pedir=live.pedir)
    assert _estado(live)["resultado"] == "ficou a versão anterior"
    assert live.video.read_bytes() == b"antes" and _corte_agora(live) == live.corte
    assert ler_json(live.p / "legendas" / "01_original.json", {})["vez"] == "antes"
    assert ler_json(live.p / "prontos" / "publicacao.json", {})["shorts"][0]["vez"] == "antes"
    assert "Voltei para a versão anterior" in diario.ler()[0]["texto"]


def test_render_que_falha_tenta_mais_uma_vez_e_volta(live):
    live.respostas, live.falhar = [_resposta(("rosto_ou_acao_cortados", "alta"))], True
    corretor.olhar_agora(live.item, "short", pedir=live.pedir)
    assert corretor.consertar(live.item, "short")
    live.item["passos"] = {"consertar_shorts": {"tentativas": 1}}
    assert corretor.consertar(live.item, "short")
    live.item["passos"]["consertar_shorts"]["tentativas"] = 2
    assert corretor.consertar(live.item, "short") is None
    assert len(live.gerou) == 2 and live.video.read_bytes() == b"antes" and _corte_agora(live) == live.corte
    assert not corretor.por_consertar(live.item, "short")


def test_sem_graca_vira_descartado_e_da_para_desfazer(live):
    live.respostas = [_resposta(("sem_graca", "alta"), graca=False)]
    corretor.olhar_agora(live.item, "short", pedir=live.pedir)
    assert corretor.consertar(live.item, "short") is None
    assert _corte_agora(live)["descartado"] and live.video.exists() and live.item["descartados"] == ["short:1"]
    assert not corretor.por_consertar(live.item, "short") and not corretor.por_comparar(live.item, "short")


def test_o_que_o_dono_mexeu_nunca_e_tocado(live):
    gravar_json(live.p / "legendas" / "01_editada.json", {"palavras": []})
    corretor.olhar_agora(live.item, "short", pedir=live.pedir)  # nem pergunta ao Claude
    assert _estado(live)["do_dono"] and not corretor.por_consertar(live.item, "short")


def test_dono_mexe_no_meio_do_conserto(live):
    live.respostas = [_resposta(("rosto_ou_acao_cortados", "alta")), _resposta(("rosto_ou_acao_cortados", "alta"))]
    corretor.olhar_agora(live.item, "short", pedir=live.pedir)
    corretor.consertar(live.item, "short")
    corretor.por_consertar(live.item, "short")
    dele = {**copy.deepcopy(live.corte), "fim": "130", "titulo": "Do dono"}
    gravar_json(live.p / "cortes.json", {"versao": 4, "cortes": [dele]})
    corretor.comparar_agora(live.item, "short", pedir=live.pedir)
    assert _corte_agora(live)["titulo"] == "Do dono" and _estado(live)["resultado"] == "você mexeu"


def test_texto_novo_entra_no_lugar(live):
    live.respostas = [_resposta(("texto_entrega_o_final", "alta")), {"texto": "ele tinha um plano"}]
    corretor.olhar_agora(live.item, "short", pedir=live.pedir)
    corretor.consertar(live.item, "short")
    assert _corte_agora(live)["texto_tela"] == "ele tinha um plano"


def test_limite_do_claude_nao_perde_nada(live):
    from nucleo.claude_local import ErroLimite

    def sem_limite(*a, **k):
        raise ErroLimite("limite de uso do seu plano do Claude acabou")

    with pytest.raises(ErroLimite):
        corretor.olhar_agora(live.item, "short", pedir=sem_limite)
    assert len(corretor.por_olhar(live.item, "short")) == 1 and corretor.estado(live.p) == {}


def test_titulo_escolhido_uma_vez(live, monkeypatch):
    from publicacao import embalagem

    monkeypatch.setattr(
        passos, "rascunhos_longos", lambda i: [{"projeto": "live", "titulo": "x", "episodio": {"id": "ep"}}]
    )
    monkeypatch.setattr(
        embalagem, "guardada", lambda p, i: {"titulos": [{"titulo": "A"}, {"titulo": "B"}], "resumo": "r"}
    )
    corretor.escolher_titulo_agora(live.item, pedir=lambda t, v, *a: {"titulo": 1})
    assert live.item["escolhas"]["ep"]["titulo"] == 1 and corretor.sem_titulo_escolhido(live.item) == []
    assert problemas.erros_do_titulo({"titulo": 5}, 2) and problemas.erros_do_titulo({"titulo": True}, 2)


# ------------------------------------------------------------------ ligado ao motor
def test_desligado_nao_muda_a_ordem_dos_passos(monkeypatch, tmp_path):
    from automatico import motor

    m = motor.Motor()
    item = {"tipo": "live", "episodio": True}
    m.corretor = False
    antes = [p.nome for p in m._passos(item)]
    assert not [
        n for n in antes if n.startswith(("olhar_", "consertar_", "comparar_", "medir_", "remedir_", "escolher_titulo"))
    ]
    m.corretor = True
    depois = [p.nome for p in m._passos(item)]
    assert [n for n in depois if n in antes] == antes and depois.index("conferir_shorts") + 1 == depois.index(
        "olhar_shorts"
    )
    assert depois.index("comparar_episodio") < depois.index("textos")
    assert Path(motor.__file__).exists() and all(p.desistir for p in motor.DA_GRAVACAO if p.nome not in antes)


# ------------------------------------------------------------------ o que o revisor de fora achou na 1.30.0
RUIM, BOM = [("rosto_ou_acao_cortados", "alta")], []


def _ate_comparar(live, *respostas):
    live.respostas = [_resposta(*RUIM), *(_resposta(*r) for r in respostas)]
    corretor.olhar_agora(live.item, "short", pedir=live.pedir)
    corretor.consertar(live.item, "short")
    corretor.por_consertar(live.item, "short")


def _prender(monkeypatch):
    """O Windows segurando o video: a troca do .mp4 falha."""
    real, preso = corretor.trocar_arquivo, {"sim": True}

    def trocar(novo, arq):
        if arq.suffix == ".mp4" and preso["sim"]:
            novo.unlink(missing_ok=True)
            raise PermissionError("em uso")
        return real(novo, arq)

    monkeypatch.setattr(corretor, "trocar_arquivo", trocar)
    return preso


def test_video_aberto_no_player_volta_depois_sem_gastar_claude(live, monkeypatch):
    preso = _prender(monkeypatch)
    _ate_comparar(live, RUIM)
    corretor.comparar_agora(live.item, "short", pedir=live.pedir)
    assert _estado(live)["fase"] == "voltando" and not corretor.por_comparar(live.item, "short")
    assert "aberto em outro programa" in " ".join(d["texto"] for d in diario.ler()[:2])
    corretor.desistir(live.item, "short")  # nem isto da erro
    corretor.terminar_voltas(live.item)
    preso["sim"] = False
    corretor.terminar_voltas(live.item)
    assert _estado(live)["resultado"] == "ficou a versão anterior"
    assert live.video.read_bytes() == b"antes" and _corte_agora(live) == live.corte


def test_queda_no_meio_da_volta_so_termina_a_volta(live, monkeypatch):
    _ate_comparar(live, RUIM)
    monkeypatch.setattr(corretor, "terminar_volta", lambda *a: "")  # caiu logo depois de gravar a fase
    corretor.comparar_agora(live.item, "short", pedir=live.pedir)
    monkeypatch.undo()
    corretor._por_no_lugar(live.p / "corretor" / "01" / live.video.name, live.video)  # o video ja tinha voltado
    assert (
        corretor.voltar(live.p, "short:1") and _corte_agora(live) == live.corte and live.video.read_bytes() == b"antes"
    )


def test_parar_no_meio_nao_conta_como_falha(live):
    live.falhar, live.respostas = True, [_resposta(*RUIM)]
    corretor.olhar_agora(live.item, "short", pedir=live.pedir)
    for _ in range(5):  # o dono precisou da vez cinco vezes
        assert corretor.consertar(live.item, "short")


def test_menos_pontos_mas_impede_publicar_volta(live):
    corretor._guardar(
        live.p, "short:1", {"fase": "consertar", "titulo": "x", "problemas": [_olho("rosto_ou_acao_cortados")] * 4}
    )
    corretor.consertar(live.item, "short")
    corretor.por_consertar(live.item, "short")
    corretor._decidir(
        live.item, live.p, "short:1", [problemas.problema(1, "volume", "alta", "x", "medida")]
    )  # 10 pontos contra 12
    assert _estado(live)["resultado"] == "ficou a versão anterior" and live.video.read_bytes() == b"antes"


def test_publicar_no_meio_do_conserto(live):
    live.falhar, live.respostas = True, [_resposta(*RUIM)]
    corretor.olhar_agora(live.item, "short", pedir=live.pedir)
    corretor.consertar(live.item, "short")
    parou = []
    assert corretor.antes_de_publicar(live.p, "short:1", lambda: parou.append(1)) == "" and parou
    assert _estado(live)["resultado"] == "publicado" and _corte_agora(live) == live.corte
    corretor._guardar(live.p, "short:1", {**_estado(live), "fase": "comparar"})
    assert "Espere" in corretor.antes_de_publicar(live.p, "short:1", list)
    assert corretor.antes_de_publicar(live.p, "short:9", list) == ""


def test_descartado_pelo_corretor_volta(live):
    test_sem_graca_vira_descartado_e_da_para_desfazer(live)
    assert corretor.descartados(live.item) == [("short:1", "Caiu do nada")]
    corretor.trazer_de_volta(live.p, "short:1")
    assert not _corte_agora(live).get("descartado") and not corretor.por_olhar(live.item, "short")


def _motor(live, monkeypatch, **mais):
    from automatico import motor

    monkeypatch.setattr(motor, "PASTA_SHORTS", live.p.parent)
    monkeypatch.setattr(motor, "salvar_config", lambda d: None)  # nunca o config.json de verdade
    m = motor.Motor()
    m.dados["itens"], m.corretor, m.ligado = [], True, True
    m.dados["claude"], m.dados["pausado"] = {}, False
    return m, m._novo("live", "live", episodio=False, **mais)


def test_prontos_so_esconde_o_que_pode_mudar(live, monkeypatch):
    m, item = _motor(live, monkeypatch)
    assert m.corrigindo(item, "short:1")  # ainda vai olhar
    m._claude_parou("login")
    assert not m.corrigindo(item, "short:1")
    m.dados["claude"], m.dados["pausado"] = {}, True
    assert not m.corrigindo(item, "short:1")
    m.dados["pausado"], m.ligado = False, False
    assert not m.corrigindo(item, "short:1")
    corretor._guardar(live.p, "short:1", {"fase": "comparar"})
    assert m.corrigindo(item, "short:1")


def test_desligar_a_chave_devolve_a_versao_de_antes(live, monkeypatch):
    _ate_comparar(live)
    m, item = _motor(live, monkeypatch)
    m.ligar_corretor(False)
    assert (
        _corte_agora(live) == live.corte and live.video.read_bytes() == b"antes" and _estado(live)["fase"] == "pronto"
    )
    m.ligar_corretor(False)  # de novo: nada a fazer


def test_ligar_nao_mexe_no_que_ja_estava_pronto(live, monkeypatch):
    m, item = _motor(live, monkeypatch, situacao="pronto")
    m.ligar_corretor(True)
    assert not corretor.por_olhar(item, "short")
    m.ligar_corretor(False)


def test_desistir_que_quebra_nao_para_a_fila(live, monkeypatch):
    from automatico import motor

    m, item = _motor(live, monkeypatch)

    def quebra(item):
        raise PermissionError("em uso")

    passo = motor.Passo("olhar_shorts", "x", "shorts", (), None, None, desistir=quebra)
    m._erro(item, passo, "a")
    m._erro(item, passo, "b")
    assert item["passos"]["olhar_shorts"]["situacao"] == "feito"


def test_conferido_da_versao_velha_nao_pede_o_dono(live, monkeypatch):
    from publicacao import conferencia, medir_video

    velho = passos.chave_do_video(live.video)
    item = {
        "projeto": "live",
        "conferidos": {velho: {"arquivo": live.video.name, "motivos": ["x"], "caminho": str(live.video)}},
    }
    live.video.write_bytes(b"consertado")
    monkeypatch.setattr(medir_video, "guardado", lambda v: {"medida": {}})
    monkeypatch.setattr(conferencia, "conferir", lambda it, cfg: {"itens": [], "pede_motivo": False})
    passos.conferir(item, passos.rascunhos_shorts(item))
    assert [c["motivos"] for c in item["conferidos"].values()] == [[]]


@pytest.fixture
def dois(tmp_path, monkeypatch):
    """Uma live em dois episodios, com o video de cada um."""
    from videos_longos.episodios import pasta_saida

    monkeypatch.setattr(passos, "PASTA_SHORTS", tmp_path)
    p = tmp_path / "live"
    p.mkdir()
    gravar_json(p / "projeto.json", {"video": "x", "duracao": 7200})
    gravar_json(
        p / "edicao.json", {"versao": 3, "episodios": [{"id": "aa", "inicio": 0}, {"id": "bb", "inicio": 3600}]}
    )
    passos.edicao_e_minha(p)
    videos = {}
    for k, ident in ((1, "aa"), (2, "bb")):
        d = pasta_saida(p, k, 2)
        d.mkdir(parents=True)
        (d / "v.mp4").write_bytes(b"antes")
        gravar_json(d / "episodio.json", {"arquivo": "v.mp4"})
        videos[ident] = d / "v.mp4"
    return SimpleNamespace(p=p, videos=videos, item={"projeto": "live", "id": "a", "conferidos": {}})


def _consertar_ep(m, ident):
    chave = f"longo:{ident}"
    lista = [problemas.problema(1, "trecho_parado", "alta", "x", "conta")]
    assert corretor._ligar_copia(m.p, chave) and corretor._copia_pronta(m.p, chave)
    antes = corretor._copiar_episodio(m.p, chave, lista)
    dados = ler_json(m.p / "edicao.json", {})
    dados.setdefault("cortes", []).append({"inicio": ident})
    gravar_json(m.p / "edicao.json", dados)
    passos.edicao_e_minha(m.p)
    corretor._guardar(m.p, chave, {"fase": "comparar", "titulo": ident, "feitos": ["x"], "problemas": lista, "antes": antes,
                                   "depois": passos.marca(m.p / "edicao.json")})  # fmt: skip
    m.videos[ident].unlink()
    m.videos[ident].write_bytes(b"novo")


def test_episodios_sao_consertados_um_por_vez(dois):
    from automatico import motor

    ruim = [problemas.problema(1, "trecho_parado", "alta", "x", "conta")] * 2
    corretor._guardar(dois.p, "longo:bb", {"fase": "consertar"})
    _consertar_ep(dois, "aa")
    assert corretor.por_consertar(dois.item, "longo") == []  # o segundo espera a decisao do primeiro
    comparar = next(p for p in motor.DA_GRAVACAO if p.nome == "comparar_episodio")
    dois.item["passos"] = {"consertar_episodio": {}, "medir_episodio": {}}
    corretor._decidir(dois.item, dois.p, "longo:aa", ruim)
    comparar.depois(dois.item)
    assert dois.item["passos"] == {} and not comparar.feito(dois.item)
    assert corretor.por_consertar(dois.item, "longo") == ["longo:bb"]
    _consertar_ep(dois, "bb")
    corretor._decidir(dois.item, dois.p, "longo:bb", [])
    assert ler_json(dois.p / "edicao.json", {})["cortes"] == [{"inicio": "bb"}]  # so o conserto que ficou
    assert dois.videos["aa"].read_bytes() == b"antes" and dois.videos["bb"].read_bytes() == b"novo"


def test_episodio_na_fila_de_publicacao_nao_e_trocado(dois, monkeypatch):
    from publicacao import fila

    _consertar_ep(dois, "aa")
    monkeypatch.setattr(fila, "na_fila", lambda v: {"id": 1} if Path(v) == dois.videos["aa"] else None)
    corretor._decidir(dois.item, dois.p, "longo:aa", [problemas.problema(1, "preto", "alta", "x", "medida")])
    assert (
        dois.videos["aa"].read_bytes() == b"novo" and corretor.estado(dois.p)["longo:aa"]["resultado"] == "você mexeu"
    )


def test_queda_logo_depois_de_mudar_a_edicao(dois):
    _consertar_ep(dois, "aa")
    e = corretor.estado(dois.p)["longo:aa"]
    corretor._guardar(dois.p, "longo:aa", {**e, "fase": "gerando", "depois": e["antes"]["edicao"], "mexendo": True})
    passos.anotar(dois.p, minha_marca="outra")
    assert corretor.voltar(dois.p, "longo:aa") and "cortes" not in ler_json(dois.p / "edicao.json", {})


def test_hd_sem_ligacao_de_arquivo(dois, monkeypatch):
    def nao_da(*a):
        raise OSError("este HD não aceita")

    monkeypatch.setattr(corretor.os, "link", nao_da)
    assert not corretor._ligar_copia(dois.p, "longo:aa") and not corretor._copia_pronta(dois.p, "longo:aa")
    corretor._copiar_video(dois.p, "longo:aa")
    assert corretor._copia_pronta(dois.p, "longo:aa")
    dois.videos["aa"].write_bytes(b"novo")
    corretor._por_no_lugar(dois.p / "corretor" / "ep_aa" / "v.mp4", dois.videos["aa"])
    assert dois.videos["aa"].read_bytes() == b"antes"


def test_muitos_trechos_parados_contam_todos():
    palavras = [(float(t), t + 0.3) for k in range(16) for t in range(k * 60, k * 60 + 20)]
    parados = problemas.trechos_parados([[0.0, 960.0, 0.0, 1.0]], palavras, [], [])
    assert len(parados) == 16 and len(problemas.do_episodio(parados)) == problemas.MAX_TRECHOS
    assert problemas.pontos(problemas.do_episodio(parados[6:])) < problemas.pontos(problemas.do_episodio(parados))


def test_pedaco_acelerado_conta_menos_tempo():
    partes = [
        [0, 18000, 0, 0, 4.0, False, False],
        *([18000 + k * 300, 300, 0, 0, 1.0, False, False] for k in range(60)),
    ]
    assert problemas.pedacos_com([301.0], partes, 30) == {16, 17, 18}


def test_palavra_cortada_na_entrada_da_emenda():
    from publicacao import conferencia

    palavras, mapa = [(0.0, 1.0), (20.0, 21.0)], [[0.0, 10.0, 0.0, 1.0], [10.0, 10.0, 20.5, 1.0]]
    lista = problemas.das_emendas(palavras, conferencia.pontos_cortados(mapa), conferencia.corta)
    assert problemas.consertar_episodio(lista, mapa, palavras)["mudancas"] == [("manter", 19.9, 21.1)]


def test_fim_arrastado_nao_corta_a_risada():
    mat = Mat(_fala(100, 124), [_risada(124, 131)])
    r = _conserta(_corte(100, 132, 123), _m(100.0, 132.0), [_olho("fim_arrastado", 30)], mat)
    assert ler_tempo(r["corte"]["fim"]) >= 131
