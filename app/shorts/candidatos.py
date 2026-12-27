# Passo 1 da escolha dos Shorts: juntar os CANDIDATOS, os trechos que podem virar Short (quem da a nota e o avaliar.py).
#   1. So com codigo: cada sinal (marca do dono, risada, grito, susto, chat, momento da analise, sugestao da serie) vira
#      um toque; toques perto um do outro sao o mesmo lance e somam. Sai a lista de PONTOS, com quem apontou cada um.
#   2. O Claude le a transcricao com as marcas e os pontos daquele pedaco e devolve trechos curtos: o que aproveitou dos
#      pontos e, a parte, o que so ele viu (frase boa dita com calma nao faz barulho nenhum).
#   3. Junta tudo: marca do dono e sugestao da serie entram sempre; o que so o Claude viu tem vaga guardada.
import math
from bisect import bisect_left, bisect_right, insort

from aprendizado import aplicar
from nucleo import pedido
from nucleo.comum import ler_tempo, tempo_txt
from shorts import cortes as ct
from shorts import duracao as tamanho
from shorts.material import Material

# quanto vale cada sinal, do mais forte para o mais fraco (config "shorts_pesos_sinais" muda um ou mais deles)
PESOS = {"marcador": 10, "momentos": 5, "serie": 5, "risada": 4, "grito": 4, "susto": 4, "comemoracao": 3,
         "silencio_explosao": 3, "chat": 2, "choro": 1}  # fmt: skip
NOMES = {"risada": "risada {}s", "grito": "grito", "susto": "susto", "comemoracao": "comemoração {}s",
         "silencio_explosao": "silêncio que estoura", "choro": "choro {}s"}  # fmt: skip
LANCE_MAX = 45.0  # sinais seguidos (um a menos de 12 s do outro) somam ate este tamanho; depois comeca outro ponto
REPETIDO = 0.3  # o 2o sinal do mesmo tipo no lance vale 30% (risada de 10 s em pedacos nao vira 10 risadas)
DURACAO_MINIMA = 5.0


def horas(mat: Material) -> float:
    return max(mat.fim, 60.0) / 3600


# ------------------------------------------------------------------ 1. os pontos dos sinais
def pontos_dos_sinais(mat: Material) -> list:
    """[{"id", "t", "inicio", "fim", "forca", "fontes", "sinais"}] em ordem de tempo. Sinais que caem no mesmo lance
    somam. Uma passada so (live de 9 h com milhares de eventos: nada de cada um contra todos)."""
    pesos = {**PESOS, **(mat.cfg.get("shorts_pesos_sinais") or {})}
    junta = float(mat.cfg.get("shorts_juntar_sinais_s", 12))
    pontos = []
    for e in mat.eventos:
        if e["tipo"] not in NOMES:
            continue  # silencio sozinho nao aponta nada: so aparece como marca no texto
        a, b = float(e["inicio"]), float(e["fim"])
        peso = float(pesos.get(e["tipo"], 0)) * (0.5 + 0.5 * float(e.get("forca") or 0))
        texto = NOMES[e["tipo"]].format(max(1, round(b - a)))
        ultimo = pontos[-1] if pontos else None
        if ultimo is None or a - ultimo["fim"] > junta or b - ultimo["inicio"] > LANCE_MAX:
            pontos.append({"t": a, "inicio": a, "fim": b, "toques": []})
            ultimo = pontos[-1]
        ultimo["fim"] = max(ultimo["fim"], b)
        ultimo["toques"].append((peso, a, "som", e["tipo"], texto))
    for p in pontos:
        p["t"] = max(p["toques"], key=lambda t: (t[0], -t[1]))[1]  # o segundo do sinal mais forte (empate: o primeiro)
    _somar_os_largos(mat, pontos, pesos)
    for k, p in enumerate(pontos, 1):
        p["id"] = f"P{k}"
        p["forca"] = round(_somar(p["toques"]), 2)
        p["fontes"] = sorted({t[2] for t in p["toques"]})
        p["sinais"] = list(dict.fromkeys(t[4] for t in sorted(p.pop("toques"), key=lambda t: (-t[0], t[1]))))[:6]
    return pontos


