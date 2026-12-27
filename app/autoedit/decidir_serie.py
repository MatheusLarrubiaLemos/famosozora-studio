# DECIDIR A SERIE (docs/PLANO SERIES.md, Fase 4): a espera antes de comecar, as saidas, a espera por um amigo e o farm. So contas, em
# cima do que a analise ja guardou: acontecimentos (olhar_live.py), camera (presenca.py), avisos na fala (avisos.py), a leitura da
# conversa (papeis.py), as reacoes (eventos.py) e a imagem parada.
#
# decidir(m) -> {"cortes": [{"inicio", "fim", "motivo", "sinais", "confianca", "frase", "teria", "cartao"}], "aviso"}
#   teria = False: um sinal so, ou sem certeza. Nunca corta: fica como sugestao.
# com_serie(pasta, base, duracao) -> as sugestoes da analise com estas junto, prontas para o edicao.json. No modo "marcar" (padrao) nada
# sai do episodio: o dono ve em Prontos o que teria saido e diz se acertou (interface_web/prontos_serie.py).
# Quem nunca sai (9.1 do plano) e tirado de TODO corte no fim, num lugar so. Live de 9 h: listas em ordem e busca binaria.
from bisect import bisect_left, bisect_right
from pathlib import Path

from autoedit import bordas
from autoedit.classificar_fala import INTERESSE_BAIXO
from autoedit.papeis import Regras, Tirados, com_preparacao

MOTIVOS = ("espera_inicio", "saida", "espera_amigo", "farm")
JOGO = ("jogando", "farm", "conquista", "derrota", "tentativa", "cena")
PROTEGE = {"conquista": (20.0, 8.0), "derrota": (20.0, 8.0), "cena": (20.0, 8.0)}  # segundos antes e depois
REACAO = (5.0, 3.0)
COMECO_FIRME = 60.0  # o jogo comecou quando anda por este tempo sem parar
ANTES_DA_FALA = 3.0
AVISO_ANTES = 20.0  # o "ja volto" vale para o que comeca ate isto depois
VOLTA_MAX = 30 * 60.0  # uma saida maior que isto nao e uma saida: na duvida, fica
SAIDA_MIN = 8.0
ULTIMA_FALA = 5.0  # o que ele ainda diz levantando da cadeira
PARADA_MIN = 8.0  # tela parada mais curta que isto nao diz nada
SO_UM_SINAL_MIN = 30.0
ESPERA_MIN = 30.0
FALA_POUCA = 2.0  # segundos de fala que nao contam como alguem presente (um "ahn" que o Whisper inventou)
FARM_MIN = 180.0
FARM_FIM = 15.0
FARM_VAO = 20.0  # abrir o inventario no meio do farm nao faz dois farms
PEDACO_MIN = 5.0  # corte menor que isto, depois de tirar o que fica, nao vale a emenda
ESCURO = 0.06  # num quadro quase preto, movimento baixo nao prova que o jogo parou
ORDEM = {"alta": 0, "media": 1, "baixa": 2}


# ------------------------------------------------------------------ contas com intervalos
def _juntar(pedacos, vao: float = 0.0) -> list:
    out = []
    for a, b in sorted((float(a), float(b)) for a, b in pedacos if b > a):
        if out and a - out[-1][1] <= vao:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _cruzar(x: list, y: list) -> list:
    """O que esta nas duas listas (as duas em ordem e sem sobrepor)."""
    out, i, j = [], 0, 0
    while i < len(x) and j < len(y):
        a, b = max(x[i][0], y[j][0]), min(x[i][1], y[j][1])
        if b > a:
            out.append((a, b))
        if x[i][1] < y[j][1]:
            i += 1
        else:
            j += 1
    return out


def _tirar(a: float, b: float, fora: list) -> list:
    return Regras(protegidos=fora).fora_dos_protegidos(a, b) if b > a else []


def tela_parada(imagem: dict | None) -> list:
    """[(a, b)] em que a imagem do jogo e a mesma. Tela quase preta nao conta: ali tudo parece parado."""
    from videos_longos.categorias import PARADA

    imagem = imagem or {}
    passo, mov, brilho = float(imagem.get("passo") or 0.5), imagem.get("movimento") or [], imagem.get("brilho") or []
    out, ini = [], None
    for k in range(len(mov) + 1):
        parado = k < len(mov) and mov[k] < PARADA and (k >= len(brilho) or brilho[k] >= ESCURO)
        if parado and ini is None:
            ini = k
        elif not parado and ini is not None:
            out.append((ini * passo, k * passo))
            ini = None
    return [(a, b) for a, b in _juntar(out, 1.0) if b - a >= PARADA_MIN]


