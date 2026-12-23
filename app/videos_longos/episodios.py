# Separador de episodios: uma live grande pode virar VARIOS episodios.
# A live e editada uma vez so (os cortes do editor / Auto-Edit / Claude valem para a live inteira); a divisao em
# episodios e so uma lista de intervalos da live original, no campo "episodios" do edicao.json:
#   "episodios": [{"id", "inicio", "fim", "titulo", "descricao", "tags", "capitulos": [{"tempo", "titulo"}],
#                  "motivo", "origem": "claude|sinais|manual", "aprovado", ("titulo_en", "descricao_en")}]
# Tempos sempre no tempo da LIVE ORIGINAL (como os trechos). Os intervalos cobrem a live inteira, sem buraco nem
# sobreposicao (normalizar() conserta sozinho). Sem o campo (ou com um episodio so) = um episodio, como sempre foi.
# Cada episodio = os trechos que ficam dentro do intervalo dele (pedido_edicao.montar_plano(..., intervalo=)).
# Nada aqui renderiza: quem gera e o editar_episodio.py (--episodio K).
import secrets
from bisect import bisect_left, bisect_right
from fractions import Fraction
from pathlib import Path

from nucleo.comum import ler_tempo

EPISODIO_MIN = 1.0  # duas divisas a menos disso (s) viram uma so
ORIGENS = ("claude", "sinais", "manual")
GRUDAR_CORTE = 30.0  # divisa a ate 30 s de um corte vai para dentro dele (a emenda some no corte que ja existe)
GRUDAR_PAUSA = 3.0  # senao, vai para a pausa entre palavras mais perto (ate 3 s)


# ================================================================== formato
def novo_id(existentes) -> str:
    """Id curto (4 letras/numeros) que ainda nao existe na lista."""
    while True:
        novo = secrets.token_hex(2)
        if novo not in existentes:
            return novo


def _num(valor, padrao=None):
    try:
        return ler_tempo(valor)
    except (TypeError, ValueError):
        return padrao


def _capitulos(brutos, inicio: float, fim: float) -> list:
    """Capitulos do episodio (tempo da live original), so os que caem dentro dele, em ordem."""
    out = []
    for c in brutos or []:
        if not isinstance(c, dict):
            continue
        t = _num(c.get("tempo", c.get("inicio")))
        titulo = str(c.get("titulo", "")).strip()
        if t is None or not titulo or not (inicio - 0.5 <= t < fim):
            continue
        item = {"tempo": round(max(t, inicio), 3), "titulo": titulo}
        if str(c.get("titulo_en") or "").strip():
            item["titulo_en"] = str(c["titulo_en"]).strip()
        out.append(item)
    return sorted(out, key=lambda c: c["tempo"])


def _limpo(ep: dict, inicio: float, fim: float, ids: set) -> dict:
    """Um episodio com todos os campos, do jeito certo."""
    eid = str(ep.get("id") or "").strip()
    if not eid or eid in ids:
        eid = novo_id(ids)
    ids.add(eid)
    tags = ep.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",")]
    origem = ep.get("origem") if ep.get("origem") in ORIGENS else "manual"
    limpo = {"id": eid, "inicio": round(inicio, 3), "fim": round(fim, 3), "titulo": str(ep.get("titulo") or "").strip(),
            "descricao": str(ep.get("descricao") or "").strip(), "tags": [str(t) for t in tags if str(t).strip()],
            "capitulos": _capitulos(ep.get("capitulos"), inicio, fim), "motivo": str(ep.get("motivo") or "").strip(),
            "origem": origem, "aprovado": bool(ep.get("aprovado"))}  # fmt: skip
    for campo in ("titulo_en", "descricao_en"):  # ingles (se o canal usa): so quando o episodio tem o dele
        if str(ep.get(campo) or "").strip():
            limpo[campo] = str(ep[campo]).strip()
    return limpo


