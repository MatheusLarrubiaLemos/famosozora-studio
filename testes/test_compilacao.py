# Testes da RETROSPECTIVA (Fase 5, sem tela): fontes (serie, periodo, numero no nome do arquivo), escolha dos clipes
# pelas notas (cota minima por live, teto), pedido/resposta do Claude, mexer na lista (tirar, mover, trocar por
# sobra), silencios de dentro do clipe, capitulos e, com -m lento, o video gerado de lives de tamanhos diferentes.
import json
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest

from nucleo import comum
from nucleo.comum import gravar_json
from videos_longos import compilacao as comp
from videos_longos import gerar_compilacao as gc
from videos_longos import preparar_fontes as pf


@pytest.fixture(autouse=True)
def _sem_sobras():
    """A pasta de trabalho dos testes e a mesma para todos: apaga os projetos que cada teste criou (os testes das
    telas contam os projetos da lista)."""
    import shutil

    pasta = comum.PASTA_SHORTS
    antes = {p.name for p in pasta.iterdir()} if pasta.is_dir() else set()
    yield
    for p in pasta.iterdir() if pasta.is_dir() else []:
        if p.name not in antes:
            shutil.rmtree(p, ignore_errors=True)


def _live(nome: str, momentos: list, serie: str = "", ep=None, duracao: float = 3600.0, video: str = "",
          data: str = "") -> Path:  # fmt: skip
    pasta = comum.PASTA_SHORTS / nome
    (pasta / "analise").mkdir(parents=True, exist_ok=True)
    projeto = {"video": video or str(pasta / f"{nome}.mp4"), "duracao": duracao}
    if serie:
        projeto["serie"] = {"nome": serie, "episodio": ep}
    if data:
        projeto["data"] = data
    gravar_json(pasta / "projeto.json", projeto)
    gravar_json(pasta / "analise" / "melhores.json", {"momentos": [
        {"inicio": a, "fim": b, "nota": n, "titulo": t} for a, b, n, t in momentos]})  # fmt: skip
    return pasta


def test_numero_e_data_do_nome():
    assert comp.numero_do_nome("GTA SA #12 - a fuga") == 12
    assert comp.numero_do_nome("gta sa ep 7") == 7
    assert comp.numero_do_nome("Episódio 3 do zero") == 3
    assert comp.numero_do_nome("Minecraft parte 21") == 21
    assert comp.numero_do_nome("live sem numero") is None
    assert comp.data_do_nome("live 2025-03-14 noite") == "2025-03-14"
    assert comp.data_do_nome("live 14-03-2025") == "2025-03-14"
    assert comp.data_do_nome("live 31-02-2025") == ""


def test_serie_em_ordem_e_periodo():
    _live("SerieA ep3", [(10, 60, 8, "c")], serie="Serie A", ep=3, data="2025-01-20")
    _live("SerieA ep1", [(10, 60, 8, "a")], serie="Serie A", ep=1, data="2025-01-05")
    _live("SerieA ep2", [(10, 60, 8, "b")], serie="serie a", ep=2, data="2025-01-12")
    _live("Outra 1", [(10, 60, 8, "x")], serie="Outra", ep=1, data="2025-02-01")
    assert [f["ep"] for f in comp.da_serie("Serie A")] == [1, 2, 3]
    assert "Serie A" in comp.series_existentes()
    nomes = [f["nome"] for f in comp.do_periodo("2025-01-06", "2025-01-31")]
    assert nomes == ["SerieA ep2", "SerieA ep3"]


def test_criar_e_fontes_sem_numero_viram_a_posicao():
    a = _live("Sem num A", [(0, 40, 9, "a")])
    b = _live("Sem num B", [(0, 40, 9, "b")])
    pasta = comp.criar("Retro teste", [a, b], 20)
    assert comp.e_compilacao(pasta)
    assert comp.alvo_do_projeto(pasta) == 1200.0
    fontes = comp.fontes_do_projeto(pasta)
    assert [f["nome"] for f in fontes] == ["Sem num A", "Sem num B"]
    assert [f["ep"] for f in fontes] == [1, 2]
    assert all(f["tipo"] != comp.TIPO for f in comp.todas_as_lives())  # a compilacao nao vira fonte
    assert comp.criar("Retro teste", [a], 20).name == "Retro teste (2)"  # nunca escreve por cima


