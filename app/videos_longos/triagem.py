# A TRIAGEM DO ANO (1.21.0): acha os melhores momentos de muitas lives sem transcrever todas. Transcrever centenas de
# horas no processador levaria semanas; escutar uma hora de live leva menos de um minuto. Por isso, nesta ordem:
#   1. ESCUTA cada live inteira (autoedit/eventos.py: risada, grito, susto; e o volume) e junta com o que ja se sabe
#      dela: cortes dos Shorts, momentos ja marcados, o episodio editado, as marcas feitas durante a live e o chat;
#   2. cada ponto que promete ganha uma nota e vira uma JANELA (90 s antes e 60 s depois dele). Dois sinais no mesmo
#      lugar valem mais. Volume alto sozinho nao abre janela: costuma ser musica ou tiro;
#   3. ESCOLHE as melhores janelas do ano inteiro, com um teto de horas para transcrever: todo jogo entra, e nenhum jogo
#      (nem live) fica com tudo;
#   4. TRANSCREVE so as janelas das lives que ainda nao tem transcricao, e o Claude le so as janelas
#      (momentos_v2.marcar_janelas). Sem o Claude, os momentos saem dos proprios sinais, com aviso.
# Live que ja tem os momentos marcados entra direto ("pronto"). Live ja transcrita usa a pasta dela. As outras ganham uma
# pasta leve dentro da retrospectiva: <retrospectiva>\_fontes\<nome da live>\ (projeto.json, transcricao.json com os
# pedacos, analise\). Tudo fica guardado por live: se o PC desligar no meio, a proxima vez continua de onde parou.
#
# Quem chama: videos_longos/retrospectiva.py, com estimar() antes de comecar e triar() para fazer.
import math
import shutil
import threading
import time
from bisect import bisect_left
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from autoedit import eventos, pistas
from autoedit import momentos_v2 as mv
from autoedit import zonas as zn
from autoedit.banco_momentos import PASTA_LEVES, chave_do_nome, momentos_do_projeto
from autoedit.base import PASSO, Cancelado, assinatura, cache_valido, gravar_cache, pasta_analise
from nucleo import claude_local, comum
from nucleo.comum import carregar_config, gravar_json, ler_json, nome_seguro
from nucleo.registro import registrar

VERSAO = 1
ARQUIVO = "triagem.json"  # em analise\: onde o video acaba sem o outro do canal
ARQ_VELOCIDADE = "triagem_velocidade.json"  # nos dados do app: quanto este PC demorou da ultima vez

# --------------------------------------------------------------------------- quanto vale cada sinal (0 a 1)
CAIXA = 10.0  # os sinais sao somados em "caixinhas" de 10 s
REACAO = {"risada": 1.0, "susto": 0.9, "grito": 0.7, "comemoracao": 0.6, "choro": 0.5, "silencio_explosao": 0.3}
COMPRIDA = 6.0  # reacao que dura isso (s) ou mais ganha +0,1
VOLUME, VOLUME_SEM_OUVIDO = 0.15, 0.6  # sozinho, nao chega a NOTA_MINIMA. So pesa mais quando o detector nao funcionou
VOLUME_DB, VOLUME_RAIO = 15.0, 300.0  # o maximo e 15 dB acima do normal dos 5 min de antes e de depois
CHAT = 0.25  # o chat do canal e pequeno
MANTIDO = 0.4  # o dono ou o Claude mandou manter no episodio
DO_DONO = ("marcas", "editor")  # marcado por ele, na live ou no editor: vale 1, o maior peso
VIZINHA = 0.3  # quanto a caixinha do lado ajuda (varias risadas seguidas valem mais que uma)
TIRADO = 0.5  # o dono ou o Claude tirou este pedaco do episodio: vale metade
NOTA_MINIMA = 0.25  # abaixo disso so entra para o jogo nao ficar sem nada
SINAL_FORTE = 0.7  # o que precisa ter para entrar no comeco e no fim da live (espera, intro, despedida)

# --------------------------------------------------------------------------- pontos, janelas e cotas
POR_HORA = 10  # no maximo tantos pontos por hora de live
SEPARADOS = 50.0  # dois pontos ficam a pelo menos isso um do outro (s)
FOLGA_DO_TRECHO = 10.0  # o que ja foi escolhido antes entra inteiro, com pelo menos isso em volta (s)
JUNTAR = 30.0  # janelas a menos disso viram uma so
JANELA_MAX = 600.0  # e nenhuma passa disso (s)
QUIETO = 5.0  # a borda da janela anda ate isso para cair no ponto mais quieto (nao corta uma palavra)
VARIEDADE = 0.93  # cada janela a mais da mesma live vale um pouco menos
MINIMO_POR_JOGO = 3  # todo jogo tem pelo menos estas janelas
MINIMO_POR_LIVE = 480.0  # o limite de cada live nunca e menor que isso (s)
QUASE_TUDO = 0.7  # as janelas cobrem esta parte da live: le inteira de uma vez
SEM_JOGO = "outras lives"  # o nome que a retrospectiva da para quem esta sem jogo
CLAUDE_PAROU = 3  # tantos pedidos seguidos sem resposta: para de pedir nesta vez

# --------------------------------------------------------------------------- previsao de tempo
ESCUTA_S_POR_HORA = 40.0  # segundos para escutar uma hora de live (medido em 4 nucleos), ate este PC ser medido
CLAUDE_S_POR_PEDIDO = 60.0  # idem, um pedido [chute ate a primeira triagem medir]
FRACAO_PREVISTA = 0.25  # quanto de uma live nova costuma prometer (o teto de horas costuma mandar mais)


def config_triagem(cfg: dict | None = None) -> dict:
    """Os numeros do config.json (triagem_*), em segundos. Valor errado volta para o padrao."""
    cfg = cfg if cfg is not None else carregar_config()

    def num(chave, padrao, a, b):
        try:
            return max(a, min(b, float(cfg.get(chave, padrao))))
        except (TypeError, ValueError):
            return float(padrao)

    teto = num("triagem_teto_horas", 6, 0, 1000) * 3600
    return {"teto": teto, "ler": max(teto, num("triagem_ler_horas", 12, 0, 1000) * 3600),
            "antes": num("triagem_folga_antes_s", 90, 20, 600), "depois": num("triagem_folga_depois_s", 60, 10, 600),
            "pular": num("triagem_pular_min", 5, 0, 60) * 60,
            "cota_jogo": num("triagem_cota_jogo", 0.35, 0.05, 1)}  # fmt: skip


@dataclass(eq=False)
class _Live:
    fonte: dict
    video: Path
    casa: Path  # onde a analise fica: o projeto dela (ja transcrita) ou a pasta leve
    leve: bool
    projeto: Path | None = None  # o projeto dela em shorts\ (Shorts, edicao, camera), se existir
    duracao: float = 0.0
    fim_util: float = 0.0  # ate onde vale (sem o outro do canal)
    preparo: dict = field(default_factory=dict)
    candidatas: list = field(default_factory=list)  # [{"inicio", "fim", "nota", "pontos"}]
    janelas: list = field(default_factory=list)  # as escolhidas
    momentos: list = field(default_factory=list)
    modo: str = "janelas"
    veio_de: str = "claude"
    aviso: str = ""
    surda: bool = False  # o detector de sons nao funcionou nela
    copiar: Path | None = None  # outra retrospectiva ja analisou este video: a pasta leve de la

    @property
    def nome(self) -> str:
        return str(self.fonte.get("titulo_ep") or self.video.stem)


