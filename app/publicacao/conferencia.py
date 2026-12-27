# PRONTO PARA PUBLICAR? (1.25.0): junta, para um video da revisao, tudo o que da para conferir antes de publicar:
#   tecnica   volume, tela preta, claroes, som e imagem juntos (medir_video.py), palavra cortada, texto fora da area do celular
#   edicao    promessa do titulo, desfecho sem preparacao, virada do Short, som em cima da fala, imagem parada, ja publicado
#   politica  titulo e thumb, sangue nos 7 primeiros segundos, crianca, musica, historia propria (regras do YouTube)
# Serie e retrospectiva usam tambem o checklist da revisao delas (videos_longos/revisao_serie.py).
# Cada item: {"grupo", "ok": True | False | None (nao da para saber daqui: o dono olha), "para": bool, "texto", "detalhe"}.
# "para" com ok False = so publica se o dono disser que e assim mesmo. O Studio nunca promete que o YouTube vai aprovar.
import re
from pathlib import Path

from nucleo.comum import carregar_config, ler_ajustes, ler_json, salvar_ajustes
from nucleo.registro import registrar

TECNICA, EDICAO, POLITICA = "tecnica", "edicao", "politica"
PARADO_S = 30.0  # imagem parada e ninguem falando por mais que isto: avisa
DENTRO_DA_PALAVRA = 0.08  # segundos: a transcricao erra um pouco a ponta da palavra
AJUSTE_MOTIVO = "motivos_de_repetir"  # {tipo: a ultima resposta do dono}
MOTIVO_MINIMO = 10  # letras
PERTO_DA_EMENDA = 1.0  # segundos (mais que os 0,6 perdoados em cada ponta): tela preta ou imagem parada aqui foi a edicao que pos
DO_JOGO = {"preto": 3.0, "congelado": 10.0}  # longe das emendas, ate isto pode ser do jogo (carregando, morte, menu): so avisa
NUMEROS = {n: k for k, n in enumerate("tres quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis "
                                      "dezessete".split(), 3)} | {"catorze": 14}  # fmt: skip
_IDADE = re.compile(  # no texto sem acento
    r"((?:\b\w+ ){0,4})\b(tenho|completei|fiz|vou fazer|estou com|to com|tem|completou|fez|vai fazer|esta com|ta com) (?:so )?"
    r"(\d{1,2}|" + "|".join(NUMEROS) + r") an(?:os|inhos)\b ?(\w*) ?(\w*)")  # fmt: skip
_EU = ("tenho", "completei", "fiz", "vou fazer", "estou com", "to com")
_GENTE = set("ele ela tu voce vc filho filha menino menina moleque irmao irma primo prima sobrinho sobrinha garoto garota crianca "
             "amigo amiga adolescente".split())  # fmt: skip
_NAO_E_IDADE = set("de que atras isso nisso no na nos nas nesse nessa neste nesta naquele naquela casado casada juntos".split())


# ------------------------------------------------------------------ de que material o video foi feito
def _pasta(item: dict) -> Path:
    from nucleo import comum

    return comum.PASTA_SHORTS / str(item.get("projeto") or "")


def tipo_de(item: dict) -> str:
    """ "short", "episodio", "serie", "top10" ou "retrospectiva"."""
    if item["tipo"] == "short":
        return "short"
    projeto = ler_json(_pasta(item) / "projeto.json", {}) or {}
    if projeto.get("tipo") == "melhores_serie":
        if str((item.get("episodio") or {}).get("id")) == "top10":
            return "top10"
        return "retrospectiva" if projeto.get("modo") == "retrospectiva" else "serie"
    return "retrospectiva" if projeto.get("tipo") == "compilacao" else "episodio"


def _episodio_json(item: dict) -> dict:
    return ler_json(Path(item["video"]).parent / "episodio.json", {}) or {}


def _video_da_serie(item: dict) -> dict:
    videos = (ler_json(_pasta(item) / "melhores.json", {}) or {}).get("videos") or []
    ident = str((item.get("episodio") or {}).get("id"))
    return next((v for v in videos if str(v.get("id")) == ident), {})


def _mapa(item: dict) -> list:
    """[[no video, quanto dura, na live, velocidade]] do episodio ([] = feito antes de o Studio guardar isso)."""
    return [m for m in _episodio_json(item).get("mapa") or [] if isinstance(m, list) and len(m) == 4]


