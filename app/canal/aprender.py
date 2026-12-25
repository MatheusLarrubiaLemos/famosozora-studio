# O QUE OS NUMEROS DO CANAL ENSINAM AO STUDIO, devagar (1.24.0). Tudo aqui e "conta do Studio": so com canal_contas ligado.
#   1) NOTA DOS SHORTS: qual dos 5 criterios da nota acerta mais o que segura o publico. A partir de 30 Shorts com numero, o
#      Studio pode sugerir mudar o peso de UM criterio, no maximo 10%. So muda se o dono aceitar, da para desfazer, e a
#      proxima sugestao espera 20 Shorts novos (um teste por vez).
#   2) VIDEOS LONGOS: em que tipo de trecho o publico sai, ou volta para ver de novo, mais do que o tempo dele explicaria.
#   3) SERIES: em qual momento caiu cada queda e cada pico (antes o Claude lia o grafico no navegador do dono).
#   4) OS PRIMEIROS SEGUNDOS de cada formato.
#   5) O FINAL DOS SHORTS: seco ou com INSCREVA-SE (o Studio alterna os dois). Enquanto um dos dois esta ganhando e o dono nao
#      decidiu, a sugestao de peso espera: um teste por vez.
# Conta pela POSICAO (1o, 2o, 3o...), nao pelo valor: um video que explodiu pesa igual aos outros. E um sorteio diz se o
# achado passa do acaso. Mesmo assim correlacao nao e causa: e pista, por isso muda pouco e uma coisa de cada vez.
# Os limites sairam de publico inventado (docs/PLANO QUALIDADE.md): sem efeito nenhum, a sugestao aparece em 5 de cada 100
# conferencias; com um criterio que manda de verdade, em 30 Shorts ele e achado em 16 a 45 de cada 100, e em 60, em 50 a 89.
#
# Arquivos em <pasta de trabalho>\canal\ (cada um tem um dono so, para a tela e a coleta nao se atropelarem):
#   notas_dos_shorts.json  as notas que o Studio deu (quem grava e a coleta; valem mesmo depois de o projeto ser excluido)
#   aprendido.json         o que saiu dos numeros do YouTube (coleta; some quando o canal e desligado: ver guarda.py)
#   pesos_aceitos.json     os pesos que o dono aceitou, desfez ou recusou (tela)
import random
from collections import Counter
from datetime import UTC, datetime
from math import sqrt
from pathlib import Path
from statistics import fmean, median

from canal import api
from nucleo.comum import gravar_json, ler_json, tempo_txt

NOTAS, APRENDIDO, AJUSTES = "notas_dos_shorts.json", "aprendido.json", "pesos_aceitos.json"
MINIMO = 30  # Shorts com numero para a primeira conferencia
DE_NOVO = (
    20  # Shorts novos entre uma conferencia e a outra: olhar todo dia ate aparecer algo acha "efeito" onde so ha sorte
)
LONGOS = 20  # videos longos medidos para uma pista poder ir no pedido do Claude
ULTIMOS = 60  # so os mais novos: o canal muda
PASSO = 0.10  # cada mudanca mexe no maximo isto no peso de um criterio
PESO_MIN, PESO_MAX = 5.0, 45.0  # nenhum criterio some nem manda sozinho
JANELA = "7"  # todos com a mesma idade: os 7 primeiros dias
VIEWS = 100  # com menos gente, a porcentagem e sorte
CADA_FINAL = 10  # Shorts de cada jeito, no minimo, para comparar os dois finais
ACASO, SORTEIOS = 0.05, 1000  # a sugestao so aparece se o acaso faria igual em 1 de cada 20 sorteios, ou menos
MEDIDAS = ("passou", "assistido", "ficou")  # ver _shorts_com_numero
VIDEOS_DO_TRECHO = 5  # um tipo de trecho so vira conclusao se apareceu em 5 videos diferentes
CERTEZA = 2.5


def _ler(nome: str) -> dict:
    d = ler_json(api.pasta_dados() / nome, None)
    return d if isinstance(d, dict) else {}


def _gravar(nome: str, dados: dict):
    api.pasta_dados().mkdir(parents=True, exist_ok=True)
    gravar_json(api.pasta_dados() / nome, {"versao": 1, **dados})


