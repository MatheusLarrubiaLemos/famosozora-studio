# Mede o contador de vozes (app/autoedit/vozes.py) com conversas gravadas publicas e misturas feitas aqui.
#   python testes/medir_vozes.py PASTA    (PASTA com os .wav de exemplo do pacote "speaker-segmentation-models" do sherpa-onnx)
# Os arquivos tem 4, 2, 2 e 2 pessoas. As misturas somam duas conversas (ai sim ha gente falando por cima) e um "som de
# jogo" feito com o ffmpeg (musica e estouros). NAO e uma live de verdade: conversa limpa e falada, sem risada nem berro.
# A resposta certa do "falando junto" vem da energia de cada conversa sozinha (ate 25 dB abaixo do ponto forte).
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import numpy as np  # noqa: E402

from autoedit import base, vozes  # noqa: E402

JOGO = ("aevalsrc='0.2*sin(2*PI*110*t)*(0.6+0.4*sin(2*PI*2*t))+0.15*sin(2*PI*(220+55*floor(mod(t*2,4)))*t)"
        "+0.8*(random(0)*2-1)*exp(-6*mod(t,3.7))':s=16000:d={}")  # fmt: skip


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *map(str, args)], check=True)


def falando(som) -> np.ndarray:
    """Quadros de 20 ms em que a voz soa mesmo."""
    n = len(som) // 320
    e = 20 * np.log10(np.sqrt((som[: n * 320].reshape(n, 320) ** 2).mean(1)) + 1e-9)
    return e > np.percentile(e, 95) - 25


def mostrar(nome: str, video: Path, dura: float, certo: str, ouvido, projeto: Path) -> dict:
    t = time.monotonic()
    v = vozes.ao_mesmo_tempo(video, [(0, dura)], projeto, cfg={}, ouvido=ouvido)[0]
    gasto = (time.monotonic() - t) * 60 / dura
    print(f"{nome:42s} certo: {certo:26s} | achou {v['vozes']} vozes, {v['juntas_s']:5.1f} s juntas, {v['trocas_min']:4.1f} "
          f"trocas/min, forca {v['forca']:.2f} | {gasto:.1f} s por minuto | {vozes.marcas([v])[:2]}")  # fmt: skip
    return v


def main():
    origem = sorted(Path(sys.argv[1]).glob("*.wav"))
    pasta = Path(tempfile.mkdtemp(prefix="vozes_"))
    t = time.monotonic()
    ouvido = vozes.Ouvido()
    print(f"abrir os modelos: {time.monotonic() - t:.1f} s (uma vez)")
    sons = {a: vozes._som(a, 0, 0, 999) for a in origem}
    for arq, n in zip(origem, (4, 2, 2, 2)):
        mostrar(arq.name, arq, len(sons[arq]) / vozes.TAXA, f"{n} vozes", ouvido, pasta / arq.stem)
    a, b = origem[2], origem[3]
    dura = min(len(sons[a]), len(sons[b])) / vozes.TAXA
    m = int(dura * vozes.TAXA)
    junto = (falando(sons[a][:m]) & falando(sons[b][:m])).sum() * 0.02
    for nome, db in (
        ("duas conversas somadas, sem jogo", None),
        ("+ jogo 10 dB abaixo", -10),
        ("+ jogo na mesma altura", 0),
    ):
        mistura = pasta / f"mistura{db}.wav"
        jogo = JOGO.format(dura)
        filtro = "[0:a]loudnorm=I=-20,aresample=16000[a];[1:a]loudnorm=I=-20,aresample=16000[b];"
        filtro += (f"[2:a]loudnorm=I={-20 + (db or 0)},aresample=16000[j];[a][b][j]amix=3:normalize=0" if db is not None
                   else "[a][b]amix=2:normalize=0")  # fmt: skip
        ffmpeg(
            "-i",
            a,
            "-i",
            b,
            "-f",
            "lavfi",
            "-i",
            jogo,
            "-filter_complex",
            filtro + "[s]",
            "-map",
            "[s]",
            "-t",
            dura,
            mistura,
        )
        mostrar(nome, mistura, dura, f"4 vozes, {junto:.1f} s juntas", ouvido, pasta / f"p{db}")
    so_jogo = pasta / "jogo.wav"
    ffmpeg("-f", "lavfi", "-i", JOGO.format(dura), so_jogo)
    mostrar("so o som de jogo", so_jogo, dura, "0 vozes", ouvido, pasta / "pj")
    # do jeito do OBS: 1 = tudo, 2 = uma conversa (faz as vezes do microfone), 3 = a outra + jogo
    tres, projeto = pasta / "obs.mkv", pasta / "obs"
    filtro = ("[0:a]loudnorm=I=-20,aresample=16000,asplit[a][a2];[1:a]loudnorm=I=-20,aresample=16000[b];"
              "[2:a]loudnorm=I=-25,aresample=16000[j];[b][j]amix=2:normalize=0,asplit[r][r2];[a][r]amix=2:normalize=0[t]")  # fmt: skip
    ffmpeg("-i", a, "-i", b, "-f", "lavfi", "-i", JOGO.format(dura), "-filter_complex", filtro, "-map", "[t]", "-map", "[a2]",
           "-map", "[r2]", "-t", dura, "-c:a", "pcm_s16le", tres)  # fmt: skip
    mostrar("faixas do OBS, sem saber do microfone", tres, dura, f"4 vozes, {junto:.1f} s juntas", ouvido, projeto)
    base.gravar_cache(base.pasta_analise(projeto) / "eventos.json", tres, vozes.eventos.VERSAO,
                      {"duracao": dura, "microfone": 1, "eventos": []})  # fmt: skip
    mostrar("faixas do OBS, com o microfone separado", tres, dura, f"4 vozes, {junto:.1f} s juntas", ouvido, projeto)


if __name__ == "__main__":
    main()
