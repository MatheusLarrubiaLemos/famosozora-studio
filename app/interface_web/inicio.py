# Dados da tela INICIO da interface nova (layout "Grafite + Foco", 1.18.0): o PROXIMO PASSO em destaque, o que vem
# DEPOIS, o que esta RODANDO AGORA, os PROXIMOS 7 DIAS e o espaco em disco. Sem nada de tela: o servidor.py entrega
# isto em /api/inicio e a tela (web/app.js) desenha.
#
# Usa as mesmas contas do Studio de hoje: a lista e o passo de cada projeto (nucleo/projetos.py), as etapas da
# trilha (nucleo/etapas.py), a semana (publicacao/semana.py) e o "Rodando agora" que o Studio grava
# (nucleo/rodando_agora.py).
from nucleo import etapas
from nucleo.comum import PASTA_SHORTS
from nucleo.registro import registrar

# do mais perto de ir ao ar para o mais longe: o primeiro da lista vira o "Proximo passo"
ORDEM = [("shorts", "revisar"), ("longo", "revisar"), ("longo", "serie_escolher"), ("longo", "serie_revisar"),
         ("longo", "publicar"), ("shorts", "gerar"), ("shorts", "cortes"), ("shorts", "transcrever")]  # fmt: skip


def _plural(n: int, um: str, varios: str) -> str:
    return um if n == 1 else varios.format(n=n)


def _etapas(trilha: list) -> list:
    """[(codigo, nome, feito)] -> [{nome, feito, vez}]: "vez" = a primeira que falta (a etapa da vez)."""
    saida, achou = [], False
    for _codigo, nome, feito in trilha or []:
        vez = not feito and not achou
        achou = achou or vez
        saida.append({"nome": nome, "feito": bool(feito), "vez": vez})
    return saida


def _analisado(info: dict) -> bool:
    analise = info["pasta"] / "analise"
    return (analise / "som.json").exists() and (analise / "proxy.mp4").exists()


def _passo(info: dict, tipo: str, codigo: str) -> dict | None:
    nome = info["nome"]
    base = {"projeto": nome, "tipo": tipo, "codigo": codigo, "editor": False, "botao": "Fazer no Studio"}
    if tipo == "shorts":
        trilha = _etapas(info.get("etapas"))
        if codigo == "revisar":
            n = max(1, info["n_shorts"] - info["postados"])
            titulo = _plural(n, f"Revisar o Short de “{nome}”", f"Revisar os {{n}} Shorts de “{nome}”").format(n=n)
            detalhe = "Conferir as legendas e agendar"
        elif codigo == "gerar":
            n = info["n_cortes"]
            titulo = _plural(n, f"Gerar o Short de “{nome}”", f"Gerar os {{n}} Shorts de “{nome}”").format(n=n)
            detalhe = "Os cortes já foram escolhidos"
        elif codigo == "cortes" and info.get("tem_cortes") and not info.get("n_cortes"):
            return None  # o Claude ja leu a live e nada passou: nao falta fazer nada
        elif codigo == "cortes":
            titulo, detalhe = f"Escolher os cortes de “{nome}”", "Peça ao Claude os melhores momentos da live"
        else:
            titulo, detalhe = f"Transcrever “{nome}”", "O primeiro passo de tudo"
    else:
        trilha = _etapas(info.get("etapas_longo"))
        qual = "a retrospectiva" if etapas.e_do_ano(info) or info.get("tipo") == "compilacao" else "a série"
        if codigo == "revisar":
            titulo, detalhe = f"Revisar a edição de “{nome}”", "Conferir o que sai e gerar o episódio"
            if _analisado(info):
                base.update(editor=True, botao="Abrir no editor")
        elif codigo == "serie_escolher":
            titulo, detalhe = f"Escolher a duração de “{nome}”", "As duas versões estão prontas: assista e escolha"
        elif codigo == "serie_revisar":
            titulo, detalhe = f"Revisar {qual} “{nome}”", "Conferir os momentos e gerar os vídeos"
        elif info.get("tipo") == "melhores_serie":
            titulo, detalhe = f"Publicar {qual} “{nome}”", "Os vídeos estão prontos"
        else:
            do_ano = info.get("tipo") == "compilacao"  # as retrospectivas antigas
            titulo, detalhe = f"Publicar {qual if do_ano else 'o episódio de'} “{nome}”", "O vídeo está pronto"
    return {**base, "titulo": titulo, "detalhe": detalhe, "etapas": trilha}


