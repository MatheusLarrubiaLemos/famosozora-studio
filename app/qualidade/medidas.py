# MEDIR UM VIDEO PRONTO. Os numeros saem do proprio arquivo, numa leitura so do ffmpeg:
#   - volume (LUFS) e pico verdadeiro (dBTP); silencios longos;
#   - tela preta, imagem congelada, claroes (flashes) por segundo e trocas de imagem;
#   - fps (e se e constante), tamanho, e se o som e a imagem comecam e terminam juntos.
# medir() SO MEDE. Quem diz se esta bom ou ruim e julgar(), com os limites do config.json ("qualidade").
#
# Como a imagem e olhada: o ffmpeg encolhe cada quadro para 64 x 36 pontos (cada ponto e a media de um pedaco da tela)
# e a classe Olho faz as contas com o numpy. Assim o calculo e o mesmo em qualquer versao do ffmpeg e da para testar
# sem ele. O criterio de cada coisa esta escrito em cima das constantes, aqui embaixo.
#
# Modo rapido (video longo): le so os quadros-chave (uns a cada 2 a 5 s) e olha com calma so onde desconfia e em volta
# das emendas que voce informar. E umas 15 vezes mais rapido, mas um defeito curto longe das emendas pode escapar, e os
# claroes so sao contados em volta das emendas: o resultado diz isso ("rapido": true).
#
# Uso direto: python -m qualidade.medidas <video> [--tipo short|episodio|serie|previa] [--rapido|--completo]
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from autoedit.base import Cancelado
from nucleo.comum import config_compartilhada, rodar, tempo_txt
from nucleo.video import SEM_JANELA, achar_programa

VERSAO = 1
PONTOS = (64, 36)  # a tela encolhida (largura x altura; video em pe: 36 x 64)

# TELA PRETA: 98% da tela com brilho de preto (o preto do video e 16; ate 24 o olho nao ve diferenca).
PRETO_NIVEL = 24
PRETO_AREA = 0.98
# IMAGEM CONGELADA: nenhum pedaco da tela muda mais que isto (de 0 a 255) em relacao ao quadro em que ela parou.
# Comparar com o quadro em que parou (e nao so com o anterior) evita confundir um zoom bem lento com congelado.
PARADO_NIVEL = 2
PARADO_EMENDA = 6  # a imagem parada "treme" isto quando o video grava um quadro-chave: continua sendo a mesma
PARADO_GUARDAR = 0.4  # segundos: menos que isto nem anota
# CLARAO (flash), pela regra de acessibilidade da web (WCAG 2.3.1): um PAR de mudancas de brilho opostas (clareia e
# escurece, ou o contrario) de 10% ou mais, com o lado mais escuro abaixo de 80% do brilho maximo, em 25% da tela ou
# mais. Conta quantos cabem no pior segundo do video. O limite de acessibilidade e 3 por segundo; o do canal e 1.
# Explosao e tiro do proprio jogo tambem contam: o numero diz o que aparece na tela, nao de onde veio.
# (O brilho e calculado pelo cinza da imagem, uma aproximacao; o clarao vermelho saturado nao e medido a parte.)
CLARAO_MUDANCA = 0.10
CLARAO_ESCURO = 0.80
CLARAO_AREA = 0.25
CLARAO_JUNTO = 0.10  # segundos: pedacos da tela que mudam dentro deste tempo contam como a mesma mudanca
# TROCA DE IMAGEM (corte que da para ver): o mesmo calculo do "scdet" do ffmpeg: a tela inteira muda de um quadro para
# o outro muito mais do que vinha mudando.
TROCA_NOTA = 10.0
# SILENCIO: abaixo disto (dB) por pelo menos SILENCIO_GUARDAR segundos
SILENCIO_DB = -50
SILENCIO_GUARDAR = 1.0
RAPIDO_ACIMA_MIN = 20  # sem escolher o modo: video com mais minutos que isto e medido no modo rapido
FOLGA_EMENDA = 1.5  # modo rapido: segundos olhados com calma antes e depois de cada emenda

# Os limites de julgar(). Para mudar: "qualidade": {"lufs_alvo": -14, "short": {"duracao_max_s": 60}} no config.json.
LIMITES = {
    "lufs_alvo": -14.0,
    "lufs_folga": 1.0,
    "pico_max": -1.0,  # dBTP
    "sincronia_ms": 40.0,  # som e imagem: diferenca no comeco
    # som que acaba antes (ou depois) da imagem: so avisa, e com folga. Medido na 1.20.0 com relampago e bip: um Short
    # com musica acaba o som 0,12 s antes e mesmo assim esta em sincronia do comeco ao fim.
    "fim_som_ms": 250.0,
    "preto_s": 0.1,  # tela preta sem querer mais longa que isto
    "congelado_s": 1.0,
    "silencio_s": 3.0,
    "claroes_canal": 1,  # por segundo
    "claroes_acessibilidade": 3,
    "duracao_max_s": 0,  # 0 = sem limite
    "volume": True,  # False = nao confere o volume (a previa do episodio nao passa pelo acerto final do som)
}
POR_TIPO = {
    "short": {"duracao_max_s": 60.5, "silencio_s": 2.0},
    "episodio": {},
    "serie": {},
    "previa": {"volume": False},
}
LONGOS = ("episodio", "serie")
# o que impede de publicar ("bloqueia") e o que so avisa; da para trocar em "qualidade": {"gravidade": {"flash": ...}}
GRAVIDADE = {
    "sem_som": "bloqueia",
    "sem_imagem": "bloqueia",
    "volume": "bloqueia",
    "pico": "bloqueia",
    "sincronia": "bloqueia",
    "fim_som": "avisa",
    "preto": "bloqueia",
    "congelado": "bloqueia",
    "clarao": "bloqueia",
    "silencio": "avisa",
    "fps": "avisa",
    "duracao": "avisa",
}


