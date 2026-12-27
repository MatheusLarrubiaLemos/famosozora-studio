# NOVA RETROSPECTIVA DO ANO nas telas novas (1.21.0): a lista das lives que estao no PC (com a data e o jogo de cada
# uma, para o dono conferir), quanto a analise demora e a criacao do projeto. As contas ficam em
# videos_longos/retrospectiva.py; a tela, em web/retrospectiva.js. A revisao e a geracao sao as da serie (serie.py).
from pathlib import Path

from interface_web.acoes import Aviso, escolher_pasta, rodar_script
from nucleo.comum import tempo_txt


def _ano(dados: dict) -> str:
    from datetime import datetime

    return str(dados.get("ano") or datetime.now().year).strip()


def _pastas(dados: dict) -> list:
    pastas = [Path(str(p)) for p in dados.get("pastas") or [] if str(p or "").strip()]
    sumiram = [str(p) for p in pastas if not p.is_dir()]
    if sumiram:
        raise Aviso(f"Não achei a pasta {', '.join(sumiram)}.")
    return pastas


def _escolhidas(dados: dict) -> list:
    lives = [x for x in dados.get("lives") or [] if isinstance(x, dict) and x.get("arquivo")]
    if not lives:
        raise Aviso("Marque pelo menos uma live.")
    return lives


def lives(dados: dict) -> dict:
    """Tudo o que esta no PC (a tela mostra as do periodo escolhido) e os jogos que o Studio ja conhece."""
    from videos_longos import retrospectiva as retro

    pastas = _pastas(dados)
    achadas = retro.lives_do_pc(pastas)
    jogos = {j.lower(): j for j in [*retro.jogos_conhecidos(), *(x["jogo"] for x in achadas if x["jogo"])]}
    return {"ano": _ano(dados), "lives": [{**x, "duracao_txt": tempo_txt(x["duracao"])} for x in achadas],
            "jogos": sorted(jogos.values(), key=str.lower), "sem_video": retro.sem_o_video(),
            "pastas": [str(p) for p in pastas]}  # fmt: skip


def estimar(dados: dict) -> dict:
    from videos_longos import retrospectiva as retro

    return {"estimativa": retro.estimar(_ano(dados), _escolhidas(dados))}


def criar(dados: dict) -> Path:
    """Cria o projeto com as lives conferidas, sem comecar a analise."""
    from videos_longos import retrospectiva as retro

    minutos = str(dados.get("duracao_min") or "").strip().replace(",", ".")
    try:
        minutos = float(minutos) if minutos else None
    except ValueError:
        raise Aviso("Escreva a duração em minutos (ex.: 45) ou deixe vazio para o Studio decidir.") from None
    if minutos is not None and not 5 <= minutos <= 600:
        raise Aviso("A duração precisa ficar entre 5 e 600 minutos (vazio = o Studio decide).")
    frase, top10 = dados.get("agradecimento"), dados.get("top10")
    try:
        pasta = retro.criar(_ano(dados), _escolhidas(dados), nome=str(dados.get("nome") or ""), duracao_min=minutos,
                            agradecimento=None if frase is None else str(frase),
                            top10=None if top10 is None else bool(top10))  # fmt: skip
    except ValueError as e:
        raise Aviso(str(e)) from None
    return pasta


def nova(dados: dict) -> dict:
    """Cria o projeto e comeca a analise (uma tarefa separada: demora)."""
    pasta = criar(dados)
    t = rodar_script("videos_longos.retrospectiva", pasta, projeto=pasta.name)
    return {"tarefa": t.id, "projeto": pasta.name}


def executar(acao: str, dados: dict) -> dict | None:
    if acao == "retro_lives":
        return lives(dados)
    if acao == "retro_pasta":  # a caixa do Windows; "" = cancelou
        pasta = escolher_pasta()
        return {"pasta": str(pasta) if pasta else ""}
    if acao == "retro_estimar":
        return estimar(dados)
    if acao == "retro_nova":
        return nova(dados)
    return None
