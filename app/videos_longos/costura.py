# COSTURA DO EPISODIO (1.23.0, Fase 4): o que liga os pedacos do video longo, para ele contar uma historia em vez de
# parecer picotado. So contas: sem ffmpeg e sem Claude. Recebe o plano (pedido_edicao.montar_plano, ja so com o episodio
# pedido) e devolve o mesmo plano com:
#   emendas    {k: {"tipo", "seg"}} da juncao entre o trecho k-1 e o k: "l" (o som do trecho de antes continua por cima do
#              comeco do proximo), "j" (o som do proximo entra antes da imagem), "escuro" (fim de capitulo) ou "recap".
#              Sem entrada = como sempre foi (corte seco no corte pequeno, fade curto no grande)
#   cartoes    {k: {"texto", "seg", "quadros", "tempo"}}: "20 minutos procurando a chave depois..."
#   recap      {"antes_de": k, "clipes", "quadros"}: "No episodio anterior", logo depois da introducao
#   efeitos    [{"a", "b", "fx", "som"}] das grandes reacoes, no tempo da live (com dois sinais de acordo)
#   contadores [{"a", "b", "texto"}]: "tentativa no 5" na montagem das tentativas repetidas
#   inseridos  {k: quadros} a mais antes do trecho k: os capitulos e a duracao final contam com eles
#   musica     [{"inicio", "fim", "clima", "motivo"}] no tempo do video final: na recapitulacao, na montagem e, nos melhores
#              momentos, na abertura e em cada cartao
#   avisos     frases para o dono (introducao comprida, promessa que demora, episodio que depende do anterior...)
# Versao "Melhores momentos" ou "Resumao" (1.27.0): so ficam pedacos soltos da live, entao eles saem EDITADOS: cartao em cada
# pulo grande, zoom nas reacoes que o Studio ouviu e nas que o Claude marcou, e musica por baixo de cada comeco. Antes essas
# versoes saiam quase sem nada. "episodio_melhores_editado": false volta ao jeito antigo.
# Quem corta e desenha e o editar_episodio.py com o pecas_episodio.py. As escolhas do dono ficam no edicao.json, em
# "costura": {"cartoes": [{"tempo", "texto", "ativo"}], "efeitos_fora": [tempos], "anterior": "nome do projeto",
#   "recapitulacao": {id do episodio ("" = a live inteira): true ou false}}. Sem escolha = o Studio decide.
import re
from bisect import bisect_left, bisect_right
from fractions import Fraction
from pathlib import Path

from nucleo.comum import carregar_config, ler_json, ler_tempo, tempo_txt

JL_MIN = 0.2  # menos que isso nao se ouve: fica como sempre foi
FOLGA_PALAVRA = 0.1  # o som que atravessa para antes da proxima palavra (os tempos da transcricao tem folga)
ESCURO = 0.3  # some em 0,3 s e aparece em 0,3 s: 0,6 s ao todo (fim de capitulo)
PERTO_DO_CAPITULO = 3.0
CARTAO_MIN, CARTAO_MAX = 1.6, 3.0
LUGAR_MIN = 45.0  # mudou de lugar no jogo: cartao so se sairam pelo menos estes segundos
DO_DONO = 3.0  # a escolha do dono vale para a emenda a ate isso do tempo que ele viu
ADIANTA_MAX = 1.0  # reacao colada no corte: o efeito comeca antes dela para caber, no maximo isto (mais que isso, sem efeito)
CAMERA_SEG = 3.0
CONTADOR_SEG = 2.5
MONTAGEM_MUSICA = 8.0  # montagem mais curta que isso fica sem musica
MM_CARTAO_CADA = 45.0  # melhores momentos: no minimo isto entre dois cartoes
MM_EFEITO_CADA = 20.0  # melhores momentos: no minimo isto entre dois efeitos
MM_FORCA_MIN = 0.3  # reacao mais fraca que isso pode ser engano do ouvido do Studio
MM_ZOOM_FORCA = 2.0  # o zoom leve do catalogo (8%) quase nao se ve num momento forte: aqui ele vale o dobro
MM_MUSICA_SEG = 16.0  # quanto a musica toca na abertura e depois de cada cartao
MM_DO_SOM = {"risada": "risada", "grito": "zoom", "susto": "zoom", "comemoracao": "zoom"}  # reacao ouvida -> efeito
INTRO_MAX = 45.0
RECAP_MAX = 30.0
RESTO_MIN = 3.0  # entre a recapitulacao e o proximo corte: menos que isso de jogo e so um pisco, e ela vai para depois dele
FINAL_SEG = 8.0  # com outro, o fim do episodio e um pedaco so dele (pequeno: trocar o outro nao refaz 5 minutos)
AVISO_INTRO = "A introdução saiu do episódio. No canal, o vídeo longo mantém a introdução."
RE_NUMERO = re.compile(r"(?:#|\bep(?:is[oó]dio)?\.?\s*|\bparte\s*)(\d{1,3})\b", re.IGNORECASE)
RE_SALTO = re.compile(r"^(\d+\s+(?:minutos?|horas?)|\d+h\d{2})\s*", re.IGNORECASE)


