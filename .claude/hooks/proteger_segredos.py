# Hook do Claude Code: roda ANTES de cada comando do terminal e BARRA os que mexem em arquivo de segredo (.env, chaves, cofre) ou
# que mostram todas as variáveis do computador. As regras "Read(...)" do .claude/settings.json já barram as ferramentas de arquivo do
# Claude; este hook cobre o terminal (cat, type, copy, python...).
# O .env.example pode: ele só tem o modelo, sem valor de verdade.
# É uma trava a mais, não um cofre: um programa que abre o .env por dentro (o próprio servidor, por exemplo) continua abrindo.
import json
import re
import sys

ARQUIVO = re.compile(
    r"(?<![\w.])\.env(?!\.(?:example|exemplo|sample|template)\b)(?![\w-])"  # .env, .env.local, backend\.env (process.env não)
    r"|\bjwt-secret\.txt\b|\.cofre\b|\bid_(?:rsa|ed25519|ecdsa)\b(?!\.pub)|\.(?:pem|pfx|p12|keystore|jks)\b|[\\/]\.(?:ssh|aws)[\\/]",
    re.IGNORECASE,
)
VARIAVEIS = re.compile(
    r"^\s*(?:printenv\b|env\s*$|export\s+-p|set\s*$)|\b(?:gci|dir|ls|Get-ChildItem|Get-Item)\s+(?:-Path\s+)?env:|/proc/\w+/environ",
    re.IGNORECASE,
)
# só falam do nome do arquivo, sem mostrar o que tem dentro
INOFENSIVO = re.compile(r"^\s*git\s+(?:-C\s+\S+\s+)?(?:check-ignore|commit|rm\s+--cached)\b")
SEPARADOR = re.compile(r"&&|\|\||[;|\n]")
MOTIVO = ("Isto mexe num arquivo de segredo ou mostra as variáveis do computador, e o Claude não pode ver isso. Não procure outro "
          "jeito: diga ao dono qual valor mudar e deixe ele mesmo abrir o arquivo.")  # fmt: skip


def barrado(comando: str) -> bool:
    return any((ARQUIVO.search(c) or VARIAVEIS.search(c)) and not INOFENSIVO.search(c)
               for c in SEPARADOR.split(comando.replace("\\\n", " ")))  # fmt: skip


def main() -> int:
    try:
        dados = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except ValueError:
        return 0
    if barrado(str((dados.get("tool_input") or {}).get("command") or "")):
        saida = {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": MOTIVO}
        print(json.dumps({"hookSpecificOutput": saida}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
