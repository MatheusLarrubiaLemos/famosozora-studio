# O QUE PASSA EM CADA PEDACO DE UM VIDEO PUBLICADO: e o que liga a curva de retencao aos cortes do projeto.
# Cada parte: {"de", "ate" (segundos do video publicado), "nome", "papel", "trecho": [inicio, fim] na gravacao ou None}
#   - Short: gancho, preparacao, a piada e a reacao, e o final (edicao_shorts\NN_sugestao.json e cortes.json);
#   - episodio da live: os blocos que o Claude leu (analise\fala.json) no mapa do video pronto (episodio.json);
#   - serie e retrospectiva: os momentos (melhores.json);
#   - qualquer outro (live, video antigo, projeto apagado): os capitulos escritos na descricao.
# O projeto pode ter mudado depois de publicado: se a duracao nao bate com a do YouTube, vale so a descricao.
import re
from bisect import bisect_right
from pathlib import Path

from nucleo.comum import ler_json, ler_tempo

DIFERENCA = 2.0  # o YouTube arredonda a duracao para segundos inteiros
SO_ACELERA_COM = 50.0  # so Short perto do tamanho maximo sai acelerado
GRUDAR = 1.5  # pedacos do mesmo assunto com ate isso entre eles viram um so
PAPEIS = {"preparacao": "preparação", "progresso": "jogando", "desfecho": "resultado", "contexto": "explicação",
          "conversa": "conversa", "tempo_morto": "tempo parado"}  # fmt: skip
_LINHA_CAPITULO = re.compile(r"^\W{0,3}((?:\d{1,2}:)?\d{1,2}:\d{2})\W{1,5}(\S.*)$")


def projetos(ctx=None) -> dict:
    """{codigo no YouTube: {"tipo": "short"|"longo", "projeto", "id", "n", "arquivo" (do Short)}} do que saiu do Studio."""
    from publicacao.relacionado import Contexto, codigo_do_video

    ctx = ctx or Contexto()
    out = {
        c: {"tipo": "longo", "projeto": v.get("projeto") or "", "id": v.get("id") or "", "n": None}
        for c, v in ctx.longos.items()
    }
    for s in ctx.shorts_no_youtube():
        if codigo := codigo_do_video(s["link"]):
            out[codigo] = {"tipo": "short", "projeto": s["projeto"], "id": "", "n": s["n"], "arquivo": s["arquivo"]}
    for i in ctx.itens:  # como o Short era quando foi publicado (ele pode ter sido refeito com outro corte)
        codigo = codigo_do_video(i.get("link") or "")
        if codigo in out and i.get("partes"):
            out[codigo]["partes"] = i["partes"]
    return out


def da_descricao(texto: str, duracao: float) -> list:
    """Os capitulos escritos na descricao ("12:30 A queda da ponte")."""
    achados = []
    for linha in str(texto or "").splitlines():
        if m := _LINHA_CAPITULO.match(linha.strip()):
            t = float(ler_tempo(m[1]))
            if t < duracao and (not achados or t > achados[-1][0]):
                achados.append((t, m[2].strip()))
    if len(achados) < 2:  # um horario solto no texto nao e capitulo
        return []
    fins = [t for t, _ in achados[1:]] + [duracao]
    return [{"de": t, "ate": f, "nome": n, "papel": "", "trecho": None} for (t, n), f in zip(achados, fins)]