# ------------------------------------------------------------------ o que nunca sai
def da_tela(acontecimentos: list) -> list:
    """Conquista, derrota e cena, com a folga de cada uma."""
    return [
        (max(0.0, a["inicio"] - PROTEGE[a["tipo"]][0]), a["fim"] + PROTEGE[a["tipo"]][1])
        for a in acontecimentos
        if a["tipo"] in PROTEGE
    ]


def protegidos(m: dict) -> list:
    """9.1: introducao, conquista, derrota, cena, reacoes, desfechos, conversa boa e o que o dono mandou manter."""
    out = da_tela(m["acontecimentos"])
    from autoedit.eventos import REACOES

    out += [(e["inicio"] - REACAO[0], e["fim"] + REACAO[1]) for e in m["eventos"] if e["tipo"] in REACOES]
    for b in m["leitura"].get("blocos") or []:
        if b["papel"] == "desfecho" or (b["papel"] == "conversa" and b["interesse"] > INTERESSE_BAIXO):
            out.append((b["inicio"], b["fim"]))
    for s in m["leitura"].get("silencios") or []:  # chefe chegando, puzzle, cena: o Claude marcou que nao pode sair
        out.append((s["inicio"], s["fim"]))
    if m["introducao"]:
        out.append(m["introducao"])
    objetivo = m["leitura"].get("objetivo_em")
    if objetivo is not None:
        out.append((float(objetivo) - REACAO[0], float(objetivo) + 15.0))
    out += m.get("manter") or []
    return _juntar((max(0.0, a), min(m["duracao"], b)) for a, b in out)


class _Mapa:
    """As listas da live prontas para perguntar: o que acontece aqui? quanto se falou?"""

    def __init__(self, m: dict):
        self.m, self.acont = m, m["acontecimentos"]
        self._ini = [a["inicio"] for a in self.acont]
        self.palavras = sorted((float(w[0]), float(w[1])) for w in m["palavras"])
        self.fala = _juntar(self.palavras, 0.3)
        self._ini_fala = [a for a, _ in self.fala]
        blocos = m["leitura"].get("blocos") or []
        # fala que o Claude leu e disse que nao vale nada
        self.sem_graca = _juntar((b["inicio"], b["fim"]) for b in blocos
                                 if b["papel"] == "tempo_morto" or (b["papel"] == "conversa" and b["interesse"] <= INTERESSE_BAIXO))  # fmt: skip
        self.pausas = bordas.Pausas(self.palavras)

    def em(self, a: float, b: float) -> list:
        """Os acontecimentos que tocam [a, b)."""
        k = max(0, bisect_right(self._ini, a) - 1)
        out = []
        while k < len(self.acont) and self.acont[k]["inicio"] < b:
            if self.acont[k]["fim"] > a:
                out.append(self.acont[k])
            k += 1
        return out

    def falas(self, a: float, b: float) -> list:
        k = max(0, bisect_left(self._ini_fala, a) - 1)
        out = []
        while k < len(self.fala) and self.fala[k][0] < b:
            if self.fala[k][1] > a:
                out.append((max(a, self.fala[k][0]), min(b, self.fala[k][1])))
            k += 1
        return out

    def falou(self, a: float, b: float) -> float:
        return sum(y - x for x, y in self.falas(a, b))

    def fala_que_importa(self, a: float, b: float) -> float:
        """Segundos de fala que a leitura do Claude NAO disse que e papo fraco ou tempo morto."""
        return sum(y - x for f in self.falas(a, b) for x, y in _tirar(*f, self.sem_graca))

    def jogam(self, a: float, b: float) -> bool:
        """Alguem joga em [a, b)? Na duvida, sim: sem acontecimentos, ou com o "jogando" de quando o Claude nao respondeu. Em estrategia, o
        menu e o jogo."""
        jogo = (*JOGO, "menu") if self.m["categoria"].get("menu_e_jogo") else JOGO
        vistos = self.em(a, b)
        return not vistos or any(x["tipo"] in jogo and min(b, x["fim"]) - max(a, x["inicio"]) > 2 for x in vistos)