class _Parar:
    """O Cancelar de quem chamou (um Event, uma funcao ou nada) e o "deu um erro que para tudo", num lugar so."""

    def __init__(self, cancelar):
        self._pediu = getattr(cancelar, "is_set", None) or cancelar or (lambda: False)
        self.erro = threading.Event()

    def is_set(self) -> bool:
        return bool(self._pediu()) or self.erro.is_set()

    def conferir(self):
        if self.is_set():
            raise Cancelado()


class _Andamento:
    """Junta a escuta, a transcricao e os pedidos ao Claude numa porcentagem so, pelo tempo que cada parte costuma levar.
    Chama progresso(pct, texto) no maximo uma vez por segundo (quem recebe grava um arquivo a cada chamada)."""

    def __init__(self, progresso, **segundos):
        self.progresso, self.segundos = progresso, segundos
        self.feito = dict.fromkeys(segundos, 0.0)
        self.pct, self.texto, self.quando, self.trava = 0.0, "", 0.0, threading.Lock()

    def andar(self, parte: str, fracao: float, texto: str = ""):
        with self.trava:
            self.feito[parte] = max(self.feito[parte], min(1.0, fracao))
            total = sum(self.segundos.values()) or 1.0
            self.pct = max(self.pct, 100 * sum(s * self.feito[p] for p, s in self.segundos.items()) / total)
            mudou, self.texto = bool(texto) and texto != self.texto, texto or self.texto
            agora = time.monotonic()
            if self.progresso and (mudou or agora - self.quando >= 1.0):
                self.quando = agora
                self.progresso(round(self.pct, 1), self.texto)


# --------------------------------------------------------------------------- onde fica a analise de cada live


def _projeto_da_live(fonte: dict) -> Path | None:
    """O projeto desta live em shorts\\ (os Shorts, a edicao e a camera dela), se existir."""
    from videos_longos.serie_melhores import projeto_do_episodio

    pasta, video = Path(fonte["pasta"]), Path(fonte["video"])
    dados = ler_json(pasta / "projeto.json", {}) or {}
    if pasta.parent.name != PASTA_LEVES:
        return pasta if dados else None
    nome = str(dados.get("projeto_original") or "")
    achado = comum.PASTA_SHORTS / nome if nome else projeto_do_episodio(video)
    projeto = ler_json(achado / "projeto.json", {}) or {}
    duracao, dela = float(fonte.get("duracao") or 0), float(projeto.get("duracao") or 0)
    outro_video = duracao and dela and abs(duracao - dela) > 2  # o mesmo nome, mas nao e a mesma live
    return achado if projeto and (nome or not outro_video) else None


def _transcrita(projeto: Path | None, video: Path, duracao: float) -> bool:
    """O projeto tem a transcricao desta live? Pelo tamanho do arquivo (sem nenhuma fala ele tem uns 20 bytes): abrir a de
    50 lives, so para saber isso, levaria varios segundos. A de um video que foi trocado nao serve."""
    from videos_longos.preparar_fontes import trocou_o_video

    arq = projeto / "transcricao.json" if projeto else None
    return bool(arq and arq.exists() and arq.stat().st_size > 40 and not trocou_o_video(projeto, video, duracao))


def _pasta_leve(raiz: Path, nome: str, video: Path, usadas: set) -> Path:
    """<retrospectiva>\\_fontes\\<nome da live>\\: a mesma de antes, se e deste video; nome de outra live ganha " (2)"."""
    base, k = nome_seguro(nome, 60), 1
    while True:
        pasta = raiz / PASTA_LEVES / (base if k == 1 else f"{base} ({k})")
        dono = ler_json(pasta / "projeto.json", {}) or {}
        if pasta.name.lower() not in usadas and (not dono or dono.get("assinatura") == assinatura(video)):
            usadas.add(pasta.name.lower())
            return pasta
        k += 1


def _abrir(fontes: list, raiz: Path) -> list:
    """As lives na ordem da entrada, cada uma com a pasta em que a analise dela fica. Nao cria nada no disco."""
    lives, usadas, outras = [], set(), None
    for f in fontes:
        projeto, video, duracao = _projeto_da_live(f), Path(f["video"]), float(f.get("duracao") or 0)
        live = _Live(f, video, projeto, not _transcrita(projeto, video, duracao), projeto, duracao)
        if live.leve:
            live.casa = _pasta_leve(raiz, Path(f["pasta"]).name, video, usadas)
            if not (live.casa / "projeto.json").exists():
                outras = _de_outras_retrospectivas(raiz) if outras is None else outras
                live.copiar = outras.get(tuple(assinatura(video).values()))
        lives.append(live)
    return lives


def _montar_pasta_leve(live: _Live):
    """O projeto.json da pasta leve: o video e as areas de camera e de jogo copiadas do projeto da live. Se outra
    retrospectiva ja analisou este video (o dono criou de novo, com mais uma live), comeca com a analise de la."""
    if live.copiar:
        shutil.copytree(live.copiar, live.casa, dirs_exist_ok=True)
        live.copiar = None
    live.casa.mkdir(parents=True, exist_ok=True)
    dela = ler_json(live.projeto / "projeto.json", {}) or {} if live.projeto else {}
    copiado = {k: dela[k] for k in ("camera_area", "gameplay_area", "serie") if dela.get(k)}
    atual = ler_json(live.casa / "projeto.json", {}) or {}
    novo = {**atual, "video": str(live.video.resolve()), "duracao": live.duracao, "assinatura": assinatura(live.video),
            "jogo": _jogo(live), "data": str(live.fonte.get("data") or ""),
            "projeto_original": live.projeto.name if live.projeto else "", **copiado}  # fmt: skip
    if novo != atual:
        gravar_json(live.casa / "projeto.json", novo)


def _de_outras_retrospectivas(raiz: Path) -> dict:
    """{(tamanho, data) do video: a pasta leve dele} nas outras retrospectivas."""
    out = {}
    for arq in sorted(comum.PASTA_SHORTS.glob(f"*/{PASTA_LEVES}/*/projeto.json")):
        marca = (ler_json(arq, {}) or {}).get("assinatura") or {}
        if marca.get("tamanho") and arq.parent.parent.parent != raiz:
            out[(marca["tamanho"], marca.get("modificado"))] = arq.parent
    return out


def _guardado(live: _Live, nome: str, versao: int) -> dict:
    """O cache da analise desta live (ou o da outra retrospectiva, que vai ser copiado), se ainda vale."""
    return cache_valido((live.copiar or live.casa) / "analise" / nome, live.video, versao) or {}


def _feitas(live: _Live) -> list:
    """Os pedacos da live ja transcritos na pasta leve: [[inicio, fim]]."""
    return (ler_json((live.copiar or live.casa) / "transcricao.json", {}) or {}).get("janelas") or []


def _momentos_prontos(live: _Live, com_claude: bool) -> dict | None:
    """O momentos_v2.json do projeto da live, se e deste video. Feito so pelos sinais nao vale se agora ha o Claude."""
    dados = cache_valido(live.projeto / "analise" / mv.ARQUIVO, live.video, mv.VERSAO) if live.projeto else None
    if not dados or not dados.get("momentos") or (dados.get("fonte") == "sinais" and com_claude):
        return None
    return dados


# --------------------------------------------------------------------------- 1. escutar


