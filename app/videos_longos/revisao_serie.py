# REVISAO DOS MELHORES MOMENTOS DE SERIE (1.20.0, Fase 10): as mudancas que a tela faz no roteiro.json (tirar, por,
# trocar, mover, ajustar as bordas, efeitos, cartela, titulo) e o CHECKLIST antes de gerar (manual B2 a B7).
# Aqui so contas: nada de tela nem de ffmpeg. A tela e a interface_web/serie.py + web/serie.js.
from bisect import bisect_left
from pathlib import Path

from autoedit import zonas as zn
from nucleo.comum import carregar_config, gravar_json, ler_json, tempo_txt
from videos_longos import roteiro_melhores as rm

DESFAZER_MAX = 30
MUDAM = ("candidatos", "ordem", "blocos", "climax", "efeitos", "musica", "top10", "thumbs", "shorts", "titulo",
         "motivos", "capitulos", "linha_do_tempo", "duracao_video")  # fmt: skip


def contexto(pasta: Path) -> dict:
    """Projeto, perfil, episodios (zonas e palavras) e os numeros do config: o que a revisao e o checklist usam."""
    from videos_longos import perfil_serie
    from videos_longos.pedido_edicao import carregar_palavras
    from videos_longos.serie_melhores import fontes

    pasta = Path(pasta)
    cfg = carregar_config()
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    perfil = perfil_serie.carregar(str(projeto.get("perfil") or projeto.get("serie") or ""))
    if projeto.get("top10") is not None:
        perfil = {**perfil, "top10": bool(projeto["top10"])}
    eps = {f["ep"]: {**f, "zonas": zn.guardadas(f["pasta"]), "palavras": sorted(carregar_palavras(f["pasta"]))}
           for f in fontes(pasta)}  # fmt: skip
    return {"pasta": pasta, "cfg": cfg, "projeto": projeto, "perfil": perfil, "eps": eps,
            "conf": rm.config_roteiro(cfg, perfil), "serie": str(projeto.get("serie") or pasta.name)}  # fmt: skip


# --------------------------------------------------------------------------- arrumar o que depende da ordem


def refazer(rot: dict, conf: dict) -> dict:
    """Depois de uma mudanca: blocos, cartelas, Top 10, efeitos, musica e capitulos combinam com a ordem de agora."""
    from videos_longos.kit_serie import lista_do_top

    por_id = {m["id"]: m for m in rot["candidatos"]}
    ordem = [i for i in rot["ordem"] if i in por_id]
    na_ordem, velhos = set(ordem), {b.get("ep"): b for b in rot.get("blocos") or []}
    blocos = []
    for ep, ids in rm.blocos_da_ordem(ordem, por_id):
        b = velhos.get(ep) or {}
        blocos.append({"capitulo": "", "capitulo_en": "", **b, "ep": ep, "abre_com": ids[0],
                       "cartela": b.get("cartela") or f"EP {ep}",
                       "clima_musica": b.get("clima_musica") or por_id[ids[0]].get("clima") or "engracado"})  # fmt: skip
    eps = {b["ep"] for b in blocos}

    def vale(m):
        alvo = str(m.get("id_ou_cartela") or "")
        return alvo in na_ordem or (alvo.startswith("cartela:") and alvo[8:].isdigit() and int(alvo[8:]) in eps)

    linha = rm.linha_do_tempo(ordem, por_id, conf)
    novo = {**rot, "ordem": ordem, "blocos": blocos, "climax": [i for i in rot.get("climax") or [] if i in na_ordem],
            "efeitos": [e for e in rot.get("efeitos") or [] if e.get("id") in na_ordem],
            "musica": [m for m in rot.get("musica") or [] if vale(m)],
            "thumbs": [t for t in rot.get("thumbs") or [] if t.get("id") in na_ordem],
            "shorts": [s for s in rot.get("shorts") or [] if s.get("id") in na_ordem], "linha_do_tempo": linha,
            "duracao_video": round(linha[-1]["fim_video"], 1) if linha else 0.0,
            "capitulos": rm.capitulos(linha, blocos, [b.get("capitulo") for b in blocos], conf["cartela"])}  # fmt: skip
    novo["top10"] = [{"posicao": k, "id": i} for k, i in enumerate(lista_do_top(novo), 1)] if conf["top10"] else []
    return novo


