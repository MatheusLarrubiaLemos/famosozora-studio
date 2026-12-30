# Lista os projetos (um por video) da pasta de trabalho e diz em que passo cada um esta,
# tanto nos Shorts quanto no video longo.
from pathlib import Path

from nucleo.comum import EXTENSOES_VIDEO, PASTA_SHORTS, PASTA_VIDEOS, carregar_config, ler_json, nome_seguro

REDES = [("youtube", "YouTube"), ("tiktok", "TikTok"), ("instagram", "Instagram")]


def redes_ativas(cfg: dict | None = None) -> list:
    """Onde voce publica hoje ("redes" no config.json; padrao: so o YouTube). Um Short conta como publicado
    quando foi publicado em todas as redes ativas."""
    cfg = cfg if cfg is not None else carregar_config()
    nomes = [r for r, _ in REDES]
    ativas = [r for r in (cfg.get("redes") or ["youtube"]) if r in nomes]
    return ativas or ["youtube"]


IGNORAR = {"ferramentas", "musicas", "__pycache__"}  # pastas antigas que nao sao projetos


def estado_episodio(p: Path) -> str:
    """'-' sem edicao.json, 'revisar' com edicao.json e sem episodio, 'ok' com o episodio (ou algum deles) gerado."""
    ep = p / "episodio"  # live separada em episodios: os .mp4 ficam em episodio\ep1\, ep2\...
    if ep.exists() and any(not f.name.startswith("_") for f in list(ep.glob("*.mp4")) + list(ep.glob("ep*/*.mp4"))):
        return "ok"
    return "revisar" if (p / "edicao.json").exists() else "-"


def _passo_shorts(info: dict, cortes_com_erro: bool) -> str:
    if not info["transcrito"]:
        return "Transcrever o vídeo."
    if cortes_com_erro:
        return "O cortes.json está com erro de formatação: peça pro Claude conferir."
    if not info["tem_cortes"]:
        return "Pedir os cortes ao Claude."
    if info["n_cortes"] == 0:
        return ("Nenhum trecho forte o bastante nesse vídeo (o Claude não achou corte bom). A régua não baixa para "
                "preencher o dia. Se discordar, peça de novo.")  # fmt: skip
    if info["limpo"] and info["n_shorts"] == 0:
        return "Projeto limpo: a mídia foi para a Lixeira e o resumo ficou guardado."
    if info["n_shorts"] < info["n_cortes"]:
        return "Gerar os Shorts."
    if info["postados"] < info["n_shorts"]:
        return "Revisar os Shorts e publicar."
    return "Tudo publicado! Se quiser liberar espaço: botão direito > Excluir > Só os Shorts gerados."


def _passo_longo(info: dict) -> str:
    if not info["transcrito"]:
        return "Transcrever a live."
    if info["episodio"] == "-":
        return "Editar a live."
    if info["episodio"] == "revisar":
        if info["limpo"]:
            return "Projeto limpo: o episódio foi para a Lixeira e o resumo ficou guardado."
        return "Revisar os cortes e gerar o episódio."
    if info["projeto"].get("episodio_publicado"):
        return "Episódio publicado! Se quiser liberar espaço: botão direito > Excluir > Só o episódio gerado."
    return "Episódio gerado! Publique (botão laranja) e confira o outro no final."


def _passo_de_varios_episodios(info: dict):
    """Live separada em varios episodios: o passo conta os episodios (gerados, agendados) em vez de um so."""
    from nucleo.etapas import contagem_episodios
    from videos_longos.episodios import GERADO

    lista = (info.get("numeros_longo") or {}).get("episodios") or []
    if len(lista) <= 1 or not info["transcrito"]:
        return
    n = len(lista)
    _, gerados, agendados = contagem_episodios(lista)
    if agendados >= n:
        info["proximo_longo"] = "pronto"
        info["passo_longo"] = f"Os {n} episódios foram agendados! Para liberar espaço: botão direito > Excluir."
    elif any(e.get("gerado") == GERADO and not e.get("agendado") for e in lista):
        info["proximo_longo"] = "publicar"
        info["passo_longo"] = f"{gerados} de {n} episódios gerados, {agendados} agendados: publique os prontos."
    else:
        info["proximo_longo"] = "revisar"
        info["passo_longo"] = f"Separada em {n} episódios: aprove e gere cada um no editor."


