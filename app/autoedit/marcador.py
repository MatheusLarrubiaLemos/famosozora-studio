# As marcas que a pessoa faz DURANTE a live ("aconteceu uma coisa boa agora"). E o sinal mais forte de "aqui tem
# momento". Vale qualquer origem que existir:
#   1. capitulos dentro da gravacao (atalho "Adicionar marcador de capitulo" do OBS, com MP4 ou MOV hibrido);
#   2. um arquivo de texto: <video>.marcas.txt (ao lado do video ou na pasta do projeto) ou marcas.txt. Uma marca por
#      linha: "tempo", "tempo;tipo" ou "tempo;tipo;texto" (1:02:33;risada;caiu da ponte);
#   3. no mesmo arquivo, a hora do relogio (20:15:40), quando o inicio da gravacao e certo: uma linha "inicio: 20:00:03"
#      no arquivo, ou o nome que o OBS da ("2026-12-22 20-00-03.mkv"). Em duvida, avisa e nao chuta.
# Quem usa: ler(video, pasta) ou obter(video, pasta) (com cache em <projeto>\analise\marcas.json), janela(marca) e
# perto(marcas, t, antes, depois). Guia para quem grava: docs\GRAVAR NO OBS.md.
import json
import re
import subprocess
import unicodedata
from bisect import bisect_left, bisect_right
from datetime import datetime
from pathlib import Path

from autoedit.base import SEM_JANELA, cache_valido, gravar_cache, pasta_analise
from nucleo.comum import EXTENSOES_VIDEO, carregar_config, tempo_txt
from nucleo.video import achar_programa, duracao_video

VERSAO = 1
ARQ_MARCAS = "marcas.json"
REPETIDA_S = 2.0  # duas marcas a menos disso sao uma so (apertou duas vezes)
FOLGA_FIM_S = 30.0  # marca ate isso depois do fim do video ainda vale (vira o fim)
DIA = 86400.0

# tipo -> palavras que valem por ele (sem acento e em minusculas). O que nao estiver aqui vira texto livre.
TIPOS = {
    "risada": ("risada", "riso", "rir", "ri", "kkk", "haha", "engracado", "comedia"),
    "raiva": ("raiva", "odio", "bravo", "brava", "rage", "xingou", "puto", "puta", "irritado", "irritada"),
    "susto": ("susto", "medo", "jumpscare", "assustei", "assustou"),
    "vitoria": ("vitoria", "venci", "venceu", "ganhei", "ganhou", "win", "consegui", "conseguiu"),
    "falha": ("falha", "falhou", "fail", "morte", "morri", "morreu", "erro", "errei", "perdi", "perdeu"),
    "historia": ("historia", "causo", "fofoca", "conversa", "papo"),
}
GENERICO = "marca"
_SINONIMOS = {palavra: tipo for tipo, palavras in TIPOS.items() for palavra in palavras}

_HORA = r"(\d{1,6}(?::\d{1,2}){0,2}(?:[.,]\d{1,3})?)"
_LINHA = re.compile(rf"^(?:(\d{{4}}-\d\d-\d\d)[ T])?{_HORA}(?![\d:])(.*)$")
_INICIO = re.compile(r"^in[ií]cio\s*[:=]\s*(?:(\d{4}-\d\d-\d\d)[ T])?(\d{1,2}:\d\d(?::\d\d)?)\s*$", re.IGNORECASE)
_NOME_OBS = re.compile(r"^(\d{4})-(\d\d)-(\d\d)[ _](\d\d)-(\d\d)-(\d\d)(?: ?\(\d+\))?$")
_SEM_NOME = re.compile(r"^(unnamed|sem nome|chapter|capitulo|marca|marker)?\s*\d*$")  # nome automatico do capitulo


def _simples(texto: str) -> str:
    sem = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return sem.strip().lower()


def tipo_e_texto(resto: str) -> tuple:
    """O que vem depois do tempo -> (tipo, texto). Aceita ";" ou "," entre os campos, ou so espaco."""
    resto = resto.strip().lstrip(";,|-–").strip()
    if not resto:
        return GENERICO, ""
    partes = [p.strip() for p in re.split(r"[;,|\t]", resto, maxsplit=1)]
    if len(partes) == 1:
        partes = resto.split(maxsplit=1)
    tipo = _SINONIMOS.get(_simples(partes[0]).rstrip("!.:"))
    if tipo:
        return tipo, partes[1] if len(partes) > 1 else ""
    return GENERICO, resto


