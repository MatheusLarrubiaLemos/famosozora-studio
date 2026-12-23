# O QUE OS NUMEROS DO CANAL ENSINAM (canal/aprender.py): a nota dos Shorts (sugestao, aceitar, agora nao, desfazer), onde o
# publico sai e volta nos videos longos, o que vai no pedido do Claude e o que some quando o canal e desligado.
import json
import random
import time

import pytest

from canal import aprender, coletar, guarda, hoje, numeros, videos
from interface_web import acoes
from interface_web import canal as tela
from nucleo import comum
from publicacao import rascunhos  # noqa: F401 (guarda a pasta dos projetos ao abrir: tem que ser antes da troca)
from videos_longos import aprendizado_serie, serie_melhores  # noqa: F401

relogio = {}
CRITERIOS = ("virada", "entende", "prende", "reacao", "celular")


@pytest.fixture
def pasta(monkeypatch, tmp_path):
    cfg = {"canal_contas": True}
    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path / "trabalho")
    monkeypatch.setattr(comum, "PASTA_SHORTS", tmp_path / "trabalho" / "shorts")
    monkeypatch.setattr(aprendizado_serie, "ARQUIVO", tmp_path / "aprendizado_melhores.json")
    monkeypatch.setattr(comum, "salvar_config", cfg.update)
    monkeypatch.setattr(comum, "carregar_config", lambda: cfg)
    monkeypatch.setattr(tela, "_config", lambda: cfg)
    monkeypatch.setattr(tela, "_hoje", {"em": 0.0, "lista": []})
    monkeypatch.setattr(aprender, "_agora", lambda: relogio["agora"])
    relogio["agora"] = "2026-12-23T12:00:00+00:00"
    aprender._conta.clear()
    comum.PASTA_SHORTS.mkdir(parents=True)
    return tmp_path / "trabalho"


def _short(sorte, manda="prende", forca=1.6, **mais):
    """Um Short inventado: as notas sobem juntas (corte bom e bom em tudo), e o publico segue o criterio que manda."""
    geral = sorte.gauss(0, 1)
    notas = {c: max(0, min(10, round(7 + 0.8 * geral + 1.1 * sorte.gauss(0, 1)))) for c in CRITERIOS}
    base = forca * (notas[manda] - 7) + sorte.gauss(0, 1)
    return {"notas": notas, "duracao": round(sorte.uniform(20, 55), 1), "passou": 62 + 5 * base, "assistido": 75 + 6 * base,
            "ficou": None, **mais}  # fmt: skip


def _publicar(quantos, primeiro=0, semente=1, escolhido="2026-01-01T00:00:00+00:00", **como):
    """Grava 'quantos' Shorts publicados, com a nota do Studio e 7 dias de numeros."""
    sorte = random.Random(semente)
    guardados, dados = aprender._ler(aprender.NOTAS).get("shorts") or {}, numeros.ler()
    for k in range(primeiro, primeiro + quantos):
        s, codigo = _short(sorte, **como), f"short{k:06d}"
        guardados[codigo] = {"notas": s["notas"], "duracao": s["duracao"], "escolhido_em": escolhido}
        dados["videos"][codigo] = {"no_ar": f"2026-{2 + k // 28:02d}-{1 + k % 28:02d}T15:00:00Z", "janelas": {"7": {
            "views": 1000, "ficaram": round(10 * s["passou"]), "media_pct": round(s["assistido"], 1)}}}  # fmt: skip
    aprender._gravar(aprender.NOTAS, {"shorts": guardados})
    numeros.gravar(dados)


# ------------------------------------------------------------------ a conta
def test_posicao_e_nao_valor():
    assert aprender.postos([10, 30, 20]) == [0, 1, 0.5]
    assert aprender.postos([5, 5, 9]) == [0.25, 0.25, 1]  # empatados dividem a posicao
    assert aprender.postos([10, 9_000_000, 20]) == aprender.postos([10, 30, 20])  # o que explodiu vale so "o primeiro"


