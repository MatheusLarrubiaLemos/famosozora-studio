# Rascunhos de publicacao: o que vai para a tela de revisao antes de voce clicar em Confirmar.
# Os textos vem do que o Claude ja escreveu (publicacao.json dos Shorts, edicao.json do video longo);
# o horario vem da fila (Shorts: 12:00 de Brasilia, um por dia, depois dos que ja estao agendados).
# Tambem marca no projeto o que ja foi agendado (para a lista mostrar "Publicados 2/5").
# Link do video longo no Short: se o longo ainda nao tem link, o Short leva a marca LINK_DO_LONGO; publicando os dois
# juntos, o Claude troca a marca pelo link do longo no YouTube (e a fila troca no texto quando o link chega).
# Live separada em varios episodios (desde a Fase 4 do separador): um rascunho por episodio gerado e ainda nao
# publicado (rascunhos_de_longos; um por dia, numeros de serie seguidos), item["episodio"] = {id, numero, total}
# ("Ep 2 de 4" nas listas), o projeto.json guarda "episodios_publicados": {id: {horario, link, numero, total}} (o
# "episodio_publicado" antigo, de um episodio so, e lido como o episodio unico) e cada Short aponta para o episodio
# que contem o trecho dele (item["episodio_do_longo"] = id; a marca LINK_DO_LONGO vira o link DESSE episodio).
from pathlib import Path

from nucleo.comum import CANAL_URL, LINK_DO_LONGO, carregar_config, gravar_json, ler_ajustes, ler_json
from publicacao import fila
from publicacao.horario import HORA_SHORTS, proximos_dias_livres
from shorts.cortes import sem_nome_do_video


def _pub(pasta: Path) -> dict:
    return ler_json(pasta / "prontos" / "publicacao.json", {}) or {}


def _tags(valor) -> list:
    if isinstance(valor, str):
        valor = valor.split(",")
    return [str(t).strip().lstrip("#") for t in (valor or []) if str(t).strip()]


def _preencher(texto, link: str) -> str:
    return str(texto or "").replace("{link}", link).replace("{canal}", CANAL_URL)


def shorts_prontos(info: dict) -> list:
    """Numeros dos Shorts que existem, ainda nao foram publicados e nao estao na fila."""
    pasta = info["pasta"]
    prontos = []
    for s in _pub(pasta).get("shorts", []):
        video = pasta / "prontos" / s.get("arquivo", "")
        if video.is_file() and not (s.get("postado") or {}).get("youtube") and not fila.na_fila(video):
            prontos.append(s["n"])
    return prontos


def _serie_do_short(pasta: Path, n) -> str:
    """O projeto da serie de que este Short saiu ("video_relacionado" no cortes.json), ou ""."""
    from shorts.cortes import ler_cortes

    try:
        return str((ler_cortes(pasta, gravar_migracao=False) or {})["cortes"][int(n) - 1].get("video_relacionado") or "")
    except (TypeError, ValueError, KeyError, IndexError, AttributeError):
        return ""


def link_dos_shorts(pasta: Path, n: int | None = None, lista: list | None = None) -> str:
    """O link que vai no {link} dos Shorts: o do video longo; se o episodio existe mas ainda nao foi publicado, a
    marca LINK_DO_LONGO (vira o link dele quando os dois saem juntos); senao, o link do canal.
    Live separada em episodios: o do episodio que contem o trecho do Short n. lista: os episodios da live, se quem
    chama ja leu (episodios_da_live)."""
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    da_serie = _serie_do_short(pasta, n) if n is not None else ""
    if da_serie:  # Short sugerido pelos melhores momentos da serie: aponta para o video completo dela (1.20.0)
        from videos_longos.kit_serie import link_do_completo

        numero = (projeto.get("serie") or {}).get("episodio") if isinstance(projeto.get("serie"), dict) else None
        return link_do_completo(da_serie, numero) or projeto.get("link_video_completo") or CANAL_URL
    lista = episodios_da_live(pasta) if lista is None else lista
    ep = episodio_do_short(pasta, n, lista) if n is not None and len(lista) > 1 else None
    if ep:
        pub = publicados(projeto, lista).get(ep["id"]) or {}
        if pub.get("link"):
            return pub["link"]
        if not pub and episodio_do_projeto(pasta_do_episodio(pasta, lista.index(ep) + 1, len(lista)), direto=True):
            return LINK_DO_LONGO
        return projeto.get("link_video_completo") or CANAL_URL
    if projeto.get("link_video_completo"):
        return projeto["link_video_completo"]
    if episodio_do_projeto(pasta) and not projeto.get("episodio_publicado"):
        return LINK_DO_LONGO
    return CANAL_URL


