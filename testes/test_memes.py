# Testes dos MEMES do dono (nucleo/memes.py): o que a pasta aceita, qual arquivo entra, em que lugar da tela e em que instante. Os
# testes "lento" usam o ffmpeg de verdade: nomes estranhos, transparencia, arquivo comprido, estragado ou que pisca, e o video inteiro
# no nivel mais doido (nunca mais de 3 claroes por segundo).
import json
import os
import random
import shutil
import subprocess

import pytest

from nucleo import memes
from nucleo.comum import ler_json
from videos_longos import imagem_melhores as im

FICHA = {
    "dura": 1.5,
    "som": False,
    "largura": 300,
    "altura": 200,
    "alfa": False,
    "arquivo": "x.gif",
    "nome": "risada/x.gif",
}
ESTRANHOS = ["virgula, e ponto; 1.gif", "100% real.gif", "%03d.gif", "#hashtag.gif", "ação não é só isso.gif", "it's meme.gif",
             "[colchete] 'a':b=c.gif", "-comeca com traco.gif", "😂 rindo.gif"]  # fmt: skip


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(memes, "PASTA", tmp_path / "memes")
    monkeypatch.setattr(memes, "ARQ_USADOS", tmp_path / "memes_usados.json")
    memes.preparar_pasta()
    return tmp_path / "memes"


@pytest.fixture
def sem_ffmpeg(monkeypatch):
    monkeypatch.setattr(
        memes, "_sondar", lambda arq: {k: FICHA[k] for k in ("dura", "som", "largura", "altura", "alfa")}
    )
    monkeypatch.setattr(memes, "por_que_nao", lambda ficha: "")


def test_a_pasta_vazia_nao_da_nada_e_o_leia_me_do_dono_fica(pasta):
    assert sorted(p.name for p in pasta.iterdir() if p.is_dir()) == sorted(memes.CATEGORIAS)
    (pasta / "LEIA-ME.txt").write_text("meu", encoding="utf-8")
    memes.preparar_pasta()
    assert (pasta / "LEIA-ME.txt").read_text(encoding="utf-8") == "meu"
    assert (
        memes.listar() == ({}, []) and memes.Escolha("p").um("risada") is None and memes.Escolha("p").um("nada") is None
    )


def test_o_menos_usado_primeiro_e_gerar_de_novo_da_o_mesmo(pasta, sem_ffmpeg):
    for nome in ("a.gif", "b.png", "c.webm", "d.txt"):
        (pasta / "risada" / nome).write_bytes(b"x")
    memes.registrar_usados("Outro projeto", ["risada/a.gif"])

    def quatro():
        e = memes.Escolha("Este")
        return [e.um("risada")[0]["nome"] for _ in range(4)]

    primeira = quatro()
    assert primeira == ["risada/b.png", "risada/c.webm", "risada/a.gif", "risada/b.png"]  # so repete quando acabou
    memes.registrar_usados("Este", primeira)
    assert quatro() == primeira
    memes.registrar_usados("Este", ["risada/a.gif"], somar=True)
    assert {u["projeto"]: u["memes"] for u in ler_json(memes.ARQ_USADOS)}["Este"] == [
        "risada/a.gif",
        "risada/b.png",
        "risada/c.webm",
    ]
    memes.ARQ_USADOS.write_text('{"estragado": 1}', encoding="utf-8")
    assert quatro()[0] == "risada/a.gif"


def test_nunca_em_cima_da_camera_da_legenda_nem_dos_cantos():
    r = random.Random(1)
    sem_lugar = 0
    for _ in range(3000):
        ficha = {**FICHA, "largura": r.randint(20, 2000), "altura": r.randint(20, 2000)}
        w, h = r.uniform(0.1, 0.5), r.uniform(0.1, 0.5)
        camera = [r.uniform(0, 1 - w), r.uniform(0, 1 - h), w, h] if r.random() < 0.9 else None
        area = memes.lugar(ficha, camera, 1920, 1080)
        if area is None:
            sem_lugar += 1
            continue
        x, y, mw, mh = area
        assert x >= memes.BEIRA - 0.001 and x + mw <= 1 - memes.BEIRA + 0.001
        assert y >= memes.CIMA - 0.001 and y + mh <= memes.BAIXO + 0.001
        assert x + mw <= 0.31 or x >= 0.69  # o meio da tela (a mira) fica livre
        if camera:
            assert x + mw <= camera[0] or x >= camera[0] + w or y + mh <= camera[1] or y >= camera[1] + h
    assert sem_lugar < 1500
    assert memes.lugar(FICHA, [0, 0, 1, 1], 1920, 1080) is None


