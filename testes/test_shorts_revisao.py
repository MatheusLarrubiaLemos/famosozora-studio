# ruff: noqa: F811  (as fixtures vem de outro teste)
# O QUE A REVISAO DOS SHORTS ACHOU (1.22.0): trecho publicado que voltava, cortes mudando no meio da geracao, veto escrito de
# outro jeito, gancho com a frase da piada, legenda pela metade... O Claude e de mentira.
import sys

import pytest
from amostra_escolha import ClaudeFalso, falado
from test_escolha_shorts import (  # noqa: F401 (fila_vazia e fixture)
    CFG,
    _da_serie,
    _escolher,
    _frases,
    _gravar,
    _lances,
    _ler,
    _live_com_lances,
    _material,
    _som,
    fila_vazia,
)

from shorts import avaliar, escolha, juiz, texto_final
from shorts import cortes as ct
from shorts import plano_visual as pv


def cand(a, b, v, **k):
    return {
        "id": "C01",
        "inicio": a,
        "fim": b,
        "virada": v,
        "titulo": "t",
        "por_que": "p",
        "fontes": ["claude"],
        "pontos": [],
        "chance": 5,
        "garantido": False,
        **k,
    }


def resp(a, b, v, prova, **k):
    return {
        "id": "C01",
        "inicio": a,
        "fim": b,
        "virada": v,
        "prova": prova,
        "explicacao_s": 2,
        "vetos": [],
        "motivo": "m",
        "pontos": dict.fromkeys(avaliar.PESOS, 9),
        **k,
    }


@pytest.fixture
def mat(tmp_path):
    return _material(falado(tmp_path / "live", _frases(240), eventos=[_som("risada", 107, 2)]))


def test_gancho_nao_pode_conter_a_frase_da_piada(mat):
    # a frase da piada e dita em 101,0-102,4; o Claude pos a virada em 104,5 (menos de 3 s depois: aceito)
    c = avaliar.conferir(cand(86, 112, 101), resp(86, 112, 104.5, "frase numero20 fala"), mat, [])
    corte = texto_final.montar_corte(
        {**c, "situacao": "aprovado"},
        {"titulo": "t", "legenda": "x", "abertura": {"inicio": 101.0, "fim": 103.2}},
        mat,
        "n",
        [],
    )
    ab = corte["abertura"]
    assert not ab or "numero20" not in mat.fala(
        *[__import__("nucleo.comum", fromlist=["x"]).ler_tempo(ab[k]) for k in ("inicio", "fim")]
    )


@pytest.mark.parametrize(
    "vetos",
    [
        ["crueldade"],
        [{"tipo": "Crueldade", "por_que": "x"}],
        [{"tipo": "piada interna", "por_que": "x"}],
        {"tipo": "crueldade", "por_que": "x"},
        [{"veto": "crueldade", "por_que": "x"}],
    ],
)
def test_veto_escrito_de_outro_jeito_vale_ou_e_pedido_de_novo(mat, vetos):
    r = resp(86, 112, 101, "frase numero20 fala", vetos=vetos)
    v = avaliar.validar_notas(["C01"])
    assert v({"avaliacoes": [r]}) or not avaliar.passou(avaliar.conferir(cand(86, 112, 101), r, mat, []), CFG)


@pytest.mark.parametrize("x", ["25 segundos", "25s", "25,5"])
def test_explicacao_escrita_com_letras_ainda_veta(mat, x):
    r = resp(86, 112, 101, "frase numero20 fala", explicacao_s=x)
    assert avaliar.validar_notas(["C01"])({"avaliacoes": [r]}) or not avaliar.passou(
        avaliar.conferir(cand(86, 112, 101), r, mat, []), CFG
    )


@pytest.mark.parametrize("prova", ["aqui", "fala", "[O DONO MARCOU: risada]", "[SILÊNCIO 2s]", "tela: morreu"])
def test_prova_que_nao_prova_nada(tmp_path, prova):
    p = falado(
        tmp_path / "live", _frases(240), eventos=[_som("silencio", 103.2, 2)], marcas=[{"t": 104, "tipo": "risada"}]
    )
    c = avaliar.conferir(cand(86, 112, 101), resp(86, 112, 101, prova), _material(p), [])
    assert not avaliar.passou(c, CFG), c["prova_tipo"]