def _segundos(hora: str) -> float:
    total = 0.0
    for parte in hora.replace(",", ".").split(":"):
        total = total * 60 + float(parte)
    return total


# ------------------------------------------------------------------ capitulos da gravacao
def dos_capitulos(video: Path, avisar=print) -> list:
    try:
        r = subprocess.run(
            [achar_programa("ffprobe"), "-v", "error", "-show_chapters", "-print_format", "json", str(video)],
            capture_output=True,
            creationflags=SEM_JANELA,
        )
        capitulos = json.loads(r.stdout.decode("utf-8", "replace") or "{}").get("chapters") or []
    except (Exception, SystemExit) as e:  # noqa: BLE001 - SystemExit: achar_programa sem o ffprobe
        avisar(f"[AVISO] Não consegui ler os capítulos do vídeo ({str(e)[:120]}).")
        return []
    marcas = []
    for c in capitulos:
        try:
            t = float(c["start_time"])
        except (KeyError, TypeError, ValueError):
            continue
        titulo = str((c.get("tags") or {}).get("title") or "").strip()
        # o OBS cria sozinho um capitulo "Start" ("Iniciar") no comeco: nao e marca de ninguem
        if t < 0.5 and _simples(titulo) in ("", "start", "iniciar", "inicio"):
            continue
        tipo, texto = (GENERICO, "") if _SEM_NOME.match(_simples(titulo)) else tipo_e_texto(titulo)
        marcas.append({"t": t, "tipo": tipo, "texto": texto, "origem": "capitulo"})
    return marcas


# ------------------------------------------------------------------ arquivos de texto
def inicio_pelo_nome(video: Path) -> datetime | None:
    """A hora em que a gravacao comecou, SO quando o nome e o que o OBS da ("2026-12-22 20-00-03"). Nome com palavras a
    mais (video juntado, replay, corte) nao vale: a hora poderia estar errada."""
    m = _NOME_OBS.match(Path(video).stem)
    if not m:
        return None
    try:
        return datetime(*(int(g) for g in m.groups()))
    except ValueError:
        return None


def arquivos_de_marcas(video: Path, pasta: Path | None = None) -> list:
    """Os arquivos de texto que existem: [(arquivo, dividido)]. dividido = marcas.txt numa pasta com varios videos."""
    video = Path(video)
    nomes = (f"{video.stem}.marcas.txt", f"{video.name}.marcas.txt", "marcas.txt")
    out, vistos = [], set()
    for base in ([Path(pasta)] if pasta else []) + [video.parent]:
        for nome in nomes:
            arq = base / nome
            if not arq.is_file() or str(arq.resolve()).lower() in vistos:
                continue
            vistos.add(str(arq.resolve()).lower())
            dividido = nome == "marcas.txt" and base == video.parent and base != (Path(pasta) if pasta else None)
            if dividido:
                dividido = sum(p.suffix.lower() in EXTENSOES_VIDEO for p in base.iterdir()) > 1
            out.append((arq, dividido))
    return out


def _ler_texto(arq: Path) -> str:
    dados = arq.read_bytes()
    for codigo in ("utf-8-sig", "utf-16" if dados[:2] in (b"\xff\xfe", b"\xfe\xff") else "cp1252"):
        try:
            return dados.decode(codigo)
        except UnicodeDecodeError:
            pass
    return dados.decode("utf-8", "replace")


def _data_hora(data: str, hora: str) -> datetime:
    partes = [int(float(p)) for p in hora.replace(",", ".").split(":")] + [0]
    return datetime(*(int(p) for p in data.split("-")), *partes[:3])


