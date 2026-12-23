# Passo 3: gera os Shorts no estilo "trailer" a partir do cortes.json (escrito pelo Claude):
#   gancho no inicio  ->  trecho com legenda precisa  ->  final borrado com INSCREVA-SE
#   + musica de fundo que abaixa sozinha quando alguem fala.
# Enquanto o ffmpeg monta um Short, a legenda do proximo (Whisper e detector de vozes) ja vai sendo preparada
# ("shorts_preparar_enquanto_renderiza" no config.json; false = um de cada vez, como antes).
# O video original so e LIDO.
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from autoedit import banco_momentos
from nucleo import codificador
from nucleo.comum import (
    PASTA_SHORTS,
    config_compartilhada,
    escolher_pasta,
    ler_correcoes,
    ler_json,
    ler_tempo,
    pausar_e_sair,
    rodar,
    tempo_txt,
    trocar_arquivo,
)
from nucleo.video import achar_programa, dimensoes_video, duracao_video, fps_video, tem_audio
from shorts import audio_short, biblioteca, plano_visual
from shorts import duracao as tamanho
from shorts import edicao as edicao_short
from shorts.censura import aplicar as censurar
from shorts.censura import trechos_para_calar
from shorts.cortes import (
    MENSAGEM_ZERO,
    clima_do,
    descartado,
    escolhidos,
    esperando,
    ler_cortes,
    maximo_de_shorts,
    nota_do,
)
from shorts.falantes import Falantes, marcar_palavras
from shorts.legendas import Retranscritor, aviso_da_posicao, montar_ass, palavras_do_trecho, relativas
from shorts.montagem import escolher_codificador, julgar_comeco, juntar_som, montar_comando, quadros_do_comeco
from shorts.pessoas import quem_fala
from shorts.revisao import editada_do_trecho, salvar_original
from shorts.textos import salvar_publicacao
from videos_longos.mixagem_longo import aviso_do_volume

CFG = config_compartilhada()


# ================================================================== principal
def escolher_projeto():
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    candidatas = sorted(
        [p for p in PASTA_SHORTS.iterdir() if (p / "cortes.json").exists()],
        key=lambda p: (p / "cortes.json").stat().st_mtime,
        reverse=True,
    )
    if len(candidatas) == 1:
        return candidatas[0]
    if candidatas:
        print("Videos com cortes prontos:\n")
        for i, p in enumerate(candidatas, 1):
            print(f"  [{i}] {p.name}")
        r = input("\nNumero (ENTER = o mais recente): ").strip()
        return candidatas[int(r) - 1] if r.isdigit() and 1 <= int(r) <= len(candidatas) else candidatas[0]
    print("Nenhuma pasta com cortes.json encontrada. Escolha a pasta do video...")
    return escolher_pasta("Escolha a pasta do video (dentro de shorts)", PASTA_SHORTS)


def carregar_projeto(pasta: Path) -> dict:
    """Le tudo o que o projeto tem: video original, transcricao, cortes e correcoes."""
    if not pasta or not (pasta / "cortes.json").exists():
        print("\n[ERRO] Essa pasta nao tem cortes.json. Peca pro Claude escolher os cortes primeiro.")
        pausar_e_sair(1)
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    video = Path(projeto.get("video", ""))
    if not video.exists():
        print(f"\n[ERRO] Nao achei o video original: {video}\nEle foi movido ou renomeado?")
        pausar_e_sair(1)
    segmentos = (ler_json(pasta / "transcricao.json", {}) or {}).get("segmentos", [])
    dados = ler_cortes(pasta)  # None = arquivo com erro de formatacao; formato antigo e migrado sozinho
    if dados is None:
        print("\n[ERRO] O cortes.json esta com erro de formatacao. Peca pro Claude conferir.")
        pausar_e_sair(1)
    cortes = dados["cortes"] if isinstance(dados["cortes"], list) else []
    correcoes = {**ler_correcoes(), **(dados.get("correcoes") or {})}
    return {
        "pasta": pasta,
        "projeto": projeto,
        "video": video,
        "segmentos": segmentos,
        "cortes": cortes,
        "correcoes": correcoes,
    }


