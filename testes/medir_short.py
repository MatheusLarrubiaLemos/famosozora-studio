# Mede o Short pronto com um video INVENTADO (nada de live de verdade), para comparar duas versoes do Studio e para os testes
# lentos da montagem. No video de amostra a COR de cada ponto do jogo diz de onde ele veio (vermelho = posicao na largura,
# verde = posicao na altura): olhando o Short da para saber que pedaco da tela original esta aparecendo.
#   python testes/medir_short.py --codigo app --pasta PASTA [--so 1] [--config "{}"]   gera os Shorts e mostra as medidas
#   (--codigo aponta para o "app" de outra versao, para o antes e depois do MESMO corte; as folhas de quadros ficam na pasta)
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path

import numpy as np

TAXA = 48000
CAMERA = [0.75, 0.0, 0.25, 0.2469]
DURACAO, INICIO, FIM, VIRADA = 34.0, 8.0, 26.0, 20.0  # segundos no video original
MAPA = [0.04, 0.55, 0.22, 0.30]  # o "mapa" do canto de baixo, com linhas finas
FALAS = [
    (8.2, "gente eu acho que tem alguma coisa aqui"),
    (12.0, "calma calma deixa eu ver"),
    (14.5, "não não não não não"),
    (17.0, "olha o que tem ali no canto"),
    (24.3, "meu deus do céu"),
]
GRITO, RISADA = (20.3, 21.4), (22.0, 24.0)
CORTE = {"inicio": INICIO, "fim": FIM, "virada": VIRADA, "clima": "tenso", "nota": 9, "nota100": 88, "motivo": "teste",
         "prova": "olha o que tem ali", "abertura": {"inicio": 17.0, "fim": 19.4}, "texto_tela": "OLHA O QUE TEM ALI",
         "foco": [0.8, 0.62], "sons": []}  # fmt: skip


# ------------------------------------------------------------------ o video e o projeto de amostra
def _som(arq: Path):
    """Fala (dois tons com volume de voz), um bipe na virada, o grito mais alto e a risada (ruido que pulsa)."""
    import wave

    t = np.arange(int(DURACAO * TAXA)) / TAXA
    som = 0.002 * np.random.default_rng(1).standard_normal(len(t))
    for comeco, frase in FALAS:
        for k in range(len(frase.split())):
            a = comeco + 0.35 * k
            dentro = (t >= a) & (t < a + 0.3)
            som[dentro] += (0.09 * np.sin(np.pi * (t[dentro] - a) / 0.3) ** 0.5
                            * (np.sin(2 * np.pi * 190 * t[dentro]) + 0.6 * np.sin(2 * np.pi * 760 * t[dentro])))  # fmt: skip
    dentro = (t >= VIRADA) & (t < VIRADA + 0.05)
    som[dentro] += 0.35 * np.sin(2 * np.pi * 3000 * t[dentro])
    dentro = (t >= GRITO[0]) & (t < GRITO[1])
    som[dentro] += 0.3 * (np.sin(2 * np.pi * 430 * t[dentro]) + 0.5 * np.sin(2 * np.pi * 1290 * t[dentro]))
    dentro = (t >= RISADA[0]) & (t < RISADA[1])
    som[dentro] += 0.12 * np.sin(2 * np.pi * 310 * t[dentro]) * (np.sin(2 * np.pi * 4.5 * t[dentro]) > 0)
    with wave.open(str(arq), "wb") as w:
        w.setparams((1, 2, TAXA, 0, "NONE", "NONE"))
        w.writeframes((np.clip(som, -1, 1) * 32767).astype("<i2").tobytes())


