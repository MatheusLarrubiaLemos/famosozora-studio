# Testes do banco de momentos (autoedit/banco_momentos.py): guarda o que os JSON dizem sem duplicar, junta a mesma cena
# achada por duas listas, sabe em que video cada trecho saiu, e nunca derruba uma analise (banco estragado, travado ou
# de outra versao). Tudo numa pasta de trabalho so deste teste.
import json
import sqlite3
import sys
import types
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from autoedit import banco_momentos as banco
from nucleo import comum


@pytest.fixture
def trabalho(tmp_path, monkeypatch, sem_ffprobe):
    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path)
    monkeypatch.setattr(comum, "PASTA_SHORTS", tmp_path / "shorts")
    (tmp_path / "shorts").mkdir()
    return tmp_path


def momento(inicio, fim, nota=8, **mais):
    return {"inicio": inicio, "fim": fim, "pico": (inicio + fim) / 2, "nota": nota, "tipo": "fail",
            "clima": "engracado", "titulo": f"lance {inicio}", "por_que": "caiu", **mais}  # fmt: skip


def gravar(arq, dados):
    arq.parent.mkdir(parents=True, exist_ok=True)
    comum.gravar_json(arq, dados)


def live(trabalho, nome="Live de sábado", v2=None, melhores=None, tamanho=100, **projeto):
    """Um projeto de live com o video (de mentira) e, se pedir, os momentos."""
    video = trabalho / "videos" / f"{nome}.mp4"
    video.parent.mkdir(exist_ok=True)
    video.write_bytes(b"x" * tamanho)
    pasta = trabalho / "shorts" / nome
    gravar(pasta / "projeto.json", {"video": str(video), "duracao": 3600, **projeto})
    if v2 is not None:
        gravar(pasta / "analise" / "momentos_v2.json", {"versao": 2, "fonte": "claude", "momentos": v2})
    if melhores is not None:
        gravar(pasta / "analise" / "melhores.json", {"versao": 1, "fonte": "claude", "momentos": melhores})
    return pasta


def no_banco(tabela):
    with closing(sqlite3.connect(banco.arquivo())) as con:
        return con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]


# ------------------------------------------------------------------ guardar
def test_guardar_de_novo_nao_duplica_e_segue_o_que_mudou(trabalho):
    pasta = live(trabalho, v2=[momento(100, 140, 9, id="ep01_01"), momento(300, 330, 7, id="ep01_02")])
    assert banco.guardar_projeto(pasta) and banco.guardar_projeto(pasta)
    assert (no_banco("lives"), no_banco("momentos")) == (1, 2)
    gravar(pasta / "analise" / "momentos_v2.json",
           {"versao": 2, "fonte": "claude", "momentos": [momento(500, 540, 6, id="ep01_01")]})  # fmt: skip
    assert banco.guardar_projeto(pasta)
    assert [(m["inicio"], m["nota"]) for m in banco.consultar()] == [(500, 6)]
    m = banco.consultar()[0]
    assert m["pasta"] == pasta and m["video"].name == "Live de sábado.mp4" and m["duracao"] == 3600
    assert (m["id"], m["fonte"], m["pico"], m["tipo"], m["clima"]) == ("ep01_01", "claude", 520, "fail", "engracado")
    assert m["por_que"] == "caiu" and m["usos"] == [] and m["marcador"] is False


def test_pasta_que_nao_e_projeto_nao_entra(trabalho):
    (trabalho / "shorts" / "vazia").mkdir()
    assert banco.guardar_projeto(trabalho / "shorts" / "vazia") is False
    assert banco.guardar_projeto(trabalho / "shorts" / "nao existe") is False
    assert banco.resumo()["lives"] == 0


def test_json_com_tempos_ruins_nao_estraga_o_resto(trabalho):
    pasta = live(trabalho, melhores=[momento(100, 140), {"inicio": "x", "fim": 3}, "texto", momento(50, 40)])
    gravar(pasta / "cortes.json", {"cortes": [{"inicio": "00:10:00", "fim": "00:10:30", "titulo": "ok", "nota": 9},
                                             "lixo", {"inicio": None}]})  # fmt: skip
    assert banco.guardar_projeto(pasta)
    assert sorted(m["inicio"] for m in banco.consultar()) == [100, 600]


