# VERSOES da edicao do video longo (desde a 1.11.0): com a live analisada, o Studio monta varias versoes na hora
# (os sinais ja estao medidos; so a conta muda) e o editor mostra quanto cada uma dura, para voce escolher:
#   Padrao (TV)        -> tira so o que e morto (silencio sem acao, tela sem jogo, jogo parado): fica quase tudo
#   Enxuto             -> rodada 2 de regras (tempos menores e silencio tambem durante o jogo)
#   Bem enxuto         -> rodada 3 (ainda mais rigida)
#   Melhores momentos  -> so os melhores trechos que o Claude escolheu (~8% da live, entre 10 e 45 min)
#   Resumao            -> so os melhores dos melhores (~15 min)
# Nos melhores momentos, dentro de cada momento ainda saem os silencios mortos (regras do Padrao).
# 1.20.0: nos melhores momentos a introducao NAO e mais protegida, e nenhum momento entra nas zonas proibidas
# (intro, despedida, outro, menu...; autoedit/zonas.py).
from pathlib import Path

from autoedit import melhores_momentos, predefinicoes
from autoedit import trechos as tr

VERSOES = [("padrao", "Padrão (TV)"), ("enxuto", "Enxuto"), ("bem_enxuto", "Bem enxuto"),
           ("melhores", "Melhores momentos"), ("resumao", "Resumão (~15 min)")]  # fmt: skip
NOMES = dict(VERSOES)
PADRAO = "padrao"
PRECISA_CLAUDE = ("melhores", "resumao")  # usam os momentos escolhidos pelo Claude (analise\melhores.json)


def regras_da_versao(versao: str, pasta: Path | None = None) -> dict:
    """Enxuto e Bem enxuto sao um pedido do dono para cortar mais: partem da predefinicao, e nao da categoria do jogo."""
    from videos_longos import categorias

    rodada = {"enxuto": 2, "bem_enxuto": 3}.get(versao, 1)
    if rodada == 1 and pasta is not None:
        return categorias.regras_do_projeto(pasta)
    base = predefinicoes.da("longo")
    return predefinicoes.mais_rigida(base, rodada) if rodada > 1 else base


def alvo(versao: str, duracao: float) -> float:
    return 15 * 60.0 if versao == "resumao" else melhores_momentos.alvo_automatico(duracao)


def _decidir(pasta: Path, versao: str, duracao: float, linha=None, papo=None, papeis=None) -> list:
    """As sugestoes da conta fixa (sem os melhores momentos). linha/papo/papeis ja prontos = nao le nada de novo."""
    from autoedit import analisar, decidir_cortes

    if linha is None:
        return analisar.sugerir(Path(pasta), "longo", regras_da_versao(versao, pasta), 0.0, duracao, duracao)
    regras = regras_da_versao(versao, pasta)
    return analisar.da_serie(pasta, regras, decidir_cortes.decidir(linha, regras, papo or [], papeis), duracao)


def sugestoes(pasta: Path, versao: str, duracao: float, protegidos=(), momentos=None, base=None, linha=None,
              papo=None, papeis=None) -> list | None:  # fmt: skip
    """As sugestoes de corte desta versao. None = precisa dos melhores momentos e eles ainda nao foram escolhidos.
    base = as sugestoes do Padrao, se ja calculadas (os melhores momentos usam elas dentro de cada momento)."""
    if versao not in PRECISA_CLAUDE:
        return _decidir(pasta, versao, duracao, linha, papo, papeis)
    momentos = melhores_momentos.guardados(pasta) if momentos is None else momentos
    if momentos is None:
        return None
    from autoedit import zonas as zn

    padrao = base if base is not None else _decidir(pasta, PADRAO, duracao, linha, papo, papeis)
    # 1.20.0: sem "protegidos" (a intro nao entra mais sozinha) e longe das zonas proibidas (intro, despedida...)
    zonas = zn.guardadas(pasta)
    ficam = melhores_momentos.escolher(momentos, alvo(versao, duracao), duracao, zonas=zonas,
                                       divisas=zn.divisas(pasta))  # fmt: skip
    ficam = _nas_fronteiras(pasta, ficam, duracao, zonas)
    dentro = [s for s in padrao if s["motivo"] != "tentativas"  # a montagem com contador e so do episodio
              and any(a <= (s["inicio"] + s["fim"]) / 2 < b for a, b in ficam)]  # fmt: skip
    return sorted(melhores_momentos.cortes_fora(ficam, duracao) + dentro, key=lambda s: (s["inicio"], s["fim"]))


def _nas_fronteiras(pasta: Path, ficam: list, duracao: float, zonas: list | None = None) -> list:
    """1.20.0 (Fase 5): o comeco e o fim de cada momento na fronteira de palavra ou silencio (sem pausa a ate 1 s,
    o momento estende). Sem transcricao: ficam como estao. 1.21.0: a borda que estendeu para dentro de uma zona proibida
    (intro, despedida...) recua dela sem cortar palavra."""
    from autoedit import bordas
    from autoedit import zonas as zn
    from videos_longos.pedido_edicao import carregar_palavras

    palavras = carregar_palavras(pasta)
    if not palavras:
        return ficam
    p = bordas.Pausas(palavras)
    out = []
    for a, b in (bordas.ajustar(a, b, p, duracao) for a, b in ficam):
        fora = zn.encaixar(a, b, zonas or [], 0.0) or (a, b)
        if fora != (a, b):
            a, b = bordas.para_dentro(*fora, p, fora[0] > a, fora[1] < b)
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def duracao_final(sugestoes_da_versao: list, duracao: float, protegidos=(), do_claude=()) -> float:
    return tr.duracao_final(sugestoes_da_versao, duracao, protegidos, do_claude)


def todas(pasta: Path, duracao: float, protegidos=(), sinais=None, palavras=None, do_claude=()) -> dict:
    """{versao: (sugestoes ou None, duracao final ou None)} de todas as versoes (para a lista do editor).
    sinais / palavras = os que o editor ja leu: monta a linha do tempo UMA vez para todas as versoes (antes cada
    versao relia os arquivos grandes de som, imagem e transcricao, e a tela travava numa live de 9 h).
    do_claude = [(a, b)] dos cortes ligados da edicao do Claude: eles saem em qualquer versao."""
    from autoedit import analisar

    sinais = sinais or analisar.carregar_sinais(Path(pasta))
    linha = analisar.linha_do_tempo(Path(pasta), 0.0, duracao, sinais, palavras)
    papo = (sinais.get("fala") or {}).get("papo_fora") or []
    papeis = analisar.regras_dos_papeis(Path(pasta), sinais, palavras)
    momentos = melhores_momentos.guardados(pasta)
    out, base = {}, None
    for versao, _ in VERSOES:
        s = sugestoes(pasta, versao, duracao, protegidos, momentos, base, linha, papo, papeis)
        if versao == PADRAO:
            base = s
        prot = tr.protegidos_da_versao(versao, protegidos)
        out[versao] = (s, duracao_final(s, duracao, prot, do_claude) if s is not None else None)
    return out
