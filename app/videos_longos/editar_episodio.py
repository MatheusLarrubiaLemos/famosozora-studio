# Passo 5: gera o episodio editado (video longo) a partir do edicao.json (escrito pelo Claude).
#   episodio sem as partes que sairam (SEM gancho: comeca normal, com a intro) -> outro padrao no final
# Cada trecho que fica e recodificado com corte exato (quadro a quadro), com uma transicao curta (fade) em cada
# emenda, e o audio vira PCM; depois tudo e juntado sem recodificar (concat) e o audio vira AAC uma vez so.
# O outro (pasta outro\ da pasta de trabalho) entra no ultimo trecho com xfade + acrossfade, ja convertido para a
# resolucao, o FPS e o audio do episodio.
# Os trechos sao renderizados AO MESMO TEMPO (2 por padrao; "episodio_partes_simultaneas" no config.json;
# 1 = um de cada vez): cada um e independente, e um ffmpeg sozinho nao usa o PC inteiro.
# O video original so e LIDO.
#
# 1.23.0 (Fase 4): antes de renderizar, o plano passa pela COSTURA (videos_longos/costura.py): cartoes curtos onde pulou
# tempo ou lugar, som que atravessa a emenda, recapitulacao do episodio anterior, contador das tentativas e efeitos nas
# grandes reacoes. Os pedacos com algo dela sao montados pelo videos_longos/pecas_episodio.py; "episodio_costura": false no
# config.json volta ao jeito de antes. Os pedacos prontos ficam guardados alguns dias em episodio\_temp: mudou um cartao ou
# um corte, so o pedaco dele e refeito (videos_longos/retomar.py limpa depois).
#
# Live separada em varios episodios ("episodios" no edicao.json, videos_longos/episodios.py): cada episodio vira
# episodio\epK\ (mp4 + episodio.json + textos_episodio.txt), um de cada vez, cada um com o outro no fim e os
# temporarios proprios em episodio\_temp\epK\. Com um episodio so, tudo fica em episodio\ como sempre.
#
# Uso: editar_episodio.py <pasta do projeto>                -> episodio completo (ou todos, se a live foi dividida)
#      editar_episodio.py <pasta do projeto> --episodio K    -> so o episodio K (1 = o primeiro; "2,3" = varios)
#      editar_episodio.py <pasta do projeto> --previa [seg]  -> so os primeiros ~10 min + estimativa
#      editar_episodio.py <pasta do projeto> --emenda N      -> 5 s antes + 5 s depois do corte N
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from autoedit import banco_momentos
from nucleo import codificador, comum
from nucleo.comum import carregar_config, gravar_json, mover_para_antigos, nome_seguro, pausar_e_sair, rodar, tempo_txt
from nucleo.video import SEM_JANELA, achar_programa, dimensoes_video, nvenc_funciona, som_no_tempo
from videos_longos import costura, pausas, pecas_episodio, recapitulacao, retomar
from videos_longos import episodios as episodios_mod
from videos_longos import outro as outro_mod
from videos_longos.pedido_edicao import (
    autoedit_ativo,
    capitulos_editados,
    carregar_palavras,
    fps_fracao,
    info_video,
    ler_edicao,
    metadados_capitulos,
    montar_plano,
    restringir,
    textos_episodio,
)

CFG = carregar_config()
FADE_AUDIO = 0.015  # fade em cada emenda (tira o estalo)
PEDACO_MAX_S = 300.0  # trechos longos viram pedacos de ate 5 min (para continuar de onde parou se o app fechar)
TAXA_AUDIO = 48000
PREFIXO = ""  # live separada em varios episodios: "[2/4] Episódio 2" na frente do andamento (a tela Tarefa le o [k/n])


# ================================================================== codificador
def args_video(cod: str) -> list:
    crf = int(CFG.get("episodio_crf", 20))
    if cod == "qsv":
        return codificador.args_qsv(crf, CFG.get("episodio_preset", "veryfast"), CFG, "episodio")
    if cod == "nvenc":
        return [
            "-c:v",
            "h264_nvenc",
            "-preset",
            "p5",
            "-tune",
            "hq",
            "-rc",
            "vbr",
            "-cq",
            str(crf + 1),
            "-b:v",
            "0",
            "-profile:v",
            "high",
        ]
    return [
        "-c:v",
        "libx264",
        "-preset",
        str(CFG.get("episodio_preset", "veryfast")),
        "-crf",
        str(crf),
        "-profile:v",
        "high",
    ]


def testar_nvenc(ffmpeg) -> bool:
    return nvenc_funciona(ffmpeg, CFG, args_video("nvenc"), "1920x1080")


def escolher_codificador(ffmpeg) -> str:
    """Devolve "nvenc", "qsv" ou "x264", cada um so depois de funcionar de verdade em 1080p."""
    return codificador.escolher(ffmpeg, CFG, args_video, "1920x1080", "episodio", nvenc=lambda: testar_nvenc(ffmpeg))


# ================================================================== progresso
class Progresso:
    """Mostra quanto do episodio ja foi feito e quanto falta. Funciona com varios trechos rodando ao mesmo tempo:
    cada trecho avisa o seu andamento (parte(k)) e, quando termina, entra no 'feito' (terminou(k, segundos))."""

    def __init__(self, total: float, rotulo: str):
        self.total = max(0.001, total)
        self.feito = 0.0
        self.inicio = time.time()
        self.rotulo = rotulo
        self._ultimo = 0.0
        self._andamento = {}  # trecho -> segundos ja feitos dele (os que estao rodando agora)
        self._trava = threading.Lock()

    def mostrar(self, atual: float = 0.0, forcar=False):
        with self._trava:
            agora = time.time()
            if not forcar and agora - self._ultimo < 0.5:
                return
            self._ultimo = agora
            pronto = min(self.total, self.feito + atual + sum(self._andamento.values()))
            dec = agora - self.inicio
            vel = pronto / dec if dec > 0 else 0
            falta = (self.total - pronto) / vel if vel > 0 else 0
            rotulo, do_todo = self.rotulo, f"  |  total {pronto / self.total * 100:.1f}%"  # a % nao e so do pedaco [k/n]
            if PREFIXO:  # o [k/n] da linha passa a ser o do episodio; o dos pedacos vai entre parenteses
                rotulo = f"{PREFIXO} (pedaço {self.rotulo.strip('[] ')})" if self.rotulo.strip() else PREFIXO
                do_todo = ""  # com varios episodios, a % e deste episodio, e a tela faz a conta do todo
            print(
                f"\r {rotulo} {pronto / self.total * 100:5.1f}%  |  {tempo_txt(pronto)} de {tempo_txt(self.total)}"
                f"  |  {vel:4.1f}x  |  falta ~{tempo_txt(falta)}{do_todo}   ",
                end="",
                flush=True,
            )

    def parte(self, k: int):
        """O 'progresso' que o ffmpeg do trecho k usa (ele avisa quantos segundos do trecho ja fez)."""
        geral = self

        class _Trecho:
            def mostrar(self, atual: float = 0.0, forcar=False):
                with geral._trava:
                    geral._andamento[k] = atual
                geral.mostrar(forcar=forcar)

        return _Trecho()

    def terminou(self, k: int, segundos: float, rotulo: str | None = None):
        with self._trava:
            self._andamento.pop(k, None)
            self.feito += segundos
            if rotulo is not None:
                self.rotulo = rotulo
        self.mostrar(forcar=True)

    def velocidade(self) -> float:
        dec = time.time() - self.inicio
        return self.feito / dec if dec > 0 else 0


def partes_simultaneas() -> int:
    """Quantos trechos renderizar ao mesmo tempo ("episodio_partes_simultaneas" no config.json; padrao 2)."""
    try:
        return max(1, min(4, int(CFG.get("episodio_partes_simultaneas") or 2)))
    except (TypeError, ValueError):
        return 2