def _momentos_fake(n_fontes: int, por_fonte: int, dur: float = 60.0, nota_da_fonte=None) -> list:
    lista = []
    for f in range(n_fontes):
        for k in range(por_fonte):
            nota = nota_da_fonte(f, k) if nota_da_fonte else 9 - k
            lista.append({"projeto": f"L{f}", "video": f"L{f}.mp4", "inicio": k * 100.0, "fim": k * 100.0 + dur,
                          "nota": float(nota), "titulo": f"m{f}.{k}", "ep": f + 1, "ordem": f})  # fmt: skip
    for k, m in enumerate(lista, 1):
        m["id"] = f"M{k}"
    return lista


def test_pelas_notas_tem_cota_e_teto():
    # a live 0 tem notas muito mais altas: sem cota/teto ela tomaria o video inteiro
    lista = _momentos_fake(4, 10, nota_da_fonte=lambda f, k: 10 if f == 0 else 3)
    clipes, sobras = comp.escolher_pelas_notas(lista, alvo=600)
    fontes = {c["projeto"] for c in clipes}
    assert fontes == {"L0", "L1", "L2", "L3"}  # todas aparecem (cota minima)
    da_0 = sum(c["fim"] - c["inicio"] for c in clipes if c["projeto"] == "L0")
    assert da_0 <= 600 * comp.TETO_POR_FONTE + 1e-6
    assert 600 * 0.6 <= comp.duracao(clipes) <= 600 * 1.1
    assert [(c["ordem"], c["inicio"]) for c in clipes] == sorted((c["ordem"], c["inicio"]) for c in clipes)
    assert not {c["id"] for c in clipes} & {s["id"] for s in sobras}
    assert [s["nota"] for s in sobras] == sorted((s["nota"] for s in sobras), reverse=True)


def test_cota_pega_o_melhor_que_cabe():
    lista = _momentos_fake(3, 3)
    for m in lista:
        if m["projeto"] == "L2" and m["nota"] == 9:
            m["fim"] = m["inicio"] + 500  # o melhor da L2 e grande demais para o video
    clipes, _ = comp.escolher_pelas_notas(lista, alvo=200)
    assert "L2" in {c["projeto"] for c in clipes}


def test_pelas_notas_nao_pega_momentos_sobrepostos():
    lista = [{"id": "M1", "projeto": "L", "video": "v", "inicio": 0.0, "fim": 60.0, "nota": 9.0, "titulo": "",
              "ep": 1, "ordem": 0},
             {"id": "M2", "projeto": "L", "video": "v", "inicio": 30.0, "fim": 90.0, "nota": 8.0, "titulo": "",
              "ep": 1, "ordem": 0}]  # fmt: skip
    clipes, sobras = comp.escolher_pelas_notas(lista, alvo=600)
    assert [c["id"] for c in clipes] == ["M1"]
    assert sobras == []  # a que se sobrepoe nem vira sobra


def test_momentos_tem_folga_e_ids(tmp_path):
    a = _live("Folga A", [(100, 160, 8, "x"), (10, 50, 6, "y")], duracao=161)
    lista = comp.momentos([comp.info_fonte(a)])
    assert [m["id"] for m in lista] == ["M1", "M2"]
    assert lista[0]["inicio"] == 10 - comp.FOLGA_ANTES
    assert lista[1]["fim"] == 161  # a folga nao passa do fim da live


