# CATALOGO UNICO DE EFEITOS (Plano Qualidade): o que cada efeito faz na imagem, no som e na musica, quando ele pode
# entrar e os filtros do ffmpeg. Shorts, episodio, melhores momentos de serie e retrospectiva usam o mesmo catalogo.
#   - Os numeros ficam em padrao/efeitos_video.json; o que o dono mudar vai para o efeitos_video.json das
#     configuracoes dele (so o que mudou). Cada efeito tem "ligado", intensidade, duracao e teto.
#   - Um efeito so entra com DOIS sinais de acordo (som + fala, som + tela...) ou com o marcador do dono (aprovar).
#     Na duvida, nenhum: a reacao boa se sustenta sozinha.
#   - Zoom no jogo nao corta o rosto: a camera fica parada no lugar dela, sem zoom e sem cor (geral.camera_fixa).
#   - O zoom usa o filtro "perspective" ligado so na janela do efeito. Medido em 1080p (testes/medir_zoom.py): o
#     zoompan de antes variava 3,7 px por passo e chegava a voltar 1,3 px (a imagem tremia); este varia 0,08 px.
# Aqui so se decide e se montam os filtros; quem roda o ffmpeg e cada motor.
import copy
import json
import re
import unicodedata
from bisect import bisect_left, bisect_right
from fractions import Fraction

from nucleo.comum import PASTA_CONFIG, PASTA_PADRAO, gravar_json

ARQUIVO = "efeitos_video.json"
MODOS = ("soco", "corte", "lento")  # soco = entra rapido; corte = ja aparece grande; lento = aproxima devagar
CORES = ("vermelho", "azul", "preto_e_branco", "vinheta")
FOCOS = ("rosto", "acao", "centro", "auto")
PERTO_SOM, PERTO_TELA, PERTO_FALA, PERTO_MARCA = 2.5, 3.0, 4.0, 10.0  # segundos em volta do efeito
CAMERA_GRANDE = 0.35  # camera maior que isso (parte da tela) e a propria cena: nao fica parada no zoom

DURA_MIN = 0.3  # efeito mais curto que isso nem da para ver: nao entra

_CAMPOS_NUMERO = {"zoom": (1.0, 2.0), "dura": (DURA_MIN, 10.0), "tremor": (0.0, 0.05), "tremor_s": (0.0, 1.0),
                  "cor_forca": (0.0, 1.0), "congela": (0.0, 2.0), "sobe_s": (0.1, 10.0), "entrada": (0.03, 1.0),
                  "saida": (0.0, 1.0), "som_db": (-40.0, 0.0), "a_cada_min": (0.0, 60.0)}  # fmt: skip
_GERAL_NUMERO = {"sinais_minimos": (1, 3), "entrada": (0.03, 1.0), "som_repete_s": (0.0, 3600.0), "distancia_s": (0.0, 600.0),
                 "short_efeitos": (0, 10), "short_sons": (0, 10)}  # fmt: skip


# --------------------------------------------------------------------------- o catalogo


