# Confere a nota nova dos Shorts (avaliar.py) com o KIT OURO, os Shorts que o dono marcou como bons ou ruins: ela separa
# melhor que a nota antiga? Qual e a melhor linha de corte para o gosto dele ("shorts_nota_minima" no config.json)?
#   python -m shorts.calibrar              da a nota nova aos Shorts do kit que ainda nao tem (pede ao Claude) e compara
#   python -m shorts.calibrar --guardadas  so compara com as notas ja guardadas: nao pede nada
#   python -m shorts.calibrar --ouvir      antes, ouve as lives que o detector de sons ainda nao ouviu (demora)
#   python -m qualidade.kit_ouro --conferir --avaliador shorts.calibrar:nota_nova    so a separacao da nota nova
# As notas ficam ao lado do kit (<pasta de trabalho>\configuracoes\kit_ouro_notas.json) e nao sao pagas duas vezes:
# mudou o peso de um criterio, a soma e refeita na hora; mudou a regua ou o modelo do Claude, a nota e pedida de novo.
import hashlib
import sys
import tempfile
import threading
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from nucleo import claude_local
from nucleo.comum import carregar_config, gravar_json, ler_json, ler_tempo, rodar
from qualidade import kit_ouro
from shorts import avaliar, escolha

ARQ_NOTAS = "kit_ouro_notas.json"
LONGE = 100.0  # segundos entre os trechos que so tem o texto (projeto apagado), para um nao aparecer no outro


# ------------------------------------------------------------------ as notas guardadas
def _versao(cfg: dict) -> str:
    """Muda quando muda o texto do pedido da nota (a regua, os vetos) ou o modelo."""
    pedido = avaliar.pedido_da_nota([], SimpleNamespace(jogo="", cfg=cfg))
    return hashlib.sha1(f"{cfg.get('modelo_claude') or ''}\n{pedido}".encode()).hexdigest()[:12]


def _guardadas(cfg: dict) -> dict:
    dados = ler_json(kit_ouro.ARQUIVO.with_name(ARQ_NOTAS), {}) or {}
    return dict(dados.get("notas") or {}) if dados.get("versao") == _versao(cfg) else {}


def nota_nova(corte: dict, cfg: dict | None = None, guardadas: dict | None = None) -> float | None:
    """A nota nova de um Short do kit, de 0 a 100 (None = ainda nao foi avaliado). Vetado vale 0: nao viraria Short."""
    cfg = cfg or carregar_config()
    try:
        id_ = f"{corte['projeto']}|{corte['numero']}|{corte['inicio']:.1f}-{corte['fim']:.1f}"
        nota = (_guardadas(cfg) if guardadas is None else guardadas)[id_]
    except (KeyError, TypeError, ValueError):
        return None
    if nota["vetos"]:
        return 0.0
    peso = avaliar.pesos(cfg)
    return round(sum(peso[k] * nota["pontos"][k] / 10 for k in peso), 1)


def nota_antiga(corte: dict) -> float | None:
    """A nota que o Claude dava a si mesmo. O corte ja escolhido com a nota nova nao tem mais a antiga."""
    return None if "nota100" in corte else kit_ouro.nota_antiga(corte)


# ------------------------------------------------------------------ dar a nota ao kit
def _candidato(item: dict, inicio: float, fim: float) -> dict:
    corte, virada = item.get("corte") or {}, inicio + 0.7 * (fim - inicio)
    for t in (corte.get("virada"), (corte.get("abertura") or {}).get("inicio")):  # o gancho antigo era o melhor momento
        try:
            t = ler_tempo(t) - item["inicio"] + inicio
        except (TypeError, ValueError):
            continue
        if inicio <= t <= fim:
            virada = t
            break
    return {"inicio": inicio, "fim": fim, "virada": virada, "titulo": item["titulo"], "por_que": "", "fontes": [],
            "pontos": [], "chance": 5.0, "garantido": True, "item": item["id"]}  # fmt: skip


def _so_com_o_texto(itens: list, pasta: Path) -> list:
    """Projeto que ja foi apagado: o kit guardou a fala. Monta um projeto so com ela (sem som e sem imagem)."""
    falas, lista, t = [], [], LONGE
    for i in itens:
        dura = float(i["fim"]) - float(i["inicio"])
        falas.append({"inicio": t, "fim": t + dura, "texto": i.get("texto") or ""})
        lista.append(_candidato(i, t, t + dura))
        t += dura + LONGE
    gravar_json(pasta / "projeto.json", {"duracao": t})
    gravar_json(pasta / "transcricao.json", {"segmentos": falas})
    return lista


