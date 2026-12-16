# Testes da Fase 3 do separador de episodios, sem tela: a divisao no "cerebro" do editor (editor/estado.py, com
# Ctrl+Z), o que ja foi gerado (videos_longos/episodios.situacao_gerados) e a trilha da aba Videos longos
# (nucleo/etapas.py). Os testes de tela (botao a botao) ficam no test_editor_telas.py.
import json

import pytest

from editor.estado import EstadoEditor
from videos_longos import episodios as eps

REGRAS = {"nome": "Teste", "versao": 1, "tipo": "longo"}


def _estado(**k):
    return EstadoEditor("longo", 600.0, REGRAS, **k)


def test_sem_divisao_a_live_inteira_e_um_episodio():
    e = _estado()
    assert e.episodios == [] and not e.varios_episodios()
    assert [(x["inicio"], x["fim"]) for x in e.lista_episodios()] == [(0.0, 600.0)]
    assert e.duracoes_episodios() == [600.0]
    assert "episodios" in e.para_dict() and e.para_dict()["episodios"] == []
    # o Short nao tem episodios
    assert "episodios" not in EstadoEditor("short", 60.0, REGRAS).para_dict()


def test_dividir_juntar_aprovar_titulo_e_desfazer():
    e = _estado(trechos=[{"inicio": 100, "fim": 160, "acao": "cortar", "origem": "manual", "revisado": True}])
    assert e.dividir_episodio(300.0) is None
    assert [(x["inicio"], x["fim"]) for x in e.episodios] == [(0.0, 300.0), (300.0, 600.0)]
    assert e.episodio_sel == 1 and e.varios_episodios()
    # duracao de cada um ja sem o que sai (o corte de 60 s fica no primeiro)
    assert e.duracoes_episodios() == [pytest.approx(240.0), pytest.approx(300.0)]
    assert e.episodio_em(299.0) == 0 and e.episodio_em(300.0) == 1
    e.aprovar_episodio(0)
    e.renomear_episodio(1, "  A volta  ")
    assert e.episodios[0]["aprovado"] and e.episodios[1]["titulo"] == "A volta"
    # Ctrl+Z volta um passo de cada vez
    assert e.desfazer() and e.episodios[1]["titulo"] == ""
    assert e.desfazer() and not e.episodios[0]["aprovado"]
    assert e.desfazer() and e.episodios == []
    assert e.refazer() and len(e.episodios) == 2
    # juntar volta a ser um so
    assert e.juntar_episodio(0) is None
    assert len(e.episodios) == 1 and not e.varios_episodios()
    # erros viram texto (nada quebra)
    assert "Não tem episódio depois" in e.juntar_episodio(0)
    assert "longe das pontas" in e.dividir_episodio(0.2)


def test_arrastar_a_divisa_gruda_na_borda_do_corte_e_entra_no_desfazer():
    e = _estado(trechos=[{"inicio": 280, "fim": 290, "acao": "cortar", "origem": "manual", "revisado": True}],
                episodios=[{"inicio": 0, "aprovado": True}, {"inicio": 300, "aprovado": True}])  # fmt: skip
    e.mover_divisa(0, 291.5, alcance=3.0)  # perto do fim do corte: gruda nele
    assert e.episodios[1]["inicio"] == 290.0
    assert not e.episodios[0]["aprovado"] and not e.episodios[1]["aprovado"]  # mudou: precisa aprovar de novo
    e.mover_divisa(0, 400.0, com_ima=False)
    e.fim_do_arrasto()  # soltou o mouse: um passo so no desfazer
    assert e.episodios[1]["inicio"] == 400.0
    assert e.desfazer() and e.episodios[1]["inicio"] == 300.0 and e.episodios[1]["aprovado"]


