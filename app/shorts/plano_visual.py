# O PLANO VISUAL de cada Short: como ele e montado na tela. Junta o que veio no corte (cortes.json, versao 4) com o que o
# Studio sabe da live (sons, marcas, palavras e o que o Claude viu na tela) e decide, com numeros: a abertura (direto ou com
# gancho), o texto do comeco, o enquadramento (com trocas no tempo), onde o recorte mira, os efeitos, as palavras gritadas e
# o final. Quem renderiza e o gerar_shorts.py com o montagem.py.
#   - O plano do Studio vai para edicao_shorts\NN_sugestao.json ("plano"); o que o dono muda, para NN_edicao.json
#     ("meu_plano"), e vale por cima. Gerar de novo ou escolher de novo nao perde nada dele.
#   - Short feito antes da 1.22.0 nao tem plano: refeito pelo editor (--so N), sai do jeito que era.
#   - Para as telas: ler(pasta, n) e mudar(pasta, n, mudancas). As duas sao rapidas e nao chamam o ffmpeg.
# No plano, todo tempo e o do VIDEO ORIGINAL; medir() e audio_short.tempo_no_short levam para o tempo do Short.
import copy
import zlib
from bisect import bisect_left, bisect_right
from pathlib import Path

from nucleo import efeitos_video
from nucleo.comum import carregar_config, ler_json, ler_tempo, nome_seguro
from shorts import duracao as tamanho
from shorts import edicao
from shorts.cortes import ler_cortes

VERSAO = 1
ANTES_DA_VIRADA = 0.2  # o gancho acaba pelo menos isso antes da virada
TRECHO_MINIMO = 1.5  # nenhum enquadramento fica menos que isso na tela
TEXTO_PALAVRAS, TEXTO_LETRAS = (3, 7), 60
REACOES = ("risada", "grito", "susto", "comemoracao", "choro")
SINAIS = {"som": "o som", "fala": "a fala", "tela": "a tela", "marcador": "a sua marca"}


# ------------------------------------------------------------------ o que o Studio sabe da live
_GUARDADOS = {}  # pasta -> (como os arquivos estavam, sinais): a tela pede varios Shorts do mesmo projeto em seguida


def sinais_do_projeto(pasta: Path, segmentos: list | None = None, cfg: dict | None = None) -> dict:
    """{"palavras": [(inicio, fim, texto)], "eventos": [...], "marcadores": [segundos], "olhares": {id: olhar}, "camera",
    "jogo"}: tudo o que ja esta guardado no projeto. Nada aqui chama o ffmpeg nem o Claude; o que faltar vem vazio."""
    pasta = Path(pasta)
    arquivos = [pasta / "projeto.json", pasta / "transcricao.json", *sorted((pasta / "analise").glob("*.json"))]
    como_estava = [(a.name, a.stat().st_mtime_ns, a.stat().st_size) for a in arquivos if a.exists()]
    guardado = _GUARDADOS.get(str(pasta))
    if guardado and guardado[0] == como_estava and segmentos is None:
        return guardado[1]
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    video = Path(str(projeto.get("video") or ""))
    if segmentos is None:
        segmentos = (ler_json(pasta / "transcricao.json", {}) or {}).get("segmentos") or []
    palavras = sorted((float(w["i"]), float(w["f"]), str(w["p"])) for s in segmentos for w in s.get("palavras") or [])
    camera, jogo = _areas(pasta, cfg)
    sinais = {"palavras": palavras, "eventos": [], "marcadores": [], "olhares": {}, "camera": camera, "jogo": jogo}
    try:
        from autoedit import eventos

        achados = eventos.guardados(pasta, video if projeto.get("video") and video.is_file() else None) or {}
        sinais["eventos"] = achados.get("eventos") or []
    except Exception as e:  # noqa: BLE001 (os sinais ajudam a decidir, mas nunca impedem o Short)
        print(f"   [AVISO] nao li os sons da live ({e})")
    marcas = (ler_json(pasta / "analise" / "marcas.json", {}) or {}).get("marcas") or []
    sinais["marcadores"] = sorted(float(m["t"]) for m in marcas if isinstance(m, dict) and "t" in m)
    try:
        from autoedit import olhar_tela

        sinais["olhares"] = olhar_tela.guardados(pasta) or {}
    except Exception:  # noqa: BLE001 (o modulo pode nao existir; ninguem olhou a tela)
        pass
    if len(_GUARDADOS) > 1:
        _GUARDADOS.pop(next(iter(_GUARDADOS)))
    _GUARDADOS[str(pasta)] = (como_estava, sinais)
    return sinais