# ------------------------------------------------------------------ olhar os quadros (sem ffmpeg)
def _corridas(marcas) -> list:
    """[(primeiro, depois do ultimo)] de cada sequencia de True."""
    import numpy as np

    m = np.concatenate([[False], np.asarray(marcas, dtype=bool), [False]])
    lados = np.flatnonzero(m[1:] != m[:-1])
    return list(zip(lados[::2].tolist(), lados[1::2].tolist()))


def _brilho_relativo():
    """Tabela: brilho gravado no video (16 a 235) -> brilho de verdade na tela (0 a 1), pela curva do sRGB."""
    import numpy as np

    v = np.clip((np.arange(256) - 16) / 219, 0, 1)
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4).astype(np.float32)


class Olho:
    """Recebe os quadros encolhidos, em ordem, e anota o que aconteceu: ver(quadros) quantas vezes precisar e, no fim,
    resultado(). quadros = numpy uint8 (n, altura, largura), so o brilho, com o preto em 16."""

    def __init__(self, fps: float, inicio: float = 0.0):
        self.fps, self.inicio, self.n = float(fps), float(inicio), 0
        self._ultimo = None
        self._escuro, self._dif = [], []
        self._parado_ref, self._parado_de, self._parados = None, 0, []
        self._menor = self._maior = self._rumo = None  # claroes: extremos e a ultima mudanca de cada pedaco da tela
        self._subiu, self._desceu = [], []
        self._tabela = _brilho_relativo()

    def ver(self, quadros):
        import numpy as np

        if not len(quadros):
            return
        q = quadros.reshape(len(quadros), -1).astype(np.int16)
        anterior = q[:1] if self._ultimo is None else self._ultimo[None]
        dif = np.abs(q - np.concatenate([anterior, q[:-1]]))
        self._escuro.append((q <= PRETO_NIVEL).mean(axis=1) >= PRETO_AREA)
        self._dif.append(dif.mean(axis=1) * (100 / 219))
        self._ver_parados(q, dif.max(axis=1))
        self._ver_claroes(self._tabela[q])
        self._ultimo = q[-1].copy()
        self.n += len(q)

    def _ver_parados(self, q, maior_dif):
        import numpy as np

        if self._parado_ref is None:
            self._parado_ref = q[0]
        mexeu = np.flatnonzero(maior_dif > PARADO_NIVEL).tolist()
        k, i, n = 0, 0, len(q)
        while i < n:
            while k < len(mexeu) and mexeu[k] < i:
                k += 1
            proximo = mexeu[k] if k < len(mexeu) else n
            if proximo > i:  # daqui ate "proximo" quase nada muda: confere com o quadro em que a imagem parou
                ate = min(proximo, i + 64)
                longe = np.abs(q[i:ate] - self._parado_ref).max(axis=1) > PARADO_NIVEL
                if not longe.any():
                    i = ate
                    continue
                i += int(longe.argmax())
            self._fechar_parado(self.n + i)
            self._parado_ref, self._parado_de = q[i], self.n + i
            i += 1
        self._parado_ref = self._parado_ref.copy()  # nao segura o bloco inteiro na memoria

    def _fechar_parado(self, ate: int):
        import numpy as np

        de = self._parado_de
        if (ate - de) / self.fps < PARADO_GUARDAR:
            return
        if self._parados:
            a, b, ref = self._parados[-1]
            if b == de and np.abs(ref - self._parado_ref).max() <= PARADO_EMENDA:  # so o "tremor" do quadro-chave
                self._parados[-1] = (a, ate, self._parado_ref.copy())
                return
        self._parados.append((de, ate, self._parado_ref.copy()))

    def _ver_claroes(self, luz):
        import numpy as np

        if self._rumo is None:
            self._menor, self._maior = luz[0].copy(), luz[0].copy()
            self._rumo = np.zeros(luz.shape[1], dtype=np.int8)
        menor, maior, rumo = self._menor, self._maior, self._rumo
        for quadro in luz:
            np.minimum(menor, quadro, out=menor)
            np.maximum(maior, quadro, out=maior)
            subiu = (quadro - menor >= CLARAO_MUDANCA) & (menor < CLARAO_ESCURO) & (rumo <= 0)
            desceu = (maior - quadro >= CLARAO_MUDANCA) & (quadro < CLARAO_ESCURO) & (rumo >= 0)
            n_subiu, n_desceu = int(np.count_nonzero(subiu)), int(np.count_nonzero(desceu))
            self._subiu.append(n_subiu / len(quadro))
            self._desceu.append(n_desceu / len(quadro))
            if n_subiu or n_desceu:  # daqui para a frente so conta a mudanca para o outro lado
                rumo[subiu], rumo[desceu] = 1, -1
                mudou = subiu | desceu
                menor[mudou] = maior[mudou] = quadro[mudou]

    def _t(self, quadro: int) -> float:
        return round(self.inicio + quadro / self.fps, 3)

    def _trechos(self, corridas) -> list:
        return [{"inicio": self._t(a), "fim": self._t(b)} for a, b in corridas]

    def mudancas_de_brilho(self) -> list:
        """[(segundo, +1 clareou | -1 escureceu)]: cada vez que 25% da tela ou mais mudou de brilho, alternadas."""
        import numpy as np

        if not self._subiu:
            return []
        somas = {s: np.concatenate([[0.0], np.cumsum(x)]) for s, x in ((1, self._subiu), (-1, self._desceu))}
        junto = max(1, int(round(CLARAO_JUNTO * self.fps)))
        n = len(self._subiu)
        ks = np.arange(1, n + 1)
        antes = np.maximum(0, ks - junto)
        forte = np.zeros(n, dtype=bool)
        for soma in somas.values():
            forte |= soma[ks] - soma[antes] >= CLARAO_AREA - 1e-6
        eventos, usado = [], {1: 0, -1: 0}
        for k in (np.flatnonzero(forte) + 1).tolist():
            for s, soma in somas.items():
                if eventos and eventos[-1][1] == s:
                    continue
                if soma[k] - soma[max(0, k - junto, usado[s])] >= CLARAO_AREA - 1e-6:
                    eventos.append((self._t(k - 1), s))
                    usado[1] = usado[-1] = k
        return eventos

    def trocas(self) -> list:
        """Os segundos em que a imagem inteira trocou de um quadro para o outro."""
        import numpy as np

        if not self._dif:
            return []
        dif = np.concatenate(self._dif)
        salto = np.minimum(dif, np.abs(dif - np.concatenate([[0.0], dif[:-1]])))
        salto[0] = 0.0
        out = []
        for k in np.flatnonzero(salto >= TROCA_NOTA).tolist():
            if not out or k - out[-1] > 2:  # o mesmo corte nao conta duas vezes
                out.append(k)
        return [self._t(k) for k in out]

    def resultado(self) -> dict:
        import numpy as np

        self._fechar_parado(self.n)
        self._parado_de = self.n  # chamar resultado() de novo nao repete o ultimo trecho
        escuro = np.concatenate(self._escuro) if self._escuro else []
        return {"pretos": self._trechos(_corridas(escuro)),
                "congelados": self._trechos([(a, b) for a, b, _ in self._parados]),
                "claroes": contar_claroes(self.mudancas_de_brilho()), "trocas": self.trocas()}  # fmt: skip


