# Hook do Claude Code: roda o black e o ruff sozinho em cada arquivo .py que o Claude editar.
#
# O Claude Code chama este arquivo depois de toda edição (ver .claude/settings.json, "PostToolUse") e manda, pela
# entrada do programa, um JSON dizendo qual arquivo mudou. Aqui:
#   1. black arruma a formatação (linha de 120, igual ao pyproject.toml);
#   2. ruff --fix conserta o que dá sozinho (imports fora de ordem, sobrando...);
#   3. se ainda sobrar erro do ruff, devolve a lista para o Claude consertar (código de saída 2).
# Se o black ou o ruff não estiverem instalados, ou der qualquer problema aqui, só sai em silêncio:
# o hook nunca pode travar o trabalho.
import json
import os
import subprocess
import sys
from pathlib import Path


def python_do_projeto(raiz: Path) -> str:
    """Usa o Python do .venv do modo desenvolvedor (onde estão black e ruff); se não tiver, o que rodou este hook."""
    for caminho in (raiz / ".venv" / "Scripts" / "python.exe", raiz / ".venv" / "bin" / "python"):
        if caminho.exists():
            return str(caminho)
    return sys.executable


def rodar(python: str, raiz: Path, *args: str) -> subprocess.CompletedProcess:
    extra = {"creationflags": 0x08000000} if os.name == "nt" else {}  # sem janela preta no Windows
    return subprocess.run(
        [python, "-m", *args], cwd=raiz, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60, **extra,
    )  # fmt: skip


def main() -> int:
    try:
        dados = json.load(sys.stdin)
    except Exception:
        return 0
    entrada = dados.get("tool_input") or {}
    arquivo = entrada.get("file_path") or entrada.get("notebook_path") or ""
    if not arquivo.endswith(".py"):
        return 0

    raiz = Path(os.environ.get("CLAUDE_PROJECT_DIR") or dados.get("cwd") or ".").resolve()
    caminho = Path(arquivo).resolve()
    try:
        relativo = caminho.relative_to(raiz)
    except ValueError:
        return 0  # arquivo fora do projeto: não mexe
    if not caminho.exists() or relativo.parts[0] in (".venv", "bin", "build", "dist"):
        return 0

    python = python_do_projeto(raiz)
    try:
        black = rodar(python, raiz, "black", "-q", str(relativo))
        if "No module named" in black.stderr:
            return 0  # black não instalado: deixa para lá
        ruff = rodar(python, raiz, "ruff", "check", "--fix", "--quiet", str(relativo))
    except Exception:
        return 0
    if "No module named" in ruff.stderr:
        return 0
    if ruff.returncode != 0 and ruff.stdout.strip():
        print(f"O ruff ainda acha problemas em {relativo}, conserte:\n{ruff.stdout.strip()}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