def como_foi_feito(item: dict) -> dict:
    """{"cortes": [segundos das emendas no video], "efeitos": [...], "esperados": [o que e parado ou preto de proposito]}."""
    from qualidade import lado

    vazio = {"cortes": [], "efeitos": [], "esperados": []}
    try:
        tipo = tipo_de(item)
        if tipo == "short":
            chave = f"{int(item.get('n') or 0):02d}"
            achado = next((x for x in lado.contar_shorts(_pasta(item), 0) if x["chave"] == chave), vazio)
        elif tipo == "episodio":
            achado = _do_episodio(item)
        else:
            ident = str((item.get("episodio") or {}).get("id"))
            achado = next((x for x in lado.contar_serie(_pasta(item), 0) if str(x["chave"]) == ident), vazio)
    except Exception as e:  # noqa: BLE001 (projeto antigo ou incompleto: mede sem saber das emendas)
        registrar("pronto para publicar: não achei as emendas do vídeo", e)
        return vazio
    return {k: list(achado.get(k) or []) for k in vazio}


def _do_episodio(item: dict) -> dict:
    """O que fica entre os trechos da live (cartao, imagem que para, lembranca, outro) foi posto de proposito: ali a imagem para e
    o som some. Tela preta, so no escurecer de cada ponta: um cartao inteiro preto e defeito."""
    cortes, esperados, fim = [], [], 0.0
    for t, dura, *_ in _mapa(item):
        if t > 0.05:
            cortes.append(t)
            lado = {"inicio": max(0.0, fim - 0.6), "fim": t + 0.6, "motivo": "emenda ou cartão"}
            esperados += [{**lado, "tipo": "congelado"}, {**lado, "tipo": "silencio"}]
            esperados += [{"inicio": max(0.0, x - 0.6), "fim": x + 0.6, "tipo": "preto", "motivo": "emenda"} for x in {fim, t}]
            if t - fim > 0.1:
                cortes.append(fim)
        fim = t + dura
    total = float(_episodio_json(item).get("duracao") or 0)
    if fim and total > fim:
        esperados.append({"inicio": fim - 0.6, "fim": total + 1, "motivo": "outro"})
    return {"cortes": cortes, "efeitos": [], "esperados": esperados}


def trechos(item: dict) -> dict:
    """{projeto da live: [(inicio, fim)]}: de onde na live saiu cada pedaco deste video."""
    from autoedit.banco_momentos import _nome_da_live

    tipo, pasta = tipo_de(item), _pasta(item)
    if tipo == "short":
        corte = _corte(item)
        try:
            return {pasta.name: [_tempos(corte)]}
        except (KeyError, TypeError, ValueError):
            return {}
    if tipo == "episodio":
        return {pasta.name: [(m[2], m[2] + m[1] * m[3]) for m in _mapa(item)]}
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    if projeto.get("tipo") == "compilacao":  # retrospectiva do jeito antigo
        out = {}
        for c in (ler_json(pasta / "compilacao.json", {}) or {}).get("clipes") or []:
            if c.get("projeto") and isinstance(c.get("inicio"), (int, float)) and isinstance(c.get("fim"), (int, float)):
                out.setdefault(_nome_da_live(c["projeto"]), []).append((float(c["inicio"]), float(c["fim"])))
        return out
    donos = {str(f.get("ep")): _nome_da_live(f["projeto"]) for f in projeto.get("fontes") or [] if f.get("projeto")}
    out = {}
    for m in _video_da_serie(item).get("momentos") or []:
        a, b = (m.get("trecho") or [None, None])[:2]
        if str(m.get("ep")) in donos and isinstance(a, (int, float)) and isinstance(b, (int, float)) and b > a:
            out.setdefault(donos[str(m["ep"])], []).append((float(a), float(b)))
    return out


def _corte(item: dict) -> dict:
    from shorts.cortes import ler_cortes

    cortes = (ler_cortes(_pasta(item), gravar_migracao=False) or {}).get("cortes") or []
    n = int(item.get("n") or 0)
    return cortes[n - 1] if 0 < n <= len(cortes) and isinstance(cortes[n - 1], dict) else {}


def _tempos(corte: dict) -> tuple:
    from nucleo.comum import ler_tempo

    return ler_tempo(corte["inicio"]), ler_tempo(corte["fim"])