def rascunhos_de_shorts(info: dict, numeros: list, ocupados=None, referencia=None, depois_de=None) -> list:
    """Um rascunho (item da fila ainda nao gravado) para cada Short, com o proximo dia livre de cada um.
    referencia: o primeiro dia possivel (ex.: o horario do video longo, para os Shorts sairem depois dele).
    depois_de: {id do episodio: horario} (live separada em episodios): o Short sai depois do episodio dele."""
    from publicacao.horario import em_brasilia, proximo_dia_livre

    pasta = info["pasta"]
    lista = episodios_da_live(pasta)
    cfg = carregar_config()
    hora = str(cfg.get("publicar_shorts_hora") or HORA_SHORTS)
    shorts = {s["n"]: s for s in _pub(pasta).get("shorts", [])}
    escolhidos = [shorts[n] for n in numeros if n in shorts]
    ocupados = fila.horarios_de_shorts() if ocupados is None else list(ocupados)
    if depois_de:  # cada Short depois do episodio dele (um por dia, como sempre)
        horarios = []
        for s in escolhidos:
            ep = episodio_do_short(pasta, s["n"], lista) if len(lista) > 1 else None
            refs = [r for r in (referencia, depois_de.get(ep["id"]) if ep else None) if r]
            ref = max(refs, key=em_brasilia) if refs else None
            horarios.append(proximo_dia_livre(ocupados + horarios, hora, ref))
    else:
        horarios = proximos_dias_livres(ocupados, len(escolhidos), hora, referencia)
    playlist = ler_ajustes().get("ultima_playlist_short", "")
    saida = []
    for s, quando in zip(escolhidos, horarios):
        link = link_dos_shorts(pasta, s["n"])
        yt = (s.get("textos") or {}).get("youtube") or {}
        item = fila.novo_item("short", pasta.name, pasta / "prontos" / s["arquivo"],
                              sem_nome_do_video(yt.get("titulo") or Path(s["arquivo"]).stem, pasta.name)[:100],
                              quando)  # fmt: skip
        item["titulo_en"] = sem_nome_do_video(yt.get("titulo_en", ""), pasta.name)
        item.update(n=s["n"], descricao=_preencher(yt.get("descricao"), link), tags=_tags(yt.get("tags")),
                    descricao_en=_preencher(yt.get("descricao_en"), link),
                    playlist=playlist)  # fmt: skip
        ep = episodio_do_short(pasta, s["n"], lista) if len(lista) > 1 else None
        if ep:
            item["episodio_do_longo"] = ep["id"]  # qual episodio o link do Short leva
        saida.append(item)
    return saida


def episodio_do_projeto(pasta: Path, direto: bool = False):
    """O arquivo do episodio gerado (video longo), ou None. direto=True: 'pasta' ja e a pasta do episodio (a
    episodio\\epK de uma live separada em varios episodios)."""
    ep = pasta if direto else pasta / "episodio"
    nome = (ler_json(ep / "episodio.json", {}) or {}).get("arquivo")
    arq = ep / nome if nome else None
    return arq if arq and arq.is_file() else None


def _item_longo(pasta: Path, arq: Path, ep_json: dict, dados: dict, horario) -> dict:
    """O item da fila de um episodio: titulo, descricao com os capitulos (no tempo do episodio) e tags."""
    from nucleo.comum import ler_descricao_padrao
    from videos_longos.pedido_edicao import tempo_yt

    caps = ep_json.get("capitulos") or []
    padrao = ler_descricao_padrao()

    def com_capitulos(texto, chave="titulo", com_padrao=True):
        linhas = [f"{tempo_yt(float(c['inicio']))} {c.get(chave) or c.get('titulo', '')}" for c in caps]
        texto = str(texto or "").strip()
        partes = [texto] + (["\n".join(linhas)] if len(linhas) >= 3 else [])
        if com_padrao and padrao and padrao not in texto:  # o texto padrao do canal vai no fim (issue #8)
            partes.append(padrao)
        return "\n\n".join(p for p in partes if p)

    item = fila.novo_item("longo", pasta.name, arq, str(dados.get("titulo") or pasta.name)[:100], horario)
    item["partes"] = {"resumo": str(dados.get("descricao") or "").strip(), "resumo_en": str(dados.get("descricao_en") or "").strip()}
    item.update(descricao=com_capitulos(dados.get("descricao")), tags=_tags(dados.get("tags")),
                titulo_en=str(dados.get("titulo_en") or ""),
                descricao_en=com_capitulos(dados.get("descricao_en"), "titulo_en", False) if dados.get("descricao_en") else "",
                playlist=ler_ajustes().get("ultima_playlist_longo", ""))  # fmt: skip
    return item


