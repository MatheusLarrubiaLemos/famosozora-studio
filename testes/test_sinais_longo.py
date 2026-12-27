# APRENDER COM O DONO NOS EPISODIOS (docs/PLANO SERIES.md, Fase 6): devolver, cortar a mao, responder "Errado" e reescrever o cartao mudam o
# proximo episodio daquela serie, e so dela; Desfazer volta ao numero de antes; postar duas vezes nao conta duas vezes.
import shutil

import pytest

from aprendizado import sinais_longo as sl
from autoedit import decidir_serie, predefinicoes
from interface_web import acoes, automacao
from nucleo import pedido
from nucleo.comum import PASTA_SHORTS, carregar_config, gravar_json, ler_json
from videos_longos import categorias


@pytest.fixture
def series(tmp_path, monkeypatch):
    """fazer(projeto, serie, categoria, cortes automaticos, trechos finais) monta um episodio como ele estaria na hora de postar."""
    monkeypatch.setattr(sl.estudo, "pasta_dados", lambda: tmp_path / "aprendizado")
    feitos = []

    def fazer(nome, serie, cortes=(), categoria="farm", finais=None, acont=(), costura=None):
        p = PASTA_SHORTS / nome
        (p / "analise").mkdir(parents=True, exist_ok=True)
        feitos.append(p)
        gravar_json(p / "projeto.json", {"video": "", "duracao": 5000})
        pedido.gravar(p, {"tipo": "episodio", "serie": serie, "episodio": 1, "categoria": categoria})
        autos = [corte(*c) for c in cortes]
        sl.fotografar(p, autos)
        gravar_json(
            p / "edicao.json",
            {"trechos": autos if finais is None else finais, **({"costura": costura} if costura else {})},
        )
        monkeypatch.setattr("autoedit.olhar_live.acontecimentos", lambda pasta: list(acont))
        return p

    yield fazer
    for p in feitos:
        shutil.rmtree(p, ignore_errors=True)


def corte(a, b, motivo="espera_amigo", acao="cortar", origem="auto", **mais):
    return {
        "inicio": float(a),
        "fim": float(b),
        "motivo": motivo,
        "acao": acao,
        "origem": origem,
        "confianca": "alta",
        "revisado": origem != "auto",
        **mais,
    }


def postar(*projetos):
    sl.ao_postar([{"tipo": "longo", "projeto": p.name} for p in projetos])


def test_duas_devolucoes_mudam_so_a_serie_dela_e_desfazer_volta(series):
    p = series("L1", "Minha Serie", [(100, 140), (300, 350), (700, 900)], finais=[corte(700, 900)])
    antes = sl.da_serie("Minha Serie", "farm")
    postar(p)
    assert sl.da_serie("minha  serie", "farm") == {"espera_amigo": {"nivel": 1, "minimo": 60.0}} and antes == {}
    assert sl.da_serie("Outra", "farm") == {}
    c = [
        {"motivo": "espera_amigo", "inicio": 0, "fim": 50, "teria": True, "confianca": "alta"},
        {"motivo": "espera_amigo", "inicio": 0, "fim": 90, "teria": True, "confianca": "alta"},
    ]
    assert [x["teria"] for x in sl.nos_cortes(c, sl.da_serie("Minha Serie", "farm"))] == [False, True]
    linha = sl.para_a_tela()[0]
    assert "Em Minha Serie, só corto a espera por amigo" in linha["faz"] and linha["de_onde"] == "você devolveu 2 vezes"
    sl.desfazer(linha["chave"])
    assert sl.da_serie("Minha Serie", "farm") == {} and sl.para_a_tela() == []
    postar(p)  # o que ja foi contado nao volta
    assert sl.da_serie("Minha Serie", "farm") == {}
    with pytest.raises(ValueError):
        sl.desfazer(linha["chave"])