def _ler(arq) -> dict:
    try:
        dados = json.loads(arq.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _dicionario(x) -> dict:
    return x if isinstance(x, dict) else {}


def _na_faixa(campos: dict, faixas: dict, fabrica: dict):
    """Os numeros de "campos" dentro da faixa; o que nao e numero volta ao valor que vem com o Studio."""
    for campo, (minimo, maximo) in faixas.items():
        if campo not in campos:
            continue
        for valor in (campos[campo], fabrica.get(campo)):
            try:
                campos[campo] = min(maximo, max(minimo, float(valor)))
                break
            except (TypeError, ValueError):
                continue
        else:
            campos.pop(campo)
        if campo in campos and isinstance(minimo, int):
            campos[campo] = int(campos[campo])


def catalogo() -> dict:
    """{"geral": {...}, "efeitos": {tipo: {...}}}: o que vem com o Studio + o que o dono mudou neste PC. Valor fora
    da faixa volta para dentro dela, e texto no lugar de numero volta ao de fabrica (um erro no arquivo nao para o video)."""
    base = _ler(PASTA_PADRAO / ARQUIVO)
    fabrica = {"geral": _dicionario(base.get("geral")), "efeitos": _dicionario(base.get("efeitos"))}
    out = copy.deepcopy(fabrica)
    if PASTA_CONFIG != PASTA_PADRAO:
        mudou = _ler(PASTA_CONFIG / ARQUIVO)
        out["geral"].update(_dicionario(mudou.get("geral")))
        for tipo, campos in _dicionario(mudou.get("efeitos")).items():
            if tipo in out["efeitos"] and isinstance(campos, dict):
                out["efeitos"][tipo].update(campos)
    _na_faixa(out["geral"], _GERAL_NUMERO, fabrica["geral"])
    for tipo, e in out["efeitos"].items():
        _na_faixa(e, _CAMPOS_NUMERO, fabrica["efeitos"][tipo])
        e["modo"] = e.get("modo") if e.get("modo") in MODOS else fabrica["efeitos"][tipo].get("modo", "soco")
    return out


def salvar(mudancas: dict):
    """Grava o que o dono mudou: {"geral": {...}, "efeitos": {tipo: {campo: valor}}} (so os campos que mudaram)."""
    arq = PASTA_CONFIG / ARQUIVO
    dados = _ler(arq) or {"versao": 1}
    dados.setdefault("geral", {}).update(mudancas.get("geral") or {})
    efeitos = dados.setdefault("efeitos", {})
    for tipo, campos in (mudancas.get("efeitos") or {}).items():
        efeitos.setdefault(tipo, {}).update(campos)
    PASTA_CONFIG.mkdir(parents=True, exist_ok=True)
    gravar_json(arq, dados)


# o que a tela Configuracoes > Efeitos deixa mudar em cada efeito (campo: menor, maior) e no geral
DA_TELA = {"zoom": (1.02, 1.6), "dura": (0.3, 8.0), "a_cada_min": (0.0, 60.0), "som_db": (-30.0, 0.0)}
GERAL_DA_TELA = {"sinais_minimos": (1, 3), "short_efeitos": (0, 3), "short_sons": (0, 3)}
_NO_FOCO = {"rosto": "no rosto", "acao": "na ação do jogo", "centro": "no meio da tela", "auto": "na ação ou no rosto"}
_NA_COR = {"vermelho": "fica avermelhado", "azul": "perde a cor e fica azulado",
           "preto_e_branco": "fica preto e branco", "vinheta": "escurece as bordas"}  # fmt: skip
_NA_MUSICA = {"corta": "a música corta", "para": "a música para", "piano": "entra um piano", "tensa": "entra uma música tensa",
              "entra": "a música entra", "abaixa": "a música abaixa", "silencio_antes": "um silêncio curto antes"}  # fmt: skip
_NOS_SINAIS = {"grito": "grito", "risada": "risada", "susto": "susto", "comemoracao": "comemoração", "choro": "choro",
               "silencio": "silêncio", "silencio_explosao": "silêncio seguido de barulho"}  # fmt: skip


def _virgula(numero) -> str:
    return f"{float(numero):g}".replace(".", ",")


def descrever(e: dict) -> str:
    """O que o efeito faz, em uma frase ("Entra rápido no rosto (1,25x) por 1 s, com tremor...")."""
    onde, dura, partes = _NO_FOCO.get(e.get("foco"), "no meio da tela"), f"por {_virgula(e.get('dura', 1))} s", []
    if e.get("congela"):
        partes.append(f"congela a imagem por {_virgula(e['congela'])} s")
    elif float(e.get("zoom", 1)) > 1.001:
        jeito = {"soco": "entra rápido", "corte": "corta direto para perto", "lento": "aproxima devagar"}[e["modo"]]
        partes.append(f"{jeito} {onde} ({_virgula(e['zoom'])}x) {dura}")
    if e.get("tremor") and e.get("tremor_s"):
        partes.append("com um tremor curto")
    if e.get("cor") in _NA_COR and float(e.get("cor_forca", 0)) > 0:
        partes.append(_NA_COR[e["cor"]])
    if e.get("musica") in _NA_MUSICA:
        partes.append(_NA_MUSICA[e["musica"]])
    frase = ", ".join(partes) or "não mexe na imagem"
    return frase[0].upper() + frase[1:] + "."


def para_tela() -> dict:
    """O catalogo do jeito que a tela e a ponte mostram: cada efeito com o que faz, o que confirma, os numeros que da
    para mudar e se o dono ja mudou alguma coisa nele."""
    cat, mudou = catalogo(), {}
    if PASTA_CONFIG != PASTA_PADRAO:
        mudou = _ler(PASTA_CONFIG / ARQUIVO).get("efeitos") or {}
    lista = []
    for tipo, e in cat["efeitos"].items():
        numeros = {c: e[c] for c in DA_TELA if c in e}
        if float(e.get("zoom", 1)) <= 1.001:
            numeros.pop("zoom", None)
        if not e.get("som"):
            numeros.pop("som_db", None)
        lista.append({"tipo": tipo, "nome": e.get("nome", tipo), "ligado": bool(e.get("ligado", True)),
                      "faz": descrever(e), "nao_usar": e.get("nao_usar", ""), "som": e.get("som", ""),
                      "sinais": [_NOS_SINAIS.get(s, s) for s in e.get("combina") or []], "numeros": numeros,
                      "mudou": bool(mudou.get(tipo))})  # fmt: skip
    geral = {k: cat["geral"].get(k) for k in GERAL_DA_TELA}
    return {"efeitos": lista, "geral": geral, "limites": DA_TELA, "limites_geral": GERAL_DA_TELA,
            "da_para_voltar": PASTA_CONFIG != PASTA_PADRAO}  # fmt: skip


def mudar(tipo: str, campo: str, valor):
    """O dono mexeu num efeito pela tela (ou no "geral"). RuntimeError com a frase para ele se o valor nao servir."""
    limites = GERAL_DA_TELA if tipo == "geral" else DA_TELA
    if tipo != "geral" and tipo not in catalogo()["efeitos"]:
        raise RuntimeError("Esse efeito não existe.")
    if tipo != "geral" and campo == "ligado":
        return salvar({"efeitos": {tipo: {"ligado": bool(valor)}}})
    if campo not in limites:
        raise RuntimeError("Esse ajuste não existe.")
    menor, maior = limites[campo]
    try:
        numero = float(str(valor).replace(",", "."))
    except ValueError:
        raise RuntimeError("Use só números.") from None
    if not menor <= numero <= maior:
        raise RuntimeError(f"Use um número de {_virgula(menor)} a {_virgula(maior)}.")
    if tipo == "geral":
        return salvar({"geral": {campo: int(numero)}})
    return salvar({"efeitos": {tipo: {campo: round(numero, 3)}}})


def voltar_ao_padrao(tipo: str):
    """Esquece o que o dono mudou neste efeito (vale o que vem com o Studio)."""
    if PASTA_CONFIG == PASTA_PADRAO:
        raise RuntimeError("No modo desenvolvedor, o padrão é este próprio arquivo: não tem para o que voltar.")
    dados = _ler(PASTA_CONFIG / ARQUIVO)
    if (dados.get("efeitos") or {}).pop(tipo, None) is not None:
        gravar_json(PASTA_CONFIG / ARQUIVO, dados)


# --------------------------------------------------------------------------- quando pode entrar


def _simples(texto) -> str:
    t = unicodedata.normalize("NFD", str(texto or "").lower())
    return re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn"))


def _no_intervalo(lista: list, a: float, b: float) -> list:
    """Os eventos ({"inicio", "fim"}, em ordem de inicio) que encostam em [a, b]."""
    k = bisect_right([float(e["inicio"]) for e in lista], b)
    return [e for e in lista[max(0, k - 50) : k] if float(e.get("fim", e["inicio"])) >= a]


def fala_perto(prova: str, palavras: list, t: float, perto: float = PERTO_FALA) -> bool:
    """A frase que o Claude deu como prova foi mesmo dita perto deste instante? (nao vale inventar a frase)
    palavras = [(inicio, fim, texto)] em ordem."""
    alvo = [w for w in _simples(prova).split() if len(w) > 1]
    if not alvo:
        return False
    k = bisect_left([w[0] for w in palavras], t - perto)
    ditas = set()
    while k < len(palavras) and palavras[k][0] <= t + perto:
        ditas.update(_simples(palavras[k][2]).split())
        k += 1
    return sum(1 for w in alvo if w in ditas) >= max(1, round(0.6 * len(alvo)))


def sinais(pedido: dict, contexto: dict, cat: dict) -> list:
    """O que confirma este efeito perto do instante dele: "marcador", "som", "fala", "tela".
    contexto = {"eventos": [...], "palavras": [(i, f, texto)], "marcadores": [segundos], "tela": [{"tempo",
    "visivel"}]} (o que faltar nao confirma nada)."""
    t, e = float(pedido["tempo"]), cat["efeitos"].get(pedido.get("tipo")) or {}
    out = []
    marcas = contexto.get("marcadores") or []
    k = bisect_left(marcas, t - PERTO_MARCA)
    if k < len(marcas) and marcas[k] <= t + PERTO_MARCA:
        out.append("marcador")
    combina = set(e.get("combina") or [])
    if any(
        ev.get("tipo") in combina for ev in _no_intervalo(contexto.get("eventos") or [], t - PERTO_SOM, t + PERTO_SOM)
    ):
        out.append("som")
    if pedido.get("prova") and fala_perto(pedido["prova"], contexto.get("palavras") or [], t):
        out.append("fala")
    if any(x.get("visivel") for x in _telas_perto(contexto, t)):
        out.append("tela")
    return out


def _telas_perto(contexto: dict, t: float) -> list:
    """O que o Claude viu na tela perto deste instante ([{"tempo", "visivel", "violencia"}], em ordem de tempo)."""
    telas = contexto.get("tela") or []
    k = bisect_left([float(x["tempo"]) for x in telas], t - PERTO_TELA)
    return [x for x in telas[k : k + 20] if float(x["tempo"]) <= t + PERTO_TELA]


def aprovar(pedidos: list, contexto: dict, cat: dict, produto: str = "longo") -> tuple:
    """Dos efeitos pedidos ({"tipo", "tempo", "prova"?, "tempo_video"?}), quais entram: (aceitos, recusados), os dois
    com "sinais" e os recusados com "motivo". Regras: ligado; nada em cena de violencia grafica; dois sinais de acordo
    (o marcador do dono vale por dois); distancia minima; no Short, so os N mais confirmados; no longo, 1 a cada
    "a_cada_min" por tipo. "tempo" e o tempo na live (onde estao os sinais); "tempo_video", quando existe, e o do video
    final (onde contam os tetos)."""
    geral = cat["geral"]
    minimo, distancia = int(geral.get("sinais_minimos", 2)), float(geral.get("distancia_s", 4))
    aceitos, recusados, fila = [], [], []
    for k, p in enumerate(pedidos):
        e = cat["efeitos"].get(p.get("tipo"))
        p = {**p, "sinais": [], "_t": float(p.get("tempo_video", p["tempo"]))}
        if not e:
            recusados.append({**p, "motivo": "efeito que não existe no catálogo"})
        elif not e.get("ligado", True):
            recusados.append({**p, "motivo": "este efeito está desligado"})
        elif any(x.get("violencia") for x in _telas_perto(contexto, float(p["tempo"]))):
            recusados.append({**p, "motivo": "cena de violência gráfica: nunca realçar"})
        else:
            p["sinais"] = sinais(p, contexto, cat)
            peso = len(p["sinais"]) + ("marcador" in p["sinais"])
            if peso < minimo:
                recusados.append({**p, "motivo": "só um sinal confirma" if peso else "nada confirma este momento"})
            else:
                fila.append((-peso, k, p, e))
    maximo = int(geral.get("short_efeitos", 2)) if produto == "short" else None
    for _peso, _k, p, e in sorted(fila, key=lambda x: x[:2]):
        espera = 0.0 if produto == "short" else float(e.get("a_cada_min", 0)) * 60
        if maximo is not None and len(aceitos) >= maximo:
            motivo = f"já tem {maximo} efeitos neste Short"
        elif any(abs(p["_t"] - o["_t"]) < distancia for o in aceitos):
            motivo = "muito perto de outro efeito"
        elif any(o["tipo"] == p["tipo"] and abs(p["_t"] - o["_t"]) < espera for o in aceitos):
            motivo = f"passaria de 1 a cada {e.get('a_cada_min'):g} min"
        else:
            aceitos.append(p)
            continue
        recusados.append({**p, "motivo": motivo})

    def limpo(lista):
        return [{k: v for k, v in p.items() if k != "_t"} for p in sorted(lista, key=lambda p: p["_t"])]

    return limpo(aceitos), limpo(recusados)


def sons_dos_efeitos(
    aceitos: list, palavras: list, cat: dict, produto: str = "longo", duracao_som=0.7
) -> list:
    """Os sons dos efeitos: [{"tempo", "categoria", "db"}]. Nenhum em cima de fala; o mesmo som so volta depois de
    "som_repete_s" (60 s); no Short, no maximo "short_sons". duracao_som: segundos, ou uma funcao(categoria) que diz."""
    geral = cat["geral"]
    repete, inicios, out = float(geral.get("som_repete_s", 60)), [w[0] for w in palavras], []
    for p in aceitos:
        e = cat["efeitos"].get(p["tipo"]) or {}
        som, t = str(e.get("som") or ""), float(p["tempo"])
        if not som or (produto == "short" and len(out) >= int(geral.get("short_sons", 3))):
            continue
        k = bisect_left(inicios, t + (duracao_som(som) if callable(duracao_som) else duracao_som))
        if k and palavras[k - 1][1] > t + 0.05:  # alguem esta falando em cima do som
            continue
        if any(o["categoria"] == som and t - o["tempo"] < repete for o in out):
            continue
        out.append({"tempo": round(t, 3), "categoria": som, "db": float(e.get("som_db", -10))})
    return out


# --------------------------------------------------------------------------- o efeito pronto para virar filtro


def ponto(foco: str, camera=None, acao=None, reacao: bool = False) -> list:
    """Onde o zoom mira, de 0 a 1 na largura e na altura: o rosto (centro da camera), a acao ou o meio da tela.
    "auto": a acao, se alguem olhou a tela; senao o rosto na reacao forte; senao o meio."""

    def centro(area):
        x, y, w, h = (float(v) for v in area)
        return [round(min(1.0, max(0.0, x + w / 2)), 4), round(min(1.0, max(0.0, y + h / 2)), 4)]

    if foco == "auto":
        foco = "acao" if acao else "rosto" if reacao else "centro"
    try:
        if foco == "rosto" and camera:
            return centro(camera)
        if foco == "acao" and acao:
            return [round(min(1.0, max(0.0, float(v))), 4) for v in acao[:2]]
    except (TypeError, ValueError):
        pass
    return [0.5, 0.5]


def _na_tela(foco: list, zoom: float) -> list:
    """Em que lugar da tela (0 a 1) o ponto do foco aparece depois do zoom (perto da borda ele nao chega ao meio)."""
    out = []
    for f in foco:
        comeco = min(1 - 1 / zoom, max(0.0, f - 0.5 / zoom))
        out.append(round((f - comeco) * zoom, 4))
    return out


def montar(
    tipo: str,
    a: float,
    cat: dict,
    limite: float | None = None,
    camera=None,
    acao=None,
    reacao: bool = False,
    forca: float = 1.0,
) -> dict | None:
    """O efeito com todos os numeros resolvidos (entra na chave do cache do render: mudou o catalogo, refaz a peca).
    a = quando comeca na peca; limite = duracao da peca. None se nao couber (menos de 0,3 s)."""
    e, geral = cat["efeitos"][tipo], cat["geral"]
    b = a + float(e.get("dura", 1.0))
    a, b = max(0.0, a), b if limite is None else min(b, limite)
    if b - a < DURA_MIN:
        return None
    zoom = round(1 + (float(e.get("zoom", 1.0)) - 1) * forca, 4)
    foco = ponto(str(e.get("foco") or "centro"), camera, acao, reacao)
    out = {
        "tipo": tipo,
        "a": round(a, 3),
        "b": round(b, 3),
        "modo": e["modo"],
        "zoom": zoom,
        "entra": float(e.get("entrada", geral.get("entrada", 0.15))),
        "foco": foco,
    }
    if e["modo"] == "lento":
        out["sobe"] = round(min(float(e.get("sobe_s", b - a)), b - a), 3)
    if float(e.get("saida") or 0) and (limite is None or b < limite - 0.1):  # acabou junto com a cena: o corte ja esconde
        out["sai"] = round(min(float(e["saida"]), (b - a) / 3), 3)
    if e.get("tremor") and e.get("tremor_s"):
        out["tremor"], out["tremor_s"] = round(float(e["tremor"]) * forca, 5), float(e["tremor_s"])
    if e.get("cor") in CORES:
        out["cor"], out["cor_forca"] = e["cor"], round(float(e.get("cor_forca", 0.5)) * forca, 3)
        if e["cor"] in ("azul", "vinheta"):
            out["centro"] = _na_tela(foco, zoom)
    no_rosto = bool(camera) and foco == ponto("rosto", camera)
    if camera and zoom > 1.001 and not no_rosto and geral.get("camera_fixa", True):
        area = [round(float(v), 4) for v in camera]
        if area[2] * area[3] <= CAMERA_GRANDE:
            out["fixa"] = area
    return out


# --------------------------------------------------------------------------- filtros do ffmpeg


def zoom_perspective(f: dict, fps) -> str:
    """O zoom (com o tremor) de um efeito, ligado so de f["a"] a f["b"]. Fracao de pixel de verdade: nao treme."""
    fps = Fraction(fps)
    T = f"((in-1)*{fps.denominator}/{fps.numerator}-{f['a']:.4f})"
    amp = float(f["zoom"]) - 1
    if f["modo"] == "corte":
        E = "1"
    elif f["modo"] == "lento":
        E = f"(st(3,clip({T}/{max(0.05, float(f.get('sobe', 1))):.4f},0,1))*ld(3)*(3-2*ld(3)))"
    else:
        E = f"(1-pow(1-clip({T}/{max(0.01, float(f.get('entra', 0.15))):.4f},0,1),3))"
    if f.get("sai"):  # volta ao tamanho normal antes de desligar (zoom leve que sumia de uma vez dava um tranco)
        E += f"*(st(4,clip(({f['b'] - f['a']:.4f}-{T})/{float(f['sai']):.4f},0,1))*ld(4)*(3-2*ld(4)))"
    S, dura = float(f.get("tremor", 0)), float(f.get("tremor_s", 0))

    def canto(eixo: str, centro: float, onda: str) -> str:
        # 0 = o zoom deste quadro; 1 = o quanto a janela pode andar; 2 = a folga reservada para o tremor
        conta = f"st(0,1+{amp:.4f}*{E});st(1,{eixo}-{eixo}/ld(0));st(2,min({S:.5f}*W,ld(1)/2));"
        base = f"clip({centro:.4f}*{eixo}-{eixo}/ld(0)/2,ld(2),ld(1)-ld(2))"
        return conta + (f"clip({base}+ld(2)*{onda},0,ld(1))" if S and dura else base)

    def treme(hz: int, parte: float) -> str:
        return f"if(between({T},0,{dura:.3f}),{parte:g}*(1-{T}/{dura:.3f})*sin(2*PI*{hz}*{T}),0)" if S and dura else "0"

    fx, fy = f.get("foco") or (0.5, 0.5)
    X, Y = canto("W", float(fx), treme(13, 1)), canto("H", float(fy), treme(17, 0.6))
    return (f"perspective=x0='{X}':y0='{Y}':x1='{X}+W/ld(0)':y1='{Y}':x2='{X}':y2='{Y}+H/ld(0)':x3='{X}+W/ld(0)':"
            f"y3='{Y}+H/ld(0)':interpolation=cubic:sense=source:eval=frame:enable='{_janela(f)}'")  # fmt: skip


def _janela(f: dict) -> str:
    return f"between(t,{f['a']:.4f},{f['b'] - 0.0001:.4f})"


def filtros_de_cor(f: dict) -> list:
    """A cor do efeito (vermelho da raiva, azul da tristeza, preto e branco), so na janela dele. So entram filtros
    que trabalham em YUV: os de RGB (colorbalance, rgbashift) convertem a peca INTEIRA e tiram a cor fina ate de fora
    do efeito (medido: diferenca de ate 25 em 255). A vinheta fica em _vinheta."""
    k, on = float(f.get("cor_forca", 0)), f"enable='{_janela(f)}'"
    if k <= 0:
        return []
    if f.get("cor") == "vermelho":
        px = max(1, round(4 * k))
        curto = f"enable='between(t,{f['a']:.4f},{min(f['a'] + 0.4, f['b'] - 0.0001):.4f})'"
        return [
            f"eq=contrast={1 + 0.2 * k:.3f}:saturation={1 + 0.3 * k:.3f}:gamma_r={1 + 0.3 * k:.3f}"
            f":gamma_g={1 - 0.1 * k:.3f}:gamma_b={1 - 0.1 * k:.3f}:{on}",
            f"chromashift=crh={px}:cbh={-px}:{curto}",
        ]
    if f.get("cor") == "azul":  # entra aos poucos, junto com a aproximacao
        sobe = f"clip((t-{f['a']:.4f})/{_entrada_da_cor(f):.3f},0,1)"
        return [
            f"hue=s='1-{0.85 * k:.3f}*{sobe}':{on}",
            f"eq=eval=frame:gamma_b='1+{0.18 * k:.3f}*{sobe}':gamma_r='1-{0.06 * k:.3f}*{sobe}':{on}",
        ]
    if f.get("cor") == "preto_e_branco":
        return [f"hue=s={1 - k:.3f}:{on}"]
    return []


def _entrada_da_cor(f: dict) -> float:
    return max(0.1, min(1.0, 0.4 * (f["b"] - f["a"])) if f["modo"] == "lento" else 0.15)


def _vinheta(f: dict, L: int, A: int, fps, saida: str) -> str:
    """A borda escura, com o claro em volta do FOCO (o "vignette" do ffmpeg e sempre no meio e apagava a camera do
    canto). E uma mascara pequena, calculada uma vez so e ampliada."""
    cx, cy = f.get("centro") or (0.5, 0.5)
    lp, ap, prop = max(16, L // 12 * 2), max(16, A // 12 * 2), L / A
    longe = ((max(cx, 1 - cx) * prop) ** 2 + max(cy, 1 - cy) ** 2) ** 0.5
    d = f"(hypot((X/W-{cx:.4f})*{prop:.4f},Y/H-{cy:.4f})/{longe:.4f})"
    n = max(1, round((f["b"] - f["a"]) * float(Fraction(fps))) + 1)
    return (
        f"color=c=black:s={lp}x{ap}:r=1:d=1,format=yuva420p,"
        f"geq=lum=0:cb=128:cr=128:a='255*{0.8 * float(f['cor_forca']):.3f}*"
        f"(st(0,clip(({d}-0.25)/0.75,0,1))*ld(0)*(3-2*ld(0)))',"
        f"loop=loop={n}:size=1,settb=1/90000,setpts=(N/({fps})+{f['a']:.4f})/TB,"
        f"fade=t=in:st={f['a']:.4f}:d={_entrada_da_cor(f):.3f}:alpha=1,scale={L}:{A}[{saida}]"
    )


def congelar(entrada: str, saida: str, t: float, dura: float, fps, nome: str = "cg") -> str:
    """O pedaco do -filter_complex que para a imagem no instante t por `dura` segundos, em preto e branco, e depois
    segue de onde parou. O video fica `dura` segundos mais longo: o som tem que ganhar o mesmo tempo."""
    fim = f"trim=start={t:.4f},setpts=PTS-STARTPTS"
    return (f"[{entrada}]split=3[{nome}a][{nome}b][{nome}c];[{nome}a]trim=end={t:.4f},setpts=PTS-STARTPTS[{nome}1];"
            f"[{nome}b]trim=start={t:.4f}:duration={1.5 / float(Fraction(fps)):.4f},setpts=PTS-STARTPTS,"
            f"select='eq(n,0)',tpad=stop_mode=clone:stop_duration={dura:.4f},trim=end={dura:.4f},fps={fps},"
            f"hue=s=0[{nome}2];[{nome}c]{fim}[{nome}3];"
            f"[{nome}1][{nome}2][{nome}3]concat=n=3:v=1:a=0[{saida}]")  # fmt: skip


def grafo(entrada: str, saida: str, lista: list, L: int, A: int, fps, nome: str = "ef") -> str:
    """O pedaco do -filter_complex que leva [entrada] (ja em LxA) para [saida] com os efeitos da lista. Cada um so
    trabalha na janela dele; fora dela a imagem passa intacta."""
    atual, out = entrada, []
    for k, f in enumerate(lista):
        eu = f"{nome}{k}"
        cadeia = [zoom_perspective(f, fps)] if float(f.get("zoom", 1)) > 1.001 else []
        cadeia += filtros_de_cor(f)
        fixa, on = f.get("fixa"), f"enable='{_janela(f)}'"
        if fixa:
            x, y, w, h = fixa
            cw, ch = max(2, round(w * L) // 2 * 2), max(2, round(h * A) // 2 * 2)
            cx, cy = min(L - cw, round(x * L) // 2 * 2), min(A - ch, round(y * A) // 2 * 2)
            # na copia que vai crescer a camera e apagada (delogo = pinta com o que esta em volta): sem isso ela
            # aparecia por tras da camera parada, como uma sombra maior. A folga cobre a area marcada um pouco errada
            folga = max(2, round(0.01 * L))
            x1, y1 = max(1, cx - folga), max(1, cy - folga)
            x2, y2 = min(L - 1, cx + cw + folga), min(A - 1, cy + ch + folga)
            cadeia.insert(0, f"delogo=x={x1}:y={y1}:w={x2 - x1}:h={y2 - y1}:{on}")
            out.append(f"[{atual}]split[{eu}j][{eu}k]")
            atual = f"{eu}j"
        out.append(f"[{atual}]{','.join(cadeia) or 'null'}[{eu}z]")
        atual = f"{eu}z"
        if f.get("centro") and float(f.get("cor_forca", 0)) > 0:
            out += [_vinheta(f, L, A, fps, f"{eu}m"), f"[{atual}][{eu}m]overlay=0:0:eof_action=pass:{on}[{eu}v]"]
            atual = f"{eu}v"
        if fixa:
            out += [f"[{eu}k]crop={cw}:{ch}:{cx}:{cy}[{eu}c]", f"[{atual}][{eu}c]overlay={cx}:{cy}:{on}[{eu}f]"]
            atual = f"{eu}f"
    out.append(f"[{atual}]null[{saida}]")
    return ";".join(out)


# --------------------------------------------------------------------------- o nivel de zoeira

# Quanto o video brinca. NAO e outro catalogo: sao multiplicadores dos tetos que ja existem (mm_teto_*_min no config.json e o
# "a_cada_min" da falha no catalogo). 2 = metade das vezes; 1 = como sempre; None = nenhum. Todo efeito continua precisando de uma
# reacao no lugar: o nivel so muda quantos cabem.
ZOEIRA = {
    "leve": {"nome": "Leve", "frase": "Calmo: poucos zooms, sem memes e sem transição diferente.",
             "zoom_min": 2.0, "camera_min": 2.0, "flash_min": None, "meme_min": None, "pb_min": 10 / 6, "piada_min": None},
    "normal": {"nome": "Normal", "frase": "O de todo dia: até um zoom por minuto e um meme a cada 4 minutos.",
               "zoom_min": 1.0, "camera_min": 1.0, "flash_min": 1.0, "meme_min": 1.0, "pb_min": 1.0, "piada_min": None},
    "doido": {"nome": "Doido", "frase": "Para vídeo raro: até 3 zooms por minuto, meme a cada minuto e meio e transição na piada.",
              "zoom_min": 1 / 3, "camera_min": 0.5, "flash_min": 1 / 3, "meme_min": 0.375, "pb_min": 0.5, "piada_min": 1.0},
}  # fmt: skip
ZOEIRA_PADRAO = "normal"


def niveis_de_zoeira(episodio: bool = False) -> list:
    """Para a tela: [{"nivel", "nome", "frase", "padrao"}], do mais calmo ao mais doido. episodio = a pergunta e de um episodio de
    serie: "doido" nem aparece."""
    return [{"nivel": n, "nome": d["nome"], "frase": d["frase"], "padrao": n == ZOEIRA_PADRAO}
            for n, d in ZOEIRA.items() if not (episodio and n == "doido")]  # fmt: skip


def nivel_da_zoeira(pasta, perfil: dict | None = None, cfg: dict | None = None) -> str:
    """O nivel deste projeto: o do pedido dele; sem resposta la, o que a serie lembra; sem nada, "normal". "doido" so vale quando
    o dono pediu NESTE projeto (a memoria da serie nao repete sozinha) e nunca num episodio de serie."""
    from nucleo import pedido

    d = pedido.valendo(pasta, cfg) or {}
    do_pedido, da_serie = d.get("zoeira"), (perfil or {}).get("zoeira")
    if do_pedido in ZOEIRA:
        return ZOEIRA_PADRAO if do_pedido == "doido" and d.get("tipo") == "episodio" else do_pedido
    return da_serie if da_serie in ZOEIRA and da_serie != "doido" else ZOEIRA_PADRAO


def com_zoeira(conf: dict, nivel: str) -> dict:
    """Os numeros do roteiro (roteiro_melhores.config_roteiro) com os tetos deste nivel. Teto None = nenhum. Em "normal" os
    numeros de sempre nao mudam."""
    nivel = nivel if nivel in ZOEIRA else ZOEIRA_PADRAO
    out = {**conf, "zoeira": nivel}
    for chave, vezes in ZOEIRA[nivel].items():
        if chave.endswith("_min") and chave in conf:
            out[chave] = None if vezes is None or conf[chave] is None else conf[chave] * vezes
    return out