def test_cortes_dos_shorts_e_do_editor(trabalho):
    """Short excluido fica de fora; o que voce criou no editor e manual; quem fala no Short vai junto."""
    from shorts.pessoas import salvar_ligacoes

    pasta = live(trabalho)
    gravar(pasta / "cortes.json", {"cortes": [
        {"inicio": "00:01:00", "fim": "00:01:40", "titulo": "bom", "nota": 9, "clima": "Engraçado", "motivo": "ri"},
        {"inicio": "00:05:00", "fim": "00:05:40", "titulo": "tirei", "nota": 10, "descartado": True},
        {"inicio": "00:09:00", "fim": "00:09:40", "titulo": "meu", "origem": "editor"}]})  # fmt: skip
    gravar(pasta / "edicao.json", {"marcadores": [{"tempo": 1200, "tipo": "short", "texto": "este"},
                                                  {"tempo": 1500, "tipo": "nota", "texto": "arrumar"}]})  # fmt: skip
    salvar_ligacoes(pasta, 1, {"0": "Convidado", "1": "FamosoZora"}, 60, 100)
    assert banco.guardar_projeto(pasta)
    por_inicio = {m["inicio"]: m for m in banco.consultar()}
    assert set(por_inicio) == {60, 540, 1185}
    assert por_inicio[60]["fonte"] == "short" and por_inicio[60]["pessoas"] == ["Convidado", "FamosoZora"]
    assert por_inicio[60]["clima"] == "engracado" and por_inicio[60]["por_que"] == "ri"
    assert por_inicio[540]["fonte"] == por_inicio[1185]["fonte"] == "manual"
    assert por_inicio[540]["nota"] == banco.NOTA_DO_DONO and por_inicio[1185]["titulo"] == "este"


def test_sons_da_live_completam_o_momento(trabalho):
    from autoedit import eventos

    pasta = live(trabalho, melhores=[{"inicio": 100, "fim": 160, "nota": 8, "titulo": "a"}])
    gravar(
        pasta / "analise" / "eventos.json",
        {
            "versao": eventos.VERSAO,
            "eventos": [
                {"tipo": "risada", "inicio": 20, "fim": 22, "forca": 1.0},
                {"tipo": "risada", "inicio": 110, "fim": 112, "forca": 0.4},
                {"tipo": "silencio", "inicio": 120, "fim": 123, "forca": 1.0},
                {"tipo": "grito", "inicio": 140, "fim": 141, "forca": 0.9},
            ],
        },
    )
    assert banco.guardar_projeto(pasta)
    m = banco.consultar()[0]
    assert m["pico"] == 140 and m["eventos"] == {"risada": 1, "grito": 1}  # o pico que a lista nao dizia
    with closing(sqlite3.connect(banco.arquivo())) as con:
        assert json.loads(con.execute("SELECT eventos FROM lives").fetchone()[0])["risada"] == 2


def test_marcas_que_o_dono_fez_na_live(trabalho, monkeypatch):
    """Uma marca em cima de um momento so avisa que o dono marcou; sozinha, vira um momento manual."""
    falso = types.ModuleType("autoedit.marcador")
    falso.janela = lambda m, cfg=None: (max(0.0, m["t"] - 45), m["t"] - 8, m["t"] + 10)
    monkeypatch.setitem(sys.modules, "autoedit.marcador", falso)
    monkeypatch.setattr(sys.modules["autoedit"], "marcador", falso, raising=False)
    pasta = live(trabalho, v2=[momento(100, 140, 9), momento(300, 340, 6)])
    gravar(pasta / "analise" / "marcas.json", {"marcas": [{"t": 150, "tipo": "risada", "texto": ""},
                                                         {"t": 900, "tipo": "falha", "texto": "caiu"}]})  # fmt: skip
    assert banco.guardar_projeto(pasta)
    por_inicio = {m["inicio"]: m for m in banco.consultar()}
    assert por_inicio[100]["marcador"] and sorted(por_inicio[100]["fontes"]) == ["claude", "manual"]
    assert not por_inicio[300]["marcador"]
    sozinha = por_inicio[855]
    assert (sozinha["fonte"], sozinha["tipo"], sozinha["titulo"], sozinha["pico"]) == ("manual", "fail", "caiu", 892)


