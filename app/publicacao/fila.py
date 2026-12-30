# Fila de publicacao: tudo o que foi mandado (ou vai ser mandado) para o YouTube, com horario e situacao.
# Fica em <pasta de trabalho>\configuracoes\fila_publicacao.json e sobrevive a fechar o app: ao abrir de novo,
# o Studio confere os pacotes e continua de onde parou.
# Situacoes (status) de cada item:
#   na fila   -> confirmado por voce, ainda nao foi para o Claude
#   enviando  -> o pedido foi para o Claude; esperando ele avisar (resultado.json no pacote). Com "modo": "direto", quem
#                esta mandando e o proprio Studio (canal/envio.py), que deixa o mesmo resultado.json
#   agendado  -> esta no YouTube com a data marcada (tem o link). "avisos" = o que ficou faltando (a thumb, a playlist...)
#   publicado -> o horario passou: o video ja esta no ar
#   erro      -> deu errado (o motivo fica em "erro"); da para mandar de novo
import functools
import json
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from nucleo.comum import CANAL_URL, LINK_DO_LONGO, PASTA_FILA, gravar_json, ler_json
from nucleo.registro import registrar
from publicacao.horario import agora, em_brasilia, iso

VERSAO = 1
STATUS = ("na fila", "enviando", "agendado", "publicado", "erro")
ATIVOS = ("na fila", "enviando", "agendado")  # ainda nao estao no ar
TEXTOS = ("descricao", "descricao_en")  # onde pode estar a marca do link do video longo
SEM_RESPOSTA_HORAS = 12  # "enviando" ha mais tempo que isso, sem resposta do Claude, vira erro
DIRETO = "direto"  # item["modo"] de quem vai pelo envio do proprio Studio
_vez = threading.RLock()


def _um_por_vez(funcao):
    """Ler, mudar e gravar a fila sem ninguem no meio: a tela confere a cada 5 s enquanto uma tarefa marca os itens."""

    @functools.wraps(funcao)
    def com_a_vez(*args, **kwargs):
        with _vez:
            return funcao(*args, **kwargs)

    return com_a_vez


def arquivo() -> Path:
    return PASTA_FILA / "fila_publicacao.json"


def migrar(dados) -> tuple:
    """Leva o arquivo para a versao atual. Devolve (dados, mudou?)."""
    if isinstance(dados, list):  # nunca existiu, mas se alguem gravar so a lista, aproveita
        return {"versao": VERSAO, "itens": dados}, True
    if not isinstance(dados, dict):
        return {"versao": VERSAO, "itens": []}, True
    novo = dict(dados)
    novo.setdefault("itens", [])
    mudou = novo.get("versao") != VERSAO
    novo["versao"] = VERSAO
    return novo, mudou