def _passo_da_retrospectiva(info: dict):
    """Retrospectiva (compilacao de varias lives): montar a lista -> revisar e gerar -> publicar. Nao transcreve."""
    from nucleo import etapas

    num = etapas.numeros_compilacao(info)
    info["numeros_longo"] = num
    info["etapas_longo"] = etapas.etapas_compilacao(info, num)
    info["proximo"] = "pronto"  # nao aparece na aba Shorts
    if info["projeto"].get("episodio_publicado"):
        info["proximo_longo"] = "pronto"
        info["passo_longo"] = "Retrospectiva publicada! Para liberar espaço: botão direito > Excluir."
    elif num["gerado_atual"]:
        info["proximo_longo"] = "publicar"
        info["passo_longo"] = "Retrospectiva gerada! Publique (botão laranja)."
    elif num["clipes"]:
        info["proximo_longo"] = "retro_revisar"
        info["passo_longo"] = ("A lista mudou depois de gerar: gere de novo." if num["gerado"] else
                               "Revisar a lista de clipes e gerar a retrospectiva.")  # fmt: skip
    else:
        info["proximo_longo"] = "retro_montar"
        info["passo_longo"] = "Montar a lista: o Studio prepara as lives e o Claude escolhe os momentos."


def _passo_da_serie(info: dict):
    """Melhores momentos de serie (1.20.0) e retrospectiva do ano (1.21.0): analisar -> revisar e gerar -> publicar.
    Nao transcreve (cada episodio e um projeto proprio)."""
    from nucleo import etapas

    num = etapas.numeros_serie(info)
    info["numeros_longo"] = num
    info["etapas_longo"] = etapas.etapas_serie(num)
    info["proximo"] = "pronto"  # nao aparece na aba Shorts
    if num["videos"] and num["agendados"] >= len(num["videos"]):
        info["proximo_longo"] = "pronto"
        info["passo_longo"] = f"{'Retrospectiva' if num['do_ano'] else 'Série'} publicada! Para liberar espaço: Excluir."
    elif num["gerado_atual"] and num["escolher"]:
        info["proximo_longo"] = "serie_escolher"
        info["passo_longo"] = "As duas durações estão prontas: assista às duas e escolha qual ficou melhor."
    elif num["gerado_atual"]:
        info["proximo_longo"] = "publicar"
        info["passo_longo"] = "Vídeos gerados (" + ", ".join(num["videos"]) + "): publique."
    elif num["momentos"]:
        info["proximo_longo"] = "serie_revisar"
        info["passo_longo"] = ("O roteiro mudou depois de gerar: gere de novo." if num["gerado"] else
                               "Revisar os momentos e gerar os vídeos.")  # fmt: skip
    else:
        info["proximo_longo"] = "serie_analisar"
        info["passo_longo"] = (
            "Analisar as lives: o Studio escuta todas, transcreve só o que promete e o Claude monta o roteiro."
            if num["do_ano"] else "Analisar a série: o Studio prepara os episódios e o Claude marca os momentos.")  # fmt: skip


def so_video_longo(info: dict) -> bool:
    """Projeto que nao aparece na aba Shorts: retrospectiva, serie e video baixado (a nao ser que o episodio
    baixado tenha recebido sugestoes de Short dos melhores momentos da serie)."""
    return info.get("tipo") in ("compilacao", "melhores_serie") or (
        bool(info.get("fonte_baixada")) and not info.get("n_cortes") and not info.get("n_sugestoes"))  # fmt: skip


def so_fonte(info: dict) -> bool:
    """Episodio de playlist (ou live baixada) que so existe para alimentar melhores momentos e retrospectiva: ninguem editou
    ele (issue #46). A tela Videos longos esconde. Editou ou gerou o episodio dele = volta a ser um projeto normal."""
    return bool(info.get("fonte_baixada")) and info.get("episodio", "-") == "-"