def test_acha_o_criterio_que_manda_e_nao_inventa_quando_nao_ha_nenhum():
    sorte = random.Random(3)
    achado = aprender.quem_acerta([_short(sorte) for _ in range(40)], 400)
    assert achado["criterio"] == "prende" and achado["lado"] == 1 and achado["acaso"] <= aprender.ACASO
    falsos = 0
    for _ in range(40):
        a = aprender.quem_acerta([_short(sorte, forca=0) for _ in range(30)], 100)
        falsos += a["acaso"] <= aprender.ACASO
    assert falsos <= 6  # o esperado e 2 em 40


def test_video_que_explodiu_nao_muda_a_regra():
    lista = [_short(random.Random(9), forca=0) for _ in range(1)] + [
        _short(random.Random(k), forca=0.8) for k in range(39)
    ]
    antes = aprender.quem_acerta(lista, 200)
    primeiro = max(range(40), key=lambda k: lista[k]["passou"])
    lista[primeiro]["passou"] *= 50
    assert aprender.quem_acerta(lista, 200) == antes


def test_short_curto_nao_engana():
    """So a duracao manda no resultado, e a nota "celular" e maior nos curtos: sem descontar a duracao, "celular" ganharia."""
    sorte, lista = random.Random(5), []
    for _ in range(40):
        s = _short(sorte, forca=0)
        s["passou"] = s["assistido"] = 100 - s["duracao"] + sorte.gauss(0, 1)
        s["notas"]["celular"] = 10 if s["duracao"] < 37 else 5
        lista.append(s)
    achado = aprender.quem_acerta(lista, 400)
    assert achado["acaso"] > aprender.ACASO or achado["criterio"] != "celular"


def test_a_mesma_nota_em_todos_nao_ensina_nada():
    lista = [{"notas": dict.fromkeys(CRITERIOS, 7), "duracao": 30, "passou": k, "assistido": k} for k in range(40)]
    assert aprender.quem_acerta(lista, 50) is None


def test_peso_muda_no_maximo_dez_por_cento_e_soma_cem():
    pesos = {"virada": 25.0, "entende": 20.0, "prende": 20.0, "reacao": 20.0, "celular": 15.0}
    novo = aprender.pesos_novos(pesos, "prende", 1)
    assert 20 < novo["prende"] <= 22 and sum(novo.values()) == pytest.approx(100, abs=0.3) and novo["virada"] < 25
    assert 18 <= aprender.pesos_novos(pesos, "prende", -1)["prende"] < 20
    for _ in range(40):
        pesos = aprender.pesos_novos(pesos, "prende", 1)
    assert pesos["prende"] <= aprender.PESO_MAX and min(pesos.values()) > 5  # nunca manda sozinho


# ------------------------------------------------------------------ a sugestao
def test_so_sugere_com_trinta_shorts_e_nao_fica_olhando_todo_dia(pasta):
    _publicar(29)
    d = aprender.dos_shorts()
    assert d["sugestao"] is None and d["faltam"] == 1 and d["com_numero"] == 29
    _publicar(1, 29, semente=77)
    s = aprender.dos_shorts()["sugestao"]
    assert s["criterio"] == "prende" and s["lado"] == 1 and s["n"] == 30 and s["de"] == 20 < s["para"] <= 22
    assert s["alta"]["passou"] > s["baixa"]["passou"]
    _publicar(19, 30, semente=8, forca=0)  # os 19 seguintes dizem outra coisa: so contam na proxima conferencia
    d = aprender.dos_shorts()
    assert d["sugestao"] == s and d["faltam"] == 1
    _publicar(1, 49, semente=9, forca=0)
    d = aprender.dos_shorts()
    assert d["faltam"] == 20 and (d["sugestao"] is None or d["sugestao"]["n"] == 50)


def test_poucas_views_nao_contam(pasta):
    _publicar(30)
    dados = numeros.ler()
    dados["videos"]["short000003"]["janelas"]["7"]["views"] = 40
    numeros.gravar(dados)
    assert aprender.dos_shorts()["com_numero"] == 29


