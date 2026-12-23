# Passo 2 da escolha dos Shorts: a NOTA de 0 a 100 de cada candidato, com criterio. Quem da os pontos e o Claude, num
# pedido separado de quem achou os trechos (ele nao ve o motivo de quem achou), sempre com a mesma regua: o pedido diz o
# que e nota alta, media e baixa em cada criterio, para a nota valer igual em qualquer live e em qualquer pedaco dela.
# Quem soma, confere a prova e aplica os vetos e o codigo.
#   criterios (config "shorts_pesos_nota"): virada 25, entende 20, prende 20, reacao 20, celular 15
#   vetos: piada interna, desfecho que nao aparece, crueldade com pessoa de verdade, tela ilegivel ate com zoom, fora do
#   jogo, explicacao demais, prova que nao existe, trecho que ja e Short
import re
from datetime import UTC, datetime

from nucleo.comum import ler_tempo
from shorts import bordas_do_corte
from shorts.conversa import exigente_uma_vez
from shorts.material import Material, hora

PESOS = {"virada": 25, "entende": 20, "prende": 20, "reacao": 20, "celular": 15}
MARCAS_QUE_PROVAM = {"risada", "grito", "susto"}  # silencio, vozes e a marca do dono nao sao reacao
PAUSA_DOS_LADOS = 0.4
VETOS_DO_CLAUDE = ("piada_interna", "desfecho", "crueldade", "ilegivel", "fora_do_jogo")
POR_PEDIDO = 10  # candidatos por pedido
ANTES, DEPOIS = 10.0, 8.0  # segundos em volta do trecho que o Claude tambem ve
TELA_DE_LER = ("mapa", "menu", "texto")

REGUA = """1. "virada": acontece uma piada, um susto ou uma reviravolta clara DENTRO do trecho?
   9 ou 10: surpresa de verdade; dá para contar em uma frase ("ele fez X e aconteceu Y") e a frase já é engraçada. Uma
   resposta ou comparação que ninguém esperava também é virada, mesmo sem nada acontecer no jogo.
   5: acontece alguma coisa, mas é fraca ou dava para prever.
   0 a 2: ninguém diria "olha isso": conversa, andança, empolgação sem acontecimento.
2. "entende": quem nunca viu o canal nem o jogo entende sozinho?
   9 ou 10: em 3 segundos se sabe o que ele quer e o que pode dar errado.
   5: um nome ou uma regra do jogo escapa, mas a graça chega.
   0 a 2: precisa conhecer o canal, a série, o amigo ou a regra do jogo.
3. "prende": os 2 primeiros segundos seguram quem está passando o dedo?
   9 ou 10: a primeira frase (ou o primeiro som) já é problema, perigo, absurdo ou pergunta.
   5: começa numa situação normal que anda logo.
   0 a 2: começa com silêncio, "então...", explicação ou o fim do assunto anterior.
4. "reacao": tem reação de verdade, não de apresentador?
   9 ou 10: ri de perder o ar, grita, xinga no calor, a voz muda.
   7: não ri nem grita, mas a graça é essa: diz um absurdo com a voz séria, no tempo certo.
   5: comenta, acha graça, reage com calma.
   0 a 2: fala normal, ou ri sozinho de algo que não teve graça para quem está de fora.
5. "celular": numa tela de celular dá para entender o que acontece?
   9 ou 10: a ação é grande na tela, ou a graça está toda na voz.
   5: tem que reparar num canto, mas dá.
   0 a 2: depende de ler mapa, menu, placar ou letra pequena."""


def pesos(cfg: dict) -> dict:
    """O peso de cada criterio, sempre somando 100 (config "shorts_pesos_nota" muda um ou mais deles)."""
    p = {**PESOS, **{k: v for k, v in (cfg.get("shorts_pesos_nota") or {}).items() if k in PESOS}}
    total = sum(max(0.0, float(v)) for v in p.values()) or 1.0
    return {k: 100 * max(0.0, float(v)) / total for k, v in p.items()}


