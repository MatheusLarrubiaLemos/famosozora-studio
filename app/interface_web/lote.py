# O LOTE DE SHORTS nas telas novas (1.30.0): gera os Shorts de varios videos, um depois do outro, sem perguntar mais
# nada. O motor e o de sempre (shorts/lote.py: transcrever, pedir os cortes ao Claude, gerar; grava lote.json a cada
# passo); aqui fica so o que a tela mostra e aperta. O lote aparece tambem no "Rodando agora", como uma tarefa.
# Fechar o Studio no meio nao perde nada: o Inicio oferece continuar. A tela fica em web/lote.js.
import time

from interface_web import acoes
from interface_web.acoes import Aviso
from shorts import lote as motor

ID, NOME = "lote", "Lote de Shorts"
_atual = {"rodar": None, "inicio": 0.0, "dispensado": False}


def rodando() -> bool:
    r = _atual["rodar"]
    return r is not None and not r.terminou.is_set()


def projetos() -> set:
    """Os videos do lote que ainda nao terminaram (a edicao automatica nao mexe neles)."""
    if not rodando():
        return set()
    return {v["nome"] for v in _atual["rodar"].retrato()["videos"] if v["etapa"] not in motor.TERMINADAS}


def opcoes() -> dict:
    """Os projetos que podem entrar no lote, com o que seria feito em cada um, e os avisos de antes de comecar."""
    from nucleo import claude_local
    from nucleo.comum import carregar_config
    from nucleo.projetos import listar_projetos
    from nucleo.video import tem_placa_nvidia

    videos = []
    for i in listar_projetos():
        if i.get("tipo") in ("compilacao", "melhores_serie"):
            continue
        claude = motor.precisa_do_claude([i])
        videos.append({"nome": i["nome"], "plano": motor.plano_do_video(i["pasta"]), "shorts": int(i.get("n_shorts") or 0),
                       "claude": claude})  # fmt: skip
    cfg = carregar_config()
    return {"videos": videos, "claude_ok": claude_local.disponivel(), "placa": tem_placa_nvidia(),
            "falta_camera": cfg.get("layout") == "camera" and not cfg.get("camera_area"), "rodando": rodando()}  # fmt: skip


def _comecar(lote: dict) -> dict:
    if rodando():
        raise Aviso("Já tem um lote rodando. Espere ele terminar para começar outro.")
    for v in lote["videos"]:
        if v["etapa"] not in motor.TERMINADAS:
            acoes._avisar_o_automatico(v["nome"], "shorts.lote")  # se a edicao automatica estiver nele, ela cede a vez
    rodar = motor.RodarLote(lote)
    if not rodar.iniciar():
        raise Aviso("Já tem um lote rodando. Espere ele terminar para começar outro.")
    _atual.update(rodar=rodar, inicio=time.time(), dispensado=False)
    return estado()


def comecar(nomes: list, refazer: list) -> dict:
    from nucleo import claude_local
    from nucleo.projetos import listar_projetos

    todos = {i["nome"]: i for i in listar_projetos()}
    escolhidos = [todos[n] for n in nomes if n in todos]
    if not escolhidos:
        raise Aviso("Escolha pelo menos um vídeo.")
    if motor.precisa_do_claude(escolhidos) and not claude_local.disponivel():
        raise Aviso("Não achei o Claude Code neste computador, e é ele que escolhe os cortes. Instale, entre na sua conta "
                    "e tente de novo, ou deixe no lote só os vídeos que já têm os cortes.")  # fmt: skip
    lote = motor.montar_lote(escolhidos, {n: True for n in refazer})
    if not motor.pendentes(lote):
        raise Aviso("Todos esses já têm Shorts. Marque “gerar de novo” nos que quiser refazer.")
    return _comecar(lote)


def retomar() -> dict:
    if rodando():
        return estado()
    salvo = motor.carregar()
    if not motor.retomavel(salvo):
        raise Aviso("Não tem lote parado para continuar.")
    return _comecar(salvo)


def descartar() -> dict:
    """O lote parado nao continua mais (o que ja ficou pronto fica na pasta de cada video)."""
    salvo = None if rodando() else motor.carregar()
    if motor.retomavel(salvo):
        salvo["situacao"] = "cancelado"
        motor.salvar(salvo)
    return {}


