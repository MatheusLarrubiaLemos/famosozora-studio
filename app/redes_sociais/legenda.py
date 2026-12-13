# O texto que vai no TikTok e no Reels: o titulo + a descricao aprovados na fila do YouTube (com o {link} ja trocado),
# ou o que voce mudou na aba ("legenda_editada"). As tags do YouTube nao entram (nao sao hashtags).
# Limites: 2200 caracteres contados como o TikTok conta (UTF-16: emoji vale 2); Instagram: 2200, ate 30 hashtags e
# 20 mencoes. Passou: tira linhas da descricao de baixo para cima, mantendo a linha das hashtags; ainda passou: corta no
# fim de uma palavra e poe "…". Nunca fica vazia.
import re

from nucleo.comum import CANAL_URL, LINK_DO_LONGO

LIMITE = 2200
MAX_HASHTAGS = 30
MAX_MENCOES = 20
RE_HASHTAG = re.compile(r"(?<![\w&])#\w+")
RE_MENCAO = re.compile(r"(?<![\w/])@[\w.]+")


def tamanho(texto: str) -> int:
    """Tamanho como o TikTok conta (UTF-16: emoji e alguns simbolos valem 2)."""
    return len(texto.encode("utf-16-le")) // 2


def base(fila_item: dict, legenda_editada=None) -> str:
    if legenda_editada and str(legenda_editada).strip():
        return str(legenda_editada).strip()
    titulo = str(fila_item.get("titulo") or "").strip()
    descricao = str(fila_item.get("descricao") or "").strip()
    descricao = descricao.replace(LINK_DO_LONGO, CANAL_URL)  # o longo ainda sem link: vai o do canal
    return "\n\n".join(p for p in (titulo, descricao) if p)


def _linha_de_hashtags(linha: str) -> bool:
    palavras = linha.split()
    return bool(palavras) and sum(1 for p in palavras if p.startswith("#")) >= max(1, len(palavras) // 2)


def _cortar_palavra(texto: str, limite: int) -> str:
    if tamanho(texto) <= limite:
        return texto
    corte = texto
    while corte and tamanho(corte + "…") > limite:
        corte = corte[:-1]
    if " " in corte.strip():
        corte = corte.rstrip()
        corte = corte[: corte.rfind(" ")] if corte.rfind(" ") > len(corte) // 2 else corte
    return corte.rstrip() + "…"


def _menos_hashtags(texto: str, maximo: int, avisos: list) -> str:
    achadas = RE_HASHTAG.findall(texto)
    if len(achadas) <= maximo:
        return texto
    contador = {"n": 0}

    def trocar(m):
        contador["n"] += 1
        return m.group(0) if contador["n"] <= maximo else ""

    novo = RE_HASHTAG.sub(trocar, texto)
    novo = "\n".join(re.sub(r"[ \t]{2,}", " ", linha).rstrip() for linha in novo.split("\n"))
    avisos.append(f"tirei {len(achadas) - maximo} hashtag(s): o Instagram aceita até {maximo}")
    return novo


def para_rede(texto: str, rede: str, limite: int = LIMITE) -> tuple:
    """(texto que vai, avisos)."""
    avisos = []
    texto = (texto or "").replace("\r\n", "\n").strip()
    if rede == "instagram":
        texto = _menos_hashtags(texto, MAX_HASHTAGS, avisos)
        if len(RE_MENCAO.findall(texto)) > MAX_MENCOES:
            avisos.append(f"tem mais de {MAX_MENCOES} @: o Instagram pode recusar")
    antes = tamanho(texto)
    if antes > limite:
        linhas = texto.split("\n")
        hashtags = [k for k, linha in enumerate(linhas) if _linha_de_hashtags(linha)]
        guardar = hashtags[-1] if hashtags else None
        k = len(linhas) - 1
        while tamanho("\n".join(linhas).strip()) > limite and k > 0:  # a linha 0 (titulo) fica
            if k != guardar:
                del linhas[k]
                if guardar is not None and k < guardar:
                    guardar -= 1
            k -= 1
        texto = re.sub(r"\n{3,}", "\n\n", "\n".join(linhas)).strip()
        if tamanho(texto) > limite:
            texto = _cortar_palavra(texto, limite)
        avisos.append(f"cortei {antes - tamanho(texto)} caracteres para caber no limite de {limite}")
    if not texto.strip():
        texto = "FamosoZora"
        avisos.append("a legenda estava vazia: usei o nome do canal")
    return texto, avisos


def para_item(fila_item: dict, estado_item: dict | None, rede: str) -> tuple:
    return para_rede(base(fila_item, (estado_item or {}).get("legenda_editada")), rede)