def test_trocar_pela_divisao_do_claude_e_desfazer():
    e = _estado()
    e.trocar_episodios([{"inicio": 0, "titulo": "Um", "origem": "claude"},
                        {"inicio": "00:05:00", "titulo": "Dois", "motivo": "volta da pausa", "origem": "claude"}])  # fmt: skip
    assert [x["titulo"] for x in e.episodios] == ["Um", "Dois"] and e.episodios[1]["inicio"] == 300.0
    assert e.episodio_sel == 0
    assert e.desfazer() and e.episodios == []


def test_situacao_gerados(tmp_path):
    lista = eps.normalizar([{"inicio": 0, "id": "aaaa"}, {"inicio": 300, "id": "bbbb"}], 600)
    assert eps.situacao_gerados(tmp_path, lista) == [eps.FALTA, eps.FALTA]
    for k, ep in enumerate(lista, 1):
        pasta = tmp_path / "episodio" / f"ep{k}"
        pasta.mkdir(parents=True)
        (pasta / "x.mp4").write_bytes(b"0")
        (pasta / "episodio.json").write_text(json.dumps({"id": ep["id"], "inicio": ep["inicio"], "fim": ep["fim"]}))
    assert eps.situacao_gerados(tmp_path, lista) == [eps.GERADO, eps.GERADO]
    mudou = eps.mover_divisa(lista, 0, 320, 600)  # a divisa andou depois de gerar: os dois precisam de novo
    assert eps.situacao_gerados(tmp_path, mudou) == [eps.GERAR_DE_NOVO, eps.GERAR_DE_NOVO]
    # um episodio so: vale o episodio\ de sempre
    (tmp_path / "episodio" / "live.mp4").write_bytes(b"0")
    assert eps.situacao_gerados(tmp_path, eps.da_edicao({}, 600)) == [eps.GERADO]


def test_trilha_com_varios_episodios(tmp_path):
    from nucleo import etapas
    from nucleo.projetos import estado_episodio

    pasta = tmp_path / "live"
    pasta.mkdir()
    (pasta / "projeto.json").write_text(json.dumps({"duracao": 600, "episodios_publicados": {"bbbb": {}}}))
    (pasta / "transcricao.json").write_text("{}")
    lista = [{"inicio": 0, "id": "aaaa", "aprovado": True, "titulo": "Um"}, {"inicio": 300, "id": "bbbb"}]
    (pasta / "edicao.json").write_text(json.dumps({"versao": 3, "episodios": lista, "trechos": [
        {"inicio": 100, "fim": 160, "acao": "cortar", "origem": "manual", "revisado": True}]}))  # fmt: skip
    ep1 = pasta / "episodio" / "ep1"
    ep1.mkdir(parents=True)
    (ep1 / "Um.mp4").write_bytes(b"0")
    (ep1 / "episodio.json").write_text(json.dumps({"id": "aaaa", "inicio": 0, "fim": 300}))
    assert estado_episodio(pasta) == "ok"  # algum episodio gerado (em episodio\ep1\)
    etapas.limpar_cache()
    info = {"pasta": pasta, "nome": "live", "transcrito": True, "episodio": "ok",
            "projeto": json.loads((pasta / "projeto.json").read_text())}  # fmt: skip
    num = etapas.numeros_longo(info)
    assert [(e["titulo"], round(e["final"]), e["aprovado"], e["gerado"], e["agendado"]) for e in num["episodios"]] == [
        ("Um", 240, True, eps.GERADO, False), ("", 300, False, eps.FALTA, True)]  # fmt: skip
    trilha = etapas.etapas_longo(info, num)
    assert [c for c, _, _ in trilha] == ["transcrito", "analisado", "revisados", "aprovados", "gerados", "agendados"]
    assert etapas.contagem_episodios(num["episodios"]) == (1, 1, 1)
    assert etapas.etapa_atual(trilha) == "aprovados"
    # com um episodio so, a trilha de sempre
    (pasta / "edicao.json").write_text(json.dumps({"versao": 3}))
    etapas.limpar_cache()
    assert [c for c, _, _ in etapas.etapas_longo(info, etapas.numeros_longo(info))][-2:] == ["episodio", "agendado"]
