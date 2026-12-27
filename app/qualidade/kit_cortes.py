# O KIT DE PROVA DOS CORTES (docs/PLANO SERIES.md, 13.3): o Studio acerta quando diz que um pedaco do episodio pode sair?
# Video montado prova que funciona; so live de verdade prova que acerta. Um arquivo por live, na pasta de trabalho do dono
# (configuracoes\kit_cortes\<projeto>.json), nunca no repositorio:
#   {"projeto", "completo": true quando o dono marcou a live INTEIRA, "casos": [{"inicio", "fim", "tipo", "deve_sair"}]}
# Os casos vem do dono: do "Certo" e "Errado" em Prontos (interface_web/prontos_serie.py) ou daqui.
#
# Uso: python -m qualidade.kit_cortes --conferir
#      python -m qualidade.kit_cortes --marcar "projeto" 01:10:00 01:14:30 saida      (saida, espera, farm: tem que sair)
#      python -m qualidade.kit_cortes --marcar "projeto" 01:10:00 01:14:30 jogo       (jogo: nao pode sair)
#      python -m qualidade.kit_cortes --completo "projeto"                            (marquei a live inteira)
import sys

from nucleo.comum import PASTA_FILA, PASTA_SHORTS, gravar_json, ler_json, ler_tempo, nome_seguro, rodar, tempo_txt

PASTA = PASTA_FILA / "kit_cortes"
TIPOS = {"saida": "saida", "espera": "espera_amigo", "farm": "farm", "jogo": "jogo"}
LIVES_MIN = 3
CERTOS, ACHOU_ESPERA, ACHOU_FARM = 0.95, 0.70, 0.60  # as metas para sair do "so marca"
ESPERA_MIN, FARM_MIN = 30.0, 180.0


def _arquivo(projeto: str):
    return PASTA / f"{nome_seguro(projeto)}.json"


def ler(projeto: str) -> dict:
    arq = _arquivo(projeto)
    dados = ler_json(arq, None)
    if dados is None and arq.exists():  # nunca gravar por cima de um kit que nao deu para ler
        raise RuntimeError(f"O arquivo do kit está com erro e não vou mexer nele: {arq}")
    dados = dados if isinstance(dados, dict) else {}
    casos = [
        c for c in dados.get("casos") or [] if isinstance(c, dict) and {"inicio", "fim", "tipo", "deve_sair"} <= set(c)
    ]
    return {"projeto": projeto, "completo": bool(dados.get("completo")), "casos": casos}


def marcar(projeto: str, inicio: float, fim: float, tipo: str, deve_sair: bool):
    """Guarda um caso. O mesmo pedaco marcado de novo troca a resposta."""
    dados = ler(projeto)
    novo = {"inicio": round(float(inicio), 3), "fim": round(float(fim), 3), "tipo": tipo, "deve_sair": bool(deve_sair)}
    dados["casos"] = [
        c for c in dados["casos"] if abs(c["inicio"] - novo["inicio"]) > 1 or abs(c["fim"] - novo["fim"]) > 1
    ] + [novo]
    PASTA.mkdir(parents=True, exist_ok=True)
    gravar_json(_arquivo(projeto), dados)


def completo(projeto: str):
    PASTA.mkdir(parents=True, exist_ok=True)
    gravar_json(_arquivo(projeto), {**ler(projeto), "completo": True})


# ------------------------------------------------------------------ a conta
def _dentro(a: float, b: float, c: dict) -> float:
    return max(0.0, min(b, c["fim"]) - max(a, c["inicio"]))


def conferir_live(kit: dict, cortes: list) -> dict:
    """cortes = o que o Studio tiraria. Corte que o dono nao marcou so conta como erro se ele marcou a live inteira."""
    r = {
        "certos": 0,
        "errados": 0,
        "sem_resposta": 0,
        "jogo_cortado": 0.0,
        "erros": [],
        "achar": {"espera": [0, 0], "farm": [0, 0]},
    }
    saem, ficam = [c for c in kit["casos"] if c["deve_sair"]], [c for c in kit["casos"] if not c["deve_sair"]]
    for t in cortes:
        a, b = t["inicio"], t["fim"]
        perdeu = sum(_dentro(a, b, c) for c in ficam)
        certo = sum(_dentro(a, b, c) for c in saem)
        if perdeu > 1.0 or (kit["completo"] and certo < 0.5 * (b - a)):
            r["errados"] += 1
            r["jogo_cortado"] += perdeu
            r["erros"].append(f"{kit['projeto']}: cortaria {tempo_txt(a)}-{tempo_txt(b)} e não devia ({t['motivo']}: "
                              f"{', '.join(t.get('sinais') or []) or t.get('nota') or 'sem sinal anotado'})")  # fmt: skip
        elif certo >= 0.5 * (b - a):
            r["certos"] += 1
        else:
            r["sem_resposta"] += 1
    for c in saem:
        farm, dura = c["tipo"] == "farm", c["fim"] - c["inicio"]
        if dura < (FARM_MIN if farm else ESPERA_MIN):
            continue
        conta = r["achar"]["farm" if farm else "espera"]
        conta[1] += 1
        if sum(_dentro(t["inicio"], t["fim"], c) for t in cortes) >= 0.5 * dura:
            conta[0] += 1
        else:
            r["erros"].append(
                f"{kit['projeto']}: não achou {tempo_txt(c['inicio'])}-{tempo_txt(c['fim'])} ({c['tipo']})"
            )
    return r