# ------------------------------------------------------------------ data, jogo e quem e a live
def test_data_da_live_e_de_onde_ela_veio(trabalho):
    live(trabalho, "a", data="2026-03-04")
    live(trabalho, "2026-05-06 20-00-03")
    live(trabalho, "c", episodio_publicado={"horario": "2026-07-08T12:00:00-03:00"})
    live(trabalho, "d")
    pasta = live(trabalho, "e", transcrito_em="2026-09-10T10:00:00")
    (trabalho / "videos" / "e.mp4").unlink()
    for nome in ("a", "2026-05-06 20-00-03", "c", "d"):
        banco.guardar_projeto(trabalho / "shorts" / nome)
    banco.guardar_projeto(pasta)
    with closing(sqlite3.connect(banco.arquivo())) as con:
        datas = {p: (d, o) for p, d, o in con.execute("SELECT projeto, data, data_origem FROM lives")}
    assert datas["a"] == ("2026-03-04", "anotada") and datas["2026-05-06 20-00-03"] == ("2026-05-06", "nome do vídeo")
    assert datas["c"] == ("2026-07-08", "publicação") and datas["d"][1] == "arquivo"
    assert datas["e"] == ("2026-09-10", "transcrição")


def test_video_que_saiu_do_pc_nao_perde_a_data_nem_o_tamanho(trabalho):
    pasta = live(trabalho, v2=[momento(1, 30)], transcrito_em="2026-12-20T10:00:00")
    banco.guardar_projeto(pasta)
    antes = banco.consultar()[0]
    assert antes["data_origem"] == "arquivo"
    antes["video"].unlink()
    banco.guardar_projeto(pasta)
    depois = banco.consultar()[0]
    assert (depois["data"], depois["data_origem"]) == (antes["data"], "arquivo")  # a do arquivo era a mais certa
    assert banco.consultar(so_com_video=True) == [] and banco.resumo()["sem_video"] == 1


def test_pasta_renomeada_continua_a_mesma_live(trabalho):
    pasta = live(trabalho, v2=[momento(1, 30)])
    banco.guardar_projeto(pasta)
    nova = pasta.with_name("Live renomeada")
    pasta.rename(nova)
    banco.guardar_projeto(nova)
    assert no_banco("lives") == 1
    assert {m["projeto"] for m in banco.consultar()} == {"Live renomeada"}
    # dois projetos que existem, com videos de mesmo nome e tamanho (em pastas diferentes), sao duas lives
    live(trabalho, "Live renomeada (2)", v2=[momento(1, 30)])
    projeto = trabalho / "shorts" / "Live renomeada (2)" / "projeto.json"
    gravar(projeto, {"video": str(trabalho / "videos" / "Live de sábado.mp4"), "duracao": 3600})
    banco.guardar_projeto(projeto.parent)
    assert no_banco("lives") == 2


def test_jogo_vem_do_projeto_do_perfil_ou_da_serie(trabalho, monkeypatch):
    from videos_longos import perfil_serie

    monkeypatch.setattr(perfil_serie, "PASTA", trabalho / "perfis")
    perfil_serie.salvar("Crash no sofá", {"jogo": "Crash Bandicoot"})
    live(trabalho, "a", v2=[momento(1, 30)], jogo="Hytale")
    live(trabalho, "b", v2=[momento(1, 30)], serie={"nome": "Crash no sofá", "episodio": 3})
    live(trabalho, "c", v2=[momento(1, 30)], serie={"nome": "Bully", "episodio": 1})
    banco.refazer(avisar=lambda _t: None)
    assert {m["projeto"]: (m["jogo"], m["ep"]) for m in banco.consultar()} == {
        "a": ("Hytale", None), "b": ("Crash Bandicoot", 3), "c": ("Bully", 1)}  # fmt: skip


