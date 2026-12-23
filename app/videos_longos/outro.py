# Outro padrao no final de todo video longo. Voce coloca o seu outro (ex.: outro.mp4) na pasta outro\ da pasta
# de trabalho; no render, o Studio junta ele no fim do episodio com uma transicao curta (xfade no video e
# acrossfade no audio). Se a resolucao, o FPS ou o audio do outro forem diferentes, ele e convertido na hora para
# combinar com o episodio. Outro sem audio ganha silencio. Pasta vazia = episodio sem outro (com aviso).
import subprocess
from fractions import Fraction
from pathlib import Path

from nucleo import comum
from nucleo.comum import EXTENSOES_VIDEO
from nucleo.video import som_no_tempo

TRANSICAO = 0.6  # segundos de transicao entre o fim do episodio e o outro
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_medidos = {}  # arquivo -> (tamanho e data, o que o info_outro achou): a tela pergunta a cada clique


def achar_outro():
    """O video de outro (o primeiro em ordem alfabetica da pasta outro\\), ou None se a pasta estiver vazia."""
    pasta = comum.PASTA_OUTRO
    if not pasta.exists():
        return None
    videos = sorted(f for f in pasta.iterdir() if f.is_file() and f.suffix.lower() in EXTENSOES_VIDEO
                    and not f.name.startswith(("_", ".")))  # fmt: skip
    return videos[0] if videos else None


def _ffprobe(video: Path, *args) -> str:
    from nucleo.video import achar_programa

    try:
        ffprobe = achar_programa("ffprobe")
        r = subprocess.run([ffprobe, "-v", "error", *args, str(video)], capture_output=True, text=True, timeout=60,
                           creationflags=SEM_JANELA)  # fmt: skip
    except (OSError, SystemExit, subprocess.TimeoutExpired):
        return ""
    return (r.stdout or "").strip()


def info_outro(video: Path) -> dict | None:
    """{duracao, largura, altura, fps, tem_audio} do outro, ou None se o arquivo nao abrir."""
    from autoedit.base import assinatura

    marca, guardado = assinatura(video), _medidos.get(str(video))
    if not guardado or guardado[0] != marca:
        info = _medir_outro(video)
        if info is None:  # pode ser so o arquivo ainda sendo copiado: a proxima vez olha de novo
            return None
        _medidos[str(video)] = guardado = (marca, info)
    return dict(guardado[1])


