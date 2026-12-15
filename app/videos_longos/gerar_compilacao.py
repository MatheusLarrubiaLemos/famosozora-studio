# Gera o video da RETROSPECTIVA (compilacao.json, videos_longos/compilacao.py). Processo separado.
#   - cada clipe e cortado da LIVE ORIGINAL dele (o video so e LIDO);
#   - tudo e convertido para o mesmo tamanho, FPS e audio (lives de resolucoes diferentes: a imagem e ajustada com
#     barras pretas, sem esticar), como o outro.py faz com o outro;
#   - dentro de cada clipe saem os silencios mortos (regras do Padrao do Auto-Edit, se a live foi analisada; senao os
#     cortes de pausa sem fala), como no "Melhores momentos";
#   - transicao curta (escurece e clareia) entre um clipe e outro; nada escrito na tela (sem cartela "Ep 4": o
#     episodio de origem vai so nos capitulos);
#   - o outro no final, os capitulos gravados no .mp4 e o textos_episodio.txt, em episodio\ (como um episodio).
# Continua de onde parou: cada pedaco pronto fica em episodio\_temp\compilacao\ com um nome que depende do que ele
# tem (live, tempo, tamanho...); gerar de novo pula os que ja existem. O _temp sai no fim.
#
# Uso: python -m videos_longos.gerar_compilacao <pasta da compilacao>
import hashlib
import sys
import time
from bisect import bisect_left, bisect_right
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from fractions import Fraction
from pathlib import Path

from nucleo.comum import (
    PASTA_SHORTS,
    carregar_config,
    gravar_json,
    mover_para_antigos,
    nome_seguro,
    pausar_e_sair,
    rodar,
    tempo_txt,
)
from videos_longos import compilacao
from videos_longos import outro as outro_mod

CFG = carregar_config()
TRANSICAO = 0.5  # segundos de escurecer/clarear entre dois clipes ("compilacao_transicao" no config.json)
PEDACO_MINIMO = 0.5  # pedaco de clipe menor que isso (entre dois silencios cortados) nao entra
ALTURA_MAXIMA = 1080
FPS_MAXIMO = 60
TAXA_AUDIO = 48000


def transicao() -> float:
    try:
        return max(0.0, min(2.0, float(CFG.get("compilacao_transicao", TRANSICAO))))
    except (TypeError, ValueError):
        return TRANSICAO


# ------------------------------------------------------------------ formato do video final
def formato(medidas: list) -> tuple:
    """(largura, altura, fps) do video final, de [(largura, altura, fps Fraction, segundos do clipe)]: a maior
    altura das lives (ate 1080) em 16:9 e o FPS que mais aparece (contando o tempo de clipe de cada live)."""
    if not medidas:
        return 1920, 1080, Fraction(30)
    altura = min(ALTURA_MAXIMA, max(int(h) for _, h, _, _ in medidas))
    altura -= altura % 2
    largura = int(round(altura * 16 / 9))
    largura -= largura % 2
    peso = Counter()
    for _, _, fps, seg in medidas:
        peso[Fraction(fps).limit_denominator(1001)] += max(0.001, float(seg))
    fps = max(peso.items(), key=lambda x: (x[1], x[0]))[0]
    return largura, altura, min(fps, Fraction(FPS_MAXIMO))