def rascunho_longo(info: dict) -> dict | None:
    """Rascunho do video longo: titulo, descricao com os capitulos (no tempo do episodio), tags e o horario
    sugerido. None se o episodio ainda nao foi gerado. (Live separada em varios: rascunhos_de_longos.)"""
    from publicacao.horario import sugestao_longo
    from videos_longos.pedido_edicao import para_interno

    pasta = info["pasta"]
    arq = episodio_do_projeto(pasta)
    if not arq:
        return None
    ep = ler_json(pasta / "episodio" / "episodio.json", {}) or {}
    dados = para_interno(ler_json(pasta / "edicao.json", {}) or {})
    if ep.get("compilacao"):  # retrospectiva: os textos estao no compilacao.json (nao tem edicao.json)
        from videos_longos import compilacao

        comp = compilacao.ler(pasta) or {}
        dados = {"titulo": comp.get("titulo") or pasta.name, "descricao": comp.get("descricao") or "",
                 "tags": comp.get("tags") or []}  # fmt: skip
    item = _item_longo(pasta, arq, ep, dados, sugestao_longo(carregar_config()))
    lista = episodios_da_live(pasta)
    item["episodio"] = {"id": lista[0]["id"], "numero": 1, "total": 1}
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    if dados.get("serie") or projeto.get("serie"):  # episodio de serie: numero, dia fixo e playlist da serie
        from publicacao import series

        series.aplicar(item, series.sugestao(projeto))
    return item


def rascunhos_da_serie(info: dict) -> list:
    """Melhores momentos de serie (1.20.0): um rascunho para cada video do kit (completo ou partes, Top 10) ja
    gerado, que ainda nao foi publicado nem esta na fila, um por dia."""
    from datetime import timedelta

    from publicacao.horario import em_brasilia, iso, sugestao_longo

    pasta = info["pasta"]
    dados = ler_json(pasta / "melhores.json", {}) or {}
    pub = (ler_json(pasta / "projeto.json", {}) or {}).get("episodios_publicados") or {}
    videos = [v for v in dados.get("videos") or [] if isinstance(v, dict)]
    thumbs = [t["arquivo"] for t in dados.get("thumbs") or [] if Path(str(t.get("arquivo"))).is_file()]
    itens, quando = [], sugestao_longo(carregar_config())
    for k, v in enumerate(videos, 1):
        arq = Path(str(v.get("arquivo") or ""))
        if not arq.is_file() or v.get("id") in pub or fila.na_fila(arq):
            continue
        caps = [{"inicio": c["tempo"], "titulo": c["titulo"], "titulo_en": c.get("titulo_en")}
                for c in v.get("capitulos") or []]  # fmt: skip
        item = _item_longo(pasta, arq, {"capitulos": caps}, v, iso(em_brasilia(quando) + timedelta(days=len(itens))))
        # numero 1 = o completo: o link dele e o que os Shorts usam
        item["episodio"] = {"id": v["id"], "numero": k, "total": len(videos)}
        item["rotulo"] = str(v.get("rotulo") or "") if len(videos) > 1 else ""
        item["legendas"] = [a for a in v.get("legendas") or [] if Path(a).is_file()]
        if thumbs:
            item["thumb"] = thumbs[min(len(itens), len(thumbs) - 1)]
        itens.append(item)
    return itens


# ------------------------------------------------------------------ live separada em varios episodios
def episodios_da_live(pasta: Path) -> list:
    """Os episodios da live (sempre pelo menos um), do edicao.json."""
    from videos_longos import episodios as eps

    duracao = (ler_json(pasta / "projeto.json", {}) or {}).get("duracao") or 0
    try:
        return eps.da_edicao(ler_json(pasta / "edicao.json", {}) or {}, float(duracao or 0))
    except (TypeError, ValueError):
        return eps.da_edicao({}, 0.0)


