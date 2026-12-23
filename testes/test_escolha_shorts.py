# Testes da escolha dos Shorts em passos: os sinais viram pontos, o Claude (de mentira, em amostra_escolha.py) le e
# aponta os candidatos, a nota com criterio, os vetos, o juiz, os textos, a retomada, o cortes.json versao 4 e as
# funcoes das telas. Nenhum teste rapido daqui chama o Claude, o ffmpeg nem a internet.
import json
import re
from pathlib import Path

import pytest

from nucleo.comum import ler_tempo
from shorts import cortes as ct


def _gravar(arq: Path, dados):
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def _ler(arq: Path):
    return json.loads(arq.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fila_vazia(tmp_path, monkeypatch):
    """A fila de publicacao destes testes fica numa pasta so deles."""
    from publicacao import fila

    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "fila")


# ------------------------------------------------------------------ cortes.json versao 4
def _da_serie(k, **mais):
    return {"inicio": 100.0 * k, "fim": 100.0 * k + 30, "titulo": f"s{k}", "nota": 9, "origem": ct.DA_SERIE, **mais}


@pytest.mark.parametrize("versao", [1, 2, 3])
def test_migracao_poe_as_sugestoes_da_serie_para_esperar_a_nota(tmp_path, versao):
    """Da serie e ninguem mexeu: "avaliar". Do dono, publicado, na fila ou editado: continua valendo como estava."""
    from publicacao import fila
    from publicacao.horario import agora

    p = tmp_path / "ep 3"
    cortes = [{"inicio": 10, "fim": 40, "titulo": "do dono", "nota": 7}, *(_da_serie(k) for k in range(1, 7)),
              _da_serie(7, descartado=True)]  # fmt: skip
    antigo = cortes if versao == 1 else {"versao": versao, "correcoes": {"a": "b"}, "cortes": cortes}
    _gravar(p / "cortes.json", antigo)
    _gravar(p / "prontos" / "publicacao.json", {"shorts": [{"n": 2, "arquivo": "x", "postado": {"youtube": True}}]})
    _gravar(p / "legendas" / "03_editada.json", {"n": 3})
    _gravar(p / "edicao_shorts" / "04_edicao.json", {"corte": {}})
    fila.adicionar([fila.novo_item("short", p.name, p / "a.mp4", "t", agora(), n=5)])
    (p / "prontos" / "06 - s5.mp4").write_bytes(b"x")  # so gerado: ninguem mexeu, entao espera a nota

    lido = ct.ler_cortes(p, gravar_migracao=False)
    assert _ler(p / "cortes.json") == antigo  # so olhar (a lista do Studio, a cada 4 s) nao grava nada
    assert ct.ler_cortes(p) == lido == _ler(p / "cortes.json")
    assert lido["versao"] == 4 and lido["correcoes"] == ({} if versao == 1 else {"a": "b"})
    assert [n for n, c in enumerate(lido["cortes"], 1) if ct.esperando(c)] == [6, 7]
    assert ct.escolhidos(lido["cortes"], None) == {1, 2, 3, 4, 5}
    assert _ler(p / "cortes.bak.json") == antigo
    # as copias de antes nunca sao trocadas: a nova ganha outro nome
    for k, nome in ((1, "cortes.v3.bak.json"), (2, "cortes.v3.bak2.json")):
        outro = {"versao": 3, "correcoes": {}, "cortes": [{"inicio": k, "fim": k + 20}]}
        _gravar(p / "cortes.json", outro)
        ct.ler_cortes(p)
        assert _ler(p / nome) == outro and _ler(p / "cortes.bak.json") == antigo


def test_dono_mexeu_na_sugestao_ela_volta_a_valer(tmp_path):
    p = tmp_path / "ep"
    _gravar(p / "cortes.json", {"versao": 4, "correcoes": {}, "cortes": [_da_serie(1, situacao="avaliar")]})
    assert ct.escolhidos(ct.ler_cortes(p)["cortes"], None) == set()
    _gravar(p / "edicao_shorts" / "01_autoedit.json", {"n": 1})
    assert ct.escolhidos(ct.ler_cortes(p)["cortes"], None) == {1}
    assert "situacao" not in _ler(p / "cortes.json")["cortes"][0]


def test_projeto_so_com_sugestoes_continua_pedindo_os_cortes(tmp_path, monkeypatch):
    from nucleo import projetos
    from shorts import lote

    p = tmp_path / "ep 1"
    _gravar(p / "projeto.json", {"fonte_baixada": True})
    _gravar(p / "transcricao.json", {"segmentos": []})
    (p / "transcricao_para_claude.txt").write_text("[00:00:00-00:00:05] oi", encoding="utf-8")
    assert projetos.so_video_longo(projetos.info_projeto(p))
    _gravar(p / "analise" / ct.ARQ_SUGERIDOS, {"versao": 1, "sugestoes": [{"id": "a", "inicio": 1, "fim": 30}]})
    _gravar(p / "cortes.json", {"versao": 3, "correcoes": {}, "cortes": [_da_serie(1)]})
    i = projetos.info_projeto(p)
    assert (i["n_cortes"], i["tem_cortes"], i["n_sugestoes"], i["proximo"]) == (0, False, 2, "cortes")
    assert not projetos.so_video_longo(i) and lote.precisa_cortes(p) and lote.n_cortes(p) == 0
    _gravar(p / "cortes.json", {"versao": 4, "correcoes": {}, "cortes": []})  # escolheu e nada passou
    assert projetos.info_projeto(p)["tem_cortes"] and not lote.precisa_cortes(p)
    _gravar(p / "cortes.json", {"versao": 4, "cortes": [{"inicio": 1, "fim": 20}, _da_serie(1, situacao="avaliar")]})
    assert projetos.info_projeto(p)["n_cortes"] == 1 and not lote.precisa_cortes(p)


def test_nota_de_0_a_100_e_teto(tmp_path):
    assert ct.nota_do({"nota100": 84}) == 8.4 and ct.nota100_do({"nota": 7}) == 70 and ct.nota100_do({}) == 50
    cortes = [{"nota": 8.4, "nota100": 84}, {"nota": 8.4, "nota100": 84.4}, {"nota": 9, "situacao": "avaliar"},
              {"nota": 10, "descartado": True}, {"nota": 6}]  # fmt: skip
    assert ct.escolhidos(cortes, 1) == {2} and ct.escolhidos(cortes, None) == {1, 2, 5}


# ------------------------------------------------------------------ passo 1: os sinais viram pontos e candidatos
CFG = {"claude_pedidos_simultaneos": 1}


def _frases(n: int, cada: float = 5.0) -> list:
    """n frases, uma a cada 5 s, todas diferentes: "frase um 0 fala"..."""
    return [(k * cada + 1, f"frase numero{k} fala coisa{k} aqui") for k in range(n)]


def _material(p, cfg=CFG):
    from shorts import material

    return material.carregar(p, cfg)


def _som(tipo, inicio, dura=2.0, forca=0.8):
    return {"tipo": tipo, "inicio": float(inicio), "fim": float(inicio + dura), "forca": forca}


def test_sinais_do_mesmo_lance_somam_e_guardam_quem_apontou(tmp_path):
    from amostra_escolha import falado

    from shorts import candidatos

    eventos = [_som("grito", 100, 1), _som("risada", 104, 4), _som("risada", 109, 2), _som("risada", 300, 2),
               _som("silencio", 200, 3)]  # fmt: skip
    # o dono marcou aos 140 s (a janela dele vai de 95 a 150 s) e aos 500 s, onde o detector nao ouviu nada
    p = falado(tmp_path / "live", _frases(120), eventos=eventos, marcas=[{"t": 140, "tipo": "risada"}, {"t": 500}])
    pontos = candidatos.pontos_dos_sinais(_material(p))
    assert [round(x["t"]) for x in pontos] == [100, 300, 492] and [x["id"] for x in pontos] == ["P1", "P2", "P3"]
    juntos, sozinha, so_marca = pontos
    assert juntos["fontes"] == ["marcador", "som"] and "o dono marcou: risada" in juntos["sinais"]
    assert so_marca["fontes"] == ["marcador"] and sozinha["fontes"] == ["som"]
    assert juntos["forca"] > so_marca["forca"] > sozinha["forca"]
    # mais dois pedacos da mesma risada quase nao mudam: nao viram outro sinal forte
    picado = falado(tmp_path / "picado", _frases(120), eventos=[_som("risada", 100 + 3 * k, 2) for k in range(8)])
    assert candidatos.pontos_dos_sinais(_material(picado))[0]["forca"] <= 2 * sozinha["forca"]


def test_chat_momentos_e_serie_somam_no_ponto_do_pedaco_deles(tmp_path):
    from amostra_escolha import falado

    from shorts import candidatos

    mat = _material(falado(tmp_path / "live", _frases(120), eventos=[_som("grito", 100, 1), _som("grito", 400, 1)]))
    mat.chat = [{"t": 110.0, "forca": 1.0}, {"t": 250.0, "forca": 1.0}]
    mat.momentos = [{"inicio": 380, "pico": 398, "fim": 420, "nota": 8, "titulo": "caiu"}]
    pontos = {round(x["t"]): x for x in candidatos.pontos_dos_sinais(mat)}
    assert pontos[100]["fontes"] == ["chat", "som"] and pontos[250]["fontes"] == ["chat"]
    assert pontos[400]["fontes"] == ["momentos", "som"] and "momento da análise: caiu" in pontos[400]["sinais"]
    assert pontos[250]["forca"] < pontos[100]["forca"]  # so o chat pesa pouco