def test_aceitar_muda_o_peso_espera_vinte_novos_e_da_para_desfazer(pasta):
    _publicar(30)
    s = aprender.dos_shorts()["sugestao"]
    with pytest.raises(ValueError, match="mudaram"):
        aprender.aceitar("virada", 1)  # a tela estava com outra sugestao
    feito = aprender.aceitar(s["criterio"], s["lado"])
    assert comum.carregar_config()["shorts_pesos_nota"] == s["pesos"] and feito["antes"]["prende"] == 20
    d = aprender.dos_shorts()
    assert d["sugestao"] is None and d["faltam"] == 20 and d["ultimo"]["criterio"] == "prende" and d["depois"] is None
    _publicar(25, 30, semente=4)  # do estoque: escolhidos ANTES da mudanca, nao falam dela
    assert aprender.dos_shorts()["faltam"] == 20
    _publicar(20, 55, semente=5, escolhido="2027-01-01T00:00:00+00:00")
    relogio["agora"] = "2027-02-10T12:00:00+00:00"
    d = aprender.dos_shorts()
    assert d["faltam"] == 20 and d["depois"]["melhor"] in (True, None) and d["depois"]["depois"]["passou"]
    aprender.desfazer()
    assert comum.carregar_config()["shorts_pesos_nota"]["prende"] == 20
    d = aprender.dos_shorts()
    assert (
        d["ultimo"] is None and d["feitos"][0]["desfeito"] and d["sugestao"] is None
    )  # desfazer tambem abre um ciclo novo
    with pytest.raises(ValueError, match="desfazer"):
        aprender.desfazer()


def test_desfazer_nao_passa_por_cima_do_que_o_dono_mudou_a_mao(pasta):
    _publicar(30)
    s = aprender.dos_shorts()["sugestao"]
    aprender.aceitar(s["criterio"], s["lado"])
    comum.salvar_config({"shorts_pesos_nota": {"virada": 40}})
    with pytest.raises(ValueError, match="outro caminho"):
        aprender.desfazer()
    assert comum.carregar_config()["shorts_pesos_nota"] == {"virada": 40}


def test_se_piorou_sugere_voltar(pasta):
    _publicar(30)
    s = aprender.dos_shorts()["sugestao"]
    aprender.aceitar(s["criterio"], s["lado"])
    _publicar(20, 30, semente=6, escolhido="2027-01-01T00:00:00+00:00")
    dados = numeros.ler()
    for k in range(30, 50):  # os escolhidos depois seguraram bem menos
        semana = dados["videos"][f"short{k:06d}"]["janelas"]["7"]
        semana.update(ficaram=round(semana["ficaram"] * 0.6), media_pct=semana["media_pct"] * 0.6)
    numeros.gravar(dados)
    d = aprender.dos_shorts()
    assert (
        d["depois"]["melhor"] is False and d["sugestao"]["tipo"] == "voltar" and d["sugestao"]["pesos"]["prende"] == 20
    )
    aprender.aceitar(d["sugestao"]["criterio"], d["sugestao"]["lado"])
    assert comum.carregar_config()["shorts_pesos_nota"]["prende"] == 20 and aprender.ajustes()["feitos"][0]["desfeito"]


def test_agora_nao_so_volta_na_proxima_conferencia(pasta):
    _publicar(30)
    assert aprender.dos_shorts()["sugestao"]
    aprender.recusar()
    assert aprender.dos_shorts()["sugestao"] is None
    _publicar(19, 30, semente=1)
    assert aprender.dos_shorts()["sugestao"] is None
    _publicar(1, 49, semente=2)
    assert aprender.dos_shorts()["sugestao"]["criterio"] == "prende"


def _finais(pasta, quantos, vantagem, semente=4):
    """Shorts alternando os dois finais, o seco com 'vantagem' a mais no quanto segura."""
    _publicar(quantos, forca=0, semente=semente)
    guardados, dados = aprender._ler(aprender.NOTAS)["shorts"], numeros.ler()
    for k, codigo in enumerate(sorted(guardados)):
        guardados[codigo]["final"] = ("seco", "inscreva")[k % 2]
        semana = dados["videos"][codigo]["janelas"]["7"]
        semana["inscritos"] = 1 + k % 2
        if k % 2 == 0:
            semana.update(ficaram=round(semana["ficaram"] + 10 * vantagem), media_pct=semana["media_pct"] + vantagem)
    aprender._gravar(aprender.NOTAS, {"shorts": guardados})
    numeros.gravar(dados)


