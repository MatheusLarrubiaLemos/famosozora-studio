# USAR O QUE FOI APRENDIDO na edicao (1.32.0; chave aprender_aplicar, desligada). Dois caminhos:
#   - numeros: uma camada por cima do ajuste do Studio, so naquele video. O config.json do dono nunca e regravado. Quem manda:
#     o que o dono mexeu > diretrizes (as faixas do tecnicas.py) > o que ele mudou nas configuracoes > aprendizado > padrao;
#   - pedidos ao Claude: um bloco curto, com frases escritas AQUI para cada tecnica e so o numero variando.
# Fica fora da nota (shorts/avaliar.py) e do juiz (shorts/juiz.py): a regua tem que valer igual antes e depois.
# O que cada video usou fica nele mesmo (o corte do cortes.json, o edicao.json) e em aprendizado_usado.json, na pasta do projeto.
from bisect import bisect_right
from datetime import UTC, datetime
from pathlib import Path

from aprendizado import tecnicas
from nucleo.comum import carregar_config, gravar_json, ler_json, tempo_txt
from nucleo.registro import registrar

LETRAS = 1200  # o maior bloco que vai num pedido ao Claude
USADO = "aprendizado_usado.json"
META = 0.5  # tecnica nova em video longo comeca com metade da forca
IGUAL = 0.12  # mudar menos que isto do valor do Studio nao muda nada que se veja: nem usa, nem testa

# Tecnicas do mesmo "grupo" mexem na mesma coisa: nunca vao juntas. padrao = o valor do Studio hoje (None = so pedido).
# frase: o que o Claude le (None = so numero). "{v}" e o numero.
NO_SHORT = {
    "fim_na_reacao": {"grupo": "fim", "padrao": 0.85},
    "respiro_depois": {"grupo": "fim", "padrao": 0.85},
    "comeco_na_acao": {"grupo": "comeco", "frase": 'abra direto na ação: mande um gancho em "abertura" em que a reação ou a frase '
                                                   "forte já aparece no primeiro {v} s"},
    "zoom_na_reacao": {"grupo": "zoom", "padrao": 1.12, "frase": "se alguém reagir de verdade na virada, peça um efeito de zoom ali"},
    "zoom_lento_na_tensao": {"grupo": "tensao", "padrao": 5.0, "frase": 'se a tensão cresce antes da virada, peça o efeito "suspense" '
                                                                        "nesse trecho"},
    "silencio_antes_do_susto": {"grupo": "musica", "padrao": 0.7},
    "musica_some_na_piada": {"grupo": "musica", "padrao": 0.3},
    "efeito_sonoro_na_virada": {"grupo": "sons", "frase": "use cerca de {n} efeito(s) sonoro(s), um deles em cima da virada"},
    "texto_curto_na_tela": {"grupo": "texto", "padrao": 2.6},
    "camera_cresce_na_reacao": {"grupo": "enquadramento", "frase": 'se a graça estiver na reação, use "enquadramento": "reacao"'},
}  # fmt: skip
NO_LONGO = {
    "ritmo_da_fala": {"grupo": "pausas", "padrao": 4.0},
    "respiro_depois": {"grupo": "depois", "padrao": 1.0, "frase": "segure cerca de {v} s da reação antes de cortar"},
    "respiro_antes": {"grupo": "antes", "frase": "deixe cerca de {v} s entre a preparação e a virada, sem cortar no meio"},
    "contexto_em_cartao": {"grupo": "cartao", "padrao": 3.5},
    "zoom_na_reacao": {"grupo": "zoom", "frase": "zoom de uma vez só em cima da reação de verdade, e não em toda frase"},
    "zoom_lento_na_tensao": {"grupo": "tensao", "frase": "zoom devagar, de cerca de {v} s, enquanto a tensão cresce"},
    "silencio_antes_do_susto": {"grupo": "susto", "frase": "antes do susto, cerca de {v} s sem som"},
    "musica_some_na_piada": {"grupo": "piada", "frase": "a música para uns {v} s em cima da piada"},
    "musica_pontual": {"grupo": "musica", "frase": "música em cerca de {p}% do vídeo, só nos momentos que pedem"},
    "camera_cresce_na_reacao": {"grupo": "camera", "frase": "a câmera grande na reação, por cerca de {v} s"},
    "tentativas_em_montagem": {"grupo": "montagem", "frase": "tentativas repetidas seguidas viram uma montagem, com cerca de {v} s cada"},
    "volta_ao_jogo": {"grupo": "conversa", "frase": "papo fora do jogo de até uns {v} s fica, se for bom e a ação voltar logo depois"},
}  # fmt: skip
# os numeros de fabrica do catalogo de efeitos em que o aprendizado mexe (o teste confere com padrao/efeitos_video.json)
DO_CATALOGO = {("risada", "zoom"): 1.12, ("zoom", "zoom"): 1.08, ("suspense", "dura"): 5.0}
DO_CONFIG = {"shorts_texto_tela_s": 2.6, "episodio_pausa_minima": 4.0, "episodio_contexto_antes": 3.0,
             "episodio_contexto_depois": 1.0, "episodio_cartao_cada_min": 3.5}  # fmt: skip


