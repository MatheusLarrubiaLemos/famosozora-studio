# VIDEOS DE REFERENCIA MONTADOS POR NOS, com a hora de cada corte, zoom, texto e som conhecida: servem para saber quanto as medidas do
# app/aprendizado/medir_referencia.py acertam. O "jogo" e uma textura que anda, a "camera" e uma pessoa que se mexe numa caixa.
# O corte do JOGO (cutscene, morte) muda so o jogo; o do EDITOR pula o jogo, a camera e o som.
# Uso: python testes/amostra_referencia.py   (mede 6 videos e mostra o acerto de cada medida)
import random
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
W, H, FPS, TAXA = 640, 360, 30, 16000


def _textura(semente: int, alt: int, larg: int, liso: int = 12):
    """Uma cena: manchas com contraste, maior que a tela para poder andar."""
    r = np.random.default_rng(semente)
    out = np.zeros((alt, larg, 3), np.float32)
    for tam, forca in ((liso * 4, 0.55), (liso, 0.45)):
        ruido = r.random((alt // tam + 2, larg // tam + 2, 3))
        out += forca * np.kron(ruido, np.ones((tam, tam, 1)))[:alt, :larg]
    return (30 + 190 * out).astype(np.uint8)


def _esticar(q, s: float):
    a, b = q.shape[:2]
    y = np.clip(((np.arange(a) - a / 2) / s + a / 2).round(), 0, a - 1).astype(int)
    x = np.clip(((np.arange(b) - b / 2) / s + b / 2).round(), 0, b - 1).astype(int)
    return q[y[:, None], x[None]]


def roteiro(semente: int, dur: float = 60.0, camera: bool = True, em_pe: bool = False) -> dict:
    """A verdade: o que acontece em cada segundo. Os pontos ficam a pelo menos 1,6 s uns dos outros."""
    r = random.Random(semente)
    t, eventos = 3.0, []
    tipos = [
        "editor",
        "jogo",
        "editor",
        "zoom",
        "editor",
        "jogo",
        "lento",
        "editor",
        "grande",
        "texto",
        "efeito",
        "silencio",
    ]
    if not camera:
        tipos = [x for x in tipos if x not in ("grande", "lento")]
    while t < dur - 5:
        for tipo in r.sample(tipos, len(tipos)):
            if t >= dur - 5:
                break
            eventos.append((round(t * FPS) / FPS, tipo))
            t += {"zoom": 3.2, "lento": 4.2, "grande": 3.4, "texto": 3.0, "silencio": 2.6}.get(tipo, 1.6) + r.random()
    return {"semente": semente, "dur": dur, "camera": camera, "em_pe": em_pe, "eventos": eventos}


def tempos(rot: dict, *tipos) -> list:
    return [t for t, x in rot["eventos"] if x in tipos]


def gerar(rot: dict, destino: Path) -> list:
    """Grava o video e devolve as palavras [(inicio, fim)] ditas nele."""
    w, h = (H, W) if rot["em_pe"] else (W, H)
    cw, ch = (w, h // 3) if rot["em_pe"] else (160, 110)
    cx, cy = (0, 0) if rot["em_pe"] else (w - cw - 12, h - ch - 12)
    r = np.random.default_rng(rot["semente"])
    n = int(rot["dur"] * FPS)
    cenas = [_textura(rot["semente"] * 100 + k, h * 2, w * 2) for k in range(6)]
    quarto = (_textura(rot["semente"] * 7, ch, cw, 20) // 4 + 20).astype(np.uint8)
    eventos = {round(t * FPS): x for t, x in rot["eventos"]}
    cena, x, y, vx, vy, fase = 0, 50.0, 50.0, 1.7, 0.9, 0.0
    zoom = lento = grande = texto = None
    som, palavras = _som(rot, r)
    wav = destino.with_suffix(".wav")
    with wave.open(str(wav), "wb") as f:
        f.setparams((1, 2, TAXA, 0, "NONE", ""))
        f.writeframes((np.clip(som, -1, 1) * 32767).astype("<i2").tobytes())
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS),
                          "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
                          "-c:a", "aac", "-shortest", str(destino)], stdin=subprocess.PIPE)  # fmt: skip
    yy, xx = np.mgrid[0:ch, 0:cw]
    for k in range(n):
        o_que = eventos.get(k)
        if o_que in ("editor", "jogo"):
            if o_que == "jogo" or r.random() < 0.3:
                cena = (cena + 1 + int(r.integers(0, 4))) % 6
            x, y = float(r.uniform(20, w - 20)), float(r.uniform(20, h - 20))  # o personagem esta noutro lugar
            vx, vy = r.uniform(-3, 3, 2)
            if o_que == "editor":
                fase += float(r.uniform(1.8, 4.4))  # a pessoa pula de posicao
        elif o_que == "zoom":
            zoom = (k, k + 60, 1.22)
        elif o_que == "lento":
            lento = (k, k + 90)
        elif o_que == "grande":
            grande = (k, k + 66)
        elif o_que == "texto":
            texto = (k, k + 48)
        x, y = x + vx, y + vy
        if not 0 < x < w - 1:
            vx, x = -vx, min(max(x, 0), w - 1)
        if not 0 < y < h - 1:
            vy, y = -vy, min(max(y, 0), h - 1)
        q = cenas[cena][int(y) : int(y) + h, int(x) : int(x) + w].copy()
        q[8:20, 8:90] = 235  # a vida do jogo: nunca sai dali
        q[10:18, 10:88:6] = 20
        if rot["camera"]:
            fase += 0.05
            gx, gy = cw * (0.5 + 0.22 * np.sin(fase)), ch * (0.5 + 0.12 * np.sin(fase * 1.7 + 1))
            corpo = ((xx - gx) / (cw * 0.17 + 5)) ** 2 + ((yy - gy) / (ch * 0.3)) ** 2 < 1
            cam = quarto.copy()
            cam[corpo] = (205, 160, 130)
            olho = ((xx - gx) ** 2 + (yy - gy + ch * 0.1) ** 2) < (ch * 0.06) ** 2
            cam[olho] = 30
            if grande and grande[0] <= k < grande[1]:
                yi, xi = np.arange(h) * ch // h, np.arange(w) * cw // w
                q = cam[yi[:, None], xi[None]]
            else:
                q[cy : cy + ch, cx : cx + cw] = cam
                if not rot["em_pe"]:
                    q[cy - 2 : cy + ch + 2, cx - 2 : cx] = q[cy - 2 : cy, cx - 2 : cx + cw + 2] = 250
        if texto and texto[0] <= k < texto[1]:
            _letras(q, h // 2, w // 2, r_fixo=texto[0])
        if zoom and zoom[0] <= k < zoom[1]:
            q = _esticar(q, zoom[2])
        if lento and lento[0] <= k < lento[1]:
            q = _esticar(q, 1 + 0.25 * (k - lento[0]) / 90)
        ruido = r.integers(-3, 4, (h, w, 1), dtype=np.int16)
        p.stdin.write(np.clip(q.astype(np.int16) + ruido, 0, 255).astype(np.uint8).tobytes())
    p.stdin.close()
    p.wait()
    wav.unlink()
    return palavras


def _letras(q, y: int, x: int, r_fixo: int):
    """Um texto de mentira: tracos brancos com contorno preto."""
    r = np.random.default_rng(r_fixo)
    q[y - 24 : y + 24, x - 130 : x + 130] = 10
    for k in range(x - 124, x + 120, 12):
        a = int(r.integers(-18, -4))
        q[y + a : y + 18, k : k + 6] = 250


def _som(rot: dict, r) -> tuple:
    """Fala (silabas), o chiado do jogo que muda em cada corte do editor, efeitos curtos e silencios."""
    n = int(rot["dur"] * TAXA)
    t = np.arange(n) / TAXA
    som, palavras = np.zeros(n, np.float32), []
    cortes = [0.0, *tempos(rot, "editor"), rot["dur"]]
    for a, b in zip(cortes, cortes[1:]):  # o fundo do jogo: outro tom depois de cada corte
        i, j = int(a * TAXA), int(b * TAXA)
        f = float(r.uniform(150, 3000))
        som[i:j] += 0.05 * np.sin(2 * np.pi * f * t[i:j]) + 0.01 * r.standard_normal(j - i)
    calado = [(x - 0.3, x + 1.4) for x in tempos(rot, "efeito", "silencio")]
    pos = 0.4
    while pos < rot["dur"] - 1:
        d = float(r.uniform(0.16, 0.36))
        if not any(a < pos + d and pos < b for a, b in calado):
            i, j = int(pos * TAXA), int((pos + d) * TAXA)
            tom = float(r.uniform(110, 220))
            onda = sum(np.sin(2 * np.pi * tom * h * t[i:j]) / h for h in range(1, 9))
            som[i:j] += 0.12 * onda * np.hanning(j - i)
            palavras.append((round(pos, 2), round(pos + d, 2)))
        pos += d + (float(r.uniform(0.3, 0.7)) if r.random() < 0.2 else 0.04)
    for x in tempos(rot, "silencio"):
        som[int(x * TAXA) : int((x + 1.0) * TAXA)] = 0
    for x in tempos(rot, "efeito"):
        i = int(x * TAXA)
        d = np.arange(int(0.3 * TAXA)) / TAXA
        som[i : i + len(d)] += 0.7 * np.exp(-d * 12) * np.sin(2 * np.pi * 900 * d)
    return som, palavras


def acerto(certos: list, achados: list, folga: float = 0.15) -> tuple:
    """(achou, de quantos, inventou): cada achado vale para um certo so."""
    livres, achou = sorted(achados), 0
    for c in certos:
        k = next((a for a in livres if abs(a - c) <= folga), None)
        if k is not None:
            livres.remove(k)
            achou += 1
    return achou, len(certos), len(livres)


class SemModelo:
    """No lugar do modelo de sons (28 MB da internet): nao ouve nada, e as contas de volume continuam de verdade."""

    nomes = ["Speech", "Laughter", "Music"]

    def ouvir(self, audio):
        return np.zeros(3, np.float32)


def medir(rot: dict, video: Path) -> tuple:
    """(as medidas do Studio, {o que: (achou, de quantos, inventou)})."""
    from aprendizado import medir_referencia as mr

    palavras = gerar(rot, video)
    vista, som = mr.ver(video), mr.ouvir(video, modelo=SemModelo())
    m = mr.juntar(vista["olho"], vista["duracao"], som, palavras, [])
    lentos = [z["inicio"] for z in m["zooms"] if z["lento"]]
    return m, {
        "corte do editor": acerto(tempos(rot, "editor"), m["cortes"]["editor"]),
        "corte do jogo": acerto(tempos(rot, "jogo"), m["cortes"]["jogo"]),
        "zoom seco": acerto(tempos(rot, "zoom"), [z["inicio"] for z in m["zooms"] if not z["lento"]]),
        "zoom lento": acerto(tempos(rot, "lento"), lentos, 0.6),
        "camera grande": acerto(tempos(rot, "grande"), [c["inicio"] for c in m["camera_grande"]], 0.3),
        "texto": acerto(tempos(rot, "texto"), [x["inicio"] for x in m["textos"]], 0.35),
        "efeito sonoro": acerto(tempos(rot, "efeito"), m["efeitos"], 0.2),
        "silencio": acerto(tempos(rot, "silencio"), [s["inicio"] for s in m["silencios"]], 0.2),
    }


CASOS = [dict(semente=1), dict(semente=2), dict(semente=3, em_pe=True), dict(semente=4, em_pe=True), dict(semente=5, camera=False),
         dict(semente=6, camera=False)]  # fmt: skip


def _um(args) -> tuple:
    caso, pasta = args
    m, notas = medir(roteiro(**caso), Path(pasta) / f"ref{caso['semente']}.mp4")
    return caso, m, notas


def main():
    import tempfile
    from concurrent.futures import ProcessPoolExecutor

    with tempfile.TemporaryDirectory(prefix="referencia_") as pasta, ProcessPoolExecutor(3) as linhas:
        for caso, m, notas in linhas.map(_um, [(c, pasta) for c in CASOS]):
            print(
                caso,
                "camera achada:",
                m["camera"],
                "confiavel:",
                m["cortes"]["confiavel"],
                "sem certeza:",
                len(m["cortes"]["sem_certeza"]),
            )
            for nome, (a, n, x) in notas.items():
                print(f"   {nome:16} {a}/{n}  inventou {x}")


if __name__ == "__main__":
    main()