def normalizar(brutos, duracao: float) -> list:
    """Confere e conserta a lista: em ordem, o primeiro comeca em 0, cada um termina onde o proximo comeca, o ultimo
    termina no fim da live; divisas grudadas (< 1 s) viram uma so. Item sem 'inicio' valido e descartado.
    Devolve [] se nao tiver nenhum episodio valido (= a live inteira e um episodio)."""
    if not isinstance(brutos, list):
        return []
    itens = []
    for ep in brutos:
        if not isinstance(ep, dict):
            continue
        ini = _num(ep.get("inicio"))
        if ini is None:
            continue
        ini = max(0.0, ini)
        if duracao and ini >= duracao - EPISODIO_MIN:
            continue
        itens.append((ini, ep))
    if not itens:
        return []
    itens.sort(key=lambda x: x[0])
    juntos = [itens[0]]
    for ini, ep in itens[1:]:
        if ini - juntos[-1][0] < EPISODIO_MIN:
            continue  # divisa repetida: fica o primeiro
        juntos.append((ini, ep))
    ultimo_fim = _num(juntos[-1][1].get("fim"), 0.0) or 0.0
    fim_live = float(duracao) if duracao else max(ultimo_fim, juntos[-1][0] + EPISODIO_MIN)
    inicios = [0.0] + [ini for ini, _ in juntos[1:]]
    fins = inicios[1:] + [fim_live]
    ids = set()
    return [_limpo(ep, a, b, ids) for (_, ep), a, b in zip(juntos, inicios, fins)]


def da_edicao(dados: dict, duracao: float) -> list:
    """Os episodios do edicao.json, sempre pelo menos um (a live inteira, sem titulo proprio)."""
    lista = normalizar((dados or {}).get("episodios"), duracao)
    return lista or normalizar([{"inicio": 0.0, "id": "ep1", "origem": "manual"}], duracao)


def varios(dados: dict, duracao: float = 0.0) -> bool:
    """A live foi separada em mais de um episodio?"""
    return len(normalizar((dados or {}).get("episodios"), duracao)) > 1


def intervalos(dados: dict, duracao: float) -> list:
    """[(inicio, fim)] de cada episodio, no tempo da live original."""
    return [(ep["inicio"], ep["fim"]) for ep in da_edicao(dados, duracao)]


# ================================================================== mexer na divisao
def _copia(lista: list, duracao: float) -> list:
    """Copia ja normalizada (capitulos com "tempo" em segundos), para as contas abaixo nao quebrarem com uma lista
    lida direto do edicao.json."""
    fim = duracao or max((_num(ep.get("fim"), 0.0) or 0.0 for ep in lista or [] if isinstance(ep, dict)), default=0)
    normal = normalizar(lista, fim) if lista else []
    return [dict(ep) for ep in (normal or normalizar([{"inicio": 0.0}], duracao))]


def dividir(lista: list, k: int, tempo: float, duracao: float = 0.0) -> list:
    """Divide o episodio k (0 = o primeiro) em dois no instante 'tempo'. O de antes fica com o titulo, a descricao e
    as tags; o novo comeca sem (origem manual); os capitulos vao para quem contem o tempo deles. Os dois deixam de
    estar aprovados (o conteudo mudou). Lista vazia = a live inteira e o episodio 0."""
    nova = _copia(lista, duracao)
    if not 0 <= k < len(nova):
        raise ValueError("Esse episódio não existe.")
    ep = nova[k]
    if not ep["inicio"] + EPISODIO_MIN <= tempo <= ep["fim"] - EPISODIO_MIN:
        raise ValueError("O ponto para dividir precisa estar dentro do episódio (longe das pontas).")
    caps = ep.get("capitulos") or []
    antes = {**ep, "fim": tempo, "aprovado": False, "capitulos": [c for c in caps if ler_tempo(c["tempo"]) < tempo]}
    depois = {"id": novo_id({e["id"] for e in nova}), "inicio": tempo, "fim": ep["fim"], "origem": "manual",
              "capitulos": [c for c in caps if ler_tempo(c["tempo"]) >= tempo]}  # fmt: skip
    nova[k : k + 1] = [antes, depois]
    return normalizar(nova, duracao or nova[-1]["fim"])