def config(cfg: dict | None = None) -> dict:
    """Os numeros da costura, com os limites de seguranca. Tudo se ajusta no config.json ("episodio_...")."""
    cfg = cfg if cfg is not None else carregar_config()

    def num(chave, padrao, a, b):
        try:
            return max(a, min(b, float(cfg.get(chave, padrao))))
        except (TypeError, ValueError):
            return float(padrao)

    return {
        "ligada": bool(cfg.get("episodio_costura", True)),
        "cartoes": bool(cfg.get("episodio_cartoes", True)),
        "salto": num("episodio_cartao_salto_s", 120, 30, 3600),
        "cada": num("episodio_cartao_cada_min", 3.5, 0, 60) * 60,
        "jl": num("episodio_jl_cut", 0.4, 0, 0.5),
        "efeitos": bool(cfg.get("episodio_efeitos", True)),
        "camera": num("mm_teto_camera_min", 3, 0, 60) * 60,
        "recap": bool(cfg.get("episodio_recapitulacao", True)),
        "promessa": num("episodio_promessa_s", 30, 5, 600),
        "musica": bool(cfg.get("episodio_musica", True)),
        "melhores_editado": bool(cfg.get("episodio_melhores_editado", True)),
    }


# --------------------------------------------------------------------------- as escolhas do dono


def escolhas_do_dono(dados: dict) -> dict:
    return dados["costura"] if isinstance(dados.get("costura"), dict) else {}


def escolha_da_recapitulacao(dados: dict) -> tuple:
    """(quer: True, False ou None = o Studio decide, o projeto anterior que o dono escolheu ou ""). dados = o edicao.json
    visto por um episodio (episodios.dados_do_episodio poe o "episodio_id" quando a live foi separada em varios)."""
    e = escolhas_do_dono(dados)
    quer = e.get("recapitulacao")
    if isinstance(quer, dict):
        quer = quer.get(str(dados.get("episodio_id") or ""))
    return (quer if isinstance(quer, bool) else None), str(e.get("anterior") or "").strip()


def com_recapitulacao(dados: dict, quer: bool | None) -> dict:
    """O edicao.json com a escolha deste episodio (None = volta para o Studio decidir)."""
    e = escolhas_do_dono(dados)
    antes = e.get("recapitulacao")
    todas = dict(antes) if isinstance(antes, dict) else {"": antes} if isinstance(antes, bool) else {}
    qual = str(dados.get("episodio_id") or "")
    todas.pop(qual, None)
    if quer is not None:
        todas[qual] = bool(quer)
    return {**dados, "costura": {**e, "recapitulacao": todas}}


# --------------------------------------------------------------------------- o que a costura precisa saber


def numero_na_serie(projeto: dict, titulo: str = "", nome: str = "") -> int | None:
    """O numero do episodio na serie: o que foi publicado, o "#4" do titulo ou o "ep 4" do nome do projeto."""
    serie = projeto.get("serie") if isinstance(projeto.get("serie"), dict) else {}
    if serie.get("episodio"):
        return int(serie["episodio"])
    for texto in (titulo, nome):
        achado = RE_NUMERO.search(str(texto or ""))
        if achado:
            return int(achado.group(1))
    return None


def material(pasta: Path, video: Path, dados: dict, cfg: dict | None = None, recap: dict | None = None,
             outro: float = 0.0) -> dict:  # fmt: skip
    """Le do projeto tudo o que a costura usa (nada e calculado de novo: so o que a analise ja guardou). outro = segundos da
    transicao para o outro do canal (0 = o episodio sai sem outro)."""
    from aprendizado import aplicar
    from autoedit import eventos, marcador, papeis
    from autoedit.base import areas_do_projeto
    from autoedit.decidir_serie import cartoes_do_farm
    from videos_longos.imagem_melhores import palavras_com_texto

    pasta, cfg = Path(pasta), aplicar.por_cima(cfg if cfg is not None else carregar_config(), dados)
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    marcas = [float(m["tempo"]) for m in dados.get("marcadores") or [] if m.get("tipo") == "short"]
    try:
        marcas += [float(m["t"]) for m in marcador.obter(video, pasta, avisar=lambda *a: None)]
    except Exception as e:  # noqa: BLE001 - marca com problema nao pode parar o episodio
        print(f"[AVISO] não consegui ler as suas marcas ({e}).")
    achados = eventos.guardados(pasta) or {}
    return {"dados": dados, "cfg": cfg, "leitura": {**papeis.ler(pasta), "farms": cartoes_do_farm(dados), "molde": _molde(pasta)}, "palavras": palavras_com_texto(pasta),
            "eventos": achados.get("eventos") or [], "marcadores": sorted(marcas), "recap": recap, "outro": outro,
            "camera": areas_do_projeto(pasta, cfg)[0],
            "numero": numero_na_serie(projeto, dados.get("titulo"), pasta.name)}  # fmt: skip


# --------------------------------------------------------------------------- juncoes


def _molde(pasta: Path) -> str:
    """Como o dono escreve o cartao do farm nesta serie ("" = o de sempre)."""
    from aprendizado import sinais_longo
    from videos_longos.categorias import pedido_do_episodio

    d = pedido_do_episodio(pasta)
    return (sinais_longo.da_serie(d["serie"], d["categoria"]).get("cartao") or {}).get("molde") or "" if d else ""


def juncoes(plano: dict) -> list:
    """Cada lugar em que algo saiu: [{"k", "a", "b", "tirado", "antes", "depois", "seca"}] (tempos da live). a = fim do
    trecho k-1; b = comeco do trecho k; antes / depois = a duracao dos dois."""
    fps, vel = plano["fps"], plano.get("velocidades") or {}
    secas, trechos, out = plano.get("secas") or set(), plano["trechos"], []
    for k in range(1, len(trechos)):
        (qa, na), (qb, nb) = trechos[k - 1], trechos[k]
        a, b = float((qa + na) / fps), float(qb / fps)
        if b - a > 0.05:
            out.append({"k": k, "a": a, "b": b, "tirado": b - a, "antes": float(na / fps), "depois": float(nb / fps),
                        "seca": k in secas, "acelerado": k in vel or k - 1 in vel})  # fmt: skip
    return out


