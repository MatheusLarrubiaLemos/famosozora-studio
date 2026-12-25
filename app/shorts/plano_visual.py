# O PLANO VISUAL de cada Short: como ele e montado na tela. Junta o que veio no corte (cortes.json, versao 4) com o que o
# Studio sabe da live (sons, marcas, palavras e o que o Claude viu na tela) e decide, com numeros: a abertura (direto ou com
# gancho), o texto do comeco, o enquadramento (com trocas no tempo), onde o recorte mira, os efeitos, as palavras gritadas e
# o final. Quem renderiza e o gerar_shorts.py com o montagem.py.
#   - O plano do Studio vai para edicao_shorts\NN_sugestao.json ("plano"); o que o dono muda, para NN_edicao.json
#     ("meu_plano"), e vale por cima. Gerar de novo ou escolher de novo nao perde nada dele.
#   - Short feito antes da 1.22.0 nao tem plano: refeito pelo editor (--so N), sai do jeito que era (so o volume e acertado).
#   - Para as telas: ler(pasta, n) e mudar(pasta, n, mudancas). As duas sao rapidas e nao chamam o ffmpeg.
# No plano, todo tempo e o do VIDEO ORIGINAL; medir() e audio_short.tempo_no_short levam para o tempo do Short.
import copy
import zlib
from bisect import bisect_left, bisect_right
from pathlib import Path

from aprendizado import aplicar as aprendido
from nucleo import efeitos_video
from nucleo.comum import carregar_config, ler_json, ler_tempo, nome_seguro
from nucleo.video import ALT, LARG
from shorts import biblioteca, edicao
from shorts import duracao as tamanho
from shorts.cortes import ler_cortes

VERSAO = 1
ANTES_DA_VIRADA = 0.2  # o gancho acaba pelo menos isso antes da virada
TRECHO_MINIMO = 1.5  # nenhum enquadramento fica menos que isso na tela
ANTES_DO_FOCO = 3.0  # o recorte vai para o que importa este tempo antes da virada (se do meio da tela nao der para ver)
ZOOM_DA_AREA = 2.5  # o quanto o recorte se aproxima de um mapa ou menu pequeno
ZOOM_DO_DESVIO = 1.8  # e de um lado sem a camera, para ela nao aparecer duas vezes
FOLGA_DA_CAMERA = 0.008  # em volta da camera (marcada a mao): sem isso sobrava uma risca dela na beirada do jogo
TEXTO_PALAVRAS, TEXTO_LETRAS = (3, 7), 60
REACOES = ("risada", "grito", "susto", "comemoracao", "choro")
SINAIS = {"som": "pelo som", "fala": "pela fala", "tela": "pela tela", "marcador": "pela sua marca"}


# ------------------------------------------------------------------ o que o Studio sabe da live
_GUARDADOS = {}  # pasta -> (como os arquivos estavam, sinais): a tela pede varios Shorts do mesmo projeto em seguida


def sinais_do_projeto(pasta: Path, segmentos: list | None = None, cfg: dict | None = None) -> dict:
    """{"palavras": [(inicio, fim, texto)], "eventos": [...], "marcadores": [segundos], "olhares": {id: olhar}, "camera",
    "jogo"}: tudo o que ja esta guardado no projeto. Nada aqui chama o ffmpeg nem o Claude; o que faltar vem vazio."""
    pasta = Path(pasta)
    arquivos = [pasta / "projeto.json", pasta / "transcricao.json", *sorted((pasta / "analise").glob("*.json"))]
    como_estava = [(a.name, a.stat().st_mtime_ns, a.stat().st_size) for a in arquivos if a.exists()]
    camera, jogo = areas(pasta, cfg)  # (nao fica guardado: o dono pode marcar a camera com o Studio aberto)
    guardado = _GUARDADOS.get(str(pasta))
    if guardado and guardado[0] == como_estava and segmentos is None:
        return {**guardado[1], "camera": camera, "jogo": jogo}
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    video = Path(str(projeto.get("video") or ""))
    if segmentos is None:
        segmentos = (ler_json(pasta / "transcricao.json", {}) or {}).get("segmentos") or []
    palavras = sorted((float(w["i"]), float(w["f"]), str(w["p"])) for s in segmentos for w in s.get("palavras") or [])
    sinais = {"palavras": palavras, "eventos": [], "marcadores": [], "olhares": {}}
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
    return {**sinais, "camera": camera, "jogo": jogo}