# ------------------------------------------------------------------ o pedido
def o_que_se_ve(olhar: dict | None) -> str:
    """O que o Claude viu na tela deste trecho (autoedit/olhar_tela.py), em uma linha. Vazio = ninguem olhou."""
    if not olhar:
        return ""
    partes = [str(olhar.get("o_que") or "").strip()]
    if olhar.get("tela") not in (None, "", "acao"):
        partes.append(f"tela de {olhar['tela']}")
    partes.append({"sim": "o acontecimento aparece", "em parte": "o acontecimento aparece só em parte",
                   "nao": "o acontecimento não aparece"}.get(olhar.get("visivel"), ""))  # fmt: skip
    partes.append({"sim": "dá para ver no celular", "com zoom": "no celular, só com zoom",
                   "nao": "no celular não dá para ver"}.get(olhar.get("celular"), ""))  # fmt: skip
    partes.append({"reage": "o rosto dele reage", "parado": "o rosto dele fica parado"}.get(olhar.get("rosto"), ""))
    partes.append("no começo não acontece nada na tela" if olhar.get("comeca_bem") is False else "")
    return "; ".join(p for p in partes if p)


def bloco(c: dict, mat: Material) -> str:
    """O trecho do jeito que o Claude ve: um pouco antes, o corte e um pouco depois."""
    a, b = c["inicio"], c["fim"]
    antes, depois = mat.trecho(max(0.0, a - ANTES), a - 0.01), mat.trecho(b + 0.01, b + DEPOIS)
    tela = o_que_se_ve(c.get("olhar"))
    return (
        f"===== {c['id']} =====\n"
        + (f"NA TELA: {tela}\n" if tela else "")
        + (f"(antes)\n{antes}\n" if antes else "")
        + f">>> COMEÇA O TRECHO ({hora(a)}), de {b - a:.0f} segundos\n{mat.trecho(a, b) or '(sem fala)'}\n"
        + f"<<< TERMINA O TRECHO ({hora(b)})\n"
        + (f"(depois)\n{depois}\n" if depois else "")
    )


def pedido_da_nota(candidatos: list, mat: Material, aviso: str = "") -> str:
    jogo = f' O jogo é "{mat.jogo}".' if mat.jogo else ""
    return (
        "Você vai dar nota a trechos de lives de gameplay que podem virar Short (vídeo vertical de até 1 minuto).\n"
        "Você é o público: nunca viu este canal, está com o celular na mão e não sabe nada além do que está no trecho."
        f"{jogo}\n"
        "A nota é ABSOLUTA: julgue cada trecho sozinho, com a régua abaixo, como se ele fosse o único do dia. Não compare "
        "um com o outro e não dê nota boa para ter algum aprovado. Quase tudo numa live é comum: nota baixa é o normal, "
        "e nota 9 é rara.\n\n"
        "O TEXTO: cada linha tem a hora e o que foi dito, do jeito que um programa entendeu (ele erra palavras). As marcas "
        "[RISADA 3s], [GRITO], [SUSTO], [SILÊNCIO 2s] e [2 VOZES] vêm de outro programa, que escuta o som: também erra, "
        "então falta de marca não quer dizer falta de reação. [O DONO MARCOU: ...] = ele apertou um botão logo depois de "
        "algo bom.\n"
        "O que está em (antes) e (depois) não faz parte do trecho: serve para você saber se ele deveria começar ou "
        "terminar em outro ponto.\n\n"
        "PRIMEIRO, ACERTE O CORTE\n"
        '- "inicio": o segundo em que ele fica mais forte começando. Na situação já andando, de 3 a 10 segundos antes de '
        "ela esquentar, sem aquecimento. Pode ser o mesmo.\n"
        '- "fim": logo depois da reação. Pode ser o mesmo.\n'
        "- De 15 a 40 segundos costuma bastar. Trecho com mais de 40: quase sempre dá para começar numa frase mais "
        "adiante sem perder a graça, e para tirar o que vem depois da melhor reação.\n"
        '- "virada": o segundo em que a piada, o susto ou o resultado acontece.\n'
        '- "explicacao_s": quantos segundos de explicação a pessoa PRECISA ouvir para a graça funcionar (a regra do jogo, o '
        "que aconteceu antes, quem é quem). Tensão, jogada e conversa que já prendem não contam. Não precisa de nenhum: 0.\n\n"
        "DEPOIS, OS PONTOS, de 0 a 10 em cada critério, para o corte já acertado (use a régua inteira)\n"
        + REGUA
        + "\n\nVETOS: só quando for mesmo o caso, com o porquê em uma frase\n"
        '- "piada_interna": só tem graça para quem acompanha o canal, a série ou o amigo;\n'
        '- "desfecho": o resultado não aparece no trecho nem no (depois): ele diz que vai fazer e não se sabe no que '
        "deu;\n"
        '- "crueldade": humilha uma pessoa de verdade (alguém do chat, outro streamer, um conhecido): aparência, doença, '
        "luto, dinheiro. Zoar personagem do jogo, a si mesmo ou um amigo que está rindo junto NÃO é crueldade;\n"
        '- "ilegivel": a graça depende de ler mapa, menu ou letra pequena, e nem com zoom daria;\n'
        '- "fora_do_jogo": espera, intro, configuração, problema técnico, papo com o jogo parado.\n\n'
        "PROVA: copie do trecho, LETRA POR LETRA, a frase em que a virada acontece (de 3 a 15 palavras seguidas, sem "
        "consertar nada). Um programa vai procurar essa frase no trecho. Se a virada não tem fala, copie a marca (ex.: "
        '"[GRITO]"; só valem RISADA, GRITO e SUSTO) ou, se houver a linha NA TELA, escreva "tela: " e o que se vê.\n\n'
        + (aviso + "\n\n" if aviso else "")
        + "Responda SÓ com um JSON válido, com um item para CADA trecho, na mesma ordem:\n"
        '{"avaliacoes": [{"id": "C01", "inicio": "00:12:05.2", "fim": "00:12:38.0", "virada": "00:12:33.4", '
        '"explicacao_s": 4, "pontos": {"virada": 6, "entende": 7, "prende": 4, "reacao": 6, "celular": 8}, "prova": '
        '"frase exata", "vetos": [{"tipo": "piada_interna", "por_que": "..."}], "motivo": "1 frase: por que alguém de '
        'fora riria, ou por que não"}]}\n\n=== TRECHOS ===\n' + "\n".join(bloco(c, mat) for c in candidatos)
    )


