# REVISAO DOS MELHORES MOMENTOS DE SERIE (1.20.0, Fase 10): as mudancas que a tela faz no roteiro.json (tirar, por,
# trocar, mover, ajustar as bordas, efeitos, cartela, titulo) e o CHECKLIST antes de gerar (manual B2 a B7).
# Aqui so contas: nada de tela nem de ffmpeg. A tela e a interface_web/serie.py + web/serie.js.
# 1.21.0: serve tambem para a retrospectiva do ano (roteiro_retrospectiva.py), em que o bloco e um jogo, um tema, a
# abertura ou o final. Um momento so fica no bloco do jogo dele, num tema, na abertura ou no final; bloco que saiu do
# video volta com a cartela que tinha (roteiro["blocos_base"]).
from bisect import bisect_left
from collections import Counter
from pathlib import Path

from autoedit import momentos_v2
from autoedit import zonas as zn
from nucleo.comum import carregar_config, gravar_json, ler_json, tempo_txt
from videos_longos import roteiro_melhores as rm
from videos_longos import roteiro_retrospectiva as rr
from videos_longos import video_inteiro

DESFAZER_MAX = 30
MUDAM = ("candidatos", "ordem", "blocos", "climax", "efeitos", "musica", "top10", "thumbs", "shorts", "titulo",
         "motivos", "capitulos", "linha_do_tempo", "duracao_video", "partes", "duracao", "ordem_original",
         "blocos_base", "agradecimento")  # fmt: skip


def e_do_ano(rot: dict) -> bool:
    """O roteiro e de uma retrospectiva (blocos por jogo) e nao de uma serie (blocos por episodio)?"""
    return rot.get("modo") == rr.MODO


def contexto(pasta: Path) -> dict:
    """Projeto, perfil, episodios (com as zonas) e os numeros do config: o que a revisao e o checklist usam. As
    palavras de cada video sao lidas so quando precisa (palavras_de): uma retrospectiva tem mais de 100 lives."""
    from videos_longos import perfil_serie
    from videos_longos.serie_melhores import fontes

    pasta = Path(pasta)
    cfg = carregar_config()
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    perfil = perfil_serie.carregar(str(projeto.get("perfil") or projeto.get("serie") or ""))
    if projeto.get("top10") is not None:
        perfil = {**perfil, "top10": bool(projeto["top10"])}
    eps = {f["ep"]: {**f, "zonas": zn.da_fonte(f["pasta"])} for f in fontes(pasta)}
    conf = (rr.config_retrospectiva if projeto.get("modo") == rr.MODO else rm.config_roteiro)(cfg, perfil)
    conf = rm.config_do_projeto(conf, pasta, perfil, cfg)  # os tetos do nivel de zoeira deste projeto
    return {"pasta": pasta, "cfg": cfg, "projeto": projeto, "perfil": perfil, "eps": eps, "conf": conf,
            "serie": str(projeto.get("serie") or pasta.name)}  # fmt: skip


def palavras_de(c: dict, ep) -> list:
    """As palavras ditas no video 'ep' [(inicio, fim)], em ordem. Le o arquivo uma vez so."""
    from videos_longos.pedido_edicao import carregar_palavras

    fonte = c["eps"].get(ep) or {}
    if "palavras" not in fonte and fonte.get("pasta"):
        fonte["palavras"] = sorted(carregar_palavras(fonte["pasta"]))
    return fonte.get("palavras") or []


# --------------------------------------------------------------------------- arrumar o que depende da ordem


