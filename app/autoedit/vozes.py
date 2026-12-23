# QUANTAS PESSOAS falam AO MESMO TEMPO em cada trecho escolhido (a gritaria com os amigos costuma ser o melhor da live).
# So escuta as janelas pedidas, com os mesmos modelos que pintam a legenda por pessoa (shorts/falantes.py, baixados 1 vez):
#   1. o modelo de segmentacao diz, a cada 17 ms, a chance de ter duas vozes juntas -> "juntas_s" (o sinal mais confiavel);
#   2. o reconhecedor inteiro separa quem e quem -> "vozes", "trechos" e "trocas_min" (erra mais: serve de pista).
# Aqui vale o modelo inteiro (model.onnx, vem no mesmo pacote) e nao o comprimido: com som de jogo por baixo, o comprimido
# quase nao ouve gente falando junto. Medir: testes/medir_vozes.py.
# Personagem do jogo tambem e voz: sem risada nem grito perto (analise\eventos.json) a "forca" cai ("vozes_sem_reacao").
# Se o microfone foi gravado separado e ha uma faixa so com o resto (OBS: faixas 2 e 3), "voz aqui e voz la" tambem conta.
# Guarda em analise\vozes.json. Sem internet, sem biblioteca, sem som: avisa e devolve lista vazia; nunca impede o resto.
import math
import subprocess
from bisect import bisect_right
from pathlib import Path

from autoedit import base, eventos
from autoedit.olhar_tela import Cancelado, Cancelar
from nucleo.comum import carregar_config
from nucleo.video import achar_programa, som_no_tempo

VERSAO = 1
ARQ = "vozes.json"
TAXA = 16000
JANELA_S, PASSO_S = 10.0, 5.0  # o modelo ouve 10 s por vez, de 5 em 5 s
PEDACO_S = 120.0  # janela comprida vai em pedacos (cabe na memoria e da para cancelar entre um e outro)
FIOS = 2
LIMIAR_PESSOAS = 0.95  # config "vozes_limiar_pessoas" (0,9, o da legenda, dividia uma voz em duas em 44% das cenas)
JUNTO_MINIMO = 0.1  # segundos: menos que isso e estalo
MARCA_JUNTA, MARCA_MINIMA = (
    5.0,
    0.7,
)  # a marca junta o que esta a menos de 5 s e precisa de 0,7 s de gente falando junto
PERTO = 5.0  # segundos em volta da janela em que a risada ou o grito ainda conta
FALA_MINIMA = 1.0  # menos fala que isso na janela: nem tenta separar as pessoas