def preparar_ferramentas(proj: dict) -> dict:
    """Mede o video e liga o que a geracao usa: ffmpeg, retranscricao, falantes e codificador."""
    video, pasta = proj["video"], proj["pasta"]
    ffmpeg = achar_programa("ffmpeg")
    src_w, src_h = dimensoes_video(video)
    dur_video = duracao_video(video)
    if not tem_audio(video):
        print("\n[ERRO] Este vídeo não tem som, e Short sem som não prende ninguém. Confira a gravação no OBS.")
        pausar_e_sair(1)
    # a camera e o jogo marcados neste projeto valem mais que os do canal (cada processo cuida de um projeto so)
    CFG["camera_area"], CFG["gameplay_area"] = plano_visual.areas(pasta, CFG)
    if CFG["layout"] == "camera" and not CFG.get("camera_area"):
        print("[AVISO] layout 'camera' escolhido, mas a camera ainda nao foi marcada.")
        print("        Use 'Marcar camera' no Studio. Por enquanto os Shorts saem so com o jogo.\n")
    retrans = Retranscritor(pasta)
    falantes = Falantes(pasta, CFG)
    fps = fps_video(video)
    cod = escolher_codificador(ffmpeg)
    return {
        "ffmpeg": ffmpeg,
        "src_w": src_w,
        "src_h": src_h,
        "dur_video": dur_video,
        "retrans": retrans,
        "falantes": falantes,
        "fps": fps,
        "cod": cod,
    }


def medir_corte(c: dict, n: int, dur_video: float, pasta: Path | None = None, sinais: dict | None = None) -> dict:
    """Os tempos de um corte (e, com a pasta, como ele e montado): veja plano_visual.medir. sinais = decide a montagem de novo
    (Short gerado do zero). Da ValueError/KeyError se os tempos do corte forem invalidos."""
    return plano_visual.medir(c, n, dur_video, pasta, CFG, sinais)


def _depois_das_paradas(palavras: list, base: float, m: dict) -> list:
    """A imagem para (efeito de congelar) e o som para junto: a fala dali em diante vem mais tarde."""
    paradas = [(c - sum(min(b, c) - a for a, b in m["internos"] if a < c), d) for c, d in m["congela"]]
    out = []
    for w in palavras:
        i, f = w["i"] - base, w["f"] - base
        mais = sum(d for c, d in paradas if (i + f) / 2 > c)
        out.append({**w, "i": i + mais, "f": f + mais})
    return out


def legendas_do_corte(proj: dict, ferr: dict, c: dict, m: dict):
    """Palavras da legenda ja no tempo do Short. Retorna (blocos, instante em que comeca o final)."""
    video, segmentos, correcoes = proj["video"], proj["segmentos"], proj["correcoes"]
    retrans, falantes = ferr["retrans"], ferr["falantes"]
    ini, fim, abertura, D = m["ini"], m["fim"], m["abertura"], m["D"]
    dur = m["dur"] + sum(d for _, d in m.get("congela") or [])

    editada = editada_do_trecho(proj["pasta"], m["n"], ini, fim)  # so a deste trecho (cortes novos: nao vale)
    if editada:  # revisada a mao no editor de legendas: vale ela, sem refazer transcricao nem alinhamento
        print("   usando a legenda revisada a mao")
        palavras = [dict(w) for w in editada["palavras"]]
    else:
        palavras = palavras_do_trecho(segmentos, retrans, video, ini, fim, c.get("legenda", ""), correcoes)
        marcar_palavras(palavras, falantes.trechos(video, ini, fim))
        salvar_original(proj["pasta"], m["n"], m["nome"], ini, fim, palavras)
    palavras = censurar(palavras, bool(editada and editada.get("censurar_lista")))
    if m.get("plano") and CFG.get("shorts_destaque_grito", True):
        gritos = m["plano"]["gritos"]
        for w in palavras:
            w["grito"] = any(a - 0.1 <= (w["i"] + w["f"]) / 2 <= b + 0.1 for a, b in gritos)
    base, brutas = ini, palavras  # brutas = no tempo do original (a abertura usa)
    if m.get("internos"):  # pedacos cortados dentro do Short: a legenda acompanha (as palavras de la somem)
        from autoedit.trechos import MapaTempo

        mapa = MapaTempo([(ini + a, ini + b, "cortar", 1.0) for a, b in m["internos"]], ini)
        palavras = mapa.palavras(palavras)
        base = 0.0
    if m.get("congela"):
        palavras, base = _depois_das_paradas(palavras, base, m), 0.0
    blocos, off = [], 0.0
    if abertura:
        a_ini, a_dur = abertura
        if a_ini >= ini - 0.05 and a_ini + a_dur <= fim + 0.05:
            pa = [w for w in brutas if w["f"] > a_ini and w["i"] < a_ini + a_dur]
        else:
            pa = palavras_do_trecho(
                segmentos, retrans, video, a_ini, a_ini + a_dur, c.get("legenda_abertura", ""), correcoes
            )
            marcar_palavras(pa, falantes.trechos(video, a_ini, a_ini + a_dur), prefixo="a")
        # na transicao (D segundos) as duas cenas se misturam: cada legenda fica com metade
        blocos.append((0.0, relativas(pa, a_ini, a_dur - D / 2), a_dur - D / 2))
        off = a_dur - D / 2
        blocos.append((off, relativas(palavras, base + D / 2, dur - D / 2), dur - D / 2))
    else:
        blocos.append((off, relativas(palavras, base, dur), dur))
    t_final = off + (dur - D / 2 if abertura else dur) if m["final"] > 0 else None
    return blocos, t_final