def _agora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _so_dicionarios(d) -> dict:
    return {str(k): v for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}


# ------------------------------------------------------------------ as notas que o Studio deu a cada Short publicado
def notas_do_corte(corte: dict) -> dict | None:
    """{criterio: 0 a 10} de um corte do cortes.json, ou None (escolhido antes da nota de 0 a 100)."""
    from shorts.avaliar import PESOS

    try:
        if isinstance(corte.get("notas"), dict):
            return {k: float(corte["notas"][k]) for k in PESOS}
        return {k: min(10.0, 10 * float(corte["pontos"][k]) / PESOS[k]) for k in PESOS}
    except (KeyError, TypeError, ValueError):
        return None


def anotar_shorts(onde: dict) -> int:
    """Guarda a nota, a duracao e a data da escolha de cada Short publicado (onde = partes.projetos()). Devolve quantos sao
    novos."""
    from nucleo.comum import PASTA_SHORTS
    from shorts import edicao
    from shorts.cortes import ler_cortes

    guardados, cortes = _so_dicionarios(_ler(NOTAS).get("shorts")), {}
    antes = len(guardados)
    for codigo, v in onde.items():
        if v["tipo"] != "short" or not v.get("n") or codigo in guardados:
            continue
        pasta = PASTA_SHORTS / v["projeto"]
        try:
            if v["projeto"] not in cortes:
                cortes[v["projeto"]] = (ler_cortes(pasta, gravar_migracao=False) or {}).get("cortes") or []
            corte, sugestao = cortes[v["projeto"]][int(v["n"]) - 1], edicao.arq_sugestao(pasta, v["n"])
            notas = notas_do_corte(corte)
            total = ((ler_json(sugestao, {}) or {}).get("corte") or {}).get("total")
            em = corte.get("avaliado_em")
            if not em and sugestao.exists():  # corte pedido a mao: vale a data em que o Short foi feito
                em = datetime.fromtimestamp(sugestao.stat().st_mtime, UTC).isoformat(timespec="seconds")
            novo = {"notas": notas, "duracao": round(float(total or 0), 1) or None, "escolhido_em": str(em or "")}
            if final := str(edicao.ler_conferencia(pasta, v["n"]).get("final") or ""):
                novo["final"] = final  # como este video acaba de verdade: "inscreva" ou "seco"
            if isinstance(usou := corte.get("aprendizado"), dict):  # o que o aprendizado fez neste Short (aprendizado/aplicar.py)
                novo["tecnicas"] = {"com": sorted(usou.get("com") or {}), "sem": sorted(usou.get("sem") or []),
                                    "sempre": sorted(usou.get("sempre") or []), "em": usou.get("em")}  # fmt: skip
        except (AttributeError, IndexError, KeyError, OSError, TypeError, ValueError):
            continue
        if notas:
            guardados[codigo] = novo
    if len(guardados) != antes:
        _gravar(NOTAS, {"shorts": guardados})
    return len(guardados) - antes


# ------------------------------------------------------------------ a conta
def postos(valores: list) -> list:
    """A posicao de cada um, de 0 (o menor) a 1 (o maior). Empatados dividem a posicao."""
    ordem = sorted(range(len(valores)), key=valores.__getitem__)
    out, k = [0.0] * len(valores), 0
    while k < len(ordem):
        j = k
        while j + 1 < len(ordem) and valores[ordem[j + 1]] == valores[ordem[k]]:
            j += 1
        for x in ordem[k : j + 1]:
            out[x] = (k + j) / 2 / max(1, len(valores) - 1)
        k = j + 1
    return out


def _sem(y: list, z: list) -> list:
    """O que sobra de y depois de tirar o que z ja explica (Short mais curto e assistido ate o fim mais vezes)."""
    my, mz = fmean(y), fmean(z)
    varia = sum((b - mz) ** 2 for b in z)
    reta = sum((a - my) * (b - mz) for a, b in zip(y, z)) / varia if varia else 0.0
    return [a - my - reta * (b - mz) for a, b in zip(y, z)]


def _norma(v: list) -> list | None:
    tamanho = sqrt(sum(x * x for x in v))
    return [x / tamanho for x in v] if tamanho > 1e-9 else None