def ligado(cfg: dict | None = None) -> bool:
    return bool((cfg if cfg is not None else carregar_config()).get("aprender_aplicar"))


def lugares(formato: str) -> dict:
    return NO_SHORT if formato == tecnicas.SHORT else NO_LONGO


def agora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# ------------------------------------------------------------------ o que da para usar
def _igual(cfg: dict, chave: str) -> bool:
    """O ajuste ainda e o do Studio? (Outro valor = o dono mudou: ele manda.)"""
    try:
        return abs(float(cfg.get(chave, DO_CONFIG[chave])) - DO_CONFIG[chave]) < 1e-6
    except (TypeError, ValueError):
        return False


def _efeito_igual(tipo: str, campo: str) -> bool:
    from nucleo.efeitos_video import catalogo

    e = catalogo()["efeitos"].get(tipo) or {}
    return bool(e.get("ligado", True)) and abs(float(e.get(campo) or 0) - DO_CATALOGO[tipo, campo]) < 1e-6


def o_dono_mudou(t: str, formato: str, cfg: dict) -> bool:
    """O dono ja escolheu isto nas configuracoes? Entao o aprendizado nem tenta."""
    if formato == tecnicas.SHORT:
        if t == "texto_curto_na_tela":
            return not cfg.get("shorts_texto_tela", True) or not _igual(cfg, "shorts_texto_tela_s")
        if t in ("zoom_na_reacao", "zoom_lento_na_tensao"):
            quais = [k for k in DO_CATALOGO if (k[0] == "suspense") == (t == "zoom_lento_na_tensao")]
            return not cfg.get("shorts_efeitos", True) or not all(_efeito_igual(*k) for k in quais)
        if t == "comeco_na_acao":
            return not cfg.get("usar_abertura", True)
        if t == "efeito_sonoro_na_virada":
            return cfg.get("maximo_efeitos", 3) != 3
        return t == "camera_cresce_na_reacao" and cfg.get("layout", "camera") != "camera"
    if t == "ritmo_da_fala":
        return not all(_igual(cfg, k) for k in ("episodio_pausa_minima", "episodio_contexto_antes")) or not cfg.get(
            "episodio_cortar_pausas", True
        )
    if t == "respiro_depois":
        return not _igual(cfg, "episodio_contexto_depois")
    return t == "contexto_em_cartao" and (
        not cfg.get("episodio_cartoes", True) or not _igual(cfg, "episodio_cartao_cada_min")
    )


def _muda_algo(t: str, formato: str, valor: float) -> bool:
    onde = lugares(formato)[t]
    if onde.get("padrao") is None:
        return True
    return abs(valor - onde["padrao"]) >= IGUAL * (0.5 if "zoom_na" in t else 1.0) * onde["padrao"]


def com_forca(t: str, formato: str, valor: float, forca: float) -> float:
    """O valor aprendido, puxado para o do Studio quando a certeza e pouca (forca 0,5 = no meio do caminho)."""
    padrao = lugares(formato)[t].get("padrao")
    v = valor if padrao is None else padrao + forca * (valor - padrao)
    return tecnicas.na_faixa(t, formato, v)