def edicao_do_corte(proj: dict, c: dict, m: dict, refazer_sugestao: bool) -> dict:
    """Grava a sugestao do Short (musica do clima e efeitos do Claude) e devolve a edicao que vale:
    a sua (feita no editor), se for deste trecho; senao a sugestao.
    refazer_sugestao=False (render de um Short so): mantem a sugestao que ja existe."""
    pasta, n, plano = proj["pasta"], m["n"], m.get("plano_base")
    sug = edicao_short.ler_sugestao(pasta, n)
    da_montagem = audio_short.sons_da_montagem(m)
    conhecidos = {x.get("do_efeito") for x in (sug or {}).get("efeitos") or []}  # os sons de efeito que o dono ja tinha visto
    serve = (sug and edicao_short.mesmo_corte(sug, m["ini"], m["fim"]) and audio_short.mesma_linha_do_tempo(sug["corte"], m)
             and {x["do_efeito"] for x in sug["efeitos"] if x.get("do_efeito")} == {e["id"] for e, _ in da_montagem})  # fmt: skip
    if refazer_sugestao or not serve:
        pico = {"pico": audio_short.pico_da_fala(proj["video"], m["ini"], m["fim"])} if da_montagem else {}
        sug = audio_short.sugestao(c, m, proj["plano_musicas"].get(n, ""), pasta.name, **pico)
        edicao_short.salvar_sugestao(pasta, n, sug, plano)
    elif plano and plano != edicao_short.ler_plano(pasta, n):  # so a montagem mudou: os sons ficam
        edicao_short.salvar_sugestao(pasta, n, sug, plano)
    minha = edicao_short.ler_edicao(pasta, n)
    if not minha or not edicao_short.mesmo_corte(minha, m["ini"], m["fim"]):
        return sug
    agora = audio_short.no_tempo_de_agora(minha, m)
    # efeito ligado depois que o dono mexeu no audio: o som dele entra (o que o dono tirou da lista continua fora)
    tem = conhecidos | {x.get("do_efeito") for x in [*agora["efeitos"], *agora.get("fora_do_short", [])]}
    novos = [x for x in sug["efeitos"] if x.get("do_efeito") and x["do_efeito"] not in tem]
    if novos:
        agora = {**agora, "efeitos": sorted([*agora["efeitos"], *novos], key=lambda x: x["tempo"])}
    if agora != minha:
        edicao_short.salvar_edicao(pasta, n, agora)
    # efeito que o dono desligou na tela da montagem: o som dele sai junto (sem mexer no arquivo)
    ligados = {e["id"] for e in (m.get("plano") or {}).get("efeitos") or [] if e["ligado"]}
    return {**agora, "efeitos": [x for x in agora["efeitos"] if x.get("do_efeito") is None or x["do_efeito"] in ligados]}


