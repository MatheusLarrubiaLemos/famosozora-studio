# KIT DA SERIE (1.20.0, Fase 9; Parte C do plano): o que sai de cada serie, a partir do mesmo roteiro.json:
#   1. o video completo (ou Parte 1 / Parte 2, se passar de mm_teto_parte); para comparar, tambem a versao curta do
#      mesmo roteiro (videos_longos/duas_duracoes.py, 1.21.0);
#   2. o Top 10: os melhores em contagem regressiva, cada um com a cartela "#10 · titulo" (mesma identidade);
#   3. sugestoes de Shorts: os momentos marcados no roteiro ficam em analise\shorts_sugeridos.json do episodio deles.
#      O cortes.json nao muda: a sugestao so vira Short depois de passar pela mesma nota dos outros cortes
#      (shorts/avaliar.py) e de ganhar textos proprios, com o link do completo na descricao;
#   4. thumbs_sugeridas\: 3 quadros dos momentos de maior reacao.
# Quem renderiza e o render_melhores.py; quem publica e a fila de sempre (publicacao/).
from pathlib import Path

from nucleo.comum import gravar_json, ler_json, ler_tempo, nome_seguro
from videos_longos.roteiro_melhores import bloco_de, rotulo_de

TOP_MINIMO = 5  # com menos momentos que isso nao ha Top
TITULO_MAX = 100  # limite do YouTube
ORIGEM = "melhores_serie"
THUMBS = "thumbs_sugeridas"


def _por_id(roteiro: dict) -> dict:
    return {m["id"]: m for m in roteiro.get("candidatos") or []}


def lista_do_top(roteiro: dict, quantos: int = 10) -> list:
    """Os ids do Top, do 1o lugar para o ultimo. Quem saiu do roteiro na revisao sai daqui; a vaga vai para o de
    maior nota que sobrou."""
    por_id, ordem = _por_id(roteiro), list(roteiro.get("ordem") or [])
    posicoes = [t for t in roteiro.get("top10") or [] if isinstance(t, dict) and t.get("id") in ordem]
    ids = []
    for t in sorted(posicoes, key=lambda t: int(t.get("posicao") or 99)):
        if t["id"] not in ids:
            ids.append(t["id"])
    resto = sorted((i for i in ordem if i not in ids and i in por_id), key=lambda i: -por_id[i]["nota"])
    return (ids + resto)[:quantos]


def com_fim(titulo: str, fim: str) -> str:
    """O titulo com "(Parte 2)" ou "(versao curta)" no fim, dentro do limite do YouTube (quem encolhe e o titulo)."""
    return f"{titulo[: TITULO_MAX - len(fim) - 1].rstrip()} {fim}" if titulo and fim else titulo


def videos(roteiro: dict, conf: dict, serie: str, perfil: dict, comparar: bool = False) -> list:
    """Os videos do kit: [{"id", "rotulo", "titulo", "titulo_en", "descricao", "descricao_en", "roteiro",
    "cartelas" ({id: texto}, so no Top)}]. comparar = tambem a versao curta, para o dono escolher a duracao."""
    por_id = _por_id(roteiro)
    ordem = [i for i in roteiro.get("ordem") or [] if i in por_id]
    textos = {k: str(roteiro.get(k) or "") for k in ("titulo", "titulo_en", "descricao", "descricao_en")}
    partes = [p for p in roteiro.get("partes") or [] if isinstance(p, dict)]
    grupos = []
    if len(partes) > 1:
        for p in partes:
            ids = [i for i in ordem if int(p.get("de_ep", 0)) <= por_id[i]["ep"] <= int(p.get("ate_ep", 0))]
            if ids:
                grupos.append(ids)
        if sum(map(len, grupos)) != len(ordem):  # partes que nao cobrem o roteiro: um video so
            grupos = []
    out = []
    for k, ids in enumerate(grupos if len(grupos) > 1 else [ordem], 1):
        varias = len(grupos) > 1
        usados = {bloco_de(por_id[i]) for i in ids}
        r = {**roteiro, "ordem": ids, "blocos": [b for b in roteiro.get("blocos") or [] if b.get("ep") in usados]}
        out.append({"id": f"completo_{k}" if varias else "completo", "rotulo": f"Parte {k}" if varias else "Completo",
                    **textos, "titulo": com_fim(textos["titulo"], f"(Parte {k})" if varias else ""),
                    "titulo_en": com_fim(textos["titulo_en"], f"(Part {k})" if varias else ""), "roteiro": r,
                    "cartelas": None})  # fmt: skip
    if comparar:
        from videos_longos import duas_duracoes

        curta = duas_duracoes.video_da_curta(roteiro, conf)
        out += [curta] if curta else []
    top = lista_do_top(roteiro) if conf.get("top10") else []
    if len(top) >= TOP_MINIMO:
        n = len(top)
        contagem = list(reversed(top))  # do ultimo lugar para o 1o
        cartelas = {i: f"#{n - k} · {por_id[i].get('titulo') or rotulo_de(por_id[i])}"
                    for k, i in enumerate(contagem)}  # fmt: skip
        r = {**roteiro, "ordem": contagem, "blocos": [], "musica": [], "climax": [top[0]], "agradecimento": ""}
        out.append({"id": "top10", "rotulo": f"Top {n}", **_textos_do_top(n, roteiro, serie, perfil), "roteiro": r,
                    "cartelas": cartelas})  # fmt: skip
    return out