def candidatas(formato: str, cfg: dict) -> dict:
    """{tecnica: valor} do que as referencias (ou o canal) ensinaram e cabe no Studio, uma por grupo, a mais segura primeiro.
    Quem ja foi desfeito ou suspenso fica de fora."""
    from aprendizado import testes_no_canal

    situacoes, lista, out, grupos = testes_no_canal.situacoes(), [], {}, _grupos_do_dono(formato)
    for x in testes_no_canal.conhecidas(formato):
        t = x.get("tecnica")
        if x.get("so_teste") or t not in lugares(formato) or not isinstance(x.get("valor"), (int, float)):
            continue
        s = situacoes.get(f"{formato}:{t}") or {}
        if s.get("situacao") in testes_no_canal.FORA or o_dono_mudou(t, formato, cfg):
            continue
        nova = formato == tecnicas.LONGO and s.get("situacao") != "aprendida"
        forca = float(x.get("peso") or 0.5) * (META if nova else 1.0)
        valor = (
            float(s["valor"])
            if s.get("situacao") == "aprendida" and s.get("valor")
            else com_forca(t, formato, float(x["valor"]), forca)
        )
        if _muda_algo(t, formato, valor):
            lista.append(
                (s.get("situacao") == "aprendida", float(x.get("peso") or 0), int(x.get("videos") or 0), t, valor)
            )
    for *_, t, valor in sorted(lista, key=lambda x: (-x[0], -x[1], -x[2], x[3])):
        if (g := lugares(formato)[t]["grupo"]) not in grupos:
            grupos.add(g)
            out[t] = valor
    return out


def _grupos_do_dono(formato: str) -> set:
    """O que o dono ja mostrou, mexendo sempre igual (sinais.py), vale mais que a tecnica que mexe na mesma coisa."""
    from aprendizado import sinais

    if formato != tecnicas.SHORT:
        return set()
    de = {"fim": "fim", "comeco": "comeco", "sem_gancho": "comeco", "sem_texto": "texto"}
    return {"enquadramento" if k.startswith("enquadramento") else de[k] for k in sinais.valendo() if k in de or ":" in k and not k.startswith("sem_efeito")}  # fmt: skip


# ------------------------------------------------------------------ as frases
def _numero(v: float) -> str:
    return f"{round(v, 1):g}".replace(".", ",") if v < 10 else f"{round(v)}"


def frases(formato: str, usar: dict) -> list:
    out = []
    for t, v in usar.items():
        frase = lugares(formato)[t].get("frase")
        if frase:
            out.append(frase.format(v=_numero(v), n=round(v), p=round(100 * v)))
    return out


def texto_do_longo(cfg: dict | None = None) -> str:
    """O bloco dos pedidos do episodio e da serie. "" = desligado, nada aprendido ou qualquer erro (a edicao sai sem ele)."""
    try:
        cfg = cfg if cfg is not None else carregar_config()
        lista = frases(tecnicas.LONGO, candidatas(tecnicas.LONGO, cfg)) if ligado(cfg) else []
        return _bloco("O QUE O STUDIO APRENDEU (é pista: as diretrizes do canal e as regras acima valem mais)", lista)
    except Exception as e:  # noqa: BLE001 - o aprendizado ajuda; o video sai sem ele
        registrar("aprendizado: não consegui montar o pedido", e)
        return ""


def _bloco(titulo: str, lista: list) -> str:
    texto = titulo + ":"
    for f in lista:
        linha = f"\n- {f[0].upper()}{f[1:]}."
        if len(texto) + len(linha) > LETRAS:
            break
        texto += linha
    return texto if "\n" in texto else ""


def texto_da_leitura(cfg: dict) -> str:
    """Para quem aponta os trechos de um Short (candidatos.py): so o que vale para TODOS (tecnica em teste e sorteada depois)."""
    try:
        usar = para_todos(cfg) if ligado(cfg) else {}
        lista = []
        if v := usar.get("fim_na_reacao") or usar.get("respiro_depois"):
            lista.append(f"termine cerca de {_numero(v)} s depois da última reação")
        if v := usar.get("comeco_na_acao"):
            lista.append(f"prefira começar onde a ação já aparece em até {_numero(v)} s")
        return _bloco("O QUE O STUDIO APRENDEU (é pista, não regra)", lista)
    except Exception as e:  # noqa: BLE001
        registrar("aprendizado: não consegui montar o pedido", e)
        return ""


# ------------------------------------------------------------------ os Shorts
def para_todos(cfg: dict) -> dict:
    """{tecnica: valor} que entra em todo Short. Com os testes ligados: so o que o canal ja aprovou. Sem eles: tudo o que as
    referencias ensinaram."""
    from aprendizado import testes_no_canal

    usar = candidatas(tecnicas.SHORT, cfg)
    if not testes_no_canal.ligado(cfg):
        return usar
    s = testes_no_canal.situacoes()
    return {t: v for t, v in usar.items() if (s.get(f"short:{t}") or {}).get("situacao") == "aprendida"}