# ------------------------------------------------------------------ silencios de dentro de cada clipe
class Silencios:
    """Os cortes de silencio de cada live, calculados UMA vez por live (bissecao depois, para cada clipe)."""

    def __init__(self):
        self._cortes, self._palavras = {}, {}

    def _padrao(self, pasta: Path):
        """Os cortes do Padrao do Auto-Edit (live analisada), ou None se ela nao foi analisada."""
        if not ((pasta / "analise" / "som.json").exists() and (pasta / "analise" / "imagem.json").exists()):
            return None
        from autoedit import analisar, predefinicoes

        try:
            sugestoes = analisar.sugerir(pasta, "longo", predefinicoes.da("longo"))
        except Exception as e:
            print(f"[AVISO] {pasta.name}: não consegui ler a análise ({e}); uso só as pausas sem fala.")
            return None
        juntos = []  # cortes que se encostam viram um so (a busca por bissecao precisa deles sem sobrepor)
        for x, y in sorted((s["inicio"], s["fim"]) for s in sugestoes if s.get("acao") == "cortar"):
            if juntos and x <= juntos[-1][1]:
                juntos[-1] = (juntos[-1][0], max(juntos[-1][1], y))
            else:
                juntos.append((x, y))
        return juntos

    def cortes(self, pasta: Path, a: float, b: float) -> list:
        """[(x, y)] a tirar de dentro do clipe [a, b]."""
        from videos_longos import pausas
        from videos_longos.pedido_edicao import carregar_palavras

        chave = str(pasta)
        if chave not in self._cortes:
            lista = self._padrao(pasta)  # sem sobrepor: os fins tambem ficam em ordem (bissecao)
            self._cortes[chave] = None if lista is None else (lista, [y for _, y in lista])
        if self._cortes[chave] is not None:
            lista, fins = self._cortes[chave]
            out = []
            for x, y in lista[bisect_right(fins, a) :]:
                if x >= b:
                    break
                out.append((max(a, x), min(b, y)))
            return [(x, y) for x, y in out if y - x >= 0.3]
        if not pausas.ligado(CFG):
            return []
        if chave not in self._palavras:  # lidas uma vez por live (os inicios tambem: a bissecao usa)
            palavras = carregar_palavras(pasta)
            self._palavras[chave] = (palavras, [i for i, _ in palavras])
        palavras, inicios = self._palavras[chave]
        perto = palavras[bisect_left(inicios, a - 60) : bisect_right(inicios, b)]
        return pausas.pausas_para_cortar(perto, a, b, CFG)


def pedacos(a: float, b: float, cortes: list) -> list:
    """O que fica do clipe [a, b] tirando os cortes: [(x, y)] (pedacos muito curtos nao entram)."""
    out, pos = [], a
    for x, y in sorted(cortes):
        if x > pos:
            out.append((pos, x))
        pos = max(pos, y)
    if b > pos:
        out.append((pos, b))
    return [(x, y) for x, y in out if y - x >= PEDACO_MINIMO]


# ------------------------------------------------------------------ o plano (lista de pedacos a renderizar)
def plano(clipes: list, pastas: dict, fps: Fraction, silencios: Silencios | None, fade: float) -> tuple:
    """(pedacos, inicio de cada clipe no video final). pedaco = {video, ini, n (quadros), fade_in, fade_out,
    clipe}. A transicao fica so na troca de clipe; dentro do clipe os pedacos emendam secos."""
    out, inicios, t = [], [], Fraction(0)
    for k, c in enumerate(clipes):
        pasta = pastas.get(c["projeto"])
        cortes = silencios.cortes(pasta, c["inicio"], c["fim"]) if silencios and pasta else []
        partes = pedacos(float(c["inicio"]), float(c["fim"]), cortes) or [(float(c["inicio"]), float(c["fim"]))]
        inicios.append(float(t))
        for j, (x, y) in enumerate(partes):
            n = max(1, int(round((y - x) * fps)))
            out.append({"video": str(c["video"]), "ini": round(x, 3), "n": n, "clipe": k,
                        "fade_in": fade if j == 0 and k > 0 else 0.0,
                        "fade_out": fade if j == len(partes) - 1 else 0.0})  # fmt: skip
            t += Fraction(n) / fps
    return out, inicios


def capitulos(clipes: list, inicios: list, total: float) -> tuple:
    """([(segundos, titulo, "")], avisos) dos clipes que comecam capitulo, com as regras do YouTube."""
    avisos, out = [], []
    for c, t in zip(clipes, inicios):
        titulo = str(c.get("capitulo") or "").strip()
        if not titulo:
            continue
        t = 0.0 if not out else float(t)
        if out and t - out[-1][0] < compilacao.CAPITULO_MIN:
            avisos.append(f'Capítulo "{titulo}" ficou a menos de 10 s do anterior e foi tirado.')
            continue
        out.append((t, titulo, ""))
    while len(out) > 1 and total - out[-1][0] < compilacao.CAPITULO_MIN:
        avisos.append(f'Capítulo "{out[-1][1]}" ficou a menos de 10 s do fim e foi tirado.')
        out.pop()
    if len(out) < 3:
        avisos.append(f"Só {len(out)} capítulo(s): o YouTube só mostra capítulos com 3 ou mais.")
    return out, avisos


