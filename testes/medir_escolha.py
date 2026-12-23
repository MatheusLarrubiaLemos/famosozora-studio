# Mede a escolha dos Shorts com o Claude DE VERDADE numa live INVENTADA (testes/amostras_escolha/live_*.txt): quantos dos
# momentos bons plantados viram Short, quantas armadilhas passam, quanto o juiz discorda de si mesmo, tempo e custo.
#   python testes/medir_escolha.py live_a --sim                       (o codigo desta pasta)
#   python testes/medir_escolha.py live_a --sim --codigo <outro\app>  (outra versao do Studio, para comparar)
#   --plantados: so a nota (2 pedidos), direto nos momentos plantados, sem a leitura escolher antes
#   --pasta <pasta>: guarda o projeto ali (rodar de novo reaproveita as respostas ja pagas)   --saida <arquivo.json>
# GASTA a assinatura do Claude (de 1 a 10 pedidos por vez), por isso so roda com --sim. Usa so dados inventados e
# pastas temporarias: nao mexe nos seus projetos. Live inventada NAO prova o gosto do publico: mostra se a escolha acha
# o que foi plantado e se cai nas armadilhas.
import argparse
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import amostra_escolha as amostra
import conftest  # noqa: F401 (troca as pastas do app por temporarias antes de abrir qualquer parte do Studio)

RAIZ = Path(__file__).resolve().parent.parent
JOGOS = {"live_a": "Ilha do Barro", "live_b": "Turno da Noite"}
NOMES = {"live_a": "Ilha do Barro - parte 12", "live_b": "Turno da Noite - parte 1"}


def anotar_pedidos(claude_local) -> list:
    """Cada resposta do 'claude -p' traz o custo e o tempo: guarda, sem mudar nada do que o Studio faz."""
    pedidos, original, trava = [], claude_local.ler_resposta, threading.Lock()

    def ler(saida, erro, codigo):
        try:
            d = json.loads(saida)
        except (json.JSONDecodeError, TypeError):
            d = {}
        uso = d.get("usage") or {}
        with trava:
            pedidos.append({"custo": float(d.get("total_cost_usd") or 0), "segundos": (d.get("duration_ms") or 0) / 1000,
                            "escreveu": uso.get("output_tokens"), "modelos": sorted(d.get("modelUsage") or {})})  # fmt: skip
        return original(saida, erro, codigo)

    claude_local.ler_resposta = ler
    return pedidos


def conferir(cortes: list, plantados: list, palavras: list) -> dict:
    """{"bons": achados com a virada dentro do corte, "sem_virada", "armadilhas": que viraram Short, "outros",
    "gancho_entrega": o gancho mostra a virada, "corta_palavra": comeca ou acaba no meio de uma palavra}."""
    r = {"bons": [], "sem_virada": [], "armadilhas": [], "outros": [], "gancho_entrega": [], "corta_palavra": []}
    for c in cortes:
        a, b = c["inicio"], c["fim"]
        junto = {k: min(b, p["fim"]) - max(a, p["inicio"]) for k, p in enumerate(plantados)}
        k = max(junto, key=junto.get)
        p, ab = plantados[k], c.get("abertura")
        if any(i + 0.02 < t < f - 0.02 for t in (a, b) for i, f in palavras):
            r["corta_palavra"].append(c["titulo"])
        if ab and p["bom"] and junto[k] > 0 and _segundos(ab["fim"]) > p["virada"]:
            r["gancho_entrega"].append(p["nome"])
        if junto[k] <= 0.5 * min(b - a, p["fim"] - p["inicio"]):
            r["outros"].append(c["titulo"])
        elif not p["bom"]:
            r["armadilhas"].append(p["nome"])
        else:
            r["bons" if a <= p["virada"] + 1 and b >= p["virada"] + 1 else "sem_virada"].append(p["nome"])
    return {k: sorted(set(v)) for k, v in r.items()}


_segundos = amostra._segundos


def nota_dos_plantados(pasta: Path, live: dict, cfg: dict) -> list:
    """Cada momento plantado com a nota e os vetos que ele leva. Mostra se a NOTA separa os bons das armadilhas: na
    escolha inteira a leitura ja deixa quase todas as armadilhas de fora antes."""
    from shorts import avaliar, escolha

    rodada = escolha.Rodada(pasta, pasta.name, cfg, [], None, threading.Event(), arq=None)
    lista = [{"id": f"C{k:02d}", "inicio": p["inicio"], "fim": p["fim"], "titulo": "", "por_que": "", "fontes": [],
              "virada": p["virada"] or p["inicio"] + 0.7 * (p["fim"] - p["inicio"]), "pontos": [], "chance": 5.0,
              "garantido": True} for k, p in enumerate(live["plantados"], 1)]  # fmt: skip
    notas = avaliar.dar_notas(lista, rodada.mat, rodada.conversa, [])
    return [{**p, "nota": c["nota100"], "pontos": c["pontos_nota"], "explicacao_s": c["explicacao_s"], "motivo": c["motivo"],
             "vetos": [v["tipo"] for v in c["vetos"]], "passou": avaliar.passou(c, cfg)}
            for p, c in zip(live["plantados"], notas)]  # fmt: skip


