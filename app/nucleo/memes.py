# MEMES DO DONO (<pasta de trabalho>\memes\<categoria>\): imagens e videos curtos que aparecem por cima do jogo, na hora da piada, nos
# melhores momentos de serie e na retrospectiva. O Studio NAO baixa nem traz memes prontos: so usa o que o dono puser na pasta.
#   - o roteiro escolhe a CATEGORIA e o momento; quem escolhe o arquivo e uma conta fixa (Escolha.um): o menos usado primeiro, sem
#     repetir no mesmo video se houver outro. Gerar de novo escolhe os mesmos;
#   - pasta vazia nao muda nada. Arquivo comprido, estragado ou que pisca demais (epilepsia) e ignorado, com aviso;
#   - lugar(): sempre longe da camera, da legenda e dos cantos (onde ficam a vida e o mapa do jogo);
#   - o nome do arquivo e do dono e pode ter virgula, %, #, aspas: ele so vai para o ffmpeg como item da lista de argumentos.
# Quem poe no video: videos_longos/imagem_melhores.py (quando e onde) e render_melhores.py (o ffmpeg).
import json
import subprocess
from collections import Counter
from pathlib import Path

from nucleo.comum import PASTA_CANAL, gravar_json, ler_json
from nucleo.registro import registrar
from nucleo.video import SEM_JANELA, achar_programa

PASTA = PASTA_CANAL / "memes"
ARQ_USADOS = PASTA_CANAL / "memes_usados.json"
CATEGORIAS = ("risada", "falha", "susto", "vitoria", "confusao", "silencio")
# o formato vai escrito no comando: um arquivo com o nome trocado (uma lista de links chamada .mp4) nao abre
FORMATOS = {".png": "png_pipe", ".gif": "gif", ".webm": "matroska", ".mp4": "mp4"}
DURA_MAX = 5.0
IMAGEM_S = 1.5  # quanto tempo uma imagem parada fica na tela
DURA_MIN = 1.2  # meme mais curto que isso segura o ultimo quadro ate aqui
CLAROES_MAX = 2  # por segundo, no arquivo. O limite do video e 3, e o meme ainda aparece e some
VOLUME_DB = -6.0  # o som do meme em relacao ao jogo e a voz
LARGURA, ALTURA = 0.26, 0.40  # o maior tamanho do meme, em parte da tela
BEIRA, CIMA, BAIXO = (
    0.04,
    0.18,
    0.78,
)  # nada de meme acima de CIMA (vida, selo) nem abaixo de BAIXO (legenda, itens do jogo)
PROJETOS_MAX = 200  # quantos projetos o registro de uso lembra

LEIA_ME = """MEMES DOS MELHORES MOMENTOS E DA RETROSPECTIVA

Coloque aqui os memes que o Studio pode usar por cima do jogo, na hora da piada. Uma pasta por situacao:
  risada\\   falha\\   susto\\   vitoria\\   confusao\\   silencio\\

Use SO o que voce pode usar: feito por voce, livre de direitos ou licenciado. O Studio NAO baixa nada da
internet e nao confere de quem e o arquivo.

Formatos: .png .gif .webm .mp4, com ou sem som, com ate 5 segundos. O que for maior e ignorado.
Meme que pisca muito rapido tambem e ignorado (faz mal para quem tem epilepsia).

Quantos aparecem depende da zoeira do video: Leve = nenhum; Normal = 1 a cada 4 minutos; Doido = 1 a cada
1 minuto e meio. O Studio usa primeiro os que apareceram menos. Pasta vazia = video sem meme.
"""

_fichas, _conferidos = {}, {}  # {(arquivo, tamanho, data): ficha} / {...: motivo para nao usar}


def preparar_pasta():
    """Cria as pastas e o LEIA-ME.txt (sem mexer no que ja existe). Pasta sem permissao: segue sem elas."""
    try:
        for nome in CATEGORIAS:
            (PASTA / nome).mkdir(parents=True, exist_ok=True)
        if not (PASTA / "LEIA-ME.txt").exists():
            (PASTA / "LEIA-ME.txt").write_text(LEIA_ME, encoding="utf-8")
    except OSError as e:
        registrar("não consegui preparar a pasta memes", e)


# --------------------------------------------------------------------------- o que tem na pasta


def _chave(arq: Path) -> tuple:
    s = arq.stat()
    return str(arq), s.st_size, s.st_mtime