class Falas:
    """Quanto tempo sem palavra existe depois (ou antes) de um instante da live."""

    def __init__(self, palavras):
        ws = sorted((float(w[0]), float(w[1])) for w in palavras)
        self.inicios, self.fins, maior = [w[0] for w in ws], [], 0.0
        for _, f in ws:  # o maior fim ate aqui: palavras sobrepostas (duas pessoas) nao enganam
            maior = max(maior, f)
            self.fins.append(maior)

    def depois(self, t: float) -> float:
        k = bisect_left(self.inicios, t - 0.05)
        return self.inicios[k] - t if k < len(self.inicios) else 1e9

    def antes(self, t: float) -> float:
        k = bisect_left(self.inicios, t - 1e-6) - 1
        return t - self.fins[k] if k >= 0 else t

    def ate_a_primeira(self, t: float) -> float:
        """Quanto falta de t ate a primeira palavra que ainda toca depois dele (0 = t cai dentro de uma)."""
        k = bisect_right(self.fins, t + 0.02)
        return max(0.0, self.inicios[k] - t) if k < len(self.inicios) else 1e9

    def desde_a_ultima(self, t: float) -> float:
        """Quanto passou desde o fim da ultima palavra que tocou antes de t (0 = t cai dentro de uma)."""
        k = bisect_left(self.inicios, t - 0.02) - 1
        return max(0.0, t - self.fins[k]) if k >= 0 else 1e9


def _bloco_em(blocos: list, inicios: list, t: float) -> dict | None:
    """O bloco da leitura do Claude que cobre o instante t (ou o ultimo que acabou antes dele)."""
    k = bisect_right(inicios, t) - 1
    return blocos[k] if k >= 0 else None


def _lugar(bloco: dict | None) -> str:
    return " ".join(str((bloco or {}).get("lugar") or "").split())


def _mudou_de_lugar(antes: dict | None, depois: dict | None) -> bool:
    a, b = _lugar(antes).casefold(), _lugar(depois).casefold()
    return bool(a and b and a != b)


# --------------------------------------------------------------------------- cartoes


def tempo_falado(segundos: float) -> str:
    """1130 -> "19 minutos"; 4800 -> "1h20"; 7200 -> "2 horas"."""
    minutos = max(1, int(round(segundos / 60)))
    if minutos < 60:
        return f"{minutos} minuto" + ("s" if minutos > 1 else "")
    h, m = divmod(minutos, 60)
    return f"{h}h{m:02d}" if m else f"{h} hora" + ("s" if h > 1 else "")


def destaque(texto: str) -> tuple:
    """("20 minutos", "procurando a chave depois..."): o tempo do salto sai na cor de destaque do canal."""
    achado = RE_SALTO.match(texto)
    return (achado.group(1), texto[achado.end() :]) if achado else ("", texto)


def segundos_do_cartao(texto: str) -> float:
    """Tempo de ler, sem segurar o video."""
    return round(max(CARTAO_MIN, min(CARTAO_MAX, 0.9 + 0.045 * len(texto))), 2)


def texto_do_cartao(j: dict, leitura: dict, salto: float) -> str:
    """O que escrever na emenda j, ou "" se ela nao precisa de cartao."""
    blocos = leitura.get("blocos") or []
    inicios = [b["inicio"] for b in blocos]
    if j["tirado"] >= salto:
        fazendo = {}
        for f in leitura.get("farms") or []:  # o trabalho repetido que virou um pulo (autoedit/decidir_serie.py)
            quanto = min(j["b"], f["fim"]) - max(j["a"], f["inicio"])
            if quanto >= 0.5 * j["tirado"]:
                molde = leitura.get("molde") or "{tempo} {o_que} depois..."  # o jeito que o dono escreve nesta serie
                return molde.replace("{tempo}", tempo_falado(j["tirado"])).replace("{o_que}", f["cartao"])
        k = max(0, bisect_right(inicios, j["a"]) - 1)
        while k < len(blocos) and blocos[k]["inicio"] < j["b"]:
            b = blocos[k]
            quanto = min(j["b"], b["fim"]) - max(j["a"], b["inicio"])
            if quanto > 0 and b.get("cartao"):
                fazendo[b["cartao"]] = fazendo.get(b["cartao"], 0.0) + quanto
            k += 1
        o_que = max(fazendo, key=fazendo.get) if fazendo else ""
        if o_que and fazendo[o_que] >= 0.5 * j["tirado"]:
            return f"{tempo_falado(j['tirado'])} {o_que} depois..."
        return f"{tempo_falado(j['tirado'])} depois..."
    antes, depois = _bloco_em(blocos, inicios, j["a"] - 0.5), _bloco_em(blocos, inicios, j["b"] + 0.5)
    if j["tirado"] >= LUGAR_MIN and _mudou_de_lugar(antes, depois):
        lugar = _lugar(depois)
        return lugar[:1].upper() + lugar[1:]
    return ""


def mesmo_corte(escolha: dict, a: float, b: float) -> bool:
    """A escolha do dono foi feita para o corte [a, b)? Vale se mais da metade do maior dos dois e a mesma parte da live."""
    try:
        de, ate = float(escolha["de"]), float(escolha["tempo"])
    except (KeyError, TypeError, ValueError):
        return False  # escolha sem o comeco do corte: so vale perto do tempo dela
    return min(b, ate) - max(a, de) > 0.5 * max(b - a, ate - de, 0.0)


