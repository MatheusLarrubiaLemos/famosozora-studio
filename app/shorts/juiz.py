# Passo 3 da escolha dos Shorts: o JUIZ. Outro pedido ao Claude, que nao recebe nota nenhuma nem sabe que existe uma: ele
# ve os finalistas dois a dois e diz qual faria mais gente rir, se espantar ou mandar para um amigo. Cada par e perguntado
# duas vezes, em pedidos separados, com a lista e os pares invertidos (quem compara costuma puxar para o que aparece
# primeiro): discordou de si mesmo, e empate. Poucos finalistas: todos contra todos. Muitos: so os vizinhos na nota.
#   A ordem final e simples: nota de 0 a 100 + ate "shorts_peso_juiz" pontos (10): ganhou todos os pares soma 10,
#   perdeu todos tira 10, metade e metade fica igual.
#   "Eu mandaria isso para um amigo?" (sim, talvez, nao). Respondeu "nao" nas duas vezes: nao vira Short, seja qual for a
#   nota. O "talvez" existe porque, so com sim ou nao, tudo o que e apenas bom caia no "nao".
from shorts.avaliar import o_que_se_ve
from shorts.conversa import exigente_uma_vez
from shorts.material import Material

TODOS_CONTRA_TODOS = 5  # ate 5 finalistas (10 pares)
VIZINHOS = 2  # com mais que isso, cada um e comparado com os 2 seguintes na nota
POR_PEDIDO = 40  # pares por pedido
RESPOSTAS = ("sim", "talvez", "nao")


def pares(finalistas: list) -> list:
    """[(id, id)] que vao ser comparados, dos de maior nota para os de menor."""
    ids = [c["id"] for c in sorted(finalistas, key=lambda c: (-c["nota100"], c["id"]))]
    ate = len(ids) if len(ids) <= TODOS_CONTRA_TODOS else VIZINHOS
    return [(ids[k], ids[j]) for k in range(len(ids)) for j in range(k + 1, min(len(ids), k + 1 + ate))]


def pedido_do_juiz(trechos: list, comparar: list) -> str:
    """trechos = [(apelido, o que se ve na tela, a fala)]; comparar = [(apelido, apelido)]."""
    blocos = "\n\n".join(f"===== {nome} =====\n" + (f"NA TELA: {tela}\n" if tela else "") + (fala or "(sem fala)")
                         for nome, tela, fala in trechos)  # fmt: skip
    lista = "\n".join(f"par {k}: {a} ou {b}" for k, (a, b) in enumerate(comparar, 1))
    return (
        "Alguém te mandou estes trechos curtos de gente jogando videogame. Você não conhece quem joga e está com o celular "
        "na mão.\n"
        "Os números entre colchetes são os segundos do trecho. [RISADA 3s], [GRITO], [SUSTO] e [SILÊNCIO 2s] são sons que "
        "um programa ouviu (ele deixa passar alguns).\n\n"
        + (
            "1. Para cada PAR, diga qual dos dois faria MAIS gente rir, se espantar ou mandar para um amigo. A ordem em que "
            'eles aparecem não quer dizer nada. Tanto faz? Responda "empate".\n2. '
            if lista
            else ""
        )
        + "Para cada TRECHO sozinho: você mandaria para um amigo que não conhece o canal? Responda uma das três, com o porquê "
        "em uma frase curta:\n"
        '- "sim": riu ou se espantou de verdade;\n'
        '- "talvez": tem graça, mas só mandaria para quem gosta do assunto;\n'
        '- "nao": passaria direto, sem rir nem se espantar.\n\n'
        + (f"=== PARES ===\n{lista}\n\n" if lista else "")
        + "Responda SÓ com um JSON válido neste formato:\n"
        + (
            '{"pares": [{"par": 1, "melhor": "o apelido de um dos dois, ou empate", "por_que": "..."}], '
            if lista
            else '{"pares": [], '
        )
        + '"trechos": [{"id": "'
        + trechos[0][0]
        + '", "mandaria": "sim, talvez ou nao", "por_que": "..."}]}\n\n=== TRECHOS ===\n'
        + blocos
    )


def validar_juiz(nomes: list, comparar: list):
    def essencial(dados) -> list:
        if not isinstance(dados, dict) or not isinstance(dados.get("trechos"), list):
            return ['a resposta precisa ser um objeto { ... } com as listas "pares" e "trechos"']
        erros = []
        vieram = {_numero(p.get("par")): str(p.get("melhor")) for p in dados.get("pares") or [] if isinstance(p, dict)}
        for k, (a, b) in enumerate(comparar, 1):
            if vieram.get(k) not in (a, b, "empate"):
                erros.append(f'par {k}: "melhor" precisa ser {a}, {b} ou empate')
        ditos = {str(x.get("id")): _resposta(x) for x in dados["trechos"] if isinstance(x, dict)}
        erros += [f'{x}: "mandaria" precisa ser sim, talvez ou nao' for x in nomes if ditos.get(x) not in RESPOSTAS]
        return erros

    return exigente_uma_vez(essencial)


def _resposta(trecho: dict) -> str:
    return str(trecho.get("mandaria")).strip().lower().replace("ã", "a")


