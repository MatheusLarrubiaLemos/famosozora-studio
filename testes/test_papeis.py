# Fase 4 (1.23.0): o papel de cada trecho da live (autoedit/classificar_fala.py e papeis.py). O que se confere aqui:
# desfecho nunca fica sem a preparacao dele, conversa nao e silencio, silencio protegido nao sai, tentativas repetidas
# viram montagem e a edicao do Claude vira sugestao onde ele tiraria conversa. Tudo com live inventada, sem ffmpeg.
import json
import time

import pytest
from testes.test_1_9_0 import cortes, linha_sintetica, regras_longo


def bloco(eid, inicio, fim, papel="progresso", depende=(), interesse=5, **mais):
    return {"id": eid, "inicio": inicio, "fim": fim, "papel": papel, "resumo": f"resumo de {eid}",
            "lugar": "vila", "cartao": "", "depende_de": list(depende), "interesse": interesse, **mais}  # fmt: skip


def resposta(*blocos, **mais):
    return {"objetivo": "zerar", "objetivo_em": None, "introducao": None, "depende_do_anterior": "",
            "blocos": list(blocos), "silencios": [], "tentativas": [], "efeitos": [], **mais}  # fmt: skip


def leitura(*blocos, **mais):
    from autoedit.classificar_fala import juntar_respostas

    return juntar_respostas([resposta(*blocos, **mais)])


# ------------------------------------------------------------------ a resposta do Claude


def test_desfecho_sem_preparacao_volta_para_o_claude():
    from autoedit.classificar_fala import validador

    certo = resposta(bloco("b1", 0, 60, "preparacao"), bloco("b2", 60, 90, "desfecho", ["b1"]))
    assert validador()(certo) == []
    sem = resposta(bloco("b1", 0, 60, "preparacao"), bloco("b2", 60, 90, "desfecho"))
    assert any("desfecho" in e and "depende" in e for e in validador()(sem))
    # so vale bloco que vem ANTES dele, e que exista
    depois = resposta(bloco("b1", 0, 60, "desfecho", ["b2"]), bloco("b2", 60, 90))
    assert any("b2" in e for e in validador()(depois))
    assert validador()(resposta(bloco("b1", 0, 60, "desfecho", ["b9"])))


def test_antes_so_existe_da_segunda_parte_em_diante():
    from autoedit.classificar_fala import juntar_respostas, validador

    r = resposta(bloco("b1", 100, 160, "desfecho", ["antes"]))
    assert validador(1)(r) and validador(2)(r) == []
    parte1 = resposta(bloco("b1", 0, 50, "preparacao"), bloco("b2", 50, 100, "conversa"))
    juntos = juntar_respostas([parte1, r])
    assert [b["id"] for b in juntos["blocos"]] == ["p1_b1", "p1_b2", "p2_b1"]
    assert juntos["blocos"][2]["depende_de"] == ["p1_b1"]  # a ultima preparacao da parte anterior (nao a conversa)


@pytest.mark.parametrize("ruim", [
    [], [bloco("b1", 0, 60, "historia")], [bloco("b1", 60, 0)], [bloco("b1", 0, 60), bloco("b1", 60, 90)],
    [bloco("b1", 0, 60), bloco("b2", 20, 90)], [bloco("b1", 0, 3000)], [bloco("b1", 0, 60, interesse=40)],
    [{**bloco("b1", 0, 60), "resumo": ""}], [{**bloco("b1", 0, 60), "cartao": "x" * 80}]])  # fmt: skip
def test_blocos_ruins_dao_erro(ruim):
    from autoedit.classificar_fala import validador

    assert validador()(resposta(*ruim))


def test_silencios_tentativas_e_efeitos_conferidos():
    from autoedit.classificar_fala import validador

    b = bloco("b1", 0, 60)
    assert validador()(resposta(b, silencios=[{"inicio": 5, "fim": 9, "tipo": "pausa"}]))
    assert validador()(resposta(b, tentativas=[{"o_que": "x", "vezes": [[10, 20], [5, 8]], "deu_certo": None}]))
    assert validador()(resposta(b, efeitos=[{"tempo": 5, "tipo": "susto", "prova": ""}]))
    certo = resposta(b, silencios=[{"inicio": 5, "fim": 9, "tipo": "cutscene"}],
                     tentativas=[{"o_que": "x", "vezes": [[5, 8], [10, 20]], "deu_certo": 2}],
                     efeitos=[{"tempo": 5, "tipo": "susto", "prova": "ai"}])  # fmt: skip
    assert validador()(certo) == []


