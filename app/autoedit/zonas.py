# ZONAS PROIBIDAS (1.20.0, Fase 2): os trechos que NUNCA entram nos melhores momentos. Gravadas em
# <projeto>\analise\zonas.json: {"versao", "zonas": [{inicio, fim, tipo, fonte, confianca}], "episodios": [...]}.
#   tipo  : intro | despedida | outro | menu | loading | lobby | papo | alucinacao
#   fonte : regra (palavras-chave), claude (trechos_nao_usar, Fase 3), sinais (cenas de menu/loading), preparo (o
#           outro achado no fim e as frases inventadas pelo Whisper, da Fase 1)
# A REGRA olha so o comeco e o fim de cada episodio (os primeiros e os ultimos 5 min): uma frase com palavra de
# intro ("fala galera", "hoje a gente vai"...) ou de despedida ("se inscreve", "até o próximo"...) vira zona com
# 3 s de folga; frases seguidas viram uma zona so, e a intro encosta no comeco do episodio (a despedida, no fim).
# A zona e DURA: um momento que invade tem a borda recuada (0,5 s de folga); se sobrar menos de 12 s, ele sai.
# Episodios: a live inteira e um episodio so, ou as "partes" do projeto.json (video feito pelo Juntar partes).
from pathlib import Path

from nucleo.comum import carregar_config, gravar_json, ler_json

VERSAO = 1
ARQUIVO = "zonas.json"
ARQUIVO_JANELAS = "zonas_janelas.json"  # as da triagem do ano, na pasta de uma live que ja tem projeto (1.21.0)
TIPOS = ("intro", "despedida", "outro", "menu", "loading", "lobby", "papo", "alucinacao")
OLHAR = 5 * 60.0  # a regra olha os primeiros e os ultimos 5 min de cada episodio
FOLGA_FRASE = 3.0  # segundos em volta da frase marcada
EMENDAR = 30.0  # frases de intro/despedida a menos disso viram uma zona so
ENCOSTAR = 20.0  # intro que comeca ate aqui encosta no comeco do episodio (despedida: no fim)
FOLGA_BORDA = 0.5  # o momento recua ate 0,5 s antes/depois da zona
MOMENTO_MINIMO = 12.0  # sobrou menos que isso fora das zonas: o momento sai

PALAVRAS_INTRO = ["fala galera", "fala pessoal", "fala rapaziada", "salve galera", "bom dia galera", "boa tarde galera",
                  "boa noite galera", "sejam bem vindos", "seja bem vindo", "bem vindos a mais", "mais um episódio",
                  "hoje a gente vai", "hoje nós vamos", "hoje vamos", "no episódio de hoje", "estão me ouvindo",
                  "tá me ouvindo", "tão me ouvindo", "what's up guys", "hey guys", "welcome back", "today we",
                  "can you hear me", "in today's episode"]  # fmt: skip
PALAVRAS_DESPEDIDA = ["se inscreve", "se inscreva", "deixa o like", "deixa o seu like", "deixe o like",
                      "ativa o sininho", "ative o sininho", "até o próximo", "até a próxima", "até mais galera",
                      "valeu galera", "é isso galera", "obrigado por assistir", "obrigada por assistir",
                      "tchau galera", "falou galera", "subscribe", "leave a like", "see you next",
                      "thanks for watching", "see you guys"]  # fmt: skip


def palavras(perfil: dict | None = None) -> tuple:
    """(intro, despedida): as de sempre (acima) + as que voce pos no config.json (mm_palavras_intro /
    mm_palavras_despedida) + as do perfil da serie."""
    from autoedit.alucinacao import simples

    cfg = carregar_config()
    perfil = perfil or {}
    intro = PALAVRAS_INTRO + list(cfg.get("mm_palavras_intro") or []) + list(perfil.get("palavras_intro") or [])
    desp = (PALAVRAS_DESPEDIDA + list(cfg.get("mm_palavras_despedida") or [])
            + list(perfil.get("palavras_despedida") or []))  # fmt: skip
    return [simples(p) for p in intro if simples(p)], [simples(p) for p in desp if simples(p)]


def _tem(texto: str, lista: list) -> bool:
    from autoedit.alucinacao import simples

    t = f" {simples(texto)} "
    return any(f" {p} " in t for p in lista)


