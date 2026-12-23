# As pistas que nao estao na transcricao, para quem escolhe os momentos (momentos_v2.py e melhores_momentos.py):
#   - os pontos que a pessoa MARCOU durante a live (autoedit/marcador.py): o sinal mais forte que existe. Todo ponto
#     marcado vira momento, mesmo que o Claude nao tenha visto nada nele;
#   - os minutos em que o CHAT disparou (autoedit/chat_da_live.py): pista fraca, so vai no pedido.
# As risadas e gritos do detector (eventos.py) entram direto na transcricao do pedido, e nao aqui.
import hashlib
import json
from bisect import bisect_left, bisect_right
from pathlib import Path

from nucleo.comum import carregar_config, tempo_txt

NOTA_DA_MARCA = 8.0  # o dono marcou: nota minima do momento (a mesma do banco de momentos, NOTA_DO_DONO)
MINIMO_DO_NOVO = 12.0  # sobrou menos que isso entre os vizinhos: a marca e do momento vizinho (s)
CHAT_NO_PEDIDO = 12  # no maximo tantos minutos de chat no pedido (os mais fortes)
NOMES = {"risada": "risada", "raiva": "raiva", "susto": "susto", "vitoria": "vitória", "falha": "falha",
         "historia": "história"}  # fmt: skip
TIPO_DO_MOMENTO = {"risada": "risada", "raiva": "fail", "susto": "susto", "vitoria": "virada", "falha": "fail",
                   "historia": "historia"}  # fmt: skip


def _sem_parar(o_que: str, fazer) -> list:
    """Uma pista com erro nunca para a analise: ela fica de fora e o motivo vai para o studio.log."""
    try:
        return fazer()
    except (Exception, SystemExit) as e:  # noqa: BLE001 - SystemExit: achar_programa sem o ffmpeg
        from nucleo.registro import registrar

        registrar(f"pistas: {o_que}", e)
        return []


def ler(pasta: Path, video: Path, duracao: float, cfg: dict | None = None) -> dict:
    """{"marcas": [{"t", "inicio", "pico", "fim", "tipo", "texto"}], "chat": [{"t", "risos", "mensagens", "forca"}]}.
    inicio, pico e fim = o trecho que a marca aponta (a pessoa aperta DEPOIS do acontecimento)."""
    from autoedit import chat_da_live, marcador

    cfg = cfg if cfg is not None else carregar_config()

    def do_dono() -> list:
        out = []
        for m in marcador.obter(Path(video), Path(pasta)):
            a, pico, b = marcador.janela(m, cfg)
            b = min(b, duracao)
            if b - a >= 1:
                out.append({"t": float(m["t"]), "inicio": a, "pico": min(pico, b), "fim": b, "tipo": m.get("tipo") or "",
                            "texto": str(m.get("texto") or "").strip()})  # fmt: skip
        return out

    return {"marcas": _sem_parar(f"marcas de {Path(pasta).name}", do_dono),
            "chat": _sem_parar(f"chat de {Path(pasta).name}", lambda: chat_da_live.picos(Path(pasta), cfg))}  # fmt: skip