def refazer(rot: dict, conf: dict) -> dict:
    """Depois de uma mudanca: blocos, cartelas, Top 10, efeitos, musica e capitulos combinam com a ordem de agora."""
    from videos_longos.kit_serie import lista_do_top

    por_id = {m["id"]: m for m in rot["candidatos"]}
    ordem = [i for i in rot["ordem"] if i in por_id]
    na_ordem, do_ano = set(ordem), e_do_ano(rot)
    velhos = {b.get("ep"): b for b in [*(rot.get("blocos_base") or []), *(rot.get("blocos") or [])]}
    blocos = []
    for ep, ids in rm.blocos_da_ordem(ordem, por_id):
        b = velhos.get(ep) or {}
        padrao = "" if b.get("papel") == rm.ABERTURA else rm.rotulo_de(por_id[ids[0]])
        blocos.append({"capitulo": "", "capitulo_en": "", **b, "ep": ep, "abre_com": ids[0],
                       "cartela": b.get("cartela") or padrao,
                       "clima_musica": b.get("clima_musica") or por_id[ids[0]].get("clima") or "engracado"})  # fmt: skip
    eps = {b["ep"] for b in blocos}

    def vale(m):
        alvo = str(m.get("id_ou_cartela") or "")
        return alvo in na_ordem or (alvo.startswith("cartela:") and alvo[8:].isdigit() and int(alvo[8:]) in eps)

    linha = rm.linha_do_tempo(ordem, por_id, conf, {b["ep"] for b in blocos if not b["cartela"]})
    climax = [i for i in rot.get("climax") or [] if i in na_ordem]
    mais = {}
    if do_ano:
        agora = {b["ep"]: b for b in blocos}
        climax = rr.com_o_ultimo(climax, ordem)
        mais = {"blocos_base": [agora.get(b.get("ep"), b) for b in rot.get("blocos_base") or []]}
    novo = {**rot, **mais, "ordem": ordem, "blocos": blocos, "climax": climax,
            "efeitos": [e for e in rot.get("efeitos") or [] if e.get("id") in na_ordem],
            "musica": rr.musica_das_cartelas(blocos) if do_ano else [m for m in rot.get("musica") or [] if vale(m)],
            "thumbs": [t for t in rot.get("thumbs") or [] if t.get("id") in na_ordem],
            "shorts": [s for s in rot.get("shorts") or [] if s.get("id") in na_ordem], "linha_do_tempo": linha,
            "duracao_video": round(linha[-1]["fim_video"], 1) if linha else 0.0,
            "capitulos": rm.capitulos(linha, blocos, [b.get("capitulo") or b.get("nome") or "" for b in blocos],
                                      conf["cartela"])}  # fmt: skip
    novo["top10"] = [{"posicao": k, "id": i} for k, i in enumerate(lista_do_top(novo), 1)] if conf["top10"] else []
    return novo


def _lugar(ordem: list, por_id: dict, novo: str, blocos_base: list | None = None) -> int:
    """Onde um momento entra: no bloco dele, em ordem de tempo (sem passar na frente de quem abre). Se o bloco nao esta
    no video, no lugar dele: o proximo episodio ou, na retrospectiva, a ordem de blocos_base."""
    m = por_id[novo]
    bloco = rm.bloco_de(m)
    dele = [k for k, i in enumerate(ordem) if rm.bloco_de(por_id[i]) == bloco]
    if dele and bloco == rr.N_FINAL and blocos_base:  # o final termina no mais forte
        return dele[-1] + (m["nota"] >= por_id[ordem[dele[-1]]]["nota"])
    if dele:
        for k in dele[1:]:
            if (por_id[ordem[k]]["ep"], por_id[ordem[k]]["inicio"]) > (m["ep"], m["inicio"]):
                return k
        return dele[-1] + 1
    fila = {b.get("ep"): k for k, b in enumerate(blocos_base or [])}
    vez = fila.get(bloco, bloco)
    return next((k for k, i in enumerate(ordem) if fila.get(rm.bloco_de(por_id[i]), rm.bloco_de(por_id[i])) > vez),
                len(ordem))  # fmt: skip


