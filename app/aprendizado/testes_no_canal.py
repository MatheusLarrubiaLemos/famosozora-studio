# OS TESTES NO CANAL (1.31.0; chave aprender_testar, desligada): o que as referencias ensinaram ajuda ESTE canal? Nos Shorts, ate 3
# tecnicas ao mesmo tempo, que nao mexem na mesma coisa: cada Short sorteia cada uma (com ou sem) antes de ser feito, e os numeros
# de 7 dias decidem, com a mesma conta do canal/aprender.py. No video longo nao ha quantidade: vale onde o publico sai ou volta.
#
# Quando olhar (simulado com publico inventado, em testes/test_testes_no_canal.py): so com 20, 40 e 60 Shorts, e so aprende com 40
# ou 60. Olhando todo dia, o acaso "aprovava" 8% das tecnicas que nao fazem nada; assim, menos de 5%.
#
# Dois arquivos: aprendizado\testes.json (o que esta em teste e o que o dono desfez) e, na pasta do canal, tecnicas_do_canal.json (tudo
# o que os numeros disseram: some quando o canal e desligado, canal/guarda.py).
import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

from aprendizado import estudo, sinais_longo, tecnicas
from nucleo.comum import carregar_config, gravar_json, ler_json
from nucleo.registro import registrar

RESULTADOS = "tecnicas_do_canal.json"  # na pasta do canal
JUNTAS = 3
OLHADAS, APRENDE = (20, 40, 60), (40, 60)
CADA = 8  # Shorts de cada lado, no minimo
AJUDA, ATRAPALHA = 0.05, 0.20  # quanto o acaso pode explicar
DE_NOVO_DIAS = 182
SUSPENSA_DIAS = 30
FREIO, PIOR = 5, 0.25  # os 5 ultimos Shorts no quarto pior do canal
MINIMO_DO_CANAL = 20  # com menos Shorts, "o quarto pior" nao quer dizer nada
FORA = ("desfeita", "suspensa", "sem_resposta")
PELO_PAPEL = {
    "volta_ao_jogo": "conversa",
    "contexto_em_cartao": "contexto",
}  # o que a curva do video longo consegue julgar


def ligado(cfg: dict | None = None) -> bool:
    """Precisa das duas chaves e dos numeros do canal."""
    from canal import comparar

    cfg = cfg if cfg is not None else carregar_config()
    return bool(cfg.get("aprender_aplicar") and cfg.get("aprender_testar") and comparar.ligadas())


def _agora() -> datetime:
    return datetime.now(UTC)


def _iso(quando: datetime) -> str:
    return quando.isoformat(timespec="seconds")


# ------------------------------------------------------------------ o que esta guardado
def _arq_testes() -> Path:
    return estudo.pasta_dados() / "testes.json"


def _arq_resultados() -> Path:
    from canal import api

    return api.pasta_dados() / RESULTADOS


def _ler(arq: Path) -> dict:
    d = ler_json(arq, {})
    return {str(k): v for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}


def _para_gravar(arq: Path) -> dict:
    """Como _ler, mas uma falha de leitura da OSError: gravar por cima apagaria os testes."""
    return {k: v for k, v in estudo.ler_para_gravar(arq).items() if isinstance(v, dict)}


def _gravar(arq: Path, dados: dict):
    arq.parent.mkdir(parents=True, exist_ok=True)
    gravar_json(arq, dados)


def situacoes() -> dict:
    """{"short:tecnica": {"situacao": "em_teste"|"aprendida"|"desfeita"|"suspensa"|"sem_resposta", "em", "por": "canal"|"dono", ...}}.
    O dono manda; o prazo que ja passou nao conta mais (a tecnica volta a ser candidata)."""
    agora, out = _iso(_agora()), {}
    for fonte in (_arq_resultados(), _arq_testes()):
        for k, v in _ler(fonte).items():
            if not v.get("situacao") or v.get("ate") and v["ate"] <= agora:
                continue
            if v["situacao"] == "em_teste" and k in out:
                continue
            out[k] = v
    return out


