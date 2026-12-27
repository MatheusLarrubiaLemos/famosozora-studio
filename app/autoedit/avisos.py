# AVISOS NA FALA: acha na transcricao quando a pessoa disse que ia sair ("ja volto", "vou no banheiro") e quando voltou
# ("voltei"). Nao gasta Claude. As frases ficam em padrao\avisos_saida.txt; o dono acrescenta as dele num arquivo com o mesmo
# nome na pasta de trabalho.
# Uma frase sozinha NAO e uma saida ("ja volto aqui nessa fase" e gameplay): isto e so UM dos sinais de quem decide.
#
# Para quem decide (Fase 4):
#   achar(segmentos)      -> [{"inicio", "fim", "tipo": "saida" | "volta", "frase", "texto"}], em ordem de tempo.
#                            inicio/fim = segundos da frase dita; frase = a da lista; texto = como foi transcrito
#   do_projeto(pasta)     -> o mesmo, lendo o transcricao.json
#   segundos_de_fala(palavras, a, b) -> quanto se falou entre dois tempos. autoedit\vozes.py so ouve janelas em volta das
#                            reacoes e numera as vozes de novo a cada 2 minutos: nao diz QUEM falou. Por isso vale a regra
#                            segura: qualquer fala no trecho conta como alguem presente.
import re
import unicodedata
from bisect import bisect_left
from pathlib import Path

from nucleo.comum import PASTA_CANAL, PASTA_PADRAO, _linhas_uteis, _sem_repetir, ler_json
from nucleo.registro import registrar

ARQUIVO = "avisos_saida.txt"
VOLTA = "volta:"
PAUSA_MAX = 1.5  # segundos entre duas palavras da mesma frase; mais que isso sao duas frases


def _simples(texto) -> list:
    """As palavras do texto, minusculas, sem acento e sem pontuacao."""
    texto = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", texto)


def ler_lista() -> list:
    """[(tipo, frase, [palavras])]: as que vem com o Studio mais as do dono."""
    out, vistas = [], set()
    for arq in _sem_repetir(PASTA_PADRAO / ARQUIVO, PASTA_CANAL / ARQUIVO):
        try:
            linhas = _linhas_uteis(arq)
        except (OSError, UnicodeDecodeError) as e:  # o arquivo do dono salvo de um jeito estranho nao para a analise
            registrar(f"avisos na fala: não consegui ler o {arq.name}", e)
            continue
        for linha in linhas:
            linha = linha.lstrip("\ufeff")
            volta = linha.lower().startswith(VOLTA)
            frase = linha[len(VOLTA) :].strip() if volta else linha
            palavras = _simples(frase)
            if palavras and tuple(palavras) not in vistas:
                vistas.add(tuple(palavras))
                out.append(("volta" if volta else "saida", frase, palavras))
    return out


def _ditas(itens) -> list:
    """[(inicio, fim, palavra simples, texto)] em ordem. itens = segmentos da transcricao ({"palavras": [...]}), palavras
    soltas ({"i", "f", "p"}) ou (inicio, fim, texto)."""
    out = []
    for x in itens or []:
        if isinstance(x, dict) and "palavras" in x:
            soltas = x["palavras"] or []
        else:
            soltas = [x]
        for w in soltas:
            try:
                i, f, p = (w["i"], w["f"], w.get("p", "")) if isinstance(w, dict) else w[:3]
                out += [(float(i), float(f), s, str(p).strip()) for s in _simples(p)]
            except (KeyError, TypeError, ValueError, IndexError):
                continue
    out.sort(key=lambda w: w[0])  # estavel: "ja-volto" continua na ordem
    return out


def achar(itens, lista: list | None = None) -> list:
    """Os avisos ditos, em ordem. Cada palavra so e comparada com as frases que comecam por ela (live de 9 h)."""
    por_primeira = {}
    for tipo, frase, palavras in lista if lista is not None else ler_lista():
        por_primeira.setdefault(palavras[0], []).append((tipo, frase, palavras))
    for frases in por_primeira.values():
        frases.sort(key=lambda x: -len(x[2]))  # a mais comprida ganha
    ditas, out, k = _ditas(itens), [], 0
    while k < len(ditas):
        for tipo, frase, palavras in por_primeira.get(ditas[k][2], ()):
            pedaco = ditas[k : k + len(palavras)]
            if [w[2] for w in pedaco] != palavras:
                continue
            if any(b[0] - a[1] > PAUSA_MAX for a, b in zip(pedaco, pedaco[1:])):
                continue
            texto = " ".join(dict.fromkeys(w[3] for w in pedaco))
            out.append({"inicio": round(pedaco[0][0], 3), "fim": round(pedaco[-1][1], 3), "tipo": tipo, "frase": frase,
                        "texto": texto})  # fmt: skip
            k += len(palavras) - 1
            break
        k += 1
    return out


def do_projeto(pasta) -> list:
    return achar((ler_json(Path(pasta) / "transcricao.json", {}) or {}).get("segmentos") or [])


def segundos_de_fala(palavras: list, a: float, b: float) -> float:
    """Quantos segundos de fala ha em [a, b). palavras = [(inicio, fim)...] em ordem (analisar.palavras_do_projeto)."""
    k = max(0, bisect_left(palavras, (a,)) - 1)  # a palavra que comecou antes pode entrar no trecho
    soma, ate = 0.0, a
    while k < len(palavras) and palavras[k][0] < b:
        i, f = max(ate, palavras[k][0]), min(b, palavras[k][1])
        if f > i:
            soma, ate = soma + f - i, f
        k += 1
    return round(soma, 3)