def test_lista_resumida_corta_as_notas_baixas():
    lista = _momentos_fake(2, 20)
    inteira = comp.lista_resumida(lista)
    assert inteira.count("\n") == 39 and "nota 9" in inteira and "Ep 2" in inteira
    curta = comp.lista_resumida(lista, limite=len(inteira) // 2)
    assert len(curta) <= len(inteira) // 2
    assert "nota 9" in curta and "nota -10" not in curta


def test_resposta_do_claude():
    lista = _momentos_fake(3, 5)
    validar = comp.validador(lista, alvo=300)
    assert validar({"momentos": ["M99"], "titulo": "x"})
    assert validar({"momentos": ["M1"], "titulo": "x"})  # 1 min de 5: curto demais
    ok = {"momentos": ["M11", "M1", "M6", "M2", "M7"], "titulo": "Retrospectiva", "descricao": "d",
          "tags": ["a", "b"], "capitulos": [{"a_partir_de": "M6", "titulo": "Meio"}]}  # fmt: skip
    assert validar(ok) == []
    assert validar({**ok, "capitulos": [{"a_partir_de": "M3", "titulo": "x"}]})
    r = comp.da_resposta(ok, lista)
    assert [c["id"] for c in r["clipes"]] == ["M1", "M2", "M6", "M7", "M11"]  # ordem das lives
    assert r["clipes"][0]["capitulo"] == "Ep 1"  # o 1o sempre comeca um capitulo
    assert r["clipes"][2]["capitulo"] == "Meio"
    assert {s["id"] for s in r["sobras"]}.isdisjoint({c["id"] for c in r["clipes"]})


def test_escolher_grava_compilacao_json_com_e_sem_claude():
    a = _live("Esc A", [(0, 60, 9, "a1"), (200, 260, 5, "a2")], ep=1)
    b = _live("Esc B", [(0, 60, 7, "b1"), (300, 400, 8, "b2")], ep=2)
    pasta = comp.criar("Retro escolher", [a, b], 3)
    dados = comp.escolher(pasta, usar_claude=False)
    assert dados["origem"] == "notas" and dados["clipes"]
    assert set(dados["clipes"][0]) == set(comp.CAMPOS_CLIPE)
    assert dados["clipes"][0]["capitulo"].startswith("Ep 1")
    assert comp.ler(pasta)["clipes"] == dados["clipes"]

    def pedir(texto, validar):
        assert "M1 | Ep 1" in texto
        resposta = {"momentos": ["M4", "M1"], "titulo": "As melhores", "descricao": "d", "tags": "x, y",
                    "capitulos": [{"a_partir_de": "M1", "titulo": "Começo"}, {"a_partir_de": "M4", "titulo": "Fim"}]}  # fmt: skip
        assert validar(resposta) == []
        return resposta

    dados = comp.escolher(pasta, pedir=pedir)
    assert dados["origem"] == "claude" and dados["titulo"] == "As melhores" and dados["tags"] == ["x", "y"]
    assert [c["titulo"] for c in dados["clipes"]] == ["a1", "b2"]
    assert [c["capitulo"] for c in dados["clipes"]] == ["Começo", "Fim"]
    avisos = []
    dados = comp.escolher(pasta, pedir=lambda t, v: (_ for _ in ()).throw(RuntimeError("caiu")), avisar=avisos.append)
    assert dados["origem"] == "notas" and any("caiu" in a for a in avisos)


def test_mexer_na_lista():
    dados = {"clipes": [{"projeto": "A", "inicio": 0.0, "fim": 10.0, "nota": 9, "capitulo": "Cap 1"},
                        {"projeto": "A", "inicio": 20.0, "fim": 30.0, "nota": 8, "capitulo": ""},
                        {"projeto": "B", "inicio": 0.0, "fim": 10.0, "nota": 7, "capitulo": "Cap 2"}],
             "sobras": [{"projeto": "B", "inicio": 50.0, "fim": 60.0, "nota": 6, "capitulo": ""}]}  # fmt: skip
    d = comp.tirar(dados, 0)
    assert len(d["clipes"]) == 2 and d["clipes"][0]["capitulo"] == "Cap 1"  # o capitulo passa para o proximo
    assert d["sobras"][0]["nota"] == 9 and d["sobras"][0]["capitulo"] == ""
    d = comp.mover(dados, 2, 0)
    assert [c["projeto"] for c in d["clipes"]] == ["B", "A", "A"]
    d = comp.ajustar(dados, 1, -2, +2, duracao_live=31)
    assert (d["clipes"][1]["inicio"], d["clipes"][1]["fim"]) == (18.0, 31)
    assert comp.ajustar(dados, 0, +9, 0)["clipes"][0]["inicio"] == 0.0  # ficaria com 1 s: nao mexe
    d = comp.trocar_por_sobra(dados, 2, 0)
    assert d["clipes"][2]["inicio"] == 50.0 and d["clipes"][2]["capitulo"] == "Cap 2"
    assert d["sobras"][0]["inicio"] == 0.0 and d["sobras"][0]["capitulo"] == ""
    assert dados["clipes"][0]["capitulo"] == "Cap 1"  # o original nao muda


def test_sugerir_lista_dos_baixados(tmp_path):
    for nome in ("GTA SA #10.mp4", "GTA SA #2 2024-05-01.mp4", "sem numero.mkv", "nota.txt"):
        (tmp_path / nome).write_bytes(b"")
    videos = pf.videos_da_pasta(tmp_path)
    assert len(videos) == 3
    lista = pf.sugerir_lista(videos, "GTA SA")
    assert [e["ep"] for e in lista] == [2, 10, None]
    assert lista[0]["data"] == "2024-05-01" and lista[0]["serie"] == "GTA SA"


def test_anotar_fonte_baixada(tmp_path):
    video = tmp_path / "Hytale #4.mp4"
    video.write_bytes(b"x")
    pasta, erro = pf.pasta_da_fonte(video)
    assert not erro
    pf.anotar_fonte(pasta, {"video": str(video), "serie": "Hytale", "ep": 4, "data": "2025-06-01"})
    projeto = json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))
    assert projeto["fonte_baixada"] is True and projeto["serie"] == {"nome": "Hytale", "episodio": 4}
    f = comp.info_fonte(pasta)
    assert f["ep"] == 4 and f["data"] == "2025-06-01" and f["video_existe"] and not f["tem_melhores"]
    outro = tmp_path / "outra" / "Hytale #4.mp4"
    outro.parent.mkdir()
    outro.write_bytes(b"y")
    assert pf.pasta_da_fonte(outro)[1]  # mesmo nome, outro video: erro claro


