# A JANELA "QUE JOGO GRAVAR" (1.25.0, tela Canal): as ideias em ordem de nota, as perguntas, os pesos e as previsoes que
# esperam resultado. As contas ficam em app/canal/jogos.py; a tela, em web/jogos.js.
import webbrowser
from urllib.parse import quote_plus

from interface_web.acoes import Aviso


def ver() -> dict:
    from autoedit import banco_momentos
    from canal import jogos
    from publicacao.horario import agora

    d, hoje = jogos.ler(), agora().date()
    ja_feitos = banco_momentos.por_jogo()
    pelos_numeros = jogos.do_canal(d["previsoes"])
    ideias = []
    for x in d["ideias"]:
        n = jogos.nota(x.get("respostas") or {}, d["pesos"])
        ideias.append(
            {
                **x,
                **n,
                "velhas": jogos.velhas(x, hoje),
                "ja_feito": ja_feitos.get(banco_momentos.chave_do_nome(x["jogo"])),
            }
        )
    ideias.sort(key=lambda x: (x["nota"] is None, -(x["nota"] or 0), x["jogo"].lower()))
    cobrar = {p["id"] for p in jogos.esperando(d["previsoes"], pelos_numeros, hoje)}
    previsoes = [
        {**p, "do_canal": pelos_numeros.get(p["id"]), "cobrar": p["id"] in cobrar} for p in reversed(d["previsoes"])
    ]
    return {
        "ideias": ideias, "previsoes": previsoes, "pesos": d["pesos"], "de_fabrica": d["pesos"] == jogos.PESOS,
        "partes": jogos.PARTES, "resultados": jogos.RESULTADOS, "boa": jogos.BOA, "hoje": hoje.isoformat(),
        "acertos": jogos.acertos(d["previsoes"], pelos_numeros), "jogos": [x["jogo"] for x in ja_feitos.values()],
        "perguntas": [{"id": c, "parte": p, "texto": t, "onde": onde, "opcoes": [[k, v[0]] for k, v in o.items()]}
                      for c, p, t, onde, o in jogos.PERGUNTAS],
    }  # fmt: skip


def executar(acao: str, dados: dict) -> dict | None:
    """As acoes desta janela (chamado pelo acoes.executar). None = nao e daqui."""
    if acao not in ("jogos", "jogos_guardar", "jogos_conferi", "jogos_tirar", "jogos_pesos", "jogos_prever", "jogos_anotar",
                    "jogos_pesquisar"):  # fmt: skip
        return None
    from canal import jogos
    from publicacao.horario import agora

    hoje, id_ = agora().date(), str(dados.get("id") or "")
    try:
        if acao == "jogos_pesquisar":
            onde, jogo = jogos.ONDE.get(str(dados.get("onde"))), str(dados.get("jogo") or "").strip()[:80]
            if not onde or not jogo:
                raise ValueError("Escreva o nome do jogo antes de pesquisar.")
            webbrowser.open(onde.format(quote_plus(jogo)))
            return {}
        novo = ""
        if acao == "jogos_guardar":
            novo = jogos.guardar(id_, dados.get("jogo"), dados.get("ideia"), dados.get("respostas"), hoje)
        elif acao == "jogos_conferi":
            jogos.conferi(id_, hoje)
        elif acao == "jogos_tirar":
            jogos.tirar(id_)
        elif acao == "jogos_pesos":
            jogos.mudar_pesos(dados.get("pesos"))
        elif acao == "jogos_prever":
            jogos.prever(id_, hoje)
        elif acao == "jogos_anotar":
            jogos.anotar(id_, dados.get("link"), dados.get("saiu_em"), dados.get("resultado"), dados.get("views"), hoje)
        return {**ver(), "id": novo or id_}
    except ValueError as e:
        raise Aviso(str(e)) from None