def _lugar(ordem: list, por_id: dict, novo: str) -> int:
    """Onde um momento entra: no bloco do episodio dele, em ordem de tempo (sem passar na frente de quem abre)."""
    m = por_id[novo]
    doep = [k for k, i in enumerate(ordem) if por_id[i]["ep"] == m["ep"]]
    if doep:
        for k in doep[1:]:
            if por_id[ordem[k]]["inicio"] > m["inicio"]:
                return k
        return doep[-1] + 1
    return next((k for k, i in enumerate(ordem) if por_id[i]["ep"] > m["ep"]), len(ordem))


def na_palavra(t: float, sentido: float, palavras: list) -> float:
    """Se t caiu no meio de uma palavra, vai para a ponta dela no sentido em que o dono mexeu."""
    p = _palavra_em(t, palavras)
    if not p:
        return t
    return p[1] + 0.03 if sentido > 0 else max(0.0, p[0] - 0.03)


def _palavra_em(t: float, palavras: list):
    k = bisect_left(palavras, (t, 0.0))
    for i, f, *_ in palavras[max(0, k - 3) : k + 1]:
        if i + 0.02 < t < f - 0.02:
            return i, f
    return None


def mudar(rot: dict, op: str, c: dict, ident: str = "", valor=None) -> dict:
    """Uma mudanca da tela. Devolve o roteiro novo (o antigo nao muda). ValueError com a explicacao se nao der."""
    por_id = {m["id"]: m for m in rot["candidatos"]}
    ordem = list(rot["ordem"])
    if op == "titulo":
        texto = str(valor or "").strip()[:100]
        if not texto:
            raise ValueError("O título não pode ficar vazio.")
        return {**rot, "titulo": texto, "revisado": True}
    if op in ("cartela", "clima"):  # ident = o numero do episodio
        ep = int(ident)
        campo = "cartela" if op == "cartela" else "clima_musica"
        texto = str(valor or "").strip()[:80]
        if not texto:
            raise ValueError("A cartela não pode ficar vazia.")
        mais = {"capitulo": texto} if op == "cartela" else {}
        novo = {**rot, "blocos": [{**b, campo: texto, **mais} if b.get("ep") == ep else b for b in rot["blocos"]]}
        if op == "clima":
            novo["musica"] = [{**m, "clima": texto} if m.get("id_ou_cartela") == f"cartela:{ep}" else m
                              for m in rot.get("musica") or []]  # fmt: skip
        return {**refazer(novo, c["conf"]), "revisado": True}
    if ident not in por_id:
        raise ValueError("Esse momento não existe mais.")
    novo = dict(rot)
    if op in ("tirar", "trocar"):
        if ident not in ordem:
            raise ValueError("Esse momento já está fora do vídeo.")
        if op == "tirar" and len(ordem) == 1:
            raise ValueError("O vídeo precisa de pelo menos um momento.")
        k = ordem.index(ident)
        if op == "trocar":
            if valor not in por_id or valor in ordem:
                raise ValueError("Escolha um dos momentos de reserva.")
            ordem[k : k + 1] = []
            ordem.insert(k if por_id[valor]["ep"] == por_id[ident]["ep"] else _lugar(ordem, por_id, valor), valor)
        else:
            ordem.pop(k)
            if str(valor or "").strip():
                novo["motivos"] = {**(rot.get("motivos") or {}), ident: str(valor).strip()[:160]}
    elif op == "por":
        if ident in ordem:
            raise ValueError("Esse momento já está no vídeo.")
        ordem.insert(_lugar(ordem, por_id, ident), ident)
    elif op == "mover":
        k = ordem.index(ident)
        ordem.pop(k)
        ordem.insert(max(0, min(len(ordem), int(valor))), ident)
    elif op == "ajustar":
        m, ep = por_id[ident], c["eps"].get(por_id[ident]["ep"]) or {}
        da, db = (float(x) for x in valor)
        fim_util = float(ep.get("fim_util") or ep.get("duracao") or m["fim"] + abs(db))
        a = na_palavra(max(0.0, m["inicio"] + da), da, ep.get("palavras") or []) if da else m["inicio"]
        b = na_palavra(min(fim_util, m["fim"] + db), db, ep.get("palavras") or []) if db else m["fim"]
        b = min(b, fim_util)
        if b - a < 3:
            raise ValueError("O momento ficaria com menos de 3 segundos.")
        pico = min(max(float(m.get("pico", a)), a), b)
        novo["candidatos"] = [{**x, "inicio": round(a, 3), "fim": round(b, 3), "pico": pico} if x["id"] == ident else x
                              for x in rot["candidatos"]]  # fmt: skip
    elif op == "efeito":  # liga e desliga
        if valor not in rm.EFEITOS:
            raise ValueError("Esse efeito não existe.")
        m = por_id[ident]
        resto = [e for e in rot.get("efeitos") or [] if not (e.get("id") == ident and e.get("tipo") == valor)]
        if len(resto) == len(rot.get("efeitos") or []):
            resto.append(
                {"id": ident, "tipo": valor, "tempo": round(float(m.get("pico", m["inicio"])) - m["inicio"], 1)}
            )
            if valor == "lento" and ident not in (rot.get("climax") or []):  # camera lenta so vale no climax
                novo["climax"] = [*(rot.get("climax") or []), ident]
        novo["efeitos"] = resto
    elif op == "short":
        lista = rot.get("shorts") or []
        tem = any(s.get("id") == ident for s in lista)
        novo["shorts"] = [s for s in lista if s.get("id") != ident] if tem else [*lista, {"id": ident}]
    else:
        raise ValueError("Essa mudança não existe.")
    novo["ordem"] = ordem
    return {**refazer(novo, c["conf"]), "revisado": True}


