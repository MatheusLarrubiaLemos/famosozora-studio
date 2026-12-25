# MEDE A EDICAO de um video pronto, sem o Claude: onde o EDITOR cortou, onde deu zoom, quando a camera cresceu, texto na tela,
# musica, efeito sonoro e pausas. Tudo sai em numeros; nenhum quadro e gravado.
#
# Corte do editor x corte do jogo: cutscene, morte e troca de camera do jogo tambem mudam a tela inteira. A camera do streamer
# e a testemunha: ela esta numa caixa da tela (procurada pelas bordas que nunca saem do lugar) e so pula junto quando foi o editor.
# Sem camera na tela, quem decide e o som (ele tambem pulou? a fala foi interrompida?). Sem certeza, o corte nao conta.
#
# A imagem e lida uma vez so, em cinza e pequena (320 x 180), a 30 quadros por segundo; um video de 3 horas cabe na memoria.
from bisect import bisect_left
from pathlib import Path

from qualidade import medidas

VERSAO = 2
FPS = 30
LADO = (320, 180)  # a tela encolhida (em pe: 180 x 320)
METADE = 2  # as contas de zoom usam a tela na metade disto
PULO = 2.5  # um corte mexe isto a mais que o movimento normal em volta dele
PULO_MIN = 3.0  # e pelo menos isto (0 a 100)
JANELA_PULO = 15  # quadros olhados de cada lado para saber o movimento normal
ESCALAS = (1.04, 1.07, 1.10, 1.14, 1.18, 1.22, 1.27, 1.32, 1.40)
ZOOM_GANHO = 0.62  # a tela esticada precisa bater bem melhor que a tela como esta (erro no maximo isto do outro)
CENTROS = [
    (cy, cx) for cy in (0.5, 0.25, 0.75) for cx in (0.5, 0.25, 0.75)
]  # o zoom pode ir para o meio ou para o rosto
FIXAS_MIN = 60  # pontos de borda parada para servir de regua
ZOOM_LENTO = 1.2  # segundos: subindo por mais que isto, o zoom e "lento"
PASSO_ZOOM = 6  # quadros entre uma conferencia e outra do zoom lento
SOM_PASSO = 0.05
SOM_PULO = 2.2
MUITA_DUVIDA = 0.30  # mais que isto sem certeza: os cortes deste video nao ensinam nada