def _escutar(live: _Live, outro: tuple, cancelar, avisar, ao_andar) -> tuple:
    """(eventos, volume) da live inteira, e onde ela acaba sem o outro do canal (live.fim_util)."""
    ouvido = eventos.detectar(live.video, live.casa, cancelar, avisar, ao_andar)
    live.surda = ouvido is None
    achados = (ouvido or {}).get("eventos") or []
    if ouvido and live.leve and (live.casa / "transcricao.json").exists():
        # a transcricao da pasta leve so tem pedacos: com as palavras dela, a escolha mudaria a cada vez que o Studio roda
        achados = eventos.calcular(ler_json(live.casa / "analise" / eventos.ARQ_LEITURA), [], ouvido["ajustes"])
    try:
        volume = mv.volumes(live.casa, live.video, live.duracao)
    except RuntimeError as e:  # video sem som
        registrar(f"triagem: volume de {live.nome}", e)
        volume = []
    live.preparo = _onde_acaba(live, *outro)
    live.fim_util = float(live.preparo.get("fim_util") or live.duracao)
    return achados, volume


def _onde_acaba(live: _Live, outro: Path | None, info: dict | None) -> dict:
    """{"duracao", "fim_util", "outro"}: do preparo da serie, se esta live ja foi de uma, ou procurando o outro agora."""
    from videos_longos import outro as outro_mod
    from videos_longos.serie_melhores import ARQ_PREPARO, VERSAO_PREPARO

    ajustes = {"outro": assinatura(outro) if outro else None}
    da_serie = cache_valido(live.casa / "analise" / ARQ_PREPARO, live.video, VERSAO_PREPARO)
    if da_serie and (da_serie.get("ajustes") or {}).get("outro") == ajustes["outro"]:
        return da_serie
    arq = pasta_analise(live.casa) / ARQUIVO
    pronto = cache_valido(arq, live.video, VERSAO, ajustes)
    if pronto is None:
        achado = outro_mod.achar_no_fim(live.video, live.duracao, outro, info)
        pronto = {"duracao": live.duracao, "fim_util": achado["fim_util"], "outro": achado}
        gravar_cache(arq, live.video, VERSAO, pronto, ajustes)
    return pronto


# --------------------------------------------------------------------------- 2. os pontos que prometem


def _ler_marcas(live: _Live):
    """As marcas que o dono fez durante a live vao para analise\\marcas.json (o banco le de la). Sem o leitor de marcas
    nesta versao do Studio, ou com erro nele, a triagem segue sem elas."""
    try:
        from autoedit import marcador

        marcador.obter(live.video, live.projeto or live.casa)
    except ImportError:
        pass
    except Exception as e:  # noqa: BLE001 - e um sinal a mais, nao pode parar a triagem
        registrar(f"triagem: marcas de {live.nome}", e)


def _do_chat(live: _Live) -> list:
    """Os minutos com muito mais mensagens que o normal: [{"t", "forca"}]. Mesma regra: sem o modulo, sem o sinal."""
    try:
        from autoedit import chat_da_live

        return chat_da_live.picos(live.projeto or live.casa)
    except ImportError:
        return []
    except Exception as e:  # noqa: BLE001
        registrar(f"triagem: chat de {live.nome}", e)
        return []


PISTAS = {"marcas": "o dono marcou este ponto durante a live", "editor": "o dono marcou este ponto no editor",
          "cortes": "já virou corte de Short"}  # fmt: skip


def _ja_escolhidos(live: _Live) -> list:
    """O que alguem ja escolheu nesta live: [{"t", "inicio", "fim", "valor", "pista", "momento"}]. O que a propria triagem
    marcou antes, ou o que saiu so dos sinais, nao conta (seria ela concordando com ela mesma)."""
    _ler_marcas(live)
    out = []
    for m in (
        m for p in dict.fromkeys([live.projeto or live.casa, live.casa]) for m in momentos_do_projeto(p, live.duracao)
    ):
        if m["lista"] == "momentos_janelas" or m["fonte"] == "sinais" or m["fim"] > live.duracao + 1:
            continue
        valor = 1.0 if m["lista"] in DO_DONO else min(0.95, 0.55 + 0.04 * (m["nota"] if m["nota"] is not None else 7))
        pista = PISTAS.get(m["lista"], "já foi escolhido antes como momento")
        t = m["pico"] if m["pico"] is not None else (m["inicio"] + m["fim"]) / 2
        out.append({"t": t, "inicio": m["inicio"], "fim": m["fim"], "valor": valor, "momento": m,
                    "pista": f'{pista}: "{m["titulo"]}"' if m["titulo"] else pista})  # fmt: skip
    return out


def _do_episodio(live: _Live) -> tuple:
    """(o que ficou de proposito, o que saiu de proposito) no episodio editado desta live, [(inicio, fim)]: so o que o
    dono ou o Claude decidiu. O corte automatico de silencio nao diz nada."""
    from autoedit import trechos as tr
    from nucleo.comum import ler_tempo
    from videos_longos import pedido_edicao as pe

    dados = pe.para_interno(ler_json(live.projeto / "edicao.json")) if live.projeto else None
    if not isinstance(dados, dict):
        return [], []
    fica, sai = pe.momentos_para_manter(dados), []
    for t in tr.normalizar(dados.get("trechos"), live.duracao):
        if tr.prioridade(t) > 1 and t["acao"] in ("manter", "cortar"):
            (fica if t["acao"] == "manter" else sai).append((t["inicio"], t["fim"]))
    for c in dados.get("cortes") or []:
        try:
            if c.get("ativo", True) is not False:
                sai.append((ler_tempo(c["inicio"]), ler_tempo(c["fim"])))
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return [(a, b) for a, b in fica if b - a <= JANELA_MAX / 2], sai


def _por(caixas, a: float, b: float, valor: float):
    """Poe o valor nas caixinhas em que [a, b] encosta (fica o maior)."""
    import numpy as np

    i, f = int(max(0.0, a) / CAIXA), int(max(0.0, b) / CAIXA) + 1
    caixas[i:f] = np.maximum(caixas[i:f], valor)


def _do_volume(volume: list, quantas: int, peso: float):
    """O quanto cada caixinha passa do volume normal dos minutos em volta."""
    import numpy as np

    cada = int(CAIXA / PASSO)
    v = np.asarray(mv._suave(volume), dtype=float)[: quantas * cada]
    v = np.pad(v, (0, quantas * cada - len(v))).reshape(quantas, cada).max(axis=1)
    raio = int(VOLUME_RAIO / CAIXA)
    normal = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(v, raio, mode="edge"), 2 * raio + 1), axis=1)
    return peso * np.clip((v - normal) * 60 / VOLUME_DB, 0, 1)


