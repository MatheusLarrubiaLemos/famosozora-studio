# Passo 1: transcreve um video com o Whisper e salva tudo numa pasta dentro de "shorts".
# O video original so e LIDO. Live longa vai em blocos de ~30 min (transcrever_audio), para a % aparecer logo.
import sys
import time
from datetime import datetime
from pathlib import Path

from nucleo.comum import (
    PASTA_SHORTS,
    PASTA_VIDEOS,
    carregar_config,
    escolher_arquivos,
    gravar_json,
    ler_json,
    ler_vocabulario,
    nome_seguro,
    pausar_e_sair,
    rodar,
    tempo_txt,
    ultimo_video_juntado,
)
from nucleo.video import duracao_video, extrair_audio
from nucleo.whisper import carregar_whisper

CFG = carregar_config()
SEM_PERGUNTAS = "--sem-perguntas" in sys.argv  # usado pelo lote: nao pergunta nada no meio do caminho
if SEM_PERGUNTAS:
    sys.argv.remove("--sem-perguntas")
# "--analisar" (Transcrever da aba Videos longos): depois de transcrever, ja analisa a live (Auto-Edit), para o
# editor abrir com as sugestoes de corte prontas (antes abria vazio e era preciso clicar em "Analisar")
ANALISAR = "--analisar" in sys.argv
if ANALISAR:
    sys.argv.remove("--analisar")
# "--projeto NOME" (modo automatico): o nome do projeto, quando ja existe outro video com o mesmo nome do arquivo
PROJETO = ""
if "--projeto" in sys.argv[:-1]:
    _k = sys.argv.index("--projeto")
    PROJETO = nome_seguro(sys.argv[_k + 1])
    del sys.argv[_k : _k + 2]


def srt_tempo(seg: float) -> str:
    return tempo_txt(seg, ms=True).replace(".", ",")


def pasta_inicial() -> tuple:
    """Onde a janela de escolher abre: se o ultimo video juntado ainda nao foi transcrito, abre na pasta dele,
    com o nome ja escrito (basta clicar em Abrir). Senao, na pasta de videos."""
    juntado = ultimo_video_juntado()
    if juntado and not (PASTA_SHORTS / nome_seguro(juntado.stem) / "transcricao.json").exists():
        return juntado.parent, juntado.name
    return (PASTA_VIDEOS if PASTA_VIDEOS.exists() else PASTA_SHORTS), ""


def escolher_videos() -> list:
    """Os videos vem da linha de comando (um ou varios, ex.: arrastados para o Studio) ou de uma janela."""
    if len(sys.argv) > 1:
        videos = [Path(a) for a in sys.argv[1:]]
    else:
        print("Escolha o video (ou varios: Ctrl + clique) na janela que abriu...")
        pasta, arquivo = pasta_inicial()
        videos = escolher_arquivos(
            "Escolha o vídeo para transcrever (ou vários: Ctrl + clique, Shift + clique ou Ctrl + A)", pasta, arquivo
        )
    videos = [v for v in videos if v and v.exists()]
    if not videos:
        print("Nenhum video escolhido.")
        pausar_e_sair(0)
    return videos


def pasta_do_projeto(video: Path) -> Path:
    """Pasta do projeto (dentro de shorts). Pergunta antes de substituir uma transcricao que ja existe."""
    pasta = PASTA_SHORTS / (PROJETO or nome_seguro(video.stem))
    pasta.mkdir(parents=True, exist_ok=True)
    video_anterior = (ler_json(pasta / "projeto.json", {}) or {}).get("video")
    if video_anterior and Path(video_anterior) != video.resolve():
        print(f"\n[AVISO] Ja existe um projeto chamado '{pasta.name}', feito de OUTRO video:\n        {video_anterior}")
        print("        Se continuar, a transcricao dele sera substituida. Para manter os dois, renomeie este video.")
        if SEM_PERGUNTAS:
            print("[ERRO] Outro video ja usa esse nome de projeto. Renomeie o video e tente de novo.")
            pausar_e_sair(1)
        if input("Continuar mesmo assim? (s/N): ").strip().lower() != "s":
            return None
    if (pasta / "transcricao.json").exists() and SEM_PERGUNTAS:
        print("Transcrevendo de novo (pedido pelo lote).")
    elif (pasta / "transcricao.json").exists():
        r = input(f"\nEsse video ja foi transcrito em '{pasta.name}'. Transcrever de novo? (s/N): ").strip().lower()
        if r != "s":
            print("Ok, mantive a transcricao existente.")
            return None
    return pasta


_MODELO = {}


def modelo_whisper():
    """O Whisper carregado UMA vez so. Com varios videos, antes ele era carregado de novo a cada video
    (perdendo de segundos a minutos em cada um)."""
    if "modelo" not in _MODELO:
        _MODELO["modelo"], _ = carregar_whisper(CFG, [CFG["modelo_gpu"]])
    return _MODELO["modelo"]


