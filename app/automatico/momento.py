# "POSSO TRABALHAR AGORA?": as unicas coisas que seguram o modo automatico sao a pausa do dono, o espaco em disco e o
# arquivo ter sumido (HD externo desligado). Ele nao olha quais programas estao abertos.
import os
from pathlib import Path

from nucleo import espaco


def falta_espaco(cfg: dict, livre: int | None = None, a_mais: int = 0) -> str:
    """A frase do porque nao da para comecar, ou "" se tem espaco. a_mais = o que este passo ainda vai gravar."""
    minimo = espaco.limites(cfg)[1]
    if not minimo:
        return ""
    livre = espaco.livre_no_disco() if livre is None else livre
    if livre - a_mais >= minimo:
        return ""
    return (f"Pouco espaço no disco: {espaco.gb_txt(livre)} livres, e o Studio precisa de {espaco.gb_txt(minimo + a_mais)} "
            "para trabalhar com folga. Libere espaço que ele continua sozinho.")  # fmt: skip


def sumiu(arquivos: list) -> str:
    """A frase do porque esperar, se alguma gravacao nao esta mais onde estava."""
    for a in arquivos:
        if not Path(a).is_file():
            return f"Não achei a gravação {Path(a).name}. Se ela está num HD externo, ligue ele que o Studio continua sozinho."
    return ""


def livre_para_ler(arq: Path) -> bool:
    """False se outro programa ainda esta GRAVANDO neste arquivo (no Windows, so quem grava impede)."""
    try:
        if os.name == "nt":
            return _windows_deixa(arq)
        with open(arq, "rb") as f:
            return bool(f.read(1))
    except OSError:
        return False


def _windows_deixa(arq: Path) -> bool:
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                wintypes.DWORD, wintypes.HANDLE]  # fmt: skip
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    # abrir so para ler, deixando os outros lerem e apagarem mas NAO escreverem: falha se alguem esta com ele para escrever
    h = k32.CreateFileW(str(arq), 0x80000000, 0x1 | 0x4, None, 3, 0, None)
    if not h or h == wintypes.HANDLE(-1).value:
        return False
    k32.CloseHandle(h)
    return True