def test_compara_os_dois_finais_e_o_dono_decide(pasta):
    _finais(pasta, 29, 12)
    f = aprender.dos_shorts()["final"]
    assert f["faltam"] == 1 and not f["medidas"] and f["n"] == {"seco": 15, "inscreva": 14}
    _finais(pasta, 40, 12)
    d = aprender.dos_shorts()
    f = d["final"]
    assert f["melhor"] == "seco" and f["decidir"] and f["medidas"]["inscreva"]["inscritos_mil"] == 2
    assert d["sugestao"] is None  # um teste por vez: a nota espera o final ser resolvido
    r = acoes.executar("canal_final", {"valor": "seco"})["shorts"]["final"]
    assert comum.carregar_config()["shorts_final"] == "seco" and r["valor"] == "seco" and not r["decidir"]
    assert "Escolha" in acoes.executar("canal_final", {"valor": "outro"})["aviso"]


def test_finais_iguais_nao_viram_conclusao(pasta):
    certos = 0
    for semente in range(20):
        _finais(pasta, 30, 0, semente)
        aprender._conta.clear()
        certos += aprender.dos_shorts()["final"]["melhor"] is None
    assert certos >= 16  # o esperado: o acaso engana em 1 de cada 20


def test_arquivos_estragados_nao_derrubam(pasta):
    _publicar(30)
    for nome in (aprender.AJUSTES, aprender.APRENDIDO, aprender.NOTAS):
        (pasta / "canal" / nome).write_text(
            '{"feitos": 3, "recusado": [], "videos": [1], "shorts": "x"}', encoding="utf-8"
        )
    assert aprender.dos_shorts()["com_numero"] == 0 and aprender.das_series() == {} and aprender.para_o_episodio() == ""
    (pasta / "canal" / aprender.AJUSTES).write_text("{", encoding="utf-8")
    assert aprender.ajustes() == {"feitos": [], "recusado": {}}


# ------------------------------------------------------------------ as notas guardadas de cada Short
def test_guarda_a_nota_do_short_mesmo_sem_o_peso_da_epoca(pasta):
    p = comum.PASTA_SHORTS / "Live A"
    (p / "edicao_shorts").mkdir(parents=True)
    notas = {"virada": 9, "entende": 8, "prende": 6, "reacao": 7, "celular": 10}
    cortes = [{"inicio": 1, "fim": 31, "titulo": "Novo", "notas": notas, "avaliado_em": "2026-12-01T10:00:00+00:00"},
              {"inicio": 50, "fim": 80, "titulo": "A mao", "pontos": {"virada": 25, "entende": 10, "prende": 20, "reacao": 0, "celular": 7.5}},
              {"inicio": 90, "fim": 120, "titulo": "Antigo", "nota": 7}]  # fmt: skip
    comum.gravar_json(p / "cortes.json", {"versao": 4, "cortes": cortes})
    for n in (1, 2, 3):
        comum.gravar_json(p / "edicao_shorts" / f"{n:02d}_sugestao.json", {"corte": {"total": 33.5}})
    comum.gravar_json(p / "edicao_shorts" / "02_conferido.json", {"final": "seco"})
    onde = {f"c{n}": {"tipo": "short", "projeto": "Live A", "id": "", "n": n} for n in (1, 2, 3, 9)}
    onde["longo"] = {"tipo": "longo", "projeto": "Live A", "id": "", "n": None}
    assert aprender.anotar_shorts(onde) == 2  # o antigo nao tem nota por criterio; o 9 nao existe
    guardados = aprender._ler(aprender.NOTAS)["shorts"]
    assert guardados["c1"] == {"notas": notas, "duracao": 33.5, "escolhido_em": "2026-12-01T10:00:00+00:00"}
    assert guardados["c2"]["notas"] == {"virada": 10, "entende": 5, "prende": 10, "reacao": 0, "celular": 5}
    assert guardados["c2"]["final"] == "seco"
    assert guardados["c2"]["escolhido_em"].startswith("20")  # a data do Short feito
    import shutil

    shutil.rmtree(p)
    assert aprender.anotar_shorts(onde) == 0 and set(aprender._ler(aprender.NOTAS)["shorts"]) == {"c1", "c2"}