def rodar_ffmpeg(cmd, prog: Progresso | None, pasta: Path | None = None):
    """Roda o ffmpeg (dentro da pasta, se pedir) lendo o -progress para mostrar o tempo que falta."""
    p = subprocess.Popen(
        cmd + ["-progress", "pipe:1", "-nostats"],
        cwd=str(pasta) if pasta else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    for linha in p.stdout:
        if prog and linha.startswith("out_time_us="):
            try:
                prog.mostrar(int(linha.split("=")[1]) / 1e6)
            except ValueError:
                pass
    err = p.stderr.read()
    p.wait()
    if p.returncode != 0:
        print("\n" + err[-1500:])
    return p.returncode


# ================================================================== partes
def render_parte(ffmpeg, video, q_ini, n_quadros, fps, base: Path, cod, prog=None, fade_in=0.0, fade_out=0.0,
                 vel=1.0, fade_audio=None, continua_ini=False, continua_fim=False, som=None):  # fmt: skip
    """Recodifica um trecho com corte exato: base.mp4 (video) + base.wav (audio PCM com a mesma duracao).
    vel > 1 = trecho acelerado (Auto-Edit): a imagem e o som ficam 'vel' vezes mais rapidos, a voz sem esquilo.
    continua_ini / continua_fim: o pedaco emenda no anterior / no proximo sem corte (trecho longo dividido em
    pedacos para dar para continuar de onde parou): ali o som nao ganha fade, para a emenda nao aparecer.
    som = [entra, sai]: o maximo do fade do som em cada lado (pecas_episodio.proteger_palavras)."""
    ini = float(q_ini / fps)
    vel = float(vel or 1.0)
    n_saida = max(1, int(round(n_quadros / vel))) if vel != 1.0 else n_quadros
    dur = float(n_saida / fps)
    amostras = int(round(n_saida / fps * TAXA_AUDIO))
    fade_a = FADE_AUDIO if fade_audio is None else max(0.005, float(fade_audio))
    vf = [f"setpts=PTS/{vel:.4f}", f"fps={fps}"] if vel != 1.0 else []  # sem o fps a imagem atrasa 2 quadros
    if fade_in > 0:
        vf.append(f"fade=t=in:st=0:d={fade_in:.3f}")
    if fade_out > 0:
        vf.append(f"fade=t=out:st={max(0.0, dur - fade_out):.4f}:d={fade_out:.3f}")
    fi = max(fade_a, min(fade_in, som[0]) if som else fade_in)
    fo = max(fade_a, min(fade_out, som[1]) if som else fade_out)
    af = (
        som_no_tempo(TAXA_AUDIO)
        + (f",atempo={vel:.4f}" if vel != 1.0 else "")
        + f",aformat=sample_fmts=s16:channel_layouts=stereo,apad,atrim=end_sample={amostras}"
    )
    if not continua_ini:
        af += f",afade=t=in:st=0:d={fi:.3f}"
    if not continua_fim:
        af += f",afade=t=out:st={max(0.0, dur - fo):.4f}:d={fo:.3f}"
    escala = fps.numerator * (1000 if fps.denominator == 1 else 1)
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-ss",
        f"{ini:.6f}",
        "-t",
        f"{float(n_quadros / fps) + 1:.3f}",
        "-i",
        str(video),
        "-map",
        "0:v:0",
        "-frames:v",
        str(n_saida),
    ]
    if vf:
        cmd += ["-vf", ",".join(vf)]
    cmd += [
        *args_video(cod),
        "-pix_fmt",
        "yuv420p",
        "-fps_mode",
        "cfr",
        "-r",
        str(fps),
        "-video_track_timescale",
        str(escala),
        "-an",
        str(base.with_suffix(".mp4")),
        "-map",
        "0:a:0",
        "-vn",
        "-af",
        af,
        "-c:a",
        "pcm_s16le",
        str(base.with_suffix(".wav")),
    ]
    return rodar_ffmpeg(cmd, prog)


def render_ultima_com_outro(ffmpeg, video, q_ini, n_quadros, fps, base: Path, cod, outro, prog=None, fade_in=0.0,
                            continua=False, parado=0, som_ini=None):  # fmt: skip
    """O ultimo trecho do episodio ja com o outro no fim (xfade + acrossfade)."""
    arq, info = outro
    largura, altura = dimensoes_video(video)
    cmd, _, _ = outro_mod.comando_com_outro(ffmpeg, video, float(q_ini / fps), n_quadros, fps, arq, info, largura,
                                            altura, args_video(cod), base, TAXA_AUDIO, fade_in,
                                            float(CFG.get("outro_transicao", outro_mod.TRANSICAO)),
                                            continua, parado, som_ini)  # fmt: skip
    return rodar_ffmpeg(cmd, prog)


def render_costurado(ffmpeg, video, parte, fps, base: Path, cod, prog, cena: dict):
    """Um pedaco com algo da costura: som que atravessa a emenda, efeito, contador, cartao ou clipe do episodio anterior."""
    texto = pecas_episodio.legenda(parte, fps, cena)
    if texto:
        base.with_suffix(".ass").write_text(texto, encoding="utf-8")
    cmd = pecas_episodio.comando(ffmpeg, video, parte, fps, base, args_video(cod), cena)
    return rodar_ffmpeg(cmd, prog, base.parent)


def _parte(p) -> tuple:
    """(q, n, fade_in, fade_out, velocidade, continua_ini, continua_fim): as partes antigas tinham menos campos
    (sem velocidade = 1.0; sem os 'continua' = False, ou seja, cada parte e um trecho inteiro). O oitavo campo (o "extra" da
    costura) fica de fora: quem precisa dele usa _extra."""
    p = tuple(p)[:7]
    if len(p) == 4:
        p += (1.0,)
    if len(p) == 5:
        p += (False, False)
    return p


def _extra(p) -> dict:
    """O que a costura pos neste pedaco (videos_longos/pecas_episodio.py), ou {}."""
    return p[7] if len(p) > 7 else {}


def render_lista(ffmpeg, video, partes, fps, temp: Path, cod, prog: Progresso, outro=None, fade_audio=None,
                 retomar=False, cena=None, parado=0):  # fmt: skip
    """partes = [(q_ini, n_quadros, fade_in, fade_out[, velocidade])]. outro = (arquivo, info) ou None: entra no
    ultimo trecho. Renderiza ate partes_simultaneas() trechos ao mesmo tempo. retomar=True: os trechos ja prontos
    de uma vez anterior (o app fechou no meio) nao sao refeitos. Retorna a lista de bases (na ordem) ou None."""
    total = len(partes)
    bases = [temp / f"parte_{k:04d}" for k in range(1, total + 1)]
    arq_feitas = temp / "feitas.json"
    prontas = set(comum.ler_json(arq_feitas, []) or []) if retomar else set()
    prontas = _conferir_prontas(prontas, bases, partes, fps, outro)
    if prontas:
        print(f"Continuando de onde parou: {len(prontas)} de {total} trecho(s) já estavam prontos.")
    feitas = [len(prontas)]
    trava = threading.Lock()
    prog.rotulo = f"[{feitas[0]}/{total}]"
    for k in prontas:
        q, n, _, _, vel, _, _ = _parte(partes[k - 1])
        prog.feito += float(n / fps) / vel

    def render_um(k: int) -> int:
        q, n, fin, fout, vel, cont_ini, cont_fim = _parte(partes[k - 1])
        base, andamento, extra = bases[k - 1], prog.parte(k), _extra(partes[k - 1])
        som = extra.get("som")

        def render(codificador):
            if outro and k == total:
                mais = (parado, som[0]) if som else (parado,) if parado else ()
                return render_ultima_com_outro(ffmpeg, video, q, n, fps, base, codificador, outro, andamento, fin,
                                               cont_ini, *mais)  # fmt: skip
            if set(extra) - {"som"}:
                return render_costurado(ffmpeg, video, partes[k - 1], fps, base, codificador, andamento, cena)
            if vel == 1.0 and fade_audio is None and not cont_ini and not cont_fim and not som:  # inteiro e simples
                return render_parte(ffmpeg, video, q, n, fps, base, codificador, andamento, fin, fout)
            return render_parte(ffmpeg, video, q, n, fps, base, codificador, andamento, fin, fout, vel, fade_audio,
                                cont_ini, cont_fim, *([som] if som else []))  # fmt: skip

        r = render(cod)
        if r != 0 and cod != "x264":
            print(f"\n   [AVISO] a placa de vídeo falhou no trecho {k}; tentando no processador...")
            r = render("x264")
        if r == 0:
            if retomar:
                esperar_o_disco(base)
            with trava:
                feitas[0] += 1
                rotulo = f"[{feitas[0]}/{total}]" + (" + outro" if outro else "")
                if retomar:
                    prontas.add(k)
                    comum.gravar_json(arq_feitas, sorted(prontas))
            prog.terminou(k, float(n / fps) / vel, rotulo)
        return r

    juntas = min(partes_simultaneas(), max(1, total))
    falhou = None
    with ThreadPoolExecutor(max_workers=juntas) as linhas:
        futuros = {linhas.submit(render_um, k): k for k in range(1, total + 1) if k not in prontas}
        for futuro in as_completed(futuros):
            k = futuros[futuro]
            try:
                r = futuro.result()
            except Exception as e:  # erro inesperado num trecho: conta como falha
                print(f"\n[ERRO] o trecho {k} deu erro: {e}")
                r = 1
            if r != 0 and falhou is None:
                falhou = k
                for outro_futuro in futuros:  # os que ainda nao comecaram nem comecam
                    outro_futuro.cancel()
    if falhou is not None:
        print(f"\n[ERRO] o trecho {falhou} falhou.")
        return None
    print()
    return bases


