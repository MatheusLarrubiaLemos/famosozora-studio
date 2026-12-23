# QUE JOGO GRAVAR (1.25.0): uma nota de 0 a 100 para cada ideia de jogo ou tema, somada das respostas do dono (ou de quem
# pesquisar por ele) em quatro partes: espaco para canal pequeno, encaixe com o canal e os amigos, procura e momento. Os pesos
# mudam. Quando o dono decide gravar, a nota vira PREVISAO e nao muda mais: 28 dias depois do video, ela e comparada com o que
# aconteceu. Nada vem sozinho da API do YouTube: as regras dela nao deixam usar os dados para criar uma nota (docs/PLANO
# QUALIDADE.md, D41 e D56). Fica em <pasta de trabalho>\canal\jogos.json e e do dono: desligar o canal nao apaga.
import re
import uuid
from datetime import date, timedelta

from canal import api
from nucleo.comum import gravar_json, ler_json

ARQUIVO = "jogos.json"
PARTES = {"espaco": "Espaço para canal pequeno", "encaixe": "Encaixe com o canal e os amigos",
          "procura": "Procura", "momento": "Momento"}  # fmt: skip
PESOS = {"espaco": 30, "encaixe": 30, "procura": 20, "momento": 20}
PERGUNTAS = (
    # (codigo, parte, pergunta, onde olhar, {resposta: (texto, pontos)})
    ("pequenos", "espaco", "Na busca do YouTube pelo jogo, aparecem canais do seu tamanho entre os primeiros?", "youtube",
     {"varios": ("Vários", 100), "um": ("Um ou dois", 60), "nenhum": ("Só canal grande", 10)}),
    ("passaram", "espaco", "Vídeo recente de canal pequeno passou bem das views normais dele?", "youtube",
     {"sim": ("Sim, mais de um", 100), "um": ("Um só", 60), "nao": ("Não achei", 15)}),
    ("combina", "encaixe", "Combina com o que o público do canal já gosta?", "",
     {"sim": ("Muito", 100), "parte": ("Mais ou menos", 55), "nao": ("É bem diferente", 15)}),
    ("amigos", "encaixe", "Dá para jogar com os amigos?", "",
     {"juntos": ("Sim, todos juntos", 100), "alguns": ("Com um ou dois", 70), "sozinho": ("Só sozinho", 35)}),
    ("graca", "encaixe", "O jogo cria confusão, susto ou risada sozinho?", "",
     {"sempre": ("Toda hora", 100), "as_vezes": ("Às vezes", 60), "raro": ("Quase nunca", 15)}),
    ("gente", "procura", "Quanta gente está jogando ou assistindo agora?", "steam",
     {"muita": ("Mais de 20 mil", 100), "media": ("De 2 mil a 20 mil", 70), "pouca": ("Menos de 2 mil", 25)}),
    ("videos", "procura", "Os vídeos do último mês sobre ele têm bastante views?", "youtube",
     {"muitas": ("Sim", 100), "algumas": ("Alguns", 60), "poucas": ("Quase nenhum", 15)}),
    ("novidade", "momento", "Aconteceu algo com o jogo agora?", "",
     {"lancou": ("Lançou ou vai lançar neste mês", 100), "atualizou": ("Atualização grande ou evento", 85),
      "nada": ("Nada de novo", 30)}),
    ("rumo", "momento", "O interesse está subindo?", "tendencias",
     {"subindo": ("Subindo", 100), "igual": ("Parado", 50), "caindo": ("Caindo", 10)}),
)  # fmt: skip
MOMENTO_VALE = 14  # dias: "momento" e "procura" mudam rapido; depois disso, vale olhar de novo
ESPERA = 28  # dias depois do video para dizer como foi
COBRAR_VIDEO = 45  # dias depois de "Vou gravar" sem dizer qual video saiu: a lista de hoje lembra
BOA = 60  # nota a partir da qual a previsao e "vai bem"
MINIMO = 6  # resultados ate o Studio dizer alguma coisa sobre a nota
RESULTADOS = {
    "acima": "Foi melhor que o normal",
    "normal": "Ficou no normal",
    "abaixo": "Foi pior que o normal",
}
ONDE = {"youtube": "https://www.youtube.com/results?search_query={}", "steam": "https://steamdb.info/search/?a=app&q={}",
        "twitch": "https://www.twitch.tv/search?term={}",
        "tendencias": "https://trends.google.com/trends/explore?geo=BR&gprop=youtube&q={}"}  # fmt: skip


