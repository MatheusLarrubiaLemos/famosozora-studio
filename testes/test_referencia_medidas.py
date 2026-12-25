# AS MEDIDAS DAS REFERENCIAS DE VERDADE (lento, ~1 minuto): videos montados por nos (testes/amostra_referencia.py), em que se sabe a hora de
# cada corte, zoom, texto e som. Tambem ouve uma musica do Studio com o modelo de sons de verdade e estuda um video de ponta a ponta,
# com o motor e o ffmpeg de verdade (o Whisper e o Claude sao de mentira).
import json
import os
import shutil
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import amostra_automatico
import amostra_referencia as amostra
import pytest
from conftest import TEMP

pytestmark = [pytest.mark.lento, pytest.mark.skipif(not shutil.which("ffmpeg"), reason="precisa do ffmpeg")]


@pytest.fixture(scope="module")
def medidas(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("referencia")
    with ProcessPoolExecutor(3) as linhas:
        return list(linhas.map(amostra._um, [(c, pasta) for c in amostra.CASOS]))


def _soma(medidas, nome, camera=True) -> tuple:
    quais = [notas[nome] for caso, _, notas in medidas if caso.get("camera", True) == camera]
    return tuple(sum(x[k] for x in quais) for k in range(3))


def test_com_camera_acha_90_por_cento_dos_cortes_do_editor(medidas):
    achou, eram, inventou = _soma(medidas, "corte do editor")
    assert eram >= 20 and achou / eram >= 0.9 and inventou / eram <= 0.1


def test_troca_de_cena_do_jogo_nao_conta_como_edicao(medidas):
    for caso, m, _ in medidas:
        certos = amostra.tempos(amostra.roteiro(**caso), "jogo")
        assert not [c for c in m["cortes"]["editor"] if any(abs(c - t) < 0.15 for t in certos)], caso


@pytest.mark.parametrize("nome", ["zoom seco", "zoom lento", "camera grande", "texto", "efeito sonoro", "silencio"])
def test_as_outras_medidas(medidas, nome):
    achou, eram, inventou = _soma(medidas, nome)
    assert eram >= 4 and achou / eram >= 0.9 and inventou <= 1


def test_sem_camera_os_cortes_nao_ensinam(medidas):
    sem = [m for caso, m, _ in medidas if not caso.get("camera", True)]
    assert sem and not any(m["cortes"]["confiavel"] for m in sem)


def test_acha_a_hora_em_que_a_musica_entra_e_some(tmp_path):
    from aprendizado import medir_referencia

    musica = next(
        a for a in sorted((Path(__file__).parent.parent / "musicas").rglob("*")) if a.suffix in (".mp3", ".m4a", ".ogg")
    )
    v = tmp_path / "m.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anoisesrc=color=brown:amplitude=0.05:duration=40",
                    "-ss", "20", "-t", "14", "-i", str(musica), "-filter_complex",
                    "[1:a]aresample=48000,volume=0.8,adelay=12000:all=1[m];[0:a][m]amix=inputs=2:normalize=0:duration=first",
                    "-ar", "48000", str(v)], check=True)  # fmt: skip
    try:
        som = medir_referencia.ouvir(v)
    except (OSError, RuntimeError) as e:
        pytest.skip(f"não deu para baixar o modelo de sons: {e}")
    assert len(som["musica"]) == 1, som["musica"]
    assert som["musica"][0]["inicio"] == pytest.approx(12, abs=1.5) and som["musica"][0]["fim"] == pytest.approx(
        26, abs=1.5
    )


@pytest.mark.skipif(os.name == "nt", reason='o "claude" de mentira so roda no Linux')
def test_o_estudo_de_ponta_a_ponta(tmp_path):
    amb = amostra_automatico.montar(TEMP / "estudo", {"aprender_ligado": True})
    pasta = amb["trabalho"] / "aprender"
    (pasta / "shorts").mkdir(parents=True)
    video = tmp_path / "ref.mp4"
    amostra.gerar(amostra.roteiro(3, dur=30.0, em_pe=True), video)
    shutil.copy(video, pasta / "shorts" / "referencia.mp4")
    proc = amostra_automatico.studio(amb, tempo=300, itens=1)
    fim = time.time() + 120
    while time.time() < fim and not (pasta / "estudados" / "referencia.mp4").exists():
        time.sleep(0.5)
    proc.terminate()
    saida = proc.communicate(timeout=30)[0]
    assert (pasta / "estudados" / "referencia.mp4").exists(), saida[-3000:]
    dados = amb["trabalho"] / "aprendizado"
    (novo,) = json.loads((dados / "referencias.json").read_text(encoding="utf-8")).values()
    assert novo["formato"] == "short" and "texto_curto_na_tela" in novo["tecnicas"], novo
    assert amostra_automatico.pedidos(amb) == ["estudo"]
    sobrou = [a for a in dados.rglob("*") if a.is_file()]
    assert {a.name for a in sobrou} == {"referencias.json", "conhecimento.json", "fora_da_lista.json"}
    assert not any(
        "apaguetudo" in a.read_text(encoding="utf-8") or "ulano" in a.read_text(encoding="utf-8") for a in sobrou
    )