def _cartoes_do_dono(emendas: list, minhas: list) -> dict:
    """{k: a escolha do dono para a emenda k}: cada escolha vale so para a emenda mais perto dela (a ate DO_DONO segundos) ou,
    se a ponta do corte andou, para a do mesmo corte."""
    tempos, out = [j["b"] for j in emendas], {}
    for c in minhas:
        t = float(c.get("tempo", -1e9))
        i = bisect_left(tempos, t)
        perto = min((x for x in (i - 1, i) if 0 <= x < len(tempos)), key=lambda x: abs(tempos[x] - t), default=None)
        if perto is None or abs(tempos[perto] - t) > DO_DONO:
            # o mesmo corte com o fim em outro lugar: e a emenda antes ou a depois do tempo guardado
            perto = next((x for x in (i - 1, i) if 0 <= x < len(emendas)
                          and mesmo_corte(c, emendas[x]["a"], emendas[x]["b"])), None)  # fmt: skip
        if perto is None:
            continue
        k, longe = emendas[perto]["k"], abs(tempos[perto] - t)
        if k not in out or longe < out[k][0]:
            out[k] = (longe, c)
    return {k: c for k, (_, c) in out.items()}


def escolher_cartoes(plano: dict, leitura: dict, escolhas: dict, conf: dict) -> list:
    """Todos os lugares que podem ter um cartao, em ordem: [{"k", "tempo", "de", "tirado", "texto", "ativo", "origem",
    "motivo"}]. Sem escolha do dono: os maiores saltos primeiro, com pelo menos "cada" segundos entre dois cartoes, e nenhum
    colado na recapitulacao (o que o dono escreveu ali entra depois dela)."""
    from videos_longos.episodios import tempo_final

    final, emendas, lista, usados = tempo_final(plano), juncoes(plano), [], []
    minhas = _cartoes_do_dono(emendas, [c for c in escolhas.get("cartoes") or [] if isinstance(c, dict)])
    na_recap = (plano.get("recap") or {}).get("antes_de")
    for j in emendas:
        meu, texto = minhas.get(j["k"]), texto_do_cartao(j, leitura, conf["salto"])
        if not texto and not (meu and meu.get("ativo", True) and str(meu.get("texto") or "").strip()):
            continue
        item = {"k": j["k"], "tempo": round(j["b"], 3), "de": round(j["a"], 3), "tirado": round(j["tirado"], 1),
                "no_video": round(final(j["b"]), 1), "texto": texto, "ativo": False, "origem": "auto",
                "motivo": ""}  # fmt: skip
        if meu:
            item.update(origem="voce", ativo=meu.get("ativo", True) is not False)
            item["texto"] = " ".join(str(meu.get("texto") or texto).split())
            if item["ativo"]:
                usados.append(item["no_video"])
        lista.append(item)
    if conf["cartoes"]:
        for item in sorted((x for x in lista if x["origem"] == "auto"), key=lambda x: -x["tirado"]):
            if item["k"] == na_recap:
                item["motivo"] = "a recapitulação entra aqui"
                continue
            if any(abs(item["no_video"] - u) < conf["cada"] for u in usados):
                item["motivo"] = "muito perto de outro cartão"
                continue
            item["ativo"] = True
            usados.append(item["no_video"])
    return lista


# --------------------------------------------------------------------------- som que atravessa a emenda


def _emendas(plano: dict, leitura: dict, falas: Falas, capitulos: list, conf: dict, cartoes: dict) -> dict:
    """O jeito de cada emenda grande: escurecer no fim de capitulo; senao J ou L (o que couber sem ouvir uma palavra que
    saiu). Corte pequeno continua seco, e onde nao cabe nada fica o fade curto de sempre."""
    blocos, out = leitura.get("blocos") or [], {}
    inicios = [b["inicio"] for b in blocos]
    for j in juncoes(plano):
        if j["seca"] or j["acelerado"]:
            continue
        sobra = min(conf["jl"], falas.depois(j["a"]) - FOLGA_PALAVRA)
        entra = min(conf["jl"], falas.antes(j["b"]) - FOLGA_PALAVRA, j["b"])
        if j["k"] in cartoes:  # o som de antes some e o de depois aparece por baixo do cartao
            meio = cartoes[j["k"]]["seg"] / 2
            out[j["k"]] = {"tipo": "cartao", "sobra": _ou_zero(min(sobra, meio)), "entra": _ou_zero(min(entra, meio))}
            continue
        k = bisect_left(capitulos, j["a"] - PERTO_DO_CAPITULO)
        if k < len(capitulos) and capitulos[k] <= j["b"] + PERTO_DO_CAPITULO and min(j["antes"], j["depois"]) > 2:
            out[j["k"]] = {"tipo": "escuro", "seg": ESCURO}
            continue
        sobra, entra = min(sobra, j["depois"] / 3), min(entra, j["antes"] / 3)
        novo_lugar = _mudou_de_lugar(_bloco_em(blocos, inicios, j["a"] - 0.5), _bloco_em(blocos, inicios, j["b"] + 0.5))
        if entra >= JL_MIN and (novo_lugar or entra > sobra):
            out[j["k"]] = {"tipo": "j", "seg": round(entra, 3)}
        elif sobra >= JL_MIN:
            out[j["k"]] = {"tipo": "l", "seg": round(sobra, 3)}
    return out


def _ou_zero(seg: float) -> float:
    return round(seg, 3) if seg >= JL_MIN else 0.0


