# REVISAR O EPISODIO nas telas novas: antes de gerar, o dono ve as conversas que vao sair (com o total de minutos), o papo que
# pode sair, os cartoes, a recapitulacao do episodio anterior, os efeitos e os avisos. As contas e as mudancas ficam em
# videos_longos/revisao_episodio.py; a tela, em web/episodio.js.
import shutil
import threading
from pathlib import Path

from interface_web.acoes import Aviso, _pasta, rodar_script, tarefas
from interface_web.escolha import _tempo, _video
from nucleo.comum import gravar_json, ler_json
from videos_longos import revisao_episodio as rev

COPIA = "edicao.antes_da_revisao.json"  # como estava quando a tela abriu
DESFAZER_MAX = 30
GERAR, RECAPITULAR = "Gerar o episódio", "Montar a recapitulação"

_desfazer = {}  # pasta -> {"pilha": [edicao.json de antes de cada mudanca], "marca": o arquivo que esta tela gravou}
_trava = threading.Lock()


def _marca(arq: Path):
    try:
        s = arq.stat()
        return s.st_mtime_ns, s.st_size
    except OSError:
        return None


def _numero(dados: dict) -> int | None:
    try:
        return int(dados.get("episodio") or 0) or None
    except (TypeError, ValueError, OverflowError):
        raise Aviso("O episódio precisa ser um número (1 = o primeiro).") from None


def _com_tempo(itens: list) -> list:
    return [{**x, "tempo": _tempo(x["inicio"]), "dura": _tempo(x["segundos"])} for x in itens]


def _anteriores(pasta: Path) -> list:
    """As outras lives ja transcritas, da mais nova para a mais velha: o dono escolhe qual e o episodio anterior."""
    outras = [p for p in pasta.parent.iterdir() if p != pasta and (p / "transcricao.json").exists()]
    return [p.name for p in sorted(outras, key=lambda p: (p / "transcricao.json").stat().st_mtime, reverse=True)]


def _rodando(nome: str) -> list:
    return [t["nome"] for t in tarefas() if t["situacao"] == "rodando" and t["projeto"] == nome]


def contexto(pasta: Path, k: int | None = None) -> dict:
    """O plano do episodio, com o que impede de abrir dito em portugues (usado tambem pela tela da trilha, mesa.py)."""
    try:
        return rev.contexto(pasta, k)
    except rev.NaoDa as e:
        raise Aviso(str(e)) from None
    except SystemExit:
        raise Aviso("Não achei o ffmpeg do Studio. Feche e abra o Studio; se continuar, instale de novo.") from None


def estado(nome: str) -> dict:
    """O que esta rodando nesta live e quantas mudancas da para desfazer."""
    rodando, pasta = _rodando(nome), _pasta(nome)
    p = _desfazer.get(str(pasta)) or {}
    return {"gerando": GERAR in rodando, "montando": RECAPITULAR in rodando,
            "desfazer": len(p["pilha"]) if p and p["marca"] == _marca(pasta / "edicao.json") else 0}  # fmt: skip


def ver(nome: str, k: int | None = None) -> dict:
    pasta = _pasta(nome)
    d = rev.mostrar(contexto(pasta, k))
    for grupo in ("saem", "espera", "podem", "cortes"):
        d[grupo] = _com_tempo(d[grupo])
    for c in d["cartoes"]:
        c.update(quando=_tempo(c["no_video"]), tirou=_tempo(c["tirado"]), onde=_tempo(c["tempo"]))
    for e in d["efeitos"]:
        e["quando"] = _tempo(e["tempo"])
    for b in (a["botao"] for a in d["avisos"] if a["botao"]):  # a hora na live, para o dono ver antes de decidir
        b.update(tempo=_tempo(b["inicio"]), dura=_tempo(b["fim"] - b["inicio"]))
    r = d["recapitulacao"]
    if r:
        r["segundos"] = round(sum(c["fim"] - c["inicio"] for c in r["clipes"]))
        r["clipes"] = [{**c, "tempo": _tempo(c["inicio"])} for c in r["clipes"]]
        r["opcoes"] = [] if r["da_mesma_live"] else _anteriores(pasta)
    return {**d, "nome": nome, "video": _video(pasta), **estado(nome)}


def gravar(nome: str, k: int | None, o_que: str, pedido: dict):
    """Grava uma decisao do dono (e guarda como estava, para o Desfazer)."""
    pasta = _pasta(nome)
    arq = pasta / "edicao.json"
    with _trava:
        antes, p = ler_json(arq, None), _desfazer.get(str(pasta))
        if p is None or p["marca"] != _marca(arq):  # abriu agora, ou o editor gravou no meio: a pilha antiga nao vale
            p = {"pilha": []}
            if arq.exists():
                shutil.copy2(arq, pasta / COPIA)
        try:
            rev.mudar(pasta, k, o_que, pedido)
        except rev.NaoDa as e:
            raise Aviso(str(e)) from None
        _desfazer[str(pasta)] = {"pilha": [*p["pilha"], antes][-DESFAZER_MAX:], "marca": _marca(arq)}


def mudar(nome: str, k: int | None, o_que: str, pedido: dict) -> dict:
    """Grava uma decisao do dono e devolve a tela ja refeita."""
    gravar(nome, k, o_que, pedido)
    return ver(nome, k)


def voltar_uma(nome: str):
    pasta = _pasta(nome)
    arq = pasta / "edicao.json"
    with _trava:
        p = _desfazer.get(str(pasta))
        if not p or not p["pilha"]:
            raise Aviso("Não tem nada para desfazer aqui.")
        if p["marca"] != _marca(arq):
            _desfazer.pop(str(pasta))
            raise Aviso("A edição mudou por outro caminho (o editor ou o Claude). Por segurança, não desfiz nada.")
        gravar_json(arq, p["pilha"][-1])
        _desfazer[str(pasta)] = {"pilha": p["pilha"][:-1], "marca": _marca(arq)}


def desfazer(nome: str, k: int | None) -> dict:
    voltar_uma(nome)
    return ver(nome, k)


def recapitular(nome: str, k: int | None):
    """O Claude escolhe as falas do episodio anterior agora, para o dono ouvir antes de gerar."""
    from nucleo import claude_local

    pasta = _pasta(nome)
    if RECAPITULAR in _rodando(nome):
        raise Aviso("A recapitulação já está sendo montada. Espere terminar.")
    if not claude_local.disponivel():
        raise Aviso("Não achei o Claude Code neste computador: é ele que escolhe as falas.")
    return rodar_script("videos_longos.recapitulacao", pasta, *(["--episodio", k] if k else []), projeto=nome)


def executar(acao: str, dados: dict) -> dict | None:
    """As acoes desta tela (chamado pelo acoes.executar). None = nao e daqui."""
    p = str(dados.get("p") or "")
    if acao == "episodio_revisar":
        return ver(p, _numero(dados))
    if acao == "episodio_mudar":
        return mudar(p, _numero(dados), str(dados.get("o_que") or ""), dados)
    if acao == "episodio_desfazer":
        return desfazer(p, _numero(dados))
    if acao == "episodio_recapitular":
        return {"tarefa": recapitular(p, _numero(dados)).id}
    return None