def juntar(lista: list, k: int, duracao: float = 0.0) -> list:
    """Junta o episodio k com o proximo: fica um so, com os textos do k (o que estiver vazio vem do proximo) e os
    capitulos dos dois."""
    nova = _copia(lista, duracao)
    if not 0 <= k < len(nova) - 1:
        raise ValueError("Não tem episódio depois deste para juntar.")
    a, b = nova[k], nova[k + 1]
    junto = {**a, "fim": b["fim"], "aprovado": False, "capitulos": (a.get("capitulos") or []) + (b.get("capitulos")
                                                                                                    or [])}  # fmt: skip
    for campo in ("titulo", "descricao", "tags", "motivo"):
        if not junto.get(campo):
            junto[campo] = b.get(campo)
    nova[k : k + 2] = [junto]
    return normalizar(nova, duracao or nova[-1]["fim"])


def mover_divisa(lista: list, k: int, tempo: float, duracao: float = 0.0) -> list:
    """Move a divisa entre o episodio k e o k+1 para 'tempo' (cada um fica com pelo menos EPISODIO_MIN). Os capitulos
    que trocaram de lado vao junto. Os dois deixam de estar aprovados."""
    nova = _copia(lista, duracao)
    if not 0 <= k < len(nova) - 1:
        raise ValueError("Essa divisa não existe.")
    a, b = nova[k], nova[k + 1]
    tempo = min(max(float(tempo), a["inicio"] + EPISODIO_MIN), b["fim"] - EPISODIO_MIN)
    caps = (a.get("capitulos") or []) + (b.get("capitulos") or [])
    nova[k] = {**a, "fim": tempo, "aprovado": False, "capitulos": [c for c in caps if ler_tempo(c["tempo"]) < tempo]}
    nova[k + 1] = {**b, "inicio": tempo, "aprovado": False,
                   "capitulos": [c for c in caps if ler_tempo(c["tempo"]) >= tempo]}  # fmt: skip
    return normalizar(nova, duracao or nova[-1]["fim"])


# ================================================================== onde dividir (grudar)
def cortes_do_plano(plano: dict) -> list:
    """[(a, b)] em segundos do que SAI da live pelo plano (os buracos entre os trechos que ficam), em ordem."""
    fps = plano["fps"]
    out, pos = [], 0
    for q, n in sorted(plano["trechos"]):
        if q > pos:
            out.append((float(pos / fps), float(q / fps)))
        pos = max(pos, q + n)
    dur = float(plano.get("dur_original") or 0)
    if dur and dur - float(pos / fps) > 0.05:
        out.append((float(pos / fps), dur))
    return out


def grudar(tempo: float, sai: list, palavras=(), janela_corte: float = GRUDAR_CORTE,
           janela_pausa: float = GRUDAR_PAUSA) -> float:  # fmt: skip
    """Leva a divisa para um lugar bom: dentro de um corte que ja sai (a emenda fica invisivel; vai para o meio
    dele) ou, sem corte perto, para a pausa entre palavras mais proxima. sai = [(a, b)] em ordem; palavras = [(i, f)]
    em ordem. Bissecao: nada de percorrer a live inteira."""
    from videos_longos.pedido_edicao import ponto_silencio

    tempo = float(tempo)
    if sai:
        inicios = [a for a, _ in sai]
        k = bisect_right(inicios, tempo) - 1
        if k >= 0 and sai[k][0] <= tempo <= sai[k][1]:
            return tempo  # ja esta dentro de um corte
        perto = [c for c in (sai[k] if k >= 0 else None, sai[k + 1] if k + 1 < len(sai) else None) if c]
        perto = [c for c in perto if min(abs(tempo - c[0]), abs(tempo - c[1])) <= janela_corte]
        if perto:
            a, b = min(perto, key=lambda c: min(abs(tempo - c[0]), abs(tempo - c[1])))
            return round((a + b) / 2, 3)
    if palavras:
        inicios = [i for i, _ in palavras]
        lo = max(0, bisect_left(inicios, tempo - janela_pausa - 60) - 1)
        hi = bisect_right(inicios, tempo + janela_pausa + 60)
        lp, fim_ant = [], None  # so as pausas de verdade entre as palavras deste pedaco da live
        for i, f in palavras[lo:hi]:
            if fim_ant is not None and i > fim_ant:
                lp.append((fim_ant, i))
            fim_ant = f if fim_ant is None else max(fim_ant, f)
        return round(ponto_silencio(tempo, lp, janela_pausa), 3)
    return round(tempo, 3)