def _corte(
    a: float, b: float, motivo: str, sinais: list, confianca: str, frase: str, teria: bool = True, cartao: str = ""
) -> dict:
    return {"inicio": a, "fim": b, "motivo": motivo, "sinais": sinais, "confianca": confianca if teria else "baixa", "frase": frase,
            "teria": teria, "cartao": cartao}  # fmt: skip


# ------------------------------------------------------------------ cada motivo
def espera_inicio(mapa: _Mapa) -> list:
    """9.2: do fim da introducao (ou do zero) ate o jogo andar de verdade."""
    m, corrida = mapa.m, None
    menu_e_jogo = bool(m["categoria"].get("menu_e_jogo"))
    for x in mapa.acont:
        if x["tipo"] in JOGO or (menu_e_jogo and x["tipo"] == "menu"):
            corrida = corrida or x
            if x["fim"] - corrida["inicio"] >= COMECO_FIRME:
                break
        else:
            corrida = None
    else:
        return []  # nunca andou um minuto seguido: nao sei onde comeca
    de, ate, sinais = (m["introducao"][1] if m["introducao"] else 0.0), corrida["inicio"], ["o jogo ainda não andava"]
    if not m["introducao"]:
        abre = m["leitura"].get("objetivo_em")
        blocos = [b["inicio"] for b in m["leitura"].get("blocos") or [] if b["papel"] != "tempo_morto"]
        falas = [f[0] for f in mapa.palavras[:1]]
        comeco = min([float(abre)] if abre is not None else blocos[:1] or falas or [ate])
        ate = min(ate, comeco - ANTES_DA_FALA)
        sinais.append("antes da primeira fala do episódio")
    if ate - de < SAIDA_MIN:
        return []
    antes = mapa.em(de, ate)
    # so conta com o que o Claude viu: tela de espera, menu e carregamento. Fala que importa no meio fica (e protegida ou vira sugestao)
    certo = (
        ORDEM[corrida["confianca"]] < 2
        and antes
        and all(ORDEM[x["confianca"]] == 0 for x in antes if x["tipo"] not in JOGO)
        and not any(x["tipo"] in JOGO for x in antes)
        and mapa.fala_que_importa(de, ate) <= FALA_POUCA
    )
    return [_corte(de, ate, "espera_inicio", sinais, "alta", "Espera antes de o jogo começar", bool(certo))]


def _pausado(x: dict) -> bool:
    """O Claude viu o jogo pausado (e nao uma sala de espera): isso e sinal de saida, nao de esperar um amigo."""
    return x["tipo"] == "espera" and "paus" in str(x.get("o_que") or "").lower()


def _ate_a_volta(mapa: _Mapa, a: float, b: float, voltas: list) -> float:
    """A volta e a primeira fala dele depois de sair (ou o "voltei"), ou o fim do sinal."""
    k = bisect_left(voltas, a + 1.0)
    limite = min(b, voltas[k] if k < len(voltas) else b)
    for x, y in mapa.falas(a + 0.2, limite):
        if y - x > 0.25:
            return max(a, x)
    return limite


