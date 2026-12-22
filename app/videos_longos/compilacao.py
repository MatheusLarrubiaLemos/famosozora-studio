# RETROSPECTIVA (compilacao de melhores momentos de varias lives / de uma serie), Fase 5: o nucleo, sem tela.
# Uma compilacao e um projeto novo (shorts\<nome>\) com projeto.json {"tipo": "compilacao", "fontes": [projetos]}.
# Ela NAO transcreve nem analisa de novo: usa os analise\melhores.json que cada live ja tem (nota 1-10 + titulo).
# O Claude escolhe olhando so a LISTA RESUMIDA dos momentos de todas as lives (uma linha por momento: ep, tempo,
# duracao, nota, titulo) e escreve titulo, descricao, tags e capitulos. Sem o Claude: pelas notas.
# Nas duas, cada live tem uma cota minima (o seu melhor momento entra) e nenhuma passa de ~35% do video, para nao
# ficar tudo de uma live so. O resultado vai no compilacao.json:
#   {"versao", "alvo", "origem", "titulo", "descricao", "tags",
#    "clipes": [{projeto, video, inicio, fim, nota, titulo, ep, capitulo}],  (ordem = ordem do video)
#    "sobras": [...mesmo formato, das notas mais altas para baixo]}         (para trocar depois)
# "capitulo" (texto) num clipe = comeca um capitulo nele (assim o capitulo vai junto se o clipe mudar de lugar).
# A geracao do video e o videos_longos/gerar_compilacao.py (processo separado).
#
# Uso: python -m videos_longos.compilacao <pasta da compilacao> [--sem-claude] [--preparar]
#      --preparar: antes, transcreve e acha os melhores momentos das lives que ainda nao tem (preparar_fontes.py)
import re
import sys
import threading
from datetime import datetime
from pathlib import Path

from nucleo.comum import PASTA_SHORTS, gravar_json, ler_json, nome_seguro, rodar, tempo_txt

VERSAO = 1
ARQUIVO = "compilacao.json"
TIPO = "compilacao"
DURACOES_MIN = (20, 40, 60)  # sugestoes de duracao (minutos) na tela
FOLGA_ANTES, FOLGA_DEPOIS = 2.0, 1.5  # a mesma folga dos "Melhores momentos" (o momento nao comeca seco)
TETO_POR_FONTE = 0.35  # nenhuma live passa disso do video (com 3 lives ou mais)
CLIPE_MAXIMO = 0.4  # um clipe sozinho nao passa disso do video
LIMITE_PEDIDO = 150_000  # letras da lista resumida no pedido ao Claude (30 lives x 50 momentos cabe)
CAPITULO_MIN = 10.0  # regra do YouTube: capitulos com pelo menos 10 s


# ------------------------------------------------------------------ fontes (as lives de onde saem os clipes)
_NUMERO = re.compile(r"(?:#|\bep(?:is[oó]dio)?\.?\s*|\bparte\s*|\bdia\s*)(\d{1,4})\b", re.IGNORECASE)
_DATA_ISO = re.compile(r"\b(20\d\d)[-_.](\d\d)[-_.](\d\d)\b")
_DATA_BR = re.compile(r"\b(\d\d)[-_.](\d\d)[-_.](20\d\d)\b")


def numero_do_nome(nome: str) -> int | None:
    """O numero do episodio no nome do arquivo: "GTA SA #12", "ep 12", "Episódio 12", "parte 3", "dia 5"."""
    achou = _NUMERO.search(str(nome or ""))
    return int(achou.group(1)) if achou else None


def data_do_nome(nome: str) -> str:
    """A data no nome do arquivo ("2025-03-14" ou "14-03-2025"), como AAAA-MM-DD; "" se nao tiver."""
    for padrao, ordem in ((_DATA_ISO, (1, 2, 3)), (_DATA_BR, (3, 2, 1))):
        achou = padrao.search(str(nome or ""))
        if achou:
            a, m, d = (int(achou.group(k)) for k in ordem)
            try:
                return datetime(a, m, d).strftime("%Y-%m-%d")
            except ValueError:
                continue
    return ""


