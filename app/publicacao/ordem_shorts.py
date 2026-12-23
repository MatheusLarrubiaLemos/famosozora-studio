# ORDEM DOS SHORTS: quando varios Shorts prontos ganham data de uma vez, intercala os jogos, para o canal nao passar
# muitos dias no mesmo. No maximo 2 seguidos do mesmo jogo ("shorts_seguidos_do_jogo" no config.json; 0 = desligado),
# contando os que ja estao na fila, sempre que existe outro jogo para por no meio. So muda QUEM fica com cada data: o
# que ja esta na fila nao se mexe.
# Tambem cuida do ESTOQUE (Shorts prontos sem data): dia que ficou sem Short usa o estoque, e nunca um Short fraco so
# para preencher.
from collections import Counter, deque
from pathlib import Path

from nucleo import comum
from nucleo.comum import carregar_config, ler_json
from publicacao import fila
from publicacao.horario import DIAS_DA_SEMANA, em_brasilia, iso

SEGUIDOS = 2
LIVRE = None  # no calendario: um dia que ainda vai receber um Short


def maximo_seguidos(cfg: dict) -> int:
    try:
        return max(0, int(cfg.get("shorts_seguidos_do_jogo", SEGUIDOS)))
    except (TypeError, ValueError):
        return SEGUIDOS


class Jogos:
    """O jogo de cada projeto (o anotado, o da serie dele ou um jogo conhecido no nome do video), lido uma vez so."""

    def __init__(self):
        self._conhecidos = None
        self._de = {}

    def nome(self, projeto: str) -> str:
        """O nome do jogo, ou "" quando nao da para saber."""
        from videos_longos import retrospectiva

        if projeto not in self._de:
            if self._conhecidos is None:
                self._conhecidos = retrospectiva.jogos_conhecidos()
            dados = ler_json(comum.PASTA_SHORTS / projeto / "projeto.json", {}) if projeto else {}
            dados = dados if isinstance(dados, dict) else {}
            video = Path(str(dados.get("video") or projeto))
            self._de[projeto] = retrospectiva.jogo_da_live(video, dados, self._conhecidos)
        return self._de[projeto]

    def chave(self, projeto: str) -> str:
        from videos_longos.roteiro_retrospectiva import chave_do_jogo

        return chave_do_jogo(self.nome(projeto))


# ------------------------------------------------------------------ as contas (sem ler arquivo nenhum)
def intercalar(jogos: list, calendario: list, maximo: int = SEGUIDOS) -> list:
    """Quem vai em cada dia LIVRE do calendario: as posicoes de 'jogos', na ordem dos dias. calendario = um item por
    Short, em ordem de data: o jogo de quem ja esta na fila, ou LIVRE. jogos = o jogo de cada Short novo ("" = nao
    sei: nao conta como repetido). Nao da para ficar no maximo? Procura a menor sequencia que da (3, 4...). Fora isso,
    vale a ordem que veio."""
    if maximo <= 0:
        return list(range(len(jogos)))
    for limite in range(maximo, maximo + len(jogos) + 1):
        ordem = _com_limite(jogos, calendario, limite)
        vez = iter(ordem)
        dias = [(jogos[next(vez)], True) if j is LIVRE else (j, False) for j in calendario]
        if maior_sequencia(dias)[1] <= limite:
            break
    return ordem


def _com_limite(jogos: list, calendario: list, maximo: int) -> list:
    """Uma passada pelo calendario tentando nao passar de 'maximo' seguidos."""
    esperando = {}
    for k, jogo in enumerate(jogos):
        esperando.setdefault(jogo, deque()).append(k)
    depois = _iguais_depois(calendario)
    ultimo, seguidos, falta, ordem = "", 0, len(jogos), []
    for dia, jogo in enumerate(calendario):
        if jogo is LIVRE:

            def vizinhos(j, ultimo=ultimo, seguidos=seguidos, dia=dia):
                """Quantos do mesmo jogo ficam colados neste dia, antes e depois."""
                return (seguidos if j and j == ultimo else 0) + (depois[dia][1] if j and j == depois[dia][0] else 0)

            jogo = _da_vez(esperando, falta, maximo, vizinhos)
            ordem.append(esperando[jogo].popleft())
            falta -= 1
            if not esperando[jogo]:
                del esperando[jogo]
        seguidos = seguidos + 1 if jogo and jogo == ultimo else 1
        ultimo = jogo
    return ordem


def _iguais_depois(calendario: list) -> list:
    """Para cada dia: (jogo, quantos) dos que ja estao na fila logo depois dele, sem dia livre no meio."""
    out, atual = [("", 0)] * len(calendario), ("", 0)
    for k in range(len(calendario) - 1, -1, -1):
        out[k] = atual
        jogo = calendario[k]
        atual = ("", 0) if not jogo else (jogo, atual[1] + 1) if jogo == atual[0] else (jogo, 1)
    return out