BLOCO_S = 30 * 60  # live longa e transcrita em blocos de ~30 min (1.15.1)
MARGEM_S = 20  # o corte entre blocos cai no ponto mais quieto destes 20 s em volta (nao corta uma palavra)


def ponto_de_corte(audio, alvo: int, margem: int, quadro: int = 1600) -> int:
    """A amostra mais quieta entre alvo-margem e alvo+margem (quadros de 0,1 s): onde o bloco termina sem cortar
    uma fala no meio. 'audio' em 16 kHz; devolve a posicao em amostras."""
    import numpy as np

    de, ate = max(0, alvo - margem), min(len(audio), alvo + margem)
    n = (ate - de) // quadro
    if n < 2:
        return min(alvo, len(audio))
    trecho = np.asarray(audio[de : de + n * quadro], dtype=np.float32).reshape(n, quadro)
    energia = (trecho * trecho).mean(axis=1)
    return de + int(energia.argmin()) * quadro + quadro // 2


def opcoes_do_whisper(cfg: dict) -> dict:
    """As opcoes do Whisper na transcricao (o nucleo/medir_transcricao.py usa as mesmas, para medir de verdade)."""
    opcoes = dict(
        language=cfg["idioma"],
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        word_timestamps=True,
        beam_size=5,
        condition_on_previous_text=False,
    )
    vocab = ler_vocabulario()
    if vocab:
        opcoes["hotwords"] = ", ".join(vocab)
    return opcoes


def _segmentos(modelo, audio, pos: float, opcoes: dict):
    """As falas de um pedaco de som que comeca em 'pos' (s), uma a uma, com o tempo do video inteiro em cada palavra."""
    try:
        segmentos, _ = modelo.transcribe(audio, **opcoes)
    except TypeError:  # versao antiga sem 'hotwords'
        opcoes.pop("hotwords", None)
        segmentos, _ = modelo.transcribe(audio, **opcoes)
    for s in segmentos:
        palavras = [
            {"i": round(pos + w.start, 3), "f": round(pos + w.end, 3), "p": w.word.strip()}
            for w in (s.words or [])
            if w.word.strip()
        ]
        # nsp / lp (1.20.0): o quanto o Whisper acha que NAO tem voz e a confianca dele (filtro de alucinacao)
        yield {"inicio": round(pos + s.start, 3), "fim": round(pos + s.end, 3), "texto": s.text.strip(),
               "palavras": palavras, "nsp": round(float(getattr(s, "no_speech_prob", 0) or 0), 3),
               "lp": round(float(getattr(s, "avg_logprob", 0) or 0), 3)}  # fmt: skip


def transcrever_janelas(video: Path, janelas: list, cancelar=None, ao_andar=None):
    """So os pedacos [(inicio, fim)] do video (a triagem do ano: videos_longos/triagem.py). Entrega (inicio, fim, falas)
    de um pedaco por vez, com os tempos do video inteiro: quem chama guarda cada um assim que fica pronto e, se o PC
    desligar no meio, so falta o resto. Pedaco de mais de ~30 min (um video inteiro) sai em blocos, como a live longa. O
    Whisper e carregado uma vez so. cancelar() = True: para, e o pedaco que estava pela metade nao sai.
    ao_andar(segundos de som ja transcritos)."""
    opcoes, feito, bloco = opcoes_do_whisper(CFG), 0.0, BLOCO_S + MARGEM_S
    for inicio, fim in janelas:
        while fim - inicio > 1:
            if cancelar and cancelar():
                return
            audio, ate, falas = extrair_audio(video, inicio, min(bloco, fim - inicio)), fim, []
            if fim - inicio > bloco and len(audio) >= bloco * 16000 * 0.99:  # menos que isso: o som do video ja acabou
                audio = audio[: ponto_de_corte(audio, BLOCO_S * 16000, MARGEM_S * 16000)]
                ate = round(inicio + len(audio) / 16000, 3)
            for s in _segmentos(modelo_whisper(), audio, inicio, opcoes):
                if cancelar and cancelar():
                    return
                falas.append(s)
                if ao_andar:
                    ao_andar(feito + s["fim"] - inicio)
            feito += ate - inicio
            if ao_andar:
                ao_andar(feito)
            yield inicio, ate, falas
            inicio = ate