def _data_da_live(projeto: dict, video: Path) -> str:
    """Quando a live aconteceu (AAAA-MM-DD): a data anotada, a do nome do video, a da publicacao ou a do arquivo."""
    if projeto.get("data"):
        return str(projeto["data"])[:10]
    pelo_nome = data_do_nome(video.stem)
    if pelo_nome:
        return pelo_nome
    publicado = projeto.get("episodio_publicado") if isinstance(projeto.get("episodio_publicado"), dict) else {}
    if publicado.get("horario"):
        return str(publicado["horario"])[:10]
    try:
        if not projeto.get("video"):
            raise OSError("sem video")
        return datetime.fromtimestamp(video.stat().st_mtime).strftime("%Y-%m-%d")
    except OSError:
        return str(projeto.get("transcrito_em") or "")[:10]


def info_fonte(pasta: Path) -> dict:
    """{pasta, nome, video, duracao, ep, serie, data, transcrito, tem_melhores, video_existe} de uma live."""
    pasta = Path(pasta)
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    video = Path(str(projeto.get("video") or ""))
    serie = projeto.get("serie") if isinstance(projeto.get("serie"), dict) else {}
    try:
        ep = int(serie.get("episodio") or 0) or None
    except (TypeError, ValueError):
        ep = None
    return {"pasta": pasta, "nome": pasta.name, "video": video, "duracao": float(projeto.get("duracao") or 0),
            "ep": ep or numero_do_nome(video.stem) or numero_do_nome(pasta.name),
            "serie": str(serie.get("nome") or ""), "data": _data_da_live(projeto, video),
            "transcrito": (pasta / "transcricao.json").exists(),
            "tem_melhores": (pasta / "analise" / "melhores.json").exists(),
            "video_existe": bool(projeto.get("video")) and video.exists(),
            "tipo": str(projeto.get("tipo") or "")}  # fmt: skip


def ordenar(fontes: list) -> list:
    """Em ordem de episodio (os sem numero vao pela data, no fim)."""
    return sorted(fontes, key=lambda f: (f["ep"] is None, f["ep"] or 0, f["data"], f["nome"]))


def todas_as_lives() -> list:
    """Todas as lives da pasta de trabalho que servem de fonte (compilacoes e series ficam de fora)."""
    if not PASTA_SHORTS.exists():
        return []
    out = []
    for p in sorted(PASTA_SHORTS.iterdir()):
        if p.is_dir() and (p / "projeto.json").exists():
            f = info_fonte(p)
            if f["tipo"] not in (TIPO, "melhores_serie"):
                out.append(f)
    return out


def series_existentes() -> list:
    """Os nomes das series que tem lives na pasta de trabalho (para escolher na tela)."""
    return sorted({f["serie"] for f in todas_as_lives() if f["serie"]}, key=str.lower)


def da_serie(nome: str) -> list:
    """As lives da serie (projeto.json "serie": {"nome": ...} igual, sem diferenca de maiusculas), em ordem."""
    nome = str(nome or "").strip().lower()
    return ordenar([f for f in todas_as_lives() if f["serie"].strip().lower() == nome])


def do_periodo(de: str, ate: str) -> list:
    """As lives entre as datas (AAAA-MM-DD, as duas pontas contam), em ordem de data."""
    lives = [f for f in todas_as_lives() if f["data"] and str(de) <= f["data"] <= str(ate)]
    return sorted(lives, key=lambda f: (f["data"], f["ep"] or 0, f["nome"]))


def faltam_melhores(fontes: list) -> list:
    """As lives que ainda nao tem os melhores momentos escolhidos (precisam do preparar_fontes antes)."""
    return [f for f in fontes if not f["tem_melhores"]]