# ------------------------------------------------------------------ os videos longos
def _curva(quedas=(), picos=()):
    out, y = [], 1.0
    for k in range(100):
        y *= 1 - 0.08 * 0.7**k - 0.004 - (0.12 if k in quedas else 0)
        out.append([(k + 1) / 100, round(y * (1.35 if k in picos else 1), 4), 0.5])
    return out


def _no_canal(codigo, curva, duracao=1000, views=3000, descricao=""):
    """Um video longo na lista do canal, com a curva dele."""
    lista = videos.guardados()
    lista["videos"].append({"codigo": codigo, "titulo": f"Vídeo {codigo}", "descricao": descricao, "duracao": duracao,
                            "formato": "longo", "no_ar": "2026-11-01T15:00:00Z"})  # fmt: skip
    comum.gravar_json(pasta_do_canal() / videos.ARQUIVO, {**lista, "atualizado_em": "2026-12-23T12:00:00+00:00"})
    dados = numeros.ler()
    dados["videos"][codigo] = {"no_ar": "2026-11-01T15:00:00Z", "janelas": {"28": {"views": views}},
                               "curva": {"dias": 28, "pontos": curva}}  # fmt: skip
    numeros.gravar(dados)


def pasta_do_canal():
    comum.PASTA_CANAL.joinpath("canal").mkdir(parents=True, exist_ok=True)
    return comum.PASTA_CANAL / "canal"


def _episodio(nome):
    """Um projeto de episodio: 600 s jogando, 100 s de tela parada e 300 s de resultado."""
    p = comum.PASTA_SHORTS / nome
    (p / "analise").mkdir(parents=True)
    (p / "episodio").mkdir()
    blocos = [
        (0, 600, "progresso", "anda"),
        (600, 700, "tempo_morto", "arruma o menu"),
        (700, 1000, "desfecho", "ganha"),
    ]
    comum.gravar_json(p / "analise" / "fala.json", {"blocos": [
        {"id": f"b{k}", "inicio": a, "fim": b, "papel": papel, "resumo": r} for k, (a, b, papel, r) in enumerate(blocos)]})  # fmt: skip
    comum.gravar_json(p / "episodio" / "episodio.json", {"duracao": 1000, "mapa": [[0, 1000, 0, 1]], "capitulos": []})
    return p


def test_onde_o_publico_sai_e_volta_nos_episodios(pasta):
    onde = {}
    for k in range(20):
        _episodio(f"Ep {k}")
        _no_canal(f"longo{k:06d}", _curva(quedas=(64,), picos=(80, 81) if k % 2 else ()))
        onde[f"longo{k:06d}"] = {"tipo": "longo", "projeto": f"Ep {k}", "id": "", "n": None}
    aprender.medir(dict(list(onde.items())[:19]), avisar=lambda _t: None)
    assert aprender.por_trecho("episodio")["videos"] == 19 and aprender.para_o_episodio() == ""  # ainda nao e regra
    aprender.medir(onde, avisar=lambda _t: None)
    t = aprender.por_trecho("episodio")
    linhas = {x["papel"]: x for x in t["linhas"]}
    assert t["videos"] == 20 and t["linhas"][0]["papel"] == "tempo_morto"
    assert linhas["tempo_morto"]["diz"] == "sai" and linhas["tempo_morto"]["sai"] == 20
    assert linhas["desfecho"]["diz"] == "volta" and linhas["progresso"]["diz"] == ""
    texto = aprender.para_o_episodio()
    assert "saiu mais em: tempo parado (20 vezes" in texto and "voltou para ver de novo: resultado" in texto
    from videos_longos import pedido_edicao

    assert "é pista, não regra" in pedido_edicao.criterios()
    comum.salvar_config({"canal_contas": False})
    assert "O que o público fez" not in pedido_edicao.criterios()


def test_o_que_foi_aprendido_fica_quando_o_projeto_some(pasta):
    _episodio("Ep")
    _no_canal("longo000000", _curva(quedas=(64,)))
    onde = {"longo000000": {"tipo": "longo", "projeto": "Ep", "id": "", "n": None}}
    aprender.medir(onde, avisar=lambda _t: None)
    aprender.medir({}, avisar=lambda _t: None)
    assert aprender.por_trecho("episodio")["videos"] == 1