def saidas(mapa: _Mapa) -> list:
    """9.3: precisa de 2 dos 3 sinais no mesmo trecho (aviso na fala, ninguem na camera, jogo parado)."""
    m = mapa.m
    avisos = [a for a in m["avisos"] if a["tipo"] == "saida"]
    voltas = [a["inicio"] for a in m["avisos"] if a["tipo"] == "volta"]
    vazio = _juntar((v["inicio"], v["fim"]) for v in m["presenca"]) if m["presenca"] is not None else []
    certo_vazio = Tirados((v["inicio"], v["fim"]) for v in m["presenca"] or [] if v["confianca"] == "alta")
    esperas = [(x["inicio"], x["fim"]) for x in mapa.acont if x["tipo"] == "espera" and ORDEM[x["confianca"]] < 2]
    parado = _juntar([*m["parado"], *esperas], 3.0)
    viu = Tirados(_juntar(esperas))  # o Claude viu o jogo parado de verdade, e nao so a tela quieta
    ini_aviso = [a["fim"] for a in avisos]

    def aviso_de(t: float):
        k = bisect_right(ini_aviso, t + 2.0) - 1
        return avisos[k] if k >= 0 and t - avisos[k]["fim"] <= AVISO_ANTES else None

    # onde os dois sinais da imagem valem juntos; no resto, um so (que ainda pode ter o aviso)
    juntos = [x for x in _cruzar(vazio, parado) if x[1] - x[0] >= SAIDA_MIN]
    pedacos = [(*x, ["ninguém na câmera", "jogo parado"]) for x in juntos]
    pedacos += [(*x, ["ninguém na câmera"]) for x in vazio if not _dentro(juntos, *x)]
    salas = Tirados((x["inicio"], x["fim"]) for x in mapa.acont if x["tipo"] == "espera" and not _pausado(x))
    pedacos += [(*x, ["jogo parado"]) for x in parado if not _dentro(juntos, *x)]
    out = []
    for comeco, b, sinais in sorted(pedacos):
        aviso = aviso_de(comeco)
        # entre o aviso e o sinal ele ainda jogou calado: o corte so comeca no sinal
        a = aviso["fim"] if aviso and not (comeco - aviso["fim"] > 2 and mapa.jogam(aviso["fim"], comeco)) else comeco
        falas = mapa.falas(
            a, min(b, comeco + ULTIMA_FALA)
        )  # "ja volto, rapidinho, gente": o corte comeca quando ele se cala
        a = max([a, *(y for x, y in falas if y > a)])
        if aviso:
            sinais = [f"avisou: “{aviso['texto']}”", *sinais]
        fim = _ate_a_volta(mapa, a, b, voltas)
        if fim - a < SAIDA_MIN or fim - a > VOLTA_MAX:
            continue
        voltou = any(abs(v - fim) < 3 for v in _perto(voltas, fim))
        if not voltou and fim - a < SO_UM_SINAL_MIN and mapa.falou(fim, b) > max(FALA_POUCA, 0.1 * (b - a)):
            continue  # alguem continuou falando ali: tem gente presente
        if "jogo parado" not in sinais and mapa.jogam(a, fim):  # o amigo continua jogando
            if len(sinais) > 1:
                out.append(
                    _corte(a, fim, "saida", sinais, "baixa", "Parece que você saiu, mas o jogo continuou", False)
                )
            continue
        if len(sinais) < 2:
            # sala de espera e assunto do esperas(): aqui ela so vale junto com outro sinal
            if fim - a >= SO_UM_SINAL_MIN and salas.segundos(a, fim) < 0.5 * (fim - a):
                out.append(
                    _corte(a, fim, "saida", sinais, "baixa", f"Pode ser uma saída: só vi um sinal ({sinais[0]})", False)
                )
            continue
        # "perai" com a tela parada tambem e mirar, ler ou pensar. So e saida se ninguem estava na camera ou, sem camera, se o Claude viu
        # que o jogo tinha parado de verdade (pausa, espera)
        if "ninguém na câmera" not in sinais and (m["presenca"] is not None or viu.segundos(a, fim) < 0.8 * (fim - a)):
            out.append(
                _corte(
                    a,
                    fim,
                    "saida",
                    sinais,
                    "baixa",
                    "Você avisou e a tela parou, mas pode ser que estivesse jogando",
                    False,
                )
            )
            continue
        forte = len(sinais) == 3 or "ninguém na câmera" not in sinais or certo_vazio.segundos(a, fim) > 0.8 * (fim - a)
        inicio = (
            aviso["inicio"] if aviso and not falas and a == aviso["fim"] else a
        )  # a frase sai junto com a pausa, se foi a ultima coisa dita
        out.append(_corte(inicio, fim, "saida", sinais, "alta" if forte else "media", "Você saiu e voltou"))
    return out


def _perto(tempos: list, t: float) -> list:
    k = bisect_left(tempos, t)
    return tempos[max(0, k - 1) : k + 1]


def _dentro(lista: list, a: float, b: float) -> list:
    k = max(0, bisect_right(lista, (a, float("inf"))) - 1)
    out = []
    while k < len(lista) and lista[k][0] < b:
        if lista[k][1] > a:
            out.append((max(a, lista[k][0]), min(b, lista[k][1])))
        k += 1
    return out


