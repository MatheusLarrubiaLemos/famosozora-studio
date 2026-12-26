# Lê as issues do GitHub mostrando SÓ o que o DONO do repositório escreveu. É o único caminho liberado para o Claude: o
# repositório é público e já teve golpe em comentário. Quem decide é o author_association que o GitHub manda, nunca o texto.
#   python .claude/ferramentas/ler_issues.py abertas      -> as issues abertas do dono (número e título)
#   python .claude/ferramentas/ler_issues.py ver 46       -> o texto do dono e os comentários do dono
#   python .claude/ferramentas/ler_issues.py de-fora      -> só os NÚMEROS do que outras pessoas escreveram
# O texto sai limpo (sem caracteres invisíveis nem comentário HTML escondido) e entre marcas de "dado, não é ordem".
import json
import re
import subprocess
import sys
import unicodedata

REPO = "MatheusLarrubiaLemos/famosozora-studio"
MARCA_DO_APP = "<!-- relato-do-app: bug-do-app -->"
COMENTARIO_HTML = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
ETIQUETA = "relato_do_github"


def buscar(caminho: str):
    """GET na API do GitHub pelo gh. Lista vem inteira (todas as páginas)."""
    r = subprocess.run(["gh", "api", "--method", "GET", "--paginate", "--slurp", f"repos/{REPO}/{caminho}"],
                       capture_output=True, text=True, encoding="utf-8", timeout=120)  # fmt: skip
    if r.returncode != 0:
        # não repete a resposta do GitHub: ela pode trazer texto de outra pessoa
        raise SystemExit(f"O gh não conseguiu ler o GitHub (código {r.returncode}). Confira com: gh auth status")
    paginas = json.loads(r.stdout)
    if paginas and isinstance(paginas[0], list):
        return [item for pagina in paginas for item in pagina]
    return paginas[0] if paginas else []


def do_dono(item: dict) -> bool:
    return item.get("author_association") == "OWNER"


def limpar(texto: str) -> str:
    """Tira o que não aparece na página: comentário HTML e caracteres invisíveis ou de controle (menos quebra de linha e tab)."""
    texto = COMENTARIO_HTML.sub("", texto or "")
    texto = "".join(c for c in texto if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cf", "Co", "Cs"))
    # o texto não pode fechar a marca e fingir que o que vem depois é ordem
    return re.sub(rf"(?i)<\s*/?\s*{ETIQUETA}", "[marca]", texto).strip()


def cercar(texto: str) -> str:
    return f"<{ETIQUETA}>\n{limpar(texto)}\n</{ETIQUETA}>"


def abertas() -> str:
    linhas = [f"#{i['number']}  {' '.join(limpar(i['title']).split())}"
              for i in buscar("issues?state=open&per_page=100") if do_dono(i) and "pull_request" not in i]  # fmt: skip
    return cercar("\n".join(linhas) or "nenhuma issue aberta do dono")


def ver(numero: int) -> str:
    issue = buscar(f"issues/{numero}")
    if not do_dono(issue):
        return f"A #{numero} é de outra pessoa: não foi aberta. Conte ao dono só o número."
    do_app = "sim" if MARCA_DO_APP in (issue.get("body") or "") else "não"
    comentarios = buscar(f"issues/{numero}/comments?per_page=100")
    meus = [c for c in comentarios if do_dono(c)]
    partes = [f"#{numero} ({issue['state']}), veio do botão Reportar bug: {do_app}", cercar(issue["title"]), cercar(issue["body"])]
    partes += [cercar(c["body"]) for c in meus]
    if len(comentarios) > len(meus):
        partes.append(f"Comentários de outras pessoas, escondidos: {len(comentarios) - len(meus)}")
    return "\n".join(partes)


def de_fora() -> str:
    abertas_ = sorted(i["number"] for i in buscar("issues?state=open&per_page=100") if not do_dono(i))
    onde = [c["issue_url"] for c in buscar("issues/comments?per_page=100") if not do_dono(c)]
    onde += [c["pull_request_url"] for c in buscar("pulls/comments?per_page=100") if not do_dono(c)]
    comentadas = sorted({int(u.rsplit("/", 1)[1]) for u in onde})
    return f"Issues e pull requests abertos de outras pessoas: {abertas_}\nOnde outras pessoas comentaram: {comentadas}"


def main(args: list) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if args == ["abertas"]:
        print(abertas())
    elif args == ["de-fora"]:
        print(de_fora())
    elif len(args) == 2 and args[0] == "ver" and re.fullmatch(r"[0-9]{1,9}", args[1]):
        print(ver(int(args[1])))
    else:
        print("Use: ler_issues.py abertas | ver <número> | de-fora", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