def test_publicado_e_depois_excluido_nao_volta_pela_troca(tmp_path, monkeypatch):
    from nucleo import limpeza
    from publicacao import fila
    from publicacao.horario import agora
    from shorts import cortes_com_claude as cc

    quais = _lances(20, 60)
    p = _live_com_lances(tmp_path / "live", quais)
    cc.salvar_cortes(p, _escolher(p, ClaudeFalso(quais), monkeypatch))
    n = next(c["short"] for c in cc.lista(p) if c["titulo"] == "Lance 20")
    f = p / "prontos" / f"{n:02d} - Lance 20.mp4"
    f.write_bytes(b"x")
    fila.adicionar([{**fila.novo_item("short", p.name, f, "t", agora(), n=n), "status": "publicado"}])
    assert ct.em_uso(p)[n] == "publicado"
    monkeypatch.setattr(limpeza, "mandar_para_lixeira", lambda q: [x.unlink() for x in q] or True)
    limpeza.excluir_short(p, n, f.name)  # o dono libera espaco; continua no YouTube
    assert ct.em_uso(p)[n] == "publicado"
    c = next(c for c in cc.lista(p) if c["titulo"] == "Lance 20")
    with pytest.raises(RuntimeError):
        cc.trocar(p, 0, c["id"], "live", CFG, [], None)


def test_virada_ja_publicada_nao_volta_com_pontas_diferentes(mat):
    # publicado: 60-103,5 (virada 101). Novo: 98-135, a mesma virada dentro, repetida
    r = resp(98, 135, 101, "frase numero20 fala")
    c = avaliar.conferir(cand(98, 135, 101), r, mat, [(60.0, 104.0, "ja foi publicado (Short 1)")])
    assert not avaliar.passou(c, CFG)


def test_sem_repetidos_tres_seguidos():
    def f(i, a, b, n):
        return {"id": i, "inicio": a, "fim": b, "nota100": n}

    out = escolha._sem_repetidos([f("A", 0, 58, 90), f("B", 33, 90, 70), f("C", 34, 56, 80)])
    assert not any(
        ct.mesmo_trecho(x["inicio"], x["fim"], y["inicio"], y["fim"]) for x in out for y in out if x is not y
    )


def test_tags_em_texto(mat):
    c = avaliar.conferir(cand(86, 112, 101), resp(86, 112, 101, "frase numero20 fala"), mat, [])
    corte = texto_final.montar_corte(c, {"titulo": "t", "legenda": "x", "tags": "bike, bully, tombo"}, mat, "n", [])
    assert all(len(t) > 1 for t in corte["tags"])


@pytest.mark.parametrize("parte", [0.25, 0.5, 0.75])
def test_legenda_pela_metade_nao_apaga_o_que_foi_dito(mat, parte):
    from shorts import legendas

    ditas = [{"i": i, "f": f, "p": p} for i, f, p in mat.palavras_em(86, 112)]
    meia = " ".join(w["p"] for w in ditas[: int(len(ditas) * parte)])
    r = {
        "textos": [
            {
                "id": "C01",
                "titulo": "t",
                "youtube_titulo": "t",
                "youtube_descricao": "{link}",
                "texto_tela": "ele tinha um plano",
                "legenda": meia,
            }
        ]
    }
    assert not texto_final.validar_textos([cand(86, 112, 101, prova="x")])(r)  # o validador aceitou
    sai = legendas.alinhar([dict(w) for w in ditas], meia)
    assert len(sai) >= 0.9 * len(ditas)


def test_violencia_grafica_longe_da_virada(mat):
    c = {
        **avaliar.conferir(cand(86, 112, 101), resp(86, 112, 101, "frase numero20 fala"), mat, []),
        "olhar": {"visivel": "sim", "violencia": "grafica", "tela": "acao", "celular": "sim"},
    }
    e = texto_final._efeitos([{"tipo": "risada", "tempo": 107.0, "prova": "frase numero21 fala"}], c, mat)
    assert not e


