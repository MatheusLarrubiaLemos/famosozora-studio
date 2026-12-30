# Etapas e numeros de cada projeto (1.13.0): o que a trilha de etapas e o cartao do projeto mostram nas abas
# Shorts e Videos longos. Tudo e calculado aqui, sem tela (da para testar), e cada arquivo lido fica guardado num
# cache pela data e tamanho: a lista e refeita a cada 4 s, mas so le de novo o arquivo que mudou.
#   Shorts:        Transcrito -> Cortes -> Shorts gerados -> Revisados -> Agendados
#   Videos longos: Transcrito -> Analisado -> Cortes revisados -> Episodio gerado -> Agendado
#   Live separada em varios episodios: ... -> Cortes revisados -> Episodios aprovados (2/4) -> Gerados (1/4)
#                                          -> Agendados (0/4)
#   Retrospectiva (compilacao de varias lives): Lista de clipes -> Video gerado -> Agendado
import threading
from pathlib import Path

from nucleo.comum import ler_json

ETAPAS_SHORTS = [("transcrito", "Transcrito"), ("cortes", "Cortes"), ("gerados", "Shorts gerados"),
                 ("revisados", "Revisados"), ("agendados", "Agendados")]  # fmt: skip
ETAPAS_LONGO = [("transcrito", "Transcrito"), ("analisado", "Analisado"), ("revisados", "Cortes revisados"),
                ("episodio", "Episódio gerado"), ("agendado", "Agendado")]  # fmt: skip
ETAPAS_RETROSPECTIVA = [("montada", "Lista de clipes"), ("gerada", "Vídeo gerado"), ("agendado", "Agendado")]
ETAPAS_SERIE = [("analisada", "Momentos marcados"), ("roteiro", "Roteiro"), ("gerada", "Vídeos gerados"),
                ("agendado", "Agendado")]  # fmt: skip
ETAPAS_LONGO_VARIOS = [("transcrito", "Transcrito"), ("analisado", "Analisado"), ("revisados", "Cortes revisados"),
                       ("aprovados", "Episódios aprovados"), ("gerados", "Gerados"),
                       ("agendados", "Agendados")]  # fmt: skip

# ------------------------------------------------------------------ cache dos arquivos
_CACHE: dict = {}
_TRAVA = threading.Lock()


def lido(arq: Path, funcao, padrao=None):
    """funcao(arq) guardada pela data e tamanho do arquivo: so roda de novo quando o arquivo muda.
    Arquivo que nao existe devolve o padrao."""
    try:
        st = Path(arq).stat()
    except OSError:
        return padrao
    chave = (str(arq), getattr(funcao, "__name__", ""))
    marca = (st.st_mtime_ns, st.st_size)
    with _TRAVA:
        guardado = _CACHE.get(chave)
        if guardado and guardado[0] == marca:
            return guardado[1]
    try:
        valor = funcao(Path(arq))
    except Exception:
        valor = padrao
    with _TRAVA:
        _CACHE[chave] = (marca, valor)
    return valor


def limpar_cache():
    with _TRAVA:
        _CACHE.clear()


# ------------------------------------------------------------------ Shorts
def _revisado(pasta: Path, n: int) -> bool:
    """O Short n foi mexido no editor (legenda editada ou edicao do Short)?"""
    return (pasta / "legendas" / f"{n:02d}_editada.json").exists() or (
        pasta / "edicao_shorts" / f"{n:02d}_edicao.json"
    ).exists()


def numeros_shorts(info: dict, fila_itens: list | None = None) -> dict:
    """{gerados, revisados, agendados, proximo_dia, n} dos Shorts deste projeto.
    Revisado = mexido no editor OU ja mandado para agendar (quem agenda ja conferiu).
    Agendado = ja tem horario no YouTube (agendado ou no ar) ou esta na fila de publicacao."""
    pasta = info["pasta"]
    pub = lido(pasta / "prontos" / "publicacao.json", ler_json, {}) or {}
    shorts = pub.get("shorts", []) if isinstance(pub, dict) else []
    na_fila = {}
    for it in fila_itens or []:
        if it.get("tipo") == "short" and it.get("projeto") == info["nome"] and it.get("status") != "erro":
            na_fila[Path(str(it.get("video", ""))).name] = it
    agendados, revisados, dias = 0, 0, []
    for s in shorts:
        item = na_fila.get(s.get("arquivo", ""))
        agendado = bool((s.get("postado") or {}).get("youtube")) or item is not None
        agendados += agendado
        revisados += agendado or _revisado(pasta, int(s.get("n") or 0))
        quando = s.get("agendado_para") or (item or {}).get("horario")
        if quando:
            dias.append(str(quando))
    from publicacao.horario import agora, em_brasilia

    futuros = []
    for d in dias:
        try:
            if em_brasilia(d) >= agora():
                futuros.append(em_brasilia(d))
        except Exception:
            continue
    gerados = info.get("n_shorts", 0)
    return {"n": len(shorts), "gerados": gerados, "revisados": min(revisados, gerados),
            "agendados": min(agendados, gerados), "proximo_dia": min(futuros) if futuros else None}  # fmt: skip


