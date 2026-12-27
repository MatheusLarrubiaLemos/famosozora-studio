# "EU TERIA CORTADO" (docs/PLANO SERIES.md, Fase 4): a lista em Prontos, o Certo e o Errado, a pergunta que so aparece uma vez, o kit de prova
# dos cortes, e a passagem das contas para o edicao.json e para o cartao do farm.
import shutil

import pytest
from test_decidir_serie import acontece, live
from test_studio_unico import _foto, navegador, sem_tarefas  # noqa: F401 - o navegador de verdade

from autoedit import decidir_serie as ds
from autoedit import trechos
from interface_web import acoes, automacao, prontos_serie
from nucleo import comum
from nucleo.comum import PASTA_SHORTS, gravar_json, ler_json
from qualidade import kit_cortes


@pytest.fixture
def respostas(tmp_path, monkeypatch):
    monkeypatch.setattr(prontos_serie, "RESPOSTAS", tmp_path / "respostas.json")
    monkeypatch.setattr(kit_cortes, "PASTA", tmp_path / "kit")
    cfg = {"serie_modo": "marcar"}
    monkeypatch.setattr(prontos_serie, "carregar_config", lambda: cfg)
    monkeypatch.setattr(prontos_serie, "salvar_config", cfg.update)
    return cfg


def marca(a, b, motivo="saida", **mais):
    return {"inicio": a, "fim": b, "acao": "manter", "motivo": motivo, "origem": "auto", "confianca": "alta", "revisado": False,
            "nota": "Você saiu e voltou", "teria": True, "sinais": ["jogo parado"], **mais}  # fmt: skip


@pytest.fixture
def projeto():
    p = PASTA_SHORTS / "Serie marcada"
    p.mkdir(parents=True, exist_ok=True)
    gravar_json(p / "projeto.json", {"video": str(p / "live.mp4"), "duracao": 5000})
    gravar_json(p / "edicao.json", {"trechos": [marca(k * 100, k * 100 + 60) for k in range(1, 13)]
                + [marca(2000, 2100, teria=False), marca(2200, 2300, revisado=True), marca(2400, 2500, "farm", acao="cortar"), marca(2600, 2700, "papo_fora")]})  # fmt: skip
    yield p
    shutil.rmtree(p, ignore_errors=True)


def test_so_aparece_o_que_o_studio_teria_tirado(respostas, projeto):
    assert len(prontos_serie.marcados(projeto.name)) == 12
    assert prontos_serie.resumo(projeto.name) == {"trechos": 12, "segundos": 720, "faltam": 12}
    assert prontos_serie.resumo("nao existe") is None


def test_dez_certos_perguntam_uma_vez_e_o_video_nao_muda(respostas, projeto):
    antes = (projeto / "edicao.json").read_bytes()
    for k in range(1, 11):
        r = acoes.executar("serie_resposta", {"projeto": projeto.name, "inicio": k * 100, "certo": True})
        assert r["ok"] and r["perguntar"] is (k == 10)
    assert (projeto / "edicao.json").read_bytes() == antes
    acoes.executar("config_serie_modo", {"modo": "marcar"})  # "Continue so marcando": nao pergunta de novo
    r = acoes.executar("serie_resposta", {"projeto": projeto.name, "inicio": 1100, "certo": True})
    assert r["perguntar"] is False and respostas["serie_modo"] == "marcar"
    acoes.executar("config_serie_modo", {"modo": "cortar"})
    assert respostas["serie_modo"] == "cortar"


def test_um_errado_em_dez_nao_libera_e_vira_caso_do_kit(respostas, projeto):
    for k in range(1, 11):
        r = acoes.executar("serie_resposta", {"projeto": projeto.name, "inicio": k * 100, "certo": k != 3})
    assert r["perguntar"] is False
    casos = kit_cortes.ler(projeto.name)["casos"]
    assert len(casos) == 10 and [c["inicio"] for c in casos if not c["deve_sair"]] == [300]
    acoes.executar(
        "serie_resposta", {"projeto": projeto.name, "inicio": 300, "certo": True}
    )  # mudou de ideia: troca, nao soma
    assert len(kit_cortes.ler(projeto.name)["casos"]) == 10 and prontos_serie.resumo(projeto.name)["faltam"] == 2


