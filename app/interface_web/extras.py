# JUNTAR PARTES e RETROSPECTIVA na interface nova (telas em HTML, docs/INTERFACE_NOVA.md). Mesmo trabalho das telas
# antigas interface/janela_juntar.py, janela_nova_retrospectiva.py e janela_retrospectiva.py, com as mesmas contas
# (videos_longos/juntar.py e videos_longos/compilacao.py). Os passos pesados (juntar, montar, gerar) rodam como
# processo separado pelo acoes.rodar_script e aparecem no "Rodando agora".
from pathlib import Path

from interface_web.acoes import Aviso, rodar_script, tarefas
from nucleo.comum import EXTENSOES_VIDEO, PASTA_SHORTS, ler_json, tempo_txt
from nucleo.progresso import texto_tempo

PASSO = 2.0  # segundos de cada clique no comeco/fim de um clipe da retrospectiva


# ====================================================================== juntar partes
_medidas = {}  # caminho -> info_video (medir uma parte chama o ffprobe: so uma vez)


def medir_partes(caminhos: list) -> dict:
    from videos_longos.juntar import info_video, nome_das_partes, ordem_natural, todas_iguais

    partes = [Path(c) for c in caminhos if Path(c).suffix.lower() in EXTENSOES_VIDEO and Path(c).is_file()]
    if not caminhos:
        partes = []
    linhas = []
    for p in partes:
        if str(p) not in _medidas:
            try:
                _medidas[str(p)] = info_video(p)
            except Exception:
                _medidas[str(p)] = None
        i = _medidas[str(p)]
        detalhe = (f"{texto_tempo(i['duracao'])} · {i.get('largura')}x{i.get('altura')} · {i.get('codec') or ''}"
                   if i else "não consegui medir")  # fmt: skip
        linhas.append({"caminho": str(p), "nome": p.name, "detalhe": detalhe})
    infos = [_medidas.get(str(p)) for p in partes]
    resumo, modo, lento = "Coloque pelo menos 2 vídeos.", "", False
    if len(partes) >= 2 and all(infos):
        resumo = f"{len(partes)} partes  ·  duração total {texto_tempo(sum(i['duracao'] for i in infos))}"
        if todas_iguais(infos):
            modo = ("Modo rápido: as partes foram gravadas do mesmo jeito, só emenda (sem perder qualidade, leva "
                    "poucos minutos).")  # fmt: skip
        else:
            modo, lento = ("As partes foram gravadas com configurações diferentes: vai RECODIFICAR no formato da "
                           "parte 1 (pode levar de 30 min a algumas horas)."), True  # fmt: skip
    ordem = sorted(partes, key=ordem_natural)
    return {"partes": linhas, "resumo": resumo, "modo": modo, "lento": lento,
            "ordem_sugerida": [str(p) for p in ordem], "nome": nome_das_partes(ordem) if ordem else ""}  # fmt: skip


def juntar(caminhos: list, nome: str, transcrever: bool):
    from videos_longos.juntar import nome_livre

    partes = [Path(c) for c in caminhos if Path(c).is_file()]
    if len(partes) < 2:
        raise Aviso("Coloque pelo menos 2 vídeos na lista.")
    saida = nome_livre(partes[0].parent, nome or "video_juntado")

    def transcrever_o_juntado():  # 1.19.1: na 1.19.0 a caixinha "transcrever e analisar" nao fazia nada aqui
        from interface_web.acoes import transcrever_videos

        return transcrever_videos([str(saida)], True)

    t = rodar_script("videos_longos.juntar", saida, *partes, depois=transcrever_o_juntado if transcrever else None)
    if transcrever:
        t.aviso_final = "Juntei. A transcrição e a análise começaram em seguida (veja em Rodando agora)."
    return t


