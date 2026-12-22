# KIT OURO: os Shorts que o dono marcou como BONS ou RUINS, com uma frase do porque. Serve para conferir se uma nota
# (hoje a do Claude, no cortes.json; na Fase 3 do Plano Qualidade, a nova) separa mesmo o bom do ruim.
# Fica no PC do dono, fora do repositorio: <pasta de trabalho>\configuracoes\kit_ouro.json
#   {"versao": 1, "itens": [{"id", "valor": "bom"|"ruim"|"pulado", "porque", "quando", "projeto", "numero", "titulo",
#    "inicio", "fim", "duracao", "texto" (a fala), "corte" (o que estava no cortes.json), "video_original"}]}
# Cada item guarda tudo isso para o kit continuar servindo de teste mesmo se o video for apagado depois.
#
# Uso: python -m qualidade.kit_ouro --conferir                              -> a nota antiga separa bom de ruim?
#      python -m qualidade.kit_ouro --conferir --avaliador modulo:funcao    -> o mesmo, com outra nota
#      (funcao(corte) -> 0 a 100, ou None; "corte" = o do cortes.json + projeto, numero, inicio, fim e texto)
import sys
from datetime import datetime
from itertools import groupby, zip_longest
from pathlib import Path

from nucleo.comum import PASTA_FILA, PASTA_SHORTS, gravar_json, ler_json, rodar

ARQUIVO = PASTA_FILA / "kit_ouro.json"
META = 20  # quantos bons e quantos ruins pedir ao dono


# ------------------------------------------------------------------ o arquivo
def _itens() -> list:
    dados = ler_json(ARQUIVO, None)
    if dados is None and ARQUIVO.exists():  # nunca gravar por cima de um kit que nao deu para ler
        raise RuntimeError(f"O arquivo do kit ouro está com erro e não vou mexer nele: {ARQUIVO}")
    return [i for i in (dados or {}).get("itens") or [] if isinstance(i, dict) and i.get("id")]


def _gravar(itens: list):
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    gravar_json(ARQUIVO, {"versao": 1, "itens": itens})


# ------------------------------------------------------------------ os Shorts que da para marcar
def _short(pasta: Path, s: dict) -> dict | None:
    """Um Short pronto, com o trecho que ele usou de verdade (anotado quando ele foi gerado), ou None."""
    try:
        n, video = int(s["n"]), pasta / "prontos" / str(s["arquivo"])
    except (KeyError, TypeError, ValueError):
        return None
    usado = ler_json(pasta / "legendas" / f"{n:02d}_original.json", {}) or {}
    if usado.get("inicio") is None or not video.is_file():
        return None
    ini, fim = float(usado["inicio"]), float(usado["fim"])
    return {"id": f"{pasta.name}|{n}|{ini:.1f}-{fim:.1f}", "projeto": pasta.name, "numero": n, "inicio": ini, "fim": fim,
            "titulo": video.stem.split(" - ", 1)[-1], "duracao": s.get("duracao"), "video": str(video)}  # fmt: skip


def candidatos() -> list:
    """Os Shorts prontos que ainda nao foram marcados: um de cada projeto por vez, os projetos mais novos primeiro,
    e os pulados no fim. A nota do Claude NAO vai junto: quem marca nao pode ser influenciado por ela."""
    vistos = {i["id"]: i["valor"] for i in _itens()}
    projetos = []
    for arq in sorted(PASTA_SHORTS.glob("*/prontos/publicacao.json"), key=lambda a: a.stat().st_mtime, reverse=True):
        achados = (_short(arq.parent.parent, s) for s in (ler_json(arq, {}) or {}).get("shorts") or [])
        projetos.append([s for s in achados if s and vistos.get(s["id"]) in (None, "pulado")])
    fila = [s for rodada in zip_longest(*projetos) for s in rodada if s]
    return sorted(fila, key=lambda s: s["id"] in vistos)  # sorted nao troca a ordem dos iguais


