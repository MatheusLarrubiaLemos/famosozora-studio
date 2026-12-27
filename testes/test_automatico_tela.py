# A TELA "Prontos para postar" (1.31.0) pelo motor de verdade das telas (/api/acao): a lista so mostra o que foi conferido,
# Postar so ABRE a revisao (nada vai para a fila), trocar titulo, descartar com volta, ligar e o que a janela pergunta ao fechar.
import pytest
from test_1_19_0 import _acao, motor, projeto_com_shorts  # noqa: F401 - o servidor e o projeto de teste

from aprendizado import sinais


@pytest.fixture
def fila(tmp_path, monkeypatch, projeto_com_shorts):  # noqa: F811
    from automatico import diario, passos
    from automatico import motor as mt
    from interface_web import prontos
    from publicacao import fila as publicacao

    monkeypatch.setattr(diario, "pasta", lambda: tmp_path / "automatico")
    m = mt.Motor()
    monkeypatch.setitem(mt._vivo, "motor", m)
    monkeypatch.setattr(prontos, "GUARDAR_LISTA", 0.0)
    monkeypatch.setattr(publicacao, "itens", lambda: [])
    item = m._novo(projeto_com_shorts.name, "Live de teste", video="x.mp4")
    shorts = passos.rascunhos_shorts(item)
    assert len(shorts) == 2
    item["conferidos"] = {passos.chave_do_video(shorts[0]["video"]): {"arquivo": "01", "motivos": []},
                          passos.chave_do_video(shorts[1]["video"]): {"arquivo": "02 - Dois.mp4", "motivos": ["Tela preta."]}}  # fmt: skip
    item["situacao"] = "precisa"
    return m


def _estado(motor):  # noqa: F811
    return _acao(motor, "automatico_estado")["estado"]


def test_so_aparece_o_que_passou_na_conferencia(motor, fila):  # noqa: F811
    e = _estado(motor)
    assert [v["titulo"] for v in e["prontos"]] == ["Um"]
    assert "Tela preta" in e["precisa"][0]["problemas"][0]["texto"]


def test_postar_so_abre_a_revisao_preenchida(motor, fila):  # noqa: F811
    from interface_web import paginas

    v = _estado(motor)["prontos"][0]
    quem = {"item": v["item"], "video": v["video"]}
    assert _acao(motor, "prontos_trocar", **quem, texto="  O meu   título ")["ok"]
    assert _estado(motor)["prontos"][0]["titulo"] == "O meu título"
    rev = _acao(motor, "prontos_postar", **quem)["revisao"]
    assert [i["titulo"] for i in rev["itens"]] == ["O meu título"]
    assert rev["id"] in paginas._revisoes  # aberta, esperando o Confirmar do dono
    assert [x["video"] for x in _estado(motor)["prontos"]] == [v["video"]]  # nao foi para lugar nenhum


def test_descartar_guarda_o_sinal_e_da_para_voltar(motor, fila):  # noqa: F811

    v = _estado(motor)["prontos"][0]
    quem = {"item": v["item"], "video": v["video"]}
    assert _acao(motor, "prontos_descartar", **quem)["ok"] and _estado(motor)["prontos"] == []
    assert sinais.ler()[0]["o_que"] == "descartou"
    assert not _acao(motor, "prontos_postar", **quem)["ok"]
    assert _acao(motor, "prontos_voltar", **quem)["ok"] and len(_estado(motor)["prontos"]) == 1
    assert sinais.ler() == []


def test_ligar_pergunta_a_pasta_uma_vez(motor, fila, tmp_path, monkeypatch):  # noqa: F811
    from interface_web import prontos
    from nucleo import comum

    guardado, perguntas = {}, []
    monkeypatch.setattr("automatico.motor.salvar_config", guardado.update)
    monkeypatch.setattr(prontos, "escolher_pasta", lambda: perguntas.append(1))
    assert _acao(motor, "automatico_ligar")["cancelou"] and perguntas == [1] and guardado == {}
    ruim = _acao(motor, "automatico_ligar", pasta=str(comum.PASTA_SHORTS))
    assert not ruim["ok"] and guardado == {}
    (tmp_path / "obs").mkdir()
    assert _acao(motor, "automatico_ligar", pasta=str(tmp_path / "obs"))["ok"]
    assert guardado == {"automatico_ligado": True, "automatico_pasta": str(tmp_path / "obs")}


def test_fechar_oferece_minimizar_so_quando_esta_trabalhando(fila, monkeypatch):
    from interface_web import acoes, janela

    class Tela:
        feito = []

        def evaluate_js(self, js):
            self.feito.append(js)
            return "perguntarFechar" in js

        def minimize(self):
            self.feito.append("minimizou")

    tela = Tela()
    assert not janela._oferecer_minimizar(tela) and tela.feito == []
    monkeypatch.setattr(type(fila), "trabalhando", lambda self: True)
    assert janela._oferecer_minimizar(tela)
    monkeypatch.setitem(acoes.JANELA, "webview", tela)
    acoes.executar("janela_fechar", {"como": "minimizar"})
    assert tela.feito[-1] == "minimizou" and not acoes.JANELA["pode_fechar"]


def test_serie_parada_ha_14_dias(monkeypatch):
    from datetime import datetime

    from interface_web import prontos
    from videos_longos import compilacao

    def lives(serie, *datas):
        return [{"serie": serie, "data": d} for d in datas]

    todas = [*lives("Parada", "2026-11-01", "2026-11-08", "2026-12-01"), *lives("Nova", "2026-11-01", "2026-11-08", "2026-12-20"),
             *lives("Curta", "2026-01-01", "2026-01-02")]  # fmt: skip
    monkeypatch.setattr(compilacao, "todas_as_lives", lambda: todas)
    assert prontos.series_paradas(datetime(2026, 12, 24)) == ["Parada"]


def test_botao_escolher_video(motor, fila, monkeypatch):  # noqa: F811
    from interface_web import acoes, prontos

    respostas = [{"entraram": ["Live"], "fora": ["b.mp4: já está na fila."]}, {"entraram": [], "fora": ["b.mp4: já está na fila."]}]
    monkeypatch.setattr(type(fila), "editar_escolhidos", lambda self, arqs: respostas.pop(0))
    monkeypatch.setattr(acoes, "escolher_arquivos", lambda *a: [])
    assert not _acao(motor, "automatico_escolher")["ok"]  # desligado: manda ligar antes
    monkeypatch.setattr(prontos, "carregar_config", lambda: {"automatico_ligado": True})
    assert _acao(motor, "automatico_escolher")["cancelou"]
    monkeypatch.setattr(acoes, "escolher_arquivos", lambda *a: ["C:/a.mp4", "C:/b.mp4"])
    r = _acao(motor, "automatico_escolher")
    assert r["ok"] and "Live entrou na fila" in r["texto"] and "Ficou de fora: b.mp4" in r["texto"]
    assert not _acao(motor, "automatico_escolher")["ok"]
