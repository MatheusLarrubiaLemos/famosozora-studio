# USAR, TESTAR E DESFAZER o que foi aprendido (1.34.0: app/aprendizado/aplicar.py, sinais.py e testes_no_canal.py): quem manda em quem, o
# sorteio, a decisao pelos numeros com publico inventado, o freio, o dono desfazendo e o que some quando o canal e desligado.
import json
import random
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from aprendizado import aplicar, estudo, sinais, tecnicas
from aprendizado import testes_no_canal as tc
from automatico import diario
from canal import api, comparar, guarda
from nucleo import comum, efeitos_video
from nucleo.comum import carregar_config, gravar_json, ler_json

INICIO = "2026-01-01T00:00:00+00:00"


@pytest.fixture
def casa(tmp_path, monkeypatch):
    for m in (estudo, sinais, diario):
        monkeypatch.setattr(m, "PASTA_CANAL", tmp_path)
    monkeypatch.setattr(sinais, "PASTA_SHORTS", tmp_path / "shorts")
    monkeypatch.setattr(api, "pasta_dados", lambda: tmp_path / "canal")
    monkeypatch.setattr(comparar, "ligadas", lambda: True)
    return tmp_path


def cfg(**mais) -> dict:
    return {**carregar_config(), "aprender_aplicar": True, **mais}


def aprendi(formato="short", **valores):
    """O conhecimento.json com estas tecnicas."""
    d = estudo.conhecido()
    d[formato] = [
        {"tecnica": t, "formato": formato, "valor": v, "videos": 6, "canais": 3, "peso": 1.0}
        for t, v in valores.items()
    ]
    estudo.pasta_dados().mkdir(parents=True, exist_ok=True)
    gravar_json(estudo.pasta_dados() / "conhecimento.json", d)


# ------------------------------------------------------------------ quem manda em quem
def test_os_padroes_daqui_sao_os_do_studio():
    c, cat = carregar_config(), efeitos_video.catalogo()["efeitos"]
    assert {k: float(c[k]) for k in aplicar.DO_CONFIG} == aplicar.DO_CONFIG
    assert {k: cat[k[0]][k[1]] for k in aplicar.DO_CATALOGO} == aplicar.DO_CATALOGO
    from shorts.audio_short import NA_MUSICA

    assert NA_MUSICA["silencio_antes"][1] == aplicar.NO_SHORT["silencio_antes_do_susto"]["padrao"]
    assert NA_MUSICA["para"][2] == aplicar.NO_SHORT["musica_some_na_piada"]["padrao"]
    for formato in ("short", "longo"):
        assert set(aplicar.lugares(formato)) <= set(tecnicas.do_formato(formato))


def test_desligado_nada_muda(casa):
    aprendi(texto_curto_na_tela=1.5, fim_na_reacao=2.0)
    aprendi("longo", ritmo_da_fala=2.5, respiro_depois=2.0)
    desligado = {**carregar_config(), "aprender_aplicar": False}
    c = {"id": "C01", "inicio": 10.0, "fim": 30.0, "virada": 20.0}
    aplicar.preparar_shorts([c], "p", None, desligado)
    dados = {}
    aplicar.no_episodio(casa, dados, desligado)
    assert set(c) == {"id", "inicio", "fim", "virada"} and dados == {}
    assert aplicar.texto_do_longo(desligado) == "" == aplicar.texto_da_leitura(desligado)
    assert aplicar.por_cima(desligado, dados) is desligado


def test_o_que_o_dono_mudou_nas_configuracoes_manda(casa):
    aprendi(texto_curto_na_tela=1.5)
    aprendi("longo", ritmo_da_fala=2.5)
    assert aplicar.candidatas("short", cfg()) == {"texto_curto_na_tela": 1.5}
    assert aplicar.candidatas("short", cfg(shorts_texto_tela_s=3.0)) == {}
    dados = {}
    aplicar.no_episodio(casa, dados, cfg())
    assert (
        dados["aprendizado"]["ajustes"]["episodio_pausa_minima"] == 3.25
    )  # tecnica nova: metade do caminho entre 4 e 2,5
    assert aplicar.por_cima(cfg(), dados)["episodio_pausa_minima"] == 3.25
    # ele mudou DEPOIS de a edicao nascer: tambem manda
    assert aplicar.por_cima(cfg(episodio_pausa_minima=8.0), dados)["episodio_pausa_minima"] == 8.0
    assert aplicar.candidatas("longo", cfg(episodio_pausa_minima=8.0)) == {}


def test_o_config_do_dono_nunca_e_regravado(casa, monkeypatch):
    def proibido(*a, **k):
        raise AssertionError("o aprendizado regravou o config.json")

    monkeypatch.setattr(comum, "salvar_config", proibido)
    aprendi(texto_curto_na_tela=1.5, zoom_na_reacao=1.3)
    aprendi("longo", ritmo_da_fala=2.5)
    c = cfg(aprender_testar=True)
    antes = json.dumps(c, sort_keys=True)
    aplicar.do_short("p", 10.0, c)
    aplicar.no_episodio(casa, {}, c)
    tc.conferir(c)
    tc.desfazer("short:zoom_na_reacao")
    assert json.dumps(c, sort_keys=True) == antes
    fonte = "".join(a.read_text(encoding="utf-8") for a in (comum.PASTA_APP / "app" / "aprendizado").glob("*.py")) if (comum.PASTA_APP / "app").is_dir() else ""  # fmt: skip
    assert "salvar_config" not in fonte


