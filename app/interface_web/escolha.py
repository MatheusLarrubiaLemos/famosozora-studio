# A ESCOLHA DOS SHORTS nas telas novas: todos os trechos que o Studio avaliou numa live, com a nota de 0 a 100, a frase que
# prova a graca, o motivo de cada reprovado e a opiniao do juiz (shorts/escolha.py). Daqui o dono troca um Short por outro
# candidato, faz mais um Short com um trecho que ficou de fora, ou manda dar a nota nos Shorts que os melhores momentos de
# serie sugeriram. A tela fica em web/escolha.js.
from pathlib import Path

from interface_web.acoes import MEXEM_NOS_CORTES, Aviso, _pasta, diretrizes, gerar_shorts, rodar_funcao, tarefas
from nucleo.comum import ler_json, tempo_txt

NOMES_DOS_PONTOS = {"virada": "Virada ou piada", "entende": "Quem nunca viu entende", "prende": "Prende em 2 segundos",
                    "reacao": "Reação de verdade", "celular": "Dá para ver no celular"}  # fmt: skip
NOMES_DAS_FONTES = {"claude": "leitura do Claude", "som": "som (risada, grito ou susto)", "marcador": "sua marca na live",
                    "momentos": "melhores momentos", "serie": "melhores momentos da série", "chat": "chat"}  # fmt: skip
JUIZ = {"sim": "Mandaria para um amigo", "talvez": "Talvez mandasse para um amigo", "nao": "Não mandaria para um amigo"}
TROCAR, AVALIAR = "Trocar o Short", "Dar nota às sugestões"


def tem_escolha(pasta: Path) -> bool:
    """Este projeto ja passou pela escolha com nota? (rapido: a lista de projetos pergunta de todos)"""
    from shorts import escolha

    return (Path(pasta) / "analise" / escolha.ARQUIVO).exists()


def _tempo(seg: float) -> str:
    texto = tempo_txt(seg)
    return texto[3:] if texto.startswith("00:") else texto


def _video(pasta: Path) -> str:
    """O video que o player toca: a copia leve do editor, ou o original."""
    from autoedit.proxy import arq_proxy, mp4_inteiro

    leve = arq_proxy(pasta / "analise")
    if mp4_inteiro(leve):
        return str(leve)
    original = str((ler_json(pasta / "projeto.json", {}) or {}).get("video") or "")
    return original if original and Path(original).exists() else ""


def _para_a_tela(c: dict, maximos: dict) -> dict:
    pontos = [{"nome": nome, "valor": round(float(c["pontos"].get(k) or 0), 1), "maximo": round(maximos[k], 1)}
              for k, nome in NOMES_DOS_PONTOS.items()] if c["pontos"] else []  # fmt: skip
    return {"id": c["id"], "titulo": c["titulo"] or "(sem título)", "nota": c["nota100"], "situacao": c["situacao"],
            "inicio": c["inicio"], "fim": c["fim"], "tempo": f"{_tempo(c['inicio'])} a {_tempo(c['fim'])}",
            "segundos": round(c["fim"] - c["inicio"]), "virada": _tempo(c["virada"]) if c.get("virada") is not None else "",
            "pontos": pontos, "prova": c["prova"], "motivo": c["motivo"], "por_que_nao": c["por_que_nao"],
            "vetos": [v.get("por_que") or v.get("tipo") for v in c["vetos"]],
            "juiz": JUIZ.get(c["juiz"]["mandaria"], ""), "juiz_por_que": c["juiz"]["por_que"],
            "fontes": [NOMES_DAS_FONTES.get(f, f) for f in c["fontes"]], "short": c["short"],
            "tem_textos": c["tem_textos"]}  # fmt: skip


def ver(nome: str) -> dict:
    from nucleo.comum import carregar_config
    from shorts import avaliar, cortes, cortes_com_claude, escolha

    pasta, cfg = _pasta(nome), carregar_config()
    maximos = avaliar.pesos(cfg)
    lista = cortes_com_claude.lista(pasta)
    dados = cortes.ler_cortes(pasta, gravar_migracao=False) or {}
    todos = dados.get("cortes") if isinstance(dados.get("cortes"), list) else []
    return {"nome": nome, "candidatos": [_para_a_tela(c, maximos) for c in lista], "video": _video(pasta),
            "linha": round(float(escolha.guardados(pasta).get("linha") or avaliar.linha_de_corte(cfg))),
            "sugestoes": cortes.sugestoes_esperando(pasta, todos), "rodando": _rodando(nome)}  # fmt: skip


