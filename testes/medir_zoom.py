# Mede o TREMOR do zoom (Plano Qualidade): poe um ponto parado na imagem, aplica o zoom e acompanha, com precisao
# de fracao de pixel, onde o ponto vai parar em cada quadro. Num zoom liso o ponto anda sempre um passo parecido;
# quando ele pula ou volta, a imagem treme.
#
# Uso: python testes/medir_zoom.py            (compara o jeito antigo com o de hoje; uns 10 s)
# A tabela mostra: o SOLAVANCO (a maior diferenca entre um passo e o passo seguinte, em pixels: e o que o olho ve como
# tremor, mesmo quando o zoom acelera e desacelera), o quanto o ponto chegou a VOLTAR e o tempo gasto.
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

L, A, FPS = 1920, 1080, 30


def imagem_com_ponto(arq: Path, x: float, y: float, raio: float = 5.0):
    """Um ponto redondo e macio num fundo escuro (o centro dele da para medir com fracao de pixel)."""
    yy, xx = np.mgrid[0:A, 0:L]
    img = 20 + 220 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * raio**2))
    arq.write_bytes(f"P5 {L} {A} 255\n".encode() + img.astype(np.uint8).tobytes())  # .pgm: imagem crua, sem biblioteca


def acompanhar(filtro: str, segundos: float, imagem: Path) -> tuple:
    """(posicoes x,y do ponto em cada quadro, tempo gasto). O filtro recebe [0:v] e devolve LxA."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t",
           str(segundos), "-i", str(imagem), "-filter_complex", f"[0:v]format=yuv420p,{filtro}[v];[v]format=gray[g]",
           "-map", "[g]", "-f", "rawvideo", "-"]  # fmt: skip
    ini = time.time()
    p = subprocess.run(cmd, capture_output=True)
    gasto = time.time() - ini
    if p.returncode:
        raise SystemExit(p.stderr.decode("utf-8", "replace")[-800:])
    quadros = np.frombuffer(p.stdout, np.uint8).reshape(-1, A, L)
    out = []
    for q in quadros:
        yy, xx = np.unravel_index(int(q.argmax()), q.shape)
        y0, x0 = max(0, yy - 40), max(0, xx - 40)
        r = q[y0 : yy + 41, x0 : xx + 41].astype(float) - 24
        r[r < 0] = 0
        out.append((x0 + (r.sum(0) * np.arange(r.shape[1])).sum() / r.sum(),
                    y0 + (r.sum(1) * np.arange(r.shape[0])).sum() / r.sum()))  # fmt: skip
    return np.array(out), gasto


def tremor(pos: np.ndarray, a: int, b: int) -> dict:
    """Do quadro a ao b: o maior solavanco e o quanto o ponto andou para tras (o pior dos dois eixos)."""
    pior = {"solavanco": 0.0, "volta": 0.0}
    for eixo in (0, 1):
        passo = np.diff(pos[a:b, eixo])
        sentido = np.sign(pos[b - 1, eixo] - pos[a, eixo]) or 1
        pior["solavanco"] = max(pior["solavanco"], float(np.abs(np.diff(passo)).max()))
        pior["volta"] = max(pior["volta"], float(max(0.0, -(passo * sentido).min())))
    return pior


def tranco_da_saida(f: dict, img: Path) -> tuple:
    """(o maior pulo de um quadro para o outro enquanto o zoom acaba, a distancia toda que o ponto volta), em pixels."""
    from nucleo import efeitos_video

    pos, _ = acompanhar(efeitos_video.zoom_perspective(f, FPS), f["b"] + 0.4, img)
    a, b = round((f["b"] - 0.5) * FPS), round((f["b"] + 0.3) * FPS)
    return float(np.hypot(*np.diff(pos[a:b], axis=0).T).max()), float(np.hypot(*(pos[a] - pos[b])))


def main():
    from nucleo import efeitos_video

    pasta = Path(tempfile.mkdtemp(prefix="medir_zoom_"))
    img = pasta / "ponto.pgm"
    imagem_com_ponto(img, 1503.4, 291.7)
    centro = "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    lento = "1+0.10*min(on/90,1)"
    novo = {"a": 0.0, "b": 3.0, "zoom": 1.10, "modo": "lento", "sobe": 3.0, "foco": [0.5, 0.5]}
    casos = {
        "zoompan direto (1.20.0)": f"zoompan=z='{lento}':{centro}:d=1:s={L}x{A}:fps={FPS}",
        "2x antes do zoompan (cartela)": f"scale=iw*2:ih*2:flags=bicubic,zoompan=z='{lento}':{centro}:d=1:s={L}x{A}"
                                         f":fps={FPS}",
        "4x antes do zoompan": f"scale=iw*4:ih*4:flags=bicubic,zoompan=z='{lento}':{centro}:d=1:s={L}x{A}:fps={FPS}",
        "catalogo de efeitos (hoje)": efeitos_video.zoom_perspective(novo, FPS),
    }  # fmt: skip
    print(f"{'aproximacao de 10% em 3 s':32} {'solavanco':>10} {'volta':>7} {'tempo':>7}")
    for nome, filtro in casos.items():
        pos, gasto = acompanhar(filtro, 3.0, img)
        t = tremor(pos, 1, 89)
        print(f"{nome:32} {t['solavanco']:8.2f}px {t['volta']:5.2f}px {gasto:6.1f}s")
    print(f"\n{'quando o zoom acaba':32} {'maior pulo':>10} {'distancia':>10}")
    cat = efeitos_video.catalogo()
    for tipo in ("zoom", "risada", "raiva"):
        f = efeitos_video.montar(tipo, 0.4, cat, 9.0)
        for rotulo, g in ((f"{tipo} (hoje)", f), (f"{tipo} sem a volta macia", {k: v for k, v in f.items() if k != "sai"})):
            if rotulo.endswith("macia") and "sai" not in f:
                continue
            pulo, longe = tranco_da_saida(g, img)
            print(f"{rotulo:32} {pulo:8.1f}px {longe:8.1f}px")


if __name__ == "__main__":
    main()