# ================================================================== duracao e textos de cada episodio
def tempo_final(plano: dict):
    """Funcao t (live original) -> tempo no video editado, por bissecao nos trechos do plano (sem laco quadratico).
    Conta o que a costura pos no meio (cartoes e recapitulacao): "acumulado" e onde o trecho k comeca no video."""
    fps = plano["fps"]
    vel, inseridos = plano.get("velocidades") or {}, plano.get("inseridos") or {}
    trechos = plano["trechos"]
    inicios = [q for q, _ in trechos]
    acumulado = [Fraction(inseridos.get(0, 0))]
    for k, (_, n) in enumerate(trechos):
        acumulado.append(acumulado[-1] + Fraction(n) / Fraction(vel.get(k, 1)).limit_denominator(100)
                         + inseridos.get(k + 1, 0))  # fmt: skip

    def final(t: float) -> float:
        q = int(round(Fraction(t).limit_denominator(100000) * fps))
        k = bisect_right(inicios, q) - 1
        if k < 0:
            return 0.0
        a, n = trechos[k]
        dentro = Fraction(min(n, q - a)) / Fraction(vel.get(k, 1)).limit_denominator(100)
        antes_do_cartao = inseridos.get(k, 0) if q == a else 0  # o instante do corte mostra o cartao
        return float((acumulado[k] + dentro - antes_do_cartao) / fps)

    return final


def mapa_do_video(plano: dict) -> list:
    """Cada trecho do episodio pronto: [onde comeca no video, quanto dura nele, onde comeca na live, velocidade], em
    segundos. Vai no episodio.json: depois de publicado, diz o que estava passando em cada ponto do grafico de retencao,
    mesmo que a edicao do projeto mude (canal/retencao.py). O que a costura pos no meio fica nos buracos entre eles."""
    fps, vel, inseridos = plano["fps"], plano.get("velocidades") or {}, plano.get("inseridos") or {}
    out, quadro = [], Fraction(0)
    for k, (q, n) in enumerate(plano["trechos"]):
        v = Fraction(vel.get(k, 1)).limit_denominator(100)
        quadro += inseridos.get(k, 0)
        out.append([round(float(quadro / fps), 3), round(float(n / v / fps), 3), round(float(q / fps), 3), float(v)])
        quadro += n / v
    return out


def duracoes_finais(plano: dict, lista: list) -> list:
    """Duracao de cada episodio depois dos cortes (sem o outro), pelo plano da live INTEIRA."""
    final = tempo_final(plano)
    return [round(max(0.0, final(ep["fim"]) - final(ep["inicio"])), 3) for ep in lista]


def capitulos_do_episodio(dados: dict, ep: dict) -> list:
    """Capitulos do episodio no formato de dentro do programa ({"inicio", "titulo"}): os dele, se tiver; senao os da
    live que caem dentro do intervalo dele."""
    proprios = ep.get("capitulos") or []
    if proprios:
        return [{**{k: v for k, v in c.items() if k != "tempo"}, "inicio": c["tempo"]} for c in proprios]
    out = []
    for c in dados.get("capitulos") or []:
        t = _num(c.get("inicio", c.get("tempo")))
        if t is not None and ep["inicio"] - 0.5 <= t < ep["fim"]:
            out.append(c)
    return out


def dados_do_episodio(dados: dict, lista: list, k: int) -> dict:
    """O edicao.json 'visto' pelo episodio k (0 = o primeiro): titulo, descricao, tags e capitulos dele. O que o
    episodio nao tiver vem da live (o titulo ganha "(parte N)" quando ha mais de um episodio)."""
    ep = lista[k]
    d = dict(dados)
    titulo = ep.get("titulo") or ""
    if not titulo and dados.get("titulo"):
        titulo = str(dados["titulo"]).strip() + (f" (parte {k + 1})" if len(lista) > 1 else "")
    d["titulo"] = titulo
    for campo in ("descricao", "tags"):
        if ep.get(campo):
            d[campo] = ep[campo]
    if len(lista) > 1 and ep.get("titulo"):
        d.pop("opcoes_titulo", None)  # as opcoes eram da live inteira
    if len(lista) > 1:  # a promessa era a do titulo da live inteira
        d.pop("promessa", None)
        d["episodio_id"] = ep["id"]  # as escolhas da recapitulacao sao de cada episodio (costura.py)
        d["episodio_n"] = k + 1  # 1 = o que comeca com a live (so ele tem a introducao e o "depende do anterior" dela)
    if len(lista) > 1:  # o ingles da live inteira nao serve para um pedaco dela: so o do proprio episodio
        for campo in ("titulo_en", "descricao_en"):
            d[campo] = str(ep.get(campo) or "")
    d["capitulos"] = capitulos_do_episodio(dados, ep)
    return d


