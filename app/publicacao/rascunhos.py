# Rascunhos de publicacao: o que vai para a tela de revisao antes de voce clicar em Confirmar.
# Os textos vem do que o Claude ja escreveu (publicacao.json dos Shorts, edicao.json do video longo);
# o horario vem da fila (Shorts: 12:00 de Brasilia, um por dia, depois dos que ja estao agendados).
# Tambem marca no projeto o que ja foi agendado (para a lista mostrar "Publicados 2/5").
# Link do video longo no Short: se o longo ainda nao tem link, o Short leva a marca LINK_DO_LONGO; publicando os dois
# juntos, o Claude troca a marca pelo link do longo no YouTube (e a fila troca no texto quando o link chega).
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


def link_dos_shorts(pasta: Path) -> str:
    """O link que vai no {link} dos Shorts: o do video longo; se o episodio existe mas ainda nao foi publicado, a
    marca LINK_DO_LONGO (vira o link dele quando os dois saem juntos); senao, o link do canal."""
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    if projeto.get("link_video_completo"):
        return projeto["link_video_completo"]
    if episodio_do_projeto(pasta) and not projeto.get("episodio_publicado"):
        return LINK_DO_LONGO
    return CANAL_URL


def rascunhos_de_shorts(info: dict, numeros: list, ocupados=None, referencia=None) -> list:
    """Um rascunho (item da fila ainda nao gravado) para cada Short, com o proximo dia livre de cada um.
    referencia: o primeiro dia possivel (ex.: o horario do video longo, para os Shorts sairem depois dele)."""
    pasta = info["pasta"]
    link = link_dos_shorts(pasta)
    cfg = carregar_config()
    hora = str(cfg.get("publicar_shorts_hora") or HORA_SHORTS)
    shorts = {s["n"]: s for s in _pub(pasta).get("shorts", [])}
    escolhidos = [shorts[n] for n in numeros if n in shorts]
    ocupados = fila.horarios_de_shorts() if ocupados is None else list(ocupados)
    horarios = proximos_dias_livres(ocupados, len(escolhidos), hora, referencia)
    playlist = ler_ajustes().get("ultima_playlist_short", "")
    saida = []
    for s, quando in zip(escolhidos, horarios):
        yt = (s.get("textos") or {}).get("youtube") or {}
        item = fila.novo_item("short", pasta.name, pasta / "prontos" / s["arquivo"],
                              sem_nome_do_video(yt.get("titulo") or Path(s["arquivo"]).stem, pasta.name)[:100],
                              quando)  # fmt: skip
        item["titulo_en"] = sem_nome_do_video(yt.get("titulo_en", ""), pasta.name)
        item.update(n=s["n"], descricao=_preencher(yt.get("descricao"), link), tags=_tags(yt.get("tags")),
                    descricao_en=_preencher(yt.get("descricao_en"), link),
                    playlist=playlist)  # fmt: skip
        saida.append(item)
    return saida


def episodio_do_projeto(pasta: Path):
    """O arquivo do episodio gerado (video longo), ou None."""
    ep = pasta / "episodio"
    nome = (ler_json(ep / "episodio.json", {}) or {}).get("arquivo")
    arq = ep / nome if nome else None
    return arq if arq and arq.is_file() else None


def rascunho_longo(info: dict) -> dict | None:
    """Rascunho do video longo: titulo, descricao com os capitulos (no tempo do episodio), tags e o horario
    sugerido. None se o episodio ainda nao foi gerado."""
    from publicacao.horario import sugestao_longo
    from videos_longos.pedido_edicao import para_interno, tempo_yt

    pasta = info["pasta"]
    arq = episodio_do_projeto(pasta)
    if not arq:
        return None
    ep = ler_json(pasta / "episodio" / "episodio.json", {}) or {}
    dados = para_interno(ler_json(pasta / "edicao.json", {}) or {})
    caps = ep.get("capitulos") or []

    from nucleo.comum import ler_descricao_padrao

    padrao = ler_descricao_padrao()

    def com_capitulos(texto, chave="titulo", com_padrao=True):
        linhas = [f"{tempo_yt(float(c['inicio']))} {c.get(chave) or c.get('titulo', '')}" for c in caps]
        texto = str(texto or "").strip()
        partes = [texto] + (["\n".join(linhas)] if len(linhas) >= 3 else [])
        if com_padrao and padrao and padrao not in texto:  # o texto padrao do canal vai no fim (issue #8)
            partes.append(padrao)
        return "\n\n".join(p for p in partes if p)

    item = fila.novo_item("longo", pasta.name, arq, str(dados.get("titulo") or pasta.name)[:100],
                          sugestao_longo(carregar_config()))  # fmt: skip
    item.update(descricao=com_capitulos(dados.get("descricao")), tags=_tags(dados.get("tags")),
                titulo_en=str(dados.get("titulo_en") or ""),
                descricao_en=com_capitulos(dados.get("descricao_en"), "titulo_en", False) if dados.get("descricao_en") else "",
                playlist=ler_ajustes().get("ultima_playlist_longo", ""))  # fmt: skip
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    if dados.get("serie") or projeto.get("serie"):  # episodio de serie: numero, dia fixo e playlist da serie
        from publicacao import series

        series.aplicar(item, series.sugestao(projeto))
    return item


