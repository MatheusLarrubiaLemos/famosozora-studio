# Episodio de serie (docs/PLANO SERIES.md, Fase 1): o pedido do video, as categorias de jogo e as cinco armadilhas que faziam o Studio
# cortar um long play. O medo do dono: jogar calado num Super Mario 64 e perder a jogada.
import json
import random

import pytest

from autoedit import decidir_cortes, predefinicoes, versoes
from automatico import decisoes, problemas
from nucleo import pedido
from nucleo.comum import gravar_json, ler_json
from videos_longos import categorias, pausas, perfil_serie
from videos_longos import pedido_edicao as pe

DUR = 300.0


def _sinais(pasta, movimento, volume=0.05, brilho=0.5, duracao=DUR, cenas=()):
    """Guarda os sinais como a analise deixa: movimento/volume/brilho = numero ou funcao do segundo."""

    def serie(x, passo):
        return [float(x(k * passo) if callable(x) else x) for k in range(int(duracao / passo))]

    pa = pasta / "analise"
    pa.mkdir(parents=True, exist_ok=True)
    gravar_json(pa / "som.json", {"passo": 0.1, "volume": serie(volume, 0.1), "fala_vad": []})
    gravar_json(
        pa / "imagem.json",
        {"passo": 0.5, "movimento": serie(movimento, 0.5), "brilho": serie(brilho, 0.5), "trocas": []},
    )
    gravar_json(pa / "cenas.json", {"cenas": list(cenas)})


@pytest.fixture
def projeto(tmp_path, sem_ffprobe):
    """Uma live de 5 minutos: fala no primeiro e no ultimo minuto, e ninguem fala no meio."""
    p = tmp_path / "Jogo"
    p.mkdir()
    gravar_json(p / "projeto.json", {"video": str(tmp_path / "live.mp4"), "duracao": DUR})
    ditas = [t / 2 for t in range(int(DUR * 2)) if t / 2 < 60 or t / 2 >= 240]
    gravar_json(p / "transcricao.json", {"segmentos": [{"inicio": t, "fim": t + 0.3, "texto": "oi", "palavras": [
        {"i": t, "f": t + 0.3, "p": "oi"}]} for t in ditas]})  # fmt: skip
    return p


def _pedir(pasta, categoria, **mais):
    return pedido.gravar(pasta, {"tipo": "episodio", "serie": "Jogo", "categoria": categoria, **mais})


def _cortes(pasta):
    return [t for t in versoes.sugestoes(pasta, "padrao", DUR) if t["acao"] == "cortar"]


# ------------------------------------------------------------------ A3: a decisao dos cortes
@pytest.mark.parametrize("categoria", ["plataforma", "estrategia", "farm", "terror", "historia"])
def test_jogar_calado_nunca_sai(projeto, categoria):
    _sinais(projeto, movimento=0.05)
    _pedir(projeto, categoria)
    assert _cortes(projeto) == []


@pytest.mark.parametrize(
    "categoria,sai",
    [("plataforma", False), ("terror", False), ("farm", True), ("estrategia", True), ("historia", True)],
)
def test_tela_parada_so_sai_onde_a_categoria_deixa(projeto, categoria, sai):
    _sinais(projeto, movimento=lambda t: 0.001 if 100 <= t < 190 else 0.05)
    _pedir(projeto, categoria)
    c = _cortes(projeto)
    assert bool(c) is sai
    if sai:
        assert len(c) == 1 and 100 <= c[0]["inicio"] and c[0]["fim"] <= 190


@pytest.mark.parametrize(
    "segundos,categoria,sai", [(10, "farm", False), (14, "farm", True), (25, "historia", False), (34, "historia", True)]
)
def test_o_minimo_da_tela_parada(projeto, segundos, categoria, sai):
    _sinais(projeto, movimento=lambda t: 0.001 if 100 <= t < 100 + segundos else 0.05)
    _pedir(projeto, categoria)
    assert bool(_cortes(projeto)) is sai


def _menu(a, b, tipo="menu"):
    return [{"tempo": float(t), "tipo": tipo, "confianca": "alta"} for t in range(a, b, 10)]


def test_menu_comprido_sai_e_nao_leva_a_tela_parada_do_lado(projeto):
    _sinais(projeto, movimento=lambda t: 0.001 if 100 <= t < 200 else 0.05, cenas=_menu(100, 130))
    _pedir(projeto, "plataforma")
    (c,) = _cortes(projeto)
    assert c["motivo"] == "sem_jogo" and c["inicio"] >= 100 and c["fim"] <= 130


