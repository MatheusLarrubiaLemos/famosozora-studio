# AMOSTRA DE UM EFEITO: poucos segundos de um video do proprio dono com o efeito escolhido, para ele ver e ouvir antes de
# ligar, desligar ou mudar a forca (Configuracoes > Efeitos de video). Usa os mesmos filtros e o mesmo catalogo dos
# videos de verdade. Se o detector de sons ja escutou alguma live, pega um momento que combina com o efeito (um grito
# para "raiva", uma risada para "risada"); senao, um pedaco qualquer de um video.
# Uso: python -m nucleo.amostra_efeito raiva       Saida: <pasta de trabalho>\qualidade\efeitos\raiva.mp4 e raiva.json
import subprocess
import sys

from nucleo import comum, efeitos_video
from nucleo.video import SEM_JANELA, achar_programa, dimensoes_video, duracao_video, misturar

L, A, FPS = 1280, 720, 30
ANTES, DEPOIS = 2.0, 3.0  # segundos em volta do efeito


def pasta_das_amostras():
    return comum.PASTA_CANAL / "qualidade" / "efeitos"


def _projetos():
    """(pasta, video) dos projetos com o video no disco, os mexidos por ultimo primeiro."""
    arqs = sorted(comum.PASTA_SHORTS.glob("*/projeto.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for arq in arqs[:40]:
        video = str((comum.ler_json(arq, {}) or {}).get("video") or "")
        if video and comum.Path(video).is_file():
            yield arq.parent, comum.Path(video)


def achar_cena(efeito: dict) -> tuple:
    """(pasta do projeto ou None, video, segundo, combina?): o som mais forte, entre os que combinam com o efeito, do
    projeto mais recente que o detector ja escutou; sem nenhum, um pedaco do video mais recente."""
    from autoedit import eventos

    combina, primeiro = set(efeito.get("combina") or []), None
    for pasta, video in _projetos():
        primeiro = primeiro or (pasta, video)
        achados = eventos.guardados(pasta, video) if combina else None
        bons = [e for e in (achados or {}).get("eventos") or [] if e.get("tipo") in combina]
        if bons:
            return pasta, video, float(max(bons, key=lambda e: float(e.get("forca", 0)))["inicio"]), True
    if not primeiro:
        from nucleo.codificador import video_para_medir

        video = video_para_medir()
        if not video:
            raise RuntimeError("Não achei nenhum vídeo para mostrar o efeito. Transcreva uma live e tente de novo.")
        primeiro = (None, video)
    return (*primeiro, duracao_video(primeiro[1]) * 0.4, False)


def ajustes(efeito: dict) -> dict:
    """Os numeros do efeito que mudam a amostra (para saber se ela e de antes da ultima mudanca do dono)."""
    return {k: v for k, v in efeito.items() if k in efeitos_video.DA_TELA and k != "a_cada_min"}


def som_do_efeito(efeito: dict):
    """O arquivo de som deste efeito (o primeiro da pasta da categoria), ou None se ainda nao tem nenhum."""
    from shorts import biblioteca

    arquivos = list((biblioteca.listar("efeito").get(str(efeito.get("som") or "")) or {}).values())
    return arquivos[0] if arquivos else None


def montar(tipo: str, avisar=print) -> dict:
    from autoedit.base import areas_do_projeto

    cat = efeitos_video.catalogo()
    e = cat["efeitos"].get(tipo)
    if not e:
        raise RuntimeError("Esse efeito não existe.")
    avisar("[1/2] Procurando um momento que combine")
    pasta, video, momento, combina = achar_cena(e)
    total = duracao_video(video)
    momento = max(0.0, min(momento, max(0.0, total - DEPOIS)))
    inicio = max(0.0, momento - ANTES)
    quando, dura = momento - inicio, min(total - inicio, momento - inicio + max(DEPOIS, float(e.get("dura", 1)) + 1))
    camera = areas_do_projeto(pasta)[0] if pasta else None
    para = float(e.get("congela") or 0)
    fx = None if para else efeitos_video.montar(tipo, quando, cat, dura, camera)
    largura, altura = dimensoes_video(video)
    ajuste = f"scale={L}:{A}" if abs(largura / altura - L / A) < 0.02 else (
        f"scale={L}:{A}:force_original_aspect_ratio=decrease,pad={L}:{A}:-1:-1")  # fmt: skip
    grafo = f"[0:v]{ajuste},fps={FPS},setsar=1,format=yuv420p[e0];"
    grafo += (efeitos_video.congelar("e0", "v", quando, para, FPS) if para else
              efeitos_video.grafo("e0", "v", [fx], L, A, FPS) if fx else "[e0]null[v]")  # fmt: skip
    som = som_do_efeito(e)
    entradas = ["-ss", f"{inicio:.3f}", "-t", f"{dura:.3f}", "-i", str(video)]
    # sem faixa de som no video, o silencio faz o papel dela
    com_som = "Audio:" in subprocess.run([achar_programa("ffmpeg"), "-hide_banner", "-i", str(video)],
                                         capture_output=True, creationflags=SEM_JANELA
                                         ).stderr.decode("utf-8", "replace")  # fmt: skip
    voz = "[0:a]" if com_som else "[1:a]"
    if not com_som:
        entradas += ["-f", "lavfi", "-t", f"{dura:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    formato = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    grafo += f";{voz}{formato},apad,atrim=end={dura:.4f}[a0]"
    if para:  # a imagem para: a fala tambem, e so o som do efeito toca
        grafo += (f";[a0]asplit[a1][a2];[a1]atrim=end={quando:.4f},apad=pad_dur={para:.4f}[a3];"
                  f"[a2]atrim=start={quando:.4f},asetpts=PTS-STARTPTS[a4];[a3][a4]concat=n=2:v=0:a=1[a5]")  # fmt: skip
    else:
        grafo += ";[a0]anull[a5]"
    if som:
        entradas += ["-i", str(som)]
        k = entradas.count("-i") - 1
        grafo += (f";[{k}:a]{formato},volume={float(e.get('som_db', -10)):.1f}dB,adelay={round(quando * 1000)}:all=1[s];"
                  f"{misturar(['[a5]', '[s]'], round((dura + para) * 48000))},alimiter=limit=0.89:level=0[a]")  # fmt: skip
    else:
        grafo += ";[a5]anull[a]"
    destino = pasta_das_amostras() / f"{tipo}.mp4"
    destino.parent.mkdir(parents=True, exist_ok=True)
    novo = destino.with_suffix(".gravando.mp4")
    avisar(f"[2/2] Montando {dura + para:.0f} segundos com o efeito “{e.get('nome', tipo)}”")
    r = subprocess.run([achar_programa("ffmpeg"), "-y", "-v", "error", *entradas, "-filter_complex", grafo, "-map", "[v]",
                        "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
                        "-movflags", "+faststart", str(novo)], capture_output=True, creationflags=SEM_JANELA)  # fmt: skip
    if r.returncode:
        novo.unlink(missing_ok=True)
        raise RuntimeError("Não consegui montar a amostra: " + r.stderr.decode("utf-8", "replace")[-400:])
    novo.replace(destino)
    dados = {"tipo": tipo, "video": video.name, "segundo": round(momento, 1), "combina": combina,
             "som": f"{som.parent.name}/{som.name}" if som else "", "falta_som": bool(e.get("som")) and not som}  # fmt: skip
    dados["ajustes"] = ajustes(e)
    comum.gravar_json(destino.with_suffix(".json"), dados)
    return dados


def main():
    d = montar(sys.argv[1] if len(sys.argv) > 1 else "zoom")
    print(f"Pronto: {d['video']}, aos {comum.tempo_txt(d['segundo'])}.")
    if d["falta_som"]:
        print("Sem som: ainda não tem nenhum aprovado para este efeito.")


if __name__ == "__main__":
    comum.rodar(main)