def esperar_o_disco(base: Path):
    """So segue quando o .mp4 e o .wav do pedaco estao mesmo gravados: numa queda de energia, arquivo que so estava na memoria
    volta vazio ou zerado, e a marca de "pronto" fazia o video sair com a imagem parada no fim."""
    for ext in (".mp4", ".wav"):
        try:
            with open(base.with_suffix(ext), "r+b") as f:
                os.fsync(f.fileno())
        except OSError:
            pass


def _duracoes(arq: Path) -> dict:
    """{"video": segundos, "audio": segundos} do arquivo ({} se ele nem abre)."""
    r = subprocess.run([achar_programa("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,duration", "-of",
                        "csv=p=0", str(arq)], capture_output=True, text=True, creationflags=SEM_JANELA)  # fmt: skip
    out = {}
    for linha in (r.stdout or "").splitlines():
        tipo, _, dur = linha.partition(",")
        try:
            out[tipo] = float(dur)
        except ValueError:
            pass
    return out


def pedaco_inteiro(base: Path, segundos: float | None = None) -> bool:
    """O pedaco guardado de outra vez abre e tem o tamanho certo (imagem e som)? Senao, e refeito. segundos = None: nao se
    sabe o tamanho (o ultimo, com o outro); ai a imagem e o som tem que ter o mesmo."""
    mp4, wav = base.with_suffix(".mp4"), base.with_suffix(".wav")
    if not mp4.exists() or not wav.exists() or not _wav_inteiro(wav):
        return False
    imagem, som = _duracoes(mp4).get("video", 0.0), _duracoes(wav).get("audio", 0.0)
    certo = imagem if segundos is None else segundos
    return imagem > 0 and abs(imagem - certo) <= 0.1 and abs(som - certo) <= 0.1


def _wav_inteiro(wav: Path) -> bool:
    """O comeco do .wav diz quantos bytes ele tem. Cortado pela metade, ele ainda "tem" a duracao toda (o ffprobe acredita no
    comeco), mas faltam bytes."""
    with open(wav, "rb") as f:
        comeco = f.read(8)
    return comeco[:4] == b"RIFF" and wav.stat().st_size >= int.from_bytes(comeco[4:], "little") + 8


def _conferir_prontas(prontas: set, bases: list, partes: list, fps, outro) -> set:
    """As que ficaram prontas de uma vez anterior e estao mesmo inteiras no disco."""
    def boa(k: int) -> bool:
        _, n, _, _, vel, _, _ = _parte(partes[k - 1])
        return pedaco_inteiro(bases[k - 1], None if outro and k == len(partes) else float(int(round(n / vel)) / fps))

    lista = sorted(k for k in prontas if 1 <= k <= len(partes))
    with ThreadPoolExecutor(max_workers=4) as linhas:
        return {k for k, ok in zip(lista, linhas.map(boa, lista)) if ok}


def duracao_errada(arq: Path, segundos: float, folga: float = 0.75) -> str:
    """"" se a imagem e o som do video pronto tem a duracao planejada; senao, o que esta errado (para o aviso)."""
    achou = _duracoes(arq)
    for tipo, nome in (("video", "a imagem"), ("audio", "o som")):
        if abs(achou.get(tipo, 0.0) - segundos) > folga:
            return f"{nome} tem {tempo_txt(achou.get(tipo, 0.0))} e era para ter {tempo_txt(segundos)}"
    return ""


def _lista(bases, sufixo: str, arq: Path) -> Path:
    def linha(f: Path) -> str:
        return "file '" + f.as_posix().replace("'", "'\\''") + "'\n"  # aspas no nome da pasta

    arq.write_text("".join(linha(b.with_suffix(sufixo)) for b in bases), encoding="utf-8")
    return arq


def entrada_do_som(bases, temp: Path) -> list:
    """O som de todas as partes, em ordem, como UMA entrada do ffmpeg."""
    return ["-f", "concat", "-safe", "0", "-i", str(_lista(bases, ".wav", temp / "lista_audio.txt"))]


def som_no_volume_final(ffmpeg, bases, temp: Path, trilha: Path | None = None) -> Path | None:
    """"episodio_normalizar" (1.20.0): o som do episodio em -14 LUFS (o padrao do YouTube), com um ganho so, sem
    achatar. trilha = a musica da recapitulacao e da montagem (som cru do tamanho do video). Se algo der errado, None: o
    episodio sai com o som como estava (e avisa)."""
    from videos_longos import mixagem_longo as mix

    cfg = carregar_config()
    if not cfg.get("episodio_normalizar", True):
        return None
    print("Acertando o volume final (padrão do YouTube)...")
    destino = temp / "som_final.m4a"
    try:
        m = mix.finalizar(ffmpeg, entrada_do_som(bases, temp), trilha, destino, *mix.config_final(cfg))
    except (RuntimeError, OSError) as e:
        print(f"[AVISO] não consegui acertar o volume ({e}); o som vai como estava.")
        return None
    if aviso := mix.aviso_do_volume(m):
        print(f"[AVISO] {aviso}")
    return destino


def juntar(ffmpeg, bases, temp: Path, saida: Path, capitulos_txt: str | None = None, som: Path | None = None):
    """Junta as partes sem recodificar o video; o audio PCM vira AAC uma vez so. som = o audio ja pronto (.m4a)."""
    lv = _lista(bases, ".mp4", temp / "lista_video.txt")
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(lv),
        *(["-i", str(som)] if som else entrada_do_som(bases, temp)),
    ]
    if capitulos_txt:
        meta = temp / "capitulos.txt"
        meta.write_text(capitulos_txt, encoding="utf-8")
        cmd += ["-i", str(meta), "-map_metadata", "2", "-map_chapters", "2"]
    cmd += [
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        *(["-c:a", "copy"] if som else ["-c:a", "aac", "-b:a", "192k"]),
        "-movflags",
        "+faststart",
        str(saida),
    ]
    print("Juntando as partes (sem recodificar o vídeo)...", flush=True)
    entradas = [b.with_suffix(".mp4") for b in bases] + ([som] if som else [])
    return _com_andamento(cmd, saida, sum(a.stat().st_size for a in entradas if a.exists()))


