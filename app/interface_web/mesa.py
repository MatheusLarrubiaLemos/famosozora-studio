# A TELA DA TRILHA (1.28.0): uma tela so para montar os melhores momentos, da live e da serie, no jeito do editor: o video em
# cima, o que vai para o video na trilha e o que ficou de fora embaixo dela. Aqui os dois tipos de projeto viram a MESMA
# resposta ("pecas" e "fora"), e cada clique vira a mudanca certa em cada um. As contas ficam onde sempre estiveram: a live em
# videos_longos/revisao_episodio.py (edicao.json) e a serie em videos_longos/revisao_serie.py (roteiro.json).
# A tela e web/mesa.js.
#   peca = {"id", "titulo", "sub", "porque", "video", "inicio", "fim", "partes": [[a, b, velocidade]], "segundos" (no video
#           pronto), "nota", "entra" (so nas de fora: em que lugar da trilha ela entraria, 0 = no comeco), "efeitos": [{"id", "nome", "tempo", "ligado"}], "cartao": {"texto", "ativo", ...} ou None}
from bisect import bisect_left, bisect_right

from interface_web import episodio, serie
from interface_web.acoes import Aviso, _pasta
from interface_web.escolha import _tempo
from nucleo.comum import carregar_config
from videos_longos import revisao_episodio as rev
from videos_longos import revisao_serie, video_inteiro

JUNTAR = 15.0  # pulo menor que isso (uma pausa tirada) nao separa: na trilha e um pedaco so
FORA_MIN = 3.0  # pedacinho que saiu e e menor que isso nao aparece embaixo
QUASE_TODO = 0.5  # momento com menos da metade no video conta como "ficou de fora"
EFEITOS_DA_SERIE = {"flash": "Flash", "camera": "Câmera grande", "zoom": "Zoom", "lento": "Câmera lenta",
                    "meme": "Meme", "falha": "Preto e branco", "whip": "Deslize"}  # fmt: skip


# --------------------------------------------------------------------------- a live


def _juntas(plano: dict) -> list:
    """Os trechos do plano em pecas: [[(inicio, fim, velocidade), ...], ...], na ordem da live."""
    fps, vel, out = plano["fps"], plano.get("velocidades") or {}, []
    for k, (q, n) in enumerate(plano.get("trechos_base") or plano["trechos"]):
        parte = (round(float(q / fps), 3), round(float((q + n) / fps), 3), float(vel.get(k, 1)))
        if out and parte[0] - out[-1][-1][1] < JUNTAR:
            out[-1].append(parte)
        else:
            out.append([parte])
    return out


class _Nomes:
    """Como chamar um pedaco da live: o momento que o Claude escolheu ali, ou o que a leitura diz que acontece."""

    def __init__(self, momentos: list, blocos: list):
        self.listas = [sorted(((float(x["inicio"]), float(x["fim"]), x) for x in lista), key=lambda x: x[:2])
                       for lista in (momentos, blocos)]  # fmt: skip
        self.maior = [max((b - a for a, b, _ in lista), default=0.0) for lista in self.listas]

    def _melhor(self, qual: int, a: float, b: float) -> dict:
        lista, melhor, achado = self.listas[qual], 0.0, {}
        i = bisect_left(lista, a - self.maior[qual], key=lambda x: x[0])
        for x, y, item in lista[i : bisect_right(lista, b, key=lambda x: x[0])]:
            if min(b, y) - max(a, x) > melhor:
                melhor, achado = min(b, y) - max(a, x), item
        return achado

    def de(self, a: float, b: float) -> tuple:
        m = self._melhor(0, a, b)
        if m.get("titulo"):
            return str(m["titulo"]), m.get("nota")
        return str(self._melhor(1, a, b).get("resumo") or ""), None