def test_formato_do_video_final():
    assert gc.formato([]) == (1920, 1080, Fraction(30))
    larg, alt, fps = gc.formato(
        [(1280, 720, Fraction(30), 600), (1920, 1080, Fraction(60), 100), (640, 360, Fraction(30), 50)]
    )
    assert (larg, alt, fps) == (1920, 1080, Fraction(30))  # a maior altura; o FPS que tem mais tempo de clipe
    assert gc.formato([(3840, 2160, Fraction(120), 10)]) == (1920, 1080, Fraction(60))


def test_pedacos_e_plano_com_silencios():
    assert gc.pedacos(0, 10, [(2, 4), (4.2, 4.5), (9.8, 12)]) == [(0, 2), (4.5, 9.8)]

    class Falsos:
        def cortes(self, pasta, a, b):
            return [(a + 2, a + 4)]

    clipes = [{"projeto": "A", "video": "a.mp4", "inicio": 10.0, "fim": 20.0, "capitulo": "x"},
              {"projeto": "B", "video": "b.mp4", "inicio": 0.0, "fim": 5.0, "capitulo": ""}]  # fmt: skip
    lista, inicios = gc.plano(clipes, {"A": Path("A"), "B": Path("B")}, Fraction(30), Falsos(), 0.5)
    assert [(p["ini"], p["n"]) for p in lista] == [(10.0, 60), (14.0, 180), (0.0, 60), (4.0, 30)]
    assert [(p["fade_in"], p["fade_out"]) for p in lista] == [(0, 0), (0, 0.5), (0.5, 0), (0, 0.5)]
    assert inicios == [0.0, 8.0]