def _somar(toques: list) -> float:
    """O melhor sinal de cada tipo vale inteiro; os repetidos valem um pouco (no maximo dobram o melhor)."""
    por_tipo = {}
    for peso, _, _, tipo, _ in toques:
        por_tipo.setdefault(tipo, []).append(peso)
    return sum(max(ps) + min(max(ps), REPETIDO * (sum(ps) - max(ps))) for ps in por_tipo.values())


def _somar_os_largos(mat: Material, pontos: list, pesos: dict):
    """Marca do dono, momento da analise, sugestao da serie e chat apontam um PEDACO, nao um segundo: cada um soma no
    ponto mais forte que caiu dentro do pedaco dele. Nao caiu nenhum: vira um ponto novo."""
    from autoedit import marcador

    largos = []
    for m in mat.marcas:
        ini, pico, fim = marcador.janela(m, mat.cfg)
        tipo = "" if m.get("tipo") in (None, "", "marca") else f": {m['tipo']}"
        largos.append((float(pesos["marcador"]), pico, ini, fim, "marcador", f"o dono marcou{tipo}"))
    for fonte, lista in (("momentos", mat.momentos), ("serie", mat.sugestoes)):
        for m in lista:
            pico = float(m.get("pico") or m["inicio"])
            peso = float(pesos[fonte]) * float(m.get("nota") or 5) / 10
            titulo = str(m.get("titulo") or "").strip()
            nome = "momento da análise" if fonte == "momentos" else "sugestão da série"
            largos.append((peso, pico, float(m["inicio"]), float(m["fim"]), fonte, f"{nome}: {titulo}".rstrip(": ")))
    for p in mat.chat:
        peso = float(pesos["chat"]) * float(p.get("forca") or 0)
        largos.append((peso, float(p["t"]), float(p["t"]) - 30, float(p["t"]) + 30, "chat", "chat agitado"))
    tempos = [p["t"] for p in pontos]
    for peso, pico, ini, fim, fonte, texto in sorted(largos, reverse=True):
        a, b = bisect_left(tempos, ini), bisect_right(tempos, fim)
        toque = (peso, pico, fonte, fonte, texto)
        if a < b:
            perto = max(pontos[a:b], key=lambda p: (_somar(p["toques"]), -abs(p["t"] - pico)))
            perto["toques"].append(toque)
            continue
        k = bisect_left(tempos, pico)
        tempos.insert(k, pico)
        pontos.insert(k, {"t": pico, "inicio": max(0.0, pico - 10), "fim": min(pico + 5, fim), "toques": [toque]})


def melhores_pontos(pontos: list, mat: Material) -> list:
    """Os pontos que vao para o Claude conferir: os mais fortes, ate "shorts_pontos_hora" por hora de live. Os que o
    dono marcou e os da serie vao sempre."""
    teto = max(20, round(float(mat.cfg.get("shorts_pontos_hora", 30)) * horas(mat)))
    fixos = {p["id"] for p in pontos if {"marcador", "serie"} & set(p["fontes"])}
    fortes = sorted((p for p in pontos if p["id"] not in fixos), key=lambda p: -p["forca"])[: max(0, teto - len(fixos))]
    ficam = fixos | {p["id"] for p in fortes}
    return [p for p in pontos if p["id"] in ficam]