def _medir_outro(video: Path) -> dict | None:
    dur = _ffprobe(video, "-show_entries", "format=duration", "-of", "default=nw=1:nk=1")
    dims = _ffprobe(video, "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                    "-of", "csv=p=0")  # fmt: skip
    audio = _ffprobe(video, "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0")
    try:
        largura, altura, taxa = dims.splitlines()[0].split(",")[:3]
        return {"duracao": float(dur), "largura": int(largura), "altura": int(altura),
                "fps": Fraction(taxa) if taxa and taxa != "0/0" else Fraction(30), "tem_audio": bool(audio)}  # fmt: skip
    except (ValueError, IndexError, ZeroDivisionError):
        return None


def avisos_do_outro(info: dict | None) -> list:
    if info is None:
        return ["Não consegui abrir o vídeo do outro: o episódio vai sem outro."]
    return []  # qualquer duracao serve (a tela final do YouTube fica nos ultimos 20 s, mesmo num outro longo)


def situacao(incluir: bool = True) -> tuple:
    """(arquivo ou None, info ou None, texto para mostrar na tela, tudo_certo?)."""
    if not incluir:
        return None, None, "Sem outro neste vídeo (desligado).", True
    arq = achar_outro()
    if not arq:
        return None, None, "⚠ A pasta outro está vazia: o episódio vai sem outro. Coloque o seu outro.mp4 lá.", False
    info = info_outro(arq)
    avisos = avisos_do_outro(info)
    if info is None:
        return arq, None, "⚠ " + avisos[0], False
    texto = f"Outro: {arq.name} ({info['duracao']:.0f} s)"
    if avisos:
        return arq, info, texto + "   ⚠ " + avisos[0], False
    return arq, info, texto + "  ✓", True


def juncao(n_quadros: int, fps, dur_outro: float, transicao: float = TRANSICAO) -> tuple:
    """(segundos da transicao, quadros que o outro acrescenta ao video). n_quadros = o pedaco que termina no outro: a
    transicao nunca passa da metade dele nem da metade do outro."""
    d = min(transicao, float(n_quadros / fps) / 2, dur_outro / 2)
    return d, int(round(dur_outro * fps)) - int(round(d * fps))


def comando_com_outro(ffmpeg: str, video: Path, ini: float, n_quadros: int, fps: Fraction, outro: Path, info: dict,
                      largura: int, altura: int, args_video: list, base: Path, taxa_audio: int = 48000,
                      fade_in: float = 0.0, transicao: float = TRANSICAO, continua: bool = False,
                      parado: int = 0, som_ini: float | None = None) -> tuple:  # fmt: skip
    """O ultimo trecho do episodio + o outro, com xfade (video) e acrossfade (audio), num arquivo de video e num
    .wav do mesmo tamanho (para juntar com os outros trechos sem recodificar). Devolve (comando, quadros, segundos).
    continua=True: este pedaco continua o anterior sem emenda (trecho longo dividido): o som nao tem fade no comeco.
    parado = quantos quadros o ultimo fica na tela, para a transicao nao cobrir a ultima palavra.
    som_ini = o maximo de tempo que o som leva para aparecer (a primeira palavra pode estar colada no corte)."""
    dur_viva = n_quadros / fps
    n_quadros, vivos = n_quadros + parado, n_quadros
    dur0 = n_quadros / fps
    d_outro = info["duracao"]
    d, mais = juncao(n_quadros, fps, d_outro, transicao)
    total_q = n_quadros + mais
    total = total_q / fps
    amostras = int(round(total * taxa_audio))
    fps_txt = f"{fps.numerator}/{fps.denominator}"
    entrada = "" if fade_in <= 0 else f",fade=t=in:st=0:d={fade_in:.3f}"
    aformat = f"{som_no_tempo(taxa_audio)},aformat=sample_fmts=s16:channel_layouts=stereo"
    fi = max(0.015, fade_in if som_ini is None else min(fade_in, som_ini))
    filtro = (
        f"[0:v]trim=end_frame={vivos},setpts=PTS-STARTPTS,fps={fps_txt}{entrada}"
        + (f",tpad=stop_mode=clone:stop={parado}" if parado else "")
        + ",format=yuv420p,setsar=1[v0];"
        f"[1:v]scale={largura}:{altura}:force_original_aspect_ratio=decrease,"
        f"pad={largura}:{altura}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps={fps_txt},format=yuv420p,"
        f"setpts=PTS-STARTPTS[v1];"
        f"[v0][v1]xfade=transition=fade:duration={d:.3f}:offset={float(dur0) - d:.4f}[v];"
        f"[0:a]{aformat},apad,"
        + (f"atrim=end_sample={int(round(float(dur_viva) * taxa_audio))},"
           f"afade=t=out:st={max(0.0, float(dur_viva) - 0.05):.4f}:d=0.05,apad," if parado else "")
        + f"atrim=end_sample={int(round(float(dur0) * taxa_audio))},"
        + ("anull[a0];" if continua else f"afade=t=in:st=0:d={fi:.3f}[a0];")
    )
    if info.get("tem_audio"):
        filtro += f"[1:a]{aformat},apad,atrim=end_sample={int(round(d_outro * taxa_audio))}[a1];"
    else:
        filtro += f"anullsrc=r={taxa_audio}:cl=stereo,atrim=end_sample={int(round(d_outro * taxa_audio))}[a1];"
    filtro += f"[a0][a1]acrossfade=d={d:.3f}:c1=tri:c2=tri,apad,atrim=end_sample={amostras}[a]"
    escala = fps.numerator * (1000 if fps.denominator == 1 else 1)
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{ini:.6f}",
           "-t", f"{float(dur0) + 1:.3f}", "-i", str(video), "-i", str(outro), "-filter_complex", filtro,
           "-map", "[v]", "-frames:v", str(total_q), *args_video, "-pix_fmt", "yuv420p", "-fps_mode", "cfr",
           "-r", fps_txt, "-video_track_timescale", str(escala), "-an", str(base.with_suffix(".mp4")),
           "-map", "[a]", "-vn", "-c:a", "pcm_s16le", str(base.with_suffix(".wav"))]  # fmt: skip
    return cmd, total_q, float(total)


