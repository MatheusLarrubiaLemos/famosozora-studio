# THUMBS sugeridas (1.24.0), para episodio, serie, retrospectiva e live: 1280x720, sempre com quadros do proprio video.
# O modelo e o mesmo em todas da serie: o jogo atras, a camera grande num canto (o rosto e o que faz clicar) com a borda na
# cor da serie, ate 4 palavras grandes e o "#4". O rosto NAO e mexido: so recortar e aumentar.
# De cada momento sai o quadro mais nitido perto da reacao. A imagem pronta vira uma "impressao" (o desenho dela bem
# pequeno, em cinza), que fica guardada para avisar quando a proxima sair parecida:
#   <pasta de trabalho>\configuracoes\thumbs_usadas.json  {"versao": 1, "usadas": [{"titulo", "serie", "quando", "desenho"}]}
# momento = {"id", "video": Path, "t": segundo no video, "camera": [x, y, l, a] de 0 a 1 ou None, "ideia"}
import subprocess
from datetime import datetime
from math import sqrt
from pathlib import Path

from nucleo.comum import gravar_json, ler_json

L, A = 1280, 720
ANTES, DEPOIS, POR_SEGUNDO = 0.6, 2.4, 5  # onde procurar o quadro, em volta da reacao
PAINEL = 0.68  # altura da camera grande, em parte da altura da thumb
BORDA = 10
LETRA = 0.72  # largura media de uma letra maiuscula grossa, em parte da altura dela
DESENHO = (24, 14)  # tamanho da impressao
PARECIDA = (
    0.85  # de -1 a 1: a mesma cena com outro texto da de 0,88 a 0,96; cenas diferentes no mesmo modelo, menos de 0,75
)
GUARDAR = 80


def _ffmpeg(args: list, saida: bool = False, pasta: Path | None = None) -> bytes | None:
    from nucleo.miniatura import ffmpeg_ou_nada

    programa = ffmpeg_ou_nada()
    if not programa:
        return None
    try:
        r = subprocess.run([programa, "-y", "-loglevel", "error", *args], stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=90, cwd=pasta,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (r.stdout if saida else b"ok") if r.returncode == 0 else None


# ------------------------------------------------------------------ qual quadro
def _recorte(area) -> str:
    """O pedaco do ffmpeg que recorta a area (de 0 a 1), ou "" se ela nao serve."""
    try:
        x, y, w, h = (float(v) for v in area)
    except (TypeError, ValueError):
        return ""
    x, y = min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0)
    w, h = min(w, 1.0 - x), min(h, 1.0 - y)
    return f"crop=iw*{w:.4f}:ih*{h:.4f}:iw*{x:.4f}:ih*{y:.4f}" if w > 0.03 and h > 0.03 else ""