def marcar(id_: str, valor: str, porque: str = "") -> dict:
    """Guarda a marca ("bom", "ruim" ou "pulado") de um Short dos candidatos() e devolve o item guardado."""
    if valor not in ("bom", "ruim", "pulado"):
        raise ValueError(f"valor desconhecido: {valor}")
    short = next((s for s in candidatos() if s["id"] == id_), None)
    if not short:
        raise RuntimeError("Esse Short mudou, foi apagado ou já estava marcado.")
    video = short.pop("video")
    pasta = Path(video).parent.parent
    falas = (ler_json(pasta / "legendas" / f"{short['numero']:02d}_original.json", {}) or {}).get("palavras") or []
    item = {**short, "valor": valor, "porque": porque.strip(), "quando": datetime.now().isoformat(timespec="seconds"),
            "texto": " ".join(str(w.get("p") or "") for w in falas), "corte": _corte(pasta, short),
            "video_original": (ler_json(pasta / "projeto.json", {}) or {}).get("video") or ""}  # fmt: skip
    _gravar([i for i in _itens() if i["id"] != id_] + [item])
    return item


def _corte(pasta: Path, short: dict) -> dict:
    """O corte do cortes.json, se ainda for o deste Short (o Claude pode ter escolhido outros depois)."""
    from nucleo.comum import ler_tempo
    from shorts.cortes import ler_cortes

    try:
        c = ler_cortes(pasta, gravar_migracao=False)["cortes"][short["numero"] - 1]
        igual = abs(ler_tempo(c["inicio"]) - short["inicio"]) < 1 and abs(ler_tempo(c["fim"]) - short["fim"]) < 1
    except (KeyError, IndexError, TypeError, ValueError):
        return {}
    return c if igual else {}


def desfazer() -> dict | None:
    """Tira a ultima marca (ou o ultimo pulado) e devolve o que foi tirado, ou None se nao tem nada."""
    itens = _itens()
    if not itens:
        return None
    ultimo = itens.pop()
    _gravar(itens)
    return ultimo


def marcados() -> list:
    """Os Shorts marcados como bons ou ruins (sem os pulados), na ordem em que foram marcados."""
    return [i for i in _itens() if i.get("valor") in ("bom", "ruim")]


def resumo() -> dict:
    itens = marcados()
    bons = sum(i["valor"] == "bom" for i in itens)
    return {"bons": bons, "ruins": len(itens) - bons, "meta": META, "completo": min(bons, len(itens) - bons) >= META}


# ------------------------------------------------------------------ a nota separa bom de ruim?
def auc(bons: list, ruins: list) -> float:
    """A chance de um Short bom, tirado na sorte, ter nota maior que um ruim (empate vale meio). 1 = separa sempre;
    0,5 = cara ou coroa. Feita pelas posicoes na fila ordenada, sem comparar cada um com todos."""
    fila = sorted([(x, 1) for x in bons] + [(x, 0) for x in ruins])
    soma = passou = 0
    for _, grupo in groupby(fila, key=lambda x: x[0]):
        tipos = [t for _, t in grupo]
        soma += sum(tipos) * (passou + (1 + len(tipos)) / 2)
        passou += len(tipos)
    return (soma - len(bons) * (len(bons) + 1) / 2) / (len(bons) * len(ruins))


def margem_da_auc(a: float, n_bons: int, n_ruins: int) -> float:
    """Quanto a conta pode balancar por ter poucos Shorts (95%; formula de Hanley e McNeil, 1982)."""
    q1, q2 = a / (2 - a), 2 * a * a / (1 + a)
    variancia = (a * (1 - a) + (n_bons - 1) * (q1 - a * a) + (n_ruins - 1) * (q2 - a * a)) / (n_bons * n_ruins)
    return 1.96 * max(0.0, variancia) ** 0.5


def melhor_linha(bons: list, ruins: list) -> tuple:
    """(linha, acerto): a nota de corte que mais acerta, com bons e ruins valendo o mesmo. Passa = nota >= linha."""
    fila = sorted([(x, 1) for x in bons] + [(x, 0) for x in ruins])
    melhor, bons_fora, ruins_fora = (fila[0][0], 0.5), 0, 0
    for linha, grupo in groupby(fila, key=lambda x: x[0]):
        acerto = ((len(bons) - bons_fora) / len(bons) + ruins_fora / len(ruins)) / 2
        if acerto > melhor[1]:
            melhor = (linha, acerto)
        tipos = [t for _, t in grupo]
        bons_fora, ruins_fora = bons_fora + sum(tipos), ruins_fora + len(tipos) - sum(tipos)
    return melhor