def _arquivo():
    return api.pasta_dados() / ARQUIVO


def ler() -> dict:
    """{"pesos", "ideias": [...], "previsoes": [...]}. ValueError = o arquivo existe e nao abre (nunca gravar por cima)."""
    d = ler_json(_arquivo(), None)
    if d is None and _arquivo().exists():
        raise ValueError(f"O arquivo {_arquivo()} está estragado. Conserte ou tire ele da pasta para continuar.")
    d = d if isinstance(d, dict) else {}
    out = {"versao": 1, "pesos": _pesos(d.get("pesos")), "incompletos": {}}
    for k in ("ideias", "previsoes"):
        lista = d.get(k) if isinstance(d.get(k), list) else []
        out[k] = [x for x in lista if _inteiro(x, k)]
        out["incompletos"][k] = [x for x in lista if not _inteiro(x, k)]  # nao aparecem, mas continuam no arquivo
    return out


def _inteiro(x, lista: str) -> bool:
    """Da para mostrar este item? (o arquivo pode ter sido mexido a mao)"""
    if not isinstance(x, dict) or not all(x.get(c) and isinstance(x[c], str) for c in ("id", "jogo")):
        return False
    respostas = x.get("respostas") or {}
    if not isinstance(respostas, dict) or not all(isinstance(v, str) for v in respostas.values()):
        return False
    return lista == "ideias" or isinstance(x.get("nota"), int | float) and isinstance(x.get("resultado") or {}, dict)


def _gravar(dados: dict):
    soltos = dados.get("incompletos") or {}
    dados = {k: v + soltos.get(k, []) if k in ("ideias", "previsoes") else v for k, v in dados.items() if k != "incompletos"}
    api.pasta_dados().mkdir(parents=True, exist_ok=True)
    gravar_json(_arquivo(), dados)


def _pesos(vieram) -> dict:
    out = dict(PESOS)
    for k, v in vieram.items() if isinstance(vieram, dict) else ():
        if k in out and isinstance(v, int | float) and 0 <= v <= 100:
            out[k] = int(v)
    return out if sum(out.values()) else dict(PESOS)


def nota(respostas: dict, pesos: dict) -> dict:
    """{"nota", "de", "ate", "partes": {parte: pontos ou None}, "faltam": [codigos]}. "de" e "ate": a menor e a maior nota
    possivel com o que falta responder. "nota" so existe quando toda parte que pesa tem alguma resposta."""
    pontos, faltam = {k: [] for k in PARTES}, []
    for codigo, parte, _texto, _onde, opcoes in PERGUNTAS:
        dita = opcoes.get(respostas.get(codigo))
        pontos[parte].append(dita[1] if dita else None)
        if not dita and pesos[parte]:
            faltam.append(codigo)
    total = sum(pesos.values())

    def somar(se_faltar):
        return round(sum(pesos[k] * sum(se_faltar if x is None else x for x in v) / len(v) for k, v in pontos.items()) / total)  # fmt: skip

    ditos = {k: [x for x in v if x is not None] for k, v in pontos.items()}
    partes = {k: round(sum(v) / len(v)) if v else None for k, v in ditos.items()}
    vale = all(partes[k] is not None for k in PARTES if pesos[k])
    certa = round(sum(pesos[k] * (partes[k] or 0) for k in PARTES) / total) if vale else None
    return {"nota": certa, "de": somar(0), "ate": somar(100), "partes": partes, "faltam": faltam}


def _texto(valor, tamanho: int) -> str:
    return " ".join(str(valor or "").split())[:tamanho]


def guardar(id_: str, jogo, ideia, respostas, hoje: date) -> str:
    """Cria (id vazio) ou muda uma ideia. ValueError = a frase para o dono."""
    jogo = _texto(jogo, 80)
    if not jogo:
        raise ValueError("Escreva o nome do jogo ou do tema.")
    opcoes = {c: o for c, _p, _t, _onde, o in PERGUNTAS}
    respostas = respostas if isinstance(respostas, dict) else {}
    erradas = [k for k, v in respostas.items() if v and (k not in opcoes or not isinstance(v, str) or v not in opcoes[k])]
    if erradas:
        raise ValueError(f"Não entendi a resposta de “{erradas[0]}”.")
    d = ler()
    atual = next((x for x in d["ideias"] if x["id"] == id_), None)
    if id_ and not atual:
        raise ValueError("Essa ideia não está mais na lista.")
    novas = {k: v for k, v in respostas.items() if v}
    if atual is None:
        atual = {"id": uuid.uuid4().hex[:8], "criada_em": hoje.isoformat()}
        d["ideias"].append(atual)
    antes, quando = atual.get("respostas") or {}, atual.get("respondida_em") or {}
    atual["respondida_em"] = {k: hoje.isoformat() if antes.get(k) != v or not quando.get(k) else quando[k] for k, v in novas.items()}  # fmt: skip
    atual.update(jogo=jogo, ideia=_texto(ideia, 200), respostas=novas)
    _gravar(d)
    return atual["id"]


