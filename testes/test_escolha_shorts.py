# Testes da escolha dos Shorts em passos: os sinais viram pontos, o Claude (de mentira, em amostra_escolha.py) le e
# aponta os candidatos, a nota com criterio, os vetos, o juiz, os textos, a retomada, o cortes.json versao 4 e as
# funcoes das telas. Nenhum teste rapido daqui chama o Claude, o ffmpeg nem a internet.
import json
import re
from pathlib import Path

import pytest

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
    assert tipos({"vetos": [{"tipo": "achei feio", "por_que": "x"}]}) == []  # veto inventado nao vale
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
        por_que="MOTIVO DE QUEM ACHOU", olhar={"o_que": "ele cai num buraco", "tela": "mapa", "celular": "com zoom"}
    )
    pedido = avaliar.pedido_da_nota([c], mat)
    assert "[RISADA 3s]" in pedido and "NA TELA: ele cai num buraco; tela de mapa; no celular, só com zoom" in pedido
    assert "MOTIVO DE QUEM ACHOU" not in pedido and "[00:00:30.0] caiu tudo no buraco" in pedido
    assert "(depois)\n[00:00:45.0] agora outro assunto" in pedido and "de 0 a 10 em cada critério" in pedido
    for criterio in avaliar.PESOS:  # a mesma regua, com ancora alta, media e baixa em cada criterio
        parte = avaliar.REGUA.split(f'"{criterio}"')[1].split("\n1.")[0].split("\n   ")
        assert [x.split(":")[0] for x in parte[1:4]] == ["9 ou 10", "5", "0 a 2"]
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