def areas(pasta: Path | None, cfg: dict | None) -> tuple:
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
    frase = _tempo(corte.get("prova_em"))
    if virada is not None and frase is not None:
        virada = min(virada, frase)  # a frase da piada pode vir um pouco antes do segundo marcado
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
    if layout in ("recorte", "desfocado"):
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
        if any(p["tipo"] == e["tipo"] and f"{p['tempo']:.2f}" == f"{t:.2f}" for p in pedidos):
            continue  # a mesma coisa pedida duas vezes (o "id" do efeito e o tipo com o tempo)
        pedidos.append(
            {"tipo": e["tipo"], "tempo": t, "prova": str(e.get("prova") or ""), "motivo_do_pedido": e.get("motivo")}
        )
        if "tela" in (e.get("sinais") or []) and not telas:  # quem escolheu o corte tinha olhado a tela
            telas.append({"tempo": t, "visivel": True})
    if not pedidos and virada is not None:
        reacao = next((e for e in eventos if e["tipo"] in REACOES and virada - 1 <= e["inicio"] <= virada + 5), None)
        if reacao:
            tipo = "risada" if reacao["tipo"] == "risada" else "zoom"
        if reacao and tipo not in aprendido.tirados(corte):
            nome = {"risada": "risada", "grito": "grito", "susto": "susto"}.get(reacao["tipo"], "reação")
            pedidos.append({"tipo": tipo, "tempo": round(min(max(float(reacao["inicio"]), virada), m["fim"]), 2),
                            "prova": str(corte.get("prova") or ""), "no_rosto": bool(trecho["camera"]),
                            "motivo_do_pedido": f"{nome} logo depois da virada"})  # fmt: skip
    contexto = {"eventos": eventos, "palavras": palavras, "marcadores": trecho["marcadores"],
                "tela": sorted(telas, key=lambda x: x["tempo"])}  # fmt: skip
    aceitos, recusados = efeitos_video.aprovar(pedidos, contexto, cat, "short")
    out = []
    for p in sorted([*aceitos, *recusados], key=lambda p: p["tempo"]):
        e, t, motivo = cat["efeitos"][p["tipo"]], float(p["tempo"]), p.get("motivo", "")
        if "violência" in motivo:  # esse nem aparece na tela para o dono ligar
            continue
        if not motivo and e.get("foco") == "rosto" and not trecho["camera"]:
            motivo = "é um zoom no rosto, e a câmera não foi marcada"
        congela = float(e.get("congela") or 0)  # a imagem e o som do video param juntos: so entre duas palavras
        if congela:
            t = borda_de_palavra(t, palavras)
            motivo = motivo or ("" if _cabe_parar(t - m["ini"], m) else "cai na ponta do corte")
        if f"{p['tipo']}-{float(p['tempo']):.2f}" in (corte.get("efeitos_desligados") or []):
            motivo = motivo or "atrapalhava, na conferência do Short pronto"
        quem = " e ".join(SINAIS[s] for s in p["sinais"] if s in SINAIS)
        por_que = str(p.get("motivo_do_pedido") or "") or e.get("nome", p["tipo"])
        efeito = {"id": f"{p['tipo']}-{float(p['tempo']):.2f}", "tipo": p["tipo"], "nome": e.get("nome", p["tipo"]),
                  "ligado": not motivo, "tempo": t, "congela": congela, "sinais": p["sinais"],
                  "por_que": f"{por_que}; ficou de fora: {motivo}" if motivo else f"{por_que} (confirmado {quem})",
                  "no_rosto": e.get("foco") == "rosto" or bool(p.get("no_rosto")),
                  "musica": str(e.get("musica") or "segue")}  # fmt: skip
        som = efeitos_video.sons_dos_efeitos(
            [efeito], [] if congela else palavras, cat, "short", biblioteca.duracao_do_efeito
        )  # nunca em cima de fala
        out.append({**efeito, "som": {"categoria": som[0]["categoria"], "db": som[0]["db"]} if som else None})
    return out