def transcrever_audio(video: Path, total: float) -> list:
    """Roda o Whisper e devolve os segmentos (com o tempo de cada palavra), mostrando o progresso.
    Desde a 1.15.1 vai em blocos de ~30 min: antes o audio inteiro ia de uma vez e, numa live juntada de 14 h, o
    Whisper passava muito tempo preparando tudo (sem nenhuma % na tela) e usava varios GB de memoria."""
    modelo = modelo_whisper()
    inicio = time.time()
    opcoes = opcoes_do_whisper(CFG)
    em_blocos = bool(total) and total > BLOCO_S + MARGEM_S
    if em_blocos:
        print(f"Live longa: vou transcrever em blocos de {BLOCO_S // 60} min (a % anda a cada frase).\n", flush=True)
    else:
        print("Extraindo o audio do video (pode levar 1-2 minutos)...")
    dados = []
    pos = 0.0  # onde comeca o bloco (s)
    while True:
        if em_blocos:
            audio = extrair_audio(video, pos, BLOCO_S + MARGEM_S)
            ultimo = pos + len(audio) / 16000 >= total - 1 or len(audio) < (BLOCO_S + MARGEM_S) * 16000 * 0.99
            if not ultimo:
                corte = ponto_de_corte(audio, BLOCO_S * 16000, MARGEM_S * 16000)
                audio = audio[:corte]
            pct = pos / total * 100
            print(f"[{tempo_txt(pos)} / {tempo_txt(total)}] {pct:5.1f}%  Transcrevendo o bloco que começa em "
                  f"{tempo_txt(pos)}...", flush=True)  # fmt: skip
        else:
            audio = extrair_audio(video)
            ultimo = True
            print(f"Audio pronto ({tempo_txt(len(audio) / 16000)}). Transcrevendo...\n")
        for s in _segmentos(modelo, audio, pos, opcoes):
            dados.append(s)
            fim_s = s["fim"]
            pct = (fim_s / total * 100) if total else 0
            decorrido = time.time() - inicio
            resta = (decorrido / fim_s * (total - fim_s)) if fim_s > 0 and total else 0
            print(
                f"[{tempo_txt(fim_s)} / {tempo_txt(total)}] {min(pct, 100):5.1f}%  (falta ~{tempo_txt(max(resta, 0))})"
                f"  {s['texto'][:70]}",
                flush=True,
            )
        if ultimo:
            return dados
        pos += len(audio) / 16000
        del audio


def gravar_arquivos(pasta: Path, video: Path, total: float, dados: list, janelas: list | None = None):
    """transcricao.json, legenda .srt do video completo, texto para o Claude e projeto.json.
    janelas = [[inicio, fim]] quando so alguns pedacos do video foram transcritos (transcrever_janelas): fica anotado no
    transcricao.json, e o texto para o Claude ganha "[...]" onde pula um pedaco."""
    from videos_longos.juntar import ler_partes, marca_de_episodio

    partes = ler_partes(video)
    gravar_json(pasta / "transcricao.json", {"segmentos": dados, **({"janelas": janelas} if janelas else {})})
    pulos = [a for a, _fim in (janelas or [])[1:]]

    with open(pasta / "legenda_video_completo.srt", "w", encoding="utf-8") as f:
        for n, s in enumerate(dados, 1):
            f.write(f"{n}\n{srt_tempo(s['inicio'])} --> {srt_tempo(s['fim'])}\n{s['texto']}\n\n")

    with open(pasta / "transcricao_para_claude.txt", "w", encoding="utf-8") as f:
        f.write(f"VIDEO: {video.name}\nDURACAO: {tempo_txt(total)}\n")
        f.write("Formato: [inicio-fim] fala\n\n")
        # 1.20.0: video feito pelo "Juntar partes" de episodios: marca onde cada episodio comeca
        marcas = list(partes)
        for s in dados:
            while marcas and float(marcas[0]["inicio"]) <= s["inicio"] + 0.01:
                f.write(marca_de_episodio(marcas.pop(0)) + "\n")
            if pulos and pulos[0] <= s["inicio"] + 0.01:
                f.write("[...]\n")
                pulos = [a for a in pulos if a > s["inicio"] + 0.01]
            f.write(f"[{tempo_txt(s['inicio'])}-{tempo_txt(s['fim'])}] {s['texto']}\n")

    projeto = ler_json(pasta / "projeto.json", {}) or {}
    projeto.update(
        {
            "video": str(video.resolve()),
            # o arquivo mudou depois disto? (videos_longos/preparar_fontes.trocou_o_video)
            "video_tamanho": video.stat().st_size if video.exists() else 0,
            "duracao": total,
            "transcrito_em": datetime.now().isoformat(timespec="seconds"),
            "idioma": CFG["idioma"],
        }
    )
    if partes:  # 1.20.0: onde cada episodio comeca e termina no video juntado
        projeto["partes"] = partes
    gravar_json(pasta / "projeto.json", projeto)