def conhecidas(formato: str) -> list:
    """O que as referencias ensinaram e o que so o canal ainda sustenta: a aprovada continua valendo se as referencias mudarem.
    "so_teste" = esta em teste, mas as referencias nao falam mais dela (aparece na tela, com o Desfazer)."""
    lista = [x for x in estudo.conhecido().get(formato) or [] if isinstance(x, dict)]
    tem = {x.get("tecnica") for x in lista}
    for k, v in situacoes().items():
        f, _, t = k.partition(":")
        if (
            f == formato
            and t not in tem
            and t in tecnicas.TECNICAS
            and v["situacao"] in ("aprendida", "em_teste")
            and v.get("valor")
        ):
            lista.append({"tecnica": t, "formato": f, "valor": v["valor"], "videos": 0, "canais": 0, "peso": 1.0,
                          "so_teste": v["situacao"] == "em_teste"})  # fmt: skip
    return lista


def em_teste() -> dict:
    """{tecnica: {"desde", "valor", "olhado"}} dos Shorts."""
    return {
        k.split(":", 1)[1]: v
        for k, v in situacoes().items()
        if v["situacao"] == "em_teste" and k.startswith("short:") and k.split(":", 1)[1] in tecnicas.TECNICAS
    }


# ------------------------------------------------------------------ a fila e o sorteio
def abrir(cfg: dict) -> dict:
    """As tecnicas em teste agora, completando as vagas com as proximas da fila."""
    from aprendizado import aplicar

    if not ligado(cfg):
        return {}
    agora, testando = _iso(_agora()), em_teste()
    dele = aplicar._grupos_do_dono(tecnicas.SHORT)  # o ajuste do dono mexe na mesma coisa: os dois lados sairiam iguais
    saem = [t for t in testando if t not in aplicar.NO_SHORT or aplicar.NO_SHORT[t]["grupo"] in dele]
    testando = {t: v for t, v in testando.items() if t not in saem}
    grupos = {aplicar.NO_SHORT[t]["grupo"] for t in testando if t in aplicar.NO_SHORT}
    novos = {}
    s = situacoes()
    for t, valor in aplicar.candidatas(tecnicas.SHORT, cfg).items():
        g, chave = aplicar.NO_SHORT[t]["grupo"], f"short:{t}"
        if (s.get(chave) or {}).get("situacao") == "aprendida":
            grupos.add(g)
        elif t not in testando and g not in grupos and len(testando) + len(novos) < JUNTAS:
            novos[t] = {"situacao": "em_teste", "desde": agora, "valor": valor, "olhado": 0, "por": "canal"}
            grupos.add(g)
    if novos or saem:
        with estudo.gravando():
            dados = _para_gravar(_arq_testes())
            for t in saem:
                if (dados.get(f"short:{t}") or {}).get("situacao") == "em_teste":
                    del dados[f"short:{t}"]
            for t, v in novos.items():  # outro processo pode ter mexido nela agora mesmo: vale o que ele gravou
                novos[t] = dados.setdefault(f"short:{t}", v)
            _gravar(_arq_testes(), dados)
        novos = {t: v for t, v in novos.items() if v.get("situacao") == "em_teste"}
    return {t: v for t, v in {**testando, **novos}.items() if t in aplicar.NO_SHORT}


def sorteio(projeto: str, inicio: float, tecnica: str, desde: str) -> bool:
    """Com ou sem? Meio a meio, sem relacao entre as tecnicas, e sempre igual para o mesmo Short no mesmo teste."""
    texto = f"{projeto}|{round(float(inicio))}|{tecnica}|{desde}"
    return bool(hashlib.sha256(texto.encode("utf-8")).digest()[0] & 1)


# ------------------------------------------------------------------ a decisao
def decidir(shorts: list, tecnica: str, desde: str, olhado: int = 0, sorteios: int = 1000) -> dict | None:
    """O que os numeros dizem de uma tecnica, com os Shorts em ordem. None = ainda nao e hora de olhar (ou nada mudou).
    {"olhado", "situacao": "aprendida"|"desfeita"|"sem_resposta"|"", "acaso", "n", "antes": sem, "depois": com}."""
    from canal.aprender import comparar_grupos

    valem = [s for s in shorts if _sorteado_em(s) >= desde and tecnica in _sorteadas(s)]
    out = None
    for n in OLHADAS:
        if n <= olhado or len(valem) < n:
            continue
        com = [s for s in valem[:n] if tecnica in s["tecnicas"]["com"]]
        sem = [s for s in valem[:n] if tecnica in s["tecnicas"]["sem"]]
        out = {"olhado": n, "situacao": "", "n": n}
        if min(len(com), len(sem)) >= CADA:
            r = comparar_grupos(sem, com, sorteios)
            out.update(acaso=round(r["acaso"], 3), antes=r["antes"], depois=r["depois"])
            if r["lado"] > 0 and r["acaso"] <= AJUDA and n in APRENDE:
                return {**out, "situacao": "aprendida"}
            if r["lado"] < 0 and r["acaso"] <= ATRAPALHA:
                return {**out, "situacao": "desfeita"}
        if n == OLHADAS[-1]:
            return {**out, "situacao": "sem_resposta"}
    return out