def contar_claroes(mudancas: list) -> dict:
    """{"por_segundo": quantos claroes no pior segundo, "total", "trechos": [{inicio, fim, claroes}] onde ha mais de um
    por segundo}. Um clarao = duas mudancas opostas seguidas dentro de 1 s."""
    tempos = [t for t, _ in mudancas]
    pior, trechos = 0, []
    for k, t in enumerate(tempos):
        ate = bisect_right(tempos, t + 1.0 - 1e-6)
        n = (ate - k) // 2
        pior = max(pior, n)
        if n > 1:
            fim = tempos[ate - 1]
            if trechos and t <= trechos[-1]["fim"]:
                trechos[-1]["fim"] = max(trechos[-1]["fim"], fim)
                trechos[-1]["claroes"] = max(trechos[-1]["claroes"], n)
            else:
                trechos.append({"inicio": t, "fim": fim, "claroes": n})
    total, k = 0, 0
    while k + 1 < len(tempos):
        if tempos[k + 1] - tempos[k] <= 1.0:
            total, k = total + 1, k + 2
        else:
            k += 1
    return {"por_segundo": pior, "total": total, "trechos": trechos[:200]}


# ------------------------------------------------------------------ ler o arquivo (ffprobe e ffmpeg)
def _sonda(video: Path) -> dict:
    """Duracao, faixas e tamanho do arquivo pelo ffprobe. RuntimeError se ele nao abrir."""
    r = subprocess.run([achar_programa("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json",
                        str(video)], capture_output=True, creationflags=SEM_JANELA)  # fmt: skip
    try:
        dados = json.loads(r.stdout.decode("utf-8", "replace") or "{}")
    except ValueError:
        dados = {}
    if r.returncode != 0 or not dados.get("streams"):
        raise RuntimeError(f"não consegui abrir o vídeo {Path(video).name}: "
                           + (r.stderr.decode("utf-8", "replace").strip()[-300:] or "arquivo vazio ou quebrado"))  # fmt: skip
    faixa = {t: next((s for s in dados["streams"] if s.get("codec_type") == t
                      and not (s.get("disposition") or {}).get("attached_pic")), None) for t in ("video", "audio")}  # fmt: skip
    return {"formato": dados.get("format") or {}, "imagem": faixa["video"], "som": faixa["audio"]}


def _numero(valor, padrao: float = 0.0) -> float:
    try:
        return float(valor)
    except (TypeError, ValueError):
        return padrao


def _taxa(texto) -> float:
    a, _, b = str(texto or "").partition("/")
    return _numero(a) / _numero(b, 1.0) if _numero(b, 1.0) else 0.0


def _quadros_irregulares(video: Path, fps: float, duracao: float, rapido: bool) -> int:
    """Quantos quadros nao estao no tempo certo (0 = fps constante). Le so os tempos, sem abrir as imagens. No modo
    rapido confere 20 s do comeco e 20 s do meio."""
    import numpy as np

    cmd = [achar_programa("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time",
           "-of", "csv=p=0"]  # fmt: skip
    grupos = [cmd + [str(video)]]
    if rapido and duracao > 60:
        grupos = [cmd + ["-read_intervals", f"{a:.0f}%+20", str(video)] for a in (0, duracao / 2)]
    fora = 0
    for g in grupos:
        r = subprocess.run(g, capture_output=True, creationflags=SEM_JANELA)
        tempos = [_numero(x.strip().strip(","), -1.0) for x in r.stdout.decode("ascii", "ignore").splitlines()]
        passos = np.diff(np.sort(np.array([t for t in tempos if t >= 0])))
        if fps > 0 and len(passos):
            fora += int(np.count_nonzero(np.abs(passos - 1 / fps) > 0.0025))
    return fora


RE_SILENCIO = re.compile(r"silence_(start|end):\s*(-?[\d.]+)")
RE_TEMPO_QUADRO = re.compile(r"\bpts_time:\s*(-?[\d.]+)")


def ler_silencios(texto: str, duracao: float) -> list:
    """[{inicio, fim}] das linhas do silencedetect."""
    out, desde = [], None
    for qual, valor in RE_SILENCIO.findall(texto):
        if qual == "start":
            desde = max(0.0, float(valor))
        elif desde is not None:
            out.append({"inicio": round(desde, 3), "fim": round(float(valor), 3)})
            desde = None
    if desde is not None and duracao > desde:
        out.append({"inicio": round(desde, 3), "fim": round(duracao, 3)})
    return out


def _passar(video: Path, largura: int, altura: int, filtro: str, ao_ver, antes=(), som: bool = False,
            cancelar=None) -> str:  # fmt: skip
    """Uma leitura do video: os quadros encolhidos vao para ao_ver(numpy) e o texto do ffmpeg (volume, silencio) volta.
    As mensagens sao lidas numa linha a parte: se enchessem o cano, o ffmpeg pararia no meio."""
    import numpy as np

    cmd = [achar_programa("ffmpeg"), "-hide_banner", "-nostdin", "-nostats", "-loglevel", "info", *antes, "-i",
           str(video), "-map", "0:v:0", *filtro_da_imagem(filtro, largura, altura), "-f", "rawvideo", "pipe:1"]  # fmt: skip
    if som:
        cmd += ["-map", "0:a:0", "-af", f"ebur128=peak=true:framelog=quiet,silencedetect=n={SILENCIO_DB}dB:"
                f"d={SILENCIO_GUARDAR}", "-f", "null", "-"]  # fmt: skip
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=SEM_JANELA)
    texto = []
    leitor = threading.Thread(target=lambda: texto.append(p.stderr.read()), daemon=True)
    leitor.start()
    tamanho, resto = largura * altura * 3 // 2, b""
    try:
        while True:
            if cancelar is not None and cancelar():
                raise Cancelado()
            pedaco = p.stdout.read(tamanho * 256)
            if not pedaco:
                break
            resto = resto + pedaco if resto else pedaco
            n = len(resto) // tamanho
            if n:
                quadros = np.frombuffer(resto, dtype=np.uint8, count=n * tamanho).reshape(n, tamanho)
                ao_ver(quadros[:, : largura * altura].reshape(n, altura, largura))
                resto = resto[n * tamanho :]
        p.wait()
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        leitor.join(5)
    saida = b"".join(texto).decode("utf-8", "replace")
    if p.returncode != 0:
        raise RuntimeError("o ffmpeg não conseguiu ler o vídeo: " + saida.strip()[-300:])
    return saida


def filtro_da_imagem(filtro: str, largura: int, altura: int) -> list:
    """Encolhe com a media de cada pedaco (area) e deixa o preto em 16, venha o video como vier."""
    partes = [x for x in (filtro, f"scale={largura}:{altura}:flags=area:out_range=tv", "format=yuv420p") if x]
    if filtro == "chaves":  # so os quadros-chave, com o tempo de cada um escrito no texto do ffmpeg
        return ["-fps_mode", "passthrough", "-vf", ",".join(partes[1:]) + ",showinfo"]
    return ["-vf", ",".join(partes)]


def _somar_trechos(*listas) -> list:
    """Junta listas de trechos {inicio, fim}: os que se encostam viram um so."""
    out = []
    for t in sorted((dict(x) for lista in listas for x in lista), key=lambda x: (x["inicio"], x["fim"])):
        if out and t["inicio"] <= out[-1]["fim"] + 0.05:
            out[-1]["fim"] = max(out[-1]["fim"], t["fim"])
        else:
            out.append(t)
    return out


def suspeitos(quadros: list, tempos: list, duracao: float) -> list:
    """Modo rapido: [(inicio, fim)] onde vale olhar com calma: em volta de cada quadro-chave preto e entre dois
    quadros-chave iguais. quadros = os encolhidos (numpy), tempos = o segundo de cada um."""
    import numpy as np

    n = min(len(quadros), len(tempos))
    janelas = []
    for k in range(n):
        depois = tempos[k + 1] if k + 1 < n else duracao
        q = quadros[k].astype(np.int16)
        if (q <= PRETO_NIVEL).mean() >= PRETO_AREA:
            janelas.append((tempos[k - 1] if k else 0.0, depois))
        elif k + 1 < n and np.abs(q - quadros[k + 1].astype(np.int16)).max() <= PARADO_EMENDA:
            janelas.append((tempos[k - 1] if k else 0.0, tempos[k + 2] if k + 2 < n else duracao))
    return [(x["inicio"], x["fim"]) for x in _somar_trechos([{"inicio": a, "fim": b} for a, b in janelas])]


def medir(video: Path, avancar=None, cancelar=None, rapido: bool | None = None, emendas=()) -> dict:
    """Mede um video pronto. avancar(fracao de 0 a 1) e cancelar() -> bool sao opcionais.
    rapido: True = so os quadros-chave (video longo), False = todos os quadros, None = decide pelo tamanho.
    emendas: segundos das emendas e dos efeitos (o modo rapido olha todos os quadros em volta de cada um).
    Devolve so numeros; quem diz o que esta errado e julgar()."""
    comeco = time.monotonic()
    video = Path(video)
    sonda = _sonda(video)
    imagem, som, formato = sonda["imagem"], sonda["som"], sonda["formato"]
    duracao = _numero(formato.get("duration"))
    base = _numero(formato.get("start_time"))
    if rapido is None:
        rapido = duracao > RAPIDO_ACIMA_MIN * 60
    medida = {"versao": VERSAO, "arquivo": video.name, "rapido": bool(rapido), "duracao": round(duracao, 3),
              "tamanho_bytes": video.stat().st_size, "largura": 0, "altura": 0, "fps": 0.0, "fps_constante": True,
              "quadros_irregulares": 0, "tem_imagem": bool(imagem), "tem_som": bool(som), "volume": None, "pico": None,
              "comeco_som_ms": None, "fim_som_ms": None, "pretos": [], "congelados": [], "silencios": [],
              "claroes": None, "trocas": None, "trocas_por_minuto": None}  # fmt: skip
    if imagem:
        fps = _taxa(imagem.get("r_frame_rate"))
        media = _taxa(imagem.get("avg_frame_rate"))
        if not 1 <= fps <= 240:
            fps = media or 30.0
        medida.update(largura=int(imagem.get("width") or 0), altura=int(imagem.get("height") or 0), fps=round(fps, 3))
        medida["quadros_irregulares"] = _quadros_irregulares(video, fps, duracao, rapido)
        medida["fps_constante"] = medida["quadros_irregulares"] == 0
    if imagem and som:  # positivo = o som comeca (ou termina) DEPOIS da imagem
        ini_i, ini_s = _numero(imagem.get("start_time"), base), _numero(som.get("start_time"), base)
        medida["comeco_som_ms"] = round((ini_s - ini_i) * 1000, 1)
        dur_i, dur_s = _numero(imagem.get("duration")), _numero(som.get("duration"))
        if dur_i and dur_s:
            medida["fim_som_ms"] = round((ini_s + dur_s - ini_i - dur_i) * 1000, 1)
    if imagem:
        texto = _ver_tudo(video, medida, sonda, cancelar, avancar, emendas)
    else:
        texto = _so_o_som(video) if som else ""
    if som:
        from videos_longos.mixagem_longo import _ler_medida

        volume = _ler_medida(texto) or {}
        medida["volume"], medida["pico"] = volume.get("i"), volume.get("tp")
        medida["silencios"] = ler_silencios(texto, duracao)
    medida["demorou_s"] = round(time.monotonic() - comeco, 1)
    if avancar:
        avancar(1.0)
    return medida


def _so_o_som(video: Path) -> str:
    r = subprocess.run([achar_programa("ffmpeg"), "-hide_banner", "-nostdin", "-nostats", "-i", str(video), "-map",
                        "0:a:0", "-af", f"ebur128=peak=true:framelog=quiet,silencedetect=n={SILENCIO_DB}dB:"
                        f"d={SILENCIO_GUARDAR}", "-f", "null", "-"], capture_output=True, creationflags=SEM_JANELA)  # fmt: skip
    return r.stderr.decode("utf-8", "replace")


def _ver_tudo(video: Path, medida: dict, sonda: dict, cancelar, avancar, emendas) -> str:
    """As medidas da imagem (e o texto do som, lido junto). Completa a medida."""
    fps, duracao = medida["fps"], max(0.001, medida["duracao"])
    larg, alt = PONTOS if medida["largura"] >= medida["altura"] else PONTOS[::-1]
    filtro = f"fps={sonda['imagem'].get('r_frame_rate') if medida['fps_constante'] else round(fps, 3)}"

    def olhar(inicio=None, tamanho=None, com_som=False, peso=(0.0, 1.0)):
        olho = Olho(fps, inicio or 0.0)
        antes = () if inicio is None else ("-ss", f"{inicio:.3f}", "-t", f"{tamanho:.3f}")
        total = max(0.001, tamanho or duracao)

        def ver(quadros):
            olho.ver(quadros)
            if avancar:
                avancar(peso[0] + peso[1] * min(1.0, olho.n / fps / total))

        texto = _passar(video, larg, alt, filtro, ver, antes, com_som, cancelar)
        return olho.resultado(), texto

    if not medida["rapido"]:
        r, texto = olhar(com_som=medida["tem_som"])
        medida.update(pretos=r["pretos"], congelados=r["congelados"], claroes=r["claroes"], trocas=len(r["trocas"]),
                      trocas_por_minuto=round(len(r["trocas"]) * 60 / duracao, 2))  # fmt: skip
        return texto
    chaves = []

    def guardar(quadros):
        chaves.extend(q.copy() for q in quadros)

    texto = _passar(video, larg, alt, "chaves", guardar, ("-skip_frame", "nokey"), medida["tem_som"], cancelar)
    tempos = [float(t) for t in RE_TEMPO_QUADRO.findall(texto)]
    if avancar:
        avancar(0.5)
    janelas = suspeitos(chaves, tempos, duracao)
    perto = _somar_trechos([{"inicio": max(0.0, float(t) - FOLGA_EMENDA), "fim": min(duracao, float(t) + FOLGA_EMENDA)}
                            for t in emendas if 0 <= float(t) <= duracao])  # fmt: skip
    todas = _somar_trechos([{"inicio": a, "fim": b} for a, b in janelas], perto)
    pretos, parados, claroes = [], [], {"por_segundo": 0, "total": 0, "trechos": []}
    for k, j in enumerate(todas):
        r, _ = olhar(j["inicio"], j["fim"] - j["inicio"], peso=(0.5 + 0.5 * k / len(todas), 0.5 / len(todas)))
        pretos.append(r["pretos"])
        parados.append(r["congelados"])
        claroes["por_segundo"] = max(claroes["por_segundo"], r["claroes"]["por_segundo"])
        claroes["total"] += r["claroes"]["total"]
        claroes["trechos"] += r["claroes"]["trechos"]
    medida.update(pretos=_somar_trechos(*pretos), congelados=_somar_trechos(*parados),
                  claroes=claroes if perto else None)  # fmt: skip
    return texto


# ------------------------------------------------------------------ julgar
def limites_de(tipo: str = "", cfg: dict | None = None) -> dict:
    """Os limites deste tipo de video: o padrao daqui e, por cima, o "qualidade" do config.json."""
    meus = (cfg if cfg is not None else config_compartilhada()).get("qualidade")
    meus = meus if isinstance(meus, dict) else {}
    do_tipo = meus.get(tipo) if isinstance(meus.get(tipo), dict) else {}
    out = {**LIMITES, **POR_TIPO.get(tipo, {})}
    for origem in (meus, do_tipo):
        for chave, padrao in LIMITES.items():
            valor = origem.get(chave)
            if isinstance(padrao, bool):
                out[chave] = bool(valor) if isinstance(valor, bool) else out[chave]
            elif isinstance(valor, (int, float)) and not isinstance(valor, bool):
                out[chave] = valor
    graves = meus.get("gravidade") if isinstance(meus.get("gravidade"), dict) else {}
    out["gravidade"] = {k: graves[k] if graves.get(k) in ("bloqueia", "avisa") else v for k, v in GRAVIDADE.items()}
    # em video longo, uma emenda junto com a camera do jogo passa do limite do canal sem ter clarao: ate o limite de
    # seguranca (acessibilidade), so avisa. Acima dele, e quando o dono escolheu no config.json, nada muda.
    out["clarao_perigoso"] = out["gravidade"]["clarao"]
    if tipo in LONGOS and graves.get("clarao") not in ("bloqueia", "avisa"):
        out["gravidade"]["clarao"] = "avisa"
    return out


def fora_do_esperado(trechos: list, esperados: list, folga: float = 0.15) -> list:
    """Os trechos menos o que ja era esperado (cartela, congelar da piada, outro...). Sobra so o que ninguem pediu.
    folga = quantos segundos o defeito pode passar da ponta do esperado sem virar alarme."""
    livres = _somar_trechos([{"inicio": float(e["inicio"]) - folga, "fim": float(e["fim"]) + folga}
                             for e in esperados or [] if float(e["fim"]) >= float(e["inicio"])])  # fmt: skip
    fins = [e["fim"] for e in livres]
    out = []
    for t in trechos:
        a, b = t["inicio"], t["fim"]
        for k in range(bisect_right(fins, a), len(livres)):
            e = livres[k]
            if e["inicio"] >= b:
                break
            if e["inicio"] > a:
                out.append({**t, "inicio": round(a, 3), "fim": round(e["inicio"], 3)})
            a = max(a, e["fim"])
            if a >= b:
                break
        if b > a:
            out.append({**t, "inicio": round(a, 3), "fim": round(b, 3)})
    return out


def _br(n: float, casas: int = 1) -> str:
    return f"{n:.{casas}f}".replace(".", ",").replace("-", "−")


def _onde(trechos: list) -> str:
    """'em 0:12 (0,5 s), 1:03 (2,0 s) e mais 3 lugares'"""
    partes = [f"{relogio(t['inicio'])} ({_br(t['fim'] - t['inicio'])} s)" for t in trechos[:4]]
    if len(trechos) > 4:
        partes.append(f"e mais {len(trechos) - 4} lugar{'es' if len(trechos) > 5 else ''}")
    return ", ".join(partes)


def relogio(t: float) -> str:
    """'1:02.3' ou '1:02:03.4': o tempo curto que aparece para o dono."""
    t = max(0.0, round(float(t), 1))
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h}:{m:02d}:{s:04.1f}" if h else f"{m}:{s:04.1f}"


