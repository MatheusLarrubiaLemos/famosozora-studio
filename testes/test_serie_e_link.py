# Testes da serie completa (numero do episodio e dia fixo, publicacao/series.py) e do link do video longo no Short
# (marca LINK_DO_LONGO: o Claude troca pelo link do longo quando os dois vao juntos; a fila troca no texto quando o
# link chega; sem o longo junto, vira o link do canal).
import json
from datetime import datetime

import pytest
from conftest import PASTA_TRABALHO

from nucleo.comum import CANAL_URL, LINK_DO_LONGO
from publicacao import fila, pacote, rascunhos, series
from publicacao.horario import BRASILIA

QUARTA_10H = datetime(2026, 12, 16, 10, 0, tzinfo=BRASILIA)  # 16/12/2026 e uma quarta-feira


@pytest.fixture
def ajustes(monkeypatch):
    """Os ajustes (ajustes.json) ficam num dicionario so deste teste."""
    dados = {}
    monkeypatch.setattr(series, "ler_ajustes", lambda: json.loads(json.dumps(dados)))
    monkeypatch.setattr(series, "salvar_ajustes", lambda mudancas: dados.update(mudancas))
    return dados


def test_proximo_dia_fixo():
    assert series.proximo_dia_fixo(2, "18:00", QUARTA_10H).strftime("%d/%m %H:%M") == "16/12 18:00"  # hoje mesmo
    assert series.proximo_dia_fixo(4, "18:00", QUARTA_10H).strftime("%d/%m %H:%M") == "18/12 18:00"  # sexta
    assert series.proximo_dia_fixo(2, "10:30", QUARTA_10H).strftime("%d/%m %H:%M") == "23/12 10:30"  # ja passou
    assert series.dia_do_nome("quarta") == 2 and series.dia_do_nome(series.SEM_DIA) is None
    assert series.nome_do_dia(5) == "sábado" and series.nome_do_dia(None) == series.SEM_DIA


def test_titulo_com_numero():
    assert series.titulo_com_numero("Construí uma base", "Hytale", 4) == "Construí uma base | Hytale #4"
    assert series.titulo_com_numero("Hytale: a base gigante", "Hytale", 4) == "Hytale: a base gigante #4"
    assert series.titulo_com_numero("Hytale: a base #3", "Hytale", 4) == "Hytale: a base #4"  # troca o numero
    longo = series.titulo_com_numero("x" * 120, "Hytale", 12)
    assert len(longo) == 100 and longo.endswith("… | Hytale #12")


def test_sugestao_aplicar_e_lembrar(ajustes, monkeypatch, tmp_path):
    from nucleo import comum

    assert series.sugestao({}) == {}  # nenhuma serie ainda
    item = {"tipo": "longo", "projeto": "ep4", "titulo": "A base", "horario": "2026-12-17T18:00:00-03:00",
            "playlist": ""}  # fmt: skip
    series.aplicar(item, {"nome": "Hytale", "episodio": 1, "dia": 4, "playlist": "Hytale"}, QUARTA_10H)
    assert item["titulo"] == "A base | Hytale #1"
    assert item["horario"].startswith("2026-12-18T18:00")  # a sexta seguinte, no mesmo horario
    assert item["playlist"] == "Hytale" and item["serie"] == {"nome": "Hytale", "episodio": 1, "dia": 4}
    monkeypatch.setattr(comum, "PASTA_SHORTS", tmp_path)
    (tmp_path / "ep4").mkdir()
    series.lembrar(item)
    assert ajustes["ultima_serie"] == "Hytale"
    assert ajustes["series"]["Hytale"] == {"episodio": 1, "dia": 4, "hora": "18:00", "playlist": "Hytale"}
    assert json.loads((tmp_path / "ep4" / "projeto.json").read_text(encoding="utf-8"))["serie"]["episodio"] == 1
    sug = series.sugestao({})  # o proximo episodio ja vem com o numero 2, o dia fixo e a playlist
    assert sug == {"nome": "Hytale", "episodio": 2, "dia": 4, "hora": "18:00", "playlist": "Hytale"}
    assert series.sugestao({"serie": {"nome": "Hytale", "episodio": 1}})["episodio"] == 1  # publicando de novo


