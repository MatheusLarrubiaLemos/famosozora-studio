# A escolha do codificador de video: placa NVIDIA (nvenc), placa Intel (qsv) ou processador (x264). Cada placa so
# vale depois de um teste de verdade, no tamanho do video que vai sair; se o render falhar no meio, quem chamou
# refaz no x264.
#
# A placa Intel nao vira padrao sozinha ("codificador_intel": "medir"): primeiro este PC precisa ser medido, com
#     python -m nucleo.codificador --medir <um video>
# que codifica o mesmo trecho no x264 (do jeito de hoje) e no Intel, compara tempo, tamanho e qualidade (SSIM, e VMAF
# se o ffmpeg tiver) e anota em codificador_intel.json se o Intel passou, e com qual ajuste de qualidade.
#
# Qualidade constante no qsv ("-global_quality", 1 a 51, menor = melhor; vira o modo ICQ, ou LA_ICQ com -look_ahead):
# doc/encoders.texi do FFmpeg, secao "QSV Encoders", e libavcodec/qsvenc.c (select_rc_mode).
import argparse
import re
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

from nucleo import video
from nucleo.comum import DADOS_APP, carregar_config, gravar_json, ler_json, rodar
from nucleo.video import SEM_JANELA, achar_programa

VERSAO = 1
ARQ_MEDICAO = DADOS_APP / "codificador_intel.json"
PERFIS = ("shorts", "episodio")
AJUSTES = (-5, -3, -1, 1)  # -global_quality testados na medicao, somados ao crf do x264
PRESETS_QSV = ("veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow")
NOMES = {"nvenc": "PLACA DE VIDEO (NVENC)", "qsv": "PLACA INTEL (QSV)"}


def nome(cod: str, preset_x264: str = "") -> str:
    """O nome que aparece na tela."""
    return NOMES.get(cod) or ("PROCESSADOR (x264 " + preset_x264).strip() + ")"


def medicao(perfil: str) -> dict:
    dados = ler_json(ARQ_MEDICAO, {}) or {}
    if dados.get("versao") != VERSAO:
        return {}
    return (dados.get("perfis") or {}).get(perfil) or {}


def args_qsv(crf, preset: str, cfg: dict, perfil: str, ajuste: int | None = None, perfil_h264="high") -> list:
    """Os argumentos do h264_qsv. ajuste = o que a medicao aprovou para este perfil (somado ao crf)."""
    if ajuste is None:
        ajuste = int(medicao(perfil).get("ajuste") or 0)
    preset = str(preset) if str(preset) in PRESETS_QSV else "veryfast"  # ultrafast e superfast nao existem no qsv
    qualidade = max(1, min(51, int(crf) + ajuste))
    args = ["-c:v", "h264_qsv", "-preset", preset, "-global_quality", str(qualidade)]
    if cfg.get("codificador_intel_look_ahead", False):
        args += ["-look_ahead", "1"]
    if perfil_h264:
        args += ["-profile:v", perfil_h264]
    return [*args, "-pix_fmt", "nv12"]


def intel_liberado(cfg: dict, perfil: str) -> bool:
    """A chave "codificador_intel" deixa usar a placa Intel? (nao diz se ela funciona)."""
    modo = str(cfg.get("codificador_intel", "medir")).strip().lower()
    if video.placa_desligada(cfg) or modo in ("nunca", "false", "nao", "não", "0", "off"):
        return False
    return modo == "sempre" or bool(medicao(perfil).get("aprovado"))


def escolher(ffmpeg, cfg: dict, args_de, tamanho: str, perfil: str = "episodio", nvenc=None) -> str:
    """ "nvenc" -> "qsv" -> "x264". args_de(cod) = os argumentos que o render vai usar; nvenc = o teste da NVIDIA de
    quem chamou (padrao: video.nvenc_funciona)."""
    if nvenc() if nvenc else video.nvenc_funciona(ffmpeg, cfg, args_de("nvenc"), tamanho):
        return "nvenc"
    if intel_liberado(cfg, perfil):
        if video.codificador_funciona(ffmpeg, args_de("qsv"), tamanho):
            return "qsv"
        print("[AVISO] A placa Intel não aceitou montar o vídeo; vou usar o processador.", flush=True)
    return "x264"


# ------------------------------------------------------------------ medicao
def _rodar(cmd: list) -> str:
    r = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=SEM_JANELA
    )
    if r.returncode != 0:
        raise RuntimeError((r.stderr or "")[-400:])
    return r.stderr or ""


def ler_nota(saida: str, qual: str) -> float | None:
    """A nota que o filtro ssim ou libvmaf escreve no fim."""
    achou = re.findall(r"SSIM .*All:([0-9.]+)" if qual == "ssim" else r"VMAF score:\s*([0-9.]+)", saida)
    return float(achou[-1]) if achou else None


