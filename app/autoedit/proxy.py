# Versao LEVE da live para o editor (Fase 1A): 540p, H.264, quadro-chave a cada 0,5 s (pular para qualquer ponto e
# instantaneo), audio AAC. Placa NVIDIA = le, diminui e grava na placa (CUDA + NVENC; se falhar, so grava na placa);
# sem placa = x264 "veryfast". O original so e usado para exportar.
# Junto, as MINIATURAS da timeline: uma a cada 5 s, em folhas de 10x10 (analise\miniaturas\folha_001.jpg...).
# Tudo fica em <projeto>\analise\. Se o video original mudar, refaz.
# A tela "Liberar espaco" pode mandar a versao leve e as miniaturas para a Lixeira (a "copia leve do editor"): o
# editor refaz as duas sozinho quando abre a live (python -m autoedit.proxy <pasta do projeto>).
# 1.19.3: no "Transcrever + analisar", a versao leve comeca JUNTO com a transcricao (VersaoLeveAdiantada): ela nao
# precisa do texto, e na placa NVIDIA quem grava o video (NVENC) e uma parte do chip separada da que roda o Whisper.
import os
import subprocess
import sys
import threading
from pathlib import Path

from autoedit.base import SEM_JANELA, Cancelado, assinatura, calado, progresso
from nucleo import codificador
from nucleo.comum import carregar_config, gravar_json, ler_json, rodar
from nucleo.registro import registrar
from nucleo.video import achar_programa, nvenc_funciona

VERSAO = 1
VERSAO_MINI = 2  # 2 = miniaturas em PNG
ALTURA = 540
QPS_PROXY = 30
MINI_A_CADA = 5.0  # segundos entre miniaturas
MINI_LARG, MINI_ALT = 160, 90
MINI_COLUNAS = MINI_LINHAS = 10


def arq_proxy(pasta_analise: Path) -> Path:
    return Path(pasta_analise) / "proxy.mp4"


def mp4_inteiro(arq: Path) -> bool:
    """O MP4 foi gravado ate o fim? O indice dele (a caixa "moov") so e escrito quando a gravacao acaba: arquivo sem ela, ou com
    uma caixa que passa do fim do arquivo, ficou pela metade e nao abre em lugar nenhum. So le os cabecalhos (rapido)."""
    try:
        tamanho, pos, tem_indice = Path(arq).stat().st_size, 0, False
        with open(arq, "rb") as f:
            while pos + 8 <= tamanho:
                f.seek(pos)
                cab = f.read(16)
                caixa, nome = int.from_bytes(cab[:4], "big"), cab[4:8]
                if caixa == 1:  # caixa grande: o tamanho vem nos 8 bytes seguintes
                    caixa = int.from_bytes(cab[8:16], "big")
                elif caixa == 0:  # vai ate o fim do arquivo
                    caixa = tamanho - pos
                if caixa < 8 or pos + caixa > tamanho:
                    return False
                tem_indice = tem_indice or nome == b"moov"
                pos += caixa
        return tem_indice
    except OSError:
        return False


def proxy_pronto(pasta_analise: Path, video: Path) -> bool:
    info = ler_json(Path(pasta_analise) / "proxy.json", {}) or {}
    return (info.get("versao") == VERSAO and info.get("assinatura") == assinatura(video)
            and mp4_inteiro(arq_proxy(pasta_analise)))  # fmt: skip


def copia_estragada(pasta_analise: Path) -> bool:
    """A versao leve esta no lugar, mas nao abre (ficou pela metade)."""
    arq = arq_proxy(pasta_analise)
    return arq.exists() and not mp4_inteiro(arq)


def _args_video(cod: str, cfg: dict | None = None) -> list:
    gop = str(int(QPS_PROXY / 2))  # quadro-chave a cada 0,5 s
    if cod == "qsv":
        return [*codificador.args_qsv(26, "veryfast", cfg or carregar_config(), "episodio", perfil_h264=None),
                "-g", gop]  # fmt: skip
    if cod == "nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p3", "-cq", "28", "-b:v", "0", "-g", gop]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-g", gop, "-keyint_min", gop, "-sc_threshold", "0"]


