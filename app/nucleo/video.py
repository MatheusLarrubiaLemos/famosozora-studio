# Tudo que conversa com o ffmpeg: achar o programa, medir o video (duracao, tamanho, fps),
# tirar o audio e montar o enquadramento 9:16 dos Shorts.
import os
import subprocess
from pathlib import Path

from nucleo.comum import PASTA_BIN, pausar_e_sair

LARG, ALT = 1080, 1920  # tamanho dos Shorts (9:16)
# sem janela preta piscando: quando quem chama e uma tela (pythonw), cada ffprobe/ffmpeg abria uma janelinha
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def achar_programa(nome: str) -> str:
    from shutil import which

    for ext in (".exe", ""):
        if (PASTA_BIN / f"{nome}{ext}").exists():
            return str(PASTA_BIN / f"{nome}{ext}")
    caminho = which(nome)
    if caminho:
        return caminho
    links = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / f"{nome}.exe"
    if links.exists():
        return str(links)
    print(f"\n[ERRO] Nao encontrei o {nome}. Instale o FamosoZora Studio de novo (o {nome} vem junto);")
    print('       no modo desenvolvedor, abra o "Studio (modo desenvolvedor).bat".')
    pausar_e_sair(1)


def duracao_video(video: Path) -> float:
    ffprobe = achar_programa("ffprobe")
    r = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(video)],
        capture_output=True,
        text=True,
        creationflags=SEM_JANELA,
    )
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def ficha_do_video(video: Path) -> dict | None:
    """{duracao, largura, altura, fps, faixas_de_som} numa leitura so do ffprobe, ou None se nao da para ler (gravacao pela
    metade ou estragada). Largura e altura como aparecem na tela (video de celular vem "deitado", com a rotacao)."""
    import json

    cmd = [achar_programa("ffprobe"), "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(video)]
    try:
        r = subprocess.run(cmd, capture_output=True, creationflags=SEM_JANELA, timeout=120)
        dados = json.loads(r.stdout.decode("utf-8", "replace") or "{}")
        v = next(s for s in dados.get("streams") or [] if s.get("codec_type") == "video"
                 and not (s.get("disposition") or {}).get("attached_pic"))  # fmt: skip
        duracao = float((dados.get("format") or {}).get("duration") or v.get("duration") or 0)
        n, d = (v.get("avg_frame_rate") or "0/1").split("/")
        largura, altura = int(v["width"]), int(v["height"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, StopIteration, TypeError):
        return None
    giro = next((abs(int(float(x["rotation"]))) for x in v.get("side_data_list") or [] if "rotation" in x), 0)
    if giro % 180 == 90:
        largura, altura = altura, largura
    if duracao <= 0 or largura <= 0:
        return None
    return {"duracao": duracao, "largura": largura, "altura": altura,
            "fps": round(float(n) / float(d), 2) if float(d) else 0.0,
            "faixas_de_som": sum(1 for s in dados["streams"] if s.get("codec_type") == "audio")}  # fmt: skip


def tem_audio(video: Path) -> bool:
    """O video tem faixa de som? Se nao deu para medir, responde que sim (quem chama segue como sempre)."""
    r = subprocess.run([achar_programa("ffprobe"), "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of",
                        "csv=p=0", str(video)], capture_output=True, text=True, creationflags=SEM_JANELA)  # fmt: skip
    return bool(r.stdout.strip()) or r.returncode != 0


def dimensoes_video(video: Path) -> tuple[int, int]:
    ffprobe = achar_programa("ffprobe")
    r = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0:s=x",
            str(video),
        ],
        capture_output=True,
        text=True,
        creationflags=SEM_JANELA,
    )
    try:
        w, h = r.stdout.strip().split("x")[:2]
        return int(w), int(h)
    except Exception:
        return 1920, 1080


def som_no_tempo(taxa: int) -> str:
    """Filtro que poe o som no relogio do video: o que falta vira silencio (som que comeca depois da imagem, ou live que
    perdeu 1 s de som no meio). Sem ele o ffmpeg emenda o que tem, e dali em diante o som fica adiantado (1.21.0)."""
    return f"aresample={int(taxa)}:async=1:min_hard_comp=0.03:first_pts=0"