def _areas(pasta: Path | None, cfg: dict | None) -> tuple:
    """(camera, jogo) marcadas para este projeto (ou as do canal), so se forem quatro numeros."""
    from autoedit.base import areas_do_projeto

    return tuple(_numeros(x, 4) for x in areas_do_projeto(pasta, cfg))


def _numeros(x, quantos: int) -> list | None:
    """x como uma lista de numeros de 0 a 1 (foco ou area da tela), ou None."""
    try:
        out = [float(v) for v in x]
    except (TypeError, ValueError):
        return None
    certo = len(out) == quantos and all(0 <= v <= 1 for v in out)
    return out if certo and (quantos != 4 or (out[2] > 0.01 and out[3] > 0.01)) else None


def _tempo(x) -> float | None:
    try:
        return ler_tempo(x)
    except (TypeError, ValueError):
        return None


def _perto(palavras: list, a: float, b: float) -> list:
    """As palavras em volta de [a, b] (busca binaria: a live pode ter 9 h)."""
    return palavras[max(0, bisect_left(palavras, (a - 10.0,))) : bisect_right(palavras, (b + 10.0,))]


def _olhar_do_trecho(olhares: dict, ini: float, fim: float) -> dict:
    """O que o Claude viu na tela deste corte. O nome de cada olhar guarda o trecho ("short_12.3_45.6")."""
    from shorts.cortes import mesmo_trecho

    for nome, olhar in (olhares or {}).items():
        partes = str(nome).split("_")
        if partes[0] == "short" and len(partes) == 3 and isinstance(olhar, dict):
            a, b = _tempo(partes[1]), _tempo(partes[2])
            if a is not None and b is not None and b > a and mesmo_trecho(a, b, ini, fim):
                return olhar
    return {}


def borda_de_palavra(t: float, palavras: list) -> float:
    """O instante mais perto de t em que ninguem esta no meio de uma palavra (trocar a imagem ali nao atrapalha a fala)."""
    k = bisect_right(palavras, (t, float("inf"))) - 1
    if k < 0 or palavras[k][1] <= t:
        return t
    i, f = palavras[k][0], palavras[k][1]
    antes = i - palavras[k - 1][1] if k else 1.0
    depois = palavras[k + 1][0] - f if k + 1 < len(palavras) else 1.0
    pontos = (i - min(0.08, max(0.0, antes) / 2), f + min(0.08, max(0.0, depois) / 2))
    return round(min(pontos, key=lambda x: abs(x - t)), 3)


# ------------------------------------------------------------------ decidir
def corte_novo(corte: dict) -> bool:
    """O corte veio da escolha em passos (cortes.json versao 4)? Os de antes ficam com o gancho que tinham."""
    return any(corte.get(k) is not None for k in ("virada", "nota100", "texto_tela", "enquadramento"))


def texto_valido(texto) -> bool:
    minimo, maximo = TEXTO_PALAVRAS
    texto = str(texto or "").strip()
    return minimo <= len(texto.split()) <= maximo and len(texto) <= TEXTO_LETRAS


def _tamanhos_do_gancho(cfg: dict) -> tuple:
    try:
        minimo, maximo = (float(v) for v in cfg.get("shorts_gancho") or ())
        if 0.5 <= minimo <= maximo <= tamanho.GANCHO_MAXIMO:
            return minimo, maximo
    except (TypeError, ValueError):
        pass
    return 1.0, 2.5


def fusao_do_gancho(segundos: float, cfg: dict) -> float:
    """Quanto dura a mistura entre o gancho curto e o corte. A de 0,45 s (dos ganchos antigos, de 2 a 5 s) comia quase
    metade de um gancho de 1 s."""
    try:
        curta = float(cfg.get("shorts_fusao_gancho", 0.2))
    except (TypeError, ValueError):
        curta = 0.2
    return round(max(0.0, min(curta, tamanho.transicao(cfg), 0.2 * segundos)), 3)