def test_pasta_leve_da_triagem_alimenta_a_live_de_verdade(trabalho):
    """A retrospectiva guarda os momentos dela em <retrospectiva>/_fontes/<live>: no banco e a mesma live, e o que o
    projeto de verdade sabe (serie, data) continua valendo."""
    inteiro = live(trabalho, "Live 1", melhores=[momento(100, 140, 7)], serie={"nome": "Bully", "episodio": 2},
                   data="2026-02-03")  # fmt: skip
    leve = trabalho / "shorts" / "Retrospectiva" / banco.PASTA_LEVES / "Live 1"
    gravar(leve / "projeto.json", {"video": str(trabalho / "videos" / "Live 1.mp4"), "duracao": 3600,
                                   "projeto_original": "Live 1", "jogo": "Outro nome", "data": "2020-01-01"})  # fmt: skip
    gravar(
        leve / "analise" / "momentos_v2.json",
        {"fonte": "claude", "momentos": [momento(102, 141, 9, id="ep07_01"), momento(900, 940, 8, id="ep07_02")]},
    )
    for pastas in ((inteiro, leve), (leve, inteiro), (leve, leve)):
        for p in pastas:
            assert banco.guardar_projeto(p)
        assert no_banco("lives") == 1
        achados = banco.consultar()
        assert [(m["inicio"], m["nota"]) for m in achados] == [(102, 9), (900, 8)]
        m = achados[0]
        assert (m["jogo"], m["serie"], m["ep"], m["data"]) == ("Bully", "Bully", 2, "2026-02-03")
        assert m["pasta"] == inteiro
    # so a retrospectiva sabia o jogo desta: o projeto de verdade, sem serie, nao apaga
    solta = live(trabalho, "Live 2", v2=[momento(1, 30, 5)])
    leve = leve.with_name("Live 2")
    gravar(leve / "projeto.json", {"video": str(trabalho / "videos" / "Live 2.mp4"), "duracao": 3600,
                                   "projeto_original": "Live 2", "jogo": "Hytale"})  # fmt: skip
    for p in (solta, leve, solta):
        banco.guardar_projeto(p)
    assert [m["projeto"] for m in banco.consultar(jogo="Hytale")] == ["Live 2"]


# ------------------------------------------------------------------ consultar
def test_filtros_e_ordem(trabalho):
    live(trabalho, "a", v2=[momento(10, 40, 6), momento(100, 140, 9, tipo="risada")], jogo="Pokémon", data="2026-01-05")
    live(trabalho, "b", v2=[momento(10, 40, 8)], jogo="Hytale", data="2026-02-05")
    live(
        trabalho,
        "c",
        v2=[momento(10, 40, 10)],
        jogo="Hytale",
        data="2025-02-05",
        serie={"nome": "Noites", "episodio": 1},
    )
    sinais = live(trabalho, "d", jogo="Hytale", data="2026-03-05")
    gravar(sinais / "analise" / "momentos_v2.json",
           {"fonte": "sinais", "momentos": [momento(10, 40, 10, tipo="", fonte="sinais")]})  # fmt: skip

    def quais(**k):
        return [(m["projeto"], m["nota"]) for m in banco.consultar(**k)]

    # a primeira consulta le os projetos sozinha; a nota dos sinais nao se compara com a do Claude: vai para o fim
    assert quais() == [("c", 10), ("a", 9), ("b", 8), ("a", 6), ("d", 10)]
    assert quais(ano=2026) == [("a", 9), ("b", 8), ("a", 6), ("d", 10)] and quais(ano="2025") == [("c", 10)]
    assert quais(jogo="pokemon") == [("a", 9), ("a", 6)] and quais(serie="NOITES") == [("c", 10)]
    assert quais(nota_min=8, limite=2) == [("c", 10), ("a", 9)]
    assert quais(tipos=["risada", "susto"]) == quais(tipos="risada") == [("a", 9)]
    (trabalho / "videos" / "c.mp4").unlink()
    assert ("c", 10) not in quais(so_com_video=True) and ("c", 10) in quais()


def test_mesma_cena_em_duas_listas_aparece_uma_vez(trabalho):
    pasta = live(trabalho, v2=[momento(100, 140, 9, titulo="do claude", pessoas=[])],
                 melhores=[momento(98, 150, 7, titulo="antigo"), momento(400, 460, 8, titulo="so no antigo")])  # fmt: skip
    gravar(
        pasta / "cortes.json", {"cortes": [{"inicio": "00:01:45", "fim": "00:02:15", "nota": 10, "titulo": "short"}]}
    )
    banco.guardar_projeto(pasta)
    achados = banco.consultar()
    assert [(m["inicio"], m["titulo"], m["nota"]) for m in achados] == [(100, "do claude", 9), (400, "so no antigo", 8)]
    assert achados[0]["fontes"] == ["claude", "short"] and banco.resumo()["momentos"] == 2


