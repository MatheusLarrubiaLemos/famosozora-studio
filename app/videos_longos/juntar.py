# Juntar as partes de uma live num video so (1.13.0, no lugar da janela juntar_videos_gui.ps1).
# Mesmo jeito de juntar de antes:
#   - partes gravadas com as mesmas configuracoes (codec, tamanho, fps, audio): "modo rapido", o ffmpeg so emenda
#     (concat, -c copy), sem perder qualidade e em poucos minutos;
#   - configuracoes diferentes: RECODIFICA tudo no formato da parte 1 (demora).
# Os originais nunca sao tocados; o arquivo final nunca sobrescreve outro; se der erro ou for cancelado, so o
# arquivo NOVO (incompleto) e apagado. No fim anota o video criado em ultimo_video_juntado.txt (o "Transcrever"
# abre na pasta dele).
# Uso: python -m videos_longos.juntar <arquivo final.mp4> <parte 1> <parte 2> ... (a tela e interface/janela_juntar.py)
import subprocess
import sys
import tempfile
from pathlib import Path

from nucleo.comum import ARQ_ULTIMO_JUNTADO, rodar
from nucleo.video import SEM_JANELA, achar_programa


def ordem_natural(parte: Path):
    """Ordem das partes ao adicionar: pelo ULTIMO numero do nome ("... - 02", "#13", "parte 3"), e nao por ordem
    alfabetica (que punha "#13" antes de "- 01" so por causa da primeira letra). Sem numero: no fim, pelo nome."""
    import re

    numeros = re.findall(r"\d+", parte.stem)
    return (0, int(numeros[-1]), parte.name.lower()) if numeros else (1, 0, parte.name.lower())


def nome_sugerido(parte1: Path) -> str:
    """'Live de sábado - parte 1' / 'Live - 01' / 'Live #13' -> 'Live de sábado (completa)'."""
    import re

    sem_numero = re.sub(r"[\s\-_]*(?:(?:parte|part|pt)\s*|[-_#]\s*)\d+\s*$", "", parte1.stem, flags=re.IGNORECASE)
    base = sem_numero.strip(" -_") or parte1.stem
    return f"{base} (completa)"
def nome_das_partes(partes: list) -> str:
    """O nome do video final a partir do que TODAS as partes tem em comum (1.19.1).
    '01 - ESSE JOGO E BOM #1 - Crash Bandicoot' + '02 - QUE FASE #2 - Crash Bandicoot' -> 'Crash Bandicoot (completa)'.
    Sem um trecho comum que preste (menos de 4 letras), volta para o nome da 1a parte (nome_sugerido)."""
    import re

    nomes = [Path(p).stem for p in partes]
    if not nomes:
        return ""
    if len(nomes) == 1:
        return nome_sugerido(Path(partes[0]))
    menor = min(nomes, key=len)
    outros = [n.lower() for n in nomes if n is not menor]
    comum = ""
    for tam in range(len(menor), 3, -1):  # do maior trecho para o menor: o 1o que esta em todos ganha
        for ini in range(len(menor) - tam + 1):
            trecho = menor[ini:ini + tam]
            if all(trecho.lower() in o for o in outros):
                comum = trecho
                break
        if comum:
            break
    comum = re.sub(r"^[\s\-_#|:.()]*(?:\d+\s*[\-_.|:]+)?[\s\-_#|:.()]*", "", comum)  # sem o "- 01 -" / "#" das pontas
    comum = re.sub(r"[\s\-_#|:.(]*(?:(?:parte|part|pt)\s*)?\d*[\s\-_#|:.(]*$", "", comum, flags=re.IGNORECASE)
    if len(re.sub(r"[^\w]", "", comum)) < 4:
        return nome_sugerido(sorted((Path(p) for p in partes), key=ordem_natural)[0])
    return f"{comum.strip()} (completa)"


def info_video(arq: Path) -> dict:
    """{duracao, codec, largura, altura, fps, pix_fmt, tem_audio, assinatura} de uma parte (pelo ffprobe)."""
    ffprobe = achar_programa("ffprobe")

    def sonda(*args) -> dict:
        r = subprocess.run([ffprobe, "-v", "error", *args, "-of", "default=nw=1", str(arq)], capture_output=True,
                           text=True, creationflags=SEM_JANELA)  # fmt: skip
        return dict(linha.split("=", 1) for linha in r.stdout.splitlines() if "=" in linha)

    v = sonda("-select_streams", "v:0", "-show_entries", "stream=codec_name,width,height,r_frame_rate,pix_fmt")
    a = sonda("-select_streams", "a:0", "-show_entries", "stream=codec_name,sample_rate,channels")
    f = sonda("-show_entries", "format=duration")
    try:
        duracao = float(f.get("duration", 0))
    except ValueError:
        duracao = 0.0
    try:
        n, d = (v.get("r_frame_rate") or "30/1").split("/")
        fps = float(n) / float(d) if float(d) else 30.0
    except ValueError:
        fps = 30.0
    assinatura = "|".join([v.get("codec_name", ""), f"{v.get('width')}x{v.get('height')}", v.get("r_frame_rate", ""),
                           v.get("pix_fmt", ""), a.get("codec_name", ""), a.get("sample_rate", ""),
                           a.get("channels", "")])  # fmt: skip
    return {"duracao": duracao, "codec": v.get("codec_name", ""), "largura": int(v.get("width") or 0),
            "altura": int(v.get("height") or 0), "fps": fps, "tem_audio": bool(a.get("codec_name")),
            "assinatura": assinatura}  # fmt: skip