def _cabe_parar(t: float, m: dict) -> bool:
    """Da para a imagem parar t segundos depois do comeco do corte? (nao na pontinha dele, nem num pedaco cortado no editor)"""
    return 0.2 < t < m["fim"] - m["ini"] - 0.3 and not any(a < t < b for a, b in m["internos"])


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
    trecho = {"eventos": eventos, "palavras": palavras, "marcadores": sinais.get("marcadores") or [], "tela": tela,
              "camera": camera}  # fmt: skip
    grafica = olhar.get("violencia") == "grafica"  # vale para o corte inteiro: nada e realcado
    efeitos = [] if grafica else _efeitos(corte, m, virada, trecho, cfg)
    gritos = [[round(float(e["inicio"]), 2), round(min(float(e["fim"]), float(e["inicio"]) + 4), 2)]
              for e in eventos if e["tipo"] == "grito" and e["fim"] > ini and e["inicio"] < fim]  # fmt: skip
    reacao_em = _hora_da_reacao(m, virada, eventos, palavras)
    foco_em = borda_de_palavra(max(ini, virada - ANTES_DO_FOCO), palavras) if foco and virada is not None else ini
    area_em = None
    if area and virada is not None:  # o mapa ou o menu fica perto na hora em que ele importa
        ate = borda_de_palavra(min(fim, virada + 1.5), palavras)
        area_em = [borda_de_palavra(max(ini, virada - 4.0), palavras), ate]
    sobra = (abertura["fim"] - abertura["inicio"] - abertura["fusao"]) if abertura else 0.0
    parado = sum(e["congela"] for e in efeitos if e["ligado"])
    return {
        "versao": VERSAO,
        "virada": virada,
        "abertura": {**abertura, "ligada": bool(cfg.get("usar_abertura", True))} if abertura else None,
        "por_que_abertura": por_que_abertura,
        "texto_tela": {"texto": texto if texto_valido(texto) else "", "ligado": bool(cfg.get("shorts_texto_tela", True)),
                       "dura": aprendido.duracao_do_texto(corte, _duracao_do_texto(cfg), cfg)},
        "enquadramento": _enquadramento(corte, camera, foco, area, cfg),
        "foco": foco,
        "foco_em": foco_em,
        "area": area,
        "area_em": area_em,
        "reacao_em": reacao_em,
        "efeitos": efeitos,
        "gritos": gritos,
        "final": _final(cfg, m, sobra + m["dur"] + parado, str(m.get("projeto") or "")),
        **({"aprendizado": {"com": usa}} if (usa := aprendido.usa(corte)) else {}),
    }  # fmt: skip


def _duracao_do_texto(cfg: dict) -> float:
    try:
        return max(1.0, min(10.0, float(cfg.get("shorts_texto_tela_s", 2.6))))
    except (TypeError, ValueError):
        return 2.6


# ------------------------------------------------------------------ o enquadramento com numeros (sem ffmpeg)
def _janela(foco, regiao: list, prop: float, camera) -> list:
    """O pedaco [x, y, w, h] da tela original que aparece: o maior que cabe na regiao do jogo. Fica no meio e anda so o
    necessario para o foco nao ficar na beirada (entre 25% e 75% dele). Se pegar a camera (que ja aparece em cima), vai para
    um lado sem ela, se der para fazer isso sem aproximar demais."""

    def no_eixo(comeco, livre, tam, alvo):
        x = comeco + (livre - tam) / 2
        if alvo is not None:
            x = min(max(x, alvo - 0.75 * tam), alvo - 0.25 * tam)
        return min(max(x, comeco), comeco + livre - tam)

    def dentro(r):
        h = min(r[3], r[2] / prop)
        fx, fy = foco or (None, None)
        return [no_eixo(r[0], r[2], h * prop, fx), no_eixo(r[1], r[3], h, fy), h * prop, h]

    def sobra(j, k):
        """Quanto o foco esta para dentro do recorte neste eixo (0 = na beirada)."""
        return min(foco[k] - j[k], j[k] + j[k + 2] - foco[k]) / j[k + 2]

    cheia = dentro(regiao)
    if camera:
        folga = FOLGA_DA_CAMERA
        camera = [camera[0] - folga, camera[1] - folga, camera[2] + 2 * folga, camera[3] + 2 * folga]
    if not camera or _parte_da_camera(cheia, camera) < 0.02:
        return cheia
    (x, y, w, h), (cx, cy, cw, ch) = regiao, camera
    opcoes = []
    for lado in (
        [x, y, cx - x, h],
        [cx + cw, y, x + w - cx - cw, h],
        [x, cy + ch, w, y + h - cy - ch],
        [x, y, w, cy - y],
    ):
        if lado[2] < 0.1 or lado[3] < 0.1:
            continue
        j = dentro(lado)
        ve = not foco or all(sobra(j, k) >= min(0.1, sobra(cheia, k)) - 0.001 for k in (0, 1))
        zoom = cheia[3] / j[3]
        if ve and zoom <= ZOOM_DO_DESVIO:
            longe = abs(j[0] + j[2] / 2 - cheia[0] - cheia[2] / 2) + abs(j[1] + j[3] / 2 - cheia[1] - cheia[3] / 2)
            opcoes.append((round(zoom, 2), longe, j))
    return min(opcoes)[2] if opcoes else cheia