def test_sem_repetir_nao_compara_todos_com_todos():
    """Um ano de lives num video so (8 mil momentos): a busca binaria tem que dar conta."""
    ms = [{"lista": "momentos_v2", "fonte": "claude", "inicio": k * 50.0, "fim": k * 50.0 + 40, "pico": None, "nota": 5,
           "tipo": "", "clima": "", "titulo": "", "por_que": "", "pessoas": [], "marcador": False}
          for k in range(4000)]  # fmt: skip
    contas = 0
    original = banco._sobra

    def contando(*a):
        nonlocal contas
        contas += 1
        return original(*a)

    banco._sobra = contando
    try:
        assert len(banco._sem_repetir(ms + [{**m, "lista": "melhores"} for m in ms])) == 4000
    finally:
        banco._sobra = original
    assert contas < 40_000  # todos contra todos seriam 16 milhoes


# ------------------------------------------------------------------ em que video saiu
def test_shorts_e_episodios_que_usaram_o_momento(trabalho):
    from publicacao.rascunhos import marcar_no_projeto

    pasta = live(trabalho, v2=[momento(60, 100, 9), momento(2000, 2040, 8)])
    gravar(pasta / "cortes.json", {"cortes": [{"inicio": "00:01:02", "fim": "00:01:38", "titulo": "corte"}]})
    gravar(pasta / "prontos" / "publicacao.json", {"shorts": [
        {"n": 1, "arquivo": "01 - corte.mp4", "textos": {"youtube": {"titulo": "NO YOUTUBE"}}, "postado": {}}]})  # fmt: skip
    gravar(pasta / "edicao.json", {"episodios": [{"id": "aa", "inicio": 0, "titulo": "Parte um"},
                                                {"id": "bb", "inicio": 1800, "titulo": "Parte dois"}]})  # fmt: skip
    banco.guardar_projeto(pasta)
    a, b = banco.consultar()
    assert [(u["tipo"], u["titulo"], u["link"]) for u in a["usos"]] == [("short", "NO YOUTUBE", "")] and b["usos"] == []
    # publicou os dois: o link aparece, sem repetir a linha
    marcar_no_projeto({"tipo": "short", "projeto": pasta.name, "n": 1, "video": "01 - corte.mp4",
                       "horario": "2026-12-23T12:00:00-03:00", "link": "https://youtu.be/ABCDEFGHIJK"})  # fmt: skip
    marcar_no_projeto({"tipo": "longo", "projeto": pasta.name, "video": "x.mp4", "horario": "2026-12-24T12:00:00-03:00",
                       "link": "https://youtu.be/LONGO000002", "episodio": {"id": "bb", "numero": 2, "total": 2}})  # fmt: skip
    banco.guardar_projeto(pasta)
    banco.guardar_projeto(pasta)
    a, b = banco.consultar()
    assert [(u["tipo"], u["link"], u["quando"][:10]) for u in a["usos"]] == [
        ("short", "https://youtu.be/ABCDEFGHIJK", "2026-12-23")]  # fmt: skip
    assert [(u["tipo"], u["titulo"], u["link"]) for u in b["usos"]] == [
        ("episodio", "Parte dois", "https://youtu.be/LONGO000002")]  # fmt: skip
    with closing(sqlite3.connect(banco.arquivo())) as con:  # a chave para juntar com os numeros do YouTube
        assert {c for (c,) in con.execute("SELECT codigo FROM usos")} == {"ABCDEFGHIJK", "LONGO000002"}