def melhor_instante(video: Path, t: float, camera=None) -> float:
    """O segundo do quadro mais nitido em volta de t (na camera, se houver): quem pula ou vira a cabeca sai borrado.
    Quadro escuro perde. Sem conseguir ler o video, o proprio t."""
    largura, altura, inicio = 160, 90, max(0.0, t - ANTES)
    corte = _recorte(camera)
    filtro = ",".join(p for p in (f"fps={POR_SEGUNDO}", corte, f"scale={largura}:{altura}", "format=gray") if p)
    bruto = _ffmpeg(["-ss", f"{inicio:.2f}", "-t", f"{ANTES + DEPOIS:.2f}", "-i", str(video), "-an", "-vf", filtro, "-f",
                     "rawvideo", "-"], saida=True)  # fmt: skip
    total = largura * altura
    if not bruto or len(bruto) < total:
        return t
    import numpy as np

    quadros = (
        np.frombuffer(bruto[: len(bruto) // total * total], dtype=np.uint8)
        .reshape(-1, altura, largura)
        .astype(np.float32)
    )
    bordas = np.abs(np.diff(quadros, axis=1)).mean(axis=(1, 2)) + np.abs(np.diff(quadros, axis=2)).mean(axis=(1, 2))
    luz = np.clip(quadros.mean(axis=(1, 2)) / 40, 0, 1)
    longe = np.abs(inicio + np.arange(len(quadros)) / POR_SEGUNDO - t) / (ANTES + DEPOIS)
    k = int(np.argmax(bordas * luz * (1 - 0.25 * longe)))  # nitidez parecida: o mais perto da reacao
    return inicio + k / POR_SEGUNDO


# ------------------------------------------------------------------ montar
def _linhas(texto: str, largura: float, altura: float) -> tuple:
    """(linhas, tamanho da letra) que deixam o texto o maior possivel nesse espaco, em 1 a 3 linhas."""
    palavras, melhor = texto.split(), ([], 0)
    for n in range(1, min(3, len(palavras)) + 1):
        for divisas in _divisas(len(palavras), n):
            linhas = [" ".join(palavras[a:b]) for a, b in zip((0, *divisas), (*divisas, len(palavras)))]
            letra = min(largura / (LETRA * max(map(len, linhas))), altura / (1.12 * n), 190)
            if letra > melhor[1]:
                melhor = (linhas, letra)
    return melhor


def _divisas(total: int, n: int) -> list:
    from itertools import combinations

    return list(combinations(range(1, total), n - 1))


def _legenda(texto: str, etiqueta: str, lado: str, embaixo: bool, painel: tuple | None, ident: dict) -> str:
    """O .ass com o texto (na sobra ao lado da camera ou na faixa livre, onde ele ficar maior) e a etiqueta "#4"."""
    from videos_longos import transicoes as tr

    estilo = "Style: T,{f},{n},{c},{c},{o},&H80000000,-1,0,0,0,100,100,0,0,1,{b},3,5,0,0,0,1"
    fonte, branco, preto, cor = ident["fonte"], *(
        tr.cor_ass(ident[k]) for k in ("cor_texto", "cor_contorno", "cor_destaque")
    )
    falas = []
    if texto:
        pl, pa = painel or (0, 0)
        folga = 46
        faixa = (folga, L - folga, A - pa) if painel else (folga, L - folga, A * 0.42)  # (esquerda, direita, altura)
        lado_a_lado = (pl + folga, L - folga, A * 0.8) if lado == "esquerda" else (folga, L - pl - folga, A * 0.8)
        opcoes = [(faixa, *_linhas(texto, faixa[1] - faixa[0], faixa[2] - 40))]
        if painel:
            opcoes.append((lado_a_lado, *_linhas(texto, lado_a_lado[1] - lado_a_lado[0], lado_a_lado[2])))
        (esq, dir_, alto), linhas, letra = max(opcoes, key=lambda o: o[2])
        if (esq, dir_, alto) == faixa:
            y = alto / 2 if embaixo else A - alto / 2
        else:
            y = A * 0.45  # um pouco para cima: o tempo do video fica no canto de baixo
        forte = max(texto.split(), key=len)
        partes = []
        for linha in linhas:
            partes.append(
                " ".join(
                    f"{{\\1c{cor}}}{tr.esc_ass(p)}{{\\1c{branco}}}" if p == forte else tr.esc_ass(p)
                    for p in linha.split()
                )
            )
        n = int(letra)
        falas.append(f"Dialogue: 1,0:00:00.00,0:00:10.00,T,,0,0,0,,{{\\an5\\q2\\pos({(esq + dir_) / 2:.0f},{y:.0f})\\fs{n}\\bord{max(5, n // 11)}}}"
                     + "\\N".join(partes))  # fmt: skip
    if etiqueta:  # no canto de cima do lado contrario da camera
        x, an = (L - 26, 9) if lado == "esquerda" else (26, 7)
        falas.append(
            f"Dialogue: 2,0:00:00.00,0:00:10.00,T,,0,0,0,,{{\\an{an}\\pos({x},20)\\fs64\\bord6\\1c{cor}}}{tr.esc_ass(etiqueta)}"
        )
    return "\n".join(tr._cabecalho(L, A, [estilo.format(f=fonte, n=100, c=branco, o=preto, b=8)]) + falas) + "\n"


def montar(momento: dict, texto: str, destino: Path, ident: dict, etiqueta: str = "") -> bool:
    """Grava a thumb deste momento. O texto e a etiqueta podem ser vazios. Sem a area da camera: so o quadro e o texto."""
    texto = " ".join(str(texto or "").upper().split())
    video, t = Path(momento["video"]), float(momento["t"])
    camera = momento.get("camera") if _recorte(momento.get("camera")) else None
    destino.parent.mkdir(parents=True, exist_ok=True)
    fundo = f"scale={L}:{A}:force_original_aspect_ratio=increase,crop={L}:{A},setsar=1"
    lado, embaixo, painel, cadeia = "esquerda", True, None, f"[0:v]{fundo},eq=saturation=1.15:contrast=1.05[tela]"
    if camera:
        cx, cy = camera[0] + camera[2] / 2, camera[1] + camera[3] / 2
        lado, embaixo = "esquerda" if cx < 0.5 else "direita", cy >= 0.5
        pa = int(A * PAINEL)
        # a camera quase quadrada (o meio dela): o rosto fica maior. Nunca corta mais que um quarto de cada lado
        painel = (int(pa * 1.02), pa)
        x = 0 if lado == "esquerda" else L - painel[0]
        y = A - pa if embaixo else 0
        cor = "0x" + ident["cor_destaque"][1:]
        bx, by = (0 if lado == "esquerda" else BORDA), (BORDA if embaixo else 0)
        cadeia = (
            f"[0:v]split[f][c];[f]{fundo},eq=saturation=1.15:contrast=1.05[jogo];"
            f"[c]{_recorte(camera)},crop=w='min(iw,max(iw/2,ih*{painel[0] / pa:.4f}))':h=ih,"
            f"scale={painel[0] - BORDA}:{pa - BORDA}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={painel[0] - BORDA}:{pa - BORDA},pad={painel[0]}:{pa}:{bx}:{by}:color={cor},setsar=1[rosto];"
            f"[jogo][rosto]overlay={x}:{y}[tela]"
        )
    ass = destino.with_name(
        "_texto.ass"
    )  # nome simples, e o ffmpeg roda na pasta dele: caminho do Windows quebra o filtro
    ass.write_text(_legenda(texto, etiqueta, lado, embaixo, painel, ident), encoding="utf-8")
    try:
        ok = _ffmpeg(["-ss", f"{max(0.0, t):.2f}", "-i", str(video.resolve()), "-filter_complex",
                      f"{cadeia};[tela]ass={ass.name}[v]", "-map", "[v]", "-frames:v", "1", str(destino.resolve())], pasta=destino.parent)  # fmt: skip
    finally:
        ass.unlink(missing_ok=True)
    return bool(ok) and destino.is_file() and destino.stat().st_size > 0


# ------------------------------------------------------------------ parecida com a anterior?
def desenho(imagem: Path) -> list:
    """A impressao da imagem: o claro e escuro dela em 24x14 pontos, sem o brilho geral. [] = nao deu para ler."""
    bruto = _ffmpeg(["-i", str(imagem), "-frames:v", "1", "-vf", f"scale={DESENHO[0]}:{DESENHO[1]}:flags=area,format=gray",
                     "-f", "rawvideo", "-"], saida=True)  # fmt: skip
    return list(bruto) if bruto and len(bruto) == DESENHO[0] * DESENHO[1] else []


def semelhanca(a: list, b: list) -> float:
    """De -1 a 1 (1 = o mesmo desenho). Brilho e contraste gerais nao contam."""
    if not a or len(a) != len(b):
        return 0.0
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    junto = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va, vb = sum((x - ma) ** 2 for x in a), sum((y - mb) ** 2 for y in b)
    return junto / sqrt(va * vb) if va and vb else float(va == vb)


def _arquivo() -> Path:
    from publicacao import fila

    return fila.arquivo().with_name("thumbs_usadas.json")


def usadas() -> list:
    d = ler_json(_arquivo(), {}) or {}
    lista = d.get("usadas") if isinstance(d, dict) else None
    return [u for u in lista or [] if isinstance(u, dict) and isinstance(u.get("desenho"), list)]


def lembrar(imagem: Path, titulo: str, serie: str = ""):
    """Guarda a impressao da thumb que foi para o YouTube."""
    d = desenho(imagem)
    if d:
        lista = [u for u in usadas() if u.get("titulo") != titulo]
        novo = {"titulo": titulo, "serie": serie, "quando": datetime.now().isoformat(timespec="seconds"), "desenho": d}
        _arquivo().parent.mkdir(parents=True, exist_ok=True)
        gravar_json(_arquivo(), {"versao": 1, "usadas": [*lista, novo][-GUARDAR:]})


def parecida(imagem: Path, menos: str = "") -> str:
    """O titulo do video cuja thumb parece esta, ou "" (menos = o titulo do proprio video)."""
    d = desenho(imagem)
    notas = [
        (semelhanca(d, u["desenho"]), str(u.get("titulo") or "outro vídeo"))
        for u in usadas()
        if u.get("titulo") != menos
    ]
    nota, titulo = max(notas, default=(0.0, ""))
    return titulo if nota >= PARECIDA else ""