def test_a_ultima_foto_do_menu_nao_leva_o_jogo_que_vem_depois(projeto):
    _sinais(
        projeto, movimento=0.05, cenas=_menu(100, 130)
    )  # a ultima foto do menu e a dos 120 s; o jogo pode ter voltado aos 121
    _pedir(projeto, "plataforma")
    (c,) = _cortes(projeto)
    assert c["fim"] <= 120


def test_menu_da_estrategia_com_a_tela_mudando_e_jogo(projeto):
    _sinais(projeto, movimento=lambda t: 0.05 if int(t) % 8 == 0 else 0.002, cenas=_menu(60, 240))
    _pedir(projeto, "estrategia")
    assert _cortes(projeto) == []


@pytest.mark.parametrize("categoria", ["estrategia", "farm"])
@pytest.mark.parametrize("viu_menu", [True, False])
def test_usar_uma_lista_do_menu_calado_nao_e_tela_parada(projeto, categoria, viu_menu):
    """O cursor e a linha marcada mudam pouco a imagem (medido num video de verdade: 0,005). So imagem igual conta como parada."""
    _sinais(projeto, movimento=0.0051, cenas=_menu(60, 240) if viu_menu and categoria == "estrategia" else ())
    _pedir(projeto, categoria)
    assert _cortes(projeto) == []


@pytest.mark.parametrize("categoria", ["terror", "plataforma"])
@pytest.mark.parametrize("movimento", [0.0106, 0.0005])
def test_quarto_escuro_e_mudo_fica(projeto, categoria, movimento):
    """Num quadro quase preto a camera andando quase nao muda o brilho: ali movimento baixo nao prova que o jogo parou."""
    _sinais(projeto, movimento=movimento, brilho=0.029)
    _pedir(projeto, categoria)
    assert _cortes(projeto) == []


def test_regra_que_nunca_corta_nao_pede_para_afrouxar():
    recusados = [{"motivo": "sem_acao", "estado": "recusado", "acao": "cortar", "revisado": True, "inicio": k, "fim": k + 1} for k in range(9)]
    assert "e+" not in decidir_cortes.sugestao_de_regra(recusados, categorias.regras("plataforma"))


def test_series_de_nome_parecido_nao_misturam_a_memoria():
    for nome, ep in (("Mario: 2", 7), ("Mario 2", 3), ("???", 5), ("!!!", 9)):
        pedido.lembrar(nome, {**_cheio(), "serie": nome, "episodio": ep})
    assert [pedido.da_serie(n)["episodio"] for n in ("Mario: 2", "Mario 2", "???", "!!!")] == [8, 4, 6, 10]
    pedido.lembrar("Mario 2", {**_cheio(), "serie": "Mario 2", "episodio": 1})  # refez um antigo: a conta nao volta
    assert pedido.da_serie("Mario 2")["episodio"] == 4
    assert perfil_serie.criar("Nova", base="Mario 2")["ultimo_episodio"] is None and pedido.da_serie("Nova") is None


def test_escuro_no_terror_e_jogo(projeto):
    _sinais(projeto, movimento=0.03, brilho=0.03)
    _pedir(projeto, "terror")
    assert _cortes(projeto) == []


def test_tentar_de_novo_no_mario_vira_so_sugestao(projeto):
    from autoedit.papeis import Regras

    corte = {"inicio": 100.0, "fim": 130.0, "nota": "montagem", "vez": 2}
    linha = decidir_cortes.Linha(0, DUR)
    for categoria, acao in (("plataforma", "manter"), ("farm", "cortar")):
        t = [
            x
            for x in decidir_cortes.decidir(linha, categorias.regras(categoria), (), Regras(montagem=[corte]))
            if x["motivo"] == "tentativas"
        ]
        assert [x["acao"] for x in t] == [acao]


def test_papo_que_fica_nem_vira_sugestao(projeto):
    linha, papo = decidir_cortes.Linha(0, DUR), [{"inicio": 100, "fim": 150}]
    for escolha, tem in (("fica", False), ("avisa", True), ("tirar", True)):
        r = decidir_cortes.decidir(linha, {**categorias.regras("farm"), "papo_chato": escolha}, papo)
        assert any(t["motivo"] == "papo_fora" for t in r) is tem and not any(
            t["acao"] == "cortar" and t["motivo"] == "papo_fora" for t in r
        )