def test_queda_em_poucos_videos_nao_vira_conclusao():
    linhas = [
        {"grupo": "episodio", "tempo": {"progresso": 900, "conversa": 100}, "sai": {"conversa": 6}, "volta": {}}
    ] * 4
    import unittest.mock as mock

    with mock.patch.object(aprender, "_ler", lambda nome: {"videos": dict(enumerate(linhas))}):
        assert all(x["diz"] == "" for x in aprender.por_trecho("episodio")["linhas"])
    with mock.patch.object(aprender, "_ler", lambda nome: {"videos": dict(enumerate(linhas * 2))}):
        assert {x["papel"]: x["diz"] for x in aprender.por_trecho("episodio")["linhas"]}["conversa"] == "sai"


# ------------------------------------------------------------------ as series
def _serie(pasta_serie="Série X"):
    p = comum.PASTA_SHORTS / pasta_serie
    p.mkdir(parents=True)
    comum.gravar_json(p / "projeto.json", {"serie": "Jogo Y"})
    momentos = [("ep01_01", 0, 300, "falha", "Cai no lava"), ("ep01_02", 300, 600, "papo", "Fala do boleto"),
                ("ep02_01", 600, 1000, "vitoria", "Vence o chefe")]  # fmt: skip
    comum.gravar_json(p / "melhores.json", {"videos": [{"id": "completo", "titulo": "T", "duracao": 1000, "momentos": [
        {"id": i, "inicio_video": a, "fim_video": b, "tipo": t, "titulo": nome, "trecho": [a + 50, b + 50]}
        for i, a, b, t, nome in momentos]}]})  # fmt: skip
    return p


def test_serie_aprende_sozinha_com_quedas_e_picos(pasta):
    _serie()
    _no_canal("longoserie1", _curva(quedas=(45,), picos=(75, 76)))
    aprender.medir(
        {"longoserie1": {"tipo": "longo", "projeto": "Série X", "id": "completo", "n": None}}, lambda _t: None
    )
    s = aprender.das_series()["Jogo Y"]
    assert [q["titulo"] for q in s["quedas"]] == ["Fala do boleto"] and s["quedas"][0]["duracao"] == 300
    assert [q["titulo"] for q in s["picos"]] == ["Vence o chefe"]
    texto = aprendizado_serie.resumo("Jogo Y")
    assert "foi embora ou pulou em (é pista, não regra): papo (1x)" in texto and "voltou para ver de novo em" in texto
    assert 'em "Fala do boleto" (papo, 300 s)' in texto and "- pico de" in texto


def test_o_que_o_claude_leu_a_mao_continua_valendo(pasta):
    velha = {"id": "e1", "tipo": "luta", "titulo": "Luta longa", "queda": 9.0, "duracao": 200.0, "nota": "sem reação"}
    comum.gravar_json(aprendizado_serie.ARQUIVO, {"versao": 1, "series": {"Jogo Y": {"jogo": "Jogo Y", "quando": "2026-11-01", "quedas": [
        {**velha, "video": "parte1"}, {**velha, "titulo": "Lida de novo", "video": "completo"}]}}})  # fmt: skip
    antes = aprendizado_serie.ARQUIVO.read_text(encoding="utf-8")
    _serie()
    _no_canal("longoserie1", _curva(quedas=(45,)))
    aprender.medir(
        {"longoserie1": {"tipo": "longo", "projeto": "Série X", "id": "completo", "n": None}}, lambda _t: None
    )
    texto = aprendizado_serie.resumo("Jogo Y")
    assert "Luta longa" in texto and "sem reação" in texto and "Fala do boleto" in texto
    assert "Lida de novo" not in texto  # deste video, vale o que o Studio mediu
    assert aprendizado_serie.ARQUIVO.read_text(encoding="utf-8") == antes  # e o arquivo do que foi lido a mao nao muda
    comum.salvar_config({"canal_contas": False})
    texto = aprendizado_serie.resumo("Jogo Y")
    assert "Lida de novo" in texto and "Fala do boleto" not in texto


