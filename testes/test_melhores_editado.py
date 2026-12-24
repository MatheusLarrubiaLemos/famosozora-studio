# A versão "Melhores momentos" sai EDITADA (1.27.0), de verdade: gera o vídeo com o ffmpeg e confere na imagem e no som que
# o zoom, o cartão e a música estão lá (não só no plano).
import contextlib
import io
import os
import random
import shutil
import subprocess
import sys

import numpy as np
import pytest
from testes.test_papeis import bloco, resposta
from testes.test_ponta_a_ponta_episodio import _gravar, _gravar_live, _palavras, _projeto

pytestmark = pytest.mark.lento
DURACAO = 600
FICAM = [(0, 40), (200, 260), (420, 490)]


@pytest.fixture(scope="module")
def pronto(tmp_path_factory):
    from autoedit import eventos
    from autoedit.base import assinatura
    from autoedit.classificar_fala import juntar_respostas
    from nucleo.comum import PASTA_SHORTS
    from videos_longos import editar_episodio as ed
    from videos_longos import retomar

    live, pasta = tmp_path_factory.mktemp("melhores") / "live.mp4", PASTA_SHORTS / "Melhores editado"
    palavras = [p for p in _palavras(DURACAO, random.Random(8)) if not 228 < p[0] < 234 and not 446 < p[0] < 452]
    _gravar_live(live, palavras, DURACAO, 0.25)
    _projeto(pasta, live, palavras, DURACAO, "fala", 1)
    _gravar(pasta / "analise" / "fala.json", {**juntar_respostas([resposta(bloco("b1", 0, DURACAO))]), "versao": 2})
    sons = [
        {"tipo": t, "inicio": a, "fim": a + 1.5, "forca": 0.6}
        for t, a in (("grito", 20), ("risada", 225), ("susto", 470))
    ]
    _gravar(pasta / "analise" / eventos.ARQ_EVENTOS,
            {"versao": eventos.VERSAO, "assinatura": assinatura(live), "eventos": sons})  # fmt: skip
    trechos = [{"inicio": a, "fim": b, "acao": "cortar", "motivo": "fora_melhores", "origem": "auto"}
               for a, b in ((40, 200), (260, 420), (490, DURACAO))]  # fmt: skip
    _gravar(pasta / "edicao.json", {"versao": 3, "titulo": "Melhores", "remover": [], "capitulos": [], "marcadores": [],
                                    "trechos": trechos, "versao_edicao": "melhores", "incluir_outro": False})  # fmt: skip
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(retomar, "_pouco_disco", lambda *a: False)
        mp.setattr(ed, "CFG", {**ed.CFG, "episodio_preset": "ultrafast"})
        mp.setattr(sys, "argv", ["editar_episodio.py", str(pasta)])
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            ed.main()
        with contextlib.redirect_stdout(io.StringIO()):
            plano = ed.com_costura(ed.preparar(pasta, "episodio"))["plano"]
    video = next((pasta / "episodio").glob("*.mp4"))
    if os.environ.get("GUARDAR"):
        shutil.copy(video, os.environ["GUARDAR"])
    yield {"live": live, "video": video, "plano": plano, "texto": saida.getvalue()}
    shutil.rmtree(pasta, ignore_errors=True)


def _quadro(video, t):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", "-f", "rawvideo",
                        "-pix_fmt", "gray", "-"], capture_output=True, check=True)  # fmt: skip
    return np.frombuffer(r.stdout, np.uint8).reshape(180, 320).astype(float)


def _som(video, a, b):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(video), "-f", "f32le",
                        "-ac", "1", "-ar", "8000", "-"], capture_output=True, check=True)  # fmt: skip
    return float(np.sqrt(np.mean(np.frombuffer(r.stdout, np.float32) ** 2)))


def test_o_zoom_aparece_na_imagem(pronto):
    from videos_longos.episodios import tempo_final

    final = tempo_final(pronto["plano"])
    assert [e["tempo"] for e in pronto["plano"]["efeitos"]] == [20, 225, 470]
    for t in (20, 225, 470):
        com = np.abs(_quadro(pronto["video"], final(t + 0.9)) - _quadro(pronto["live"], t + 0.9)).mean()
        sem = np.abs(_quadro(pronto["video"], final(t + 8)) - _quadro(pronto["live"], t + 8)).mean()
        assert com > 12 and com > 2.5 * sem, (t, com, sem)


def test_o_cartao_e_a_musica_estao_no_video(pronto):
    p = pronto["plano"]
    assert [c["texto"] for c in p["cartoes"].values()] == ["3 minutos depois...", "3 minutos depois..."]
    dura = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(pronto["video"])], capture_output=True, text=True, check=True).stdout)  # fmt: skip
    assert dura == pytest.approx(p["dur_final"], abs=0.3)
    assert [x["motivo"] for x in p["musica"]] == ["abertura", "cartao", "cartao"]
    cartao = p["musica"][1]["inicio"]
    parado = np.abs(_quadro(pronto["video"], cartao + 0.6) - _quadro(pronto["video"], cartao + 1.0)).mean()
    assert parado < 3, "o cartão fica parado na tela"
    from videos_longos.episodios import tempo_final

    # os 6 s sem fala de cada trecho: perto do cartao nao ha; longe da musica so tem o chiado do jogo
    chiado = _som(pronto["video"], tempo_final(p)(229), tempo_final(p)(233))
    com_musica = _som(pronto["video"], cartao + 0.5, cartao + 1.5)
    assert com_musica > 1.5 * chiado, (com_musica, chiado)