# ------------------------------------------------------------------ ouvir
def _som(video: Path, faixa: int, inicio: float, dura: float):
    """Um pedaco de uma faixa de som, em 16 kHz (numpy). Depois do fim do video = vazio."""
    import numpy as np

    cmd = [achar_programa("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error", "-ss", f"{inicio:.3f}", "-i",
           str(video), "-t", f"{dura:.3f}", "-map", f"0:a:{faixa}", "-vn", "-af", som_no_tempo(TAXA), "-ac", "1",
           "-ar", str(TAXA), "-f", "s16le", "-"]  # fmt: skip
    r = subprocess.run(cmd, capture_output=True, creationflags=base.SEM_JANELA, timeout=600)
    if r.returncode != 0:
        raise RuntimeError("não consegui ler o som: " + r.stderr.decode("utf-8", "ignore").strip()[-200:])
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0


class Ouvido:
    """Os dois modelos, carregados uma vez so."""

    def __init__(self, limiar_pessoas: float = LIMIAR_PESSOAS):
        import onnxruntime
        import sherpa_onnx

        from shorts import falantes

        falantes._garantir_modelos()
        inteiro = falantes.ARQ_SEGMENTACAO.with_name("model.onnx")
        segmentacao = inteiro if inteiro.exists() else falantes.ARQ_SEGMENTACAO
        o = onnxruntime.SessionOptions()
        o.intra_op_num_threads, o.inter_op_num_threads = FIOS, 1
        self.sessao = onnxruntime.InferenceSession(str(segmentacao), o, providers=["CPUExecutionProvider"])
        self.entrada = self.sessao.get_inputs()[0].name
        cfg = sherpa_onnx.OfflineSpeakerDiarizationConfig(
            segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
                pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(
                    model=str(segmentacao), window_shift_ratio=0.5
                ),
                num_threads=FIOS,
            ),
            embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(falantes.ARQ_VOZES), num_threads=FIOS),
            clustering=sherpa_onnx.FastClusteringConfig(num_clusters=-1, threshold=limiar_pessoas),
            min_duration_on=0.3,
            min_duration_off=0.5,
        )
        if not cfg.validate():
            raise RuntimeError("os modelos de voz não abriram")
        self.pessoas = sherpa_onnx.OfflineSpeakerDiarization(cfg)

    def chances(self, som) -> tuple:
        """(chance de ter alguma voz, chance de ter duas ou mais, segundos por quadro), quadro a quadro."""
        import numpy as np

        n, passo, partes = int(JANELA_S * TAXA), int(PASSO_S * TAXA), []
        for i in range(0, max(1, math.ceil((len(som) - n) / passo) + 1) * passo, passo):
            p = som[i : i + n]
            p = np.pad(p, (0, n - len(p)))[None, None].astype(np.float32)
            partes.append(np.exp(self.sessao.run(None, {self.entrada: p})[0][0]))
        q = len(partes[0])  # 589 quadros em 10 s; 7 colunas: silencio, tres vozes sozinhas, tres pares
        dq = JANELA_S / q
        soma, vezes = np.zeros((round(len(partes) * PASSO_S / dq) + 2 * q, 7)), None
        vezes = np.zeros(len(soma))
        for k, p in enumerate(partes):
            i = round(k * PASSO_S / dq)
            soma[i : i + q] += p
            vezes[i : i + q] += 1
        media = (soma / np.maximum(1, vezes)[:, None])[: math.ceil(len(som) / TAXA / dq)]
        return 1 - media[:, 0], media[:, 4:].sum(1), dq

    def quem(self, som) -> list:
        """[(inicio, fim, numero da voz)] de cada fala, em ordem."""
        return [(float(r.start), float(r.end), int(r.speaker)) for r in self.pessoas.process(som).sort_by_start_time()]


# ------------------------------------------------------------------ as contas
def _corridas(liga, dq: float) -> list:
    """[(inicio, fim)] em segundos dos pedacos ligados, sem os estalos."""
    return [(a * dq, b * dq) for a, b in eventos._corridas(liga) if (b - a) * dq >= JUNTO_MINIMO]


def _janela(ouvido, ler, inicio: float, fim: float, resto: int | None, microfone: int | None, limiar: float, parar):
    """O que se ouve em uma janela. ler(faixa, inicio, dura) = o som."""
    juntas, trechos, vozes = [], [], 0
    t = inicio
    while t < fim - 0.05:
        parar.conferir()
        dura = min(PEDACO_S, fim - t)
        som = ler(0, t, dura)
        if len(som) < TAXA // 10:  # acabou o video
            break
        fala, duas, dq = ouvido.chances(som)
        junto = duas > limiar
        if microfone is not None and resto is not None:  # a voz dele numa faixa e outra voz na outra, na mesma hora
            dele, dos_outros = (ouvido.chances(ler(k, t, dura))[0] > 0.5 for k in (microfone, resto))
            n = min(len(junto), len(dele), len(dos_outros))
            junto[:n] |= dele[:n] & dos_outros[:n]
        corridas = _corridas(junto, dq)
        juntas += [[round(t + a, 2), round(min(fim, t + b), 2)] for a, b in corridas]
        falou = float((fala > 0.5).sum()) * dq
        ditas = ouvido.quem(som) if falou >= FALA_MINIMA else []
        nomes = {}  # as vozes em ordem de aparecer, comecando do 1
        for a, b, quem in ditas:
            trechos.append([round(t + a, 2), round(min(fim, t + b), 2), nomes.setdefault(quem, len(nomes) + 1)])
        aqui = max(len(nomes), 1 if falou >= FALA_MINIMA else 0)
        vozes = max(vozes, aqui, 2 if sum(b - a for a, b in corridas) >= 0.5 else 0)
        t += dura
    return {"inicio": round(inicio, 2), "fim": round(fim, 2), "vozes": vozes,
            "juntas_s": round(sum(b - a for a, b in juntas), 2), "trocas_min": _trocas(trechos, fim - inicio),
            "trechos": trechos, "juntas": juntas}  # fmt: skip