def _tem_vmaf(ffmpeg) -> bool:
    r = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True, creationflags=SEM_JANELA)
    return " libvmaf " in (r.stdout or "")


def _medir_um(ffmpeg, referencia: Path, saida: Path, args: list, vmaf: bool) -> dict:
    antes = time.perf_counter()
    _rodar([ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-i", str(referencia), "-an", *args,
            str(saida)])  # fmt: skip
    out = {"tempo_s": round(time.perf_counter() - antes, 2), "bytes": saida.stat().st_size}
    for qual, filtro in (("ssim", "ssim"), ("vmaf", "libvmaf")):
        if qual == "vmaf" and not vmaf:
            continue
        lavfi = f"[0:v]setpts=PTS-STARTPTS,format=yuv420p[a];[1:v]setpts=PTS-STARTPTS,format=yuv420p[b];[a][b]{filtro}"
        texto = _rodar([ffmpeg, "-hide_banner", "-nostdin", "-nostats", "-i", str(saida), "-i", str(referencia),
                        "-lavfi", lavfi, "-f", "null", "-"])  # fmt: skip
        out[qual] = ler_nota(texto, qual)
    saida.unlink(missing_ok=True)  # arquivo temporario nosso
    return out


def aprovar(x264: dict, tentativas: list, cfg: dict) -> dict:
    """Passa quem tem SSIM igual ou melhor que o do x264 (menos a folga), no mesmo tamanho aproximado, e e mais
    rapido que ele. Entre os que passam fica o menor arquivo. tentativas = [{"ajuste", "tempo_s", "bytes", "ssim"}]."""
    folga = float(cfg.get("codificador_intel_folga_ssim", 0.003))
    maior = float(cfg.get("codificador_intel_folga_tamanho", 1.25)) * x264["bytes"]
    bons = [t for t in tentativas if t.get("ssim") is not None and x264.get("ssim") is not None
            and t["ssim"] >= x264["ssim"] - folga and t["bytes"] <= maior and t["tempo_s"] < x264["tempo_s"]]  # fmt: skip
    if not bons:
        return {"aprovado": False, "ajuste": 0}
    return {"aprovado": True, "ajuste": min(bons, key=lambda t: t["bytes"])["ajuste"]}


def _opcoes_de_hoje(perfil: str) -> tuple:
    """(a funcao de argumentos que o render usa, crf, preset) de cada uso."""
    cfg = carregar_config()
    if perfil == "shorts":
        from shorts.montagem import args_video

        return args_video, int(cfg["qualidade_crf"]), "medium"
    from videos_longos.editar_episodio import args_video

    return args_video, int(cfg.get("episodio_crf", 20)), str(cfg.get("episodio_preset", "veryfast"))


def medir(arquivo: Path, segundos: float = 20.0, inicio: float | None = None) -> dict:
    """Mede x264, NVENC (se funcionar) e o Intel (se funcionar) no mesmo trecho e grava a aprovacao do Intel."""
    arquivo = Path(arquivo)
    if not arquivo.is_file():
        raise RuntimeError(f"Não achei o vídeo {arquivo}")
    ffmpeg, cfg = achar_programa("ffmpeg"), carregar_config()
    dur = video.duracao_video(arquivo)
    inicio = max(0.0, (dur - segundos) * 0.4) if inicio is None else inicio
    vmaf = _tem_vmaf(ffmpeg)
    perfis = {}
    with tempfile.TemporaryDirectory(prefix="medir_codificador_") as tmp:
        referencia = Path(tmp) / "referencia.mkv"
        print(f"Separando {segundos:.0f} s do vídeo (a partir de {inicio:.0f} s)...", flush=True)
        _rodar([ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{inicio:.2f}", "-i",
                str(arquivo), "-t", f"{segundos:.2f}", "-map", "0:v:0", "-an", "-c:v", "libx264", "-preset",
                "ultrafast", "-qp", "0", "-pix_fmt", "yuv420p", str(referencia)])  # fmt: skip
        tamanho = "x".join(str(n) for n in video.dimensoes_video(referencia))
        saida = Path(tmp) / "teste.mp4"
        passos, feitos = len(PERFIS) * (len(AJUSTES) + 1), 0
        for n, perfil in enumerate(PERFIS):
            args_de, crf, preset = _opcoes_de_hoje(perfil)
            feitos = n * (len(AJUSTES) + 1)
            print(f"Medindo a placa Intel  {100 * feitos / passos:.0f}%", flush=True)
            print(f"\n== {perfil} (crf {crf}, {preset})", flush=True)
            x264 = _medir_um(ffmpeg, referencia, saida, args_de("x264"), vmaf)
            _mostrar("x264 (hoje)", x264)
            tentativas = []
            for ajuste in AJUSTES:
                qsv = args_qsv(crf, preset, cfg, perfil, ajuste)
                if not video.codificador_funciona(ffmpeg, qsv, tamanho):
                    print("placa Intel: não funciona neste PC (fica o x264).", flush=True)
                    break
                t = {"ajuste": ajuste, **_medir_um(ffmpeg, referencia, saida, qsv, vmaf)}
                tentativas.append(t)
                _mostrar(f"Intel (qualidade {crf + ajuste})", t)
                print(f"Medindo a placa Intel  {100 * (feitos + 1 + len(tentativas)) / passos:.0f}%", flush=True)
            perfis[perfil] = {**aprovar(x264, tentativas, cfg), "crf": crf, "preset": preset, "x264": x264,
                              "intel": tentativas}  # fmt: skip
            if video.codificador_funciona(ffmpeg, args_de("nvenc"), tamanho):  # so para comparar
                perfis[perfil]["nvenc"] = _medir_um(ffmpeg, referencia, saida, args_de("nvenc"), vmaf)
                _mostrar("NVENC", perfis[perfil]["nvenc"])
            if tentativas:
                print("Intel APROVADO" if perfis[perfil]["aprovado"] else "Intel reprovado: fica o x264.")
    dados = {"versao": VERSAO, "quando": datetime.now().strftime("%Y-%m-%d %H:%M"), "segundos": segundos,
             "tamanho": tamanho, "perfis": perfis}  # fmt: skip
    ARQ_MEDICAO.parent.mkdir(parents=True, exist_ok=True)
    gravar_json(ARQ_MEDICAO, dados)
    return dados


