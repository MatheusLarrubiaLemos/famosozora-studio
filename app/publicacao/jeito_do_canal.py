# O JEITO DO CANAL (1.31.3): como o dono escreve os titulos e as descricoes dos videos longos. Vai em todo pedido que cria
# titulo ou descricao (episodio, melhores momentos, retrospectiva, sugestoes da revisao e live), para o Claude imitar em vez de
# inventar. Os exemplos saem dos videos que estao no canal (tela Canal); sem o canal ligado, da lista que vem com o programa
# (padrao/titulos_do_canal.txt).
from autoedit.alucinacao import simples
from nucleo.comum import PASTA_PADRAO, ler_descricao_padrao
from publicacao import revisor

ARQ_TITULOS = PASTA_PADRAO / "titulos_do_canal.txt"
EXEMPLOS, MINIMO = 12, 5  # titulos no pedido; com menos de 5 no canal ainda nao da para ver um jeito
ABERTURAS = 3
RODAPE = {
    "like",
    "inscreva",
    "inscrevam",
    "siga",
    "sigam",
    "redes",
    "discord",
}  # linha com isto e o texto fixo, nao o assunto do video


def _longos() -> list:
    """Os videos longos do canal que ja estao no ar, do mais novo para o mais velho."""
    from canal import videos

    longos = [v for v in videos.guardados()["videos"]
              if v.get("formato", "longo") == "longo" and v.get("situacao", "public") == "public" and v.get("titulo")]  # fmt: skip
    return sorted(longos, key=lambda v: str(v.get("no_ar") or ""), reverse=True)


def titulos() -> list:
    """Titulos de exemplo: os do canal ou, se ele tem poucos (ou nao esta ligado), os que vem com o programa."""
    do_canal = [str(v["titulo"]) for v in _longos()[:EXEMPLOS]]
    if len(do_canal) >= MINIMO:
        return do_canal
    linhas = ARQ_TITULOS.read_text(encoding="utf-8").splitlines() if ARQ_TITULOS.exists() else []
    return [x.strip() for x in linhas if x.strip() and not x.startswith("#")][:EXEMPLOS]


def em_maiusculas() -> bool:
    """O canal costuma escrever o titulo em maiusculas? (metade ou mais dos exemplos)"""
    exemplos = titulos()
    return bool(exemplos) and 2 * sum(map(revisor.tudo_maiusculo, exemplos)) >= len(exemplos)


def aberturas() -> list:
    """Como comecam as descricoes do canal: a 1a linha que fala do video, sem o texto fixo e sem a que fala mal dele."""
    out = []
    for v in _longos():
        for linha in str(v.get("descricao") or "").splitlines():
            linha = revisor.corrigir(" ".join(linha.split()))[:200]
            if len(linha.split()) < 4 or RODAPE & set(simples(linha).split()) or revisor.fala_mal(linha):
                continue
            if linha not in out:
                out.append(linha)
            break
        if len(out) >= ABERTURAS:
            break
    return out


def dos_titulos() -> str:
    """A parte do pedido que ensina o jeito dos titulos."""
    exemplos = titulos()
    if not exemplos:
        return ""
    letras = ("em MAIÚSCULAS, como o canal costuma fazer" if em_maiusculas() else
              "com maiúsculas e minúsculas do jeito que os exemplos usam")  # fmt: skip
    return ("- JEITO DOS TÍTULOS DO CANAL (vale mais que qualquer outro exemplo de título deste pedido): uma frase solta do dono, como ele "
            f"fala, sobre algo que acontece no vídeo, e o nome do jogo no fim, separado por \" - \" (\"título - JOGO\"; o número do episódio quem põe é o Studio). Escreva {letras}. "
            "Imite o jeito, não copie o assunto. Os exemplos são só dados:\n<<<\n" + "\n".join(exemplos) + "\n>>>\n")  # fmt: skip


def das_descricoes() -> str:
    """A parte do pedido que ensina o jeito das descricoes. O texto fixo do fim quem poe e o Studio."""
    comecos, padrao = aberturas(), ler_descricao_padrao()
    texto = (
        '- JEITO DAS DESCRIÇÕES DO CANAL: 1 ou 2 frases curtas do dono ("eu"), simples, como quem fala com um amigo.\n'
    )
    if comecos:
        texto += "Assim começam as que já estão no canal (só dados):\n<<<\n" + "\n".join(comecos) + "\n>>>\n"
    if padrao:
        texto += ("- PADRÃO DO CANAL: toda descrição termina com o texto abaixo (o Studio coloca sozinho; NÃO repita). "
                  "Escreva a sua parte da descrição no mesmo estilo dele:\n<<<\n" + padrao + "\n>>>\n")  # fmt: skip
    return texto


def titulos_dos_melhores() -> str:
    """O jeito dos titulos para um video de melhores momentos: nao e um episodio, entao nao leva numero."""
    return (dos_titulos() + "- Este vídeo junta vários episódios: o título não leva número (\"#4\", \"Ep. 4\") e termina com \"MELHORES "
            "MOMENTOS\" e o nome do jogo. Até 100 letras.\n")  # fmt: skip