# ------------------------------------------------------------------ o projeto da compilacao
def criar(nome: str, fontes: list, alvo_min: float, origem: str = "lives", serie: str = "") -> Path:
    """Cria shorts\\<nome>\\ com o projeto.json da compilacao. fontes = pastas ou infos, na ordem do video.
    Nome ja usado (por outra compilacao ou outro projeto) = ganha " (2)", " (3)"... (nunca escreve por cima)."""
    base = nome_seguro(str(nome or "").strip() or "Retrospectiva")
    pasta, k = PASTA_SHORTS / base, 2
    while pasta.exists() and any(pasta.iterdir()):
        pasta, k = PASTA_SHORTS / f"{base} ({k})", k + 1
    pasta.mkdir(parents=True, exist_ok=True)
    nomes = [Path(f["pasta"] if isinstance(f, dict) else f).name for f in fontes]
    gravar_json(pasta / "projeto.json", {"tipo": TIPO, "nome": str(nome or base).strip(), "fontes": nomes,
                                         "alvo": round(float(alvo_min) * 60.0, 1), "origem": origem,
                                         "serie_das_fontes": serie,
                                         "criado_em": datetime.now().isoformat(timespec="seconds")})  # fmt: skip
    return pasta


def e_compilacao(pasta: Path) -> bool:
    return (ler_json(Path(pasta) / "projeto.json", {}) or {}).get("tipo") == TIPO


def fontes_do_projeto(pasta: Path) -> list:
    """As lives da compilacao, na ordem do projeto.json. Sem numero de episodio = a posicao na lista."""
    projeto = ler_json(Path(pasta) / "projeto.json", {}) or {}
    out = []
    for k, nome in enumerate(projeto.get("fontes") or [], 1):
        f = info_fonte(PASTA_SHORTS / str(nome))
        f["ordem"] = k
        if f["ep"] is None:
            f["ep"] = k
        out.append(f)
    return out


def alvo_do_projeto(pasta: Path) -> float:
    try:
        return max(60.0, float((ler_json(Path(pasta) / "projeto.json", {}) or {}).get("alvo") or 40 * 60))
    except (TypeError, ValueError):
        return 40 * 60.0


# ------------------------------------------------------------------ os momentos de todas as lives
def momentos(fontes: list) -> list:
    """Todos os momentos das lives, ja com a folga de contexto, na ordem do video (fonte, inicio). Cada um ganha um
    id curto ("M1", "M2"...) para o Claude responder sem precisar repetir tempos."""
    from autoedit.melhores_momentos import guardados

    out = []
    for ordem, f in enumerate(fontes):
        dur = float(f.get("duracao") or 0) or float("inf")
        for m in sorted(guardados(f["pasta"]) or [], key=lambda m: m["inicio"]):
            a, b = max(0.0, float(m["inicio"]) - FOLGA_ANTES), min(dur, float(m["fim"]) + FOLGA_DEPOIS)
            if b - a < 3:
                continue
            out.append({"projeto": f["nome"], "video": str(f["video"]), "inicio": round(a, 3), "fim": round(b, 3),
                        "nota": float(m.get("nota", 5)), "titulo": str(m.get("titulo") or "").strip(),
                        "ep": f.get("ep"), "ordem": ordem})  # fmt: skip
    for k, m in enumerate(out, 1):
        m["id"] = f"M{k}"
    return out


def duracao(clipes: list) -> float:
    return sum(max(0.0, c["fim"] - c["inicio"]) for c in clipes)


def _encosta(m: dict, escolhidos_da_fonte: list) -> bool:
    """O momento pega um pedaco de um clipe ja escolhido da mesma live? (as listas sao curtas: so os da fonte)"""
    return any(m["inicio"] < c["fim"] and c["inicio"] < m["fim"] for c in escolhidos_da_fonte)


def _na_ordem(clipes: list) -> list:
    return sorted(clipes, key=lambda c: (c.get("ordem", 0), c["inicio"]))