def notas(live: _Live, achados: list, volume: list, escolhidos: list, chat=(), edicao=((), ())):
    """A nota (0 a 1) de cada caixinha de 10 s da live. Cada sinal e uma lista propria; onde dois concordam a nota sobe
    (1 menos o produto do que falta a cada um), e a caixinha do lado ajuda um pouco."""
    import numpy as np

    n = max(1, math.ceil(live.duracao / CAIXA))
    sinais = {tipo: np.zeros(n) for tipo in (*REACAO, "escolhido", "chat", "mantido")}
    for e in achados:
        if e["tipo"] in REACAO:
            _por(sinais[e["tipo"]], e["inicio"], e["fim"], _valor(e))
    for x in escolhidos:
        _por(sinais["escolhido"], x["t"], x["t"], x["valor"])
    for p in chat:
        _por(sinais["chat"], p["t"], p["t"], CHAT * p["forca"])
    for a, b in edicao[0]:
        _por(sinais["mantido"], (a + b) / 2, (a + b) / 2, MANTIDO)
    falta = np.prod([1 - s for s in sinais.values()], axis=0)
    if volume:
        falta *= 1 - _do_volume(volume, n, VOLUME_SEM_OUVIDO if live.surda else VOLUME)
    soma = 1 - falta
    lados = np.pad(soma, 1)
    soma = 1 - falta * (1 - VIZINHA * lados[:-2]) * (1 - VIZINHA * lados[2:])
    saiu = np.zeros(n)
    for a, b in edicao[1]:
        saiu[math.ceil(a / CAIXA) : int(b / CAIXA)] = 1  # so as caixinhas que sairam inteiras
    return np.where((saiu > 0) & (sinais["escolhido"] < 1), soma * TIRADO, soma)


def _valor(e: dict) -> float:
    comprida = min(1.0, (e["fim"] - e["inicio"]) / COMPRIDA)
    return min(0.97, REACAO[e["tipo"]] * (0.4 + 0.6 * e["forca"]) + 0.1 * comprida)


def pontos(live: _Live, por_caixa, achados: list, escolhidos: list, conf: dict, zonas=()) -> list:
    """Os pontos que prometem, em ordem de tempo e a uns SEPARADOS s um do outro: [{"t", "inicio", "fim", "nota", "tipo",
    "pista", "momento"}]. O comeco e o fim da live so entram com sinal forte, e nada entra numa zona proibida. Ponto fraco
    so entra enquanto a live nao tem MINIMO_POR_JOGO pontos (e o que garante alguma coisa de cada jogo)."""
    import numpy as np

    sons = sorted(({"t": e["inicio"], "inicio": e["inicio"], "fim": e["fim"], "valor": _valor(e), "tipo": e["tipo"]}
                   for e in achados if e["tipo"] in REACAO), key=lambda m: m["t"])  # fmt: skip
    horas = [m["t"] for m in sons]
    # o trecho que alguem ja escolheu e que passa em cada caixinha (-1 = nenhum; o de maior valor fica por cima)
    dono = np.full(len(por_caixa), -1)
    escolhidos = sorted(escolhidos, key=lambda x: x["valor"])
    for n, x in enumerate(escolhidos):
        dono[int(x["inicio"] / CAIXA) : int(x["fim"] / CAIXA) + 1] = n
    pular, quantos = min(conf["pular"], 0.05 * live.duracao), round(POR_HORA * live.duracao / 3600)
    ocupado, raio, out = np.zeros(len(por_caixa), dtype=bool), int(SEPARADOS / CAIXA) - 1, []
    for k in np.argsort(-por_caixa, kind="stable").tolist():
        nota = round(float(por_caixa[k]), 3)
        if nota <= 0 or len(out) >= max(MINIMO_POR_JOGO, quantos if nota >= NOTA_MINIMA else 0):
            break  # dali para a frente e tudo mais fraco
        if ocupado[k]:
            continue
        if dono[k] >= 0:  # o que alguem ja escolheu vale mais que o som: tem o trecho, o titulo e a nota
            m = escolhidos[dono[k]]
        else:  # o som mais forte da caixinha (ou da de antes: ele pode ter comecado nela)
            daqui = sons[bisect_left(horas, (k - 1) * CAIXA) : bisect_left(horas, (k + 1) * CAIXA)]
            t = (k + 0.5) * CAIXA
            m = (
                max(daqui, key=lambda m: (m["valor"], m["t"] >= k * CAIXA))
                if daqui
                else {"t": t, "inicio": t, "fim": t}
            )
        no_canto = m["t"] < pular or m["t"] > live.fim_util - pular
        if m["t"] >= live.fim_util or (no_canto and nota < SINAL_FORTE) or zn.entre(m["t"], m["t"] + 0.1, zonas):
            continue
        ocupado[max(0, k - raio) : k + raio + 1] = True
        ocupado[int(m["inicio"] / CAIXA) : int(m["fim"] / CAIXA) + 1] = True
        out.append({"tipo": "", "pista": "", "momento": None, **m, "nota": nota})
    return sorted(out, key=lambda p: p["t"])


def _ponto_quieto(volume, t: float) -> float:
    """O instante mais quieto a ate QUIETO s de t: a janela nao comeca nem acaba no meio de uma palavra."""
    import numpy as np

    a = max(0, int((t - QUIETO) / PASSO))
    trecho = np.asarray(volume[a : int((t + QUIETO) / PASSO)], dtype=float)
    if len(trecho) < 10:
        return t
    return round((a + int(np.convolve(trecho, np.ones(5) / 5, "valid").argmin()) + 2.5) * PASSO, 1)


def janelas(lista: list, volume: list, fim_util: float, conf: dict) -> list:
    """Cada ponto com a folga em volta; as que se encostam viram uma so: [{"inicio", "fim", "nota", "pontos"}]."""
    out = []
    for p in lista:
        a = max(0.0, min(p["inicio"] - FOLGA_DO_TRECHO, p["t"] - conf["antes"]))
        b = min(fim_util, max(p["fim"] + FOLGA_DO_TRECHO, p["t"] + conf["depois"]))
        if out and a - out[-1]["fim"] < JUNTAR:
            u = out[-1]
            if b - u["inicio"] <= JANELA_MAX:
                u.update(fim=max(u["fim"], b), nota=max(u["nota"], p["nota"]), pontos=u["pontos"] + [p])
                continue
            if a < u["fim"]:  # ficaria comprida demais: divide no meio do caminho entre os dois pontos
                a = u["fim"] = (u["pontos"][-1]["t"] + p["t"]) / 2
        out.append({"inicio": a, "fim": b, "nota": p["nota"], "pontos": [p]})
    antes = 0.0
    for j in out:
        j["inicio"] = max(antes, _ponto_quieto(volume, j["inicio"])) if j["inicio"] > 0 else 0.0
        j["fim"] = min(fim_util, _ponto_quieto(volume, j["fim"])) if j["fim"] < fim_util else fim_util
        antes = j["fim"]
    return [j for j in out if j["fim"] - j["inicio"] >= 20]


# --------------------------------------------------------------------------- 3. a escolha do ano inteiro