# ------------------------------------------------------------------ 2. a leitura do Claude
def pedido_de_leitura(nome: str, mat: Material, diretrizes: str, transcricao: str, pontos: list, parte: int = 1,
                      total: int = 1, intervalo=("", "")) -> str:  # fmt: skip
    ideal = int(tamanho.limites_do_corte(mat.cfg)[0])
    explicacao = f"{float(mat.cfg.get('shorts_explicacao_maxima', 15)):g}"
    dividida = ""
    if total > 1:
        dividida = (f"\nATENÇÃO: a live é longa e veio dividida. Esta é a PARTE {parte} de {total} (de {intervalo[0]} a "
                    f"{intervalo[1]}). Aponte só trechos desta parte. Os tempos são do vídeo inteiro.\n")  # fmt: skip
    aprendido = f"\n{texto}\n" if (texto := aplicar.texto_da_leitura(mat.cfg)) else ""
    aprendido += pedido.para_o_claude(mat.pasta)
    lista = "\n".join(f"{p['id']} [{tempo_txt(p['t'])}] {', '.join(p['sinais'])}" for p in pontos)
    jogo = f' (jogo: "{mat.jogo}")' if mat.jogo else ""
    return (
        f'Você vai LER a live "{nome}"{jogo} do canal FamosoZora e apontar os trechos que PODEM virar Short: vídeo '
        "vertical de até 1 minuto, para alguém que nunca viu o canal e decide em 2 segundos se fica ou passa.\n"
        "Você não dá nota nem escreve textos: outra etapa compara todos os trechos depois. Aqui o que importa é não "
        "deixar passar nenhum momento bom.\n\n"
        "O QUE SERVE (tem que estar acontecendo DURANTE o jogo)\n"
        '- risada de verdade, grito, susto, raiva, "não acredito". A reação vale mais que o lance: lance bonito sem '
        "reação quase nunca serve;\n"
        "- plano que dá errado de um jeito absurdo, morte boba, azar em cima de azar;\n"
        "- virada: estava perdido e ganhou, estava ganho e perdeu;\n"
        "- resposta rápida, ironia, frase que dá vontade de repetir, história curta e engraçada contada jogando;\n"
        "- o jogo fazendo uma coisa sem sentido.\n\n"
        "O QUE NÃO SERVE\n"
        "- intro, despedida, espera, menu, carregamento, configuração, problema técnico, leitura de chat sem reação;\n"
        "- empolgação só na voz, sem nada acontecendo;\n"
        "- piada que só quem acompanha o canal entende; risada de uma coisa que quem está de fora não vê nem ouve;\n"
        f"- história que precisa de mais de {explicacao} segundos de explicação antes da graça;\n"
        "- lance em que o resultado não aparece;\n"
        "- zoação que humilha uma pessoa de verdade.\n\n"
        "COMO MARCAR\n"
        f"- De 15 a 40 segundos costuma bastar; o máximo é {ideal}.\n"
        "- Comece com a situação já andando, de 3 a 10 segundos antes de ela esquentar, sem aquecimento nem o assunto "
        "anterior. Termine logo depois da reação.\n"
        '- "virada" = o segundo em que a piada, o susto ou o resultado acontece. Ela fica DENTRO do trecho.\n'
        '- "forca" = de 1 a 5, quanto você apostaria nele (serve só para decidir a ordem de conferir).\n\n'
        "AS MARCAS NO TEXTO: [RISADA 3s], [GRITO], [SUSTO], [SILÊNCIO 2s] e [2 VOZES] vêm de um programa que escuta a "
        "live. Ele erra: falta de marca não quer dizer falta de reação. [O DONO MARCOU: ...] é o dono da live avisando "
        "que algo bom ACABOU de acontecer: procure nos 45 segundos ANTES da marca. É a pista mais forte de todas.\n\n"
        "FAÇA DUAS LEITURAS\n"
        '1. "dos_sinais": veja cada ponto da lista PONTOS DOS SINAIS. Tem ali um momento que se entende sozinho? Aponte o '
        "trecho inteiro (a virada pode estar alguns segundos antes ou depois do ponto) e diga de quais pontos ele veio. "
        "Não tem? Deixe de fora.\n"
        '2. "so_lendo": leia tudo de novo procurando o que os sinais NÃO pegaram: a frase boa dita com calma, a ironia, a '
        "resposta seca, o azar contado sem gritar. Só o que não está em nenhum ponto da lista.\n"
        "Qualquer uma das duas listas pode vir vazia.\n"
        + dividida
        + aprendido
        + "\n=== DIRETRIZES DO CANAL (o gancho e os textos são de outra etapa) ===\n"
        + diretrizes.strip()
        + "\n\n=== FORMATO DA RESPOSTA ===\nResponda SÓ com um JSON válido neste formato (sem texto antes ou depois):\n"
        '{"dos_sinais": [{"inicio": "00:12:03", "fim": "00:12:41", "virada": "00:12:33", "titulo": "o que acontece, em '
        'poucas palavras", "por_que": "por que alguém de fora riria ou se espantaria", "forca": 4, "pontos": ["P3"]}],\n'
        ' "so_lendo": [{"inicio": "...", "fim": "...", "virada": "...", "titulo": "...", "por_que": "...", "forca": 3}]}\n'
        "\n=== PONTOS DOS SINAIS ===\n"
        + (lista or "(nenhum nesta parte)")
        + "\n\n=== TRANSCRIÇÃO COM AS MARCAS ([início-fim] fala) ===\n"
        + transcricao
    )