def resultado(shorts: list) -> list:
    """De 0 a 1, quanto cada Short segurou o publico: a media das posicoes dele nas medidas que tem."""
    partes = [[] for _ in shorts]
    for medida in MEDIDAS:
        tem = [i for i, s in enumerate(shorts) if s.get(medida) is not None]
        if len(tem) >= DE_NOVO / 2:
            for i, p in zip(tem, postos([shorts[i][medida] for i in tem])):
                partes[i].append(p)
    return [fmean(p) if p else 0.5 for p in partes]


def quem_acerta(shorts: list, sorteios: int = SORTEIOS) -> dict | None:
    """Qual criterio da nota anda junto com o resultado mais (ou menos) que os outros:
    {"criterio", "lado": 1 (acerta mais) ou -1 (acerta menos), "juntos": {criterio: -1 a 1}, "acaso": 0 a 1}. "acaso" = em
    quantos sorteios, com os resultados embaralhados entre os Shorts, algum criterio se destacou tanto assim."""
    dura = postos([s.get("duracao") or 0 for s in shorts])
    y = _norma(_sem(resultado(shorts), dura))
    notas = {c: _norma(_sem(postos([s["notas"][c] for s in shorts]), dura)) for c in shorts[0]["notas"]}
    notas = {c: x for c, x in notas.items() if x}  # a mesma nota em todos nao ensina nada
    if not y or len(notas) < 2:
        return None

    def medir(y):
        juntos = {c: sum(a * b for a, b in zip(x, y)) for c, x in notas.items()}
        meio = fmean(juntos.values())
        return juntos, {c: v - meio for c, v in juntos.items()}

    juntos, fora = medir(y)
    valem = {c: d for c, d in fora.items() if d < 0 or juntos[c] > 0}  # nao subir o "menos ruim"
    qual = max(valem, key=lambda c: abs(valem[c]))
    sorte, embaralhado, iguais = random.Random(len(shorts)), list(y), 0
    for _ in range(sorteios):
        sorte.shuffle(embaralhado)
        iguais += max(abs(v) for v in medir(embaralhado)[1].values()) >= abs(fora[qual])
    return {
        "criterio": qual,
        "lado": 1 if fora[qual] > 0 else -1,
        "juntos": juntos,
        "acaso": (iguais + 1) / (sorteios + 1),
    }


def pesos_novos(atuais: dict, criterio: str, lado: int) -> dict:
    """Os pesos com um criterio valendo um pouco mais (ou menos), de novo somando 100."""
    novo = {**atuais, criterio: min(PESO_MAX, max(PESO_MIN, atuais[criterio] * (1 + lado * PASSO)))}
    total = sum(novo.values())
    return {k: round(100 * v / total, 1) for k, v in novo.items()}


def _meios(shorts: list) -> dict:
    """O valor do meio de cada medida, para mostrar ao dono."""
    colunas = {m: [s[m] for s in shorts if s.get(m) is not None] for m in MEDIDAS}
    return {m: round(median(v), 1) for m, v in colunas.items() if len(v) >= 3}


def _metades(shorts: list, criterio: str) -> tuple:
    """(os de nota mais alta, os de nota mais baixa) neste criterio. Os empatados bem no meio ficam de fora."""
    p = postos([s["notas"][criterio] for s in shorts])
    return [s for s, x in zip(shorts, p) if x > 0.5], [s for s, x in zip(shorts, p) if x < 0.5]


def comparar_grupos(antes: list, depois: list, sorteios: int = SORTEIOS) -> dict:
    """O segundo grupo foi melhor que o primeiro? {"melhor": True, False ou None (nao da para dizer), "acaso", "antes",
    "depois"}. Serve para ver no que deu uma mudanca e para testes de um jeito contra o outro."""
    todos = [*antes, *depois]
    y = _sem(resultado(todos), postos([s.get("duracao") or 0 for s in todos]))
    n = len(antes)

    def diferenca(v):
        return fmean(v[n:]) - fmean(v[:n])

    d, sorte, iguais = diferenca(y), random.Random(len(todos)), 0
    for _ in range(sorteios):
        sorte.shuffle(y)
        iguais += abs(diferenca(y)) >= abs(d)
    acaso = (iguais + 1) / (sorteios + 1)
    return {
        "melhor": d > 0 if acaso <= ACASO else None,
        "lado": (d > 0) - (d < 0),
        "acaso": acaso,
        "antes": _meios(antes),
        "depois": _meios(depois),
    }