def nota_antiga(corte: dict) -> float | None:
    """A nota que o Claude da hoje (1 a 10, no cortes.json), na escala de 0 a 100. None = o corte nao tem nota."""
    try:
        return max(0.0, min(100.0, float(corte["nota"]) * 10))
    except (KeyError, TypeError, ValueError):
        return None


def conferir(nota=nota_antiga) -> dict:
    """O quanto a nota separa os bons dos ruins do kit. {"bons", "ruins", "sem_nota", "auc", "margem", "linha",
    "acerto", "errados": [{"titulo", "valor", "nota", "porque"}]}; auc None = falta bom ou ruim com nota."""
    notas, sem_nota = [], 0
    for i in marcados():
        x = nota({**i["corte"], **{k: i.get(k) for k in ("projeto", "numero", "inicio", "fim", "texto")}})
        if x is None:
            sem_nota += 1
        else:
            notas.append((float(x), i))
    bons = [x for x, i in notas if i["valor"] == "bom"]
    ruins = [x for x, i in notas if i["valor"] == "ruim"]
    r = {"bons": len(bons), "ruins": len(ruins), "sem_nota": sem_nota, "auc": None, "margem": None, "linha": None,
         "acerto": None, "errados": []}  # fmt: skip
    if not bons or not ruins:
        return r
    a = auc(bons, ruins)
    linha, acerto = melhor_linha(bons, ruins)
    errados = [{"titulo": i["titulo"], "valor": i["valor"], "nota": x, "porque": i["porque"]}
               for x, i in notas if (i["valor"] == "bom") != (x >= linha)]  # fmt: skip
    return {**r, "auc": a, "margem": margem_da_auc(a, len(bons), len(ruins)), "linha": linha, "acerto": acerto,
            "errados": errados}  # fmt: skip


def _contagem(bons: int, ruins: int) -> str:
    return f"{bons} {'bom' if bons == 1 else 'bons'} e {ruins} {'ruim' if ruins == 1 else 'ruins'}"


def texto_da_conferencia(r: dict) -> str:
    """O resultado do conferir() em portugues simples."""
    falta = f" ({r['sem_nota']} sem nota ficaram de fora)" if r["sem_nota"] else ""
    linhas = [f"Kit ouro: {_contagem(r['bons'], r['ruins'])}{falta}."]
    if r["auc"] is None:
        return linhas[0] + "\nFalta marcar pelo menos um bom e um ruim (Configurações > Qualidade)."
    a, br = r["auc"], lambda x: f"{x:.2f}".replace(".", ",")
    frase = ("separa muito bem" if a >= 0.9 else "separa bem" if a >= 0.75 else "separa um pouco" if a >= 0.6 else
             "não separa")  # fmt: skip
    linhas += [f"Separação: {br(a)} (margem de {br(r['margem'])}): a nota {frase} o bom do ruim.",
               "   1,00 = o bom sempre tem nota maior; 0,50 = cara ou coroa.",
               f"Melhor linha de corte: {r['linha']:.0f} de 100. Com ela, a nota acerta {100 * r['acerto']:.0f}%."]  # fmt: skip
    if a - r["margem"] <= 0.5 or min(r["bons"], r["ruins"]) < META:
        linhas.append(f"Ainda são poucos Shorts marcados: com {META} de cada a conta fica mais firme.")
    if r["errados"]:
        linhas.append("Onde a nota errou:")
        linhas += [f"  - {e['titulo']}: você marcou {e['valor']}, a nota deu {e['nota']:.0f}"
                   + (f" ({e['porque']})" if e["porque"] else "") for e in r["errados"]]  # fmt: skip
    return "\n".join(linhas)


def main():
    if "--conferir" not in sys.argv:
        r = resumo()
        print(f"Kit ouro: {_contagem(r['bons'], r['ruins'])} (a meta é {META} de cada).")
        print("Para marcar: Studio > Configurações > Qualidade. Para conferir a nota: --conferir")
        return
    nota = nota_antiga
    if "--avaliador" in sys.argv[:-1]:
        import importlib

        modulo, _, funcao = sys.argv[sys.argv.index("--avaliador") + 1].partition(":")
        nota = getattr(importlib.import_module(modulo), funcao)
    print(texto_da_conferencia(conferir(nota)))


if __name__ == "__main__":
    rodar(main)
