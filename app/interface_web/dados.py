# DADOS das telas Shorts e Videos longos da interface nova (telas em HTML, docs/INTERFACE_NOVA.md).
# Usa a conta de nucleo/projetos.info_projeto (etapas, numeros e o proximo passo) e so
# transforma em texto pronto para a tela: a coluna "Situacao", a trilha de etapas, as linhas do cartao do projeto e
# o botao laranja (qual acao ele faz).
from datetime import datetime

from nucleo import etapas
from nucleo.comum import ler_json, tempo_txt

STATUS_SHORTS = {"transcrever": "Falta transcrever", "cortes": "Falta escolher os cortes",
                 "gerar": "Falta gerar os Shorts", "revisar": "Revisar os Shorts", "agendar": "Publicar os Shorts",
                 "sem_corte": "Nenhum trecho passou na nota", "pronto": "Tudo publicado"}  # fmt: skip
STATUS_LONGO = {"transcrever": "Falta transcrever", "editar": "Falta editar", "revisar": "Revisar e gerar",
                "publicar": "Episódio pronto: publicar", "na_fila": "Na fila de publicação", "pronto": "Publicado",
                "retro_montar": "Retrospectiva: montando", "retro_revisar": "Retrospectiva: revisar e gerar",
                "serie_analisar": "Série: falta analisar", "serie_revisar": "Série: revisar e gerar",
                "serie_escolher": "Série: escolher a duração",
                "fonte": "Fonte de retrospectiva"}  # fmt: skip
NA_FILA = {"na fila": "Na fila de publicação", "enviando": "Enviando para o YouTube"}
# o botao laranja de cada passo: (texto, acao). A acao e o nome que a tela manda para o motor (/api/acao).
BOTAO_SHORTS = {"transcrever": ("Transcrever", "transcrever"), "cortes": ("Escolher os cortes", "cortes"),
                "sem_corte": ("Ver os trechos e as notas", "escolha"),
                "gerar": ("Gerar os Shorts", "gerar"), "revisar": ("Revisar os Shorts", "revisar"),
                "agendar": ("Publicar os Shorts", "publicar"), "pronto": ("Publicar os Shorts", "publicar")}  # fmt: skip
BOTAO_LONGO = {"transcrever": ("Transcrever", "transcrever_longo"), "editar": ("Editar (vídeo e cortes)", "editor"),
               "revisar": ("Editar (vídeo e cortes)", "editor"), "publicar": ("Publicar o episódio", "publicar_episodio"),
               "na_fila": ("Ver na Publicação", "ver_publicacao"),
               "pronto": ("Publicar o episódio", "publicar_episodio"),
               "retro_montar": ("Montar a retrospectiva", "retro_montar"),
               "retro_revisar": ("Revisar a retrospectiva", "retro_revisar"),
               "serie_analisar": ("Analisar a série", "serie_analisar"),
               "serie_revisar": ("Revisar a série", "serie_revisar"),
               "serie_escolher": ("Assistir e escolher a duração", "serie_escolher")}  # fmt: skip


def _da_retrospectiva(texto: str) -> str:
    """As frases da serie quando o projeto e a retrospectiva do ano."""
    return texto.replace("Série:", "Retrospectiva:").replace("Analisar a série", "Analisar as lives").replace(
        "a série", "a retrospectiva")  # fmt: skip


def _trilha(etapas: list, numeros: dict | None = None) -> list:
    """[(codigo, nome, feito)] -> [{codigo, nome, feito, vez, conta}]: a "da vez" e a primeira que falta."""
    saida, achou = [], False
    conta = {"gerados": "n_shorts", "revisados": "revisados", "agendados": "agendados"}
    for item in etapas or []:
        codigo, nome, feito = item[0], item[1], bool(item[2])
        vez = not feito and not achou
        achou = achou or vez
        saida.append({"codigo": codigo, "nome": nome, "feito": feito, "vez": vez,
                      "conta": (numeros or {}).get(conta.get(codigo, ""), None)})  # fmt: skip
    return saida