def video_para_medir() -> Path | None:
    """Um video do canal: o mais novo da pasta de videos ou, se ela estiver vazia, o do projeto mexido por ultimo."""
    from nucleo.comum import EXTENSOES_VIDEO, PASTA_SHORTS, PASTA_VIDEOS

    def data(p):
        return p.stat().st_mtime

    candidatos = [p for p in PASTA_VIDEOS.glob("*") if p.is_file() and p.suffix.lower() in EXTENSOES_VIDEO]
    if candidatos:
        return max(candidatos, key=data)
    for info in sorted(PASTA_SHORTS.glob("*/projeto.json"), key=data, reverse=True):
        arq = str((ler_json(info, {}) or {}).get("video") or "")
        if arq and Path(arq).is_file():
            return Path(arq)
    return None


def resumo(cfg: dict | None = None) -> str:
    """O resultado da medicao deste PC numa frase, para a tela de Configuracoes."""
    cfg = cfg if cfg is not None else carregar_config()
    if video.tem_placa_nvidia() and not video.placa_desligada(cfg):
        return "Este PC tem placa NVIDIA: o Studio usa ela, e a da Intel não faz falta."
    dados = ler_json(ARQ_MEDICAO, {}) or {}
    perfis = (dados.get("perfis") or {}) if dados.get("versao") == VERSAO else {}
    if not perfis:
        return "Ainda não medida: por enquanto os vídeos são montados no processador."
    if not any(p.get("intel") for p in perfis.values()):
        return f"Medida em {dados.get('quando')}: a placa Intel não funciona neste PC (fica o processador)."
    partes = []
    for perfil, texto in (("shorts", "Shorts"), ("episodio", "vídeo longo")):
        p = perfis.get(perfil) or {}
        if p.get("aprovado"):
            usado = next((t for t in p["intel"] if t["ajuste"] == p["ajuste"]), p["intel"][0])
            vezes = p["x264"]["tempo_s"] / max(0.01, usado["tempo_s"])
            partes.append(f"{texto}: aprovada ({vezes:.1f} vezes mais rápida)".replace(".", ","))
        else:
            partes.append(f"{texto}: reprovada, fica o processador")
    return f"Medida em {dados.get('quando')}. " + "; ".join(partes) + "."


def _mostrar(rotulo: str, r: dict):
    nota = f"   SSIM {r['ssim']:.4f}" if r.get("ssim") is not None else ""
    nota += f"   VMAF {r['vmaf']:.1f}" if r.get("vmaf") is not None else ""
    print(f"{rotulo:<24} {r['tempo_s']:>7.1f} s {r['bytes'] / 1e6:>7.1f} MB{nota}", flush=True)


def main():
    p = argparse.ArgumentParser(prog="python -m nucleo.codificador")
    p.add_argument("--medir", required=True, type=Path, help="um vídeo do canal")
    p.add_argument("--segundos", type=float, default=20.0)
    p.add_argument("--inicio", type=float, default=None)
    a = p.parse_args()
    medir(a.medir, a.segundos, a.inicio)
    print(f"\nAnotado em {ARQ_MEDICAO}\n{resumo()}")


if __name__ == "__main__":
    rodar(main)