# ------------------------------------------------------------------ a nota dos Shorts
def shorts_com_numero() -> list:
    from canal import guarda, numeros

    return _shorts_com_numero(numeros.ler()["videos"], guarda.anotados())


def _mesmo_jeito(antes: list, depois: list) -> bool:
    """As mesmas tecnicas em todos, antes e depois? Uma aprendida no meio do caminho se mistura com a mudanca de peso: na simulacao, a
    conta passava a errar 17% das vezes, em vez de 5%. (As que estao em teste, sorteadas, nao atrapalham.)"""
    def sempre(grupo):
        return {tuple((s.get("tecnicas") or {}).get("sempre") or []) for s in grupo}

    return len(sempre(antes) | sempre(depois)) <= 1


def _shorts_com_numero(numeros: dict, anotados: dict) -> list:
    """Os Shorts publicados que tem nota do Studio e 7 dias de numero, do mais velho para o mais novo.
    "passou" = de cada 100 views, quantas passaram dos primeiros segundos (engagedViews); "assistido" = % do Short vista em
    media; "ficou" = o "assistiu em vez de deslizar" que o dono copiou do YouTube Studio."""
    out = []
    for codigo, guardado in _so_dicionarios(_ler(NOTAS).get("shorts")).items():
        registro = numeros.get(codigo) or {}
        semana = (registro.get("janelas") or {}).get(JANELA) or {}
        views = semana.get("views") or 0
        if views < VIEWS or not isinstance(guardado.get("notas"), dict):
            continue
        passou, no_ar = semana.get("ficaram"), str(registro.get("no_ar") or "")
        out.append({"codigo": codigo, "no_ar": no_ar, "escolhido_em": str(guardado.get("escolhido_em") or no_ar),
                    "notas": guardado["notas"], "duracao": guardado.get("duracao"), "views": views,
                    "passou": round(100 * passou / views, 1) if passou is not None else None,
                    "tecnicas": guardado.get("tecnicas"),
                    "final": guardado.get("final"), "inscritos": semana.get("inscritos"),
                    "assistido": semana.get("media_pct"), "ficou": (anotados.get(codigo) or {}).get("assistiu")})  # fmt: skip
    return sorted(out, key=lambda s: s["no_ar"])


def ajustes() -> dict:
    """{"feitos": [{"em", "criterio", "lado", "antes": pesos, "depois": pesos, "n", "desfeito"}], "recusado": {...} ou {}}."""
    d = _ler(AJUSTES)
    feitos = d.get("feitos")
    return {"feitos": [a for a in feitos if isinstance(a, dict) and isinstance(a.get("antes"), dict)
                       and isinstance(a.get("depois"), dict)] if isinstance(feitos, list) else [],
            "recusado": d["recusado"] if isinstance(d.get("recusado"), dict) else {}}  # fmt: skip


def dos_finais(shorts: list, cfg: dict) -> dict:
    """O final seco contra o com INSCREVA-SE, nos Shorts com numero: {"valor": o jeito das configuracoes, "n": {jeito: quantos},
    "faltam": Shorts ate a proxima conferencia, "melhor": "seco", "inscreva" ou None (nao da para dizer), "acaso", "medidas":
    {jeito: {...}}, "decidir": o Studio ainda alterna e um dos dois esta ganhando}."""
    from shorts import duracao

    com = [s for s in shorts if s.get("final") in ("seco", "inscreva")]
    grupos = {j: [s for s in com if s["final"] == j] for j in ("seco", "inscreva")}
    out = {"valor": duracao.jeito_do_final(cfg), "n": {j: len(g) for j, g in grupos.items()}, "melhor": None, "acaso": None,
           "medidas": {}, "decidir": False}  # fmt: skip
    passam = len(com) - MINIMO
    out["faltam"] = -passam if passam < 0 else DE_NOVO - passam % DE_NOVO
    if passam < 0:
        return out
    vale = com[: len(com) - passam % DE_NOVO][-ULTIMOS:]  # a mesma regra da nota: nao fica olhando todo dia
    grupos = {j: [s for s in vale if s["final"] == j] for j in grupos}
    if min(len(g) for g in grupos.values()) < CADA_FINAL:
        return out
    r = comparar_grupos(grupos["seco"], grupos["inscreva"])
    out.update(acaso=r["acaso"], melhor=None if r["melhor"] is None else "inscreva" if r["melhor"] else "seco",
               medidas={"seco": r["antes"], "inscreva": r["depois"]})  # fmt: skip
    for j, g in grupos.items():  # o que o INSCREVA-SE promete: inscritos (so para mostrar, sao poucos para a conta)
        if any(s.get("inscritos") is not None for s in g):
            out["medidas"][j]["inscritos_mil"] = round(1000 * sum(s.get("inscritos") or 0 for s in g) / sum(s["views"] for s in g), 1)
    out["decidir"] = bool(out["melhor"]) and out["valor"] == "alternar"
    return out


