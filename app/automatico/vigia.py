# O VIGIA: acha gravacao nova NUMA pasta (sem as de dentro) e so entrega quando ela terminou de verdade. As tres condicoes:
#   1. o tamanho nao muda ha 3 minutos (contados aqui, sem confiar no relogio do arquivo);
#   2. ninguem esta mais gravando nele;
#   3. o ffprobe le a duracao.
# Nao copia, nao move e nao abre programa nenhum. Quem decide o que fazer com cada gravacao e o motor.
import re
import time
from pathlib import Path

from automatico import momento
from nucleo.comum import EXTENSOES_VIDEO, PASTA_CANAL, PASTA_VIDEOS
from nucleo.video import ficha_do_video

A_CADA = 60.0  # segundos entre uma olhada e outra
PARADO_HA = 180.0  # o tamanho precisa ficar igual por este tempo
CURTA_DEMAIS = 120.0  # menos que isso e teste de gravacao


def pasta_das_gravacoes(cfg: dict) -> Path:
    escolhida = str(cfg.get("automatico_pasta") or "").strip()
    return Path(escolhida) if escolhida else PASTA_VIDEOS


def pasta_serve(pasta: Path) -> str:
    """Por que esta pasta nao serve, ou "". As pastas onde o Studio grava dariam uma volta sem fim."""
    pasta = Path(pasta).resolve()
    if not pasta.is_dir():
        return "Essa pasta não existe."
    trabalho = PASTA_CANAL.resolve()
    if pasta == trabalho or (trabalho in pasta.parents and pasta != PASTA_VIDEOS.resolve()
                             and PASTA_VIDEOS.resolve() not in pasta.parents):  # fmt: skip
        return "Essa pasta é do próprio Studio. Escolha a pasta onde o programa de gravar salva os vídeos."
    return ""


def chave(arq: Path) -> str:
    """Nome, tamanho e data: o mesmo arquivo nunca e editado duas vezes."""
    s = Path(arq).stat()
    return f"{Path(arq).name}|{s.st_size}|{int(s.st_mtime)}"


def candidatos(pasta: Path) -> list:
    """Os videos da raiz da pasta, sem os escondidos e sem os que o proprio Studio juntou."""
    try:
        arqs = [a for a in Path(pasta).iterdir() if a.suffix.lower() in EXTENSOES_VIDEO and a.is_file()]
    except OSError:
        return []
    return sorted(a for a in arqs if not a.name.startswith(("_", ".")) and not Path(f"{a}.partes.json").exists())


class Vigia:
    """Lembra o tamanho de cada arquivo entre uma olhada e outra. relogio = time.monotonic (os testes trocam)."""

    def __init__(self, relogio=time.monotonic):
        self.relogio = relogio
        self.vistos = {}  # caminho -> [chave, desde quando esta assim]

    def olhar(self, pasta: Path, conhecidos) -> dict:
        """{"prontas": [(arquivo, chave, ficha ou None)], "gravando": [arquivos]}. ficha None = terminou, mas nao da para
        ler (corrompida). conhecidos = as chaves que ja foram vistas (nao aparecem)."""
        agora, prontas, gravando, vivos = self.relogio(), [], [], set()
        for arq in candidatos(pasta):
            try:
                k = chave(arq)
            except OSError:
                continue
            vivos.add(str(arq))
            if k in conhecidos:
                continue
            visto = self.vistos.get(str(arq))
            if visto is None or visto[0] != k:
                self.vistos[str(arq)] = [k, agora]
                gravando.append(arq)
            elif agora - visto[1] < PARADO_HA or not momento.livre_para_ler(arq):
                gravando.append(arq)
            else:
                prontas.append((arq, k, ficha_do_video(arq)))
        for sumiu in set(self.vistos) - vivos:
            del self.vistos[sumiu]
        return {"prontas": prontas, "gravando": gravando}


# ------------------------------------------------------------------ a data que o nome diz
_DATA = re.compile(r"(20\d\d)\D?(\d\d)\D?(\d\d)\D{1,3}(\d\d)\D?(\d\d)(?:\D?(\d\d))?")


def inicio_pelo_nome(nome: str) -> float | None:
    """A hora em que a gravacao comecou, se o nome diz ("2026-12-24 20-15-03.mkv")."""
    m = _DATA.search(str(nome))
    if not m:
        return None
    try:
        return time.mktime(time.strptime(" ".join(x or "00" for x in m.groups()), "%Y %m %d %H %M %S"))
    except (ValueError, OverflowError):
        return None