def _com_andamento(cmd: list, saida: Path, esperado: int, a_cada: float = 1.0) -> int:
    """Roda o ffmpeg da juncao e mostra a % pelo tamanho do arquivo. Depois de escrever tudo ele passa o arquivo inteiro de
    novo (+faststart) e o tamanho para de crescer: sem este aviso, num HD antigo, parecia travado."""
    qual = f"{PREFIXO} " if PREFIXO else ""  # qual episodio, quando sao varios
    processo, antes, avisou = subprocess.Popen(cmd), -1, False
    try:
        while True:
            try:
                return processo.wait(a_cada)
            except subprocess.TimeoutExpired:
                pct = int(100 * saida.stat().st_size / esperado) if esperado and saida.exists() else 0
            if pct >= 99 and not avisou:
                avisou = True
                print(f" {qual}Última passada no arquivo pronto, num HD antigo demora  99%", flush=True)
            elif not avisou and pct > antes:
                antes = pct
                print(f" {qual}Juntando as partes  {pct}%", flush=True)
    except BaseException:
        processo.kill()
        processo.wait()
        raise


def abrir_player(arq: Path):
    if hasattr(os, "startfile"):
        try:
            os.startfile(str(arq))
        except OSError:
            pass


# ================================================================== modos
def partes_do_plano(plano, limite: float | None = None):
    """Lista de partes (q_ini, n, fade_in, fade_out) do episodio; com limite, corta nos primeiros 'limite' s.
    Cada emenda (onde saiu um trecho) ganha uma transicao curta: o trecho de antes some e o de depois aparece
    ("episodio_fade_emenda" no config.json, em segundos; 0 desliga). Sem gancho: comeca do comeco."""
    fps = plano["fps"]
    fade = max(0.0, float(CFG.get("episodio_fade_emenda", 0.2) or 0))
    partes = []
    trechos = plano["trechos"]
    secas = plano.get("secas") or set()  # emendas de pausa cortada: corte seco (fade so no audio, bem curto)
    velocidades = plano.get("velocidades") or {}
    for k, (q, n) in enumerate(trechos):
        curto = n / fps < fade * 4  # trecho muito curto: sem fade, para nao piscar
        fin = fade if k > 0 and not curto and k not in secas else 0.0
        fout = fade if k < len(trechos) - 1 and not curto and (k + 1) not in secas else 0.0
        partes.append([q, n, fin, fout, float(velocidades.get(k, 1.0))])
    if limite:
        resta = int(limite * fps)
        cortadas = []
        for p in partes:
            if resta <= 0:
                break
            usa = int(p[1] / p[4])  # quadros do episodio que este trecho ocupa
            if usa > resta:
                p = [p[0], int(resta * p[4]), p[2], 0.0, p[4]]
                usa = resta
            cortadas.append(p)
            resta -= usa
        partes = cortadas
    return dividir_em_pedacos([tuple(p) for p in partes], fps, pedaco_maximo())


def partes_do_episodio(ctx: dict, limite: float | None = None) -> list:
    """Os pedacos do episodio (ou so dos primeiros 'limite' s): os da costura (pecas_episodio.py), ou os de sempre."""
    plano = ctx["plano"]
    if not ctx.get("cena"):
        partes = partes_do_plano(plano, limite)
    else:
        fade = max(0.0, float(CFG.get("episodio_fade_emenda", 0.2) or 0))
        final = costura.FINAL_SEG if ctx.get("outro") and not limite else 0.0
        partes = pecas_episodio.partes(plano, fade, pedaco_maximo(), final)
        partes = pecas_episodio.limitar(partes, limite, plano["fps"]) if limite else partes
    return pecas_episodio.proteger_palavras(partes, plano["fps"], carregar_palavras(ctx["pasta"]))


def com_costura(ctx: dict, perguntar: bool = True) -> dict:
    """1.23.0: o ctx com o plano costurado (cartoes, som que atravessa a emenda, recapitulacao, efeitos). Se algo der errado, avisa
    e o episodio sai com as emendas simples de sempre. perguntar = pode pedir ao Claude a recapitulacao que faltar."""
    if ctx.get("outro"):
        ctx = {**ctx, "plano": costura.fim_normal(ctx["plano"])}
    recap, k = None, ctx.get("episodio")
    try:
        recap = recapitulacao.obter(ctx["pasta"], ctx["dados"], CFG, k, ctx["episodios"] if k else None,
                                    so_guardada=not perguntar, plano=ctx["plano"],
                                    palavras=carregar_palavras(ctx["pasta"]))  # fmt: skip
    except Exception as e:  # noqa: BLE001 - a lembranca do anterior nunca pode impedir o episodio de sair
        print(f"[AVISO] Não consegui montar a recapitulação ({type(e).__name__}: {e}). O episódio sai sem ela.")
    try:
        ctx = pecas_episodio.preparar(ctx, CFG, recap)
    except Exception as e:  # noqa: BLE001 - a costura nunca pode impedir o episodio de sair
        print(f"[AVISO] Não consegui costurar o episódio ({type(e).__name__}: {e}). Ele sai com as emendas simples.")
    for a in ctx["plano"].get("avisos") or []:
        print(f"[AVISO] {a}")
    return ctx


def _acertar_o_fim(ctx: dict, partes: list) -> int:
    """Quantos quadros o ultimo fica parado para a ultima palavra nao sumir embaixo do outro. Corrige ctx["dur_outro"]
    (quanto o outro acrescenta ao video) pelo tamanho de verdade do ultimo pedaco."""
    info, transicao = ctx["outro"][1], float(CFG.get("outro_transicao", outro_mod.TRANSICAO))
    n = partes[-1][1]
    parado = pecas_episodio.parados(ctx["plano"], carregar_palavras(ctx["pasta"]), n, info["duracao"], transicao)
    _, mais = outro_mod.juncao(n + parado, ctx["fps"], info["duracao"], transicao)
    ctx["dur_outro"] = float((parado + mais) / ctx["fps"])
    return parado


def pedaco_maximo() -> float:
    """Tamanho maximo de cada pedaco renderizado, em segundos ("episodio_pedaco_max_s" no config.json; 0 desliga)."""
    try:
        return max(0.0, float(CFG.get("episodio_pedaco_max_s", PEDACO_MAX_S)))
    except (TypeError, ValueError):
        return PEDACO_MAX_S