def validar_leitura(duracao: float):
    """Confere a resposta da leitura: as duas listas e os tempos de cada trecho."""

    def validar(dados) -> list:
        if not isinstance(dados, dict) or not isinstance(dados.get("dos_sinais", dados.get("so_lendo")), list):
            return ['a resposta precisa ser um objeto { ... } com as listas "dos_sinais" e "so_lendo"']
        erros = []
        for nome in ("dos_sinais", "so_lendo"):
            for k, c in enumerate(dados.get(nome) or [], 1):
                try:
                    a, b, v = ler_tempo(c["inicio"]), ler_tempo(c["fim"]), ler_tempo(c["virada"])
                except (KeyError, TypeError, ValueError):
                    erros.append(f'{nome}, trecho {k}: "inicio", "fim" e "virada" precisam ser tempos como 00:12:03')
                    continue
                if b - a < DURACAO_MINIMA:
                    erros.append(f"{nome}, trecho {k}: o fim vem antes do início ou o trecho tem menos de 5 s")
                elif not a - 1 <= v <= b + 1:
                    erros.append(f"{nome}, trecho {k}: a virada tem que ficar dentro do trecho")
                elif duracao and b > duracao + 5:
                    erros.append(f"{nome}, trecho {k}: termina depois do fim do vídeo")
        return erros

    return validar


# ------------------------------------------------------------------ 3. juntar tudo
def juntar(respostas: list, pontos: list, mat: Material) -> list:
    """Os candidatos, em ordem de tempo e sem repetidos: a leitura do Claude + as marcas do dono e as sugestoes da
    serie que ele deixou passar (essas entram sempre)."""
    por_id, tempos = {p["id"]: p for p in pontos}, [p["t"] for p in pontos]
    achados = []
    for r in respostas:
        for nome in ("dos_sinais", "so_lendo"):
            for c in r.get(nome) or []:
                novo = _da_leitura(c, por_id, pontos, tempos, mat)
                if novo:
                    achados.append(novo)
    achados = _sem_repetir(achados + _das_sugestoes(mat))
    achados = _sem_repetir(achados + _marcas_que_faltam(achados, mat))
    return _numerar(_cortar_sobra(achados, mat))


def so_as_sugestoes(mat: Material, depois_de: int = 0) -> list:
    """So as sugestoes da serie que esperam a nota (sem ler a live). depois_de = o maior numero ja usado num id."""
    return _numerar(_sem_repetir(_das_sugestoes(mat)), depois_de)


def _das_sugestoes(mat: Material) -> list:
    out = []
    for s in mat.sugestoes:
        a, b, pico = float(s["inicio"]), float(s["fim"]), float(s.get("pico") or s["inicio"])
        out.append({"inicio": a, "fim": b, "virada": min(max(pico, a), b), "titulo": str(s.get("titulo") or ""),
                    "por_que": str(s.get("por_que") or ""), "fontes": ["serie"], "pontos": [],
                    "chance": float(s.get("nota") or 5), "garantido": True, "sugestao": s["id"],
                    "origem": ct.DA_SERIE, "video_relacionado": s.get("video_relacionado") or ""})  # fmt: skip
    return out


def _da_leitura(c: dict, por_id: dict, pontos: list, tempos: list, mat: Material) -> dict | None:
    a, b, v = ler_tempo(c["inicio"]), ler_tempo(c["fim"]), ler_tempo(c["virada"])
    a, b = max(0.0, a), min(b, mat.fim) if mat.fim else b
    if b - a < DURACAO_MINIMA:
        return None
    # quem apontou: os pontos que ele disse e os que cairam dentro do trecho (ele pode ter esquecido de dizer)
    dentro = pontos[bisect_left(tempos, a) : bisect_right(tempos, b)]
    veio_de = {p["id"]: p for p in dentro}
    veio_de.update({x: por_id[x] for x in c.get("pontos") or [] if x in por_id and a - 60 <= por_id[x]["t"] <= b + 60})
    fontes = sorted({"claude"}.union(*(p["fontes"] for p in veio_de.values())))
    try:
        forca = max(1.0, min(5.0, float(c.get("forca") or 3)))
    except (TypeError, ValueError):
        forca = 3.0
    return {"inicio": a, "fim": b, "virada": min(max(v, a), b), "titulo": str(c.get("titulo") or "")[:120],
            "por_que": str(c.get("por_que") or "")[:300], "fontes": fontes, "pontos": sorted(veio_de),
            "chance": 2 * forca + min(10.0, max((p["forca"] for p in veio_de.values()), default=0.0)),
            "garantido": "marcador" in fontes}  # fmt: skip