def escolher_final(valor: str):
    """O dono decidiu como os proximos Shorts acabam."""
    from nucleo.comum import salvar_config

    if valor not in ("seco", "inscreva", "alternar"):
        raise ValueError("Escolha INSCREVA-SE, corte seco ou alternar.")
    salvar_config({"shorts_final": valor})


def dos_shorts(cfg: dict | None = None) -> dict:
    """Tudo o que a tela mostra sobre a nota dos Shorts:
    {"pesos", "com_numero", "faltam" (Shorts ate a proxima conferencia), "sugestao": {...} ou None, "ultimo": a mudanca em
    vigor ou None, "depois": no que ela deu (comparar_grupos) ou None, "feitos", "final": dos_finais()}."""
    from canal import guarda, numeros
    from nucleo.comum import carregar_config
    from shorts import avaliar

    cfg = cfg if cfg is not None else carregar_config()
    pesos = {k: round(v, 1) for k, v in avaliar.pesos(cfg).items()}
    marca = (tuple(pesos.items()), str(cfg.get("shorts_final")), *(_mudou_em(n) for n in (NOTAS, AJUSTES, numeros.ARQUIVO, guarda.ANOTADOS)))
    if _conta.get("marca") != marca:  # a tela pergunta a cada 5 s; o sorteio so roda quando algum numero muda
        _conta.update(marca=marca, valor=_dos_shorts(pesos, numeros.ler()["videos"], guarda.anotados(), ajustes(), cfg))
    return _conta["valor"]


_conta = {}


def _mudou_em(nome: str) -> int:
    try:
        return (api.pasta_dados() / nome).stat().st_mtime_ns
    except OSError:
        return 0


def _dos_shorts(pesos: dict, numeros: dict, anotados: dict, a: dict, cfg: dict) -> dict:
    todos = _shorts_com_numero(numeros, anotados)
    ultimo = next((x for x in reversed(a["feitos"]) if not x.get("desfeito")), None)
    mexeu = max((str(x.get("desfeito") or x["em"]) for x in a["feitos"]), default="")
    novos = [s for s in todos if s["escolhido_em"] > mexeu]  # o estoque escolhido antes da mudanca nao fala dela
    passam = len(novos) - (DE_NOVO if mexeu else MINIMO)  # a conferencia e no 30o Short, no 50o, no 70o...
    out = {"pesos": pesos, "com_numero": len(todos), "faltam": -passam if passam < 0 else DE_NOVO - passam % DE_NOVO,
           "sugestao": None, "ultimo": ultimo, "depois": None, "feitos": a["feitos"],
           "final": dos_finais(todos, cfg)}  # fmt: skip
    if passam < 0:
        return out
    vale = novos[: len(novos) - passam % DE_NOVO]
    if ultimo and str(ultimo["em"]) == mexeu:  # a ultima coisa feita foi esta mudanca: no que deu?
        antes = [s for s in todos if s["escolhido_em"] <= mexeu][-MINIMO:]
        if len(antes) >= DE_NOVO:
            out["depois"] = comparar_grupos(antes, vale)
            if not _mesmo_jeito(antes, vale):
                out["depois"]["melhor"] = None
            if out["depois"]["melhor"] is False:
                if a["recusado"].get("na") != vale[-1]["codigo"]:
                    out["sugestao"] = {"tipo": "voltar", "criterio": ultimo["criterio"], "lado": -ultimo["lado"],
                                       "pesos": ultimo["antes"], "n": len(vale), "acaso": out["depois"]["acaso"],
                                       "na": vale[-1]["codigo"]}  # fmt: skip
                return out
    if out["final"]["decidir"]:  # um teste por vez: primeiro o dono resolve o final
        return out
    recentes = todos[: todos.index(vale[-1]) + 1][-ULTIMOS:]
    achado = quem_acerta(recentes)
    if not achado or achado["acaso"] > ACASO:
        return out
    c, lado = achado["criterio"], achado["lado"]
    novo = pesos_novos(pesos, c, lado)
    alta, baixa = (_meios(g) for g in _metades(recentes, c))
    mostra = any(
        (alta[m] - baixa[m]) * lado > 0 for m in alta if m in baixa
    )  # senao a tela diria o contrario da sugestao
    if mostra and abs(novo[c] - pesos[c]) >= 0.3 and a["recusado"].get("na") != recentes[-1]["codigo"]:
        out["sugestao"] = {"tipo": "mudar", "criterio": c, "lado": lado, "de": pesos[c], "para": novo[c], "pesos": novo,
                           "n": len(recentes), "acaso": achado["acaso"], "alta": alta, "baixa": baixa,
                           "na": recentes[-1]["codigo"]}  # fmt: skip
    return out