# ================================================================== pastas
def pasta_saida(pasta_projeto: Path, k: int, total: int) -> Path:
    """Onde o episodio k (1 = o primeiro) e gravado: episodio\\ (um so, como sempre) ou episodio\\epK\\."""
    base = Path(pasta_projeto) / "episodio"
    return base if total <= 1 else base / f"ep{k}"


def pasta_temp(pasta_projeto: Path, k: int, total: int) -> Path:
    """Temporarios (para continuar de onde parou) do episodio k: episodio\\_temp\\episodio ou episodio\\_temp\\epK."""
    raiz = Path(pasta_projeto) / "episodio" / "_temp"
    return raiz / ("episodio" if total <= 1 else f"ep{k}")


# ================================================================== avisos
def duracao_minima(cfg: dict | None) -> float:
    """Episodio mais curto que isso (s, depois dos cortes) ganha aviso ("episodios_duracao_min_min" no config.json,
    padrao 10 min). E so aviso: quem decide e o contexto."""
    try:
        return max(0.0, float((cfg or {}).get("episodios_duracao_min_min", 10) or 0)) * 60
    except (TypeError, ValueError):
        return 600.0


def curtos(duracoes: list, minimo: float) -> list:
    """Posicoes (0 = o primeiro) dos episodios mais curtos que 'minimo' segundos. Com um episodio so, nenhum."""
    if len(duracoes) <= 1 or minimo <= 0:
        return []
    return [k for k, d in enumerate(duracoes) if d < minimo]


def avisos(lista: list, duracoes: list, cfg: dict | None) -> list:
    """Frases de aviso da divisao (episodio curto demais -> sugestao de juntar com o vizinho)."""
    from nucleo.comum import tempo_txt

    minimo = duracao_minima(cfg)
    out = []
    for k in curtos(duracoes, minimo):
        vizinho = "o próximo" if k + 1 < len(lista) else "o anterior"
        out.append(f"O episódio {k + 1} ficou com só {tempo_txt(duracoes[k])} (menos de {int(minimo // 60)} min): "
                   f"que tal juntar com {vizinho}?")  # fmt: skip
    return out


# ================================================================== o que ja foi gerado
GERADO, GERAR_DE_NOVO, FALTA = "gerado", "gerar_de_novo", "falta"


def _mp4s(pasta: Path) -> list:
    return [f for f in pasta.glob("*.mp4") if not f.name.startswith("_")] if pasta.is_dir() else []


def situacao_gerados(pasta_projeto: Path, lista: list) -> list:
    """Para cada episodio: GERADO (o .mp4 existe e foi feito com esta divisao), GERAR_DE_NOVO (existe, mas a divisa
    mudou depois) ou FALTA. Com um episodio so, vale o episodio\\ de sempre. Le so os episodio.json (pequenos)."""
    from nucleo.comum import ler_json

    total = max(1, len(lista))
    out = []
    for k, ep in enumerate(lista or [{}], 1):
        pasta = pasta_saida(pasta_projeto, k, total)
        if not _mp4s(pasta):
            out.append(FALTA)
            continue
        if total <= 1:
            out.append(GERADO)
            continue
        info = ler_json(pasta / "episodio.json", {}) or {}
        igual = (str(info.get("id")) == str(ep.get("id")) and abs(float(info.get("inicio", -1)) - ep["inicio"]) < 0.01
                 and abs(float(info.get("fim", -1)) - ep["fim"]) < 0.01)  # fmt: skip
        out.append(GERADO if igual else GERAR_DE_NOVO)
    return out
