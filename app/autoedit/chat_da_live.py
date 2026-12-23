# Analise do chat da live: os momentos em que chegaram muito mais mensagens (ou muito mais risada) do que o normal
# DAQUELA live. Le <projeto>\chat.jsonl, uma linha por mensagem: {"t": segundos da live, "autor": codigo que nao
# identifica ninguem, "texto"}. Sem esse arquivo, usa o chat que o Studio acompanhou (canal/chat.py). Aqui e so a conta, e o
# sinal vale pouco.
# O resultado nao guarda nome, codigo nem texto de ninguem: picos(pasta) -> [{"t", "forca", "mensagens", "risos"}].
import json
import math
import re
from bisect import bisect_left
from pathlib import Path
from statistics import median

from nucleo.comum import carregar_config

ARQ_CHAT = "chat.jsonl"
JANELA_S = 60.0  # conta por minuto
PASSO_S = 15.0  # de quanto em quanto tempo comeca um minuto novo
POR_AUTOR = 3  # no maximo isso de cada pessoa em cada minuto (um so repetindo nao faz pico)
MINIMO_NO_PICO = 5  # um minuto com menos mensagens que isso nunca e pico
MINIMO_DE_RISOS = 3  # pessoas rindo no mesmo minuto
DESTAQUE = 3.0  # quantos desvios acima do normal para contar (menos que isso e o sobe e desce de sempre)
FORCA_CHEIA = 6.0  # desvios que valem forca 1

_RISO = re.compile(
    r"k{3,}|[😂🤣😆😹]"
    r"|(?<![a-z])(?:kk|a?(?:ha){2,}h?|(?:he){2,}|(?:hi){3,}|(?:hue){2,}|(?:hua){2,}h?|(?:rs)+|(?:ks){2,}k?|lol)(?![a-z])"
)


def eh_riso(texto: str) -> bool:
    return bool(_RISO.search(str(texto).lower()))


def _do_canal(pasta: Path, atraso: float) -> list:
    """O chat que o Studio acompanhou nesta live (canal/chat.py), se houver."""
    from canal import chat

    return [(max(0.0, t - atraso), autor, riu) for t, autor, riu in chat.do_projeto(pasta)]


def ler_chat(pasta: Path, atraso: float) -> list:
    """[(tempo do acontecimento, autor, e riso)] em ordem. Linha estragada e ignorada."""
    arq = Path(pasta) / ARQ_CHAT
    if not arq.is_file():
        return _do_canal(pasta, atraso)
    out = []
    with open(arq, encoding="utf-8-sig", errors="replace") as f:
        for linha in f:
            try:
                m = json.loads(linha)
                t = float(m["t"]) - atraso
                out.append((max(0.0, t), str(m.get("autor") or ""), eh_riso(m.get("texto") or "")))
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
    out.sort(key=lambda m: m[0])
    return out


def _por_janela(mensagens: list) -> list:
    """[(inicio, mensagens, risos)] de cada minuto da live, inclusive os vazios (eles fazem parte do normal)."""
    tempos = [m[0] for m in mensagens]
    out = []
    for k in range(int(max(0.0, tempos[-1] - JANELA_S) // PASSO_S) + 2):
        ini = k * PASSO_S
        vistos, n, riram = {}, 0, set()
        for j in range(bisect_left(tempos, ini), bisect_left(tempos, ini + JANELA_S)):
            _, autor, riso = mensagens[j]
            chave = autor or j  # sem autor: cada mensagem conta
            vistos[chave] = vistos.get(chave, 0) + 1
            if vistos[chave] <= POR_AUTOR:
                n += 1
            if riso:
                riram.add(chave)  # risada conta por pessoa
        out.append((ini, n, len(riram)))
    return out


def picos(pasta: Path, cfg: dict | None = None) -> list:
    """Os minutos fora do normal, em ordem de tempo, sem se sobrepor: [{"t": meio do minuto (ja sem o atraso do
    chat), "forca": 0 a 1, "mensagens", "risos" (pessoas que riram)}]. Sem chat.jsonl ou com chat pequeno: lista vazia.
    """
    cfg = cfg if cfg is not None else carregar_config()
    mensagens = ler_chat(pasta, float(cfg.get("chat_atraso_seg", 20)))
    if not mensagens or len(mensagens) < int(cfg.get("chat_minimo_mensagens", 40)):
        return []
    janelas = _por_janela(mensagens)
    normal = median(j[1] for j in janelas)
    normal_risos = median(j[2] for j in janelas)
    achados = []
    for ini, n, risos in janelas:
        z = (n - normal) / math.sqrt(normal + 1) if n >= MINIMO_NO_PICO else 0.0
        z_riso = (risos - normal_risos) / math.sqrt(normal_risos + 1) if risos >= MINIMO_DE_RISOS else 0.0
        z = max(z, z_riso)
        if z >= DESTAQUE:
            achados.append((z, ini, n, risos))
    escolhidos = []  # do mais forte para o mais fraco; minutos ja ocupados nao repetem
    inicios = []
    for z, ini, n, risos in sorted(achados, key=lambda a: (-a[0], a[1])):
        k = bisect_left(inicios, ini)
        if (k and ini - inicios[k - 1] < JANELA_S) or (k < len(inicios) and inicios[k] - ini < JANELA_S):
            continue
        inicios.insert(k, ini)
        escolhidos.insert(
            k,
            {"t": ini + JANELA_S / 2, "forca": round(min(1.0, z / FORCA_CHEIA), 3), "mensagens": n, "risos": risos},
        )
    return escolhidos