def aceitar(criterio: str, lado: int) -> dict:
    """Muda os pesos no config.json (o dono clicou). Da ValueError se a sugestao da tela nao vale mais."""
    from nucleo.comum import salvar_config

    d = dos_shorts()
    s = d["sugestao"]
    if not s or (s["criterio"], s["lado"]) != (criterio, lado):
        raise ValueError("Os números mudaram desde que você abriu. Veja a sugestão de novo.")
    if s["tipo"] == "voltar":
        return desfazer()
    novo = {"em": _agora(), "criterio": criterio, "lado": lado, "antes": d["pesos"], "depois": s["pesos"], "n": s["n"],
            "desfeito": ""}  # fmt: skip
    salvar_config({"shorts_pesos_nota": s["pesos"]})
    _gravar(AJUSTES, {**ajustes(), "feitos": [*d["feitos"], novo]})
    return novo


def recusar():
    """ "Agora nao": o Studio so volta a sugerir na proxima conferencia, daqui a 20 Shorts."""
    if s := dos_shorts()["sugestao"]:
        _gravar(AJUSTES, {**ajustes(), "recusado": {"na": s["na"], "criterio": s["criterio"], "em": _agora()}})


def desfazer() -> dict:
    """Volta os pesos de antes da ultima mudanca. Da ValueError se nao ha o que desfazer ou se os pesos ja sao outros."""
    from nucleo.comum import carregar_config, salvar_config
    from shorts import avaliar

    a = ajustes()
    ultimo = next((x for x in reversed(a["feitos"]) if not x.get("desfeito")), None)
    if not ultimo:
        raise ValueError("Não há mudança para desfazer.")
    agora = avaliar.pesos(carregar_config())
    if any(abs(agora[k] - float(v)) > 0.2 for k, v in ultimo["depois"].items() if k in agora):
        raise ValueError("Os pesos da nota já foram mudados por outro caminho (config.json). Não mexi em nada.")
    salvar_config({"shorts_pesos_nota": ultimo["antes"]})
    ultimo["desfeito"] = _agora()
    _gravar(AJUSTES, a)
    return ultimo


# ------------------------------------------------------------------ videos longos e series: onde saem e onde voltam
def _resumo_do_video(v: dict, registro: dict, onde: dict) -> tuple | None:
    """(o tempo e os acontecimentos por tipo de trecho, [cada acontecimento com a parte dele]) ou None (sem curva, pouca
    gente, ou trechos sem tipo)."""
    from canal import partes, retencao

    dura, pontos, views = float(v["duracao"]), *retencao.da_curva(registro)
    pedacos = [p for p in partes.do_video(v, onde) if p["papel"]] if pontos and views >= retencao.POUCAS_VIEWS else []
    if not pedacos:
        return None
    de, ate = min(retencao.COMECO_S, dura / 10), dura * (1 - retencao.FIM / len(pontos))
    tempo, conta = Counter(), {"sai": Counter(), "volta": Counter()}
    for p in pedacos:
        tempo[p["papel"]] += max(0.0, min(p["ate"], ate) - max(p["de"], de))
    achados = [a for a in partes.ligar(retencao.acontecimentos(pontos, dura, views, de), pedacos) if a["parte"]]
    for a in achados:
        conta["volta" if a["tipo"] == "pico" else "sai"][a["parte"]["papel"]] += 1
    tempo = {k: round(s, 1) for k, s in tempo.items() if s > 0}
    return {"tempo": tempo, "sai": dict(conta["sai"]), "volta": dict(conta["volta"])}, achados