def _quantos(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def _o_que_fez_na_live(ctx: dict, pecas: list) -> list:
    """O que o Studio ja fez sozinho neste video, em frases curtas."""
    plano = ctx["plano"]
    out = [f"Passei por {_tempo(ctx['fim'] - ctx['inicio'])} de live e deixei {_tempo(plano['dur_final'])}, em "
           f"{_quantos(len(pecas), 'pedaço', 'pedaços')}."]  # fmt: skip
    if plano.get("efeitos"):
        out.append(f"Pus {_quantos(len(plano['efeitos']), 'zoom ou efeito', 'zooms e efeitos')} nas suas reações.")
    if plano.get("cartoes"):
        out.append(f"Pus {_quantos(len(plano['cartoes']), 'cartão', 'cartões')} onde a live pula.")
    if plano.get("musica"):
        out.append(f"A música entra em {_quantos(len(plano['musica']), 'lugar', 'lugares')}.")
    return out


def _da_live(nome: str, k: int | None) -> dict:
    from autoedit import melhores_momentos, papeis
    from autoedit import trechos as tr

    pasta = _pasta(nome)
    ctx = episodio.contexto(pasta, k)
    saiu, plano, leitura = rev.o_que_sai(ctx), ctx["plano"], ctx["leitura"]
    momentos = [m for m in melhores_momentos.guardados(pasta) or [] if ctx["inicio"] <= float(m["inicio"]) < ctx["fim"]]
    nomes, video = _Nomes(momentos, leitura.get("blocos") or []), episodio._video(pasta)
    efeitos = rev._efeitos(ctx)
    tempos = [e["tempo"] for e in efeitos]
    cartoes = plano.get("lugares_de_cartao") or []

    def peca(a: float, b: float, partes: list, titulo: str, nota, porque: str = "") -> dict:
        return {"id": f"{a:.3f}", "titulo": titulo or f"Pedaço de {_tempo(a)}", "sub": f"{_tempo(a)} da live",
                "porque": porque, "video": video, "inicio": a, "fim": b, "partes": partes, "nota": nota,
                "segundos": round(sum((y - x) / v for x, y, v in partes), 1), "efeitos": [], "cartao": None}  # fmt: skip

    pecas = []
    for partes in _juntas(plano):
        a, b = partes[0][0], partes[-1][1]
        p = peca(a, b, partes, *nomes.de(a, b))
        p["efeitos"] = [{"id": e["tempo"], "nome": e["nome"], "tempo": e["tempo"], "ligado": e["ligado"],
                         "porque": f"“{e['prova']}”" if e["prova"] else f"o Studio ouviu: {e['ouvido']}" if e["ouvido"] else ""}
                        for e in efeitos[bisect_left(tempos, a) : bisect_left(tempos, b)]]  # fmt: skip
        pecas.append(p)
    inicios = [p["inicio"] for p in pecas]
    for c in cartoes:
        i = bisect_left(inicios, c["tempo"] - 0.1)
        if i < len(pecas) and abs(inicios[i] - c["tempo"]) <= 0.1:
            pecas[i]["cartao"] = {x: c[x] for x in ("texto", "ativo", "tempo", "de")}

    so_momentos = ctx["dados"].get("versao_edicao") in tr.VERSOES_SEM_PROTEGIDOS
    tirados, fora = papeis.Tirados(saiu), []
    if so_momentos:  # a live quase inteira saiu: embaixo so o que tem graca devolver, do melhor para o pior
        for m in momentos:
            a, b = float(m["inicio"]), float(m["fim"])
            if tirados.ficam(a, b) < QUASE_TODO * (b - a):
                fora.append(peca(a, b, [(a, b, 1.0)], str(m.get("titulo") or ""), m.get("nota")))
        fora.sort(key=lambda p: (-float(p["nota"] or 0), p["inicio"]))
    else:
        motivos = rev._Motivos(ctx["live"], True)
        for a, b in tirados.lista:
            if b - a >= FORA_MIN:
                porque = motivos.de(a, b)
                titulo, nota = nomes.de(a, b)
                fora.append(peca(round(a, 3), round(b, 3), [(a, b, 1.0)], titulo or porque, nota, porque))
    for p in fora:
        p["entra"] = bisect_left(inicios, p["inicio"])
    saem = papeis.conversas_que_saem(tirados, ctx["palavras"], leitura)
    estado = episodio.estado(nome)
    return {"tipo": "live", "nome": nome, "titulo": str(ctx["dados"].get("titulo") or ""), "episodio": ctx["k"],
            "episodios": len(ctx["episodios"]), "duracao": round(plano["dur_final"], 1),
            "original": round(ctx["fim"] - ctx["inicio"], 1), "pecas": pecas, "fora": fora, "ordenar": False,
            "fiz": _o_que_fez_na_live(ctx, pecas),
            "avisos": rev._avisos(ctx, tirados, saem["conversas"], so_momentos), "rodando": estado["gerando"],
            "desfazer": estado["desfazer"]}  # fmt: skip


def _mudar_live(nome: str, k: int | None, op: str, dados: dict):
    pedido = {c: dados.get(c) for c in ("inicio", "fim", "tempo", "de", "texto", "ativo", "ligado", "valor")}
    if op == "desfazer":
        return episodio.voltar_uma(nome)
    if op in ("tirar", "por", "ajustar"):
        o_que = {"tirar": "tirar", "por": "manter", "ajustar": "ajustar"}[op]
        return episodio.gravar(nome, k, o_que, {**pedido, "inteiro": True})
    if op in ("cartao", "efeito", "manter"):
        return episodio.gravar(nome, k, op, pedido)
    raise Aviso("Isso não dá para fazer nesta live.")


# --------------------------------------------------------------------------- a serie (e a retrospectiva do ano)


def _da_serie(nome: str, d: dict | None = None) -> dict:
    d = d or serie.abrir(nome)
    pecas, vistos = [], set()
    inteiro = d["modo"] != "retrospectiva" and video_inteiro.ligado(carregar_config())  # um video so: sem cartela

    def peca(m: dict, no_video: bool) -> dict:
        ligados = {e["tipo"]: e["tempo"] for e in m["quando_efeito"]}
        p = {"id": m["id"], "titulo": m["titulo"] or "(sem título)", "sub": f"{m['rotulo']} · {m['de']}", "porque": m["porque"],
             "video": m["video"] if m["existe"] else "", "inicio": m["inicio"], "fim": m["fim"],
             "partes": [[m["inicio"], m["fim"], 1.0]], "segundos": m["duracao"], "nota": m["nota"], "efeitos": [],
             "cartao": None}  # fmt: skip
        if no_video:
            p["efeitos"] = [{"id": t, "nome": EFEITOS_DA_SERIE.get(t, t), "ligado": t in ligados, "porque": "",
                             "tempo": m["inicio"] + ligados.get(t, 0.0)} for t in [*d["efeitos"], *(t for t in ("meme", "falha", "whip") if t in ligados)]]  # fmt: skip
        return p

    for m in d["momentos"]:
        p, b = peca(m, True), d["blocos"].get(m["bloco"]) or {}
        if m["bloco"] not in vistos and b and not inteiro:
            vistos.add(m["bloco"])
            p["cartao"] = {"texto": b.get("cartela") or "", "ativo": bool(b.get("cartela")), "bloco": m["bloco"],
                           "fixo": b.get("papel") != "abertura"}  # fmt: skip
        pecas.append(p)
    rot = serie._roteiro(_pasta(nome))
    por_id, base = {m["id"]: m for m in rot["candidatos"]}, (
        rot.get("blocos_base") if d["modo"] == "retrospectiva" else None
    )
    fora = [
        {**peca(m, False), "entra": revisao_serie._lugar(rot["ordem"], por_id, m["id"], base)} for m in d["reservas"]
    ]
    efeitos = sum(e["ligado"] for p in pecas for e in p["efeitos"])
    cartelas = sum(bool(p["cartao"] and p["cartao"]["ativo"]) for p in pecas)
    onde = "live" if d["modo"] == "retrospectiva" else "episódio"
    fiz = [f"Escolhi {_quantos(len(pecas), 'momento', 'momentos')} de {_quantos(len({m['ep'] for m in d['momentos']}), onde, onde + 's')}"
           f" e montei um vídeo de {_tempo(d['segundos'])}."]  # fmt: skip
    if efeitos:
        fiz.append(f"Pus {_quantos(efeitos, 'efeito', 'efeitos')} (zoom, câmera grande) nas reações.")
    if inteiro:
        fiz.append("Emendei tudo num vídeo só, sem texto na tela: corte rápido na correria, pausa no drama. A música entra "
                   "quando o ritmo muda.")  # fmt: skip
    if cartelas:
        fiz.append(f"Pus {_quantos(cartelas, 'cartela', 'cartelas')} entre as partes, com a música de cada uma.")
    return {"tipo": "serie", "nome": nome, "titulo": d["titulo"], "episodio": None, "episodios": 0,
            "duracao": d["segundos"], "original": 0, "pecas": pecas, "fora": fora, "fiz": fiz,
            "ordenar": True, "avisos": [{"texto": a, "botao": None} for a in d["avisos"]], "rodando": d["rodando"],
            "desfazer": d["desfazer"]}  # fmt: skip


def _mudar_serie(nome: str, op: str, dados: dict) -> dict:
    ident, valor = str(dados.get("id") or ""), dados.get("valor")
    if op == "efeito":
        valor = str(dados.get("tempo") or "")  # na serie o "id" do efeito e o tipo dele
    elif op == "cartao":
        op, ident, valor = (
            "cartela",
            str(dados.get("bloco")),
            dados.get("texto") if dados.get("ativo") is not False else "",
        )
    elif op not in ("tirar", "por", "ajustar", "mover", "titulo", "desfazer"):
        raise Aviso("Isso não dá para fazer nesta série.")
    return _da_serie(nome, serie.mudar(nome, op, ident, valor))


def executar(acao: str, dados: dict) -> dict | None:
    """As acoes desta tela (chamado pelo acoes.executar). None = nao e daqui."""
    if acao not in ("mesa_abrir", "mesa_mudar"):
        return None
    nome, da_serie, k = str(dados.get("p") or ""), dados.get("tipo") == "serie", episodio._numero(dados)
    if acao == "mesa_abrir":
        return _da_serie(nome) if da_serie else _da_live(nome, k)
    op = str(dados.get("op") or "")
    if da_serie:
        return _mudar_serie(nome, op, dados)
    _mudar_live(nome, k, op, dados)
    return _da_live(nome, k)
