# REVISOR (publicacao/revisor.py): titulo que so grita, repetido, palavrao, erro de portugues e texto que fala mal do video.
import pytest

from publicacao import revisor


def _textos(achados, campo="titulo"):
    return " | ".join(a["texto"] for a in achados if a["campo"] == campo)


@pytest.mark.parametrize("titulo", ["VOCÊ NÃO VAI ACREDITAR NISSO!!!", "Olha isso kkk", "Melhores momentos épicos", "INSANO DEMAIS #4",
                                    "Reino Perdido: OS MOMENTOS MAIS INSANOS DA SÉRIE"])  # fmt: skip
def test_grito_vazio(titulo):
    assert revisor.grito_vazio(titulo, "Reino Perdido")


@pytest.mark.parametrize("titulo", ["Caí da ponte com o baú cheio", "O dragão roubou meu cavalo", "Fiz uma base embaixo d'água #3",
                                    "Perdi 3 horas de ferro na lava"])  # fmt: skip
def test_titulo_com_fato_passa(titulo):
    assert not revisor.do_titulo(titulo, ["Outro vídeo sobre pesca"])


def test_palavrao_no_titulo_para_mas_so_o_forte():
    for t in ("Que porra foi essa no castelo", "P0RRA, o castelo caiu", "Vai se foder, dragão azul"):
        achado = [a for a in revisor.do_titulo(t) if "Palavrão" in a["texto"]]
        assert achado and achado[0]["nivel"] == "para", t
    assert not revisor.palavroes("Que merda de ponte, a disputa pelo cubo")  # leve, e palavra que so contem o palavrao
    assert revisor.do_titulo("A pedra rola até o castelo")[0]["nivel"] == "avisa"
    assert revisor.da_thumb("PUTA QUEDA")[0]["nivel"] == "para" and not revisor.da_thumb("CAIU DA PONTE")
    assert "4 palavras" in revisor.da_thumb("ele caiu da ponte de novo")[0]["texto"]


def test_titulo_repetido_nao_liga_para_numero_nem_serie():
    outros = ["Reino Perdido #3", "Construí a base no gelo | Reino Perdido #4"]
    assert revisor.titulo_repetido("Construí a base no gelo | Reino Perdido #5", outros, "Reino Perdido") == outros[1]
    assert revisor.titulo_repetido("Reino Perdido #5", outros, "Reino Perdido") == outros[0]
    assert not revisor.titulo_repetido("Achei a mina de ouro | Reino Perdido #5", outros, "Reino Perdido")
    assert not revisor.titulo_repetido("", [])


def test_titulo_de_live_sem_o_jogo_e_tudo_maiusculo():
    assert "não fala o jogo" in _textos(revisor.do_titulo("Zerando sem morrer uma vez", jogo="Mina Azul", live=True))
    assert not revisor.do_titulo("Mina Azul: zerando sem morrer uma vez", jogo="Mina Azul", live=True)
    assert "maiúsculas" in _textos(revisor.do_titulo("O DRAGÃO ROUBOU MEU CAVALO"))


def test_corrige_so_o_que_e_erro_e_deixa_link_e_hashtag():
    antes = ("Increvam-se no canal! Me sigão: https://site.com/video/voce\n#video @nao_sei  VOCE vai gostar de de ver.\n"
             "Meu site: www.voce.com e video.com")  # fmt: skip
    certo = ("Inscrevam-se no canal! Me sigam: https://site.com/video/voce\n#video @nao_sei  VOCÊ vai gostar de ver.\n"
             "Meu site: www.voce.com e video.com")  # fmt: skip
    assert revisor.corrigir(antes) == certo and revisor.corrigir(certo) == certo
    achados = revisor.da_descricao(antes)
    assert {a["troca"] for a in achados} == {"Inscrevam-se", "Me sigam", "VOCÊ", "de"}


def test_fala_mal_do_proprio_video():
    assert (
        revisor.fala_mal("Resumo da live.\nAssistir isso deve ser uma tortura kkk")
        == "Assistir isso deve ser uma tortura kkk"
    )
    assert revisor.fala_mal("Desculpem pelo áudio desse dia") and revisor.fala_mal("a qualidade ficou bem ruim")
    for bom in (
        "Fugi da tortura do rei",
        "O chefe é horrível de difícil",
        "O final ruim do mago",
        "Uma live inteira na mina",
    ):
        assert not revisor.fala_mal(bom), bom


def test_texto_enorme_e_rapido():
    import time

    t = time.monotonic()
    revisor.da_descricao("palavra de video nao " * 250)
    revisor.do_titulo("Achei a mina de ouro", [f"Título {k} qualquer" for k in range(2000)])
    assert time.monotonic() - t < 1.5


def test_titulos_do_canal_sem_os_da_propria_revisao(monkeypatch):
    from canal import videos
    from publicacao import fila

    monkeypatch.setattr(fila, "itens", lambda: [
        {"id": "a", "titulo": "Este", "status": "na fila"}, {"id": "b", "titulo": "Agendado", "status": "agendado",
         "link": "https://youtu.be/ABCDEFGHIJK"}, {"id": "c", "titulo": "Quebrado", "status": "erro"}])  # fmt: skip
    monkeypatch.setattr(videos, "guardados", lambda: {"videos": [{"codigo": "ABCDEFGHIJK", "titulo": "Agendado (no canal)"},
                                                                 {"codigo": "ZZZZZZZZZZZ", "titulo": "Antigo"}]})  # fmt: skip
    assert revisor.titulos_do_canal({"a"}) == ["Agendado", "Antigo"]