def video_de_amostra(
    destino: Path, ffmpeg: str = "ffmpeg", largura: int = 1280, altura: int = 720, fps: int = 30
) -> Path:
    """34 s de "jogo": o fundo diz a posicao pela cor, o alvo anda para a direita e estoura na virada (clarao de 1 quadro junto
    com o bipe), o mapa fica no canto de baixo e a camera, colada em cima a direita."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    wav = destino.with_suffix(".wav")
    _som(wav)
    y, x = np.mgrid[0:altura, 0:largura]
    fundo = np.dstack([20 + 200 * x / largura, 20 + 200 * y / altura, np.full(x.shape, 60.0)])
    fundo[(x % (largura // 16) < 2) | (y % (altura // 9) < 2)] *= 0.75
    mx, my, mw, mh = (int(v * d) for v, d in zip(MAPA, (largura, altura, largura, altura)))
    fundo[my : my + mh, mx : mx + mw] = (235, 235, 235)
    fundo[my : my + mh : 12, mx : mx + mw] = fundo[my : my + mh, mx : mx + mw : 12] = (30, 30, 30)
    cx, cy, cw, ch = (int(v * d) for v, d in zip(CAMERA, (largura, altura, largura, altura)))
    fundo[cy : cy + ch, cx : cx + cw] = (90, 60, 200)
    rosto = ((x - cx - cw / 2) / (0.2 * cw)) ** 2 + ((y - cy - ch * 0.52) / (0.38 * ch)) ** 2 < 1
    fundo[rosto] = (225, 170, 130)
    for lado in (-0.08, 0.08):
        fundo[((x - cx - cw * (0.5 + lado)) ** 2 + (y - cy - ch * 0.42) ** 2) < (0.02 * cw) ** 2] = (20, 20, 20)
    ppm = destino.with_suffix(".ppm")
    ppm.write_bytes(f"P6 {largura} {altura} 255\n".encode() + fundo.clip(0, 255).astype(np.uint8).tobytes())
    alvo, boca = int(0.09 * altura), int(0.07 * cw)
    quadro_v = round(VIRADA * fps)
    grafo = (f"[1:v]scale={alvo}:{alvo}[calmo];[2:v]scale={2 * alvo}:{2 * alvo}[estouro];[3:v]scale={boca}:{boca * 2}[boca];"
             f"[0:v][calmo]overlay=x='{largura}*(0.3+0.5*min(t/{VIRADA},1))-w/2':y={altura}*0.62-h/2:enable='lt(n,{quadro_v})'[a];"
             f"[a][estouro]overlay=x={largura}*0.8-w/2:y={altura}*0.62-h/2:enable='gte(n,{quadro_v})'[b];"
             f"[b][boca]overlay=x={cx}+{cw}/2-w/2:y={cy}+{ch}*0.62:enable='between(t,{GRITO[0]},{RISADA[1]})'[c];"
             f"[c]drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='eq(n,{quadro_v})',format=yuv420p[v]")  # fmt: skip
    cor = lambda c: ["-f", "lavfi", "-i", f"color=c={c}:s=64x64:r={fps}"]  # noqa: E731
    subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-loop", "1", "-framerate", str(fps), "-i",
                    str(ppm), *cor("yellow"), *cor("red"), *cor("black"), "-i", str(wav), "-filter_complex", grafo, "-map",
                    "[v]", "-map", "4:a", "-t", str(DURACAO), "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-g", "60",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(destino)], check=True)  # fmt: skip
    ppm.unlink()
    wav.unlink()
    return destino


def palavras() -> list:
    """[{"i", "f", "p"}] de tudo o que e falado no video de amostra (o grito tambem e uma palavra)."""
    out = [{"i": round(t + 0.35 * k, 2), "f": round(t + 0.35 * k + 0.3, 2), "p": p}
           for t, frase in FALAS for k, p in enumerate(frase.split())]  # fmt: skip
    return sorted([*out, {"i": GRITO[0], "f": GRITO[1], "p": "NÃÃÃO"}], key=lambda w: w["i"])


def projeto(pasta: Path, video: Path, cortes: list, extra: dict | None = None) -> Path:
    """O projeto de Shorts deste video, como ficaria depois de transcrever, ouvir e escolher."""
    from amostra_escolha import gravar_projeto

    falas = []
    for w in palavras():
        if falas and w["i"] - falas[-1]["fim"] < 0.6:
            falas[-1]["palavras"].append(w)
            falas[-1]["fim"] = w["f"]
        else:
            falas.append({"inicio": w["i"], "fim": w["f"], "palavras": [w]})
    for f in falas:
        f["texto"] = " ".join(w["p"] for w in f["palavras"])
    eventos = [{"tipo": "grito", "inicio": GRITO[0], "fim": GRITO[1], "forca": 0.9},
               {"tipo": "risada", "inicio": RISADA[0], "fim": RISADA[1], "forca": 0.8}]  # fmt: skip
    gravar_projeto(pasta, falas, DURACAO, eventos, video=video)
    if extra:
        arq = pasta / "projeto.json"
        arq.write_text(json.dumps({**json.loads(arq.read_text(encoding="utf-8")), **extra}), encoding="utf-8")
    (pasta / "cortes.json").write_text(
        json.dumps({"versao": 4, "cortes": cortes}, ensure_ascii=False), encoding="utf-8"
    )
    return pasta


def cortes_de_amostra() -> list:
    """O mesmo momento montado de varios jeitos (os tres primeiros sao iguais para as duas versoes do Studio)."""
    zoom = {
        "tipo": "zoom",
        "tempo": 20.3,
        "motivo": "o grito",
        "prova": "olha o que tem ali",
        "sinais": ["som", "fala"],
    }
    return [
        {**CORTE, "titulo": "Reacao com zoom", "enquadramento": "reacao", "efeitos_video": [zoom]},
        {**CORTE, "titulo": "So o jogo", "enquadramento": "jogo", "texto_tela": "TEM ALGUÉM NO CANTO"},
        {**CORTE, "titulo": "O mapa", "enquadramento": "reacao", "abertura": None, "area": MAPA, "foco": None,
         "texto_tela": "O MAPA MOSTRA TUDO"},
        {"inicio": INICIO, "fim": FIM, "titulo": "Corte antigo", "clima": "tenso", "nota": 8,
         "abertura": {"inicio": 16.9, "fim": 20.9}},
    ]  # fmt: skip


# ------------------------------------------------------------------ medir
def _ffmpeg(*args, entrada=None) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", *map(str, args)], capture_output=True, input=entrada)


def quadro(video: Path, t: float, largura: int = 1080, altura: int = 1920):
    """O quadro do instante t, em vermelho, verde e azul (0 a 255)."""
    r = _ffmpeg("-loglevel", "error", "-ss", f"{max(0.0, t):.3f}", "-i", video, "-frames:v", "1", "-vf",
                f"scale={largura}:{altura}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-")  # fmt: skip
    return np.frombuffer(r.stdout, np.uint8).reshape(altura, largura, 3).astype(float)


def janela_do_jogo(q, topo: int, base: int) -> tuple:
    """(esquerda, cima, direita, baixo) da tela original que aparece entre as linhas topo e base do Short (0 a 1), pela cor do
    fundo. O que nao e fundo (alvo, mapa, camera, texto) tem outro azul e fica fora da conta."""
    parte = q[topo:base]
    e_fundo = (np.abs(parte[:, :, 2] - 60) < 14) & (parte[:, :, 0] > 12) & (parte[:, :, 1] > 12)
    x, y = (parte[:, :, 0] - 20) / 200, (parte[:, :, 1] - 20) / 200

    def reta(valores, eixo):  # uma reta (posicao no Short -> posicao no original): o ruido da compressao some na media
        linhas, colunas = np.nonzero(e_fundo)
        onde = colunas if eixo == 1 else linhas
        medias = np.array([(k, np.median(valores[e_fundo][onde == k])) for k in range(0, parte.shape[eixo], 12)
                           if (onde == k).sum() > 40])  # fmt: skip
        a, b = np.polyfit(medias[:, 0], medias[:, 1], 1)
        return b, a * parte.shape[eixo] + b

    (x0, x1), (y0, y1) = reta(x, 1), reta(y, 0)
    return tuple(round(float(v), 3) for v in (x0, y0, x1, y1))


def camera_aparece(q, topo: int = 0, base: int = 1920) -> float:
    """Quanto da area entre topo e base e o fundo roxo da camera (0 a 1)."""
    p = q[topo:base]
    return round(
        float(((np.abs(p[:, :, 2] - 200) < 30) & (p[:, :, 1] < 100) & (np.abs(p[:, :, 0] - 90) < 40)).mean()), 3
    )


def medir(video: Path) -> dict:
    """Duracao das duas trilhas, volume (LUFS e pico de verdade), quadros e a sincronia do bipe com o clarao da virada."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration,nb_frames,avg_frame_rate", "-of",
                        "json", str(video)], capture_output=True, text=True)  # fmt: skip
    faixas = {s["codec_type"]: s for s in json.loads(r.stdout)["streams"]}
    som = _ffmpeg("-i", video, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-").stderr.decode("utf-8", "replace")
    resumo = som[som.rfind("Summary:") :]
    numero = lambda nome: float(re.search(nome + r":\s+(-?[\d.]+|-inf)", resumo)[1])  # noqa: E731
    return {"video": float(faixas["video"]["duration"]), "som": float(faixas["audio"]["duration"]),
            "quadros": int(faixas["video"]["nb_frames"]), "fps": faixas["video"]["avg_frame_rate"],
            "lufs": numero("I"), "pico": numero("Peak"),
            "sincronia": sincronia(video, float(Fraction(faixas["video"]["avg_frame_rate"])))}  # fmt: skip


def sincronia(video: Path, fps: float = 30.0) -> list:
    """Para cada bipe agudo (3 kHz) do Short: quantos milesimos ele vem depois do clarao mais perto (0 = junto)."""
    bruto = _ffmpeg(
        "-loglevel",
        "error",
        "-i",
        video,
        "-an",
        "-vf",
        "scale=54:96,format=gray",
        "-fps_mode",
        "passthrough",
        "-f",
        "rawvideo",
        "-",
    )
    claro = np.frombuffer(bruto.stdout, np.uint8).reshape(-1, 96 * 54).mean(axis=1)
    antes = np.r_[claro[:1], claro[:-1]]
    claroes = np.nonzero((claro > 170) & (claro - antes > 50))[0] / fps
    bruto = _ffmpeg("-loglevel", "error", "-i", video, "-vn", "-af", "bandpass=f=3000:width_type=q:w=20", "-ac", "1", "-ar",
                    "48000", "-f", "f32le", "-")  # fmt: skip
    som = np.abs(np.frombuffer(bruto.stdout, np.float32))
    passo = 48
    forca = som[: len(som) // passo * passo].reshape(-1, passo).max(axis=1)
    forte = np.nonzero(forca > 0.5 * forca.max())[0] / 1000 if len(forca) else np.array([])
    bipes = [b for k, b in enumerate(forte) if k == 0 or b - forte[k - 1] > 0.3]
    return [round(1000 * (b - claroes[np.argmin(np.abs(claroes - b))])) for b in bipes] if len(claroes) else []


def _som_de(video: Path, filtro: str = "anull"):
    bruto = _ffmpeg(
        "-loglevel", "error", "-i", video, "-vn", "-af", filtro, "-ac", "1", "-ar", TAXA, "-f", "f32le", "-"
    )
    return np.frombuffer(bruto.stdout, np.float32)


def volume(video: Path, t: float, dura: float, filtro: str = "anull") -> float:
    """Volume medio (dB) de um pedaco do som do Short (filtro: so de uma frequencia, por exemplo)."""
    parte = _som_de(video, filtro)[int(t * TAXA) : int((t + dura) * TAXA)]
    return round(20 * float(np.log10(max(1e-6, float(np.sqrt(np.mean(parte**2)))))), 1)


def quando_grita(video: Path, desde: float) -> float:
    """O instante em que o tom do grito (1290 Hz) comeca."""
    som = np.abs(_som_de(video, "bandpass=f=1290:width_type=q:w=8"))
    forte = np.nonzero(som[int(desde * TAXA) :] > 0.3 * som.max())[0]
    return round(desde + forte[0] / TAXA, 3)


def quando_abre_a_boca(video: Path, desde: float, fps: int = 30) -> float:
    """O instante do primeiro quadro com a boca aberta (a caixa preta no rosto, com a camera em cima)."""
    bruto = _ffmpeg("-loglevel", "error", "-ss", desde, "-i", video, "-t", "3", "-an", "-vf",
                    f"fps={fps},crop=60:60:510:460,format=gray", "-f", "rawvideo", "-")  # fmt: skip
    boca = np.frombuffer(bruto.stdout, np.uint8).reshape(-1, 3600).mean(axis=1)
    return round(desde + float(np.nonzero(boca < 60)[0][0]) / fps, 3)


# ------------------------------------------------------------------ gerar com o codigo de uma versao
def instalar(base: Path, app: Path, config: dict | None = None) -> dict:
    """Uma copia do Studio "instalada" em base, com a pasta de dados dela. Devolve {"codigo", "env", "dados"}."""
    codigo = base / "programa" / "ferramentas"
    if not codigo.exists():
        shutil.copytree(app, codigo, ignore=shutil.ignore_patterns("__pycache__"))
        (codigo / "APP_INSTALADO").write_text("teste", encoding="utf-8")
    dados = base / "localappdata" / "FamosoZora Studio"
    (dados / "configuracoes").mkdir(parents=True, exist_ok=True)
    (dados / "ajustes.json").write_text(json.dumps({"pasta_trabalho": str(base / "trabalho")}), encoding="utf-8")
    padrao = {"dispositivo": "cpu", "codificar_na_gpu": False, "layout": "camera", "camera_area": CAMERA,
              "retranscrever_cortes": "false", "cor_por_falante": False, "musica": "", "qualidade_crf": 23}  # fmt: skip
    (dados / "configuracoes" / "config.json").write_text(json.dumps({**padrao, **(config or {})}), encoding="utf-8")
    env = dict(os.environ, LOCALAPPDATA=str(base / "localappdata"), PYTHONIOENCODING="utf-8")
    return {"codigo": codigo, "env": env, "dados": dados}


def gerar(amb: dict, pasta: Path, *args) -> tuple:
    """(o que o programa escreveu, segundos que levou)."""
    t = time.time()
    r = subprocess.run([sys.executable, "-m", "shorts.gerar_shorts", str(pasta), *map(str, args)], cwd=amb["codigo"],
                       env=amb["env"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=900)  # fmt: skip
    saida = r.stdout + r.stderr
    assert r.returncode == 0 and "Traceback" not in saida and "[ERRO]" not in saida, saida[-4000:]
    return saida, time.time() - t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codigo", required=True, help="a pasta app da versao a medir")
    ap.add_argument("--pasta", required=True, help="onde gerar (o video de amostra e refeito so se faltar)")
    ap.add_argument("--so", type=int, default=0)
    ap.add_argument("--config", default="{}")
    ap.add_argument("--tempos", default="", help="instantes da folha de quadros, separados por virgula")
    op = ap.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
    base = Path(op.pasta).resolve()
    amb = instalar(base, Path(op.codigo).resolve(), json.loads(op.config))
    video = base / "amostra.mp4"
    if not video.exists():
        video_de_amostra(video)
    pasta = base / "trabalho" / "shorts" / "amostra"
    cortes = cortes_de_amostra()
    projeto(pasta, video, cortes[op.so - 1 : op.so] if op.so else cortes)
    for velho in (pasta / "prontos").glob("*.mp4"):
        velho.unlink()
    saida, segundos = gerar(amb, pasta)
    print(saida)
    from qualidade.medidas import folha_de_quadros

    for short in sorted((pasta / "prontos").glob("*.mp4")):
        m = medir(short)
        print(json.dumps({"short": short.name, **m}, ensure_ascii=False))
        tempos = [float(x) for x in op.tempos.split(",")] if op.tempos else list(np.linspace(0, m["video"] - 0.05, 16))
        folha_de_quadros(short, tempos, base / f"{short.stem}.png", colunas=8, largura=216)
    print(f"tempo de geracao: {segundos:.1f}s")


if __name__ == "__main__":
    main()