def sugestao_sem_render(pasta: Path, n: int):
    """Sugestao do Short n montada do mesmo jeito que o render faz (para o editor, em Short gerado antes da 1.4.0 ou que ainda
    nao foi gerado). Grava o NN_sugestao.json e devolve a sugestao, ou None se o corte nao existe ou tem tempo invalido."""
    dados = ler_cortes(pasta, gravar_migracao=False) or {"cortes": []}
    cortes = dados["cortes"] if isinstance(dados["cortes"], list) else []
    if not 0 < n <= len(cortes) or not isinstance(cortes[n - 1], dict):
        return None
    try:
        duracao = float((ler_json(pasta / "projeto.json", {}) or {}).get("duracao") or 0)
        m = medir_corte(cortes[n - 1], n, duracao, pasta)
    except (KeyError, TypeError, ValueError):
        return None
    biblioteca.preparar_pastas()
    plano = biblioteca.planejar_musicas(
        cortes, [clima_do(c) if isinstance(c, dict) else "" for c in cortes], pasta.name, CFG.get("musica")
    )
    sug = audio_short.sugestao(cortes[n - 1], m, plano.get(n, ""), pasta.name)
    edicao_short.salvar_sugestao(pasta, n, sug, m["plano_base"])
    return sug


def renderizar_corte(proj: dict, ferr: dict, c: dict, m: dict, blocos, t_final, destino: Path, ed=None) -> bool:
    """Escreve a legenda .ass e roda o ffmpeg. Retorna True se o Short ficou pronto."""
    pasta, video = proj["pasta"], proj["video"]
    arq_ass = pasta / f"temp_legenda_{m['n']:02d}.ass"  # um por Short: da para gerar dois ao mesmo tempo
    ed, plano = ed or edicao_short.vazia(), m.get("plano")
    quadros, camera, efeitos, paradas = None, None, [], []
    if plano:
        camera, jogo = plano_visual.areas(pasta, CFG)
        quadros = plano_visual.enquadrar(m, ferr["src_w"], ferr["src_h"], CFG, camera, jogo)
        efeitos = plano_visual.efeitos_no_short(m, quadros, CFG)
        paradas = [(audio_short.tempo_no_short(m["ini"] + c, m), d) for c, d in m["congela"]]
        print(f"   montagem: {plano_visual.resumo(m)}")
    arq_ass.write_text(
        montar_ass(blocos, c.get("texto_gancho", ""), m["titulo"], m["total"], t_final,
                   quem=quem_fala(pasta, m["n"], m["ini"], m["fim"]), mostrar_nome=ed["mostrar_nome_falante"],
                   texto_tela=plano["texto_tela"] if plano and plano["texto_tela"]["ligado"] else None,
                   camera=plano_visual.camera_em_cima(m, quadros) if plano else None),
        encoding="utf-8",
    )  # fmt: skip
    audio = {**audio_short.para_mixagem(ed, m["total"]), "pausas": audio_short.pausas_da_musica(m)}
    for aviso in audio["avisos"]:
        print(f"   [AVISO] {aviso}")
    for k, fx in enumerate(audio["faixas"]):
        print(
            f"   musica: {fx['arquivo'].parent.name}/{fx['arquivo'].name}"
            + (f" (troca em {fx['inicio']:.1f}s)" if k else "")
        )
    if audio["efeitos"]:
        print(f"   efeitos sonoros: {len(audio['efeitos'])}")
    # censura no audio (desligada por padrao): "silencio" cala a palavra, "bip" poe um bip no lugar
    modo_audio = str(CFG.get("censura_audio", "nenhum")).lower()
    calar = trechos_para_calar(blocos) if modo_audio in ("silencio", "silêncio", "bip") else None
    temp_saida = destino.parent / f"_gerando_{m['n']:02d}.mp4"
    junto = temp_saida.with_name(f"_gerando_{m['n']:02d}_som.mp4")
    pasta_som = som = None
    if CFG.get("shorts_normalizar", True):  # (o Windows pode segurar o arquivo de som: isso nao pode derrubar o Short)
        pasta_som = tempfile.TemporaryDirectory(prefix="famosozora_som_", ignore_cleanup_errors=True)
        som = Path(pasta_som.name) / "som.wav"

    def rodar_ffmpeg(cod):
        cmd = montar_comando(
            ferr["ffmpeg"],
            video,
            ferr["src_w"],
            ferr["src_h"],
            m["ini"],
            m["dur"],
            m["abertura"],
            m["final"],
            None,
            m["total"],
            temp_saida,
            cod,
            ferr["fps"],
            internos=m.get("internos"),
            legenda=arq_ass.name,
            calar=calar,
            bip=(modo_audio == "bip"),
            audio=audio,
            velocidade=m.get("velocidade", 1.0),
            fusao=m["D"] if plano else None,
            fim_seco=tamanho.fade_seco(CFG) if plano and not m["final"] else 0.0,
            quadros=quadros,
            camera=camera,
            paradas=paradas,
            efeitos_da_imagem=efeitos,
            som=som,
        )
        return subprocess.run(cmd, cwd=str(pasta))

    avisos, medida = [], None
    try:
        r = rodar_ffmpeg(ferr["cod"])
        if r.returncode != 0 and ferr["cod"] != "x264":
            print("   [AVISO] a placa de video falhou nesse corte; tentando no processador...")
            r = rodar_ffmpeg("x264")
        deu_certo = r.returncode == 0 and temp_saida.exists()
        if deu_certo and som:
            medida = juntar_som(ferr["ffmpeg"], temp_saida, som, junto)
            deu_certo = medida is not None and junto.exists()
            if deu_certo:
                trocar_arquivo(junto, temp_saida)  # (o antivirus pode estar olhando o video que acabou de ser gravado)
                avisos += [x for x in [aviso_do_volume(medida) if medida else ""] if x]
    finally:
        arq_ass.unlink(missing_ok=True)
        if pasta_som:
            pasta_som.cleanup()
    if deu_certo:
        avisos = julgar_comeco(quadros_do_comeco(ferr["ffmpeg"], temp_saida)) + avisos
        for aviso in avisos:
            print(f"   [AVISO] {aviso}")
        trocar_arquivo(temp_saida, destino)
        volume = {"lufs": medida["i"], "pico": medida["tp"]} if medida and medida.get("i") is not None else {}
        final = "inscreva" if m["final"] > 0 else "seco"  # o que este arquivo tem de verdade, para comparar os numeros depois
        edicao_short.anotar_conferencia(pasta, m["n"], {"avisos": avisos, "final": final, "corte": edicao_short.trecho_usado(m), **volume})
        return True
    temp_saida.unlink(missing_ok=True)
    junto.unlink(missing_ok=True)
    print("   [ERRO] esse corte falhou.")
    return False


