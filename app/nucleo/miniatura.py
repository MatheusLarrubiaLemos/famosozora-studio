# Miniaturas: uma imagem pequena de cada video (para os cartoes de projeto) e a thumb do pacote de postagem.
# Tudo feito com o ffmpeg que ja vem com o programa. Se der erro, o programa segue sem a imagem.
import subprocess
from pathlib import Path

from nucleo.comum import ler_json

NOME = "miniatura.png"
LARGURA, ALTURA = 112, 63  # 16:9, cabe numa linha da lista


def ffmpeg_ou_nada():
    """Caminho do ffmpeg, ou None se nao achar (sem fechar o programa)."""
    from nucleo.video import achar_programa

    try:
        return achar_programa("ffmpeg")
    except SystemExit:
        return None


def tirar_quadro(video: Path, destino: Path, segundo: float, largura: int = 0, altura: int = 0) -> bool:
    """Salva um quadro do video como imagem. largura/altura = 0 mantem o tamanho original."""
    ffmpeg = ffmpeg_ou_nada()
    if not ffmpeg or not Path(video).exists():
        return False
    filtro = []
    if largura and altura:
        filtro = ["-vf", f"scale={largura}:{altura}:force_original_aspect_ratio=decrease,"
                         f"pad={largura}:{altura}:(ow-iw)/2:(oh-ih)/2:color=0x2B2A28"]  # fmt: skip
    destino.parent.mkdir(parents=True, exist_ok=True)
    comando = [ffmpeg, "-y", "-loglevel", "error", "-ss", f"{max(0.0, segundo):.2f}", "-i", str(video),
               "-frames:v", "1", *filtro, str(destino)]  # fmt: skip
    try:
        r = subprocess.run(comando, capture_output=True, timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and destino.exists() and destino.stat().st_size > 0


def miniatura(pasta: Path):
    """A miniatura do projeto, se ja existe."""
    arq = Path(pasta) / NOME
    return arq if arq.exists() and arq.stat().st_size > 0 else None


def video_do_projeto(pasta: Path):
    projeto = ler_json(Path(pasta) / "projeto.json", {}) or {}
    video = Path(projeto.get("video") or "")
    return video if projeto.get("video") and video.exists() else None


def primeiro_momento(pasta: Path) -> tuple:
    """(video, segundo) do momento que abre os melhores momentos de serie ou a retrospectiva; (None, 0) = nao tem."""
    projeto = ler_json(Path(pasta) / "projeto.json", {}) or {}
    roteiro = ler_json(Path(pasta) / "roteiro.json", {}) or {} if projeto.get("tipo") == "melhores_serie" else {}
    primeiro = next((m for m in roteiro.get("candidatos") or [] if m.get("id") in (roteiro.get("ordem") or [])[:1]), None)
    fonte = next((f for f in projeto.get("fontes") or [] if primeiro and f.get("ep") == primeiro.get("ep")), {})
    video = Path(str(fonte.get("arquivo") or ""))
    return (video, float(primeiro.get("pico") or primeiro["inicio"])) if fonte and video.is_file() else (None, 0.0)


def gerar_miniatura(pasta: Path):
    """Cria a miniatura do projeto (um quadro a 10% do video, no maximo no minuto 1; na serie e na retrospectiva, que
    nao tem um video so, o pico do primeiro momento do roteiro). Devolve o arquivo ou None."""
    video = video_do_projeto(pasta)
    if not video:
        video, segundo = primeiro_momento(pasta)
        return Path(pasta) / NOME if video and tirar_quadro(video, Path(pasta) / NOME, segundo, LARGURA, ALTURA) else None
    duracao = float((ler_json(Path(pasta) / "projeto.json", {}) or {}).get("duracao") or 0)
    segundo = min(60.0, duracao * 0.1) if duracao else 5.0
    arq = Path(pasta) / NOME
    return arq if tirar_quadro(video, arq, segundo, LARGURA, ALTURA) else None


# ------------------------------------------------------------------ miniatura de um video qualquer (1.13.0)
# A faixa dos proximos 7 dias (Inicio) e a revisao antes de agendar mostram um quadro de cada Short. Fica guardado
# em %LOCALAPPDATA%\FamosoZora Studio\temp\miniaturas, com um nome que muda quando o video muda.
def _arq_miniatura_video(video: Path, largura: int, altura: int, segundo: float | None = None):
    import hashlib

    from nucleo.comum import DADOS_APP

    try:
        st = Path(video).stat()
    except OSError:
        return None
    chave = f"{Path(video).resolve()}|{st.st_size}|{st.st_mtime_ns}|{largura}x{altura}"
    if segundo is not None:  # um quadro de um momento (ex.: o clipe da retrospectiva), nao o do video
        chave += f"|{float(segundo):.1f}"
    return DADOS_APP / "temp" / "miniaturas" / (hashlib.sha1(chave.encode("utf-8")).hexdigest()[:20] + ".png")


def miniatura_do_video(video: Path, largura: int, altura: int, segundo: float | None = None):
    """A miniatura deste video nesse tamanho (ou do quadro no 'segundo'), se ja foi feita (None se ainda nao)."""
    arq = _arq_miniatura_video(video, largura, altura, segundo)
    return arq if arq and arq.exists() and arq.stat().st_size > 0 else None


def gerar_miniatura_do_video(video: Path, largura: int, altura: int, segundo: float | None = None):
    """Faz a miniatura (um quadro a 1/3 do video, ou no segundo pedido). Devolve o arquivo ou None.
    Demora (ffmpeg): chamar fora da linha da tela."""
    pronta = miniatura_do_video(video, largura, altura, segundo)
    if pronta:
        return pronta
    arq = _arq_miniatura_video(video, largura, altura, segundo)
    if arq is None:
        return None
    if segundo is None:
        from nucleo.video import duracao_video

        try:
            segundo = (duracao_video(Path(video)) or 3.0) / 3
        except (Exception, SystemExit):  # sem ffprobe ou video estragado: um quadro do comeco
            segundo = 1.0
    return arq if tirar_quadro(Path(video), arq, segundo, largura, altura) else None