def test_papo_fora_continua_saindo_da_leitura():
    d = leitura(bloco("b1", 0, 60, "tempo_morto"), bloco("b2", 60, 120, "conversa", interesse=8),
                bloco("b3", 120, 180, "conversa", interesse=2), bloco("b4", 180, 200))  # fmt: skip
    assert [(p["inicio"], p["fim"]) for p in d["papo_fora"]] == [(0, 60), (120, 180)]  # a conversa boa nao aparece
    assert "sem interesse" in d["papo_fora"][1]["motivo"]


def test_leitura_antiga_ou_nenhuma_nao_atrapalha(tmp_path):
    from autoedit import papeis

    assert papeis.ler(tmp_path)["blocos"] == []
    (tmp_path / "analise").mkdir()
    antigo = {"versao": 1, "papo_fora": [{"inicio": 1, "fim": 9, "motivo": "x"}], "introducao": None}
    (tmp_path / "analise" / "fala.json").write_text(json.dumps(antigo), encoding="utf-8")
    d = papeis.ler(tmp_path)
    assert d["papo_fora"] and d["blocos"] == [] and d["silencios"] == []


# ------------------------------------------------------------------ os cortes automaticos com os papeis


def decidir_com(linha, d, eventos=None, **cfg):
    from autoedit import papeis
    from autoedit.decidir_cortes import decidir

    return decidir(linha, regras_longo(), d["papo_fora"], papeis.regras(d, eventos, linha.palavras, cfg))


def test_conversa_nao_e_silencio():
    # 4 s calado no meio de uma historia, com o jogo parado: fora da conversa sai; dentro dela fica
    linha = linha_sintetica(falas=[(0, 20), (24, 60)], silencio=[(20, 24)], parado=[(0, 60)])
    assert len(cortes(decidir_com(linha, leitura(bloco("b1", 0, 60))))) == 1
    d = leitura(bloco("b1", 0, 60, "conversa", interesse=8))
    assert cortes(decidir_com(linha, d)) == []
    # pausa comprida (8 s) sai ate na conversa: a historia nao perde nada
    longa = linha_sintetica(falas=[(0, 20), (28, 60)], silencio=[(20, 28)], parado=[(0, 60)])
    assert len(cortes(decidir_com(longa, d))) == 1


def test_silencio_protegido_nao_sai():
    # 40 s de cutscene parada e sem fala: com o silencio marcado, nada dela sai
    linha = linha_sintetica(falas=[(0, 10), (60, 90)], silencio=[(10, 60)], parado=[(10, 60)])
    solto = cortes(decidir_com(linha, leitura(bloco("b1", 0, 90))))
    assert solto and solto[0][1] - solto[0][0] > 40
    d = leitura(bloco("b1", 0, 90), silencios=[{"inicio": 15, "fim": 55, "tipo": "cutscene", "motivo": "x"}])
    for a, b, _ in cortes(decidir_com(linha, d)):
        assert b <= 15.01 or a >= 54.99


def test_a_tensao_antes_do_susto_fica():
    linha = linha_sintetica(falas=[(0, 10), (60, 90)], silencio=[(10, 60)], parado=[(10, 60)])
    susto = {"eventos": [{"tipo": "susto", "inicio": 60.0, "fim": 61.0, "pico": 60.3, "forca": 0.9}]}
    for _a, b, _ in cortes(decidir_com(linha, leitura(bloco("b1", 0, 90)), susto)):
        assert b <= 52.01  # os 8 s antes do susto ficam
    assert cortes(decidir_com(linha, leitura(bloco("b1", 0, 90)), susto))


def test_tempo_morto_que_o_claude_confirma_sai():
    # imagem quase parada (confianca baixa) sozinha so sugere; com o Claude dizendo que e tempo morto, sai
    from autoedit.decidir_cortes import decidir

    linha = linha_sintetica(falas=[(0, 10), (60, 90)], parado=[(10, 60)])
    quase = float(regras_longo()["movimento_baixo"]) * 0.8
    linha.movimento[100:600] = quase
    assert [s["acao"] for s in decidir(linha, regras_longo()) if s["motivo"] == "sem_acao"] == ["manter"]
    d = leitura(bloco("b1", 0, 10), bloco("b2", 10, 60, "tempo_morto"), bloco("b3", 60, 90))
    assert any(m == "sem_acao" for _, _, m in cortes(decidir_com(linha, d)))