def escolher_pelas_notas(lista: list, alvo: float) -> tuple:
    """Sem o Claude: (clipes, sobras). 1) cota minima: o melhor momento de cada live (das melhores lives para
    baixo, enquanto couber); 2) o resto pelas notas, ate o alvo, sem nenhuma live passar do teto."""
    por_fonte = {}
    for m in lista:
        por_fonte.setdefault(m["ordem"], []).append(m)
    teto = alvo * TETO_POR_FONTE if len(por_fonte) >= 3 else alvo
    escolhidos, usado, total = {}, {}, 0.0

    def cabe(m, folga=1.1) -> bool:
        d = m["fim"] - m["inicio"]
        return (d <= alvo * CLIPE_MAXIMO and total + d <= alvo * folga and usado.get(m["ordem"], 0.0) + d <= teto
                and not _encosta(m, escolhidos.get(m["ordem"], [])))  # fmt: skip

    def pegar(m):
        nonlocal total
        escolhidos.setdefault(m["ordem"], []).append(m)
        usado[m["ordem"]] = usado.get(m["ordem"], 0.0) + m["fim"] - m["inicio"]
        total += m["fim"] - m["inicio"]

    # cota: cada live entra com o melhor momento dela que couber (das lives com as notas mais altas para baixo)
    for ms in sorted(por_fonte.values(), key=lambda ms: (-max(m["nota"] for m in ms), ms[0]["ordem"])):
        for m in sorted(ms, key=lambda m: (-m["nota"], m["inicio"])):
            if cabe(m):
                pegar(m)
                break
    for m in sorted(lista, key=lambda m: (-m["nota"], m["ordem"], m["inicio"])):
        if total >= alvo:
            break
        if m in escolhidos.get(m["ordem"], []):
            continue
        if cabe(m):
            pegar(m)
    clipes = _na_ordem([m for ms in escolhidos.values() for m in ms])
    return clipes, sobras_de(lista, clipes)


def sobras_de(lista: list, clipes: list) -> list:
    """Os momentos que nao entraram (e nao pegam pedaco de um clipe que entrou), das notas mais altas para baixo."""
    por_fonte = {}
    for c in clipes:
        por_fonte.setdefault(c.get("projeto"), []).append(c)
    ids = {c.get("id") for c in clipes}
    fora = [m for m in lista if m.get("id") not in ids and not _encosta(m, por_fonte.get(m["projeto"], []))]
    return sorted(fora, key=lambda m: (-m["nota"], m.get("ordem", 0), m["inicio"]))


def rotulo_ep(ep) -> str:
    return f"Ep {ep}" if ep else "Live"


def capitulos_por_episodio(clipes: list) -> list:
    """Sem o Claude: um capitulo a cada live ("Ep 12: <titulo do primeiro momento>")."""
    out, anterior = [], object()
    for c in clipes:
        chave = (c.get("projeto"), c.get("ep"))
        titulo = ""
        if chave != anterior:
            titulo = rotulo_ep(c.get("ep")) + (f": {c['titulo']}" if c.get("titulo") else "")
        anterior = chave
        out.append({**c, "capitulo": titulo[:100]})
    return out


# ------------------------------------------------------------------ o pedido ao Claude
FORMATO = """{
  "momentos": ["M3", "M17", "M40"],
  "capitulos": [{"a_partir_de": "M3", "titulo": "O começo da jornada"}, {"a_partir_de": "M40", "titulo": "..."}],
  "titulo": "...", "descricao": "...", "tags": ["...", "..."]
}"""


def linha_do_momento(m: dict) -> str:
    return (f"{m['id']} | {rotulo_ep(m.get('ep'))} | {tempo_txt(m['inicio'])} | {tempo_txt(m['fim'] - m['inicio'])}"
            f" | nota {m['nota']:g} | {m.get('titulo') or '(sem título)'}")  # fmt: skip


def lista_resumida(lista: list, limite: int = LIMITE_PEDIDO) -> str:
    """Uma linha por momento. Lista grande demais: os de nota mais baixa ficam de fora do pedido."""
    linhas = {m["id"]: linha_do_momento(m) for m in lista}
    tamanho = sum(len(t) + 1 for t in linhas.values())
    if tamanho > limite:
        for m in sorted(lista, key=lambda m: (m["nota"], -m["inicio"])):
            if tamanho <= limite:
                break
            tamanho -= len(linhas.pop(m["id"])) + 1
    return "\n".join(linhas[m["id"]] for m in lista if m["id"] in linhas)


