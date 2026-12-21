# PLAYLIST DE AMOSTRA para testar os melhores momentos de uma SERIE (Fase 0 da 1.20.0), feita com o ffmpeg, sem
# video de verdade. Imita a pasta que a skill de playlist cria ("<pasta>\<Serie>\01 - titulo.mp4", "02 - ..."), com
# episodios JA PUBLICADOS: cada um tem, em ordem,
#   introducao falada ("fala galera...") -> gameplay com 3 picos (grito/risada) -> despedida ("se inscreve...")
#   -> o OUTRO do canal (8 s de musica, em que o Whisper "inventa" um "Obrigado por assistir").
# Cada parte tem uma cor num quadrado no canto de baixo a direita (vermelho = intro, cinza = gameplay,
# azul = despedida, verde = outro). Assim da para olhar o video FINAL e saber de qual parte veio cada segundo.
# Tambem devolve a transcricao falsa (palavras com tempo) e as zonas de cada episodio.
import subprocess
from pathlib import Path

INTRO, DESPEDIDA, OUTRO = 20.0, 17.0, 8.0  # segundos (fixos: intro e despedida nao crescem com o episodio)
PICOS = (0.25, 0.55, 0.85)  # onde ficam os picos, em fracao do gameplay
MEIO_PICO = 6.0  # cada pico dura 12 s (6 antes e 6 depois do centro)
CAMERA_AREA = [0.0, 0.0, 0.25, 0.25]
# cor do quadrado de cada parte (RGB) e o nome de cada tipo de parte
CORES = {"intro": (230, 30, 30), "jogo": (128, 128, 128), "pico": (128, 128, 128), "despedida": (30, 30, 230),
         "outro": (30, 200, 30)}  # fmt: skip
TITULOS = ["Começando a aventura", "A fase da ponte", "O chefe final"]

FRASE_INTRO = ("fala galera bom dia sejam muito bem vindos a mais um episódio hoje a gente vai continuar a série "
               "e eu tô muito animado então bora lá começar que hoje promete muito eu vi que vem uma fase "
               "bem difícil aí pela frente")  # fmt: skip
FRASE_DESPEDIDA = ("é isso galera muito obrigado por assistir se inscreve no canal deixa o like ativa o sininho "
                   "e até o próximo episódio tchau")  # fmt: skip
FRASE_OUTRO = "Obrigado por assistir"  # o Whisper inventa isto em cima da musica do outro
FRASES_JOGO = ["vamos ver o que tem aqui", "acho que é por ali", "deixa eu pegar isso", "ok tranquilo"]
FRASE_PICO = "não acredito caramba olha isso que absurdo hahaha"


def partes_do_episodio(dur_ep: float) -> list:
    """[(tipo, inicio, fim)] de UM episodio (tempo do episodio). tipo: intro, jogo, pico, despedida, outro."""
    jogo_ini, jogo_fim = INTRO, dur_ep - DESPEDIDA - OUTRO
    out, pos = [("intro", 0.0, INTRO)], jogo_ini
    for f in PICOS:
        c = jogo_ini + f * (jogo_fim - jogo_ini)
        out += [("jogo", pos, c - MEIO_PICO), ("pico", c - MEIO_PICO, c + MEIO_PICO)]
        pos = c + MEIO_PICO
    out += [("jogo", pos, jogo_fim), ("despedida", jogo_fim, dur_ep - OUTRO), ("outro", dur_ep - OUTRO, dur_ep)]
    return [(t, round(a, 3), round(b, 3)) for t, a, b in out]


def _falar(frase: str, inicio: float, fim: float | None = None, passo: float = 0.4) -> list:
    """Palavras {i, f, p} da frase a partir de 'inicio' (cada palavra 0,3 s, 0,1 s de pausa); para no 'fim'."""
    out, t = [], inicio
    for p in frase.split():
        if fim is not None and t + 0.3 > fim:
            break
        out.append({"i": round(t, 2), "f": round(t + 0.3, 2), "p": p})
        t += passo
    return out


def palavras_do_episodio(dur_ep: float) -> list:
    """A transcricao falsa de um episodio (tempo do episodio)."""
    out = []
    for tipo, a, b in partes_do_episodio(dur_ep):
        if tipo == "intro":
            out += _falar(FRASE_INTRO, a + 1.0, b - 0.5)
        elif tipo == "despedida":
            out += _falar(FRASE_DESPEDIDA, a + 0.5, b - 0.5)
        elif tipo == "outro":
            out += _falar(FRASE_OUTRO, a + 2.0, b)
        elif tipo == "pico":
            frase = " ".join([FRASE_PICO] * 3)
            out += _falar(frase, a + 1.0, b - 1.0, passo=0.33)
        else:  # gameplay: uma frase curta a cada 15 s
            t, k = a + 4.0, 0
            while t + 2 < b:
                out += _falar(FRASES_JOGO[k % len(FRASES_JOGO)], t, b)
                t, k = t + 15.0, k + 1
    return out