# ------------------------------------------------------------------ quanto ja foi publicado
def ja_publicado(item: dict) -> dict | None:
    """{"mesmo": % do video que ja saiu num video do mesmo formato (Short com Short, longo com longo), "outro": % que ja saiu no
    outro formato, "onde": [titulos]}. So conta o que tem link (agendado ou no ar). None = nao da para saber (projeto antigo, ou o
    banco de momentos nao respondeu)."""
    from autoedit import banco_momentos
    from autoedit.papeis import Tirados

    pedacos = trechos(item)
    total = sum(b - a for lista in pedacos.values() for a, b in lista)
    if total <= 0:
        return None
    codigo_proprio, soma, onde = _nome_no_banco(item), {"mesmo": 0.0, "outro": 0.0}, {}
    usos = banco_momentos.publicados(list(pedacos))
    if not usos:  # com o banco bom, toda live perguntada volta na resposta
        return None
    for live, lista in pedacos.items():
        grupos = {"mesmo": [], "outro": []}
        meus = Tirados(lista)
        for u in usos.get(live) or []:
            quanto = meus.segundos(u["inicio"], u["fim"])
            if u["video"] == codigo_proprio or quanto < 1:
                continue
            igual = (u["tipo"] == "short") == (item["tipo"] == "short")
            grupos["mesmo" if igual else "outro"].append((u["inicio"], u["fim"]))
            nome = u["titulo"] or u["video"]
            onde[nome] = onde.get(nome, 0.0) + quanto
        for g, tirados in grupos.items():
            fora = Tirados(tirados)
            soma[g] += sum(fora.segundos(a, b) for a, b in lista)
    return {
        **{g: min(100, round(100 * s / total)) for g, s in soma.items()},
        "onde": sorted(onde, key=onde.get, reverse=True)[:4],
    }


def _nome_no_banco(item: dict) -> str:
    """O nome deste mesmo video na tabela de usos (ele nao conta contra ele mesmo)."""
    projeto, ep, tipo = str(item.get("projeto") or ""), item.get("episodio") or {}, tipo_de(item)
    if tipo == "short":
        return f"{projeto}/{Path(item['video']).name}"
    return f"{projeto}/episodio {ep.get('numero') or 1}" if tipo == "episodio" else f"{projeto}/{ep.get('id')}"


def limite_repetido(cfg: dict) -> float:
    try:
        return max(0.0, min(100.0, float(cfg.get("conferir_repetido_maximo", 50))))
    except (TypeError, ValueError):
        return 50.0


def motivo_de_antes(item: dict) -> str:
    return str((ler_ajustes().get(AJUSTE_MOTIVO) or {}).get(tipo_de(item)) or "")


def lembrar_motivos(itens: list):
    novos = {tipo_de(i): i["motivo_repetido"] for i in itens if i.get("motivo_repetido")}
    if novos:
        salvar_ajustes({AJUSTE_MOTIVO: {**(ler_ajustes().get(AJUSTE_MOTIVO) or {}), **novos}})


# ------------------------------------------------------------------ a conferencia
class _Lista:
    def __init__(self):
        self.itens = []

    def por(self, grupo: str, ok, texto: str, detalhe: str = "", para: bool = False, espera: bool = False):
        """espera = so falta o processo que esta conferindo acabar (a tela nao mostra enquanto ele roda)."""
        self.itens.append({"grupo": grupo, "ok": ok, "para": bool(para and ok is False), "texto": texto,
                           "detalhe": "" if ok else detalhe, "espera": espera})  # fmt: skip


def conferir(item: dict, cfg: dict | None = None) -> dict:
    """{"itens": [...], "medido": bool, "repetido": {...} | None, "pede_motivo": bool}. Uma parte que der erro vira aviso no log e
    fica como "nao consegui conferir" (a revisao tem que abrir); se ela tem algo que para, tambem pede o "assim mesmo"."""
    cfg, lista = cfg if cfg is not None else carregar_config(), _Lista()
    fora = {"repetido": None, "pede_motivo": False}
    tipo = tipo_de(item)
    for nome, parte in (("o arquivo", _tecnica), ("a montagem", _montagem), ("a edição", _edicao),
                        ("o que já foi publicado", _repetido), ("as regras do YouTube", _politica)):  # fmt: skip
        try:
            parte(item, tipo, cfg, lista.por, fora)
        except Exception as e:  # noqa: BLE001
            registrar(f"pronto para publicar: não consegui conferir {nome}", e)
            grave = parte in (_tecnica, _montagem, _politica)
            lista.por(EDICAO, False if grave else None, f"Conferir {nome}", f"Não consegui conferir {nome}: um arquivo do projeto pode "
                      "estar estragado. Assista antes de publicar.", grave)  # fmt: skip
    from publicacao import medir_video

    g = medir_video.guardado(item["video"])
    return {**fora, "itens": lista.itens, "medido": bool(g.get("medida") or g.get("erro")), "tipo": tipo}