def escolher(candidatas: list, conf: dict) -> set:
    """As posicoes das janelas que vao ser lidas. candidatas = [{"live", "jogo" ("" = ninguem sabe), "nova" (a live nao
    tem transcricao), "inicio", "fim", "nota"}]. Dois tetos: o que se transcreve (conf["teto"], so as novas) e o que o
    Claude le (conf["ler"], todas). Dentro deles:
      1. todo jogo entra com ate MINIMO_POR_JOGO janelas, mesmo que o sinal seja fraco;
      2. depois, as melhores do ano, com um limite por jogo (conf["cota_jogo"]; com 3 jogos ou mais) e um por live;
      3. sobrou tempo: sem o limite de cada live (o de cada jogo continua).
    As lives sem jogo contam como um jogo so no passo 1, mas nao tem limite de jogo: podem ser de jogos diferentes."""
    vez, valor = Counter(), {}
    for k in sorted(range(len(candidatas)), key=lambda k: (-candidatas[k]["nota"], candidatas[k]["inicio"])):
        valor[k] = candidatas[k]["nota"] * VARIEDADE ** vez[candidatas[k]["live"]]
        vez[candidatas[k]["live"]] += 1
    fila = sorted(valor, key=lambda k: (-valor[k], candidatas[k]["live"], candidatas[k]["inicio"]))
    lives, novas = set(), set()
    for c in candidatas:
        lives.add(c["live"])
        novas.update([c["live"]] if c["nova"] else [])
    com_cota = len({c["jogo"] for c in candidatas} - {""}) >= 3
    gasto, dentro = Counter(), set()

    def tentar(k: int, da_live: bool = True, do_jogo: bool = True):
        c = candidatas[k]
        dur = c["fim"] - c["inicio"]
        contas = [("ler", conf["ler"], len(lives))] + ([("teto", conf["teto"], len(novas))] if c["nova"] else [])
        for conta, teto, quantas in contas:
            if gasto[conta] + dur > teto:
                return
            if do_jogo and com_cota and c["jogo"] and gasto[conta, "jogo", c["jogo"]] + dur > conf["cota_jogo"] * teto:
                return
            if da_live and gasto[conta, "live", c["live"]] >= max(MINIMO_POR_LIVE, 3 * teto / quantas):
                return
        dentro.add(k)
        for conta, _teto, _quantas in contas:
            gasto.update({conta: dur, (conta, "jogo", c["jogo"]): dur, (conta, "live", c["live"]): dur})

    por_jogo = defaultdict(list)
    for k in fila:
        por_jogo[candidatas[k]["jogo"]].append(k)
    for rodada in range(MINIMO_POR_JOGO):
        for do_jogo in por_jogo.values():
            if len(do_jogo) > rodada:
                tentar(do_jogo[rodada], da_live=False, do_jogo=False)
    boas = [k for k in fila if candidatas[k]["nota"] >= NOTA_MINIMA]
    for da_live in (True, False):
        for k in boas:
            if k not in dentro:
                tentar(k, da_live)
    return dentro


def _fechar(live: _Live, escolhidas: list):
    """As janelas escolhidas da live, em ordem: as que se encostam viram uma so e, se cobrem quase tudo, le inteira."""
    out = []
    for j in sorted(escolhidas, key=lambda j: j["inicio"]):
        if out and j["inicio"] - out[-1]["fim"] < 1:
            out[-1] = {**out[-1], "fim": j["fim"], "pontos": out[-1]["pontos"] + j["pontos"]}
        else:
            out.append(dict(j))
    live.modo = "janelas"
    if out and sum(j["fim"] - j["inicio"] for j in out) >= QUASE_TUDO * live.fim_util:
        live.modo = "inteiro"
        out = [{"inicio": 0.0, "fim": live.fim_util, "pontos": [p for j in out for p in j["pontos"]]}]
    live.janelas = out


# --------------------------------------------------------------------------- 4. transcrever e marcar os momentos


def _falta(a: float, b: float, feitas: list) -> list:
    """O que ainda falta transcrever de [a, b]. feitas = [[inicio, fim]] em ordem."""
    out = []
    for x, y in [*feitas, [b, b]]:
        if min(x, b) - a > 1:
            out.append((a, min(x, b)))
        a = max(a, y)
        if a >= b - 1:
            break
    return out


def _unir(pedacos: list) -> list:
    out = []
    for a, b in sorted(pedacos):
        if out and a - out[-1][1] <= 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _por_transcrever(live: _Live) -> list:
    feitas = _feitas(live)
    return [p for j in live.janelas for p in _falta(j["inicio"], j["fim"], feitas)]


def _transcrever(live: _Live, parar: _Parar, ao_andar):
    """Transcreve so o que falta das janelas escolhidas e grava a cada pedaco (o PC pode desligar no meio)."""
    from nucleo import transcrever

    dados = ler_json(live.casa / "transcricao.json", {}) or {}
    falas, feitas = dados.get("segmentos") or [], dados.get("janelas") or []
    for a, b, novas in transcrever.transcrever_janelas(live.video, _por_transcrever(live), parar.is_set, ao_andar):
        falas = sorted(falas + novas, key=lambda s: s["inicio"])
        feitas = _unir([*feitas, [a, b]])
        transcrever.gravar_arquivos(live.casa, live.video, live.duracao, falas, feitas)
    parar.conferir()


def _pelos_sinais(live: _Live, do_ano: list, cfg: dict) -> list:
    """Sem o Claude: cada ponto das janelas escolhidas vira um momento. O que ja tinha sido escolhido usa o trecho, o
    titulo e a nota dele; os outros, a reacao com o que veio antes dela e a nota (5 a 10) pela posicao entre os pontos do
    ano inteiro (do_ano = todas as notas, em ordem)."""
    conf, out = mv.config_momentos(cfg), []
    for p in (p for j in live.janelas for p in j["pontos"]):
        m = p["momento"] or {}
        a, b = (m["inicio"], m["fim"]) if m else (p["t"] - 2 * mv.SINAIS_SETUP, p["fim"] + mv.SINAIS_REACAO)
        if b - a > conf["maximo"]:  # um trecho comprido demais: o pedaco em volta do ponto
            a, b = max(a, p["t"] - 0.6 * conf["maximo"]), min(b, p["t"] + 0.4 * conf["maximo"])
        posicao = bisect_left(do_ano, p["nota"]) / max(1, len(do_ano) - 1)
        a, b, nota = max(0.0, a), min(live.fim_util, b), round(m.get("nota") or 5 + 5 * min(1.0, posicao), 1)
        ordem = (not m, -nota, a)
        out.append((ordem, {
            "inicio": round(a, 2), "pico": round(min(max(p["t"], a), b), 2), "fim": round(b, 2), "nota": nota,
            "tipo": m.get("tipo") or "", "clima": m.get("clima") or "", "titulo": m.get("titulo") or "",
            "contexto_tela": "", "tentativas": [], "reacao_forte": p["nota"] >= SINAL_FORTE, "progresso": True,
            "por_que": p["pista"] or (f"o Studio ouviu: {p['tipo'].replace('_', ' ')}" if p["tipo"] else "volume alto"),
            "por_que_longo": "", "fonte": "sinais"}))  # fmt: skip
    ficam = []
    # dois momentos que se cruzam: fica o que alguem ja tinha escolhido (a risada logo depois e a reacao dele); senao, o
    # de maior nota
    for _ordem, m in sorted(out, key=lambda x: x[0]):
        if all(m["fim"] <= x["inicio"] or m["inicio"] >= x["fim"] for x in ficam):
            ficam.append(m)
    return sorted(ficam, key=lambda m: m["inicio"])


def _jogo(live: _Live) -> str:
    """O jogo da live ("" = ninguem sabe: a retrospectiva chama de "Outras lives")."""
    jogo = " ".join(str(live.fonte.get("jogo") or "").split())
    return "" if jogo.lower() == SEM_JOGO else jogo


def _perfil(live: _Live) -> dict:
    """O que o pedido ao Claude precisa saber: o jogo, o genero (do perfil da serie, se a live e de uma) e o que o dono
    ja mostrou que prefere."""
    from videos_longos import aprendizado_serie, perfil_serie

    dela = (ler_json((live.projeto or live.casa) / "projeto.json", {}) or {}).get("serie")
    serie = str(live.fonte.get("serie") or (dela.get("nome") if isinstance(dela, dict) else "") or "")
    perfil = perfil_serie.carregar(serie) if serie and perfil_serie.existe(serie) else {}
    jogo = _jogo(live) or str(perfil.get("jogo") or "")
    return {**perfil, "jogo": jogo, "aprendizado": aprendizado_serie.para_o_pedido(jogo)}