def _sorteado_em(s: dict) -> str:
    """A nota do corte e dada minutos antes do sorteio: a hora que conta e a do sorteio."""
    return str((s.get("tecnicas") or {}).get("em") or s.get("escolhido_em") or "")


def _sorteadas(s: dict) -> set:
    t = s.get("tecnicas") or {}
    return {*(t.get("com") or []), *(t.get("sem") or [])} - {*(t.get("sempre") or [])}


def precisa_do_freio(shorts: list) -> bool:
    """Os 5 ultimos Shorts com 7 dias estao todos no quarto pior do canal, e algum deles usou uma tecnica?"""
    from canal.aprender import ULTIMOS, resultado

    recentes = shorts[-ULTIMOS:]
    if len(recentes) < MINIMO_DO_CANAL:
        return False
    from canal.aprender import postos

    p = postos(resultado(recentes))
    return all(x <= PIOR for x in p[-FREIO:]) and any((s.get("tecnicas") or {}).get("com") for s in recentes[-FREIO:])


def conferir(cfg: dict | None = None):
    """Depois de cada coleta dos numeros: decide o que ja da para decidir e puxa o freio se preciso. Nunca da erro."""
    try:
        cfg = cfg if cfg is not None else carregar_config()
        if ligado(cfg):
            from canal import aprender

            _conferir(aprender.shorts_com_numero())
            _os_longos()
            abrir(cfg)
    except Exception as e:  # noqa: BLE001 - os numeros do canal aparecem mesmo que o teste falhe
        registrar("aprendizado: não consegui conferir os testes", e)


def _conferir(shorts: list):
    """As contas demoram alguns segundos, sem trava. No fim, _guardar poe so o que mudou em cima do que esta no disco: se o dono desfez
    uma tecnica enquanto isso, vale o dele."""
    agora, testes, achados = _agora(), _para_gravar(_arq_testes()), _para_gravar(_arq_resultados())
    eram, frases = dict(testes), []
    freio = achados.get("_freio") or {}
    if precisa_do_freio(shorts) and str(freio.get("ultimo") or "") < shorts[-FREIO]["no_ar"]:
        saem = [f"short:{t}" for t in em_teste()]
        saem += [
            k
            for k, v in achados.items()
            if v.get("situacao") == "aprendida" and k.startswith("short:") and not v.get("firme")
        ]
        for k in saem:
            valor = (testes.get(k) or achados.get(k) or {}).get("valor")
            achados[k] = {"situacao": "suspensa", "em": _iso(agora), "ate": _iso(agora + timedelta(days=SUSPENSA_DIAS)),
                          "por": "canal", "valor": valor}  # fmt: skip
            testes.pop(k, None)
        achados["_freio"] = {"ultimo": shorts[-1]["no_ar"], "em": _iso(agora)}
        ficou = _guardar(eram, testes, achados)
        if saem := [k for k in saem if k in ficou]:
            _diario("Os 5 últimos Shorts com 7 dias ficaram entre os piores do canal. Parei os testes e voltei a editar do jeito de "
                    "antes: " + _nomes(saem) + ".", "problema")  # fmt: skip
        return
    for t, x in em_teste().items():
        k = f"short:{t}"
        d = decidir(shorts, t, x["desde"], int(x.get("olhado") or 0))
        if not d:
            continue
        if not d["situacao"]:
            testes[k] = {**x, "olhado": d["olhado"]}
            continue
        novo = {"situacao": d["situacao"], "em": _iso(agora), "por": "canal", "valor": x["valor"], "n": d["n"],
                "acaso": d.get("acaso")}  # fmt: skip
        if d["situacao"] != "aprendida":
            novo["ate"] = _iso(agora + timedelta(days=DE_NOVO_DIAS))
        achados[k] = novo
        testes.pop(k, None)
        frases.append((k, {"aprendida": f"Testei em {d['n']} Shorts e ajudou: {_nomes([k])}. Vou usar em todos.",
                 "desfeita": f"Testei em {d['n']} Shorts e parece atrapalhar: {_nomes([k])}. Parei de usar.",
                 "sem_resposta": f"Testei em {d['n']} Shorts e não deu para saber se ajuda: {_nomes([k])}. Fica o jeito mais simples, "
                                 "sem isso."}[d["situacao"]]))  # fmt: skip
    for k, v in achados.items():  # depois de 5 Shorts com ela em todos e sem freio, a tecnica vira o "conjunto bom"
        if v.get("situacao") == "aprendida" and k.startswith("short:") and not v.get("firme"):
            v["firme"] = sum(s.get("escolhido_em", "") > v["em"] for s in shorts) >= FREIO
    frases += _pelos_descartes(testes)
    ficou = _guardar(eram, testes, achados)
    for k, frase in frases:
        if k in ficou:
            _diario(frase, do_canal=not frase.startswith("Você"))


