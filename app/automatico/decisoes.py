# AS DECISOES que o dono tomava e agora o Studio toma sozinho (a tabela 2.2 do docs/PLANO AUTOMATICO.md). So contas: nada de
# tela, disco, ffmpeg ou Claude. Quem busca os dados e grava o resultado e o motor (automatico/passos.py).
from nucleo.comum import ler_tempo, tempo_txt

LONGA = 20 * 60.0  # daqui para cima vira episodio tambem
CURTA = 2 * 60.0  # menos que isso e teste de gravacao
SHORT_PRONTO = 3 * 60.0  # video em pe ate aqui ja e um Short
CONVERSA_BOA = 7  # interesse daqui para cima: a conversa fica
PAPO_RUIM = 3  # interesse ate aqui, sem reacao no som: pode sair (se o dono deixou)
CORTOU_DEMAIS = 0.40  # sobrou menos que isso da live: desconfia
CORTOU_NADA = 0.99  # sobrou mais que isso: a analise nao achou nada
FICA_QUASE_INTEIRO = ("plataforma", "terror", "historia")  # categorias em que a live inteira e um bom episodio
MAIOR_EPISODIO = 3 * 3600.0  # editado, passou disso: divide
JOGO_MINIMO = 10 * 60.0  # um jogo com menos que isso na live nao vira episodio separado
JOGOS_MAX = 6


def o_que_fazer(ficha: dict) -> dict:
    """{"shorts", "episodio", "por_que"} de uma gravacao. Os dois False = nao faz nada."""
    dur = float(ficha["duracao"])
    if dur < CURTA:
        return {"shorts": False, "episodio": False, "por_que": f"tem só {tempo_txt(dur)}: parece um teste de gravação"}
    if ficha["altura"] > ficha["largura"] and dur <= SHORT_PRONTO:
        return {"shorts": False, "episodio": False, "por_que": "já é um vídeo em pé e curto"}
    if dur < LONGA:
        return {"shorts": True, "episodio": False, "por_que": "tem menos de 20 minutos: só Shorts"}
    return {"shorts": True, "episodio": True, "por_que": "Shorts e episódio"}


# ------------------------------------------------------------------ o episodio
def _quando(x: dict) -> str:
    return f"{tempo_txt(x['inicio'])} ({x.get('resumo') or x.get('tipo') or 'conversa'})"


def conversas(visao: dict, tem_reacao, tirar_papo: bool) -> list:
    """O que mudar nas conversas de um episodio: [{"o_que": "manter" | "tirar", "inicio", "fim", "motivo", "texto"}].
    visao = revisao_episodio.mostrar(); tem_reacao(inicio, fim) = tem risada, grito ou susto ali?
    tirar_papo = o dono aceitou que papo sem graca saia sozinho. Sem o sim, ele fica no video."""
    out = []
    for c in visao.get("saem") or []:
        if (c.get("interesse") or 0) >= CONVERSA_BOA:
            out.append({"o_que": "manter", "inicio": c["inicio"], "fim": c["fim"], "motivo": "",
                        "texto": f"Mantive a conversa de {_quando(c)}: o interesse dela é {c['interesse']}."})  # fmt: skip
    for c in (visao.get("podem") or []) if tirar_papo else []:
        nota = c.get("interesse")
        if nota is None or nota > PAPO_RUIM or tem_reacao(c["inicio"], c["fim"]):
            continue
        out.append({"o_que": "tirar", "inicio": c["inicio"], "fim": c["fim"], "motivo": "papo sem interesse e sem reação",
                    "texto": f"Tirei o papo de {_quando(c)}: interesse {nota}, sem risada e sem reação."})  # fmt: skip
    return out


def tamanho(
    original: float, ficou: float, versao: str, ja_refez: bool, categoria: str = "", falhou: bool = False
) -> str:
    """categoria = a do pedido: num episodio de serie, ficar quase inteiro esta certo, a nao ser que a analise tenha falhado
    (e, em plataforma, terror e historia, nem isso segura o video). Sem ela, a conta de sempre:
    "ok", "padrao" (cortou demais: volta para a versao Padrao), "anotar" (cortou demais, e ja e a Padrao),
    "refazer" (quase nada saiu: analisa de novo) ou "precisa" (analisou de novo e continuou assim)."""
    if original <= 0:
        return "ok"
    parte = ficou / original
    if parte < CORTOU_DEMAIS:
        return "anotar" if (versao or "padrao") == "padrao" else "padrao"
    if parte > CORTOU_NADA:
        if categoria and (categoria in FICA_QUASE_INTEIRO or not falhou):
            return "ok"
        return "precisa" if ja_refez else "refazer"
    return "ok"