def etapas_shorts(info: dict, numeros: dict) -> list:
    """[(codigo, nome, feito)] da trilha dos Shorts."""
    n = info.get("n_shorts", 0)
    gerados = info.get("tem_cortes") and info.get("n_cortes", 0) > 0 and n >= info.get("n_cortes", 0)
    feito = {
        "transcrito": bool(info.get("transcrito")),
        "cortes": bool(info.get("tem_cortes") and info.get("n_cortes", 0) > 0),
        "gerados": bool(gerados and n > 0) or bool(info.get("limpo") and info.get("tem_cortes")),
        "revisados": n > 0 and numeros.get("revisados", 0) >= n,
        "agendados": n > 0 and numeros.get("agendados", 0) >= n,
    }
    return [(c, nome, feito[c]) for c, nome in ETAPAS_SHORTS]


# ------------------------------------------------------------------ video longo
def _resumo_edicao(arq: Path) -> dict:
    """O que o cartao do video longo mostra, tirado do edicao.json (lido uma vez por mudanca no arquivo)."""
    from autoedit import trechos as tr
    from editor.arquivos import protegidos_do_claude, saem_pelo_claude

    dados = ler_json(arq, {}) or {}
    lista = tr.normalizar(dados.get("trechos") or [])
    sugestoes = [t for t in lista if t["origem"] == "auto" and t["acao"] != "manter"]
    duracao = ler_json(arq.parent / "projeto.json", {}).get("duracao") or 0
    final = None
    mapa = None
    try:
        if duracao and (lista or dados.get("remover") or dados.get("cortes")):
            extras = saem_pelo_claude(dados)  # a geracao tira os dois: os cortes do Claude e os do editor
            final = tr.duracao_final(lista, float(duracao), protegidos_do_claude(dados), extras)
            res = tr.resolver(lista, float(duracao), protegidos_do_claude(dados))
            mapa = tr.MapaTempo(tr.com_cortes(res, extras))
    except Exception:
        final = None
    from videos_longos import episodios as eps
    from videos_longos.pedido_edicao import tem_edicao_do_claude

    episodios = []  # so quando a live foi separada em mais de um
    lista_eps = eps.normalizar(dados.get("episodios"), float(duracao or 0))
    if len(lista_eps) > 1:
        for ep in lista_eps:
            dur = (mapa.final(ep["fim"]) - mapa.final(ep["inicio"])) if mapa else ep["fim"] - ep["inicio"]
            episodios.append({**{c: ep[c] for c in ("id", "inicio", "fim", "titulo", "aprovado")}, "final": dur})
    return {"tem_trechos": bool(lista), "claude": bool(tem_edicao_do_claude(dados)), "sugestoes": len(sugestoes),
            "revisadas": sum(1 for t in sugestoes if t.get("revisado")), "final": final,
            "episodios": episodios}  # fmt: skip


def analisado(pasta: Path, resumo: dict | None = None) -> bool:
    """Mesma regra do editor: tem trechos, ou o som.json e o imagem.json da analise."""
    if (resumo or {}).get("tem_trechos"):
        return True
    return (pasta / "analise" / "som.json").exists() and (pasta / "analise" / "imagem.json").exists()


def _episodio_gerado_em(pasta: Path):
    ep = pasta / "episodio"
    if not ep.exists():
        return None
    arquivos = list(ep.glob("*.mp4")) + list(ep.glob("ep*/*.mp4"))  # ep1\, ep2\... quando a live foi dividida
    datas = [f.stat().st_mtime for f in arquivos if not f.name.startswith("_")]
    return max(datas) if datas else None


def _ids_na_fila(info: dict) -> set:
    """Os episodios (ou videos da serie) deste projeto que ja estao na fila de publicacao."""
    return {(i.get("episodio") or {}).get("id") for i in info.get("longos_na_fila") or []} - {None}