# --------------------------------------------------------------------------- recapitulacao


def _abrir_lugar(plano: dict, t: float, palavras: list) -> tuple:
    """Onde a recapitulacao entra: (plano, k do trecho que vem depois dela). O trecho que passa de t e dividido na pausa
    da fala; o plano continua com os mesmos quadros."""
    from autoedit import bordas

    fps, trechos = plano["fps"], plano["trechos"]
    t = bordas.fim(t, bordas.Pausas([w[:2] for w in palavras]))
    q = int(round(Fraction(t).limit_denominator(100000) * fps))
    k = bisect_right([a for a, _ in trechos], q) - 1
    if k < 0:
        return plano, 0
    a, n = trechos[k]
    if q >= a + n - RESTO_MIN * fps or k in (plano.get("velocidades") or {}):  # a introducao acaba junto com o trecho
        return plano, k + 1
    if q <= a + fps:
        return plano, k
    novos = [*trechos[:k], (a, q - a), (q, a + n - q), *trechos[k + 1 :]]
    return {**plano, "trechos": novos, "secas": {x + (x > k) for x in plano.get("secas") or set()},
            "velocidades": {x + (x > k): v for x, v in (plano.get("velocidades") or {}).items()}}, k + 1  # fmt: skip


def introducao_de(dados: dict, leitura: dict) -> dict | None:
    return dados.get("introducao") or leitura.get("introducao") or None


def introducao_ficou(plano: dict, dados: dict, leitura: dict) -> bool | None:
    """A introducao continua neste episodio? None = a live nao tem introducao marcada, ou ela e de outro episodio."""
    from autoedit import papeis

    intro, fps = introducao_de(dados, leitura), plano["fps"]
    if not intro or not plano["trechos"]:
        return None
    a, b = float(intro["inicio"]), float(intro["fim"])
    de, ate = plano.get("intervalo") or (0.0, 1e9)
    if b <= a or not de <= (a + b) / 2 < ate:
        return None
    dentro = sum(max(0.0, min(b, float((q + n) / fps)) - max(a, float(q / fps))) for q, n in plano["trechos"])
    return dentro >= papeis.INTRO_FICOU * (b - a)


def lugar_da_recapitulacao(plano: dict, dados: dict, leitura: dict, palavras: list) -> tuple | None:
    """(plano, k do trecho que vem depois dela): logo depois da introducao. None = a introducao nao ficou no episodio, ou nao
    sobrou jogo depois dela. Na abertura a recapitulacao viraria um trailer, e video longo do canal nao tem trailer."""
    if not introducao_ficou(plano, dados, leitura):
        return None
    plano, k = _abrir_lugar(plano, float(introducao_de(dados, leitura)["fim"]), palavras)
    return (plano, k) if 0 < k < len(plano["trechos"]) else None


def _recapitulacao(plano: dict, m: dict, conf: dict) -> tuple:
    """(plano, recap ou None). Sem lugar depois da introducao, so se o dono pedir (e ai ela abre o video)."""
    clipes, pediu = (m.get("recap") or {}).get("clipes") or [], escolha_da_recapitulacao(m["dados"])[0]
    if not clipes or pediu is False or not (conf["recap"] or pediu):
        return plano, None
    lugar = lugar_da_recapitulacao(plano, m["dados"], m["leitura"], m["palavras"])
    if not lugar and not pediu:
        return plano, None
    plano, k = lugar or (plano, 0)
    usados, total = [], 0.0
    for c in clipes:
        dur = float(c["b"]) - float(c["a"])
        if total + dur > RECAP_MAX + 0.5:
            break
        usados.append({**c, "quadros": max(1, int(round(Fraction(dur).limit_denominator(100000) * plano["fps"])))})
        total += dur
    if not usados:
        return plano, None
    return plano, {"antes_de": k, "clipes": usados, "quadros": sum(c["quadros"] for c in usados)}


# --------------------------------------------------------------------------- efeitos e contador


def _trecho_de(plano: dict, inicios: list, t: float) -> tuple | None:
    """(inicio, fim, k) do trecho que tem o instante t da live, sem aceleracao; None se t foi cortado."""
    k = bisect_right(inicios, t) - 1
    if k < 0 or k in (plano.get("velocidades") or {}):
        return None
    q, n = plano["trechos"][k]
    a, b = float(q / plano["fps"]), float((q + n) / plano["fps"])
    return (a, b, k) if t < b else None


def _catalogo_dos_melhores(cat: dict) -> dict:
    """Nos melhores momentos basta um sinal (a frase dita ali ou o som), e cada tipo pode voltar na metade do tempo."""
    efeitos = {t: {**e, "a_cada_min": float(e.get("a_cada_min") or 0) / 2} for t, e in cat["efeitos"].items()}
    return {**cat, "geral": {**cat["geral"], "sinais_minimos": 1}, "efeitos": efeitos}


def _do_som(plano: dict, m: dict, cat: dict, inicios: list, final, ocupados: list) -> list:
    """Melhores momentos: um efeito em cada reacao que o Studio ouviu, das mais fortes para as mais fracas, longe uma da
    outra e longe dos efeitos que o Claude ja marcou (ocupados = os tempos deles no video)."""
    out, usados = [], sorted(ocupados)
    fortes = [e for e in m["eventos"] if e.get("tipo") in MM_DO_SOM and float(e.get("forca") or 0) >= MM_FORCA_MIN]
    for e in sorted(fortes, key=lambda e: (-float(e["forca"]), e["inicio"])):
        t, tipo = float(e["inicio"]), MM_DO_SOM[e["tipo"]]
        if not cat["efeitos"][tipo].get("ligado", True) or not _trecho_de(plano, inicios, t):
            continue
        no_video = final(t)
        i = bisect_left(usados, no_video)
        if any(abs(u - no_video) < MM_EFEITO_CADA for u in usados[max(0, i - 1) : i + 1]):
            continue
        usados.insert(i, no_video)
        out.append({"tipo": tipo, "tempo": t, "tempo_video": no_video, "ouvido": e["tipo"]})
    return out