def _abertura(corte: dict, palavras: list, cfg: dict) -> tuple:
    """(gancho, por que). gancho = {"inicio", "fim", "fusao"}; None = o Short abre direto no corte."""
    if not corte.get("abertura"):
        return None, "abre direto: o corte já começa na ação"
    try:
        a, b = ler_tempo(corte["abertura"]["inicio"]), ler_tempo(corte["abertura"]["fim"])
    except (KeyError, TypeError, ValueError):
        a = b = 0.0
    if b <= a:
        return None, "abre direto: o gancho veio com o tempo errado"
    if not corte_novo(corte):
        return {"inicio": a, "fim": b, "fusao": tamanho.transicao(cfg)}, "o gancho que o Claude escolheu"
    minimo, maximo = _tamanhos_do_gancho(cfg)
    perto = _perto(palavras, a, b)
    k = bisect_right(perto, (a, float("inf"))) - 1
    if k >= 0 and perto[k][0] < a < perto[k][1]:  # nao comeca no meio de uma palavra
        a = perto[k][0]
    virada, teto = _tempo(corte.get("virada")), a + maximo
    if virada is not None:
        teto = min(teto, virada - ANTES_DA_VIRADA)
    certo = min(b, teto)
    k = bisect_right(perto, (certo, float("inf"))) - 1
    if k >= 0 and perto[k][0] < certo < perto[k][1] - 0.02:  # nem acaba: a palavra entra inteira, se couber, ou sai
        certo = perto[k][1] if perto[k][1] <= teto else perto[k][0]
    if certo - a < minimo - 0.001:
        if virada is not None and virada - ANTES_DA_VIRADA < a + minimo:
            return None, "abre direto: o gancho entregaria a virada antes da hora"
        return None, f"abre direto: sem cortar palavra, o gancho ficaria com menos de {minimo:g} s"
    por_que = "mostra a tensão e para antes da virada"
    if certo < b - 0.05:
        por_que += f" (encurtado: tinha {b - a:.1f} s)".replace(".", ",")
    return {"inicio": round(a, 3), "fim": round(certo, 3), "fusao": fusao_do_gancho(certo - a, cfg)}, por_que


def _final(cfg: dict, m: dict, sem_final: float, semente: str) -> dict:
    """Como este Short acaba. "alternar" = um de cada jeito, sempre igual para o mesmo Short (numero e projeto), para dar
    para comparar os numeros do canal depois."""
    valor, com_final = tamanho.jeito_do_final(cfg), tamanho.duracao_do_final(cfg, "inscreva")
    if com_final <= 0:
        return {"valor": valor, "usado": "seco", "por_que": "o final está com 0 segundos nas configurações"}
    if valor != "alternar":
        return {"valor": valor, "usado": valor, "por_que": "o jeito escolhido nas configurações"}
    maxima = tamanho.duracao_maxima(cfg)
    if sem_final <= maxima < sem_final + com_final:
        return {"valor": valor, "usado": "seco", "por_que": f"com o INSCREVA-SE, o Short passaria de {maxima:.0f} s"}
    usado = ("inscreva", "seco")[(m["n"] + zlib.crc32(semente.encode("utf-8"))) % 2]
    return {"valor": valor, "usado": usado, "por_que": "o Studio alterna os dois jeitos, para comparar os números"}


def _enquadramento(corte: dict, camera, foco, area, cfg: dict) -> dict:
    """{"valor", "usado", "jeito", "por_que"}. usado = "reacao" (camera em cima) ou "jogo"; jeito = o layout de verdade
    (o "recorte" e o "desfocado" que o dono pode ter escolhido nas configuracoes tambem mostram so o jogo)."""
    valor = corte.get("enquadramento") if corte.get("enquadramento") in ("reacao", "jogo") else ""
    layout = cfg.get("layout", "camera")
    if layout in ("recorte", "desfocado") and camera:
        nome = "recortado" if layout == "recorte" else "com o fundo desfocado"
        return {"valor": valor, "usado": "jogo", "jeito": layout, "por_que": f"o layout das configurações é {nome}"}
    if not camera:
        if valor == "jogo" or foco or area:
            return {"valor": valor, "usado": "jogo", "jeito": "jogo", "por_que": "a câmera não foi marcada: só o jogo"}
        por_que = "a câmera não foi marcada: o jogo inteiro, com o fundo desfocado"
        return {"valor": valor, "usado": "jogo", "jeito": "desfocado", "por_que": por_que}
    if valor == "jogo":
        return {"valor": valor, "usado": "jogo", "jeito": "jogo", "por_que": "a graça está no que se vê no jogo"}
    por_que = "a graça está na reação" if valor else "o Studio mostra a reação e o jogo juntos"
    return {"valor": valor, "usado": "reacao", "jeito": "reacao", "por_que": por_que}