def test_espera_a_pausa_e_sem_pausa_entra_mudo():
    p = {"a": 100.0, "dur": 30.0}
    com_som = {**FICHA, "som": True}
    assert im._lugar_do_meme(p, 5.0, com_som, []) == (5.1, True)
    fala = [(104.0, 105.0), (105.1, 106.5)]
    a, som = im._lugar_do_meme(p, 5.0, com_som, fala)
    assert som and a >= 6.5
    sem_parar = [(100 + 0.3 * k, 100.29 + 0.3 * k) for k in range(100)]
    assert im._lugar_do_meme(p, 5.0, com_som, sem_parar) == (5.1, False)
    assert im._lugar_do_meme(p, 29.0, FICHA, []) is None  # nao cabe na peca
    com_zoom = {**p, "fx": [{"a": 4.0, "b": 7.0}]}
    assert im._lugar_do_meme(com_zoom, 5.0, FICHA, [])[0] >= 7.0
    assert im._lugar_do_meme({**p, "fx": [{"a": 4.0, "b": 12.0}]}, 5.0, FICHA, []) is None
    assert im._lugar_do_meme({**p, "textos": [(4.0, 7.0, "impacto", "OI")]}, 5.0, FICHA, [])[0] >= 7.0


# ------------------------------------------------------------------ ffmpeg de verdade
def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def _cor(video, t, x, y, L=640, A=360):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", "-vf",
                        f"scale={L}:{A},crop=8:8:{x}:{y},scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True, check=True)  # fmt: skip
    return tuple(r.stdout[:3])


def _por(ficha, saida, a=1.0):
    """O meme em cima de um video azul de 5 s, com o filtro que o render usa."""
    m = {"a": a, "b": a + ficha["dura"], "area": memes.lugar(ficha, None, 640, 360)}
    _ffmpeg("-f", "lavfi", "-i", "color=c=blue:s=640x360:r=30:d=5", *memes.entrada(ficha), "-filter_complex",
            memes.filtro("0:v", "1:v", "v", m, 640, 360, 30), "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast",
            "-pix_fmt", "yuv420p", saida)  # fmt: skip
    x, y, w, h = m["area"]
    return m, (round((x + w / 2) * 640), round((y + h / 2) * 360)), (round(x * 640) + 4, round(y * 360) + 4)


def _vermelho(c):
    return c[0] > 180 and c[2] < 80


def _azul(c):
    return c[2] > 180 and c[0] < 80


@pytest.mark.lento
def test_nomes_estranhos_aparecem_e_somem_na_hora(pasta, tmp_path):
    for nome in ESTRANHOS:
        _ffmpeg("-f", "lavfi", "-i", "color=c=red:s=160x120:r=10:d=2", "-f", "gif", tmp_path / "m.gif")
        (pasta / "risada" / nome).write_bytes((tmp_path / "m.gif").read_bytes())
    achados, avisos = memes.listar()
    assert sorted(f["nome"] for f in achados["risada"]) == sorted(f"risada/{n}" for n in ESTRANHOS) and avisos == []
    for ficha in achados["risada"]:
        assert memes.por_que_nao(ficha) == "", ficha["nome"]
        saida = tmp_path / "saida.mp4"
        m, meio, _ = _por(ficha, saida)
        assert _azul(_cor(saida, 0.8, *meio)) and _vermelho(_cor(saida, 2.0, *meio)), ficha["nome"]
        assert _azul(_cor(saida, m["b"] + 0.2, *meio)), ficha["nome"]