def _passo_da_fonte_baixada(info: dict):
    """Live antiga baixada do YouTube: so serve de fonte para as retrospectivas (fica fora da aba Shorts)."""
    if not info.get("n_cortes") and not info.get("n_sugestoes"):
        info["proximo"] = "pronto"
    if not info["transcrito"]:
        return  # ainda sendo preparada: "Transcrever" continua valendo
    info["proximo_longo"] = "fonte"
    tem = (info["pasta"] / "analise" / "melhores.json").exists()
    info["passo_longo"] = ("Live baixada do YouTube: pronta para as retrospectivas." if tem else
                           "Live baixada do YouTube: faltam os melhores momentos (a retrospectiva faz).")  # fmt: skip


def proximo_shorts(info: dict, cortes_com_erro: bool) -> str:
    """Codigo do proximo passo dos Shorts (a tela usa para escolher o botao laranja)."""
    if not info["transcrito"]:
        return "transcrever"
    if cortes_com_erro or not info["tem_cortes"] or info["n_cortes"] == 0:
        return "cortes"
    if info["n_shorts"] < info["n_cortes"] and not (info["limpo"] and info["n_shorts"] == 0):
        return "gerar"
    if info["postados"] < info["n_shorts"]:
        return "revisar"
    return "pronto"


def proximo_longo(info: dict) -> str:
    """Codigo do proximo passo do video longo."""
    if not info["transcrito"]:
        return "transcrever"
    if info["episodio"] == "-":
        return "editar"
    if info["episodio"] == "revisar":
        return "revisar"
    return "pronto" if info["projeto"].get("episodio_publicado") else "publicar"


ESTADOS = {"nao_transcrito": "não transcrito", "transcrito": "transcrito", "com_cortes": "com cortes",
           "com_shorts": "com Shorts"}  # fmt: skip


def estado_video(info: dict) -> str:
    """Codigo do estado do video (coluna "Etapa" da lista): nao_transcrito, transcrito, com_cortes ou com_shorts."""
    if info.get("n_shorts"):
        return "com_shorts"
    if not info.get("transcrito"):
        return "nao_transcrito"
    return "com_cortes" if info.get("tem_cortes") else "transcrito"


def info_projeto(p: Path, maximo=None, ativas: list | None = None, fila_itens: list | None = None) -> dict:
    """Tudo o que a lista mostra de um projeto. ativas = redes_ativas() (quem lista varios passa uma vez so).
    fila_itens = a fila de publicacao (lida uma vez por quem lista varios), para contar os Shorts agendados."""
    from shorts.cortes import escolhidos, ja_escolheu, ler_cortes, sugestoes_esperando

    cortes = ler_cortes(p, gravar_migracao=False, fila_itens=fila_itens)
    lista = cortes["cortes"] if cortes and isinstance(cortes["cortes"], list) else []
    prontos = p / "prontos"
    mp4 = [f for f in prontos.glob("*.mp4") if not f.name.startswith("_")] if prontos.exists() else []
    pub = ler_json(prontos / "publicacao.json", {}) or {}
    shorts_pub = pub.get("shorts", [])
    ativas = ativas if ativas is not None else redes_ativas()
    postados = sum(1 for s in shorts_pub if all((s.get("postado") or {}).get(r) for r in ativas))
    projeto = ler_json(p / "projeto.json", {}) or {}
    info = {
        "pasta": p,
        "nome": p.name,
        "transcrito": (p / "transcricao.json").exists(),
        "n_cortes": len(escolhidos(lista, maximo)),  # com o teto de Shorts, so os que viram Short
        "tem_cortes": ja_escolheu(cortes),  # so sugestoes da serie esperando a nota nao contam
        "n_sugestoes": sugestoes_esperando(p, lista),
        "n_shorts": len(mp4),
        "postados": postados,
        "n_pub": len(shorts_pub),
        "projeto": projeto,
        "episodio": estado_episodio(p),
        "limpo": bool(projeto.get("limpo_em")),
        "tipo": str(projeto.get("tipo") or ""),  # "compilacao" = retrospectiva (varias lives num video)
        "fonte_baixada": bool(projeto.get("fonte_baixada")),  # live antiga baixada: so fonte de retrospectiva
    }
    info["longos_na_fila"] = _longos_na_fila(p.name, fila_itens)
    cortes_com_erro = (p / "cortes.json").exists() and cortes is None
    info["passo"] = _passo_shorts(info, cortes_com_erro)
    info["passo_longo"] = _passo_longo(info)
    info["proximo"] = proximo_shorts(info, cortes_com_erro)
    info["proximo_longo"] = proximo_longo(info)
    info["estado"] = estado_video(info)
    # 1.13.0: etapas da trilha e numeros do cartao (nucleo/etapas.py guarda o que leu: so le de novo se mudar)
    from nucleo import etapas

    try:
        info["numeros"] = etapas.numeros_shorts(info, fila_itens)
        info["numeros_longo"] = etapas.numeros_longo(info)
    except Exception:
        info["numeros"], info["numeros_longo"] = {}, {}
    _passo_de_varios_episodios(info)
    info["etapas"] = etapas.etapas_shorts(info, info["numeros"])
    info["etapas_longo"] = etapas.etapas_longo(info, info["numeros_longo"])
    if info["tipo"] == "compilacao":
        try:
            _passo_da_retrospectiva(info)
        except Exception:
            info["proximo_longo"], info["etapas_longo"] = "retro_montar", []
    elif info["tipo"] == "melhores_serie":
        try:
            _passo_da_serie(info)
        except Exception:
            info["proximo_longo"], info["etapas_longo"], info["proximo"] = "serie_analisar", [], "pronto"
    elif info["fonte_baixada"]:
        _passo_da_fonte_baixada(info)
    _passo_na_fila(info)
    return info