def assinatura(dados: dict) -> str:
    """Muda quando os clipes mudam (a tela sabe se o video gerado ainda e o da lista)."""
    chave = [(c["projeto"], c["inicio"], c["fim"]) for c in dados.get("clipes") or []]
    return hashlib.md5(repr(chave).encode("utf-8")).hexdigest()[:12]


# ------------------------------------------------------------------ render
def tem_audio(video: Path) -> bool:
    return bool(outro_mod._ffprobe(Path(video), "-select_streams", "a", "-show_entries", "stream=index",
                                   "-of", "csv=p=0"))  # fmt: skip


def comando(ffmpeg: str, p: dict, largura: int, altura: int, fps: Fraction, base: Path, args_video: list,
            com_audio: bool) -> list:  # fmt: skip
    """Um pedaco convertido para o formato final: base.mp4 (video) + base.wav (audio PCM do mesmo tamanho)."""
    n, dur = p["n"], float(Fraction(p["n"]) / fps)
    fps_txt = f"{fps.numerator}/{fps.denominator}"
    vf = (f"scale={largura}:{altura}:force_original_aspect_ratio=decrease,"
          f"pad={largura}:{altura}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps={fps_txt},format=yuv420p")  # fmt: skip
    if p["fade_in"] > 0:
        vf += f",fade=t=in:st=0:d={p['fade_in']:.3f}"
    if p["fade_out"] > 0:
        vf += f",fade=t=out:st={max(0.0, dur - p['fade_out']):.4f}:d={p['fade_out']:.3f}"
    amostras = int(round(dur * TAXA_AUDIO))
    fi, fo = max(0.015, p["fade_in"]), max(0.015, p["fade_out"])
    af = (f"aresample={TAXA_AUDIO},aformat=sample_fmts=s16:channel_layouts=stereo,apad,atrim=end_sample={amostras},"
          f"afade=t=in:st=0:d={fi:.3f},afade=t=out:st={max(0.0, dur - fo):.4f}:d={fo:.3f}")  # fmt: skip
    escala = fps.numerator * (1000 if fps.denominator == 1 else 1)
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{p['ini']:.6f}",
           "-t", f"{dur + 1:.3f}", "-i", str(p["video"])]  # fmt: skip
    if not com_audio:
        cmd += ["-f", "lavfi", "-t", f"{dur + 1:.3f}", "-i", f"anullsrc=r={TAXA_AUDIO}:cl=stereo"]
    cmd += ["-map", "0:v:0", "-frames:v", str(n), "-vf", vf, *args_video, "-pix_fmt", "yuv420p", "-fps_mode", "cfr",
            "-r", fps_txt, "-video_track_timescale", str(escala), "-an", str(base.with_suffix(".mp4")),
            "-map", "0:a:0" if com_audio else "1:a:0", "-vn", "-af", af, "-c:a", "pcm_s16le",
            str(base.with_suffix(".wav"))]  # fmt: skip
    return cmd


def nome_do_pedaco(k: int, p: dict, largura: int, altura: int, fps: Fraction) -> str:
    chave = repr((p["video"], p["ini"], p["n"], p["fade_in"], p["fade_out"], largura, altura, str(fps)))
    return f"p{k:04d}_{hashlib.md5(chave.encode('utf-8')).hexdigest()[:10]}"