@pytest.mark.lento
def test_imagem_parada_transparencia_e_meme_curtinho(pasta, tmp_path):
    bolinha = "color=c=red:s=200x200:r=20:d={d},format=rgba,geq=r=255:g=0:b=0:a='if(lt(hypot(X-100,Y-100),60),255,0)'"
    _ffmpeg("-f", "lavfi", "-i", bolinha.format(d=1), "-frames:v", "1", pasta / "falha" / "a.png")
    _ffmpeg("-f", "lavfi", "-i", bolinha.format(d=2), "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0",
            pasta / "falha" / "b.webm")  # fmt: skip
    _ffmpeg("-f", "lavfi", "-i", "color=c=red:s=200x200:r=20:d=0.3", pasta / "falha" / "c.gif")
    a, b, c = memes.listar()[0]["falha"]
    assert a["dura"] == memes.IMAGEM_S and b["alfa"] == "vp9" and b["dura"] == pytest.approx(2, abs=0.1)
    assert c["dura"] == memes.DURA_MIN
    for ficha in (a, b, c):
        assert memes.por_que_nao(ficha) == ""
        saida = tmp_path / "s.mp4"
        m, meio, canto = _por(ficha, saida)
        assert _vermelho(_cor(saida, m["b"] - 0.2, *meio)), ficha["nome"]
        if ficha is not c:
            assert _azul(_cor(saida, 1.5, *canto)), ficha["nome"]  # o fundo transparente mostra o jogo


@pytest.mark.lento
def test_comprido_estragado_disfarcado_e_que_pisca_ficam_de_fora(pasta):
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=160x120:r=10:d=6", pasta / "susto" / "comprido.mp4")
    (pasta / "susto" / "estragado.mp4").write_bytes(b"isto nao e um video")
    (pasta / "susto" / "lista.mp4").write_text("#EXTM3U\nhttp://127.0.0.1/x.ts\n", encoding="utf-8")
    _ffmpeg("-f", "lavfi", "-i", "color=c=black:s=320x240:r=30:d=2", "-vf",
            "drawbox=c=white:t=fill:enable='lt(mod(t,1/6),0.08)'", pasta / "susto" / "pisca.mp4")  # fmt: skip
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=160x120:r=10:d=2", pasta / "susto" / "zbom.mp4")
    achados, avisos = memes.listar()
    assert [f["nome"] for f in achados["susto"]] == ["susto/pisca.mp4", "susto/zbom.mp4"]
    assert len(avisos) == 3 and any("6,0 s e o máximo é 5 s" in a for a in avisos), avisos
    e = memes.Escolha("p")
    assert e.um("susto")[0]["nome"] == "susto/zbom.mp4"
    assert any("epilepsia" in a for a in e.avisos), e.avisos