def validar_notas(ids: list):
    """Confere a resposta: um item por trecho, pontos de 0 a 10 e tempos certos."""

    def essencial(dados) -> list:
        if not isinstance(dados, dict) or not isinstance(dados.get("avaliacoes"), list):
            return ['a resposta precisa ser um objeto { ... } com a lista "avaliacoes"']
        vieram = {str(a.get("id")): a for a in dados["avaliacoes"] if isinstance(a, dict)}
        erros = [f"{x}: faltou a avaliação" for x in ids if x not in vieram]
        for x in ids:
            pontos = (vieram.get(x) or {}).get("pontos")
            if x not in vieram:
                continue
            if not isinstance(pontos, dict):
                erros.append(f'{x}: faltou "pontos"')
                continue
            for criterio in PESOS:
                try:
                    certo = 0 <= float(pontos[criterio]) <= 10
                except (KeyError, TypeError, ValueError):
                    certo = False
                if not certo:
                    erros.append(f"{x}: os pontos de {criterio} precisam ser um número de 0 a 10")
        return erros

    def detalhes(dados) -> list:
        erros = []
        for a in dados["avaliacoes"]:
            for campo in ("inicio", "fim", "virada"):
                try:
                    ler_tempo(a.get(campo))
                except (TypeError, ValueError):
                    erros.append(f'{a.get("id")}: "{campo}" precisa ser um tempo como 00:12:03.5')
            if any(v["tipo"] == "outro" for v in vetos_da_resposta(a)):
                erros.append(f'{a.get("id")}: cada veto precisa ser {{"tipo": um de {", ".join(VETOS_DO_CLAUDE)}, "por_que": "..."}}')
            if not isinstance(a.get("explicacao_s"), int | float):
                erros.append(f'{a.get("id")}: "explicacao_s" precisa ser um número de segundos (0 se não precisa de nenhum)')
        return erros

    return exigente_uma_vez(essencial, detalhes)


# ------------------------------------------------------------------ conferir e somar
def vetos_da_resposta(r: dict) -> list:
    """[{"tipo", "por_que", "quem"}] do jeito que vier: lista, um so, texto solto, maiuscula, com espaco. Veto que o Studio
    nao reconhece continua sendo veto ("outro"): na duvida, o trecho nao passa."""
    from autoedit.alucinacao import simples

    vieram = r.get("vetos") or r.get("veto") or []
    if isinstance(vieram, dict) and not {"tipo", "veto", "nome"} & set(vieram):  # {"crueldade": "por que"}
        vieram = [{"tipo": k, "por_que": v} for k, v in vieram.items() if v]
    out = []
    for v in vieram if isinstance(vieram, list) else [vieram]:
        tipo, por_que = (v.get("tipo") or v.get("veto") or v.get("nome"), v.get("por_que")) if isinstance(v, dict) else (v, "")
        chave = "_".join(simples(str(tipo or "")).split())
        if chave in ("", "nenhum", "nao", "null", "none", "false") and not por_que:
            continue
        certo = next((x for x in VETOS_DO_CLAUDE if chave.startswith(x)), "outro")
        por_que = por_que if isinstance(por_que, str) else ""
        out.append({"tipo": certo, "por_que": por_que or (str(tipo) if certo == "outro" else ""), "quem": "claude"})
    return out