def _longos_na_fila(nome: str, fila_itens: list | None) -> list:
    """Os videos longos deste projeto que o dono ja mandou publicar e ainda nao terminaram ("na fila", "enviando", "agendado")."""
    from publicacao.fila import ATIVOS

    return [i for i in fila_itens or [] if i.get("tipo") == "longo" and i.get("projeto") == nome and i.get("status") in ATIVOS]


def _passo_na_fila(info: dict):
    """O video longo ja esta na fila de publicacao: nao falta o dono fazer nada, entao a tela nao pede para publicar de novo."""
    meus = info["longos_na_fila"]
    if not meus:
        return
    # com varios videos no projeto, so quando todos ja estao na fila ou no YouTube (a etapa "Agendado" ficou completa)
    if info["proximo_longo"] not in ("publicar", "pronto") or not all(feito for _, _, feito in info["etapas_longo"][-1:]):
        return
    info["proximo_longo"] = "na_fila"
    info["passo_longo"] = "Já está na fila de publicação. Acompanhe na tela Publicação."


def listar_projetos():
    if not PASTA_SHORTS.exists():
        return []
    pastas = [
        p
        for p in PASTA_SHORTS.iterdir()
        if p.is_dir() and p.name not in IGNORAR and ((p / "projeto.json").exists() or (p / "transcricao.json").exists())
    ]
    pastas.sort(key=_mexido_em, reverse=True)
    from shorts.cortes import maximo_de_shorts

    cfg = carregar_config()  # uma vez so (antes lia o config.json de novo para cada projeto, a cada 4 s)
    maximo, ativas = maximo_de_shorts(cfg), redes_ativas(cfg)
    try:
        from publicacao import fila

        fila_itens = fila.itens()
    except Exception:
        fila_itens = []
    out = []
    for p in pastas:
        try:
            out.append(info_projeto(p, maximo, ativas, fila_itens))
        except FileNotFoundError:
            if p.exists():
                raise
            # a pasta foi excluida enquanto a lista era montada: so ela fica de fora
    return out


def _mexido_em(arq: Path) -> float:
    """A data do arquivo; 0 se ele sumiu bem agora (foi para a Lixeira no meio da lista)."""
    try:
        return arq.stat().st_mtime
    except OSError:
        return 0.0


def videos_sem_projeto() -> list:
    """Videos da pasta videos\\ que ainda nao viraram projeto transcrito."""
    if not PASTA_VIDEOS.exists():
        return []
    soltos = []
    for v in sorted(PASTA_VIDEOS.iterdir(), key=_mexido_em, reverse=True):
        if v.is_file() and v.suffix.lower() in EXTENSOES_VIDEO and not v.name.startswith(("_", ".")):
            if not (PASTA_SHORTS / nome_seguro(v.stem) / "transcricao.json").exists():
                soltos.append(v)
    return soltos