def por_que_fica_fora(corte: dict) -> str:
    """Por que este corte nao vira Short agora, para o registro."""
    if descartado(corte):
        return "fora: " + str(corte.get("descartado_motivo") or "voce excluiu")
    if esperando(corte):
        return "sugestao da serie, esperando a nota"
    return f"fora do maximo de Shorts (nota {nota_do(corte):g})"


def avisar_tamanho(m: dict):
    """Conta na tela quando o Short foi acelerado para caber, ou quando nem acelerando ele cabe."""
    maxima = tamanho.duracao_maxima(CFG)
    if m["velocidade"] > 1:
        print(f"   o Short teria {m['total']:.0f}s: acelerado {m['velocidade']:.2f}x para caber em {maxima:.0f}s")
    if m["total_final"] > maxima + 0.5:
        print(
            f"   [AVISO] mesmo acelerado, o Short fica com {m['total_final']:.0f}s (o maximo e {maxima:.0f}s). "
            "Encurte o corte no editor ou peca ao Claude um corte menor."
        )


def ler_so_este():
    """'--so N' na linha de comando: renderiza de novo apenas o Short N (usado pelo editor de legendas)."""
    if "--so" not in sys.argv:
        return None
    k = sys.argv.index("--so")
    numero = int(sys.argv[k + 1])
    del sys.argv[k : k + 2]
    return numero