def pedido(nome: str, lista: list, alvo: float, fontes: list) -> str:
    eps = ", ".join(rotulo_ep(f.get("ep")) for f in fontes)
    return (
        "Você é editor do canal FamosoZora (gameplay, humor, conversa com o chat). Vai montar uma RETROSPECTIVA "
        f'("{nome}"): um vídeo de melhores momentos de várias lives ({eps}).\n'
        "Abaixo está a lista de momentos já marcados em cada live, um por linha: id | episódio | início na live | "
        "duração | nota (1-10) | título.\n"
        "Regras:\n"
        f"- Escolha momentos que somem perto de {alvo / 60:.0f} minutos (pode passar um pouco).\n"
        "- O vídeo segue a ordem das lives (cronológica): não precisa ordenar, o Studio ordena.\n"
        "- Cada live precisa aparecer com pelo menos um momento (se couber); nenhuma live pode dominar o vídeo.\n"
        "- Prefira as notas altas, mas pense no vídeo inteiro: variedade, a história da série andando, um começo "
        "forte e um final bom.\n"
        "- Não escolha dois momentos que se sobrepõem na mesma live.\n"
        "- Capítulos: de 3 a 15, por episódio ou por tema (o que contar melhor a história). O primeiro começa no "
        "primeiro momento escolhido. Não escreva \"Ep 4\" na tela: o episódio de origem pode ir no título do capítulo.\n"
        "- Título (até 100 letras), descrição (2-4 frases, sem os capítulos: o Studio coloca) e de 5 a 15 tags.\n\n"
        "Responda SÓ com um JSON válido neste formato:\n" + FORMATO
        + "\n\n=== MOMENTOS ===\n" + lista_resumida(lista)
    )  # fmt: skip


def validador(lista: list, alvo: float):
    ids = {m["id"]: m for m in lista}

    def validar(dados) -> list:
        if not isinstance(dados, dict) or not isinstance(dados.get("momentos"), list):
            return ['a resposta precisa ser {"momentos": [...], "capitulos": [...], "titulo": ...}']
        erros = []
        escolhidos = [str(x).strip() for x in dados["momentos"]]
        fora = [x for x in escolhidos if x not in ids]
        if fora:
            erros.append(f"estes ids não existem na lista: {', '.join(fora[:8])}")
        if len(set(escolhidos)) != len(escolhidos):
            erros.append("há momentos repetidos")
        if not escolhidos:
            erros.append("nenhum momento escolhido")
        total = duracao([ids[x] for x in set(escolhidos) if x in ids])
        if escolhidos and not fora and not (alvo * 0.6 <= total <= alvo * 1.4):
            erros.append(f"os momentos somam {total / 60:.0f} min; o pedido é perto de {alvo / 60:.0f} min")
        for c in dados.get("capitulos") or []:
            if not isinstance(c, dict) or str(c.get("a_partir_de", "")).strip() not in escolhidos:
                erros.append('cada capítulo precisa de "a_partir_de" com um id escolhido')
                break
        if not str(dados.get("titulo") or "").strip():
            erros.append("faltou o título")
        return erros

    return validar