@pytest.mark.parametrize(
    "dados",
    [
        {"projeto": "../fora", "inicio": 100, "certo": True},
        {"inicio": 100, "certo": "sim"},
        {"inicio": 9999, "certo": True},
    ],
)
def test_resposta_estranha_e_recusada(respostas, projeto, dados):
    assert not acoes.executar("serie_resposta", {"projeto": projeto.name, **dados})["ok"]
    assert not acoes.executar("config_serie_modo", {"modo": "tudo"})["ok"]


def test_a_ponte_nao_responde_nem_libera():
    assert not {"serie_resposta", "config_serie_modo", "serie_marcas"} & set(automacao.PERMITIDAS)
    assert {"serie_modo", "serie_modo_perguntado"} <= set(comum.SO_DESTE_PC)


# ------------------------------------------------------------------ o kit
def test_kit_as_contas(respostas):
    kit = {"projeto": "x", "completo": True, "casos": [
        {"inicio": 100, "fim": 200, "tipo": "saida", "deve_sair": True}, {"inicio": 300, "fim": 600, "tipo": "farm", "deve_sair": True},
        {"inicio": 700, "fim": 800, "tipo": "jogo", "deve_sair": False}]}  # fmt: skip
    corte = {"motivo": "saida", "sinais": ["jogo parado"]}
    r = kit_cortes.conferir_live(
        kit,
        [
            {**corte, "inicio": 105, "fim": 200},
            {**corte, "inicio": 750, "fim": 790},
            {**corte, "inicio": 900, "fim": 950},
        ],
    )
    assert (r["certos"], r["errados"], r["jogo_cortado"]) == (1, 2, 40.0) and r["achar"] == {
        "espera": [1, 1],
        "farm": [0, 1],
    }
    assert len(r["erros"]) == 3 and "jogo parado" in r["erros"][0]
    r = kit_cortes.conferir_live({**kit, "completo": False}, [{**corte, "inicio": 900, "fim": 950}])
    assert (r["errados"], r["sem_resposta"]) == (0, 1)


def test_kit_so_passa_com_tres_lives_e_nenhum_jogo_cortado(respostas):
    for n in range(3):
        for a, b, tipo in ((100, 200, "saida"), (300, 600, "farm")):
            kit_cortes.marcar(f"live {n}", a, b, tipo, True)
        kit_cortes.marcar(f"live {n}", 700, 800, "jogo", False)
        assert kit_cortes.conferir(
            lambda p: [{"inicio": 100, "fim": 200, "motivo": "saida"}, {"inicio": 310, "fim": 590, "motivo": "farm"}]
        )["passou"] is (n == 2)
    r = kit_cortes.conferir(
        lambda p: [{"inicio": 100, "fim": 200, "motivo": "saida"}, {"inicio": 310, "fim": 750, "motivo": "farm"}]
    )
    assert not r["passou"] and "Ainda não passou" in kit_cortes.texto(r)
    assert "vazio" in kit_cortes.texto({**r, "lives": 0})


# ------------------------------------------------------------------ das contas para o edicao.json
@pytest.fixture
def olhada(monkeypatch, tmp_path):
    """Uma live olhada, com uma sala de espera, um farm e um menu que a analise de sempre ja tira."""
    cfg = {"olhar_live": True, "serie_modo": "marcar", "serie_farm_mostra_s": 30}
    m = live("farm", acont=[acontece(0, 200), acontece(200, 300, "espera"), acontece(300, 400), acontece(400, 1000, "farm", cartao="minerando ferro"),
                            acontece(1000, 1200)])  # fmt: skip
    monkeypatch.setattr(comum, "carregar_config", lambda: cfg)
    monkeypatch.setattr(ds, "ligado", lambda p, c=None: m["pedido"] if cfg["olhar_live"] else None)
    monkeypatch.setattr(ds, "material", lambda *a: m)
    base = [{"inicio": 210.0, "fim": 290.0, "acao": "cortar", "motivo": "sem_jogo", "origem": "auto", "confianca": "alta", "revisado": False},
            {"inicio": 600.0, "fim": 640.0, "acao": "cortar", "motivo": "sem_acao", "origem": "auto", "confianca": "alta", "revisado": False}]  # fmt: skip
    return cfg, base, tmp_path


def dura(t):
    return trechos.duracao_final(trechos.normalizar(t, 1200), 1200)


