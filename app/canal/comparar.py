# COMPARAR UM VIDEO COM OS PARECIDOS: a mediana do MESMO formato (Short, longo ou live) na MESMA idade (3, 7 ou 28 dias).
# Mediana, e nao media: um video que explodiu nao muda a regra. So compara com 5 parecidos ou mais.
# Isto e CONTA DO STUDIO em cima dos numeros do YouTube, nao numero do YouTube: a tela diz isso, e o dono escolhe se quer
# (config "canal_contas"; docs/LIGAR O CANAL.html explica os termos da API).
from statistics import median

from canal.numeros import JANELAS

MINIMO = 5  # parecidos, fora ele mesmo
ULTIMOS = 40  # so os mais novos do formato: canal muda, video de 2 anos atras nao serve de regua
ACIMA, ABAIXO = 2.0, 0.5  # "bem acima" e "bem abaixo" da mediana
CAMPOS = ("views", "ficaram", "media_pct", "media_s", "inscritos")


def ligadas(cfg: dict | None = None) -> bool:
    """O dono aceitou as contas do Studio em cima dos numeros do YouTube? (None = ainda nao escolheu.)"""
    from nucleo.comum import carregar_config

    return bool((cfg if cfg is not None else carregar_config()).get("canal_contas"))


def janela_de(registro: dict) -> int | None:
    """A maior janela ja fechada (e com numero) do video."""
    janelas = (registro or {}).get("janelas") or {}
    return next((n for n in reversed(JANELAS) if (janelas.get(str(n)) or {}).get("views") is not None), None)


def tudo(videos: list, numeros: dict) -> dict:
    """{codigo: {"janela", "views", "mediana", "vezes", "de" (quantos parecidos), "lado", + os outros campos e
    "mediana_<campo>"}}. "lado": "acima", "abaixo", "normal" ou "" (poucos parecidos para comparar). videos = do mais novo
    para o mais velho. Um passo por formato e janela: nada de cada um contra todos."""
    por_grupo, saida = {}, {}
    for v in videos:
        for n in JANELAS:
            valores = ((numeros.get(v["codigo"]) or {}).get("janelas") or {}).get(str(n)) or {}
            if valores.get("views") is not None:
                por_grupo.setdefault((v["formato"], n), []).append((v["codigo"], valores))
    for (_formato, n), grupo in por_grupo.items():
        regua = grupo[:ULTIMOS]
        dentro = {c for c, _ in regua}
        colunas = {k: sorted(x[k] for _, x in regua if x.get(k) is not None) for k in CAMPOS}
        for codigo, valores in grupo:
            linha = {"janela": n, "de": len(regua) - (codigo in dentro), "lado": ""}
            for k in CAMPOS:
                if valores.get(k) is None:
                    continue
                linha[k] = valores[k]
                if codigo in dentro:
                    outros = _sem(colunas[k], valores[k])
                else:
                    outros = colunas[k]
                if len(outros) >= MINIMO:
                    linha[f"mediana_{k}"] = median(outros)
            meio = linha.get("mediana_views")
            if meio:
                linha["mediana"], linha["vezes"] = meio, round(linha["views"] / meio, 2)
                linha["lado"] = (
                    "acima" if linha["vezes"] >= ACIMA else "abaixo" if linha["vezes"] <= ABAIXO else "normal"
                )
            saida[codigo] = linha  # as janelas vem em ordem: fica a maior
    return saida


def _sem(ordenados: list, valor) -> list:
    """A lista em ordem sem uma copia deste valor (o proprio video nao entra na regua dele)."""
    from bisect import bisect_left

    k = bisect_left(ordenados, valor)
    return ordenados[:k] + ordenados[k + 1 :]