# ------------------------------------------------------------------ Short
def do_short(pasta: Path, n: int, duracao: float) -> list:
    from shorts import edicao
    from shorts.cortes import ler_cortes

    c = (ler_json(edicao.arq_sugestao(pasta, n), {}) or {}).get("corte") or {}
    try:
        corte = (ler_cortes(pasta, gravar_migracao=False) or {})["cortes"][int(n) - 1]
        ini, fim, gancho, total = (float(c[k]) for k in ("inicio", "fim", "inicio_no_short", "total"))
    except (KeyError, IndexError, TypeError, ValueError):
        return []
    acelerado = 1.0
    if (
        duracao >= SO_ACELERA_COM and DIFERENCA < total - duracao <= duracao * 0.27
    ):  # nao cabia no maximo: foi acelerado
        acelerado = total / duracao
    elif abs(total - duracao) > DIFERENCA:
        return []  # nao e mais este Short
    internos = [(float(a), float(b)) for a, b in c.get("internos") or []]

    def no_video(t: float) -> float:
        saiu = sum(min(t - ini, b) - a for a, b in internos if t - ini > a)
        parou = sum(float(d) for a, d in c.get("congela") or [] if t - ini > float(a))
        return min(duracao, (gancho + t - ini - saiu + parou) / acelerado)

    partes = [("gancho", "gancho", 0.0, gancho / acelerado, None)] if gancho > 0.2 else []
    try:
        virada = min(max(float(ler_tempo(corte["virada"])), ini), fim)
        partes += [("a preparação", "preparacao", no_video(ini), no_video(virada), [ini, virada]),
                   ("a piada e a reação", "desfecho", no_video(virada), no_video(fim), [virada, fim])]  # fmt: skip
    except (KeyError, TypeError, ValueError):  # corte antigo, sem o segundo da piada
        partes.append(("o corte", "progresso", no_video(ini), no_video(fim), [ini, fim]))
    partes.append(("o final", "final", no_video(fim), duracao, None))
    return [{"de": round(a, 2), "ate": round(b, 2), "nome": nome, "papel": papel, "trecho": trecho}
            for nome, papel, a, b, trecho in partes if b - a > 0.2]  # fmt: skip


def ao_publicar(item: dict) -> list:
    """As partes do Short que esta indo para a fila, para guardar com ele. Nunca da erro ([] = nao sei)."""
    from nucleo.comum import PASTA_SHORTS
    from publicacao import medir_video

    try:
        pasta, n = PASTA_SHORTS / item["projeto"], int(item["n"])
        from shorts import edicao

        dura = (medir_video.guardado(item["video"]).get("medida") or {}).get("duracao")
        dura = dura or (ler_json(edicao.arq_sugestao(pasta, n), {}) or {})["corte"]["total"]
        return do_short(pasta, n, float(dura))
    except (KeyError, TypeError, ValueError, OSError):
        return []


# ------------------------------------------------------------------ episodio da live
def _assuntos(mapa: list, blocos: list) -> list:
    """Os blocos da leitura do Claude no tempo do video pronto. mapa = [[no video, dura, na live, velocidade]]."""
    inicios, out = [b["inicio"] for b in blocos], []
    for no_video, dura, na_live, vel in mapa:
        t, acaba = na_live, na_live + dura * vel
        while t < acaba - 0.01:
            k = bisect_right(inicios, t) - 1
            b = blocos[k] if k >= 0 and t < blocos[k]["fim"] else None
            ate = min(acaba, b["fim"] if b else acaba, inicios[k + 1] if k + 1 < len(inicios) else acaba)
            ate = max(ate, t + 0.02)
            de_v, ate_v = no_video + (t - na_live) / vel, no_video + (ate - na_live) / vel
            if out and out[-1]["_b"] is b and de_v - out[-1]["ate"] <= GRUDAR:
                out[-1]["ate"], out[-1]["trecho"][1] = ate_v, ate
            else:
                out.append({"de": de_v, "ate": ate_v, "nome": str((b or {}).get("resumo") or ""),
                            "papel": str((b or {}).get("papel") or ""), "trecho": [t, ate], "_b": b})  # fmt: skip
            t = ate
    return [{**{k: v for k, v in p.items() if k != "_b"}, "de": round(p["de"], 2), "ate": round(p["ate"], 2),
             "trecho": [round(x, 2) for x in p["trecho"]]} for p in out]  # fmt: skip


def do_episodio(pasta: Path, ident: str, duracao: float) -> list:
    from autoedit import papeis

    raiz = Path(pasta) / "episodio"
    for arq in [raiz / "episodio.json", *sorted(raiz.glob("ep*/episodio.json"))]:
        info = ler_json(arq, None)
        if not isinstance(info, dict) or not _duracao_bate(info, duracao):
            continue
        if ident and info.get("id") not in (None, ident):
            continue
        blocos = sorted(
            (b for b in papeis.ler(pasta)["blocos"] if b.get("fim", 0) > b.get("inicio", 0)), key=lambda b: b["inicio"]
        )
        if info.get("mapa") and blocos:
            return _assuntos(info["mapa"], blocos)
        caps = [(float(c["inicio"]), str(c["titulo"])) for c in info.get("capitulos") or []]
        fins = [t for t, _ in caps[1:]] + [duracao]
        return [{"de": t, "ate": f, "nome": n, "papel": "", "trecho": None} for (t, n), f in zip(caps, fins)]
    return []