def _trocas(trechos: list, dura: float) -> float:
    """Quantas vezes por minuto a palavra passa de um para outro. A numeracao recomeca a cada pedaco de 2 minutos; a
    troca falsa que isso pode criar (uma por pedaco) nao muda nada."""
    trocas = sum(1 for x, y in zip(trechos, trechos[1:]) if x[2] != y[2])
    return round(trocas * 60 / dura, 1) if dura > 0 else 0.0


def forca(v: dict, sons: dict | None, cfg: dict) -> float:
    """0 a 1: quanto daquela janela e gente falando por cima. Sem risada nem grito perto (ou sem ninguem ter ouvido a
    live) vale menos: pode ser conversa de personagem do jogo."""
    dura = max(1.0, v["fim"] - v["inicio"])
    cheia = float(cfg.get("vozes_juntas_cheia") or 0.25)
    nota = min(1.0, v["juntas_s"] / dura / cheia)
    if not eventos.na_janela(sons, v["inicio"] - PERTO, v["fim"] + PERTO, eventos.REACOES):
        nota *= min(1.0, max(0.0, float(cfg.get("vozes_sem_reacao", 0.5))))
    return round(nota, 3)


def _prontas(lista: list, pasta: Path, cfg: dict) -> list:
    """A forca e feita na hora de ler: a escuta de risadas pode ter vindo depois."""
    sons = eventos.guardados(pasta)
    return [{**v, "forca": forca(v, sons, cfg)} for v in lista]


# ------------------------------------------------------------------ o que o resto do Studio usa
def _chave(v) -> tuple:
    a, b = (v["inicio"], v["fim"]) if isinstance(v, dict) else v
    return round(float(a), 1), round(float(b), 1)


def _ler(pasta: Path, video: Path, ajustes: dict | None = None) -> list:
    dados = base.cache_valido(Path(pasta) / "analise" / ARQ, Path(video), VERSAO, ajustes)
    lista = dados.get("janelas") if dados else None
    return [v for v in lista if isinstance(v, dict)] if isinstance(lista, list) else []


def guardadas(pasta: Path, video: Path) -> list:
    """As janelas ja ouvidas deste video, em ordem de tempo. Nao ouve nada."""
    return sorted(_prontas(_ler(pasta, video), Path(pasta), carregar_config()), key=lambda v: v["inicio"])


def marcas(vozes: list) -> list:
    """[(inicio, fim, "[2 VOZES]")] para a transcricao: so onde alguem falou por cima do outro de verdade (contar pessoas
    sem isso erra demais). O que esta a menos de 5 s vira uma marca so, mesmo vindo de janelas que se cruzam."""
    soltas = sorted((float(a), float(b), max(2, int(v["vozes"]))) for v in vozes for a, b in v.get("juntas") or [])
    grupos = []
    for a, b, n in soltas:
        g = grupos[-1] if grupos else None
        if g and a - g["fim"] < MARCA_JUNTA:
            g["soma"] += max(0.0, b - max(a, g["fim"]))
            g["fim"], g["n"] = max(g["fim"], b), max(g["n"], n)
        else:
            grupos.append({"inicio": a, "fim": b, "n": n, "soma": b - a})
    return [(g["inicio"], g["fim"], f"[{g['n']} VOZES]") for g in grupos if g["soma"] >= MARCA_MINIMA]