def gravar(pasta: Path, antes: dict, novo: dict):
    """Grava o roteiro novo e guarda o de antes para o Desfazer (so o que muda)."""
    pilha = (antes.get("desfazer") or [])[-(DESFAZER_MAX - 1) :]
    novo = {**novo, "desfazer": [*pilha, {k: antes.get(k) for k in MUDAM if antes.get(k) != novo.get(k)}]}
    gravar_json(Path(pasta) / rm.ARQUIVO, novo)
    return novo


def desfazer(pasta: Path, rot: dict) -> dict:
    pilha = list(rot.get("desfazer") or [])
    if not pilha:
        raise ValueError("Não há nada para desfazer.")
    volta = pilha.pop()
    novo = {**rot, **volta, "desfazer": pilha}
    gravar_json(Path(pasta) / rm.ARQUIVO, novo)
    return novo


# --------------------------------------------------------------------------- checklist


def checklist(rot: dict, c: dict) -> list:
    """[{"ok", "texto", "detalhe"}]: o que o manual pede, conferido no roteiro de agora."""
    from shorts import biblioteca
    from videos_longos import mixagem_longo
    from videos_longos import outro as outro_mod

    conf, cfg, eps = c["conf"], c["cfg"], c["eps"]
    por_id = {m["id"]: m for m in rot["candidatos"]}
    ordem = [por_id[i] for i in rot["ordem"] if i in por_id]
    out = []

    def item(ok, texto, detalhe=""):
        out.append({"ok": bool(ok), "texto": texto, "detalhe": detalhe if not ok else ""})

    def nomes(lista):
        return ", ".join(f"{m['titulo'] or m['id']} (EP {m['ep']})" for m in lista[:4]) + (
            "…" if len(lista) > 4 else ""
        )

    em_zona = []
    for m in ordem:
        zonas = zn.juntar(list((eps.get(m["ep"]) or {}).get("zonas") or []))
        if zn.segundos_em_zona([(m["inicio"], m["fim"])], zonas) > 0.1:
            em_zona.append(m)
    item(not em_zona, "Nenhum momento em intro, despedida, outro ou espera", nomes(em_zona))
    cortadas = [m for m in ordem if any(_palavra_em(t, (eps.get(m["ep"]) or {}).get("palavras") or [])
                                        for t in (m["inicio"], m["fim"]))]  # fmt: skip
    item(not cortadas, "Nenhuma palavra cortada ao meio", nomes(cortadas))
    try:
        minimo, maximo = float(cfg.get("mm_momento_min", 12)), float(cfg.get("mm_momento_max", 90))
    except (TypeError, ValueError):
        minimo, maximo = 12.0, 90.0
    fora = [m for m in ordem if m["fim"] - m["inicio"] < minimo - 0.5
            or (m["fim"] - m["inicio"] > maximo + 0.5 and not m.get("por_que_longo"))]  # fmt: skip
    item(not fora, f"Momentos de {minimo:.0f} a {maximo:.0f} s", nomes(fora))
    melhor = {}
    for m in rot["candidatos"]:
        melhor[m["ep"]] = max(melhor.get(m["ep"], 0), m["nota"])
    item(ordem and ordem[0]["nota"] >= min(8, melhor[ordem[0]["ep"]]), "O 1º momento é forte",
         f"nota {ordem[0]['nota']:g}: comece com um de nota 8 ou mais" if ordem else "o vídeo está vazio")  # fmt: skip
    blocos = rm.blocos_da_ordem([m["id"] for m in ordem], por_id)
    fracos = [por_id[ids[0]] for ep, ids in blocos if por_id[ids[0]]["nota"] < min(7, melhor[ep])]
    item(not fracos, "Cada episódio abre com um momento forte", nomes(fracos))
    seq = [ep for ep, _ in blocos]
    item(
        seq == sorted(set(seq)),
        "Episódios em ordem, um bloco por episódio",
        "ordem de agora: " + ", ".join(map(str, seq)),
    )
    total = sum(m["fim"] - m["inicio"] for m in ordem)
    erros = rm._validar_efeitos(rot.get("efeitos") or [], por_id, {m["id"] for m in ordem}, total, conf)
    item(not erros, "Efeitos dentro do limite", "; ".join(erros))
    if mixagem_longo.config_mix(cfg, c["perfil"])["modo"] == "nenhuma":
        item(True, "Música desligada nesta série")
    else:
        musicas = biblioteca.listar("musica")
        climas = {b.get("clima_musica") for b in rot.get("blocos") or []} | {
            por_id[i].get("clima") for i in rot.get("climax") or [] if i in por_id
        }
        faltam = sorted(x for x in climas if x and not musicas.get(x))
        item(not faltam, "Há música para cada clima", "pasta vazia: " + ", ".join(f"musicas\\{x}" for x in faltam)
             + (" (entra a geral)" if musicas.get("geral") else " (fica sem música)"))  # fmt: skip
    item(outro_mod.achar_outro(), "O outro do canal entra no fim, uma vez só", "a pasta outro está vazia")
    caps = rot.get("capitulos") or []
    item(caps and caps[0]["tempo"] == 0, "Capítulos começando em 0:00", "sem capítulos")
    faltam = [
        f"EP {ep}"
        for ep in sorted({m["ep"] for m in ordem})
        if not Path(str((eps.get(ep) or {}).get("video"))).exists()
    ]
    item(not faltam, "Os vídeos dos episódios estão no PC", ", ".join(faltam))
    return out


def resumo(rot: dict) -> dict:
    d = rot.get("duracao") or {}
    return {"momentos": len(rot["ordem"]), "agora": tempo_txt(rot.get("duracao_video") or 0),
            "alvo": tempo_txt(d.get("alvo") or 0), "bom": tempo_txt(d.get("material_bom") or 0)}  # fmt: skip