def test_marcar_deixa_tudo_no_video_e_cortar_tira(olhada):
    cfg, base, p = olhada
    marcado = ds.com_serie(p, base, 1200)
    assert dura(marcado) == 1160  # a tela parada de sempre sai; a sala de espera passou a ser so sugestao
    assert {t["motivo"] for t in marcado if t["acao"] == "manter" and t["teria"]} == {"espera_amigo", "farm"}
    cfg["serie_modo"] = "cortar"
    cortado = ds.com_serie(p, base, 1200)
    assert dura(cortado) == pytest.approx(1200 - 100 - 555, abs=2) and ds.com_serie(p, base, 1200) == cortado
    assert next(t for t in trechos.normalizar(cortado) if t["motivo"] == "farm")["cartao"] == "minerando ferro"
    cfg["olhar_live"] = False
    assert ds.com_serie(p, base, 1200) is base


def test_o_que_o_dono_recusou_nao_volta(olhada):
    cfg, base, p = olhada
    cfg["serie_modo"] = "cortar"
    novos = ds.com_serie(p, base, 1200)
    recusado = [{**t, "acao": "manter", "revisado": True} for t in novos if t["motivo"] == "farm"]
    juntos = trechos.mesclar_reanalise(recusado, novos)
    assert all(t["acao"] == "manter" for t in juntos if t["motivo"] == "farm")


def test_o_cartao_do_farm(olhada):
    from videos_longos import costura

    cfg, base, p = olhada
    cfg["serie_modo"] = "cortar"
    farms = ds.cartoes_do_farm({"trechos": ds.com_serie(p, [], 1200)})
    leitura = {"blocos": [], "farms": farms}
    assert (
        costura.texto_do_cartao({"a": 430, "b": 985, "tirado": 555}, leitura, 120)
        == "9 minutos minerando ferro depois..."
    )
    assert costura.texto_do_cartao({"a": 430, "b": 985, "tirado": 555}, {"blocos": []}, 120) == "9 minutos depois..."
    assert ds.cartoes_do_farm({"trechos": [marca(1, 2, "farm", cartao="x")]}) == []


def test_divisa_depois_da_conquista_e_nunca_no_meio_de_uma_cena():
    acont = [
        acontece(0, 1000),
        acontece(1000, 1010, "conquista"),
        acontece(1010, 5000),
        acontece(5000, 5200, "cena"),
        acontece(5200, 9000),
    ]
    assert ds.divisa(1200, acont, []) == 1018 and ds.divisa(3000, acont, []) == 3000
    assert ds.divisa(5100, acont, []) == 5200
    assert ds.divisa(3000, acont, [{"papel": "desfecho", "inicio": 2800, "fim": 2900}]) == 2900


def test_coisa_demais_para_tirar_vai_para_o_diario(monkeypatch, tmp_path):
    from automatico import passos

    m = live("plataforma", acont=[acontece(0, 200), acontece(200, 800, "espera"), acontece(800, 1200)])
    ditos = []
    monkeypatch.setattr(ds, "ligado", lambda p, c=None: m["pedido"])
    monkeypatch.setattr(ds, "material", lambda *a: m)
    monkeypatch.setattr("autoedit.analisar.info_projeto", lambda p: ("", 1200.0))
    monkeypatch.setattr(passos.diario, "anotar", lambda texto, nome: ditos.append(texto))
    passos._aviso_da_serie(tmp_path, "x", {})
    assert len(ditos) == 1 and "não tirei nada" in ditos[0] and not [c for c in ds.decidir(m)["cortes"] if c["teria"]]