def _pode_ficar(m: dict, bloco: dict) -> bool:
    """Na retrospectiva, o bloco de um jogo so tem momentos dele (tema, abertura e final aceitam qualquer um)."""
    return bloco.get("papel") != rr.JOGO or bloco.get("ep") == m.get("bloco_jogo")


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
    ordem, do_ano = list(rot["ordem"]), e_do_ano(rot)
    if op == "agradecimento" and do_ano:  # vazio = o video acaba no ultimo momento e entra o outro
        return {**rot, "agradecimento": str(valor or "").strip()[:60], "revisado": True}
    if op == "titulo":
        texto = str(valor or "").strip()[:100]
        if not texto:
            raise ValueError("O título não pode ficar vazio.")
        return {**rot, "titulo": texto, "revisado": True}
    if op in ("cartela", "clima"):  # ident = o numero do bloco (na serie, o do episodio)
        ep = int(ident)
        campo = "cartela" if op == "cartela" else "clima_musica"
        texto = str(valor or "").strip()[:80]
        abertura = any(b.get("ep") == ep and b.get("papel") == rm.ABERTURA for b in rot["blocos"])
        if not texto and not (op == "cartela" and abertura):  # a abertura comeca direto na acao, sem cartela
            raise ValueError("A cartela não pode ficar vazia.")
        mais = {"capitulo": texto} if op == "cartela" and texto else {}
        novo = {**rot, "blocos": [{**b, campo: texto, **mais} if b.get("ep") == ep else b for b in rot["blocos"]]}
        if op == "clima":
            novo["musica"] = [{**m, "clima": texto} if m.get("id_ou_cartela") == f"cartela:{ep}" else m
                              for m in rot.get("musica") or []]  # fmt: skip
        return {**refazer(novo, c["conf"]), "revisado": True}
    if ident not in por_id:
        raise ValueError("Esse momento não existe mais.")
    novo, blocos = dict(rot), {b.get("ep"): b for b in rot.get("blocos") or []}
    base = rot.get("blocos_base") if do_ano else None

    def adotar(quem: str, n) -> None:  # so na retrospectiva: o momento passa a ser do bloco n
        por_id[quem] = {**por_id[quem], "bloco": n}
        novo["candidatos"] = [por_id[m["id"]] for m in rot["candidatos"]]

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
            bloco = rm.bloco_de(por_id[ident])
            if do_ano:
                fica = _pode_ficar(por_id[valor], blocos.get(bloco) or {})
                adotar(valor, bloco if fica else por_id[valor]["bloco_jogo"])
            mesmo = rm.bloco_de(por_id[valor]) == bloco
            ordem.insert(k if mesmo else _lugar(ordem, por_id, valor, base), valor)
        else:
            ordem.pop(k)
            if str(valor or "").strip():
                novo["motivos"] = {**(rot.get("motivos") or {}), ident: str(valor).strip()[:160]}
    elif op == "por":
        if ident in ordem:
            raise ValueError("Esse momento já está no vídeo.")
        ordem.insert(_lugar(ordem, por_id, ident, base), ident)
    elif op == "mover":
        k = ordem.index(ident)
        destino = max(0, min(len(ordem) - 1, int(valor)))
        if do_ano:  # entra no bloco de quem estava naquele lugar
            m, bloco = por_id[ident], blocos.get(rm.bloco_de(por_id[ordem[destino]])) or {}
            if not _pode_ficar(m, bloco):
                raise ValueError(f"Este momento é de {m.get('jogo')}: ele pode ficar no bloco de {m.get('jogo')}, num "
                                 "tema, na abertura ou no final. Arraste direto para um desses.")  # fmt: skip
            adotar(ident, rm.bloco_de(por_id[ordem[destino]]))
        ordem.pop(k)
        ordem.insert(destino, ident)
    elif op == "ajustar":
        m, ep = por_id[ident], c["eps"].get(por_id[ident]["ep"]) or {}
        da, db = (float(x) for x in valor)
        fim_util = float(ep.get("fim_util") or ep.get("duracao") or m["fim"] + abs(db))
        palavras = palavras_de(c, m["ep"])
        a = na_palavra(max(0.0, m["inicio"] + da), da, palavras) if da else m["inicio"]
        b = na_palavra(min(fim_util, m["fim"] + db), db, palavras) if db else m["fim"]
        b = min(b, fim_util)
        if b - a < 3:
            raise ValueError("O momento ficaria com menos de 3 segundos.")
        pico = min(max(float(m.get("pico", a)), a), b)
        # as bordas agora sao dele: some o respiro que o Studio tinha posto no fim e o corte de antes do teste cego
        fora = {"corte_antigo", *(("respiro",) if db else ())}
        meu = {**{k: v for k, v in m.items() if k not in fora}, "inicio": round(a, 3), "fim": round(b, 3), "pico": pico}
        novo["candidatos"] = [meu if x["id"] == ident else x
                              for x in rot["candidatos"]]  # fmt: skip
    elif op == "efeito":  # liga e desliga
        tem = any(e.get("id") == ident and e.get("tipo") == valor for e in rot.get("efeitos") or [])
        if valor not in rm.EFEITOS and not (valor in rm.EFEITOS_ZOEIRA and tem):  # meme e preto e branco: so da para tirar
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
        if rr.e_leve(c["eps"].get(por_id[ident]["ep"]) or {}):
            raise ValueError("Esta live não tem projeto no Studio: para fazer Shorts dela, transcreva a live primeiro.")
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
    _anotar_a_frase(pasta, novo)
    return novo