def segundos_ditos(valor) -> float:
    """25, "25", "25s", "25 segundos", "25,5" -> 25.0..."""
    if isinstance(valor, int | float):
        return max(0.0, float(valor))
    texto = str(valor or "").strip().replace(",", ".")
    if ":" in texto:
        return max(0.0, _tempo(texto, 0.0))
    achado = re.search(r"\d+(?:\.\d+)?", texto)
    vezes = 60 if re.search(r"\d\s*min", texto) else 1
    return float(achado[0]) * vezes if achado else 0.0


def _tempo(valor, padrao: float) -> float:
    try:
        return ler_tempo(valor)
    except (TypeError, ValueError):
        return padrao


def _tipo_da_marca(marca: str) -> str:
    """ "[RISADA 3s]" -> "risada"; "[O DONO MARCOU: susto]" -> "o dono marcou"."""
    from autoedit.alucinacao import simples

    return simples(re.sub(r"\d+\s*s?\b", " ", marca.split(":")[0]))


def achar_prova(prova: str, a: float, b: float, virada: float, c: dict, mat: Material) -> tuple | None:
    """Onde a prova acontece: (inicio, fim, "fala" | "marca" | "tela"), a mais perto da virada se ela se repete (duas
    risadas, dois "nao acredito"). None = ela nao existe em [a, b]."""
    prova = str(prova or "").strip()
    achou = mat.achar_fala(prova, a, b, virada)
    if achou and (len(re.sub(r"\[[^\]]*\]", " ", prova).split()) >= 3 or _fala_sozinha(achou, mat)):
        return (*achou, "fala")
    pedidas = {_tipo_da_marca(m) for m in re.findall(r"\[[^\]]+\]", prova)} & MARCAS_QUE_PROVAM
    iguais = [m for m in mat.marcas_em(a, b) if _tipo_da_marca(m[2]) in pedidas] if pedidas else []
    if iguais:
        i, f, _ = min(iguais, key=lambda m: abs(m[0] - virada))
        return i, f, "marca"
    if prova.lower().startswith("tela") and (c.get("olhar") or {}).get("visivel") in ("sim", "em parte"):
        return c["virada"], c["virada"], "tela"
    return None


def _fala_sozinha(achou: tuple, mat: Material) -> bool:
    """Uma ou duas palavras so provam alguma coisa quando sao a fala inteira ("Morri!"), com pausa dos dois lados."""
    return not mat.palavras_em(achou[0] - PAUSA_DOS_LADOS, achou[0] - 0.01) and not mat.palavras_em(
        achou[1] + 0.01, achou[1] + PAUSA_DOS_LADOS)  # fmt: skip


def conferir(c: dict, r: dict, mat: Material, usados: list) -> dict:
    """O candidato com a nota: o que o Claude respondeu, conferido e somado pelo codigo. usados = [(inicio, fim, porque)]
    dos trechos que ja sao Short (ou que o dono excluiu)."""
    cfg = mat.cfg
    de, ate = max(0.0, c["inicio"] - ANTES), c["fim"] + DEPOIS  # o pedaco que ele viu
    inicio, fim = _tempo(r.get("inicio"), c["inicio"]), _tempo(r.get("fim"), c["fim"])
    if not (de - 1 <= inicio < fim <= ate + 1) or fim - inicio < 5:
        inicio, fim = c["inicio"], c["fim"]
    virada = min(max(_tempo(r.get("virada"), c["virada"]), de), ate)
    prova = achar_prova(r.get("prova"), de, ate, virada, c, mat)
    if prova and prova[2] != "tela" and not prova[0] - 3 <= virada <= prova[1] + 3:
        virada = prova[0]  # a hora e a frase nao combinam: a frase esta gravada na transcricao, vale a hora dela
    if prova:
        inicio, fim = min(inicio, prova[0]), max(fim, prova[1])
    a, b = bordas_do_corte.ajustar(min(inicio, virada), max(fim, virada), virada, mat, cfg)
    peso = pesos(cfg)
    notas = {k: min(10.0, max(0.0, float(r["pontos"][k]))) for k in PESOS}
    pontos = {k: round(peso[k] * notas[k] / 10, 1) for k in PESOS}
    vetos = vetos_da_resposta(r)
    novo = {**c, "inicio": a, "fim": b, "virada": round(virada, 2), "pontos_nota": pontos,
            "nota100": round(sum(pontos.values())), "prova": str(r.get("prova") or ""),
            "prova_tipo": prova[2] if prova else "", "prova_em": round(prova[0], 2) if prova else None,
            "explicacao_s": segundos_ditos(r.get("explicacao_s")),
            "motivo": str(r.get("motivo") or ""),
            "notas": notas, "avaliado_em": datetime.now(UTC).isoformat(timespec="seconds")}  # fmt: skip
    novo["vetos"] = _vetos_do_codigo(novo, vetos, usados, cfg)
    return novo