def zonas_do_episodio(dur_ep: float) -> list:
    """[(tipo, inicio, fim)] das partes que NUNCA deveriam entrar nos melhores momentos (intro, despedida, outro)."""
    return [(t, a, b) for t, a, b in partes_do_episodio(dur_ep) if t in ("intro", "despedida", "outro")]


def serie(n_eps: int = 3, dur_ep: float = 180.0) -> dict:
    """A playlist JUNTADA (como o "Juntar partes" faz), so as contas, sem gerar video:
    {"duracao", "eps": [{ep, titulo, inicio, fim}], "partes": [(tipo, ini, fim, ep)], "palavras": [{i, f, p}]}."""
    eps, partes, palavras = [], [], []
    for k in range(n_eps):
        base = k * dur_ep
        eps.append({"ep": k + 1, "titulo": TITULOS[k % len(TITULOS)], "inicio": base, "fim": base + dur_ep})
        partes += [(t, round(base + a, 3), round(base + b, 3), k + 1) for t, a, b in partes_do_episodio(dur_ep)]
        palavras += [{**w, "i": round(w["i"] + base, 2), "f": round(w["f"] + base, 2)} for w in
                     palavras_do_episodio(dur_ep)]  # fmt: skip
    return {"duracao": n_eps * dur_ep, "eps": eps, "partes": partes, "palavras": palavras}


def tipo_em(partes: list, t: float) -> tuple:
    """(tipo, ep) da parte em que o instante t (do video juntado) cai."""
    for tipo, a, b, ep in partes:
        if a <= t < b:
            return tipo, ep
    return partes[-1][0], partes[-1][3]


def segundos_por_tipo(partes: list, ficam: list) -> dict:
    """{(tipo, ep): segundos} do que fica (ficam = [(a, b)] no video juntado)."""
    out = {}
    for a, b in ficam:
        for tipo, pa, pb, ep in partes:
            x = min(b, pb) - max(a, pa)
            if x > 1e-6:
                out[(tipo, ep)] = round(out.get((tipo, ep), 0.0) + x, 3)
    return out


# ------------------------------------------------------------------ video de verdade (ffmpeg)
def _entre(trechos: list) -> str:
    """Expressao do ffmpeg: 1 dentro de algum dos trechos [(a, b)], 0 fora."""
    return "+".join(f"between(t,{a:.2f},{b:.2f})" for a, b in trechos) or "0"


def _frases(palavras: list, juntar: float = 0.25) -> list:
    """Os trechos [(a, b)] com fala (palavras coladas viram um trecho so)."""
    out = []
    for w in palavras:
        if out and w["i"] - out[-1][1] <= juntar:
            out[-1] = (out[-1][0], w["f"])
        else:
            out.append((w["i"], w["f"]))
    return out


