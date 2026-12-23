# Tudo o que o Studio sabe de uma live para escolher os Shorts, lido uma vez so: a fala com o tempo de cada palavra, as
# risadas e os gritos que o detector ouviu, as marcas que o dono fez durante a live, o chat, os momentos ja achados na
# analise e as sugestoes da serie. Tambem escreve um trecho do jeito que o Claude le: poucas palavras por linha, com a
# hora (em decimos) e as marcas ([RISADA 3s], [O DONO MARCOU: risada]) no lugar em que aconteceram.
# O que faltar (projeto antigo, sem video, sem analise) fica vazio: a escolha segue com o que tem e avisa.
import re
from bisect import bisect_left, bisect_right
from pathlib import Path

from nucleo.comum import ler_json, tempo_txt

PAUSA_DE_LINHA = 0.6  # silencio que separa uma linha da outra no trecho mandado para o Claude
PALAVRAS_POR_LINHA = 8
_LINHA = re.compile(r"\[(\d+):(\d\d):(\d\d)-(\d+):(\d\d):(\d\d)\] ?(.*)")


def hora(t: float) -> str:
    """12.34 -> "00:00:12.3" (o formato dos tempos nos pedidos)."""
    decimos = int(round(max(0.0, float(t)) * 10))
    return f"{tempo_txt(decimos // 10)}.{decimos % 10}"


def _palavras_da_fala(fala: dict) -> list:
    """[(inicio, fim, texto)] de uma fala. Transcricao sem o tempo das palavras: reparte o tempo da fala por igual."""
    achou = [(float(w["i"]), float(w["f"]), str(w.get("p") or "").strip()) for w in fala.get("palavras") or []
             if isinstance(w, dict) and "i" in w and "f" in w]  # fmt: skip
    if achou:
        return [w for w in achou if w[2]]
    ditas = str(fala.get("texto") or "").split()
    a, b = float(fala["inicio"]), float(fala["fim"])
    passo = (b - a) / max(1, len(ditas))
    return [(a + k * passo, a + (k + 1) * passo, p) for k, p in enumerate(ditas)]

VOZES_EM_VOLTA = 12.0  # segundos ouvidos antes e depois de cada reacao


def _falas(pasta: Path) -> list:
    """As falas da transcricao: do transcricao.json ou, se ele faltar, do texto que vai para o Claude."""
    segmentos = (ler_json(pasta / "transcricao.json", {}) or {}).get("segmentos")
    if segmentos:
        return [s for s in segmentos if isinstance(s, dict) and "inicio" in s and "fim" in s]
    arq = pasta / "transcricao_para_claude.txt"
    out = []
    for linha in arq.read_text(encoding="utf-8").splitlines() if arq.exists() else []:
        m = _LINHA.match(linha)
        if m:
            h = [int(x) for x in m.groups()[:6]]
            a, b = h[0] * 3600 + h[1] * 60 + h[2], h[3] * 3600 + h[4] * 60 + h[5]
            out.append({"inicio": float(a), "fim": float(max(b, a + 1)), "texto": m.group(7)})
    return out