def ler_do_zero() -> bool:
    """'--do-zero' junto do '--so N': a montagem do Short e decidida de novo (Short de uma versao antiga)."""
    if "--do-zero" not in sys.argv:
        return False
    sys.argv.remove("--do-zero")
    return True


def mudou_no_meio(pasta: Path, c: dict, n: int) -> bool:
    """O dono trocou este corte (ou os cortes foram escolhidos de novo) depois que a geracao comecou?"""
    agora = (ler_cortes(pasta, gravar_migracao=False) or {}).get("cortes")
    if not isinstance(agora, list):
        return False  # sem conseguir ler, vale o que foi lido no comeco
    novo = agora[n - 1] if n <= len(agora) and isinstance(agora[n - 1], dict) else {}
    campos = ("inicio", "fim", "titulo")
    return bool(descartado(novo)) or [novo.get(k) for k in campos] != [c.get(k) for k in campos]


def olhar_os_que_faltam(cortes: list, vale, video: Path, pasta: Path, saida: Path):
    """O corte que nao passou pela escolha com nota (pedido a mao, projeto antigo) nunca foi visto: o Claude olha a tela dele
    antes de montar. O que ja foi olhado nao gasta pedido. Qualquer problema: o Short sai como antes."""
    teto = int(CFG.get("shorts_olhar_maximo", 24) or 0)
    momentos = []
    for n, c in enumerate(cortes, 1):
        if n not in vale or (saida / plano_visual.nome_do_arquivo(c, n)).exists():
            continue
        try:
            a, b = ler_tempo(c["inicio"]), ler_tempo(c["fim"])
            pico = ler_tempo(c["virada"]) if c.get("virada") not in (None, "") else (a + b) / 2
        except (KeyError, TypeError, ValueError):
            continue
        momentos.append({"id": f"short_{a:.1f}_{b:.1f}", "inicio": a, "pico": pico, "fim": b, "titulo": str(c.get("titulo") or "")})
    if not teto or not momentos:
        return
    from autoedit import olhar_tela

    try:
        ja = olhar_tela.guardados(pasta)
        faltam = [m for m in momentos if m["id"] not in ja][:teto]
        if faltam:
            print(f" O Claude está olhando a tela de {len(faltam)} corte(s)...")
            aviso = olhar_tela.olhar(video, faltam, pasta, cfg=CFG)["aviso"]
            if aviso:
                print(f" [AVISO] {aviso}")
    except Exception as e:  # noqa: BLE001 (olhar ajuda, mas nunca impede o Short)
        print(f" [AVISO] Não consegui olhar a tela ({e}). Segui sem.")