# ------------------------------------------------------------------ serie e retrospectiva
def da_serie(pasta: Path, ident: str, duracao: float) -> list:
    dados = ler_json(Path(pasta) / "melhores.json", {}) or {}
    antigos = {m.get("id"): m for m in (ler_json(Path(pasta) / "roteiro.json", {}) or {}).get("candidatos") or []}
    for v in dados.get("videos") or []:
        if ident and v.get("id") != ident or not _duracao_bate(v, duracao):
            continue
        out = []
        for m in v.get("momentos") or []:
            sabe = m if m.get("titulo") else antigos.get(m.get("id")) or {}  # feito antes da 1.24.0: pelo roteiro
            out.append({"de": m["inicio_video"], "ate": m["fim_video"], "nome": str(sabe.get("titulo") or ""),
                        "papel": str(sabe.get("tipo") or ""), "momento": m.get("id"),
                        "trecho": m.get("trecho") or [sabe.get("inicio"), sabe.get("fim")]})  # fmt: skip
        return out
    return []


def _duracao_bate(info: dict, duracao: float) -> bool:
    return abs(float(info.get("duracao") or 0) - duracao) <= DIFERENCA


def no_pc(video: dict, onde: dict | None) -> str:
    """O arquivo deste video publicado, se ainda esta no PC (para assistir ao trecho da queda), ou ""."""
    from nucleo.comum import PASTA_SHORTS

    if not onde or not onde.get("projeto"):
        return ""
    pasta, duracao, achados = PASTA_SHORTS / onde["projeto"], float(video.get("duracao") or 0), []
    if onde["tipo"] == "short":
        achados = [pasta / "prontos" / onde["arquivo"]] if onde.get("arquivo") else []
    else:
        for arq in [pasta / "episodio" / "episodio.json", *sorted((pasta / "episodio").glob("ep*/episodio.json"))]:
            info = ler_json(arq, None)
            if not isinstance(info, dict) or onde.get("id") and info.get("id") not in (None, onde["id"]):
                continue
            if info.get("arquivo") and _duracao_bate(info, duracao):
                achados.append(arq.parent / str(info["arquivo"]))
        for v in (ler_json(pasta / "melhores.json", {}) or {}).get("videos") or []:
            if not isinstance(v, dict) or onde.get("id") and v.get("id") != onde["id"]:
                continue
            if v.get("arquivo") and _duracao_bate(v, duracao):
                achados.append(Path(str(v["arquivo"])))
    return next((str(a) for a in achados if a.is_file()), "")


def do_video(video: dict, onde: dict | None) -> list:
    """As partes de um video da lista do canal (videos.json). onde = o que projetos() diz dele. Nunca da erro."""
    from nucleo.comum import PASTA_SHORTS

    duracao, partes = float(video.get("duracao") or 0), []
    pasta = PASTA_SHORTS / onde["projeto"] if onde and onde.get("projeto") else None
    guardadas = (onde or {}).get("partes")
    if guardadas and abs(guardadas[-1]["ate"] - duracao) <= DIFERENCA:
        return guardadas
    if pasta and pasta.is_dir():
        try:
            if onde["tipo"] == "short":
                partes = do_short(pasta, onde["n"], duracao)
            else:
                e_serie = (pasta / "melhores.json").exists()
                partes = (da_serie if e_serie else do_episodio)(pasta, onde["id"], duracao)
        except (KeyError, TypeError, ValueError, AttributeError):  # arquivo de outra versao: vale a descricao
            partes = []
    return partes or da_descricao(video.get("descricao"), duracao)


def ligar(achados: list, partes: list) -> list:
    """Cada queda ou pico com a parte que mais ocupa aquele pedaco ("parte": {...} ou None)."""
    inicios, out = [p["de"] for p in partes], []
    for a in achados:
        k, melhor, tanto = max(0, bisect_right(inicios, a["de"]) - 1), None, 0.0
        while k < len(partes) and partes[k]["de"] < a["ate"]:
            junto = min(a["ate"], partes[k]["ate"]) - max(a["de"], partes[k]["de"])
            if junto > tanto:
                melhor, tanto = partes[k], junto
            k += 1
        out.append({**a, "parte": melhor})
    return out