@pytest.mark.parametrize("modo, tipo", [("", "serie"), ("retrospectiva", "retrospectiva")])
def test_videos_da_serie_e_da_retrospectiva(trabalho, modo, tipo):
    """Guardar o projeto da serie poe no banco as lives dela e os videos em que cada trecho entrou."""
    live(trabalho, "ep 1", v2=[momento(100, 140, 9, id="ep01_01"), momento(300, 340, 8, id="ep01_02")])
    live(trabalho, "ep 2", v2=[momento(100, 140, 7, id="ep02_01")])
    leve = trabalho / "shorts" / "Série" / banco.PASTA_LEVES / "Live crua"
    gravar(leve / "projeto.json", {"video": str(trabalho / "videos" / "crua.mp4"), "duracao": 600,
                                   "projeto_original": "Live crua"})  # fmt: skip
    gravar(leve / "analise" / "momentos_v2.json", {"fonte": "claude", "momentos": [momento(5, 45, 6, id="ep03_01")]})
    pasta = trabalho / "shorts" / "Série"
    gravar(pasta / "projeto.json", {
        "tipo": "melhores_serie", "serie": "X", "episodios_publicados": {"completo": {"horario": "2026-12-28", "link": "https://youtu.be/COMPLETO001"}},
        "fontes": [{"ep": 1, "projeto": "ep 1"}, {"ep": 2, "projeto": "ep 2"}, {"ep": 3, "projeto": "Série/_fontes/Live crua"}]})  # fmt: skip
    cands = [{"id": "a", "ep": 1, "inicio": 101, "fim": 139}, {"id": "b", "ep": 2, "inicio": 100, "fim": 140},
             {"id": "c", "ep": 3, "inicio": 5, "fim": 44}, {"id": "d", "ep": 1, "inicio": 300, "fim": 340}]  # fmt: skip
    gravar(pasta / "roteiro.json", {**({"modo": modo} if modo else {}), "candidatos": cands})
    gravar(pasta / "melhores.json", {"gerado_em": "2026-12-27", "videos": [
        {"id": "completo", "titulo": "TUDO", "momentos": [{"id": "a", "ep": 1}, {"id": "b", "ep": 2}, {"id": "c", "ep": 3}]},
        {"id": "top10", "titulo": "TOP", "momentos": [{"id": "a", "ep": 1}]}]})  # fmt: skip
    for _ in range(2):
        assert banco.guardar_projeto(pasta)
    usos = {(m["projeto"], m["inicio"]): sorted((u["tipo"], u["titulo"], u["link"]) for u in m["usos"])
            for m in banco.consultar()}  # fmt: skip
    completo = (tipo, "TUDO", "https://youtu.be/COMPLETO001")
    assert usos == {("ep 1", 100): sorted([completo, ("top10", "TOP", "")]), ("ep 1", 300): [], ("ep 2", 100): [completo],
                    ("Live crua", 5): [completo]}  # fmt: skip
    # saiu do video na revisao: o uso sai do banco
    gravar(pasta / "melhores.json", {"videos": [{"id": "completo", "titulo": "TUDO", "momentos": [{"id": "b"}]}]})
    banco.guardar_projeto(pasta)
    assert sum(len(m["usos"]) for m in banco.consultar()) == 1


def test_retrospectiva_do_jeito_antigo(trabalho):
    live(trabalho, "ep 1", melhores=[momento(100, 160, 9)])
    pasta = trabalho / "shorts" / "Retro antiga"
    gravar(pasta / "projeto.json", {"tipo": "compilacao", "fontes": ["ep 1"]})
    gravar(
        pasta / "compilacao.json", {"titulo": "MELHORES", "clipes": [{"projeto": "ep 1", "inicio": 98, "fim": 161.5}]}
    )
    banco.guardar_projeto(pasta)
    assert banco.consultar()[0]["usos"] == []  # escolhida, mas o video ainda nao foi feito
    gravar(pasta / "episodio" / "episodio.json", {"arquivo": "MELHORES.mp4", "gerado_em": "2025-12-30T10:00:00"})
    banco.guardar_projeto(pasta)
    assert [(u["tipo"], u["titulo"], u["quando"][:4]) for u in banco.consultar()[0]["usos"]] == [
        ("retrospectiva", "MELHORES", "2025")]  # fmt: skip


def test_registrar_uso_a_mao(trabalho):
    pasta = live(trabalho, v2=[momento(100, 140, 9)])
    assert banco.registrar_uso(
        pasta, 100, 140, "short", "fora do Studio/x.mp4", "T"
    )  # a live ainda nao estava no banco
    assert banco.registrar_uso(
        pasta.name, 100, 140, "short", "fora do Studio/x.mp4", link="https://youtu.be/ABCDEFGHIJK"
    )
    assert banco.registrar_uso("nao existe", 1, 2, "short", "x") is False
    with pytest.raises(ValueError):
        banco.registrar_uso(pasta, 1, 2, "filme", "x")
    banco.guardar_projeto(pasta)
    banco.refazer(avisar=lambda _t: None)
    assert [(u["titulo"], u["link"]) for u in banco.consultar()[0]["usos"]] == [("T", "https://youtu.be/ABCDEFGHIJK")]
    # o link anotado a mao num Short que o Studio ja conhecia fica, mesmo lendo o projeto de novo
    gravar(pasta / "cortes.json", {"cortes": [{"inicio": 100, "fim": 140, "titulo": "corte"}]})
    gravar(pasta / "prontos" / "publicacao.json", {"shorts": [{"n": 1, "arquivo": "01.mp4"}]})
    banco.guardar_projeto(pasta)
    assert banco.registrar_uso(pasta, 100, 140, "short", f"{pasta.name}/01.mp4", link="https://youtu.be/KJIHGFEDCBA")
    banco.guardar_projeto(pasta)
    assert {u["video"]: u["link"] for u in banco.consultar()[0]["usos"]} == {
        "fora do Studio/x.mp4": "https://youtu.be/ABCDEFGHIJK",
        f"{pasta.name}/01.mp4": "https://youtu.be/KJIHGFEDCBA",
    }


