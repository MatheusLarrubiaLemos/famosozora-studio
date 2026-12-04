# Hook do Claude Code: no fim de cada resposta do Claude, confere o código com o ruff (o mesmo que o GitHub confere
# antes de lançar uma versão). Só roda se algum arquivo .py mudou. Só LÊ o código (não usa --fix). Se o ruff achar
# erro, devolve o erro para o Claude consertar antes de terminar. Se o ruff não estiver instalado, não faz nada.
import json
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])


def python_com_ruff():
    """Prefere o Python do modo desenvolvedor (.venv), que tem o ruff do requirements-dev.txt."""
    for candidato in (RAIZ / ".venv" / "Scripts" / "python.exe", RAIZ / ".venv" / "bin" / "python"):
        if candidato.exists():
            return str(candidato)
    return sys.executable


def algum_py_mudou():
    try:
        saida = subprocess.run(["git", "status", "--porcelain"], cwd=RAIZ, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return True
    return any(linha.rstrip().endswith(".py") for linha in saida.stdout.splitlines())


def main():
    try:
        dados = json.load(sys.stdin)
    except ValueError:
        dados = {}
    # Já é a segunda volta (o Claude está consertando o que este hook apontou): não insistir de novo.
    if dados.get("stop_hook_active") or not algum_py_mudou():
        return 0
    comando = [python_com_ruff(), "-m", "ruff", "check", "app", "testes"]
    try:
        r = subprocess.run(comando, cwd=RAIZ, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return 0
    if r.returncode == 0 or "No module named ruff" in r.stderr:
        return 0
    print(
        "O ruff achou problemas (o GitHub barra a versão com eles). Conserte antes de terminar:\n" + r.stdout,
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