def _textos_do_top(n: int, roteiro: dict, serie: str, perfil: dict) -> dict:
    """Titulo e descricao do Top 10: da serie, ou do ano (retrospectiva)."""
    ano = str(roteiro.get("ano") or "")
    if ano:
        return {"titulo": f"TOP {n}: OS MELHORES MOMENTOS DE {ano}", "titulo_en": f"TOP {n}: BEST MOMENTS OF {ano}",
                "descricao": f"Os {n} melhores momentos de {ano} no canal, em contagem regressiva.",
                "descricao_en": f"The {n} best moments of {ano} on the channel, counting down."}  # fmt: skip
    jogo = str(perfil.get("jogo") or serie).strip().upper()
    return {"titulo": f"TOP {n} {jogo}: OS MELHORES MOMENTOS DA SÉRIE",
            "titulo_en": f"TOP {n} {jogo}: BEST MOMENTS OF THE SERIES",
            "descricao": f"Os {n} melhores momentos da série {serie}, em contagem regressiva.",
            "descricao_en": f"The {n} best moments of the {serie} series, counting down."}  # fmt: skip


# --------------------------------------------------------------------------- Shorts


def trecho_do_short(m: dict, maximo: float, palavras: list) -> tuple:
    """O pedaco do momento que cabe num Short: o pico com o que veio antes, nas fronteiras de palavra."""
    from autoedit import bordas

    a, b, pico = float(m["inicio"]), float(m["fim"]), float(m.get("pico", m["inicio"]))
    if b - a <= maximo:
        return a, b
    b = min(b, max(pico + 6, a + maximo))
    a = max(a, b - maximo + 1)
    if palavras:
        p = bordas.Pausas(palavras)
        x, y = bordas.ajustar(a, b, p)
        x, y = max(x, float(m["inicio"])), min(y, float(m["fim"]))
        if y - x <= maximo and x <= pico <= y:
            return x, y
    return a, b