def _projeto(nome: str, link: str = "", com_episodio: bool = True):
    p = PASTA_TRABALHO / "shorts" / nome
    (p / "prontos").mkdir(parents=True, exist_ok=True)
    (p / "projeto.json").write_text(json.dumps({"link_video_completo": link} if link else {}), encoding="utf-8")
    (p / "prontos" / "01 - Um.mp4").write_bytes(b"x")
    textos = {"youtube": {"titulo": "Um", "descricao": "Olha isso\n▶ Vídeo completo: {link}", "tags": ["a"]}}
    pub = {"shorts": [{"n": 1, "arquivo": "01 - Um.mp4", "textos": textos, "postado": {}}]}
    (p / "prontos" / "publicacao.json").write_text(json.dumps(pub), encoding="utf-8")
    if com_episodio:
        (p / "episodio").mkdir(exist_ok=True)
        (p / "episodio" / "Ep.mp4").write_bytes(b"x")
        (p / "episodio" / "episodio.json").write_text(json.dumps({"arquivo": "Ep.mp4"}), encoding="utf-8")
    return {"pasta": p, "nome": nome}


def test_link_do_short(monkeypatch):
    monkeypatch.setattr(fila, "horarios_de_shorts", lambda: [])
    com_link = _projeto("com link", link="https://youtu.be/LONGO")
    assert "https://youtu.be/LONGO" in rascunhos.rascunhos_de_shorts(com_link, [1])[0]["descricao"]
    sem_episodio = _projeto("sem episodio", com_episodio=False)
    assert CANAL_URL in rascunhos.rascunhos_de_shorts(sem_episodio, [1])[0]["descricao"]
    pendente = _projeto("episodio sem link")
    short = rascunhos.rascunhos_de_shorts(pendente, [1])[0]
    assert LINK_DO_LONGO in short["descricao"]
    # sem o video longo junto: vira o link do canal no Confirmar
    rascunhos.ligar_links_dos_shorts([short])
    assert LINK_DO_LONGO not in short["descricao"] and CANAL_URL in short["descricao"]


def test_short_junto_com_o_longo(monkeypatch):
    monkeypatch.setattr(fila, "horarios_de_shorts", lambda: [])
    info = _projeto("longo e shorts juntos")
    longo = fila.novo_item("longo", info["nome"], info["pasta"] / "episodio" / "Ep.mp4", "Episódio",
                           "2026-12-18T18:00:00-03:00")  # fmt: skip
    short = rascunhos.rascunhos_de_shorts(info, [1], referencia=longo["horario"])[0]
    assert short["horario"].startswith("2026-12-19T12:00")  # o Short sai depois do longo
    ligados = rascunhos.ligar_links_dos_shorts([short, longo])
    assert ligados == [short] and short["link_do_longo"] == longo["id"]
    assert LINK_DO_LONGO in short["descricao"]  # quem troca e o Claude, no YouTube
    for i in (short, longo):
        i["pacote"] = f"pacote {i['tipo']}"
    pedido = pacote.texto_pedido([short, longo])
    assert pedido.index("VÍDEO LONGO =====") < pedido.index("SHORT =====")  # o longo vem primeiro
    assert f"troque {LINK_DO_LONGO} pelo link do VÍDEO 1" in pedido and f"deu erro, use {CANAL_URL}" in pedido