# --------------------------------------------------------------------------- estimar


def _velocidade() -> dict:
    """O que este PC ja mediu: {"escuta" (s por hora de live), "whisper" (minutos de som por minuto; None = nunca mediu),
    "claude" (s por pedido)}. Sem triagem antes, a velocidade do Whisper vem do medir_transcricao, se ele ja rodou."""
    dados = ler_json(comum.DADOS_APP / ARQ_VELOCIDADE, {}) or {}
    whisper = dados.get("whisper")
    for arq in [] if whisper else sorted(comum.DADOS_APP.glob("medicoes/*/resultado.json"), reverse=True)[:1]:
        rodadas = (ler_json(arq, {}) or {}).get("rodadas") or []
        whisper = max((float(r.get("velocidade") or 0) for r in rodadas if isinstance(r, dict)), default=0) or None
    return {"escuta": dados.get("escuta") or ESCUTA_S_POR_HORA, "whisper": whisper,
            "claude": dados.get("claude") or CLAUDE_S_POR_PEDIDO}  # fmt: skip


def _prever(lives: list, conf: dict, com_claude: bool) -> dict:
    """{"prontas", "escutar", "transcrever" (s de som), "pedidos"} do que falta fazer, sem ouvir nada."""
    fazer = [v for v in lives if not _momentos_prontos(v, com_claude)]
    escutar = falta = feito = pedidos = 0.0
    minimo = MINIMO_POR_JOGO * (conf["antes"] + conf["depois"])  # um video curto e lido quase todo
    for v in fazer:
        lida = _guardado(v, mv.ARQUIVO_JANELAS, mv.VERSAO_JANELAS)  # ja passou por uma triagem
        escutar += 0 if _guardado(v, eventos.ARQ_LEITURA, eventos.VERSAO_LEITURA) else v.duracao
        pedidos += lida.get("fonte") != "claude"
        if v.leve:
            dela = sum(b - a for a, b in _feitas(v))
            feito += dela
            falta += 0 if lida else max(0.0, min(v.duracao, max(minimo, FRACAO_PREVISTA * v.duracao)) - dela)
    return {"prontas": len(lives) - len(fazer), "escutar": escutar,
            "transcrever": max(0.0, min(conf["teto"] - feito, falta)), "pedidos": int(pedidos) if com_claude else 0}  # fmt: skip


def estimar(fontes: list, cfg: dict | None = None) -> dict:
    """Antes de comecar, para mostrar ao dono (nao ouve, nao transcreve e nao cria nada): {"lives", "horas", "prontas" (ja
    tem os momentos), "escutar_h", "transcrever_h", "pedidos" (ao Claude), "minutos" (None = este PC ainda nao foi
    medido), "texto"}. As horas e os pedidos sao previsao: quanto promete so se sabe depois de escutar."""
    cfg = cfg if cfg is not None else carregar_config()
    # a pasta da retrospectiva: a das fontes leves. Sem nenhuma (so projetos), as leves ainda nao existem
    raiz = next((Path(f["pasta"]).parent.parent for f in fontes if Path(f["pasta"]).parent.name == PASTA_LEVES), None)
    lives = _abrir(fontes, raiz or comum.PASTA_SHORTS / PASTA_LEVES)
    conf, com_claude, v = config_triagem(cfg), claude_local.disponivel(), _velocidade()
    p = _prever(lives, conf, com_claude)
    minutos = None
    if v["whisper"] or not p["transcrever"]:
        juntos = max(1, min(2, claude_local.simultaneos(cfg)))
        minutos = round(p["escutar"] / 3600 * v["escuta"] / 60 + p["transcrever"] / 60 / (v["whisper"] or 1)
                        + p["pedidos"] * v["claude"] / 60 / juntos)  # fmt: skip
    r = {"lives": len(lives), "horas": round(sum(x.duracao for x in lives) / 3600, 1), "prontas": p["prontas"],
         "escutar_h": round(p["escutar"] / 3600, 1), "transcrever_h": round(p["transcrever"] / 3600, 1),
         "pedidos": p["pedidos"], "minutos": minutos}  # fmt: skip
    return {**r, "texto": _frase(r)}


def _numero(x: float) -> str:
    return f"{x:.1f}".replace(".", ",").removesuffix(",0")


def _frase(r: dict) -> str:
    fazer = []
    if r["escutar_h"]:
        fazer.append(f"escutar {_numero(r['escutar_h'])} h")
    if r["transcrever_h"]:
        fazer.append(f"transcrever umas {_numero(r['transcrever_h'])} h (só os pontos que prometem)")
    if r["pedidos"]:
        fazer.append(f"fazer uns {r['pedidos']} pedidos ao Claude" if r["pedidos"] > 1 else "fazer 1 pedido ao Claude")
    texto = f"{r['lives']} live{'s' if r['lives'] != 1 else ''}, {_numero(r['horas'])} h de gravação"
    texto += f" ({r['prontas']} já com os momentos marcados)" if r["prontas"] else ""
    texto += ". O Studio vai " + " e ".join([", ".join(fazer[:-1]), fazer[-1]] if len(fazer) > 1 else fazer) if fazer else (
        ". Não falta analisar nada")  # fmt: skip
    if r["minutos"] is None:
        return texto + ". Ainda não dá para prever o tempo neste PC: a primeira vez mede."
    if not fazer:
        return texto + "."
    m = max(1, r["minutos"])
    return texto + f". Previsão: {f'uns {m} min' if m < 90 else f'umas {_numero(round(m / 30) / 2)} h'}."


# --------------------------------------------------------------------------- triar