def _parte_da_camera(janela: list, camera: list) -> float:
    """Quanto da camera (0 a 1) aparece nessa janela."""
    larg = min(janela[0] + janela[2], camera[0] + camera[2]) - max(janela[0], camera[0])
    alto = min(janela[1] + janela[3], camera[1] + camera[3]) - max(janela[1], camera[1])
    return max(0.0, larg) * max(0.0, alto) / (camera[2] * camera[3])


def _janela_da_area(area: list, regiao: list, prop: float) -> tuple | None:
    """(janela, inteira) para um mapa, menu ou placar ficar legivel: a area com uma folga em volta. inteira = ela e larga
    demais para o formato: aparece toda, com o fundo desfocado. None = ela e quase a tela toda (o foco serve melhor)."""
    if area[2] > 0.8:
        return None
    w, h, maior = area[2] * 1.16, area[3] * 1.16, min(regiao[3], regiao[2] / prop)
    meio = (area[0] + area[2] / 2, area[1] + area[3] / 2)
    alto = max(h, w / prop, maior / ZOOM_DA_AREA)
    inteira = alto > maior * 1.02
    if inteira:
        h = max(h, 0.5 * w)  # uma faixa muito fina (uma linha de texto) vem com um pouco do que esta em volta
    else:
        h = min(alto, maior)
        w = h * prop
    w, h = min(w, regiao[2]), min(h, regiao[3])
    x = min(max(meio[0] - w / 2, regiao[0]), regiao[0] + regiao[2] - w)
    y = min(max(meio[1] - h / 2, regiao[1]), regiao[1] + regiao[3] - h)
    return [x, y, w, h], inteira