def test_juiz_trecho_repetido_nao_derruba(mat):
    class C:
        def pedir_varios(self, passo, pares, ao=None):
            out = []
            for pedido, validar in pares:
                nome = "V1" if "===== V1" in pedido else "T1"
                d = {"pares": [], "trechos": [{"id": nome, "mandaria": "sim, claro"}, {"id": nome, "mandaria": "sim"}]}
                assert not validar(d)
                out.append(d)
            return out

    juiz.julgar([{**cand(86, 112, 101), "nota100": 80}], mat, C())


def test_sugestao_antiga_ja_gerada_nao_deixa_dois_videos_com_o_mesmo_numero(tmp_path, monkeypatch):
    from nucleo import claude_local

    p = falado(tmp_path / "live", _frases(240))
    quais = _lances(20)
    a, b = 86, 104
    _gravar(
        p / "cortes.json",
        {
            "versao": 3,
            "correcoes": {},
            "cortes": [{**_da_serie(1), "inicio": a, "fim": b, "titulo": "Titulo da serie"}],
        },
    )
    velho = p / "prontos" / "01 - Titulo da serie.mp4"
    velho.write_bytes(b"velho")
    monkeypatch.setattr(claude_local, "pedir_json", ClaudeFalso(quais).pedir_json)
    novo = _ler(p / "cortes.json")["cortes"][0]
    nome = pv.nome_do_arquivo(novo, 1)
    assert not velho.exists() or nome == velho.name


def test_sugestao_antiga_gerada_e_reprovada(tmp_path, monkeypatch):
    from nucleo import claude_local
    from shorts import cortes_com_claude as cc

    p = falado(tmp_path / "live", _frases(240))
    quais = _lances(20, pontos=2)
    _gravar(
        p / "cortes.json",
        {
            "versao": 3,
            "correcoes": {},
            "cortes": [{**_da_serie(1), "inicio": 86, "fim": 104, "titulo": "Titulo da serie"}],
        },
    )
    velho = p / "prontos" / "01 - Titulo da serie.mp4"
    velho.write_bytes(b"velho")
    monkeypatch.setattr(claude_local, "pedir_json", ClaudeFalso(quais).pedir_json)
    cc.avaliar_sugestoes(p, "live", CFG, [], None, None)

    c = _ler(p / "cortes.json")["cortes"][0]
    assert not (c.get("descartado") and velho.exists())


@pytest.mark.parametrize("acao", ["trocar", "escolher de novo"])
def test_mexer_nos_cortes_com_a_geracao_rodando(tmp_path, monkeypatch, acao):
    """O Gerar le os cortes no comeco. No meio do 1o Short o dono troca o 2o (ou os cortes sao escolhidos de novo)."""
    from shorts import cortes_com_claude as cc
    from shorts import gerar_shorts as g

    quais = _lances(20, 60, 100)
    p = _live_com_lances(tmp_path / "live", quais)
    cc.salvar_cortes(p, _escolher(p, ClaudeFalso(quais), monkeypatch))
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    _gravar(p / "projeto.json", {**_ler(p / "projeto.json"), "video": str(v)})
    feitos = []
    monkeypatch.setattr(g, "preparar_ferramentas", lambda proj: {"dur_video": 1300, "cod": "x264"})
    monkeypatch.setattr(g, "legendas_do_corte", lambda *a: ([], None))
    monkeypatch.setattr(g, "edicao_do_corte", lambda *a, **k: {})
    monkeypatch.setattr(g.banco_momentos, "guardar_projeto", lambda p: None)

    def render(proj, ferr, c, m, b, t, destino, ed=None):
        destino.write_bytes(c["titulo"].encode())
        feitos.append(c["titulo"])
        if len(feitos) == 1:
            if acao == "trocar":
                ct.descartar_corte(p, 2)  # o que trocar() faz com um Short sem .mp4
            else:
                cc.salvar_cortes(
                    p,
                    {
                        "cortes": [
                            {"inicio": 500 + 40 * k, "fim": 520 + 40 * k, "titulo": f"novo {k}"} for k in range(3)
                        ]
                    },
                )
        return True

    monkeypatch.setattr(g, "renderizar_corte", render)
    monkeypatch.setitem(g.CFG, "shorts_preparar_enquanto_renderiza", False)
    monkeypatch.setattr(sys, "argv", ["x", str(p)])
    g.main()
    agora = _ler(p / "cortes.json")["cortes"]
    vale = ct.escolhidos(agora, None)
    for f in (p / "prontos").glob("*.mp4"):
        n = int(f.name[:2])
        assert n in vale and pv.nome_do_arquivo(agora[n - 1], n) == f.name


