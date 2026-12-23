# TRAVA ENTRE PROCESSOS: so um processo do Studio de cada vez faz certa coisa (enviar video, contar a cota). Usa a trava de
# arquivo do proprio sistema: se o processo morrer, ela se solta sozinha.
import contextlib
import os
import time
from pathlib import Path


def _prender(f) -> bool:
    try:
        if os.name == "nt":
            import msvcrt

            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def trava(arquivo: Path, esperar: float = 0.0):
    """with trava(arq, esperar=3) as minha: minha = False se outro processo continua com ela depois de tantos segundos."""
    arquivo = Path(arquivo)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    limite = time.monotonic() + esperar
    with open(arquivo, "a+b") as f:  # fechar o arquivo solta a trava
        minha = _prender(f)
        while not minha and time.monotonic() < limite:
            time.sleep(0.02)
            minha = _prender(f)
        yield minha


def presa(arquivo: Path) -> bool:
    """Tem alguem com ela agora?"""
    if not Path(arquivo).exists():
        return False
    try:
        with trava(arquivo) as minha:
            return not minha
    except OSError:
        return False
