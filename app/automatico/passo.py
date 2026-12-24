# UM PASSO DO MODO AUTOMATICO: roda um modulo do Studio (transcrever, gerar...) igual ao botao da tela, mas
#   - com prioridade baixa, para o PC continuar usavel (o ffmpeg que ele abre herda);
#   - segurando uma trava enquanto vive: se o Studio fechar no tranco e abrir de novo, o motor sabe que o passo de antes
#     ainda esta acabando e nao comeca outro por cima;
#   - sem ninguem para responder: uma pergunta ("Gerar assim mesmo?") recebe "nao ha resposta" na hora, em vez de esperar
#     para sempre com a fila parada;
#   - se o Studio morrer, ele para junto e leva os programas que abriu.
# Uso (so pelo motor): python -m automatico.passo <arquivo da trava> <numero do processo do Studio> <modulo> <argumentos...>
import os
import runpy
import signal
import sys
import threading
import time
from pathlib import Path

from nucleo.trava import trava

ESPERAR_O_DE_ANTES = 20.0  # segundos: o passo que ficou de antes ainda esta se fechando


def prioridade_baixa():
    """O Windows continua na frente: mexer no PC, jogar e gravar nao ficam lentos por causa da edicao."""
    try:
        if os.name == "nt":
            import ctypes

            k32 = ctypes.windll.kernel32
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            k32.SetPriorityClass(ctypes.c_void_p(k32.GetCurrentProcess()), 0x4000)  # BELOW_NORMAL_PRIORITY_CLASS
        else:
            os.nice(10)
    except Exception as e:  # noqa: BLE001 - sem isso o passo roda igual, so que na prioridade normal
        print(f"[AVISO] Não consegui baixar a prioridade ({e}).")


def juntar_os_filhos():
    """Faz o ffmpeg e os outros programas deste passo pararem junto com ele, ate se ele for morto."""
    try:
        if os.name != "nt":
            if os.getpgrp() != os.getpid():
                os.setpgid(0, 0)
            return
        _grupo_do_windows()
    except Exception as e:  # noqa: BLE001
        print(f"[AVISO] Não consegui prender os programas deste passo ({e}).")


def _grupo_do_windows():
    """Um "Job Object" com "mata todos ao fechar": o Windows encerra os filhos quando este processo acaba."""
    import ctypes
    from ctypes import wintypes

    class Basico(ctypes.Structure):
        _fields_ = [("tempo_processo", ctypes.c_int64), ("tempo_grupo", ctypes.c_int64), ("regras", wintypes.DWORD),
                    ("memoria_min", ctypes.c_size_t), ("memoria_max", ctypes.c_size_t), ("processos", wintypes.DWORD),
                    ("afinidade", ctypes.c_size_t), ("prioridade", wintypes.DWORD), ("agenda", wintypes.DWORD)]  # fmt: skip

    class Completo(ctypes.Structure):
        _fields_ = [("basico", Basico), ("io", ctypes.c_uint64 * 6), ("memoria_processo", ctypes.c_size_t),
                    ("memoria_grupo", ctypes.c_size_t), ("pico_processo", ctypes.c_size_t),
                    ("pico_grupo", ctypes.c_size_t)]  # fmt: skip

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
    k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    grupo = k32.CreateJobObjectW(None, None)
    regras = Completo()
    regras.basico.regras = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not grupo or not k32.SetInformationJobObject(grupo, 9, ctypes.byref(regras), ctypes.sizeof(regras)):
        raise OSError(ctypes.get_last_error())
    if not k32.AssignProcessToJobObject(grupo, k32.GetCurrentProcess()):
        raise OSError(ctypes.get_last_error())
    # (o "grupo" fica aberto de proposito: ele so fecha quando este processo acaba)


def _acabar(codigo: int = 1):
    if os.name != "nt" and os.getpgrp() == os.getpid():
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        os.killpg(os.getpid(), signal.SIGTERM)  # os filhos primeiro
        time.sleep(0.2)
        os.killpg(os.getpid(), signal.SIGKILL)
    os._exit(codigo)


def acabar_com_o_studio(pid: int):
    """Olha se o Studio (o processo pid) continua vivo. Morreu: o passo para. (Nao da para esperar pela entrada do
    processo: no Windows, um programa filho trava ao abrir enquanto alguem le a mesma entrada.)"""

    def vigiar():
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            h = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE: so para saber quando ele acaba
            if not h:
                return
            k32.WaitForSingleObject(h, 0xFFFFFFFF)
        else:
            while _vivo(pid):
                time.sleep(1)
        _acabar()

    threading.Thread(target=vigiar, daemon=True).start()


def _vivo(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def main():
    arquivo, studio, modulo, argumentos = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4:]
    os.environ["STUDIO_AUTOMATICO"] = "1"  # nucleo/claude_local.esperar_o_claude
    juntar_os_filhos()
    if os.name != "nt":
        signal.signal(signal.SIGTERM, lambda *_: _acabar())  # "Parar": leva o ffmpeg junto
    acabar_com_o_studio(studio)
    prioridade_baixa()
    with trava(arquivo, esperar=ESPERAR_O_DE_ANTES) as minha:
        if not minha:
            print("[ERRO] O passo de antes ainda está rodando. Vou tentar de novo daqui a pouco.")
            sys.exit(1)
        sys.stdin = open(os.devnull, encoding="utf-8")  # noqa: SIM115 - fica aberto ate o fim do processo
        sys.argv = [modulo, *argumentos]
        runpy.run_module(modulo, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