def _emendar(trechos: list, distancia: float) -> list:
    out = []
    for a, b in sorted(trechos):
        if out and a - out[-1][1] <= distancia:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def pela_regra(segmentos: list, ep_inicio: float, ep_fim: float, perfil: dict | None = None) -> list:
    """As zonas de intro e despedida de UM episodio pelas palavras-chave (segmentos da transcricao)."""
    intro, desp = palavras(perfil)
    achou_i, achou_d = [], []
    for s in segmentos:
        a, b = float(s.get("inicio", 0)), float(s.get("fim", 0))
        if b <= ep_inicio or a >= ep_fim:
            continue
        if a < ep_inicio + OLHAR and _tem(s.get("texto"), intro):
            achou_i.append((max(ep_inicio, a - FOLGA_FRASE), min(ep_fim, b + FOLGA_FRASE)))
        if b > ep_fim - OLHAR and _tem(s.get("texto"), desp):
            achou_d.append((max(ep_inicio, a - FOLGA_FRASE), min(ep_fim, b + FOLGA_FRASE)))
    out = []
    for k, (a, b) in enumerate(_emendar(achou_i, EMENDAR)):
        a = ep_inicio if k == 0 and a - ep_inicio <= ENCOSTAR else a
        out.append(_zona(a, b, "intro", "regra", "alta" if k == 0 else "media"))
    despedidas = _emendar(achou_d, EMENDAR)
    for k, (a, b) in enumerate(despedidas):
        ultimo = k == len(despedidas) - 1
        b = ep_fim if ultimo and ep_fim - b <= ENCOSTAR else b
        out.append(_zona(a, b, "despedida", "regra", "alta" if ultimo else "media"))
    return out


def _zona(a: float, b: float, tipo: str, fonte: str, confianca: str = "alta") -> dict:
    return {"inicio": round(float(a), 3), "fim": round(float(b), 3), "tipo": tipo, "fonte": fonte,
            "confianca": confianca}  # fmt: skip


def pelos_sinais(cenas: list) -> list:
    """Menu e loading das cenas que o Claude olhou (analise\\cenas.json)."""
    from autoedit.classificar_cenas import A_CADA

    out = []
    for c in cenas or []:
        tipo = c.get("tipo")
        if tipo in ("menu", "loading", "lobby"):
            out.append(_zona(c["tempo"], float(c["tempo"]) + A_CADA, tipo, "sinais", c.get("confianca", "media")))
    return juntar(out)


def do_claude(trechos_nao_usar: list) -> list:
    """Os trechos que o Claude mandou nao usar (Fase 3): [{inicio, fim, tipo}] (tempos em s)."""
    out = []
    for t in trechos_nao_usar or []:
        try:
            a, b = float(t["inicio"]), float(t["fim"])
        except (KeyError, TypeError, ValueError):
            continue
        if b > a:
            out.append(_zona(a, b, t.get("tipo") if t.get("tipo") in TIPOS else "papo", "claude", "media"))
    return out


def do_preparo(preparo: dict | None, ep_inicio: float = 0.0) -> list:
    """O outro achado no fim e as frases inventadas pelo Whisper (analise\\episodio_serie.json da Fase 1)."""
    if not isinstance(preparo, dict):
        return []
    out = []
    dur, fim_util = float(preparo.get("duracao") or 0), float(preparo.get("fim_util") or 0)
    if dur and fim_util and fim_util < dur - 0.05:
        achou = (preparo.get("outro") or {}).get("achou")
        out.append(_zona(ep_inicio + fim_util, ep_inicio + dur, "outro", "preparo", "alta" if achou else "media"))
    for a in preparo.get("alucinacoes") or []:
        out.append(_zona(ep_inicio + float(a["inicio"]), ep_inicio + float(a["fim"]), "alucinacao", "preparo"))
    return out


def juntar(zonas: list) -> list:
    """Em ordem; zonas do MESMO tipo que se encostam viram uma so."""
    out = []
    for z in sorted(zonas, key=lambda z: (z["inicio"], z["fim"])):
        if out and out[-1]["tipo"] == z["tipo"] and z["inicio"] <= out[-1]["fim"] + 0.05:
            out[-1] = {**out[-1], "fim": max(out[-1]["fim"], z["fim"])}
        else:
            out.append(dict(z))
    return out


def episodios_do_projeto(pasta: Path, duracao: float) -> list:
    """[(inicio, fim)] de cada episodio: as "partes" do projeto.json (Juntar partes) ou a live inteira."""
    projeto = ler_json(Path(pasta) / "projeto.json", {}) or {}
    partes = [(float(p["inicio"]), float(p["fim"])) for p in projeto.get("partes") or []
              if isinstance(p, dict) and "inicio" in p and "fim" in p]  # fmt: skip
    return partes or [(0.0, float(duracao))]


def outros_no_meio(video: Path, eps: list) -> list:
    """Video juntado de episodios ja publicados: o outro do canal no fim de cada episodio (menos o ultimo, que o
    render ja troca pelo outro padrao... e tambem o ultimo: ele nao entra nos melhores momentos)."""
    from videos_longos import outro as outro_mod

    arq = outro_mod.achar_outro()
    info = outro_mod.info_outro(arq) if arq else None
    if not arq or not info:
        return []
    out = []
    for a, b in eps:
        r = outro_mod.achar_no_fim(video, b, arq, info, inicio=a)
        if r["achou"]:
            out.append(_zona(r["outro_inicio"], b, "outro", "sinais"))
    return out