def proximos_passos(projetos: list, soltos: list) -> list:
    """Tudo o que esta esperando voce, do mais urgente (mais perto de ir ao ar) para o menos."""
    from nucleo.projetos import so_video_longo

    candidatos = []
    for k, info in enumerate(projetos):  # a lista ja vem do mais recente para o mais antigo
        so_longo = so_video_longo(info)
        pedidos = [("longo", info.get("proximo_longo"))]
        if not so_longo:
            pedidos.append(("shorts", info.get("proximo")))
        for tipo, codigo in pedidos:
            if (tipo, codigo) in ORDEM:
                candidatos.append((ORDEM.index((tipo, codigo)), k, _passo(info, tipo, codigo)))
    candidatos.sort(key=lambda c: (c[0], c[1]))
    passos = [p for _, _, p in candidatos if p]
    for v in soltos:
        passos.append({"projeto": "", "tipo": "video", "codigo": "transcrever", "editor": False,
                       "botao": "Fazer no Studio", "titulo": f"Transcrever “{v.name}”",
                       "detalhe": "Vídeo novo na pasta de vídeos", "video": str(v), "etapas": []})  # fmt: skip
    return passos


def _lote_parado(rodando: list) -> dict | None:
    if any(t.get("nome") == "Lote de Shorts" for t in rodando):
        return None  # esta rodando agora: aparece no "Rodando agora"
    try:
        from shorts import lote

        salvo = lote.carregar()
        if not lote.retomavel(salvo):
            return None
        faltam = len(lote.pendentes(salvo))
    except Exception:
        return None
    return {"projeto": "", "tipo": "lote", "codigo": "lote", "editor": False, "botao": "Retomar no Studio",
            "titulo": "Lote de Shorts parado", "aviso": _plural(faltam, "1 vídeo faltando", "{n} vídeos faltando").format(n=faltam),
            "detalhe": "", "etapas": []}  # fmt: skip


def _semana() -> list:
    from publicacao.fila import titulo_na_lista
    from publicacao.horario import em_brasilia
    from publicacao.semana import dias_da_semana

    saida = []
    for d in dias_da_semana():
        itens = []
        for i in d["shorts"] + d["longos"]:
            try:
                hora = em_brasilia(i["horario"]).strftime("%H:%M")
            except Exception:
                hora = ""
            try:
                titulo = titulo_na_lista(i) if i.get("tipo") != "short" else str(i.get("titulo") or "")
            except Exception:
                titulo = str(i.get("titulo") or "")
            itens.append({"hora": hora, "tipo": "Short" if i.get("tipo") == "short" else "Episódio", "titulo": titulo})
        itens.sort(key=lambda i: i["hora"])
        saida.append({"rotulo": d["rotulo"], "hoje": d["hoje"], "itens": itens, "sem_short": not d["shorts"]})
    return saida


def _disco() -> dict:
    import shutil

    p = PASTA_SHORTS
    while not p.exists() and p.parent != p:
        p = p.parent
    try:
        uso = shutil.disk_usage(p)
    except OSError:
        return {}
    return {"livre_gb": round(uso.free / 1e9), "usado_pct": round(100 * (uso.total - uso.free) / uso.total)}


def dados_inicio() -> dict:
    from nucleo import rodando_agora
    from nucleo.projetos import listar_projetos, videos_sem_projeto

    rodando = rodando_agora.ler()
    try:
        passos = proximos_passos(listar_projetos(), videos_sem_projeto())
    except Exception as e:
        registrar("interface nova: não consegui montar os próximos passos", e)
        passos = []
    lote = _lote_parado(rodando)
    depois = passos[1:4]
    if lote:
        depois = [lote] + passos[1:3]
    try:
        semana = _semana()
    except Exception as e:
        registrar("interface nova: não consegui ler a semana", e)
        semana = []
    faltam = [d["rotulo"] for d in semana if d["sem_short"]]
    return {
        "proximo": passos[0] if passos else None,
        "total": len(passos) + (1 if lote else 0),
        "depois": depois,
        "rodando": rodando,
        "semana": semana,
        "dias_sem_short": faltam,
        "disco": _disco(),
    }