def pasta_do_episodio(pasta: Path, k: int, total: int) -> Path:
    from videos_longos.episodios import pasta_saida

    return pasta_saida(pasta, k, total)


def publicados(projeto: dict, lista: list) -> dict:
    """{id: {horario, link, ...}} dos episodios ja agendados ou no ar. Le tambem o formato antigo (um episodio so:
    "episodio_publicado"), que vira o do episodio unico (live dividida depois de publicada: nao conta para nenhum)."""
    pub = projeto.get("episodios_publicados")
    out = {str(k): dict(v) for k, v in pub.items() if isinstance(v, dict)} if isinstance(pub, dict) else {}
    antigo = projeto.get("episodio_publicado")
    if isinstance(antigo, dict) and antigo and not out and len(lista) == 1:  # so vale para a live nao dividida
        out[lista[0]["id"]] = dict(antigo)
    return out


def episodio_do_short(pasta: Path, n, lista: list | None = None) -> dict | None:
    """O episodio que contem o trecho do Short n (pelo comeco do corte no cortes.json), ou None."""
    from bisect import bisect_right

    from nucleo.comum import ler_tempo
    from shorts.cortes import ler_cortes

    lista = lista if lista is not None else episodios_da_live(pasta)
    try:
        corte = (ler_cortes(pasta, gravar_migracao=False) or {}).get("cortes")[int(n) - 1]
        t = ler_tempo(corte["inicio"])
    except (TypeError, ValueError, KeyError, IndexError, AttributeError):
        return None
    k = bisect_right([e["inicio"] for e in lista], t) - 1
    return lista[k] if 0 <= k < len(lista) else None


def rascunhos_de_longos(info: dict) -> tuple:
    """Live separada em episodios: um rascunho para cada episodio gerado que ainda nao foi publicado nem esta na
    fila, um por dia (depois dos episodios desta live que ja estao na fila), com os numeros da serie seguidos.
    Devolve (itens, avisos)."""
    from datetime import timedelta

    from publicacao import series
    from publicacao.horario import em_brasilia, iso, sugestao_longo
    from videos_longos import episodios as eps
    from videos_longos.pedido_edicao import para_interno

    pasta = info["pasta"]
    lista = episodios_da_live(pasta)
    total = len(lista)
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    pub = publicados(projeto, lista)
    gerados = eps.situacao_gerados(pasta, lista)
    dados = para_interno(ler_json(pasta / "edicao.json", {}) or {})
    na_fila = [i for i in fila.itens() if i.get("tipo") == "longo" and i.get("projeto") == pasta.name
               and i.get("status") in fila.ATIVOS]  # fmt: skip
    ids_na_fila = {(i.get("episodio") or {}).get("id") for i in na_fila}
    ultimo = max((em_brasilia(i["horario"]) for i in na_fila), default=None)
    serie = {}
    if dados.get("serie") or projeto.get("serie"):  # o proximo numero da serie (nao o que o projeto ja recebeu)
        nome = (projeto.get("serie") or {}).get("nome") if isinstance(projeto.get("serie"), dict) else ""
        serie = series.sugestao({"serie": {"nome": nome}} if nome else {})
    cfg = carregar_config()
    itens, avisos = [], []
    for k, (ep, situacao) in enumerate(zip(lista, gerados), 1):
        if ep["id"] in pub or ep["id"] in ids_na_fila:
            continue
        if situacao == eps.GERAR_DE_NOVO:
            avisos.append(f"O episódio {k} mudou depois de gerado: gere de novo antes de publicar.")
            continue
        if situacao != eps.GERADO:
            continue
        pasta_ep = pasta_do_episodio(pasta, k, total)
        arq = episodio_do_projeto(pasta_ep, direto=True)
        if not arq or fila.na_fila(arq):
            continue
        anterior = em_brasilia(itens[-1]["horario"]) if itens else ultimo
        horario = sugestao_longo(cfg) if anterior is None else max(sugestao_longo(cfg), anterior + timedelta(days=1))
        dados_ep = eps.dados_do_episodio(dados, lista, k - 1)
        if not dados_ep.get("titulo"):
            dados_ep["titulo"] = f"{pasta.name} (parte {k})"
        item = _item_longo(pasta, arq, ler_json(pasta_ep / "episodio.json", {}) or {}, dados_ep, iso(horario))
        item["episodio"] = {"id": ep["id"], "numero": k, "total": total}
        if serie:
            numero = int(serie.get("episodio") or 1) + len(itens)
            ref = anterior + timedelta(minutes=1) if anterior is not None else None
            series.aplicar(item, {**serie, "episodio": numero}, ref)
        itens.append(item)
    return itens, avisos