def test_duas_que_mexem_na_mesma_coisa_nunca_vao_juntas(casa):
    aprendi(fim_na_reacao=2.0, respiro_depois=1.8, silencio_antes_do_susto=1.2, musica_some_na_piada=1.4)
    usar = aplicar.candidatas("short", cfg())
    grupos = [aplicar.NO_SHORT[t]["grupo"] for t in usar]
    assert len(grupos) == len(set(grupos)) == 2


def test_o_bloco_do_pedido_e_curto_e_so_nosso(casa):
    aprendi("longo", **{t: tecnicas.faixa(t, "longo")[1] for t in aplicar.NO_LONGO})
    texto = aplicar.texto_do_longo(cfg())
    assert 100 < len(texto) <= aplicar.LETRAS and "{" not in texto and "respiro" not in texto
    for formato in ("short", "longo"):
        for t in aplicar.lugares(formato):
            assert all("{" not in f for f in aplicar.frases(formato, {t: 1.4}))


def test_fica_fora_da_nota_e_do_juiz():
    from pathlib import Path

    import shorts.avaliar as avaliar
    import shorts.juiz as juiz

    for m in (avaliar, juiz):
        assert "aprendizado" not in Path(m.__file__).read_text(encoding="utf-8")


# ------------------------------------------------------------------ no Short
def material(palavras, eventos=(), fim=600.0):
    return SimpleNamespace(palavras=palavras, comecos=[p[0] for p in palavras], eventos=list(eventos), fim=fim)


def test_o_fim_do_short_segura_a_reacao_sem_entrar_na_fala_seguinte(casa):
    aprendi(fim_na_reacao=2.0)
    palavras = [(10 + k, 10.6 + k, "oi") for k in range(12)]
    c = {"id": "C1", "inicio": 9.7, "fim": 22.1, "virada": 18.0}
    mat = material(palavras)
    mat.pasta = casa
    aplicar.preparar_shorts([c], "p", mat, cfg())
    assert c["fim"] == 23.6 and c["trecho_do_studio"] == [9.7, 23.6]  # ultima palavra em 21,6 + 2,0
    c2 = {"id": "C2", "inicio": 9.7, "fim": 22.1, "virada": 18.0}
    mat2 = material([*palavras, (22.5, 23.0, "outra")])
    mat2.pasta = casa
    aplicar.preparar_shorts([c2], "p", mat2, cfg())
    assert c2["fim"] == 22.45
    assert set(aplicar.usado(casa)["shorts"]) == {"C1", "C2"} and aplicar.usado(casa)["shorts"]["C1"]["com"] == {"fim_na_reacao": 2.0}  # fmt: skip


def test_os_numeros_chegam_no_short(casa):
    corte = {"aprendizado": {"com": {"texto_curto_na_tela": 1.5, "zoom_na_reacao": 1.3, "zoom_lento_na_tensao": 2.5,
                                     "silencio_antes_do_susto": 1.1, "musica_some_na_piada": 1.2, "inventada": 9}}}  # fmt: skip
    assert aplicar.duracao_do_texto(corte, 2.6, cfg()) == 1.5
    assert aplicar.duracao_do_texto(corte, 3.0, cfg(shorts_texto_tela_s=3.0)) == 3.0
    cat = aplicar.no_catalogo(efeitos_video.catalogo(), corte)["efeitos"]
    assert (
        cat["risada"]["zoom"] == cat["zoom"]["zoom"] == 1.3
        and cat["suspense"]["dura"] == 2.5
        and cat["raiva"]["zoom"] == 1.25
    )
    dele = efeitos_video.catalogo()
    dele["efeitos"]["risada"]["zoom"] = 1.5  # o dono mexeu neste
    assert aplicar.no_catalogo(dele, corte)["efeitos"]["risada"]["zoom"] == 1.5
    assert aplicar.na_musica("silencio_antes", (0, 0.7, 0.2, 0.25, 0.5), corte)[1] == 1.1
    assert aplicar.na_musica("para", (0, 0, 0.3, 0.15, 0.6), corte)[2] == 1.2
    assert aplicar.na_musica("abaixa", (1, 2, 3, 4, 5), corte) == (1, 2, 3, 4, 5)
    assert aplicar.usa({}) == {} == aplicar.usa({"aprendizado": "x"})


# ------------------------------------------------------------------ o sorteio
def test_o_sorteio_e_meio_a_meio_fica_guardado_e_nao_se_repete(casa):
    aprendi(texto_curto_na_tela=1.5, zoom_na_reacao=1.3, fim_na_reacao=2.0, efeito_sonoro_na_virada=2.0)
    c = cfg(aprender_testar=True)
    usos = [aplicar.do_short("live", 10.0 * k, c) for k in range(400)]
    assert len(tc.em_teste()) == 3  # no maximo 3 por vez
    for t in tc.em_teste():
        com = [t in u["com"] for u in usos]
        assert 160 < sum(com) < 240 and all((t in u["com"]) != (t in u["sem"]) for u in usos)
        assert not any(t in u["sempre"] for u in usos)
    a, b = (list(tc.em_teste()))[:2]
    juntos = sum(a in u["com"] and b in u["com"] for u in usos)
    assert 70 < juntos < 130  # uma nao puxa a outra
    assert {k: v for k, v in aplicar.do_short("live", 50.0, c).items() if k != "em"} == {
        k: v for k, v in usos[5].items() if k != "em"
    }


def test_sem_o_canal_nao_ha_teste_e_tudo_entra(casa, monkeypatch):
    aprendi(texto_curto_na_tela=1.5)
    monkeypatch.setattr(comparar, "ligadas", lambda: False)
    u = aplicar.do_short("live", 1.0, cfg(aprender_testar=True))
    assert u["com"] == {"texto_curto_na_tela": 1.5} and u["sempre"] == ["texto_curto_na_tela"] and not tc.em_teste()