# ------------------------------------------------------------------ a live mudou de jogo no meio?
def pedido_dos_jogos(blocos: list) -> str:
    """O pedido curto ao Claude: so os resumos que a analise ja fez, com a hora."""
    linhas = [f"[{tempo_txt(b['inicio'])}] {b.get('resumo') or ''}" + (f" (lugar: {b['lugar']})" if b.get("lugar") else "")
              for b in blocos]  # fmt: skip
    return (
        "Abaixo está o resumo de cada parte de uma live de gameplay, com a hora em que começa.\n"
        "Diga quais JOGOS foram jogados e quando cada um começou. Fase, chefe, mapa, minijogo, menu e conversa dentro do\n"
        "mesmo jogo NÃO são outro jogo. Falar de um jogo não é jogar ele. Na dúvida, responda um jogo só.\n\n"
        'Responda só com este JSON: {"certeza": "alta" ou "baixa", "jogos": [{"jogo": "nome", "inicio": "HH:MM:SS"}]}\n\n'
        + "\n".join(linhas)
    )


def erros_dos_jogos(dados, duracao: float) -> list:
    """O que esta errado na resposta (lista vazia = vale)."""
    if not isinstance(dados, dict) or not isinstance(dados.get("jogos"), list) or not dados["jogos"]:
        return ['falta a lista "jogos"']
    erros, antes = [], -1.0
    if dados.get("certeza") not in ("alta", "baixa"):
        erros.append('"certeza" precisa ser "alta" ou "baixa"')
    for n, j in enumerate(dados["jogos"], 1):
        try:
            t = float(ler_tempo(j["inicio"]))
        except (KeyError, TypeError, ValueError):
            erros.append(f"jogo {n}: o início não é uma hora válida")
            continue
        if not str(j.get("jogo") or "").strip():
            erros.append(f"jogo {n}: falta o nome")
        if not 0 <= t < duracao or t <= antes:
            erros.append(f"jogo {n}: o início está fora da live ou fora de ordem")
        antes = t
    return erros


def divisas_dos_jogos(dados: dict, duracao: float) -> list:
    """[(tempo, nome do jogo que comeca ali)]. Vazia = um jogo so, ou sem certeza: nao divide."""
    if dados.get("certeza") != "alta":
        return []
    jogos = []
    for j in dados["jogos"]:
        nome = str(j["jogo"]).strip()
        if not jogos or jogos[-1][1].casefold() != nome.casefold():
            jogos.append((float(ler_tempo(j["inicio"])), nome))
    if not 2 <= len(jogos) <= JOGOS_MAX:
        return []
    pontas = [0.0, *(t for t, _ in jogos[1:]), float(duracao)]
    if any(b - a < JOGO_MINIMO for a, b in zip(pontas, pontas[1:])):
        return []
    return jogos[1:]


# ------------------------------------------------------------------ titulo e thumb
def melhor_titulo(titulos: list) -> int:
    """Qual das opcoes usar. Todas ja passaram na prova (publicacao/embalagem.py), da melhor para a pior."""
    return 0 if titulos else -1


def melhor_thumb(thumbs: list) -> int:
    """A primeira com a camera e que nao parece uma ja usada; senao a primeira que nao parece; senao a primeira."""
    if not thumbs:
        return -1
    notas = [(bool(t.get("parecida")), bool(t.get("sem_camera")), n) for n, t in enumerate(thumbs)]
    return min(notas)[2]


# ------------------------------------------------------------------ os erros
SINAL_LIMITE = "limite de uso do seu plano do Claude acabou"
SINAL_LOGIN = "login do Claude neste computador venceu"
SINAL_SEM_CLAUDE = "Não achei o Claude Code"
# o Windows esta desligando ou fechando tudo: programa novo nem abre (0xC0000142), ou e interrompido (0xC000013A)
SINAIS_FECHANDO = ("código 3221225794", "código 3221225786")


def tipo_do_erro(texto: str) -> str:
    """ "limite", "login", "sem_claude", "disco", "fechando" ou "" (erro do passo mesmo)."""
    texto = str(texto or "")
    if SINAL_LIMITE in texto:
        return "limite"
    if SINAL_LOGIN in texto:
        return "login"
    if SINAL_SEM_CLAUDE in texto:
        return "sem_claude"
    if any(s in texto for s in SINAIS_FECHANDO):
        return "fechando"
    baixo = texto.lower()
    if "no space left" in baixo or "not enough space" in baixo or "espaço insuficiente" in baixo or "errno 28" in baixo:
        return "disco"
    return ""