def esperas(mapa: _Mapa, minimo: float = ESPERA_MIN) -> list:
    """9.4: sala de espera por 30 s ou mais, sem fala que importe."""
    vistas = [x for x in mapa.acont if x["tipo"] == "espera" and not _pausado(x)]
    out = []
    for a, b in _juntar(((x["inicio"], x["fim"]) for x in vistas), 1.0):
        if b - a < minimo:
            continue
        aqui = [x for x in mapa.em(a, b) if x["tipo"] == "espera" and not _pausado(x)]
        conf = max((x["confianca"] for x in aqui), key=ORDEM.get)
        frase = "Esperando para jogar"
        if conf == "baixa" or mapa.fala_que_importa(a, b) > FALA_POUCA:
            out.append(
                _corte(
                    a,
                    b,
                    "espera_amigo",
                    ["tela de espera"],
                    "baixa",
                    f"{frase}, mas tem fala ou não tenho certeza",
                    False,
                )
            )
        elif (
            mapa.falou(a, b) > FALA_POUCA and not mapa.m["categoria"].get("corte_max", 0) > 0.5
        ):  # so farm e estrategia tiram papo fraco
            out.append(
                _corte(
                    a,
                    b,
                    "espera_amigo",
                    ["tela de espera", "papo fraco"],
                    "baixa",
                    f"{frase}, com papo por cima",
                    False,
                )
            )
        else:
            out.append(_corte(a, b, "espera_amigo", ["tela de espera", "sem fala que importe"], conf, frase))
    return out


def farms(mapa: _Mapa, mostra: float, fixos: list) -> list:
    """9.5: o trabalho repetido vira um pulo. Ficam o comeco (para entender o que e) e o fim (para ver o resultado)."""
    if not mapa.m["categoria"].get("resume_farm"):
        return []
    juntos = []
    for x in (x for x in mapa.acont if x["tipo"] == "farm" and x["confianca"] == "alta"):
        antes = juntos[-1] if juntos else None
        vao = x["inicio"] - antes["fim"] if antes else 0
        if (
            antes
            and antes["cartao"] == x["cartao"]
            and vao <= FARM_VAO
            and all(y["tipo"] in ("menu", "carregando", "farm") for y in mapa.em(antes["fim"], x["inicio"]))
            and not _dentro(fixos, antes["fim"], x["inicio"])
        ):
            antes["fim"] = x["fim"]
        else:
            juntos.append({"inicio": x["inicio"], "fim": x["fim"], "cartao": x["cartao"], "o_que": x["o_que"]})
    out = []
    for x in juntos:
        a, b = x["inicio"] + mostra, x["fim"] - FARM_FIM
        if x["fim"] - x["inicio"] < FARM_MIN or b - a < SAIDA_MIN:
            continue
        o_que = x["cartao"] or x["o_que"] or "farm"
        # sem a leitura da conversa nao da para saber se a fala por cima e boa: so sugere
        falado = sum(mapa.fala_que_importa(p, q) for p, q in _tirar(a, b, fixos))
        certo = falado <= max(FALA_POUCA, 0.05 * (b - a))
        out.append(_corte(a, b, "farm", ["a mesma ação repetida"] + ([] if certo else ["tem fala por cima"]), "alta",
                          f"Farm: {o_que}", certo, x["cartao"]))  # fmt: skip
    return out