def _anotar_a_frase(pasta: Path, rot: dict):
    """A frase do fim que o dono mudou aqui vale tambem para a proxima analise (que a le do projeto.json)."""
    arq = Path(pasta) / "projeto.json"
    projeto, frase = ler_json(arq, {}) or {}, str(rot.get("agradecimento") or "")
    if "agradecimento" in projeto and projeto["agradecimento"] != frase:
        gravar_json(arq, {**projeto, "agradecimento": frase})


def por_cima_do_revisado(antes: dict, novo: dict) -> dict:
    """A analise montou outro roteiro (novo) por cima do que o dono tinha revisado (antes): ele fica no Desfazer."""
    if not antes.get("revisado") or not novo.get("ordem"):
        return novo
    volta = {k: antes.get(k) for k in (*MUDAM, "revisado") if antes.get(k) != novo.get(k)}
    pilha = (antes.get("desfazer") or [])[-(DESFAZER_MAX - 1) :]
    return {**novo, "desfazer": [*pilha, volta],
            "avisos": ["O roteiro foi montado de novo. Para voltar ao que você tinha revisado, clique em Desfazer.",
                       *(novo.get("avisos") or [])]}  # fmt: skip


def desfazer(pasta: Path, rot: dict) -> dict:
    pilha = list(rot.get("desfazer") or [])
    if not pilha:
        raise ValueError("Não há nada para desfazer.")
    volta = pilha.pop()
    novo = {**rot, **volta, "desfazer": pilha}
    gravar_json(Path(pasta) / rm.ARQUIVO, novo)
    _anotar_a_frase(pasta, novo)
    return novo


# --------------------------------------------------------------------------- checklist


