# 1.34.0: os consertos das issues #49 a #59 e o que o dono mostrou por foto. Copia leve estragada, cortar por cima do que ele
# manteve, titulo com jogo e "Ep. N", Discord na descricao, observacao da serie, projeto que some, "Tirar da fila" com volta,
# "Postar todos" e o video que ja esta na fila de publicacao.
import shutil

import pytest
from test_1_19_0 import _acao, motor, projeto_com_shorts  # noqa: F401 - o servidor e o projeto de teste
from test_automatico_tela import _estado, fila  # noqa: F401 - o modo automatico com um projeto pronto

from nucleo.comum import PASTA_SHORTS, gravar_json


def _caixa(tipo: bytes, dados: bytes = b"") -> bytes:
    return (len(dados) + 8).to_bytes(4, "big") + tipo + dados


# ------------------------------------------------------------------ a copia leve (issue #59 e o registro que ele colou)
def test_copia_leve_pela_metade_nao_conta_como_pronta(tmp_path):
    from autoedit import proxy

    bom, ruim = tmp_path / "bom.mp4", tmp_path / "ruim.mp4"
    bom.write_bytes(_caixa(b"ftyp", b"isom") + _caixa(b"mdat", b"x" * 50) + _caixa(b"moov", b"y" * 20))
    ruim.write_bytes(_caixa(b"ftyp", b"isom") + _caixa(b"mdat", b"x" * 50))  # o Studio fechou no meio: sem o moov
    assert proxy.mp4_inteiro(bom) and not proxy.mp4_inteiro(ruim) and not proxy.mp4_inteiro(tmp_path / "nada.mp4")
    ruim.write_bytes(bom.read_bytes()[:-5])
    assert not proxy.mp4_inteiro(ruim)


def test_miniaturas_tentam_o_original_e_nunca_param_a_analise(tmp_path, monkeypatch):
    from autoedit import proxy

    tentou = []

    def falha(fonte, *_a, **_k):
        tentou.append(fonte)
        raise RuntimeError("não consegui criar as miniaturas da timeline.")

    monkeypatch.setattr(proxy, "gerar_miniaturas", falha)
    leve, original = tmp_path / "proxy.mp4", tmp_path / "live.mp4"
    assert proxy.miniaturas_ou_nada(leve, original, tmp_path, 60.0) == {}
    assert tentou == [leve, original]


# ------------------------------------------------------------------ o editor (issues #55 e #56)
def test_cortar_por_cima_do_que_ele_manteve_corta():
    from editor.estado import EstadoEditor

    recusada = {"inicio": 10.0, "fim": 40.0, "acao": "manter", "origem": "auto", "revisado": True, "motivo": "farm", "confianca": 1.0}
    ed = EstadoEditor("longo", 100.0, {}, [recusada])
    assert ed.duracao_final() == pytest.approx(100.0)
    ed.cortar(20.0, 30.0)
    assert ed.duracao_final() == pytest.approx(90.0)  # antes nao tirava nada
    ed.desfazer()
    assert ed.duracao_final() == pytest.approx(100.0)


# ------------------------------------------------------------------ descricao e observacao (issues #53 e #54)
def test_discord_na_descricao_sem_repetir(tmp_path, monkeypatch):
    from nucleo import comum

    monkeypatch.setattr(comum, "PASTA_CONFIG", tmp_path)
    arq = tmp_path / "descricao_padrao.txt"
    arq.write_text("Se inscreva: {canal}\n\n#gameplay #mario\n", encoding="utf-8")
    assert comum.ler_descricao_padrao().splitlines()[1:] == [f"Discord do canal: {comum.DISCORD_URL}", "", "#gameplay #mario"]
    arq.write_text("Meu Discord: https://discord.gg/outro\n#gameplay\n", encoding="utf-8")
    assert comum.ler_descricao_padrao().count("discord.gg") == 1  # ele ja tem um convite no texto
    monkeypatch.setattr(comum, "carregar_config", lambda: {"descricao_discord": ""})
    arq.write_text("Se inscreva\n", encoding="utf-8")
    assert comum.ler_descricao_padrao() == "Se inscreva"