def _tecnica(item, tipo, cfg, por, fora):
    from publicacao import medir_video
    from qualidade import medidas

    g = medir_video.guardado(item["video"])
    if g.get("erro"):
        return por(TECNICA, False, "O vídeo abre e dá para medir", f"Não consegui abrir este vídeo: ele pode estar estragado. Gere de "
                   f"novo ou assista antes. ({g['erro'][:120]})", True)  # fmt: skip
    if not g.get("medida"):
        return por(TECNICA, None, "Imagem e som do arquivo", "Ainda não foi conferido.", espera=True)
    nome = {"short": "short", "episodio": "episodio"}.get(tipo, "serie")
    m, feito = g["medida"], como_foi_feito(item)
    achados = medidas.julgar(m, nome, feito["esperados"], medidas.limites_de(nome, cfg))
    por_id = {a["id"]: _do_jogo(a, m, feito) for a in achados}
    sem_medida = {"sincronia": "Não deu para medir o começo do som." if m.get("comeco_som_ms") is None else "",
                  "clarao": "Vídeo longo: os clarões não foram contados." if m.get("claroes") is None else "",
                  "sem_imagem": "Vídeo longo: conferi em volta das emendas e uma amostra do resto. Uma tela preta curta longe delas "
                                "pode ter escapado." if m.get("rapido") else ""}  # fmt: skip
    for ids, certo in ((("sem_som", "volume", "pico"), "Volume no padrão do YouTube"),
                       (("sincronia", "fim_som"), "Som e imagem começam juntos"),
                       (("sem_imagem", "preto", "congelado"), "Sem tela preta nem imagem congelada"),
                       (("clarao",), "Sem clarões demais"), (("silencio",), "Sem silêncio total"),
                       (("fps", "duracao"), "Tamanho e ritmo dos quadros")):  # fmt: skip
        ruins = [por_id[i] for i in ids if i in por_id]
        falta = sem_medida.get(ids[0], "")
        if not ruins:
            por(TECNICA, None if falta else True, certo + (" nas emendas" if ids[0] == "clarao" and m.get("rapido") and not falta
                else ""), falta)  # fmt: skip
        for a in ruins:
            por(TECNICA, False, certo, a["texto"], a["gravidade"] == "bloqueia")


def _do_jogo(achado: dict, medida: dict, feito: dict) -> dict:
    """Tela preta curta ou menu parado longe de qualquer emenda deve ser do proprio jogo: avisa, mas nao para."""
    limite = DO_JOGO.get(achado["id"])
    if not limite or achado["gravidade"] != "bloqueia" or len(achado["trechos"]) >= 20:  # (o julgar guarda ate 20)
        return achado
    pontos = [0.0, float(medida.get("duracao") or 0), *feito["cortes"], *feito["efeitos"]]
    for t in achado["trechos"]:
        if t["fim"] - t["inicio"] >= limite:
            return achado
        if any(t["inicio"] - PERTO_DA_EMENDA <= p <= t["fim"] + PERTO_DA_EMENDA for p in pontos):
            return achado
    return {**achado, "gravidade": "avisa", "texto": achado["texto"] + " Fica longe das emendas: pode ser do próprio jogo."}


def _montagem(item, tipo, cfg, por, fora):
    """Palavra cortada em emenda, texto fora da area do celular e, na serie e na retrospectiva, o checklist da revisao."""
    if tipo in ("serie", "top10", "retrospectiva"):
        return _checklist(item, por)
    from qualidade.medidas import relogio
    from videos_longos.pedido_edicao import carregar_palavras

    palavras, visto = carregar_palavras(_pasta(item)), {}
    if tipo == "short":
        from shorts import edicao

        visto = edicao.ler_conferencia(_pasta(item), int(item["n"]))
        m = _medidas_do_short(item)
        if visto.get("corte") and visto["corte"] != edicao.trecho_usado(m):
            por(TECNICA, False, "O Short é o do corte de agora", "O corte mudou depois que este Short foi gerado: gere de novo.", True)
        pontos = _pontos_do_short(m)
    else:
        mapa = _mapa(item)
        pontos = pontos_cortados(mapa)
        if not mapa:
            return por(TECNICA, None, "Nenhuma palavra cortada", "Episódio feito numa versão anterior: gere de novo para "
                       "conferir as emendas.")  # fmt: skip
    ruins = [p if isinstance(p, str) else relogio(p) for t, p in pontos if corta(palavras, t)]
    onde = ", ".join(ruins[:5]) + (f" e mais {len(ruins) - 5}" if len(ruins) > 5 else "")
    if not palavras:
        por(TECNICA, None, "Nenhuma palavra cortada nas emendas", "Sem a transcrição da live não dá para saber: ouça as emendas.")
    elif tipo == "short" and not ruins and not visto.get("corte"):
        por(TECNICA, None, "Nenhuma palavra cortada nas emendas", "Este Short foi feito numa versão anterior: não sei se o corte mudou "
            "depois. Ouça o começo e o fim.")  # fmt: skip
    else:
        # a abertura e um relance do melhor momento: palavra partida ali so avisa
        por(TECNICA, not ruins, "Nenhuma palavra cortada nas emendas", f"Confira: {onde}.", any(r != NA_ABERTURA for r in ruins))
    if tipo == "short":
        por(TECNICA, bool(visto), "Feito com a montagem nova, que põe a legenda longe dos botões do celular",
            "Este Short é de antes da montagem nova: a legenda pode ficar embaixo dos botões. Renderize de novo.")  # fmt: skip
        for a in [a for a in visto.get("avisos") or [] if "LUFS" not in str(a)]:
            por(TECNICA, False, "Começo do Short", str(a))