def _guardar(eram: dict, testes: dict, achados: dict) -> set:
    """Grava o que mudou. Devolve as tecnicas em que ninguem mexeu enquanto a conta rodava (as outras ficam como o dono deixou)."""
    with estudo.gravando():
        disco = _para_gravar(_arq_testes())
        mexidas = {k for k in {*eram, *disco} if eram.get(k) != disco.get(k)}
        for k in {*eram, *testes} - mexidas:
            if k in testes:
                disco[k] = testes[k]
            else:
                disco.pop(k, None)
        velhos = _para_gravar(_arq_resultados())
        novos = {k: v for k, v in achados.items() if k not in mexidas}
        _gravar(_arq_resultados(), {**velhos, **novos})
        _gravar(_arq_testes(), disco)
    return {*eram, *testes, *achados} - mexidas


def _pelos_descartes(testes: dict) -> list:
    """O dono descartar um Short pronto e um sinal fraco: so tira a tecnica se ela aparece em 5 descartes ou mais, e pelo menos 3 vezes
    mais que nos descartes sem ela."""
    from aprendizado import sinais

    frases = []
    for t, x in em_teste().items():
        com = sem = 0
        for s in sinais.ler():
            usou = s.get("tecnicas") if s.get("o_que") == "descartou" else None
            if isinstance(usou, dict) and str(usou.get("em") or "") >= x["desde"]:
                com, sem = com + (t in (usou.get("com") or {})), sem + (t in (usou.get("sem") or []))
        k = f"short:{t}"
        if k in testes and com >= FREIO and com >= 3 * sem:
            agora = _agora()
            testes[k] = {"situacao": "desfeita", "em": _iso(agora), "ate": _iso(agora + timedelta(days=DE_NOVO_DIAS)), "por": "dono",
                         "valor": x["valor"]}  # fmt: skip
            frases.append(
                (k, f"Você descartou {com} Shorts prontos com isto, e {sem} sem: {_nomes([k])}. Parei de usar.")
            )
    return frases


def _os_longos():
    """No video longo: o publico sai ou volta no tipo de trecho em que a tecnica mexe? So conta video que usou, e 5 no minimo."""
    from aprendizado import aplicar
    from canal import aprender, partes
    from nucleo.comum import PASTA_SHORTS

    usaram = {}
    for codigo, v in partes.projetos().items():
        if v["tipo"] != "short" and v.get("projeto"):
            for t in (aplicar.usado(PASTA_SHORTS / v["projeto"]).get("longo") or {}).get("com") or {}:
                usaram.setdefault(t, set()).add(codigo)
    achados, s, agora, mudou = _para_gravar(_arq_resultados()), situacoes(), _agora(), False
    for t in list(usaram):  # depois do prazo, so video novo julga de novo: os de antes ja disseram o que tinham a dizer
        usaram[t] -= set((achados.get(f"longo:{t}") or {}).get("julgados") or [])
    for t, papel in PELO_PAPEL.items():
        k = f"longo:{t}"
        if len(usaram.get(t) or ()) < aprender.VIDEOS_DO_TRECHO or (s.get(k) or {}).get("situacao"):
            continue
        linha = next((x for x in aprender.por_trecho("episodio", usaram[t])["linhas"] if x["papel"] == papel), None)
        if not linha or not linha["diz"]:
            continue
        valor = next((x["valor"] for x in estudo.conhecido().get(tecnicas.LONGO) or [] if x["tecnica"] == t), None)
        sai = linha["diz"] == "sai"
        achados[k] = {"situacao": "desfeita" if sai else "aprendida", "em": _iso(agora), "por": "canal", "valor": valor,
                      "n": len(usaram[t]), "julgados": sorted({*((achados.get(k) or {}).get("julgados") or []), *usaram[t]}), **({"ate": _iso(agora + timedelta(days=DE_NOVO_DIAS))} if sai else {})}  # fmt: skip
        mudou = True
        _diario(f"Nos {len(usaram[t])} episódios com isto, o público {'saiu' if sai else 'voltou'} mais nessas horas: {_nomes([k])}. "
                + ("Parei de usar." if sai else "Vou usar com mais força."))  # fmt: skip
    if mudou:
        _gravar(_arq_resultados(), achados)


