# A PROVA DA FASE 5 (docs/PLANO AUTOMATICO.md, secao 9): da para VER a edicao de um video so pelo link do YouTube? Quem ve e o Gemini.
# Usa 5 videos PUBLICOS do proprio canal, dos quais o arquivo ainda esta no PC, e compara item por item com o que se mede no arquivo.
# Nao e parte do Studio: so se passar e que a funcao de links comeca a existir. Ninguem roda isto sozinho: gasta a chave do Gemini.
#
# Uso (na pasta do projeto, com o canal ligado no Studio):
#   python testes/prova_do_link.py medir       -> escolhe os 5 videos e escreve um .txt por video, para o dono conferir a mao
#   python testes/prova_do_link.py perguntar   -> pede a chave do Gemini (vai para o cofre), pergunta pelo link e da o resultado
#                                                 (outro modelo: ponha o nome dele depois de perguntar)
#   python testes/prova_do_link.py esquecer    -> apaga a chave do cofre
# Tudo fica em <pasta de trabalho>\prova_do_link\. So vao para o Google: o endereco publico do video e a nossa pergunta.
import json
import re
import sys
import time
import urllib.error
import urllib.request
from getpass import getpass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from canal import cofre, partes, videos  # noqa: E402
from nucleo.comum import PASTA_CANAL, gravar_json, ler_json  # noqa: E402

PASTA = PASTA_CANAL / "prova_do_link"
API = "https://generativelanguage.googleapis.com/v1beta"
COFRE = "gemini"
QUANTOS, ATE = 5, 90.0  # videos, e quantos segundos de cada um
PEDACO = 15.0  # segundos por pergunta
QUADROS = (24, 12, 8, 5, 2, 1)  # quadros por segundo: do maximo da API para baixo, ate um que ela aceite com link
FOLGA = 0.3  # segundos
TIPOS = {"corte": "corte de edição (a imagem inteira pula)", "zoom": "zoom do editor (o começo dele)", "texto": "texto ou legenda que aparece",
         "musica": "música que começa", "efeito": "efeito sonoro posto na edição"}  # fmt: skip
CORTES, ZOOMS, INVENCOES = 0.8, 0.7, 0.1  # o que o plano exige para passar


# ------------------------------------------------------------------ a verdade: medida no arquivo e conferida pelo dono
def escolher(lista: list, onde: dict, no_pc=partes.no_pc) -> list:
    """[(codigo, arquivo)]: so video publico, ja no ar, do proprio canal, com o arquivo no PC. Shorts e longos misturados."""
    achados = {"short": [], "longo": []}
    for v in lista:
        if v.get("situacao") == "public" and not v.get("vai_ao_ar") and v.get("formato") in achados:
            if arq := no_pc(v, onde.get(v["codigo"])):
                achados[v["formato"]].append((v["codigo"], arq))
    curtos, longos = achados["short"], achados["longo"]
    n = min(len(longos), max(2, QUANTOS - len(curtos)))
    return (curtos[: QUANTOS - n] + longos[:n])[:QUANTOS]


def pontos(medida: dict) -> list:
    """[(segundo, tipo)] do que foi medido, ate ATE."""
    out = [(c["t"] if isinstance(c, dict) else c, "corte") for c in medida["cortes"].get("editor") or []]
    out += [(z["inicio"], "zoom") for z in medida["zooms"]]
    for campo, tipo in (("textos", "texto"), ("musica", "musica"), ("efeitos", "efeito")):
        out += [(x["inicio"] if isinstance(x, dict) else x[0] if isinstance(x, (list, tuple)) else x, tipo)
                for x in medida.get(campo) or []]  # fmt: skip
    return sorted((round(float(t), 2), tipo) for t, tipo in out if float(t) <= ATE)


def escrever(arq: Path, codigo: str, lista: list):
    linhas = [f"# https://www.youtube.com/watch?v={codigo}", "# Confira com o vídeo aberto: apague a linha errada e escreva a que faltou.",
              "# Uma por linha: segundo e tipo (" + ", ".join(TIPOS) + ").",
              "# Quando terminar, troque a palavra nao por sim na linha de baixo.", "conferido: nao"]  # fmt: skip
    arq.write_text("\n".join([*linhas, *(f"{t:.2f} {tipo}" for t, tipo in lista)]) + "\n", encoding="utf-8")


def ler_conferido(arq: Path) -> tuple:
    """(foi conferido?, [(segundo, tipo)])."""
    certo, out = False, []
    for linha in arq.read_text(encoding="utf-8-sig").splitlines():
        if m := re.fullmatch(r"\s*conferido\s*:\s*(\w+)\s*", linha, re.I):
            certo = m[1].lower() == "sim"
        elif m := re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s+(\w+)\s*", linha):
            if m[2].lower() in TIPOS:
                out.append((float(m[1].replace(",", ".")), m[2].lower()))
    return certo, sorted(out)