def numeros_longo(info: dict) -> dict:
    """{duracao, final, sugestoes, revisadas, outro, gerado_em, agendado_para, analisado} do video longo."""
    from videos_longos.outro import achar_outro

    pasta = info["pasta"]
    resumo = lido(pasta / "edicao.json", _resumo_edicao, {}) or {}
    publicado = info.get("projeto", {}).get("episodio_publicado") or {}
    episodios = [dict(e) for e in resumo.get("episodios") or []]
    if episodios:
        from videos_longos import episodios as eps

        try:
            gerados = eps.situacao_gerados(pasta, episodios)
        except Exception:
            gerados = [eps.FALTA] * len(episodios)
        from publicacao.rascunhos import publicados

        no_ar = set(publicados(info.get("projeto", {}), episodios)) | _ids_na_fila(info)
        for e, g in zip(episodios, gerados):
            e["gerado"], e["agendado"] = g, e["id"] in no_ar
    return {
        "episodios": episodios,  # [] = um episodio so (como sempre)
        "duracao": float(info.get("projeto", {}).get("duracao") or 0),
        "final": resumo.get("final"),
        "sugestoes": resumo.get("sugestoes", 0),
        "revisadas": resumo.get("revisadas", 0),
        "outro": achar_outro() is not None,
        "gerado_em": _episodio_gerado_em(pasta),
        "agendado_para": publicado.get("horario") if isinstance(publicado, dict) else None,
        "analisado": analisado(pasta, resumo),
        "quem_editou": {(True, True): "editor + Claude", (True, False): "editor", (False, True): "Claude"}.get(
            (bool(resumo.get("tem_trechos")), bool(resumo.get("claude"))), "-"),
    }


def etapas_longo(info: dict, numeros: dict) -> list:
    """[(codigo, nome, feito)] da trilha do video longo (com varios episodios, contados um a um)."""
    episodios = numeros.get("episodios") or []
    if len(episodios) > 1:
        n = len(episodios)
        aprovados, gerados, agendados = contagem_episodios(episodios)
        revisados = gerados > 0 or agendados > 0 or aprovados > 0 or (
            numeros.get("sugestoes", 0) > 0 and numeros.get("revisadas", 0) >= numeros["sugestoes"])  # fmt: skip
        feito = {"transcrito": bool(info.get("transcrito")), "analisado": bool(numeros.get("analisado")) or gerados > 0,
                 "revisados": revisados, "aprovados": aprovados >= n, "gerados": gerados >= n,
                 "agendados": agendados >= n}  # fmt: skip
        return [(c, nome, feito[c]) for c, nome in ETAPAS_LONGO_VARIOS]
    gerado = info.get("episodio") == "ok"
    agendado = bool(info.get("projeto", {}).get("episodio_publicado") or info.get("longos_na_fila"))
    revisados = gerado or agendado or (numeros.get("sugestoes", 0) > 0
                                       and numeros.get("revisadas", 0) >= numeros["sugestoes"])  # fmt: skip
    feito = {
        "transcrito": bool(info.get("transcrito")),
        "analisado": bool(numeros.get("analisado")) or gerado or agendado,
        "revisados": revisados,
        "episodio": gerado or agendado,
        "agendado": agendado,
    }
    return [(c, nome, feito[c]) for c, nome in ETAPAS_LONGO]


def contagem_episodios(episodios: list) -> tuple:
    """(aprovados, gerados, agendados) da lista de episodios do numeros_longo."""
    from videos_longos.episodios import GERADO

    return (sum(1 for e in episodios if e.get("aprovado")), sum(1 for e in episodios if e.get("gerado") == GERADO),
            sum(1 for e in episodios if e.get("agendado")))  # fmt: skip


def etapa_atual(etapas: list) -> str | None:
    """O codigo da primeira etapa que falta (None = tudo feito)."""
    return next((c for c, _, feito in etapas if not feito), None)