# ------------------------------------------------------------------ tudo junto
def decidir(m: dict) -> dict:
    """m = {"duracao", "categoria" (categorias.da), "pedido", "acontecimentos", "leitura" (papeis.ler), "introducao" (a, b) ou None,
    "eventos", "presenca" (lista, ou None sem camera), "avisos", "palavras" [(i, f)], "parado" [(a, b)], "manter", "mostra"}.
    """
    from aprendizado import sinais_longo

    mapa, fixos, d = _Mapa(m), protegidos(m), m["pedido"]
    aprendido = m.get("aprendido") or {}  # o que o dono ensinou nesta serie
    achados = []
    if d.get("tirar_esperas"):
        achados += espera_inicio(mapa)
    if d.get("tirar_saidas"):
        achados += saidas(mapa)
    if d.get("tirar_esperas"):
        achados += esperas(mapa, 20.0 if (aprendido.get("espera_amigo") or {}).get("nivel") == -1 else ESPERA_MIN)
    if d.get("resumir_farm"):
        achados += farms(mapa, sinais_longo.farm_mostra(float(m.get("mostra") or 30), aprendido), fixos)
    achados = sinais_longo.nos_cortes(achados, aprendido)
    cortes, ocupado = [], []
    for c in sorted(
        achados, key=lambda c: (not c["teria"], MOTIVOS.index(c["motivo"]), c["inicio"])
    ):  # o que corta escolhe antes
        for a, b in _tirar(max(0.0, c["inicio"]), min(m["duracao"], c["fim"]), _juntar([*fixos, *ocupado])):
            a, b = bordas.para_dentro(a, b, mapa.pausas, a > 0, b < m["duracao"])
            if b - a >= PEDACO_MIN:
                cortes.append({**c, "inicio": round(a, 3), "fim": round(b, 3)})
        ocupado = _juntar([*ocupado, (c["inicio"], c["fim"])])
    fortes, _ = com_preparacao(
        [c for c in cortes if c["teria"]], m["leitura"], mapa.palavras
    )  # o desfecho leva a preparacao dele
    cortes = [c for c in fortes if c["fim"] - c["inicio"] >= PEDACO_MIN] + [c for c in cortes if not c["teria"]]
    cortes, aviso = _travar(cortes, m["duracao"] * float(m["categoria"].get("corte_max") or 0.25))
    return {"cortes": sorted(cortes, key=lambda c: c["inicio"]), "aviso": aviso}


def _travar(cortes: list, maximo: float) -> tuple:
    """9.7: passou do teto da categoria, ficam os de confianca alta; ainda passou, nada sai sozinho."""

    def soma(filtro) -> float:
        return sum(c["fim"] - c["inicio"] for c in cortes if c["teria"] and filtro(c))

    if soma(lambda c: True) <= maximo:
        return cortes, ""
    if soma(lambda c: c["confianca"] == "alta") <= maximo:
        return [c if c["confianca"] == "alta" else {**c, "teria": False, "confianca": "baixa"} for c in cortes], (
            "Achei coisa demais para tirar: deixei só o que tenho certeza.")  # fmt: skip
    return [{**c, "teria": False, "confianca": "baixa"} for c in cortes], (
        "Achei coisa demais para tirar. Pode ser engano meu, então não tirei nada: virou tudo sugestão.")  # fmt: skip


def divisa(t: float, acontecimentos: list, blocos: list, perto: float = 300.0) -> float:
    """9.8: onde dividir uma live comprida. Logo depois da conquista ou do desfecho mais perto (ate 5 min); sem nenhum, fora do meio de uma
    tentativa ou de uma cena."""
    dentro = [(a["inicio"], a["fim"]) for a in acontecimentos if a["tipo"] in ("tentativa", "cena")]
    bons = [a["fim"] + PROTEGE["conquista"][1] for a in acontecimentos if a["tipo"] == "conquista"]
    bons += [b["fim"] for b in blocos if b["papel"] == "desfecho"]
    bons = [x for x in bons if abs(x - t) <= perto and not any(a < x < b for a, b in dentro)]
    if bons:
        return min(bons, key=lambda x: abs(x - t))
    for a, b in dentro:
        if a < t < b:
            return b if b - t <= t - a or b - t <= perto else a
    return t


# ------------------------------------------------------------------ do projeto
def ligado(pasta, cfg: dict | None = None) -> dict | None:
    """O pedido, se este projeto e de um episodio confirmado e a live inteira foi olhada. None = nada muda."""
    from nucleo.comum import carregar_config

    if not (cfg if cfg is not None else carregar_config()).get("olhar_live"):
        return None
    from autoedit import olhar_live
    from nucleo import pedido
    from videos_longos import categorias

    d = categorias.pedido_do_episodio(pasta)
    return d if d and pedido.confirmado(d) and olhar_live.acontecimentos(Path(pasta)) else None