def do_short(projeto: str, inicio: float, cfg: dict) -> dict:
    """O que este Short usa: {"com": {tecnica: valor}, "sem": [sorteadas para ficar de fora], "sempre": [as que nao sao teste]}.
    O sorteio depende so do segundo em que o Short comeca e do teste: refazer o mesmo Short nao sorteia outra vez."""
    from aprendizado import testes_no_canal

    sempre = para_todos(cfg)
    grupos = {NO_SHORT[t]["grupo"] for t in sempre}
    com, sem = dict(sempre), []
    for t, x in testes_no_canal.abrir(cfg).items():
        if NO_SHORT[t]["grupo"] in grupos | _grupos_do_dono(tecnicas.SHORT) or o_dono_mudou(t, tecnicas.SHORT, cfg):
            continue
        if testes_no_canal.sorteio(projeto, inicio, t, x["desde"]):
            com[t] = x["valor"]
        else:
            sem.append(t)
    return {"com": com, "sem": sem, "sempre": sorted(sempre), "em": agora()}


def preparar_shorts(aprovados: list, projeto: str, mat, cfg: dict):
    """Antes de pedir os textos: decide e guarda o que cada Short vai usar, e acerta o fim dele. Nunca para a escolha."""
    if not ligado(cfg):
        return
    pontas = [(c["inicio"], c["fim"]) for c in aprovados]
    try:
        from aprendizado import sinais

        dele = sinais.valendo()
        for c in aprovados:
            c["trecho_do_studio"] = [c["inicio"], c["fim"]]
            usado = do_short(projeto, c["inicio"], cfg)
            c["aprendizado"] = {**usado, "do_dono": dele} if dele else usado
            c["aprendizado"]["pontas"] = [
                c["inicio"],
                c["fim"],
            ]  # as de antes, para a comparacao com e sem (refazer.py)
            _acertar_o_trecho(c, mat, cfg)
            c["trecho_do_studio"] = [c["inicio"], c["fim"]]
    except Exception as e:  # noqa: BLE001
        registrar("aprendizado: os Shorts vão sair sem ele", e)
        for c, (a, b) in zip(aprovados, pontas):  # sem o registro do que mudou, nada pode ficar mudado
            c["inicio"], c["fim"] = a, b
            c.pop("aprendizado", None)
            c.pop("trecho_do_studio", None)
        return
    try:
        _anotar(mat.pasta, {c["id"]: {"trecho": c["trecho_do_studio"], **c["aprendizado"]} for c in aprovados})
    except Exception as e:  # noqa: BLE001 - o corte leva o mesmo registro: este arquivo e so o resumo do projeto
        registrar("aprendizado: não consegui gravar o resumo", e)


def conferir_de_novo(corte: dict, cfg: dict) -> dict:
    """Um corte escrito dias atras vai ser usado agora: sai dele o que foi desfeito (ou tudo, se o dono desligou)."""
    from aprendizado import sinais, testes_no_canal

    usou = corte.get("aprendizado")
    if not isinstance(usou, dict):
        return corte
    s, vale = testes_no_canal.situacoes(), ligado(cfg)
    com = {t: v for t, v in (usou.get("com") or {}).items()
           if vale and (s.get(f"short:{t}") or {}).get("situacao") not in testes_no_canal.FORA}  # fmt: skip
    dono = {k: v for k, v in (usou.get("do_dono") or {}).items() if vale and k in sinais.valendo()}
    if com == (usou.get("com") or {}) and dono == (usou.get("do_dono") or {}):
        return corte
    novo = {**corte, "aprendizado": {**usou, "com": com, "do_dono": dono}}
    mexia = {"fim_na_reacao", "respiro_depois"} & (set(usou.get("com") or {}) - set(com))
    if (mexia or {"fim", "comeco"} & (set(usou.get("do_dono") or {}) - set(dono))) and isinstance(
        usou.get("pontas"), list
    ):
        novo["inicio"], novo["fim"] = (tempo_txt(x, True) for x in usou["pontas"])
        novo["trecho_do_studio"] = list(usou["pontas"])
    return novo