def test_silencios_pelas_palavras_e_pela_analise():
    pasta = _live("Silencio A", [(0, 60, 9, "a")], duracao=100)
    gravar_json(pasta / "transcricao.json", {"segmentos": [{"palavras": [
        {"i": 0.0, "f": 1.0, "p": "a"}, {"i": 20.0, "f": 21.0, "p": "b"}]}]})  # fmt: skip
    cortes = gc.Silencios().cortes(pasta, 0.0, 30.0)
    assert cortes and all(0 < x < y <= 30 for x, y in cortes)  # a pausa longa de 1 s a 20 s sai (com folga)
    assert gc.pedacos(0.0, 30.0, cortes)[0][0] == 0.0


def test_capitulos_com_as_regras_do_youtube():
    clipes = [{"capitulo": "A"}, {"capitulo": "B"}, {"capitulo": ""}, {"capitulo": "C"}, {"capitulo": "D"}]
    caps, avisos = gc.capitulos(clipes, [3.0, 5.0, 30.0, 60.0, 95.0], total=100.0)
    assert [c[:2] for c in caps] == [(0.0, "A"), (60.0, "C")]
    assert len(avisos) == 3  # B perto do A, D perto do fim, menos de 3 capitulos
    assert comp.assinatura({"clipes": [{"projeto": "a", "inicio": 1, "fim": 2}]}) != comp.assinatura({"clipes": []})


# ------------------------------------------------------------------ de ponta a ponta (ffmpeg de verdade)
def _probe(arq: Path, *args) -> str:
    return subprocess.run(["ffprobe", "-v", "error", *args, str(arq)], capture_output=True, text=True).stdout.strip()


@pytest.mark.lento
def test_gera_retrospectiva_de_lives_de_tamanhos_diferentes(monkeypatch):
    from amostra_autoedit import gerar as gerar_amostra

    monkeypatch.setattr(gc.outro_mod, "achar_outro", lambda: None)  # sem outro (a pasta de teste nao tem)
    pequena = gerar_amostra(comum.PASTA_SHORTS / "_videos" / "pequena.mp4", escala=0.2, largura=640, altura=360)
    grande = gerar_amostra(comum.PASTA_SHORTS / "_videos" / "grande.mp4", escala=0.2, largura=1280, altura=720)
    a = _live("Gerar A", [(0, 5, 9, "a")], ep=1, duracao=pequena["duracao"], video=str(pequena["video"]))
    b = _live("Gerar B", [(0, 5, 9, "b")], ep=2, duracao=grande["duracao"], video=str(grande["video"]))
    pasta = comp.criar("Retro gerar", [a, b], 1)
    comp.gravar(pasta, {"versao": 1, "alvo": 60, "titulo": "Retro de teste", "descricao": "d", "tags": ["t"],
                        "sobras": [], "clipes": [
                            {"projeto": "Gerar A", "video": str(pequena["video"]), "inicio": 0.0, "fim": 12.0,
                             "nota": 9, "titulo": "a", "ep": 1, "capitulo": "Começo"},
                            {"projeto": "Gerar B", "video": str(grande["video"]), "inicio": 0.0, "fim": 5.0,
                             "nota": 8, "titulo": "b", "ep": 2, "capitulo": "Meio"},
                            {"projeto": "Gerar B", "video": str(grande["video"]), "inicio": 28.0, "fim": 36.0,
                             "nota": 8, "titulo": "c", "ep": 2, "capitulo": ""}]})  # fmt: skip
    saida = gc.gerar(pasta)
    assert saida.exists() and saida.parent == pasta / "episodio"
    assert (
        _probe(saida, "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0") == "1280,720"
    )
    dur = float(_probe(saida, "-show_entries", "format=duration", "-of", "default=nw=1:nk=1"))
    assert 24.5 <= dur <= 25.8  # 12 + 5 + 8 s (sem transcricao nem analise: nada sai de dentro dos clipes)
    caps = json.loads(_probe(saida, "-show_chapters", "-of", "json"))["chapters"]
    assert [c["tags"]["title"] for c in caps] == ["Começo", "Meio"]
    ep = json.loads((pasta / "episodio" / "episodio.json").read_text(encoding="utf-8"))
    assert ep["compilacao"] is True and ep["assinatura"] == comp.assinatura(comp.ler(pasta))
    assert not (pasta / "episodio" / "_temp").exists()
    assert (pasta / "episodio" / "textos_episodio.txt").read_text(encoding="utf-8").count("Retro de teste")