def test_desfazer_volta_ao_numero_de_antes_e_nao_a_zero(series):
    postar(series("L1", "S", [(100, 140), (300, 350)], finais=[]))
    antes = sl.da_serie("S", "farm")
    postar(series("L2", "S", [(100, 200), (300, 450)], finais=[]))
    assert sl.da_serie("S", "farm")["espera_amigo"] == {"nivel": 2}
    sl.desfazer(sl.para_a_tela()[0]["chave"])
    assert sl.da_serie("S", "farm") == antes


def test_postar_duas_vezes_e_um_motivo_de_cada_nao_contam(series):
    p = series("L1", "S", [(100, 140), (300, 350, "farm")], finais=[])
    postar(p)
    postar(p)
    assert sl.da_serie("S", "farm") == {} and len(ler_json(sl._arq_sinais())) == 2


def test_postar_sem_mexer_nao_ensina(series):
    postar(series("L1", "S", [(100, 140), (300, 350)]))
    assert not sl._arq_sinais().exists()


def test_encolher_um_pouco_o_corte_nao_e_devolver(series):
    assert sl.mudancas(series("L1", "S", [(100, 200)], finais=[corte(110, 195)])) == []


def test_errado_vale_como_devolver_e_mudar_para_certo_tira(series):
    p = series("L1", "S")
    t = {"motivo": "saida", "inicio": 100.0, "fim": 130.0}
    sl.respondeu(p.name, t, False)
    sl.respondeu(p.name, t, True)
    sl.respondeu(p.name, {**t, "inicio": 500.0, "fim": 530.0}, False)
    assert sl.da_serie("S", "farm") == {}
    sl.respondeu(p.name, {**t, "inicio": 900.0, "fim": 930.0}, False)
    assert sl.da_serie("S", "farm")["saida"]["nivel"] == 1


def test_cortar_mais_precisa_de_cinco_em_tres_episodios(series):
    a_mao = [corte(a, a + 25, "manual", origem="manual") for a in (100, 200, 300)]
    acont = [{"inicio": 90, "fim": 400, "tipo": "espera"}]
    for n, quantos in ((1, 3), (2, 2)):
        postar(series(f"L{n}", "S", finais=a_mao[:quantos], acont=acont))
    assert sl.da_serie("S", "farm") == {}
    postar(series("L3", "S", finais=a_mao[:1], acont=acont))
    assert sl.da_serie("S", "farm") == {"espera_amigo": {"nivel": -1}}


def test_tres_series_iguais_viram_o_comeco_das_outras_da_categoria(series):
    for n in range(3):
        assert sl.da_serie("Nova", "farm") == {}
        postar(series(f"L{n}", f"Serie {n}", [(100, 140), (300, 350)], finais=[]))
    assert sl.da_serie("Nova", "farm")["espera_amigo"]["nivel"] == 1 and sl.da_serie("Nova", "terror") == {}
    da_cat = next(x for x in sl.para_a_tela() if "categoria:" in x["chave"])
    sl.desfazer(da_cat["chave"])
    assert sl.da_serie("Nova", "farm") == {}


def test_as_regras_so_sobem_e_o_projeto_sem_pedido_nao_muda(series):
    r = categorias.regras("farm")
    n = sl.nas_regras(
        r, {"sem_acao": {"nivel": 1, "minimo": 50.0}, "sem_jogo": {"nivel": 2}, "silencio": {"nivel": -1}}
    )
    assert (
        n["sem_acao_min"] == 50.0 and n["sem_jogo_min"] == categorias.NUNCA and n["silencio_min"] == r["silencio_min"]
    )
    p = series("L1", "S", [(100, 140, "sem_acao"), (300, 350, "sem_acao")], finais=[])
    postar(p)
    assert categorias.regras_do_projeto(p)["sem_acao_min"] == 50.0
    (p / "pedido.json").unlink()
    assert categorias.regras_do_projeto(p) == predefinicoes.da("longo")


def test_o_farm_mostra_mais_depois_de_devolvido():
    from test_decidir_serie import acontece, live

    acont = [acontece(0, 300), acontece(300, 1300, "farm", cartao="minerando"), acontece(1300, 2600)]
    m = live("farm", 2600.0, acont=acont)

    def comeca(*nivel):
        aprendido = {"farm": {"nivel": nivel[0]}} if nivel else {}
        return next(
            (c["inicio"] for c in decidir_serie.decidir({**m, "aprendido": aprendido})["cortes"] if c["teria"]), None
        )

    assert (comeca(), comeca(1), comeca(-1), comeca(2)) == (330, 360, 315, None)