def _hora_da_reacao(m: dict, virada: float | None, eventos: list, palavras: list) -> float | None:
    """Quando o jogo em tela cheia corta para o rosto: a primeira reacao depois da virada (o que aconteceu precisa aparecer
    antes), numa pausa entre as palavras. None = nao cabe."""
    ini, fim = m["ini"], m["fim"]
    if virada is None:
        fortes = [
            e for e in eventos if e["tipo"] in REACOES and ini + TRECHO_MINIMO < e["inicio"] < fim - TRECHO_MINIMO
        ]
        if not fortes:
            return None
        pontos = [float(max(fortes, key=lambda e: float(e.get("forca") or 0))["inicio"])]
    else:
        depois = [
            float(e["inicio"]) for e in eventos if e["tipo"] in REACOES and virada - 1 <= e["inicio"] <= virada + 6
        ]
        pontos = [max(depois[0], virada + 0.4)] if depois else []
        pontos += [virada + 0.6, virada]
    for t in pontos:
        t = borda_de_palavra(t, palavras)
        if ini + TRECHO_MINIMO <= t <= fim - 1.0:
            return t
    return None


def _efeitos(corte: dict, m: dict, virada, trecho: dict, cfg: dict) -> list:
    """Os efeitos deste Short: os do Claude que tem dois sinais de acordo (ligados) e os que ficaram de fora (desligados,
    com o motivo). Se ele nao pediu nenhum e alguem reage logo depois da virada, o Studio propoe so o zoom leve no rosto,
    que passa pela mesma regra."""
    if not cfg.get("shorts_efeitos", True):
        return []
    cat, eventos, palavras = efeitos_video.catalogo(), trecho["eventos"], trecho["palavras"]
    pedidos, telas = [], list(trecho["tela"])
    for e in corte.get("efeitos_video") or []:
        t = _tempo(e.get("tempo")) if isinstance(e, dict) else None
        if t is None or not m["ini"] <= t <= m["fim"] or e.get("tipo") not in cat["efeitos"]:
            continue
        pedidos.append(
            {"tipo": e["tipo"], "tempo": t, "prova": str(e.get("prova") or ""), "motivo_do_pedido": e.get("motivo")}
        )
        if "tela" in (e.get("sinais") or []) and not telas:  # quem escolheu o corte tinha olhado a tela
            telas.append({"tempo": t, "visivel": True})
    if not pedidos and virada is not None:
        reacao = next((e for e in eventos if e["tipo"] in REACOES and virada - 1 <= e["inicio"] <= virada + 5), None)
        if reacao:
            tipo = "risada" if reacao["tipo"] == "risada" else "zoom"
            nome = {"risada": "risada", "grito": "grito", "susto": "susto"}.get(reacao["tipo"], "reação")
            pedidos.append({"tipo": tipo, "tempo": round(min(max(float(reacao["inicio"]), virada), m["fim"]), 2),
                            "prova": str(corte.get("prova") or ""),
                            "motivo_do_pedido": f"{nome} logo depois da virada"})  # fmt: skip
    contexto = {"eventos": eventos, "palavras": palavras, "marcadores": trecho["marcadores"],
                "tela": sorted(telas, key=lambda x: x["tempo"])}  # fmt: skip
    aceitos, recusados = efeitos_video.aprovar(pedidos, contexto, cat, "short")
    out = []
    for p, entra in [(p, True) for p in aceitos] + [(p, False) for p in recusados]:
        e, t = cat["efeitos"][p["tipo"]], float(p["tempo"])
        quem = " e ".join(SINAIS[s] for s in p["sinais"] if s in SINAIS)
        por_que = str(p.get("motivo_do_pedido") or "") or e.get("nome", p["tipo"])
        por_que = f"{por_que} (confirmado por {quem})" if entra else f"{por_que}; ficou de fora: {p['motivo']}"
        parada = borda_de_palavra(t, palavras) if float(e.get("congela") or 0) else None
        congela = float(e["congela"]) if parada is not None and abs(parada - t) <= 0.8 else 0.0
        out.append({"id": f"{p['tipo']}-{t:.2f}", "tipo": p["tipo"], "nome": e.get("nome", p["tipo"]), "ligado": entra,
                    "tempo": round(parada if congela else t, 3), "borda": borda_de_palavra(t, palavras),
                    "congela": congela, "sinais": p["sinais"], "por_que": por_que,
                    "musica": str(e.get("musica") or "segue")})  # fmt: skip
    # o som de cada um: nenhum em cima de fala. Na imagem congelada ninguem fala (o som do video para junto)
    for e in out:
        sons = (
            efeitos_video.sons_dos_efeitos([e], [] if e["congela"] else palavras, cat, "short") if e["ligado"] else []
        )
        e["som"] = {"categoria": sons[0]["categoria"], "db": sons[0]["db"]} if sons else None
    return sorted(out, key=lambda e: e["tempo"])


