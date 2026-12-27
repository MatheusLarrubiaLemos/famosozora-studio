# "EU TERIA CORTADO" (docs/PLANO SERIES.md, 9.6): no modo de so marcar, o episodio sai inteiro e a tela Prontos mostra o que o Studio teria
# tirado (saida, espera, farm), com os botoes Certo e Errado. A resposta nao muda o video: ela diz se o Studio ja acerta. Com 10
# respostas e 95% de Certo, a tela pergunta UMA vez se ele pode cortar sozinho. O sim e so do dono; a ponte do Claude nao alcanca nada daqui.
from pathlib import Path

from interface_web.acoes import Aviso
from nucleo.comum import PASTA_FILA, PASTA_SHORTS, carregar_config, gravar_json, ler_json, salvar_config, tempo_txt
from nucleo.registro import registrar

RESPOSTAS = PASTA_FILA / "respostas_dos_cortes.json"
MINIMO, ACERTO = 10, 0.95


def _respostas() -> list:
    dados = ler_json(RESPOSTAS, [])
    return [r for r in dados if _inteira(r)] if isinstance(dados, list) else []


def _inteira(r) -> bool:
    return isinstance(r, dict) and all(isinstance(r.get(k), (int, float)) for k in ("inicio", "fim"))


def _achar(respostas: list, projeto: str, t: dict) -> dict | None:
    return next((r for r in respostas if r.get("projeto") == projeto and r.get("motivo") == t["motivo"]
                 and abs(r["inicio"] - t["inicio"]) < 1 and abs(r["fim"] - t["fim"]) < 1), None)  # fmt: skip


def marcados(projeto: str) -> list:
    """O que o Studio teria tirado deste episodio e so marcou. O que o dono ja decidiu no editor nao volta aqui."""
    from autoedit.decidir_serie import MOTIVOS
    from autoedit.trechos import NOMES_MOTIVO, normalizar

    dados = ler_json(PASTA_SHORTS / projeto / "edicao.json", {}) or {}
    respostas = _respostas()
    out = []
    for t in normalizar(dados.get("trechos")):
        if (
            t["motivo"] not in MOTIVOS
            or not t.get("teria")
            or t["acao"] != "manter"
            or t["revisado"]
            or t["origem"] == "manual"
        ):
            continue
        r = _achar(respostas, projeto, t)
        out.append({"inicio": t["inicio"], "fim": t["fim"], "motivo": t["motivo"], "tipo": NOMES_MOTIVO[t["motivo"]], "frase": t.get("nota") or "",
                    "tempo": tempo_txt(t["inicio"]), "segundos": round(t["fim"] - t["inicio"]), "certo": r["certo"] if r else None})  # fmt: skip
    return out


def resumo(projeto: str) -> dict | None:
    """O que o cartao do video mostra. None = nao ha nada marcado."""
    lista = marcados(projeto)
    return {"trechos": len(lista), "segundos": sum(t["segundos"] for t in lista),
            "faltam": sum(t["certo"] is None for t in lista)} if lista else None  # fmt: skip


def pode_perguntar(cfg: dict) -> bool:
    r = _respostas()
    return (cfg.get("serie_modo") != "cortar" and not cfg.get("serie_modo_perguntado") and len(r) >= MINIMO
            and sum(bool(x.get("certo")) for x in r) >= ACERTO * len(r))  # fmt: skip


def responder(dados: dict) -> dict:
    from aprendizado import sinais_longo
    from qualidade import kit_cortes

    projeto = str(dados.get("projeto") or "")
    if Path(projeto).name != projeto or not isinstance(dados.get("certo"), bool):
        raise Aviso("Não entendi a resposta.")
    lista = marcados(projeto)
    t = next((t for t in lista if abs(t["inicio"] - float(dados.get("inicio") or 0)) < 1), None)
    if not t:
        raise Aviso("Esse trecho mudou: abra a lista de novo.")
    respostas = [r for r in _respostas() if not _achar([r], projeto, t)]
    respostas.append({"projeto": projeto, **{k: t[k] for k in ("inicio", "fim", "motivo")}, "certo": dados["certo"]})
    RESPOSTAS.parent.mkdir(parents=True, exist_ok=True)
    gravar_json(RESPOSTAS, respostas)
    try:
        kit_cortes.marcar(projeto, t["inicio"], t["fim"], t["motivo"], dados["certo"])
    except (
        OSError,
        RuntimeError,
        TypeError,
    ) as e:  # o kit desta live esta estragado: a resposta dele vale do mesmo jeito
        registrar("não consegui guardar a resposta no kit dos cortes", e)
    sinais_longo.respondeu(projeto, t, dados["certo"])
    return {"trechos": marcados(projeto), "perguntar": pode_perguntar(carregar_config())}


def modo(dados: dict) -> dict:
    """ "marcar" ou "cortar". Vem da pergunta de Prontos ou de Configuracoes: sempre um clique do dono."""
    qual = str(dados.get("modo") or "")
    if qual not in ("marcar", "cortar"):
        raise Aviso("Escolha entre só marcar e cortar sozinho.")
    salvar_config({"serie_modo": qual, "serie_modo_perguntado": True})
    return {"modo": qual}


def executar(acao: str, dados: dict) -> dict | None:
    if acao == "serie_marcas":
        projeto = str(dados.get("projeto") or "")
        if Path(projeto).name != projeto or not (PASTA_SHORTS / projeto).is_dir():
            raise Aviso("Não achei esse projeto.")
        return {"trechos": marcados(projeto)}
    if acao == "serie_resposta":
        return responder(dados)
    if acao == "config_serie_modo":
        return modo(dados)
    return None