NA_ABERTURA = "na abertura"


def _medidas_do_short(item: dict) -> dict:
    """Os tempos deste Short pelo cortes.json de agora (shorts/gerar_shorts.medir_corte)."""
    from shorts.gerar_shorts import medir_corte

    dur = float((ler_json(_pasta(item) / "projeto.json", {}) or {}).get("duracao") or 0)
    return medir_corte(_corte(item), int(item["n"]), dur, _pasta(item))


def _pontos_do_short(m: dict) -> list:
    """[(segundo na live, onde e)]: o comeco, o fim, cada pedaco tirado de dentro e as pontas da abertura."""
    out = [(m["ini"], "no começo"), (m["fim"], "no fim")]
    for a, b in m["internos"]:
        out += [(m["ini"] + a, "num pedaço tirado do meio"), (m["ini"] + b, "num pedaço tirado do meio")]
    if m.get("abertura"):
        out += [(m["abertura"][0], NA_ABERTURA), (sum(m["abertura"]), NA_ABERTURA)]
    return out


def pontos_cortados(mapa: list) -> list:
    """[(segundo na live, segundo no video)] do comeco, do fim e de cada ponta que ficou numa emenda de verdade (dois pedacos
    seguidos da live, so com a velocidade trocada, nao cortam nada)."""
    if not mapa:
        return []
    out, ultimo = [(mapa[0][2], mapa[0][0])], mapa[-1]
    for x, y in zip(mapa, mapa[1:]):
        fim = x[2] + x[1] * x[3]
        if abs(y[2] - fim) > 0.1:
            out += [(fim, x[0] + x[1]), (y[2], y[0])]
    return [*out, (ultimo[2] + ultimo[1] * ultimo[3], ultimo[0] + ultimo[1])]


def corta(palavras: list, t: float) -> bool:
    from bisect import bisect_right

    k = bisect_right(palavras, (t, float("inf"))) - 1
    return k >= 0 and palavras[k][0] + DENTRO_DA_PALAVRA < t < palavras[k][1] - DENTRO_DA_PALAVRA


def _checklist(item, por):
    from videos_longos import render_melhores, revisao_serie

    pasta = _pasta(item)
    feito, rot = ler_json(pasta / "melhores.json", {}) or {}, ler_json(pasta / "roteiro.json", {}) or {}
    if not rot.get("ordem"):
        if (ler_json(pasta / "projeto.json", {}) or {}).get("tipo") == "compilacao":
            return por(EDICAO, None, "O roteiro do vídeo", "Projeto do jeito antigo: não dá para conferir o roteiro nem as emendas.")
        return por(EDICAO, False, "O roteiro do vídeo", "Não achei o roteiro deste vídeo (sumiu ou está estragado): não dá para "
                   "conferir as emendas. Assista antes de publicar.", True)  # fmt: skip
    if feito.get("assinatura") and feito["assinatura"] != render_melhores.assinatura_do_roteiro(rot):
        por(EDICAO, False, "O vídeo é o da última revisão", "Você mudou o roteiro depois de gerar: gere de novo.", True)
    for x in revisao_serie.checklist(rot, revisao_serie.contexto(pasta)):
        dura = any(p in x["texto"] for p in ("palavra cortada", "intro, despedida"))
        if "Os vídeos d" in x["texto"]:  # so importa para gerar de novo
            continue
        por(TECNICA if "palavra" in x["texto"] else EDICAO, x["ok"], x["texto"], x["detalhe"], dura)


# ------------------------------------------------------------------ a edicao
def _palavras_ditas(item: dict) -> list:
    """[(inicio, fim, texto)] ditas no video, nos tempos do video (series: sem os tempos)."""
    from videos_longos.imagem_melhores import palavras_com_texto
    from videos_longos.serie_melhores import fontes

    tipo, pasta = tipo_de(item), _pasta(item)
    if tipo in ("short", "episodio"):
        meus = trechos(item).get(pasta.name) or []
        return _dentro(palavras_com_texto(pasta), meus)
    out, por_ep = [], {}
    for m in _video_da_serie(item).get("momentos") or []:
        if all(isinstance(x, (int, float)) for x in m.get("trecho") or [None]):
            por_ep.setdefault(m.get("ep"), []).append(tuple(m["trecho"][:2]))
    for f in fontes(pasta):
        if f["ep"] in por_ep:
            out += _dentro(palavras_com_texto(f["pasta"]), por_ep[f["ep"]])
    return out