def material(pasta: Path, duracao: float, d: dict, cfg: dict) -> dict:
    from autoedit import analisar, avisos, eventos, olhar_live, papeis, presenca
    from nucleo.comum import ler_json
    from videos_longos import categorias

    pasta = Path(pasta)
    leitura, camera = papeis.ler(pasta), presenca.ler(pasta)
    dados = ler_json(pasta / "edicao.json", {}) or {}
    intro = dados.get("introducao") or leitura.get("introducao")
    try:
        from nucleo.comum import ler_tempo

        intro = (float(ler_tempo(intro["inicio"])), float(ler_tempo(intro["fim"]))) if intro else None
    except (KeyError, TypeError, ValueError):
        intro = None
    from aprendizado import sinais_longo

    return {
        "duracao": float(duracao),
        "aprendido": sinais_longo.da_serie(d["serie"], d["categoria"], cfg),
        "categoria": categorias.da(d["categoria"]),
        "pedido": d,
        "acontecimentos": olhar_live.acontecimentos(pasta),
        "leitura": leitura,
        "introducao": intro,
        "eventos": (eventos.guardados(pasta) or {}).get("eventos") or [],
        "presenca": camera["sem_ninguem"] if camera["situacao"] in ("ok", "incompleta") else None,
        "avisos": avisos.do_projeto(pasta),
        "palavras": analisar.palavras_do_projeto(pasta),
        "parado": tela_parada(ler_json(pasta / "analise" / "imagem.json", None)),
        "mostra": cfg.get("serie_farm_mostra_s", 30),
    }


def com_serie(pasta: Path, base: list, duracao: float) -> list:
    """As sugestoes da analise (base) com as da serie. Quem decide o que fazer com "espera" passa a ser so este arquivo."""
    from nucleo.comum import carregar_config

    cfg = carregar_config()
    d = ligado(pasta, cfg)
    if not d:
        return base
    m = material(pasta, duracao, d, cfg)
    r = decidir(m)
    # a espera quem decide e este arquivo; e conquista, derrota e cena nunca saem, nem pela tela parada de sempre
    fica = _juntar(
        [
            *((x["inicio"], x["fim"]) for x in m["acontecimentos"] if x["tipo"] == "espera"),
            *da_tela(m["acontecimentos"]),
        ]
    )
    boas = _juntar(da_tela([a for a in m["acontecimentos"] if a["tipo"] != "derrota"]))
    pausas = bordas.Pausas(sorted((float(w[0]), float(w[1])) for w in m["palavras"]))
    out = []
    for t in base:
        pedacos = [(t["inicio"], t["fim"])]
        if t["acao"] == "cortar":  # a montagem das mortes ja escolheu quais mostrar: nela so a conquista e a cena seguram
            pedacos = [
                x if x == pedacos[0] else bordas.para_dentro(*x, pausas, x[0] > 0, x[1] < duracao)
                for x in _tirar(*pedacos[0], boas if t["motivo"] == "tentativas" else fica)
            ]
        out += [{**t, "inicio": round(a, 3), "fim": round(b, 3)} for a, b in pedacos
                if (a, b) == (t["inicio"], t["fim"]) or b - a >= PEDACO_MIN]  # fmt: skip
    ja_sai = _juntar((t["inicio"], t["fim"]) for t in out if t["acao"] == "cortar")
    corta = cfg.get("serie_modo") == "cortar"
    for c in r["cortes"]:
        acao = "cortar" if corta and c["teria"] else "manter"
        # um "manter" em cima de um corte da analise desfaria o corte: a sugestao fica so no que ainda esta no video
        for a, b in [(c["inicio"], c["fim"])] if acao == "cortar" else _tirar(c["inicio"], c["fim"], ja_sai):
            if b - a >= PEDACO_MIN:
                out.append({"inicio": round(a, 3), "fim": round(b, 3), "acao": acao, "motivo": c["motivo"], "origem": "auto",
                            "confianca": c["confianca"], "revisado": False, "nota": f"{c['frase']} ({', '.join(c['sinais'])})",
                            "sinais": c["sinais"], "teria": c["teria"], "cartao": c["cartao"]})  # fmt: skip
    return sorted(out, key=lambda t: (t["inicio"], t["fim"]))


def cartoes_do_farm(dados: dict) -> list:
    """[{"inicio", "fim", "cartao"}] dos farms que sairam, para a costura escrever o cartao do pulo."""
    return [{"inicio": t["inicio"], "fim": t["fim"], "cartao": t["cartao"]} for t in dados.get("trechos") or []
            if t.get("motivo") == "farm" and t.get("cartao") and t.get("acao") == "cortar"]  # fmt: skip