class Material:
    def __init__(self, pasta: Path, cfg: dict):
        self.pasta, self.cfg = Path(pasta), cfg
        projeto = ler_json(self.pasta / "projeto.json", {}) or {}
        video = Path(str(projeto.get("video") or ""))
        self.video = video if projeto.get("video") and video.is_file() else None
        self.duracao = float(projeto.get("duracao") or 0)
        serie = projeto.get("serie") if isinstance(projeto.get("serie"), dict) else {}
        self.jogo = str(projeto.get("jogo") or serie.get("nome") or "")
        self.falas = _falas(self.pasta)
        self.palavras = sorted(w for f in self.falas for w in _palavras_da_fala(f))
        self.comecos = [w[0] for w in self.palavras]
        self.eventos, self.marcas, self.chat, self.momentos, self.sugestoes = [], [], [], [], []
        self.no_texto = []  # [(inicio, fim, "[RISADA 3s]")] em ordem: o que entra no meio da fala
        self.marcas_a_mais = []  # as de no_texto que eventos.transcricao_com_marcas nao poe (do dono e das vozes)
        self._pausas = None

    @property
    def fim(self) -> float:
        """Ate onde a live vai (projeto sem a duracao anotada: ate a ultima fala)."""
        return self.duracao or max((w[1] for w in self.palavras), default=0.0)

    @property
    def pausas(self):
        """As pausas entre as palavras, prontas para a busca (autoedit/bordas.py)."""
        if self._pausas is None:
            from autoedit.bordas import Pausas

            self._pausas = Pausas([(i, f) for i, f, _ in self.palavras])
        return self._pausas

    def palavras_em(self, a: float, b: float) -> list:
        """As palavras ditas em [a, b] (as que tem o meio dentro)."""
        k0, k1 = bisect_left(self.comecos, a - 3), bisect_right(self.comecos, b)
        return [w for w in self.palavras[k0:k1] if a <= (w[0] + w[1]) / 2 <= b]

    def marcas_em(self, a: float, b: float) -> list:
        """As marcas ([RISADA 3s]...) que comecam em [a, b]."""
        k0 = bisect_left(self.no_texto, (a,))
        return [m for m in self.no_texto[k0 : bisect_right(self.no_texto, (b, float("inf")))] if a <= m[0] <= b]

    def trecho(self, a: float, b: float, por_linha: int = PALAVRAS_POR_LINHA, do_zero: bool = False) -> str:
        """O trecho [a, b] em linhas curtas: "[00:12:03.5] cara, olha isso aqui [RISADA 3s]". do_zero = a hora conta
        do comeco do trecho ("[3.5s]"), para quem nao precisa saber em que ponto da live ele esta."""
        pecas = [(i, f, p) for i, f, p in self.palavras_em(a, b)] + self.marcas_em(a, b)
        linhas, atual, fim_ant = [], [], None
        for i, f, texto in sorted(pecas):
            quebra = atual and (i - fim_ant > PAUSA_DE_LINHA or len(atual) > por_linha
                                or atual[-1][-1] in ".!?")  # fmt: skip
            if quebra:
                linhas.append(" ".join(atual))
                atual = []
            if not atual:
                atual = [f"[{max(0.0, i - a):.1f}s]" if do_zero else f"[{hora(i)}]"]
            atual.append(texto)
            # a marca conta como um instante: a risada de 5 s que comeca aqui nao esconde a pausa que vem depois
            fim_ant = max(fim_ant or 0.0, f if not texto.startswith("[") else i)
        if atual:
            linhas.append(" ".join(atual))
        return "\n".join(linhas)

    def fala(self, a: float, b: float) -> str:
        """So o que foi dito em [a, b], sem hora nem marca."""
        return " ".join(p for _, _, p in self.palavras_em(a, b))

    def achar_fala(self, frase: str, a: float, b: float, perto: float | None = None) -> tuple | None:
        """(inicio, fim) da frase, se ela foi dita com essas palavras seguidas em [a, b]. Maiuscula, acento, pontuacao
        e marcas no meio nao contam. Dita mais de uma vez: vale a mais perto do segundo "perto". None = nao foi dita."""
        from autoedit.alucinacao import simples

        alvo = simples(re.sub(r"\[[^\]]*\]", " ", str(frase or ""))).split()
        if sum(len(p) for p in alvo) < 4:  # "é", "ah": nao prova nada
            return None
        ditas = [(pedaco, w) for w in self.palavras_em(a, b) for pedaco in simples(w[2]).split()]
        so_texto = [d[0] for d in ditas]
        achou = [(ditas[k][1][0], ditas[k + len(alvo) - 1][1][1]) for k in range(len(ditas) - len(alvo) + 1)
                 if so_texto[k : k + len(alvo)] == alvo]  # fmt: skip
        return min(achou, key=lambda x: abs(x[0] - (a if perto is None else perto)), default=None)


# ------------------------------------------------------------------ juntar tudo
def carregar(pasta: Path, cfg: dict, cancelar=None, avisar=None, progresso=None) -> Material:
    """O Material da live, com todos os sinais que existirem. Se o detector ainda nao ouviu a live, ouve agora (noutro
    processo). Sinal que der erro nao para a escolha: avisa e segue sem ele."""
    avisar = avisar or (lambda texto: None)
    mat = Material(pasta, cfg)
    dados = _eventos(mat, cancelar, avisar, progresso)
    mat.eventos = sorted((dados or {}).get("eventos") or [], key=lambda e: e["inicio"])
    a_mais = _tentar("quantas vozes falam junto", lambda: _vozes(mat, cancelar, avisar), avisar)
    mat.marcas = _tentar("as marcas que você fez na live", lambda: _marcas_do_dono(mat), avisar)
    for m in mat.marcas:
        tipo = "" if m.get("tipo") in (None, "", "marca") else f": {m['tipo']}"
        texto = f" ({str(m['texto']).strip()})" if str(m.get("texto") or "").strip() else ""
        a_mais.append((float(m["t"]), float(m["t"]), f"[O DONO MARCOU{tipo}{texto}]"))
    mat.marcas_a_mais = sorted(a_mais)
    mat.no_texto = sorted(_marcas_do_som(dados, avisar) + a_mais)
    mat.chat = _tentar("o chat da live", lambda: _chat(mat), avisar)
    mat.momentos = _tentar("os momentos da análise", lambda: _momentos(mat), avisar)
    return mat


