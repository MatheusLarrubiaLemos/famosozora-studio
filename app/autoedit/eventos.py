# Os "ouvidos" do Studio: escuta a live e marca RISADA, GRITO, SUSTO, SILENCIO e SILENCIO QUE ESTOURA, com hora e forca.
# Quem usa: a escolha dos momentos (serie, Shorts, episodio, retrospectiva) e os efeitos do video.
#
# Como funciona (uma leitura so do som, aos pedacos: a live de 9 h nunca fica inteira na memoria):
#   1. um modelo pequeno que reconhece sons (CED-tiny, 28 MB, baixado uma vez) ouve janelas de 2 s, uma a cada 1 s, e da
#      uma nota (0 a 1) para cada tipo de som. Na mesma leitura sai o volume a cada 0,1 s;
#   2. as notas viram eventos: comeca quando a nota passa do limiar e so acaba quando cai para a metade dele;
#   3. o grito tambem e procurado na VOZ DELE CONTRA ELA MESMA: a fala muito acima da media movel dela (alguns minutos).
#      Nunca volume absoluto: jogo alto nao pode virar grito;
#   4. silencio = sem fala e com som baixo. Silencio que estoura = som baixo e, de repente, um salto forte. Se ele reage
#      logo depois do salto (grito ou puxada de ar), isso vira um susto.
# Cada evento: {"tipo", "inicio", "fim", "forca" (0 a 1), "classe" (o que o modelo ouviu), "sinais": ["modelo", "voz"]}.
#
# Guardado em <projeto>\analise\: eventos_leitura.json (o que o modelo ouviu: demora) e eventos.json (os eventos: e so
# conta). Mudar um limiar no config.json refaz so a conta. O que falhar avisa e devolve None: o Studio segue sem isto.
#
# Uso: python -m autoedit.eventos <pasta do projeto>
import base64
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
from bisect import bisect_left, bisect_right
from pathlib import Path

from autoedit import proxy
from autoedit.base import PASSO, SEM_JANELA, Cancelado, cache_valido, gravar_cache, ler_cru, pasta_analise
from nucleo.comum import DADOS_APP, carregar_config, ler_json, rodar, tempo_txt
from nucleo.video import achar_programa, som_no_tempo

VERSAO_LEITURA = 1  # mudou o que o modelo ouve ou o que fica guardado: precisa escutar a live de novo
VERSAO = 1  # mudou so a conta que transforma a leitura em eventos: refaz rapido
ARQ_LEITURA = "eventos_leitura.json"
ARQ_EVENTOS = "eventos.json"

# --------------------------------------------------------------------------- o modelo
NOME_MODELO = "sherpa-onnx-ced-tiny-audio-tagging-2024-04-19"
URL_MODELO = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/audio-tagging-models/{NOME_MODELO}.tar.bz2"
SHA_PACOTE = "84baf315b57d61aa69480c4fee878dab54cbc7be3e877db334e65d8b087e23c3"
ARQ_MODELO, ARQ_CLASSES = "model.int8.onnx", "class_labels_indices.csv"
SHA_ARQUIVOS = {
    ARQ_MODELO: "73aa22e783115f6a4ae169b36089907e07d0fd44795595eddea9c1bfc74cc945",
    ARQ_CLASSES: "cdd1049833c4b86127c2773ac0d14a2754b6a6d0d1798002ed5c66e699708429",
}
PASTA_MODELO = DADOS_APP / "modelos" / "sons"
FIOS = 2  # nucleos do processador (medido: com 4 nao fica mais rapido)
_trava_modelo = threading.Lock()

# --------------------------------------------------------------------------- o que se procura
TAXA = 16000  # amostras por segundo (o que o modelo espera)
POR_QUADRO = int(TAXA * PASSO)  # amostras em cada medida de volume (0,1 s)
# As classes do modelo que interessam (ele tem 527), pelo NOME que esta no CSV dele. A nota do tipo e a SOMA das
# classes: medido em testes/medir_eventos.py, acha mais risadas que olhar so a maior.
GRUPOS = {
    "risada": ("Laughter", "Baby laughter", "Giggle", "Snicker", "Belly laugh", "Chuckle, chortle"),
    "grito": ("Shout", "Bellow", "Whoop", "Yell", "Battle cry", "Children shouting", "Screaming"),
    "susto": ("Gasp",),
    "comemoracao": ("Cheering", "Applause"),
    "choro": ("Crying, sobbing",),
    "fala": ("Speech", "Male speech, man speaking", "Female speech, woman speaking", "Child speech, kid speaking",
             "Conversation", "Narration, monologue"),
    "estouro": ("Explosion", "Gunshot, gunfire", "Machine gun", "Fusillade", "Artillery fire", "Cap gun", "Fireworks",
                "Firecracker", "Burst, pop", "Eruption", "Boom", "Bang", "Smash, crash"),
}  # fmt: skip
COLUNA = {nome: k for k, nome in enumerate(GRUPOS)}
TIPOS = ("risada", "grito", "susto", "comemoracao", "choro", "silencio", "silencio_explosao")

# --------------------------------------------------------------------------- ajustes que nao estao no config.json
MAIOR = 60.0  # nenhum evento passa disso (um silencio de 3 min vira 3 seguidos): e o que deixa a busca ser rapida
JUNTA = 1.0  # dois eventos do mesmo tipo com ate 1 s entre eles sao um so
MUDO = 0.15  # janela que nao passa disso (-51 dB) nem vai ao modelo
FALA_DO_MODELO = 0.5  # sem transcricao: nota de fala a partir da qual conta como fala
PALAVRA_MAX = 2.0  # uma "palavra" maior que isso e erro de tempo da transcricao