# ------------------------------------------------------------------ a decisao, com publico inventado
EFEITOS = {"a": 0.0, "b": 0.5, "c": -0.5}


def publico(sorte, n, efeitos, comeco=0) -> list:
    """n Shorts com 3 tecnicas sorteadas. efeito 1,0 = um desvio padrao do resultado normal de um Short para o outro."""
    out = []
    for k in range(comeco, comeco + n):
        com = [t for t in efeitos if sorte.random() < 0.5]
        bom = sorte.gauss(0, 1) + sum(efeitos[t] for t in com)
        dia = (datetime(2026, 1, 2, tzinfo=UTC) + timedelta(days=k)).isoformat(timespec="seconds")
        out.append({"codigo": f"s{k}", "no_ar": dia, "escolhido_em": dia, "duracao": sorte.uniform(20, 55), "views": 1000,
                    "passou": 62 + 5 * (bom + 0.3 * sorte.gauss(0, 1)), "assistido": 75 + 6 * (bom + 0.3 * sorte.gauss(0, 1)), "ficou": None,
                    "tecnicas": {"com": com, "sem": [t for t in efeitos if t not in com], "sempre": []}})  # fmt: skip
    return out


def ate_o_fim(shorts, t, sorteios=150) -> dict:
    olhado = 0
    for n in range(20, len(shorts) + 1, 20):
        d = tc.decidir(shorts[:n], t, INICIO, olhado, sorteios)
        if d and d["situacao"]:
            return d
        olhado = d["olhado"] if d else olhado
    return {"situacao": "", "n": 0}


def rodadas(quantas, efeitos, t, semente):
    sorte = random.Random(semente)
    return [ate_o_fim(publico(sorte, 60, efeitos), t) for _ in range(quantas)]


@pytest.mark.lento
@pytest.mark.parametrize("parte", range(4))
def test_o_que_nao_faz_nada_quase_nunca_e_aprendido(parte):
    """O criterio do plano: no maximo 5% de falsas "aprendidas". 4 partes de 250, para rodar ao mesmo tempo."""
    r = rodadas(250, EFEITOS, "a", 100 + parte)
    assert (
        sum(x["situacao"] == "aprendida" for x in r) <= 20
    )  # o esperado e perto de 9 em 250; 20 = 8%, folga do sorteio de 250