# ------------------------------------------------------------------ tentativas repetidas


def tentativas(n, certo=None, quase=None, cada=20.0):
    return [{"o_que": "passar do chefe", "vezes": [[k * cada, k * cada + cada - 4] for k in range(n)],
             "quase": quase, "deu_certo": certo}]  # fmt: skip


def test_montagem_das_tentativas():
    from autoedit import papeis

    d = leitura(bloco("b1", 0, 140), tentativas=tentativas(7, certo=7, quase=4))
    c = papeis.montagem(d)
    tirados = papeis.Tirados([(x["inicio"], x["fim"]) for x in c])
    for k in (0, 3, 6):  # a primeira, a que chegou mais perto e a que deu certo ficam inteiras
        assert tirados.segundos(k * 20, k * 20 + 16) == 0, k
    for k in (1, 2, 4, 5):  # das outras fica so o final
        assert 0.5 <= tirados.ficam(k * 20, k * 20 + 16) <= 3, k
    assert all("de 7" in x["nota"] for x in c)
    assert papeis.montagem(leitura(bloco("b1", 0, 140), tentativas=tentativas(3))) == []  # 3 e pouco: ficam todas


def test_tentativa_com_risada_fica_inteira():
    from autoedit import papeis

    d = leitura(bloco("b1", 0, 140), tentativas=tentativas(6, certo=6))
    risada = [{"tipo": "risada", "inicio": 45.0, "fim": 48.0, "pico": 46.0, "forca": 0.9}]
    tirados = papeis.Tirados([(x["inicio"], x["fim"]) for x in papeis.montagem(d, risada)])
    assert tirados.segundos(40, 56) == 0  # a 3a tentativa, que teve a risada
    assert tirados.segundos(20, 36) > 10


def test_montagem_entra_nos_cortes_e_nao_corta_palavra():
    linha = linha_sintetica(falas=[(0, 140)])
    d = leitura(bloco("b1", 0, 140), tentativas=tentativas(7, certo=7))
    cs = [c for c in cortes(decidir_com(linha, d)) if c[2] == "tentativas"]
    assert cs
    for a, b, _ in cs:
        for i, f in linha.palavras:
            assert not (i + 0.02 < a < f - 0.02) and not (i + 0.02 < b < f - 0.02)
    assert [c for c in cortes(decidir_com(linha, d, episodio_montagem=False)) if c[2] == "tentativas"] == []


# ------------------------------------------------------------------ a regra dura


def test_corte_devolve_a_preparacao_do_desfecho():
    from autoedit import papeis

    d = leitura(bloco("b1", 0, 120, "preparacao"), bloco("b2", 120, 300),
                bloco("b3", 300, 330, "desfecho", ["b1"]))  # fmt: skip
    cortes_, frases = papeis.com_preparacao([{"inicio": 0.0, "fim": 290.0, "motivo": "x"}], d)
    tirados = papeis.Tirados([(c["inicio"], c["fim"]) for c in cortes_])
    assert tirados.ficam(0, 120) == pytest.approx(30, abs=0.1)  # o fim da preparacao voltou
    assert tirados.segundos(120, 290) == pytest.approx(170, abs=0.1)  # o resto do corte continua
    assert frases and "resumo de b1" in frases[0] and all(c["motivo"] == "x" for c in cortes_)
    assert papeis.desfechos_sem_preparacao(tirados, d) == []
    # se o desfecho tambem sai, nao tem o que devolver
    assert papeis.com_preparacao([{"inicio": 0.0, "fim": 330.0}], d)[1] == []