class _Triagem:
    """Uma triagem do ano: as lives, os ajustes e o andamento. Os passos rodam na ordem dos metodos."""

    def __init__(self, fontes: list, raiz: Path, cfg: dict, pedir, cancelar, avisar, progresso):
        self.raiz, self.cfg, self.conf = Path(raiz), cfg, config_triagem(cfg)
        self.do_teste, self.avisar, self.parar = pedir, avisar, _Parar(cancelar)
        self.com_claude = pedir is not None or claude_local.disponivel()
        self.pedir = self._pedir if self.com_claude else None
        self.falhas, self.parou = 0, ""  # pedidos seguidos sem resposta, e o erro que fez parar de pedir
        self.lives = _abrir(fontes, self.raiz)
        self.velocidade, self.medido = _velocidade(), {}
        p, v = _prever(self.lives, self.conf, self.com_claude), self.velocidade
        self.andamento = _Andamento(progresso, escutar=p["escutar"] / 3600 * v["escuta"] + 1,
                                    transcrever=p["transcrever"] / (v["whisper"] or 1),
                                    claude=p["pedidos"] * v["claude"] / 2)  # fmt: skip

    def tentar(self, live: _Live, o_que: str, funcao, *args):
        """Um erro numa live nao para as outras: ela fica de fora, com o aviso."""
        try:
            self.parar.conferir()
            funcao(live, *args)
        except (Cancelado, claude_local.Cancelado):
            raise Cancelado() from None
        except (Exception, SystemExit) as e:  # noqa: BLE001 - SystemExit: achar_programa sem o ffmpeg
            registrar(f"triagem: {o_que} ({live.nome})", e)
            self.com_erro(live, f"não consegui {o_que} ({e})")

    def com_erro(self, live: _Live, aviso: str):
        self.avisar(f"[ERRO] {live.nome}: {aviso}")
        live.modo, live.aviso, live.momentos, live.janelas = "erro", aviso, [], []

    def prontas(self):
        """As que ja tem os momentos marcados entram direto, sem escutar nem pedir nada."""
        for live in self.lives:
            pronto = _momentos_prontos(live, self.com_claude)
            if not live.video.is_file():
                self.com_erro(live, f"não achei o vídeo {live.video.name}")
            elif pronto:
                limpos = [{k: v for k, v in m.items() if k not in ("id", "ep")} for m in pronto["momentos"]]
                preparo = ler_json(live.projeto / "analise" / "episodio_serie.json", {}) or {}
                live.casa, live.modo, live.veio_de = live.projeto, "pronto", pronto.get("fonte") or "claude"
                live.momentos = mv.com_ids(limpos, live.fonte["ep"])
                live.fim_util = float(preparo.get("fim_util") or live.duracao)

    def escutar(self):
        """Passos 1 e 2: cada live inteira, e as janelas que prometem nela (live.candidatas)."""
        from videos_longos import outro as outro_mod

        fazer = [v for v in self.lives if v.modo == "janelas"]
        outro = outro_mod.achar_outro() if fazer else None
        outro = (outro, outro_mod.info_outro(outro) if outro else None)
        total, feito, novo, inicio = sum(v.duracao for v in fazer) or 1.0, 0.0, 0.0, time.monotonic()
        for k, live in enumerate(fazer, 1):
            ja_ouvida = bool(_guardado(live, eventos.ARQ_LEITURA, eventos.VERSAO_LEITURA))
            self.andamento.andar("escutar", feito / total, f"Escutando as lives: {k} de {len(fazer)} ({live.nome})")
            self.tentar(live, "escutar esta live", self._escutar_uma, outro,
                        lambda f, antes=feito, d=live.duracao: self.andamento.andar("escutar", (antes + f * d) / total))  # fmt: skip
            feito += live.duracao
            novo += 0.0 if ja_ouvida or live.modo == "erro" else live.duracao
        self.andamento.andar("escutar", 1.0)
        if novo > 600:
            self.medido["escuta"] = (time.monotonic() - inicio) / (novo / 3600)

    def _escutar_uma(self, live: _Live, outro: tuple, ao_andar):
        if not live.duracao:
            from nucleo.video import duracao_video

            live.duracao = duracao_video(live.video)
            if not live.duracao:
                raise RuntimeError("o vídeo não abriu")
        if live.leve:
            _montar_pasta_leve(live)
        achados, volume = _escutar(live, outro, self.parar.is_set, self.avisar, ao_andar)
        escolhidos = _ja_escolhidos(live)
        por_caixa = notas(live, achados, volume, escolhidos, _do_chat(live), _do_episodio(live))
        # so com a transcricao inteira da para saber antes onde estao a intro e a despedida (na leve, o Claude ve depois)
        zonas = [] if live.leve else zn.achar(live.casa, live.duracao, _perfil(live), preparo=live.preparo)["zonas"]
        bons = pontos(live, por_caixa, achados, escolhidos, self.conf, zonas)
        live.candidatas = janelas(bons, volume, live.fim_util, self.conf)

    def escolher(self):
        """Passo 3: as melhores janelas do ano inteiro (live.janelas)."""
        fazer = [v for v in self.lives if v.modo == "janelas"]
        todas = [{"live": n, "jogo": chave_do_nome(_jogo(v)), "nova": v.leve, **j}
                 for n, v in enumerate(fazer) for j in v.candidatas]  # fmt: skip
        delas = [[] for _ in fazer]
        for k in escolher(todas, self.conf):
            delas[todas[k]["live"]].append(todas[k])
        for live, escolhidas in zip(fazer, delas):
            _fechar(live, escolhidas)
            live.veio_de = "claude" if self.com_claude else "sinais"
        self.do_ano = sorted(p["nota"] for v in fazer for j in v.janelas for p in j["pontos"])

    def ler(self):
        """Passo 4: transcreve o que falta, e o Claude le ate 2 lives ao mesmo tempo. As que ja tinham transcricao vao
        logo para ele, enquanto o Whisper trabalha nas outras."""
        ler = [v for v in self.lives if v.janelas]
        faltam = {id(v): sum(b - a for a, b in _por_transcrever(v)) for v in ler if v.leve}
        novas, total = [v for v in ler if faltam.get(id(v))], sum(faltam.values())
        self.andamento.segundos.update(transcrever=total / (self.velocidade["whisper"] or 1),
                                       claude=len(ler) * self.velocidade["claude"] / 2 if self.com_claude else 0)  # fmt: skip
        self.lidas, self.a_ler, self.tempos = 0, len(ler), []
        juntas = max(1, min(2, claude_local.simultaneos(self.cfg)))
        with ThreadPoolExecutor(max_workers=juntas) as linhas:
            try:
                pedidos = [linhas.submit(self._ler_uma, v) for v in ler if v not in novas]
                if novas:
                    _abrir_whisper(self, novas)
                feito, gasto = 0.0, 0.0
                for k, live in enumerate(novas, 1):
                    if live.modo == "erro":
                        continue
                    self.andamento.andar("transcrever", feito / total,
                                         f"Transcrevendo só o que promete: {k} de {len(novas)} ({live.nome})")  # fmt: skip
                    inicio = time.monotonic()
                    self.tentar(live, "transcrever os trechos desta live", _transcrever, self.parar,
                                lambda s, antes=feito: self.andamento.andar("transcrever", (antes + s) / total))  # fmt: skip
                    gasto += time.monotonic() - inicio
                    feito += faltam[id(live)]
                    if live.modo != "erro":
                        pedidos.append(linhas.submit(self._ler_uma, live))
                self.andamento.andar("transcrever", 1.0, "O Claude marcando os momentos" if self.com_claude else "")
                for pedido in pedidos:
                    pedido.result()
            except BaseException:
                self.parar.erro.set()  # cancelou (ou deu um erro nosso): o que esta na fila nem comeca
                linhas.shutdown(cancel_futures=True)
                raise
        if feito > 60:
            self.medido["whisper"] = feito / max(0.1, gasto)
        if self.tempos and self.do_teste is None:
            self.medido["claude"] = sum(self.tempos) / len(self.tempos)
        if self.parou:  # o aviso e um so, para todas (avisos)
            for live in ler:
                live.aviso = "" if live.veio_de == "sinais" and live.modo != "erro" else live.aviso

    def _pedir(self, pedido: str, validar):
        """Um pedido ao Claude. Falhou em CLAUDE_PAROU seguidos (acabou o limite de uso, caiu a internet): as lives que
        faltam ficam pelos sinais, sem pedir (cada uma tentaria 3 vezes, com espera), e a proxima vez so pede essas."""
        if self.parou:
            raise claude_local.ErroClaude(self.parou)
        try:
            if self.do_teste:
                resposta = self.do_teste(pedido, validar)
            else:
                modelo = mv.config_momentos(self.cfg)["modelo"]
                resposta = claude_local.pedir_json(pedido, validar, self.parar, self.avisar, modelo)
        except claude_local.Cancelado:
            raise
        except Exception as e:
            self.falhas += 1
            self.parou = str(e) if self.falhas >= CLAUDE_PAROU else ""
            raise
        self.falhas = 0
        return resposta

    def _ler_uma(self, live: _Live):
        self.tentar(live, "marcar os momentos desta live", self._marcar)
        with self.andamento.trava:
            self.lidas += 1
            parte = self.lidas / self.a_ler
        self.andamento.andar("claude", parte)
        if live.modo != "erro":
            self.avisar(f"   {live.nome}: {len(live.momentos)} momento(s) em {len(live.janelas)} trecho(s)")

    def _marcar(self, live: _Live):
        """O Claude le as janelas da live e marca os momentos (guardado janela por janela)."""
        inicio = time.monotonic()
        if live.leve and not live.surda:  # agora ha palavras nas janelas: [GRITO] e [SILENCIO 2s] saem melhores
            eventos.detectar(live.video, live.casa, self.parar.is_set, self.avisar)
        perfil = _perfil(live)
        pedacos = [{"inicio": j["inicio"], "fim": j["fim"],
                    "pista": "; ".join(dict.fromkeys(p["pista"] for p in j["pontos"] if p["pista"]))}
                   for j in live.janelas]  # fmt: skip
        episodio = {"ep": live.fonte["ep"], "titulo": live.nome, "data": live.fonte.get("data"), "do_ano": True}
        marcas = pistas.ler(live.projeto or live.casa, live.video, live.duracao, self.cfg)["marcas"]
        r = mv.marcar_janelas(live.casa, live.video, live.duracao, episodio, pedacos, perfil,
                              _pelos_sinais(live, self.do_ano, self.cfg), live.preparo, self.pedir, self.parar,
                              self.avisar, self.cfg, marcas)  # fmt: skip
        live.momentos, live.veio_de = r["momentos"], r["fonte"]
        live.aviso = r["aviso"] if self.com_claude else ""  # sem o Claude o aviso e um so, para todas (avisos)
        # o render e a revisao nao passam das zonas proibidas. Na pasta de uma live do Studio, o zonas.json e da analise
        # dela: as daqui ficam num arquivo a parte (zonas.da_fonte junta as duas)
        zn.calcular(live.casa, live.duracao, perfil, r["trechos_nao_usar"], preparo=live.preparo,
                    arquivo=zn.ARQUIVO if live.leve else zn.ARQUIVO_JANELAS)  # fmt: skip
        if r["pedidos"]:
            self.tempos.append((time.monotonic() - inicio) / r["pedidos"])

    def avisos(self) -> list:
        out, fizemos = [], [v for v in self.lives if v.modo in ("janelas", "inteiro")]
        if not self.com_claude and any(v.janelas for v in fizemos):
            out.append("Sem o Claude Code: os momentos saíram dos sons e do que já tinha sido escolhido. Com ele, a "
                       "escolha fica bem melhor.")  # fmt: skip
        if self.parou:
            quantas = sum(v.veio_de == "sinais" for v in fizemos if v.janelas)
            out.append(f"O Claude parou de responder: em {quantas} live(s) os momentos saíram só dos sons. Quando ele "
                       "voltar (o limite de uso renova sozinho em algumas horas), analise de novo: o Studio só pede o que "
                       f"faltou. O erro foi: {self.parou}")  # fmt: skip
        surdas = sum(v.surda for v in fizemos)
        if surdas:
            out.append(f"O detector de risadas e gritos não funcionou em {surdas} live(s): nelas a escolha usou só o "
                       "volume e o que já tinha sido escolhido.")  # fmt: skip
        fora = [v for v in fizemos if not v.janelas and any(j["nota"] >= NOTA_MINIMA for j in v.candidatas)]
        for grupo, limite, chave in ((True, "teto", "triagem_teto_horas"), (False, "ler", "triagem_ler_horas")):
            quantas = sum(v.leve is grupo for v in fora)
            if quantas:
                out.append(f"{quantas} live(s) tinham pontos bons mas ficaram de fora por causa do limite de "
                           f"{self.conf[limite] / 3600:g} h ({chave} no config.json). Se aumentar o limite e analisar de "
                           "novo, o que já foi feito é aproveitado.")  # fmt: skip
        return out

    def horas(self) -> dict:
        """Quanto a triagem ja escutou e transcreveu destas lives (contando o que ficou guardado de outra vez)."""
        fizemos = [v for v in self.lives if v.modo in ("janelas", "inteiro")]
        escutado = sum(v.duracao for v in fizemos)
        transcrito = sum(b - a for v in fizemos if v.leve for a, b in _feitas(v))
        return {"escutadas": round(escutado / 3600, 2), "transcritas": round(transcrito / 3600, 2)}

    def guardar_velocidade(self):
        """Quanto este PC demorou, para a previsao da proxima vez."""
        arq = comum.DADOS_APP / ARQ_VELOCIDADE
        try:
            if self.medido:
                gravar_json(arq, {**(ler_json(arq, {}) or {}), **{k: round(v, 2) for k, v in self.medido.items()}})
        except OSError as e:
            registrar("triagem: guardar a velocidade", e)