def tentar(nome: str) -> dict:
    r = _atual["rodar"]
    if r is None or not r.terminou.is_set():
        raise Aviso("Espere o lote terminar para tentar esse vídeo de novo.")
    return _comecar(motor.tentar_de_novo(r.retrato(), nome))


def estado() -> dict:
    """Tudo o que a janela do lote mostra."""
    r = _atual["rodar"]
    if r is None:
        return {"lote": None}
    lote, acabou = r.retrato(), r.terminou.is_set()
    videos = []
    for v in lote["videos"]:
        texto = motor.ETAPAS.get(v["etapa"], ("", v["etapa"]))[1]
        videos.append({"nome": v["nome"], "etapa": v["etapa"], "texto": texto, "pct": round(100 * float(v.get("progresso") or 0)),
                       "detalhe": v.get("erro") or v.get("detalhe") or "; ".join(v.get("avisos") or []),
                       "shorts": v.get("n_shorts") or 0, "segundos": round(float(v.get("segundos") or 0))})  # fmt: skip
    resta = motor.tempo_restante(lote)
    resumo = motor.resumo(lote)
    return {"lote": {"situacao": lote["situacao"], "acabou": acabou, "videos": videos,
                     "pct": round(100 * motor.progresso_geral(lote)), "segundos": round(float(lote.get("segundos") or 0)),
                     "falta": "" if resta is None else f"falta {motor.texto_tempo(resta)}",
                     "shorts": resumo["n_shorts"], "prontos": resumo["n_videos"], "erros": len(resumo["erros"])}}  # fmt: skip


def tarefa() -> dict | None:
    """O lote no jeito das outras tarefas, para o "Rodando agora" (None = nao tem ou voce tirou da lista)."""
    d = estado()["lote"]
    if not d or _atual["dispensado"]:
        return None
    situacao = "rodando"
    if d["acabou"]:
        situacao = "ok" if d["situacao"] == "terminado" else "parado"
    vez = next((v for v in d["videos"] if v["etapa"] in motor.TRABALHANDO), None)
    n = sum(1 for v in d["videos"] if v["etapa"] in motor.TERMINADAS)
    frase = f"{n} de {len(d['videos'])} vídeos prontos" + (f" — {vez['texto']} {vez['nome']}" if vez else "")
    if d["situacao"] == "pausado" and not d["acabou"]:
        frase = "Pausado. " + frase
    if d["acabou"]:
        frase = f"{d['shorts']} Shorts de {d['prontos']} vídeo(s)" + (f", {d['erros']} com erro" if d["erros"] else "")
    return {"id": ID, "nome": NOME, "projeto": "", "modulo": "shorts.lote", "situacao": situacao,
            "titulo": "Gerando os Shorts em lote", "frase": frase, "pct": d["pct"], "falta": d["falta"] if not d["acabou"] else "",
            "erro": "", "pergunta": "", "inicio": _atual["inicio"], "aviso": "", "seguinte": ""}  # fmt: skip


def linhas() -> list:
    d = estado()["lote"]
    return [f"{v['nome']}: {v['texto']}" + (f" — {v['detalhe']}" if v["detalhe"] else "") for v in d["videos"]] if d else []


def parar_para_fechar():
    """O Studio vai fechar: para a etapa de agora sem deixar arquivo quebrado; o lote continua na proxima vez."""
    if rodando():
        _atual["rodar"].parar_para_fechar()


def cancelar() -> bool:
    if not rodando():
        return False
    _atual["rodar"].cancelar()
    return True


def dispensar():
    if not rodando():
        _atual["dispensado"] = True


def executar(acao: str, dados: dict) -> dict | None:
    if acao == "lote_opcoes":
        return opcoes()
    if acao == "lote_comecar":
        return comecar([str(n) for n in dados.get("nomes") or []], [str(n) for n in dados.get("refazer") or []])
    if acao == "lote_estado":
        return estado()
    if acao == "lote_retomar":
        return retomar()
    if acao == "lote_descartar":
        return descartar()
    if acao == "lote_tentar":
        return tentar(str(dados.get("nome") or ""))
    if acao == "lote_cancelar":
        cancelar()
        return estado()
    if acao == "lote_pausar" and rodando():
        r = _atual["rodar"]
        r.continuar() if r.retrato().get("situacao") == "pausado" else r.pausar()
        return estado()
    return None
