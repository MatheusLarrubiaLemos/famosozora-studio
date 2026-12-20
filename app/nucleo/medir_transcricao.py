# Mede a velocidade da transcricao NESTE computador: transcreve o comeco de um video (5 min por padrao) com cada
# combinacao de modelo e threads e mostra o tempo gasto e quantos minutos de audio ele transcreve por minuto.
# Usa as mesmas opcoes da transcricao de verdade (nucleo/transcrever.opcoes_do_whisper) e nao mexe em nenhum projeto.
# Os textos de cada rodada ficam em <dados do app>/medicoes/<data>/, para comparar a qualidade.
#
# Rodar (na pasta app\ ou ferramentas\):
#   python -m nucleo.medir_transcricao "C:\caminho\do\video.mp4"
#   python -m nucleo.medir_transcricao "video.mp4" --minutos 5 --modelos small,large-v3-turbo --threads 4,8
# --threads aceita numeros ou "fisicos" (um por nucleo, o automatico desde a 1.19.2) e "logicos" (o de ate a 1.19.1).
import argparse
import difflib
import os
import time
from datetime import datetime
from pathlib import Path

from nucleo.comum import DADOS_APP, carregar_config, gravar_json


def threads_pedidas(texto: str) -> list[int]:
    """'fisicos,logicos,6' -> [4, 8, 6] (sem repetir, na ordem pedida)."""
    from nucleo.whisper import nucleos_fisicos

    nomes = {"fisicos": nucleos_fisicos(), "logicos": max(1, os.cpu_count() or 1)}
    saida = []
    for parte in (p.strip().lower() for p in texto.split(",") if p.strip()):
        n = nomes.get(parte, int(parte) if parte.isdigit() and int(parte) > 0 else None)
        if n is None:
            raise SystemExit(f'"{parte}" não é um número de threads (use números, "fisicos" ou "logicos").')
        if n not in saida:
            saida.append(n)
    return saida


def parecido(a: str, b: str) -> float:
    """Quanto dois textos batem, palavra por palavra (1.0 = iguais)."""
    pa, pb = a.lower().split(), b.lower().split()
    if not pa and not pb:
        return 1.0
    return difflib.SequenceMatcher(None, pa, pb, autojunk=False).ratio()


def medir(audio, modelo_nome: str, threads: int, opcoes: dict) -> dict:
    from faster_whisper import WhisperModel

    from nucleo.whisper import _baixar_modelo

    t0 = time.time()
    modelo = WhisperModel(_baixar_modelo(modelo_nome), device="cpu", compute_type="int8", cpu_threads=threads)
    carregar = time.time() - t0
    t0 = time.time()
    segmentos, _ = modelo.transcribe(audio, **opcoes)
    texto = " ".join(s.text.strip() for s in segmentos)  # a transcricao so acontece aqui (o Whisper e "preguicoso")
    gasto = time.time() - t0
    minutos_audio = len(audio) / 16000 / 60
    return {"modelo": modelo_nome, "threads": threads, "carregar_s": round(carregar, 1), "transcrever_s": round(gasto, 1),
            "velocidade": round(minutos_audio / (gasto / 60), 2) if gasto else 0, "texto": texto}  # fmt: skip


def main():
    from nucleo.transcrever import opcoes_do_whisper
    from nucleo.video import extrair_audio
    from nucleo.whisper import nucleos_fisicos, placas_sem_suporte

    cfg = carregar_config()
    ap = argparse.ArgumentParser(description="Mede a velocidade da transcrição neste computador.")
    ap.add_argument("video")
    ap.add_argument("--minutos", type=float, default=5, help="quantos minutos do começo do vídeo (padrão 5)")
    ap.add_argument("--modelos", default=cfg["modelo_cpu"], help="ex.: small,large-v3-turbo")
    ap.add_argument("--threads", default="logicos,fisicos", help="ex.: logicos,fisicos ou 4,8")
    ap.add_argument("--saida", default="", help="pasta onde gravar (padrão: medicoes nos dados do app)")
    args = ap.parse_args()

    video = Path(args.video)
    if not video.is_file():
        raise SystemExit(f"Não achei o vídeo: {video}")
    modelos = [m.strip() for m in args.modelos.split(",") if m.strip()]
    threads = threads_pedidas(args.threads)
    print(f"Processador: {nucleos_fisicos()} núcleos físicos, {os.cpu_count()} threads (lógicos).")
    for placa in placas_sem_suporte():
        print(f"Placa de vídeo: {placa} (o Whisper não usa)")
    print(f"Extraindo os primeiros {args.minutos:g} min de áudio de {video.name}...", flush=True)
    audio = extrair_audio(video, 0, args.minutos * 60)
    print(f"Áudio pronto: {len(audio) / 16000 / 60:.1f} min.\n", flush=True)

    opcoes = opcoes_do_whisper(cfg)
    pasta = (Path(args.saida) if args.saida else DADOS_APP / "medicoes") / datetime.now().strftime("%Y-%m-%d %H-%M-%S")
    pasta.mkdir(parents=True, exist_ok=True)
    resultados = []
    for modelo in modelos:
        for n in threads:
            print(f"Medindo: modelo {modelo}, {n} threads (int8)...", flush=True)
            r = medir(audio, modelo, n, opcoes)
            (pasta / f"{modelo} - {n} threads.txt").write_text(r["texto"], encoding="utf-8")
            resultados.append(r)
            print(f"  -> {r['transcrever_s']:.0f} s ({r['velocidade']:.2f} min de áudio por minuto; "
                  f"carregar o modelo: {r['carregar_s']:.0f} s)\n", flush=True)  # fmt: skip

    base = resultados[0]
    print("=" * 73)
    print(f"{'Modelo':<16}{'Threads':>8}{'Tempo':>9}{'Velocidade':>12}{'Igual ao 1º':>14}{'9 h de live':>14}")
    for r in resultados:
        nove_horas = 9 * 60 / r["velocidade"] / 60 if r["velocidade"] else 0
        igual = parecido(base["texto"], r["texto"])
        r["texto_igual_ao_primeiro"] = round(igual, 3)
        print(f"{r['modelo']:<16}{r['threads']:>8}{r['transcrever_s']:>8.0f}s{r['velocidade']:>11.2f}x"
              f"{igual * 100:>13.0f}%{nove_horas:>12.1f} h")  # fmt: skip
    print("=" * 73)
    print("Velocidade = minutos de áudio transcritos por minuto (2,00x = 1 h de live em 30 min).")
    print("Igual ao 1º = quanto o texto bate com o da 1ª rodada (para ver se a qualidade mudou).")
    gravar_json(pasta / "resultado.json", {"video": video.name, "minutos": args.minutos, "nucleos_fisicos": nucleos_fisicos(),
                                           "threads_logicos": os.cpu_count(),
                                           "rodadas": [{k: v for k, v in r.items() if k != "texto"} for r in resultados]})  # fmt: skip
    print(f"Textos e resultado em: {pasta}")


if __name__ == "__main__":
    from nucleo.comum import rodar

    rodar(main)