def checklist(rot: dict, c: dict) -> list:
    """[{"ok", "texto", "detalhe"}]: o que o manual pede, conferido no roteiro de agora."""
    from shorts import biblioteca
    from videos_longos import mixagem_longo
    from videos_longos import outro as outro_mod

    conf, cfg, eps, do_ano = c["conf"], c["cfg"], c["eps"], e_do_ano(rot)
    por_id = {m["id"]: m for m in rot["candidatos"]}
    ordem = [por_id[i] for i in rot["ordem"] if i in por_id]
    out = []

    def item(ok, texto, detalhe=""):
        out.append({"ok": bool(ok), "texto": texto, "detalhe": detalhe if not ok else ""})

    def nomes(lista):
        return ", ".join(f"{m['titulo'] or m['id']} ({rm.rotulo_de(m)})" for m in lista[:4]) + (
            "…" if len(lista) > 4 else ""
        )

    if "analise" in rot:
        fora = list((rot["analise"].get("de_fora") or {}).values())
        item(not fora, "Todas as lives entraram na análise" if do_ano else "Todos os episódios entraram na análise",
             "ficou de fora: " + rr._lista(fora, 5))  # fmt: skip
    em_zona = []
    for m in ordem:
        zonas = zn.juntar(list((eps.get(m["ep"]) or {}).get("zonas") or []))
        if zn.segundos_em_zona([(m["inicio"], m["fim"])], zonas) > 0.1:
            em_zona.append(m)
    item(not em_zona, "Nenhum momento em intro, despedida, outro ou espera", nomes(em_zona))
    cortadas = [m for m in ordem if any(_palavra_em(t, palavras_de(c, m["ep"])) for t in (m["inicio"], m["fim"]))]
    item(not cortadas, "Nenhuma palavra cortada ao meio", nomes(cortadas))
    limites = momentos_v2.config_momentos(cfg)
    minimo, maximo = limites["minimo"], video_inteiro.CENA_MAX if conf.get("inteiro") else limites["maximo"]
    fora = [m for m in ordem if m["fim"] - m["inicio"] < minimo - 0.5
            or (m["fim"] - m["inicio"] > maximo + 0.5 and not m.get("por_que_longo"))]  # fmt: skip
    item(not fora, f"Momentos de {minimo:.0f} a {maximo:.0f} s", nomes(fora))
    (_itens_do_ano if do_ano else _itens_da_serie)(item, nomes, rot, ordem, por_id, conf)
    total = sum(m["fim"] - m["inicio"] for m in ordem)
    erros = rm._validar_efeitos(rot.get("efeitos") or [], por_id, {m["id"] for m in ordem}, total, conf)
    item(not erros, "Efeitos dentro do limite", "; ".join(erros))
    if mixagem_longo.config_mix(cfg, c["perfil"])["modo"] == "nenhuma":
        item(True, "Música desligada")
    else:
        musicas = biblioteca.listar("musica")
        climas = {b.get("clima_musica") for b in rot.get("blocos") or []} | {
            por_id[i].get("clima") for i in rot.get("climax") or [] if i in por_id
        }
        if conf.get("inteiro"):
            climas = {m.get("clima") for m in ordem}
        faltam = sorted(x for x in climas if x and not musicas.get(x))
        item(not faltam, "Há música para cada clima", "pasta vazia: " + ", ".join(f"musicas\\{x}" for x in faltam)
             + (" (entra a geral)" if musicas.get("geral") else " (fica sem música)"))  # fmt: skip
    item(outro_mod.achar_outro(), "O outro do canal entra no fim, uma vez só", "a pasta outro está vazia")
    caps = rot.get("capitulos") or []
    if do_ano:
        item(len(caps) >= 3 and caps[0]["tempo"] == 0, "3 capítulos ou mais, começando em 0:00",
             f"são {len(caps)}: o YouTube só mostra capítulos a partir de 3")  # fmt: skip
    else:
        item(caps and caps[0]["tempo"] == 0, "Capítulos começando em 0:00", "sem capítulos")
    de_onde = {m["ep"]: m for m in ordem}
    faltam = [m for ep, m in sorted(de_onde.items()) if not Path(str((eps.get(ep) or {}).get("video"))).exists()]
    if do_ano:
        sumiram = [Path(str((eps.get(m["ep"]) or {}).get("video") or m["ep"])).name for m in faltam]
        item(not faltam, "Os vídeos das lives estão no PC", rr._lista(sumiram, 5))
    else:
        item(not faltam, "Os vídeos dos episódios estão no PC", ", ".join(rm.rotulo_de(m) for m in faltam))
    return out


def _itens_da_serie(item, nomes, rot: dict, ordem: list, por_id: dict, conf: dict):
    """O que o manual pede de uma serie: comeca forte, cada episodio abre forte, episodios em ordem."""
    if conf.get("inteiro"):
        em_ordem = video_inteiro.em_ordem([m["id"] for m in ordem], por_id)
        item(ordem and em_ordem == [m["id"] for m in ordem], "A história anda na ordem em que aconteceu",
             "há momentos fora de ordem: peça o roteiro de novo ou arraste na trilha" if ordem else "o vídeo está vazio")  # fmt: skip
        return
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