def test_edicao_do_claude_e_conferida_ao_gravar(tmp_path):
    from autoedit import papeis
    from videos_longos.edicao_com_claude import salvar_edicao
    from videos_longos.pedido_edicao import ler_tempo

    _projeto(tmp_path, leitura(bloco("b1", 0, 120, "preparacao"), bloco("b2", 120, 300, "conversa", interesse=9),
                               bloco("b3", 300, 330, "desfecho", ["b1"]), bloco("b4", 330, 600)))  # fmt: skip
    dados = {"cortes": [{"inicio": "00:00:00", "fim": "00:05:00", "motivo": "papo com o jogo parado"}], "capitulos": []}
    frases = salvar_edicao(tmp_path, dados)
    salvo = json.loads((tmp_path / "edicao.json").read_text(encoding="utf-8"))["remover"]
    ligados = [(ler_tempo(c["inicio"]), ler_tempo(c["fim"])) for c in salvo if c.get("ativo", True)]
    desligados = [(ler_tempo(c["inicio"]), ler_tempo(c["fim"])) for c in salvo if not c.get("ativo", True)]
    assert desligados == [(120, 300)]  # a conversa virou sugestao
    assert ligados == [(0, 90)]  # e os ultimos 30 s da preparacao voltaram
    assert len(frases) == 2 and "sugestão" in frases[0]
    # o corte que o dono fez a mao nunca e mexido
    dados = {"cortes": [], "trechos": [{"inicio": 0, "fim": 120, "acao": "cortar", "motivo": "manual",
                                        "origem": "manual"}]}  # fmt: skip
    papeis.conferir_edicao(tmp_path, dados)
    assert [(t["inicio"], t["fim"]) for t in dados["trechos"]] == [(0, 120)]


def _projeto(pasta, d, palavras=(), duracao=600.0):
    (pasta / "analise").mkdir(exist_ok=True)
    (pasta / "analise" / "fala.json").write_text(json.dumps({"versao": 2, **d}), encoding="utf-8")
    segs = [{"inicio": i, "fim": f, "texto": t, "palavras": [{"i": i, "f": f, "p": t}]} for i, f, t in palavras]
    (pasta / "transcricao.json").write_text(json.dumps({"segmentos": segs}), encoding="utf-8")
    projeto = {"video": str(pasta / "live.mp4"), "duracao": duracao}
    (pasta / "projeto.json").write_text(json.dumps(projeto), encoding="utf-8")


def test_silencio_protegido_na_ponta_do_corte_do_claude_volta():
    from autoedit import papeis

    d = leitura(bloco("b1", 0, 600), silencios=[{"inicio": 90, "fim": 120, "tipo": "chefe", "motivo": ""}])
    novos, _ = papeis.conversa_vira_sugestao([{"inicio": 30.0, "fim": 100.0, "motivo": "menu"}], d)
    assert [(c["inicio"], c["fim"]) for c in novos] == [(30, 90)]
    # um silencio inteiro no meio de um corte grande nao vira uma ilha solta
    novos, _ = papeis.conversa_vira_sugestao([{"inicio": 30.0, "fim": 400.0, "motivo": "menu"}], d)
    assert [(c["inicio"], c["fim"]) for c in novos] == [(30, 400)]


# ------------------------------------------------------------------ conversas que vao sair


def test_conversas_que_saem_com_o_total():
    from autoedit import papeis

    palavras = [(t + 0.0, t + 0.4, f"fala{t}") for t in range(0, 600)]
    d = leitura(bloco("b1", 0, 100), bloco("b2", 100, 200, "conversa", interesse=7),
                bloco("b3", 200, 300, "tempo_morto"), bloco("b4", 300, 600))  # fmt: skip
    r = papeis.conversas_que_saem([(100, 300), (400, 401)], palavras, d)
    assert [(c["inicio"], c["fim"], c["papel"]) for c in r["conversas"]] == [(100, 199.7, "conversa")]
    assert r["segundos"] == 99.7 and r["conversas"][0]["texto"].startswith("fala100 fala101")
    assert [(c["inicio"], c["fim"]) for c in r["outras"]] == [(200, 299.7)] and r["segundos_outras"] == 99.7
    # o silencio em volta da fala nao entra na conta (nem no pedaco que o dono ouve)
    r = papeis.conversas_que_saem([(700, 900)], [(800.0 + t, 800.4 + t, "oi") for t in range(10)], papeis.VAZIO)
    assert [(c["inicio"], c["fim"]) for c in r["conversas"]] == [(799.7, 809.7)] and r["segundos"] == 10
    # sem a leitura do Claude, o que tem fala aparece inteiro
    r = papeis.conversas_que_saem([(100, 300)], palavras, papeis.VAZIO)
    assert r["segundos"] == 199.7 and len(r["conversas"]) == 1


def test_sugestao_desligada_em_cima_de_um_corte_nao_liga_os_dois():
    from videos_longos.pedido_edicao import normalizar

    dados = {"remover": [{"inicio": 10, "fim": 100, "motivo": "menu"},
                         {"inicio": 80, "fim": 200, "motivo": "papo", "ativo": False}], "capitulos": []}  # fmt: skip
    out, erros, _ = normalizar(dados, 600)
    assert not erros
    assert [(c["inicio"], c["fim"], c.get("ativo", True)) for c in out["cortes"]] == [
        ("00:00:10", "00:01:40", True), ("00:01:40", "00:03:20", False)]  # fmt: skip