def test_o_cartao_reescrito_duas_vezes_vira_o_jeito_da_serie(series):
    from videos_longos import costura

    farm = corte(300, 500, "farm", cartao="minerando ferro")
    dele = {"cartoes": [{"de": 300, "tempo": 500, "texto": "Pulei 3 minutos MINERANDO FERRO", "ativo": True}]}
    postar(series("L1", "S", [], finais=[farm], costura=dele))
    assert sl.da_serie("S", "farm") == {}
    p = series("L2", "S", [], finais=[farm], costura=dele)
    postar(p)
    assert (
        sl.da_serie("S", "farm")["cartao"] == {"molde": "Pulei {tempo} {o_que}"}
        and costura._molde(p) == "Pulei {tempo} {o_que}"
    )
    leitura = {"blocos": [], "farms": [{"inicio": 10, "fim": 400, "cartao": "plantando"}], "molde": costura._molde(p)}
    assert costura.texto_do_cartao({"a": 10, "b": 400, "tirado": 390}, leitura, 120).startswith("Pulei 6 minutos")
    outro = {"cartoes": [{"de": 300, "tempo": 500, "texto": "Fiquei 200 s minerando ferro"}]}
    assert sl._moldes({"costura": outro}, [farm]) == []  # numero escrito a mao nao serve para o proximo


def test_desligado_e_arquivo_estragado(series, monkeypatch):
    p = series("L1", "S", [(100, 140), (300, 350)], finais=[])
    monkeypatch.setattr(sl, "carregar_config", lambda: {**carregar_config(), "aprender_series": False})
    postar(p)
    assert not sl._arq_sinais().exists()
    monkeypatch.undo()
    assert sl._dicio(p) == {}


def test_so_o_dono_desfaz_pela_tela(series, monkeypatch):
    postar(series("L1", "S", [(100, 140), (300, 350)], finais=[]))
    chave = sl.para_a_tela()[0]["chave"]
    r = acoes.executar("aprender_desfazer", {"chave": chave})
    assert r["ok"] and r["series"] == [] and "aprender_desfazer" not in automacao.PERMITIDAS
    assert not acoes.executar("aprender_desfazer", {"chave": "serie:nada"})["ok"]


# ------------------------------------------------------------------ o que a revisao de fora achou
ESPERA = [{"inicio": 90, "fim": 900, "tipo": "espera"}]


def cinco_a_mao(series, serie, prefixo, categoria="farm"):
    a_mao = [corte(a, a + 25, "manual", origem="manual") for a in (100, 200)]
    for n in range(3):
        postar(series(f"{prefixo}{n}", serie, categoria=categoria, finais=a_mao, acont=ESPERA))


def test_do_nunca_volta_so_para_os_compridos(series):
    postar(series("L1", "S", [(100, 140), (300, 350)], finais=[]))
    postar(series("L2", "S", [(100, 200), (300, 450)], finais=[]))
    cinco_a_mao(series, "S", "M")
    assert sl.da_serie("S", "farm")["espera_amigo"] == {"nivel": 1, "minimo": 60.0}
    assert sl.para_a_tela()[0]["de_onde"].startswith("você cortou")
    for esperado in ({"nivel": 2}, {"nivel": 1, "minimo": 60.0}):  # desfazer uma por uma
        sl.desfazer("serie:s|espera_amigo")
        assert sl.da_serie("S", "farm")["espera_amigo"] == esperado
    sl.desfazer("serie:s|espera_amigo")
    assert sl.da_serie("S", "farm") == {}