def sugerir_shorts(pasta: Path, roteiro: dict, fontes: dict, cfg: dict) -> tuple:
    """Guarda os momentos de "shorts" como sugestoes no projeto de cada episodio (analise\\shorts_sugeridos.json), com o
    que a serie ja sabe de cada um. Nao mexe no cortes.json: quem decide se vira Short e a nota. Momento que ja e corte
    (ou ja foi sugerido) nao repete. (quantas entraram, [projetos])."""
    from nucleo import pedido
    from shorts import cortes as ct
    from shorts import duracao as tamanho
    from videos_longos.pedido_edicao import carregar_palavras

    if (pedido.valendo(pasta) or {}).get("shorts") is False:
        return 0, []  # o dono respondeu que nao quer Shorts deste video
    por_id, novas, projetos = _por_id(roteiro), 0, []
    maximo = float(tamanho.limites_do_corte(cfg)[0])
    for ep in sorted({por_id[s["id"]]["ep"] for s in roteiro.get("shorts") or [] if s.get("id") in por_id}):
        if ep not in fontes:
            continue
        proj = Path(fontes[ep]["pasta"])
        guardadas = ct.ler_sugeridos(proj)
        antes, usados = len(guardadas), []
        for c in [*((ct.ler_cortes(proj) or {}).get("cortes") or []), *guardadas]:
            try:
                usados.append((ler_tempo(c["inicio"]), ler_tempo(c["fim"])))
            except (KeyError, TypeError, ValueError):
                continue
        palavras = carregar_palavras(proj)
        for s in roteiro["shorts"]:
            m = por_id.get(s.get("id"))
            if not m or m["ep"] != ep:
                continue
            a, b = trecho_do_short(m, maximo, palavras)
            if any(ct.mesmo_trecho(a, b, x, y) for x, y in usados):
                continue  # ja tem um corte (ou uma sugestao) desse momento
            guardadas.append({"id": str(m["id"]), "inicio": round(a, 2), "fim": round(b, 2),
                              "pico": round(float(m.get("pico") or a), 2), "titulo": str(m.get("titulo") or "")[:100],
                              "clima": m.get("clima") or "", "por_que": m.get("por_que") or "", "nota": m["nota"],
                              "origem": ORIGEM, "video_relacionado": Path(pasta).name, "situacao": ""})  # fmt: skip
            usados.append((a, b))
        if len(guardadas) > antes:
            (proj / "analise").mkdir(parents=True, exist_ok=True)
            gravar_json(proj / "analise" / ct.ARQ_SUGERIDOS, {"versao": 1, "sugestoes": guardadas})
            novas += len(guardadas) - antes
            projetos.append(proj.name)
    return novas, projetos


def link_do_completo(projeto_da_serie: str, ep: int | None = None) -> str:
    """O link do video completo da serie no YouTube (ou da parte em que o episodio esta), se ja foi publicado."""
    from nucleo.comum import PASTA_SHORTS

    pasta = PASTA_SHORTS / projeto_da_serie
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    pub = projeto.get("episodios_publicados") or {}
    for v in (ler_json(pasta / "melhores.json", {}) or {}).get("videos") or []:
        if str(v.get("id")).startswith("completo") and (ep is None or ep in (v.get("eps") or [])):
            link = (pub.get(v["id"]) or {}).get("link")
            if link:
                return link
    return str(projeto.get("link_video_completo") or "")


# --------------------------------------------------------------------------- thumbs


def thumbs(pasta: Path, roteiro: dict, fontes: dict, titulo: str) -> list:
    """3 quadros 1280x720 em thumbs_sugeridas\\ (os momentos pedidos no roteiro; faltando, os de maior nota)."""
    from nucleo.miniatura import tirar_quadro

    por_id = _por_id(roteiro)
    pedidos = [t for t in roteiro.get("thumbs") or [] if isinstance(t, dict) and t.get("id") in por_id]
    ja = {t["id"] for t in pedidos}
    extras = sorted((i for i in roteiro.get("ordem") or [] if i in por_id and i not in ja),
                    key=lambda i: (not por_id[i].get("reacao_forte"), -por_id[i]["nota"]))  # fmt: skip
    destino, out = Path(pasta) / THUMBS, []
    for k, t in enumerate((pedidos + [{"id": i} for i in extras])[:3], 1):
        m = por_id[t["id"]]
        if m["ep"] not in fontes:
            continue
        rel = float(m.get("pico", m["inicio"])) - m["inicio"]
        try:
            rel = float(ler_tempo(t["tempo"])) if t.get("tempo") not in (None, "") else rel
        except (TypeError, ValueError):
            pass
        s = min(float(m["fim"]), m["inicio"] + max(0.0, rel))
        arq = destino / f"{nome_seguro(titulo, 80)} - {k}.png"
        if tirar_quadro(Path(fontes[m["ep"]]["video"]), arq, s, 1280, 720):
            out.append({"arquivo": str(arq), "id": m["id"], "ideia": str(t.get("ideia") or m.get("titulo") or "")})
    return out
