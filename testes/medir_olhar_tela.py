# Mede os "olhos" (app/autoedit/olhar_tela.py) com um video DE MENTIRA feito aqui com o ffmpeg: alvos coloridos em lugares
# conhecidos, menu, mapa, texto miudo e tela preta. Diz a que distancia do alvo o Claude apontou e se acertou o tipo de tela
# e o celular. NAO e uma live: serve para comparar jeitos de perguntar, nao para prometer acerto.
#   python testes/medir_olhar_tela.py PASTA            so faz o video e as imagens, e mede o tempo (nao chama o Claude)
#   python testes/medir_olhar_tela.py PASTA 0 12 77    pergunta ao Claude os momentos 0 a 11 (GASTA 2 pedidos da assinatura)
# O lugar dos alvos e SORTEADO (o ultimo numero; o video e feito de novo para cada um) e o Claude roda numa pasta vazia: na
# primeira medida as posicoes estavam escritas aqui, ao alcance dele, e o resultado saiu perfeito demais para valer.
# Medido em 12/2026, os mesmos 7 momentos: grade 0,086 de erro medio (maior 0,108); porcentagem 0,004 (maior 0,005).
import json
import os
import random
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from autoedit import olhar_tela as ot  # noqa: E402
from nucleo import claude_local  # noqa: E402
from nucleo.comum import carregar_config  # noqa: E402

DURA, L, A = 4, 1920, 1080
# (titulo, tipo, (x, y) do alvo de 0 a 1, tamanho do alvo em pontos, tela certa, celular certo ou None se discutivel)
CENAS = [
    ("acerta o quadrado laranja lá em cima", "alvo", (0.71, 0.20), 220, "acao", None),
    ("acerta o quadrado laranja", "alvo", (0.13, 0.62), 90, "acao", None),
    ("o jogo trava numa tela", "preto", None, 0, "carregando", None),
    ("acerta o quadrado laranja no canto", "alvo", (0.93, 0.88), 120, "acao", None),
    ("lê a regra do jogo", "miudo", None, 0, "texto", "nao"),
    ("acerta o quadrado laranja", "alvo", (0.45, 0.44), 60, "acao", "com zoom"),
    ("escolhe a dificuldade", "menu", (0.5, 0.5), 0, "menu", "sim"),
    ("acerta o quadrado laranja", "alvo", (0.32, 0.12), 60, "acao", "com zoom"),
    ("mostra onde fica a cidade no mapa", "mapa", (0.66, 0.70), 0, "mapa", None),
    ("acerta o quadrado laranja", "alvo", (0.58, 0.83), 220, "acao", None),
    ("cai do cavalo", "alvo", (0.22, 0.35), 150, "acao", None),  # titulo errado de proposito
    ("acerta o quadrado laranja", "alvo", (0.84, 0.51), 90, "acao", None),
]


def sortear(semente: int):
    """Troca o lugar de cada alvo (longe da beirada o bastante para caber inteiro)."""
    sorte = random.Random(semente)
    for k, c in enumerate(CENAS):
        if c[2] and c[1] != "menu":
            CENAS[k] = (*c[:2], (round(sorte.uniform(0.07, 0.93), 4), round(sorte.uniform(0.11, 0.86), 4)), *c[3:])


def _escrito(texto: str, x, y, tamanho: int, cor: str = "white") -> str:
    fonte = str(ot._fonte()).replace(":", "\\:")
    return f"drawtext=fontfile='{fonte}':text='{texto}':x={x}:y={y}:fontsize={tamanho}:fontcolor={cor}"


def _cena(tipo: str, onde, tam: int, k: int) -> str:
    """O filtro que desenha uma cena por cima de um fundo."""
    if tipo == "preto":
        return "drawbox=color=black:t=fill"
    if tipo == "menu":
        linhas = ["drawbox=color=0x101830:t=fill", _escrito("DIFICULDADE", "(w-tw)/2", 200, 110, "gold")]
        linhas += [_escrito(t, "(w-tw)/2", 420 + 130 * j, 80) for j, t in enumerate(("FACIL", "NORMAL", "DIFICIL"))]
        return ",".join([*linhas, "drawbox=x=560:y=530:w=800:h=120:color=gold:t=6"])
    if tipo == "miudo":
        frase = "Artigo {} da regra - o jogador que passar por aqui antes da hora perde a vez e volta duas casas "
        return ",".join(["drawbox=color=0xe8e0d0:t=fill"]
                        + [_escrito((frase.format(j + 1)) * 3, 60, 40 + 20 * j, 11, "0x605040") for j in range(50)])  # fmt: skip
    if tipo == "mapa":
        terra = [(200, 160, 700, 420), (820, 300, 500, 560), (1250, 620, 480, 330), (300, 700, 380, 260)]
        partes = ["drawbox=color=0x2a5d8f:t=fill"]
        partes += [f"drawbox=x={x}:y={y}:w={w}:h={h}:color=0x4f8f4a:t=fill" for x, y, w, h in terra]
        partes += [f"drawbox=x={260 + 170 * j}:y=440:w=120:h=6:color=0xd8c080:t=fill" for j in range(9)]
        partes += [
            _escrito(n, x, y, 26) for n, x, y in (("Vila Alta", 420, 300), ("Porto", 980, 520), ("Mina", 400, 800))
        ]
        x, y = int(onde[0] * L), int(onde[1] * A)
        return ",".join(partes + [f"drawbox=x={x - 16}:y={y - 16}:w=32:h=32:color=red:t=fill",
                                  _escrito("Cidade do Sol", x - 80, y + 26, 26)])  # fmt: skip
    x, y = int(onde[0] * L - tam / 2), int(onde[1] * A - tam / 2)
    outros = [((k * 377 + j * 613) % 1700, (k * 211 + j * 389) % 900) for j in range(7)]  # quadrados que nao importam
    partes = [f"drawbox=x={a}:y={b}:w=80:h=80:color=0x3050a0:t=fill" for a, b in outros]
    partes += [f"drawbox=x={x}:y={y}:w={tam}:h={tam}:color=orange:t=fill:enable='gte(t,1.5)'",
               f"drawbox=x={x}:y={y}:w={tam}:h={tam}:color=white:t={max(4, tam // 12)}:enable='gte(t,1.5)'"]  # fmt: skip
    return ",".join(partes)