def avaliar_o_kit(cfg: dict, cancelar=None, avisar=print, ouvir: bool = False) -> int:
    """Pede a nota nova dos Shorts marcados que ainda nao tem e guarda, projeto por projeto (parou no meio, continua de
    onde parou). Devolve quantos foram avaliados agora."""
    cancelar, notas = cancelar or threading.Event(), _guardadas(cfg)
    faltam = [i for i in kit_ouro.marcados() if i["id"] not in notas]
    com_projeto, apagados = {}, []
    for i in faltam:
        existe = (kit_ouro.PASTA_SHORTS / i["projeto"] / "transcricao.json").exists()
        (com_projeto.setdefault(i["projeto"], []) if existe else apagados).append(i)
    grupos = [*com_projeto.items(), *([("", apagados)] if apagados else [])]
    cfg_som = cfg if ouvir else {**cfg, "detector_sons": False}  # sem --ouvir, usa os sons que ja foram ouvidos
    with tempfile.TemporaryDirectory() as temp:
        for k, (projeto, itens) in enumerate(grupos, 1):
            avisar(f"[{k}/{len(grupos)}] {projeto or 'projetos apagados (só com a fala)'}: {len(itens)} Short(s)...")
            pasta = kit_ouro.PASTA_SHORTS / projeto if projeto else Path(temp)
            lista = ([_candidato(i, float(i["inicio"]), float(i["fim"])) for i in itens] if projeto
                     else _so_com_o_texto(itens, pasta))  # fmt: skip
            for n, c in enumerate(lista, 1):
                c["id"] = f"C{n:02d}"
            rodada = escolha.Rodada(pasta, projeto, cfg_som, [], None, cancelar, None, avisar, arq=None)
            rodada.olhar(lista)
            for c in avaliar.dar_notas(lista, rodada.mat, rodada.conversa, []):  # [] = "ja e Short" nao e defeito aqui
                peso = avaliar.pesos(cfg)
                pontos = {x: round(10 * c["pontos_nota"][x] / peso[x], 2) if peso[x] else 0.0 for x in peso}
                notas[c["item"]] = {"pontos": pontos, "vetos": [v["tipo"] for v in c["vetos"]], "motivo": c["motivo"]}
            gravar_json(kit_ouro.ARQUIVO.with_name(ARQ_NOTAS), {"versao": _versao(cfg), "notas": notas})
    return len(faltam)


# ------------------------------------------------------------------ comparar
def comparar(cfg: dict) -> dict:
    """{"nova", "antiga" (nos mesmos Shorts), "vetos": {tipo: quantos}}: cada nota no formato do kit_ouro.conferir."""
    notas = _guardadas(cfg)
    return {
        "nova": kit_ouro.conferir(lambda c: nota_nova(c, cfg, notas)),
        "antiga": kit_ouro.conferir(lambda c: nota_antiga(c) if nota_nova(c, cfg, notas) is not None else None),
        "vetos": dict(Counter(v for i in kit_ouro.marcados() for v in (notas.get(i["id"]) or {}).get("vetos", []))),
    }


def texto_da_comparacao(r: dict, cfg: dict) -> str:
    linhas = ["NOTA NOVA", kit_ouro.texto_da_conferencia(r["nova"])]
    if r["vetos"]:
        linhas.append("Vetos (contam como nota 0): " + ", ".join(f"{k} {n}" for k, n in sorted(r["vetos"].items())))
    linhas += ["", "NOTA ANTIGA, nos mesmos Shorts", kit_ouro.texto_da_conferencia(r["antiga"])]
    nova = r["nova"]
    if nova["auc"] is not None and nova["auc"] - nova["margem"] > 0.5:
        hoje = avaliar.linha_de_corte(cfg)
        linhas += [
            "",
            f'Para usar a melhor linha: "shorts_nota_minima": {nova["linha"]:.0f} no config.json (hoje: {hoje:g}).',
        ]
    return "\n".join(linhas)


def main():
    cfg = carregar_config()
    if "--guardadas" not in sys.argv:
        try:
            quantos = avaliar_o_kit(cfg, ouvir="--ouvir" in sys.argv)
        except claude_local.ErroClaude as e:
            sys.exit(f"Parei: {e}\nO que já foi avaliado ficou guardado. Rode de novo para continuar.")
        print(f"{quantos} Short(s) avaliados agora.\n")
    print(texto_da_comparacao(comparar(cfg), cfg))


if __name__ == "__main__":
    rodar(main)