def _dentro(palavras: list, meus: list) -> list:
    from autoedit.papeis import Tirados

    t = Tirados(meus)
    return [w for w in palavras if t.segundos(w[0], w[0] + 0.01) > 0]


def promessa(titulo: str, falas: str, de_fora: str = "") -> bool | None:
    """Alguma palavra que importa do titulo aparece no video? None = o titulo nao tem palavra para procurar."""
    from autoedit.alucinacao import simples
    from publicacao import revisor

    fora = {p[:5] for p in simples(de_fora).split()}
    raizes = {p[:5] for p in revisor.miolo(titulo) if len(p) > 3} - fora
    if not raizes:
        return None
    return bool(raizes & {p[:5] for p in simples(falas).split() if len(p) > 3})


def _edicao(item, tipo, cfg, por, fora):
    ditas = _palavras_ditas(item)
    nomes = [str(m.get("titulo") or "") for m in _video_da_serie(item).get("momentos") or []] if tipo not in (
        "short", "episodio") else []  # fmt: skip
    projeto = ler_json(_pasta(item) / "projeto.json", {}) or {}
    corte = _corte(item) if tipo == "short" else {}
    serie = projeto.get("serie")
    fixo = " ".join(str(x or "") for x in (projeto.get("jogo"), serie.get("nome") if isinstance(serie, dict) else serie,
                                           (item.get("serie") or {}).get("nome")))  # fmt: skip
    cumpre = promessa(item.get("titulo") or "", " ".join([str(w[2]) for w in ditas] + nomes), fixo)
    if ditas and cumpre is not None:
        por(EDICAO, cumpre, "O vídeo fala do assunto do título", "Não ouvi no vídeo nenhuma palavra importante do título. Se "
            "é algo que só aparece na imagem, tudo bem.")  # fmt: skip
    if tipo == "short":
        _do_short(item, corte, cfg, ditas, por)
    if tipo == "episodio":
        _da_live(item, ditas, por)


def _do_short(item, corte, cfg, ditas, por):
    from nucleo.comum import ler_tempo
    from shorts import audio_short, avaliar, edicao

    a, b = _tempos(corte)
    virada = corte.get("virada")
    if corte.get("nota100") is None:
        por(EDICAO, None, "O Short tem virada e desfecho", "Este corte é de antes da nota nova: confira assistindo.")
    else:
        t = ler_tempo(virada) if virada not in (None, "") else None
        linha = avaliar.linha_de_corte(cfg)
        boa = t is not None and a <= t < b and float(corte["nota100"]) >= linha
        por(EDICAO, boa, "O Short tem virada e desfecho", f"A nota dele é {float(corte['nota100']):.0f} (a linha é {linha:.0f})."
            if float(corte["nota100"]) < linha else "Não achei a virada dentro do corte.")  # fmt: skip
    ed = edicao.valendo(_pasta(item), int(item["n"]), a, b) or {}
    if ed.get("efeitos_ligados", True) and ed.get("efeitos"):
        m = _medidas_do_short(item)
        falas = [(audio_short.tempo_no_short(w[0], m), audio_short.tempo_no_short(w[1] - 0.02, m)) for w in ditas]
        falas = sorted((x, y) for x, y in falas if x is not None and y is not None and y > x)
        em_cima = [e for e in ed["efeitos"] if corta(falas, float(e["tempo"]) + 0.1)]
        por(EDICAO, not em_cima, "Nenhum efeito em cima da fala", ", ".join(f"{e.get('categoria') or 'som'} aos "
            f"{float(e['tempo']):.0f} s" for e in em_cima[:4]) + ".")  # fmt: skip