def main():
    so_este, montar_de_novo = ler_so_este(), ler_do_zero()
    proj = carregar_projeto(escolher_projeto())
    pasta, video, cortes = proj["pasta"], proj["video"], proj["cortes"]
    saida = pasta / "prontos"
    saida.mkdir(exist_ok=True)
    if not cortes:
        print("=" * 60)
        print(f" {MENSAGEM_ZERO}")
        print(" O Claude nao achou nenhum corte chamativo ou engracado o bastante (cortes: []).")
        print("=" * 60)
        return
    maximo = maximo_de_shorts(CFG)
    vale = escolhidos(cortes, maximo)
    ferr = preparar_ferramentas(proj)
    biblioteca.preparar_pastas()
    proj["plano_musicas"] = biblioteca.planejar_musicas(
        cortes, [clima_do(c) if isinstance(c, dict) else "" for c in cortes], pasta.name, CFG.get("musica")
    )

    print("=" * 60)
    print(f" Video:  {video.name}")
    print(f" Cortes: {len(cortes)}   Layout: {CFG['layout']}")
    acima = sum(1 for n, c in enumerate(cortes, 1) if n not in vale and not descartado(c) and not esperando(c))
    if acima:
        print(f" Maximo de Shorts: {maximo}. Ficam de fora os {acima} de nota mais baixa.")
    print(" Codificando na: " + codificador.nome(ferr["cod"]))
    if aviso_da_posicao():
        print(f" [AVISO] {aviso_da_posicao()}")
    if so_este:
        print(f" Renderizando de novo SO o Short {so_este}")
    print(f" Saida:  {saida}")
    print("=" * 60 + "\n")

    if not so_este:
        olhar_os_que_faltam(cortes, vale, video, pasta, saida)
    sinais = plano_visual.sinais_do_projeto(pasta, proj["segmentos"], CFG)
    contagem = {"feitos": 0, "erros": 0}
    pulados = 0
    itens = []
    juntos = bool(CFG.get("shorts_preparar_enquanto_renderiza", True)) and not so_este
    anterior = None  # o render do Short anterior, rodando em segundo plano enquanto a legenda deste e preparada

    def esperar_anterior():
        """Espera o Short anterior ficar pronto (so um render por vez: o ffmpeg ja usa o PC quase todo)."""
        nonlocal anterior
        if anterior is not None:
            contagem["feitos" if anterior.result() else "erros"] += 1
            anterior = None

    with ThreadPoolExecutor(max_workers=1) as linha_do_render:
        for n, c in enumerate(cortes, 1):
            if n not in vale:
                print(f"[{n}/{len(cortes)}] {por_que_fica_fora(c)}: {c.get('titulo', '')}")
                continue
            if mudou_no_meio(pasta, c, n):
                print(f"[{n}/{len(cortes)}] mudou enquanto os Shorts eram gerados, pulando: {c.get('titulo', '')}")
                continue
            try:  # Short feito agora do zero: a montagem e decidida de novo; os outros ficam com a que tem
                do_zero = (
                    montar_de_novo if so_este else not (saida / plano_visual.nome_do_arquivo(c, n)).exists()
                )
                m = medir_corte(c, n, ferr["dur_video"], pasta, sinais if do_zero else None)
            except Exception:
                print(f"[{n}/{len(cortes)}] [ERRO] tempos invalidos: {c.get('inicio')} -> {c.get('fim')}")
                contagem["erros"] += 1
                continue
            if m["dur"] <= 0:  # (antes de entrar nos textos para postar: esse corte nao vira Short)
                print(f"[{n}/{len(cortes)}] [ERRO] tempos invalidos ({c['inicio']} -> {c['fim']})")
                contagem["erros"] += 1
                continue
            itens.append((n, m["nome"], c, m["total_final"]))
            destino = saida / m["nome"]
            if so_este and n != so_este:
                continue
            if destino.exists() and not so_este:
                print(f"[{n}/{len(cortes)}] ja existe, pulando: {m['nome']}")
                pulados += 1
                continue
            print(
                f"[{n}/{len(cortes)}] {tempo_txt(m['ini'])} -> {tempo_txt(m['fim'])} "
                f"({m['dur']:.0f}s{' + final' if m['final'] else ''})  "
                f"{m['titulo']}"
            )
            avisar_tamanho(m)
            blocos, t_final = legendas_do_corte(proj, ferr, c, m)  # (o Short anterior segue renderizando)
            ed = edicao_do_corte(proj, c, m, refazer_sugestao=not so_este or montar_de_novo)
            esperar_anterior()
            if juntos:
                anterior = linha_do_render.submit(renderizar_corte, proj, ferr, c, m, blocos, t_final, destino, ed)
            else:
                contagem["feitos" if renderizar_corte(proj, ferr, c, m, blocos, t_final, destino, ed) else "erros"] += 1
        esperar_anterior()
    feitos, erros = contagem["feitos"], contagem["erros"]

    itens = [i for i in itens if not mudou_no_meio(pasta, i[2], i[0])]  # o que saiu da lista nao vai para publicar
    salvar_publicacao(pasta, saida, itens, proj["projeto"])
    banco_momentos.guardar_projeto(pasta)  # em que Short cada momento foi usado (nunca da erro)

    print("\n" + "=" * 60)
    print(f" PRONTO! {feitos} criado(s), {pulados} ja existia(m), {erros} com erro.")
    print(f" Pasta: {saida}")
    print(" Textos pra postar: textos_para_postar.txt (ou botao 'Publicar' no Studio)")
    print("=" * 60)


if __name__ == "__main__":
    rodar(main)