def juntas_em(vozes: list, inicio: float, fim: float) -> float:
    """Quantos segundos de gente falando junto entre dois tempos (para dar ponto a um corte dentro de uma janela)."""
    soltas = sorted((float(a), float(b)) for v in vozes for a, b in v.get("juntas") or [])
    soma, ate = 0.0, inicio
    for a, b in soltas[: bisect_right(soltas, (fim, float("inf")))]:
        a, b = max(a, ate), min(b, fim)
        soma, ate = soma + max(0.0, b - a), max(ate, b)
    return round(soma, 2)


def ao_mesmo_tempo(video: Path, janelas: list, pasta: Path, cfg: dict | None = None, cancelar=None, avisar=print,
                   progresso=None, ouvido=None) -> list:  # fmt: skip
    """janelas = [(inicio, fim)] -> uma resposta para cada, na mesma ordem:
    {"inicio", "fim", "vozes", "juntas_s", "trocas_min", "forca", "trechos": [[ini, fim, voz]], "juntas": [[ini, fim]]}.
    Deu errado = avisa e devolve []. Cancelar levanta Cancelado (o que ja foi ouvido fica guardado).
    ouvido = um Ouvido de mentira, para os testes."""
    video, pasta, cfg = Path(video), Path(pasta), cfg if cfg is not None else carregar_config()
    parar, avisar = Cancelar(cancelar), avisar or (lambda texto: None)
    if not janelas or not cfg.get("vozes_contar", True):
        return []
    try:
        return _ouvir(video, janelas, pasta, cfg, parar, avisar, progresso, ouvido)
    except Cancelado:
        raise
    except (Exception, SystemExit) as e:  # noqa: BLE001 - SystemExit: achar_programa sem o ffmpeg
        from nucleo.registro import registrar

        registrar("vozes: não consegui contar quem fala junto", e)
        avisar(f"[AVISO] Não consegui ver onde vocês falam ao mesmo tempo ({str(e)[:160]}). O resto segue normal.")
        return []


def _ouvir(video: Path, janelas: list, pasta: Path, cfg: dict, parar, avisar, progresso, ouvido) -> list:
    limiar = float(cfg.get("vozes_limiar_junto", 0.3))
    pessoas = float(cfg.get("vozes_limiar_pessoas") or LIMIAR_PESSOAS)
    microfone = (eventos.guardados(pasta, video) or {}).get("microfone")
    faixas = eventos._faixas_de_som(video)[0]
    if not faixas:
        avisar("[AVISO] Este vídeo não tem som: não dá para ouvir quem fala junto.")
        return []
    # a faixa que tem so o resto (jogo + Discord): so com a mistura na 1a, o microfone numa e UMA outra
    outras = [k for k in range(1, faixas) if k != microfone]
    resto = outras[0] if microfone and len(outras) == 1 else None
    ajustes = {"limiar": limiar, "pessoas": pessoas, "microfone": microfone, "resto": resto}
    ouvidas = {_chave(v): v for v in _ler(pasta, video, ajustes)}
    pedidas = [(max(0.0, float(a)), float(b)) for a, b in janelas]
    faltam = list(dict.fromkeys(j for j in pedidas if _chave(j) not in ouvidas))
    total, feito = sum(max(0.0, b - a) for a, b in faltam) or 1.0, 0.0
    if faltam:
        parar.conferir()
        ouvido = ouvido or Ouvido(pessoas)
    for a, b in faltam:
        ouvidas[_chave((a, b))] = _janela(ouvido, lambda faixa, t, dura: _som(video, faixa, t, dura), a, b, resto,
                                          microfone, limiar, parar)  # fmt: skip
        feito += max(0.0, b - a)
        lista = sorted(ouvidas.values(), key=lambda v: v["inicio"])
        base.gravar_cache(base.pasta_analise(pasta) / ARQ, video, VERSAO, {"janelas": lista}, ajustes)
        if progresso:
            progresso(min(1.0, feito / total))
    return _prontas([ouvidas[_chave(j)] for j in pedidas], pasta, cfg)