@pytest.mark.lento
def test_video_inteiro_no_doido_com_memes(pasta, tmp_path, monkeypatch):
    """A playlist de mentira ate o .mp4, no nivel doido e com nomes estranhos na pasta: o meme aparece no video, o tamanho nao muda, o
    clarao nunca passa de 3 por segundo, e no nivel leve (o mesmo roteiro) nenhum meme."""
    import amostra_playlist as ap
    from testes.amostra_escolha import gravar_eventos

    from nucleo import claude_local, pedido
    from nucleo.video import duracao_video
    from qualidade import medidas
    from videos_longos import perfil_serie, render_melhores
    from videos_longos import roteiro_melhores as rm
    from videos_longos import serie_melhores as sm

    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    for k, nome in enumerate(ESTRANHOS[:4]):
        _ffmpeg("-f", "lavfi", "-i", "color=c=0x00FF00:s=160x120:r=10:d=2", tmp_path / f"{k}.gif")
        for categoria in memes.CATEGORIAS:
            (pasta / categoria / nome).write_bytes((tmp_path / f"{k}.gif").read_bytes())
    _ffmpeg("-f", "lavfi", "-i", "color=c=0x00FF00:s=160x120:r=10:d=2", "-f", "lavfi", "-i", "sine=f=900:d=2", "-shortest",
            pasta / "falha" / "a com som, 50%.mp4")  # fmt: skip
    pl = ap.gerar_playlist(tmp_path, 3, 120.0, "Série dos Memes")
    raiz = sm.criar(pl["pasta"], "Série dos Memes")
    perfil_serie.salvar("Série dos Memes", {**perfil_serie.carregar("Série dos Memes"), "duracao_alvo_min": 3})
    for f in sm.fontes(raiz):
        sm.anotar_episodio(f, "Série dos Memes")
        ap.gravar_transcricao(f["pasta"], f["video"], ap.palavras_do_episodio(120.0), 120.0)
    certo = {"tipo": "melhores", "serie": "Série dos Memes", "episodios": [1, 2, 3], "top10": False, "shorts": False,
             "observacao_nenhuma": True, "corretor": True, "confirmado_em": "2026-12-01T10:00:00"}  # fmt: skip
    pedido.gravar(raiz, {**certo, "zoeira": "doido"})
    assert pedido.confirmado(pedido.ler(raiz)), pedido.faltam(pedido.ler(raiz))
    sm.analisar(raiz)
    rot = rm.guardado(raiz)
    por_id = {m["id"]: m for m in rot["candidatos"]}
    for f in sm.fontes(raiz):
        dele = [por_id[i] for i in rot["ordem"] if por_id[i]["ep"] == f["ep"]]
        gravar_eventos(
            f["pasta"],
            [{"tipo": "risada", "inicio": m["inicio"] + 2, "fim": m["inicio"] + 4} for m in dele],
            f["video"],
        )
    rot["efeitos"] = [
        {"id": i, "tipo": t, "tempo": 3.0, "categoria": "falha"}
        for i in rot["ordem"]
        for t in ("meme", "falha", "zoom")
    ]
    rot["efeitos"] += [{"id": i, "tipo": ("whip", "flash")[k % 2], "tempo": 0.0} for k, i in enumerate(rot["ordem"])]
    (raiz / "roteiro.json").write_text(json.dumps(rot), encoding="utf-8")

    kit = render_melhores.gerar(raiz, cod="x264", so="completo")
    (v,) = [x for x in kit["videos"] if x["id"] == "completo"]
    arq = ap.Path(v["arquivo"])
    assert v["efeitos"]["meme"] >= 1 and v["efeitos"]["falha"] >= 1, v["efeitos"]
    assert duracao_video(arq) == pytest.approx(v["duracao"], abs=0.2)
    if os.environ.get("GUARDAR"):
        shutil.copy(arq, os.environ["GUARDAR"])
    ficha = memes.listar()[0]["falha"][0]
    lados = [memes.lugar(ficha, camera, 426, 240) for camera in (None, [0.6, 0.0, 0.4, 1.0])]  # direita e esquerda
    com_meme = 0
    for x, y, w, h in lados:  # a cor media da area: a do meme e verde puro, a do jogo de mentira e uma mistura
        bruto = subprocess.run(["ffmpeg", "-v", "error", "-i", str(arq), "-vf",
                                f"fps=4,crop=iw*{w * 0.8}:ih*{h * 0.8}:iw*{x + w * 0.1}:ih*{y + h * 0.1},scale=1:1:flags=area", "-f",
                                "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout  # fmt: skip
        com_meme += sum(
            1 for q in range(0, len(bruto), 3) if bruto[q] < 60 and bruto[q + 1] > 200 and bruto[q + 2] < 60
        )
    assert 4 * 1.5 * v["efeitos"]["meme"] <= com_meme <= 4 * 2.6 * v["efeitos"]["meme"], (com_meme, v["efeitos"])
    claroes = medidas.medir(arq, rapido=False)["claroes"]["por_segundo"]
    print("\ndoido:", v["duracao"], "s", v["efeitos"], "clarões/s", claroes)
    assert claroes <= 3
    assert {u["projeto"] for u in ler_json(memes.ARQ_USADOS)} == {raiz.name}
    antes = {p: p.stat().st_mtime_ns for p in (raiz / "_temp" / "pecas").glob("*.mp4")}
    render_melhores.gerar(raiz, cod="x264", so="completo")
    assert antes == {p: p.stat().st_mtime_ns for p in (raiz / "_temp" / "pecas").glob("*.mp4")}  # escolheu os mesmos

    pedido.gravar(raiz, {**certo, "zoeira": "leve"})
    leve = next(x for x in render_melhores.gerar(raiz, cod="x264", so="completo")["videos"] if x["id"] == "completo")
    assert not leve["efeitos"].get("meme") and leve["efeitos"]["zoom"] <= v["efeitos"]["zoom"]


@pytest.mark.lento
def test_o_som_do_meme_entra_so_na_hora_dele_e_a_peca_nao_muda_de_tamanho(pasta, tmp_path):
    """Um trecho com e sem meme: o mesmo numero de quadros e de amostras; o apito de 900 Hz so dentro da janela; mudo = sem apito."""
    import numpy as np

    from videos_longos import render_melhores as r
    from videos_longos import transicoes

    video, meme = tmp_path / "live.mp4", pasta / "risada" / "bip, 50%'s.mp4"
    _ffmpeg("-f", "lavfi", "-i", "color=c=blue:s=640x360:r=30:d=12", "-f", "lavfi", "-i", "sine=f=200:d=12:r=48000", "-c:v", "libx264",
            "-preset", "ultrafast", video)  # fmt: skip
    _ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "color=c=red:s=160x120:r=10:d=1.5",
        "-f",
        "lavfi",
        "-i",
        "sine=f=900:d=1.5",
        "-shortest",
        meme,
    )
    ficha, _ = memes.Escolha("p").um("risada")
    assert ficha["som"]
    ident = transicoes.identidade({}, {})
    ctx = {
        "largura": 640,
        "altura": 360,
        "fps": 30,
        "cod_args": ["-c:v", "libx264", "-preset", "ultrafast"],
        "ident": ident,
        "som": None,
    }
    (tmp_path / "selo_ep001.ass").write_text(transicoes.ass_selo(1, 100, 640, 360, ident, "right"), encoding="utf-8")
    saiu = {}
    for nome, som in (("sem", None), ("som", True), ("mudo", False)):
        peca = {"tipo": "trecho", "video": str(video), "ep": 1, "id": "a", "a": 2.0, "b": 8.0, "dur": 6.0, "quadros": 180, "ganho": 0.0,
                "fade_in": False, "fade_out": False}  # fmt: skip
        if som is not None:
            peca["meme"] = {"arquivo": ficha["arquivo"], "a": 2.0, "b": 2.0 + ficha["dura"], "som": som, "alfa": False,
                            "area": memes.lugar(ficha, None, 640, 360), "categoria": "risada"}  # fmt: skip
            r.nivelar_memes("ffmpeg", [peca])
        cmd = r.comando(peca, "ffmpeg", tmp_path / nome, ctx)
        feito = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True)
        assert feito.returncode == 0, feito.stderr[-1500:]
        bruto = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / f"{nome}.wav"), "-ac", "1", "-f", "f32le", "-"],
                               capture_output=True, check=True).stdout  # fmt: skip
        quadros = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0",
                                  str(tmp_path / f"{nome}.mp4")], capture_output=True, text=True, check=True).stdout  # fmt: skip
        saiu[nome] = np.frombuffer(bruto, np.float32), int(quadros.strip().strip(","))

    def apito(amostras, a):
        pedaco = amostras[int(a * 48000) : int((a + 0.5) * 48000)]
        return abs(np.dot(pedaco, np.exp(-2j * np.pi * 900 * np.arange(len(pedaco)) / 48000))) / len(pedaco)

    assert {(len(s), q) for s, q in saiu.values()} == {(6 * 48000, 180)}
    com = saiu["som"][0]
    assert apito(com, 2.5) > 0.01 and apito(com, 1.0) < 0.001 and apito(com, 4.0) < 0.001
    assert apito(saiu["mudo"][0], 2.5) < 0.001
    assert np.abs(saiu["mudo"][0] - saiu["sem"][0]).max() < 1e-4  # o som do jogo fica igual
    assert np.abs(com[: 48000 * 2 - 100] - saiu["sem"][0][: 48000 * 2 - 100]).max() < 1e-3