def test_observacao_da_serie_fica_guardada_mas_nao_entra_sozinha(tmp_path, monkeypatch):
    from nucleo import pedido
    from videos_longos import perfil_serie

    monkeypatch.setattr(perfil_serie, "PASTA", tmp_path)
    d = pedido.normalizar({"tipo": "episodio", "serie": "Mario 64", "episodio": 2, "observacao": "Não corta a música"})
    pedido.lembrar("Mario 64", d)
    assert pedido.ultima_observacao("Mario 64") == "Não corta a música"
    assert not pedido.da_serie("Mario 64")["observacao"]  # so com o clique dele
    pedido.lembrar("Mario 64", {**d, "episodio": 3, "observacao": ""})
    assert pedido.ultima_observacao("Mario 64") == "Não corta a música"  # um video sem observacao nao apaga
    assert perfil_serie.criar("Zelda", base="Mario 64")["ultima_observacao"] == ""
    # serie de antes: vale o que ele ja confirmou na fila
    velho = {"serie": "Hytale", "observacao": "Tem spoiler", "confirmado_em": "2026-12-27"}
    assert pedido.ultima_observacao("Hytale", [{**velho, "confirmado_em": ""}, velho]) == "Tem spoiler"
    assert pedido.ultima_observacao("") == ""


# ------------------------------------------------------------------ projeto excluido no meio (issue #59)
def test_projeto_excluido_nao_derruba_a_fila_nem_a_lista(monkeypatch):
    from interface_web import paginas
    from publicacao import fila as publicacao
    from publicacao import rascunhos

    base = {"titulo": "A", "horario": "2026-12-30T18:00:00-03:00", "status": "agendado", "tipo": "longo", "video": "x.mp4"}
    rascunhos.marcar_no_projeto({**base, "projeto": "nao existe mais"})
    monkeypatch.setattr(publicacao, "conferir", lambda: [({**base, "projeto": "ruim"}, ""), ({**base, "titulo": "B", "projeto": "bom"}, "")])

    def marca(item):
        if item["projeto"] == "ruim":
            raise OSError("arquivo preso")

    monkeypatch.setattr(rascunhos, "marcar_no_projeto", marca)
    assert len([a for a in paginas.conferir_fila() if a["texto"].startswith("Agendado")]) == 2


# ------------------------------------------------------------------ o video longo que ja esta na fila de publicacao
def test_longo_na_fila_nao_pede_para_publicar_de_novo(monkeypatch):
    from interface_web import dados
    from nucleo import projetos

    pasta = PASTA_SHORTS / "longo na fila"
    (pasta / "episodio").mkdir(parents=True)
    try:
        gravar_json(pasta / "projeto.json", {"duracao": 100})
        gravar_json(pasta / "transcricao.json", {"segmentos": []})
        monkeypatch.setattr(projetos, "estado_episodio", lambda _p: "ok")
        item = {"tipo": "longo", "projeto": pasta.name, "status": "enviando", "horario": "2026-12-30T18:00:00-03:00"}

        def ver(*itens):
            return dados.item_longo(projetos.info_projeto(pasta, 5, ["youtube"], list(itens)))

        antes = ver()
        assert antes["codigo"] == "publicar" and not antes["etapas"][-1]["feito"]
        assert ver({**item, "status": "erro"})["codigo"] == "publicar"  # deu erro: ai falta mesmo
        assert ver({**item, "projeto": "outro"})["codigo"] == "publicar"
        d = ver(item)
        assert d["codigo"] == "na_fila" and d["etapas"][-1]["feito"] and d["situacao"] == "Enviando para o YouTube"
        assert d["botao"]["acao"] == "ver_publicacao" and any("Vai ao ar qua 30/12 às 18:00" in x for x in d["linhas"])
        assert ver({**item, "status": "agendado"})["situacao"] == "Agendado no YouTube"
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


