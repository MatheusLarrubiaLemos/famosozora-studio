# PRONTO PARA PUBLICAR? nas telas novas (1.25.0): o quadro da revisao antes de publicar. A conta fica em
# publicacao/conferencia.py; a parte demorada (medir o video, o Claude olhar o comeco) roda em publicacao/medir_video.py.
# A tela fica em web/conferencia.js.
import uuid
from pathlib import Path

from interface_web.acoes import Aviso, rodar_script, tarefas
from nucleo.comum import carregar_config, gravar_json

MODULO = "publicacao.medir_video"
_pedidos = {}  # id da tarefa -> os videos que ela esta conferindo


def _itens(dados: dict) -> list:
    from interface_web import paginas

    itens = paginas._revisoes.get(str(dados.get("id")))
    if itens is None:
        raise Aviso("Essa revisão já foi fechada. Abra de novo.")
    return itens


def _rodando(itens: list) -> str:
    """A tarefa que ja esta conferindo estes videos ("" = nenhuma)."""
    videos = {str(i["video"]) for i in itens}
    return next((t["id"] for t in tarefas() if t["situacao"] == "rodando" and t["modulo"] == MODULO
                 and videos & _pedidos.get(t["id"], set())), "")  # fmt: skip


def medir(itens: list, de_novo: bool = False) -> str:
    """Comeca a conferir os que faltam, noutro processo. Devolve a tarefa ("" = ja esta tudo conferido)."""
    from publicacao import medir_video

    cfg = carregar_config()
    if not cfg.get("conferir_antes", True):
        return ""
    rodando = _rodando(itens)
    ja = set().union(*(_pedidos.get(t["id"], set()) for t in tarefas() if t["situacao"] == "rodando"))
    itens = [i for i in itens if str(i["video"]) not in ja and Path(i["video"]).is_file()]
    if de_novo:
        medir_video.esquecer(itens)
    faltam = [i for i in itens if medir_video.falta(i, cfg)]
    if not faltam:
        return rodando
    medir_video.pasta().mkdir(parents=True, exist_ok=True)
    pedido = medir_video.pasta() / f"pedido {uuid.uuid4().hex[:8]}.json"
    gravar_json(pedido, {"itens": faltam})
    id_ = rodar_script(MODULO, str(pedido), projeto=str(faltam[0].get("projeto") or "")).id
    _pedidos[id_] = {str(i["video"]) for i in faltam}
    return id_


def ver(dados: dict) -> dict:
    from publicacao import conferencia

    itens = _itens(dados)
    it = next((i for i in itens if i["id"] == str(dados.get("item"))), None)
    if it is None:
        raise Aviso("Não achei esse vídeo na revisão.")
    r = conferencia.conferir(it)
    return {**r, "conferindo": _rodando([it]), "motivo": it.get("motivo_repetido") or "",
            "motivo_de_antes": conferencia.motivo_de_antes(it)}  # fmt: skip


def executar(acao: str, dados: dict):
    if acao == "conferir_ver":
        return ver(dados)
    if acao == "conferir_medir":
        return {"tarefa": medir(_itens(dados), bool(dados.get("de_novo")))}
    return None