def _da_live(item, ditas, por):
    from autoedit import papeis, sinais_video
    from qualidade.medidas import relogio

    pasta, meus = _pasta(item), sorted(trechos(item).get(_pasta(item).name) or [])
    if not meus:
        return
    leitura = papeis.ler(pasta)
    if leitura.get("blocos"):
        saem = [(x[1], y[0]) for x, y in zip(meus, meus[1:]) if y[0] > x[1]]
        de, ate = meus[0][0], meus[-1][1]
        faltam = [f for f in papeis.desfechos_sem_preparacao(saem, leitura)
                  if de <= f["desfecho"]["inicio"] < ate and f["preparacao"]["inicio"] >= de]  # fmt: skip
        por(EDICAO, not faltam, "Todo desfecho tem a preparação dele", "; ".join(
            f"“{f['desfecho']['resumo']}” ficou sem “{f['preparacao']['resumo']}”" for f in faltam[:3]) + ".")  # fmt: skip
    imagem = ler_json(pasta / "analise" / "imagem.json", {}) or {}
    if imagem.get("movimento") and imagem.get("passo"):
        ficou, parados = papeis.Tirados(meus), []
        inicios = [w[0] for w in ditas]
        for x, y in sinais_video.congelados(imagem, PARADO_S):
            if ficou.segundos(x, y) >= PARADO_S and not _fala_em(inicios, x, y):
                parados.append(_no_video(_mapa(item), x))
        por(EDICAO, not parados, f"Nada parado por mais de {PARADO_S:.0f} s", "O jogo fica parado e ninguém fala em "
            + ", ".join(relogio(t) for t in parados[:4]) + ".")  # fmt: skip


def _fala_em(inicios: list, a: float, b: float) -> bool:
    from bisect import bisect_left

    return bisect_left(inicios, b) > bisect_left(inicios, a)


def _no_video(mapa: list, t: float) -> float:
    perto = min(mapa, key=lambda m: 0 if m[2] <= t < m[2] + m[1] * m[3] else abs(m[2] - t))
    return perto[0] + max(0.0, t - perto[2]) / (perto[3] or 1)


# ------------------------------------------------------------------ ja publicado
def _repetido(item, tipo, cfg, por, fora):
    r = ja_publicado(item)
    if r is None:
        return por(EDICAO, None, "Quanto deste vídeo já saiu em outro", "O Studio não tem como saber neste projeto. Você lembra se já "
                   "usou estes momentos?")  # fmt: skip
    fora["repetido"], limite = r, limite_repetido(cfg)
    fora["pede_motivo"] = r["mesmo"] > limite
    igual = "outro Short" if item["tipo"] == "short" else "outro vídeo longo"
    outro = "vídeo longo" if item["tipo"] == "short" else "Shorts"
    onde = f" ({', '.join(f'“{n}”' for n in r['onde'][:3])})" if r["onde"] else ""
    por(EDICAO, not fora["pede_motivo"], f"{r['mesmo']}% já saiu em {igual}, {r['outro']}% em {outro}",
        f"Passa de {limite:.0f}%{onde}. Escreva por que este vídeo é diferente.")  # fmt: skip


# ------------------------------------------------------------------ as regras do YouTube
def _politica(item, tipo, cfg, por, fora):
    from publicacao import medir_video, revisor

    fortes = revisor.palavroes(item.get("titulo"))
    por(
        POLITICA,
        not fortes,
        "Título sem palavrão forte",
        "Palavrão forte no título tira os anúncios (na thumb também: olhe você).",
        True,
    )
    visto = medir_video.olhar_de(item)
    if visto is None:
        por(POLITICA, None, "Sem sangue na thumb e nos 7 primeiros segundos", "Olhe você: ninguém conferiu as imagens.",
            espera=medir_video.falta_olhar(item, cfg))  # fmt: skip
    else:
        motivo = f" {visto['por_que']}." if visto.get("por_que") else ""
        por(POLITICA, {"nao": True, "sim": False}.get(visto["sangue"]), "Sem sangue na thumb e nos 7 primeiros segundos",
            f"Violência gráfica ali tira os anúncios.{motivo}")  # fmt: skip
        if tipo == "short":
            por(EDICAO, {"nao": True, "sim": False}.get(visto["carregando"]), "O começo já mostra o jogo ou o rosto",
                f"Parece menu ou carregamento.{motivo}")  # fmt: skip
    _criancas(item, visto, por)
    _musica(item, tipo, por)
    if tipo == "short":
        medida = medir_video.guardado(item["video"]).get("medida") or {}
        if (medida.get("duracao") or 0) > 60.5:
            por(POLITICA, False, "Até 60 segundos", "Short de mais de 1 minuto com reivindicação de direito autoral é bloqueado "
                "no mundo todo.")  # fmt: skip
        return
    if tipo == "episodio":
        ep, mapa = _episodio_json(item), _mapa(item)
        de, ate = ep.get("inicio"), ep.get("fim")  # live dividida em episodios: compara com a parte deste
        if all(isinstance(x, (int, float)) for x in (de, ate)) and ate > de:
            inteiro = float(ate - de)
        else:
            inteiro = float(ep.get("duracao_original") or 0)
        ok = 1 - sum(m[1] for m in mapa) / inteiro >= 0.05 if inteiro and mapa else None
        por(POLITICA, ok, "Tem edição própria (não é a live de novo)", "Episódio feito numa versão anterior: não sei quanto da live saiu."
            if ok is None else "Este episódio é quase a live inteira. Se a live continua no ar no canal, o YouTube pode tratar os "
            "dois como repetidos.")  # fmt: skip
        return
    v = _video_da_serie(item)
    if v:
        caps = len(v.get("capitulos") or [])
        por(POLITICA, caps >= 3 or tipo == "top10", "Tem história, com cartelas e capítulos",
            "Compilação sem narrativa pode ser recusada na monetização.")  # fmt: skip
        primeiro = str(((v.get("momentos") or [{}])[0]).get("titulo") or "")
        por(POLITICA, None, "Estrutura diferente da do último vídeo deste tipo", (f"Este abre com “{primeiro}”. " if primeiro else "")
            + "Vídeos com cara de molde podem perder a monetização.")  # fmt: skip