def montar(corte: dict, m: dict, sinais: dict, cfg: dict) -> dict:
    """O plano do Studio para este corte (sem o que o dono mudou: isso entra em aplicar). m = {"n", "ini", "fim", "dur",
    "internos", "projeto"}; sinais = sinais_do_projeto()."""
    ini, fim, virada = m["ini"], m["fim"], _tempo(corte.get("virada"))
    virada = virada if virada is not None and ini <= virada <= fim else None
    palavras = _perto(sinais.get("palavras") or [], ini, fim)
    from autoedit.eventos import na_janela

    eventos = na_janela(sinais.get("eventos") or [], ini - 5, fim + 5)
    olhar = _olhar_do_trecho(sinais.get("olhares"), ini, fim)
    foco = _numeros(corte.get("foco"), 2) or _numeros(olhar.get("foco"), 2)
    area = _numeros(corte.get("area"), 4) or _numeros(olhar.get("area"), 4)
    tela = [{"tempo": virada, "visivel": olhar.get("visivel") == "sim",
             "violencia": olhar.get("violencia") == "grafica"}] if olhar and virada is not None else []  # fmt: skip
    camera = sinais.get("camera")
    abertura, por_que_abertura = _abertura(corte, sinais.get("palavras") or [], cfg)
    texto = str(corte.get("texto_tela") or "").strip()
    trecho = {"eventos": eventos, "palavras": palavras, "marcadores": sinais.get("marcadores") or [], "tela": tela}
    efeitos = _efeitos(corte, m, virada, trecho, cfg)
    gritos = [[round(float(e["inicio"]), 2), round(min(float(e["fim"]), float(e["inicio"]) + 4), 2)]
              for e in eventos if e["tipo"] == "grito" and e["fim"] > ini and e["inicio"] < fim]  # fmt: skip
    reacao_em = _hora_da_reacao(m, virada, eventos, palavras)
    area_em = None
    if area and virada is not None:  # o mapa ou o menu fica perto na hora em que ele importa
        ate = borda_de_palavra(min(fim, virada + 1.5), palavras)
        area_em = [borda_de_palavra(max(ini, virada - 4.0), palavras), ate]
    sobra = (abertura["fim"] - abertura["inicio"] - abertura["fusao"]) if abertura else 0.0
    parado = sum(e["congela"] for e in efeitos if e["ligado"])
    return {
        "versao": VERSAO,
        "abertura": {**abertura, "ligada": bool(cfg.get("usar_abertura", True))} if abertura else None,
        "por_que_abertura": por_que_abertura,
        "texto_tela": {"texto": texto if texto_valido(texto) else "", "ligado": bool(cfg.get("shorts_texto_tela", True)),
                       "dura": _duracao_do_texto(cfg)},
        "enquadramento": _enquadramento(corte, camera, foco, area, cfg),
        "foco": foco,
        "area": area,
        "area_em": area_em,
        "reacao_em": reacao_em,
        "efeitos": efeitos,
        "gritos": gritos,
        "final": _final(cfg, m, sobra + m["dur"] + parado, str(m.get("projeto") or "")),
    }  # fmt: skip


def _duracao_do_texto(cfg: dict) -> float:
    try:
        return max(1.0, min(10.0, float(cfg.get("shorts_texto_tela_s", 2.6))))
    except (TypeError, ValueError):
        return 2.6


# ------------------------------------------------------------------ o que o dono mudou
def aplicar(base: dict, meu: dict, camera=True) -> dict:
    """O plano que vale: o do Studio com o que o dono mudou por cima. camera = tem camera marcada?"""
    p = copy.deepcopy(base)
    if "texto_tela" in meu:
        p["texto_tela"].update(texto=str(meu["texto_tela"]), ligado=bool(meu["texto_tela"]))
    if meu.get("enquadramento") in ("reacao", "jogo") and (camera or meu["enquadramento"] == "jogo"):
        usado = meu["enquadramento"]
        p["enquadramento"].update(valor=usado, usado=usado, jeito=usado, por_que="você escolheu")
    if p["abertura"] and "abertura" in meu:
        p["abertura"]["ligada"] = bool(meu["abertura"])
    for e in p["efeitos"]:
        e["ligado"] = bool((meu.get("efeitos") or {}).get(e["id"], e["ligado"]))
    if meu.get("final") in ("inscreva", "seco"):
        p["final"].update(valor=meu["final"], usado=meu["final"], por_que="você escolheu")
    return p