def nome_livre(pasta: Path, nome: str) -> Path:
    """<pasta>/<nome>.mp4 sem sobrescrever nada (nome_2.mp4, nome_3.mp4...) e sem letras que o Windows nao aceita."""
    nome = nome.strip()
    if nome.lower().endswith(".mp4"):
        nome = nome[:-4]
    nome = "".join("_" if c in '\\/:*?"<>|' else c for c in nome).strip() or "video_juntado"
    saida, n = pasta / f"{nome}.mp4", 2
    while saida.exists():
        saida, n = pasta / f"{nome}_{n}.mp4", n + 1
    return saida


def todas_iguais(infos: list) -> bool:
    return len({i["assinatura"] for i in infos}) == 1


def comando(partes: list, infos: list, saida: Path, lista_txt: Path) -> list:
    """Os argumentos do ffmpeg (sem o programa): modo rapido se todas iguais, senao recodifica no formato da 1."""
    comum = ["-hide_banner", "-nostdin", "-n", "-loglevel", "error", "-nostats", "-progress", "pipe:1"]
    if todas_iguais(infos):
        linhas = ["file '" + str(p).replace("'", "'\\''") + "'" for p in partes]
        lista_txt.write_text("\n".join(linhas) + "\n", encoding="utf-8")
        return [*comum, "-f", "concat", "-safe", "0", "-i", str(lista_txt), "-map", "0:v:0", "-map", "0:a?",
                "-c", "copy", str(saida)]  # fmt: skip
    ref = infos[0]
    w, h, fps = ref["largura"] or 1920, ref["altura"] or 1080, f"{ref['fps'] or 30:g}"
    entradas, filtro, juntar = [], "", ""
    for k, (p, i) in enumerate(zip(partes, infos)):
        entradas += ["-i", str(p)]
        filtro += (f"[{k}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,"
                   f"setsar=1,fps={fps},format=yuv420p[v{k}];")  # fmt: skip
        if i["tem_audio"]:
            filtro += f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo[a{k}];"
        else:
            filtro += f"anullsrc=r=48000:cl=stereo,atrim=duration={i['duracao']:.3f}[a{k}];"
        juntar += f"[v{k}][a{k}]"
    filtro += f"{juntar}concat=n={len(partes)}:v=1:a=1[v][a]"
    return [*comum, *entradas, "-filter_complex", filtro, "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(saida)]  # fmt: skip


def juntar(saida: Path, partes: list) -> Path:
    if len(partes) < 2:
        raise ValueError("Coloque pelo menos 2 vídeos para juntar.")
    for p in partes:
        if not p.exists():
            raise FileNotFoundError(f"Não achei a parte {p}")
    if saida.exists():
        raise FileExistsError(f"Já existe um arquivo com esse nome: {saida.name} (nada foi sobrescrito).")
    print(f"Medindo as {len(partes)} partes...", flush=True)
    infos = [info_video(p) for p in partes]
    total = sum(i["duracao"] for i in infos) or 1.0
    rapido = todas_iguais(infos)
    print("Modo rápido: as partes foram gravadas do mesmo jeito, só emenda (sem perder qualidade)." if rapido
          else "As partes foram gravadas com configurações diferentes: vai RECODIFICAR no formato da parte 1 "
               "(pode levar de 30 min a algumas horas).", flush=True)  # fmt: skip
    with tempfile.TemporaryDirectory(prefix="juntar_") as tmp:
        args = comando(partes, infos, saida, Path(tmp) / "lista.txt")
        proc = subprocess.Popen([achar_programa("ffmpeg"), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace", creationflags=SEM_JANELA)  # fmt: skip
        ok = False
        try:
            ultimo = -1
            for linha in proc.stdout:
                if linha.startswith(("out_time_us=", "out_time_ms=")):
                    try:
                        seg = int(linha.split("=", 1)[1]) / 1e6
                    except ValueError:
                        continue
                    pct = min(100.0, 100 * seg / total)
                    if int(pct) != ultimo:
                        ultimo = int(pct)
                        print(f"\r Juntando  {pct:.0f}%", end="", flush=True)
            proc.wait()
            ok = proc.returncode == 0
        finally:
            if proc.poll() is None:
                proc.kill()
            if not ok and saida.exists():  # apaga so o arquivo NOVO incompleto (os originais nunca sao tocados)
                saida.unlink(missing_ok=True)
        if not ok:
            erro = (proc.stderr.read() or "").strip().splitlines()[-6:]
            raise RuntimeError(f"O ffmpeg parou com erro (código {proc.returncode}). Os originais não foram "
                               "alterados.\n" + "\n".join(erro))  # fmt: skip
    print("\r Juntando  100%", flush=True)
    try:
        ARQ_ULTIMO_JUNTADO.parent.mkdir(parents=True, exist_ok=True)
        ARQ_ULTIMO_JUNTADO.write_text(str(saida), encoding="utf-8")
    except OSError:
        pass
    print(f"\nPronto! Vídeo criado: {saida}\nOs originais não foram tocados.", flush=True)
    return saida


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 3:
        raise SystemExit("Uso: python -m videos_longos.juntar <arquivo final.mp4> <parte 1> <parte 2> ...")
    juntar(Path(args[0]), [Path(a) for a in args[1:]])


if __name__ == "__main__":
    rodar(main)