def episodio_pronto(info: dict) -> bool:
    """O episodio (video longo) foi gerado, ainda nao foi publicado e nao esta na fila?"""
    pasta = info["pasta"]
    arq = episodio_do_projeto(pasta)
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    return bool(arq) and not projeto.get("episodio_publicado") and not fila.na_fila(arq)


def rascunhos_de_longos(infos: list, ocupados=None) -> list:
    """Os episodios prontos de varios projetos numa revisao so, do mesmo jeito que os Shorts: um por dia, no horario
    dos videos longos (config "publicar_longo_hora"), a partir da sugestao de sempre e depois do ultimo video longo
    que ja esta na fila. Episodio de serie vai no dia fixo da serie, e dois episodios da mesma serie ganham numeros
    seguidos (#4, #5) e semanas seguidas. infos: na ordem em que devem sair (o mais antigo primeiro)."""
    from datetime import timedelta

    from publicacao import series
    from publicacao.horario import FOLGA_MINUTOS, em_brasilia, iso, proximo_dia_livre, sugestao_longo

    cfg = carregar_config()
    hora = str(cfg.get("publicar_longo_hora") or "18:00")
    comeco = sugestao_longo(cfg) - timedelta(minutes=FOLGA_MINUTOS)  # o primeiro dia possivel: o da sugestao
    ocupados = fila.horarios_de_longos() if ocupados is None else list(ocupados)
    saida, ultimo_da_serie = [], {}  # nome da serie -> o item dela que ja entrou nesta revisao
    for info in infos:
        if not episodio_pronto(info):
            continue
        item = rascunho_longo(info)
        if not item:
            continue
        serie = item.get("serie")
        antes = ultimo_da_serie.get(serie["nome"]) if serie else None
        if antes:  # segundo episodio da mesma serie nesta revisao: o numero seguinte, depois do anterior
            projeto = ler_json(info["pasta"] / "projeto.json", {}) or {}
            sug = {**series.sugestao(projeto), "nome": serie["nome"]}
            sug["episodio"] = max(int(serie["episodio"]), int(antes["serie"]["episodio"]) + 1)
            series.aplicar(item, sug, referencia=em_brasilia(antes["horario"]))
            serie = item["serie"]
        if not serie or serie.get("dia") is None:  # sem dia fixo: o proximo dia livre, como os Shorts
            ref = comeco
            if antes:
                ref = max(comeco, em_brasilia(antes["horario"]))
            item["horario"] = iso(proximo_dia_livre(ocupados + [i["horario"] for i in saida], hora, ref))
        if serie:
            ultimo_da_serie[serie["nome"]] = item
        saida.append(item)
    return saida


def tem_marca(item: dict) -> bool:
    return any(LINK_DO_LONGO in str(item.get(k) or "") for k in ("descricao", "descricao_en"))


def trocar_marca(item: dict, link: str):
    for k in ("descricao", "descricao_en"):
        if item.get(k):
            item[k] = str(item[k]).replace(LINK_DO_LONGO, link)


def longo_junto(item: dict, itens: list) -> dict | None:
    """O video longo do mesmo projeto que vai nesta mesma publicacao (ou None)."""
    return next((i for i in itens if i.get("tipo") == "longo" and i.get("projeto") == item.get("projeto")), None)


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
            projeto = ler_json(PASTA_SHORTS / item["projeto"] / "projeto.json", {}) or {}
            trocar_marca(item, projeto.get("link_video_completo") or CANAL_URL)
    return ligados


def marcar_no_projeto(item: dict):
    """Item agendado/publicado: anota no publicacao.json do projeto (Short) ou no projeto.json (video longo)."""
    from nucleo.comum import PASTA_SHORTS

    pasta = PASTA_SHORTS / item["projeto"]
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
        projeto["episodio_publicado"] = {"horario": item["horario"], "link": item.get("link", "")}
        if item.get("link") and not projeto.get("link_video_completo"):
            projeto["link_video_completo"] = item["link"]  # os Shorts passam a apontar para o video longo
        gravar_json(arq, projeto)
