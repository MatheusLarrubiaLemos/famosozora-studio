# Mede a placa Intel contra o x264 num video de verdade (tempo, tamanho e qualidade) e anota se o Studio pode usar.
# Uso: python testes/medir_codificador.py <video> [--segundos 20] [--inicio 600]
# E o mesmo que "python -m nucleo.codificador --medir <video>" dentro da pasta app.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from nucleo import codificador  # noqa: E402
from nucleo.comum import rodar  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("--"):
        sys.argv.insert(1, "--medir")
    rodar(codificador.main)