def main():
    videos = escolher_videos()
    com_erro = []
    for k, video in enumerate(videos, 1):
        if len(videos) > 1:
            print(f"\n##### Video {k} de {len(videos)} #####")
        try:
            pasta, adiantada = transcrever_video(video)
            if ANALISAR and pasta:
                analisar_depois(pasta, adiantada)
        except Exception as e:
            if len(videos) == 1:
                raise
            # com varios videos, um erro nao para os outros (antes parava tudo no primeiro problema)
            from nucleo.registro import registrar

            registrar(f"erro transcrevendo {video.name}", e)
            print(f"\n[ERRO] {video.name}: {e}\n       Sigo para o proximo video.")
            com_erro.append(video.name)
    if com_erro:
        print("\n" + "=" * 60)
        print(f" {len(videos) - len(com_erro)} de {len(videos)} videos transcritos. Com erro:")
        for nome in com_erro:
            print(f"  - {nome}")
        print("=" * 60)
        pausar_e_sair(1)


def adiantar_versao_leve(video: Path, pasta: Path, total: float):
    """1.19.3: com "--analisar", a versao leve do editor (a etapa mais pesada da analise) comeca JUNTO com a
    transcricao. Devolve a proxy.VersaoLeveAdiantada, ou None (sem placa, desligado no config ou deu erro)."""
    if not ANALISAR:
        return None
    try:
        from autoedit import proxy
        from autoedit.base import pasta_analise

        if not proxy.adiantar_durante_transcricao(CFG) or proxy.proxy_pronto(pasta_analise(pasta), video):
            return None
        print("A versão leve do editor (para a análise) começa agora, junto com a transcrição.\n", flush=True)
        return proxy.VersaoLeveAdiantada(video, pasta_analise(pasta), total)
    except Exception as e:  # nao atrapalha a transcricao: a analise faz a versao leve depois, como antes
        from nucleo.registro import registrar

        registrar("versao leve junto da transcricao", e)
        return None


def analisar_depois(pasta: Path, adiantada=None):
    """Analisa a live recem-transcrita (Auto-Edit) no mesmo processo: o andamento aparece na mesma tela.
    Se der erro, a transcricao continua valendo (da para analisar depois pelo editor).
    adiantada = a versao leve que ja comecou junto com a transcricao (a analise espera ela terminar)."""
    print("\n" + "=" * 60)
    print(" Agora o Studio analisa a live para sugerir os cortes (partes paradas, sem jogo, papo fora...).")
    print(" Quando terminar, abra o editor: as sugestões já vão estar lá.")
    print("=" * 60 + "\n", flush=True)
    try:
        from autoedit.analisar import analisar_com_andamento

        r = analisar_com_andamento(pasta, adiantada=adiantada)
        cortes = [s for s in r["sugestoes"] if s["acao"] == "cortar"]
        print(f"\nAnálise pronta: {len(cortes)} cortes sugeridos "
              f"({sum(s['fim'] - s['inicio'] for s in cortes) / 60:.0f} min a menos). Abra o editor para revisar.")  # fmt: skip
        for a in r["avisos"]:
            print(f"[AVISO] {a}")
        from nucleo import claude_local

        if gasto := claude_local.gasto_txt():
            print(gasto)
    except Exception as e:
        from nucleo.registro import registrar

        registrar(f"analise depois de transcrever: {pasta.name}", e)
        if adiantada is not None:
            adiantada.parar()
        print(f"\n[AVISO] A análise não terminou ({e}). A transcrição está salva. "
              "Para analisar depois: Vídeos longos > Analisar de novo.")


def transcrever_video(video: Path) -> tuple:
    """(pasta do projeto, versao leve adiantada ou None). Pasta None = nao transcreveu."""
    pasta = pasta_do_projeto(video)
    if pasta is None:
        return None, None
    total = duracao_video(video)
    print("=" * 60)
    print(f" Video:   {video.name}")
    print(f" Duracao: {tempo_txt(total)}")
    print(f" Saida:   {pasta}")
    print("=" * 60 + "\n")

    inicio = time.time()
    adiantada = adiantar_versao_leve(video, pasta, total)
    try:
        dados = transcrever_audio(video, total)
        gravar_arquivos(pasta, video, total, dados)
    except BaseException:
        if adiantada is not None:
            adiantada.parar()  # a transcricao parou: o ffmpeg da versao leve para junto
        raise

    print("\n" + "=" * 60)
    print(f" PRONTO em {tempo_txt(time.time() - inicio)}!")
    print(f" Pasta: {pasta}")
    print("  - legenda_video_completo.srt  (pode importar no CapCut)")
    print("  - transcricao_para_claude.txt (o Claude usa pra escolher os cortes)")
    if not ANALISAR:
        print("\n Proximo passo: no Studio, clique em 'Pedir cortes ao Claude'.")
    print("=" * 60)
    return pasta, adiantada


if __name__ == "__main__":
    rodar(main)