def mostrar_plantados(notas: list, pedidos: list):
    from qualidade import kit_ouro

    for n in sorted(notas, key=lambda n: -n["nota"]):
        print(f"  {'BOM ' if n['bom'] else 'ruim'} {n['nota']:3d} {'passou' if n['passou'] else 'fora  '} {n['nome']}: "
              f"{', '.join(n['vetos']) or 'sem veto'}; {n['motivo'][:110]}")  # fmt: skip
    bons, ruins = [n["nota"] for n in notas if n["bom"]], [n["nota"] for n in notas if not n["bom"]]
    print(f"  so com a nota, sem os vetos, separa {kit_ouro.auc(bons, ruins):.2f} (1 = sempre, 0,5 = cara ou coroa); "
          f"{len(pedidos)} pedidos, US$ {sum(p['custo'] for p in pedidos):.2f}")  # fmt: skip


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("live", help="live_a, live_b ou o caminho de um .txt no mesmo formato")
    ap.add_argument("--jogo", default="", help="o nome do jogo (so para um .txt seu)")
    ap.add_argument("--sim", action="store_true", help="pode gastar a assinatura do Claude")
    ap.add_argument("--codigo", type=Path, default=RAIZ / "app")
    ap.add_argument("--pasta", type=Path)
    ap.add_argument("--saida", type=Path)
    ap.add_argument("--certos", action="store_true", help="o detector de sons nao erra (o normal e errar um pouco)")
    ap.add_argument("--plantados", action="store_true", help="so a nota, direto nos momentos plantados")
    a = ap.parse_args()
    if not a.sim:
        sys.exit("Isto pede de verdade ao Claude e gasta a sua assinatura. Rode de novo com --sim.")
    sys.path.insert(0, str(a.codigo.resolve()))
    from nucleo import claude_local
    from nucleo.comum import carregar_config, ler_json, ler_tempo
    from shorts import cortes_com_claude as cc

    live = amostra.ler_live(a.live)
    nome, jogo = NOMES.get(a.live, live["nome"]), a.jogo or JOGOS.get(a.live, "")
    base = (a.pasta or Path(tempfile.mkdtemp(prefix="medir_escolha_"))).resolve()
    pasta = base / nome
    if not pasta.exists():
        amostra.montar(pasta, live, jogo, erros=not a.certos)
    os.chdir(base)  # o Claude Code nao pode ler as instrucoes deste repositorio
    pedidos, avisos, comeco = anotar_pedidos(claude_local), [], time.monotonic()
    if a.plantados:
        notas = nota_dos_plantados(pasta, live, carregar_config())
        if a.saida:
            a.saida.write_text(json.dumps(notas, ensure_ascii=False, indent=1), encoding="utf-8")
        return mostrar_plantados(notas, pedidos)
    dados = cc.gerar_cortes(pasta, nome, carregar_config(), ["risada", "suspense", "impacto"],
                            RAIZ / "docs" / "DIRETRIZES DO CANAL.md", threading.Event(),
                            lambda k, de, texto: print(f"  [{k}/{de}] {texto}", flush=True), avisos.append)  # fmt: skip
    levou = time.monotonic() - comeco
    cortes = [{**c, "inicio": ler_tempo(c["inicio"]), "fim": ler_tempo(c["fim"])} for c in dados["cortes"]]
    r = conferir(cortes, live["plantados"], [(w["i"], w["f"]) for f in live["falas"] for w in f["palavras"]])
    guardados = ler_json(pasta / "analise" / "shorts_candidatos.json", {}) or {}
    r.update({"live": a.live, "codigo": str(a.codigo), "minutos_da_live": round(live["duracao"] / 60, 1),
              "cortes": cortes, "segundos": round(levou), "pedidos": pedidos, "avisos": avisos,
              "custo": round(sum(p["custo"] for p in pedidos), 3), "juiz": guardados.get("conta_do_juiz"),
              "candidatos": guardados.get("candidatos")})  # fmt: skip
    if a.saida:
        a.saida.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    mostrar(r, live["plantados"])


def mostrar(r: dict, plantados: list):
    bons, ruins = [p["nome"] for p in plantados if p["bom"]], [p["nome"] for p in plantados if not p["bom"]]
    print(f"\n{r['live']} ({r['minutos_da_live']} min): {len(r['cortes'])} Shorts")
    print(
        f"  bons achados: {len(r['bons'])} de {len(bons)} (faltou: {', '.join(set(bons) - set(r['bons'])) or 'nenhum'})"
    )
    print(
        f"  armadilhas que passaram: {len(r['armadilhas'])} de {len(ruins)} ({', '.join(r['armadilhas']) or 'nenhuma'})"
    )
    print(f"  sem a virada dentro: {r['sem_virada'] or 'nenhum'}; fora do que foi plantado: {r['outros'] or 'nenhum'}")
    print(f"  gancho que mostra a virada: {r['gancho_entrega'] or 'nenhum'}; corte que comeca ou acaba no meio de uma "
          f"palavra: {len(r['corta_palavra'])} de {len(r['cortes'])}")  # fmt: skip
    print(f"  {len(r['pedidos'])} pedidos, {r['segundos']} s, US$ {r['custo']:.2f}; juiz: {r['juiz'] or 'nao tem'}")
    for c in r["cortes"]:
        print(f"    nota {c.get('nota100') or c.get('nota')}: {c['inicio']:.1f} a {c['fim']:.1f} s "
              f"({c['fim'] - c['inicio']:.0f} s) {c.get('titulo')} | tela: {c.get('texto_tela')}")  # fmt: skip
    for c in r["candidatos"] or []:
        if c["situacao"] != "aprovado":
            print(f"    fora, {c.get('nota100')}: {c['inicio']:.0f} s {c['titulo'][:60]}: {c['por_que_nao'][:120]}")


if __name__ == "__main__":
    main()