def conferi(id_: str, hoje: date):
    """O dono olhou de novo e as respostas continuam valendo."""
    d = ler()
    ideia = _achar(d["ideias"], id_)
    ideia["respondida_em"] = dict.fromkeys(ideia.get("respostas") or {}, hoje.isoformat())
    _gravar(d)


def tirar(id_: str):
    d = ler()
    for lista in ("ideias", "previsoes"):
        d[lista] = [x for x in d[lista] if x["id"] != id_]
    _gravar(d)


def mudar_pesos(pesos) -> dict:
    """Muda os pesos (None = os de fabrica). As previsoes ja feitas ficam como estao."""
    d = ler()
    if pesos is not None:
        try:
            pesos = {k: int(pesos[k]) for k in PARTES}
        except (KeyError, OverflowError, TypeError, ValueError):
            raise ValueError("Cada peso precisa ser um número de 0 a 100.") from None
        if not all(0 <= v <= 100 for v in pesos.values()) or not sum(pesos.values()):
            raise ValueError("Cada peso precisa ser um número de 0 a 100, e pelo menos um maior que zero.")
    d["pesos"] = pesos or dict(PESOS)
    _gravar(d)
    return d["pesos"]


def _achar(lista: list, id_: str) -> dict:
    achada = next((x for x in lista if x["id"] == id_), None)
    if not achada:
        raise ValueError("Essa ideia não está mais na lista.")
    return achada


def prever(id_: str, hoje: date) -> str:
    """O dono vai gravar: a nota de hoje fica guardada para comparar depois."""
    d = ler()
    ideia = _achar(d["ideias"], id_)
    n = nota(ideia.get("respostas") or {}, d["pesos"])
    if n["nota"] is None:
        raise ValueError(
            "Responda pelo menos uma pergunta de cada parte antes. Sem isso não há nota para comparar depois."
        )
    d["ideias"].remove(ideia)
    d["previsoes"].append({"id": ideia["id"], "jogo": ideia["jogo"], "ideia": ideia.get("ideia") or "", "em": hoje.isoformat(),
                           "nota": n["nota"], "de": n["de"], "ate": n["ate"], "partes": n["partes"], "pesos": d["pesos"],
                           "respostas": ideia.get("respostas") or {}, "video": "", "saiu_em": "", "resultado": None})  # fmt: skip
    _gravar(d)
    return ideia["id"]


def codigo_do_video(link) -> str:
    achado = re.search(r"(?:v=|youtu\.be/|/shorts/|/live/|/video/)([\w-]{11})(?![\w-])", str(link or ""))
    return achado[1] if achado else str(link).strip() if re.fullmatch(r"[\w-]{11}", str(link or "").strip()) else ""


def anotar(id_: str, link, saiu_em, resultado, views, hoje: date):
    """O video que saiu desta previsao e, depois de 28 dias, como ele foi (resultado: "acima", "normal", "abaixo" ou "")."""
    d = ler()
    p = _achar(d["previsoes"], id_)
    codigo = codigo_do_video(link)
    if str(link or "").strip() and not codigo:
        raise ValueError("Não reconheci o link. Copie o endereço do vídeo no YouTube.")
    try:
        dia = date.fromisoformat(str(saiu_em)) if saiu_em else None
    except ValueError:
        raise ValueError("Escreva a data em que o vídeo saiu.") from None
    if dia and dia > hoje:
        raise ValueError("Essa data ainda não chegou.")
    if dia and dia.isoformat() < str(p.get("em") or ""):
        raise ValueError("Esse vídeo saiu antes de você fazer a previsão, então ele não serve para conferir a nota.")
    if resultado and resultado not in RESULTADOS:
        raise ValueError("Escolha se o vídeo foi melhor, igual ou pior que o normal do canal.")
    if resultado and not dia:
        raise ValueError("Diga em que dia o vídeo saiu.")
    if resultado and (hoje - dia).days < ESPERA:
        raise ValueError(f"Espere {ESPERA} dias depois que o vídeo saiu: antes disso o número ainda engana.")
    try:
        views = int(re.sub(r"[.\s]", "", str(views))) if str(views if views is not None else "").strip() else None
    except ValueError:
        raise ValueError("Escreva as views só com números.") from None
    if views is not None and views < 0:
        raise ValueError("Escreva as views só com números.")
    p.update(video=codigo, saiu_em=dia.isoformat() if dia else "",
             resultado={"lado": resultado, "views": views, "em": hoje.isoformat()} if resultado else None)  # fmt: skip
    _gravar(d)