def enquadrar(m: dict, src_w: int, src_h: int, cfg: dict, camera=None, jogo=None) -> dict:
    """O que aparece em cada momento do Short: {"corte": [trechos], "abertura": trecho ou None}. trecho = {"a", "b" (segundos
    desde o comeco do corte no video original; o ultimo vai ate o fim do final), "jeito" ("reacao" = camera em cima; "jogo";
    "desfocado"), "janela" [x, y, w, h] do jogo, "inteira"}. A troca e em corte seco, entre duas palavras (os tempos do
    plano ja sao assim)."""
    p, ini, dur = m["plano"], m["ini"], m["fim"] - m["ini"]
    fim, jeito = dur + m["final"], p["enquadramento"]["jeito"]
    if jeito == "desfocado":
        um = {"a": 0.0, "b": fim, "jeito": jeito, "janela": None, "inteira": False}
        return {"corte": [um], "abertura": um if m["abertura"] else None}
    regiao = jogo or [0.0, 0.0, 1.0, 1.0]
    alto = {"jogo": ALT, "reacao": ALT - int(cfg.get("altura_camera", 600)) // 2 * 2}
    prop = {k: LARG / v * src_h / src_w for k, v in alto.items()}
    foco = p["foco"]
    if foco and camera and _parte_da_camera([foco[0] - 0.001, foco[1] - 0.001, 0.002, 0.002], camera) > 0:
        foco = None  # o Claude apontou para o rosto, que ja aparece em cima
    para_o_rosto = p["reacao_em"] if jeito == "jogo" and camera else None
    if para_o_rosto is not None:  # um zoom no rosto, antes disso, adianta a troca (senao o rosto nem estaria na tela)
        zooms = [e["tempo"] for e in p["efeitos"] if e["ligado"] and e["no_rosto"] and not e["congela"]]
        cedo = [t for t in zooms if p["virada"] is not None and p["virada"] - 0.3 <= t < para_o_rosto]
        para_o_rosto = min([para_o_rosto, *cedo])
    foco_em, area_em = p.get("foco_em", ini), p["area_em"] if p["area"] else None
    if foco:
        x, y, w, h = _janela(foco, regiao, prop["reacao" if jeito == "reacao" else "jogo"], camera)
        if x + 0.12 * w <= 0.5 <= x + 0.88 * w and y + 0.12 * h <= 0.5 <= y + 0.88 * h:
            foco_em = ini  # o meio da tela (onde o jogador mira) aparece junto: um recorte so
    if area_em and para_o_rosto is not None:
        area_em = [area_em[0], min(area_em[1], para_o_rosto)]

    def estado(t: float) -> tuple:
        como = "reacao" if jeito == "reacao" or (para_o_rosto is not None and t >= para_o_rosto) else "jogo"
        if area_em and area_em[0] <= t < area_em[1]:
            perto = _janela_da_area(p["area"], regiao, prop[como])
            if perto:
                return como, perto[0], perto[1]
        return como, _janela(foco if foco and t >= foco_em else None, regiao, prop[como], camera), False

    marcas = [t - ini for t in (foco_em if foco else None, *(area_em or ()), para_o_rosto) if t is not None]
    pontos = sorted({0.0, *(round(t, 3) for t in marcas if 0 < t < dur)})
    lista = [[a, b, estado(ini + a)] for a, b in zip(pontos, [*pontos[1:], fim])]
    k = 0
    while k < len(lista) and len(lista) > 1:  # curto demais para o olho: o vizinho ocupa o lugar
        if lista[k][1] - lista[k][0] >= TRECHO_MINIMO and (k == 0 or lista[k][2] != lista[k - 1][2]):
            k += 1
            continue
        if k + 1 < len(lista) and lista[k][1] - lista[k][0] < TRECHO_MINIMO:
            lista[k + 1][0] = lista[k][0]
        else:
            lista[max(0, k - 1)][1] = lista[k][1]
        del lista[k]
        k = 0

    def trecho(a, b, e):
        return {"a": a, "b": b, "jeito": e[0], "janela": [round(v, 4) for v in e[1]], "inteira": e[2]}

    abertura = trecho(0.0, m["abertura"][1], estado(m["abertura"][0] + m["abertura"][1] / 2)) if m["abertura"] else None
    return {"corte": [trecho(*x) for x in lista], "abertura": abertura}


def camera_em_cima(m: dict, quadros: dict) -> list:
    """[(inicio, fim)] no tempo do Short em que a camera esta em cima: a legenda fica em outro lugar."""
    abertura, D = m["abertura"], m["D"]
    antes = abertura[1] - D if abertura else 0.0
    out = [(0.0, antes + D / 2)] if abertura and quadros["abertura"]["jeito"] == "reacao" else []
    for q in quadros["corte"]:
        if q["jeito"] == "reacao":
            fim = m["total"] + 1 if q is quadros["corte"][-1] else antes + _no_corte(q["b"], m)
            out.append((antes + (_no_corte(q["a"], m) if q["a"] else D / 2 if abertura else 0.0), fim))
    return out


def _no_quadro(ponto: list, q: dict, topo: float) -> list | None:
    """Um ponto da tela original -> onde ele aparece no Short (0 a 1), ou None se esta fora do recorte."""
    x, y, w, h = q["janela"]
    px, py = (ponto[0] - x) / w, (ponto[1] - y) / h
    return [round(px, 4), round(topo + (1 - topo) * py, 4)] if 0.02 < px < 0.98 and 0.02 < py < 0.98 else None


def efeitos_no_short(m: dict, quadros: dict, cfg: dict) -> list:
    """Os efeitos ligados, prontos para o efeitos_video.grafo: no tempo do Short (sem a velocidade) e na tela dele. O zoom no
    rosto mira o meio da camera, que esta em cima; o zoom no jogo mira o foco e nao puxa a camera junto. Nenhum passa por
    cima de uma troca de enquadramento, nem do final. A imagem parada nao esta aqui: ela e outra conta (m["congela"]).
    """
    from shorts.audio_short import tempo_no_short

    cat, out, corte = aprendido.no_catalogo(efeitos_video.catalogo(), m["plano"]), [], quadros["corte"]
    topo = (int(cfg.get("altura_camera", 600)) // 2 * 2) / ALT
    antes = m["abertura"][1] - m["D"] if m["abertura"] else 0.0
    T = m["total"] - m["final"]
    for e in m["plano"]["efeitos"]:
        t = tempo_no_short(e["tempo"], m)
        if not e["ligado"] or e["congela"] or t is None or e["tipo"] not in cat["efeitos"]:
            continue
        inicios = [antes + _no_corte(q["a"], m) for q in corte]
        k = max(0, bisect_right(inicios, t + 0.02) - 1)
        if e["no_rosto"] and corte[k]["jeito"] != "reacao":
            if k + 1 == len(corte) or corte[k + 1]["jeito"] != "reacao" or inicios[k + 1] - t > 1.0:
                continue  # o rosto nao esta na tela nessa hora
            k, t = k + 1, inicios[k + 1]
        q = corte[k]
        com_camera = q["jeito"] == "reacao"
        if q["inteira"] or (e["tipo"] == "contexto" and q["janela"] and q["janela"][3] < 0.65):
            continue  # o mapa ou o menu ja esta de perto
        fim = next((a for a, x in zip(inicios[k + 1 :], corte[k + 1 :])
                    if not (e["no_rosto"] and x["jeito"] == "reacao")), T)  # fmt: skip
        camera = [0.0, 0.0, 1.0, round(topo, 4)] if com_camera else None
        zoom = float(cat["efeitos"][e["tipo"]].get("zoom", 1.0))
        meio = [0.5, topo + (1 - topo) / 2 if com_camera else 0.5]
        acao = None
        if not e["no_rosto"]:
            foco = m["plano"]["foco"]
            acao = (_no_quadro(foco, q, topo if com_camera else 0.0) if foco and q["janela"] else None) or meio
            if com_camera:  # o alvo vai para o meio do jogo, e nada da camera entra na parte de baixo
                acao[1] = max(acao[1] - topo / 2 / zoom, topo * (1 - 1 / zoom) + 0.5 / zoom)
        pronto = efeitos_video.montar(e["tipo"], t, cat, min(fim, T), camera, acao, reacao=e["no_rosto"])
        if pronto:
            out.append(pronto)
    return out


def _no_corte(t: float, m: dict) -> float:
    from shorts.audio_short import no_corte

    return no_corte(t, m)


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
        if e["ligado"] and e["tipo"] == "raiva":  # a palavra da raiva tambem fica maior na legenda
            p["gritos"] = [*p["gritos"], [e["tempo"], e["tempo"] + 1.0]]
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
            quadro = _enquadramento(c, areas(pasta, cfg)[0], do_trecho.get("foco"), do_trecho.get("area"), cfg)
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
        m["plano"] = aplicar(m["plano_base"], meu, bool(areas(pasta, cfg)[0]))
        for e in m["plano"]["efeitos"]:  # a imagem so para onde cabe, mesmo que o dono tenha ligado esse efeito
            e["ligado"] = e["ligado"] and (not e["congela"] or _cabe_parar(e["tempo"] - ini, m))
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
               if e["ligado"] and e["congela"]]  # fmt: skip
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
    if cfg.get("layout", "camera") == "camera" and not areas(pasta, cfg)[0]:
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
            "Este Short é de uma versão anterior do Studio. Clique em “Refazer com a montagem nova” para poder mudar."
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
            if valor == "reacao" and not areas(pasta, cfg)[0]:
                raise ValueError("Marque a câmera primeiro (Marcar câmera): sem ela, só dá para mostrar o jogo.")
            _guardar(meu, "enquadramento", valor, "")
        elif chave == "abertura":
            if not base["abertura"]:
                raise ValueError("Este corte não tem gancho: ele já abre direto na ação.")
            _guardar(meu, "abertura", bool(valor), base["abertura"]["ligada"])
        elif chave == "efeito":
            quais = {e["id"]: e for e in base["efeitos"]}
            efeito = quais.get(valor.get("id")) if isinstance(valor, dict) else None
            if not efeito:
                raise ValueError("Esse efeito não existe mais neste Short.")
            if valor.get("ligado") and efeito["congela"] and not _cabe_parar(efeito["tempo"] - m["ini"], m):
                raise ValueError("Aqui não dá para parar a imagem: é bem na ponta do corte.")
            dele = dict(meu.get("efeitos") or {})
            _guardar(dele, valor["id"], bool(valor.get("ligado")), efeito["ligado"])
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