def julgar(medida: dict, tipo: str = "", esperados=(), limites: dict | None = None) -> list:
    """O que esta fora do limite: [{"id", "gravidade": "bloqueia"|"avisa", "texto", "trechos"}] (vazia = tudo certo).
    esperados = [{"inicio", "fim", "tipo": "preto"|"congelado"|"silencio" (opcional), "motivo"}]: o que e de proposito.
    """
    lim = limites if limites is not None else limites_de(tipo)
    graves = {**GRAVIDADE, **(lim.get("gravidade") or {})}
    problemas = []

    def achou(ident, texto, trechos=()):
        problemas.append({"id": ident, "gravidade": graves[ident], "texto": texto, "trechos": list(trechos)[:20]})

    def esperado_de(tipo_do_trecho):
        return [e for e in esperados or [] if e.get("tipo") in (None, "", tipo_do_trecho)]

    if not medida.get("tem_imagem", True):
        achou("sem_imagem", "O arquivo não tem imagem.")
    if not medida.get("tem_som", True):
        achou("sem_som", "O vídeo não tem som.")
    volume, pico = medida.get("volume"), medida.get("pico")
    if lim["volume"] and medida.get("tem_som", True):
        alvo, folga = lim["lufs_alvo"], lim["lufs_folga"]
        if volume is None or volume <= -69:  # -70 LUFS = nada para medir
            achou("volume", "O som está mudo.")
        elif abs(volume - alvo) > folga + 0.05:
            achou("volume", f"Volume {'baixo' if volume < alvo else 'alto'}: {_br(volume)} LUFS (o certo é {_br(alvo, 0)}, "
                  f"com folga de {_br(folga, 0)}).")  # fmt: skip
        if pico is not None and pico > lim["pico_max"] + 0.05:
            achou(
                "pico",
                f"Pico do som em {_br(pico)} dBTP (o máximo é {_br(lim['pico_max'], 0)}): pode chiar no celular.",
            )
    for ident, chave, limite, nome in (("sincronia", "comeco_som_ms", "sincronia_ms", "começa"),
                                       ("fim_som", "fim_som_ms", "fim_som_ms", "termina")):  # fmt: skip
        dif = medida.get(chave)
        if dif is not None and abs(dif) > lim[limite] + 0.5:
            achou(ident, f"O som {nome} {abs(dif):.0f} ms {'depois' if dif > 0 else 'antes'} da imagem (o máximo é "
                  f"{lim[limite]:.0f} ms).")  # fmt: skip
    for ident, lista, minimo, nome in (("preto", "pretos", "preto_s", "Tela preta"),
                                       ("congelado", "congelados", "congelado_s", "Imagem congelada"),
                                       ("silencio", "silencios", "silencio_s", "Silêncio total")):  # fmt: skip
        sobra = [t for t in fora_do_esperado(medida.get(lista) or [], esperado_de(ident))
                 if t["fim"] - t["inicio"] >= lim[minimo] - 1e-6]  # fmt: skip
        if ident == "congelado":  # a tela preta tambem esta parada: conta uma vez so, como preta
            sobra = [t for t in fora_do_esperado(sobra, medida.get("pretos") or [])
                     if t["fim"] - t["inicio"] >= lim[minimo] - 1e-6]  # fmt: skip
        if sobra:
            achou(ident, f"{nome} em {_onde(sobra)}.", sobra)
    claroes = medida.get("claroes") or {}
    n = claroes.get("por_segundo") or 0
    if n > lim["claroes_canal"]:
        passou = n > lim["claroes_acessibilidade"]
        if passou:
            graves["clarao"] = lim.get("clarao_perigoso") or graves["clarao"]
        achou("clarao", f"{n} clarões em 1 segundo (o limite do canal é {lim['claroes_canal']:g}"
              + (f"; acima de {lim['claroes_acessibilidade']:g} é perigoso para quem tem epilepsia" if passou else "")
              + f"): {_onde(claroes.get('trechos') or [])}.", claroes.get("trechos") or [])  # fmt: skip
    if not medida.get("fps_constante", True):
        achou("fps", f"O vídeo tem {medida.get('quadros_irregulares')} quadro(s) fora do ritmo (fps variável).")
    if lim["duracao_max_s"] and medida.get("duracao", 0) > lim["duracao_max_s"]:
        achou("duracao", f"Passou do tamanho: {_br(medida['duracao'])} s (o máximo é {lim['duracao_max_s']:.0f} s).")
    return problemas


