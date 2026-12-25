# A LISTA FECHADA do que da para aprender com um video de referencia (1.31.0). Cada tecnica tem uma medida e a faixa em que o canal
# aceita trabalhar (docs/DIRETRIZES DO CANAL.md e os tetos do config.json): o aprendizado anda dentro dela e nunca passa.
# ocorrencias() tira as medidas de um video; conferir() so aceita o que o Claude viu se a medida concorda; valores() vira numero.
from bisect import bisect_left, bisect_right
from statistics import median

SHORT, LONGO = "short", "longo"
FOLGA = 1.5  # segundos entre a hora que o Claude disse e a da medida
MAX_MOMENTOS = 30  # por tecnica, em cada video

# codigo: (faixa no Short, faixa no longo, o que o Claude procura). None = nao vale para este formato.
TECNICAS = {
    "respiro_antes": ((0.3, 1.5), (0.3, 3.0), "uma pausa entre a preparação e a virada, antes da reação"),
    "respiro_depois": ((0.4, 2.0), (0.5, 3.0), "a reação continua na tela um pouco antes do corte seguinte"),
    "comeco_na_acao": ((0.0, 2.5), None, "o vídeo abre direto na ação ou na reação"),
    "fim_na_reacao": ((0.3, 2.0), None, "o vídeo acaba logo depois da última risada ou reação"),
    "ritmo_da_fala": ((0.6, 2.0), (2.5, 6.0), "as pausas da fala são cortadas"),
    "zoom_na_reacao": ((1.08, 1.35), (1.05, 1.25), "zoom de uma vez em cima da reação"),
    "zoom_lento_na_tensao": ((1.5, 4.0), (2.0, 6.0), "zoom devagar enquanto a tensão cresce"),
    "silencio_antes_do_susto": ((0.3, 1.2), (0.3, 2.0), "o som some um instante antes do susto"),
    "musica_some_na_piada": ((0.3, 1.5), (0.3, 2.0), "a música para em cima da piada"),
    "musica_pontual": (None, (0.10, 0.25), "música só em alguns momentos, e não o tempo todo"),
    "efeito_sonoro_na_virada": ((1.0, 3.0), None, "um efeito sonoro em cima do momento principal"),
    "texto_curto_na_tela": ((1.0, 3.0), None, "um texto curto na tela, que não é a legenda da fala"),
    "camera_cresce_na_reacao": ((0.8, 2.5), (1.0, 4.0), "a câmera da pessoa cresce na hora da reação"),
    "contexto_em_cartao": (None, (3.5, 10.0), "um cartão com texto explica o que foi pulado"),
    "tentativas_em_montagem": (None, (3.0, 8.0), "várias tentativas ou mortes seguidas viram uma montagem rápida"),
    "volta_ao_jogo": (None, (30.0, 120.0), "um papo fora do jogo, que acaba voltando para a ação"),
}
SO_MEDIDA = ("comeco_na_acao", "fim_na_reacao", "ritmo_da_fala")  # a conta basta: nao precisa do Claude
# o que so o Claude ve (ele diz onde comeca e acaba) e o que o codigo exige para acreditar
SO_O_OLHO = ("contexto_em_cartao", "tentativas_em_montagem", "volta_ao_jogo")
PRECISA_DOS_CORTES = ("respiro_depois", "tentativas_em_montagem")


def faixa(tecnica: str, formato: str):
    return TECNICAS[tecnica][0 if formato == SHORT else 1]


def do_formato(formato: str) -> list:
    return [t for t in TECNICAS if faixa(t, formato)]


def na_faixa(tecnica: str, formato: str, valor: float) -> float:
    a, b = faixa(tecnica, formato)
    return round(min(b, max(a, float(valor))), 3)


def _logo(lista: list, t: float, ate: float):
    """O primeiro da lista (em ordem) entre t e t + ate, ou None."""
    k = bisect_left(lista, t)
    return lista[k] if k < len(lista) and lista[k] <= t + ate else None