class Modelo:
    """O modelo que reconhece sons. Modelo(pasta).ouvir(audio) -> a nota (0 a 1) de cada classe de .nomes."""

    def __init__(self, pasta: Path):
        import sherpa_onnx

        with open(Path(pasta) / ARQ_CLASSES, encoding="utf-8", newline="") as f:
            self.nomes = [linha["display_name"] for linha in csv.DictReader(f)]
        cfg = sherpa_onnx.AudioTaggingConfig(
            model=sherpa_onnx.AudioTaggingModelConfig(ced=str(Path(pasta) / ARQ_MODELO), num_threads=FIOS),
            labels=str(Path(pasta) / ARQ_CLASSES),
            top_k=len(self.nomes),
        )
        if not cfg.validate():
            raise RuntimeError("os arquivos do modelo de sons não estão completos")
        self._marcador = sherpa_onnx.AudioTagging(cfg)

    def ouvir(self, audio):
        import numpy as np

        s = self._marcador.create_stream()
        s.accept_waveform(TAXA, audio)
        notas = np.zeros(len(self.nomes), dtype=np.float32)
        for e in self._marcador.compute(s, len(self.nomes)):
            notas[e.index] = e.prob
        return notas


def _sha256(arq: Path) -> str:
    conta = hashlib.sha256()
    with open(arq, "rb") as f:
        while pedaco := f.read(1 << 20):
            conta.update(pedaco)
    return conta.hexdigest()


def _garantir_modelo() -> Path:
    """A pasta com o modelo inteiro. Na primeira vez baixa (28 MB), confere o sha256 e so entao extrai, numa pasta
    temporaria: se a internet cair no meio, nao sobra modelo pela metade."""
    from shorts.falantes import _baixar

    with _trava_modelo:
        if all((PASTA_MODELO / n).exists() and _sha256(PASTA_MODELO / n) == sha for n, sha in SHA_ARQUIVOS.items()):
            return PASTA_MODELO
        PASTA_MODELO.mkdir(parents=True, exist_ok=True)
        temp = Path(tempfile.mkdtemp(prefix="baixando_", dir=PASTA_MODELO))
        try:
            pacote = temp / "detector_de_sons.tar.bz2"
            _baixar(URL_MODELO, pacote)
            if _sha256(pacote) != SHA_PACOTE:
                raise RuntimeError("o modelo de sons baixado veio diferente do esperado")
            with tarfile.open(pacote) as t:
                for nome in SHA_ARQUIVOS:
                    t.extract(f"{NOME_MODELO}/{nome}", temp, filter="data")
            for nome, sha in SHA_ARQUIVOS.items():
                if _sha256(temp / NOME_MODELO / nome) != sha:
                    raise RuntimeError("o modelo de sons não abriu direito")
                (temp / NOME_MODELO / nome).replace(PASTA_MODELO / nome)
        finally:
            shutil.rmtree(temp, ignore_errors=True)
        return PASTA_MODELO


def _carregar_modelo():
    """O modelo pronto para ouvir (os testes trocam esta funcao por um de mentira)."""
    return Modelo(_garantir_modelo())


# --------------------------------------------------------------------------- 1. escutar


class _Escuta:
    """Recebe o som aos pedacos: mede o volume a cada 0,1 s e passa cada janela pelo modelo.
    canais = 1 (a mistura) ou 2 (a mistura e o microfone dele: o modelo ouve so o microfone)."""

    def __init__(self, modelo, janela: float, passo: float, canais: int = 1, ao_andar=None):
        import numpy as np

        self.np, self.modelo, self.canais, self.ao_andar = np, modelo, canais, ao_andar
        self.n_janela, self.n_passo = int(round(janela * TAXA)), int(round(passo * TAXA))
        self.indices = [np.array([modelo.nomes.index(c) for c in classes if c in modelo.nomes], dtype=int)
                        for classes in GRUPOS.values()]  # fmt: skip
        self.volumes, self.notas, self.classes = [], [], []
        self.voz = np.zeros(0, dtype=np.float32)
        self.quadros = 0

    def receber(self, cru: bytes):
        np = self.np
        som = np.frombuffer(cru, dtype="<i2").astype(np.float32).reshape(-1, self.canais) / 32768.0
        energia = np.sqrt((som.reshape(-1, POR_QUADRO, self.canais) ** 2).mean(axis=1)) + 1e-9
        volume = np.clip((20 * np.log10(energia) + 60) / 60, 0.0, 1.0)  # a mesma conta do sinais_audio.py
        self.volumes.append(np.round(volume * 255).astype(np.uint8))
        self.quadros += len(volume)
        self.voz = np.concatenate([self.voz, som[:, -1]])
        while len(self.voz) >= self.n_janela:
            self._ouvir(self.voz[: self.n_janela])
            self.voz = self.voz[self.n_passo :]
        if self.ao_andar:
            self.ao_andar(self.quadros * PASSO)

    def terminar(self):
        """O restinho do fim (menor que uma janela) e ouvido com silencio completando."""
        sobra = len(self.voz) - (self.n_janela - self.n_passo if self.notas else 0)
        if sobra > TAXA // 4:
            self._ouvir(self.np.pad(self.voz, (0, self.n_janela - len(self.voz))))

    def _ouvir(self, janela):
        np = self.np
        notas, classes = np.zeros(len(GRUPOS), np.uint8), np.zeros(len(GRUPOS), np.uint8)
        if 20 * np.log10(float(np.abs(janela).max()) + 1e-9) > MUDO * 60 - 60:
            todas = self.modelo.ouvir(janela.copy())
            for k, quais in enumerate(self.indices):
                if len(quais):
                    notas[k] = round(min(1.0, float(todas[quais].sum())) * 255)
                    classes[k] = int(todas[quais].argmax())
        self.notas.append(notas)
        self.classes.append(classes)

    def resultado(self) -> dict:
        np = self.np
        volumes = np.concatenate(self.volumes) if self.volumes else np.zeros((0, self.canais), np.uint8)
        return {
            "duracao": round(self.quadros * PASSO, 1),
            "janela": self.n_janela / TAXA,
            "passo": self.n_passo / TAXA,
            "notas": _texto(self.notas),
            "classes": _texto(self.classes),
            "volume": _texto(volumes[:, 0]),
            "volume_voz": _texto(volumes[:, 1]) if self.canais > 1 else None,
        }