def test_promessa_ruim_nao_barra_a_edicao():
    from videos_longos.pedido_edicao import normalizar

    base = {"remover": [], "titulo": "x", "capitulos": []}
    assert normalizar({**base, "promessa": "00:02:40"}, 600)[0]["promessa"] == "00:02:40"
    for ruim in ("sei lá", "09:00:00"):
        out, erros, _ = normalizar({**base, "promessa": ruim}, 600)
        assert not erros and out["promessa"] == ""


# ------------------------------------------------------------------ introducao, cartao e arquivo estragado


def test_corte_do_claude_nao_leva_a_introducao_inteira(tmp_path):
    """Regra do canal: o video longo mantem a introducao. Aparar um pedaco dela (um problema de som) pode."""
    from autoedit import papeis
    from nucleo.comum import ler_tempo

    d = leitura(bloco("b1", 0, 60, "contexto"), bloco("b2", 60, 600), introducao={"inicio": 10.0, "fim": 40.0})
    palavras = [(t + 0.1, t + 0.7, "fala") for t in range(8, 60)]
    _projeto(tmp_path, d, palavras)

    def editado(*cortes):
        dados = {"cortes": [{"inicio": a, "fim": b, "motivo": "x"} for a, b in cortes], "introducao": None, "trechos": []}
        frases = papeis.conferir_edicao(tmp_path, dados)
        return [(ler_tempo(c["inicio"]), ler_tempo(c["fim"])) for c in dados["cortes"] if c.get("ativo", True)], frases

    cortes, frases = editado((0, 55))
    assert len(cortes) == 2 and cortes[0][1] <= 10.1 and cortes[1][0] >= 40 and "introdução fica" in " ".join(frases)
    assert not any(a + 0.02 < x < b - 0.02 for a, b, _ in palavras for c in cortes for x in c)  # e nao parte palavra
    cortes, frases = editado((20, 30), (300, 320))  # so um pedaco dela: fica como o Claude pediu
    assert cortes == [(20, 30), (300, 320)] and "introdução" not in " ".join(frases)


def test_cartao_nunca_acaba_no_meio_de_uma_palavra():
    from autoedit.classificar_fala import _cartao

    assert _cartao(" organizando os baús da casa e a plantação. ") == "organizando os baús da casa e a plantação"
    longo = _cartao("procurando a chave do castelo da rainha que estava no fundo do lago congelado")
    assert longo == "procurando a chave do castelo da rainha que estava" and len(longo) <= 50


@pytest.mark.parametrize("texto", ["", "[]", "[1, 2]", "null", "{", '"oi"', '{"blocos": 3}', '{"efeitos": "x"}'])
def test_leitura_estragada_vale_como_live_nao_lida(tmp_path, texto):
    from autoedit import papeis

    (tmp_path / "analise").mkdir()
    (tmp_path / "analise" / "fala.json").write_text(texto, encoding="utf-8")
    d = papeis.ler(tmp_path)
    assert d["blocos"] == [] and d["efeitos"] == [] and d["introducao"] is None


# ------------------------------------------------------------------ live de 9 horas


def test_live_de_9_horas_e_rapida():
    from autoedit import papeis

    dur = 9 * 3600
    blocos = [bloco(f"b{k}", k * 60, k * 60 + 60, ("preparacao", "progresso", "desfecho", "conversa")[k % 4],
                    [f"b{k - 2}"] if k % 4 == 2 else [], 7) for k in range(dur // 60)]  # fmt: skip
    d = leitura(*blocos)
    palavras = [(t / 2, t / 2 + 0.3, "oi") for t in range(dur * 2)]
    cortes_ = [{"inicio": float(a), "fim": float(a + 40)} for a in range(0, dur, 90)]
    t0 = time.perf_counter()
    papeis.com_preparacao(cortes_, d, palavras)
    papeis.conversas_que_saem([(c["inicio"], c["fim"]) for c in cortes_], palavras, d)
    regras = papeis.regras(d, [], palavras)
    for c in cortes_:
        regras.fora_dos_protegidos(c["inicio"], c["fim"])
    assert time.perf_counter() - t0 < 3