def _acertar_o_trecho(c: dict, mat, cfg: dict):
    from shorts import duracao
    from shorts.bordas_do_corte import PREPARO_MINIMO, SOBRA

    a, b, virada = float(c["inicio"]), float(c["fim"]), float(c["virada"])
    dono, com = c["aprendizado"].get("do_dono") or {}, c["aprendizado"]["com"]
    novo_b = max(b + float(dono.get("fim") or 0), min(b, virada + SOBRA[0]))  # encurtar nunca corta a virada
    if "fim" not in dono and (v := com.get("fim_na_reacao") or com.get("respiro_depois")):
        novo_b = max(_ultima_coisa(mat, a, b, virada) + max(SOBRA[0], v), virada + SOBRA[0])
    novo_a = min(max(0.0, a + float(dono.get("comeco") or 0)), virada - PREPARO_MINIMO)
    novo_a = a if _no_meio_da_palavra(mat, novo_a) else novo_a
    k = bisect_right(mat.comecos, b - 0.05)  # nunca entra na fala seguinte
    teto = min(mat.fim or novo_b, a + duracao.limites_do_corte(cfg)[1])
    if k < len(mat.comecos):
        teto = min(teto, mat.comecos[k] - 0.05)
    novo_b = min(novo_b, max(teto, min(b, novo_b)))
    if novo_b - novo_a >= 5 and not _no_meio_da_palavra(mat, novo_b):
        c["inicio"], c["fim"] = round(max(0.0, novo_a), 2), round(novo_b, 2)


def _ultima_coisa(mat, a: float, b: float, virada: float) -> float:
    """O segundo da ultima palavra ou reacao dentro do corte."""
    from autoedit.eventos import REACOES, na_janela

    k = bisect_right(mat.comecos, b - 0.05)
    falas = [min(b, f) for _, f, _ in mat.palavras[max(0, k - 3) : k] if f > a]
    sons = [min(b, float(e["fim"])) for e in na_janela(mat.eventos, a, b, REACOES)]
    return max([virada, *falas, *sons])


def _no_meio_da_palavra(mat, t: float) -> bool:
    k = bisect_right(mat.comecos, t) - 1
    return k >= 0 and mat.palavras[k][0] + 0.01 < t < mat.palavras[k][1] - 0.01


def tirados(corte: dict) -> set:
    """Os efeitos que o dono sempre tira: a montagem tambem nao os poe sozinha."""
    usou = corte.get("aprendizado")
    dono = usou.get("do_dono") if isinstance(usou, dict) else None
    return {k.split(":", 1)[1] for k in dono or {} if k.startswith("sem_efeito:")}


def linha_do_bloco(c: dict) -> str:
    """A linha deste trecho no pedido dos textos ("" = nada a pedir)."""
    usado = c.get("aprendizado") or {}
    lista = frases(tecnicas.SHORT, usado.get("com") or {})
    return f"NESTE TRECHO: {'; '.join(lista)}. (Só se couber: nada de forçar.)\n" if lista else ""


def no_corte(corte: dict, c: dict) -> dict:
    """O corte pronto leva o que foi decidido para ele, e o que o dono sempre muda ja vem mudado."""
    if c.get("trecho_do_studio"):
        corte["trecho_do_studio"] = c["trecho_do_studio"]
    if not c.get("aprendizado"):
        return corte
    corte["aprendizado"] = c["aprendizado"]
    for k in c["aprendizado"].get("do_dono") or {}:
        if k == "sem_texto":
            corte["texto_tela"] = ""
        elif k == "sem_gancho":
            corte["abertura"] = None
        elif k.startswith("enquadramento:"):
            corte["enquadramento"] = k.split(":", 1)[1]
        elif k.startswith("sem_efeito:"):
            tipo = k.split(":", 1)[1]
            corte["efeitos_video"] = [e for e in corte.get("efeitos_video") or [] if e.get("tipo") != tipo]
    return corte


def usa(corte_ou_plano: dict | None) -> dict:
    """{tecnica: valor} guardado num corte ou num plano ({} = nenhuma)."""
    d = (corte_ou_plano or {}).get("aprendizado")
    com = d.get("com") if isinstance(d, dict) else None
    return {t: float(v) for t, v in com.items() if t in NO_SHORT and isinstance(v, (int, float))} if isinstance(com, dict) else {}  # fmt: skip


def duracao_do_texto(corte: dict, do_studio: float, cfg: dict) -> float:
    v = usa(corte).get("texto_curto_na_tela")
    return v if v and _igual(cfg, "shorts_texto_tela_s") else do_studio