# ====================================================================== retrospectiva: nova
def lives_para_retrospectiva() -> dict:
    from videos_longos import compilacao

    lives = compilacao.ordenar(compilacao.todas_as_lives())
    return {"lives": [{"nome": f["nome"], "ep": f["ep"], "serie": f["serie"], "data": f["data"],
                       "duracao": tempo_txt(f["duracao"]) if f["duracao"] else "",
                       "situacao": "pronta" if f["tem_melhores"] else (
                           "a preparar" if f["video_existe"] else "sem o vídeo no PC")} for f in lives],
            "series": compilacao.series_existentes(), "duracoes": list(compilacao.DURACOES_MIN)}  # fmt: skip


def nova_retrospectiva(nome: str, modo: str, serie: str, escolhidas: list, de: str, ate: str, minutos):
    from videos_longos import compilacao

    try:
        minutos = float(str(minutos).replace(",", "."))
    except (TypeError, ValueError):
        minutos = 0
    if not 1 <= minutos <= 600:
        raise Aviso("Escreva a duração em minutos (ex.: 40).")
    if modo == "serie":
        fontes = compilacao.da_serie(serie)
    elif modo == "periodo":
        fontes = compilacao.do_periodo(de, ate)
    else:
        todas = {f["nome"]: f for f in compilacao.todas_as_lives()}
        fontes = [todas[n] for n in escolhidas if n in todas]
    if not fontes:
        raise Aviso("Escolha pelo menos uma live.")
    fontes = [f for f in fontes if f["tem_melhores"] or f["video_existe"]]
    if not fontes:
        raise Aviso("Nenhuma destas lives tem os melhores momentos nem o vídeo no PC para preparar.")
    nome = (nome or "").strip() or (f"Retrospectiva {serie}" if modo == "serie" and serie else "Retrospectiva")
    pasta = compilacao.criar(nome, [f["pasta"] for f in fontes], minutos, modo, serie if modo == "serie" else "")
    return rodar_script("videos_longos.compilacao", pasta, "--preparar", projeto=pasta.name)


# ====================================================================== retrospectiva: revisar e gerar
def _pasta_retro(nome: str) -> Path:
    from videos_longos import compilacao

    pasta = PASTA_SHORTS / nome
    if not nome or "/" in nome or "\\" in nome or not compilacao.e_compilacao(pasta):
        raise Aviso("Retrospectiva não encontrada.")
    return pasta


def _ja_rodando(pasta: Path) -> bool:
    return any(t["situacao"] == "rodando" and t["projeto"] == pasta.name
               and t["modulo"] in ("videos_longos.compilacao", "videos_longos.gerar_compilacao") for t in tarefas())  # fmt: skip


def retrospectiva(nome: str) -> dict:
    from videos_longos import compilacao

    pasta = _pasta_retro(nome)
    dados = compilacao.ler(pasta) or {"clipes": [], "sobras": []}
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    clipes = dados.get("clipes") or []
    alvo = float(dados.get("alvo") or projeto.get("alvo") or 0)
    resumo = f"{len(clipes)} clipes de {len({c['projeto'] for c in clipes})} live(s)  ·  " \
             f"{texto_tempo(compilacao.duracao(clipes))}" + (f"  (pedido: {texto_tempo(alvo)})" if alvo else "")
    return {"nome": nome, "titulo_projeto": projeto.get("nome") or nome, "titulo": str(dados.get("titulo") or ""),
            "resumo": resumo, "rodando": _ja_rodando(pasta),
            "clipes": [{"rotulo": f"{compilacao.rotulo_ep(c.get('ep'))}  ·  nota {float(c.get('nota') or 0):g}  ·  "
                                  f"{tempo_txt(c['fim'] - c['inicio'])}", "titulo": c.get("titulo") or "",
                        "de": f"{tempo_txt(c['inicio'])} → {tempo_txt(c['fim'])} da live ({c['projeto']})",
                        "capitulo": c.get("capitulo") or "", "video": str(c.get("video") or ""),
                        "inicio": c["inicio"], "fim": c["fim"],
                        "existe": Path(str(c.get("video") or "")).is_file()} for c in clipes],
            "sobras": [f"{compilacao.rotulo_ep(m.get('ep'))} · nota {float(m.get('nota') or 0):g} · "
                       f"{tempo_txt(m['fim'] - m['inicio'])} · {m.get('titulo') or '(sem título)'}"
                       for m in (dados.get("sobras") or [])[:12]]}  # fmt: skip