def depois_da_coleta(avisar=print):
    """Guarda as notas dos Shorts (sao do Studio) e, se o dono aceitou as contas, o que os numeros ensinam."""
    from canal import comparar, partes

    onde = partes.projetos()
    anotar_shorts(onde)
    if comparar.ligadas():
        medir(onde, avisar)
        from aprendizado import testes_no_canal

        testes_no_canal.conferir()


def medir(onde: dict, avisar=print):
    """Le os projetos e os numeros guardados e grava o que da para aprender dos videos longos. O que ja foi aprendido com um
    projeto que nao existe mais continua."""
    from canal import numeros, videos
    from nucleo.comum import PASTA_SHORTS

    todos, velho = numeros.ler()["videos"], _ler(APRENDIDO)
    por_video, por_serie = {}, {}
    for v in videos.guardados()["videos"]:
        aqui = onde.get(v["codigo"])
        if not aqui or aqui["tipo"] == "short":
            continue
        pasta = PASTA_SHORTS / aqui["projeto"]
        lido = _resumo_do_video(v, todos.get(v["codigo"]) or {}, aqui)
        if not lido:
            continue
        resumo, achados = lido
        e_serie = (pasta / "melhores.json").exists()
        por_video[v["codigo"]] = {"grupo": "serie" if e_serie else "episodio", **resumo}
        if e_serie:
            lista = por_serie.setdefault(_nome_da_serie(pasta), [])
            lista += [_da_serie(a, aqui, v["codigo"]) for a in achados if a["parte"].get("momento")]
    series = _so_dicionarios(velho.get("series"))
    for nome in {*series, *por_serie}:
        antes = [
            x
            for k in ("quedas", "picos")
            for x in series.get(nome, {}).get(k) or []
            if x.get("codigo") not in por_video
        ]
        maiores = sorted([*antes, *por_serie.get(nome, [])], key=lambda x: -x["queda"])
        series[nome] = {"quedas": [x for x in maiores if x["o_que"] != "pico"][:12],
                        "picos": [x for x in maiores if x["o_que"] == "pico"][:12]}  # fmt: skip
    _gravar(
        APRENDIDO, {"em": _agora(), "videos": {**_so_dicionarios(velho.get("videos")), **por_video}, "series": series}
    )
    avisar(f"Aprendi com {len(por_video)} vídeo(s) longo(s) que saíram do Studio.")


def _nome_da_serie(pasta: Path) -> str:
    return str((ler_json(pasta / "projeto.json", {}) or {}).get("serie") or pasta.name)  # como o revisao_serie.contexto


def _da_serie(a: dict, onde: dict, codigo: str) -> dict:
    """No formato das quedas do aprendizado_serie (o que o Claude anotava lendo o grafico)."""
    p = a["parte"]
    ini, fim = p["trecho"] if p.get("trecho") and None not in p["trecho"] else (p["de"], p["ate"])
    return {"id": p["momento"], "tipo": p["papel"], "titulo": p["nome"][:80], "video": onde["id"], "codigo": codigo,
            "tempo": tempo_txt(a["de"]), "o_que": a["tipo"], "queda": a["pontos"], "duracao": round(fim - ini, 1)}  # fmt: skip