def no_catalogo(cat: dict, plano: dict | None) -> dict:
    """O catalogo de efeitos com os numeros aprendidos deste Short, onde o dono nao mexeu."""
    com = usa(plano)
    for t, quais in (("zoom_na_reacao", ("risada", "zoom")), ("zoom_lento_na_tensao", ("suspense",))):
        campo = "zoom" if t == "zoom_na_reacao" else "dura"
        for tipo in quais if t in com else ():
            e = cat["efeitos"].get(tipo)
            if e and abs(float(e.get(campo) or 0) - DO_CATALOGO[tipo, campo]) < 1e-6:
                e[campo] = com[t]
    return cat


def na_musica(como: str, numeros: tuple, plano: dict | None) -> tuple:
    """Quanto a musica some antes do susto ou depois da piada (audio_short.NA_MUSICA)."""
    com, (fica, antes, depois, desce, volta) = usa(plano), numeros
    if como == "silencio_antes" and (v := com.get("silencio_antes_do_susto")):
        return fica, v, depois, desce, volta
    if como in ("corta", "para") and (v := com.get("musica_some_na_piada")):
        return fica, antes, v, desce, volta
    return numeros


# ------------------------------------------------------------------ o episodio
def no_episodio(pasta: Path, dados: dict, cfg: dict | None = None, so_frases: bool = False):
    """Quando a edicao da live nasce: guarda NELA o que foi aprendido ate agora. Mudar o conhecimento depois nao muda esta live.
    So na primeira vez, e nunca para a analise. so_frases = a edicao ja existia: so anota o que foi no pedido, sem mudar numero.
    """
    if dados.get("aprendizado") is not None:
        return
    try:
        cfg = cfg if cfg is not None else carregar_config()
        usar = candidatas(tecnicas.LONGO, cfg) if ligado(cfg) else {}
        if so_frases:
            usar = {t: v for t, v in usar.items() if NO_LONGO[t].get("frase")}
        if not usar:
            return
        ajustes = {}
        if v := usar.get("respiro_depois"):
            ajustes["episodio_contexto_depois"] = v
        if v := usar.get("ritmo_da_fala"):  # pausa maior que v fica com v: o que sobra dos dois lados soma v
            depois = ajustes.get("episodio_contexto_depois", DO_CONFIG["episodio_contexto_depois"])
            ajustes.update(episodio_pausa_minima=v,
                           episodio_contexto_antes=round(min(DO_CONFIG["episodio_contexto_antes"], max(0.5, v - depois)), 2))  # fmt: skip
        if v := usar.get("contexto_em_cartao"):
            ajustes["episodio_cartao_cada_min"] = v
        dados["aprendizado"] = {"em": agora(), "com": usar, "ajustes": {} if so_frases else ajustes}
        _anotar(pasta, longo=dados["aprendizado"])
    except Exception as e:  # noqa: BLE001
        registrar("aprendizado: o episódio vai sair sem ele", e)


def por_cima(cfg: dict, dados: dict | None) -> dict:
    """As configuracoes com os numeros guardados nesta edicao. O que o dono mudou no config.json continua mandando."""
    d = (dados or {}).get("aprendizado")
    ajustes = d.get("ajustes") if isinstance(d, dict) else None
    if not isinstance(ajustes, dict):
        return cfg
    novo = {k: float(v) for k, v in ajustes.items()
            if k in DO_CONFIG and isinstance(v, (int, float)) and _igual(cfg, k)}  # fmt: skip
    return {**cfg, **novo} if novo else cfg


# ------------------------------------------------------------------ o que cada video usou
def usado(pasta: Path) -> dict:
    d = ler_json(Path(pasta) / USADO, {})
    return d if isinstance(d, dict) else {}


def _anotar(pasta: Path, shorts: dict | None = None, longo: dict | None = None):
    d = usado(pasta)
    if shorts:
        d["shorts"] = {**(d.get("shorts") or {}), **shorts}
    if longo:
        d["longo"] = longo
    gravar_json(Path(pasta) / USADO, d)


def anotar_serie(pasta: Path, cfg: dict | None = None):
    """A serie e a retrospectiva so usam as frases do pedido."""
    try:
        cfg = cfg if cfg is not None else carregar_config()
        usar = candidatas(tecnicas.LONGO, cfg) if ligado(cfg) else {}
        if usar := {t: v for t, v in usar.items() if NO_LONGO[t].get("frase")}:
            _anotar(pasta, longo={"em": agora(), "com": usar, "ajustes": {}})
    except Exception as e:  # noqa: BLE001
        registrar("aprendizado: não consegui anotar a série", e)