def _linhas_shorts(i: dict) -> list:
    from publicacao.horario import texto_horario

    num, n = i.get("numeros") or {}, i.get("n_shorts", 0)
    s = i.get("n_sugestoes", 0)
    da_serie = [f"{s} Short{'s' if s != 1 else ''} sugerido{'s' if s != 1 else ''} pelos melhores momentos da série "
                f"espera{'m' if s != 1 else ''} a nota"] if s else []  # fmt: skip
    if not n:
        return [i["passo"], *da_serie]
    rev, ag = num.get("revisados", 0), num.get("agendados", 0)
    linhas = [f"{n} gerado{'s' if n != 1 else ''} · {rev} revisado{'s' if rev != 1 else ''} · "
              f"{ag} agendado{'s' if ag != 1 else ''}"]  # fmt: skip
    dia = num.get("proximo_dia")
    linhas.append(f"Próximo no ar: {texto_horario(dia)}" if dia else "Nenhum Short agendado para os próximos dias")
    if i.get("proximo") == "pronto":
        linhas.append(i["passo"])
    return [*linhas, *da_serie]


def _linhas_longo(i: dict) -> list:
    from publicacao.horario import texto_horario

    num = i.get("numeros_longo") or {}
    if num.get("compilacao"):
        linhas = [f"Retrospectiva de {num.get('fontes', 0)} live(s)"]
        if num.get("clipes"):
            linhas.append(f"{num['clipes']} clipes · {tempo_txt(num.get('duracao') or 0)}")
        if num.get("titulo"):
            linhas.append(f"Título: {num['titulo']}")
        if num.get("agendado_para"):
            linhas.append(f"Agendada para {texto_horario(num['agendado_para'])}")
        linhas.append(i["passo_longo"])
        return linhas
    if num.get("serie"):
        linhas = [f"Melhores momentos de {num['fontes']} episódio(s)" if not num["do_ano"] else
                  f"Retrospectiva de {num['do_ano']}: {num['fontes']} live(s) de {num['jogos']} jogo(s)"]  # fmt: skip
        if num["momentos"]:
            linhas.append(f"{num['momentos']} momentos · {tempo_txt(num['duracao'])}"
                          + (f"  ({num['resumo']})" if num["resumo"] else ""))  # fmt: skip
        if num["titulo"]:
            linhas.append(f"Título: {num['titulo']}")
        if num.get("agendado_para"):
            linhas.append(f"Agendado para {texto_horario(num['agendado_para'])}")
        return [*linhas, i["passo_longo"]]
    if not i.get("transcrito"):
        return [i["passo_longo"]]
    linhas = []
    if num.get("duracao"):
        final = num.get("final")
        linhas.append(f"Duração: {tempo_txt(num['duracao'])}"
                      + (f" → {tempo_txt(final)} (prevista)" if final is not None else ""))  # fmt: skip
    if num.get("sugestoes"):
        linhas.append(f"Sugestões de corte revisadas: {num['revisadas']} de {num['sugestoes']}")
    elif not num.get("analisado"):
        linhas.append("Ainda sem análise: o editor analisa sozinho ao abrir")
    linhas.append("Outro no final: encontrado" if num.get("outro") else "Outro no final: não encontrado (pasta outro)")
    episodios = num.get("episodios") or []
    if len(episodios) > 1:
        linhas.append(f"Separada em {len(episodios)} episódios")
    elif num.get("agendado_para"):
        linhas.append(f"Agendado para {texto_horario(num['agendado_para'])}")
    elif num.get("gerado_em"):
        linhas.append(f"Episódio gerado em {datetime.fromtimestamp(num['gerado_em']):%d/%m às %H:%M}")
    return linhas


def _quem_editou(i: dict) -> str:
    from videos_longos.pedido_edicao import tem_edicao_do_claude

    quem = (i.get("numeros_longo") or {}).get("quem_editou")
    if quem:
        return quem
    dados = ler_json(i["pasta"] / "edicao.json", {}) or {}
    editor, claude = bool(dados.get("trechos")), tem_edicao_do_claude(dados)
    return {(True, True): "editor + Claude", (True, False): "editor", (False, True): "Claude"}.get((editor, claude), "—")


def _analisando(pasta) -> str:
    from autoedit import analisar
    from nucleo.progresso import ler_linha

    try:
        info = analisar.andamento(pasta)
    except Exception:
        return ""
    if not info:
        return ""
    lido = ler_linha(info.get("linha") or "")
    pct = lido["pct"] if lido and lido.get("pct") is not None else None
    return f"Analisando {pct:.0f}%" if pct is not None else "Analisando..."