def misturar(sons: list, amostras: int | None = None) -> str:
    """Filtro que mistura sons (["[voz]", "[efeito]"]) sem perder o fim. Quando uma entrada acaba e o mesmo comando
    tambem cuida da imagem, o amix do ffmpeg joga fora o que ainda nao misturou: sumia 0,1 s da fala no fim do Short
    (1.21.0). Aqui nenhuma entrada acaba (silencio de sobra em todas) e o corte vem depois, na amostra certa. Sem
    "amostras", quem chama TEM que cortar em seguida (atrim), senao o som nao acaba nunca."""
    nomes = ["".join(c if c.isalnum() else "_" for c in s.strip("[]")) + "_ch" for s in sons]
    cheios = "".join(f"{s}apad[{n}];" for s, n in zip(sons, nomes))
    corte = f",atrim=end_sample={int(amostras)}" if amostras else ""
    return f"{cheios}{''.join(f'[{n}]' for n in nomes)}amix=inputs={len(nomes)}:duration=longest:normalize=0{corte}"


def extrair_audio(video: Path, inicio: float | None = None, duracao: float | None = None):
    """Audio 16 kHz mono como numpy float32 (sem depender do PyAV)."""
    import numpy as np

    ffmpeg = achar_programa("ffmpeg")
    cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error"]
    if inicio is not None:
        cmd += ["-ss", f"{max(0.0, inicio):.3f}"]
    cmd += ["-i", str(video)]
    if duracao is not None:
        cmd += ["-t", f"{duracao:.3f}"]
    cmd += ["-map", "0:a:0", "-vn", "-af", som_no_tempo(16000), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"]
    r = subprocess.run(cmd, capture_output=True, creationflags=SEM_JANELA)
    erro = r.stderr.decode("utf-8", "ignore")
    if "matches no streams" in erro:
        raise RuntimeError("o vídeo não tem som (nenhuma trilha de áudio)")
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError("ffmpeg nao conseguiu extrair o audio: " + erro[-300:])
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def _crop_area(area, src_w: int, src_h: int) -> str:
    """area = [x, y, w, h] normalizados (0 a 1). Retorna 'crop=w:h:x:y' em pixels pares."""
    x, y, w, h = area
    pw = max(2, int(w * src_w) // 2 * 2)
    ph = max(2, int(h * src_h) // 2 * 2)
    px = min(max(0, int(x * src_w)), src_w - pw)
    py = min(max(0, int(y * src_h)), src_h - ph)
    return f"crop={pw}:{ph}:{px}:{py}"


def _encher(larg: int, alt: int, s: str, inteiro=False) -> str:
    """Filtro que faz a imagem encher larg x alt, cortando o que sobra dos lados. inteiro = nada e cortado: ela aparece toda,
    com a propria imagem desfocada atras."""
    cheio = f"scale={larg}:{alt}:force_original_aspect_ratio=increase,crop={larg}:{alt}"
    if not inteiro:
        return cheio
    return (
        f"split=2[ta{s}][tb{s}];[ta{s}]{cheio},boxblur=20:2,eq=brightness=-0.10[tf{s}];"
        f"[tb{s}]scale={larg}:{alt}:force_original_aspect_ratio=decrease:force_divisible_by=2[tj{s}];"
        f"[tf{s}][tj{s}]overlay=(W-w)/2:(H-h)/2"
    )


def filtro_layout(
    cfg: dict, src_w: int, src_h: int, larg: int = 1080, alt: int = 1920, entrada: str = "0:v", sufixo: str = ""
) -> str:
    """Monta o filtro de video 9:16 (sem o rotulo de saida).
    So o render dos Shorts usa (1.22.0): layout "jogo" = so o pedaco "gameplay_area", na tela inteira; "jogo_inteiro" =
    esse pedaco aparece todo, sem cortar os lados, com ele mesmo desfocado atras."""
    s = sufixo
    layout = cfg.get("layout", "desfocado")
    if layout == "camera" and cfg.get("camera_area"):
        hc = int(cfg.get("altura_camera", 600)) // 2 * 2
        hj = alt - hc
        cam = _crop_area(cfg["camera_area"], src_w, src_h)
        jogo = _crop_area(cfg["gameplay_area"], src_w, src_h) + "," if cfg.get("gameplay_area") else ""
        return (
            f"[{entrada}]split=2[c{s}][g{s}];"
            f"[c{s}]{cam},scale={larg}:{hc}:force_original_aspect_ratio=increase,crop={larg}:{hc},setsar=1[cam{s}];"
            f"[g{s}]{jogo}{_encher(larg, hj, s, cfg.get('jogo_inteiro'))},setsar=1[jogo{s}];"
            f"[cam{s}][jogo{s}]vstack=inputs=2"
        )
    if layout == "jogo" and cfg.get("gameplay_area"):
        jogo = _crop_area(cfg["gameplay_area"], src_w, src_h)
        return f"[{entrada}]{jogo},{_encher(larg, alt, s, cfg.get('jogo_inteiro'))}"
    if layout == "recorte":
        return f"[{entrada}]scale=-2:{alt},crop={larg}:{alt}"
    return (
        f"[{entrada}]split=2[a{s}][b{s}];"
        f"[a{s}]scale={larg}:{alt}:force_original_aspect_ratio=increase,crop={larg}:{alt},"
        f"boxblur=20:2,eq=brightness=-0.10[fundo{s}];"
        f"[b{s}]scale={larg}:-2[frente{s}];"
        f"[fundo{s}][frente{s}]overlay=(W-w)/2:(H-h)/2"
    )


def fps_video(video: Path) -> str:
    """Quadros por segundo do video (ex.: '60' ou '30000/1001'); a transicao suave precisa disso."""
    try:
        r = subprocess.run(
            [
                achar_programa("ffprobe"),
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=r_frame_rate",
                "-of",
                "default=nw=1:nk=1",
                str(video),
            ],
            capture_output=True,
            text=True,
            creationflags=SEM_JANELA,
        )
        fr = r.stdout.strip().splitlines()[0]
        n, d = (fr.split("/") + ["1"])[:2]
        if 10 <= float(n) / float(d) <= 120:
            return fr
    except Exception:
        pass
    return "30"


def tem_placa_nvidia() -> bool:
    """True se o PC tem placa NVIDIA (procura o programa nvidia-smi, que vem com o driver)."""
    from shutil import which

    sistema = Path(os.environ.get("SystemRoot", "")) / "System32" / "nvidia-smi.exe"
    return bool(which("nvidia-smi")) or sistema.exists()


def codificador_funciona(ffmpeg, args: list, tamanho: str) -> bool:
    """Teste de verdade: codifica uns quadros nesse tamanho, com exatamente os argumentos que o render vai usar."""
    try:
        r = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color=c=black:s={tamanho}:d=0.3",
                *args,
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            timeout=60,
            creationflags=SEM_JANELA,
        )
        return r.returncode == 0
    except Exception:
        return False


def placa_desligada(cfg: dict) -> bool:
    """ "codificar_na_gpu": false no config.json = nada de placa de video, so o processador."""
    return str(cfg.get("codificar_na_gpu", "auto")).lower() in ("false", "nao", "não", "0", "off")


def nvenc_funciona(ffmpeg, cfg: dict, args_nvenc: list, tamanho: str) -> bool:
    """Testa de verdade se a placa NVIDIA consegue montar video (NVENC). Avisa quando a placa existe e falha."""
    if placa_desligada(cfg):
        return False
    if codificador_funciona(ffmpeg, args_nvenc, tamanho):
        return True
    if tem_placa_nvidia():
        print("[AVISO] Achei uma placa NVIDIA, mas ela nao aceitou montar o video (driver antigo?).")
        print("        Vou usar o processador. Atualizar o driver da NVIDIA deixa isso mais rapido.\n")
    return False