# ------------------------------------------------------------------ os tempos do Short
def nome_do_arquivo(c: dict, n: int) -> str:
    return f"{n:02d} - {nome_seguro(c.get('titulo') or f'Corte {n}', 60)}.mp4"


def ja_gerado(pasta: Path, n: int) -> bool:
    return any((Path(pasta) / "prontos").glob(f"{n:02d} - *.mp4"))


def _plano_do_corte(c: dict, m: dict, pasta: Path, cfg: dict, sinais: dict | None) -> dict | None:
    """O plano do Studio para este corte. Short ja gerado: o guardado, que e o que ele usou (None = foi feito antes de existir
    plano). Short novo, gerado do zero (com sinais) ou com as pontas do corte mudadas: decide agora; o final que ja tinha
    sido sorteado nao muda."""
    n, guardado = m["n"], edicao.ler_plano(pasta, m["n"])
    if sinais is None and ja_gerado(pasta, n):
        if guardado is None:
            return None
        do_trecho = edicao.ler_plano(pasta, n, m["ini"], m["fim"])
        if do_trecho:  # a camera pode ter sido marcada (ou o layout trocado) depois: isso vale a de agora
            quadro = _enquadramento(c, _areas(pasta, cfg)[0], do_trecho.get("foco"), do_trecho.get("area"), cfg)
            return {**do_trecho, "enquadramento": quadro}
    base = montar(c, {**m, "projeto": Path(pasta).name}, sinais or sinais_do_projeto(pasta, cfg=cfg), cfg)
    antes = (guardado or {}).get("final") or {}
    if antes.get("valor") == "alternar" == base["final"]["valor"] and antes.get("usado") in ("inscreva", "seco"):
        base["final"] = antes
    return base


def medir(c: dict, n: int, dur_video: float, pasta: Path | None, cfg: dict, sinais: dict | None = None) -> dict:
    """Tempos de um corte: inicio, fim, abertura, final e duracao total do Short.
    Com a pasta: os pedacos cortados DENTRO do Short no editor ("Ajustar corte", desde a 1.9.0) saem, e "dur" ja vem sem
    eles ("internos" = [(a, b)] relativos ao inicio do corte); e entra o plano visual ("plano" = o que vale, "plano_base" = o do
    Studio; None = Short feito antes de existir plano). sinais = decide o plano de novo (Short gerado do zero).
    Da ValueError/KeyError se os tempos do corte forem invalidos."""
    ini, fim = ler_tempo(c["inicio"]), ler_tempo(c["fim"])
    internos = []
    if pasta is not None:
        from editor.arquivos import cortes_internos

        internos = [(round(a - ini, 3), round(b - ini, 3)) for a, b in cortes_internos(pasta, n, ini, fim)]
    m = {"n": n, "ini": ini, "fim": fim, "dur": fim - ini - sum(b - a for a, b in internos), "internos": internos,
         "titulo": c.get("titulo") or f"Corte {n}", "nome": nome_do_arquivo(c, n), "plano": None,
         "plano_base": None}  # fmt: skip
    if pasta is not None and m["dur"] > 0:
        m["plano_base"] = _plano_do_corte(c, m, Path(pasta), cfg, sinais)
    if m["plano_base"]:
        meu = edicao.ler_meu_plano(pasta, n, ini, fim)
        m["plano"] = aplicar(m["plano_base"], meu, bool(_areas(pasta, cfg)[0]))
        ab = m["plano"]["abertura"] if (m["plano"]["abertura"] or {}).get("ligada") else None
        abertura, D = ((ab["inicio"], ab["fim"] - ab["inicio"]), ab["fusao"]) if ab else (None, 0.0)
        final = tamanho.duracao_do_final(cfg, m["plano"]["final"]["usado"])
    else:
        abertura = _abertura_antiga(c, cfg)
        D, final = tamanho.transicao(cfg) if abertura else 0.0, tamanho.duracao_do_final(cfg, "inscreva")
    if dur_video > 0:
        final = max(0.0, min(final, dur_video - fim))
    if m["plano"] and final < 0.5:  # o video acaba junto com o corte: nao ha imagem para o final borrado
        m["plano"]["final"]["usado"], final = "seco", 0.0
    congela = [(round(e["tempo"] - ini, 3), e["congela"]) for e in (m["plano"] or {}).get("efeitos") or []
               if e["ligado"] and e["congela"] and not any(a < e["tempo"] - ini < b for a, b in internos)]  # fmt: skip
    total = (abertura[1] if abertura else 0) + m["dur"] + sum(d for _, d in congela) + final - D
    velocidade = tamanho.velocidade_para_caber(total, cfg)  # passou do maximo: acelera (ate 1.25x) para caber
    return {
        **m,
        "abertura": abertura,
        "final": final,
        "D": D,
        "congela": congela,  # [(quando, quantos segundos a imagem para)], relativo ao inicio do corte
        "total": total,  # na linha do tempo do Short, antes de acelerar (legenda, musica e efeitos usam esta)
        "velocidade": velocidade,
        "total_final": total / velocidade,  # o tamanho do arquivo pronto
    }