def _nomes(chaves: list) -> str:
    return "; ".join(estudo.FRASES[k.split(":", 1)[1]] for k in chaves)


def _diario(texto: str, tipo: str = "decisao", do_canal: bool = True):
    """do_canal = a frase conta o que os numeros disseram: some junto com eles se o canal for desligado."""
    from automatico import diario

    diario.anotar(texto, tipo=tipo, do_canal=do_canal)


# ------------------------------------------------------------------ o dono
def desfazer(chave: str):
    """O dono clicou em Desfazer: o proximo video ja sai sem ela, e ela so volta se ele quiser."""
    formato, _, t = str(chave).partition(":")
    if formato not in (tecnicas.SHORT, tecnicas.LONGO) or t not in tecnicas.TECNICAS:
        raise ValueError("Não conheço essa técnica.")
    with estudo.gravando():
        dados = _para_gravar(_arq_testes())
        dados[chave] = {"situacao": "desfeita", "em": _iso(_agora()), "por": "dono"}
        _gravar(_arq_testes(), dados)
    _diario(f"Você desfez: {_nomes([chave])}. Os próximos vídeos saem sem isso.", do_canal=False)


def usar_de_novo(chave: str):
    with estudo.gravando():
        dados = _para_gravar(_arq_testes())
        if (dados.get(chave) or {}).get("por") != "dono":
            raise ValueError("Isso não foi desfeito por você.")
        del dados[chave]
        _gravar(_arq_testes(), dados)


ORDEM = ("em_teste", "aprendida", "candidata", "suspensa", "sem_resposta", "desfeita")


def para_a_tela(cfg: dict | None = None) -> dict:
    """Uma linha por tecnica: {"ligado", "testando", "linhas": [{"chave", "formato", "faz", "de_onde", "desde", "situacao", "n",
    "desfez", "pode"}], "do_dono": [...]}."""
    from aprendizado import aplicar, sinais

    cfg = cfg if cfg is not None else carregar_config()
    s, linhas = situacoes(), []
    for formato in (tecnicas.SHORT, tecnicas.LONGO):
        usando = aplicar.candidatas(formato, cfg)
        for x in conhecidas(formato):
            t = x.get("tecnica")
            if t not in estudo.FRASES:
                continue
            k = f"{formato}:{t}"
            sit, tem_lugar = s.get(k) or {}, t in aplicar.lugares(formato)
            nome = sit.get("situacao") or "candidata"
            por_que = ""
            if not tem_lugar:
                por_que = "O Studio ainda não tem onde usar isto."
            elif nome == "candidata" and aplicar.o_dono_mudou(t, formato, cfg):
                por_que = "Você já escolheu isto nas configurações: vale o seu."
            elif nome == "candidata" and t not in usando:
                por_que = "O Studio já faz assim, ou outra técnica mexe na mesma coisa."
            linhas.append({"chave": k, "formato": formato, "faz": estudo.FRASES[t], "videos": x.get("videos"), "canais": x.get("canais"),
                           "desde": sit.get("em") or sit.get("desde") or x.get("mudou_em"), "situacao": nome, "n": sit.get("n"),
                           "por": sit.get("por"), "por_que": por_que, "pode": tem_lugar and nome in ("em_teste", "aprendida", "candidata")})  # fmt: skip
    linhas.sort(key=lambda x: (x["formato"] != tecnicas.SHORT, ORDEM.index(x["situacao"])))
    dele = [{"chave": k, "faz": sinais.frase(k, v.get("valor")), "videos": v.get("videos"), "desde": v.get("em")}
            for k, v in sinais.do_dono().items() if not v.get("desfeito")]  # fmt: skip
    return {"ligado": aplicar.ligado(cfg), "testar": bool(cfg.get("aprender_testar")), "testando": ligado(cfg), "linhas": linhas,
            "do_dono": dele, "series": sinais_longo.para_a_tela()}  # fmt: skip
