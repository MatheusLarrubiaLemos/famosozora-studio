# Carrega o Whisper (transcricao): usa a placa de video NVIDIA (CUDA) se o PC tiver uma; senao, o processador.
# Placa Intel (ex.: Iris) ou AMD nao acelera o faster-whisper: o log avisa e usa o processador.
import functools
import glob
import os
import site

from nucleo.comum import DADOS_APP


def _liberar_dlls_cuda():
    pastas = list(site.getsitepackages())
    try:
        pastas.append(site.getusersitepackages())
    except Exception:
        pass
    pastas.append(str(DADOS_APP / "gpu"))
    for sp in pastas:
        for b in glob.glob(os.path.join(sp, "nvidia", "*", "bin")):
            try:
                os.add_dll_directory(b)
            except Exception:
                pass
            os.environ["PATH"] = b + os.pathsep + os.environ.get("PATH", "")


_PADROES_MODELO = ["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"]


def _baixar_modelo(nome: str) -> str:
    """Baixa o modelo mostrando a barra de progresso (o faster-whisper esconde a barra).
    Se ja estiver baixado, so devolve a pasta, sem usar a internet."""
    try:
        from faster_whisper.utils import _MODELS
        from huggingface_hub import snapshot_download
    except Exception:
        return nome
    repo = _MODELS.get(nome)
    if not repo:
        return nome
    try:
        return snapshot_download(repo, allow_patterns=_PADROES_MODELO, local_files_only=True)
    except Exception:
        pass
    print(f"Baixando o modelo {nome} (so na primeira vez; pode ter alguns GB, aguarde)...")
    return snapshot_download(repo, allow_patterns=_PADROES_MODELO)


def _cuda_disponivel() -> bool:
    """True se o PC tem placa NVIDIA (CUDA). Placa Intel ou AMD nao conta: o faster-whisper so acelera com CUDA."""
    from nucleo.video import tem_placa_nvidia

    if tem_placa_nvidia():
        return True
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def _perguntar_windows(comando: str) -> list[str]:
    """Roda um comando do PowerShell (escondido) e devolve as linhas da resposta. Fora do Windows: lista vazia."""
    if os.name != "nt":
        return []
    import subprocess

    from nucleo.video import SEM_JANELA

    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", comando], capture_output=True, text=True,
                           timeout=15, creationflags=SEM_JANELA)  # fmt: skip
        return [linha.strip() for linha in r.stdout.splitlines() if linha.strip()]
    except Exception:
        return []


def placas_sem_suporte() -> list[str]:
    """Os nomes das placas de video que nao sao NVIDIA (ex.: "Intel(R) Iris(R) Xe Graphics"), so para avisar no log."""
    nomes = _perguntar_windows("(Get-CimInstance Win32_VideoController).Name")
    ignorar = ("nvidia", "microsoft basic", "remote", "virtual", "parsec", "displaylink")
    return [n for n in nomes if not any(x in n.lower() for x in ignorar)]


@functools.cache
def nucleos_fisicos() -> int:
    """Quantos nucleos de verdade o processador tem (sem contar o Hyper-Threading, que dobra o numero)."""
    try:
        import psutil

        n = psutil.cpu_count(logical=False)
        if n:
            return int(n)
    except Exception:
        pass
    linhas = _perguntar_windows("(Get-CimInstance Win32_Processor | Measure-Object NumberOfCores -Sum).Sum")
    if linhas and linhas[0].isdigit() and int(linhas[0]) > 0:
        return int(linhas[0])
    return max(1, os.cpu_count() or 4)


def threads_do_processador(cfg: dict) -> int:
    """As threads do Whisper no processador: o ajuste "whisper_threads" (Configuracoes) ou, com 0 (automatico),
    uma por nucleo fisico (o recomendado pelo CTranslate2: as threads extras do Hyper-Threading quase nao ajudam)."""
    try:
        escolhido = int(cfg.get("whisper_threads") or 0)
    except (TypeError, ValueError):
        escolhido = 0
    if escolhido > 0:
        return min(escolhido, max(1, os.cpu_count() or escolhido))
    return nucleos_fisicos()


def carregar_whisper(cfg: dict, modelos_gpu: list[str], permitir_cpu: bool = True):
    """Usa a placa NVIDIA (CUDA) se o PC tiver uma; senao, o processador.
    Retorna (modelo, 'cuda'|'cpu') ou (None, None)."""
    import numpy as np
    from faster_whisper import WhisperModel

    dispositivo = cfg.get("dispositivo", "auto")
    tem_cuda = dispositivo in ("auto", "cuda", "gpu") and _cuda_disponivel()
    if dispositivo in ("cuda", "gpu") and not tem_cuda:
        print("O ajuste pede a placa de vídeo, mas não achei uma placa NVIDIA (CUDA) neste computador.")
    if tem_cuda:
        _liberar_dlls_cuda()
        for nome in modelos_gpu:
            try:
                print(f"Carregando o modelo {nome} na placa de vídeo NVIDIA (CUDA, float16)...")
                m = WhisperModel(_baixar_modelo(nome), device="cuda", compute_type="float16")
                segs, _ = m.transcribe(np.zeros(16000, dtype=np.float32), language=cfg["idioma"], vad_filter=False)
                list(segs)
                print("-> Usando a PLACA DE VÍDEO.\n")
                return m, "cuda"
            except Exception as e:
                print(f"-> Não deu com {nome} na placa de vídeo ({str(e).splitlines()[0][:100]}).")
    elif dispositivo != "cpu":
        for placa in placas_sem_suporte():
            print(f"Placa de vídeo {placa} encontrada, mas o Whisper não usa essa placa (só NVIDIA, via CUDA); "
                  "usando o processador.")  # fmt: skip
    if not permitir_cpu:
        return None, None
    threads = threads_do_processador(cfg)
    print(f"Carregando o modelo {cfg['modelo_cpu']} no processador (CPU, {threads} threads, int8)...")
    print("Isso é mais lento que numa placa NVIDIA.\n")
    return (
        WhisperModel(_baixar_modelo(cfg["modelo_cpu"]), device="cpu", compute_type="int8", cpu_threads=threads),
        "cpu",
    )