def _marcas_que_faltam(achados: list, mat: Material) -> list:
    """Marca do dono sem nenhuma virada de candidato no pedaco dela: o proprio pedaco vira candidato (a nota decide)."""
    from autoedit import marcador

    viradas = sorted(c["virada"] for c in achados)
    out = []
    for m in mat.marcas:
        ini, pico, fim = marcador.janela(m, mat.cfg)
        if bisect_right(viradas, fim) > bisect_left(viradas, ini):  # o que ele marcou ja e a virada de alguem
            continue
        a, b = max(0.0, pico - 25), min(pico + 8, mat.fim or pico + 8)
        if b - a >= DURACAO_MINIMA:
            out.append({"inicio": a, "fim": b, "virada": min(pico, b), "titulo": str(m.get("texto") or "marca do dono"),
                        "por_que": "o dono marcou este ponto na hora", "fontes": ["marcador"], "pontos": [],
                        "chance": 10.0, "garantido": True})  # fmt: skip
    return out


def _sem_repetir(achados: list) -> list:
    """Dois trechos do mesmo lance viram um: vale o de mais chance, com as fontes dos dois. A sugestao da serie nunca se
    perde: quem fica herda o que ela sabe (para onde o Short manda, em qual numero do cortes.json ela esta)."""
    out = []
    for c in sorted(achados, key=lambda c: (c["inicio"], c["fim"])):
        k = len(out) - 1
        while k >= 0 and out[k]["inicio"] > c["inicio"] - 120:  # trecho nenhum passa de 2 min: nao olha mais longe
            if ct.mesmo_trecho(c["inicio"], c["fim"], out[k]["inicio"], out[k]["fim"]):
                break
            k -= 1
        else:
            k = -1
        if k < 0:
            insort(out, c, key=lambda x: x["inicio"])
            continue
        a, b = (c, out[k]) if c["chance"] > out[k]["chance"] else (out[k], c)
        if a.get("sugestao") and b.get("sugestao"):  # duas sugestoes do mesmo lance: cada uma tem o seu numero
            insort(out, c, key=lambda x: x["inicio"])
            continue
        herda = {x: b[x] for x in ("sugestao", "origem", "video_relacionado") if b.get(x) and not a.get(x)}
        out[k] = {**a, **herda, "fontes": sorted({*a["fontes"], *b["fontes"]}), "por_que": a["por_que"] or b["por_que"],
                  "pontos": sorted({*a["pontos"], *b["pontos"]}), "chance": max(a["chance"], b["chance"]),
                  "garantido": a["garantido"] or b["garantido"]}  # fmt: skip
        out.sort(key=lambda x: x["inicio"])
    return out


def _cortar_sobra(achados: list, mat: Material) -> list:
    """Quantos vao para a nota: ate "shorts_candidatos_hora" por hora de live (no minimo 12). Marca do dono e sugestao
    da serie passam sempre. Parte das vagas e so de quem so o Claude viu: eles nao tem sinal nenhum somando pontos e
    perderiam sempre para as risadas."""
    maximo = max(12, math.ceil(float(mat.cfg.get("shorts_candidatos_hora", 12)) * horas(mat)))
    fixos = [c for c in achados if c["garantido"]]
    resto = sorted((c for c in achados if not c["garantido"]), key=lambda c: -c["chance"])
    vagas = max(0, maximo - len(fixos))
    so_claude = [c for c in resto if c["fontes"] == ["claude"]]
    guardadas = so_claude[: math.ceil(vagas * float(mat.cfg.get("shorts_vaga_so_claude", 0.34)))]
    ja = {id(c) for c in guardadas}
    outros = [c for c in resto if id(c) not in ja][: max(0, vagas - len(guardadas))]
    return fixos + guardadas + outros


def _numerar(achados: list, depois_de: int = 0) -> list:
    out = sorted(achados, key=lambda c: (c["inicio"], c["fim"]))
    for k, c in enumerate(out, depois_de + 1):
        c["id"] = f"C{k:02d}"
        for campo in ("inicio", "fim", "virada", "chance"):
            c[campo] = round(float(c[campo]), 2)
    return out