def test_fila_troca_a_marca_quando_o_link_chega():
    longo = {"id": "L", "tipo": "longo", "status": "enviando"}
    short = {"id": "S", "tipo": "short", "status": "enviando", "link_do_longo": "L",
             "descricao": f"▶ Vídeo completo: {LINK_DO_LONGO}"}  # fmt: skip
    assert fila.trocar_links_dos_shorts([longo, short]) == 0  # o longo ainda esta indo
    longo.update(status="agendado", link="https://youtu.be/NOVO")
    assert fila.trocar_links_dos_shorts([longo, short]) == 1
    assert short["descricao"] == "▶ Vídeo completo: https://youtu.be/NOVO"
    outro = {"id": "S2", "tipo": "short", "status": "erro", "link_do_longo": "sumiu", "descricao": LINK_DO_LONGO}
    fila.trocar_links_dos_shorts([outro])  # o longo saiu da fila: fica o link do canal
    assert outro["descricao"] == CANAL_URL


def test_legenda_do_tiktok_nunca_leva_a_marca():
    from redes_sociais import legenda

    assert LINK_DO_LONGO not in legenda.base({"titulo": "T", "descricao": f"Veja: {LINK_DO_LONGO}"})


# ------------------------------------------------------------------ publicar varios episodios de uma vez
def _episodio(nome: str, titulo: str, serie: bool = False):
    info = _projeto(nome)
    edicao = {"versao": 3, "remover": [], "titulo": titulo, "serie": serie}
    (info["pasta"] / "edicao.json").write_text(json.dumps(edicao), encoding="utf-8")
    return info


def test_publicar_varios_episodios_um_por_dia(ajustes, monkeypatch, tmp_path):
    """Como o "Publicar todos os Shorts prontos": um episodio por dia, depois do ultimo longo da fila; os da mesma
    serie ganham numeros seguidos e semanas seguidas; o ja publicado ou sem episodio fica de fora."""
    from publicacao import horario

    monkeypatch.setattr(horario, "agora", lambda: QUARTA_10H)
    monkeypatch.setattr(series, "agora", lambda: QUARTA_10H)
    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "fila")
    monkeypatch.setattr(rascunhos, "carregar_config", lambda: {"publicar_longo_hora": "18:00"})
    ajustes.update(series={"Hytale": {"episodio": 3, "dia": 4, "hora": "18:00", "playlist": "Hytale"}},
                   ultima_serie="Hytale")  # fmt: skip
    a, b = _episodio("ep a", "Sem série A"), _episodio("ep b", "Sem série B")
    h1, h2 = _episodio("ep h1", "A base", serie=True), _episodio("ep h2", "O castelo", serie=True)
    sem = _projeto("sem episodio", com_episodio=False)
    ja = _episodio("ja saiu", "Já saiu")
    (ja["pasta"] / "projeto.json").write_text(json.dumps({"episodio_publicado": {"horario": "x"}}), encoding="utf-8")
    assert not rascunhos.episodio_pronto(sem) and not rascunhos.episodio_pronto(ja)
    outro = fila.novo_item("longo", "outro", tmp_path / "outro.mp4", "Outro", datetime(2026, 12, 17, 18, 0,
                                                                                        tzinfo=BRASILIA))  # fmt: skip
    fila.adicionar([outro])  # ja tem um video longo na quinta: os sem serie vao para sexta e sabado
    itens = rascunhos.rascunhos_de_longos([a, h1, sem, b, h2, ja])
    assert [i["titulo"] for i in itens] == ["Sem série A", "A base | Hytale #4", "Sem série B", "O castelo | Hytale #5"]
    quando = [i["horario"][:16] for i in itens]
    assert quando[0] == "2026-12-18T18:00" and quando[2] == "2026-12-19T18:00"  # um por dia, depois da quinta
    assert quando[1] == "2026-12-18T18:00" and quando[3] == "2026-12-25T18:00"  # serie: sextas seguidas
    assert itens[3]["playlist"] == "Hytale"
    fila.adicionar(itens)
    assert rascunhos.rascunhos_de_longos([a, b]) == []  # ja estao na fila: nao entram de novo