def _vetos_do_codigo(c: dict, vetos: list, usados: list, cfg: dict) -> list:
    olhar, limite = c.get("olhar") or {}, float(cfg.get("shorts_explicacao_maxima", 15))
    if olhar.get("celular") in ("sim", "com zoom"):  # alguem olhou a tela e da para ler: com zoom, passa
        vetos = [v for v in vetos if v["tipo"] != "ilegivel"]

    def veto(tipo, por_que):
        vetos.append({"tipo": tipo, "por_que": por_que, "quem": "studio"})

    if not c["prova_tipo"]:
        veto("sem_prova", "a frase que provaria a piada não foi dita neste trecho")
    if c["explicacao_s"] > limite:
        veto("explicacao", f"precisa de {c['explicacao_s']:.0f} s de explicação antes da graça (o máximo é {limite:g})")
    if olhar.get("tela") in TELA_DE_LER and olhar.get("celular") == "nao" and not any(
            v["tipo"] == "ilegivel" for v in vetos):  # fmt: skip
        veto("ilegivel", f"é tela de {olhar['tela']} e não dá para ler no celular nem com zoom")
    if olhar.get("tela") in ("area_de_trabalho", "carregando") and not any(v["tipo"] == "fora_do_jogo" for v in vetos):
        veto("fora_do_jogo", "a tela não mostra o jogo")
    from shorts.escolha import ja_usado

    if porque := ja_usado(c["inicio"], c["fim"], c["virada"], usados):
        veto("ja_usado", porque)
    return vetos


def linha_de_corte(cfg: dict) -> float:
    return float(cfg.get("shorts_nota_minima", 65))


def passou(c: dict, cfg: dict) -> bool:
    return not c.get("vetos") and float(c.get("nota100") or 0) >= linha_de_corte(cfg)


# ------------------------------------------------------------------ o passo inteiro
def dar_notas(candidatos: list, mat: Material, conversa, usados: list, ao_terminar=None) -> list:
    """Todos os candidatos com nota, pontos, prova e vetos. Prova que nao existe no trecho: pergunta de novo, uma vez, so
    desses; continuou errada, vira veto."""
    lotes = [candidatos[k : k + POR_PEDIDO] for k in range(0, len(candidatos), POR_PEDIDO)]
    respostas = _pedir(lotes, mat, conversa, "", ao_terminar)
    notas = {c["id"]: conferir(c, respostas[c["id"]], mat, usados) for c in candidatos}
    errados = [c for c in candidatos if not notas[c["id"]]["prova_tipo"]]
    if errados:
        aviso = ("ATENÇÃO: você já avaliou estes trechos, mas a frase que mandou como prova não existe neles. Avalie de "
                 "novo e copie a prova do trecho, sem trocar nenhuma palavra.")  # fmt: skip
        lotes = [errados[k : k + POR_PEDIDO] for k in range(0, len(errados), POR_PEDIDO)]
        for x, r in _pedir(lotes, mat, conversa, aviso).items():
            c = next(c for c in errados if c["id"] == x)
            notas[x] = conferir(c, r, mat, usados)
    return [notas[c["id"]] for c in candidatos]


def _pedir(lotes: list, mat: Material, conversa, aviso: str, ao_terminar=None) -> dict:
    pares = [(pedido_da_nota(lote, mat, aviso), validar_notas([c["id"] for c in lote])) for lote in lotes]
    out = {}
    for lote, resposta in zip(lotes, conversa.pedir_varios("nota", pares, ao_terminar)):
        ids = {c["id"] for c in lote}
        out.update({str(a["id"]): a for a in resposta["avaliacoes"] if isinstance(a, dict) and str(a.get("id")) in ids})
    return out
