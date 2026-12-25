# COM E SEM O QUE O STUDIO APRENDEU: prepara as COPIAS que a comparacao faz de um projeto (qualidade/comparar.py --conhecimento), para o
# mesmo material sair dos dois jeitos com o mesmo codigo. Nao pede nada ao Claude: muda o que e numero (fim do corte, tempo do texto,
# zoom, musica, pausas do episodio). O que o aprendizado escreve nos PEDIDOS so aparece com --escolha.
#
# Uso: python -m aprendizado.refazer <pasta do projeto copiado> <com|sem>
import sys
from pathlib import Path

from aprendizado import aplicar
from nucleo.comum import PASTA_SHORTS, carregar_config, gravar_json, ler_json, ler_tempo, rodar, tempo_txt


def shorts(pasta: Path, com: bool, cfg: dict):
    from autoedit import eventos
    from shorts import edicao
    from shorts.cortes import ler_cortes
    from shorts.material import Material

    dados = ler_cortes(pasta)
    if not dados:
        return
    mat = Material(pasta, cfg)
    mat.eventos = sorted((eventos.guardados(pasta, mat.video) or {}).get("eventos") or [], key=lambda e: e["inicio"])
    for n, corte in enumerate(dados["cortes"], 1):
        if edicao.arq_edicao(pasta, n).exists() or (pasta / edicao.PASTA / f"{n:02d}_autoedit.json").exists():
            continue  # o que o dono mexeu manda: sai igual dos dois lados
        edicao.arq_sugestao(pasta, n).unlink(missing_ok=True)  # a montagem e refeita na hora de gerar, com ou sem
        usado = corte.pop("aprendizado", None)
        if isinstance(usado, dict) and isinstance(usado.get("pontas"), list):
            corte["inicio"], corte["fim"] = (
                tempo_txt(x, True) for x in usado["pontas"]
            )  # as de antes de o aprendizado mexer
        if not com:
            continue
        a, b = ler_tempo(corte["inicio"]), ler_tempo(corte["fim"])
        virada = ler_tempo(corte["virada"]) if corte.get("virada") else (a + b) / 2
        c = {"id": f"{n:02d}", "inicio": a, "fim": b, "virada": virada}
        aplicar.preparar_shorts([c], pasta.name, mat, cfg)
        if (c["inicio"], c["fim"]) != (a, b):
            corte["inicio"], corte["fim"] = tempo_txt(c["inicio"], True), tempo_txt(c["fim"], True)
        dados["cortes"][n - 1] = aplicar.no_corte(corte, c)
    gravar_json(pasta / "cortes.json", dados)


def episodio(pasta: Path, com: bool, cfg: dict):
    dados = ler_json(pasta / "edicao.json", None)
    if not isinstance(dados, dict):
        return
    dados.pop("aprendizado", None)
    if com:
        aplicar.no_episodio(pasta, dados, cfg)
    gravar_json(pasta / "edicao.json", dados)


def main():
    pasta, com = Path(sys.argv[1]), sys.argv[2] == "com"
    if pasta.resolve().parent != PASTA_SHORTS.resolve():
        raise RuntimeError("Isto só mexe nas cópias da comparação.")
    cfg = {**carregar_config(), "aprender_aplicar": com, "aprender_testar": False}  # sem sorteio: tudo o que ele sabe
    shorts(pasta, com, cfg)
    episodio(pasta, com, cfg)


if __name__ == "__main__":
    rodar(main)