def _cortes_do_studio(projeto: str) -> list:
    """O que o Studio tira hoje desta live, contando o que ele so marcou."""
    from autoedit import analisar

    return [t for t in analisar.sugerir(PASTA_SHORTS / projeto, "longo") if t["acao"] == "cortar" or t.get("teria")]


def conferir(cortes_de=_cortes_do_studio) -> dict:
    lives = []
    for arq in sorted(PASTA.glob("*.json")):
        kit = ler(str((ler_json(arq, {}) or {}).get("projeto") or arq.stem))
        if kit["casos"]:
            try:
                lives.append(conferir_live(kit, cortes_de(kit["projeto"])))
            except (
                OSError,
                KeyError,
                ValueError,
                RuntimeError,
            ) as e:  # projeto apagado: o resto do kit continua valendo
                print(f"[AVISO] não consegui conferir {kit['projeto']}: {e}")

    def soma(f):
        return sum(f(x) for x in lives)

    certos, errados = soma(lambda x: x["certos"]), soma(lambda x: x["errados"])
    esp, farm = ([soma(lambda x, k=k, n=n: x["achar"][k][n]) for n in (0, 1)] for k in ("espera", "farm"))
    r = {"lives": len(lives), "certos": certos, "errados": errados, "sem_resposta": soma(lambda x: x["sem_resposta"]),
         "jogo_cortado": round(soma(lambda x: x["jogo_cortado"]), 1), "espera": esp, "farm": farm,
         "erros": [e for x in lives for e in x["erros"]]}  # fmt: skip
    r["passou"] = (r["lives"] >= LIVES_MIN and not r["jogo_cortado"] and certos > 0 and certos >= CERTOS * (certos + errados)
                   and esp[1] > 0 and esp[0] >= ACHOU_ESPERA * esp[1] and farm[1] > 0 and farm[0] >= ACHOU_FARM * farm[1])  # fmt: skip
    return r


def texto(r: dict) -> str:
    if not r["lives"]:
        return 'O kit está vazio. Marque uma live: python -m qualidade.kit_cortes --marcar "projeto" 01:10:00 01:14:30 saida'

    def parte(x, total):
        return f"{x} de {total}" + (f" ({100 * x / total:.0f}%)" if total else "")

    linhas = [
        f"Lives no kit: {r['lives']} (meta: {LIVES_MIN} ou mais)",
        f"Jogo importante cortado: {r['jogo_cortado']:g} s (meta: 0)",
        f"Cortes certos: {parte(r['certos'], r['certos'] + r['errados'])} (meta: {CERTOS:.0%})",
        f"Cortes que você não marcou: {r['sem_resposta']}",
        f"Saídas e esperas achadas: {parte(*r['espera'])} (meta: {ACHOU_ESPERA:.0%})",
        f"Farms achados: {parte(*r['farm'])} (meta: {ACHOU_FARM:.0%})",
        "Passou nas metas." if r["passou"] else "Ainda não passou: deixe em “só marcar”.",
    ]
    return "\n".join(linhas + (["", "Os erros:"] + [f"- {e}" for e in r["erros"]] if r["erros"] else []))


def main():
    a = sys.argv[1:]
    if a[:1] == ["--marcar"] and len(a) == 5 and a[4] in TIPOS:
        ini, fim = ler_tempo(a[2]), ler_tempo(a[3])
        if fim <= ini:
            sys.exit("O fim precisa vir depois do começo.")
        marcar(a[1], ini, fim, TIPOS[a[4]], a[4] != "jogo")
        print(f"Anotado: {a[1]}, {tempo_txt(ini)}-{tempo_txt(fim)}, {a[4]}.")
    elif a[:1] == ["--completo"] and len(a) == 2:
        completo(a[1])
        print(f"Anotado: você marcou {a[1]} inteira.")
    elif a[:1] == ["--conferir"]:
        print(texto(conferir()))
    else:
        print('Uso: --conferir | --marcar "projeto" inicio fim saida|espera|farm|jogo | --completo "projeto"')


if __name__ == "__main__":
    rodar(main)