# ------------------------------------------------------------------ apagar, refazer e o que da errado
def test_apagar_e_refazer(trabalho):
    live(trabalho, "a", v2=[momento(100, 140, 9)], jogo="Hytale", data="2026-01-05")
    saiu = live(trabalho, "b", v2=[momento(100, 140, 8)], jogo="hytale!", data="2026-02-05")
    linhas = []
    r = banco.refazer(avisar=linhas.append)
    assert (r["lives"], r["horas"], r["momentos"], r["aviso"]) == (2, 2.0, 2, "") and linhas[0] == "[1/2] a"
    assert r["por_jogo"] == [{"jogo": "Hytale", "lives": 2, "horas": 2.0, "momentos": 2}]
    assert r["por_mes"] == [{"mes": "2026-01", "lives": 1, "horas": 1.0, "momentos": 1},
                            {"mes": "2026-02", "lives": 1, "horas": 1.0, "momentos": 1}]  # fmt: skip
    with closing(sqlite3.connect(banco.arquivo())) as con, con:
        con.execute("INSERT INTO desempenho (codigo, dia, views) VALUES ('ABCDEFGHIJK', '2026-12-22', 1000)")
    import shutil

    shutil.rmtree(saiu)  # limpou o projeto depois de postar: o que foi achado nele continua no banco
    assert banco.refazer(avisar=lambda _t: None)["momentos"] == 2 and no_banco("desempenho") == 1
    banco.arquivo().unlink()  # apagou o banco: a proxima consulta le os projetos que existem
    assert [m["projeto"] for m in banco.consultar()] == ["a"]
    assert banco.resumo()["lives"] == 1


def test_banco_estragado_vira_outro_e_se_refaz(trabalho):
    a = live(trabalho, "a", v2=[momento(100, 140, 9)])
    live(trabalho, "b", v2=[momento(100, 140, 8)])
    banco.refazer(avisar=lambda _t: None)
    banco.arquivo().write_bytes(b"isto nao e um banco" * 500)
    assert banco.guardar_projeto(a) is True  # a analise segue e o arquivo ruim fica guardado
    assert (trabalho / "momentos.estragado.db").read_bytes().startswith(b"isto nao e")
    assert [m["projeto"] for m in banco.consultar()] == ["a", "b"]  # e a consulta le tudo de novo


def test_banco_travado_nao_para_a_analise(trabalho, monkeypatch):
    from nucleo import registro

    pasta = live(trabalho, v2=[momento(100, 140, 9)])
    for nome in "bcdef":
        live(trabalho, nome)
    banco.guardar_projeto(pasta)
    monkeypatch.setattr(banco, "ESPERA", 0.05)
    antes = registro.ARQ_LOG.stat().st_size if registro.ARQ_LOG.exists() else 0
    with closing(sqlite3.connect(banco.arquivo(), isolation_level=None)) as outro:
        outro.execute("BEGIN EXCLUSIVE")
        assert banco.guardar_projeto(pasta) is False
        assert banco.consultar() == [] and "banco de momentos" in banco.resumo()["aviso"]
        linhas = []
        banco.refazer(avisar=linhas.append)
        assert len([x for x in linhas if x.startswith("[")]) == banco.DESISTIR + 1  # nao espera por todos os projetos
        outro.execute("ROLLBACK")
    assert "database is locked" in registro.ARQ_LOG.read_text(encoding="utf-8")[antes:]
    assert banco.resumo()["lives"] == 6  # soltou: a proxima consulta completa o que faltou