def _efeitos(plano: dict, m: dict, conf: dict, escolhas: dict, cheia: bool = False) -> list:
    """As grandes reacoes: o Claude marcou (com a frase) E o som confirma, ou o dono marcou. Reacao no rosto com camera
    pequena: a camera cresce por 3 s (1 a cada 3 min); as outras: o efeito do catalogo. cheia = melhores momentos: mais
    efeitos (_do_som). O que o dono desligou vai para plano["efeitos_desligados"], para a tela poder ligar de novo."""
    from autoedit.eventos import REACOES, na_janela
    from nucleo import efeitos_video
    from videos_longos.episodios import tempo_final

    if not conf["efeitos"]:
        return []
    fora = [float(t) for t in escolhas.get("efeitos_fora") or []]
    pedidos, final = [], tempo_final(plano)
    inicios = [float(q / plano["fps"]) for q, _ in plano["trechos"]]
    for e in m["leitura"].get("efeitos") or []:
        if _trecho_de(plano, inicios, e["tempo"]) and (cheia or not any(abs(e["tempo"] - t) <= DO_DONO for t in fora)):
            pedidos.append({**e, "tempo_video": final(e["tempo"])})
    cat = efeitos_video.catalogo()
    if cheia:
        cat = _catalogo_dos_melhores(cat)
    aceitos, _ = efeitos_video.aprovar(
        pedidos, {"eventos": m["eventos"], "palavras": m["palavras"], "marcadores": m["marcadores"]}, cat
    )
    if cheia:  # a escolha do dono sai no fim: desligar um efeito nao pode fazer outro aparecer no lugar
        aceitos += _do_som(plano, m, cat, inicios, final, [e["tempo_video"] for e in aceitos])
        aceitos.sort(key=lambda e: e["tempo_video"])
        desligados = [e for e in aceitos if any(abs(e["tempo"] - t) <= DO_DONO for t in fora)]
        plano["efeitos_desligados"] = [{c: e.get(c, "") for c in ("tempo", "tipo", "prova", "ouvido")} for e in desligados]
        aceitos = [e for e in aceitos if e not in desligados]
    from shorts import biblioteca

    sons = {round(s["tempo"], 3): s for s in efeitos_video.sons_dos_efeitos(
        aceitos, m["palavras"], cat, duracao_som=biblioteca.duracao_do_efeito)}  # fmt: skip
    camera, ultima, out = m.get("camera"), -1e9, []
    pequena = camera and float(camera[2]) * float(camera[3]) <= efeitos_video.CAMERA_GRANDE
    for e in aceitos:
        t, (a, b, k) = e["tempo"], _trecho_de(plano, inicios, e["tempo"])
        if k in (plano.get("velocidades") or {}):  # em trecho acelerado o efeito nao funciona
            continue
        forte = any(x.get("forca", 0) >= 0.7 for x in na_janela(m["eventos"], t - 1.5, t + 2.5, REACOES))
        no_rosto = cat["efeitos"][e["tipo"]].get("foco") == "rosto"
        if no_rosto and forte and pequena and e["tempo_video"] - ultima >= conf["camera"] / (2 if cheia else 1) and b - a >= CAMERA_SEG + 0.5:
            ultima = e["tempo_video"]
            fx = {"tipo": "camera", "a": 0.0, "b": CAMERA_SEG, "area": [round(float(v), 4) for v in camera]}
        else:
            fx = efeitos_video.montar(e["tipo"], 0.0, cat, None, camera, None, forte,
                                      MM_ZOOM_FORCA if cheia and e["tipo"] == "zoom" else 1.0)  # fmt: skip
        if not fx or b - a < fx["b"] + 0.2:
            continue
        ini = max(a, min(t - 0.2, b - fx["b"]))
        if t - 0.2 - ini > ADIANTA_MAX:
            continue
        som = sons.get(round(t, 3))
        out.append({"a": round(ini, 3), "b": round(ini + fx["b"], 3), "fx": fx, "tipo": e["tipo"], "tempo": t,
                    "prova": e.get("prova", ""), "ouvido": e.get("ouvido", ""),
                    "som": {**som, "tempo": t} if som else None})  # fmt: skip
    return out


def contadores(plano: dict, leitura: dict) -> list:
    """O contador das tentativas, so quando a montagem aconteceu mesmo (duas ou mais das do meio foram encurtadas)."""
    from autoedit.classificar_fala import TENTATIVAS_MIN

    fps, trechos, out = plano["fps"], plano["trechos"], []
    pedacos = [(float(q / fps), float((q + n) / fps)) for q, n in trechos]
    fins = [b for _, b in pedacos]

    def ficou(a, b):
        k, partes = bisect_right(fins, a), []
        while k < len(pedacos) and pedacos[k][0] < b:
            partes.append((max(a, pedacos[k][0]), min(b, pedacos[k][1])))
            k += 1
        return [(x, y) for x, y in partes if y - x >= 0.4]

    for grupo, t in enumerate(leitura.get("tentativas") or []):
        vezes = t["vezes"]
        curtas = sum(1 for a, b in vezes[1:-1] if sum(y - x for x, y in ficou(a, b)) < 0.5 * (b - a))
        if len(vezes) < TENTATIVAS_MIN or curtas < 2:
            continue
        for k, (a, b) in enumerate(vezes[1:], 2):
            partes = ficou(a, b)
            if partes:
                x, y = partes[0]
                out.append({"a": round(x, 3), "b": round(min(y, x + CONTADOR_SEG), 3), "texto": f"tentativa nº {k}",
                            "grupo": grupo})  # fmt: skip
    return out