def _abertura_antiga(c: dict, cfg: dict) -> tuple | None:
    ab = c.get("abertura")
    if ab and cfg.get("usar_abertura", True):
        try:
            a_ini, a_fim = ler_tempo(ab["inicio"]), ler_tempo(ab["fim"])
            if a_fim > a_ini:
                return a_ini, a_fim - a_ini
        except Exception:  # noqa: BLE001
            print("   [AVISO] abertura com tempo invalido; ignorando.")
    return None


def resumo(m: dict) -> str:
    """A montagem em uma linha, para o registro."""
    p, partes = m["plano"], []
    ab = m["abertura"]
    partes.append(f"gancho de {ab[1]:.1f}s" if ab else "abre direto")
    if p["texto_tela"]["ligado"] and p["texto_tela"]["texto"]:
        partes.append(f'texto "{p["texto_tela"]["texto"]}"')
    partes.append({"reacao": "camera e jogo", "jogo": "jogo em tela cheia"}[p["enquadramento"]["usado"]])
    partes += [e["nome"].lower() for e in p["efeitos"] if e["ligado"]]
    partes.append("final com INSCREVA-SE" if m["final"] else "final seco")
    return ", ".join(partes)


# ------------------------------------------------------------------ para as telas (o Studio e a ponte)
def _abrir(pasta: Path, n: int, cfg: dict | None):
    """(corte, medidas, cfg) do Short n, ou None se o corte nao existe ou esta com o tempo errado."""
    cfg = cfg or carregar_config()
    dados = ler_cortes(pasta, gravar_migracao=False) or {}
    cortes = dados.get("cortes") if isinstance(dados.get("cortes"), list) else []
    if not 0 < n <= len(cortes) or not isinstance(cortes[n - 1], dict):
        return None
    dur = float((ler_json(Path(pasta) / "projeto.json", {}) or {}).get("duracao") or 0)
    try:
        m = medir(cortes[n - 1], n, dur, Path(pasta), cfg)
    except (KeyError, TypeError, ValueError):
        return None
    return (cortes[n - 1], m, cfg) if m["dur"] > 0 else None


def ler(pasta: Path, n: int, cfg: dict | None = None) -> dict | None:
    """Como o Short n esta montado (ou vai ser), para a tela mostrar. So le: nao chama o ffmpeg e nao grava nada.
    None = o corte nao existe, ou o Short e de antes da 1.22.0 (nao tem plano)."""
    aberto = _abrir(pasta, n, cfg)
    if not aberto or not aberto[1]["plano"]:
        return None
    from shorts.audio_short import tempo_no_short

    _, m, cfg = aberto
    p, base, vel = m["plano"], m["plano_base"], m["velocidade"]
    ab = base["abertura"]
    avisos = []
    if p["texto_tela"]["ligado"] and not p["texto_tela"]["texto"]:
        avisos.append("Este corte não tem o texto curto do começo: escreva um de 3 a 7 palavras, se quiser.")
    if not _areas(pasta, cfg)[0]:
        avisos.append("A câmera ainda não foi marcada: os Shorts saem só com o jogo.")
    if m["total_final"] > tamanho.duracao_maxima(cfg) + 0.5:
        avisos.append(f"Mesmo acelerado, o Short fica com {m['total_final']:.0f} s: encurte o corte.")
    elif vel > 1.001:
        avisos.append(f"O Short sai {vel:.2f}x mais rápido para caber no tamanho máximo.".replace(".", ",", 1))
    avisos += [str(a) for a in edicao.ler_conferencia(pasta, n).get("avisos") or []] if ja_gerado(pasta, n) else []
    return {
        "n": n,
        "texto_tela": {"texto": p["texto_tela"]["texto"], "ligado": bool(p["texto_tela"]["ligado"] and p["texto_tela"]["texto"])},
        "enquadramento": {k: p["enquadramento"][k] for k in ("valor", "usado", "por_que")},
        "abertura": {"tem": bool(ab), "ligada": bool(m["abertura"]), "por_que": p["por_que_abertura"],
                     "segundos": round(ab["fim"] - ab["inicio"], 1) if ab else 0.0},
        "efeitos": [{"id": e["id"], "tipo": e["tipo"], "nome": e["nome"], "ligado": e["ligado"], "por_que": e["por_que"],
                     "segundo": round((tempo_no_short(e["tempo"], m) or 0.0) / vel, 1)} for e in p["efeitos"]],
        "final": {"valor": p["final"]["valor"], "usado": p["final"]["usado"]},
        "duracao": round(m["total_final"], 1),
        "mudou": bool(edicao.ler_meu_plano(pasta, n, m["ini"], m["fim"])),
        "avisos": avisos,
    }  # fmt: skip