def achar(pasta: Path, duracao: float, perfil: dict | None = None, trechos_nao_usar=(), video=None,
          preparo: dict | None = None) -> dict:  # fmt: skip
    """Todas as zonas do projeto (regra + sinais + preparo + Claude), sem gravar nada.
    video = o video (so para achar o outro no fim de cada episodio de um video juntado).
    preparo = onde o video acaba de verdade ({"duracao", "fim_util"...}); None = o do analise\\episodio_serie.json."""
    pasta = Path(pasta)
    preparo = preparo if preparo is not None else ler_json(pasta / "analise" / "episodio_serie.json", None)
    segs = (ler_json(pasta / "transcricao.json", {}) or {}).get("segmentos") or []
    eps = episodios_do_projeto(pasta, duracao)
    zonas = []
    for a, b in eps:
        zonas += pela_regra(segs, a, b, perfil)
    zonas += pelos_sinais((ler_json(pasta / "analise" / "cenas.json", {}) or {}).get("cenas") or [])
    zonas += do_preparo(preparo)
    zonas += do_claude(trechos_nao_usar)
    if video is not None and len(eps) > 1:
        zonas += outros_no_meio(Path(video), eps)
    if len(eps) > 1 or not isinstance(preparo, dict) or "alucinacoes" not in preparo:
        from autoedit import alucinacao

        zonas += [_zona(x["inicio"], x["fim"], "alucinacao", "preparo") for x in alucinacao.marcar(segs)]
    return {"versao": VERSAO, "zonas": juntar(zonas), "episodios": [{"inicio": a, "fim": b} for a, b in eps]}


def calcular(pasta: Path, duracao: float, perfil: dict | None = None, trechos_nao_usar=(), video=None,
             preparo: dict | None = None, arquivo: str = ARQUIVO) -> dict:  # fmt: skip
    """Acha todas as zonas do projeto (veja achar) e grava em analise\\zonas.json. arquivo = ARQUIVO_JANELAS: a triagem
    do ano guarda as dela a parte, sem mexer nas que a analise da propria live gravou."""
    from autoedit.base import pasta_analise

    dados = achar(pasta, duracao, perfil, trechos_nao_usar, video, preparo)
    gravar_json(pasta_analise(pasta) / arquivo, dados)
    return dados


def guardadas(pasta: Path, arquivo: str = ARQUIVO) -> list:
    """As zonas ja calculadas do projeto ([] = nenhuma)."""
    dados = ler_json(Path(pasta) / "analise" / arquivo, None)
    return [z for z in (dados or {}).get("zonas") or [] if isinstance(z, dict)] if isinstance(dados, dict) else []


def da_fonte(pasta: Path) -> list:
    """Tudo o que nao pode aparecer num video feito com esta live (serie e retrospectiva): as zonas da analise dela e as
    que a triagem do ano achou. Ate a 1.21.0 as da triagem se perdiam na live que ja estava transcrita."""
    return juntar(guardadas(pasta) + guardadas(pasta, ARQUIVO_JANELAS))


def divisas(pasta: Path) -> list:
    """Onde cada episodio comeca (menos o 1o), pelo zonas.json: [] = um episodio so."""
    dados = ler_json(Path(pasta) / "analise" / ARQUIVO, None)
    eps = (dados or {}).get("episodios") or [] if isinstance(dados, dict) else []
    return [float(e["inicio"]) for e in eps[1:] if isinstance(e, dict) and "inicio" in e]


def encaixar(a: float, b: float, zonas: list, minimo: float = MOMENTO_MINIMO) -> tuple | None:
    """O momento [a, b) fora das zonas: recua as bordas (FOLGA_BORDA) e, se uma zona cair no meio, fica o maior
    pedaco. None = sobrou menos que 'minimo'."""
    pedacos = [(a, b)]
    for z in zonas:
        za, zb = float(z["inicio"]) - FOLGA_BORDA, float(z["fim"]) + FOLGA_BORDA
        novos = []
        for x, y in pedacos:
            if zb <= x or za >= y:
                novos.append((x, y))
                continue
            if za > x:
                novos.append((x, za))
            if zb < y:
                novos.append((zb, y))
        pedacos = novos
    pedacos = [(x, y) for x, y in pedacos if y - x >= minimo]
    return max(pedacos, key=lambda p: p[1] - p[0]) if pedacos else None


def entre(a: float, b: float, zonas: list) -> bool:
    """Tem alguma zona (ou parte dela) entre a e b?"""
    return any(float(z["inicio"]) < b and float(z["fim"]) > a for z in zonas)


def segundos_em_zona(trechos: list, zonas: list) -> float:
    """Quantos segundos dos trechos [(a, b)] caem dentro de zonas (para o checklist e os testes)."""
    total = 0.0
    for a, b in trechos:
        for z in zonas:
            total += max(0.0, min(b, float(z["fim"])) - max(a, float(z["inicio"])))
    return total