def _abrir_whisper(triagem: _Triagem, novas: list):
    """Abre o Whisper antes da primeira live: se ele nao abre, tentar de novo em cada uma levaria horas."""
    from nucleo import transcrever

    try:
        transcrever.modelo_whisper()
    except Exception as e:  # noqa: BLE001 - as lives ja transcritas seguem
        registrar("triagem: abrir o Whisper", e)
        for live in novas:
            triagem.com_erro(live, f"o Whisper não abriu ({e})")


def triar(fontes: list, raiz: Path, cfg: dict | None = None, pedir=None, cancelar=None, avisar=print,
          progresso=None) -> dict:  # fmt: skip
    """Os melhores momentos de todas as lives. fontes = [{"ep", "video", "pasta" (o projeto da live em shorts\\, ou a
    pasta leve dela), "titulo_ep", "jogo", "serie", "data", "duracao"}]; raiz = a pasta da retrospectiva;
    pedir(pedido, validar) = o Claude de teste; cancelar = um Event ou uma funcao; progresso(pct, texto).
    Devolve {"fontes": [{"ep", "pasta", "duracao", "fim_util", "modo": "pronto"|"janelas"|"inteiro"|"erro", "janelas":
    [[a, b]], "momentos" (o formato do momentos_v2), "fonte": "claude"|"sinais", "aviso"}] na ordem da entrada,
    "horas": {"escutadas", "transcritas"}, "avisos"}. Uma live com erro nao para as outras. Cancelar levanta
    autoedit.base.Cancelado; o que ja foi feito fica guardado e a proxima vez continua dali."""
    t = _Triagem(fontes, raiz, cfg if cfg is not None else carregar_config(), pedir, cancelar, avisar, progresso)
    t.prontas()
    t.escutar()
    t.escolher()
    t.ler()
    t.guardar_velocidade()
    return {"fontes": [_resposta(v) for v in t.lives], "horas": t.horas(), "avisos": t.avisos()}


def _resposta(live: _Live) -> dict:
    pasta = live.casa if live.casa.exists() else Path(live.fonte["pasta"])  # com erro, a pasta leve pode nao existir
    return {"ep": live.fonte["ep"], "pasta": pasta, "duracao": live.duracao, "fim_util": live.fim_util or live.duracao,
            "modo": live.modo, "janelas": [[round(j["inicio"], 1), round(j["fim"], 1)] for j in live.janelas],
            "momentos": live.momentos, "fonte": live.veio_de, "aviso": live.aviso}  # fmt: skip