def gerar_episodio(destino: Path, dur_ep: float = 180.0, largura: int = 426, altura: int = 240) -> Path:
    """Um episodio publicado: video com o quadrado colorido de cada parte + "camera" no canto, som com voz, som do
    jogo, gritos nos picos e a musica do outro."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    partes = partes_do_episodio(dur_ep)
    palavras = palavras_do_episodio(dur_ep)
    falas = [(a, b) for a, b in _frases(palavras)]
    musica = [(a, b) for t, a, b in partes if t == "outro"]
    picos = [(a, b) for t, a, b in partes if t == "pico"]
    voz_normal = [f for f in falas if not any(a <= f[0] < b for a, b in musica + picos)]
    voz_pico = [f for f in falas if any(a <= f[0] < b for a, b in picos)]
    sem_jogo = [(a, b) for t, a, b in partes if t != "outro"]
    # som: voz (tom ligando e desligando 4x por s), grito (mais alto e agudo), jogo (ruido baixo) e musica (acorde)
    voz = (f"aevalsrc='0.35*sin(2*PI*220*t)*gt(sin(2*PI*4*t),-0.2)*({_entre(voz_normal)})"
           f"+0.85*sin(2*PI*330*t)*gt(sin(2*PI*5*t),-0.4)*({_entre(voz_pico)})"
           f"+0.12*(sin(2*PI*262*t)+sin(2*PI*330*t)+sin(2*PI*392*t))*({_entre(musica)})'"
           f":s=48000:d={dur_ep}")  # fmt: skip
    jogo = f"anoisesrc=color=pink:amplitude=0.12:sample_rate=48000:duration={dur_ep}"
    entrada_v = f"testsrc2=size={largura}x{altura}:rate=30:duration={dur_ep}"
    bx, by, bw, bh = largura // 2, altura // 2, largura // 2, altura // 2
    caixas = ",".join(f"drawbox=x={bx}:y={by}:w={bw}:h={bh}:c=0x{r:02x}{g:02x}{b:02x}:t=fill:"
                      f"enable='between(t,{a:.2f},{fim:.2f})'"
                      for t, a, fim in partes for r, g, b in [CORES[t]])  # fmt: skip
    cw, ch = int(largura * CAMERA_AREA[2]), int(altura * CAMERA_AREA[3])
    filtro = (f"[0:v]{caixas},setsar=1,format=yuv420p[base];[3:v]format=yuv420p[cam];[base][cam]overlay=0:0[v];"
              f"[2:a]volume='{_entre(sem_jogo)}':eval=frame[j];[1:a][j]amix=inputs=2:normalize=0,"
              "aformat=channel_layouts=stereo[a]")  # fmt: skip
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", entrada_v,
           "-f", "lavfi", "-i", voz, "-f", "lavfi", "-i", jogo,
           "-f", "lavfi", "-i", f"testsrc=size={cw}x{ch}:rate=30:duration={dur_ep}",
           "-filter_complex", filtro, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast",
           "-g", "30", "-c:a", "aac", "-ar", "48000", "-t", f"{dur_ep}", str(destino)]  # fmt: skip
    subprocess.run(cmd, check=True)
    return destino


def gerar_playlist(pasta: Path, n_eps: int = 3, dur_ep: float = 180.0, nome: str = "Série de Teste") -> dict:
    """A pasta da playlist baixada: <pasta>/<nome>/01 - titulo.mp4, 02 - ... Devolve {"pasta", "arquivos",
    "dur_ep", **serie()}."""
    destino = Path(pasta) / nome
    arquivos = []
    for k in range(n_eps):
        arq = destino / f"{k + 1:02d} - {TITULOS[k % len(TITULOS)]} #{k + 1} - {nome}.mp4"
        arquivos.append(gerar_episodio(arq, dur_ep))
    return {"pasta": destino, "arquivos": arquivos, "dur_ep": dur_ep, **serie(n_eps, dur_ep)}


def segmentos(palavras: list) -> list:
    """Os segmentos da transcricao falsa (um por frase), como o transcricao.json."""
    out = []
    for a, b in _frases(palavras, juntar=0.5):
        ws = [w for w in palavras if a <= w["i"] < b + 1e-6]
        out.append({"inicio": a, "fim": b, "texto": " ".join(w["p"] for w in ws), "palavras": ws})
    return out


def gravar_transcricao(pasta_projeto: Path, video: Path, palavras: list, duracao: float, partes=()):
    """Os arquivos que o Transcrever grava (transcricao.json, transcricao_para_claude.txt, projeto.json), com a
    transcricao falsa: um segmento por frase."""
    import json

    from nucleo.comum import tempo_txt

    pasta_projeto = Path(pasta_projeto)
    pasta_projeto.mkdir(parents=True, exist_ok=True)
    segs = segmentos(palavras)
    (pasta_projeto / "transcricao.json").write_text(json.dumps({"segmentos": segs}, ensure_ascii=False),
                                                   encoding="utf-8")  # fmt: skip
    linhas = [f"VIDEO: {Path(video).name}", f"DURACAO: {tempo_txt(duracao)}", "Formato: [inicio-fim] fala", ""]
    from videos_longos.juntar import marca_de_episodio

    marcas = list(partes)  # video juntado: marca cada episodio, como o Transcrever
    for s in segs:
        while marcas and float(marcas[0]["inicio"]) <= s["inicio"] + 0.01:
            linhas.append(marca_de_episodio(marcas.pop(0)))
        linhas.append(f"[{tempo_txt(s['inicio'])}-{tempo_txt(s['fim'])}] {s['texto']}")
    (pasta_projeto / "transcricao_para_claude.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    arq = pasta_projeto / "projeto.json"
    projeto = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}  # como o Transcrever: so atualiza
    projeto.update({"video": str(video), "duracao": duracao, "camera_area": CAMERA_AREA})
    if partes:
        projeto["partes"] = list(partes)
    (pasta_projeto / "projeto.json").write_text(json.dumps(projeto, ensure_ascii=False), encoding="utf-8")


def cor_mais_perto(rgb) -> str:
    """O tipo de parte (intro, jogo, despedida, outro) pela cor do quadrado."""
    return min(("intro", "jogo", "despedida", "outro"),
               key=lambda t: sum((x - y) ** 2 for x, y in zip(rgb, CORES[t])))  # fmt: skip