def test_live_de_9_horas_com_milhares_de_eventos_em_segundos(tmp_path):
    """Milhares de sons, falas e candidatos: nada de comparar cada um contra todos."""
    import time

    from amostra_escolha import falado

    from shorts import bordas_do_corte, candidatos, material

    total = 9 * 3600
    p = falado(tmp_path / "live", _frases(total // 5), duracao=total,
               eventos=[_som(("risada", "grito", "susto")[k % 3], 5 * k + 2, 2) for k in range(total // 5)],
               marcas=[{"t": 60.0 * k} for k in range(1, 500)])  # fmt: skip
    mat = _material(p)
    comeco = time.monotonic()
    pontos = candidatos.pontos_dos_sinais(mat)
    fortes = candidatos.melhores_pontos(pontos, mat)
    lidos = [{"inicio": 30 * k, "fim": 30 * k + 28, "virada": 30 * k + 15, "titulo": "x", "forca": k % 5 + 1}
             for k in range(total // 30 - 1)]  # fmt: skip
    achados = candidatos.juntar([{"dos_sinais": lidos, "so_lendo": []}], fortes, mat)
    for c in achados:
        bordas_do_corte.ajustar(c["inicio"], c["fim"], c["virada"], mat, CFG)
        mat.trecho(c["inicio"], c["fim"])
    texto = material.texto_da_live(mat)
    levou = time.monotonic() - comeco
    assert len(pontos) > 500 and len(achados) >= 100 and texto.count("O DONO MARCOU") == 499
    assert levou < 10, f"levou {levou:.1f} s"


def test_o_que_so_o_claude_viu_tem_vaga_guardada(tmp_path):
    from amostra_escolha import falado

    from shorts import candidatos

    # 40 risadas fortes e 10 frases boas ditas com calma, numa live de 1 h: so cabem 12 na etapa da nota
    p = falado(
        tmp_path / "live", _frases(700), duracao=3600, eventos=[_som("risada", 80 * k + 20, 5, 1) for k in range(40)]
    )
    mat = _material(p, {**CFG, "shorts_vaga_so_claude": 0.34})
    pontos = candidatos.melhores_pontos(candidatos.pontos_dos_sinais(mat), mat)
    r = {"dos_sinais": [{"inicio": x["t"] - 10, "fim": x["t"] + 8, "virada": x["t"], "titulo": "r", "forca": 5,
                         "pontos": [x["id"]]} for x in pontos],
         "so_lendo": [{"inicio": 80 * k + 50, "fim": 80 * k + 70, "virada": 80 * k + 60, "titulo": "calma", "forca": 2}
                      for k in range(10)]}  # fmt: skip
    achados = candidatos.juntar([r], pontos, mat)
    assert len(achados) == 12 and [c["id"] for c in achados] == [f"C{k:02d}" for k in range(1, 13)]
    so_claude = [c for c in achados if c["fontes"] == ["claude"]]
    assert len(so_claude) == 5  # um terco das 12 vagas, mesmo com chance menor que qualquer risada
    assert all("som" in c["fontes"] for c in achados if c not in so_claude)


def test_marca_do_dono_e_sugestao_da_serie_entram_sempre(tmp_path):
    from amostra_escolha import falado

    from shorts import candidatos

    p = falado(tmp_path / "live", _frases(700), marcas=[{"t": 900, "tipo": "azar"}, {"t": 2000}])
    mat = _material(p, {**CFG, "shorts_candidatos_hora": 1})
    mat.sugestoes = [{"id": "serie:C7", "inicio": 1500, "fim": 1530, "pico": 1520, "titulo": "da serie", "nota": 9}]
    lidos = [
        {"inicio": 100 * k, "fim": 100 * k + 30, "virada": 100 * k + 20, "titulo": "x", "forca": 5} for k in range(30)
    ]
    # o Claude apontou um trecho em cima da 1a marca e um em cima da sugestao; a 2a marca ele deixou passar
    lidos += [{"inicio": 870, "fim": 899, "virada": 890, "titulo": "azar", "forca": 1},
              {"inicio": 1502, "fim": 1532, "virada": 1521, "titulo": "melhor lido", "forca": 5}]  # fmt: skip
    achados = candidatos.juntar([{"dos_sinais": lidos, "so_lendo": []}],
                                candidatos.melhores_pontos(candidatos.pontos_dos_sinais(mat), mat), mat)  # fmt: skip
    por_marca = [c for c in achados if "marcador" in c["fontes"]]
    assert any(c["inicio"] == 870 for c in por_marca) and any(c["fontes"] == ["marcador"] for c in por_marca)
    da_serie = [c for c in achados if c.get("sugestao")]
    assert (
        len(da_serie) == 1
        and da_serie[0]["sugestao"] == "serie:C7"
        and set(da_serie[0]["fontes"]) >= {"claude", "serie"}
    )
    assert len(achados) == 12  # o teto conta com os garantidos dentro


def test_leitura_pede_as_duas_listas_e_confere_os_tempos(tmp_path):
    from amostra_escolha import falado

    from shorts import candidatos, material

    p = falado(tmp_path / "live", _frases(100), eventos=[_som("risada", 100, 3)], marcas=[{"t": 300, "tipo": "azar"}])
    mat = _material(p)
    texto = material.texto_da_live(mat)
    assert "[RISADA 3s]" in texto and "[00:05:00-00:05:00] [O DONO MARCOU: azar]" in texto
    pontos = candidatos.pontos_dos_sinais(mat)
    pedido = candidatos.pedido_de_leitura("live", mat, "diretriz tal", texto, pontos, 2, 3, ("00:01:00", "00:09:00"))
    assert "PARTE 2 de 3" in pedido and "P1 [00:01:40] risada 3s" in pedido and "o dono marcou: azar" in pedido
    assert "diretriz tal" in pedido and '"so_lendo"' in pedido
    validar = candidatos.validar_leitura(mat.fim)
    certo = {"inicio": "00:01:30", "fim": "00:01:50", "virada": "00:01:40"}
    assert validar({"dos_sinais": [certo], "so_lendo": []}) == [] == validar({"so_lendo": [certo]})
    for errado in ({**certo, "fim": "00:01:31"}, {**certo, "virada": "00:03:00"}, {"inicio": "00:01:30"},
                   {"inicio": "00:20:00", "fim": "00:20:30", "virada": "00:20:10"}):  # fmt: skip
        assert len(validar({"dos_sinais": [errado], "so_lendo": []})) == 1
    assert validar([]) and validar({"cortes": []})


# ------------------------------------------------------------------ as bordas do corte
def _duas_falas(p, eventos=()):
    """Silencio ate 20 s; fala de 20 a 26,95 s; pausa; a graca em 30 s; e outro assunto a partir de 45 s."""
    from amostra_escolha import falado

    return _material(falado(p, [(20, " ".join(f"preparo{k}" for k in range(20))), (30, "caiu tudo no buraco sem fundo"),
                                (45, "agora outro assunto bem diferente")], 60, eventos))  # fmt: skip


def test_bordas_nunca_cortam_palavra_nem_risada_e_deixam_o_respiro(tmp_path):
    from shorts import bordas_do_corte

    mat = _duas_falas(tmp_path / "a", [_som("risada", 32.5, 5)])
    a, b = bordas_do_corte.ajustar(23.4, 31.0, 30.0, mat, CFG)
    # o fim pedido cortava a frase no meio e a risada (32,5 a 37,5 s) comeca logo depois: vai ate o fim dela + respiro
    assert 37.5 + 0.5 <= b <= 37.5 + 1.2
    assert not any(i < a < f or i < b < f for i, f, _ in mat.palavras)  # nenhuma palavra cortada
    # sem reacao nenhuma: acaba depois da frase, sem levar o silencio nem o outro assunto
    sem = _duas_falas(tmp_path / "b")
    a, b = bordas_do_corte.ajustar(20, 44, 30.0, sem, CFG)
    assert 32.05 + 0.5 <= b <= 32.05 + 3.3 and b < 45


def test_corte_comeca_na_acao_com_o_preparo_dentro(tmp_path):
    from shorts import bordas_do_corte

    mat = _duas_falas(tmp_path / "a")
    a, _ = bordas_do_corte.ajustar(5, 34, 30.0, mat, CFG)
    assert 19 < a <= 20  # 15 s de silencio antes da primeira fala: comeca perto dela
    a, _ = bordas_do_corte.ajustar(29.5, 34, 30.0, mat, CFG)
    assert a <= 27  # pelo menos 3 s antes da virada


def test_corte_comprido_comeca_depois_e_sempre_cabe(tmp_path):
    from amostra_escolha import falado

    from shorts import bordas_do_corte, duracao

    mat = _material(falado(tmp_path / "a", _frases(60)))
    ideal, limite = duracao.limites_do_corte(CFG)
    a, b = bordas_do_corte.ajustar(10, 130, 118, mat, CFG)
    assert b - a <= limite and a <= 115 and b >= 118
    assert b - a <= ideal + 0.01  # cortando na frente, cabe sem acelerar


# ------------------------------------------------------------------ passo 2: a nota, a prova e os vetos
def _candidato(inicio=20.0, fim=38.0, virada=30.0, **mais):
    return {"id": "C01", "inicio": inicio, "fim": fim, "virada": virada, "titulo": "t", "por_que": "", "fontes": ["claude"],
            "pontos": [], "chance": 5, "garantido": False, **mais}  # fmt: skip


def _resposta(**mais):
    return {"id": "C01", "inicio": "00:00:20", "fim": "00:00:33", "virada": "00:00:30.5", "explicacao_s": 3,
            "pontos": {"virada": 9, "entende": 8, "prende": 6, "reacao": 8, "celular": 10}, "prova": "caiu tudo no buraco",
            "vetos": [], "motivo": "m", **mais}  # fmt: skip


def test_quem_soma_a_nota_e_o_codigo_com_os_pesos(tmp_path):
    from shorts import avaliar

    mat = _duas_falas(tmp_path / "a", [_som("risada", 32.5, 3)])
    c = avaliar.conferir(_candidato(), _resposta(nota100=3), mat, [])
    assert c["pontos_nota"] == {"virada": 22.5, "entende": 16, "prende": 12, "reacao": 16, "celular": 15}
    assert c["nota100"] == 82 and c["vetos"] == [] and c["prova_tipo"] == "fala" and avaliar.passou(c, CFG)
    assert not avaliar.passou(c, {**CFG, "shorts_nota_minima": 90})
    # peso so da virada: os outros continuam valendo e a soma continua indo ate 100
    cfg = {**CFG, "shorts_pesos_nota": {"virada": 125}}
    assert sum(avaliar.pesos(cfg).values()) == pytest.approx(100) and avaliar.pesos(cfg)["virada"] == pytest.approx(
        62.5
    )
    # ponto acima de 10 nao passa do peso
    c = avaliar.conferir(_candidato(), _resposta(pontos=dict.fromkeys(avaliar.PESOS, 99)), mat, [])
    assert c["nota100"] == 100


@pytest.mark.parametrize("prova, tipo", [
    ("Caiu TUDO, no buraco!", "fala"), ("[RISADA 3s]", "marca"), ("caiu tudo no [RISADA 3s] buraco", "fala"),
    ("caiu tudo no poço", ""), ("tela: ele cai", ""), ("ah", ""), ("[GRITO]", ""), ("", "")])  # fmt: skip
def test_prova_tem_que_existir_no_trecho(tmp_path, prova, tipo):
    from shorts import avaliar

    mat = _duas_falas(tmp_path / "a", [_som("risada", 32.5, 3)])
    c = avaliar.conferir(_candidato(), _resposta(prova=prova), mat, [])
    assert c["prova_tipo"] == tipo and [v["tipo"] for v in c["vetos"]] == ([] if tipo else ["sem_prova"])
    assert avaliar.passou(c, CFG) == bool(tipo)
    if prova.startswith("tela"):  # vale quando alguem olhou a tela e viu
        visto = avaliar.conferir(_candidato(olhar={"visivel": "sim"}), _resposta(prova=prova), mat, [])
        assert visto["prova_tipo"] == "tela" and avaliar.passou(visto, CFG)


def test_hora_da_virada_vem_da_frase_quando_as_duas_nao_combinam(tmp_path):
    from shorts import avaliar

    c = avaliar.conferir(_candidato(), _resposta(virada="00:00:21"), _duas_falas(tmp_path / "a"), [])
    assert c["virada"] == 30.0 and c["inicio"] <= 27


def test_prova_repetida_vale_a_mais_perto_da_virada(tmp_path):
    """Duas risadas (ou dois "nao acredito") no pedaco: a prova e a da virada, e o corte nao pula para o outro lance."""
    from amostra_escolha import falado

    from shorts import avaliar

    p = falado(tmp_path / "a", [*_frases(12), (61, "eu nao acredito"), (76, "eu nao acredito"), *_frases(30)[16:]],
               eventos=[_som("risada", 63, 1), _som("risada", 78, 1)])  # fmt: skip
    mat = _material(p)
    for prova in ("eu nao acredito", "[RISADA 1s]"):
        r = _resposta(inicio=70, fim=80, virada=77, prova=prova)
        c = avaliar.conferir(_candidato(70.0, 80.0, 77.0), r, mat, [])
        assert c["virada"] == 77 and c["inicio"] >= 65 and c["prova_tipo"]


def test_vetos_reprovam_mesmo_com_nota_alta(tmp_path):
    from shorts import avaliar

    mat = _duas_falas(tmp_path / "a")

    def tipos(resposta=None, usados=(), cfg=None, **candidato):
        mat.cfg = {**CFG, **(cfg or {})}
        c = avaliar.conferir(_candidato(**candidato), _resposta(**(resposta or {})), mat, list(usados))
        assert avaliar.passou(c, mat.cfg) == (not c["vetos"])
        return [(v["tipo"], v["quem"]) for v in c["vetos"]]

    assert tipos() == []
    for tipo in avaliar.VETOS_DO_CLAUDE:
        assert tipos({"vetos": [{"tipo": tipo, "por_que": "x"}]}) == [(tipo, "claude")]
    assert tipos({"vetos": [{"tipo": "achei feio", "por_que": "x"}]}) == [("outro", "claude")]  # na duvida, nao passa
    assert tipos({"explicacao_s": 16}) == [("explicacao", "studio")]
    assert tipos({"explicacao_s": 16}, cfg={"shorts_explicacao_maxima": 20}) == []
    assert tipos(usados=[(18, 36, "já é o Short 2")]) == [("ja_usado", "studio")]
    assert tipos(usados=[(100, 130, "já é o Short 2")]) == []
    # mapa e menu: quem olhou a tela diz se da para ler no celular
    assert tipos(olhar={"tela": "mapa", "celular": "nao", "visivel": "sim"}) == [("ilegivel", "studio")]
    assert tipos({"vetos": [{"tipo": "ilegivel"}]}, olhar={"tela": "mapa", "celular": "com zoom"}) == []
    assert tipos(olhar={"tela": "area_de_trabalho", "celular": "sim"}) == [("fora_do_jogo", "studio")]


def _conversa(monkeypatch, falso, cfg=CFG, arq=None):
    from nucleo import claude_local
    from shorts.conversa import Conversa

    monkeypatch.setattr(claude_local, "pedir_json", falso.pedir_json)
    return Conversa(arq, cfg)


def test_prova_errada_ganha_uma_segunda_chance(tmp_path, monkeypatch):
    """O Claude trocou uma palavra da prova: pergunta de novo SO desse trecho; insistiu no erro, vira veto."""
    from amostra_escolha import ClaudeFalso, falado, lance

    from shorts import avaliar

    p = falado(tmp_path / "a", _frases(60))
    mat = _material(p)
    lances = [lance(50, 80, 66, "frase numero13 fala"), lance(150, 180, 166, "frase que ninguem disse")]
    falso = ClaudeFalso(lances)
    dois = [_candidato(50.0, 80.0, 66.0), {**_candidato(150.0, 180.0, 166.0), "id": "C02"}]
    notas = avaliar.dar_notas(dois, mat, _conversa(monkeypatch, falso), [])
    assert falso.passos() == ["nota", "nota"] and "===== C01" not in falso.pedidos[1][1]
    assert "não existe" in falso.pedidos[1][1]
    assert [avaliar.passou(c, CFG) for c in notas] == [True, False] and notas[1]["vetos"][0]["tipo"] == "sem_prova"
    lances[1]["prova"] = "frase numero33 fala"
    assert avaliar.passou(avaliar.dar_notas(dois, mat, _conversa(monkeypatch, ClaudeFalso(lances)), [])[1], CFG)


def test_pedido_da_nota_mostra_as_marcas_e_nao_entrega_quem_achou(tmp_path):
    from shorts import avaliar

    mat = _duas_falas(tmp_path / "a", [_som("risada", 32.5, 3)])
    c = _candidato(
        por_que="MOTIVO DE QUEM ACHOU",
        olhar={"o_que": "ele cai num buraco", "tela": "mapa", "celular": "com zoom", "comeca_bem": False},
    )
    pedido = avaliar.pedido_da_nota([c], mat)
    assert "[RISADA 3s]" in pedido and "(00:00:20.0), de 18 segundos\n" in pedido
    assert "NA TELA: ele cai num buraco; tela de mapa; no celular, só com zoom; no começo não acontece nada" in pedido
    assert "MOTIVO DE QUEM ACHOU" not in pedido and "[00:00:30.0] caiu tudo no buraco" in pedido
    # a regra do dono e "precisa de mais de 15 s de explicacao": tensao e preparo que prendem nao sao explicacao
    assert "a pessoa PRECISA ouvir" in pedido and "Tensão, jogada e conversa que já prendem não contam" in pedido
    assert "(depois)\n[00:00:45.0] agora outro assunto" in pedido and "de 0 a 10 em cada critério" in pedido
    for criterio in avaliar.PESOS:  # a mesma regua, com ancora alta, media e baixa em cada criterio
        parte = re.split(r"\n\d\. ", avaliar.REGUA.split(f'"{criterio}"')[1])[0]
        ancoras = re.findall(r"^   (\d+(?: \w+ \d+)?):", parte, re.M)
        assert [x for x in ancoras if x != "7"] == ["9 ou 10", "5", "0 a 2"]
    validar = avaliar.validar_notas(["C01"])
    assert validar({"avaliacoes": [_resposta()]}) == []
    assert validar({"avaliacoes": []}) and validar({"avaliacoes": [_resposta(pontos={"virada": 11})]}) and validar("x")


# ------------------------------------------------------------------ passo 3: o juiz
def _finalistas(mat, notas):
    from shorts import avaliar

    out = []
    for k, nota in enumerate(notas):
        a = 50.0 * k + 10
        r = _resposta(
            id=f"C{k + 1:02d}", inicio=a, fim=a + 28, virada=a + 16, prova=f"frase numero{int(a + 15) // 5} fala"
        )
        c = avaliar.conferir({**_candidato(a, a + 28, a + 16), "id": f"C{k + 1:02d}"}, r, mat, [])
        out.append({**c, "nota100": nota})
    return out


def test_juiz_compara_dois_a_dois_sem_saber_das_notas(tmp_path, monkeypatch):
    from amostra_escolha import ClaudeFalso, falado, lance

    from shorts import juiz

    mat = _material(falado(tmp_path / "a", _frases(100)))
    finalistas = _finalistas(mat, [90, 80, 70])
    # para o juiz, o de menor nota e o mais engracado e o de maior nota ninguem mandaria
    lances = [
        lance(0, 1, 0, c["prova"], graca=k, manda=m) for k, (c, m) in enumerate(zip(finalistas, ("nao", "sim", "sim")))
    ]
    falso = ClaudeFalso(lances)
    julgamentos, conta = juiz.julgar(finalistas, mat, _conversa(monkeypatch, falso))
    assert falso.passos() == ["juiz", "juiz"] and conta["pares"] == 3 and conta["discordou"] == 0
    for _, pedido in falso.pedidos:  # nada de nota, numero do candidato nem hora da live
        assert not any(x in pedido for x in ("90", "80", "70", "C01", "C02", "nota", "00:0"))
    # a segunda pergunta troca o lado de todos os pares
    ida, volta = (re.findall(r"^par \d+: (\w+) ou (\w+)$", p, re.M) for _, p in falso.pedidos)
    assert ida == [("T1", "T2"), ("T1", "T3"), ("T2", "T3")]
    assert volta == [("V1", "V2"), ("V1", "V3"), ("V2", "V3")]  # V1 e o T3: o que vinha por ultimo agora vem primeiro
    assert [julgamentos[x]["vitorias"] for x in ("C01", "C02", "C03")] == [0, 1, 2]
    assert [julgamentos[x]["mandaria"] for x in ("C01", "C02", "C03")] == ["nao", "sim", "sim"]
    ordem = juiz.ordem_final(finalistas, julgamentos, CFG)
    assert [(c["id"], c["final"]) for c in ordem] == [("C01", 80.0), ("C02", 80.0), ("C03", 80.0)]
    ordem = juiz.ordem_final(finalistas, julgamentos, {**CFG, "shorts_peso_juiz": 15})
    assert [c["id"] for c in ordem] == ["C03", "C02", "C01"]


@pytest.mark.parametrize("respostas, vale, pedidos", [
    (("sim", "sim"), "sim", 2), (("nao", "nao"), "nao", 2), (("nao", "sim"), "talvez", 2), (("talvez", "nao"), "talvez", 2),
    (("talvez", "talvez"), "talvez", 2), (("não", "Nao"), "nao", 2)])  # fmt: skip
def test_so_o_nao_das_duas_vezes_tira_o_short(tmp_path, monkeypatch, respostas, vale, pedidos):
    from amostra_escolha import ClaudeFalso, falado, lance

    from shorts import juiz

    mat = _material(falado(tmp_path / "a", _frases(100)))
    finalistas = _finalistas(mat, [90, 80])
    falso = ClaudeFalso([lance(0, 1, 0, c["prova"], manda=list(respostas)) for c in finalistas])
    julgamentos, _ = juiz.julgar(finalistas, mat, _conversa(monkeypatch, falso))
    assert {j["mandaria"] for j in julgamentos.values()} == {vale} and len(falso.pedidos) == pedidos


def test_juiz_que_escolhe_sempre_o_primeiro_da_empate(tmp_path, monkeypatch):
    """Discordou de si mesmo quando a ordem mudou: empate, e a nota continua mandando."""
    from amostra_escolha import ClaudeFalso, falado, lance

    from shorts import juiz

    mat = _material(falado(tmp_path / "a", _frases(100)))
    finalistas = _finalistas(mat, [70, 90, 80])
    falso = ClaudeFalso([lance(0, 1, 0, c["prova"]) for c in finalistas], primeiro_sempre=True)
    julgamentos, conta = juiz.julgar(finalistas, mat, _conversa(monkeypatch, falso))
    assert conta["discordou"] == 3 and conta["primeiro"] == conta["respostas"] == 6
    assert all(j["empates"] == 2 and not j["vitorias"] and not j["derrotas"] for j in julgamentos.values())
    assert [c["final"] for c in juiz.ordem_final(finalistas, julgamentos, CFG)] == [90, 80, 70]


def test_muitos_finalistas_so_comparam_vizinhos_e_um_so_nao_tem_par(tmp_path, monkeypatch):
    from amostra_escolha import ClaudeFalso, falado, lance

    from shorts import juiz

    mat = _material(falado(tmp_path / "a", _frases(400)))
    muitos = _finalistas(mat, range(90, 60, -1))
    todos = juiz.pares(muitos)
    assert len(todos) == 29 + 28 and all(abs(int(a[1:]) - int(b[1:])) <= 2 for a, b in todos)
    assert len(juiz.pares(muitos[:5])) == 10  # poucos: todos contra todos
    falso = ClaudeFalso([lance(0, 1, 0, c["prova"]) for c in muitos])
    _, conta = juiz.julgar(muitos, mat, _conversa(monkeypatch, falso))
    assert conta["respostas"] == 2 * 57 and len(falso.pedidos) == 4  # 40 pares por pedido, ida e volta
    for resposta, pedidos in (("sim", 1), ("nao", 2)):  # um finalista so: o "nao" precisa ser confirmado
        falso = ClaudeFalso([lance(0, 1, 0, muitos[0]["prova"], manda=resposta)])
        julgamentos, conta = juiz.julgar(muitos[:1], mat, _conversa(monkeypatch, falso))
        assert julgamentos["C01"]["mandaria"] == resposta and len(falso.pedidos) == pedidos and conta["pares"] == 0


# ------------------------------------------------------------------ a conversa guardada
def test_conversa_continua_de_onde_parou_sem_pagar_de_novo(tmp_path, monkeypatch):
    from amostra_escolha import ClaudeFalso

    from nucleo import claude_local
    from shorts import conversa as cv

    arq, foram = tmp_path / "analise" / "c.json", []

    def pedir(pedido, validar, cancelar, avisar=None, modelo=""):
        foram.append(pedido)
        if pedido == "c" and len(foram) < 4:
            raise claude_local.ErroClaude("caiu a internet")
        return {"resposta": pedido}

    monkeypatch.setattr(claude_local, "pedir_json", pedir)
    pares = [(x, lambda d: []) for x in "abc"]
    with pytest.raises(claude_local.ErroClaude, match="internet"):
        cv.Conversa(arq, CFG, assinatura=[1]).pedir_varios("nota", pares)
    assert foram == ["a", "b", "c"]
    de_novo = cv.Conversa(arq, CFG, assinatura=[1])
    assert [r["resposta"] for r in de_novo.pedir_varios("nota", pares)] == ["a", "b", "c"]
    assert foram == ["a", "b", "c", "c"] and de_novo.reaproveitadas == 2 and de_novo.pedidos == 1
    # outro video, outro modelo ou outro pedido: nada guardado serve
    assert cv.Conversa(arq, CFG, assinatura=[2]).respostas == {}
    outro = cv.Conversa(arq, {**CFG, "modelo_claude": "outro"}, assinatura=[1])
    outro.pedir("nota", "a", lambda d: [])
    assert outro.pedidos == 1
    cv.fechar(arq)  # os cortes foram salvos: a proxima escolha comeca do zero
    assert cv.Conversa(arq, CFG, assinatura=[1]).respostas == {} and ClaudeFalso([]).pedidos == []


def test_validador_so_e_exigente_na_primeira_vez():
    from shorts.conversa import exigente_uma_vez

    validar = exigente_uma_vez(lambda d: [] if "a" in d else ["faltou a"], lambda d: ["detalhe"])
    assert validar({"a": 1}) == ["detalhe"] and validar({"a": 1}) == [] and validar({}) == ["faltou a"]


# ------------------------------------------------------------------ passo 4: os textos
def _aprovado(mat, **mais):
    """O lance de _duas_falas (virada aos 30 s), ja com nota."""
    from shorts import avaliar

    return avaliar.conferir(_candidato(**mais), _resposta(), mat, [])


TEXTOS = {"id": "C01", "titulo": "Ele caiu no buraco", "youtube_titulo": "Ele caiu no buraco", "legenda": "[[preparo]] tudo",
          "youtube_descricao": "Era só atravessar.\n\n▶ Vídeo completo: {link}\n\n#IlhaDoBarro #coop #shorts", "clima":
          "engracado", "motivo": "a queda", "texto_tela": "era só atravessar a ponte", "tags": ["ilha", ""],
          "enquadramento": "reacao"}  # fmt: skip


def test_corte_pronto_tem_o_formato_do_contrato(tmp_path):
    from shorts import texto_final

    mat = _duas_falas(tmp_path / "a", [_som("risada", 32.5, 3)])
    mat.jogo = "Ilha do Barro"
    olhar = {"visivel": "sim", "celular": "com zoom", "foco": [0.5, 0.4], "area": [0.1, 0.1, 0.5, 0.5]}
    c = _aprovado(mat, olhar=olhar, origem=ct.DA_SERIE, video_relacionado="longo/x")
    corte = texto_final.montar_corte(c, TEXTOS, mat, "live", [])
    assert corte["inicio"] == "00:00:19.95" and corte["virada"] == "00:00:30.50" and corte["fim"] > "00:00:36.00"
    assert corte["nota100"] == 82 and corte["nota"] == 8.2 and sum(corte["pontos"].values()) == pytest.approx(81.5)
    assert corte["notas"] == {"virada": 9, "entende": 8, "prende": 6, "reacao": 8, "celular": 10}  # sem o peso da epoca
    assert corte["avaliado_em"].startswith("20")
    assert corte["prova"] == "caiu tudo no buraco" and corte["fontes"] == ["claude"] and corte["clima"] == "engracado"
    assert corte["foco"] == [0.5, 0.4] and corte["area"] == [0.1, 0.1, 0.5, 0.5] and corte["enquadramento"] == "reacao"
    assert (
        corte["texto_tela"] == "era só atravessar a ponte" and corte["tags"] == ["ilha"] and corte["abertura"] is None
    )
    assert corte["origem"] == ct.DA_SERIE and corte["video_relacionado"] == "longo/x"
    assert corte["youtube_descricao"].endswith("▶ Vídeo completo: {link}\n\n#IlhaDoBarro #coop")  # sem o #shorts
    assert "youtube_titulo_en" not in corte and not any(k.startswith("_") or k == "sugestao" for k in corte)
    # sem o link e sem hashtag que preste: o Studio completa
    pobre = texto_final.montar_corte(c, {**TEXTOS, "youtube_descricao": "Caiu. #viral #gaming"}, mat, "live", [])
    assert pobre["youtube_descricao"] == "Caiu.\n\n▶ Vídeo completo: {link}\n\n#IlhadoBarro"
    # titulo com o nome da live no fim: sai
    com_nome = texto_final.montar_corte(c, {**TEXTOS, "youtube_titulo": "Caiu - live ep 4"}, mat, "live ep 4", [])
    assert com_nome["youtube_titulo"] == "Caiu"


@pytest.mark.parametrize("ab, certo", [
    ((21, 23), (21, 23)), ((21, 21.5), None), ((21, 25), None), ((28.6, 30.6), None), ((29.5, 31.5), None),
    ((3, 5), None), ((21, 23.55), (21, 23.5)), ((21.2, 23.3), (21.05, 23.15)), ("x", None)])  # fmt: skip
def test_gancho_nunca_chega_na_virada(tmp_path, ab, certo):
    """De 1 a 2,5 s, dentro do corte, e acaba antes da virada (30,5 s). O que nao serve sai: o corte abre direto."""
    from shorts import texto_final

    mat = _duas_falas(tmp_path / "a")
    ab = {"inicio": f"00:00:{ab[0]}", "fim": f"00:00:{ab[1]}"} if isinstance(ab, tuple) else ab
    corte = texto_final.montar_corte(_aprovado(mat), {**TEXTOS, "abertura": ab}, mat, "live", [])
    if certo is None:
        assert corte["abertura"] is None
    else:
        a, b = (ler_tempo(corte["abertura"][k]) for k in ("inicio", "fim"))
        assert a == certo[0] and 1 <= b - a <= 2.5 and b <= certo[1]
        assert not any(i < x < f - 0.01 for x in (a, b) for i, f, _ in mat.palavras)  # nao corta palavra no meio


def test_texto_da_tela_nao_entrega_o_final(tmp_path):
    from shorts import texto_final

    c = {"prova": "isso é barro", "virada": 30, "inicio": 20, "fim": 40}
    for ruim in ("", "barro", "uma frase comprida demais para caber na tela do celular", None):
        assert texto_final.texto_de_tela(ruim, c) == ""
    c["prova"] = "o vendedor nasceu dentro do teto"
    assert texto_final.texto_de_tela("o vendedor preso no teto", c) == ""
    assert texto_final.texto_de_tela('"ele só tinha uma bala"', c) == "ele só tinha uma bala"


def test_sons_e_efeitos_so_onde_podem(tmp_path):
    from shorts import texto_final

    # 26,95 a 30 s e pausa; 20 a 26,95 s e so fala; a risada vai de 32,5 a 35,5 s
    mat = _duas_falas(tmp_path / "a", [_som("risada", 32.5, 3)])
    c = _aprovado(mat)
    sons = [{"tempo": "00:00:28", "tipo": "efeito", "categoria": "risada"},
            {"tempo": "00:00:26.5", "tipo": "efeito", "categoria": "risada"},  # em cima da fala: vai para a pausa
            {"tempo": "00:00:23", "tipo": "efeito", "categoria": "risada"},  # so fala em volta: sai
            {"tempo": "00:00:28", "tipo": "efeito", "categoria": "nao tem"},
            {"tempo": "00:00:50", "tipo": "efeito", "categoria": "risada"}]  # fmt: skip
    efeitos = [{"tipo": "susto", "tempo": "00:00:32", "motivo": "x", "prova": "ninguem disse isso"},  # nada confirma
               {"tipo": "falha", "tempo": "00:00:32", "motivo": "caiu", "prova": "sem fundo"},  # a fala e a risada
               {"tipo": "falha", "tempo": "00:00:50", "motivo": "fora do corte"}, {"tipo": "falha"}]  # fmt: skip
    corte = texto_final.montar_corte(c, {**TEXTOS, "sons": sons, "efeitos_video": efeitos}, mat, "live", ["risada"])
    tempos = [ler_tempo(s["tempo"]) for s in corte["sons"]]
    assert tempos == [27.0, 28.0]
    assert [(e["tipo"], e["tempo"], e["sinais"]) for e in corte["efeitos_video"]] == [
        ("falha", "00:00:32.0", ["som", "fala"])]  # fmt: skip


def test_pedido_dos_textos_tem_as_regras_novas_e_o_validador_e_exigente_uma_vez(tmp_path):
    from shorts import texto_final

    mat = _duas_falas(tmp_path / "a", [_som("risada", 32.5, 3)])
    c = _aprovado(mat, titulo="mandei o amigo pular", por_que="ele confiou")
    pedido = texto_final.pedido_dos_textos("live", [c], mat, ["risada"], "gancho = o melhor momento")
    assert "===== C01 =====\nCorte: 00:00:20.0 a" in pedido and "de 3 a 7 palavras" in pedido
    # quem ve so o pedaco nao sabe quem fez o que (a transcricao nao diz quem fala): vai o resumo de quem leu tudo
    assert "Quem leu a live inteira resumiu: mandei o amigo pular. ele confiou. O que tem de bom: m\n" in pedido
    assert "NUNCA mostra a virada" in pedido and "valem as de cima" in pedido and "gancho = o melhor momento" in pedido
    assert "Categorias disponíveis: risada." in pedido and "Tudo em português" in pedido and "_en" not in pedido
    mat.cfg = {**CFG, "traducao_ingles": True}
    assert "youtube_titulo_en" in texto_final.pedido_dos_textos("live", [c], mat, [], "")
    validar = texto_final.validar_textos([c])
    ruim = {"textos": [{**TEXTOS, "texto_tela": "caiu", "abertura": {"inicio": 29, "fim": 31}, "legenda": "",
                        "youtube_descricao": "sem link"}]}  # fmt: skip
    assert len(validar(ruim)) == 4 and validar(ruim) == []  # a 2a resposta nao perde a escolha por um detalhe
    for quebrado in ({"textos": []}, {"textos": [{"id": "C01"}]}, {"cortes": []}):
        assert texto_final.validar_textos([c])(quebrado)


# ------------------------------------------------------------------ a escolha inteira
def _live_com_lances(p, lances, n=240, **mais):
    from amostra_escolha import falado

    return falado(
        p, _frases(n), eventos=[_som("risada", x["virada"] + 1, 2) for x in lances if not x["so_lendo"]], **mais
    )


def _lances(*quais, **mais):
    """Lances nas frases da live de _frases: _lances(10, 30) = viradas nas frases 10 e 30."""
    from amostra_escolha import lance

    return [
        lance(5 * k - 14, 5 * k + 4, 5 * k + 1, f"frase numero{k} fala", titulo=f"Lance {k}", **mais) for k in quais
    ]


def _escolher(p, falso, monkeypatch, cfg=CFG, **mais):
    from nucleo import claude_local
    from shorts import cortes_com_claude as cc

    monkeypatch.setattr(claude_local, "pedir_json", falso.pedir_json)
    return cc.gerar_cortes(p, p.name, cfg, [], None, None, **mais)


def test_escolha_inteira_na_live_inventada(tmp_path, monkeypatch):
    """Do material ate o cortes.json: os momentos bons viram Short com a virada dentro, as armadilhas ficam guardadas com
    o motivo, e a tela consegue mostrar tudo."""
    from amostra_escolha import ClaudeFalso, lance, ler_live, montar

    from shorts import cortes_com_claude as cc

    live = ler_live("live_a")
    p = montar(tmp_path / "Ilha do Barro 12", live, "Ilha do Barro")
    mat, lances = _material(p), []
    vetos = {"piada_interna": "piada_interna", "desfecho": "desfecho", "crueldade": "crueldade"}
    for x in live["plantados"]:
        virada = x["virada"] or x["inicio"] + 15
        prova = " ".join(w[2] for w in mat.palavras_em(virada, virada + 8)[:6])
        veto = [{"tipo": vetos[x["nome"]], "por_que": "porque sim"}] if x["nome"] in vetos else []
        lances.append(lance(x["inicio"], x["fim"], virada, prova, 8 if x["bom"] or veto else 4, vetos=veto,
                            explicacao_s=60 if x["nome"] == "explicacao" else 3, titulo=x["nome"],
                            so_lendo=x["nome"] == "galinha", manda="nao" if x["nome"] == "menu" else "sim"))  # fmt: skip
    falso, andamento = ClaudeFalso(lances), []
    dados = _escolher(p, falso, monkeypatch, progresso=lambda *a: andamento.append(a))
    bons = {x["nome"]: x for x in live["plantados"] if x["bom"]}
    assert {c["titulo"] for c in dados["cortes"]} == set(bons) and dados["versao"] == 4
    for c in dados["cortes"]:
        a, v, b = (ler_tempo(c[k]) for k in ("inicio", "virada", "fim"))
        assert a <= v - 3 and v < b <= a + 65 and v == pytest.approx(bons[c["titulo"]]["virada"], abs=1)
    assert [a[0] for a in andamento] == sorted(a[0] for a in andamento) and {a[1] for a in andamento} == {6}
    assert falso.passos() == ["leitura", "nota", "nota", "juiz", "juiz", "textos", "textos"]
    assert not (p / "cortes.json").exists()  # quem grava e o salvar_cortes
    cc.salvar_cortes(p, dados)
    salvo = _ler(p / "cortes.json")
    assert ct.ja_escolheu(salvo) and all("sugestao" not in c for c in salvo["cortes"])
    na_tela = cc.lista(p)
    assert [c["short"] for c in na_tela if c["situacao"] == "aprovado"] == [1, 2, 3, 4, 5, 6]
    porques = {c["titulo"]: c["por_que_nao"] for c in na_tela if c["situacao"] == "reprovado"}
    assert set(porques) >= {"piada_interna", "desfecho", "crueldade", "explicacao", "menu"}
    assert porques["crueldade"] == "porque sim" and "60 s de explicação" in porques["explicacao"]
    assert porques["menu"] == "nota 40 (o mínimo é 65)"
    juizes = {c["titulo"]: c["juiz"] for c in na_tela}
    assert juizes["galinha"] == {"mandaria": "sim", "por_que": "ri"} and juizes["menu"]["mandaria"] == ""  # nem chegou
    # a proxima escolha comeca do zero (as respostas desta nao voltam)
    outro = ClaudeFalso(lances)
    _escolher(p, outro, monkeypatch)
    assert outro.passos()[0] == "leitura"


def test_nada_passou_nao_baixa_a_regua(tmp_path, monkeypatch):
    from amostra_escolha import ClaudeFalso

    from shorts import cortes_com_claude as cc

    p = _live_com_lances(tmp_path / "live", _lances(20, 60, 100))
    falso = ClaudeFalso(_lances(20, 60, 100, pontos=6))  # 60 de 100 em tudo: bom, mas abaixo da linha
    dados = _escolher(p, falso, monkeypatch)
    assert dados["cortes"] == [] and falso.passos() == ["leitura", "nota"]  # nem juiz nem textos: nao paga
    cc.salvar_cortes(p, dados)
    assert ct.ja_escolheu(ct.ler_cortes(p))
    guardados = cc.lista(p)
    assert len(guardados) == 3 and {c["por_que_nao"] for c in guardados} == {"nota 60 (o mínimo é 65)"}
    assert all(c["pontos"]["virada"] == 15 and c["short"] is None and not c["tem_textos"] for c in guardados)


def test_juiz_que_nao_mandaria_nenhum_tambem_deixa_vazio(tmp_path, monkeypatch):
    from amostra_escolha import ClaudeFalso

    from shorts import cortes_com_claude as cc

    p = _live_com_lances(tmp_path / "live", _lances(20, 60))
    dados = _escolher(p, ClaudeFalso(_lances(20, 60, manda="nao")), monkeypatch)
    assert dados["cortes"] == [] and all("o juiz não mandaria" in c["por_que_nao"] for c in cc.lista(p))


@pytest.mark.parametrize("onde", ["leitura", "nota", "juiz", "textos"])
def test_caiu_a_internet_e_a_proxima_vez_continua(tmp_path, monkeypatch, onde):
    from amostra_escolha import ClaudeFalso

    from nucleo.claude_local import ErroClaude

    p, quais = _live_com_lances(tmp_path / "live", _lances(20, 60, 100)), _lances(20, 60, 100)
    caiu = ClaudeFalso(quais, quebrar=lambda passo, vez: passo == onde)
    with pytest.raises(ErroClaude, match="internet") as erro:
        _escolher(p, caiu, monkeypatch)
    assert ("continua de onde parou" in str(erro.value)) == (onde != "leitura")  # o dono sabe que nao perdeu nada
    voltou = ClaudeFalso(quais)
    dados = _escolher(p, voltou, monkeypatch)
    assert len(dados["cortes"]) == 3
    tudo = ["leitura", "nota", "juiz", "juiz", "textos"]
    assert voltou.passos() == tudo[tudo.index(onde) :]  # nada do que ja tinha chegado foi pago de novo
    # mudou a transcricao: refaz tudo
    texto = (p / "transcricao_para_claude.txt").read_text(encoding="utf-8")
    (p / "transcricao_para_claude.txt").write_text(texto.replace("numero3 ", "numero333 "), encoding="utf-8")
    refaz = ClaudeFalso(quais)
    _escolher(p, refaz, monkeypatch)
    assert refaz.passos()[0] == "leitura"


def test_cancelar_no_meio_para_sem_gravar(tmp_path, monkeypatch):
    import threading

    from amostra_escolha import ClaudeFalso

    from nucleo import claude_local
    from shorts import cortes_com_claude as cc

    p, cancelar = _live_com_lances(tmp_path / "live", _lances(20)), threading.Event()
    falso = ClaudeFalso(_lances(20))
    monkeypatch.setattr(claude_local, "pedir_json", falso.pedir_json)
    with pytest.raises(claude_local.Cancelado):
        cc.gerar_cortes(p, "live", CFG, [], None, cancelar, lambda k, t, x: cancelar.set() if k == 3 else None)
    assert falso.passos() == ["leitura"] and not (p / "cortes.json").exists() and cc.lista(p) == []
    (p / "transcricao_para_claude.txt").unlink()
    with pytest.raises(claude_local.ErroClaude, match="ainda não foi transcrito"):
        cc.gerar_cortes(p, "live", CFG, [], None, None)


def test_live_longa_vai_em_partes_cada_uma_com_os_seus_pontos(tmp_path, monkeypatch):
    from amostra_escolha import ClaudeFalso

    quais = _lances(20, 60, 100, 200)
    p = _live_com_lances(tmp_path / "live", quais)
    falso = ClaudeFalso(quais)
    dados = _escolher(p, falso, monkeypatch, {**CFG, "claude_limite_caracteres": 6000})
    leituras = [t for passo, t in falso.pedidos if passo == "leitura"]
    assert len(leituras) > 1 and "PARTE 1 de" in leituras[0] and len(dados["cortes"]) == 4
    pontos = [re.findall(r"^(P\d+) \[", t, re.M) for t in leituras]
    assert sorted(x for parte in pontos for x in parte) == ["P1", "P2", "P3", "P4"]  # cada ponto numa parte so


def test_olhar_a_tela_ajuda_e_a_falta_dele_nao_atrapalha(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace

    from amostra_escolha import ClaudeFalso, gravar_eventos

    import autoedit

    quais = _lances(20, 60, 100)
    video = tmp_path / "live.mp4"
    video.write_bytes(b"x" * 100)
    p = _live_com_lances(tmp_path / "live", quais, video=video)
    pedidos, avisos = [], []

    def olhar(video, momentos, pasta, jogo="", cfg=None, pedir=None, cancelar=None, avisar=print, progresso=None):
        pedidos.extend(momentos)
        ruim, bom = {"tela": "menu", "celular": "nao", "visivel": "sim"}, {"visivel": "sim", "foco": [0.2, 0.3]}
        return {"olhares": {m["id"]: ruim if m["inicio"] < 100 else bom for m in momentos}, "aviso": "vi quase tudo"}

    modulo = SimpleNamespace(olhar=olhar)
    monkeypatch.setitem(sys.modules, "autoedit.olhar_tela", modulo)
    monkeypatch.setattr(autoedit, "olhar_tela", modulo, raising=False)
    falso = ClaudeFalso(quais)
    dados = _escolher(p, falso, monkeypatch, {**CFG, "shorts_olhar_maximo": 2}, avisar=avisos.append)
    assert len(pedidos) == 2 and set(pedidos[0]) == {"id", "inicio", "pico", "fim", "titulo"}  # olhar custa: so 2
    assert "NA TELA: tela de menu" in dict(falso.pedidos)["nota"] and "vi quase tudo" in avisos
    assert {c["titulo"] for c in dados["cortes"]} == {"Lance 60", "Lance 100"}  # o do menu ninguem le no celular
    assert [c["foco"] for c in dados["cortes"] if c["titulo"] == "Lance 60"] == [[0.2, 0.3]]

    def quebrado(*a, **k):
        raise RuntimeError("sem ffmpeg")

    modulo.olhar = quebrado
    gravar_eventos(p, [], video)
    assert len(_escolher(p, ClaudeFalso(quais), monkeypatch, avisar=avisos.append)["cortes"]) == 3
    assert any("Não consegui olhar a tela" in str(a) for a in avisos)
    monkeypatch.setitem(sys.modules, "autoedit.olhar_tela", None)  # como num Studio sem esse modulo
    monkeypatch.delattr(autoedit, "olhar_tela", raising=False)
    assert len(_escolher(p, ClaudeFalso(quais), monkeypatch)["cortes"]) == 3


# ------------------------------------------------------------------ escolher de novo, sem mudar o numero de ninguem
def _projeto_em_uso(p):
    """1 gerado, 2 livre, 3 editado, 4 na fila, 5 excluido por voce, 6 publicado, 7 livre e 8 sugestao da serie."""
    from amostra_escolha import falado

    from publicacao import fila
    from publicacao.horario import agora

    falado(p, _frases(240))
    antigos = [{"inicio": 100 * k, "fim": 100 * k + 20, "titulo": f"antigo {k}", "nota": 8} for k in range(1, 8)]
    antigos[4]["descartado"] = True
    _gravar(p / "cortes.json", {"versao": 4, "correcoes": {"velha": "certa"}, "cortes": [*antigos, {
        **_da_serie(8), "situacao": "avaliar", "inicio": 800, "fim": 825, "video_relacionado": "longo/ep"}]})  # fmt: skip
    (p / "prontos" / "01 - antigo 1.mp4").write_bytes(b"x")
    _gravar(p / "edicao_shorts" / "03_edicao.json", {"corte": {}})
    fila.adicionar([fila.novo_item("short", p.name, p / "a.mp4", "t", agora(), n=4)])
    _gravar(p / "prontos" / "publicacao.json", {"shorts": [{"n": 6, "arquivo": "x", "postado": {"youtube": True}}]})
    return antigos


def test_escolher_de_novo_nao_muda_o_numero_de_quem_ja_e_short(tmp_path, monkeypatch):
    from amostra_escolha import ClaudeFalso

    from shorts import cortes_com_claude as cc

    p = tmp_path / "live"
    antigos = _projeto_em_uso(p)
    cru = (p / "cortes.json").read_bytes()
    # novos: 5 trechos livres, um em cima do Short 1, um em cima do excluido (5) e a sugestao da serie (800 s)
    quais = _lances(10, 50, 70, 90, 150, pontos=8) + _lances(22, 102, pontos=10) + _lances(163, pontos=9)
    dados = _escolher(p, ClaudeFalso(quais), monkeypatch)
    cc.salvar_cortes(p, dados)
    assert (p / "cortes_anterior.json").read_bytes() == cru
    salvo = _ler(p / "cortes.json")
    titulos = [c["titulo"] for c in salvo["cortes"]]
    for n in (1, 3, 4, 5, 6):
        assert salvo["cortes"][n - 1] == antigos[n - 1]  # o mp4, a edicao e a fila guardam o numero
    assert titulos[7] == "Lance 163" and "situacao" not in salvo["cortes"][7]  # a sugestao fica no 8
    assert salvo["cortes"][7]["video_relacionado"] == "longo/ep" and salvo["cortes"][7]["origem"] == ct.DA_SERIE
    assert sorted([titulos[1], titulos[6], *titulos[8:]]) == sorted(f"Lance {k}" for k in (10, 50, 70, 90, 150))
    assert len(titulos) == 11 and salvo["correcoes"] == {"velha": "certa", "errada": "certa"}
    porques = {c["titulo"]: c["por_que_nao"] for c in cc.lista(p)}
    assert porques["Lance 22"] == "já é o Short 1" and porques["Lance 102"] == "você já excluiu este trecho (Short 5)"


def test_escolher_de_novo_com_menos_cortes_segura_os_numeros(tmp_path):
    from shorts import cortes_com_claude as cc

    p = tmp_path / "live"
    antigos = _projeto_em_uso(p)
    cc.salvar_cortes(p, {"cortes": [{"inicio": 10, "fim": 40, "titulo": "novo", "nota": 9}]})
    salvo = _ler(p / "cortes.json")["cortes"]
    assert salvo[1]["titulo"] == "novo" and salvo[5] == antigos[5]
    # sobrou o buraco do 7 antes da sugestao (8), que ninguem avaliou: o corte antigo sai, mas o numero dele fica
    assert ct.descartado(salvo[6]) and salvo[6]["descartado_motivo"] and ct.esperando(salvo[7]) and len(salvo) == 8


def test_projeto_sem_nada_pronto_troca_tudo_como_antes(tmp_path):
    from amostra_escolha import falado

    from shorts import cortes_com_claude as cc

    p = falado(tmp_path / "live", _frases(240))
    _gravar(p / "cortes.json", {"versao": 3, "correcoes": {"a": "b"}, "cortes": [
        {"inicio": 100, "fim": 130, "titulo": "velho", "nota": 5}]})  # fmt: skip
    cc.salvar_cortes(p, {"cortes": [{"inicio": 105, "fim": 130, "titulo": "novo", "nota": 9}], "correcoes": {}})
    salvo = _ler(p / "cortes.json")
    assert [c["titulo"] for c in salvo["cortes"]] == ["novo"] and salvo["correcoes"] == {} and salvo["versao"] == 4
    assert _ler(p / "cortes_anterior.json")["versao"] == 3
    # Short que sobrou de uma escolha antiga, com numero depois do fim da lista: o numero dele nao e usado
    (p / "prontos" / "03 - sobra.mp4").write_bytes(b"x")
    cc.salvar_cortes(p, {"cortes": [{"inicio": 50 * k, "fim": 50 * k + 20, "titulo": f"n{k}"} for k in (1, 2, 3)]})
    salvo = _ler(p / "cortes.json")["cortes"]
    assert [c["titulo"] for c in salvo] == ["n1", "n2", "", "n3"] and ct.escolhidos(salvo, None) == {1, 2, 4}


# ------------------------------------------------------------------ so as sugestoes da serie, lista e trocar
def _sugeridos(p, *trechos):
    _gravar(p / "analise" / ct.ARQ_SUGERIDOS, {"versao": 1, "sugestoes": [
        {"id": f"S{k}", "inicio": a, "fim": b, "pico": b - 5, "titulo": f"da serie {k}", "nota": 9, "por_que": "", "clima": "",
         "origem": ct.DA_SERIE, "video_relacionado": "longo/ep", "situacao": ""} for k, (a, b) in enumerate(trechos, 1)
    ]})  # fmt: skip


def test_avaliar_so_as_sugestoes_da_serie(tmp_path, monkeypatch):
    """Nao le a live inteira: da a nota so nas sugestoes. A antiga (no cortes.json) fica no numero dela."""
    from amostra_escolha import ClaudeFalso, falado

    from nucleo import claude_local
    from shorts import cortes_com_claude as cc

    p = falado(tmp_path / "live", _frases(240))
    boas, ruim = _lances(20, 60, 100), _lances(140, pontos=3)
    trechos = {k: (5 * k - 14, 5 * k + 4) for k in (20, 60, 100, 140)}
    _gravar(p / "cortes.json", {"versao": 4, "correcoes": {}, "cortes": [
        {"inicio": 900, "fim": 930, "titulo": "do dono", "nota": 7},
        {**_da_serie(1), "inicio": trechos[140][0], "fim": trechos[140][1], "situacao": "avaliar"},
        {**_da_serie(2), "inicio": trechos[20][0], "fim": trechos[20][1], "situacao": "avaliar"}]})  # fmt: skip
    _sugeridos(p, trechos[60], trechos[100])
    falso = ClaudeFalso(boas + ruim)
    monkeypatch.setattr(claude_local, "pedir_json", falso.pedir_json)
    r = cc.avaliar_sugestoes(p, "live", CFG, [], None, None)
    assert (r["avaliadas"], r["aprovadas"]) == (4, 3) and "leitura" not in falso.passos()
    salvo = _ler(p / "cortes.json")["cortes"]
    assert [c["titulo"] for c in salvo[:3]] == ["do dono", "s1", "Lance 20"] and "situacao" not in salvo[2]
    assert salvo[1]["descartado"] and salvo[1]["descartado_motivo"] == "nota 30 (o mínimo é 65)"
    assert sorted(c["titulo"] for c in salvo[3:]) == ["Lance 100", "Lance 60"]
    assert all(c["video_relacionado"] == "longo/ep" for c in salvo[3:]) and salvo[2]["texto_tela"]
    assert ct.sugestoes_esperando(p, salvo) == 0
    assert cc.avaliar_sugestoes(p, "live", CFG, [], None, None) == {"avaliadas": 0, "aprovadas": 0, "cortes": []}
    # a escolha completa depois disso continua numerando os candidatos sem repetir id
    ids = [c["id"] for c in cc.lista(p)]
    assert len(ids) == len(set(ids)) == 4


def test_sugestoes_reprovadas_nao_fingem_que_a_live_foi_escolhida(tmp_path, monkeypatch):
    from amostra_escolha import ClaudeFalso, falado

    from nucleo import claude_local
    from shorts import cortes_com_claude as cc
    from shorts import lote

    p = falado(tmp_path / "live", _frases(240))
    _sugeridos(p, (86, 104))
    monkeypatch.setattr(claude_local, "pedir_json", ClaudeFalso(_lances(20, pontos=3)).pedir_json)
    assert cc.avaliar_sugestoes(p, "live", CFG, [], None, None)["aprovadas"] == 0
    assert not (p / "cortes.json").exists() and lote.precisa_cortes(p) and ct.sugestoes_esperando(p, []) == 0
    assert ct.ler_sugeridos(p)[0]["situacao"] == "reprovado" and "30" in ct.ler_sugeridos(p)[0]["motivo"]


def test_trocar_um_short_por_outro_candidato(tmp_path, monkeypatch):
    from amostra_escolha import ClaudeFalso

    from nucleo import claude_local, limpeza
    from shorts import cortes_com_claude as cc

    quais = _lances(20, 60) + _lances(100, pontos=6)
    p = _live_com_lances(tmp_path / "live", quais)
    falso = ClaudeFalso(quais)
    cc.salvar_cortes(p, _escolher(p, falso, monkeypatch))
    (p / "prontos" / "01 - Lance 20.mp4").write_bytes(b"x")
    lixeira = []
    monkeypatch.setattr(
        limpeza, "mandar_para_lixeira", lambda quais: (lixeira.extend(quais), [f.unlink() for f in quais])
    )
    por_nome = {c["titulo"]: c for c in cc.lista(p)}
    reprovado = por_nome["Lance 100"]
    assert reprovado["situacao"] == "reprovado" and not reprovado["tem_textos"] and por_nome["Lance 20"]["short"] == 1

    def trocar(n, id_):
        return cc.trocar(p, n, id_, "live", CFG, [], None)

    antes = len(falso.pedidos)
    assert trocar(1, reprovado["id"]) == 3
    assert falso.passos()[antes:] == ["textos"]  # so os textos dele
    salvo = _ler(p / "cortes.json")["cortes"]
    assert ct.escolhidos(salvo, None) == {2, 3} and salvo[2]["titulo"] == "Lance 100" and salvo[2]["nota100"] == 60
    assert [f.name for f in lixeira] == ["01 - Lance 20.mp4"] and salvo[1]["titulo"] == "Lance 60"
    # voltar atras: o candidato ja tem textos, nao pede nada; e o Short que saiu continua guardado
    assert trocar(3, por_nome["Lance 20"]["id"]) == 4 and len(falso.pedidos) == antes + 1
    assert next(c for c in cc.lista(p) if c["titulo"] == "Lance 20")["short"] == 4
    monkeypatch.setattr(ct, "em_uso", lambda pasta, fila_itens=None: {4: "publicado"})
    for n, id_, erro in ((4, reprovado["id"], "publicado"), (2, por_nome["Lance 20"]["id"], "já é o Short 4"),
                         (1, reprovado["id"], "não está mais"), (2, "C99", "não existe mais")):  # fmt: skip
        with pytest.raises(RuntimeError, match=erro):
            trocar(n, id_)
    assert falso.pedidos and claude_local.pedir_json == falso.pedir_json


def test_projeto_antigo_sem_candidatos_tem_lista_vazia(tmp_path):
    from shorts import cortes_com_claude as cc

    p = tmp_path / "antigo"
    _gravar(p / "cortes.json", {"versao": 3, "correcoes": {}, "cortes": [{"inicio": 1, "fim": 30, "titulo": "x"}]})
    assert cc.lista(p) == [] and cc.lista(tmp_path / "nem existe") == []
    _gravar(p / "analise" / "shorts_candidatos.json", ["estragado"])
    assert cc.lista(p) == []


# ------------------------------------------------------------------ a resposta unica (copiar e colar, ponte de automacao)
def test_resposta_unica_no_formato_novo_e_no_antigo():
    from shorts import cortes_com_claude as cc
    from shorts.pedido_cortes import FORMATO, texto_pedido

    validar = cc.validador(3600, CFG)
    antigo = {"inicio": "00:01:00", "fim": "00:01:30", "titulo": "x", "nota": 7}
    gancho_antigo = {**antigo, "abertura": {"inicio": "00:01:20", "fim": "00:01:25"}}
    assert validar({"versao": 3, "cortes": [antigo, gancho_antigo]}) == []  # versao 3, sem nenhum campo novo
    exemplo = json.loads(FORMATO)
    assert validar(exemplo) == [] and exemplo["versao"] == ct.VERSAO
    # quem soma e o codigo, mesmo que o Claude some errado
    corte = {**exemplo["cortes"][0], "nota100": 99, "nota": 9.9}
    assert cc.juntar([{"cortes": [corte]}])["cortes"][0]["nota100"] == sum(corte["pontos"].values()) == 79
    assert cc.juntar([{"cortes": [antigo]}])["cortes"][0] == antigo
    entrega = {**corte, "abertura": {"inicio": "00:12:32", "fim": "00:12:34"}, "texto_tela": "caiu"}
    erros = validar({"cortes": [entrega]})
    assert len(erros) == 2 and "entrega o final" in erros[0] and "3 a 7 palavras" in erros[1]
    pedido = texto_pedido("live", Path("p"), Path("d.md"), {"shorts_nota_minima": 72, "shorts_explicacao_maxima": 12})
    for regra in ("virada (0 a 25)", "celular (0 a 15)", "Menos de 72", "mais de 12 segundos de explicação", '"texto_tela"',
                  "NUNCA mostra a virada", "humilha uma pessoa de verdade"):  # fmt: skip
        assert regra in pedido


# ------------------------------------------------------------------ o medidor (a medicao de verdade gasta a assinatura)
def test_medidor_conta_bons_armadilhas_e_ganchos_que_entregam(tmp_path, monkeypatch, capsys):
    import medir_escolha as medir
    from amostra_escolha import ClaudeFalso, falado, lance

    from nucleo import claude_local

    plantados = [{"nome": "queda", "bom": True, "inicio": 20.0, "fim": 50.0, "virada": 40.0},
                 {"nome": "menu", "bom": False, "inicio": 100.0, "fim": 130.0, "virada": None}]  # fmt: skip

    def corte(a, b, gancho=None):
        return {"inicio": a, "fim": b, "titulo": f"{a}", "abertura": gancho}

    entrega = {"inicio": "00:00:39", "fim": "00:00:41"}
    r = medir.conferir([corte(22, 48, entrega), corte(100, 125), corte(200, 230)], plantados, [(21.8, 22.3), (47, 48)])
    assert r == {"bons": ["queda"], "sem_virada": [], "armadilhas": ["menu"], "outros": ["200"], "corta_palavra": ["22"],
                 "gancho_entrega": ["queda"]}  # fmt: skip
    acaba_antes = medir.conferir([corte(20, 39)], plantados, [])
    assert acaba_antes["sem_virada"] == ["queda"] and not acaba_antes["bons"]
    # --plantados: a nota direto nos momentos plantados
    p = falado(tmp_path / "Live A", _frases(60))
    falso = ClaudeFalso([lance(20, 50, 41, "frase numero8 fala", 9), lance(100, 130, 121, "frase numero24 fala", 3)])
    monkeypatch.setattr(claude_local, "pedir_json", falso.pedir_json)
    notas = medir.nota_dos_plantados(p, {"plantados": plantados}, CFG)
    assert [(n["nome"], n["passou"]) for n in notas] == [("queda", True), ("menu", False)] and falso.passos() == [
        "nota"
    ]
    medir.mostrar_plantados(notas, [{"custo": 0.1}])
    assert "separa 1.00" in capsys.readouterr().out


# ------------------------------------------------------------------ kit ouro: a nota nova separa o bom do ruim?
def test_calibrar_com_o_kit_ouro(tmp_path, monkeypatch):
    """4 Shorts marcados: 3 numa live que ainda existe e 1 de um projeto apagado (o kit guardou so a fala)."""
    from amostra_escolha import ClaudeFalso, falado, lance

    from nucleo import claude_local
    from qualidade import kit_ouro
    from shorts import avaliar, calibrar

    shorts = tmp_path / "shorts"
    monkeypatch.setattr(kit_ouro, "PASTA_SHORTS", shorts)
    monkeypatch.setattr(kit_ouro, "ARQUIVO", tmp_path / "configuracoes" / "kit_ouro.json")
    falado(shorts / "Live A", _frases(240))

    def item(projeto, n, k, valor, **mais):
        a, b = 5.0 * k - 14, 5.0 * k + 4
        return {"id": f"{projeto}|{n}|{a:.1f}-{b:.1f}", "projeto": projeto, "numero": n, "inicio": a, "fim": b, "porque": "",
                "valor": valor, "titulo": f"{projeto} {n}", "texto": f"frase numero{k} fala do apagado",
                "corte": {"nota": 9}, **mais}  # fmt: skip

    # todos com 9 na nota antiga; o 4o ja foi escolhido com a nota nova (nao tem mais a antiga)
    itens = [item("Live A", 1, 20, "bom"), item("Live A", 2, 60, "ruim"), item("Live A", 3, 100, "ruim"),
             item("Apagada", 1, 7, "bom", corte={"nota": 8.8, "nota100": 88}), item("Live A", 4, 140, "pulado")]  # fmt: skip
    _gravar(kit_ouro.ARQUIVO, {"versao": 1, "itens": itens})
    lances = [*_lances(20, pontos=9), *_lances(60, pontos=5), *_lances(100, vetos=[{"tipo": "piada_interna"}])]
    falso = ClaudeFalso([*lances, lance(100, 118, 113, "frase numero7 fala", 8)])  # o do apagado, no projeto montado
    # o trecho 100 a 118 s da Live A nao esta no kit: so o projeto montado do apagado usa esse lance
    monkeypatch.setattr(claude_local, "pedir_json", falso.pedir_json)
    avisos = []
    assert calibrar.avaliar_o_kit(CFG, avisar=avisos.append) == 4 and falso.passos() == ["nota", "nota"]
    assert "Live A: 3 Short(s)" in avisos[0] and "apagados" in avisos[1]
    r = calibrar.comparar(CFG)
    assert (r["nova"]["bons"], r["nova"]["ruins"], r["nova"]["auc"]) == (2, 2, 1.0) and r["vetos"] == {
        "piada_interna": 1
    }
    assert r["antiga"]["auc"] == 0.5 and r["antiga"]["sem_nota"] == 1  # tudo 9: cara ou coroa
    assert r["nova"]["linha"] == 80
    texto = calibrar.texto_da_comparacao(r, CFG)
    assert "NOTA NOVA" in texto and "piada_interna 1" in texto
    # de novo: nada e pago outra vez. Mudou um peso: a soma muda na hora, tambem sem pedir
    assert calibrar.avaliar_o_kit(CFG) == 0 and len(falso.pedidos) == 2
    corte = {**itens[1]["corte"], **{k: itens[1][k] for k in ("projeto", "numero", "inicio", "fim")}}
    assert calibrar.nota_nova(corte, CFG) == 50 and calibrar.nota_nova({**corte, "numero": 7}, CFG) is None
    # mudou a regua: as notas de antes nao valem mais
    monkeypatch.setattr(avaliar, "REGUA", avaliar.REGUA + "\nregra nova")
    assert calibrar.nota_nova(corte, CFG) is None and calibrar.avaliar_o_kit(CFG) == 4 and len(falso.pedidos) == 4


# ------------------------------------------------------------------ quem mais le o cortes.json
def _so_um_vale(p):
    """Um corte que vale, uma sugestao que espera a nota, um reprovado e um que o dono fez no editor."""
    _gravar(p / "projeto.json", {"video": "x.mp4", "duracao": 600})
    _gravar(p / "cortes.json", {"versao": 4, "correcoes": {}, "escolhido": True, "cortes": [
        {"inicio": 10, "fim": 40, "titulo": "vale", "nota": 8, "nota100": 81, "virada": "00:00:25.0"},
        _da_serie(1, situacao="avaliar"),
        {"inicio": 200, "fim": 230, "titulo": "nao", "nota": 6, "descartado": True, "descartado_motivo": "nota 58"},
        {"inicio": 300, "fim": 330, "titulo": "dono", "origem": "editor", "virada": "00:09:00"},
    ]})  # fmt: skip


def test_quem_fica_de_fora_diz_o_motivo_certo():
    from shorts.gerar_shorts import por_que_fica_fora

    assert por_que_fica_fora({"descartado": True}) == "fora: voce excluiu"
    assert por_que_fica_fora({"descartado": True, "descartado_motivo": "nota 58"}) == "fora: nota 58"
    assert "esperando a nota" in por_que_fica_fora(_da_serie(1, situacao="avaliar"))
    assert por_que_fica_fora({"nota100": 71}) == "fora do maximo de Shorts (nota 7.1)"


def test_banco_e_comparacao_so_contam_o_corte_que_vale(tmp_path):
    from autoedit import banco_momentos
    from qualidade import comparar

    p = tmp_path / "ep"
    _so_um_vale(p)
    achados = banco_momentos._dos_cortes(p)
    assert [(m["id_no_projeto"], m["fonte"], m["pico"]) for m in achados] == [
        ("corte_01", "short", 25.0), ("corte_04", "manual", None)]  # fmt: skip
    comparar.limitar_cortes(p, 1)
    depois = _ler(p / "cortes.json")["cortes"]
    assert ct.escolhidos(depois, None) == {1} and ct.esperando(depois[1])


def test_cartao_do_projeto_so_com_sugestao_nao_diz_que_ja_escolheu(tmp_path):
    from interface_web import servidor

    p = tmp_path / "ep"
    _so_um_vale(p)
    assert servidor._resumo(p)["etapas"]["cortes"] is True
    _gravar(p / "cortes.json", {"versao": 4, "correcoes": {}, "cortes": [_da_serie(1, situacao="avaliar")]})
    assert servidor._resumo(p)["etapas"]["cortes"] is False