# ------------------------------------------------------------------ o comeco, o que se apaga e a coleta
def test_comeco_de_cada_formato(pasta):
    lista, dados = [], {}
    for k in range(6):
        lista.append({"codigo": f"s{k}", "formato": "short", "duracao": 30})
        pontos = [[(i + 1) / 100, 0.5 + 0.05 * k, 0.5] for i in range(100)]
        dados[f"s{k}"] = {"janelas": {"28": {"views": 500}}, "curva": {"dias": 28, "pontos": pontos}}
    dados["s5"]["janelas"]["28"]["views"] = 20  # pouca gente: fica fora
    c = aprender.comecos(lista, dados)["short"]
    assert c["segundos"] == 3 and c["videos"] == 5 and c["meio"] == 60 and c["mais"][0] == ("s4", 70.0)
    assert c["menos"][0] == ("s0", 50.0)
    assert aprender.comecos(lista[:4], dados) == {}


def test_desligar_apaga_as_contas_e_guarda_o_que_e_do_studio(pasta):
    _publicar(30)
    aprender.recusar()
    aprender.medir({}, lambda _t: None)
    guarda.apagar_tudo()
    ficou = {p.name for p in (pasta / "canal").iterdir()}
    assert ficou == {aprender.NOTAS, aprender.AJUSTES}


def test_coleta_aprende_no_fim_e_um_erro_ali_nao_a_estraga(pasta, monkeypatch, capsys):
    chamou = []
    monkeypatch.setattr(coletar, "coletar", lambda: {"videos": 3, "novos": 1, "erros": 0})
    monkeypatch.setattr(aprender, "depois_da_coleta", lambda: chamou.append(1))
    coletar.main()
    monkeypatch.setattr(aprender, "depois_da_coleta", lambda: 1 / 0)
    coletar.main()
    texto = capsys.readouterr().out
    assert chamou == [1] and texto.count("Pronto. 3 vídeos no canal") == 2 and "[AVISO] Não consegui aprender" in texto


def test_sem_as_contas_so_guarda_as_notas(pasta, monkeypatch):
    monkeypatch.setattr("canal.partes.projetos", lambda: {})
    comum.salvar_config({"canal_contas": None})
    aprender.depois_da_coleta(lambda _t: None)
    assert not (pasta / "canal" / aprender.APRENDIDO).exists()
    comum.salvar_config({"canal_contas": True})
    aprender.depois_da_coleta(lambda _t: None)
    assert (pasta / "canal" / aprender.APRENDIDO).exists()


# ------------------------------------------------------------------ a tela
def test_janela_do_que_o_studio_aprendeu(pasta, monkeypatch):
    _publicar(30)
    r = acoes.executar("canal_aprendido", {})
    s = r["shorts"]["sugestao"]
    assert r["criterios"]["prende"] == "Prende em 2 segundos" and s["criterio"] == "prende"
    assert r["trechos"]["episodio"]["videos"] == 0 and r["comecos"] == {}
    json.dumps(r)
    assert [i["codigo"] for i in hoje._aprendizado()] == ["aprendizado"]
    r = acoes.executar("canal_peso", {"fazer": "aceitar", "criterio": "prende", "lado": 1})
    assert r["shorts"]["pesos"]["prende"] == s["para"] and r["shorts"]["sugestao"] is None and hoje._aprendizado() == []
    r = acoes.executar("canal_peso", {"fazer": "desfazer"})
    assert r["shorts"]["pesos"]["prende"] == 20
    assert "desfazer" in acoes.executar("canal_peso", {"fazer": "desfazer"})["aviso"]
    comum.salvar_config({"canal_contas": False})
    assert "desligadas" in acoes.executar("canal_aprendido", {})["aviso"] and hoje._aprendizado() == []


def test_aceitar_as_contas_ja_aprende_com_os_numeros_guardados(pasta, monkeypatch):
    monkeypatch.setattr("canal.partes.projetos", lambda: {})
    acoes.executar("canal_contas", {"sim": False})
    assert not (pasta / "canal" / aprender.APRENDIDO).exists()
    acoes.executar("canal_contas", {"sim": True})
    for _ in range(100):
        if (pasta / "canal" / aprender.APRENDIDO).exists():
            break
        time.sleep(0.05)
    assert (pasta / "canal" / aprender.APRENDIDO).exists()