def test_preparar_fontes_em_lote_segue_depois_de_um_erro(tmp_path, monkeypatch):
    import sys

    bom, ruim = tmp_path / "Lote #1.mp4", tmp_path / "Lote #2.mp4"
    bom.write_bytes(b"x")
    ruim.write_bytes(b"x")
    feitos = []

    def preparar_uma(pasta, video):
        if video == ruim:
            raise RuntimeError("Whisper caiu")
        feitos.append(pasta.name)
        return ["sem o Claude"]

    monkeypatch.setattr(pf, "preparar_uma", preparar_uma)
    saiu = []
    monkeypatch.setattr(pf, "pausar_e_sair", lambda codigo=0: saiu.append(codigo))
    lista = tmp_path / "lista.json"
    gravar_json(lista, [{"video": str(ruim), "serie": "Lote", "ep": 2}, {"video": str(bom), "serie": "Lote", "ep": 1}])
    monkeypatch.setattr(sys, "argv", ["preparar_fontes", str(lista)])
    pf.main()
    assert feitos == ["Lote #1"] and saiu == [1]
    assert comp.info_fonte(comum.PASTA_SHORTS / "Lote #2")["ep"] == 2  # anotado mesmo com o erro depois


def test_lista_de_projetos_mostra_as_etapas_da_retrospectiva_e_esconde_as_fontes_baixadas():
    """Fase 6: a retrospectiva segue montar -> revisar/gerar -> publicar (sem transcrever); mexer na lista depois de
    gerar pede para gerar de novo; a live baixada so serve de fonte."""
    from nucleo.projetos import info_projeto

    a = _live("Etapas A", [(10, 70, 9, "a")], ep=1)
    b = _live("Etapas B", [(10, 70, 8, "b")], ep=2)
    pasta = comp.criar("Retro etapas", [a, b], 5)
    i = info_projeto(pasta)
    assert i["tipo"] == "compilacao" and i["proximo"] == "pronto" and i["proximo_longo"] == "retro_montar"
    assert [c for c, _, feito in i["etapas_longo"] if feito] == []

    comp.escolher(pasta, usar_claude=False)
    i = info_projeto(pasta)
    assert i["proximo_longo"] == "retro_revisar" and i["numeros_longo"]["clipes"] == 2

    dados = comp.ler(pasta)
    (pasta / "episodio").mkdir()
    (pasta / "episodio" / "Retro.mp4").write_bytes(b"x")
    gravar_json(pasta / "episodio" / "episodio.json",
                {"arquivo": "Retro.mp4", "compilacao": True, "assinatura": comp.assinatura(dados)})  # fmt: skip
    i = info_projeto(pasta)
    assert i["proximo_longo"] == "publicar" and [c for c, _, f in i["etapas_longo"] if f] == ["montada", "gerada"]

    comp.gravar(pasta, comp.tirar(dados, 0))  # mexeu na lista depois de gerar
    i = info_projeto(pasta)
    assert i["proximo_longo"] == "retro_revisar" and "gere de novo" in i["passo_longo"]

    baixada = _live("Baixada #3", [(0, 30, 7, "c")])
    projeto = json.loads((baixada / "projeto.json").read_text(encoding="utf-8"))
    gravar_json(baixada / "projeto.json", {**projeto, "fonte_baixada": True})
    (baixada / "transcricao.json").write_text("{}", encoding="utf-8")
    i = info_projeto(baixada)
    assert i["fonte_baixada"] and i["proximo"] == "pronto"