def test_banco_de_uma_versao_mais_nova_fica_como_esta(trabalho):
    pasta = live(trabalho, v2=[momento(100, 140, 9)])
    banco.guardar_projeto(pasta)
    with closing(sqlite3.connect(banco.arquivo())) as con:
        con.execute("PRAGMA user_version = 99")
    antes = banco.arquivo().read_bytes()
    assert banco.guardar_projeto(pasta) is False and banco.consultar() == []
    assert banco.arquivo().read_bytes() == antes and not (trabalho / "momentos.estragado.db").exists()


def test_banco_antigo_ganha_os_passos_que_faltam(trabalho, monkeypatch):
    """Versao nova do Studio com uma tabela a mais: o banco do dono e atualizado sem perder nada."""
    pasta = live(trabalho, v2=[momento(100, 140, 9)])
    banco.guardar_projeto(pasta)
    monkeypatch.setattr(banco, "PASSOS", (*banco.PASSOS, "ALTER TABLE lives ADD COLUMN nova TEXT"))
    assert len(banco.consultar()) == 1
    with closing(sqlite3.connect(banco.arquivo())) as con:
        assert con.execute("SELECT nova FROM lives").fetchall() == [(None,)]
        assert con.execute("PRAGMA user_version").fetchone()[0] == len(banco.PASSOS)


def test_varios_ao_mesmo_tempo(trabalho):
    """A serie marca 2 episodios ao mesmo tempo, e a tela pode estar consultando."""
    pastas = [live(trabalho, f"live {k}", v2=[momento(100, 140, 9), momento(300, 340, 7)]) for k in range(6)]
    with ThreadPoolExecutor(6) as linhas:
        assert all(linhas.map(banco.guardar_projeto, pastas * 4))
    assert (no_banco("lives"), no_banco("momentos")) == (6, 12)


# ------------------------------------------------------------------ quem alimenta o banco
def test_marcar_os_momentos_ja_guarda_no_banco(trabalho, monkeypatch):
    from amostra_playlist import gravar_transcricao, palavras_do_episodio

    from autoedit import momentos_v2 as mv

    pasta = live(trabalho, "ep")
    gravar_transcricao(pasta, trabalho / "videos" / "ep.mp4", palavras_do_episodio(300), 300)
    monkeypatch.setattr(mv, "volumes", lambda *_a: [0.1] * 3000)
    resposta = {"momentos": [{"inicio_setup": "00:01:00", "pico": "00:01:20", "fim_reacao": "00:01:30", "nota": 9,
                              "tipo": "fail", "clima": "engracado", "titulo": "do claude", "por_que": "x"}]}  # fmt: skip
    mv.marcar(pasta, trabalho / "videos" / "ep.mp4", 300, {"ep": 1}, pedir=lambda *_a: resposta, cfg={})
    with closing(sqlite3.connect(banco.arquivo())) as con:  # direto no arquivo: a consulta leria o projeto sozinha
        assert con.execute("SELECT titulo FROM momentos").fetchall() == [("do claude",)]


def test_preparar_a_fonte_ja_guarda_no_banco(trabalho, monkeypatch):
    from autoedit import eventos
    from videos_longos import preparar_fontes

    monkeypatch.setattr(eventos, "detectar", lambda *_a: None)
    pasta = live(trabalho, "ep", melhores=[momento(100, 160, 9, titulo="do preparo")])
    monkeypatch.setattr(preparar_fontes, "transcrever_se_falta", lambda *_a: None)
    monkeypatch.setattr(preparar_fontes, "melhores_se_falta", lambda *_a: "")
    assert preparar_fontes.preparar_uma(pasta, trabalho / "videos" / "ep.mp4") == []
    with closing(sqlite3.connect(banco.arquivo())) as con:
        assert con.execute("SELECT titulo FROM momentos").fetchall() == [("do preparo",)]


def test_linha_de_comando(trabalho, monkeypatch, capsys):
    live(trabalho, "a", v2=[momento(100, 140, 9)], jogo="Hytale", data="2026-01-05")
    live(trabalho, "b")
    monkeypatch.setattr(sys, "argv", ["banco_momentos", "--refazer"])
    banco.main()
    texto = capsys.readouterr().out
    assert "2 live(s) · 2 h · 1 momento(s)" in texto and "Hytale: 1 live(s), 1 momento(s)" in texto
    assert "2026-01: 1 live(s)" in texto and "1 live(s) ainda sem momentos" in texto
    monkeypatch.setattr(sys, "argv", ["banco_momentos"])
    with pytest.raises(SystemExit):
        banco.main()