def renderizar(ffmpeg: str, lista: list, largura: int, altura: int, fps: Fraction, temp: Path, cod: str) -> list:
    """Renderiza os pedacos (ate 'episodio_partes_simultaneas' ao mesmo tempo). Os prontos de uma vez anterior
    (com o .ok) nao sao refeitos. Devolve as bases na ordem, ou None se algum falhou."""
    from videos_longos import editar_episodio as ep

    temp.mkdir(parents=True, exist_ok=True)
    bases = [temp / nome_do_pedaco(k, p, largura, altura, fps) for k, p in enumerate(lista, 1)]
    prontos = {k for k, b in enumerate(bases, 1) if b.with_suffix(".ok").exists() and b.with_suffix(".mp4").exists()
               and b.with_suffix(".wav").exists()}  # fmt: skip
    if prontos:
        print(f"Continuando de onde parou: {len(prontos)} de {len(lista)} pedaço(s) já estavam prontos.")
    total = sum(float(Fraction(p["n"]) / fps) for p in lista)
    prog = ep.Progresso(total, f"[{len(prontos)}/{len(lista)}]")
    prog.feito = sum(float(Fraction(lista[k - 1]["n"]) / fps) for k in prontos)
    audio = {}

    def um(k: int) -> int:
        p, base = lista[k - 1], bases[k - 1]
        if p["video"] not in audio:
            audio[p["video"]] = tem_audio(Path(p["video"]))
        r = ep.rodar_ffmpeg(comando(ffmpeg, p, largura, altura, fps, base, ep.args_video(cod), audio[p["video"]]),
                            prog.parte(k))  # fmt: skip
        if r != 0 and cod == "nvenc":
            print(f"\n   [AVISO] a placa de vídeo falhou no pedaço {k}; tentando no processador...")
            r = ep.rodar_ffmpeg(comando(ffmpeg, p, largura, altura, fps, base, ep.args_video("x264"),
                                        audio[p["video"]]), prog.parte(k))  # fmt: skip
        if r == 0:
            base.with_suffix(".ok").write_text("ok", encoding="utf-8")
            prontos.add(k)
            prog.terminou(k, float(Fraction(p["n"]) / fps), f"[{len(prontos)}/{len(lista)}]")
        return r

    falhou = None
    with ThreadPoolExecutor(max_workers=min(ep.partes_simultaneas(), max(1, len(lista)))) as linhas:
        futuros = {linhas.submit(um, k): k for k in range(1, len(lista) + 1) if k not in prontos}
        for futuro in as_completed(futuros):
            try:
                r = futuro.result()
            except Exception as e:
                print(f"\n[ERRO] o pedaço {futuros[futuro]} deu erro: {e}")
                r = 1
            if r != 0 and falhou is None:
                falhou = futuros[futuro]
                for f in futuros:
                    f.cancel()
    print()
    if falhou is not None:
        print(f"[ERRO] o pedaço {falhou} falhou.")
        return None
    return bases


# ------------------------------------------------------------------ tudo junto
def preparar(pasta: Path) -> dict:
    """Le o compilacao.json, confere as lives e monta o plano."""
    from nucleo.video import achar_programa, dimensoes_video
    from videos_longos.pedido_edicao import fps_fracao

    dados = compilacao.ler(pasta)
    if not dados or not dados["clipes"]:
        print("[ERRO] Esta retrospectiva ainda não tem clipes (compilacao.json). Monte a lista antes de gerar.")
        pausar_e_sair(1)
    clipes = dados["clipes"]
    faltando = sorted({c["projeto"] for c in clipes if not Path(str(c["video"])).exists()})
    if faltando:
        print("[ERRO] Não achei o vídeo destas lives (foram movidas ou apagadas?):\n- " + "\n- ".join(faltando))
        pausar_e_sair(1)
    medidas, ja = [], {}
    for c in clipes:
        v = str(c["video"])
        if v not in ja:
            largura, altura = dimensoes_video(Path(v))
            ja[v] = (largura, altura, fps_fracao(Path(v)))
        medidas.append((*ja[v], c["fim"] - c["inicio"]))
    largura, altura, fps = formato(medidas)
    pastas = {c["projeto"]: PASTA_SHORTS / c["projeto"] for c in clipes}
    lista, inicios = plano(clipes, pastas, fps, Silencios(), transicao())
    ffmpeg = achar_programa("ffmpeg")
    from videos_longos import editar_episodio as ep

    return {"pasta": Path(pasta), "dados": dados, "clipes": clipes, "lista": lista, "inicios": inicios,
            "largura": largura, "altura": altura, "fps": fps, "ffmpeg": ffmpeg,
            "cod": "nvenc" if ep.testar_nvenc(ffmpeg) else "x264"}  # fmt: skip