def _rodar(cmd: list, dur: float, etapa, nome: str, cancelar) -> int:
    p = subprocess.Popen(cmd + ["-progress", "pipe:1", "-nostats"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace", creationflags=SEM_JANELA)  # fmt: skip
    try:
        for linha in p.stdout:
            if cancelar is not None and cancelar():
                p.kill()
                raise Cancelado()
            if linha.startswith("out_time_us="):
                try:
                    progresso(*etapa, nome, int(linha.split("=")[1]) / 1e6 / max(0.1, dur))
                except ValueError:
                    pass
        p.wait()
    finally:
        if p.poll() is None:
            p.kill()
    if p.returncode != 0:
        print(p.stderr.read()[-800:])
    return p.returncode


def gerar_proxy(video: Path, pasta_analise: Path, duracao: float, cancelar=None, etapa=(1, 1)) -> Path:
    """Cria (ou reaproveita) o proxy.mp4. Devolve o caminho. Erro = RuntimeError."""
    destino = arq_proxy(pasta_analise)
    if proxy_pronto(pasta_analise, video):
        progresso(*etapa, "Versão leve para o editor", 1.0)
        return destino
    ffmpeg = achar_programa("ffmpeg")
    cfg = carregar_config()
    cod = codificador.escolher(ffmpeg, cfg, lambda c: _args_video(c, cfg), "960x540", "episodio",
                               nvenc=lambda: nvenc_funciona(ffmpeg, cfg, _args_video("nvenc"), "960x540"))  # fmt: skip
    if cod == "x264":
        print("Sem placa NVIDIA: a versão leve é feita no processador (mais devagar).", flush=True)
    # cada processo grava no seu arquivo: a analise e o editor podem refazer a copia ao mesmo tempo, e dois ffmpeg no mesmo
    # arquivo deixavam uma copia que nao abre (issue #59)
    temp = destino.with_name(f"proxy.gerando.{os.getpid()}.mp4")
    nome = "Versão leve para o editor"

    def comando(c):
        if c == "gpu":  # 1.15.1: le, diminui e grava tudo na placa (antes so gravava: o processador era o gargalo)
            entrada = ["-hwaccel", "cuda", "-hwaccel_output_format", "cuda", "-i", str(video)]
            filtro = f"scale_cuda=-2:min({ALTURA}\\,ih):format=yuv420p,fps={QPS_PROXY}"
        else:
            entrada = ["-i", str(video)]
            formato = "nv12" if c == "qsv" else "yuv420p"
            filtro = f"scale=-2:min({ALTURA}\\,ih),fps={QPS_PROXY},format={formato}"
        return [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", *entrada,
                "-map", "0:v:0", "-map", "0:a:0?", "-vf", filtro, *_args_video("nvenc" if c == "gpu" else c, cfg),
                "-c:a", "aac", "-b:a", "96k", "-ac", "2", "-movflags", "+faststart", str(temp)]  # fmt: skip

    # placa NVIDIA: tudo na placa -> so a gravacao na placa -> processador (cada um so se o anterior falhar)
    # placa Intel: gravacao na placa -> processador
    tentativas = {"nvenc": ["gpu", "nvenc", "x264"], "qsv": ["qsv", "x264"]}.get(cod, ["x264"])
    try:
        for k, c in enumerate(tentativas):
            if k:
                print("A placa de vídeo não aceitou esse jeito; tentando de outro (mais devagar)...", flush=True)
            temp.unlink(missing_ok=True)
            r = _rodar(comando(c), duracao, etapa, nome, cancelar)
            if r == 0 and not mp4_inteiro(temp):
                r = 1  # o ffmpeg disse que deu certo, mas o arquivo nao abre
            if r == 0:
                cod = c
                break
    except Cancelado:
        temp.unlink(missing_ok=True)
        raise
    if r != 0 or not temp.exists():
        temp.unlink(missing_ok=True)
        raise RuntimeError("não consegui criar a versão leve do vídeo (veja o studio.log).")
    temp.replace(destino)
    gravar_json(Path(pasta_analise) / "proxy.json", {"versao": VERSAO, "assinatura": assinatura(video),
                                                     "codificador": cod, "altura": ALTURA})  # fmt: skip
    progresso(*etapa, nome, 1.0)
    return destino


def pasta_miniaturas(pasta_analise: Path) -> Path:
    return Path(pasta_analise) / "miniaturas"


def gerar_miniaturas(fonte: Path, video: Path, pasta_analise: Path, duracao: float, cancelar=None,
                     etapa=(1, 1)) -> dict:  # fmt: skip
    """Folhas de miniaturas da timeline (lidas do proxy, que e rapido). Devolve o miniaturas.json."""
    pasta = pasta_miniaturas(pasta_analise)
    info_arq = pasta / "miniaturas.json"
    info = ler_json(info_arq, {}) or {}
    if info.get("versao") == VERSAO_MINI and info.get("assinatura") == assinatura(video):
        progresso(*etapa, "Miniaturas da timeline", 1.0)
        return info
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in pasta.glob("folha_*.png"):
        velho.unlink(missing_ok=True)
    ffmpeg = achar_programa("ffmpeg")
    vf = (f"fps=1/{MINI_A_CADA},scale={MINI_LARG}:{MINI_ALT}:force_original_aspect_ratio=decrease,"
          f"pad={MINI_LARG}:{MINI_ALT}:(ow-iw)/2:(oh-ih)/2,tile={MINI_COLUNAS}x{MINI_LINHAS}")  # fmt: skip
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-skip_frame", "nokey", "-i", str(fonte),
           "-an", "-vf", vf, str(pasta).replace("%", "%%") + "/folha_%03d.png"]  # fmt: skip
    if _rodar(cmd, duracao, etapa, "Miniaturas da timeline", cancelar) != 0:
        # sem quadros-chave suficientes (video original com poucos): le todos os quadros
        cmd.remove("-skip_frame")
        cmd.remove("nokey")
        if _rodar(cmd, duracao, etapa, "Miniaturas da timeline", cancelar) != 0:
            for meia in pasta.glob("folha_*.png"):
                meia.unlink(missing_ok=True)
            raise RuntimeError("não consegui criar as miniaturas da timeline.")
    info = {"versao": VERSAO_MINI, "assinatura": assinatura(video), "a_cada": MINI_A_CADA, "largura": MINI_LARG,
            "altura": MINI_ALT, "colunas": MINI_COLUNAS, "linhas": MINI_LINHAS,
            "folhas": sorted(p.name for p in pasta.glob("folha_*.png"))}  # fmt: skip
    gravar_json(info_arq, info)
    progresso(*etapa, "Miniaturas da timeline", 1.0)
    return info


def miniaturas_ou_nada(fonte: Path, video: Path, pasta_analise: Path, duracao: float, cancelar=None,
                       etapa=(1, 1)) -> dict:  # fmt: skip
    """As miniaturas sao so um enfeite da linha do tempo: se a copia leve nao deixa, tira do video original; se nem assim, segue
    sem elas. Nunca derruba a analise inteira nem a copia leve que ja ficou pronta (issue #59)."""
    for de_onde in dict.fromkeys((Path(fonte), Path(video))):
        try:
            return gerar_miniaturas(de_onde, video, pasta_analise, duracao, cancelar, etapa)
        except RuntimeError as e:
            registrar(f"cópia leve: miniaturas de {de_onde.name}", e)
    print("Fiquei sem as miniaturas da linha do tempo; o resto segue normal.", flush=True)
    progresso(*etapa, "Miniaturas da timeline", 1.0)
    return {}


def onde_esta_miniatura(info: dict, t: float):
    """(folha, x, y) da miniatura do instante t, ou None."""
    if not info or not info.get("folhas"):
        return None
    k = max(0, int(t // info["a_cada"]))
    por_folha = info["colunas"] * info["linhas"]
    f = k // por_folha
    if f >= len(info["folhas"]):
        f, k = len(info["folhas"]) - 1, por_folha * len(info["folhas"]) - 1
    resto = k % por_folha
    return info["folhas"][f], (resto % info["colunas"]) * info["largura"], (resto // info["colunas"]) * info["altura"]


def falta_copia_leve(pasta_projeto: Path, video: Path) -> bool:
    """A live ja foi analisada, mas a versao leve ou as miniaturas sumiram (foram para a Lixeira)?"""
    pa = Path(pasta_projeto) / "analise"
    if not (pa / "som.json").exists() or not Path(video).exists():
        return False  # sem analise: o "Analisar" faz tudo
    info = ler_json(pasta_miniaturas(pa) / "miniaturas.json", {}) or {}
    return not proxy_pronto(pa, video) or info.get("versao") != VERSAO_MINI or not (
        info.get("folhas") or info.get("sem_miniaturas")
    )


def refazer_copia_leve(pasta_projeto: Path, cancelar=None):
    """Refaz so a versao leve e as miniaturas (a analise, os cortes e a edicao ficam como estao)."""
    from videos_longos.pedido_edicao import info_video

    pasta_projeto = Path(pasta_projeto)
    video, dur = info_video(pasta_projeto)
    if not video.exists():
        raise RuntimeError(f"Não achei o vídeo original: {video}. Ele foi movido ou renomeado?")
    pa = pasta_projeto / "analise"
    pa.mkdir(parents=True, exist_ok=True)
    px = gerar_proxy(video, pa, dur, cancelar, (1, 2))
    if not miniaturas_ou_nada(px, video, pa, dur, cancelar, (2, 2)):
        # anota que tentou: sem isto o editor refaria a copia toda vez que abre
        gravar_json(pasta_miniaturas(pa) / "miniaturas.json", {"versao": VERSAO_MINI, "assinatura": assinatura(video),
                                                              "folhas": [], "sem_miniaturas": True})  # fmt: skip


def adiantar_durante_transcricao(cfg: dict, ffmpeg=None) -> bool:
    """Comecar a versao leve junto com a transcricao? ("autoedit_versao_leve_junto" no config.json)
    "auto" (padrao) = so com placa NVIDIA (sem placa, o processador ja esta ocupado com o Whisper);
    "sempre" = tambem no processador; "nunca" = so depois de transcrever, como antes."""
    modo = str(cfg.get("autoedit_versao_leve_junto", "auto")).strip().lower()
    if modo in ("nunca", "false", "nao", "não", "0", "off"):
        return False
    if modo in ("sempre", "true", "sim", "1", "on"):
        return True
    return nvenc_funciona(ffmpeg or achar_programa("ffmpeg"), cfg, _args_video("nvenc"), "960x540")


class VersaoLeveAdiantada:
    """Faz a versao leve numa linha de fundo enquanto a transcricao roda, sem escrever na tela (a tela mostra a
    transcricao). Depois, a etapa 1 da analise chama esperar(): mostra a % dela ate terminar."""

    def __init__(self, video: Path, pasta_analise: Path, duracao: float):
        self.video, self.pasta_analise, self.duracao = Path(video), Path(pasta_analise), duracao
        self.pasta_analise.mkdir(parents=True, exist_ok=True)
        self.fracao = 0.0
        self.erro = None
        self._parar = threading.Event()
        self._linha = threading.Thread(target=self._rodar, daemon=True, name="versao-leve")
        self._linha.start()

    def _anotar(self, fracao: float):
        self.fracao = fracao

    def _rodar(self):
        try:
            with calado(self._anotar):
                gerar_proxy(self.video, self.pasta_analise, self.duracao, self._parar.is_set)
        except Exception as e:  # inclusive Cancelado: a etapa 1 da analise tenta de novo do jeito normal
            self.erro = e

    def rodando(self) -> bool:
        return self._linha.is_alive()

    def esperar(self, etapa=(1, 1), cancelar=None):
        """Espera terminar, mostrando a % como etapa da analise. Se der erro, so avisa: a analise faz de novo."""
        while self._linha.is_alive():
            if cancelar is not None and cancelar():
                self.parar()
                raise Cancelado()
            progresso(*etapa, "Versão leve para o editor", self.fracao)
            self._linha.join(1.0)
        if self.erro is not None and not isinstance(self.erro, Cancelado):
            print(f"A versão leve feita durante a transcrição falhou ({self.erro}); faço de novo.", flush=True)

    def parar(self):
        """Para o ffmpeg (a transcricao deu erro ou foi cancelada)."""
        self._parar.set()
        self._linha.join(10)


def main():
    if len(sys.argv) < 2:
        print("Uso: python -m autoedit.proxy <pasta do projeto>")
        sys.exit(1)
    refazer_copia_leve(Path(sys.argv[1]))
    print("Pronto: a cópia leve do editor foi refeita.")


if __name__ == "__main__":
    rodar(main)