def _texto(numeros) -> str:
    """Lista de numeros de 0 a 255 em base64 (uma live de 9 h cabe em menos de 1 MB)."""
    import numpy as np

    return base64.b64encode(np.asarray(numeros, dtype=np.uint8).tobytes()).decode("ascii")


def _numeros(texto):
    import numpy as np

    return np.frombuffer(base64.b64decode(texto or ""), dtype=np.uint8)


def _faixas_de_som(video: Path) -> tuple:
    """(quantas faixas de som o video tem, duracao em segundos). Video estragado = (0, 0)."""
    r = subprocess.run(
        [achar_programa("ffprobe"), "-v", "error", "-select_streams", "a", "-show_entries",
         "stream=index:format=duration", "-of", "json", str(video)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=SEM_JANELA)  # fmt: skip
    try:
        dados = json.loads(r.stdout or "{}")
        return len(dados.get("streams") or []), float((dados.get("format") or {}).get("duration") or 0)
    except ValueError:
        return 0, 0.0


def _ler_som(fonte: Path, faixa: int | None, ao_ler, cancelar=None):
    """Entrega o som em 16 kHz aos pedacos. faixa = a faixa do microfone (vem junto, no segundo canal)."""
    cmd = [achar_programa("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error", "-i", str(fonte)]
    if faixa is None:
        cmd += ["-map", "0:a:0", "-vn", "-af", som_no_tempo(TAXA), "-ac", "1"]
    else:
        um = f"{som_no_tempo(TAXA)},aformat=channel_layouts=mono"
        cmd += ["-filter_complex", f"[0:a:0]{um}[a];[0:a:{faixa}]{um}[b];[a][b]amerge=inputs=2[som]", "-map", "[som]"]
    cmd += ["-ar", str(TAXA), "-f", "s16le", "-"]
    ler_cru(cmd, POR_QUADRO * 2 * (1 if faixa is None else 2), ao_ler, cancelar)


def _amostras(video: Path, faixas: int, duracao: float):
    """12 pedacos de 6 s espalhados pelo video, com todas as faixas de som lado a lado: [amostras x faixas]."""
    import numpy as np

    um = "".join(f"[0:a:{k}]aresample={TAXA},aformat=channel_layouts=mono[f{k}];" for k in range(faixas))
    filtro = um + "".join(f"[f{k}]" for k in range(faixas)) + f"amerge=inputs={faixas}[som]"
    for ponto in range(12):
        t = max(0.0, duracao * (0.05 + 0.9 * ponto / 11) - 3)
        cmd = [achar_programa("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error", "-ss", f"{t:.2f}", "-t", "6",
               "-i", str(video), "-filter_complex", filtro, "-map", "[som]", "-ac", str(faixas), "-f", "s16le", "-"]  # fmt: skip
        pedaco = subprocess.run(cmd, capture_output=True, creationflags=SEM_JANELA).stdout
        som = np.frombuffer(pedaco[: len(pedaco) // (2 * faixas) * 2 * faixas], dtype="<i2")
        yield som.astype(np.float32).reshape(-1, faixas) / 32768.0


def faixa_do_microfone(video: Path, modelo=None) -> int | None:
    """A faixa de som (0, 1, 2...) que e so a voz dele, quando o OBS gravou o microfone separado. None = usar a mistura.
    So escolhe com certeza: em 12 pedacos espalhados pelo video,
      - a faixa tem som em pelo menos 6 janelas, em 9 de cada 10 delas o modelo ouve voz e em nenhuma ouve jogo (musica
        ou estouro);
      - alguma OUTRA faixa tem som de jogo (senao sao so copias da mesma mistura num video sem jogo);
      - e e a unica assim (microfone e amigos do Discord em faixas separadas: nao da para saber qual e ele)."""
    import numpy as np

    faixas, duracao = _faixas_de_som(video)
    if faixas < 2 or not duracao:
        return None
    modelo = modelo or _carregar_modelo()
    de_voz = [modelo.nomes.index(c) for t in ("fala", "grito", "risada", "choro", "susto") for c in GRUPOS[t]
              if c in modelo.nomes]  # fmt: skip
    de_jogo = [modelo.nomes.index(c) for c in ("Music", "Video game music", *GRUPOS["estouro"]) if c in modelo.nomes]
    com_som, com_voz, com_jogo = np.zeros(faixas), np.zeros(faixas), np.zeros(faixas)
    for som in _amostras(Path(video), faixas, duracao):
        for a in range(0, len(som) - 2 * TAXA + 1, 2 * TAXA):
            for k in range(faixas):
                janela = som[a : a + 2 * TAXA, k].copy()
                if np.sqrt((janela**2).mean()) < 0.0056:  # abaixo de -45 dB: ruido do microfone aberto
                    continue
                notas = modelo.ouvir(janela)
                com_som[k] += 1
                com_voz[k] += notas[de_voz].sum() >= 0.4
                com_jogo[k] += notas[de_jogo].sum() >= 0.2
    so_voz = [k for k in range(faixas) if com_som[k] >= 6 and com_voz[k] >= 0.9 * com_som[k] and not com_jogo[k]]
    if len(so_voz) != 1 or not any(com_jogo[k] >= 0.3 * com_som[k] > 0 for k in range(faixas) if k != so_voz[0]):
        return None
    return so_voz[0]


# --------------------------------------------------------------------------- 2. da leitura para os eventos


def _corridas(liga) -> list:
    """[(a, b)] de cada sequencia seguida de verdadeiros (b fica de fora)."""
    import numpy as np

    d = np.diff(np.concatenate(([0], np.asarray(liga, dtype=np.int8), [0])))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist()))


def agrupar(notas, janela: float, passo: float, entra: float, sai: float | None = None, junta: float = JUNTA) -> list:
    """Junta as janelas vizinhas: [(inicio, fim, pico, janela do pico)]. Comeca onde a nota passa de `entra` e vai ate
    cair abaixo de `sai` (metade), para um evento nao picotar. Cada janela responde so pelo pedaco do meio dela."""
    sai = entra / 2 if sai is None else sai
    borda, out = (janela - passo) / 2, []
    for a, b in _corridas(notas >= sai):
        k = a + int(notas[a:b].argmax())
        if notas[k] < entra:
            continue
        ini, fim, pico = a * passo + (borda if a else 0.0), b * passo + borda, float(notas[k])
        if out and ini - out[-1][1] <= junta:
            antes = out[-1]
            out[-1] = (antes[0], fim, max(antes[2], pico), antes[3] if antes[2] >= pico else k)
        else:
            out.append((ini, fim, pico, k))
    return out


def _media_movel(nivel, quais, metade: int, alto: int = 75, minimo: int = 100, passo: int = 100) -> tuple:
    """(mediana, percentil `alto`) do nivel em volta de cada quadro: so os quadros `quais`, num raio de `metade` quadros.
    Conta feita a cada 10 s e ligada por retas (nao e "cada quadro contra todos"). Pouco som = (None, None)."""
    import numpy as np

    onde = np.flatnonzero(quais)
    if len(onde) < minimo:
        return None, None
    centros = np.arange(0, len(nivel) + passo, passo)
    inicio, fim = np.searchsorted(onde, centros - metade), np.searchsorted(onde, centros + metade)
    dois = np.zeros((len(centros), 2))
    for k, (a, b) in enumerate(zip(inicio.tolist(), fim.tolist())):
        if b - a < minimo:  # quase nao falou nesses minutos: usa a fala mais perto
            a = max(0, min((a + b) // 2 - minimo // 2, len(onde) - minimo))
            b = a + minimo
        dois[k] = np.percentile(nivel[onde[a:b]], (50, alto))
    todos = np.arange(len(nivel))
    return np.interp(todos, centros, dois[:, 0]), np.interp(todos, centros, dois[:, 1])


def _piso(volume_db, raio: int = 15):
    """O som de fundo em volta de cada quadro (o quinto mais baixo de 3 s): a voz tem respiros, o jogo alto nao."""
    import numpy as np

    beirada = np.pad(volume_db.astype(np.float32), raio, mode="edge")
    vizinhos = np.lib.stride_tricks.sliding_window_view(beirada, 2 * raio + 1)
    return np.partition(vizinhos, int(0.2 * 2 * raio), axis=1)[:, int(0.2 * 2 * raio)]


def _mascara_da_fala(palavras: list, notas_fala, janela: float, passo: float, total: int):
    """Em que quadros de 0,1 s ele esta falando: pelas palavras da transcricao; sem elas, pela nota do modelo."""
    import numpy as np

    fala = np.zeros(total, dtype=bool)
    if palavras:
        for i, f in palavras:
            fala[max(0, int(i / PASSO)) : max(0, int(min(f, i + PALAVRA_MAX) / PASSO) + 1)] = True
    else:
        for a, b in _corridas(notas_fala >= FALA_DO_MODELO):
            fala[int((a * passo + (janela - passo) / 2) / PASSO) : int((b * passo + (janela - passo) / 2) / PASSO)] = (
                True
            )
    return fala


def _voz_contra_ela(volume_db, fala, tem_voz, aj: dict):
    """Quantos dB a voz esta ACIMA DO GRITO MINIMO em cada quadro (0 = no limite de ser grito; -99 = nao da para saber).
    A referencia e a media movel dela mesma (sons_media_min minutos). So vale onde a transcricao diz que ha fala, o
    modelo ouve voz (e nao tiroteio: `tem_voz`) e a voz se destaca do fundo: assim jogo alto nao vira grito."""
    import numpy as np

    vale, destaque = fala & tem_voz, aj["grito_destaque_db"]
    raio = np.ones(21)  # a energia media de 2 s: uma palavra mais forte sozinha nao e grito
    quantos = np.convolve(fala.astype(float), raio, "same")
    energia = np.convolve(np.where(fala, 10 ** (volume_db / 10), 0.0), raio, "same") / np.maximum(quantos, 1)
    nivel = 10 * np.log10(energia + 1e-9)
    media, forte = _media_movel(nivel, vale, int(aj["media_min"] * 60 / PASSO / 2))
    if media is None:
        return None
    desvio = (forte - media) / 0.6745  # o quanto a voz dele costuma passar da media
    acima = nivel - media - np.maximum(aj["grito_desvios"] * np.maximum(desvio, 1.5), aj["grito_db"])
    alto = _juntar_corridas(_corridas(fala & (acima >= 0)), 6, 1)
    acima = np.where(vale & (nivel - _piso(volume_db) >= destaque), acima, -99.0)
    for a, b in alto:  # o trecho alto inteiro tambem precisa ter respiros: jogo que ficou alto por 20 s nao tem
        meio = (a + b) // 2
        pedaco = volume_db[max(0, min(a, meio - 15)) : max(b, meio + 15)]
        if nivel[a:b].max() - np.percentile(pedaco, 20) < destaque:
            acima[a:b] = -99.0
    return acima


def _juntar_corridas(corridas: list, buraco: int, minimo: int) -> list:
    out = []
    for a, b in corridas:
        if out and a - out[-1][1] <= buraco:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return [(a, b) for a, b in out if b - a >= minimo]


def _evento(tipo: str, inicio: float, fim: float, forca: float, classe=None, sinais=(), **mais) -> dict:
    return {"tipo": tipo, "inicio": round(inicio, 2), "fim": round(max(fim, inicio + PASSO), 2),
            "forca": round(min(1.0, max(0.0, forca)), 2), "classe": classe, "sinais": list(sinais), **mais}  # fmt: skip


def _gritos(notas, classe_de, acima, aj: dict) -> list:
    """Junta os dois jeitos de achar grito. Os dois concordam = forca maior; so um = forca menor (o modelo sozinho pode
    ter ouvido um grito do JOGO; a voz sozinha pode ser so ele animado)."""
    janela, passo, lim = aj["janela"], aj["passo"], aj["limiar_grito"]
    achados = []  # (inicio, fim, nota do modelo, dB acima, classe)
    pelo_modelo = agrupar(notas, janela, passo, lim) if lim > 0 else []
    for ini, fim, pico, k in pelo_modelo:
        trecho = acima[int(ini / PASSO) : int(fim / PASSO) + 1] if acima is not None else ()
        db = float(trecho.max()) if len(trecho) else -99.0
        achados.append([ini, fim, pico, db if db >= -aj["grito_db"] / 2 else -99.0, classe_de(k)])
    if acima is not None:
        for a, b in _juntar_corridas(_corridas(acima >= 0), 6, 4):
            k0, k1 = max(0, int((a * PASSO - janela) / passo) + 1), int(b * PASSO / passo) + 1
            k = k0 + int(notas[k0:k1].argmax()) if len(notas[k0:k1]) else 0
            pico = float(notas[k]) if len(notas) else 0.0
            ouviu = lim > 0 and pico >= lim / 2
            achados.append([a * PASSO, b * PASSO, pico if ouviu else 0.0, float(acima[a:b].max()),
                            classe_de(k) if ouviu else None])  # fmt: skip
    achados.sort(key=lambda x: x[0])
    juntos = []
    for g in achados:
        if juntos and g[0] - juntos[-1][1] <= JUNTA / 2:
            j = juntos[-1]
            j[1], j[2], j[3], j[4] = max(j[1], g[1]), max(j[2], g[2]), max(j[3], g[3]), j[4] or g[4]
        else:
            juntos.append(g)
    out = []
    for ini, fim, pico, db, classe in juntos:
        voz = min(1.0, max(0.0, 0.5 + db / 12)) if db > -99 else 0.0  # no limite = 0,5; 6 dB acima dele = 1
        sinais = (["modelo"] if pico > 0 else []) + (["voz"] if voz > 0 else [])
        forca = 1 - (1 - pico) * (1 - voz) if len(sinais) > 1 else 0.6 * max(pico, voz)
        out.append(_evento("grito", ini, fim, forca, classe, sinais))
    return out


def _silencios_e_saltos(volume_db, fala, aj: dict) -> list:
    """Silencio (sem fala e som baixo) e silencio que estoura (som baixo e, em ate 0,3 s, um salto que passa do
    normal da live). O "normal" e a media movel do som daqueles minutos ou a da fala dele, a que for maior."""
    import numpy as np

    total, metade = len(volume_db), int(aj["media_min"] * 60 / PASSO / 2)
    normal, _ = _media_movel(volume_db, volume_db > 6, metade)
    if normal is None:
        return []
    soma, daqui = np.concatenate(([0.0], np.cumsum(10 ** (volume_db / 10)))), np.arange(total)
    ate = np.minimum(daqui + 5, total)
    meio_segundo = 10 * np.log10((soma[ate] - soma[daqui]) / (ate - daqui))  # energia media do 0,5 s seguinte
    da_fala, fala_forte = _media_movel(meio_segundo, fala, metade, alto=90)
    if da_fala is None:
        fala_forte = _media_movel(meio_segundo, volume_db > 6, metade, alto=90)[1]
    else:
        normal = np.maximum(normal, da_fala)
    # estouro = bem acima do normal E acima ate dos momentos mais fortes da fala (voltar a falar nao e estouro)
    estouro = np.maximum(normal + aj["explosao_db"], fala_forte + 3)
    baixo = volume_db <= np.maximum(normal - aj["silencio_db"], 10.0)
    out = []
    for a, b in _juntar_corridas(_corridas(baixo & ~fala), 2, int(round(aj["silencio_s"] / PASSO))):
        out.append(_evento("silencio", a * PASSO, b * PASSO, (b - a) * PASSO / 8, None, ["volume"]))
    for a, b in _juntar_corridas(_corridas(baixo), 2, 15):
        acima = float((meio_segundo - estouro)[b : b + 4].max()) if b < total else -99.0
        if acima < 0:
            continue
        alto = volume_db[b : b + 30] >= normal[b : b + 30]
        fim = b + max([5] + [z for _, z in _corridas(alto)][:1])  # ate o som voltar ao normal (no maximo 3 s)
        out.append(_evento("silencio_explosao", b * PASSO, min(fim, total) * PASSO,
                           0.5 + acima / 20, None, ["volume"],
                           silencio=round((b - a) * PASSO, 1)))  # fmt: skip
    return out


def _sustos(saltos: list, gritos: list, puxadas: list) -> list:
    """Susto = o som estourou depois de um silencio E ele reagiu em ate 2 s (gritou ou puxou o ar)."""
    reacoes = sorted([(g["inicio"], g["fim"], g["forca"], "grito") for g in gritos]
                     + [(i, f, p, "ar") for i, f, p, _ in puxadas])  # fmt: skip
    comecos, out = [r[0] for r in reacoes], []
    for s in saltos:
        t = s["inicio"]  # a media de 2 s da voz pode adiantar o comeco do grito em ate 1 s
        logo = reacoes[bisect_left(comecos, t - 1.0) : bisect_right(comecos, t + 2.0)]
        logo = [r for r in logo if r[1] >= t]
        if logo:
            r = max(logo, key=lambda x: x[2])
            forca = 1 - (1 - s["forca"] / 2) * (1 - r[2])
            out.append(_evento("susto", t, max(t + 0.5, r[1]), forca, None, ["silencio_explosao", r[3]]))
    return out


def _em_pedacos(e: dict, duracao: float) -> list:
    """Evento maior que MAIOR vira varios seguidos (assim na_janela sabe ate onde procurar). Nada passa do fim."""
    e = {**e, "fim": round(min(e["fim"], max(duracao, e["inicio"] + PASSO)), 2)}
    out, ini = [], e["inicio"]
    while e["fim"] - ini > MAIOR:
        out.append({**e, "inicio": round(ini, 2), "fim": round(ini + MAIOR, 2)})
        ini += MAIOR
    return out + [{**e, "inicio": round(ini, 2)}]


def calcular(leitura: dict, palavras: list, aj: dict) -> list:
    """Transforma a leitura (notas do modelo e volume) na lista de eventos, em ordem de inicio. So conta."""
    import numpy as np

    janela, passo = leitura["janela"], leitura["passo"]
    notas = _numeros(leitura["notas"]).reshape(-1, len(GRUPOS)).astype(np.float32) / 255
    classes = _numeros(leitura["classes"]).reshape(-1, len(GRUPOS))
    volume = _numeros(leitura["volume"]).astype(np.float64) / 255 * 60  # em dB: 0 = -60 dB, 60 = o maximo
    volume_voz = _numeros(leitura["volume_voz"]).astype(np.float64) / 255 * 60 if leitura.get("volume_voz") else volume
    if not len(notas):
        return []

    def coluna(tipo):
        return notas[:, COLUNA[tipo]]

    def classe_de(tipo):
        return lambda k: GRUPOS[tipo][int(classes[k, COLUNA[tipo]])]

    eventos = []
    for tipo in ("risada", "comemoracao", "choro"):
        if aj[f"limiar_{tipo}"] > 0:
            for ini, fim, pico, k in agrupar(coluna(tipo), janela, passo, aj[f"limiar_{tipo}"]):
                eventos.append(_evento(tipo, ini, fim, pico, classe_de(tipo)(k), ["modelo"]))
    fala = _mascara_da_fala(palavras, coluna("fala"), janela, passo, len(volume))
    if palavras and leitura.get("volume_voz"):  # so o microfone dele: "AAAAH" (que nao vira palavra) tambem e voz
        fala |= _mascara_da_fala([], coluna("fala") + coluna("grito"), janela, passo, len(volume))
    acima = None
    if palavras:  # sem a transcricao nao da para saber quando ele fala: o grito fica so com o modelo
        qual = np.clip(np.round((np.arange(len(volume)) * PASSO - janela / 2) / passo).astype(int), 0, len(notas) - 1)
        tem_voz = ((coluna("fala") + coluna("grito")) >= 0.5) & (coluna("estouro") < 0.1)
        acima = _voz_contra_ela(volume_voz, fala, tem_voz[qual], aj)
    gritos = _gritos(coluna("grito"), classe_de("grito"), acima, aj)
    quietos = _silencios_e_saltos(volume, fala, aj)
    puxadas = agrupar(coluna("susto"), janela, passo, aj["limiar_susto"]) if aj["limiar_susto"] > 0 else []
    sustos = _sustos([e for e in quietos if e["tipo"] == "silencio_explosao"], gritos, puxadas)
    eventos = [p for e in eventos + gritos + quietos + sustos for p in _em_pedacos(e, leitura["duracao"])]
    eventos.sort(key=lambda e: (e["inicio"], e["fim"]))
    return eventos


# --------------------------------------------------------------------------- 3. o que os outros modulos chamam


def _ajustes(cfg: dict, faixa: int | None) -> tuple:
    """(o que muda a escuta, o que muda a conta): cada um vai no seu arquivo guardado."""
    janela = min(10.0, max(0.5, float(cfg["sons_janela"])))
    passo = min(janela, max(0.25, float(cfg["sons_passo"])))
    escuta = {"modelo": NOME_MODELO, "janela": round(janela, 2), "passo": round(passo, 2), "microfone": faixa}
    conta = {k: round(float(cfg[f"sons_{k}"]), 3) for k in (
        "limiar_risada", "limiar_grito", "limiar_susto", "limiar_comemoracao", "limiar_choro", "grito_db",
        "grito_desvios", "grito_destaque_db", "media_min", "silencio_s", "silencio_db", "explosao_db")}  # fmt: skip
    return escuta, conta


def _da_transcricao(pasta: Path) -> list:
    """[tamanho, data] da transcricao: transcreveu de novo = as palavras mudaram = refaz a conta dos eventos."""
    try:
        st = (Path(pasta) / "transcricao.json").stat()
        return [st.st_size, int(st.st_mtime)]
    except OSError:
        return []


def detectar(video: Path, pasta: Path, cancelar=None, avisar=print, progresso=None) -> dict | None:
    """Escuta a live (ou usa o que ja esta guardado) e devolve {"eventos": [...], "duracao", ...}.
    progresso = funcao(fracao de 0 a 1). Sem internet, sem biblioteca, video sem som ou qualquer erro: avisa e devolve
    None, e quem chamou segue como se o detector nao existisse. Cancelar levanta Cancelado, como nas outras etapas."""
    try:
        return _detectar(Path(video), Path(pasta), cancelar, avisar, progresso)
    except Cancelado:
        raise
    except (Exception, SystemExit) as e:  # noqa: BLE001 - SystemExit: achar_programa sem o ffmpeg
        from nucleo.registro import registrar

        registrar("detector de sons: não consegui ouvir a live", e)
        avisar(f"[AVISO] Não consegui procurar risadas e gritos nesta live ({str(e)[:160]}). O resto segue normal.")
        return None


def _detectar(video: Path, pasta: Path, cancelar, avisar, progresso) -> dict | None:
    cfg = carregar_config()
    if not cfg.get("detector_sons", True):
        avisar("O detector de risadas e gritos está desligado (detector_sons no config.json).")
        return None
    if not video.exists():
        raise FileNotFoundError(f"não achei o vídeo {video.name}")
    faixas, duracao = _faixas_de_som(video)
    if not faixas:
        avisar("[AVISO] Este vídeo não tem som: não dá para procurar risadas e gritos.")
        return None
    pa, modelo = pasta_analise(pasta), None
    leitura = cache_valido(pa / ARQ_LEITURA, video, VERSAO_LEITURA)
    antes = cache_valido(pa / ARQ_EVENTOS, video, VERSAO)
    if leitura or antes:  # ja escutou este video uma vez: a faixa do microfone e a mesma
        faixa = ((leitura or antes).get("ajustes") or {}).get("microfone")
    else:
        modelo = _carregar_modelo()
        faixa = faixa_do_microfone(video, modelo) if faixas > 1 else None
    escuta, conta = _ajustes(cfg, faixa)
    ajustes = {**escuta, **conta, "transcricao": _da_transcricao(pasta)}
    if antes and antes.get("ajustes") == ajustes:
        return antes
    if not leitura or leitura.get("ajustes") != escuta:
        leitura = _escutar(modelo or _carregar_modelo(), video, pa, faixa, escuta, duracao, cancelar, progresso)
        gravar_cache(pa / ARQ_LEITURA, video, VERSAO_LEITURA, leitura, escuta)
    from videos_longos.pedido_edicao import carregar_palavras

    dados = {"duracao": leitura["duracao"], "microfone": faixa,
             "eventos": calcular(leitura, carregar_palavras(pasta), {**escuta, **conta})}  # fmt: skip
    if antes and antes.get("vozes") is not None:  # quem fala junto (outro modulo preenche): nao perde ao refazer
        dados["vozes"] = antes["vozes"]
    gravar_cache(pa / ARQ_EVENTOS, video, VERSAO, dados, ajustes)
    return {"versao": VERSAO, "ajustes": ajustes, **dados}


def _escutar(modelo, video: Path, pa: Path, faixa, escuta: dict, duracao: float, cancelar, progresso) -> dict:
    """A parte demorada: passa o som inteiro pelo modelo. A versao leve (proxy) serve, menos para o microfone
    separado: ela so guarda a primeira faixa de som."""
    fonte = proxy.arq_proxy(pa) if faixa is None and proxy.proxy_pronto(pa, video) else video

    def andar(segundos):
        if progresso:
            progresso(min(1.0, segundos / duracao) if duracao else 0.0)

    ouvido = _Escuta(modelo, escuta["janela"], escuta["passo"], 1 if faixa is None else 2, andar)
    _ler_som(fonte, faixa, ouvido.receber, cancelar)
    ouvido.terminar()
    if progresso:
        progresso(1.0)
    return ouvido.resultado()


def guardados(pasta: Path, video: Path | None = None) -> dict | None:
    """Os eventos ja calculados (nao ouve nada), ou None. Com `video`, confere se sao mesmo deste video."""
    arq = Path(pasta) / "analise" / ARQ_EVENTOS
    if video is not None:
        return cache_valido(arq, Path(video), VERSAO)
    dados = ler_json(arq)
    return dados if isinstance(dados, dict) and dados.get("versao") == VERSAO else None


def _lista(eventos) -> list:
    """Aceita o que detectar()/guardados() devolvem, a lista pura ou None."""
    return (eventos.get("eventos") or []) if isinstance(eventos, dict) else (eventos or [])


def na_janela(eventos, a: float, b: float, tipos=None) -> list:
    """Os eventos que encostam em [a, b], em ordem (busca binaria: serve para live de 9 h com milhares de eventos)."""
    lista = _lista(eventos)
    k0 = bisect_left(lista, a - MAIOR, key=lambda e: e["inicio"])
    k1 = bisect_right(lista, b, lo=k0, key=lambda e: e["inicio"])
    tipos = {tipos} if isinstance(tipos, str) else set(tipos) if tipos else None
    return [e for e in lista[k0:k1] if e["fim"] >= a and (tipos is None or e["tipo"] in tipos)]


def perto(eventos, t: float, antes: float = 2.0, depois: float = 2.0, tipos=None) -> list:
    """Os eventos que encostam em [t - antes, t + depois]."""
    return na_janela(eventos, t - antes, t + depois, tipos)


REACOES = ("risada", "grito", "susto", "comemoracao", "choro")


def densidade(eventos, a: float, b: float, tipos=REACOES) -> float:
    """Quanta reacao tem no trecho [a, b]: a soma das forcas por minuto (evento pela metade conta metade). Silencio nao
    conta. Serve para comparar trechos de tamanhos diferentes."""
    if b <= a:
        return 0.0
    soma = sum(e["forca"] * max(0.0, min(b, e["fim"]) - max(a, e["inicio"])) / max(PASSO, e["fim"] - e["inicio"])
               for e in na_janela(eventos, a, b, tipos))  # fmt: skip
    return round(soma * 60 / (b - a), 3)


# --------------------------------------------------------------------------- 4. as marcas na transcricao
MARCAS = {"risada": "[RISADA {}s]", "grito": "[GRITO]", "susto": "[SUSTO]", "silencio": "[SILÊNCIO {}s]",
          "comemoracao": "[COMEMORAÇÃO {}s]", "choro": "[CHORO {}s]"}  # fmt: skip
_FALA = re.compile(r"\[(\d+):(\d\d):(\d\d)-(\d+):(\d\d):(\d\d)\] ?")


def marcas_dos_sons(dados: dict) -> list:
    """[(inicio, fim, "[RISADA 3s]")] em ordem. O grito que faz parte de um susto nao repete."""
    eventos = dados.get("eventos") or []
    sustos = [e for e in eventos if e["tipo"] == "susto"]
    juntos, ultimo = [], {}
    for e in eventos:
        if e["tipo"] not in MARCAS or (e["tipo"] == "grito" and na_janela(sustos, e["inicio"], e["fim"])):
            continue
        antes = ultimo.get(e["tipo"])
        if antes and e["inicio"] - antes[1] < 0.05:  # silencio comprido guardado em pedacos: uma marca so
            antes[1] = e["fim"]
        else:
            ultimo[e["tipo"]] = [e["inicio"], e["fim"], MARCAS[e["tipo"]]]
            juntos.append(ultimo[e["tipo"]])
    for v in dados.get("vozes") or []:  # quantas pessoas falam junto (outro modulo preenche)
        if int(v.get("quantas") or 0) > 1:
            juntos.append([float(v["inicio"]), float(v["fim"]), f"[{int(v['quantas'])} VOZES]"])
    return sorted((a, b, texto.format(max(1, round(b - a)))) for a, b, texto in juntos)


def _com_marcas_dentro(linha: str, inicio: float, fim: float, palavras: list, marcas: list) -> str:
    """Poe cada marca antes da primeira palavra dita depois do comeco dela (palavras = o segundo de cada uma; sem elas,
    pela conta do tempo da fala)."""
    hora = _FALA.match(linha).group(0)
    ditas = linha[len(hora) :].split(" ")
    total = len(ditas)
    for t, _, marca in reversed(marcas):  # de tras para a frente: as posicoes de antes nao mudam
        parte = bisect_left(palavras, t - 0.1) / len(palavras) if palavras else (t - inicio) / max(0.1, fim - inicio)
        ditas.insert(round(min(1.0, max(0.0, parte)) * total), marca)
    return hora + " ".join(ditas)


def transcricao_com_marcas(pasta: Path, inicio: float | None = None, fim: float | None = None) -> str:
    """O texto do transcricao_para_claude.txt com [RISADA 3s], [GRITO], [SUSTO], [SILÊNCIO 2s] e [2 VOZES] no lugar.
    Dentro de uma fala, a marca entra antes da palavra seguinte; fora, ganha uma linha com a hora, no formato de
    sempre (claude_local.dividir_transcricao funciona igual). Com inicio/fim: so as linhas daquele pedaco, sem o
    cabecalho. Sem eventos guardados: a transcricao como ela e. Sem transcricao: texto vazio."""
    pasta = Path(pasta)
    arq = pasta / "transcricao_para_claude.txt"
    if not arq.exists():
        return ""
    texto, marcas = arq.read_text(encoding="utf-8"), marcas_dos_sons(guardados(pasta) or {})
    tudo = inicio is None and fim is None
    if tudo and not marcas:
        return texto
    de, ate = inicio if inicio is not None else 0.0, fim if fim is not None else float("inf")
    marcas = [m for m in marcas if m[1] >= de and m[0] <= ate]
    linhas = texto.splitlines()
    topo = next((k for k, x in enumerate(linhas) if x.startswith("[")), len(linhas))
    segmentos = (ler_json(pasta / "transcricao.json", {}) or {}).get("segmentos") or []
    if len(segmentos) != sum(1 for x in linhas[topo:] if _FALA.match(x)):
        segmentos = []  # os dois arquivos nao batem: vale a hora escrita na linha
    out, espera, k, m = linhas[:topo] if tudo else [], [], 0, 0

    def sozinhas(antes_de: float):
        """As marcas que comecam fora das falas, cada uma na sua linha."""
        nonlocal m
        while m < len(marcas) and marcas[m][0] < antes_de:
            a, b, marca = marcas[m]
            out.append(f"[{tempo_txt(a)}-{tempo_txt(b)}] {marca}")
            m += 1

    for linha in linhas[topo:]:
        hora = _FALA.match(linha)
        if not hora:  # "[=== EPISODIO 3 ===]": vai junto com a fala seguinte
            espera.append(linha)
            continue
        h = [int(x) for x in hora.groups()]
        a, b, palavras = h[0] * 3600 + h[1] * 60 + h[2], h[3] * 3600 + h[4] * 60 + h[5] + 1, []
        if segmentos:
            a, b = float(segmentos[k]["inicio"]), float(segmentos[k]["fim"])
            palavras = [float(w["i"]) for w in segmentos[k].get("palavras") or [] if "i" in w]
        k += 1
        if b < de or a > ate:
            espera = []
            continue
        sozinhas(a - 0.5)  # colada no comeco da fala: entra na linha dela
        out += espera
        espera, dentro = [], []
        while m < len(marcas) and marcas[m][0] < b:
            dentro.append(marcas[m])
            m += 1
        out.append(_com_marcas_dentro(linha, a, b, palavras, dentro) if dentro else linha)
    sozinhas(float("inf"))
    return "\n".join(out + (espera if tudo else [])) + "\n"


def main():
    if len(sys.argv) < 2:
        print("Uso: python -m autoedit.eventos <pasta do projeto>")
        sys.exit(1)
    from autoedit.base import progresso
    from videos_longos.pedido_edicao import info_video

    pasta = Path(sys.argv[1])
    video, _ = info_video(pasta)
    r = detectar(video, pasta, progresso=lambda f: progresso(1, 1, "Ouvindo risadas e gritos", f))
    if r is None:
        sys.exit(1)
    conta = {t: sum(1 for e in r["eventos"] if e["tipo"] == t) for t in TIPOS}
    print("\nPronto: " + ", ".join(f"{t} {n}" for t, n in conta.items() if n) if any(conta.values())
          else "\nPronto: não ouvi nenhuma risada, grito, susto nem silêncio nesta live.")  # fmt: skip


if __name__ == "__main__":
    rodar(main)