def test_a_serie_que_usa_a_licao_da_categoria_parte_dela_e_volta_para_ela(series):
    for n in range(3):
        postar(series(f"L{n}", f"Serie {n}", [(100, 150), (300, 350)], finais=[]))
    da_categoria = sl.da_serie("N", "farm")
    postar(series("N1", "N", [(100, 300), (400, 600)], finais=[]))
    assert sl.da_serie("N", "farm")["espera_amigo"]["nivel"] == 2
    sl.desfazer("serie:n|espera_amigo")
    assert sl.da_serie("N", "farm") == da_categoria
    cinco_a_mao(series, "Outra", "M")
    assert sl.da_serie("Outra", "farm") == {}  # um passo so, e nao direto para "corta mais"
    assert any("no tamanho de sempre" in x["faz"] for x in sl.para_a_tela())
    sl.desfazer("serie:outra|espera_amigo")
    assert sl.da_serie("Outra", "farm") == da_categoria


def test_cortar_o_que_o_studio_ja_marcou_nao_ensina_a_cortar_mais(series):
    marcados = [(100, 140), (300, 340)]
    for n in range(3):
        p = series(f"L{n}", "S", acont=ESPERA, finais=[corte(a, b, "manual", origem="manual") for a, b in marcados])
        sl.fotografar(p, [corte(a, b, acao="manter", teria=True) for a, b in marcados])
        postar(p)
    assert sl.da_serie("S", "farm") == {}


def test_trocar_de_versao_nao_e_devolver(series):
    p = series("L1", "S", [(100, 140), (300, 350)], finais=[])
    gravar_json(p / "edicao.json", {"trechos": [], "versao_edicao": "enxuto"})
    assert sl.mudancas(p) == []


def test_analisar_de_novo_nao_inventa_nem_esquece_devolucao(series):
    p = series("L1", "S")
    dele = [corte(100, 110, "manual", origem="manual"), corte(300, 400, acao="manter", origem="auto", revisado=True)]
    novas = [corte(90, 200), corte(299, 401)]
    gravar_json(p / "edicao.json", {"trechos": dele})
    sl.fotografar(p, dele, novas)
    assert [x["inicio"] for x in sl.mudancas(p)] == [299.0]  # so a que ele recusou mesmo


def test_o_mesmo_corte_que_andou_e_errado_certo_errado_contam_uma_vez(series):
    postar(series("L1", "S", [(104.9, 140)], finais=[]))
    postar(series("L1", "S", [(105.1, 140)], finais=[]))
    assert sl.da_serie("S", "farm") == {}
    p, dois = series("L2", "T"), [{"motivo": "saida", "inicio": a, "fim": a + 30.0} for a in (100.0, 500.0)]
    for certo in (False, True, False):
        for t in dois:
            sl.respondeu(p.name, t, certo)
    assert sl.da_serie("T", "farm")["saida"]["nivel"] == 1


def test_tempo_por_extenso_no_cartao_nao_vira_molde():
    farm = corte(300, 480, "farm", cartao="minerando ferro")
    for texto in ("Três minutos minerando ferro", "Uma hora minerando ferro"):
        assert sl._moldes({"costura": {"cartoes": [{"de": 300, "tempo": 480, "texto": texto}]}}, [farm]) == []


def test_o_corte_da_tela_de_revisar_tambem_ensina(series):
    from videos_longos import revisao_episodio as rev

    p = series("L1", "S", acont=ESPERA, finais=[])
    dados = {"trechos": [], "cortes": []}
    rev.tirar(dados, 100, 130, [], 1000)
    gravar_json(p / "edicao.json", dados)
    assert [x["tipo"] for x in sl.mudancas(p)] == ["cortou"]
    pausa = [{"inicio": 90, "fim": 900, "tipo": "espera", "o_que": "jogo pausado"}]
    assert sl.mudancas(series("L2", "S", acont=pausa, finais=[corte(100, 130, "manual", origem="manual")])) == []


def test_ajuste_estragado_a_mao_nao_para_a_analise(series):
    sl.estudo.pasta_dados().mkdir(parents=True)
    gravar_json(
        sl._arq_ajustes(), {"s|saida": {"serie": "S", "motivo": "saida", "nivel": "muito"}, "x": {"nivel": 1}, "y": 3}
    )
    assert sl.da_serie("S", "farm") == {} and sl.para_a_tela() == []
