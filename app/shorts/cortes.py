# Le o cortes.json (escrito pelo Claude) e cuida do formato: versao, migracao automatica dos formatos antigos
# (com copia de seguranca, que nunca apaga a copia de antes), valores padrao dos campos novos e o teto opcional de
# Shorts por video ("maximo_shorts" no config.json; vazio = sem limite).
# Todo campo depois de inicio e fim e opcional. O que veio na versao 4 (escolha com nota e juiz):
#   "nota100" e "pontos" (a nota de 0 a 100 e de onde ela veio), "prova" (a frase da piada), "virada" (quando ela
#   acontece), "texto_tela", "enquadramento", "foco", "area", "efeitos_video", "fontes" (quem apontou o trecho)
#   "situacao": "avaliar" = sugestao que ainda nao passou pela nota: NAO vira Short ate ser avaliada
#   "descartado": true (nao vira Short) + "descartado_motivo", quando quem tirou foi a nota
#   "do_dono": true = candidato que o dono mandou fazer (na tela da escolha), mesmo sem passar na nota
import re
import shutil
from pathlib import Path

from nucleo.comum import gravar_json, ler_json, ler_tempo

# 1 = lista solta; 2 = {"cortes": [...], "correcoes": {...}}; 3 = + clima, motivo, nota e sons; 4 = + nota de 0 a 100
VERSAO = 4
DA_SERIE = "melhores_serie"  # "origem" dos Shorts que os melhores momentos de serie sugeriram
AVALIAR = "avaliar"
CLIMAS = ("engracado", "epico", "tenso", "emocionante", "calmo", "caotico")
NOTA_PADRAO = 5