@pytest.mark.lento
def test_a_que_ajuda_e_achada_e_a_que_atrapalha_sai():
    ajuda = rodadas(120, {**EFEITOS, "a": 1.0}, "a", 7)
    certas = [x["n"] for x in ajuda if x["situacao"] == "aprendida"]
    assert len(certas) >= 0.85 * 120 and sorted(certas)[len(certas) // 2] == 40
    ruim = rodadas(120, {**EFEITOS, "a": -0.8}, "a", 8)
    saiu = [x["n"] for x in ruim if x["situacao"] == "desfeita"]
    assert len(saiu) >= 0.9 * 120 and sorted(saiu)[len(saiu) // 2] <= 40
    assert not any(x["situacao"] == "aprendida" for x in ruim)


def test_so_olha_em_20_40_e_60_e_ignora_short_de_antes_do_teste():
    s = publico(random.Random(3), 60, {**EFEITOS, "a": 2.5})
    assert tc.decidir(s[:19], "a", INICIO) is None
    assert tc.decidir(s[:20], "a", INICIO)["situacao"] == ""  # ajuda muito, mas com 20 ainda e cedo para aprender
    assert tc.decidir(s[:39], "a", INICIO, 20) is None
    assert tc.decidir(s[:40], "a", INICIO, 20, 300)["situacao"] == "aprendida"
    assert tc.decidir(s, "a", "2026-02-15T00:00:00+00:00") is None  # so 16 depois desta data
    parado = [{**x, "passou": 50.0, "assistido": 50.0} for x in s]
    assert tc.decidir(parado, "a", INICIO, 40, 100)["situacao"] == "sem_resposta"


# ------------------------------------------------------------------ o caminho inteiro
def em_teste(**valores):
    gravar_json(tc._arq_testes(), {f"short:{t}": {"situacao": "em_teste", "desde": INICIO, "valor": v, "olhado": 0, "por": "canal"} for t, v in valores.items()})  # fmt: skip


def test_aprendida_entra_em_todos_e_o_canal_desligado_apaga_so_o_que_e_dele(casa):
    aprendi(texto_curto_na_tela=1.5, zoom_na_reacao=1.3)
    em_teste(texto_curto_na_tela=1.5)
    tc._conferir(publico(random.Random(1), 40, {"texto_curto_na_tela": 2.5}))
    assert tc.situacoes()["short:texto_curto_na_tela"]["situacao"] == "aprendida"
    c = cfg(aprender_testar=True)
    usos = [aplicar.do_short("x", k * 10, c) for k in range(30)]
    assert all(u["com"].get("texto_curto_na_tela") == 1.5 and "texto_curto_na_tela" in u["sempre"] for u in usos)
    assert "ajudou" in diario.ler()[0]["texto"]
    (casa / "publicar" / "pacotes").mkdir(parents=True)
    guarda.apagar_tudo()
    assert not tc._arq_resultados().exists() and "short:texto_curto_na_tela" not in tc.situacoes()
    assert {x["tecnica"] for x in estudo.conhecido()["short"]} == {
        "texto_curto_na_tela",
        "zoom_na_reacao",
    }  # o das referencias fica


def test_a_que_atrapalha_sai_na_hora_e_volta_a_fila_em_seis_meses(casa, monkeypatch):
    aprendi(texto_curto_na_tela=1.5)
    em_teste(texto_curto_na_tela=1.5)
    tc._conferir(publico(random.Random(1), 40, {"texto_curto_na_tela": -2.5}))
    assert tc.situacoes()["short:texto_curto_na_tela"]["situacao"] == "desfeita"
    c = cfg(aprender_testar=True)
    assert aplicar.do_short("x", 1, c)["com"] == {} and not tc.em_teste()
    daqui = datetime.now(UTC) + timedelta(days=tc.DE_NOVO_DIAS + 1)
    monkeypatch.setattr(tc, "_agora", lambda: daqui)
    aplicar.do_short("x", 1, c)
    assert list(tc.em_teste()) == ["texto_curto_na_tela"]


def test_desfazer_volta_o_video_seguinte_ao_jeito_de_antes(casa):
    antes = aplicar.do_short("x", 1, cfg())
    aprendi(texto_curto_na_tela=1.5)
    aprendi("longo", ritmo_da_fala=2.5)
    assert aplicar.do_short("x", 1, cfg())["com"]
    tc.desfazer("short:texto_curto_na_tela")
    tc.desfazer("longo:ritmo_da_fala")
    assert aplicar.do_short("x", 1, cfg())["com"] == antes["com"] == {}
    dados = {}
    aplicar.no_episodio(casa, dados, cfg())
    assert dados == {}
    tela = tc.para_a_tela(cfg())
    assert {x["situacao"] for x in tela["linhas"]} == {"desfeita"} and not any(x["pode"] for x in tela["linhas"])
    tc.usar_de_novo("short:texto_curto_na_tela")
    assert aplicar.do_short("x", 1, cfg())["com"] == {"texto_curto_na_tela": 1.5}
    with pytest.raises(ValueError):
        tc.desfazer("short:qualquer")


def test_freio_de_emergencia(casa):
    aprendi(texto_curto_na_tela=1.5)
    em_teste(texto_curto_na_tela=1.5)
    s = publico(random.Random(1), 30, {"texto_curto_na_tela": 0.0})
    tc._conferir(s)
    assert tc.em_teste()  # nada de errado: segue
    for x in s[-5:]:
        x["passou"], x["assistido"] = 5.0, 5.0
    s[-1]["tecnicas"]["com"] = ["texto_curto_na_tela"]
    gravar_json(tc._arq_resultados(), {"short:zoom_na_reacao": {"situacao": "aprendida", "em": INICIO, "valor": 1.3, "firme": True},
                                       "short:fim_na_reacao": {"situacao": "aprendida", "em": INICIO, "valor": 2.0}})  # fmt: skip
    tc._conferir(s)
    agora = tc.situacoes()
    assert (
        not tc.em_teste()
        and agora["short:texto_curto_na_tela"]["situacao"] == "suspensa" == agora["short:fim_na_reacao"]["situacao"]
    )
    assert agora["short:zoom_na_reacao"]["situacao"] == "aprendida"  # o ultimo conjunto bom fica
    assert "entre os piores" in diario.ler()[0]["texto"]
    quantos = len(diario.ler())
    tc._conferir(s)  # os mesmos 5 nao puxam o freio de novo
    assert len(diario.ler()) == quantos


def test_arquivo_preso_nao_apaga_os_testes(casa, monkeypatch):
    aprendi(texto_curto_na_tela=1.5)
    em_teste(zoom_na_reacao=1.3)
    monkeypatch.setattr(estudo.time, "sleep", lambda s: None)
    ler = type(casa).read_text

    def preso(self, *a, **k):
        if self.name == "testes.json":
            raise PermissionError("em uso")
        return ler(self, *a, **k)

    with monkeypatch.context() as m:
        m.setattr(type(casa), "read_text", preso)
        with pytest.raises(PermissionError):
            tc.desfazer("short:texto_curto_na_tela")
    assert list(tc.em_teste()) == ["zoom_na_reacao"]


def test_peso_da_nota_nao_conclui_se_uma_tecnica_entrou_no_meio():
    from canal import aprender

    sem = [{"tecnicas": None}] * 3
    assert aprender._mesmo_jeito(
        sem, [{"tecnicas": {"com": ["a"], "sem": [], "sempre": []}}]
    )  # sorteada: nao atrapalha
    assert not aprender._mesmo_jeito(sem, [{"tecnicas": {"com": ["a"], "sem": [], "sempre": ["a"]}}])


# ------------------------------------------------------------------ os sinais do dono
def postou(k, **mudou):
    sinais.guardar({"o_que": "postou", "projeto": f"p{k}", "video": "short:1", "mudou": mudou})


def test_a_mesma_mudanca_em_cinco_videos_vira_ajuste(casa):
    for k in range(4):
        postou(k, fim=1.0, sem_texto=True)
    postou(3, fim=1.0, sem_texto=True)  # o mesmo Short outra vez conta uma vez so
    sinais._aprender()
    assert sinais.valendo() == {}
    postou(5, fim=1.2)
    postou(6, fim=-2.0)  # um para o outro lado nao puxa a conta
    sinais._aprender()
    assert sinais.valendo() == {"fim": 1.0}
    aprendi(fim_na_reacao=2.0)
    assert aplicar.candidatas("short", cfg()) == {}  # o jeito dele vale mais que a tecnica
    palavras = [(10 + k, 10.6 + k, "oi") for k in range(12)]
    c, mat = {"id": "C1", "inicio": 9.7, "fim": 22.1, "virada": 18.0}, material(palavras)
    mat.pasta = casa
    aplicar.preparar_shorts([c], "p", mat, cfg())
    assert c["fim"] == 23.1
    sinais.desfazer("fim")
    sinais._aprender()  # os sinais velhos nao trazem de volta o que ele desfez
    assert sinais.valendo() == {}


def test_postar_sem_mexer_nao_conta(casa):
    for k in range(9):
        postou(k)
    sinais._aprender()
    assert sinais.do_dono() == {}


def test_o_que_o_dono_mudou_no_short_e_visto(casa):
    from shorts import edicao

    p = casa / "shorts" / "live"
    p.mkdir(parents=True)
    corte = {"inicio": "00:00:10", "fim": "00:00:31", "titulo": "a", "trecho_do_studio": [10.0, 30.0]}
    gravar_json(
        p / "cortes.json", {"versao": 4, "cortes": [corte, {"inicio": "00:01:00", "fim": "00:01:20", "titulo": "b"}]}
    )
    edicao.salvar_meu_plano(
        p, 1, 10.0, 31.0, {"texto_tela": "", "efeitos": {"risada-12.00": False}, "enquadramento": "jogo"}
    )
    assert sinais.mudancas(p, 1) == {
        "fim": 1.0,
        "sem_texto": True,
        "sem_efeito:risada": True,
        "enquadramento:jogo": True,
    }
    assert sinais.mudancas(p, 2) is None  # Short de antes disto existir
    sinais.ao_postar(
        [
            {"tipo": "short", "projeto": "live", "n": 1},
            {"tipo": "short", "projeto": "nao existe", "n": 1},
            {"tipo": "longo"},
        ]
    )
    assert [s["o_que"] for s in sinais.ler()] == ["postou"]


def test_o_ajuste_do_dono_entra_no_corte():
    usado = {
        "com": {},
        "sem": [],
        "sempre": [],
        "do_dono": {"sem_texto": True, "sem_gancho": True, "sem_efeito:risada": True, "enquadramento:jogo": True},
    }
    corte = {
        "texto_tela": "oi",
        "abertura": {"inicio": 1, "fim": 3},
        "efeitos_video": [{"tipo": "risada"}, {"tipo": "susto"}],
    }
    novo = aplicar.no_corte(corte, {"aprendizado": usado})
    assert novo["texto_tela"] == "" and novo["abertura"] is None and novo["enquadramento"] == "jogo"
    assert [e["tipo"] for e in novo["efeitos_video"]] == ["susto"]


def test_descartar_muito_o_que_tem_a_tecnica_tira_ela(casa):
    aprendi(texto_curto_na_tela=1.5)
    em_teste(texto_curto_na_tela=1.5)
    for k in range(5):
        sinais.guardar({"o_que": "descartou", "projeto": "p", "video": f"short:{k}", "tecnicas": {"com": ["texto_curto_na_tela"], "sem": [], "em": "2026-02-01"}})  # fmt: skip
    tc._conferir([])
    s = tc.situacoes()["short:texto_curto_na_tela"]
    assert s["situacao"] == "desfeita" and s["por"] == "dono"


# ------------------------------------------------------------------ o episodio
def test_a_pausa_aprendida_muda_o_plano_do_episodio(casa):
    from videos_longos import pausas

    palavras = [(0.0, 10.0), (13.5, 20.0)]
    novo = aplicar.por_cima(
        cfg(), {"aprendizado": {"ajustes": {"episodio_pausa_minima": 3.0, "episodio_contexto_antes": 1.5}}}
    )
    assert pausas.pausas_para_cortar(palavras, 0, 20, cfg()) == []
    assert pausas.pausas_para_cortar(palavras, 0, 20, novo) == [(11.0, 12.0)]
    estranho = {"aprendizado": {"ajustes": {"autoedit_versao_padrao": 5, "episodio_pausa_minima": "x"}}}
    assert aplicar.por_cima(cfg(), estranho) == cfg()  # so mexe no que esta na lista


def test_no_video_longo_decide_onde_o_publico_sai(casa, monkeypatch):
    from canal import aprender, partes

    aprendi("longo", volta_ao_jogo=60.0)
    monkeypatch.setattr(comum, "PASTA_SHORTS", casa / "shorts")
    onde = {f"v{k}": {"tipo": "longo", "projeto": f"p{k}", "id": "", "n": None} for k in range(5)}
    for v in onde.values():
        p = casa / "shorts" / v["projeto"]
        p.mkdir(parents=True)
        gravar_json(p / aplicar.USADO, {"longo": {"com": {"volta_ao_jogo": 60.0}}})
    monkeypatch.setattr(partes, "projetos", lambda ctx=None: onde)
    pedido = []
    monkeypatch.setattr(aprender, "por_trecho", lambda g, so=None: pedido.append(so) or {"videos": 5, "linhas": [{"papel": "conversa", "diz": "sai"}]})  # fmt: skip
    tc._os_longos()
    assert pedido == [set(onde)] and tc.situacoes()["longo:volta_ao_jogo"]["situacao"] == "desfeita"
    assert aplicar.candidatas("longo", cfg()) == {}


def test_a_tela_recebe_uma_linha_por_tecnica(casa):
    aprendi(texto_curto_na_tela=1.5, ritmo_da_fala=0.9)
    linhas = {x["chave"]: x for x in tc.para_a_tela(cfg())["linhas"]}
    assert linhas["short:texto_curto_na_tela"]["pode"] and linhas["short:texto_curto_na_tela"]["faz"]
    assert "não tem onde" in linhas["short:ritmo_da_fala"]["por_que"]
    mudado = {x["chave"]: x for x in tc.para_a_tela(cfg(shorts_texto_tela_s=3.0))["linhas"]}
    assert "configurações" in mudado["short:texto_curto_na_tela"]["por_que"]
    assert ler_json(tc._arq_testes(), None) is None  # so olhar a tela nao comeca teste nenhum


# ------------------------------------------------------------------ o mesmo material com e sem (qualidade/comparar.py --conhecimento)
def test_com_e_sem_conhecimento_na_copia(casa, monkeypatch):
    from aprendizado import refazer
    from shorts import edicao

    aprendi(fim_na_reacao=2.0, texto_curto_na_tela=1.5)
    aprendi("longo", ritmo_da_fala=2.5)
    p = casa / "shorts" / "live"
    p.mkdir(parents=True)
    falas = [
        {
            "inicio": 10.0,
            "fim": 21.6,
            "texto": "oi",
            "palavras": [{"i": 10 + k, "f": 10.6 + k, "p": "oi"} for k in range(12)],
        }
    ]
    gravar_json(p / "transcricao.json", {"segmentos": falas})
    gravar_json(p / "projeto.json", {"duracao": 600})
    corte = {"inicio": "00:00:09.700", "fim": "00:00:22.100", "virada": "00:00:18.000", "titulo": "a"}
    gravar_json(p / "cortes.json", {"versao": 4, "cortes": [corte, dict(corte)]})
    gravar_json(p / "edicao.json", {"versao": 3})
    edicao.salvar_sugestao(p, 1, {"corte": {"inicio": 9.7, "fim": 22.1}}, {"texto": {"dura": 2.6}})
    edicao.salvar_meu_plano(p, 2, 9.7, 22.1, {"texto_tela": "meu"})
    refazer.shorts(p, True, cfg())
    refazer.episodio(p, True, cfg())
    c = ler_json(p / "cortes.json")["cortes"]
    assert aplicar.usa(c[0]) == {"fim_na_reacao": 2.0, "texto_curto_na_tela": 1.5} and c[0]["fim"] > corte["fim"]
    assert c[1] == corte  # o que o dono mexeu sai igual dos dois lados
    assert not edicao.arq_sugestao(p, 1).exists() and ler_json(p / "edicao.json")["aprendizado"]["ajustes"]
    refazer.shorts(p, False, cfg())  # tirar o conhecimento devolve o corte de antes
    refazer.episodio(p, False, cfg())
    c = ler_json(p / "cortes.json")["cortes"]
    assert (c[0]["inicio"], c[0]["fim"]) == (corte["inicio"], corte["fim"]) and not aplicar.usa(c[0])
    assert ler_json(p / "edicao.json") == {"versao": 3}


# ------------------------------------------------------------------ os defeitos que o revisor de fora achou
FALAS = [(10 + k, 10.6 + k, "oi") for k in range(12)]


def um_corte(casa, falas=FALAS, inicio=9.7, fim=22.1, virada=18.0):
    c, mat = {"id": "C1", "inicio": inicio, "fim": fim, "virada": virada}, material(falas)
    mat.pasta = casa
    return c, mat


def test_encurtar_o_fim_nunca_corta_a_virada(casa):
    for k in range(5):
        postou(k, fim=-2.0)
    sinais._aprender()
    c, mat = um_corte(casa, FALAS[:9], virada=21.0)
    aplicar.preparar_shorts([c], "p", mat, cfg())
    assert 21.0 < c["fim"] < 22.1


def test_shorts_escolhidos_antes_do_ajuste_nao_dobram_ele(casa):
    def leva(comeco, ja_vinha, dia):
        for k in range(comeco, comeco + 5):
            sinais.guardar(
                {"o_que": "postou", "projeto": f"p{k}", "video": "short:1", "mudou": {"fim": 1.0}, "ja_vinha": ja_vinha}
            )
        s = ler_json(sinais.arquivo())
        for x in s[-5:]:
            x["em"] = dia
        gravar_json(sinais.arquivo(), s)
        sinais._aprender()

    leva(0, [], "2099-01-01T00:00:00")
    leva(5, [], "2099-01-02T00:00:00")  # da mesma live, escolhidos antes: sao o mesmo 1 s de sempre
    assert sinais.valendo() == {"fim": 1.0}
    leva(10, ["fim"], "2099-01-03T00:00:00")  # estes ja vieram esticados, e ele esticou mais
    assert sinais.valendo() == {"fim": 2.0}


@pytest.mark.parametrize("nome", ["sinais.json", "do_dono.json"])
def test_arquivo_preso_nao_apaga_os_sinais(casa, monkeypatch, nome):
    monkeypatch.setattr(estudo.time, "sleep", lambda s: None)
    for k in range(9):
        postou(k, fim=1.0)
    sinais._aprender()
    antes = (sinais.ler(), sinais.do_dono())
    ler = type(casa).read_text
    with monkeypatch.context() as m:
        m.setattr(type(casa), "read_text", lambda self, *a, **k: (_ for _ in ()).throw(PermissionError("em uso")) if self.name == nome else ler(self, *a, **k))  # fmt: skip
        with pytest.raises(PermissionError):
            sinais.desfazer("fim") if nome == "do_dono.json" else postou(99)
    assert (sinais.ler(), sinais.do_dono()) == antes


def test_o_dono_desfaz_no_meio_da_conta_e_vale_o_dele(casa, monkeypatch):
    aprendi(texto_curto_na_tela=1.5)
    em_teste(texto_curto_na_tela=1.5)
    real = tc.decidir
    monkeypatch.setattr(tc, "decidir", lambda *a, **k: (tc.desfazer("short:texto_curto_na_tela"), real(*a, **k))[1])
    tc._conferir(publico(random.Random(1), 40, {"texto_curto_na_tela": 2.5}))
    s = tc.situacoes()["short:texto_curto_na_tela"]
    assert (s["situacao"], s["por"]) == ("desfeita", "dono") and "ajudou" not in str(diario.ler())


def test_dois_processos_nao_perdem_sinal(casa):
    import subprocess
    import sys

    filho = ("import sys; from pathlib import Path\nfrom aprendizado import estudo, sinais\n"
             "estudo.PASTA_CANAL = sinais.PASTA_CANAL = Path(sys.argv[1])\n"
             "for k in range(30): sinais.guardar({'o_que': 'postou', 'projeto': sys.argv[2] + str(k), 'video': 'short:1', 'mudou': {}})")  # fmt: skip
    ps = [subprocess.Popen([sys.executable, "-c", filho, str(casa), x], cwd=comum.FERRAMENTAS) for x in "ab"]
    assert [p.wait(60) for p in ps] == [0, 0] and len(sinais.ler()) == 60


def test_o_efeito_que_o_dono_sempre_tira_nao_volta_sozinho():
    from shorts import plano_visual

    corte = {
        "inicio": 10.0,
        "fim": 40.0,
        "virada": 25.0,
        "prova": "kkk",
        "efeitos_video": [{"tipo": "risada", "tempo": 25.2, "prova": "x"}],
    }
    m = {"n": 1, "ini": 10.0, "fim": 40.0, "dur": 30.0, "internos": [], "projeto": "p"}
    s = {"palavras": [(24.0, 24.9, "kkk")], "eventos": [{"tipo": "risada", "inicio": 25.3, "fim": 28.0, "forca": 1.0}], "marcadores": [],
         "olhares": {}, "camera": [0.7, 0.7, 0.3, 0.3]}  # fmt: skip
    novo = aplicar.no_corte(dict(corte), {"aprendizado": {"com": {}, "do_dono": {"sem_efeito:risada": True}}})
    assert not any(e["tipo"] == "risada" for e in plano_visual.montar(novo, m, s, carregar_config())["efeitos"])
    sem = plano_visual.montar({**corte, "efeitos_video": []}, m, s, carregar_config())
    assert (
        any(e["tipo"] == "risada" for e in sem["efeitos"]) and "aprendizado" not in sem
    )  # desligado: o plano e o de sempre


def test_o_ajuste_do_dono_encerra_o_teste_da_mesma_coisa(casa):
    aprendi(fim_na_reacao=2.0)
    c = cfg(aprender_testar=True)
    assert list(tc.abrir(c)) == ["fim_na_reacao"]
    for k in range(5):
        postou(k, fim=1.0)
    sinais._aprender()
    u = aplicar.do_short("p", 1, c)
    assert u["com"] == {} and u["sem"] == [] and not tc.em_teste()


def test_a_aprovada_pelo_canal_fica_mesmo_se_a_referencia_mudar(casa):
    aprendi(texto_curto_na_tela=1.5, zoom_na_reacao=1.3)
    tc._gravar(
        tc._arq_resultados(), {"short:texto_curto_na_tela": {"situacao": "aprendida", "em": INICIO, "valor": 1.5}}
    )
    em_teste(zoom_na_reacao=1.3)
    aprendi()
    c = cfg(aprender_testar=True)
    assert aplicar.do_short("p", 1, c)["sempre"] == ["texto_curto_na_tela"]
    assert {x["chave"] for x in tc.para_a_tela(c)["linhas"] if x["pode"]} == {
        "short:texto_curto_na_tela",
        "short:zoom_na_reacao",
    }
    assert "zoom_na_reacao" not in aplicar.candidatas("short", c)


def test_os_shorts_que_abrem_o_teste_contam():
    s = publico(random.Random(3), 20, {**EFEITOS, "a": 0.0})
    for x in s:
        x["escolhido_em"], x["tecnicas"]["em"] = "2025-12-31T23:56:00+00:00", INICIO
    assert tc.decidir(s, "a", INICIO, 0, 50)["n"] == 20


def test_escolher_o_que_ja_estava_nao_e_mudanca(casa):
    from shorts import edicao

    p = casa / "shorts" / "live"
    p.mkdir(parents=True)
    corte = {"inicio": "00:00:10", "fim": "00:00:30", "titulo": "a", "trecho_do_studio": [10.0, 30.0]}
    gravar_json(p / "cortes.json", {"versao": 4, "cortes": [corte]})
    edicao.salvar_sugestao(p, 1, {}, {"enquadramento": {"usado": "jogo"}})
    edicao.salvar_meu_plano(p, 1, 10.0, 30.0, {"enquadramento": "jogo"})
    assert sinais.mudancas(p, 1) == {}
    edicao.salvar_meu_plano(p, 1, 10.0, 30.0, {"enquadramento": "reacao"})
    assert sinais.mudancas(p, 1) == {"enquadramento:reacao": True}


def test_erro_no_meio_devolve_o_corte_de_antes(casa, monkeypatch):
    aprendi(fim_na_reacao=2.0)
    c, mat = um_corte(casa)
    with monkeypatch.context() as m:
        m.setattr(aplicar, "_anotar", lambda *a, **k: (_ for _ in ()).throw(PermissionError("preso")))
        aplicar.preparar_shorts([c], "p", mat, cfg())
    assert c["fim"] == 23.6 and c["aprendizado"]["com"]  # o registro que vale e o do corte
    c, mat = um_corte(casa)
    mat.comecos = None  # erro nas contas
    aplicar.preparar_shorts([c], "p", mat, cfg())
    assert c == {"id": "C1", "inicio": 9.7, "fim": 22.1, "virada": 18.0}


def test_candidato_guardado_perde_a_tecnica_desfeita(casa):
    aprendi(fim_na_reacao=2.0, texto_curto_na_tela=1.5)
    c, mat = um_corte(casa)
    aplicar.preparar_shorts([c], "p", mat, cfg())
    corte = aplicar.no_corte({"inicio": "00:00:09.700", "fim": "00:00:23.600"}, c)
    assert aplicar.conferir_de_novo(corte, cfg()) == corte
    tc.desfazer("short:fim_na_reacao")
    novo = aplicar.conferir_de_novo(corte, cfg())
    assert aplicar.usa(novo) == {"texto_curto_na_tela": 1.5} and novo["fim"] == "00:00:22.100"
    assert aplicar.usa(aplicar.conferir_de_novo(corte, {**cfg(), "aprender_aplicar": False})) == {}


def test_no_longo_so_video_novo_julga_de_novo(casa, monkeypatch):
    from canal import aprender, partes

    aprendi("longo", volta_ao_jogo=60.0)
    monkeypatch.setattr(comum, "PASTA_SHORTS", casa / "shorts")
    onde = {f"v{k}": {"tipo": "longo", "projeto": f"p{k}"} for k in range(5)}
    monkeypatch.setattr(partes, "projetos", lambda ctx=None: onde)
    monkeypatch.setattr(aplicar, "usado", lambda p: {"longo": {"com": {"volta_ao_jogo": 60.0}}})
    monkeypatch.setattr(aprender, "por_trecho", lambda g, so=None: {"linhas": [{"papel": "conversa", "diz": "sai"}]})
    tc._os_longos()
    daqui = datetime.now(UTC) + timedelta(days=tc.DE_NOVO_DIAS + 1)
    monkeypatch.setattr(tc, "_agora", lambda: daqui)
    tc._os_longos()
    assert "longo:volta_ao_jogo" not in tc.situacoes()
    onde.update({f"n{k}": {"tipo": "longo", "projeto": f"n{k}"} for k in range(5)})
    tc._os_longos()
    assert tc.situacoes()["longo:volta_ao_jogo"]["situacao"] == "desfeita"


def test_descartes_contam_no_segundo_teste(casa):
    aprendi(texto_curto_na_tela=1.5)
    em_teste(texto_curto_na_tela=1.5)
    velho = {"situacao": "suspensa", "em": INICIO, "ate": "2026-01-31T00:00:00+00:00", "valor": 1.5}
    tc._gravar(tc._arq_resultados(), {"short:texto_curto_na_tela": velho})
    for k in range(5):
        sinais.guardar({"o_que": "descartou", "projeto": "p", "video": f"short:{k}", "tecnicas": {"com": ["texto_curto_na_tela"], "sem": [], "em": "2026-02-01"}})  # fmt: skip
    tc._conferir([])
    assert not tc.em_teste()


def test_a_comparacao_respeita_o_desfazer_e_o_editor(casa, monkeypatch):
    from aprendizado import refazer
    from qualidade import comparar as q

    aprendi(texto_curto_na_tela=1.5)
    tc.desfazer("short:texto_curto_na_tela")
    q.por_o_conhecimento(casa / "lado", casa, casa, True)
    with monkeypatch.context() as m:
        m.setattr(estudo, "PASTA_CANAL", casa / "lado" / "_t")
        assert aplicar.candidatas("short", cfg()) == {}
    p = casa / "shorts" / "live"
    corte = {"inicio": "00:00:05", "fim": "00:00:35", "titulo": "a", "aprendizado": {"com": {}, "pontas": [9.7, 22.1]}}
    (p / "edicao_shorts").mkdir(parents=True)
    gravar_json(p / "cortes.json", {"versao": 4, "cortes": [corte]})
    gravar_json(p / "edicao_shorts" / "01_autoedit.json", {"tipo": "short"})
    refazer.shorts(p, False, cfg())
    assert ler_json(p / "cortes.json")["cortes"][0]["fim"] == "00:00:35"


def test_episodio_ja_analisado_anota_o_que_foi_no_pedido(casa, monkeypatch):
    from videos_longos import edicao_com_claude

    aprendi("longo", respiro_antes=1.5, ritmo_da_fala=2.5)
    p = casa / "live"
    p.mkdir()
    gravar_json(p / "edicao.json", {"versao": 3, "trechos": []})
    edicao_com_claude.salvar_edicao(p, {"cortes": [], "titulo": "x"})
    assert "aprendizado" not in ler_json(p / "edicao.json")  # desligado
    monkeypatch.setattr(aplicar, "carregar_config", lambda: cfg())
    edicao_com_claude.salvar_edicao(p, {"cortes": [], "titulo": "x"})
    assert (
        "respiro_antes" in aplicar.usado(p)["longo"]["com"]
        and ler_json(p / "edicao.json")["aprendizado"]["ajustes"] == {}
    )


def test_desligar_o_canal_limpa_o_diario_do_que_veio_dele(casa):
    tc._diario("Testei em 40 Shorts e ajudou")
    tc._diario("Você desfez", do_canal=False)
    diario.tirar_do_canal()
    assert [x["texto"] for x in diario.ler()] == ["Você desfez"]