def test_miniatura_de_um_momento_tem_arquivo_proprio(tmp_path):
    from nucleo import miniatura

    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    todo = miniatura._arq_miniatura_video(video, 160, 90)
    assert todo != miniatura._arq_miniatura_video(video, 160, 90, 12.0)
    assert miniatura._arq_miniatura_video(video, 160, 90, 12.0) != miniatura._arq_miniatura_video(video, 160, 90, 40)


def test_preparar_da_compilacao_prepara_so_o_que_falta_e_anota_os_baixados(tmp_path, monkeypatch):
    """Fase 6 ("--preparar"): a live pronta nao e mexida; o video baixado vira projeto leve (com o numero escolhido
    na tela, mesmo se ja foi preparado antes); a que da erro fica de fora e as outras seguem."""
    pronta = _live("Prep pronta", [(0, 30, 9, "a")], ep=1)
    normal = comum.PASTA_SHORTS / "Prep normal"  # live normal do Studio, sem os melhores momentos
    normal.mkdir(parents=True)
    gravar_json(normal / "projeto.json", {"video": str(tmp_path / "normal.mp4")})
    baixado = tmp_path / "Prep baixada #7.mp4"
    baixado.write_bytes(b"x")
    pasta = comp.criar("Retro prep", [pronta, normal, comum.PASTA_SHORTS / "Prep baixada #7"], 10)
    gravar_json(pasta / pf.ARQ_BAIXADOS, [{"video": str(baixado), "serie": "Prep", "ep": 3}])

    feitos = []

    def preparar_uma(p, video):
        if p.name == "Prep normal":
            raise RuntimeError("sem o video")
        feitos.append((p.name, Path(video).name))
        return []

    monkeypatch.setattr(pf, "preparar_uma", preparar_uma)
    assert pf.preparar_da_compilacao(pasta) == ["Prep normal"]
    assert feitos == [("Prep baixada #7", "Prep baixada #7.mp4")]
    info = comp.info_fonte(comum.PASTA_SHORTS / "Prep baixada #7")
    assert info["ep"] == 3 and info["serie"] == "Prep"
    assert json.loads((comum.PASTA_SHORTS / "Prep baixada #7" / "projeto.json").read_text("utf-8"))["fonte_baixada"]

    # ja preparada antes: o numero trocado na tela vale do mesmo jeito
    (comum.PASTA_SHORTS / "Prep baixada #7" / "analise").mkdir()
    gravar_json(comum.PASTA_SHORTS / "Prep baixada #7" / "analise" / "melhores.json", {"momentos": []})
    gravar_json(pasta / pf.ARQ_BAIXADOS, [{"video": str(baixado), "serie": "Prep", "ep": 5}])
    feitos.clear()
    pf.preparar_da_compilacao(pasta)
    assert ("Prep baixada #7", "Prep baixada #7.mp4") not in feitos
    assert comp.info_fonte(comum.PASTA_SHORTS / "Prep baixada #7")["ep"] == 5


def test_video_baixado_que_ja_e_uma_live_do_studio_continua_nos_shorts(tmp_path):
    video = tmp_path / "Live normal.mp4"
    video.write_bytes(b"x")
    pasta = comum.PASTA_SHORTS / "Live normal"
    pasta.mkdir(parents=True)
    gravar_json(pasta / "projeto.json", {"video": str(video.resolve()), "duracao": 10})
    pf.anotar_fonte(pasta, {"video": str(video), "serie": "S", "ep": 2})
    assert not json.loads((pasta / "projeto.json").read_text("utf-8")).get("fonte_baixada")