# ------------------------------------------------------------------ folha de quadros
def _quadro(video: Path, t: float, largura: int, altura: int):
    """Um quadro do video no segundo t (numpy RGB), ou None. Pula direto para o lugar: nao le a live desde o comeco."""
    import numpy as np

    cmd = [achar_programa("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error", "-ss", f"{max(0.0, t):.3f}",
           "-i", str(video), "-map", "0:v:0", "-frames:v", "1", "-vf", f"scale={largura}:{altura}:flags=bicubic",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]  # fmt: skip
    r = subprocess.run(cmd, capture_output=True, creationflags=SEM_JANELA)
    if len(r.stdout) < largura * altura * 3:
        return None
    return np.frombuffer(r.stdout, dtype=np.uint8, count=largura * altura * 3).reshape(altura, largura, 3)


def folha_de_quadros(video: Path, tempos, destino: Path, colunas: int = 4, largura: int = 320) -> Path:
    """Uma imagem so com os quadros pedidos e o tempo escrito em cada um. tempos = [segundo, ...] ou
    [(segundo, "o que e")]. Serve para olhar cada emenda e cada efeito sem abrir o video."""
    import numpy as np

    video, destino = Path(video), Path(destino)
    pedidos = [(float(t[0]), str(t[1])) if isinstance(t, (tuple, list)) else (float(t), "") for t in tempos]
    if not pedidos:
        raise ValueError("a folha de quadros precisa de pelo menos um tempo")
    sonda = _sonda(video)
    if not sonda["imagem"]:
        raise RuntimeError("o vídeo não tem imagem")
    duracao, fps = _numero(sonda["formato"].get("duration")), _taxa(sonda["imagem"].get("avg_frame_rate")) or 30
    w, h = int(sonda["imagem"].get("width") or 16), int(sonda["imagem"].get("height") or 9)
    larg = (largura if w >= h else round(largura * 0.6)) // 2 * 2
    alt = max(2, round(larg * h / w / 2) * 2)
    ultimo = max(0.0, duracao - 2 / fps)  # pedir o fim exato do arquivo nao devolve quadro nenhum
    with ThreadPoolExecutor(max_workers=2) as linhas:
        quadros = list(linhas.map(lambda p: _quadro(video, min(p[0], ultimo), larg, alt), pedidos))
    colunas = max(1, min(int(colunas), len(pedidos)))
    borda, faixa = 8, 26
    linhas_n = -(-len(pedidos) // colunas)
    tw, th = colunas * (larg + borda) + borda, linhas_n * (alt + faixa + borda) + borda
    tw, th = tw + tw % 2, th + th % 2
    tela = np.full((th, tw, 3), 0x16, dtype=np.uint8)
    textos = []
    for k, ((t, nome), q) in enumerate(zip(pedidos, quadros)):
        x, y = borda + (k % colunas) * (larg + borda), borda + (k // colunas) * (alt + faixa + borda)
        tela[y : y + alt, x : x + larg] = q if q is not None else 0x30
        textos.append((x + 2, y + alt + 3, relogio(t) + (f"  {nome}" if nome else "") + ("" if q is not None else
                                                                                         "  (sem quadro)")))  # fmt: skip
    destino.parent.mkdir(parents=True, exist_ok=True)
    _gravar_imagem(tela, textos, destino, larg)
    return destino


def _gravar_imagem(tela, textos: list, destino: Path, larg: int):
    """Escreve os textos (com o mesmo motor das legendas) e grava a imagem."""
    alt, tw = tela.shape[:2]
    letras = max(12, int(larg / 9.5))  # quantas letras cabem embaixo de um quadro
    limpo = [(x, y, re.sub(r"[{}\\\r\n]", " ", t)) for x, y, t in textos]
    ass = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {tw}", f"PlayResY: {alt}", "WrapStyle: 2", "",
           "[V4+ Styles]", "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, "
           "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
           "Style: T,Arial,17,&H00EDEDED,&H00161616,&H00161616,0,1,0,0,7,0,0,0,1", "", "[Events]",
           "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
           *(f"Dialogue: 0,0:00:00.00,0:00:10.00,T,,0,0,0,,{{\\pos({x},{y})}}"
             + (t if len(t) <= letras else t[: letras - 1] + "…") for x, y, t in limpo)]  # fmt: skip
    with tempfile.TemporaryDirectory(prefix="folha_") as pasta:
        (Path(pasta) / "t.ass").write_text("\n".join(ass) + "\n", encoding="utf-8")
        saida = destino.resolve()
        cmd = [achar_programa("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt",
               "rgb24", "-s", f"{tw}x{alt}", "-r", "1", "-i", "pipe:0", "-vf", "ass=t.ass", "-frames:v", "1",
               "-update", "1", "-q:v", "3", str(saida)]  # fmt: skip
        r = subprocess.run(cmd, input=tela.tobytes(), capture_output=True, cwd=pasta, creationflags=SEM_JANELA)
        if r.returncode != 0:  # sem o motor de legenda: a folha sai sem os textos
            k = cmd.index("-vf")
            r = subprocess.run(cmd[:k] + cmd[k + 2 :], input=tela.tobytes(), capture_output=True, cwd=pasta,
                               creationflags=SEM_JANELA)  # fmt: skip
    if r.returncode != 0:
        raise RuntimeError("não consegui gravar a folha de quadros: " + r.stderr.decode("utf-8", "replace")[-300:])


# ------------------------------------------------------------------ uso direto
def resumo(medida: dict) -> str:
    """Os numeros em portugues simples (uma linha por assunto)."""

    def ou(valor, texto):
        return texto if valor is not None else "não medido"

    claroes = medida.get("claroes")
    linhas = [
        f"Duração: {tempo_txt(medida['duracao'])}  ({medida['largura']}x{medida['altura']}, {medida['fps']:g} fps"
        + (")" if medida["fps_constante"] else ", variável)"),
        "Volume: " + ou(medida["volume"], f"{_br(medida['volume'] or 0)} LUFS, pico {_br(medida['pico'] or 0)} dBTP"),
        "Som e imagem: " + ou(medida["comeco_som_ms"], f"diferença de {medida['comeco_som_ms'] or 0:.0f} ms no começo e "
                              f"{medida['fim_som_ms'] or 0:.0f} ms no fim"),
        f"Tela preta: {len(medida['pretos'])}   Congelado: {len(medida['congelados'])}   "
        f"Silêncios: {len(medida['silencios'])}",
        "Clarões no pior segundo: " + ou(claroes, str((claroes or {}).get("por_segundo"))),
        "Trocas de imagem por minuto: " + ou(medida["trocas"], _br(medida["trocas_por_minuto"] or 0)),
    ]  # fmt: skip
    return "\n".join(linhas)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    tipo = sys.argv[sys.argv.index("--tipo") + 1] if "--tipo" in sys.argv[:-1] else ""
    args = [a for a in args if a != tipo]
    if not args:
        raise SystemExit("Uso: python -m qualidade.medidas <vídeo> [--tipo short|episodio|serie|previa] [--rapido]")
    rapido = True if "--rapido" in sys.argv else (False if "--completo" in sys.argv else None)
    ultimo = [0.0]

    def avancar(f):
        if time.monotonic() - ultimo[0] > 0.5:
            ultimo[0] = time.monotonic()
            print(f"\rMedindo o vídeo  {f * 100:5.1f}%", end="", flush=True)

    m = medir(Path(args[0]), avancar, rapido=rapido)
    print("\r" + " " * 40 + "\r" + resumo(m))
    problemas = julgar(m, tipo)
    print("\nNenhum problema achado." if not problemas else "\nProblemas:")
    for p in problemas:
        print(f"  [{'BLOQUEIA' if p['gravidade'] == 'bloqueia' else 'avisa'}] {p['texto']}")
    print(f"\n(medido em {m['demorou_s']:.0f} s{', modo rápido' if m['rapido'] else ''})")


if __name__ == "__main__":
    rodar(main)