# ------------------------------------------------------------------ no navegador
@pytest.mark.lento
def test_certo_e_errado_na_tela(navegador, respostas, projeto):  # noqa: F811
    pag = navegador
    pag.set_viewport_size({"width": 1280, "height": 720})
    video = {"item": "1", "video": "longo:ep", "tipo": "longo", "projeto": projeto.name, "live": "Live", "serie": False, "arquivo": "", "titulo": "Episódio", "thumb": "",
             "titulos": [], "thumbs": [], "marcas": prontos_serie.resumo(projeto.name)}  # fmt: skip
    pag.wait_for_function("app.telas.prontos.estado")
    pag.evaluate(
        "(v) => { const t = app.telas.prontos; t.carregar = async () => {}; t.estado = { ...t.estado, ligado: true, prontos: [v], precisa: [], fila: [], agora: [], conferir: [], so_voce: [], claude: {} }; app.mostrarTela('prontos'); t.desenhar(); }",
        video,
    )
    assert "Eu teria cortado 12 trechos (12 min)" in pag.inner_text(".pr-marcas")
    _foto(pag, "teria_cortado")
    pag.click('[data-pr="marcas"]')
    pag.wait_for_selector(".pr-marca")  # a lista vem do servidor
    assert pag.locator(".pr-marca").count() == 12
    pag.click('.pr-marca[data-k="0"] [data-m="ver"]')
    assert "#t=97,163" in pag.get_attribute(".pr-clipe", "src")
    for k in range(10):
        pag.click(f'.pr-marca[data-k="{k}"] [data-m="certo"]')
        pag.wait_for_selector(f'.pr-marca[data-k="{k}"] [data-m="certo"][aria-pressed="true"]')
    _foto(pag, "certo_errado")
    pag.click("text=Pode cortar")
    pag.wait_for_timeout(400)
    assert respostas["serie_modo"] == "cortar" and len(ler_json(prontos_serie.RESPOSTAS, [])) == 10


def test_a_analise_de_sempre_tambem_respeita_a_conquista_e_nao_corta_palavra(monkeypatch, tmp_path):
    monkeypatch.setattr(comum, "carregar_config", lambda: {"olhar_live": True, "serie_modo": "marcar"})
    m = live("farm", acont=[acontece(0, 200), acontece(200, 215, "conquista"), acontece(215, 500), acontece(500, 520, "espera"), acontece(520, 650), acontece(650, 655, "derrota"), acontece(655, 900), acontece(900, 910, "conquista"), acontece(910, 1200)],
             palavras=[(519.8, 520.9)])  # fmt: skip
    monkeypatch.setattr(ds, "ligado", lambda p, c=None: m["pedido"])
    monkeypatch.setattr(ds, "material", lambda *a: m)
    base = [{"inicio": a, "fim": b, "acao": "cortar", "motivo": motivo, "origem": "auto", "confianca": "alta", "revisado": False}
            for a, b, motivo in ((195.0, 220.0, "sem_acao"), (480.0, 560.0, "sem_acao"), (600.0, 700.0, "tentativas"), (850.0, 950.0, "tentativas"))]  # fmt: skip
    cortes = [(t["inicio"], t["fim"]) for t in ds.com_serie(tmp_path, base, 1200) if t["acao"] == "cortar"]
    assert not [c for c in cortes if c[0] < 223 and c[1] > 180] and (600.0, 700.0) in cortes
    assert not [c for c in cortes if c[0] < 918 and c[1] > 880] and len([c for c in cortes if c[0] >= 849]) == 2
    assert not [c for c in cortes if 519.8 < c[0] < 520.9 or 519.8 < c[1] < 520.9]


def test_arquivos_estragados_nao_derrubam_nada(respostas, projeto, monkeypatch):
    from autoedit import olhar_live

    kit_cortes.marcar("boa", 100, 200, "saida", True)
    (kit_cortes.PASTA / "metade.json").write_text('{"proj', encoding="utf-8")
    (kit_cortes.PASTA / "lista.json").write_text("[1]", encoding="utf-8")
    gravar_json(
        kit_cortes.PASTA / "texto.json", {"casos": [{"inicio": "x", "fim": 3, "tipo": "jogo", "deve_sair": False}]}
    )
    assert kit_cortes.conferir(lambda p: [{"inicio": 100, "fim": 200, "motivo": "saida"}])["certos"] == 1
    gravar_json(prontos_serie.RESPOSTAS, [{"projeto": projeto.name}, 3])
    (kit_cortes.PASTA / f"{projeto.name}.json").write_text("{", encoding="utf-8")
    assert acoes.executar("serie_resposta", {"projeto": projeto.name, "inicio": 100, "certo": True})["ok"]
    ruins = [None, {"inicio": 1}, {**acontece(0, 9), "inicio": "a"}, acontece(0, 9)]
    monkeypatch.setattr(olhar_live, "ler", lambda p: {"acontecimentos": ruins})
    assert olhar_live.acontecimentos(projeto) == [acontece(0, 9)]