def da_resposta(dados: dict, lista: list) -> dict:
    """A resposta do Claude vira {clipes, sobras, titulo, descricao, tags} (clipes na ordem do video)."""
    ids = {m["id"]: m for m in lista}
    escolhidos = []
    for x in dados.get("momentos") or []:
        m = ids.get(str(x).strip())
        if m and not _encosta(m, [c for c in escolhidos if c["projeto"] == m["projeto"]]):
            escolhidos.append(m)
    caps = {str(c.get("a_partir_de", "")).strip(): str(c.get("titulo") or "").strip()[:100]
            for c in dados.get("capitulos") or [] if isinstance(c, dict)}  # fmt: skip
    clipes = [{**c, "capitulo": caps.get(c["id"], "")} for c in _na_ordem(escolhidos)]
    if clipes and not clipes[0]["capitulo"]:  # o primeiro capitulo e sempre o 0:00
        clipes[0]["capitulo"] = rotulo_ep(clipes[0].get("ep"))
    tags = dados.get("tags") if isinstance(dados.get("tags"), list) else str(dados.get("tags") or "").split(",")
    return {"clipes": clipes, "sobras": sobras_de(lista, clipes), "titulo": str(dados.get("titulo") or "").strip(),
            "descricao": str(dados.get("descricao") or "").strip(),
            "tags": [str(t).strip() for t in tags if str(t).strip()][:30]}  # fmt: skip


# ------------------------------------------------------------------ o compilacao.json
CAMPOS_CLIPE = ("projeto", "video", "inicio", "fim", "nota", "titulo", "ep", "capitulo")


def _clipe(m: dict) -> dict:
    out = {k: m.get(k) for k in CAMPOS_CLIPE}
    out["capitulo"] = str(out.get("capitulo") or "")
    out["titulo"] = str(out.get("titulo") or "")
    return out


def montar(escolha: dict, alvo: float, origem: str) -> dict:
    return {"versao": VERSAO, "alvo": round(alvo, 1), "origem": origem,
            "criado_em": datetime.now().isoformat(timespec="seconds"),
            "titulo": escolha.get("titulo", ""), "descricao": escolha.get("descricao", ""),
            "tags": list(escolha.get("tags") or []),
            "clipes": [_clipe(c) for c in escolha["clipes"]],
            "sobras": [_clipe({**s, "capitulo": ""}) for s in escolha["sobras"]]}  # fmt: skip


def assinatura(dados: dict | None) -> str:
    """Muda quando os clipes mudam: o episodio.json do video gerado guarda a dele (a tela sabe se o video gerado
    ainda e o da lista ou se precisa gerar de novo)."""
    import hashlib

    chave = [(c["projeto"], c["inicio"], c["fim"]) for c in (dados or {}).get("clipes") or []]
    return hashlib.md5(repr(chave).encode("utf-8")).hexdigest()[:12]


def ler(pasta: Path) -> dict | None:
    dados = ler_json(Path(pasta) / ARQUIVO, None)
    if not isinstance(dados, dict) or not isinstance(dados.get("clipes"), list):
        return None
    dados.setdefault("sobras", [])
    return dados


def gravar(pasta: Path, dados: dict):
    gravar_json(Path(pasta) / ARQUIVO, dados)


# ------------------------------------------------------------------ mexer na compilacao (a tela da Fase 6 usa)
def tirar(dados: dict, k: int) -> dict:
    """Tira o clipe k (0 = o primeiro): ele volta para as sobras. O capitulo dele passa para o proximo."""
    clipes = list(dados["clipes"])
    c = clipes.pop(k)
    if c.get("capitulo") and k < len(clipes) and not clipes[k].get("capitulo"):
        clipes[k] = {**clipes[k], "capitulo": c["capitulo"]}
    sobras = sorted(list(dados.get("sobras") or []) + [{**c, "capitulo": ""}], key=lambda m: -float(m["nota"]))
    return {**dados, "clipes": clipes, "sobras": sobras}


def mover(dados: dict, de: int, para: int) -> dict:
    clipes = list(dados["clipes"])
    clipes.insert(max(0, min(len(clipes), para)), clipes.pop(de))
    return {**dados, "clipes": clipes}


def ajustar(dados: dict, k: int, d_inicio: float = 0.0, d_fim: float = 0.0, duracao_live: float = 0.0) -> dict:
    """Mexe no comeco/fim do clipe k (os botoes +-2 s). Nunca fica com menos de 2 s nem sai da live."""
    clipes = list(dados["clipes"])
    c = dict(clipes[k])
    a, b = max(0.0, c["inicio"] + d_inicio), c["fim"] + d_fim
    if duracao_live:
        b = min(duracao_live, b)
    if b - a >= 2.0:
        c["inicio"], c["fim"] = round(a, 3), round(b, 3)
    clipes[k] = c
    return {**dados, "clipes": clipes}