# ------------------------------------------------------------------ achar o outro no fim de um episodio publicado
# (1.20.0, Fase 1D) Os episodios baixados do canal ja tem o outro no fim. Para os melhores momentos de serie, o
# Studio acha onde ele comeca comparando o "desenho" do volume (a envoltoria) dos ultimos segundos do episodio com
# o do outro do canal. Achou = o episodio "acaba" ali. Nao achou = usa os ultimos "duracao do outro + 2 s" e avisa.
PASSO_ENVOLTORIA = 0.05  # segundos por ponto da envoltoria
OLHAR_NO_FIM = 40.0  # quantos segundos do fim do episodio olhar
PARECIDO_MINIMO = 0.75  # correlacao minima (0 a 1) para dizer "e o outro"
FOLGA_SEM_ACHAR = 2.0  # sem achar: corta "duracao do outro" + isto


def envoltoria(video: Path, inicio: float = 0.0, duracao: float | None = None, passo: float = PASSO_ENVOLTORIA):
    """O volume (em dB) do audio a cada 'passo' segundos (numpy). Vazio se o video nao tem audio."""
    import numpy as np

    from nucleo.video import achar_programa

    taxa = 8000
    cmd = [achar_programa("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{max(0.0, inicio):.3f}"]
    if duracao is not None:
        cmd += ["-t", f"{duracao:.3f}"]
    cmd += ["-i", str(video), "-vn", "-ac", "1", "-ar", str(taxa), "-f", "s16le", "-"]
    r = subprocess.run(cmd, capture_output=True, creationflags=SEM_JANELA)
    amostras = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    n = int(round(taxa * passo))
    if len(amostras) < n:
        return np.zeros(0, dtype=np.float32)
    blocos = amostras[: len(amostras) // n * n].reshape(-1, n)
    return (20 * np.log10(np.sqrt((blocos**2).mean(axis=1)) + 1e-5)).astype(np.float32)


def onde_comeca(fim_do_episodio, env_outro) -> tuple:
    """(posicao em pontos, correlacao) do melhor encaixe do outro dentro do fim do episodio. (None, 0) = nao cabe."""
    import numpy as np

    n = len(env_outro)
    if n < 10 or len(fim_do_episodio) < n:
        return None, 0.0
    janelas = np.lib.stride_tricks.sliding_window_view(fim_do_episodio, n)
    a = janelas - janelas.mean(axis=1, keepdims=True)
    b = env_outro - env_outro.mean()
    denom = np.sqrt((a**2).sum(axis=1) * (b**2).sum())
    corr = np.where(denom > 1e-6, (a @ b) / np.maximum(denom, 1e-6), 0.0)
    k = int(np.argmax(corr))
    return k, float(corr[k])


def achar_no_fim(video: Path, duracao: float, outro: Path | None = None, info: dict | None = None,
                 inicio: float = 0.0) -> dict:  # fmt: skip
    """Onde o outro do canal comeca no fim do episodio. Devolve {"fim_util", "outro_inicio", "achou", "parecido",
    "aviso"}. fim_util = ate onde o episodio vale (sem o outro). duracao = onde o episodio acaba no arquivo;
    inicio = onde ele comeca (video juntado: cada episodio e um pedaco do arquivo)."""
    outro = outro if outro is not None else achar_outro()
    if outro is None:
        return {"fim_util": duracao, "outro_inicio": None, "achou": False, "parecido": 0.0,
                "aviso": "A pasta outro está vazia: não deu para tirar o outro do fim dos episódios."}  # fmt: skip
    info = info if info is not None else info_outro(outro)
    d_outro = float((info or {}).get("duracao") or 0)
    if d_outro <= 0:
        return {"fim_util": duracao, "outro_inicio": None, "achou": False, "parecido": 0.0,
                "aviso": "Não consegui abrir o vídeo do outro: o outro dos episódios não foi tirado."}  # fmt: skip
    olhar = min(duracao - inicio, max(OLHAR_NO_FIM, d_outro + 10))
    comeco = max(inicio, duracao - olhar)
    k, parecido = onde_comeca(envoltoria(video, comeco, duracao - comeco), envoltoria(outro))
    if k is not None and parecido >= PARECIDO_MINIMO:
        inicio = round(comeco + k * PASSO_ENVOLTORIA, 2)
        return {"fim_util": inicio, "outro_inicio": inicio, "achou": True, "parecido": round(parecido, 3), "aviso": ""}
    fim = round(max(inicio, duracao - d_outro - FOLGA_SEM_ACHAR), 2)
    return {"fim_util": fim, "outro_inicio": None, "achou": False, "parecido": round(parecido, 3),
            "aviso": f"Não achei o outro no fim do vídeo (parecido {parecido:.0%}): tirei os últimos "
                     f"{d_outro + FOLGA_SEM_ACHAR:.0f} s por garantia."}  # fmt: skip