# --------------------------------------------------------------------------- o fim, quando tem outro


def fim_normal(plano: dict) -> dict:
    """O ultimo trecho em velocidade normal: e nele que o outro entra (a transicao nao funciona em trecho acelerado)."""
    velocidades, ultimo = plano.get("velocidades") or {}, len(plano["trechos"]) - 1
    if ultimo not in velocidades:
        return plano
    n = plano["trechos"][ultimo][1]
    mais = n - n / float(velocidades[ultimo])
    return {**plano, "velocidades": {k: v for k, v in velocidades.items() if k != ultimo},
            "dur_final": plano["dur_final"] + mais / float(plano["fps"])}  # fmt: skip


def _antes_do_outro(plano: dict, transicao: float) -> dict:
    """O pedaco em que o outro entra nao leva efeito nem texto. O que acaba antes da transicao fica (pecas_episodio poe o
    pedaco do outro depois dele); o que cairia em cima dela sai do plano, para a tela nao prometer o que nao vai sair."""
    if not transicao:
        return plano
    q, n = plano["trechos"][-1]
    inicio, fim = float(q / plano["fps"]), float((q + n) / plano["fps"])
    ate = fim - max(1.0, 2 * transicao)
    efeitos = [e for e in plano["efeitos"] if e["a"] < inicio or e["b"] <= ate]
    tentativas = []
    for c in plano["contadores"]:
        no_fim = c["a"] >= inicio and c["b"] > ate
        if not no_fim or ate - c["a"] >= 1.0:  # encurtado para menos de 1 s, ninguem le
            tentativas.append({**c, "b": round(ate, 3)} if no_fim else c)
    emendas, ultima = plano["emendas"], len(plano["trechos"]) - 1
    vazio = not any(x["a"] >= inicio for x in efeitos + tentativas)
    if vazio and fim - inicio < FINAL_SEG + 1 and (emendas.get(ultima) or {}).get("tipo") == "l":
        emendas = {k: e for k, e in emendas.items() if k != ultima}  # o pedaco do outro nao mistura o som da cena de antes
    return {**plano, "efeitos": efeitos, "contadores": tentativas, "emendas": emendas}


# --------------------------------------------------------------------------- avisos do comeco e da serie


def _frase(texto: str) -> str:
    """O texto do Claude com ponto no fim (ele vai no meio de um aviso)."""
    texto = str(texto or "").strip()
    return texto if not texto or texto[-1] in ".!?…" else texto + "."


def avisos_do_comeco(plano: dict, m: dict, conf: dict, recap) -> list:
    """Os primeiros 30 s cumprem o titulo? O episodio 1 funciona sozinho? O que depende do anterior tem recapitulacao?"""
    from videos_longos.pedido_edicao import original_para_editado

    dados, leitura, out = m["dados"], m["leitura"], []
    a0, fim = float(plano["trechos"][0][0] / plano["fps"]), float(sum(plano["trechos"][-1]) / plano["fps"])

    def no_video(t):
        if t in (None, ""):
            return None
        t = float(ler_tempo(t))
        return original_para_editado(t, plano) if a0 - 1 <= t <= fim else None

    intro, ficou = introducao_de(dados, leitura), introducao_ficou(plano, dados, leitura)
    if ficou is False:
        out.append(AVISO_INTRO)
    elif ficou and a0 <= float(intro["fim"]) <= fim:
        dura = no_video(intro["fim"]) - (no_video(intro["inicio"]) or 0.0)
        if dura > INTRO_MAX:
            out.append(f"A introdução ficou com {dura:.0f} segundos. Até {INTRO_MAX:.0f} prende mais: quem chega quer ver "
                       "o jogo.")  # fmt: skip
    promessa, objetivo = no_video(dados.get("promessa")), no_video(leitura.get("objetivo_em"))
    cedo = [t for t in (promessa, objetivo) if t is not None]
    if promessa is not None and min(cedo) > conf["promessa"]:
        out.append(f"O que o título promete só começa a aparecer aos {tempo_txt(promessa)} do episódio, e nos primeiros "
                   f"{conf['promessa']:.0f} segundos ninguém fala disso. Deixe o objetivo logo no começo ou escolha outro "
                   "título.")  # fmt: skip
    if (dados.get("episodio_n") or 1) > 1:  # do segundo em diante da mesma live: o anterior e outro (recapitulacao.depende)
        return out
    depende = _frase(leitura.get("depende_do_anterior"))
    if m.get("numero") == 1:
        if depende:
            out.append(
                f"Este é o episódio 1 e precisa funcionar para quem nunca viu o canal, mas depende disto: {depende}"
            )
        if objetivo is None or objetivo > 60:
            out.append("Este é o episódio 1 e o objetivo não é dito no primeiro minuto: quem chega agora não sabe do que se "
                       "trata.")  # fmt: skip
    elif depende and not recap:
        out.append(f"Quem não viu o episódio anterior precisa saber disto: {depende} O vídeo está sem recapitulação.")
    return out


# --------------------------------------------------------------------------- tudo junto