# ------------------------------------------------------------------ sem pedido, tudo igual a 1.31.5
def _decidir_1315(linha, regras):
    """A regra dos rotulos como era na 1.31.5, escrita de novo aqui: se alguem mudar a conta de antes, este teste avisa."""
    import numpy as np

    calado, parado, baixo = ~linha.fala, linha.movimento < 0.012, linha.volume < 0.25
    r = np.zeros(linha.n, dtype=np.int8)
    r[calado & parado] = 3
    r[calado & baixo & (parado if regras["silencio_so_sem_acao"] else True)] = 2
    r[calado & ((linha.brilho < 0.06) | (linha.sem_jogo >= 2))] = 1
    return r


def test_projeto_sem_pedido_corta_igual_a_antes(projeto, monkeypatch):
    s = random.Random(7)
    ruido = [s.choice((0.0, 0.005, 0.05)) for _ in range(400)]
    _sinais(projeto, movimento=lambda t: ruido[int(t) // 7], volume=lambda t: ruido[int(t) // 5 + 60] * 8,
            brilho=lambda t: 0.02 if 90 < t < 97 else 0.5, cenas=_menu(200, 230))  # fmt: skip
    antes = versoes.sugestoes(projeto, "padrao", DUR)
    assert antes and categorias.regras_do_projeto(projeto) == predefinicoes.da("longo")
    with monkeypatch.context() as m:
        m.setattr(decidir_cortes, "rotulos", _decidir_1315)
        assert versoes.sugestoes(projeto, "padrao", DUR) == antes
    _pedir(projeto, "plataforma")
    com = versoes.sugestoes(projeto, "padrao", DUR)
    assert com != antes
    from nucleo import comum

    cfg = comum.carregar_config()
    monkeypatch.setattr(pedido, "carregar_config", lambda: {**cfg, "pedido_ligado": False})
    assert versoes.sugestoes(projeto, "padrao", DUR) == antes  # a chave desligada volta ao de antes


def test_todas_as_versoes_do_editor_usam_a_mesma_conta(projeto):
    _sinais(projeto, movimento=lambda t: 0.001 if 100 <= t < 190 else 0.05)
    _pedir(projeto, "farm")
    assert versoes.todas(projeto, DUR)["padrao"][0] == versoes.sugestoes(projeto, "padrao", DUR)


# ------------------------------------------------------------------ A4: nada de cortar pausa de fala
def test_episodio_de_serie_nao_corta_pausa_de_fala(projeto):
    from fractions import Fraction

    gravar_json(projeto / "edicao.json", {"versao": 3, "remover": [], "capitulos": [], "trechos": []})
    palavras = pe.carregar_palavras(projeto)

    def plano():
        dados, erros, _ = pe.ler_edicao(projeto, DUR)
        assert not erros
        return pe.montar_plano(dados, DUR, Fraction(30), palavras, {"episodio_cortar_pausas": True}, acao=[]), dados

    antes, _ = plano()
    assert antes["pausas"]["segundos"] > 150  # sem pedido: o minuto calado sai, como sempre
    _pedir(projeto, "plataforma")
    depois, dados = plano()
    assert depois["pausas"]["n"] == 0 and depois["dur_final"] > DUR - 0.1
    pe.gravar_edicao(projeto / "edicao.json", dados)
    assert "tem_pedido" not in ler_json(projeto / "edicao.json")  # so na memoria
    assert pausas.ligado({}, {"tem_pedido": True, "cortar_pausas": True})  # o dono ligou na revisao: vale o dele


def test_o_editor_mostra_a_duracao_que_sai(projeto):
    from fractions import Fraction

    from interface_web import cortes

    _sinais(projeto, movimento=lambda t: 0.001 if 100 <= t < 190 else 0.05)
    for categoria in (None, "plataforma", "farm"):
        if categoria:
            _pedir(projeto, categoria)
        gravar_json(
            projeto / "edicao.json",
            {"versao": 3, "remover": [], "capitulos": [], "trechos": versoes.sugestoes(projeto, "padrao", DUR)},
        )
        est = ler_json(projeto / "edicao.json")
        e, dados = cortes.montar_longo(projeto, est)
        na_tela = cortes.conta_longo(projeto, e, dados)["duracao_final"]
        lidos, _, _ = pe.ler_edicao(projeto, DUR)
        no_video = pe.montar_plano(
            lidos, DUR, Fraction(30), pe.carregar_palavras(projeto), {"episodio_cortar_pausas": True}
        )["dur_final"]
        assert na_tela == pytest.approx(no_video, abs=0.2), categoria


def test_analisa_antes_de_gerar_e_se_nao_der_sai_inteiro(projeto, monkeypatch):
    from autoedit import analisar
    from automatico import diario
    from videos_longos import editar_episodio

    chamou = []
    monkeypatch.setattr(
        analisar, "analisar_com_andamento", lambda p: chamou.append(p) or (_ for _ in ()).throw(RuntimeError("quebrou"))
    )
    editar_episodio.analisar_antes(projeto)
    assert not chamou  # sem pedido: como antes
    _pedir(projeto, "plataforma")
    gravar_json(
        projeto / "edicao.json",
        {"versao": 3, "trechos": [{"inicio": 1, "fim": 9, "acao": "cortar", "origem": "manual"}]},
    )
    editar_episodio.analisar_antes(projeto)
    assert not chamou  # o dono ja mexeu
    (projeto / "edicao.json").unlink()
    editar_episodio.analisar_antes(projeto)
    assert chamou and (projeto / "edicao.json").exists() and "inteiro" in diario.ler(1)[0]["texto"]


# ------------------------------------------------------------------ A1 e A2
def test_ficar_quase_inteiro_nao_e_erro_num_episodio_de_serie():
    for c in ("plataforma", "terror", "historia"):
        for falhou in (False, True):
            assert decisoes.tamanho(100, 99.5, "padrao", False, c, falhou) == "ok"
    for c in ("farm", "estrategia"):
        assert decisoes.tamanho(100, 99.5, "padrao", False, c) == "ok"
        assert decisoes.tamanho(100, 99.5, "padrao", False, c, True) == "refazer"
        assert decisoes.tamanho(100, 99.5, "padrao", True, c, True) == "precisa"
    assert decisoes.tamanho(100, 99.5, "padrao", False) == "refazer"  # sem pedido, como antes
    assert decisoes.tamanho(100, 30, "padrao", False, "plataforma") == "anotar"


def test_o_corretor_olha_a_tela_antes_de_dizer_que_esta_parado(projeto):
    from automatico import corretor

    mapa = [[0.0, DUR, 0.0, 1.0]]
    fala = [w[:2] for w in pe.carregar_palavras(projeto)]
    _sinais(projeto, movimento=lambda t: 0.001 if 100 <= t < 190 else 0.05)
    assert corretor._tela_mexendo(projeto) == []
    assert len(problemas.trechos_parados(mapa, fala, [], [])) == 1  # sem pedido: o minuto calado inteiro
    _pedir(projeto, "plataforma")
    assert corretor._tela_mexendo(projeto) is None
    _pedir(projeto, "farm")
    ((a, b, _),) = problemas.trechos_parados(mapa, fala, [], corretor._tela_mexendo(projeto))
    assert (a, b) == (100, 190)
    (projeto / "analise" / "imagem.json").unlink()
    assert corretor._tela_mexendo(projeto) is None  # sem o movimento medido, nada sai


# ------------------------------------------------------------------ o pedido
def _cheio(**mais):
    return {"tipo": "episodio", "serie": "Jogo", "episodio": 4, "categoria": "plataforma", "shorts": True, "observacao_nenhuma": True,
            "corretor": False, "papo_chato": "fica", "tirar_saidas": True, "tirar_esperas": True, "resumir_farm": False, **mais}  # fmt: skip


def test_cada_campo_sem_resposta_aparece(monkeypatch):
    monkeypatch.setattr(pedido, "tem_decisao_da_serie", lambda: True)
    assert pedido.faltam(_cheio()) == []
    for chave in pedido.OBRIGATORIOS["episodio"]:
        d = _cheio()
        d.pop("observacao_nenhuma" if chave == "observacao" else chave)
        assert pedido.faltam(d) == [chave]
    assert pedido.faltam({"tipo": "melhores"}) == list(pedido.campos("melhores"))
    assert pedido.faltam({"tipo": "retrospectiva"}) == list(pedido.campos("retrospectiva"))
    monkeypatch.setattr(pedido, "tem_decisao_da_serie", lambda: False)
    assert not set(pedido.faltam({})) & set(pedido.DA_SERIE_NOVA)  # funcao que nao existe nao e cobrada


@pytest.mark.parametrize("lixo", [None, 7, [], {}, {"tipo": 3, "episodio": "x", "shorts": "sim", "categoria": ["a"], "observacao": 9,
                                                      "duracao_alvo_min": "nan", "papo_chato": {}, "episodios": "abc", "ano": True},
                                  {"episodio": float("inf"), "versao": None, "serie": None, "zoeira": "muito", "estranho": 1}])  # fmt: skip
def test_pedido_com_lixo_nunca_da_erro(tmp_path, lixo):
    d = pedido.normalizar(lixo)
    assert (
        set(d) == set(pedido.PADRAO) and d["tipo"] == "episodio" and pedido.faltam(lixo) and not pedido.confirmado(lixo)
    )
    json.dumps(d, allow_nan=False)
    (tmp_path / "pedido.json").write_text(json.dumps(lixo), encoding="utf-8")
    assert pedido.ler(tmp_path)["categoria"] is None
    assert categorias.regras_do_projeto(tmp_path)["categoria"] == "plataforma"  # sem saber, a que menos corta


def test_pedido_quebrado_vale_o_que_menos_corta_e_sem_pedido_vale_o_de_antes(tmp_path):
    assert pedido.ler(tmp_path) is None and not pedido.confirmado(None)
    (tmp_path / "pedido.json").write_text("{quebrado", encoding="utf-8")
    assert categorias.regras_do_projeto(tmp_path)["sem_acao_min"] == categorias.NUNCA


def test_observacao_e_limpa_e_curta():
    d = pedido.normalizar({"observacao": "linha\n### outra\x00" + "x" * 900, "observacao_nenhuma": True})
    assert len(d["observacao"]) == 500 and "\n" not in d["observacao"] and d["observacao_nenhuma"] is False


def test_gravar_nao_confirma_sozinho(tmp_path):
    assert pedido.gravar(tmp_path, _cheio())["confirmado_em"] == "" and not pedido.confirmado(pedido.ler(tmp_path))
    pedido.gravar(tmp_path, {**_cheio(), "confirmado_em": "2026-12-27T10:00:00"})
    assert pedido.confirmado(pedido.ler(tmp_path))


def test_a_serie_lembra_e_nao_perde_o_resto_do_perfil(tmp_path, monkeypatch):
    monkeypatch.setattr(perfil_serie, "PASTA", tmp_path)
    nome = "Jogo: a volta / 2"
    assert pedido.da_serie(nome) is None
    perfil_serie.salvar(nome, {**perfil_serie.padrao(), "cor_destaque": "#123456"})
    assert pedido.da_serie(nome) is None  # tem perfil, mas nunca teve um pedido
    pedido.lembrar(nome, _cheio(categoria="terror", observacao="nao lembra disto"))
    d = pedido.da_serie(nome)
    assert (d["categoria"], d["episodio"], d["shorts"], d["origem"]) == ("terror", 5, True, "serie")
    assert d["observacao"] == "" and not d["observacao_nenhuma"] and d["confirmado_em"] == ""
    assert perfil_serie.carregar(nome)["cor_destaque"] == "#123456"
    gravar_json(perfil_serie.arquivo(nome), {**ler_json(perfil_serie.arquivo(nome)), "categoria": "xis", "zoeira": 5})
    assert perfil_serie.carregar(nome)["categoria"] is None and perfil_serie.carregar(nome)["zoeira"] is None


# ------------------------------------------------------------------ as categorias
def test_categoria_sugerida_pelo_jogo():
    certas = {"Super Mario 64": "plataforma", "Sid Meier's Civilization VI": "estrategia", "MINECRAFT com um amigo": "farm",
              "Resident Evil 4": "terror", "Pokémon Emerald": "historia", "Um jogo que ninguém conhece": "", "": "",
              "Trust": "", "Warkfare": ""}  # fmt: skip
    assert {j: categorias.sugerida(j) for j in certas} == certas


def test_categoria_nunca_corta_mais_que_a_predefinicao():
    base = predefinicoes.da("longo")
    for nome in categorias.todas():
        r = categorias.regras(nome)
        assert all(r[k] >= base[k] for k in ("silencio_min", "sem_acao_min", "sem_jogo_min")), nome
        json.dumps(r, allow_nan=False)


def test_arquivo_de_categorias_estragado(tmp_path, monkeypatch):
    arq = tmp_path / "c.json"
    monkeypatch.setattr(categorias, "ARQUIVO", arq)
    assert categorias.da("farm") == categorias.da("plataforma")
    gravar_json(
        arq,
        {
            "categorias": {
                "farm": {"tela_parada_s": "doze", "corretor_tira_parado": 1, "papo_chato": "apaga", "menu_s": -3}
            }
        },
    )
    assert categorias.da("farm")["tela_parada_s"] is None and categorias.da("farm")["corretor_tira_parado"] is False
    assert categorias.da("farm")["papo_chato"] == "fica" and categorias.da("farm")["menu_s"] == 15