# ------------------------------------------------------------------ retrospectiva (compilacao)
def numeros_compilacao(info: dict) -> dict:
    """{clipes, duracao, alvo, fontes, gerado, gerado_atual, gerado_em, agendado_para} da retrospectiva.
    gerado_atual = o video gerado e o da lista de agora (a lista nao mudou depois de gerar)."""
    from videos_longos import compilacao

    pasta = info["pasta"]
    dados = lido(pasta / compilacao.ARQUIVO, ler_json, None)
    clipes = dados.get("clipes") if isinstance(dados, dict) and isinstance(dados.get("clipes"), list) else []
    ep = lido(pasta / "episodio" / "episodio.json", ler_json, {}) or {}
    gerado = bool(ep.get("compilacao")) and (pasta / "episodio" / str(ep.get("arquivo") or "_")).exists()
    projeto = info.get("projeto") or {}
    publicado = projeto.get("episodio_publicado") if isinstance(projeto.get("episodio_publicado"), dict) else {}
    return {"compilacao": True, "clipes": len(clipes), "duracao": compilacao.duracao(clipes),
            "alvo": float(projeto.get("alvo") or 0), "fontes": len(projeto.get("fontes") or []), "gerado": gerado,
            "gerado_atual": gerado and ep.get("assinatura") == compilacao.assinatura(dados),
            "gerado_em": _episodio_gerado_em(pasta) if gerado else None, "agendado_para": publicado.get("horario"),
            "titulo": str((dados or {}).get("titulo") or "")}  # fmt: skip


def etapas_compilacao(info: dict, numeros: dict) -> list:
    agendado = bool((info.get("projeto") or {}).get("episodio_publicado") or info.get("longos_na_fila"))
    feito = {"montada": numeros.get("clipes", 0) > 0 or agendado,
             "gerada": bool(numeros.get("gerado_atual")) or agendado, "agendado": agendado}  # fmt: skip
    return [(c, nome, feito[c]) for c, nome in ETAPAS_RETROSPECTIVA]


# ------------------------------------------------------------------ melhores momentos de serie (1.20.0)
def e_do_ano(info: dict) -> bool:
    """O projeto e a retrospectiva do ano (1.21.0: usa o motor da serie, com um bloco por jogo)?"""
    return info.get("tipo") == "melhores_serie" and (info.get("projeto") or {}).get("modo") == "retrospectiva"


def numeros_serie(info: dict) -> dict:
    """{serie, fontes, momentos, duracao, resumo, videos, gerado, gerado_atual, agendados, titulo} do projeto de serie.
    gerado_atual = os videos gerados sao os do roteiro de agora (a revisao nao mudou nada depois)."""
    from videos_longos import duas_duracoes, render_melhores, roteiro_melhores

    pasta, projeto = info["pasta"], info.get("projeto") or {}
    roteiro = lido(pasta / roteiro_melhores.ARQUIVO, roteiro_do_arquivo, None) or {}
    final = lido(pasta / render_melhores.ARQ_FINAL, ler_json, {}) or {}
    videos = [v for v in final.get("videos") or [] if Path(str(v.get("arquivo") or "_")).exists()]
    escolher = duas_duracoes.falta_escolher(videos)  # as duas duracoes prontas: o dono assiste e escolhe
    pub = projeto.get("episodios_publicados") if isinstance(projeto.get("episodios_publicados"), dict) else {}
    na_fila = _ids_na_fila(info)
    horarios = sorted(str(p.get("horario")) for p in pub.values() if isinstance(p, dict) and p.get("horario"))
    jogos = {str(f.get("jogo") or "").strip().lower() for f in projeto.get("fontes") or [] if isinstance(f, dict)}
    return {"serie": True, "fontes": len(projeto.get("fontes") or []), "momentos": len(roteiro.get("ordem") or []),
            "do_ano": str(projeto.get("ano") or "") if e_do_ano(info) else "", "jogos": len(jogos - {""}),
            "analisada": bool(roteiro), "duracao": roteiro.get("duracao_video") or 0,
            "resumo": (roteiro.get("duracao") or {}).get("texto") or "", "titulo": str(roteiro.get("titulo") or ""),
            "videos": [str(v.get("rotulo") or "") for v in videos], "gerado": bool(videos),
            "gerado_atual": bool(videos) and final.get("assinatura") == roteiro.get("assinatura_agora"),
            "escolher": escolher, "agendados": sum(1 for v in videos if v.get("id") in pub or v.get("id") in na_fila),
            "agendado_para": horarios[0] if horarios else None}  # fmt: skip


def roteiro_do_arquivo(arq: Path) -> dict | None:
    from videos_longos import render_melhores, roteiro_melhores

    dados = roteiro_melhores.guardado(Path(arq).parent)
    return {**dados, "assinatura_agora": render_melhores.assinatura_do_roteiro(dados)} if dados else None


def etapas_serie(numeros: dict) -> list:
    tudo = bool(numeros["videos"]) and numeros["agendados"] >= len(numeros["videos"])
    feito = {"analisada": numeros["analisada"], "roteiro": numeros["momentos"] > 0,
             "gerada": numeros["gerado_atual"] or tudo, "agendado": tudo}  # fmt: skip
    return [(c, nome, feito[c]) for c, nome in ETAPAS_SERIE]