def assinatura(pistas: dict) -> str:
    """Muda quando as marcas ou o chat mudam (a escolha guardada deixa de valer). Sem pista nenhuma: "" (o que foi
    guardado antes de elas existirem continua valendo)."""
    if not pistas["marcas"] and not pistas["chat"]:
        return ""
    return hashlib.sha1(json.dumps(pistas, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def para_o_pedido(pistas: dict) -> str:
    """O pedaco do pedido sobre as pistas ("" = nao tem nenhuma)."""
    out = ""
    if pistas["marcas"]:
        linhas = []
        for m in pistas["marcas"]:
            sobre = ", ".join(x for x in (NOMES.get(m["tipo"], ""), f'"{m["texto"]}"' if m["texto"] else "") if x)
            linhas.append(f"- {tempo_txt(m['inicio'])} a {tempo_txt(m['fim'])}" + (f": {sobre}" if sobre else ""))
        out += (
            "Pontos que o dono do canal marcou DURANTE a live (a pista mais forte que existe). Ele aperta o botão logo "
            "depois do acontecimento: olhe o trecho inteiro, ache onde a situação começa e onde a reação termina. Todo "
            "ponto marcado precisa virar um momento, a não ser que caia numa zona proibida:\n"
            + "\n".join(linhas)
            + "\n\n"
        )
    if pistas["chat"]:
        fortes = sorted(sorted(pistas["chat"], key=lambda p: -p["forca"])[:CHAT_NO_PEDIDO], key=lambda p: p["t"])
        out += (
            "Minutos em que o chat da live disparou (pista fraca, o chat é pequeno: serve para olhar de novo, não para "
            "aumentar a nota):\n"
            + "\n".join(f"- perto de {tempo_txt(p['t'])}: {p['mensagens']} mensagens, {p['risos']} pessoas rindo"
                        for p in fortes) + "\n\n"
        )  # fmt: skip
    return out


def completar(momentos: list, marcas: list, novo=None, dentro=None) -> list:
    """Garante que todo ponto marcado pelo dono tem momento. O que ja cobre a marca ganha "marcado" e nota de pelo menos
    NOTA_DA_MARCA; a marca sem momento vira um novo, sem entrar nos vizinhos. novo(marca, inicio, fim) = o momento novo
    (None = o formato do momentos_v2). dentro = [(inicio, fim)]: so as marcas destes pedacos. Devolve em ordem."""
    out = sorted(({**m} for m in momentos), key=lambda m: m["inicio"])
    for x in sorted(marcas, key=lambda x: x["t"]):
        if dentro is not None and not any(a - 1 <= x["pico"] <= b + 1 for a, b in dentro):
            continue
        k = bisect_left(out, x["inicio"], key=lambda m: m["fim"])  # os momentos nao se cruzam: os fins tambem tem ordem
        j = bisect_right(out, x["fim"], key=lambda m: m["inicio"])
        dela = [m for m in out[k:j] if x["inicio"] <= m.get("pico", (m["inicio"] + m["fim"]) / 2) <= x["fim"]
                or m["inicio"] <= x["pico"] <= m["fim"]]  # fmt: skip
        if not dela:
            a = max([x["inicio"]] + [m["fim"] for m in out[k:j] if m["inicio"] < x["pico"]])
            b = min([x["fim"]] + [m["inicio"] for m in out[k:j] if m["inicio"] >= x["pico"]])
            if b - a >= min(MINIMO_DO_NOVO, x["fim"] - x["inicio"]):
                criado = {**(novo or _momento)(x, round(a, 3), round(b, 3)), "marcado": True}
                out.insert(bisect_left(out, criado["inicio"], key=lambda m: m["inicio"]), criado)
                continue
            dela = [max(out[k:j], key=lambda m: min(m["fim"], x["fim"]) - max(m["inicio"], x["inicio"]))]
        melhor = max(dela, key=lambda m: m["nota"])
        melhor.update({"marcado": True, "nota": max(float(melhor["nota"]), NOTA_DA_MARCA)})
    return out


def _momento(x: dict, inicio: float, fim: float) -> dict:
    """A marca que ninguem escolheu, no formato do momentos_v2."""
    return {"inicio": inicio, "pico": round(min(max(x["pico"], inicio), fim), 3), "fim": fim, "nota": NOTA_DA_MARCA,
            "tipo": TIPO_DO_MOMENTO.get(x["tipo"], ""), "clima": "", "titulo": x["texto"], "contexto_tela": "",
            "tentativas": [], "reacao_forte": True, "progresso": True, "por_que": "o dono marcou durante a live",
            "por_que_longo": "", "fonte": "marca"}  # fmt: skip