def idades_ditas(falas: str) -> list:
    """As idades de 3 a 17 anos ditas na conversa ("tenho 12 anos", "ele tem quinze anos"). Nao conta tempo de outra coisa ("10 anos
    de canal", "esse jogo tem 15 anos")."""
    from autoedit.alucinacao import simples

    out = []
    for antes, verbo, numero, depois, segunda in _IDADE.findall(simples(falas)):
        anos = NUMEROS.get(numero) or int(numero)
        if not 3 <= anos <= 17 or verbo not in _EU and not _GENTE & set(antes.split()):
            continue
        outra_coisa = depois in _NAO_E_IDADE or re.search(r"(?:[aei]ndo|[ai]dos)$", depois)
        if not outra_coisa or (depois, segunda) == ("de", "idade"):
            out.append(anos)
    return out


def _criancas(item, visto, por):
    """Crianca ou adolescente: o Studio para e pede para o dono conferir a regra de hoje. Nunca decide sozinho."""
    ditas = " ".join(str(w[2]) for w in _palavras_ditas(item))
    idades = idades_ditas(ditas)
    na_imagem = (visto or {}).get("crianca") in ("sim", "talvez")
    if idades or na_imagem:
        por(POLITICA, False, "Sem criança ou adolescente", "Pode ter um menor de idade no vídeo"
            + (f" (na fala: {idades[0]} anos)" if idades else "") + ". Pare e confira a regra de hoje do YouTube no Brasil antes de "
            "publicar.", True)  # fmt: skip
    else:
        por(
            POLITICA,
            None,
            "Sem criança ou adolescente",
            "Convidado menor de idade? Confira antes a regra de hoje do YouTube.",
        )


def _musica(item, tipo, por):
    if tipo == "short":
        from shorts import edicao

        try:
            ed = edicao.valendo(_pasta(item), int(item["n"]), *_tempos(_corte(item))) or {}
        except (KeyError, TypeError, ValueError):
            ed = {}
        ligada = (ed.get("musica") or {}).get("ligada")
        usadas = [
            (ed.get("musica") or {}).get("arquivo") if ligada else "",
            *(x.get("arquivo") for x in ed.get("trocas_musica") or []),
        ]
    else:
        usadas = [x.get("arquivo") for x in _video_da_serie(item).get("musica") or []]
    usadas = sorted({Path(str(x)).stem for x in usadas if x})
    por(POLITICA, None, "Música que o canal pode usar", (f"O Studio pôs: {', '.join(usadas[:4])}. " if usadas else "")
        + "Lembre da música do próprio jogo: ligue o modo streamer.")  # fmt: skip


# ------------------------------------------------------------------ na hora de confirmar
def que_param(itens: list, cfg: dict | None = None) -> list:
    """As frases do que so passa com o dono dizendo "publicar assim mesmo"."""
    from publicacao import medir_video

    cfg, out = cfg if cfg is not None else carregar_config(), []
    if not cfg.get("conferir_antes", True):
        return out
    for it in itens:
        if not Path(it["video"]).is_file():
            continue
        r, nome = conferir(it, cfg), str(it.get("titulo") or "")[:50]
        if not r["medido"]:
            out.append(f"{nome}: ainda não conferi a imagem e o som.")
        elif medir_video.falta_olhar(it, cfg):
            out.append(f"{nome}: ainda não conferi o começo do vídeo e a thumb.")
        out += [
            f"{nome}: {x['detalhe'] or x['texto']}" for x in r["itens"] if x["para"] and "palavrão" not in x["texto"]
        ]
        if r["pede_motivo"] and len(str(it.get("motivo_repetido") or "").strip()) < MOTIVO_MINIMO:
            out.append(
                f"{nome}: {r['repetido']['mesmo']}% dele já saiu em outro vídeo. Falta dizer por que este é diferente."
            )
    return out