def _rodando(nome: str) -> str:
    """A tarefa deste projeto que esta mexendo nos cortes agora ("" = nenhuma): duas ao mesmo tempo se atropelam."""
    return next((t["nome"] for t in tarefas() if t["situacao"] == "rodando" and t["projeto"] == nome
                 and (t["nome"] in MEXEM_NOS_CORTES or t["modulo"] == "shorts.gerar_shorts")), "")  # fmt: skip


def _livre(nome: str):
    qual = _rodando(nome)
    if qual:
        raise Aviso(f"“{qual}” já está rodando neste projeto. Espere terminar.")


def _claude_se_precisar(precisa: bool):
    from nucleo import claude_local

    if precisa and not claude_local.disponivel():
        raise Aviso("Este trecho ainda não tem título nem legenda, e não achei o Claude Code neste computador para escrever.")


def _ajustes() -> tuple:
    from nucleo.comum import carregar_config
    from shorts.biblioteca import categorias_com_arquivos

    return carregar_config(), categorias_com_arquivos("efeito"), diretrizes()


def trocar(nome: str, n: int, id_: str, trecho: tuple | None = None):
    """Troca o Short n pelo candidato (n = 0: so faz mais um) e ja gera o video novo. O que nao pode, avisa na hora."""
    from shorts import cortes_com_claude

    pasta = _pasta(nome)
    _livre(nome)
    try:
        _, c = cortes_com_claude.conferir_troca(pasta, n, id_, trecho)
    except RuntimeError as e:
        raise Aviso(str(e)) from None
    _claude_se_precisar(not c.get("corte"))

    def trabalho(t):
        t.escrever("Pondo o trecho na lista dos Shorts" + ("" if c.get("corte") else " (o Claude está escrevendo os textos)")
                   + "...\n")  # fmt: skip
        return cortes_com_claude.trocar(pasta, n, id_, nome, *_ajustes(), t.cancelar, lambda x, *a: t.escrever(f"{x}\n"))

    return rodar_funcao(TROCAR, trabalho, nome, lambda novo: gerar_shorts(nome, so=novo))


def avaliar_sugestoes(nome: str):
    """Da a nota so nos Shorts que a serie sugeriu, sem ler a live inteira."""
    from nucleo import claude_local
    from shorts import cortes, cortes_com_claude

    pasta = _pasta(nome)
    _livre(nome)
    dados = cortes.ler_cortes(pasta, gravar_migracao=False) or {}
    if not cortes.sugestoes_esperando(pasta, dados.get("cortes") if isinstance(dados.get("cortes"), list) else []):
        raise Aviso("Nenhuma sugestão está esperando a nota neste vídeo.")
    if not (pasta / "transcricao_para_claude.txt").exists():
        raise Aviso("Esse vídeo ainda não foi transcrito. Faça a etapa “Transcrito” antes.")
    if not claude_local.disponivel():
        raise Aviso("Não achei o Claude Code neste computador: é ele que dá a nota.")

    def trabalho(t):
        cfg, categorias, regras = _ajustes()
        r = cortes_com_claude.avaliar_sugestoes(
            pasta, nome, cfg, categorias, regras, t.cancelar,
            lambda parte, total, texto="": t.escrever(f"[{parte}/{total}] {texto}\n"),
            lambda x, *a: t.escrever(f"{x}\n"),
        )  # fmt: skip
        t.escrever(f"{r['aprovadas']} de {r['avaliadas']} sugestões passaram na nota.\n")
        return r

    return rodar_funcao(AVALIAR, trabalho, nome)


def executar(acao: str, dados: dict) -> dict | None:
    """As acoes desta tela (chamado pelo acoes.executar). None = nao e daqui."""
    p = str(dados.get("p") or "")
    if acao == "escolha_ver":
        return ver(p)
    if acao == "escolha_trocar":
        try:
            n = int(dados.get("n") or 0)
        except (TypeError, ValueError):
            raise Aviso("Diga o número do Short que sai (ou 0, para só fazer mais um).") from None
        try:
            trecho = float(dados["inicio"]), float(dados["fim"])
        except (KeyError, TypeError, ValueError):
            trecho = None
        return {"tarefa": trocar(p, n, str(dados.get("id") or ""), trecho).id}
    if acao == "escolha_sugestoes":
        return {"tarefa": avaliar_sugestoes(p).id}
    return None