# ------------------------------------------------------------------ perguntar pelo link
def pedido(codigo: str, a: float, b: float, quadros: int) -> dict:
    lista = "\n".join(f"- {t}: {frase}" for t, frase in TIPOS.items())
    texto = (
        f"Este é um pedaço de um vídeo de gameplay já editado, dos {a:.0f} aos {b:.0f} segundos. Liste cada coisa que o EDITOR fez, com a hora exata em "
        f"segundos contada do começo do vídeo inteiro, com uma casa decimal.\n{lista}\n"
        "Corte de cena do próprio jogo não conta. Só liste o que você viu ou ouviu de verdade: se não der para ter certeza, não liste."
    )
    item = {"type": "OBJECT", "required": ["t", "tipo"],
            "properties": {"t": {"type": "NUMBER"}, "tipo": {"type": "STRING", "enum": list(TIPOS)}}}  # fmt: skip
    return {
        "contents": [{"parts": [
            {"fileData": {"fileUri": f"https://www.youtube.com/watch?v={codigo}"},
             "videoMetadata": {"startOffset": f"{a:g}s", "endOffset": f"{b:g}s", "fps": quadros}},
            {"text": texto}]}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": {"type": "ARRAY", "items": item}},
    }  # fmt: skip


class Recusou(RuntimeError):
    """A API nao aceitou este pedido (codigo 400): tentar com menos quadros por segundo."""


def chamar(chave: str, caminho: str, corpo: dict | None = None, tentativas: int = 4) -> dict:
    """A chave vai no cabecalho, nunca no endereco (o endereco aparece em erro e em log)."""
    dados = json.dumps(corpo).encode() if corpo is not None else None
    for k in range(tentativas):
        pedido_http = urllib.request.Request(f"{API}/{caminho}", data=dados,
                                             headers={"x-goog-api-key": chave, "Content-Type": "application/json"})  # fmt: skip
        try:
            with urllib.request.urlopen(pedido_http, timeout=300) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            motivo = ""
            try:
                motivo = str(json.loads(e.read())["error"]["message"])[:200].replace(chave, "***")
            except (ValueError, KeyError, TypeError):
                pass
            if e.code == 400 and "api key" not in motivo.lower():
                raise Recusou(motivo) from None
            if e.code in (429, 500, 503) and k + 1 < tentativas:
                time.sleep(15 * 2**k)
                continue
            raise RuntimeError(f"O Gemini respondeu {e.code}. {motivo}") from None
        except OSError as e:
            if k + 1 == tentativas:
                raise RuntimeError(f"Não consegui falar com o Gemini ({type(e).__name__}).") from None
            time.sleep(5)
    raise RuntimeError("O Gemini não respondeu.")


def entender(resposta: dict, a: float, b: float) -> list:
    """[(segundo, tipo)] da resposta. Se ela contou do comeco do pedaco, soma o comeco."""
    try:
        texto = "".join(p.get("text", "") for p in resposta["candidates"][0]["content"]["parts"])
        lista = [(float(x["t"]), str(x["tipo"])) for x in json.loads(texto) if x.get("tipo") in TIPOS]
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return []
    if a and lista and all(t < b - a + FOLGA for t, _ in lista) and max(t for t, _ in lista) < a - FOLGA:
        lista = [(t + a, tipo) for t, tipo in lista]
    return sorted(lista)


def perguntar(chave: str, modelo: str, codigo: str, ate: float, chama=chamar) -> tuple:
    """(o que ele viu, quantos quadros por segundo a API aceitou)."""
    vistos, a, quais = [], 0.0, list(QUADROS)
    while a < ate - 1:
        b = min(ate, a + PEDACO)
        try:
            r = chama(chave, f"models/{modelo}:generateContent", pedido(codigo, a, b, quais[0]))
        except Recusou as e:
            if len(quais) == 1:
                raise RuntimeError(f"O Gemini não aceitou este vídeo de jeito nenhum. {e}") from None
            quais.pop(0)
            continue
        vistos += entender(r, a, b)
        a = b
    return sorted(vistos), quais[0]


# ------------------------------------------------------------------ comparar
def comparar(certo: list, visto: list) -> dict:
    """{tipo: {"tem", "achou", "disse", "inventou"}}: cada item vale uma vez so, com FOLGA de 0,3 s."""
    out = {}
    for tipo in TIPOS:
        a, b = [t for t, x in certo if x == tipo], [t for t, x in visto if x == tipo]
        i = j = achou = 0
        while i < len(a) and j < len(b):  # as duas em ordem: anda na que esta atras
            if abs(a[i] - b[j]) <= FOLGA + 1e-6:
                achou, i, j = achou + 1, i + 1, j + 1
            elif a[i] < b[j]:
                i += 1
            else:
                j += 1
        out[tipo] = {"tem": len(a), "achou": achou, "disse": len(b), "inventou": len(b) - achou}
    return out


def veredito(contas: list) -> dict:
    soma = {t: {k: sum(c[t][k] for c in contas) for k in ("tem", "achou", "disse", "inventou")} for t in TIPOS}
    disse, inventou = sum(x["disse"] for x in soma.values()), sum(x["inventou"] for x in soma.values())
    parte = {t: x["achou"] / x["tem"] if x["tem"] else None for t, x in soma.items()}
    faltou = [t for t in ("corte", "zoom") if soma[t]["tem"] < 10]  # com menos de 10, o numero nao diz nada
    passou = (
        not faltou
        and disse > 0
        and parte["corte"] >= CORTES
        and parte["zoom"] >= ZOOMS
        and inventou / disse <= INVENCOES
    )
    return {"soma": soma, "achou": parte, "invencoes": inventou / disse if disse else None, "faltou": faltou,
            "passou": None if faltou else bool(passou)}  # fmt: skip


def frase(v: dict) -> str:
    def pct(x):
        return "nada para comparar" if x is None else f"{x:.0%}"

    linhas = [
        f"{t}: achou {pct(v['achou'][t])} de {v['soma'][t]['tem']}, inventou {v['soma'][t]['inventou']}" for t in TIPOS
    ]
    linhas.append(f"Invenções no total: {pct(v['invencoes'])} (o limite é {INVENCOES:.0%})")
    linhas.append("NÃO DÁ PARA DIZER: tem menos de 10 " + " e ".join(v["faltou"]) + " nesses vídeos. Use outros." if v["passou"] is None
                  else "PASSOU: dá para ver a edição pelo link." if v["passou"] else "NÃO PASSOU: a fase dos links fica cancelada.")  # fmt: skip
    return "\n".join(linhas)


# ------------------------------------------------------------------ os comandos
def medir():
    from aprendizado import estudo

    escolhidos = escolher(videos.guardados()["videos"], partes.projetos())
    if len(escolhidos) < QUANTOS:
        raise SystemExit(
            f"Achei só {len(escolhidos)} vídeos públicos do canal com o arquivo ainda no PC. A prova precisa de {QUANTOS}."
        )
    PASTA.mkdir(parents=True, exist_ok=True)
    for codigo, arq in escolhidos:
        if (PASTA / f"{codigo}.txt").exists():
            print(f"{codigo}: já estava medido")
            continue
        m = estudo.medir(Path(arq), lambda texto: None)["medida"]
        escrever(PASTA / f"{codigo}.txt", codigo, pontos(m))
        gravar_json(PASTA / f"{codigo}.json", {"ate": min(ATE, m["duracao"])})
        print(f"{codigo}: medido")
    print(f"Agora confira cada .txt com o vídeo aberto: {PASTA}")


def rodar_prova(modelo: str):
    arquivos = sorted(PASTA.glob("*.txt")) if PASTA.is_dir() else []
    faltam = [a.stem for a in arquivos if not ler_conferido(a)[0]]
    if len(arquivos) < QUANTOS or faltam:
        raise SystemExit(
            "Rode “medir” primeiro."
            if not arquivos
            else "Falta conferir à mão: " + ", ".join(faltam or ["mais vídeos"])
        )
    chave = (cofre.ler(COFRE) or {}).get("chave")
    if not chave:
        chave = getpass("Cole a chave do Gemini (ela não aparece na tela) e aperte ENTER: ").strip()
        if not chave:
            raise SystemExit("Sem a chave não dá para perguntar.")
        cofre.guardar(COFRE, {"chave": chave})
    contas, quadros = [], []
    for arq in arquivos:
        visto, q = perguntar(
            chave, modelo, arq.stem, float((ler_json(arq.with_suffix(".json"), {}) or {}).get("ate") or ATE)
        )
        contas.append(comparar(ler_conferido(arq)[1], visto))
        quadros.append(q)
        print(f"{arq.stem}: pronto ({q} quadros por segundo)", flush=True)
    v = {**veredito(contas), "modelo": modelo, "quadros_por_segundo": quadros}
    gravar_json(PASTA / "resultado.json", v)
    print("\n" + frase(v))


def main():
    o_que, modelo = (sys.argv[1:] + ["", ""])[:2]
    if o_que == "medir":
        medir()
    elif o_que == "perguntar":
        rodar_prova(modelo if re.fullmatch(r"[\w.\-]+", modelo) else "gemini-helium")
    elif o_que == "esquecer":
        cofre.apagar(COFRE)
        print("Chave apagada.")
    else:
        print("Use: medir, perguntar ou esquecer (o jeito de usar está no começo deste arquivo).")


if __name__ == "__main__":
    main()