def por_trecho(grupo: str, so=None) -> dict:
    """{"videos": quantos, "linhas": [{"papel", "minutos", "sai", "sai_esperado", "volta", "volta_esperado", "diz":
    "sai"|"volta"|""}]}. Esperado = quantas quedas (ou picos) cairiam ali so pelo tempo que o trecho ocupa. "diz" = passou do
    acaso e apareceu em 5 videos ou mais. so = so os videos com estes codigos."""
    from canal.retencao import _nao_e_acaso

    linhas, n, em = {}, 0, Counter()
    for codigo, v in _so_dicionarios(_ler(APRENDIDO).get("videos")).items():
        if so is not None and codigo not in so:
            continue
        tempo = v.get("tempo") or {}
        total = sum(tempo.values())
        if v.get("grupo") != grupo or total <= 0:
            continue
        n += 1
        for papel, segundos in tempo.items():
            x = linhas.setdefault(papel, {"papel": papel, "minutos": 0.0, "sai": 0, "sai_esperado": 0.0, "volta": 0,
                                          "volta_esperado": 0.0, "diz": ""})  # fmt: skip
            x["minutos"] += segundos / 60
            for o_que in ("sai", "volta"):
                conta = v.get(o_que) or {}
                x[o_que] += conta.get(papel, 0)
                x[f"{o_que}_esperado"] += sum(conta.values()) * segundos / total
                em[papel, o_que] += conta.get(papel, 0) > 0
    for x in linhas.values():
        for o_que in ("sai", "volta"):
            a_mais = x[o_que] - x[f"{o_que}_esperado"]
            if (
                em[x["papel"], o_que] >= VIDEOS_DO_TRECHO
                and a_mais > 0
                and _nao_e_acaso(a_mais, x[f"{o_que}_esperado"], CERTEZA)
            ):
                x["diz"] = x["diz"] or o_que
            x[f"{o_que}_esperado"] = round(x[f"{o_que}_esperado"], 1)
        x["minutos"] = round(x["minutos"], 1)
    return {"videos": n, "linhas": sorted(linhas.values(), key=lambda x: x["sai_esperado"] - x["sai"])}


def comecos(videos: list, numeros: dict) -> dict:
    """{formato: {"segundos": 3 ou 30, "videos", "meio" (%), "mais": [(codigo, %)], "menos": [(codigo, %)]}}: quanto do publico
    ainda estava la nos primeiros segundos. Compara video com o mesmo formato."""
    from canal import retencao

    por_formato = {}
    for v in videos:
        pontos, views = retencao.da_curva(numeros.get(v["codigo"]) or {})
        t = 3 if v["formato"] == "short" else 30
        aos = retencao.aos(pontos, float(v["duracao"]), t) if views >= retencao.POUCAS_VIEWS else None
        if aos is not None:
            por_formato.setdefault(v["formato"], []).append((v["codigo"], round(100 * aos, 1)))
    out = {}
    for formato, lista in por_formato.items():
        if len(lista) >= 5:
            ordem = sorted(lista[:ULTIMOS], key=lambda x: -x[1])
            out[formato] = {"segundos": 3 if formato == "short" else 30, "videos": len(ordem),
                            "meio": round(median(x[1] for x in ordem), 1), "mais": ordem[:3], "menos": ordem[::-1][:2]}  # fmt: skip
    return out


# ------------------------------------------------------------------ o que vai no pedido do Claude
def _ligado() -> bool:
    from canal import comparar

    return comparar.ligadas()


def das_series() -> dict:
    """{serie: {"quedas": [...], "picos": [...]}} para o aprendizado_serie. Nunca da erro; {} sem o canal ligado."""
    try:
        return _so_dicionarios(_ler(APRENDIDO).get("series")) if _ligado() else {}
    except Exception:  # noqa: BLE001 (o aprendizado ajuda; a serie sai sem ele)
        return {}


def para_o_episodio() -> str:
    """O que a retencao dos episodios passados mostrou, em poucas linhas, para o pedido do Claude. "" = menos de 20 episodios
    medidos, ou nada passou do acaso."""
    from canal.partes import PAPEIS

    try:
        t = por_trecho("episodio") if _ligado() else {"videos": 0}
    except Exception:  # noqa: BLE001
        return ""
    if t["videos"] < LONGOS:
        return ""
    linhas = [f"- {'saiu mais em' if x['diz'] == 'sai' else 'voltou para ver de novo'}: {PAPEIS.get(x['papel'], x['papel'])} "
              f"({x[x['diz']]} vezes; pelo tempo que ocupa, seriam {x[x['diz'] + '_esperado']:.0f})"
              for x in t["linhas"] if x["diz"]]  # fmt: skip
    if not linhas:
        return ""
    return (f"O que o público fez nos {t['videos']} episódios já medidos (é pista, não regra: as diretrizes do canal valem mais, e "
            "conversa boa fica):\n" + "\n".join(linhas))  # fmt: skip