# ------------------------------------------------------------------ a tela Automatico (issue #59)
def test_tirar_da_fila_tem_volta(motor, fila):  # noqa: F811
    id_ = _estado(motor)["prontos"][0]["item"]
    assert _estado(motor)["tirados"] == 0
    assert _acao(motor, "automatico_tirar", item=id_)["ok"]
    e = _estado(motor)
    assert e["prontos"] == [] and e["tirados"] == 1
    assert [g["item"] for g in _acao(motor, "automatico_tirados")["gravacoes"]] == [id_]
    assert _acao(motor, "automatico_voltar", item=id_)["ok"]
    e = _estado(motor)
    assert len(e["prontos"]) == 1 and e["tirados"] == 0 and fila.item(id_)["situacao"] == "precisa"
    assert not _acao(motor, "automatico_voltar", item=id_)["ok"]  # ja voltou


def test_postar_todos_abre_uma_revisao_so_e_nao_posta(motor, fila):  # noqa: F811
    from automatico import passos
    from interface_web import paginas

    item = fila.dados["itens"][0]
    for c in item["conferidos"].values():
        c["motivos"] = []
    antes = set(paginas._revisoes)
    r = _acao(motor, "prontos_postar_todos")
    assert r["ok"] and r["fora"] == [] and [i["titulo"] for i in r["revisao"]["itens"]] == ["Um", "Dois"]
    dias = [i["horario"].split()[0] for i in r["revisao"]["itens"]]
    assert len(set(dias)) == 2  # um Short por dia
    assert all(isinstance(i["horario"], str) for i in paginas._revisoes[r["revisao"]["id"]])  # e o que a fila grava
    assert set(paginas._revisoes) - antes == {r["revisao"]["id"]}  # nao sobrou revisao aberta de cada um
    assert len(passos.rascunhos_shorts(item)) == 2  # nada foi para a fila


def test_longos_em_dias_diferentes_e_sem_numero_repetido():
    from interface_web import prontos

    longo = {"tipo": "longo", "projeto": "a", "horario": "2026-12-31T18:00:00-03:00", "descricao": ""}
    itens = [{**longo, "id": str(k), "titulo": f"Título {k} - Mario - Ep. 3", "serie": {"nome": "Mario", "episodio": 3, "dia": None}}
             for k in range(2)]  # fmt: skip
    prontos._em_dias_seguidos(itens)
    assert [i["horario"][:10] for i in itens] == ["2026-12-31", "2027-01-01"]
    assert [i["titulo"] for i in itens] == ["Título 0 - Mario - Ep. 3", "Título 1 - Mario - Ep. 4"]


def test_postar_todos_poe_o_short_depois_do_longo_dele(monkeypatch):
    from interface_web import paginas, prontos
    from publicacao import fila as publicacao

    monkeypatch.setattr(publicacao, "horarios_de_shorts", lambda: [])
    base = {"horario": "2099-01-10T18:00:00-03:00", "descricao": "", "titulo": "T"}
    itens = {"longo": {**base, "id": "1", "tipo": "longo", "projeto": "a"}, "short": {**base, "id": "2", "tipo": "short", "projeto": "a"},
             "solto": {**base, "id": "3", "tipo": "short", "projeto": "b"}}  # fmt: skip
    cartoes = [{"tipo": i["tipo"], "gravado_em": 1, "item": "x", "titulo": "T", "qual": k} for k, i in itens.items()]
    monkeypatch.setattr(prontos, "lista", lambda de_novo=False: cartoes)
    monkeypatch.setattr(prontos, "_motor", lambda: type("M", (), {"item": lambda _s, _i: {}})())

    def abre(_item, v):
        paginas._revisoes[v["qual"]] = [itens[v["qual"]]]
        return v["qual"]

    monkeypatch.setattr(prontos, "_abrir_revisao", abre)
    monkeypatch.setattr(paginas, "abrir_revisao", lambda x: x)
    prontos.postar_todos()
    assert itens["short"]["horario"] > itens["longo"]["horario"] > itens["solto"]["horario"]