def trocar_por_sobra(dados: dict, k: int, s: int) -> dict:
    """O clipe k sai (vai para as sobras) e a sobra s entra no lugar dele (com o capitulo dele)."""
    clipes, sobras = list(dados["clipes"]), list(dados.get("sobras") or [])
    velho, novo = clipes[k], sobras.pop(s)
    clipes[k] = {**novo, "capitulo": velho.get("capitulo", "")}
    sobras = sorted(sobras + [{**velho, "capitulo": ""}], key=lambda m: -float(m["nota"]))
    return {**dados, "clipes": clipes, "sobras": sobras}


# ------------------------------------------------------------------ escolher (com ou sem o Claude)
def escolher(pasta: Path, usar_claude: bool = True, cancelar=None, avisar=print, pedir=None) -> dict:
    """Monta e grava o compilacao.json. pedir = funcao de teste no lugar do Claude (pedir(texto, validar))."""
    from nucleo import claude_local

    pasta = Path(pasta)
    fontes = fontes_do_projeto(pasta)
    if not fontes:
        raise RuntimeError("Esta retrospectiva não tem nenhuma live.")
    faltam = faltam_melhores(fontes)
    if faltam:
        avisar("Sem os melhores momentos (ficam de fora): " + ", ".join(f["nome"] for f in faltam))
    lista = momentos(fontes)
    if not lista:
        raise RuntimeError("Nenhuma live tem os melhores momentos escolhidos. Prepare as lives antes.")
    alvo = alvo_do_projeto(pasta)
    nome = (ler_json(pasta / "projeto.json", {}) or {}).get("nome") or pasta.name
    escolha, origem = None, "notas"
    if usar_claude and (pedir is not None or claude_local.disponivel()):
        texto = pedido(nome, lista, alvo, fontes)
        validar = validador(lista, alvo)
        try:
            if pedir:
                resposta = pedir(texto, validar)
            else:
                resposta = claude_local.pedir_json(texto, validar, cancelar or threading.Event(), avisar)
            escolha, origem = da_resposta(resposta, lista), "claude"
        except claude_local.Cancelado:
            raise
        except Exception as e:
            avisar(f"O Claude não conseguiu montar a retrospectiva ({e}); escolhi pelas notas.")
    if escolha is None:
        clipes, sobras = escolher_pelas_notas(lista, alvo)
        escolha = {"clipes": capitulos_por_episodio(clipes), "sobras": sobras, "titulo": str(nome), "descricao": "",
                   "tags": []}  # fmt: skip
    dados = montar(escolha, alvo, origem)
    gravar(pasta, dados)
    return dados


def main():
    args = sys.argv[1:]
    if not args:
        print("Uso: python -m videos_longos.compilacao <pasta da compilacao> [--sem-claude] [--preparar]")
        sys.exit(1)
    pasta = Path(args[0])
    if "--preparar" in args:
        from videos_longos.preparar_fontes import preparar_da_compilacao

        preparar_da_compilacao(pasta)
    dados = escolher(pasta, usar_claude="--sem-claude" not in args)
    print(f"\nPronto: {len(dados['clipes'])} clipes, {tempo_txt(duracao(dados['clipes']))} "
          f"(pedido: {tempo_txt(dados['alvo'])}), {len(dados['sobras'])} sobras para trocar.")  # fmt: skip
    for c in dados["clipes"]:
        print(f"  {rotulo_ep(c['ep']):>6}  {tempo_txt(c['inicio'])}  {tempo_txt(c['fim'] - c['inicio'])}  "
              f"nota {c['nota']:g}  {c['titulo']}" + (f"   [capítulo: {c['capitulo']}]" if c["capitulo"] else ""))  # fmt: skip


if __name__ == "__main__":
    rodar(main)