def test_a_tela_segura_a_troca_enquanto_gera(monkeypatch):
    from interface_web import acoes
    from interface_web import escolha as tela

    t = acoes.Tarefa("Gerar Shorts", "p", "shorts.gerar_shorts")
    monkeypatch.setitem(acoes._tarefas, t.id, t)
    assert tela._rodando("p")


@pytest.mark.parametrize("dura", [0.5, 1.0, 2.0])
def test_som_do_efeito_por_cima_de_fala(dura):
    from nucleo import efeitos_video as ev

    cat = ev.catalogo()
    pal = [(10.0, 10.4, "a"), (11.3, 11.6, "b"), (11.7, 12.0, "c")]
    s = ev.sons_dos_efeitos([{"tipo": "susto", "tempo": 10.45}], pal, cat, "short", lambda _cat: dura)
    assert not s or all(a >= 10.45 + dura for a, _, _ in pal if a > 10.45), s


def test_janela_aberta_enquanto_os_cortes_sao_escolhidos_de_novo(tmp_path, monkeypatch):
    from shorts import cortes_com_claude as cc

    quais = _lances(60) + _lances(100, 140, pontos=6)
    p = _live_com_lances(tmp_path / "live", quais)
    cc.salvar_cortes(p, _escolher(p, ClaudeFalso(quais), monkeypatch))
    na_tela = {c["titulo"]: (c["id"], c["inicio"], c["fim"]) for c in cc.lista(p)}
    quais = _lances(20, pontos=6) + quais  # o Claude achou mais um trecho no comeco
    falso = ClaudeFalso(quais)
    cc.salvar_cortes(p, _escolher(p, falso, monkeypatch))
    with pytest.raises(RuntimeError, match="lista está velha"):  # a tela manda o trecho junto do codigo
        cc.conferir_troca(p, 0, na_tela["Lance 140"][0], na_tela["Lance 140"][1:])


def test_fila_que_nao_abre_nao_solta_o_numero_do_publicado(tmp_path, monkeypatch):
    from publicacao import fila
    from publicacao.horario import agora
    from shorts import cortes_com_claude as cc

    p = falado(tmp_path / "live", _frases(240))
    avisos = []
    _gravar(
        p / "cortes.json",
        {"versao": 4, "correcoes": {}, "cortes": [{"inicio": 86, "fim": 104, "titulo": "publicado", "nota": 9}]},
    )
    fila.adicionar([{**fila.novo_item("short", p.name, p / "a.mp4", "t", agora(), n=1), "status": "publicado"}])
    assert ct.em_uso(p) == {1: "publicado"}
    fila.arquivo().write_text("{estragado", encoding="utf-8")
    quais = _lances(20, 60)
    dados = _escolher(p, ClaudeFalso(quais), monkeypatch, avisar=lambda *a: avisos.append(a))
    cc.salvar_cortes(p, dados)
    assert _ler(p / "cortes.json")["cortes"][0]["titulo"] == "publicado"


def test_gerar_de_novo_nao_esquece_o_agendamento(tmp_path):
    from shorts.textos import salvar_publicacao

    s = tmp_path / "prontos"
    _gravar(
        s / "publicacao.json",
        {"shorts": [{"n": 1, "arquivo": "01 - a.mp4", "postado": {}, "agendado_para": "2026-12-30T12:00"}]},
    )
    salvar_publicacao(tmp_path, s, [(1, "01 - a.mp4", {"titulo": "a"}, 20)], {})
    assert _ler(s / "publicacao.json")["shorts"][0].get("agendado_para")