def do_arquivo(arq: Path, video: Path, duracao: float, dividido: bool = False, avisar=print) -> list:
    arq = Path(arq)
    linhas, modo, inicio, data_inicio, ruins = [], None, None, None, 0
    try:
        conteudo = _ler_texto(arq)
    except OSError as e:
        avisar(f"[AVISO] Não consegui abrir {arq.name} ({e}).")
        return []
    for linha in conteudo.splitlines():
        linha = linha.split("#")[0].strip()
        if not linha:
            continue
        cabecalho = _INICIO.match(linha)
        if cabecalho:
            data_inicio, hora = cabecalho.groups()
            modo, inicio = "relogio", _segundos(hora if hora.count(":") == 2 else hora + ":00")
            continue
        if _simples(linha) in ("relogio", "posicao"):
            modo = _simples(linha)
            continue
        m = _LINHA.match(linha)
        if not m:
            ruins += 1
            continue
        data, hora, resto = m.groups()
        linhas.append((data, hora, *tipo_e_texto(resto)))
    if ruins:
        avisar(f"[AVISO] {arq.name}: {ruins} linha(s) sem um tempo no começo foram ignoradas.")
    if dividido and linhas and not all(data for data, *_ in linhas):
        avisar(
            f"[AVISO] {arq.name} está numa pasta com vários vídeos e não diz de qual é. Não usei. "
            f"Renomeie para {Path(video).stem}.marcas.txt"
        )
        return []

    comeco = inicio_pelo_nome(video)
    if inicio is None and comeco:
        inicio = comeco.hour * 3600 + comeco.minute * 60 + comeco.second
    dia_certo = data_inicio or (comeco.strftime("%Y-%m-%d") if comeco else None)

    def pelo_relogio(data, hora):
        """Posicao no video de uma hora do relogio, ou None. Sem data, a live que passa da meia-noite funciona."""
        if inicio is None or hora.count(":") != 2 or _segundos(hora) >= DIA:
            return None
        if data:
            if not dia_certo:
                return None
            try:
                zero = _data_hora(dia_certo, "0:0:0")
                return (_data_hora(data, hora) - zero).total_seconds() - inicio
            except ValueError:
                return None
        return (_segundos(hora) - inicio) % DIA

    def cabe(t):
        return t is not None and 0 <= t and (not duracao or t <= duracao + FOLGA_FIM_S)

    pela_posicao = [None if data else _segundos(hora) for data, hora, _, _ in linhas]
    pela_hora = [pelo_relogio(data, hora) for data, hora, _, _ in linhas]
    if modo == "relogio" and inicio is None:
        avisar(
            f"[AVISO] {arq.name} diz que as marcas são pela hora do relógio, mas não sei a hora em que a gravação "
            'começou. Escreva uma linha "inicio: 20:00:03" no arquivo.'
        )
        return []
    if modo is None:
        n_posicao, n_hora = sum(map(cabe, pela_posicao)), sum(map(cabe, pela_hora))
        datadas = any(data for data, *_ in linhas)
        modo = "relogio" if datadas or (duracao and n_hora > n_posicao) else "posicao"
        if modo == "posicao" and duracao and n_hora and n_hora == n_posicao:
            avisar(
                f"[AVISO] {arq.name}: não dá para saber se os tempos são a posição no vídeo ou a hora do relógio. "
                'Usei a posição no vídeo. Se for a hora, escreva "relogio" na primeira linha.'
            )
    marcas, fora = [], 0
    for (_, _, tipo, texto), t in zip(linhas, pela_hora if modo == "relogio" else pela_posicao):
        if not cabe(t):
            fora += 1
            continue
        marcas.append({"t": min(t, duracao) if duracao else t, "tipo": tipo, "texto": texto,
                       "origem": "relogio" if modo == "relogio" else "arquivo"})  # fmt: skip
    if fora and not dividido:
        avisar(f"[AVISO] {arq.name}: {fora} marca(s) caem fora do vídeo e não entraram.")
    return marcas


def gravar_arquivo(video: Path, marcas: list) -> Path | None:
    """Grava as marcas em <video>.marcas.txt, no formato que ler() entende (o video juntado nao tem os capitulos das
    partes). Sem marcas, nao grava nada. Nunca passa por cima de um arquivo que ja existe."""
    arq = Path(video).with_name(Path(video).stem + ".marcas.txt")
    if not marcas or arq.exists():
        return None
    linhas = ["posicao"]
    for m in marcas:
        campos = [tempo_txt(m["t"], ms=True)] + ([m["tipo"]] if m["tipo"] != GENERICO else [])
        texto = " ".join(str(m.get("texto") or "").replace("#", " ").split())
        linhas.append(";".join(campos + ([texto] if texto else [])))
    arq.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return arq