def _da_vez(esperando: dict, falta: int, maximo: int, vizinhos) -> str:
    """O jogo do proximo Short. O primeiro da ordem que cabe, a nao ser que o jogo com mais Shorts va precisar de todos
    os outros para se separar: ai comeca por ele (gastar os outros agora deixaria uma fila do mesmo jogo no fim)."""
    maior = max((j for j in esperando if j), key=lambda j: len(esperando[j]), default="")
    if maior and vizinhos(maior) < maximo:
        separadores = -(-len(esperando[maior]) // maximo) - 1
        if falta - len(esperando[maior]) <= separadores:
            return maior
    # sem nenhum que caiba, o que deixa a menor sequencia
    return min(esperando, key=lambda j: (max(0, vizinhos(j) + 1 - maximo), esperando[j][0]))


def maior_sequencia(dias: list) -> tuple:
    """(jogo, quantos) da maior sequencia do mesmo jogo que tem pelo menos um Short novo. dias = [(jogo, novo?)]."""
    melhor, jogo, quantos, tem_novo = ("", 0), "", 0, False
    for j, novo in dias:
        if not j or j != jogo:
            jogo, quantos, tem_novo = j, 0, False
        quantos, tem_novo = quantos + 1, tem_novo or novo
        if j and tem_novo and quantos > melhor[1]:
            melhor = (j, quantos)
    return melhor


# ------------------------------------------------------------------ a fila e os rascunhos
def _da_fila(jogos: Jogos) -> list:
    """[(quando, jogo)] dos Shorts na fila, agendados ou no ar, em ordem (os ja publicados: so os ultimos 15)."""
    shorts = [i for i in fila.itens() if i["tipo"] == "short" and i["status"] != "erro"]
    shorts.sort(key=lambda i: em_brasilia(i["horario"]))
    no_ar = sum(i["status"] == "publicado" for i in shorts)
    return [(em_brasilia(i["horario"]), jogos.chave(i.get("projeto", ""))) for i in shorts[max(0, no_ar - 15) :]]


def organizar(itens: list, cfg: dict | None = None, datas: list | None = None) -> list:
    """Os rascunhos na ordem de publicacao, cada um com a sua data. datas = os dias para usar (sem elas, os dos
    proprios rascunhos)."""
    maximo = maximo_seguidos(cfg if cfg is not None else carregar_config())
    datas = sorted(em_brasilia(d) for d in datas or [i["horario"] for i in itens])[: len(itens)]
    ordem = list(range(len(itens)))
    if maximo and itens:
        jogos = Jogos()
        dias = sorted(_da_fila(jogos) + [(d, LIVRE) for d in datas], key=lambda x: x[0])
        ordem = intercalar([jogos.chave(i.get("projeto", "")) for i in itens], [j for _, j in dias], maximo)
    novos = [itens[k] for k in ordem]
    for item, quando in zip(novos, datas):
        item["horario"] = iso(quando)
    return novos


def aviso_de_sequencia(itens: list, cfg: dict | None = None) -> str:
    """A frase para a revisao quando vao sair mais Shorts seguidos do mesmo jogo do que o combinado, ou ""."""
    maximo = maximo_seguidos(cfg if cfg is not None else carregar_config())
    shorts = [i for i in itens if i["tipo"] == "short"]
    if not maximo or not shorts:
        return ""
    jogos = Jogos()
    novos = [(em_brasilia(i["horario"]), jogos.chave(i.get("projeto", "")), True) for i in shorts]
    dias = sorted([(q, j, False) for q, j in _da_fila(jogos)] + novos, key=lambda x: x[0])
    jogo, quantos = maior_sequencia([(j, novo) for _, j, novo in dias])
    if quantos <= maximo:
        return ""
    nome = next(jogos.nome(i["projeto"]) for i in shorts if jogos.chave(i.get("projeto", "")) == jogo)
    outros = sum(
        n for projeto, n in _prontos({str(i.get("video")) for i in shorts}).items() if jogos.chave(projeto) != jogo
    )
    dica = (f"Há {outros} Short{'s' if outros > 1 else ''} de outros jogos sem data: com “Publicar todos os prontos”, o "
            "Studio intercala sozinho." if outros else "Não há Short pronto de outro jogo para pôr no meio.")  # fmt: skip
    return f"Vão sair {quantos} Shorts seguidos de {nome}. {dica}"


# ------------------------------------------------------------------ o estoque
def _prontos(menos=frozenset()) -> Counter:
    """{projeto: quantos Shorts prontos ainda sem data}. menos = os videos que ja estao nesta revisao."""
    ocupados = {i["video"] for i in fila.itens() if i["status"] in fila.ATIVOS} | set(menos)
    conta = Counter()
    for arq in comum.PASTA_SHORTS.glob("*/prontos/publicacao.json"):
        for s in (ler_json(arq, {}) or {}).get("shorts") or []:
            video = arq.parent / str(s.get("arquivo") or "")
            if not (s.get("postado") or {}).get("youtube") and str(video) not in ocupados and video.is_file():
                conta[arq.parent.parent.name] += 1
    return conta


def estoque() -> dict:
    """Quantos Shorts prontos estao sem data, ate que dia a fila cobre e os dias sem Short no meio dela."""
    from publicacao.horario import agora, dias_sem_short

    ocupados = fila.horarios_de_shorts()
    futuros = [h for h in ocupados if h.date() >= agora().date()]
    ultimo = max(futuros) if futuros else None
    return {"prontos": sum(_prontos().values()),
            "ate": f"{DIAS_DA_SEMANA[ultimo.weekday()]} {ultimo:%d/%m}" if ultimo else "",
            "vazios": [f"{d:%d/%m}" for d in dias_sem_short(ocupados, hora_dos_shorts())]}  # fmt: skip


def hora_dos_shorts(cfg: dict | None = None) -> str:
    from publicacao.horario import HORA_SHORTS

    return str((cfg if cfg is not None else carregar_config()).get("publicar_shorts_hora") or HORA_SHORTS)