# ------------------------------------------------------------------ 1. a caixa da camera
def achar_caixa(bordas_x, bordas_y, minimo: float = 0.55):
    """bordas_x[y, x] = em quantos dos quadros vistos (0 a 1) ha uma borda em pe ali; bordas_y, a deitada. Devolve (x0, y0, x1,
    y1) da caixa que nunca sai do lugar, ou None. A caixa encosta em pelo menos um canto da tela ou vai de lado a lado.
    """
    import numpy as np

    alt, larg = bordas_x.shape
    sx = np.vstack([np.zeros((1, larg)), np.cumsum(bordas_x, axis=0)])
    sy = np.hstack([np.zeros((alt, 1)), np.cumsum(bordas_y, axis=1)])
    melhor, nota = None, minimo

    def testar(x0, y0, x1, y1):
        nonlocal melhor, nota
        lados = []
        if x0 > 0:
            lados.append((sx[y1, x0] - sx[y0, x0]) / (y1 - y0))
        if x1 < larg:
            lados.append((sx[y1, x1] - sx[y0, x1]) / (y1 - y0))
        if y0 > 0:
            lados.append((sy[y0, x1] - sy[y0, x0]) / (x1 - x0))
        if y1 < alt:
            lados.append((sy[y1, x1] - sy[y1, x0]) / (x1 - x0))
        area = (x1 - x0) * (y1 - y0) / (larg * alt)
        if lados and 0.015 <= area <= 0.6 and min(lados) >= nota + (0.02 if melhor else 0):
            melhor, nota = (x0, y0, x1, y1), min(lados)

    for y in range(alt // 8, alt * 7 // 8):  # tela dividida: a camera em cima ou embaixo, de lado a lado
        testar(0, 0, larg, y)
        testar(0, y, larg, alt)
    if melhor:
        return melhor
    # as linhas que tem um pedaco comprido de borda: so elas podem ser um lado da caixa
    colunas = [x for x in range(4, larg - 3) if _maior_pedaco(bordas_x[:, x], minimo) >= alt * 0.08]
    linhas = [y for y in range(4, alt - 3) if _maior_pedaco(bordas_y[y], minimo) >= larg * 0.08]
    if len(colunas) > 60 or len(linhas) > 60:  # tela cheia de borda parada (menu, tabela): nao da para saber
        return None
    xs, ys = [0, *colunas, larg], [0, *linhas, alt]
    for i, x0 in enumerate(xs):
        for x1 in xs[i + 1 :]:
            if x1 - x0 < larg * 0.1 or x1 - x0 == larg:
                continue
            for j, y0 in enumerate(ys):
                for y1 in ys[j + 1 :]:
                    if y1 - y0 >= alt * 0.1:
                        testar(x0, y0, x1, y1)
    return melhor


def _maior_pedaco(linha, minimo: float) -> int:
    return max((b - a for a, b in medidas._corridas(linha >= minimo)), default=0)


class _Bordas:
    """Em quantos quadros cada ponto da tela tem borda (1 quadro por segundo basta)."""

    def __init__(self, alt: int, larg: int):
        import numpy as np

        self.x, self.y, self.n = np.zeros((alt, larg)), np.zeros((alt, larg)), 0

    def ver(self, quadros):
        import numpy as np

        for q in quadros.astype(np.int16):
            dx, dy = np.abs(q[:, 1:] - q[:, :-1]) >= 14, np.abs(q[1:] - q[:-1]) >= 14
            # a borda pode cair 1 ponto para o lado de um quadro para o outro
            self.x[:, 1:] += dx
            self.y[1:] += dy
            self.n += 1

    def caixa(self):
        if self.n < 5:
            return None
        return achar_caixa(self.x / self.n, self.y / self.n)

    def fixas(self):
        """Os pontos (y, x) de borda que quase nunca saem do lugar (a caixa da camera, o placar): a regua do zoom lento."""
        import numpy as np

        if self.n < 5:
            return np.zeros((0, 2), int)
        pontos = np.argwhere(np.maximum(self.x, self.y) / self.n >= 0.6)
        return pontos[:: max(1, len(pontos) // 400)]


# ------------------------------------------------------------------ 2. o que cada quadro diz
class Olho:
    """Recebe os quadros (n, alt, larg) em ordem. Guarda so as contas de cada um."""

    def __init__(self, alt: int, larg: int, caixa, fixas=()):
        import numpy as np

        self.alt, self.larg, self.caixa, self.n = alt, larg, caixa, 0
        self.dentro = np.zeros((alt, larg), bool)
        if caixa:
            x0, y0, x1, y1 = caixa
            self.dentro[y0:y1, x0:x1] = True
        self.fora = ~self.dentro
        self.d_dentro, self.d_fora, self.pecas = [], [], []
        self.zooms, self.lentos, self.moldura = {}, [], []
        self.textos = []
        self._antes = None
        self._tabelas = {(s, c): self._tabela(s, *c) for s in ESCALAS for c in CENTROS}
        self._regua = self._montar_regua(np.asarray(fixas)) if len(fixas) >= FIXAS_MIN else None
        self._bloco_h, self._bloco_w = 10, 20

    def _tabela(self, s: float, cy: float, cx: float):
        """De onde vem cada ponto da tela esticada s vezes em volta de (cy, cx), na tela pela metade."""
        import numpy as np

        a, b = self.alt // METADE, self.larg // METADE
        y = np.clip(np.round((np.arange(a) - (a - 1) * cy) / s + (a - 1) * cy), 0, a - 1).astype(int)
        x = np.clip(np.round((np.arange(b) - (b - 1) * cx) / s + (b - 1) * cx), 0, b - 1).astype(int)
        return y[:, None], x[None, :]

    def _montar_regua(self, fixas):
        """Onde as bordas paradas estariam em cada escala: (escalas, y, x, quais continuam na tela)."""
        import numpy as np

        escalas, ys, xs = [], [], []
        for s in np.arange(1.0, 1.51, 0.02):
            for cy, cx in CENTROS if s > 1 else CENTROS[:1]:
                escalas.append(round(float(s), 2))
                ys.append((fixas[:, 0] - (self.alt - 1) * cy) * s + (self.alt - 1) * cy)
                xs.append((fixas[:, 1] - (self.larg - 1) * cx) * s + (self.larg - 1) * cx)
        y, x = np.round(ys).astype(int), np.round(xs).astype(int)
        dentro = (y >= 1) & (y < self.alt - 1) & (x >= 1) & (x < self.larg - 1)
        serve = dentro.mean(axis=1) >= 0.3
        return np.array(escalas)[serve], np.where(dentro, y, 0)[serve], np.where(dentro, x, 0)[serve], dentro[serve]

    def _escala_da_tela(self, q) -> float:
        """Quanto a tela inteira esta esticada agora (1 = normal; 0 = as bordas paradas sumiram)."""
        import numpy as np

        borda = np.zeros(q.shape, bool)
        borda[:, 1:] = np.abs(q[:, 1:] - q[:, :-1]) >= 14
        borda[1:] |= np.abs(q[1:] - q[:-1]) >= 14
        gorda = borda.copy()  # folga de 1 ponto para cada lado
        gorda[1:] |= borda[:-1]
        gorda[:-1] |= borda[1:]
        gorda[:, 1:] |= borda[:, :-1]
        gorda[:, :-1] |= borda[:, 1:]
        escalas, y, x, dentro = self._regua
        notas = (gorda[y, x] & dentro).sum(axis=1) / dentro.sum(axis=1)
        k = int(notas.argmax())
        if notas[0] >= notas[k] - 0.12:
            k = 0
        return float(escalas[k]) if notas[k] >= 0.7 and notas[k] >= gorda.mean() + 0.2 else 0.0

    def _pequeno(self, q):
        a, b = self.alt // METADE, self.larg // METADE
        return q[: a * METADE, : b * METADE].reshape(a, METADE, b, METADE).mean(axis=(1, 3)).astype("float32")

    def _escala(self, antes, agora) -> tuple:
        """(escala, quanto ficou melhor): agora = antes esticado? Escala menor que 1 = voltou do zoom."""
        import numpy as np

        base = float(np.abs(agora - antes).mean()) + 1e-3
        melhor, erro = 1.0, base
        for (s, _), (y, x) in self._tabelas.items():
            for escala, e in ((s, np.abs(agora - antes[y, x]).mean()), (1 / s, np.abs(antes - agora[y, x]).mean())):
                if e < erro:
                    melhor, erro = escala, float(e)
        return melhor, erro / base

    def ver(self, quadros):
        import numpy as np

        q = quadros.astype(np.int16)
        ultimo = q[:1] if self._antes is None else self._antes[None]
        dif = np.abs(q - np.concatenate([ultimo, q[:-1]])).astype(np.float32) * (100 / 219)
        tudo = dif.reshape(len(q), -1)
        self.d_fora.append(tudo[:, self.fora.ravel()].mean(axis=1))
        if self.caixa:
            self.d_dentro.append(tudo[:, self.dentro.ravel()].mean(axis=1))
            self.moldura.append(self._forca_da_moldura(q))
        media = tudo.mean(axis=1)
        anterior = ultimo[0]
        for k in range(len(q)):
            n = self.n + k
            if media[k] >= PULO_MIN:  # pulou: foi zoom seco?
                escala, erro = self._escala(self._pequeno(anterior if k == 0 else q[k - 1]), self._pequeno(q[k]))
                if erro <= ZOOM_GANHO:
                    self.zooms[n] = escala
            if n % PASSO_ZOOM == 0:
                if self._regua is not None:
                    self.lentos.append((n, self._escala_da_tela(q[k])))
                self._texto(n, q[k])
        self._antes = q[-1].copy()
        self.n += len(q)

    def _forca_da_moldura(self, q):
        """Quanto da borda da caixa esta no lugar em cada quadro (0 a 1)."""
        import numpy as np

        x0, y0, x1, y1 = self.caixa
        lados = []
        if x0 > 0:
            lados.append(np.abs(q[:, y0:y1, x0] - q[:, y0:y1, x0 - 1]) >= 14)
        if x1 < self.larg:
            lados.append(np.abs(q[:, y0:y1, x1] - q[:, y0:y1, x1 - 1]) >= 14)
        if y0 > 0:
            lados.append(np.abs(q[:, y0, x0:x1] - q[:, y0 - 1, x0:x1]) >= 14)
        if y1 < self.alt:
            lados.append(np.abs(q[:, y1, x0:x1] - q[:, y1 - 1, x0:x1]) >= 14)
        return np.concatenate(lados, axis=1).mean(axis=1)

    def _texto(self, n: int, q):
        """Os pedacos da tela com letra: muita borda forte (claro e escuro colados)."""
        import numpy as np

        h, w = self._bloco_h, self._bloco_w
        a, b = self.alt // h, self.larg // w
        forte = np.zeros_like(q, dtype=bool)
        forte[:, 1:] = np.abs(q[:, 1:] - q[:, :-1]) >= 60
        self.textos.append(forte[: a * h, : b * w].reshape(a, h, b, w).mean(axis=(1, 3)) >= 0.14)


# ------------------------------------------------------------------ 3. as contas de cada coisa (numeros puros)
def pulos(dif, minimo: float = PULO_MIN) -> list:
    """Os quadros em que a imagem pulou: muito acima do movimento normal de meio segundo antes e depois."""
    import numpy as np

    dif = np.asarray(dif, dtype=np.float32)
    if not len(dif):
        return []
    fortes, out = np.flatnonzero(dif >= minimo).tolist(), []
    for k in fortes:
        if k == 0:
            continue
        volta = np.concatenate([dif[max(1, k - JANELA_PULO) : k], dif[k + 1 : k + 1 + JANELA_PULO]])
        normal = float(np.percentile(volta, 90)) if len(volta) else 0.0
        if dif[k] >= PULO * normal and not (out and k - out[-1] <= 2):
            out.append(k)
    return out


def _perto(lista: list, k, folga) -> bool:
    i = bisect_left(lista, k - folga)
    return i < len(lista) and lista[i] <= k + folga


def pulou_o_som(bandas, t: float) -> bool | None:
    """O som mudou de repente em t? bandas = o som em pedacos de 0,05 s (dB por faixa de frequencia). None = nao da para saber."""
    import numpy as np

    k, n = int(round(t / SOM_PASSO)), len(bandas)
    if k < 6 or k > n - 6:
        return None

    def salto(i):
        return float(np.abs(bandas[i : i + 3].mean(axis=0) - bandas[i - 3 : i].mean(axis=0)).mean())

    aqui = max(salto(i) for i in (k - 1, k, k + 1))
    volta = [salto(i) for i in range(max(3, k - 60), min(n - 3, k + 60)) if abs(i - k) > 4]
    return aqui >= 3.0 and aqui >= SOM_PULO * float(np.median(volta)) if volta else None


def fala_cortada(inicios: list, palavras: list, t: float) -> bool | None:
    """A fala segue por cima do corte sem respirar (a pausa e curta demais para ser natural)? None = ninguem fala ali."""
    k = bisect_left(inicios, t)
    if not 0 < k < len(palavras):
        return None
    antes, depois = palavras[k - 1], palavras[k]
    if depois[0] - antes[1] > 1.2 or t - antes[1] > 0.6 or depois[0] - t > 0.6:
        return None
    return depois[0] - antes[1] < 0.12


def separar_cortes(fora: list, dentro: list | None, bandas, palavras: list, zooms=(), pontas=()) -> dict:
    """Do editor, do jogo ou sem certeza. fora / dentro = quadros em que o jogo / a camera pulou (dentro None = sem camera)."""
    editor, jogo, duvida = [], [], []
    inicios, zooms, pontas = [w[0] for w in palavras], sorted(zooms), sorted(pontas)
    todos = sorted(set(fora) | set(dentro or []))
    ultimo = -9
    for k in todos:
        if k - ultimo <= 2 or _perto(zooms, k, 1) or _perto(pontas, k, PASSO_ZOOM - 1):
            continue
        ultimo, t = k, round(k / FPS, 3)
        if dentro is not None:
            f, d = _perto(fora, k, 1), _perto(dentro, k, 1)
            (editor if f and d else jogo if f else duvida).append(t)
            continue
        som, fala = pulou_o_som(bandas, t), fala_cortada(inicios, palavras, t)
        if som and fala is not None and fala:
            editor.append(t)
        elif som is False and not fala:
            jogo.append(t)
        else:
            duvida.append(t)
    total = len(editor) + len(jogo) + len(duvida)
    return {
        "editor": editor,
        "jogo": jogo,
        "sem_certeza": duvida,
        "confiavel": len(duvida) <= MUITA_DUVIDA * max(1, total),
    }


def zooms_da_regua(escalas: list, secos=()) -> list:
    """[{"inicio", "fim", "escala", "lento"}] pela escala da tela a cada PASSO_ZOOM quadros (1 = normal, 0 = nao da para ver)."""
    out, aberto = [], []
    secos = sorted(secos)
    for n, s in [*escalas, (10**9, 1.0)]:
        if s >= 1.03:
            aberto.append((n, s))
            continue
        if s == 0 and aberto and n - aberto[-1][0] <= PASSO_ZOOM * 2:
            continue
        if len(aberto) >= 2:
            maior = max(x for _, x in aberto)
            chegou = next(k for k, x in aberto if x >= maior - 0.03)
            ini, subida = aberto[0][0], (chegou - aberto[0][0]) / FPS
            i = bisect_left(secos, ini - PASSO_ZOOM - 1)
            if i < len(secos) and secos[i] <= ini + 1:
                ini = secos[i]  # o salto diz o quadro certo
            out.append({"inicio": round(ini / FPS, 2), "fim": round((aberto[-1][0] + PASSO_ZOOM / 2) / FPS, 2),
                        "escala": round(maior, 3), "lento": subida >= ZOOM_LENTO})  # fmt: skip
        aberto = []
    return out


def zooms_secos(secos: dict, cortes: list, duracao: float) -> list:
    """Sem borda parada na tela so da para ver o zoom que entra de uma vez: do salto ate a volta (outro salto, um corte ou 8 s)."""
    out, aberto = [], None
    cortes = sorted(cortes)
    for k in sorted(secos):
        t, s = k / FPS, secos[k]
        if s > 1:
            if aberto and t - aberto[0] < 0.4:  # subiu em dois passos: e o mesmo
                aberto[1] *= s
                continue
            if aberto:
                out.append(_zoom(aberto, t, cortes))
            aberto = [t, s]
        elif aberto:
            out.append(_zoom(aberto, t, cortes))
            aberto = None
    if aberto:
        out.append(_zoom(aberto, duracao, cortes))
    return out


def _zoom(aberto: list, ate: float, cortes: list) -> dict:
    t, s = aberto
    i = bisect_left(cortes, t + 0.1)
    fim = min(ate, t + 8.0, cortes[i] if i < len(cortes) else ate)
    return {"inicio": round(t, 2), "fim": round(fim, 2), "escala": round(s, 3), "lento": False}


def camera_grande(moldura, zooms: list) -> list:
    """Quando a caixa da camera sumiu por 0,5 a 10 s e voltou: ela cresceu para a tela toda (ou saiu)."""
    import numpy as np

    m = np.asarray(moldura)
    if not len(m):
        return []
    normal = float(np.median(m))
    if normal < 0.4:
        return []
    out = []
    for a, b in medidas._corridas(m < normal * 0.45):
        t0, t1 = a / FPS, b / FPS
        if a and b < len(m) and 0.5 <= t1 - t0 <= 10 and not any(z["inicio"] < t1 and z["fim"] > t0 for z in zooms):
            out.append({"inicio": round(t0, 2), "fim": round(t1, 2)})
    return out


def textos_na_tela(mapas, palavras: list, alt: int, bloco_h: int = 10) -> dict:
    """{"legenda": fracao da fala com letra na mesma linha, "textos": [{"inicio", "fim", "y"}]}. Letra que nunca some (vida, placar) e do
    jogo; a linha que acompanha a fala o tempo todo e a legenda. mapas = um por PASSO_ZOOM quadros."""
    import numpy as np

    if not mapas:
        return {"legenda": 0.0, "textos": []}
    m = np.stack(mapas)
    passo = PASSO_ZOOM / FPS
    m &= m.mean(axis=0) < 0.6  # sempre ali: e do jogo
    linhas = m.sum(axis=2) >= 2  # duas casas lado a lado, no minimo
    fala = np.zeros(len(m), bool)
    for a, b, *_ in palavras:
        fala[int(a / passo) : int(b / passo) + 1] = True
    legenda, textos = 0.0, []
    for y in range(linhas.shape[1]):
        cobre = float(linhas[fala, y].mean()) if fala.any() else 0.0
        if cobre >= 0.5:
            legenda = max(legenda, cobre)
            continue
        for a, b in medidas._corridas(linhas[:, y]):
            if 0.4 <= (b - a) * passo <= 10:
                textos.append(
                    {
                        "inicio": round(a * passo, 2),
                        "fim": round(b * passo, 2),
                        "y": round((y + 0.5) * bloco_h / alt, 2),
                    }
                )
    textos.sort(key=lambda t: t["inicio"])
    juntos = []
    for t in textos:  # duas linhas do mesmo texto
        if juntos and abs(juntos[-1]["inicio"] - t["inicio"]) <= 0.3 and abs(juntos[-1]["y"] - t["y"]) <= 0.2:
            juntos[-1]["fim"] = max(juntos[-1]["fim"], t["fim"])
        else:
            juntos.append(t)
    return {"legenda": round(legenda, 2), "textos": juntos}


def efeitos_sonoros(volume, palavras: list, reacoes: list) -> list:
    """Som curto e forte, sem fala nem reacao por cima, acima do som continuo em volta. volume = dB a cada 0,1 s."""
    import numpy as np

    v = np.asarray(volume, dtype=np.float32)
    ocupado = np.zeros(len(v), bool)
    for a, b, *_ in [*palavras, *((r["inicio"], r["fim"]) for r in reacoes)]:
        ocupado[max(0, int(a * 10)) : int(b * 10) + 1] = True
    out = []
    for a, b in medidas._corridas(v >= 25):
        for k in range(a, b):
            if ocupado[k] or (out and k / 10 - out[-1] < 0.8):
                continue
            antes, depois = v[max(0, k - 12) : max(0, k - 1)], v[k + 10 : k + 16]
            if (
                len(antes) >= 5
                and v[k] - float(np.median(antes)) >= 9
                and (not len(depois) or v[k] - float(np.median(depois)) >= 6)
            ):
                out.append(round(k / 10, 1))
    return out


def silencios(volume, minimo: float = 0.3) -> list:
    """Pedacos em que o som caiu para quase nada (12 dB abaixo do normal dali em volta)."""
    import numpy as np

    v = np.asarray(volume, dtype=np.float32)
    if len(v) < 20:
        return []
    normal = float(np.median(v[v > 5])) if (v > 5).any() else 0.0
    return [{"inicio": round(a / 10, 1), "fim": round(b / 10, 1)} for a, b in medidas._corridas(v < normal - 12)
            if (b - a) / 10 >= minimo]  # fmt: skip


# ------------------------------------------------------------------ 4. o som
class _Bandas:
    """O som em 16 faixas de frequencia a cada 0,05 s: para saber se ele pulou junto com a imagem."""

    def __init__(self, taxa: int):
        import numpy as np

        self.n = int(taxa * SOM_PASSO)
        freq = np.fft.rfftfreq(self.n, 1 / taxa)
        self.cortes = np.searchsorted(freq, np.geomspace(100, 7500, 17))
        self.partes, self.resto = [], np.zeros(0, np.float32)

    def receber(self, cru: bytes):
        import numpy as np

        som = np.concatenate([self.resto, np.frombuffer(cru, dtype="<i2").astype(np.float32) / 32768])
        k = len(som) // self.n
        self.resto = som[k * self.n :]
        if k:
            f = np.abs(np.fft.rfft(som[: k * self.n].reshape(k, self.n) * np.hanning(self.n), axis=1)) ** 2
            soma = np.hstack([np.zeros((k, 1)), np.cumsum(f, axis=1)])
            faixas = soma[:, np.maximum(self.cortes[1:], self.cortes[:-1] + 1)] - soma[:, self.cortes[:-1]]
            self.partes.append((10 * np.log10(faixas + 1e-5)).astype(np.float32))

    def tudo(self):
        import numpy as np

        return np.concatenate(self.partes) if self.partes else np.zeros((0, 16), np.float32)


class _ComMusica:
    """O modelo de sons do Studio, que alem das reacoes anota a nota de MUSICA de cada janela."""

    CLASSES = ("Music", "Background music", "Theme music", "Soundtrack music", "Musical instrument", "Electronic music",
               "Hip hop music", "Rock music")  # fmt: skip

    def __init__(self, modelo):
        self.modelo, self.nomes, self.escuta, self.notas = modelo, modelo.nomes, None, {}
        self.quais = [modelo.nomes.index(c) for c in self.CLASSES if c in modelo.nomes]

    def ouvir(self, audio):
        notas = self.modelo.ouvir(audio)
        self.notas[len(self.escuta.notas)] = max((float(notas[k]) for k in self.quais), default=0.0)
        return notas


def ouvir(video: Path, cancelar=None, modelo=None) -> dict:
    """{"eventos", "volume", "bandas", "musica"}. Sem o modelo de sons, sobram o volume e as faixas."""
    import numpy as np

    from autoedit import eventos
    from nucleo.comum import carregar_config

    bandas = _Bandas(eventos.TAXA)
    com = _ComMusica(modelo or eventos._carregar_modelo())
    escuta, conta = eventos._ajustes(carregar_config(), None)
    ouvido = eventos._Escuta(com, escuta["janela"], escuta["passo"])
    com.escuta = ouvido

    def ler(cru):
        ouvido.receber(cru)
        bandas.receber(cru)

    eventos._ler_som(Path(video), None, ler, cancelar)
    ouvido.terminar()
    leitura = ouvido.resultado()
    notas = np.zeros(len(ouvido.notas), np.float32)
    for k, n in com.notas.items():
        notas[k] = n
    musica = [{"inicio": round(a, 1), "fim": round(b, 1)} for a, b, *_ in
              eventos.agrupar(notas, escuta["janela"], escuta["passo"], 0.35, 0.2, 2.0)] if len(notas) else []  # fmt: skip
    return {"leitura": leitura, "ajustes": {**escuta, **conta}, "bandas": bandas.tudo(), "musica": musica,
            "volume": eventos._numeros(leitura["volume"]).astype(np.float32) / 255 * 60}  # fmt: skip


# ------------------------------------------------------------------ 5. tudo junto
class NaoServe(RuntimeError):
    """O video nunca vai servir para estudar (curto, longo, pela metade): nao adianta tentar de novo."""


def ver(video: Path, cancelar=None, menor: float = 0.0, maior: float = float("inf")) -> dict:
    """A parte da imagem: a caixa da camera e as contas de cada quadro. menor e maior = a duracao aceita, em segundos."""
    sonda = medidas._sonda(video)
    if not sonda["imagem"]:
        raise NaoServe("este vídeo não tem imagem")
    if not menor <= medidas._numero(sonda["formato"].get("duration"), menor) <= maior:  # antes de ler horas de video
        raise NaoServe("este vídeo é curto ou longo demais para estudar")
    w, h = int(sonda["imagem"].get("width") or 16), int(sonda["imagem"].get("height") or 9)
    for d in sonda["imagem"].get("side_data_list") or []:
        if abs(int(d.get("rotation") or 0)) in (90, 270):
            w, h = h, w
    larg, alt = LADO if w >= h else LADO[::-1]
    duracao = medidas._numero(sonda["formato"].get("duration"))
    bordas = _Bordas(alt, larg)
    medidas._passar(video, larg, alt, "fps=1" if duracao > 40 else "fps=4", bordas.ver, cancelar=cancelar)
    olho = Olho(alt, larg, bordas.caixa(), bordas.fixas())
    medidas._passar(video, larg, alt, f"fps={FPS}", olho.ver, cancelar=cancelar)
    lido, promete = olho.n / FPS, medidas._numero(sonda["imagem"].get("duration")) or duracao
    if promete - lido > 2 and lido < 0.9 * promete:
        raise NaoServe("este vídeo está incompleto (o download parou no meio?)")
    if not menor <= lido <= maior:
        raise NaoServe("este vídeo é curto ou longo demais para estudar")
    return {"olho": olho, "duracao": lido, "em_pe": h > w, "tem_som": bool(sonda.get("som"))}


def guardar_visto(visto: dict, arq: Path):
    """As contas da imagem (a parte mais demorada) em disco: se o estudo ceder a vez, ele continua daqui."""
    import numpy as np

    o, vazio = visto["olho"], np.zeros(0, np.float32)

    def juntas(lista):
        return np.concatenate(lista) if lista else vazio

    tmp = arq.with_name("gravando.npz")
    np.savez_compressed(tmp, versao=VERSAO, fora=juntas(o.d_fora), dentro=juntas(o.d_dentro), moldura=juntas(o.moldura),
                        textos=np.array(o.textos, bool), lentos=np.array(o.lentos, float).reshape(-1, 2),
                        zooms=np.array(list(o.zooms.items()), float).reshape(-1, 2), caixa=np.array(o.caixa or [], int),
                        tela=np.array([o.alt, o.larg]), duracao=visto["duracao"], em_pe=visto["em_pe"], tem_som=visto["tem_som"])  # fmt: skip
    tmp.replace(arq)


def ler_visto(arq: Path) -> dict | None:
    """O que guardar_visto gravou, ou None (nao existe, de outra versao ou estragado)."""
    from types import SimpleNamespace

    import numpy as np

    try:
        with np.load(arq, allow_pickle=False) as d:
            if int(d["versao"]) != VERSAO:
                return None
            olho = SimpleNamespace(
                alt=int(d["tela"][0]), larg=int(d["tela"][1]), caixa=tuple(int(x) for x in d["caixa"]) or None,
                d_fora=[d["fora"]] if len(d["fora"]) else [], d_dentro=[d["dentro"]] if len(d["dentro"]) else [],
                moldura=[d["moldura"]] if len(d["moldura"]) else [], textos=list(d["textos"]),
                lentos=[(int(n), float(s)) for n, s in d["lentos"]], zooms={int(n): float(s) for n, s in d["zooms"]})  # fmt: skip
            return {
                "olho": olho,
                "duracao": float(d["duracao"]),
                "em_pe": bool(d["em_pe"]),
                "tem_som": bool(d["tem_som"]),
            }
    except Exception:  # noqa: BLE001 - na duvida, mede de novo
        return None


def juntar(olho: Olho, duracao: float, som: dict | None, palavras: list, reacoes: list) -> dict:
    """As medidas do video, so em numeros. palavras = [(inicio, fim)] do que foi transcrito."""
    import numpy as np

    fora = pulos(np.concatenate(olho.d_fora)) if olho.d_fora else []
    dentro = pulos(np.concatenate(olho.d_dentro)) if olho.d_dentro else None
    bandas = som["bandas"] if som else np.zeros((0, 16), np.float32)
    zooms = zooms_da_regua(olho.lentos, [k for k, s in olho.zooms.items() if s > 1])
    # o zoom que entra de uma vez aparece tambem no salto: vale quando a regua nao viu (sem borda parada, ou ela saiu da tela)
    secos = zooms_secos(olho.zooms, [k / FPS for k in fora if k not in olho.zooms], duracao)
    zooms += [
        z for z in secos if not any(x["inicio"] - 0.5 <= z["fim"] and z["inicio"] <= x["fim"] + 0.5 for x in zooms)
    ]
    zooms.sort(key=lambda z: z["inicio"])
    grandes = camera_grande(np.concatenate(olho.moldura), zooms) if olho.moldura else []
    # entrar e sair do zoom ou da camera grande tambem pula a tela: e edicao, mas ja esta contado
    pontas = [round(x[p] * FPS) for x in [*zooms, *grandes] for p in ("inicio", "fim")]
    cortes = separar_cortes(fora, dentro, bandas, palavras, olho.zooms, pontas)
    volume = som["volume"] if som else []
    return {"versao": VERSAO, "duracao": round(duracao, 2), "camera": bool(olho.caixa), "cortes": cortes, "zooms": zooms,
            "camera_grande": grandes,
            **textos_na_tela(olho.textos, palavras, olho.alt), "musica": som["musica"] if som else [],
            "efeitos": efeitos_sonoros(volume, palavras, reacoes) if som else [], "silencios": silencios(volume) if som else [],
            "reacoes": [{k: r[k] for k in ("tipo", "inicio", "fim", "forca")} for r in reacoes], **ritmo(palavras)}  # fmt: skip


def ritmo(palavras: list) -> dict:
    """Da fala, so os numeros: as pausas, a velocidade e onde cada palavra acaba (nunca o que foi dito)."""
    if len(palavras) < 10:
        return {
            "pausa_maior": None,
            "pausa_longa": None,
            "palavras_por_minuto": None,
            "primeira_fala": palavras[0][0] if palavras else None,
            "fins_da_fala": [],
            "comecos_da_fala": [],
        }
    pausas = sorted(b[0] - a[1] for a, b in zip(palavras, palavras[1:]) if 0.15 <= b[0] - a[1] <= 10)
    falando = sum(min(2.0, b[0] - a[0]) for a, b in zip(palavras, palavras[1:]))
    # no Short, a pausa que quase nunca e passada; no longo, a maior que o editor deixa ficar
    return {"pausa_maior": round(pausas[int(len(pausas) * 0.9)], 2) if pausas else None, "primeira_fala": palavras[0][0],
            "pausa_longa": round(pausas[int(len(pausas) * 0.98)], 2) if pausas else None,
            "comecos_da_fala": [round(w[0], 2) for w in palavras],
            "palavras_por_minuto": round(60 * len(palavras) / max(1.0, falando)), "fins_da_fala": [round(w[1], 2) for w in palavras]}  # fmt: skip