def _itens_do_ano(item, nomes, rot: dict, ordem: list, por_id: dict, conf: dict):
    """O que a retrospectiva pede: comeca e termina num dos melhores do ano, um bloco por jogo na ordem do ano, todo
    jogo forte aparece, nenhum toma conta do video, nada repetido e os tipos de momento misturados."""
    if not ordem:
        item(False, "O vídeo tem momentos", "o vídeo está vazio")
        return
    destaque = rr.nota_de_destaque(rot["candidatos"])
    for m, texto in ((ordem[0], "Começa num dos melhores momentos do ano"), (ordem[-1], "Termina no auge")):
        item(m["nota"] >= destaque, texto, f"{nomes([m])} tem nota {m['nota']:g}; use um de {destaque:g} ou mais")
    papel = {b.get("ep"): b for b in rot.get("blocos") or []}
    blocos = [(papel.get(n) or {}, [por_id[i] for i in ids]) for n, ids in
              rm.blocos_da_ordem([m["id"] for m in ordem], por_id)]  # fmt: skip
    jogos = [(b, ms) for b, ms in blocos if b.get("papel") == rr.JOGO]
    seq = [b["ep"] for b, _ms in jogos]
    item(seq == sorted(set(seq)), "Os jogos vão na ordem do ano, um bloco por jogo",
         "ordem de agora: " + ", ".join(str(b.get("nome")) for b, _ms in jogos))  # fmt: skip
    fracos = [ms[0] for _b, ms in jogos if ms[0]["nota"] < min(7, max(m["nota"] for m in ms))]
    item(not fracos, "Cada jogo abre com um momento forte", nomes(fracos))
    nome_do = {m["bloco_jogo"]: m.get("jogo") for m in rot["candidatos"]}
    tempo = Counter()
    for m in ordem:
        tempo[m["bloco_jogo"]] += m["fim"] - m["inicio"]
    duracao = rot.get("duracao") or {}
    pedidos = rr.jogos_obrigatorios(rot["candidatos"], float(duracao.get("alvo") or 0), conf)
    faltam = [str(nome_do[n]) for n in pedidos if not tempo[n]]
    item(not faltam, "Todo jogo com momento forte aparece", rr._lista(faltam))
    teto, total = float(duracao.get("teto_jogo") or conf["teto_jogo"]), sum(tempo.values())
    demais = [f"{nome_do[n]} ({100 * t / total:.0f}%)" for n, t in tempo.items() if t > (teto + 0.005) * total]
    item(not demais or len(tempo) == 1, f"Nenhum jogo passa de {100 * teto:.0f}% do vídeo", ", ".join(demais))
    por_video = {}
    for m in ordem:
        por_video.setdefault(m["ep"], []).append(m)
    repetidos = [b for ms in por_video.values() for a, b in _vizinhos(ms) if b["inicio"] < a["fim"] - 0.1]
    item(not repetidos, "Nenhum trecho aparece duas vezes", nomes(repetidos))
    iguais = []
    for b, ms in blocos:
        tipo, quantos = Counter(m.get("tipo") for m in ms).most_common(1)[0]
        if len(ms) >= 4 and quantos > 0.7 * len(ms):
            iguais.append(f"{b.get('nome')}: {quantos} de {len(ms)} são “{tipo}”")
    item(not iguais, "Os blocos misturam tipos de momento", "; ".join(iguais))


def _vizinhos(momentos: list) -> list:
    """Os pares de momentos seguidos do mesmo video, em ordem de tempo."""
    em_ordem = sorted(momentos, key=lambda m: m["inicio"])
    return list(zip(em_ordem, em_ordem[1:]))


def resumo(rot: dict) -> dict:
    d = rot.get("duracao") or {}
    return {"momentos": len(rot["ordem"]), "agora": tempo_txt(rot.get("duracao_video") or 0),
            "alvo": tempo_txt(d.get("alvo") or 0), "bom": tempo_txt(d.get("material_bom") or 0)}  # fmt: skip