def gerar(pasta: Path) -> Path:
    from videos_longos import editar_episodio as ep
    from videos_longos.pedido_edicao import metadados_capitulos, textos_episodio

    inicio = time.time()
    ctx = preparar(Path(pasta))
    pasta, dados, lista, fps = ctx["pasta"], ctx["dados"], ctx["lista"], ctx["fps"]
    seg_clipes = sum(float(Fraction(p["n"]) / fps) for p in lista)
    print("=" * 64)
    print(f" Retrospectiva: {pasta.name}")
    print(f" {len(ctx['clipes'])} clipes de {len({c['projeto'] for c in ctx['clipes']})} live(s), "
          f"{tempo_txt(seg_clipes)} (sem os silêncios de dentro dos clipes)")  # fmt: skip
    print(f" Formato: {ctx['largura']}x{ctx['altura']}, {float(fps):.2f} quadros/s  ·  "
          + ("placa de vídeo (NVENC)" if ctx["cod"] == "nvenc" else "processador (x264)"))  # fmt: skip
    print("=" * 64)
    arq, info, texto, _ = outro_mod.situacao(True)
    print(texto)
    if arq and info:  # o outro e so mais um pedaco (convertido para o formato do video, clareando no comeco)
        n = max(1, int(round(info["duracao"] * fps)))
        lista = lista + [{"video": str(arq), "ini": 0.0, "n": n, "clipe": -1, "fade_in": transicao(), "fade_out": 0.0}]
    pasta_ep = pasta / "episodio"
    temp_raiz = pasta_ep / "_temp"
    bases = renderizar(ctx["ffmpeg"], lista, ctx["largura"], ctx["altura"], fps, temp_raiz / "compilacao", ctx["cod"])
    if bases is None:
        print("Os pedaços prontos ficaram guardados: gere de novo para continuar de onde parou.")
        pausar_e_sair(1)
    total = sum(float(Fraction(p["n"]) / fps) for p in lista)
    caps, avisos = capitulos(ctx["clipes"], ctx["inicios"], total)
    titulo = str(dados.get("titulo") or pasta.name).strip()
    nome = nome_seguro(titulo, 90) + ".mp4"
    temp_saida = pasta_ep / "_gerando_episodio.mp4"
    meta = metadados_capitulos(caps, total, titulo) if caps else None
    if ep.juntar(ctx["ffmpeg"], bases, temp_raiz / "compilacao", temp_saida, meta) != 0 or not temp_saida.exists():
        print("[ERRO] não consegui juntar a retrospectiva. Os pedaços ficaram em", temp_raiz)
        pausar_e_sair(1)
    velhos = [a for a in pasta_ep.glob("*.mp4") if a != temp_saida]
    if velhos:
        mover_para_antigos(pasta_ep, velhos + [pasta_ep / "textos_episodio.txt", pasta_ep / "episodio.json"])
    destino = pasta_ep / nome
    temp_saida.replace(destino)
    (pasta_ep / "textos_episodio.txt").write_text(textos_episodio(dados, caps, avisos, nome, total, pasta.name),
                                                  encoding="utf-8")  # fmt: skip
    gravar_json(pasta_ep / "episodio.json", {
        "arquivo": nome, "gerado_em": datetime.now().isoformat(timespec="seconds"), "duracao": round(total, 3),
        "outro": arq.name if arq and info else "", "compilacao": True, "assinatura": assinatura(dados),
        "clipes": len(ctx["clipes"]), "largura": ctx["largura"], "altura": ctx["altura"],
        "capitulos": [{"inicio": round(t, 3), "titulo": a, "titulo_en": b} for t, a, b in caps]})  # fmt: skip
    ep.limpar_tudo(temp_raiz)
    print("\n" + "=" * 64)
    print(f" PRONTO em {tempo_txt(time.time() - inicio)}!")
    print(f" Retrospectiva: {destino}")
    print(f" Duração:       {tempo_txt(total)}")
    print(" Textos:        textos_episodio.txt (título, descrição, capítulos)")
    for a in avisos:
        print(f" [AVISO] {a}")
    print("=" * 64)
    return destino


def main():
    if len(sys.argv) < 2:
        print("Uso: python -m videos_longos.gerar_compilacao <pasta da compilacao>")
        pausar_e_sair(1)
    gerar(Path(sys.argv[1]))


if __name__ == "__main__":
    rodar(main)