def tem_marca(item: dict) -> bool:
    return any(LINK_DO_LONGO in str(item.get(k) or "") for k in ("descricao", "descricao_en"))


def trocar_marca(item: dict, link: str):
    for k in ("descricao", "descricao_en"):
        if item.get(k):
            item[k] = str(item[k]).replace(LINK_DO_LONGO, link)


def longo_junto(item: dict, itens: list) -> dict | None:
    """O video longo do mesmo projeto que vai nesta mesma publicacao (ou None). Short de live separada em
    episodios: so o episodio dele."""
    ep = item.get("episodio_do_longo")
    return next((i for i in itens if i.get("tipo") == "longo" and i.get("projeto") == item.get("projeto")
                 and (not ep or (i.get("episodio") or {}).get("id") == ep)), None)  # fmt: skip


def ligar_links_dos_shorts(itens: list) -> list:
    """No Confirmar: cada Short com a marca LINK_DO_LONGO fica ligado ao video longo do mesmo projeto que vai junto
    (o Claude troca a marca pelo link dele). Sem o longo junto, a marca vira o link do longo (se ja tiver) ou o do
    canal. Devolve os Shorts que ficaram ligados ao longo."""
    from nucleo.comum import PASTA_SHORTS

    ligados = []
    for item in itens:
        if item.get("tipo") != "short" or not tem_marca(item):
            continue
        longo = longo_junto(item, itens)
        if longo:
            item["link_do_longo"] = longo["id"]
            ligados.append(item)
        else:
            pasta = PASTA_SHORTS / item["projeto"]
            projeto = ler_json(pasta / "projeto.json", {}) or {}
            ep = item.get("episodio_do_longo")
            link = (publicados(projeto, episodios_da_live(pasta)).get(ep) or {}).get("link") if ep else ""
            trocar_marca(item, link or projeto.get("link_video_completo") or CANAL_URL)
    return ligados


def marcar_no_projeto(item: dict):
    """Item agendado/publicado: anota no publicacao.json do projeto (Short) ou no projeto.json (video longo)."""
    from nucleo.comum import PASTA_SHORTS

    pasta = PASTA_SHORTS / item["projeto"]
    if not pasta.is_dir():  # o dono excluiu o projeto depois de publicar: nao tem mais onde anotar (issue #59)
        return
    if item["tipo"] == "short":
        arq = pasta / "prontos" / "publicacao.json"
        pub = ler_json(arq, None)
        if not isinstance(pub, dict):
            return
        for s in pub.get("shorts", []):
            if s.get("n") == item.get("n") or s.get("arquivo") == Path(item["video"]).name:
                s.setdefault("postado", {})["youtube"] = True
                s["agendado_para"] = item["horario"]
                s["link_youtube"] = item.get("link", "")
        gravar_json(arq, pub)
    else:
        arq = pasta / "projeto.json"
        projeto = ler_json(arq, {}) or {}
        ep = item.get("episodio") if isinstance(item.get("episodio"), dict) else {}
        info = {"horario": item["horario"], "link": item.get("link", "")}
        pub = publicados(projeto, episodios_da_live(pasta))  # (ja traz o formato antigo convertido)
        if ep.get("id"):
            pub[ep["id"]] = {**info, "numero": ep.get("numero", 1), "total": ep.get("total", 1)}
        projeto["episodios_publicados"] = pub
        if int(ep.get("total") or 1) <= 1:
            projeto["episodio_publicado"] = info  # um episodio so: o campo antigo continua (versoes anteriores)
        if item.get("link") and not projeto.get("link_video_completo") and int(ep.get("numero") or 1) == 1:
            projeto["link_video_completo"] = item["link"]  # os Shorts sem episodio passam a apontar para o longo
        gravar_json(arq, projeto)