def _musica(plano: dict, conf: dict) -> list:
    """Onde a musica toca (tempo do video final): na recapitulacao, na montagem das tentativas e, nos melhores momentos, na
    abertura e em cada cartao (por baixo da fala)."""
    from videos_longos.pedido_edicao import original_para_editado

    if not conf["musica"]:
        return []
    out, fps = [], plano["fps"]
    if plano["recap"]:
        k = plano["recap"]["antes_de"]
        antes = sum(n / Fraction(plano["velocidades"].get(i, 1)).limit_denominator(100) + plano["inseridos"].get(i, 0)
                    for i, (_, n) in enumerate(plano["trechos"][:k]))  # fmt: skip
        out.append({"inicio": float(antes / fps), "fim": float((antes + plano["recap"]["quadros"]) / fps),
                    "clima": "calmo", "motivo": "recapitulacao"})  # fmt: skip
    grupos = {}
    for c in plano["contadores"]:
        grupos.setdefault(c["grupo"], []).append(c["a"])
    for tempos in grupos.values():
        a, b = original_para_editado(tempos[0], plano), original_para_editado(tempos[-1], plano)
        if b - a >= MONTAGEM_MUSICA:
            out.append({"inicio": a, "fim": b, "clima": "engracado", "motivo": "montagem"})
    if plano.get("cheia"):
        comecos = [0.0] + [c["no_video"] for c in plano["lugares_de_cartao"] if c["ativo"]]
        ate = float(plano["dur_final"]) - FINAL_SEG  # o fim e do outro
        for k, a in enumerate(comecos):
            b = min([a + MM_MUSICA_SEG, ate, *(c - 1.0 for c in comecos[k + 1 : k + 2])])
            if b - a >= MONTAGEM_MUSICA:
                out.append({"inicio": a, "fim": b, "clima": "calmo", "motivo": "abertura" if not k else "cartao"})
    return sorted(out, key=lambda x: x["inicio"])


def _acertar_as_horas(plano: dict):
    """"no_video" de cada lugar de cartao contando a recapitulacao e os cartoes de antes (na escolha eles ainda nao existiam)."""
    from videos_longos.episodios import tempo_final

    final, fps, recap = tempo_final(plano), plano["fps"], plano["recap"] or {}
    for c in plano["lugares_de_cartao"]:
        depois_da_recap = float(recap["quadros"] / fps) if recap.get("antes_de") == c["k"] else 0.0
        c["no_video"] = round(final(c["tempo"]) + depois_da_recap, 1)


def costurar(plano: dict, m: dict) -> dict:
    """O plano com tudo o que liga os pedacos. m = material(). Costura desligada: o plano como estava."""
    from autoedit.trechos import VERSOES_SEM_PROTEGIDOS

    conf, dados, leitura = config(m["cfg"]), m["dados"], m["leitura"]
    if not conf["ligada"] or not plano["trechos"]:
        return plano
    escolhas = escolhas_do_dono(dados)
    so_momentos = (
        dados.get("versao_edicao") in VERSOES_SEM_PROTEGIDOS
    )  # melhores momentos: sem recapitulacao nem os avisos do comeco (nada ali e uma historia em ordem)
    cheia = so_momentos and conf["melhores_editado"]
    if cheia:
        conf = {**conf, "cada": min(conf["cada"], MM_CARTAO_CADA)}
    base, falas = plano["trechos"], Falas(m["palavras"])
    recap = None
    if not so_momentos:
        plano, recap = _recapitulacao(plano, m, conf)
    plano = {**plano, "trechos_base": base, "secas": set(plano.get("secas") or set()),
             "velocidades": dict(plano.get("velocidades") or {}), "recap": recap, "cheia": cheia}  # fmt: skip
    lista = [] if so_momentos and not cheia else escolher_cartoes(plano, leitura, escolhas, conf)
    cartoes = {}
    for c in lista:
        if c["ativo"]:
            seg = segundos_do_cartao(c["texto"])
            cartoes[c["k"]] = {"texto": c["texto"], "seg": seg, "tempo": c["tempo"],
                               "quadros": max(1, int(round(Fraction(seg).limit_denominator(1000) * plano["fps"])))}  # fmt: skip
    plano["secas"] -= set(cartoes)
    capitulos = sorted(
        float(ler_tempo(c["inicio"])) for c in dados.get("capitulos") or [] if c.get("inicio") is not None
    )
    plano["cartoes"], plano["lugares_de_cartao"] = cartoes, lista
    plano["emendas"] = _emendas(plano, leitura, falas, capitulos[1:], conf, cartoes)
    if recap and 0 < recap["antes_de"] < len(plano["trechos"]):
        plano["emendas"][recap["antes_de"]] = {"tipo": "recap"}
        plano["secas"].discard(recap["antes_de"])
    plano["efeitos"] = _efeitos(plano, m, conf, escolhas, cheia)
    plano["contadores"] = [] if so_momentos else contadores(plano, leitura)
    plano = _antes_do_outro(plano, float(m.get("outro") or 0))
    plano["inseridos"] = {k: c["quadros"] for k, c in cartoes.items()}
    if recap:
        plano["inseridos"][recap["antes_de"]] = plano["inseridos"].get(recap["antes_de"], 0) + recap["quadros"]
    _acertar_as_horas(plano)
    plano["dur_final"] = plano["dur_final"] + float(sum(plano["inseridos"].values()) / plano["fps"])
    plano["musica"] = _musica(plano, conf)
    plano["avisos"] = [] if so_momentos else avisos_do_comeco(plano, m, conf, recap)
    return plano
