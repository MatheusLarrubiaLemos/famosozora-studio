# JEITO DO CANAL (publicacao/jeito_do_canal.py): os pedidos de titulo e descricao levam os exemplos do canal, o modelo de titulo do dono
# vale, o texto padrao do fim nao fica vazio sem querer e o aviso de maiusculas respeita o canal.
import pytest

from nucleo import comum
from publicacao import embalagem, jeito_do_canal, pacote_live, revisor
from videos_longos import pedido_edicao, perfil_serie
from videos_longos import roteiro_melhores as rm


def _canal(monkeypatch, titulos, descricao=""):
    from canal import videos

    lista = [{"codigo": f"{k:011d}", "titulo": t, "descricao": descricao, "formato": "longo", "situacao": "public",
              "no_ar": f"2026-01-{k + 1:02d}"} for k, t in enumerate(titulos)]  # fmt: skip
    monkeypatch.setattr(videos, "guardados", lambda: {"videos": lista})


@pytest.fixture(autouse=True)
def sem_canal(monkeypatch, tmp_path):
    _canal(monkeypatch, [])
    monkeypatch.setattr(comum, "PASTA_CONFIG", tmp_path / "config")
    (tmp_path / "config").mkdir()


def test_sem_o_canal_ligado_usa_a_lista_que_vem_com_o_programa():
    assert len(jeito_do_canal.titulos()) >= jeito_do_canal.MINIMO and jeito_do_canal.em_maiusculas()
    assert not any(t.startswith("#") for t in jeito_do_canal.titulos())


def test_com_o_canal_ligado_valem_os_mais_novos_e_as_aberturas(monkeypatch):
    descricao = "Dá like, inscrevam-se e compartilha.\nHoje eu fui atrás do dragão azul.\nMe sigam nas redes"
    _canal(monkeypatch, [f"Achei a mina {k} - Mina Azul" for k in range(6)], descricao)
    assert jeito_do_canal.titulos()[0] == "Achei a mina 5 - Mina Azul" and not jeito_do_canal.em_maiusculas()
    assert jeito_do_canal.aberturas() == ["Hoje eu fui atrás do dragão azul."]


def test_aviso_de_maiusculas_respeita_o_canal(monkeypatch):
    item = {"titulo": "O DRAGÃO ROUBOU MEU CAVALO - MINA AZUL", "descricao": ""}
    assert revisor.do_item(item) == []
    _canal(monkeypatch, [f"Achei a mina {k} - Mina Azul" for k in range(6)])
    assert "maiúsculas" in revisor.do_item(item)[0]["texto"]


def test_todos_os_pedidos_levam_o_jeito_do_canal():
    conf = rm.config_roteiro({}, {})
    cand = [{"id": "ep01_01", "ep": 1, "inicio": 0, "fim": 30, "nota": 9}]
    exemplo, fim = jeito_do_canal.titulos()[0], "TikTok: @famosozora"
    serie = rm.pedido(cand, {1: "a"}, rm.duracao_alvo(cand, 1, conf), {}, "S", conf, [])
    assert exemplo in serie and fim in serie and "não leva número" in serie and "OS MOMENTOS MAIS INSANOS" not in serie
    assert exemplo in pedido_edicao.criterios() and fim in pedido_edicao.criterios()
    mat = {"nome": "V", "jogo": "Mina Azul", "serie": "", "numero": None, "resumo": "", "capitulos": [], "momentos": [],
           "outros": [], "falas": "", "desafio": "zerar", "com": "", "maiusculas": True}  # fmt: skip
    assert exemplo in embalagem.texto_pedido(mat) and "maiúsculas, sem" not in embalagem.texto_pedido(mat)
    assert "não leva número" in embalagem.texto_pedido({**mat, "melhores": True})
    assert exemplo in pacote_live.texto_pedido(mat)


def test_texto_padrao_so_com_comentarios_usa_o_do_programa_e_vazio_nao_poe_nada(tmp_path):
    arq = tmp_path / "config" / "descricao_padrao.txt"
    arq.write_text("// DESCRIÇÃO PADRÃO\n// explicação\n", encoding="utf-8")
    assert "@famosozora" in comum.ler_descricao_padrao()
    assert not revisor.da_descricao(comum.ler_descricao_padrao())
    arq.write_text("", encoding="utf-8")
    assert comum.ler_descricao_padrao() == ""


def test_modelo_do_titulo_so_vale_se_o_dono_escreveu(monkeypatch, tmp_path):
    base = perfil_serie.normalizar({"jogo": "Mina Azul"})
    assert (
        perfil_serie.titulos_do_dono(base, "S")
        == {}
        == perfil_serie.titulos_do_dono({**base, "modelo_titulo": ""}, "S")
    )
    dono = {**base, "modelo_titulo": "SOFRI MUITO | MELHORES MOMENTOS - {JOGO}"}
    certo = "SOFRI MUITO | MELHORES MOMENTOS - MINA AZUL"
    assert perfil_serie.titulos_do_dono(dono, "S") == {"titulo": certo}
    momentos = [{"id": f"ep01_{k:02d}", "ep": 1, "inicio": k * 100.0, "pico": k * 100 + 20.0, "fim": k * 100 + 40.0, "nota": 9.0,
                 "titulo": f"m{k}", "tipo": "fail", "clima": "epico", "progresso": True} for k in range(1, 5)]  # fmt: skip
    monkeypatch.setattr(rm.momentos_v2, "guardados", lambda pasta: momentos)
    eps = [{"ep": 1, "titulo": "a", "pasta": tmp_path, "duracao": 3600, "fim_util": 3600}]

    def claude(texto, validar):
        conf = rm.config_roteiro({}, base)
        r = rm.pelo_studio(momentos, 160, {1: "a"}, base, "S", conf)
        return {**r, "titulo": "DO CLAUDE"}

    for perfil, titulo in ((dono, certo), (base, "DO CLAUDE")):
        assert rm.montar(tmp_path, eps, perfil, "S", pedir=claude, cfg={})["titulo"] == titulo