def fazer_video(pasta: Path) -> Path:
    """O video com as cenas de agora (o nome nao diz nada sobre os alvos)."""
    pasta.mkdir(parents=True, exist_ok=True)
    pronto = pasta / "de_mentira.mp4"
    if pronto.exists():
        return pronto
    lista = []
    for k, (_, tipo, onde, tam, *_resto) in enumerate(CENAS):
        arq = pasta / f"cena_{k:02d}.mp4"
        fundo = f"gradients=s={L}x{A}:r=10:d={DURA}:c0=0x20402a:c1=0x505a30:seed={k + 1}:speed=0.02"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", fundo, "-vf",
                        _cena(tipo, onde, tam, k), "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "18", str(arq)], check=True)  # fmt: skip
        lista.append(f"file '{arq.name}'")
    (pasta / "lista.txt").write_text("\n".join(lista), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-i", str(pasta / "lista.txt"), "-c", "copy",
                    str(pronto)], check=True)  # fmt: skip
    return pronto


def momentos() -> list:
    return [{"id": f"m{k}", "inicio": k * DURA + 0.1, "pico": k * DURA + 2.2, "fim": (k + 1) * DURA - 0.2, "titulo": c[0]}
            for k, c in enumerate(CENAS)]  # fmt: skip


def perguntar(pasta: Path, de: int, ate: int, teto: int = 2):
    """O caminho inteiro (imagens, pedido, conferencia), menos as tentativas: cada pedido vale um, e no maximo `teto`."""
    video, projeto, tempos = fazer_video(pasta), pasta / f"projeto_{de}_{ate}", []
    os.chdir(tempfile.mkdtemp(prefix="vazia_"))  # o Claude so alcanca a pasta em que esta e a das imagens

    def pedir(texto, validar):
        if len(tempos) >= teto:
            raise RuntimeError("acabaram os pedidos desta medida")
        tempos.append(0)
        k, t = len(tempos) - 1, time.monotonic()
        resposta = claude_local.rodar_claude(texto, threading.Event(), tempo_maximo=300,
                                             ler_pasta=projeto / "analise" / "mosaicos" / "olhar")  # fmt: skip
        tempos[k] = round(time.monotonic() - t, 1)
        return claude_local.extrair_json(resposta)

    quais = momentos()[de:ate]
    r = ot.olhar(video, quais, projeto, cfg=carregar_config(), pedir=pedir)
    longe, certas, celular = [], [], []
    for m, (_, tipo, onde, _tam, tela, cel) in zip(quais, CENAS[de:ate]):
        o = r["olhares"].get(m["id"]) or {}
        foco, d = o.get("foco"), None
        if foco and onde and tipo in ("alvo", "mapa"):
            d = ((foco[0] - onde[0]) ** 2 + (foco[1] - onde[1]) ** 2) ** 0.5
            longe.append(d)
        certas.append(o.get("tela") == tela)
        if cel:
            celular.append(o.get("celular") == cel)
        print(f"{m['id']:4s} {tipo:6s} certo {onde} {tela}/{cel} | {'' if d is None else f'longe {d:.3f}'} "
              + json.dumps(o, ensure_ascii=False))  # fmt: skip
    print(f"pedidos de {tempos} s | distancia media {statistics.mean(longe) if longe else 0:.3f} em {len(longe)} alvos (maior "
          f"{max(longe, default=0):.3f}) | tela {sum(certas)}/{len(certas)} | celular {sum(celular)}/{len(celular)} | "
          + r["aviso"])  # fmt: skip


def main():
    semente = int(sys.argv[4]) if len(sys.argv) > 4 else random.randrange(10**6)
    sortear(semente)
    pasta = Path(sys.argv[1]).resolve() / str(semente)
    if len(sys.argv) > 2:
        return perguntar(pasta, int(sys.argv[2]), int(sys.argv[3]))
    video, t = fazer_video(pasta), time.monotonic()
    for m in momentos():
        print(ot.gerar_imagens(video, video, m, pasta, carregar_config(), DURA * len(CENAS), (L, A))["auge"].name)
    print(f"imagens: {(time.monotonic() - t) / len(CENAS):.2f} s por momento")


if __name__ == "__main__":
    main()