def do_canal(previsoes: list) -> dict:
    """{id: {"lado", "views"}} das previsoes com video, pelos numeros do canal em 28 dias. So com as contas do Studio aceitas,
    e nunca gravado: numero do YouTube fica so no lugar dele."""
    from canal import comparar, numeros, videos

    com_video = {}
    for p in previsoes:
        if p.get("video") and not p.get("resultado"):
            com_video.setdefault(p["video"], []).append(p["id"])
    if not com_video or not comparar.ligadas():
        return {}
    comparados = comparar.tudo(videos.guardados()["videos"], numeros.ler()["videos"])
    return {i: {"lado": c["lado"], "views": c["views"]} for v, ids in com_video.items() for i in ids
            if (c := comparados.get(v)) and c["janela"] == ESPERA and c["lado"]}  # fmt: skip


def esperando(previsoes: list, pelos_numeros: dict, hoje: date) -> list:
    """As previsoes que ja da para dizer como foram, e ninguem disse."""
    out = []
    for p in previsoes:
        try:
            passou = date.fromisoformat(str(p.get("saiu_em"))) + timedelta(days=ESPERA) <= hoje
        except ValueError:
            continue
        if passou and not p.get("resultado") and p["id"] not in pelos_numeros:
            out.append(p)
    return out


def sem_video(previsoes: list, hoje: date) -> list:
    """As previsoes de um tempo atras em que o dono ainda nao disse qual video saiu."""
    limite = (hoje - timedelta(days=COBRAR_VIDEO)).isoformat()
    return [p for p in previsoes if not p.get("saiu_em") and not p.get("resultado") and str(p.get("em") or limite) <= limite]


def acertos(previsoes: list, pelos_numeros: dict) -> dict:
    """A nota acerta? {"quantos", "altas": [foram bem, total], "baixas": [foram bem, total], "texto"}. Foi bem = ficou no
    normal do canal ou acima."""
    altas, baixas = [0, 0], [0, 0]
    for p in previsoes:
        lado = (p.get("resultado") or pelos_numeros.get(p["id"]) or {}).get("lado")
        if not lado:
            continue
        grupo = altas if p["nota"] >= BOA else baixas
        grupo[1] += 1
        grupo[0] += lado != "abaixo"
    n = altas[1] + baixas[1]
    if n < MINIMO:
        texto = f"Com {MINIMO} resultados o Studio começa a dizer se a nota acerta. Por enquanto: {n}."
    elif not altas[1] or not baixas[1]:
        texto = "Todos os vídeos com resultado estão do mesmo lado da nota, então ainda não dá para saber se ela separa bem."
    else:
        texto = (f"Nota {BOA} ou mais: {altas[0]} de {altas[1]} foram bem. Nota menor: {baixas[0]} de {baixas[1]}. São poucos "
                 "vídeos: use como pista.")  # fmt: skip
        if altas[0] / altas[1] <= baixas[0] / baixas[1]:
            texto += " A nota não está separando os bons dos ruins: vale mudar os pesos."
    return {"quantos": n, "altas": altas, "baixas": baixas, "texto": texto}


def velhas(ideia: dict, hoje: date) -> list:
    """As respostas de procura e momento que ja passaram do prazo."""
    muda = {c for c, parte, *_ in PERGUNTAS if parte in ("procura", "momento")}
    out = []
    for k, dia in (ideia.get("respondida_em") or {}).items():
        try:
            if k in muda and (hoje - date.fromisoformat(str(dia))).days > MOMENTO_VALE:
                out.append(k)
        except ValueError:
            out.append(k)
    return out