def _do_disco(arq: Path):
    """O que esta gravado; None = nao existe ou esta estragado. Preso por um instante (outra parte do Studio gravando, o
    antivirus): espera, porque tratar isso como "estragado" jogaria a fila fora."""
    for k in range(1, 9):
        try:
            return json.loads(arq.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return None
        except OSError:
            if k == 8:
                raise
            time.sleep(0.05 * k)


def ler() -> dict:
    arq = arquivo()
    dados = _do_disco(arq)
    if dados is None:
        if not arq.exists():
            return {"versao": VERSAO, "itens": []}
        arq.replace(arq.with_suffix(".estragado.json"))  # estragado: guarda, e volta para a ultima que foi gravada
        dados = _do_disco(arq.with_suffix(".copia.json"))
        if dados is None:
            return {"versao": VERSAO, "itens": []}
        gravar_json(arq, dados)
    novo, mudou = migrar(dados)
    if mudou:
        bak = arq.with_suffix(".bak.json")
        if not bak.exists():
            bak.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
        gravar(novo)
    return novo


def gravar(dados: dict):
    """Grava a fila inteira de uma vez (gravar_json usa um arquivo temporario: se o PC desligar no meio,
    a fila antiga fica inteira)."""
    arq = arquivo()
    arq.parent.mkdir(parents=True, exist_ok=True)
    gravar_json(arq, dados)
    gravar_json(arq.with_suffix(".copia.json"), dados)  # a fila diz o que ja foi publicado: perder isso repetiria video


def itens() -> list:
    return ler()["itens"]


def novo_item(tipo: str, projeto: str, video: Path, titulo: str, horario, **extra) -> dict:
    """Item novo (ainda nao gravado). tipo: 'short' ou 'longo'."""
    agora_txt = datetime.now().isoformat(timespec="seconds")
    item = {"id": uuid.uuid4().hex[:10], "tipo": tipo, "projeto": projeto, "video": str(video), "titulo": titulo,
            "descricao": "", "tags": [], "playlist": "", "horario": iso(horario), "caminho": "claude",
            "status": "na fila", "link": "", "erro": "", "pacote": "", "criado_em": agora_txt,
            "atualizado_em": agora_txt}  # fmt: skip
    item.update(extra)
    return item


def rotulo_episodio(item: dict) -> str:
    """"Ep 2 de 4" (video longo de uma live separada em varios episodios), ou ""."""
    if item.get("rotulo"):  # melhores momentos de serie: "Completo", "Parte 1", "Top 10"
        return str(item["rotulo"])
    ep = item.get("episodio") if isinstance(item.get("episodio"), dict) else {}
    try:
        numero, total = int(ep.get("numero") or 0), int(ep.get("total") or 0)
    except (TypeError, ValueError):
        return ""
    return f"Ep {numero} de {total}" if total > 1 and numero else ""


def titulo_na_lista(item: dict) -> str:
    """O titulo como aparece nas listas: com "Ep 2 de 4 · " na frente quando e um episodio de varios."""
    rotulo = rotulo_episodio(item)
    return f"{rotulo} · {item.get('titulo', '')}" if rotulo else str(item.get("titulo", ""))


@_um_por_vez
def adicionar(novos: list) -> list:
    dados = ler()
    dados["itens"].extend(novos)
    gravar(dados)
    return novos


@_um_por_vez
def atualizar(id_: str, **campos) -> dict | None:
    dados = ler()
    for item in dados["itens"]:
        if item["id"] == id_:
            item.update(campos)
            item["atualizado_em"] = datetime.now().isoformat(timespec="seconds")
            gravar(dados)
            return item
    return None


@_um_por_vez
def remover(id_: str) -> bool:
    dados = ler()
    antes = len(dados["itens"])
    dados["itens"] = [i for i in dados["itens"] if i["id"] != id_]
    gravar(dados)
    return len(dados["itens"]) < antes


CONCLUIDOS = ("agendado", "publicado", "erro")  # o "Limpar a lista" esconde estes


@_um_por_vez
def limpar_concluidos() -> int:
    """Botao "Limpar a lista" (1.9.2): ESCONDE da lista os agendados, os no ar e os com erro (os "na fila" e
    "com o Claude..." ficam, porque ainda estao andando). Nao apaga: os dias ja ocupados continuam contando para o
    proximo dia livre dos Shorts, o mesmo video nao e publicado duas vezes e os pacotes antigos continuam sendo
    limpos. Devolve quantos escondeu."""
    dados = ler()
    n = 0
    for i in dados["itens"]:
        if i["status"] in CONCLUIDOS and not i.get("oculto"):
            i["oculto"] = True
            n += 1
    if n:
        gravar(dados)
    return n


@_um_por_vez
def mostrar_escondidos() -> int:
    """Desfaz o "Limpar a lista": tudo volta a aparecer. Devolve quantos voltaram."""
    dados = ler()
    n = sum(1 for i in dados["itens"] if i.pop("oculto", None))
    if n:
        gravar(dados)
    return n


@_um_por_vez
def apagar_tudo() -> list:
    """Botao "Apagar tudo" (1.15.0): tira DE VEZ todos os itens da fila, inclusive os escondidos, os agendados e os
    que ainda estao na fila. Nao cancela nada no YouTube. Depois disso os dias desses Shorts deixam de contar como
    ocupados e eles somem da aba Reels e TikTok. Devolve os itens tirados (para a tela levar os pacotes para a
    Lixeira)."""
    dados = ler()
    tirados = dados["itens"]
    if tirados:
        dados["itens"] = []
        gravar(dados)
    return tirados


def pegar(id_: str) -> dict | None:
    return next((i for i in itens() if i["id"] == id_), None)


def ordenados() -> list:
    return sorted(itens(), key=lambda i: i.get("horario") or "")


def proximos() -> list:
    """O que ainda vai sair (na fila, enviando ou agendado), do mais cedo para o mais tarde."""
    return [i for i in ordenados() if i["status"] in ATIVOS]


def horarios_de_shorts() -> list:
    """Horarios ja ocupados por Shorts (menos os que deram erro): para o calculo do proximo dia livre. Conta tambem os que estao
    no canal e nao passaram por esta fila."""
    return [em_brasilia(i["horario"]) for i in com_os_do_canal() if i["tipo"] == "short" and i["status"] != "erro"]


def com_os_do_canal() -> list:
    """Os itens da fila mais o que o canal ligado diz que saiu ou vai sair por fora dela. So para olhar datas, nunca para gravar."""
    meus = itens()
    try:
        from canal.videos import fora_da_fila

        return meus + fora_da_fila(meus)
    except Exception as e:  # noqa: BLE001 - sem os numeros do canal, vale a fila
        registrar("fila: não consegui ler os vídeos do canal", e)
        return meus


def na_fila(video: Path) -> dict | None:
    """O item ativo (ainda nao publicado) deste video, se tiver."""
    alvo = str(video)
    return next((i for i in itens() if i["video"] == alvo and i["status"] in ATIVOS), None)


def pendentes_em(caminhos) -> list:
    """Itens ainda nao publicados cujo video e um destes caminhos ou esta dentro de uma destas pastas."""
    caminhos = [Path(c) for c in caminhos]
    achados = []
    for item in itens():
        if item["status"] not in ATIVOS:
            continue
        video = Path(item["video"])
        if any(video == c or c in video.parents for c in caminhos):
            achados.append(item)
    return achados


def ler_resultado(pacote: str):
    """O resultado.json que o Claude grava no pacote quando termina: {"status": "agendado", "link": ...}."""
    if not pacote:
        return None
    dados = ler_json(Path(pacote) / "resultado.json", None)
    return dados if isinstance(dados, dict) and dados.get("status") else None


@_um_por_vez
def conferir(referencia: datetime | None = None) -> list:
    """Atualiza a situacao de cada item: le o resultado.json dos pacotes, marca como publicado o que ja passou
    do horario e como erro o que ficou sem resposta. Devolve [(item, situacao anterior)] do que mudou."""
    dados = ler()
    ref = em_brasilia(referencia) if referencia else agora()
    mudados, ligados = [], []
    for item in dados["itens"]:
        antes = item["status"]
        if item["status"] in ("na fila", "enviando", "erro"):
            r = ler_resultado(item.get("pacote", ""))
            if r and str(r["status"]).lower() in ("agendado", "publicado"):
                item["status"] = "agendado"
                item["link"] = str(r.get("link") or item.get("link") or "")
                item["erro"] = ""
                if r.get("avisos") or item.get("avisos"):
                    item["avisos"] = [str(a) for a in r.get("avisos") or []]
                if item["tipo"] == "short" and str(r.get("relacionado") or "").strip().lower() == "feito":
                    ligados.append(item)  # o Claude ja escolheu o "Video relacionado" (publicacao/relacionado.py)
            elif r and str(r["status"]).lower() == "erro" and item["status"] == "enviando":
                item["status"] = "erro"
                item["link"] = str(r.get("link") or item.get("link") or "")
                item["erro"] = str(r.get("motivo") or r.get("erro") or "o Claude avisou que deu erro")
            elif item["status"] == "enviando" and item.get("modo") != DIRETO and item.get("enviado_em"):
                enviado = datetime.fromisoformat(item["enviado_em"])
                if datetime.now() - enviado > timedelta(hours=SEM_RESPOSTA_HORAS):
                    item["status"] = "erro"
                    item["erro"] = "o Claude não respondeu (o resultado.json não apareceu). Confira no YouTube Studio."
        if item["status"] == "agendado" and em_brasilia(item["horario"]) <= ref:
            item["status"] = "publicado"
        if item["status"] != antes:
            item["atualizado_em"] = datetime.now().isoformat(timespec="seconds")
            mudados.append((dict(item), antes))
    trocou = trocar_links_dos_shorts(dados["itens"])
    if mudados or trocou:
        gravar(dados)
    if ligados:
        from publicacao import relacionado

        relacionado.marcar_itens(ligados)
    return mudados


def trocar_links_dos_shorts(lista: list) -> int:
    """Shorts que foram junto com o video longo (marca LINK_DO_LONGO na descricao): quando o link do longo chega, a
    marca vira o link dele aqui tambem (o texto do TikTok e do Reels sai daqui). Se o longo deu erro ou saiu da
    fila, vira o link do canal (foi o que o Claude usou no YouTube). Devolve quantos trocou."""
    por_id = {i["id"]: i for i in lista}
    n = 0
    for item in lista:
        if item.get("tipo") != "short" or not any(LINK_DO_LONGO in str(item.get(k) or "") for k in TEXTOS):
            continue
        longo = por_id.get(item.get("link_do_longo"))
        if longo and longo.get("link"):
            link = longo["link"]
        elif not longo or longo["status"] == "erro":
            link = CANAL_URL
        else:
            continue  # o longo ainda esta indo: espera o link dele
        for k in TEXTOS:
            if item.get(k):
                item[k] = str(item[k]).replace(LINK_DO_LONGO, link)
        n += 1
    return n