def mudar(pasta: Path, n: int, mudancas: dict, cfg: dict | None = None) -> dict:
    """O dono mudou a montagem do Short n: grava em NN_edicao.json e devolve o ler() novo (nao renderiza). mudancas = um ou mais
    de {"texto_tela": "texto" ou "" (sem texto), "enquadramento": "reacao" | "jogo" | "" (o Studio decide), "abertura": True |
    False, "efeito": {"id", "ligado"}, "final": "inscreva" | "seco" | "alternar"}. ValueError com a frase para o dono.
    """
    aberto = _abrir(pasta, n, cfg)
    if not aberto:
        raise ValueError("Não achei esse Short.")
    _, m, cfg = aberto
    base = m["plano_base"]
    if not base:
        raise ValueError(
            "Este Short é de uma versão anterior do Studio. Exclua e gere de novo para poder mudar a montagem."
        )
    if not isinstance(mudancas, dict) or not mudancas:
        raise ValueError("Não entendi o que mudar.")
    meu = edicao.ler_meu_plano(pasta, n, m["ini"], m["fim"])
    for chave, valor in mudancas.items():
        if chave == "texto_tela":
            texto = " ".join(str(valor or "").split())
            if texto and not texto_valido(texto):
                raise ValueError("O texto do começo precisa ter de 3 a 7 palavras (até 60 letras).")
            _guardar(meu, "texto_tela", texto, base["texto_tela"]["texto"] if base["texto_tela"]["ligado"] else "")
        elif chave == "enquadramento":
            if valor not in ("reacao", "jogo", ""):
                raise ValueError("Escolha câmera e jogo, só o jogo ou deixe o Studio decidir.")
            if valor == "reacao" and not _areas(pasta, cfg)[0]:
                raise ValueError("Marque a câmera primeiro (Marcar câmera): sem ela, só dá para mostrar o jogo.")
            _guardar(meu, "enquadramento", valor, "")
        elif chave == "abertura":
            if not base["abertura"]:
                raise ValueError("Este corte não tem gancho: ele já abre direto na ação.")
            _guardar(meu, "abertura", bool(valor), base["abertura"]["ligada"])
        elif chave == "efeito":
            quais = {e["id"]: e["ligado"] for e in base["efeitos"]}
            if not isinstance(valor, dict) or valor.get("id") not in quais:
                raise ValueError("Esse efeito não existe mais neste Short.")
            dele = dict(meu.get("efeitos") or {})
            _guardar(dele, valor["id"], bool(valor.get("ligado")), quais[valor["id"]])
            _guardar(meu, "efeitos", dele, {})
        elif chave == "final":
            if valor not in ("inscreva", "seco", "alternar"):
                raise ValueError("Escolha INSCREVA-SE, corte seco ou alternar.")
            _guardar(meu, "final", valor, "alternar")
        else:
            raise ValueError(f"Não dá para mudar “{chave}” no Short.")
    edicao.salvar_meu_plano(Path(pasta), n, m["ini"], m["fim"], meu)
    return ler(pasta, n, cfg)


def _guardar(meu: dict, chave: str, valor, do_studio):
    """Igual ao que o Studio decidiu = nao e mudanca."""
    if valor == do_studio:
        meu.pop(chave, None)
    else:
        meu[chave] = valor
