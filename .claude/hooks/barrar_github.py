# Hook do Claude Code: roda ANTES de cada comando do Claude.
#   - BARRA ler issue, comentário ou revisão do GitHub sem filtro (o texto de um estranho pode trazer uma ordem escondida) e
#     manda usar .claude/ferramentas/ler_issues.py, que só mostra o que o dono escreveu;
#   - BARRA push forçado e apagar a main;
#   - PERGUNTA ao dono antes de push na main, de juntar pull request, de mexer em Release e de escrever em issue.
# É uma trava a mais, não um cofre: pega os caminhos normais, não um comando feito de propósito para escapar.
import json
import os
import re
import subprocess
import sys

LEITOR = "python .claude/ferramentas/ler_issues.py (abertas | ver <número> | de-fora)"
SO_O_DONO = f"O texto de estranhos no GitHub pode trazer golpe. Use: {LEITOR}"
CAMPOS_COM_TEXTO = {"body", "title", "comments", "reviews", "latestReviews", "closingIssuesReferences", "commits", "files"}
# separa "a && b; c | d" em comandos (aspas não importam aqui: na dúvida, confere a mais)
SEPARADOR = re.compile(r"&&|\|\||[;|\n]")
MCP_TEXTO = re.compile(r"(?i)^mcp__.*github.*__(issue_read|get_issue\w*|list_issues|search_issues|search_pull_requests"
                       r"|list_pull_requests|get_pull_request_(?:comments|reviews)|list_discussions|get_discussion\w*)$")  # fmt: skip
PAGINA = re.compile(r"(?i)(?:github\.com|api\.github\.com/repos)/[^/\s\"']+/[^/\s\"']+/(?:issues|pulls?|discussions)\b")


def ramo_atual() -> str:
    try:
        r = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True, timeout=10,
                           cwd=os.environ.get("CLAUDE_PROJECT_DIR") or None)  # fmt: skip
        return r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return "main"  # na dúvida, pergunta


def conferir_push(c: str, ramo) -> tuple | None:
    depois = re.split(r"\bpush\b", c, maxsplit=1)[1].split()
    limpos = [p.strip("\"'") for p in depois]
    destinos = [p for p in limpos if not p.startswith("-")][1:]  # o primeiro é o remoto (origin)
    alvos = [d.lstrip("+").rsplit(":", 1)[-1].removeprefix("refs/heads/") for d in destinos]
    tudo = any(p in ("--all", "--mirror") for p in limpos)
    na_main = tudo or "main" in alvos or ((not alvos or "HEAD" in alvos) and ramo() == "main")
    if not na_main:
        return None
    apaga = any(p in ("--delete", "-d", "--mirror") for p in limpos) or ":main" in destinos
    if apaga or any(re.match(r"--force|-[a-zA-Z]*f", p) for p in limpos) or any(d.startswith("+") for d in destinos):
        return "deny", "Push forçado ou apagar a main está proibido neste repositório."
    return "ask", "Push na main: se a versão for nova, o GitHub publica o instalador para todo mundo. Pode?"


def conferir_comando(comando: str, ramo=ramo_atual) -> tuple | None:
    """(decisão, motivo) ou None quando não tem nada para barrar. "deny" ganha de "ask"."""
    achados = [a for c in SEPARADOR.split(comando.replace("\\\n", " ")) if (a := _um_comando(c, ramo))]
    return next((a for a in achados if a[0] == "deny"), achados[0] if achados else None)


def _um_comando(c: str, ramo) -> tuple | None:
    if re.search(r"\bgit\b.*\spush\b", c):
        return conferir_push(c, ramo)
    if re.search(r"\b(?:curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b", c, re.I) and PAGINA.search(c):
        return "deny", SO_O_DONO
    # "gh -R dono/repo issue view" e "gh issue -R dono/repo view" valem o mesmo que "gh issue view"
    if re.search(r"\bgh(?:\.exe)?\s", c):
        c = re.sub(r"\s(?:-R|--repo)(?:\s+|=)?\S+", " ", c)
    gh = re.search(r"\bgh(?:\.exe)?\s+(\w+)(?:\s+(\S+))?(.*)", c, re.DOTALL)
    if not gh:
        return None
    grupo, acao, resto = gh[1], gh[2] or "", gh[3]
    if grupo == "search" or (grupo == "issue" and acao in ("view", "list", "status")):
        return "deny", SO_O_DONO
    if grupo == "issue":
        return "ask", "Isto escreve numa issue pública do GitHub. Pode?"
    if grupo == "pr":
        if acao in ("view", "list", "status"):
            campos = re.search(r"--json[=\s]+[\"']?([\w,]+)", resto)
            if not campos or set(campos[1].split(",")) & CAMPOS_COM_TEXTO:
                return "deny", SO_O_DONO + ". Para o estado de um pull request: gh pr view <número> --json state,mergeable"
            return None
        if acao in ("checkout", "co", "diff"):
            return "ask", "Isto traz código de um pull request, que pode ser de um estranho. Pode?"
        if acao == "merge":
            return "ask", "Isto junta o pull request na main. Pode?"
    if grupo == "release" and acao not in ("view", "list", "download"):
        return "ask", "Isto muda um Release, que é o que as pessoas baixam. Pode?"
    if grupo == "api":
        tudo = f"{acao}{resto}"
        escreve = re.search(r"(?:-X|--method)[=\s]*[\"']?(?:POST|PUT|PATCH|DELETE)|\s(?:-f|-F|--field|--raw-field|--input)\b", tudo, re.I)
        if re.search(r"\bgraphql\b|\bsearch/", tudo) or (
            not escreve and re.search(r"/(?:issues|pulls|comments|discussions|events)\b", tudo)):  # fmt: skip
            return "deny", SO_O_DONO
        if escreve:
            return "ask", "Isto muda alguma coisa no GitHub. Pode?"
    return None


def conferir(dados: dict) -> tuple | None:
    ferramenta, entrada = dados.get("tool_name") or "", dados.get("tool_input") or {}
    if ferramenta in ("Bash", "PowerShell"):
        return conferir_comando(str(entrada.get("command") or ""))
    if ferramenta == "WebFetch" and PAGINA.search(str(entrada.get("url") or "")):
        return "deny", SO_O_DONO
    if MCP_TEXTO.match(ferramenta):
        return "deny", SO_O_DONO
    if re.search(r"(?i)github.*__pull_request_read$", ferramenta) and entrada.get("method") not in ("get_status", "get_check_runs"):
        return "deny", SO_O_DONO
    if re.search(r"(?i)github.*__merge_pull_request$", ferramenta):
        return "ask", "Isto junta o pull request na main. Pode?"
    return None


def main() -> int:
    try:
        dados = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except ValueError:
        return 0
    achado = conferir(dados)
    if achado:
        saida = {"hookEventName": "PreToolUse", "permissionDecision": achado[0], "permissionDecisionReason": achado[1]}
        print(json.dumps({"hookSpecificOutput": saida}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