def _numero(valor) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return 0


def julgar(finalistas: list, mat: Material, conversa, ao_terminar=None) -> tuple:
    """(julgamentos {id: {"vitorias", "derrotas", "empates", "mandaria": "sim"|"talvez"|"nao", "por_que"}}, conta).
    conta = {"pares", "discordou" (escolheu um e depois o outro), "primeiro" (vezes em que ficou com o que aparecia
    antes), "respostas"}: mostra se o juiz e de confianca."""
    todos = pares(finalistas)
    # cada pedaco leva pares seguidos (vizinhos na nota): os trechos quase nao se repetem de um pedido para o outro
    pedacos = [todos[k : k + POR_PEDIDO] for k in range(0, len(todos), POR_PEDIDO)] or [[]]
    ida = [_montar(p, finalistas, mat, False) for p in pedacos]
    volta = [_montar(p, finalistas, mat, True) for p in pedacos]
    feitos = conversa.pedir_varios("juiz", [x[0] for x in (*ida, *(volta if todos else []))], ao_terminar)
    # um finalista so: a 2a pergunta e so para confirmar o "nao"
    if not todos and any(_resposta(x) == "nao" for x in feitos[0]["trechos"] if isinstance(x, dict)):
        feitos += conversa.pedir_varios("juiz", [volta[0][0]])
    out = {c["id"]: {"vitorias": 0, "derrotas": 0, "empates": 0, "mandaria": "", "por_que": ""} for c in finalistas}
    votos = {c["id"]: [] for c in finalistas}
    escolhas = {}
    conta = {"pares": len(todos), "discordou": 0, "primeiro": 0, "respostas": 0}
    for (_, nomes, comparar), resposta in zip([*ida, *volta], feitos):
        por_par = {
            _numero(p.get("par")): str(p.get("melhor")) for p in resposta.get("pares") or [] if isinstance(p, dict)
        }
        for k, (a, b) in enumerate(comparar, 1):
            melhor = por_par.get(k, "empate")
            escolhas.setdefault(frozenset((nomes[a], nomes[b])), []).append(nomes.get(melhor, ""))
            conta["respostas"] += 1
            conta["primeiro"] += melhor == a
        for x in resposta["trechos"]:
            if isinstance(x, dict) and str(x.get("id")) in nomes and _resposta(x) in RESPOSTAS:
                votos[nomes[str(x["id"])]].append((RESPOSTAS.index(_resposta(x)), str(x.get("por_que") or "")))
    for par, (um, *outro) in escolhas.items():
        outro = outro[0] if outro else ""
        conta["discordou"] += bool(um and outro and um != outro)
        for x in par:
            campo = "empates" if not um or um != outro else "vitorias" if um == x else "derrotas"
            out[x][campo] += 1
    for x, lista in votos.items():
        ditas = {RESPOSTAS[v] for v, _ in lista}
        out[x]["mandaria"] = ditas.pop() if len(ditas) == 1 else "talvez"  # so vale "sim" ou "nao" quando os dois dizem
        out[x]["por_que"] = min(lista, default=(0, ""))[1]
    return out, conta


def _montar(comparar: list, finalistas: list, mat: Material, invertido: bool) -> tuple:
    """((pedido, validador), {apelido: id}, pares com apelidos). Os trechos vao na ordem da live (a da nota entregaria
    quem esta na frente); no pedido invertido, de tras para a frente, com os pares trocados de lado e outros apelidos.
    """
    usados = {x for par in comparar for x in par}
    lista = sorted((c for c in finalistas if not comparar or c["id"] in usados), key=lambda c: c["inicio"])
    if invertido:
        lista, comparar = lista[::-1], [(b, a) for a, b in reversed(comparar)]
    apelido = {c["id"]: f"{'V' if invertido else 'T'}{k}" for k, c in enumerate(lista, 1)}
    trechos = [(apelido[c["id"]], o_que_se_ve(c.get("olhar")), mat.trecho(c["inicio"], c["fim"], do_zero=True))
               for c in lista]  # fmt: skip
    comparar = [(apelido[a], apelido[b]) for a, b in comparar]
    pedido = pedido_do_juiz(trechos, comparar)
    return (pedido, validar_juiz([x[0] for x in trechos], comparar)), {v: k for k, v in apelido.items()}, comparar


def ordem_final(finalistas: list, julgamentos: dict, cfg: dict) -> list:
    """Os finalistas com "juiz" e "final" (a nota + o que o juiz somou ou tirou), do melhor para o pior."""
    peso, out = float(cfg.get("shorts_peso_juiz", 10)), []
    for c in finalistas:
        j = julgamentos.get(c["id"]) or {}
        jogos = j.get("vitorias", 0) + j.get("derrotas", 0) + j.get("empates", 0)
        saldo = (j.get("vitorias", 0) - j.get("derrotas", 0)) / jogos if jogos else 0.0
        out.append({**c, "juiz": j, "final": round(c["nota100"] + peso * saldo, 1)})
    return sorted(out, key=lambda c: (-c["final"], -c["nota100"], c["inicio"]))