def mudar_retrospectiva(nome: str, op: str, k: int, valor) -> dict:
    from videos_longos import compilacao

    pasta = _pasta_retro(nome)
    dados = compilacao.ler(pasta) or {"clipes": [], "sobras": []}
    clipes = dados.get("clipes") or []
    if op == "titulo":
        dados = {**dados, "titulo": str(valor or "").strip()}
    elif not 0 <= k < len(clipes):
        raise Aviso("Escolha um clipe.")
    elif op == "tirar":
        dados = compilacao.tirar(dados, k)
    elif op == "mover":
        dados = compilacao.mover(dados, k, int(valor))
    elif op == "ajustar":
        d_ini, d_fim = (float(x) for x in valor)
        try:
            dur = float((ler_json(PASTA_SHORTS / clipes[k]["projeto"] / "projeto.json", {}) or {}).get("duracao") or 0)
        except (TypeError, ValueError):
            dur = 0.0
        dados = compilacao.ajustar(dados, k, d_ini * PASSO, d_fim * PASSO, dur)
    elif op == "trocar":
        dados = compilacao.trocar_por_sobra(dados, k, int(valor))
    elif op == "capitulo":
        clipes = list(clipes)
        clipes[k] = {**clipes[k], "capitulo": str(valor or "").strip()[:100]}
        dados = {**dados, "clipes": clipes}
    else:
        raise Aviso("Essa mudança não existe.")
    compilacao.gravar(pasta, dados)
    return retrospectiva(nome)


def montar_de_novo(nome: str):
    pasta = _pasta_retro(nome)
    if _ja_rodando(pasta):
        raise Aviso("Esta retrospectiva já está sendo montada ou gerada (veja em Rodando agora).")
    return rodar_script("videos_longos.compilacao", pasta, "--preparar", projeto=nome)


def gerar_retrospectiva(nome: str):
    from videos_longos import compilacao

    pasta = _pasta_retro(nome)
    dados = compilacao.ler(pasta) or {}
    if not dados.get("clipes"):
        raise Aviso("A lista está vazia.")
    faltando = sorted({c["projeto"] for c in dados["clipes"] if not Path(str(c.get("video") or "")).exists()})
    if faltando:
        raise Aviso("Não achei o vídeo destas lives (foram movidas ou apagadas?): " + ", ".join(faltando[:6]))
    if _ja_rodando(pasta):
        raise Aviso("Esta retrospectiva já está sendo montada ou gerada (veja em Rodando agora).")
    return rodar_script("videos_longos.gerar_compilacao", pasta, projeto=nome)


def executar(acao: str, dados: dict) -> dict | None:
    p = str(dados.get("p") or "")
    if acao.startswith("serie_"):
        from interface_web import serie

        return serie.executar(acao, dados)
    if acao == "juntar_medir":
        return medir_partes(dados.get("partes") or [])
    if acao == "juntar":
        return {"tarefa": juntar(dados.get("partes") or [], str(dados.get("nome") or ""),
                                 bool(dados.get("transcrever"))).id}  # fmt: skip
    if acao == "retro_lives":
        return lives_para_retrospectiva()
    if acao == "retro_nova":
        return {"tarefa": nova_retrospectiva(str(dados.get("nome") or ""), str(dados.get("modo") or "lives"),
                                             str(dados.get("serie") or ""), dados.get("escolhidas") or [],
                                             str(dados.get("de") or ""), str(dados.get("ate") or ""),
                                             dados.get("minutos")).id}  # fmt: skip
    if acao == "retro_abrir":
        return {"retro": retrospectiva(p)}
    if acao == "retro_mudar":
        return {"retro": mudar_retrospectiva(p, str(dados.get("op") or ""), int(dados.get("k") or 0),
                                             dados.get("valor"))}  # fmt: skip
    if acao == "retro_montar":
        return {"tarefa": montar_de_novo(p).id}
    if acao == "retro_gerar":
        return {"tarefa": gerar_retrospectiva(p).id}
    return None