def test_cortes_json_estragado_nao_faz_o_publicado_voltar(tmp_path, monkeypatch):
    from publicacao import fila
    from publicacao.horario import agora
    from shorts import cortes_com_claude as cc

    quais = _lances(20, 60)
    p = _live_com_lances(tmp_path / "live", quais)
    avisos = []
    _gravar(
        p / "cortes.json",
        {"versao": 4, "correcoes": {}, "cortes": [{"inicio": 86, "fim": 104, "titulo": "publicado", "nota": 9}]},
    )
    fila.adicionar([{**fila.novo_item("short", p.name, p / "a.mp4", "t", agora(), n=1), "status": "publicado"}])
    (p / "cortes.json").write_text('{"versao": 4, "cortes": [', encoding="utf-8")
    cc.salvar_cortes(p, _escolher(p, ClaudeFalso(quais), monkeypatch, avisar=lambda *a: avisos.append(a)))
    assert "Lance 20" not in [c["titulo"] for c in _ler(p / "cortes.json")["cortes"]] or avisos


def test_montagem_violencia_longe(tmp_path):
    from test_escolha_shorts import _som

    from shorts import plano_visual as pv

    p = falado(tmp_path / "live", _frases(240), eventos=[_som("risada", 107, 2)])
    _gravar(
        p / "analise" / "olhares.json",
        {
            "versao": 1,
            "momentos": [
                {
                    "id": "short_86.0_112.0",
                    "inicio": 86,
                    "pico": 101,
                    "fim": 112,
                    "olhar": {"visivel": "sim", "violencia": "grafica"},
                }
            ],
        },
    )
    c = {
        "inicio": 86,
        "fim": 112,
        "virada": 101,
        "titulo": "t",
        "nota100": 80,
        "efeitos_video": [{"tipo": "risada", "tempo": 107.0, "prova": "frase numero21 fala"}],
    }
    m = pv.medir(c, 1, 1300, p, {})
    assert not any(e["ligado"] for e in m["plano"]["efeitos"])


def test_refazer_com_a_montagem_nova(monkeypatch):
    """Excluir o Short tirava o corte da lista: agora ha um botao que refaz o mesmo corte com a montagem de hoje."""
    from interface_web import acoes
    from shorts import gerar_shorts as g

    pedidos = []
    monkeypatch.setattr(acoes, "_pasta", lambda nome: nome)
    monkeypatch.setattr(acoes, "rodar_script", lambda *a, **k: pedidos.append(a) or acoes.Tarefa("x", "p"))
    assert acoes.executar("renderizar_do_zero", {"p": "p", "n": 2})["ok"]
    assert pedidos == [("shorts.gerar_shorts", "p", "--so", 2, "--do-zero")]
    monkeypatch.setattr(sys, "argv", ["x", "p", "--so", "2", "--do-zero"])
    assert (g.ler_so_este(), g.ler_do_zero()) == (2, True) and sys.argv == ["x", "p"]


def test_gerar_espera_a_escolha_terminar(monkeypatch):
    from interface_web import acoes

    t = acoes.Tarefa("Escolher os cortes", "p")
    monkeypatch.setitem(acoes._tarefas, t.id, t)
    for acao in ("gerar", "renderizar", "renderizar_do_zero"):
        r = acoes.executar(acao, {"p": "p", "n": 1})
        assert not r["ok"] and "Espere terminar" in r["aviso"]


def test_cada_acao_do_gerar_exige_som(monkeypatch, tmp_path):
    from shorts import gerar_shorts as g

    for nome in ("achar_programa", "duracao_video"):
        monkeypatch.setattr(g, nome, lambda *_: 10)
    monkeypatch.setattr(g, "dimensoes_video", lambda v: (640, 360))
    monkeypatch.setattr(g, "tem_audio", lambda v: False)
    with pytest.raises(SystemExit):
        g.preparar_ferramentas({"video": tmp_path / "v.mp4", "pasta": tmp_path})