# ------------------------------------------------------------------ tudo junto
def juntar_repetidas(marcas: list) -> list:
    """Em ordem de tempo; marcas a menos de 2 s viram uma (fica a primeira, com o tipo e o texto de quem tiver)."""
    out = []
    for m in sorted(marcas, key=lambda m: m["t"]):
        if out and m["t"] - out[-1]["t"] < REPETIDA_S:
            antes = out[-1]
            if antes["tipo"] == GENERICO:
                antes["tipo"] = m["tipo"]
            antes["texto"] = antes["texto"] or m["texto"]
        else:
            out.append({**m, "t": round(float(m["t"]), 3)})
    return out


def ler(video: Path, pasta: Path | None = None, duracao: float | None = None, avisar=print) -> list:
    """Todas as marcas deste video: [{"t", "tipo", "texto", "origem": "capitulo"|"arquivo"|"relogio"}]."""
    video = Path(video)
    marcas = dos_capitulos(video, avisar) if video.is_file() else []
    arquivos = arquivos_de_marcas(video, pasta)
    if arquivos and duracao is None:
        try:
            duracao = duracao_video(video) if video.is_file() else 0.0
        except (Exception, SystemExit):  # noqa: BLE001 - sem ffprobe: segue sem conferir o fim
            duracao = 0.0
    for arq, dividido in arquivos:
        marcas += do_arquivo(arq, video, duracao or 0.0, dividido, avisar)
    return juntar_repetidas(marcas)


def _dos_arquivos(video: Path, pasta: Path) -> list:
    """[nome, tamanho, data] dos arquivos de texto: mudou o arquivo = le de novo."""
    out = []
    for arq, _ in arquivos_de_marcas(video, pasta):
        st = arq.stat()
        out.append([str(arq), st.st_size, st.st_mtime_ns])
    return out


def guardar(pasta: Path, marcas: list, video: Path):
    """Grava <pasta>\\analise\\marcas.json, valido para este video e estes arquivos de texto."""
    arq = pasta_analise(pasta) / ARQ_MARCAS
    gravar_cache(arq, video, VERSAO, {"marcas": marcas}, {"arquivos": _dos_arquivos(video, pasta)})


def obter(video: Path, pasta: Path, avisar=print) -> list:
    """Como ler(), mas reaproveita o marcas.json enquanto o video e os arquivos de texto nao mudarem."""
    guardado = cache_valido(
        Path(pasta) / "analise" / ARQ_MARCAS, video, VERSAO, {"arquivos": _dos_arquivos(video, pasta)}
    )
    if guardado is not None:
        return guardado["marcas"]
    marcas = ler(video, pasta, avisar=avisar)
    guardar(pasta, marcas, video)
    return marcas


# ------------------------------------------------------------------ para quem escolhe os momentos
def janela(marca, cfg: dict | None = None) -> tuple:
    """(inicio, pico, fim) do trecho que a marca aponta. A pessoa marca DEPOIS do acontecimento: por isso o trecho vai
    bem para tras. marca = o dicionario de ler() ou o tempo em segundos."""
    cfg = cfg if cfg is not None else carregar_config()
    t = float(marca["t"] if isinstance(marca, dict) else marca)
    antes = max(0.0, float(cfg.get("marcador_antes_s", 45)))
    depois = max(0.0, float(cfg.get("marcador_depois_s", 10)))
    pico = max(0.0, float(cfg.get("marcador_pico_s", 8)))
    return max(0.0, t - antes), max(0.0, t - min(pico, antes)), t + depois


def perto(marcas: list, t: float, antes: float, depois: float) -> list:
    """As marcas (em ordem, como ler() devolve) feitas entre t - antes e t + depois. Busca binaria."""
    a = bisect_left(marcas, t - antes, key=lambda m: m["t"])
    b = bisect_right(marcas, t + depois, lo=a, key=lambda m: m["t"])
    return marcas[a:b]