def _tentar(o_que: str, funcao, avisar) -> list:
    """Um sinal a mais ajuda, mas a falta dele nao pode impedir a escolha."""
    from autoedit.base import Cancelado as Parado
    from nucleo.claude_local import Cancelado

    try:
        return list(funcao() or [])
    except (Cancelado, Parado) as e:
        raise Cancelado() from e
    except Exception as e:  # noqa: BLE001 (arquivo estragado, modulo que ainda nao existe...)
        avisar(f"Não consegui usar {o_que} ({e}). Segui sem.")
        return []


def _eventos(mat: Material, cancelar, avisar, progresso) -> dict | None:
    from autoedit import eventos

    prontos = eventos.guardados(mat.pasta, mat.video)
    if prontos or mat.video is None or not mat.cfg.get("detector_sons", True):
        return prontos
    from shorts import lote

    def linha(texto):
        achou = re.search(r"(\d+(?:\.\d+)?)%", texto)
        if achou and progresso:
            progresso(float(achou.group(1)) / 100)

    try:
        codigo, _ = lote.rodar_processo(["autoedit.eventos", mat.pasta], cancelar, linha)
    except lote.Cancelado as e:
        from nucleo.claude_local import Cancelado

        raise Cancelado() from e
    except OSError as e:
        codigo = str(e)
    prontos = eventos.guardados(mat.pasta, mat.video)
    if codigo != 0 or prontos is None:
        avisar("Não consegui ouvir as risadas e os gritos desta live. Escolhi os cortes sem essa pista.")
    return prontos


def _marcas_do_som(dados: dict | None, avisar) -> list:
    from autoedit import eventos

    return _tentar("as marcas de risada e grito", lambda: eventos.marcas_dos_sons(dados or {}), avisar)


def janelas_das_vozes(eventos_da_live: list, fim: float, minutos: float) -> list:
    """[(inicio, fim)] em volta das risadas e gritos mais fortes, sem se sobrepor, ate dar "minutos" de audio (contar vozes
    custa uns 4 s por minuto: a live inteira nao da)."""
    from autoedit.eventos import REACOES

    out, soma = [], 0.0
    for e in sorted((e for e in eventos_da_live if e["tipo"] in REACOES), key=lambda e: -e["forca"]):
        if soma >= minutos * 60:
            break
        a, b = max(0.0, e["inicio"] - VOZES_EM_VOLTA), e["fim"] + VOZES_EM_VOLTA
        out.append((a, min(b, fim) if fim else b))
        soma += out[-1][1] - out[-1][0]
    juntas = []
    for a, b in sorted(out):
        if juntas and a <= juntas[-1][1]:
            juntas[-1] = (juntas[-1][0], max(b, juntas[-1][1]))
        else:
            juntas.append((a, b))
    return juntas


def _vozes(mat: Material, cancelar=None, avisar=None) -> list:
    """[2 VOZES]: onde falam ao mesmo tempo, em volta das reacoes mais fortes (autoedit/vozes.py guarda o que ja ouviu)."""
    if mat.video is None:
        return []
    from autoedit import vozes

    janelas = janelas_das_vozes(mat.eventos, mat.fim, float(mat.cfg.get("vozes_maximo_min", 20) or 0))
    if janelas and mat.cfg.get("vozes_contar", True):
        vozes.ao_mesmo_tempo(mat.video, janelas, mat.pasta, cfg=mat.cfg, cancelar=cancelar, avisar=avisar)
    return [(float(a), float(b), str(texto)) for a, b, texto in vozes.marcas(vozes.guardadas(mat.pasta, mat.video))]


def _marcas_do_dono(mat: Material) -> list:
    from autoedit import marcador

    if mat.video is not None:
        return marcador.obter(mat.video, mat.pasta)
    return (ler_json(mat.pasta / "analise" / marcador.ARQ_MARCAS, {}) or {}).get("marcas") or []


def _chat(mat: Material) -> list:
    from autoedit import chat_da_live

    return chat_da_live.picos(mat.pasta, mat.cfg)


def _momentos(mat: Material) -> list:
    from autoedit import momentos_v2

    return momentos_v2.guardados(mat.pasta) or []


def texto_da_live(mat: Material) -> str:
    """A transcricao inteira com as marcas do som (eventos.transcricao_com_marcas) mais as do dono e as das vozes, cada
    uma na sua linha e no mesmo formato de sempre (claude_local.dividir_transcricao funciona igual)."""
    from autoedit import eventos

    texto, faltam = eventos.transcricao_com_marcas(mat.pasta), mat.marcas_a_mais
    if not faltam:
        return texto
    out, k = [], 0
    for linha in texto.splitlines():
        m = _LINHA.match(linha)
        if m:
            comeco = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            while k < len(faltam) and faltam[k][0] < comeco:
                out.append(f"[{tempo_txt(faltam[k][0])}-{tempo_txt(faltam[k][1])}] {faltam[k][2]}")
                k += 1
        out.append(linha)
    out += [f"[{tempo_txt(a)}-{tempo_txt(b)}] {marca}" for a, b, marca in faltam[k:]]
    return "\n".join(out) + "\n"