def item_shorts(i: dict) -> dict:
    from interface_web.escolha import tem_escolha

    codigo, com_nota = i.get("proximo", ""), tem_escolha(i["pasta"])
    if codigo == "cortes" and com_nota and i["tem_cortes"] and not i["n_cortes"]:
        codigo = "sem_corte"  # o Claude ja leu e nada passou na nota: nao falta fazer nada
    texto, acao = BOTAO_SHORTS.get(codigo, ("Abrir", "pasta"))
    return {"nome": i["nome"], "situacao": STATUS_SHORTS.get(codigo, ""), "codigo": codigo,
            "tem_escolha": com_nota, "sugestoes": i.get("n_sugestoes", 0),
            "shorts": f"{i['n_shorts']}/{i['n_cortes']}" if i["tem_cortes"] else "—",
            "publicados": f"{i['postados']}/{i['n_pub']}" if i["n_pub"] else "—",
            "etapas": _trilha(i.get("etapas"), {**(i.get("numeros") or {}), "n_shorts": i.get("n_shorts")}),
            "linhas": _linhas_shorts(i), "botao": {"texto": texto, "acao": acao},
            "link": (i.get("projeto") or {}).get("link_video_completo") or "",
            "transcrito": i.get("transcrito"), "tem_shorts": i.get("n_shorts", 0) > 0,
            "pronto": codigo == "pronto"}  # fmt: skip


def _da_fila(i: dict) -> list:
    """"Enviando para o YouTube. Vai ao ar qua 30/12 às 18:00": uma linha por video deste projeto que ainda nao chegou la."""
    from publicacao.horario import texto_horario

    return [f"{NA_FILA[f['status']]}. Vai ao ar {texto_horario(f['horario'])}" for f in i.get("longos_na_fila") or []
            if f["status"] in NA_FILA]  # fmt: skip


def _situacao_da_fila(i: dict) -> str:
    """O que a lista diz do projeto que ja foi para a fila: o que ainda falta andar vem antes do que ja esta agendado."""
    status = {f["status"] for f in i.get("longos_na_fila") or []}
    return next((NA_FILA[s] for s in ("enviando", "na fila") if s in status), "Agendado no YouTube")


def item_longo(i: dict) -> dict:
    from nucleo.projetos import so_fonte

    codigo = i.get("proximo_longo", "")
    texto, acao = BOTAO_LONGO.get(codigo, ("Abrir", "pasta"))
    if i.get("tipo") == "compilacao":
        edicao, situacao = "retrospectiva", STATUS_LONGO.get(codigo, "")
    elif i.get("tipo") == "melhores_serie":
        edicao, situacao = "série", STATUS_LONGO.get(codigo, "")
        if etapas.e_do_ano(i):
            edicao, situacao, texto = "retrospectiva", _da_retrospectiva(situacao), _da_retrospectiva(texto)
    elif i.get("fonte_baixada"):
        edicao, situacao = "baixada", STATUS_LONGO.get(codigo, "Preparando")
    else:
        edicao, situacao = _quem_editou(i), _analisando(i["pasta"]) or STATUS_LONGO.get(codigo, "")
    if codigo == "na_fila":
        situacao = _situacao_da_fila(i)
    return {"nome": i["nome"], "situacao": situacao, "codigo": codigo, "edicao": edicao,
            "etapas": _trilha(i.get("etapas_longo")), "linhas": [*_linhas_longo(i), *_da_fila(i)],
            "botao": {"texto": texto, "acao": acao}, "tipo": i.get("tipo") or "", "do_ano": etapas.e_do_ano(i),
            "transcrito": i.get("transcrito"), "so_fonte": so_fonte(i),
            "tem_episodio": (i["pasta"] / "episodio").exists()}  # fmt: skip


def lista(tipo: str) -> list:
    """Os projetos da tela (o mesmo que as abas antigas mostram), do mais recente para o mais antigo."""
    from nucleo.projetos import listar_projetos, so_video_longo

    saida = []
    for i in listar_projetos():
        if tipo == "shorts":
            if so_video_longo(i):
                continue  # retrospectiva e live baixada so aparecem em Videos longos (como antes)
            saida.append(item_shorts(i))
        else:
            saida.append(item_longo(i))
    return saida
