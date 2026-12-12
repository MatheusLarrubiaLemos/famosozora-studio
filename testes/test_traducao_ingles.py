# Testes da opcao "traducao_ingles" (config.json): desligada por padrao. Desligada, nenhum pedido ao Claude pede
# titulo/descricao em ingles e o pedido de publicar manda o Claude NAO adicionar traducao em "Idiomas"; o pedido
# sempre manda marcar o idioma do video, do titulo e da descricao como Portugues (Brasil).
from nucleo import comum

LIGADA = {"traducao_ingles": True}
ITEM = {"video": "v.mp4", "tipo": "short", "titulo": "Explodi a bicicleta", "descricao": "d", "tags": ["bully"],
        "horario": "2026-12-01T12:00-03:00", "pacote": "pacote_x", "titulo_en": "I blew up the bike",
        "descricao_en": "english description"}  # fmt: skip


def _config(monkeypatch, ajustes: dict):
    """Troca a configuracao lida pelo Studio (sem mexer no config.json)."""
    monkeypatch.setattr(comum, "carregar_config", lambda: dict(ajustes))


def test_traducao_desligada_por_padrao(monkeypatch):
    assert comum.carregar_config()["traducao_ingles"] is False
    assert comum.com_ingles({}) is False
    assert comum.com_ingles(LIGADA) is True


def test_pedido_de_publicar_sem_ingles_e_com_idioma_portugues(monkeypatch):
    from publicacao import pacote

    _config(monkeypatch, {})
    pedido = pacote.texto_pedido([dict(ITEM)])
    assert "I blew up the bike" not in pedido and "english description" not in pedido
    assert "NÃO adicione tradução nenhuma em 'Idiomas'" in pedido
    assert "Português (Brasil)" in pedido and "Idioma do vídeo" in pedido
    assert "I blew up the bike" not in pacote.texto_dados(dict(ITEM))


def test_pedido_de_publicar_com_ingles_quando_ligado(monkeypatch):
    from publicacao import pacote

    _config(monkeypatch, LIGADA)
    pedido = pacote.texto_pedido([dict(ITEM)])
    assert "Título em inglês: I blew up the bike" in pedido and "english description" in pedido
    assert "Português (Brasil)" in pedido  # o idioma original continua sendo o portugues
    assert "I blew up the bike" in pacote.texto_dados(dict(ITEM))


def test_pedido_de_cortes_sem_campos_em_ingles(monkeypatch):
    from shorts import pedido_cortes

    sem = pedido_cortes.pedido_automatico("live", {}, [], "diretrizes", "[00:00-00:05] oi")
    assert "_en" not in sem and "Tudo em português" in sem
    com = pedido_cortes.pedido_automatico("live", dict(LIGADA), [], "diretrizes", "[00:00-00:05] oi")
    assert "youtube_titulo_en" in com and "youtube_descricao_en" in com


def test_pedido_do_video_longo_sem_campos_em_ingles(monkeypatch):
    from videos_longos import pedido_edicao

    _config(monkeypatch, {})
    for texto in (pedido_edicao.pedido_automatico("live", 3600, "d", "t"), pedido_edicao.pedido_resumo("live", [], 0),
                  pedido_edicao.pedido_textos("live", "t")):  # fmt: skip
        assert "titulo_en" not in texto and "descricao_en" not in texto
    _config(monkeypatch, LIGADA)
    assert "titulo_en" in pedido_edicao.pedido_automatico("live", 3600, "d", "t")
    assert "descricao_en" in pedido_edicao.pedido_textos("live", "t")