def _sondar(arq: Path) -> dict:
    """O que o ffprobe diz do arquivo: {"dura", "som", "largura", "altura", "alfa"}. ValueError com a frase, se nao serve."""
    cmd = [achar_programa("ffprobe"), "-v", "error", "-f", FORMATOS[arq.suffix.lower()], "-show_streams", "-show_format",
           "-show_entries", "packet=stream_index,pts_time,duration_time", "-of", "json", str(arq)]  # fmt: skip
    try:
        r = subprocess.run(cmd, capture_output=True, creationflags=SEM_JANELA, timeout=60)
        dados = json.loads(r.stdout.decode("utf-8", "replace") or "{}")
        v = next(s for s in dados.get("streams") or [] if s.get("codec_type") == "video")
        largura, altura = int(v["width"]), int(v["height"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, StopIteration):
        raise ValueError("não consegui abrir") from None
    if largura < 2 or altura < 2:
        raise ValueError("não consegui abrir")
    parada = arq.suffix.lower() == ".png"
    dura = IMAGEM_S
    if not parada:
        try:
            dura = float(dados["format"]["duration"])
        except (KeyError, TypeError, ValueError):  # webm gravado pelo navegador nao diz a duracao: vale o ultimo quadro
            fins = [
                float(p.get("pts_time") or 0) + float(p.get("duration_time") or 0) for p in dados.get("packets") or []
            ]
            dura = max(fins, default=0.0)
    if dura <= 0:
        raise ValueError("não consegui medir a duração")
    if dura > DURA_MAX + 0.05:
        raise ValueError(f"tem {dura:.1f} s e o máximo é {DURA_MAX:g} s".replace(".", ","))
    marcas = {str(k).lower(): str(x) for k, x in (v.get("tags") or {}).items()}
    return {"dura": round(max(DURA_MIN, dura), 3), "som": any(s.get("codec_type") == "audio" for s in dados["streams"]),
            "largura": largura, "altura": altura,
            "alfa": v.get("codec_name") in ("vp8", "vp9") and marcas.get("alpha_mode") == "1" and v["codec_name"]}  # fmt: skip


def listar() -> tuple:
    """({categoria: [fichas]}, avisos): so as categorias com algum arquivo que serve, em ordem de nome. ficha = {"arquivo",
    "nome" ("risada/gato.gif"), "dura", "som", "largura", "altura", "alfa"}."""
    out, avisos = {}, []
    for categoria in CATEGORIAS:
        base = PASTA / categoria
        try:
            arquivos = sorted((f for f in base.iterdir() if f.is_file()), key=lambda f: f.name.lower())
        except OSError:
            continue
        for arq in arquivos:
            if arq.suffix.lower() not in FORMATOS:
                continue
            nome = f"{categoria}/{arq.name}"
            try:
                chave = _chave(arq)
                if chave not in _fichas:
                    try:
                        _fichas[chave] = _sondar(arq)
                    except ValueError as e:
                        _fichas[chave] = str(e)
            except OSError:
                continue
            ficha = _fichas[chave]
            if isinstance(ficha, str):
                avisos.append(f"O meme {nome} ficou de fora: {ficha}.")
            else:
                out.setdefault(categoria, []).append({**ficha, "arquivo": str(arq), "nome": nome})
    return out, avisos


def categorias_com_arquivos() -> list:
    return list(listar()[0])


def por_que_nao(ficha: dict) -> str:
    """Abre o arquivo inteiro e confere os claroes: "" = pode usar. Um meme estragado nunca pode derrubar o video."""
    arq = Path(ficha["arquivo"])
    try:
        chave = _chave(arq)
    except OSError:
        return "o arquivo sumiu"
    if chave not in _conferidos:
        _conferidos[chave] = _conferir(arq, ficha)
    return _conferidos[chave]


def _conferir(arq: Path, ficha: dict) -> str:
    cmd = [achar_programa("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-xerror", *entrada(ficha), "-t",
           str(DURA_MAX + 1), "-f", "null", "-"]  # fmt: skip
    try:
        r = subprocess.run(cmd, capture_output=True, creationflags=SEM_JANELA, timeout=60)
        if r.returncode:
            return "o arquivo está estragado"
        if arq.suffix.lower() != ".png":
            from qualidade import medidas

            claroes = (medidas.medir(arq, rapido=False).get("claroes") or {}).get("por_segundo") or 0
            if claroes > CLAROES_MAX:
                return "pisca rápido demais (faz mal para quem tem epilepsia)"
    except Exception as e:  # noqa: BLE001 - na duvida, este meme nao entra e o video segue
        registrar(f"não consegui conferir o meme {arq.name}", e)
        return "não consegui conferir"
    return ""


# --------------------------------------------------------------------------- qual arquivo


def _usos() -> list:
    dados = ler_json(ARQ_USADOS, []) or []
    return [u for u in dados if isinstance(u, dict)] if isinstance(dados, list) else []


class Escolha:
    """Quem escolhe os memes de UM video. projeto = o nome da pasta: o que este mesmo projeto usou antes nao conta, para gerar de
    novo dar o mesmo video (e aproveitar as pecas prontas)."""

    def __init__(self, projeto: str):
        self.por_categoria, self.avisos = listar()
        self.antes = Counter(
            n for u in _usos() if u.get("projeto") != projeto for n in u.get("memes") or [] if isinstance(n, str)
        )
        self.aqui = Counter()

    def um(self, categoria: str, cabe=lambda ficha: True):
        """O meme da vez: (ficha, o que cabe() respondeu), ou None. cabe(ficha) diz se ele tem lugar (e pode dizer qual)."""
        fila = sorted(self.por_categoria.get(categoria) or [],
                      key=lambda f: (self.aqui[f["nome"]], self.antes[f["nome"]], f["nome"].lower()))  # fmt: skip
        for ficha in fila:
            onde = cabe(ficha)
            if not onde:
                continue
            if motivo := por_que_nao(ficha):
                self.por_categoria[categoria].remove(ficha)
                self.avisos.append(f"O meme {ficha['nome']} ficou de fora: {motivo}.")
                continue
            self.aqui[ficha["nome"]] += 1
            return ficha, onde
        return None


def registrar_usados(projeto: str, nomes, somar: bool = False):
    """Guarda quais memes este projeto usou (troca o registro anterior dele; somar = so um dos videos foi gerado de novo)."""
    antes = _usos()
    ja = [n for u in antes if somar and u.get("projeto") == projeto for n in u.get("memes") or [] if isinstance(n, str)]
    nomes = sorted({*nomes, *ja})
    outros = [u for u in antes if u.get("projeto") != projeto]
    if nomes or len(outros) != len(antes):
        gravar_json(ARQ_USADOS, outros[-PROJETOS_MAX:] + ([{"projeto": projeto, "memes": nomes}] if nomes else []))


# --------------------------------------------------------------------------- onde na tela e o ffmpeg


def _cruza(a, b, folga: float = 0.02) -> bool:
    return (a[0] < b[0] + b[2] + folga and b[0] < a[0] + a[2] + folga
            and a[1] < b[1] + b[3] + folga and b[1] < a[1] + a[3] + folga)  # fmt: skip


def lugar(ficha: dict, camera, largura: int, altura: int) -> list | None:
    """[x, y, w, h] (de 0 a 1) do meme: um dos lados, a meia altura. O Studio nao sabe onde fica a vida de cada jogo, entao os
    cantos, o alto, o pe e o meio da tela (a mira) ficam sempre livres. None = nao tem lugar longe da camera."""
    w = LARGURA
    h = w * largura / altura * ficha["altura"] / ficha["largura"]
    if h > ALTURA:
        w, h = w * ALTURA / h, ALTURA
    meio = min(max(0.5 - h / 2, CIMA), BAIXO - h)
    for y in (meio, CIMA, BAIXO - h):
        for x in (1 - BEIRA - w, BEIRA):
            area = [round(v, 4) for v in (x, y, w, h)]
            if not camera or not _cruza(area, [float(v) for v in camera]):
                return area
    return None


def entrada(ficha: dict) -> list:
    """Os argumentos de entrada do ffmpeg para este meme."""
    arq = str(ficha["arquivo"])
    # o decodificador normal do ffmpeg joga fora a transparencia do webm: so o da libvpx le
    alfa = ["-c:v", "libvpx-vp9" if ficha["alfa"] == "vp9" else "libvpx"] if ficha.get("alfa") else []
    return ["-f", FORMATOS[Path(arq).suffix.lower()], *alfa, "-i", arq]


def filtro(entra: str, meme: str, sai: str, m: dict, L: int, A: int, fps) -> str:
    """O pedaco do -filter_complex que poe o meme [meme] em cima de [entra] de m["a"] a m["b"] (na area m["area"])."""
    x, y, w, h = m["area"]
    w, h = max(2, round(w * L) // 2 * 2), max(2, round(h * A) // 2 * 2)
    dura = m["b"] - m["a"]
    return (f"[{meme}]setpts=PTS-STARTPTS,fps={fps},scale={w}:{h},format=yuva420p,tpad=stop_mode=clone:stop_duration={dura:.3f},"
            f"trim=duration={dura:.3f},setpts=PTS+{m['a']:.3f}/TB[{sai}m];"
            f"[{entra}][{sai}m]overlay=x={round(x * L)}:y={round(y * A)}:eof_action=pass:"
            f"enable='between(t,{m['a']:.3f},{m['b'] - 0.001:.3f})'[{sai}]")  # fmt: skip