def ocorrencias(m: dict, formato: str) -> dict:
    """{tecnica: [(segundo, valor)]} do que as medidas mostram (medir_referencia.juntar)."""
    out, dura = {t: [] for t in do_formato(formato)}, m["duracao"]
    reacoes, cortes = m["reacoes"], m["cortes"]["editor"] if m["cortes"]["confiavel"] else []
    ditas = sorted(m.get("fins_da_fala") or [])
    faladas = sorted(zip(m.get("comecos_da_fala") or [], m.get("fins_da_fala") or []))
    inicios = [r["inicio"] for r in reacoes]

    def guardar(tecnica, t, valor):
        if tecnica in out:
            out[tecnica].append((round(t, 2), round(float(valor), 3)))

    for r in reacoes:
        a, b = r["inicio"], r["fim"]
        k = bisect_right(ditas, a) - 1
        fala = bisect_right(faladas, (a, float("inf"))) - 1
        falando = fala >= 0 and faladas[fala][1] > a  # a reacao comeca em cima de uma palavra: nao houve pausa
        if k >= 0 and not falando and 0.2 <= a - ditas[k] <= 4:
            guardar("respiro_antes", a, a - ditas[k])
        if (c := _logo(cortes, b - 0.2, 5)) is not None:
            guardar("respiro_depois", b, max(0.0, c - b))
        if r["tipo"] in ("susto", "grito"):
            for s in m["silencios"]:
                if a - 1.0 <= s["fim"] <= a + 0.5:
                    guardar("silencio_antes_do_susto", a, s["fim"] - s["inicio"])
        for x in m["musica"]:
            if a - 3 <= x["fim"] <= a + 1:
                guardar("musica_some_na_piada", a, max(0.0, a - x["fim"]))
    for z in m["zooms"]:
        if z["lento"]:
            guardar("zoom_lento_na_tensao", z["inicio"], z["fim"] - z["inicio"])
        elif _logo(inicios, z["inicio"] - 1.5, 2.5) is not None:
            guardar("zoom_na_reacao", z["inicio"], z["escala"])
    for c in m["camera_grande"]:
        if _logo(inicios, c["inicio"] - 1.5, 3) is not None:
            guardar("camera_cresce_na_reacao", c["inicio"], c["fim"] - c["inicio"])
    for x in m["textos"]:
        guardar("texto_curto_na_tela", x["inicio"], x["fim"] - x["inicio"])
    perto = [e for e in m["efeitos"] if _logo(inicios, e - 1.0, 2.0) is not None]
    for e in perto:
        guardar("efeito_sonoro_na_virada", e, len(perto))
    com_musica = sum(x["fim"] - x["inicio"] for x in m["musica"]) / dura if dura else 0
    if 0.02 <= com_musica <= 0.6:
        for x in m["musica"]:
            guardar("musica_pontual", x["inicio"], com_musica)
    if primeiro := [x[0] for x in (inicios, m["efeitos"], cortes) if x]:
        guardar("comeco_na_acao", min(primeiro), min(primeiro))
    if reacoes and 0 <= dura - max(r["fim"] for r in reacoes) <= 10:
        guardar("fim_na_reacao", dura, dura - max(r["fim"] for r in reacoes))
    if pausa := m.get("pausa_maior" if formato == SHORT else "pausa_longa"):
        guardar("ritmo_da_fala", 0.0, pausa)
    return {t: v for t, v in out.items() if v}


def conferir(resposta: list, m: dict, formato: str) -> dict:
    """{tecnica: [(segundo, valor)]} do que fica: o que a medida mostra E o Claude confirmou na mesma hora. O numero e sempre o da
    medida, nunca o que o Claude escreveu. resposta = [{"tecnica", "momentos": [[inicio, fim]]}], ja validada."""
    medido, dura = ocorrencias(m, formato), m["duracao"]
    visto = {}
    for x in resposta:
        if x["tecnica"] in TECNICAS and faixa(x["tecnica"], formato):
            visto.setdefault(x["tecnica"], []).extend((float(a), float(b)) for a, b in x["momentos"])
    out = {t: medido[t] for t in SO_MEDIDA if t in medido}
    for t, momentos in visto.items():
        momentos = [(a, b) for a, b in momentos if 0 <= a <= b <= dura + 1]
        if t in SO_O_OLHO:
            if v := _do_olho(t, momentos, m):
                out[t] = v
        elif t in medido and t not in SO_MEDIDA:
            certos = [(s, v) for s, v in medido[t] if any(a - FOLGA <= s <= b + FOLGA for a, b in momentos)]
            if certos:
                out[t] = certos[:MAX_MOMENTOS]  # so depois de cruzar: num video longo, os do fim tambem contam
    return out


def _do_olho(t: str, momentos: list, m: dict) -> list:
    minutos = m["duracao"] / 60
    if t == "contexto_em_cartao":  # tem que haver mesmo um texto na tela ali
        certos = [
            a for a, b in momentos if any(x["inicio"] <= b + FOLGA and x["fim"] >= a - FOLGA for x in m["textos"])
        ]
        return [(a, minutos / len(certos)) for a in certos]
    if t == "tentativas_em_montagem":  # uma montagem tem cortes do editor dentro dela
        if not m["cortes"]["confiavel"]:
            return []
        dentro = [(a, 1 + sum(a <= c <= b for c in m["cortes"]["editor"])) for a, b in momentos]
        return [(a, n) for a, n in dentro if n >= 3]
    # o papo tem que estar calmo no meio (sem reacao) e a acao voltar logo depois dele
    acao = sorted([r["inicio"] for r in m["reacoes"]] + (m["cortes"]["editor"] if m["cortes"]["confiavel"] else []))
    reagiu = sorted(r["inicio"] for r in m["reacoes"])
    fora = [(a, b - a) for a, b in momentos
            if b - a >= 10 and _logo(reagiu, a + 3, max(0.0, b - a - 6)) is None and _logo(acao, b - 3, 15) is not None]  # fmt: skip
    return [max(fora, key=lambda x: x[1])] if fora else []


def valores(certos: dict) -> dict:
    """{tecnica: numero} deste video: a mediana das vezes em que ela apareceu."""
    return {t: round(median(v for _, v in lista), 3) for t, lista in certos.items()}