def _sem_acento(t: str) -> str:
    import unicodedata

    t = unicodedata.normalize("NFD", str(t or "").strip().lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def clima_do(corte: dict) -> str:
    """'Engraçado' -> 'engracado'. Clima desconhecido ou vazio -> '' (usa a pasta geral)."""
    c = _sem_acento(corte.get("clima", "")).replace("ç", "c")
    return c if c in CLIMAS else ""


def nota_do(corte: dict) -> float:
    """A nota de 1 a 10 (a que as telas mostram e ordenam). Corte so com a nota de 0 a 100: ela dividida por 10."""
    nota = corte.get("nota")
    if nota is None and corte.get("nota100") is not None:
        nota = nota100_do(corte) / 10
    try:
        return max(1.0, min(10.0, float(NOTA_PADRAO if nota is None else nota)))
    except (TypeError, ValueError):
        return float(NOTA_PADRAO)


def nota100_do(corte: dict) -> float:
    """A nota de 0 a 100. Corte antigo, sem ela: a nota de 1 a 10 vezes 10."""
    try:
        return max(0.0, min(100.0, float(corte["nota100"])))
    except (KeyError, TypeError, ValueError):
        return nota_do({"nota": corte.get("nota")}) * 10


def mesmo_trecho(a: float, b: float, c: float, d: float) -> bool:
    """[a, b] e [c, d] sao o mesmo lance? (mais da metade do menor cai dentro do outro)"""
    return min(b, d) - max(a, c) > 0.5 * min(b - a, d - c)


def sons_do(corte: dict) -> list:
    """Sugestoes de som do Claude que tem tempo valido (o resto e ignorado sem dar erro)."""
    out = []
    for s in corte.get("sons") or []:
        if not isinstance(s, dict):
            continue
        try:
            tempo = ler_tempo(s.get("tempo"))
        except (TypeError, ValueError):
            continue
        tipo = "musica" if str(s.get("tipo", "")).lower() == "musica" else "efeito"
        out.append({**s, "tempo": tempo, "tipo": tipo})
    return sorted(out, key=lambda s: s["tempo"])


def migrar(dados):
    """Leva qualquer formato antigo para a versao 4. Devolve (dados novos, mudou?).
    Os campos que ja existiam nao mudam; os novos sao opcionais (quem le usa os valores padrao)."""
    if isinstance(dados, list):
        return {"versao": VERSAO, "cortes": dados, "correcoes": {}}, True
    if not isinstance(dados, dict):
        return {"versao": VERSAO, "cortes": [], "correcoes": {}}, True
    novo = dict(dados)
    novo.setdefault("cortes", [])
    novo.setdefault("correcoes", {})
    mudou = novo.get("versao") != VERSAO or "cortes" not in dados
    novo["versao"] = VERSAO
    return novo, mudou


def ler_cortes(pasta: Path, gravar_migracao: bool = True, fila_itens: list | None = None):
    """O cortes.json ja na versao 4, ou None se o arquivo tem erro de formatacao (ou nao existe).
    Formato antigo: guarda uma copia (cortes.bak.json) e grava a versao 4. Os Shorts que a serie tinha posto direto
    aqui (1.20.0) e em que ninguem mexeu ficam "avaliar": primeiro passam pela nota, como todos os outros.
    fila_itens = a fila de publicacao, para quem le varios projetos nao ler a fila varias vezes."""
    pasta = Path(pasta)
    arq = pasta / "cortes.json"
    dados = ler_json(arq, None)
    if dados is None:
        return None
    novo, mudou = migrar(dados)
    marcou = _marcar_sugestoes(pasta, novo["cortes"], mudou, fila_itens)
    if gravar_migracao and (mudou or marcou):
        if mudou:
            _guardar_copia(arq, dados.get("versao") if isinstance(dados, dict) else 1)
        gravar_json(arq, novo)
    return novo


def _guardar_copia(arq: Path, versao):
    """Copia do arquivo antigo antes de mudar o formato. Copia que ja existe nunca e trocada: a nova ganha outro nome
    (cortes.bak.json, cortes.v3.bak.json, cortes.v3.bak2.json...)."""
    versao = versao if isinstance(versao, int) else 2
    nomes = ["cortes.bak.json", f"cortes.v{versao}.bak.json", *(f"cortes.v{versao}.bak{k}.json" for k in range(2, 50))]
    for nome in nomes:
        copia = arq.with_name(nome)
        if not copia.exists():
            shutil.copy2(arq, copia)
            return
        if copia.read_bytes() == arq.read_bytes():
            return


def esperando(corte) -> bool:
    """Sugestao que ainda nao passou pela nota ("situacao": "avaliar"): nao vira Short por enquanto."""
    return isinstance(corte, dict) and corte.get("situacao") == AVALIAR and not corte.get("descartado")


def _marcar_sugestoes(pasta: Path, cortes, era_antigo: bool, fila_itens=None) -> bool:
    """Arquivo antigo: os Shorts da serie passam a esperar a nota. Em qualquer versao: aquele em que o dono ja mexeu
    (editou, pos na fila ou publicou) nao espera nada, a vontade dele vale mais. Devolve True se mudou algo."""
    if not isinstance(cortes, list):
        return False
    da_serie = [n for n, c in enumerate(cortes, 1) if isinstance(c, dict) and not c.get("descartado")
                and (esperando(c) or (era_antigo and c.get("origem") == DA_SERIE))]  # fmt: skip
    if not da_serie:
        return False
    mexidos = {n for n, porque in em_uso(pasta, fila_itens).items() if porque != "gerado"}
    mudou = False
    for n in da_serie:
        c = cortes[n - 1]
        if n in mexidos and c.get("situacao") == AVALIAR:
            c.pop("situacao")
            mudou = True
        elif n not in mexidos and c.get("situacao") != AVALIAR:
            c["situacao"] = AVALIAR
            mudou = True
    return mudou


def em_uso(pasta: Path, fila_itens: list | None = None) -> dict:
    """{numero: "gerado" | "editado" | "na fila" | "publicado"}: os cortes que ja tem Short pronto, que o dono editou,
    que estao na fila ou no ar. O mp4, a edicao e a fila guardam o NUMERO: esses cortes nao podem trocar de lugar.
    (Vale o motivo mais forte: publicado > na fila > editado > gerado.)"""
    pasta = Path(pasta)
    out = {}
    prontos = pasta / "prontos"
    if prontos.is_dir():
        for f in prontos.glob("*.mp4"):
            m = re.match(r"(\d+) - ", f.name)
            if m:
                out[int(m.group(1))] = "gerado"
    for subpasta, final in (("legendas", "_editada"), ("edicao_shorts", "_edicao"), ("edicao_shorts", "_autoedit")):
        for f in (pasta / subpasta).glob(f"*{final}.json"):
            numero = f.stem[: -len(final)]
            if numero.isdigit():
                out[int(numero)] = "editado"
    if fila_itens is None:
        try:
            from publicacao import fila

            fila_itens = fila.itens()
        except Exception:  # sem a fila (arquivo aberto ou estragado): vale o que esta no projeto
            fila_itens = []
    no_ar, na_fila = set(), set()
    for i in fila_itens:
        if i.get("tipo") == "short" and i.get("projeto") == pasta.name and str(i.get("n") or "").isdigit():
            (no_ar if i.get("status") in ("agendado", "publicado") else na_fila).add(int(i["n"]))
    shorts = (ler_json(prontos / "publicacao.json", {}) or {}).get("shorts")
    for s in shorts if isinstance(shorts, list) else []:
        if not isinstance(s, dict) or not str(s.get("n") or "").isdigit():
            continue
        if any((s.get("postado") or {}).values()):
            no_ar.add(int(s["n"]))
        elif s.get("agendado_para"):
            na_fila.add(int(s["n"]))
    out.update(dict.fromkeys(na_fila, "na fila"))
    out.update(dict.fromkeys(no_ar, "publicado"))
    return out


def ja_escolheu(dados) -> bool:
    """O Claude ja escolheu os cortes deste video? Lista vazia conta (nada passou). Lista so com sugestoes da serie que
    esperam a nota (ou que ela reprovou) NAO conta, a nao ser que a live inteira ja tenha sido lida ("escolhido"): a
    etapa "Escolher os cortes" continua pedindo."""
    if not isinstance(dados, dict):
        return False
    cortes = dados.get("cortes")
    if dados.get("escolhido") or not isinstance(cortes, list) or not cortes:
        return True
    return not all(esperando(c) or (isinstance(c, dict) and c.get("origem") == DA_SERIE and c.get("descartado_motivo"))
                   for c in cortes)  # fmt: skip


ARQ_SUGERIDOS = "shorts_sugeridos.json"  # em <projeto>\\analise: os Shorts que a serie sugeriu (videos_longos/kit_serie)


def ler_sugeridos(pasta: Path) -> list:
    """As sugestoes da serie guardadas neste projeto ([] = nenhuma). "situacao" vazia = ainda espera a nota."""
    dados = ler_json(Path(pasta) / "analise" / ARQ_SUGERIDOS, None)
    lista = dados.get("sugestoes") if isinstance(dados, dict) else None
    return [s for s in lista if isinstance(s, dict)] if isinstance(lista, list) else []


def sugestoes_esperando(pasta: Path, cortes: list) -> int:
    """Quantos Shorts sugeridos pela serie ainda esperam a nota (os guardados a parte e os do cortes.json antigo)."""
    return sum(1 for s in ler_sugeridos(pasta) if not s.get("situacao")) + sum(1 for c in cortes if esperando(c))


def maximo_de_shorts(cfg: dict):
    """O teto do config.json (numero > 0) ou None = sem limite. E so um teto, nunca uma meta."""
    try:
        m = int(cfg.get("maximo_shorts") or 0)
    except (TypeError, ValueError):
        return None
    return m if m > 0 else None


CAMPOS_DE_TITULO = ("titulo", "youtube_titulo", "youtube_titulo_en")


def sem_nome_do_video(titulo: str, nome_video: str) -> str:
    """Tira o nome do video quando ele vem colado no FIM do titulo: "Explodi a bike - Bully ep 4",
    "... | Bully ep 4", "... (Bully ep 4)", "... #Bully ep 4". Titulo que e so o nome do video fica como esta."""
    titulo = str(titulo or "").strip()
    nome = _sem_acento(nome_video)
    if not nome or len(nome) < 3:
        return titulo
    separador = r"\s*[\-–—|:•·#(\[]+\s*"  # precisa de um separador de verdade (so espaco nao vale)
    padrao = separador + r"\s*".join(re.escape(c) for c in nome.replace(" ", "")) + r"[\s)\]!.]*$"
    m = re.search(padrao, _sem_acento(titulo))
    if not m or not titulo[: m.start()].strip():
        return titulo
    return titulo[: m.start()].rstrip()


def limpar_titulos(cortes: list, nome_video: str) -> int:
    """Tira o nome do video do fim dos titulos de cada corte. Devolve quantos titulos mudaram."""
    mudou = 0
    for c in cortes:
        if not isinstance(c, dict):
            continue
        for campo in CAMPOS_DE_TITULO:
            if isinstance(c.get(campo), str):
                novo = sem_nome_do_video(c[campo], nome_video)
                if novo != c[campo]:
                    c[campo] = novo
                    mudou += 1
    return mudou


def descartado(corte) -> bool:
    """Corte que voce excluiu no editor, ou que a nota reprovou ("descartado": true): nao vira Short de novo."""
    return isinstance(corte, dict) and bool(corte.get("descartado"))


def descartar_corte(pasta: Path, n: int, descartar: bool = True) -> bool:
    """Marca (ou desmarca) o corte n como descartado no cortes.json. Devolve True se achou o corte."""
    dados = ler_cortes(pasta)
    if not dados or not isinstance(dados["cortes"], list) or not 0 < n <= len(dados["cortes"]):
        return False
    corte = dados["cortes"][n - 1]
    if not isinstance(corte, dict):
        return False
    if descartar:
        corte["descartado"] = True
    else:
        corte.pop("descartado", None)
        corte.pop("descartado_motivo", None)
    gravar_json(pasta / "cortes.json", dados)
    return True


def do_dono(corte) -> bool:
    """Corte que o dono escolheu com a mao dele: criado no editor, ou um candidato que ele mandou fazer."""
    return isinstance(corte, dict) and (corte.get("origem") == "editor" or bool(corte.get("do_dono")))


def escolhidos(cortes: list, maximo) -> set:
    """Numeros (1, 2, 3...) dos cortes que viram Short: todos, ou os de nota mais alta ate o teto (os que o dono escolheu
    com a mao dele entram primeiro). Descartado e sugestao que ainda espera a nota ficam de fora.
    O numero do arquivo continua sendo a posicao no cortes.json (para nao baguncar o que ja foi revisado)."""
    numeros = [n for n, c in enumerate(cortes, 1) if not descartado(c) and not esperando(c)]
    if maximo is None or len(numeros) <= maximo:
        return set(numeros)
    ordem = sorted(numeros, key=lambda n: (not do_dono(cortes[n - 1]), -nota100_do(cortes[n - 1]), n))
    return set(ordem[:maximo])


MENSAGEM_ZERO = "Nenhum trecho forte o bastante nesse vídeo."