def dividir_em_pedacos(partes, fps, maximo: float) -> list:
    """Divide os trechos longos em pedacos de no maximo 'maximo' segundos. Cada pedaco pronto fica guardado no
    _temp: se o app fechar no meio, o episodio continua do ultimo pedaco pronto (antes, uma live sem cortes era um
    trecho so de horas e voltava do zero). Os pedacos de um mesmo trecho emendam sem fade (nem na imagem nem no
    som), entao nao da para ver a divisao. Trechos acelerados nao sao divididos (o atempo mudaria nas emendas)."""
    if not maximo:
        return list(partes)
    limite = max(1, int(maximo * fps))
    saida = []
    for p in partes:
        q, n, fin, fout, vel, cont_ini, cont_fim = _parte(p)
        if vel != 1.0 or n <= limite * 1.5:  # trecho curto (ou ate 1,5x o pedaco): fica inteiro
            saida.append((q, n, fin, fout, vel, cont_ini, cont_fim))
            continue
        k = -(-n // limite)  # quantos pedacos (arredonda para cima) e todos do mesmo tamanho
        tamanho = -(-n // k)
        inicio = 0
        while inicio < n:
            m = min(tamanho, n - inicio)
            primeiro, ultimo = inicio == 0, inicio + m >= n
            saida.append((q + inicio, m, fin if primeiro else 0.0, fout if ultimo else 0.0, vel,
                          cont_ini if primeiro else True, cont_fim if ultimo else True))  # fmt: skip
            inicio += m
    return saida


def limpar_temp(temp: Path):
    """Apaga uma subpasta de episodio\\_temp (cada modo tem a sua, pra um nao apagar o outro)."""
    if temp.exists() and temp.parent.name == "_temp":
        shutil.rmtree(temp, ignore_errors=True)


def limpar_tudo(temp_raiz: Path):
    """Fim do episodio: apaga o _temp inteiro (o que estiver aberto no player fica)."""
    if temp_raiz.exists() and temp_raiz.name == "_temp":
        shutil.rmtree(temp_raiz, ignore_errors=True)


def ler_argumentos(args):
    """Devolve (pasta, modo, valor). modo = 'episodio' (valor = [K, ...] dos episodios pedidos, ou None = todos),
    'previa' (valor = segundos) ou 'emenda' (valor = corte)."""
    if not args:
        print("Uso: editar_episodio <pasta do projeto> [--episodio K] [--previa [segundos]] [--emenda N]")
        pausar_e_sair(1)
    pasta = Path(args[0])
    if "--previa" in args:
        i = args.index("--previa")
        tem_valor = i + 1 < len(args) and args[i + 1].replace(".", "").isdigit()
        return pasta, "previa", float(args[i + 1]) if tem_valor else 600.0
    if "--emenda" in args:
        return pasta, "emenda", int(args[args.index("--emenda") + 1])
    if "--episodio" in args:
        i = args.index("--episodio")
        valor = args[i + 1] if i + 1 < len(args) else ""
        numeros = [int(x) for x in str(valor).replace(" ", "").split(",") if x.isdigit() and int(x) > 0]
        if not numeros:
            print(f"[ERRO] --episodio precisa do número do episódio (1 = o primeiro), não {valor!r}.")
            pausar_e_sair(1)
        return pasta, "episodio", numeros
    return pasta, "episodio", None


def conferir_se_cortou(plano: dict, dur: float, de_serie: bool = False):
    """Se quase nada sai (menos de 1% da live), avisa e pergunta antes de gastar horas renderizando a live inteira. Episodio de serie
    (de_serie) pode ser quase a live inteira: nao pergunta nada."""
    if dur <= 0 or plano["dur_final"] < dur * 0.99 or de_serie:
        return
    print("\n[AVISO] Quase nada vai ser cortado: o episódio vai sair praticamente do tamanho da live "
          f"({tempo_txt(plano['dur_final'])} de {tempo_txt(dur)}).")  # fmt: skip
    print("        Para o Studio sugerir os cortes: abra o editor e clique em \"✨ Analisar a live\" (ou use a "
          "\"Edição do Claude\"). Depois gere de novo.")  # fmt: skip
    try:
        resposta = input("Gerar assim mesmo? (s/N): ")
    except EOFError:  # sem ninguem para responder (rodando sozinho): segue como antes
        return
    if resposta.strip().lower() not in ("s", "sim", "y"):
        print("Cancelado: nada foi gerado.")
        comum.PAUSAR = False
        pausar_e_sair(0)


def analisar_antes(pasta: Path):
    """Episodio de serie (tem pedido) que nunca foi analisado: analisa agora. Nao deu: sai sem cortar pausa nenhuma, e o diario conta.
    Edicao que ja tem algo do dono ou do Claude nao e tocada."""
    from videos_longos import categorias
    from videos_longos.pedido_edicao import tem_edicao_do_claude

    if not categorias.pedido_do_episodio(pasta) or (pasta / "analise" / "analise.json").exists():
        return
    dados = comum.ler_json(pasta / "edicao.json", {}) or {}
    if dados.get("trechos") or tem_edicao_do_claude(dados):
        return
    from autoedit import analisar

    print("\nEsta live ainda não foi analisada. Analisando antes de gerar...")
    try:
        analisar.analisar_com_andamento(pasta)
    except (Exception, SystemExit) as e:  # noqa: BLE001
        from automatico import diario
        from nucleo import claude_local

        if claude_local.esperar_o_claude(e):
            raise  # no automatico, sem limite do Claude a fila espera e tenta de novo
        frase = f"Não consegui analisar a live antes de gerar ({e}). O episódio saiu inteiro, sem corte nenhum."
        print(f"[AVISO] {frase}")
        diario.anotar(frase, pasta.name, "problema")
        if not (pasta / "edicao.json").exists():
            gravar_json(pasta / "edicao.json", {"versao": 3, "remover": [], "capitulos": []})


def preparar(pasta: Path, modo: str) -> dict:
    """Le o projeto e o edicao.json, monta o plano do episodio e escolhe o codificador."""
    video, dur = info_video(pasta)
    if not video.exists():
        print(f"\n[ERRO] Não achei o vídeo original: {video}\nEle foi movido ou renomeado?")
        pausar_e_sair(1)
    dados, erros, avisos = ler_edicao(pasta, dur)
    if erros:
        print("\n[ERRO] O edicao.json tem problemas:\n- " + "\n- ".join(erros))
        pausar_e_sair(1)
    for a in avisos:
        print(f"[AVISO] {a}")

    ffmpeg = achar_programa("ffmpeg")
    fps = fps_fracao(video)
    acao = None
    if pausas.ligado(CFG, dados) and not autoedit_ativo(dados):  # os momentos de acao nunca saem nas pausas
        try:
            atividade = pausas.medir_atividade(ffmpeg, video, pasta)
            acao = pausas.momentos_de_acao(atividade, pausas.ajuste(CFG, "episodio_acao_sensibilidade"))
        except Exception as e:
            print(f"[AVISO] Não consegui medir o som do jogo ({e}); as pausas são cortadas só pela fala.")
    plano = montar_plano(dados, dur, fps, carregar_palavras(pasta), CFG, acao=acao)
    if plano["pausas"]["n"]:
        print(f"Pausas sem fala cortadas: {plano['pausas']['n']} ({tempo_txt(plano['pausas']['segundos'])} a menos)")
    if modo == "episodio":
        conferir_se_cortou(plano, dur, bool(dados.get("tem_pedido")))
    pasta_ep = pasta / "episodio"
    temp_raiz = pasta_ep / "_temp"
    cod = escolher_codificador(ffmpeg)
    outro, dur_outro = None, 0.0
    if modo == "episodio":
        arq, info, texto, _ = outro_mod.situacao(dados.get("incluir_outro", True) is not False)
        if arq and info:
            outro = (arq, info)
            d = min(float(CFG.get("outro_transicao", outro_mod.TRANSICAO)), plano["dur_final"] / 2, info["duracao"] / 2)
            dur_outro = info["duracao"] - d
        print(("[AVISO] " if not outro and dados.get("incluir_outro", True) is not False else "") + texto)
    nome_cod = codificador.nome(cod, CFG.get("episodio_preset", "veryfast"))
    lista = episodios_mod.da_edicao(dados, dur)
    return {
        "episodios": lista,
        "episodio": None,  # numero (1 = o primeiro) quando a live foi dividida; ver do_episodio()
        "pasta": pasta,
        "video": video,
        "dur": dur,
        "dados": dados,
        "ffmpeg": ffmpeg,
        "fps": fps,
        "plano": plano,
        "pasta_ep": pasta_ep,
        "temp_raiz": temp_raiz,
        "temp": temp_raiz / modo,
        "cod": cod,
        "nome_cod": nome_cod,
        "outro": outro,
        "dur_outro": dur_outro,
    }


def do_episodio(ctx: dict, k: int) -> dict:
    """O contexto do episodio k (1 = o primeiro) de uma live dividida: o plano so com o intervalo dele, os textos e
    capitulos dele, a pasta episodio\\epK e os temporarios episodio\\_temp\\epK. Os cortes sao os da live inteira."""
    lista = ctx["episodios"]
    ep = lista[k - 1]
    total = len(lista)
    plano = restringir(ctx["plano"], (ep["inicio"], ep["fim"]))
    if not plano["trechos"]:
        print(f"\n[ERRO] O episódio {k} ficou vazio: tudo entre {tempo_txt(ep['inicio'])} e {tempo_txt(ep['fim'])} da "
              "live foi cortado. Junte ele com o episódio do lado (ou mude a divisa) e gere de novo.")  # fmt: skip
        pausar_e_sair(1)
    dur_outro = ctx["dur_outro"]
    if ctx.get("outro"):  # a transicao do outro nunca passa da metade do episodio
        d = min(float(CFG.get("outro_transicao", outro_mod.TRANSICAO)), plano["dur_final"] / 2,
                ctx["outro"][1]["duracao"] / 2)  # fmt: skip
        dur_outro = ctx["outro"][1]["duracao"] - d
    return {**ctx, "plano": plano, "dados": episodios_mod.dados_do_episodio(ctx["dados"], lista, k - 1),
            "episodio": k, "dur_outro": dur_outro, "pasta_ep": episodios_mod.pasta_saida(ctx["pasta"], k, total),
            "temp": episodios_mod.pasta_temp(ctx["pasta"], k, total)}  # fmt: skip


def _do_corte(ctx: dict, corte: dict) -> dict:
    """O ctx do episodio onde o corte esta (live separada em varios); senao, o ctx como veio."""
    meio = (corte["ini_aj"] + corte["fim_aj"]) / 2
    for k, ep in enumerate(ctx["episodios"], 1):
        if len(ctx["episodios"]) > 1 and ep["inicio"] <= meio < ep["fim"]:
            return {**do_episodio(ctx, k), "outro": None}
    return ctx


def modo_emenda(ctx: dict, numero: int):
    """Clipe de ~10 s: 5 s antes do corte + 5 s depois, ja emendados (com o cartao e o som da costura). Abre no player."""
    video, dur, fps, temp = ctx["video"], ctx["dur"], ctx["fps"], ctx["temp"]
    cortes = ctx["plano"]["cortes"]
    if not 1 <= numero <= len(cortes):
        print(f"[ERRO] Corte {numero} não existe.")
        pausar_e_sair(1)
    c = cortes[numero - 1]
    q_a = int(round(c["ini_aj"] * fps)) if c["ini_aj"] > 0.05 else 0
    q_b = int(round(c["fim_aj"] * fps))
    n5 = int(5 * fps)
    total_q = int(round(dur * fps))
    partes = []
    if q_a > 0:
        partes.append((max(0, q_a - n5), q_a - max(0, q_a - n5), 0.0, 0.0))
    if q_b < total_q:
        partes.append((q_b, min(n5, total_q - q_b), 0.0, 0.0))
    print(
        f"Emenda do corte {numero}: sai {tempo_txt(c['ini_aj'], ms=True)} → {tempo_txt(c['fim_aj'], ms=True)}"
        f" ({c['dur']:.1f} s)  {c['motivo']}"
    )
    limpar_temp(temp)
    temp.mkdir(parents=True, exist_ok=True)
    costurado = com_costura(_do_corte(ctx, c), perguntar=False) if c["ativo"] else ctx
    um = pecas_episodio.so_a_emenda(costurado["plano"], (c["ini_aj"] + c["fim_aj"]) / 2) if costurado.get("cena") else None
    if um:
        partes = partes_do_episodio({**costurado, "plano": um, "outro": None})
    prog = Progresso(sum(p[1] for p in partes) / float(fps), "")
    bases = render_lista(ctx["ffmpeg"], video, partes, fps, temp, ctx["cod"], prog,
                         fade_audio=ctx["plano"].get("fade_audio") if um else None, cena=costurado.get("cena"))  # fmt: skip
    saida = temp / f"emenda_{numero:02d}_{datetime.now():%H%M%S}.mp4"
    if bases is None or juntar(ctx["ffmpeg"], bases, temp, saida) != 0:
        print("[ERRO] não consegui gerar a emenda.")
        pausar_e_sair(1)
    print(f"Pronto: {saida}")
    abrir_player(saida)
    comum.PAUSAR = False  # deu certo: fecha a janela sozinha


def _parte_do_outro(parte: tuple) -> tuple:
    """O ultimo pedaco, que termina no outro: sem fade para preto, em velocidade normal, e o som aparece no tempo que ja tinha
    (num trecho final curto, a primeira palavra pode estar colada no corte)."""
    q, n, fin, _, _, cont_ini, _ = _parte(parte)
    som = _extra(parte).get("som")
    return (q, n, fin, 0.0, 1.0, cont_ini, False, *([{"som": som}] if som else []))


def renderizar_partes(ctx: dict, limite: float | None):
    """Mostra o resumo e renderiza os trechos do episodio (ou so os primeiros 'limite' segundos).
    Retorna (bases, progresso)."""
    video, dur, fps, plano, temp = ctx["video"], ctx["dur"], ctx["fps"], ctx["plano"], ctx["temp"]
    partes = partes_do_episodio(ctx, limite)
    outro, parado = None if limite else ctx.get("outro"), 0
    if outro and partes:  # o ultimo trecho termina no outro (com a transicao), sem fade para preto
        partes[-1] = _parte_do_outro(partes[-1])
        parado = _acertar_o_fim(ctx, partes)
    total = sum(_parte(p)[1] / _parte(p)[4] for p in partes) / float(fps) + (ctx["dur_outro"] if outro else 0)
    print("=" * 64)
    print(f" Vídeo:      {video.name}  ({fps} fps)")
    print(f" Original:   {tempo_txt(dur)}  →  episódio: {tempo_txt(plano['dur_final'])}")
    ativos = sum(1 for c in plano["cortes"] if c["ativo"])
    print(f" Cortes:     {ativos} de {len(plano['cortes'])} marcados (sem gancho: começa do começo)")
    if plano.get("autoedit", {}).get("n"):
        print(f" Auto-Edit:  {plano['autoedit']['n']} corte(s), {tempo_txt(plano['autoedit']['segundos'])} a menos")
    if ctx.get("cena"):
        print(f" Costura:    {pecas_episodio.resumo(plano) or 'nada a ligar neste episódio'}")
    print(" Outro:      " + (f"{ctx['outro'][0].name} ({ctx['dur_outro']:.1f} s)" if outro else "não"))
    print(f" Codificando no: {ctx['nome_cod']}")
    if limite:
        print(f" PRÉVIA: só os primeiros {tempo_txt(total)} do episódio")
    print(f" Saída:      {ctx['pasta_ep']}")
    print("=" * 64 + "\n")

    # episodio inteiro: se o app fechou no meio com ESTE mesmo plano, continua de onde parou; com um plano
    # diferente (mudou um corte ou a divisa do episodio), os pedacos que nao mudaram sao aproveitados
    retomar = limite is None and _mesmo_plano(temp, partes, ctx, parado)
    if not retomar:
        aproveitados = _aproveitar_pedacos(temp, partes, ctx) if limite is None else set()
        if aproveitados:
            print(f"Aproveitando {len(aproveitados)} pedaço(s) que já estavam prontos e não mudaram.")
        else:
            limpar_temp(temp)
    temp.mkdir(parents=True, exist_ok=True)
    if limite is None:
        gravar_json(temp / "plano.json", _assinatura_plano(partes, ctx, parado))
    prog = Progresso(total, "")
    bases = render_lista(ctx["ffmpeg"], video, partes, fps, temp, ctx["cod"], prog, outro,
                         plano.get("fade_audio"), retomar=limite is None, cena=ctx.get("cena"), parado=parado)  # fmt: skip
    if bases is None:
        print("[ERRO] a renderização falhou. Os temporários ficaram em", temp)
        pausar_e_sair(1)
    return bases, prog


def _assinatura_plano(partes, ctx: dict, parado: int = 0) -> dict:
    """O que define o resultado de cada trecho: se nada mudou, os trechos prontos servem."""
    from autoedit.base import assinatura

    def uma(p) -> list:
        q, n, fin, fout, vel, ini, fim = _parte(p)
        extra = [json.loads(json.dumps(_extra(p)))] if _extra(p) else []  # igual ao que volta do arquivo
        return [int(q), int(n), round(fin, 3), round(fout, 3), round(vel, 3), bool(ini), bool(fim), *extra]

    outro = ""
    if ctx.get("outro"):  # trocou o arquivo por outro de mesmo nome (ou a transicao): o fim e refeito
        outro = [str(ctx["outro"][0]), assinatura(ctx["outro"][0]), pecas_episodio.transicao_do_outro(CFG)]
    out = {"partes": [uma(p) for p in partes],
           "video": assinatura(ctx["video"]), "codificador": ctx["cod"], "qualidade": [str(x) for x in args_video(ctx["cod"])],
           "fade_audio": ctx["plano"].get("fade_audio"), "outro": outro}  # fmt: skip
    if ctx.get("cena"):
        out["cena"] = json.loads(json.dumps(pecas_episodio.assinatura_da_cena(ctx["cena"])))
    return {**out, "parado": parado} if parado else out


def _mesmo_plano(temp: Path, partes, ctx: dict, parado: int = 0) -> bool:
    guardado = comum.ler_json(temp / "plano.json", None)
    if not isinstance(guardado, dict):
        return False
    guardado.pop("pronto", None)  # o episodio ja tinha saido: os pedacos continuam valendo
    return guardado == _assinatura_plano(partes, ctx, parado)


def _aproveitar_pedacos(temp: Path, partes, ctx: dict) -> set:
    """O plano mudou desde a ultima vez (o app fechou no meio e depois mudou um corte ou a divisa do episodio): os
    pedacos prontos que continuam IGUAIS (mesmo comeco, tamanho, transicoes, velocidade e costura; mesmo video, codificador
    e som) ganham o numero novo e nao sao refeitos. O ultimo pedaco com o outro nunca e aproveitado. Devolve os numeros
    (1 = o primeiro) dos pedacos aproveitados; o resto do temporario vai embora (feitas.json ja fica certo)."""
    antigo = comum.ler_json(temp / "plano.json", None)
    novo = _assinatura_plano(partes, ctx)
    if not isinstance(antigo, dict) or not antigo.get("partes"):
        return set()
    if any(antigo.get(c) != novo[c] for c in ("video", "codificador", "qualidade", "fade_audio")):
        return set()
    feitas = comum.ler_json(temp / "feitas.json", []) or []
    velhas = antigo["partes"]
    mesma_cena = antigo.get("cena") == novo.get("cena")

    def chave(p) -> str:
        return json.dumps(p, sort_keys=True)

    prontas = {}
    for k in feitas:
        k = int(k)
        if not 1 <= k <= len(velhas) or (antigo.get("outro") and k == len(velhas)):
            continue
        if len(velhas[k - 1]) > 7 and not mesma_cena:  # mudou a fonte, a cor ou o lado dos textos
            continue
        base = temp / f"parte_{k:04d}"
        if base.with_suffix(".mp4").exists() and base.with_suffix(".wav").exists():
            prontas[chave(velhas[k - 1])] = base
    ultimo_com_outro = len(novo["partes"]) if ctx.get("outro") else 0
    pares = []
    for k, p in enumerate(novo["partes"], 1):
        base = prontas.pop(chave(p), None)
        if base is not None and k != ultimo_com_outro:
            pares.append((base, k))
    if not pares:
        return set()
    guarda = temp.parent / f"{temp.name}_aproveitar"
    if guarda.exists():
        shutil.rmtree(guarda, ignore_errors=True)
    guarda.mkdir(parents=True)
    for base, k in pares:
        for ext in (".mp4", ".wav"):
            base.with_suffix(ext).replace(guarda / f"parte_{k:04d}{ext}")
    limpar_temp(temp)
    temp.mkdir(parents=True, exist_ok=True)
    for arq in guarda.iterdir():
        arq.replace(temp / arq.name)
    guarda.rmdir()
    feitas_novas = sorted(k for _, k in pares)
    gravar_json(temp / "feitas.json", feitas_novas)
    return set(feitas_novas)


def som_do_episodio(ctx: dict, bases, limite: float | None = None) -> Path | None:
    """O som final do episodio: a musica da recapitulacao e da montagem (se tiver) e o volume do YouTube."""
    if not carregar_config().get("episodio_normalizar", True):
        return None
    plano, temp, trilha = ctx["plano"], ctx["temp"], None
    if limite:  # a previa para no meio: so as musicas que cabem nela
        plano = {**plano, "musica": [x for x in plano.get("musica") or [] if x["fim"] <= limite]}
    try:
        trilha, avisos = pecas_episodio.trilha(ctx["ffmpeg"], plano, entrada_do_som(bases, temp),
                                               carregar_palavras(ctx["pasta"]), CFG, ctx["pasta"].name,
                                               temp / "trilha.pcm")  # fmt: skip
        for a in avisos:
            print(f"[AVISO] {a}")
    except Exception as e:  # noqa: BLE001 - sem a musica o episodio sai do mesmo jeito
        print(f"[AVISO] Não consegui pôr a música ({type(e).__name__}: {e}). O episódio sai sem ela.")
    som = som_no_volume_final(ctx["ffmpeg"], bases, temp, trilha)
    if trilha:
        Path(trilha).unlink(missing_ok=True)  # som cru: pesa
    return som


def episodio_da_previa(args: list) -> int | None:
    """O K de "--previa 600 --episodio K" (numa live separada em varios). None = o primeiro."""
    i = args.index("--episodio") + 1 if "--episodio" in args else len(args)
    return int(args[i]) if i < len(args) and args[i].isdigit() else None


def modo_previa(ctx: dict, limite: float, k: int | None = None):
    """Renderiza so o comeco do episodio (com a costura, a musica e o volume do episodio) e estima o tempo dele inteiro.
    Live separada em varios: a previa e do episodio k (sem k, do primeiro)."""
    if len(ctx["episodios"]) > 1:
        ctx = do_episodio(ctx, min(max(1, k or 1), len(ctx["episodios"])))
    ctx = com_costura(ctx)
    bases, prog = renderizar_partes(ctx, limite)
    vel = prog.velocidade()
    plano, temp = ctx["plano"], ctx["temp"]
    saida = temp / "previa_10min.mp4"
    if juntar(ctx["ffmpeg"], bases, temp, saida, som=som_do_episodio(ctx, bases, limite)) != 0:
        print("[ERRO] não consegui juntar a prévia.")
        pausar_e_sair(1)
    decorrido = time.time() - prog.inicio
    estimativa = plano["dur_final"] / vel if vel > 0 else 0
    print("\n" + "=" * 64)
    print(f" PRÉVIA PRONTA em {tempo_txt(decorrido)}  ({vel:.1f}x o tempo real)")
    print(f" Estimativa do episódio inteiro ({tempo_txt(plano['dur_final'])}): ~{tempo_txt(estimativa * 1.03)}")
    print(f" Arquivo: {saida}")
    print("=" * 64)
    abrir_player(saida)


def conversas_que_saem(ctx: dict):
    """1.23.0: antes de gastar horas, o que sai COM conversa, com o total (na tela nova, isso e a revisao do episodio)."""
    from videos_longos import revisao_episodio

    k = ctx.get("episodio")
    ep = ctx["episodios"][k - 1] if k else {"inicio": 0.0, "fim": ctx["dur"]}
    try:
        frases = revisao_episodio.conversas_na_geracao(
            ctx["pasta"], ctx["dados"], ctx["plano"], (float(ep["inicio"]), float(ep["fim"]))
        )
    except Exception as e:  # noqa: BLE001 - e so um aviso: nunca pode impedir o episodio de sair
        print(f"[AVISO] Não consegui listar as conversas que saem ({type(e).__name__}: {e}).")
        return
    if frases is not None:
        print("\n" + "\n".join(frases) if frases else "\nNenhuma conversa sai deste episódio.")


def modo_episodio(ctx: dict):
    """Renderiza o episodio inteiro, grava os capitulos no .mp4 e escreve o textos_episodio.txt."""
    global PREFIXO
    k = ctx.get("episodio")
    PREFIXO = f"[{k}/{len(ctx['episodios'])}] Episódio {k}" if k else ""
    if k:
        ep = ctx["episodios"][k - 1]
        print("\n" + "#" * 64)
        print(f" EPISÓDIO {k} DE {len(ctx['episodios'])}: {tempo_txt(ep['inicio'])} → {tempo_txt(ep['fim'])} da live"
              + (f"  ·  {ep['titulo']}" if ep.get("titulo") else ""))  # fmt: skip
        print("#" * 64)
    ctx = com_costura(ctx)
    conversas_que_saem(ctx)
    bases, prog = renderizar_partes(ctx, None)
    vel = prog.velocidade()
    pasta, dados, plano, pasta_ep, dur = ctx["pasta"], ctx["dados"], ctx["plano"], ctx["pasta_ep"], ctx["dur"]
    pasta_ep.mkdir(parents=True, exist_ok=True)

    dur_total = plano["dur_final"] + (ctx["dur_outro"] if ctx.get("outro") else 0.0)
    caps, avisos_caps = capitulos_editados(dados, plano, dur_total)
    titulo = str(dados.get("titulo") or "").strip()
    nome = (nome_seguro(titulo, 90) if titulo else f"{pasta.name} - episodio") + ".mp4"
    meta = metadados_capitulos(caps, dur_total, titulo) if caps else None
    temp_saida = pasta_ep / "_gerando_episodio.mp4"
    som = som_do_episodio(ctx, bases)
    if juntar(ctx["ffmpeg"], bases, ctx["temp"], temp_saida, meta, som=som) != 0 or not temp_saida.exists():
        print("[ERRO] não consegui juntar o episódio. Os temporários ficaram em", ctx["temp"])
        pausar_e_sair(1)
    if errado := duracao_errada(temp_saida, dur_total):
        (ctx["temp"] / "feitas.json").unlink(missing_ok=True)  # nao da para confiar nos pedacos: a proxima vez refaz
        temp_saida.unlink(missing_ok=True)
        print(f"[ERRO] o episódio saiu com o tamanho errado ({errado}). Clique em gerar de novo.")
        pausar_e_sair(1)
    destino = pasta_ep / nome
    if k:  # episodio de live dividida: o que foi gerado antes nesta pasta vai para antigos\ (nada e apagado)
        velhos = [a for a in pasta_ep.glob("*.mp4") if a != temp_saida]
        if velhos:
            mover_para_antigos(pasta_ep, velhos + [pasta_ep / "textos_episodio.txt", pasta_ep / "episodio.json"])
    temp_saida.replace(destino)
    (pasta_ep / "textos_episodio.txt").write_text(
        textos_episodio(dados, caps, avisos_caps, nome, dur_total, pasta.name), encoding="utf-8"
    )
    gravar_json(
        pasta_ep / "episodio.json",
        {
            "arquivo": nome,
            "gerado_em": datetime.now().isoformat(timespec="seconds"),
            "duracao": round(dur_total, 3),
            "outro": ctx["outro"][0].name if ctx.get("outro") else "",
            "duracao_original": round(dur, 3),
            "capitulos": [{"inicio": round(t, 3), "titulo": a, "titulo_en": b} for t, a, b in caps],
            "mapa": episodios_mod.mapa_do_video(plano),
            **_dados_do_intervalo(ctx),
        },
    )
    banco_momentos.guardar_projeto(pasta)  # em que episodio cada momento foi usado (nunca da erro)
    guardou = retomar.guardar_prontos(ctx["temp"], CFG)  # mudou um corte ou um cartao: so o pedaco dele e refeito
    if not guardou and k:  # os outros episodios podem estar pela metade: so o temporario deste sai
        limpar_temp(ctx["temp"])
        try:
            ctx["temp_raiz"].rmdir()  # so se ficou vazio
        except OSError:
            pass
    elif not guardou:
        limpar_tudo(ctx["temp_raiz"])
    decorrido = time.time() - prog.inicio
    print("\n" + "=" * 64)
    print(f" PRONTO em {tempo_txt(decorrido)}!  ({vel:.1f}x o tempo real)")
    print(f" Episódio:  {destino}")
    print(
        f" Duração:   {tempo_txt(dur_total)} (o original tinha {tempo_txt(dur)})"
        + (f", com o outro {ctx['outro'][0].name}" if ctx.get("outro") else "")
    )
    print(" Textos:    textos_episodio.txt (título, descrição, capítulos, inglês, miniatura)")
    if guardou:
        print(" Mudou alguma coisa na edição? Gere de novo: só o pedaço que mudou é refeito.")
    for a in avisos_caps:
        print(f" [AVISO] {a}")
    print("=" * 64)


def _dados_do_intervalo(ctx: dict) -> dict:
    """O que vai no episodio.json para saber depois de qual pedaco da live ele saiu (e se a divisao mudou)."""
    k = ctx.get("episodio")
    if not k:
        return {}
    ep = ctx["episodios"][k - 1]
    return {"episodio": k, "total_episodios": len(ctx["episodios"]), "id": ep["id"], "inicio": ep["inicio"],
            "fim": ep["fim"], "trechos": [[int(q), int(n)] for q, n in ctx["plano"]["trechos"]]}  # fmt: skip


def guardar_episodio_unico(pasta: Path):
    """A live foi separada em episodios: o episodio unico gerado antes (episodio\\*.mp4 + episodio.json) vai para
    episodio\\antigos\\ (nada e apagado). Senao o Publicar e o "Assistir" continuariam achando o video velho."""
    pasta_ep = Path(pasta) / "episodio"
    velhos = [a for a in pasta_ep.glob("*.mp4") if not a.name.startswith("_")]
    if velhos or (pasta_ep / "episodio.json").exists():
        destino = mover_para_antigos(pasta_ep, velhos + [pasta_ep / "episodio.json", pasta_ep / "textos_episodio.txt"])
        print(f"O episódio único gerado antes (da live inteira) foi para {destino}.")


def episodios_pedidos(ctx: dict, valor) -> list:
    """Numeros (1 = o primeiro) dos episodios a gerar; [] = a live nao foi dividida (episodio\\ como sempre)."""
    total = len(ctx["episodios"])
    if total <= 1:
        if valor and any(k != 1 for k in valor):
            print("[ERRO] Esta live não foi separada em episódios: só existe o episódio 1.")
            pausar_e_sair(1)
        return []
    if not valor:
        return list(range(1, total + 1))
    fora = [k for k in valor if k > total]
    if fora:
        print(f"[ERRO] Esta live tem {total} episódios; não existe o episódio {fora[0]}.")
        pausar_e_sair(1)
    return list(dict.fromkeys(valor))


def main():
    pasta, modo, valor = ler_argumentos(sys.argv[1:])
    if modo == "episodio":
        analisar_antes(pasta)
    ctx = preparar(pasta, modo)
    if modo == "emenda":
        modo_emenda(ctx, valor)
    elif modo == "previa":
        modo_previa(ctx, valor, episodio_da_previa(sys.argv[1:]))
    else:
        pedidos = episodios_pedidos(ctx, valor)
        if not pedidos:  # um episodio so: em episodio\\ como sempre (com os textos dele, se a lista tiver)
            modo_episodio({**ctx, "dados": episodios_mod.dados_do_episodio(ctx["dados"], ctx["episodios"], 0)})
            return
        guardar_episodio_unico(ctx["pasta"])
        if len(pedidos) > 1:
            print(f"Gerando {len(pedidos)} episódios, um de cada vez: " + ", ".join(map(str, pedidos)))
        for k in pedidos:
            modo_episodio(do_episodio(ctx, k))


if __name__ == "__main__":
    rodar(main)
