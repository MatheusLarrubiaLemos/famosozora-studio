# RENDER DOS MELHORES MOMENTOS DE SERIE (1.20.0, Fase 6): o roteiro (roteiro.json) vira o video.
# O video e uma lista de PECAS, cada uma renderizada sozinha (com cache: o que ja ficou pronto nao e refeito, e se o
# app fechar no meio ele continua de onde parou), e no fim tudo e juntado sem recodificar o video (concat):
#   - cartela: na troca de episodio, o 1o quadro do bloco desfocado + "EP 3 · titulo" (videos_longos/transicoes.py);
#   - trecho: um pedaco de um momento, com o selo "EP 3" no canto (dentro do momento, so a espera de verdade sai:
#     3 s ou mais sem fala e com o som baixo, a predefinicao "Melhores (TV)");
#   - emenda: o fim do momento A + o comeco do B numa peca so, com sobreposicao de verdade (L-cut: o som de A
#     continua 0,3 s por cima de B; whip/flash: xfade). Antes era so concat de pedacos.
# A ordem e a do roteiro (nada de reordenar por tempo). Cada episodio vem do seu proprio video.
#   - final: o fim do ultimo momento + o outro do canal, com xfade (uma vez so, no fim do video);
#   - fim: so na retrospectiva (roteiro com "agradecimento"): o ultimo quadro desfoca, o agradecimento aparece por uns
#     segundos e o outro entra por cima.
# Fontes de tamanho e FPS diferentes (lives de jogos e meses diferentes): o video sai no maior tamanho (ate 1080p) e
# no FPS que mais aparece, e a area da camera de cada uma e convertida para a tela final.
# O mesmo render faz o completo (ou as partes) e o Top 10 (videos_longos/kit_serie.py).
# Saida: <projeto da serie>\episodio\<titulo>.mp4 + melhores.json (videos, capitulos com os tempos de verdade).
#
# Uso: python -m videos_longos.render_melhores <pasta do projeto da serie> [--so completo|curta|top10] [--comparar]
#      --comparar = tambem a versao curta, para o dono escolher a duracao assistindo (duas_duracoes.py)
import hashlib
import json
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from fractions import Fraction
from pathlib import Path

from autoedit.base import assinatura
from nucleo import memes
from nucleo.comum import carregar_config, gravar_json, ler_json, mover_para_antigos, nome_seguro, rodar, tempo_txt
from nucleo.video import misturar, som_no_tempo
from videos_longos import imagem_melhores, transicoes, video_inteiro
from videos_longos.roteiro_melhores import ABERTURA, bloco_da_peca, bloco_de, efeitos_do_nivel, rotulo_de

VERSAO = 5  # muda quando o jeito de montar uma peca mudar (refaz todas)
TAXA = 48000
NO_TEMPO = som_no_tempo(TAXA)  # todo som que vem de um video passa por aqui antes de qualquer corte
FADE = 0.015  # fade de audio nas pontas de uma peca que nao emenda direto na proxima (tira o estalo)
QUADRO = ".pgmyuv"  # o quadro parado da cartela e do fim, sem trocar de cor (num .png, a cor de gravacao real mudava)
CAUDA_DO_FIM = 0.6  # o som do ultimo momento some em ate isso, por baixo do agradecimento (s)
LONGE = 0.05  # o que passa do fim de um momento para isto antes da proxima palavra (ou da zona proibida)
LCUT_MIN = 0.05  # som que atravessa a emenda menos que isso: corte seco
PASTA_VIDEO = "episodio"  # a mesma pasta dos outros videos longos (Excluir, espaco em disco, abrir a pasta)
ARQ_FINAL = "melhores.json"
SEM_JANELA = 0x08000000 if sys.platform == "win32" else 0


# --------------------------------------------------------------------------- o plano (sem ffmpeg)

def esperas(a: float, b: float, palavras: list, volume: list, passo: float, regras: dict) -> list:
    """As esperas de verdade dentro de [a, b): sem fala por 'silencio_min' s ou mais e com o som baixo
    ('volume_baixo'), longe 1 s das pontas. palavras em ordem (busca binaria)."""
    from bisect import bisect_left

    minimo, baixo = float(regras.get("silencio_min", 3.0)), float(regras.get("volume_baixo", 0.25))
    inicios = [i for i, _ in palavras]
    k = max(0, bisect_left(inicios, a) - 1)
    buracos, pos = [], a + 1.0
    while k < len(palavras) and palavras[k][0] < b - 1.0:
        i, f = palavras[k]
        if i - pos >= minimo:
            buracos.append((pos, i))
        pos = max(pos, f)
        k += 1
    if b - 1.0 - pos >= minimo:
        buracos.append((pos, b - 1.0))
    out = []
    for x, y in buracos:
        trecho = volume[int(x / passo) : int(y / passo)] if volume else []
        if trecho and sum(trecho) / len(trecho) < baixo:
            out.append((round(x + 0.3, 3), round(y - 0.3, 3)))  # deixa um respiro de cada lado
    return [(x, y) for x, y in out if y - x >= 1.0]


def _livre(b: float, fonte: dict, palavras: list, proximo: dict | None = None) -> float:
    """Quantos segundos da para passar do fim b de um momento sem entrar numa palavra, numa zona proibida, no outro do
    canal nem no comeco do momento que vem logo depois (a mesma cena tocaria duas vezes)."""
    from bisect import bisect_left

    k = bisect_left(palavras, (b, 0.0))
    ate = [palavras[k][0]] if k < len(palavras) else []
    ate += [float(z["inicio"]) for z in fonte.get("zonas") or [] if float(z["fim"]) > b]
    ate += [float(fonte[x]) for x in ("fim_util", "duracao") if fonte.get(x)]
    livre = max(0.0, min(ate) - LONGE - b) if ate else 1e9
    if proximo and float(proximo["inicio"]) >= b - 0.001:
        livre = min(livre, float(proximo["inicio"]) - b)
    return max(0.0, livre)


def planejar(roteiro: dict, fontes: dict, ident: dict, cfg: dict, sinais: dict | None = None,
             cartelas: dict | None = None, outro: dict | None = None, fps: Fraction | None = None) -> list:  # fmt: skip
    """As pecas do video, na ordem. fontes = {ep: {"video", "fim_util", "zonas"}}; sinais = {ep: {"palavras",
    "volume", "passo"}} (para as esperas; None = sem tirar espera). Cada peca: {"tipo": "cartela" | "trecho" |
    "emenda" | "final" | "fim", ...} com a duracao em segundos ("dur"). cartelas = {id: texto}: uma cartela em cada
    momento (Top 10). outro = {"video", "duracao", "tem_audio"}: entra no fim, com transicao. fps = o do video final:
    o trecho acaba num quadro inteiro e a emenda comeca exatamente ali (sem isso faltavam ou sobravam ate 16 ms de som
    em cada juncao: um estalo no meio da fala)."""
    from autoedit import predefinicoes

    por_id = {m["id"]: m for m in roteiro.get("candidatos") or []}
    ordem = [i for i in roteiro.get("ordem") or [] if i in por_id]
    blocos = {b.get("ep"): b for b in roteiro.get("blocos") or [] if isinstance(b, dict)}
    flash = {e.get("id") for e in roteiro.get("efeitos") or [] if isinstance(e, dict) and e.get("tipo") == "flash"}
    na_piada = {e.get("id") for e in roteiro.get("efeitos") or [] if isinstance(e, dict) and e.get("tipo") == "whip"}
    regras = predefinicoes.da("melhores")
    inteiro = not cartelas and video_inteiro.ligado(cfg, roteiro)  # um video so: nenhuma cartela, tudo emendado
    respiro = float(cfg.get("mm_respiro", 0.7) or 0)
    lentos = {e.get("id") for e in roteiro.get("efeitos") or [] if isinstance(e, dict) and e.get("tipo") == "lento"}
    lentos = lentos & set(roteiro.get("climax") or []) if imagem_melhores.ligados(cfg)["lento"] else set()
    J, cartela = float(ident["juncao"]), float(ident["cartela"]["duracao"])
    entre, lcut = ident["entre_momentos"], float(ident["lcut"])
    momentos = []

    def falas_de(ep) -> list:
        return ((sinais or {}).get(ep) or {}).get("palavras") or []

    for k, i in enumerate(ordem):
        m, fonte = por_id[i], fontes[por_id[i]["ep"]]
        a, b, sobra = float(m["inicio"]), float(m["fim"]), 0.0
        proximo = por_id[ordem[k + 1]] if k + 1 < len(ordem) else None
        vizinho = proximo if proximo and proximo["ep"] == m["ep"] else None
        if vizinho and a < float(vizinho["inicio"]) < b:  # os dois se cruzam: a cena nao toca duas vezes
            b = float(vizinho["inicio"])
        if proximo and not cartelas and (inteiro or bloco_de(proximo) == bloco_de(m)):
            # o respiro depois do momento e o som que passa por cima do proximo param antes da proxima palavra
            sobra = _livre(b, fonte, falas_de(m["ep"]), vizinho)
            pausa = video_inteiro.regras_de(m)["respiro"] if inteiro else respiro
            pausa = max(0.0, pausa - float(m.get("respiro") or 0))  # o corte melhor ja traz o respiro dele
            mais = min(pausa, max(0.0, sobra - lcut))
            b, sobra = b + mais, sobra - mais
        momentos.append({"id": i, "ep": m["ep"], "_bloco": bloco_de(m), "video": str(fonte["video"]), "a": a, "b": b,
                         "_sobra": sobra})  # fmt: skip
    pecas = []
    for k, m in enumerate(momentos):
        antes = momentos[k - 1] if k else None
        depois = momentos[k + 1] if k + 1 < len(momentos) else None
        novo_bloco = bool(cartelas) or antes is None or antes["_bloco"] != m["_bloco"]
        texto = _texto_da_cartela(por_id[m["id"]], blocos, cartelas) if novo_bloco and not inteiro else ""
        if texto:
            pecas.append({"tipo": "cartela", "ep": m["ep"], "_bloco": m["_bloco"], "video": m["video"], "t": m["a"],
                          "texto": texto, "id": m["id"], "dur": transicoes.segundos_da_cartela(texto, cartela)})  # fmt: skip
        cabeca = m.get("_cabeca", 0.0)
        cauda, emenda = 0.0, None
        if depois is None and roteiro.get("agradecimento"):
            emenda = _peca_do_fim(m, str(roteiro["agradecimento"]), outro, falas_de(m["ep"]), fontes[m["ep"]], cfg)
        elif depois is None and outro:
            emenda = _peca_final(m, outro, falas_de(m["ep"]), fontes[m["ep"]], cfg)
            cauda = m["b"] - emenda["a"]
        elif depois is not None and not cartelas and (inteiro or depois["_bloco"] == m["_bloco"]):
            trans = "flash" if depois["id"] in flash else "whip" if depois["id"] in na_piada else entre
            j = _em_quadros(min(J, (m["b"] - m["a"]) / 3, (depois["b"] - depois["a"]) / 3), fps)
            meio = float(ident["whip"] if trans == "whip" else ident["flash"]) / 2 if trans in ("whip", "flash") else 0
            meio = min(meio, max(0.05, m["_sobra"]))
            por_cima = min(lcut, m["_sobra"]) if trans == "lcut" else 0.0
            cauda, depois["_cabeca"] = j, j
            emenda = {"tipo": "emenda", "trans": trans, "id_a": m["id"], "id_b": depois["id"], "ep": m["ep"],
                      "video_a": m["video"], "a": round(m["b"] - j, 3), "video_b": depois["video"],
                      "b": round(depois["a"], 3), "j": j, "meio": round(meio, 3),
                      "lcut": round(por_cima, 3) if por_cima >= LCUT_MIN else 0.0, "dur": 2 * j,
                      "_bloco": m["_bloco"], **({"ep_b": depois["ep"]} if depois["ep"] != m["ep"] else {})}  # fmt: skip
        x, y = m["a"] + cabeca, m["b"] - cauda
        sinal = (sinais or {}).get(m["ep"])
        do_ritmo = {**regras, "silencio_min": video_inteiro.regras_de(por_id[m["id"]])["silencio_min"]} if inteiro else regras
        tirar = esperas(x, y, sinal["palavras"], sinal["volume"], sinal["passo"], do_ritmo) if sinal else []
        montagem = imagem_melhores.tentativas(por_id[m["id"]], x, y, falas_de(m["ep"]))
        lenta = None
        if m["id"] in lentos and sinal and not montagem:
            lenta = imagem_melhores.janela_lenta(float(por_id[m["id"]].get("pico", x)), x, y, sinal["palavras"])
        if lenta:
            tirar = [(p, q) for p, q in tirar if q <= lenta[0] or p >= lenta[1]]
        pedacos = []  # (inicio, fim, {campos a mais})
        for ini, fim, contador in montagem or [(x, y, None)]:
            pos = ini
            for ea, eb in tirar:
                if ini < ea and eb < fim:
                    pedacos.append((pos, ea, {}))
                    pos = eb
            pedacos.append((pos, fim, {"contador": contador} if contador else {}))
        if lenta:
            k = next(n for n, (p, q, _) in enumerate(pedacos) if p <= lenta[0] and lenta[1] <= q)
            p, q, _ = pedacos[k]
            pedacos[k : k + 1] = [(p, lenta[0], {}), (*lenta, {"vel": imagem_melhores.LENTO_VEL}), (lenta[1], q, {})]
        pedacos = [(p, q, mais) for p, q, mais in pedacos if q - p > 0.05]
        if fps and pedacos and emenda and emenda["tipo"] != "fim":
            p, q, mais = pedacos[-1]
            pedacos[-1] = (p, p + _em_quadros(q - p, fps), mais)
            emenda["a"] = round(pedacos[-1][1], 6)
        for n, (p, q, mais) in enumerate(pedacos):
            pecas.append({"tipo": "trecho", "ep": m["ep"], "_bloco": m["_bloco"], "id": m["id"], "video": m["video"],
                          "a": round(p, 6), "b": round(q, 6), "dur": round((q - p) / mais.get("vel", 1), 3),
                          "fade_in": not (n == 0 and cabeca),
                          "fade_out": not (n == len(pedacos) - 1 and emenda and emenda["tipo"] != "fim"),
                          "espera_antes": n > 0, **mais})  # fmt: skip
        if emenda:
            pecas.append(emenda)
    return pecas


def _texto_da_cartela(m: dict, blocos: dict, cartelas: dict | None) -> str:
    """O texto da cartela que vem antes do momento m. "" = sem cartela: a abertura da retrospectiva comeca direto na
    acao (se o dono escrever um texto para ela na revisao, a cartela aparece)."""
    bloco = blocos.get(bloco_de(m)) or {}
    texto = (cartelas or {}).get(m["id"]) or bloco.get("cartela")
    return texto or ("" if bloco.get("papel") == ABERTURA and not cartelas else rotulo_de(m))


def _peca_final(m: dict, outro: dict, palavras: list, fonte: dict, cfg: dict) -> dict:
    """O fim do ultimo momento com o outro do canal aparecendo por cima, so DEPOIS da ultima palavra dele (ate a 1.20.0
    ela sumia junto com a imagem). Se nao sobra imagem que possa aparecer, o ultimo quadro fica parado ("livre")."""
    from bisect import bisect_left

    j = min(float(cfg.get("outro_transicao", 0.6) or 0.1), (m["b"] - m["a"]) / 3, outro["duracao"] / 2)
    j, k = round(max(0.1, j), 3), bisect_left(palavras, (m["b"], 0.0))
    falou = max((f for _i, f in palavras[max(0, k - 4) : k]), default=0.0)
    a = round(min(m["b"], max(m["b"] - j, falou + LONGE)), 3)
    livre = min(j, m["b"] - a + _livre(m["b"], fonte, palavras))
    return {"tipo": "final", "ep": m["ep"], "_bloco": m["_bloco"], "id_a": m["id"], "video_a": m["video"], "j": j, "a": a,
            "livre": round(max(0.04, livre), 3), "outro": str(outro["video"]), "dur": round(outro["duracao"], 3),
            "tem_audio": bool(outro.get("tem_audio"))}  # fmt: skip


def _peca_do_fim(m: dict, texto: str, outro: dict | None, palavras: list, fonte: dict, cfg: dict) -> dict:
    """O agradecimento por cima do ultimo quadro do momento m e, no fim dele, o outro do canal."""
    from bisect import bisect_left

    cartao = min(6.0, max(1.5, float(cfg.get("mm_agradecimento_seg", 2.5) or 2.5)))
    k = bisect_left(palavras, (m["b"], 0.0))  # o som some antes da proxima palavra (nada de fala pela metade)
    ate = [palavras[k][0]] if k < len(palavras) else []
    ate += [float(fonte[x]) for x in ("fim_util", "duracao") if fonte.get(x)]
    sobra = min([*ate, m["b"] + CAUDA_DO_FIM]) - m["b"]
    dur_outro = float(outro["duracao"]) if outro else 0.0
    j = round(max(0.1, min(float(cfg.get("outro_transicao", 0.6) or 0.1), dur_outro / 2)), 3) if outro else 0.0
    return {"tipo": "fim", "ep": m["ep"], "_bloco": m["_bloco"], "id": m["id"], "video": m["video"],
            "t": round(max(m["a"], m["b"] - 0.05), 3), "b": round(m["b"], 3), "texto": texto, "cartao": cartao, "j": j,
            "cauda": round(min(CAUDA_DO_FIM, sobra), 2) if sobra >= 0.1 else 0.0,
            "outro": str(outro["video"]) if outro else "", "tem_audio": bool(outro and outro.get("tem_audio")),
            "dur": round(cartao + dur_outro, 3)}  # fmt: skip


def chave(peca: dict, extra: dict) -> str:
    texto = json.dumps({**{k: v for k, v in peca.items() if not k.startswith("_")}, **extra, "v": VERSAO},
                       sort_keys=True, ensure_ascii=False)  # fmt: skip
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()[:16]


def _arquivos_da_peca(p: dict) -> dict:
    """Tamanho e data dos videos que a peca usa: trocar um deles por outro com o mesmo nome (exportar de novo para tapar um
    e-mail que apareceu, por exemplo) refaz as pecas; ate a 1.20.0 o video final ficava com a imagem antiga."""
    out = {k: assinatura(p[k]) for k in ("video", "video_a", "video_b", "outro") if p.get(k)}
    return {**out, "meme": assinatura(p["meme"]["arquivo"])} if p.get("meme") else out


def quadros(dur: float, fps: Fraction) -> int:
    return max(1, int(round(Fraction(dur).limit_denominator(100000) * fps)))


def _em_quadros(dur: float, fps: Fraction | None) -> float:
    """A duracao arredondada para quadros inteiros (sem fps: so os milesimos)."""
    return float(quadros(dur, fps) / fps) if fps else round(dur, 3)


def tempos_das_pecas(pecas: list, fps: Fraction) -> list:
    """Onde cada peca comeca no video final (s), contando os quadros de verdade de cada uma."""
    out, t = [], Fraction(0)
    for p in pecas:
        out.append(float(t))
        t += Fraction(quadros(p["dur"], fps)) / fps
    out.append(float(t))
    return out


def capitulos_finais(pecas: list, inicios: list, roteiro: dict) -> list:
    """Um capitulo por cartela (ou por bloco, quando ele comeca sem cartela), nos tempos de verdade, o 1o em 0:00 e cada um
    com 10 s ou mais."""
    blocos = {b.get("ep"): b for b in roteiro.get("blocos") or [] if isinstance(b, dict)}
    out = []
    for k, (p, t) in enumerate(zip(pecas, inicios)):
        if p["tipo"] != "cartela" and k > 0 and bloco_da_peca(p) == bloco_da_peca(pecas[k - 1]):
            continue
        bloco = blocos.get(bloco_da_peca(p)) or {}
        t = 0.0 if not out else t
        if out and t - out[-1]["tempo"] < 10:
            continue
        titulo = bloco.get("capitulo") or p.get("texto") or bloco.get("nome") or bloco.get("cartela") or str(roteiro.get("titulo") or "Início")
        out.append({"tempo": round(t, 2), "tempo_txt": tempo_txt(t), "titulo": titulo,
                    "titulo_en": bloco.get("capitulo_en") or ""})  # fmt: skip
    return out


# --------------------------------------------------------------------------- ffmpeg

def _rodar(cmd: list, pasta: Path) -> int:
    """Roda o ffmpeg na pasta das pecas (a legenda .ass vai pelo nome, sem o caminho: no Windows o ':' do disco
    quebra o filtro subtitles)."""
    p = subprocess.run(cmd, cwd=str(pasta), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=SEM_JANELA)  # fmt: skip
    if p.returncode != 0:
        print("\n" + (p.stderr or "")[-1500:], flush=True)
    return p.returncode


def _escala(largura: int, altura: int, fps: Fraction, do_zero: bool = False) -> str:
    """do_zero: a imagem comeca no instante 0 mesmo que o 1o quadro venha um pouco depois (nas emendas, trazer esse quadro
    para o 0 deixava a imagem ate 33 ms na frente do som)."""
    return (f"scale={largura}:{altura}:force_original_aspect_ratio=decrease,pad={largura}:{altura}:(ow-iw)/2:"
            f"(oh-ih)/2,setsar=1,fps={fps}{':start_time=0' if do_zero else ''},format=yuv420p")  # fmt: skip


def _saida_video(cod_args: list, fps: Fraction, n: int, destino: Path) -> list:
    escala = fps.numerator * (1000 if fps.denominator == 1 else 1)
    return ["-frames:v", str(n), *cod_args, "-pix_fmt", "yuv420p", "-fps_mode", "cfr", "-r", str(fps),
            "-video_track_timescale", str(escala), "-an", str(destino)]  # fmt: skip


def _audio_final(amostras: int, fade_in: bool, fade_out: bool) -> str:
    dur = amostras / TAXA
    af = f"{NO_TEMPO},aformat=sample_fmts=flt:channel_layouts=stereo,apad,atrim=end_sample={amostras}"
    if fade_in:
        af += f",afade=t=in:st=0:d={FADE}"
    if fade_out:
        af += f",afade=t=out:st={max(0.0, dur - FADE):.4f}:d={FADE}"
    return af


def _ganho(db) -> str:
    return f"volume={float(db):.1f}dB," if db else ""


def comando(peca: dict, ffmpeg: str, base: Path, ctx: dict) -> list:
    """O comando do ffmpeg que gera base.mp4 (video) + base.wav (PCM) desta peca. ctx: largura, altura, fps,
    cod_args, som (efeito de transicao: (arquivo, ganho_db) ou None), selo_lado."""
    L, A, fps = ctx["largura"], ctx["altura"], ctx["fps"]
    n = quadros(peca["dur"], fps)
    amostras = int(round(n / fps * TAXA))
    topo = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y"]
    mp4, wav = base.with_suffix(".mp4"), base.with_suffix(".wav")
    if peca["tipo"] == "trecho":
        legendas = f"subtitles=selo_ep{int(peca['ep']):03d}.ass"
        if peca.get("textos"):
            legendas += f",subtitles={base.name}_t.ass"
        vel = float(peca.get("vel") or 1)
        lento = f"setpts=(PTS-STARTPTS)/{vel}," if vel != 1 else ""
        video = f"[0:v]{lento}{_escala(L, A, fps)}[v0];" + imagem_melhores.filtros("v0", "v1", peca.get("fx") or [],
                                                                                    L, A, fps)  # fmt: skip
        if peca.get("meme"):
            return topo + _comando_com_meme(peca, video, legendas, ctx, n, amostras, mp4, wav)
        return topo + ["-ss", f"{peca['a']:.6f}", "-t", f"{peca['dur'] * vel + 1:.3f}", "-i", peca["video"],
                       "-filter_complex", f"{video};[v1]{legendas},format=yuv420p[v]",
                       "-map", "[v]", *_saida_video(ctx["cod_args"], fps, n, mp4),
                       "-map", "0:a:0", "-vn", "-af", ("volume=0," if vel != 1 else _ganho(peca.get("ganho"))) + _audio_final(amostras, peca["fade_in"], peca["fade_out"]),
                       "-c:a", "pcm_f32le", str(wav)]  # fmt: skip
    if peca["tipo"] == "emenda":
        j, meio, lcut = peca["j"], peca["meio"], peca["lcut"]
        dur_a_v, dur_a_s = j + meio, j + meio + lcut
        dur_b = j + meio
        video, audio = transicoes.filtro_juncao(peca["trans"], j + meio, ctx["ident"], meio, lcut)
        selo = f"{base.name}.ass" if "ep_b" in peca else f"selo_ep{int(peca['ep']):03d}.ass"  # duas lives: 2 selos
        esc = _escala(L, A, fps, True)
        filtros = (f"[0:v]{esc},trim=duration={dur_a_v:.6f}[va];[1:v]{esc},trim=duration={dur_b:.6f}[vb];"
                   f"[0:a]{NO_TEMPO},atrim=duration={dur_a_s:.6f},{_ganho(peca.get('ganho_a'))}"
                   "aformat=channel_layouts=stereo[aa];"
                   f"[1:a]{NO_TEMPO},atrim=duration={dur_b:.6f},{_ganho(peca.get('ganho_b'))}"
                   "aformat=channel_layouts=stereo[ab];"
                   f"{video.replace('[v]', '[vj]')};[vj]subtitles={selo},format=yuv420p[v];{audio.replace('[a]', '[aj]')}")
        entradas = ["-ss", f"{peca['a']:.6f}", "-t", f"{dur_a_s + 1:.3f}", "-i", peca["video_a"],
                    "-ss", f"{max(0.0, peca['b'] - meio):.6f}", "-t", f"{dur_b + 1:.3f}", "-i", peca["video_b"]]
        som = ctx.get("som") if peca["trans"] in ("whip", "flash") else None
        if som:
            atraso = max(0, int((j + meio - float(ctx["ident"]["som_antes_do_corte"])) * 1000))
            entradas += ["-i", str(som[0])]
            filtros += (f";[2:a]aresample={TAXA},volume={som[1]:.2f}dB,adelay={atraso}:all=1[fx];"
                        f"{misturar(['[aj]', '[fx]'], amostras)}[am]")
            fim_audio = "[am]"
        else:
            fim_audio = "[aj]"
        filtros += f";{fim_audio}{_audio_final(amostras, False, False)}[a]"
        return topo + entradas + ["-filter_complex", filtros, "-map", "[v]",
                                  *_saida_video(ctx["cod_args"], fps, n, mp4), "-map", "[a]", "-vn",
                                  "-c:a", "pcm_f32le", str(wav)]  # fmt: skip
    if peca["tipo"] == "final":  # o fim do ultimo momento some enquanto o outro aparece
        j, livre, dur = peca["j"], peca["livre"], n / fps
        esc, selo = _escala(L, A, fps), f"selo_ep{int(peca['ep']):03d}.ass"
        som_b = f"[1:a]{NO_TEMPO},{_ganho(peca.get('ganho_b'))}aformat=channel_layouts=stereo,apad," if peca[
            "tem_audio"] else f"anullsrc=r={TAXA}:cl=stereo,"  # fmt: skip
        filtros = (f"[0:v]{_escala(L, A, fps, True)},trim=duration={livre:.4f},subtitles={selo},format=yuv420p,"
                   f"tpad=stop_mode=clone:stop_duration={j:.3f}[va];"
                   f"[1:v]setpts=PTS-STARTPTS,{esc},tpad=stop_mode=clone:stop_duration=1[vb];"
                   f"[va][vb]xfade=transition=fade:duration={j:.3f}:offset=0[v];"
                   f"[0:a]{NO_TEMPO},atrim=duration={livre:.4f},{_ganho(peca.get('ganho_a'))}"
                   f"aformat=channel_layouts=stereo,afade=t=out:st=0:d={livre:.3f}[aa];"
                   f"{som_b}atrim=duration={float(dur):.4f},afade=t=in:st=0:d={j:.3f}[ab];"
                   f"{misturar(['[ab]', '[aa]'], amostras)},{_audio_final(amostras, False, True)}[a]")  # fmt: skip
        return topo + ["-ss", f"{peca['a']:.6f}", "-t", f"{j + 1:.3f}", "-i", peca["video_a"], "-i", peca["outro"],
                       "-filter_complex", filtros, "-map", "[v]", *_saida_video(ctx["cod_args"], fps, n, mp4),
                       "-map", "[a]", "-vn", "-c:a", "pcm_f32le", str(wav)]  # fmt: skip
    if peca["tipo"] == "fim":
        return topo + _comando_do_fim(peca, base, ctx, n, amostras)
    # cartela: o 1o quadro do bloco (extraido antes em <base>.pgmyuv) parado, desfocado, com o texto
    legenda = base.with_suffix(".ass").name
    filtros = transicoes.filtro_cartela(L, A, n, fps, ctx["ident"], legenda)
    entradas = ["-loop", "1", "-framerate", str(fps), "-t", f"{peca['dur'] + 0.5:.3f}", "-i",
                base.with_suffix(QUADRO).name, "-f", "lavfi", "-t", f"{peca['dur'] + 0.5:.3f}", "-i",
                f"anullsrc=r={TAXA}:cl=stereo"]  # fmt: skip
    som = ctx.get("som")
    if som:
        entradas += ["-i", str(som[0])]
        filtros += f";[2:a]aresample={TAXA},volume={som[1]:.2f}dB[fx];{misturar(['[1:a]', '[fx]'], amostras)}[am]"
        fim_audio = "[am]"
    else:
        fim_audio = "[1:a]"
    filtros += f";{fim_audio}{_audio_final(amostras, False, True)}[a]"
    return topo + entradas + ["-filter_complex", filtros, "-map", "[v]", *_saida_video(ctx["cod_args"], fps, n, mp4),
                              "-map", "[a]", "-vn", "-c:a", "pcm_f32le", str(wav)]  # fmt: skip


def _comando_com_meme(peca: dict, video: str, legendas: str, ctx: dict, n: int, amostras: int, mp4: Path, wav: Path) -> list:
    """Entradas e filtros de um trecho com meme: a mesma imagem e o mesmo som de sempre, com o meme por cima (os textos ficam na
    frente dele) e o som dele misturado, se ali ninguem esta falando."""
    m = peca["meme"]
    filtros = (f"{video};{memes.filtro('v1', '1:v', 'v2', m, ctx['largura'], ctx['altura'], ctx['fps'])};"
               f"[v2]{legendas},format=yuv420p[v];[0:a:0]{_ganho(peca.get('ganho'))}")  # fmt: skip
    fim = _audio_final(amostras, peca["fade_in"], peca["fade_out"])
    if m["som"]:
        filtros += (f"{NO_TEMPO},aformat=channel_layouts=stereo[jogo];[1:a:0]{NO_TEMPO},{_ganho(m.get('ganho'))}"
                    f"aformat=channel_layouts=stereo,atrim=duration={m['b'] - m['a']:.3f},"
                    f"adelay={round(m['a'] * 1000)}:all=1[meme];{misturar(['[jogo]', '[meme]'], amostras)},{fim}[a]")  # fmt: skip
    else:
        filtros += f"{fim}[a]"
    return ["-ss", f"{peca['a']:.6f}", "-t", f"{peca['dur'] + 1:.3f}", "-i", peca["video"], *memes.entrada(m),
            "-filter_complex", filtros, "-map", "[v]", *_saida_video(ctx["cod_args"], ctx["fps"], n, mp4),
            "-map", "[a]", "-vn", "-c:a", "pcm_f32le", str(wav)]  # fmt: skip


def nivelar_memes(ffmpeg: str, pecas: list):
    """O ganho do som de cada meme: no mesmo volume dos momentos, memes.VOLUME_DB abaixo."""
    from videos_longos import mixagem_longo

    medidos = {}
    for m in (p["meme"] for p in pecas if p.get("meme") and p["meme"]["som"]):
        if m["arquivo"] not in medidos:
            medidos[m["arquivo"]] = mixagem_longo.ganho_do_clipe(ffmpeg, m["arquivo"], 0.0, m["b"] - m["a"])
        m["ganho"] = round(medidos[m["arquivo"]] + memes.VOLUME_DB, 2)


def _comando_do_fim(peca: dict, base: Path, ctx: dict, n: int, amostras: int) -> list:
    """Entradas e filtros da peca "fim": o ultimo quadro para, desfoca em 0,4 s com o agradecimento por cima e o outro
    aparece por cima dele (sem outro: escurece). O som do momento some por baixo; a musica quem poe e a mixagem."""
    L, A, fps, cartao, j = ctx["largura"], ctx["altura"], ctx["fps"], peca["cartao"], peca["j"]
    parado = cartao + j + 0.2  # o quadro parado dura ate o outro cobrir tudo
    m = quadros(parado, fps)
    fundo = transicoes.filtro_cartela(L, A, m, fps, ctx["ident"], f"{base.name}.ass")
    filtros = (f"[0:v]split[q0][q1];[q1]setsar=1,fps={fps},format=yuv420p,settb=AVTB[nitido];"
               f"{fundo.replace('[0:v]', '[q0]').replace('[v]', '[desfocado]')};"
               f"[desfocado]setsar=1,settb=AVTB[d1];[nitido][d1]xfade=transition=fade:duration=0.4:offset=0[quadro]")
    entradas = ["-loop", "1", "-framerate", str(fps), "-t", f"{parado + 0.5:.3f}", "-i", f"{base.name}{QUADRO}"]
    if peca["cauda"]:
        entradas += ["-ss", f"{peca['b']:.6f}", "-t", f"{peca['cauda'] + 0.5:.3f}", "-i", peca["video"]]
        filtros += (f";[1:a]{NO_TEMPO},atrim=duration={peca['cauda']:.3f},{_ganho(peca.get('ganho_a'))}"
                    f"aformat=channel_layouts=stereo,afade=t=out:st=0:d={peca['cauda']:.3f},"
                    "apad[sa]")  # fmt: skip
    else:
        entradas += ["-f", "lavfi", "-t", f"{peca['dur'] + 1:.3f}", "-i", f"anullsrc=r={TAXA}:cl=stereo"]
        filtros += ";[1:a]anull[sa]"
    if not peca["outro"]:
        filtros += (f";[quadro]fade=t=out:st={max(0.0, cartao - 0.5):.3f}:d=0.5,format=yuv420p[v];"
                    f"[sa]{_audio_final(amostras, False, True)}[a]")  # fmt: skip
    else:
        entradas += ["-i", peca["outro"]]
        filtros += (f";[2:v]setpts=PTS-STARTPTS,{_escala(L, A, fps)},tpad=stop_mode=clone:stop_duration=1,settb=AVTB[vo];"
                    f"[quadro][vo]xfade=transition=fade:duration={j:.3f}:offset={cartao:.3f},format=yuv420p[v]")
        if peca["tem_audio"]:
            filtros += (f";[2:a]{NO_TEMPO},{_ganho(peca.get('ganho_b'))}aformat=channel_layouts=stereo,"
                        f"afade=t=in:st=0:d={j:.3f},adelay={int(round(cartao * 1000))}:all=1,apad[so];"
                        f"{misturar(['[sa]', '[so]'], amostras)},{_audio_final(amostras, False, True)}[a]")
        else:
            filtros += f";[sa]{_audio_final(amostras, False, True)}[a]"
    return entradas + ["-filter_complex", filtros, "-map", "[v]",
                       *_saida_video(ctx["cod_args"], fps, n, base.with_suffix(".mp4")), "-map", "[a]", "-vn",
                       "-c:a", "pcm_f32le", str(base.with_suffix(".wav"))]  # fmt: skip


def _quadro_da_cartela(ffmpeg: str, peca: dict, base: Path, ctx: dict) -> int:
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{peca['t']:.3f}", "-i",
           peca["video"], "-frames:v", "1", "-vf", _escala(ctx["largura"], ctx["altura"], ctx["fps"]),
           str(base.with_suffix(QUADRO))]  # fmt: skip
    return _rodar(cmd, base.parent)


def nivelar(ffmpeg: str, pecas: list, temp: Path):
    """Um ganho so por momento (a media em -16 LUFS), igual em todas as pecas dele. As medidas ficam guardadas."""
    from videos_longos import mixagem_longo

    limites = {}
    for p in pecas:
        for i, video, a, b in ([(p["id"], p["video"], p["a"], p["b"])] if p["tipo"] == "trecho" else
                               [(p["id_a"], p["video_a"], p["a"], p["a"] + p["j"]),
                                (p["id_b"], p["video_b"], p["b"], p["b"] + p["j"])] if p["tipo"] == "emenda" else
                               [(p["id_a"], p["video_a"], p["a"], p["a"] + p["livre"])]
                               + ([("outro", p["outro"], 0.0, p["dur"])] if p["tem_audio"] else [])
                               if p["tipo"] == "final" else
                               [("outro", p["outro"], 0.0, p["dur"] - p["cartao"])]
                               if p["tipo"] == "fim" and p["tem_audio"] else []):
            x = limites.setdefault(i, [video, a, b])
            x[1], x[2] = min(x[1], a), max(x[2], b)
    arq = temp / "volumes.json"
    guardado = ler_json(arq, {}) or {}

    def um(i):
        video, a, b = limites[i]
        k = f"{video}|{Path(video).stat().st_size}|{a:.2f}|{b:.2f}"
        return i, k, guardado[k] if k in guardado else mixagem_longo.ganho_do_clipe(ffmpeg, video, a, b)

    with ThreadPoolExecutor(max_workers=4) as linhas:
        medidos = list(linhas.map(um, limites))
    gravar_json(arq, {**guardado, **{k: g for _i, k, g in medidos}})
    ganhos = {i: g for i, _k, g in medidos}
    for p in pecas:
        if p["tipo"] == "trecho":
            p["ganho"] = ganhos[p["id"]]
        elif p["tipo"] == "emenda":
            p["ganho_a"], p["ganho_b"] = ganhos[p["id_a"]], ganhos[p["id_b"]]
        elif p["tipo"] in ("final", "fim"):
            p["ganho_a"], p["ganho_b"] = ganhos.get(p.get("id_a") or p.get("id"), 0), ganhos.get("outro", 0)


def som_de_transicao(fontes_sinais: dict, ident: dict) -> tuple:
    """(arquivo, ganho em dB) do efeito da pasta efeitos\\transicao, ~20 dB abaixo do pico da voz; (None, aviso)
    se a pasta estiver vazia."""
    from shorts import biblioteca

    arquivos = list((biblioteca.listar("efeito").get("transicao") or {}).values())
    if not arquivos:
        return None, "A pasta efeitos\\transicao está vazia: as transições saem sem som."
    arq = sorted(arquivos, key=lambda f: f.name.lower())[0]
    voz = max((max(s.get("volume") or [0]) for s in fontes_sinais.values()), default=0.8) * 60 - 60
    pico = _pico_do_efeito(arq)
    return (arq, round(voz + float(ident["som_transicao_db"]) - pico, 2)), ""


def _pico_do_efeito(arq: Path) -> float:
    from nucleo.video import achar_programa

    p = subprocess.run([achar_programa("ffmpeg"), "-hide_banner", "-nostdin", "-i", str(arq), "-af", "volumedetect",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=SEM_JANELA)  # fmt: skip
    for linha in (p.stderr or "").splitlines():
        if "max_volume:" in linha:
            try:
                return float(linha.split("max_volume:")[1].split("dB")[0])
            except ValueError:
                pass
    return 0.0


# --------------------------------------------------------------------------- tudo junto

def _sinais(fonte: dict) -> dict:
    """As palavras e o volume ja medido da live. 1.21.0: o volume vem de onde a analise guardou (pela versao leve ou pelo
    detector de sons); antes so valia o medido no video original, e o render ficava sem ele."""
    from autoedit.base import PASSO
    from autoedit.momentos_v2 import volumes_guardados
    from videos_longos.pedido_edicao import carregar_palavras

    pasta = Path(fonte["pasta"])
    return {"palavras": carregar_palavras(pasta), "volume": volumes_guardados(pasta, Path(fonte["video"])), "passo": PASSO}


def _mixar(ffmpeg, bases, pecas, inicios, roteiro, sinais, cfg, perfil, serie, temp, avisos) -> tuple:
    """A trilha + o volume final (videos_longos/mixagem_longo.py). (arquivo de som, medida, janelas de musica)."""
    from videos_longos import editar_episodio as ee
    from videos_longos import mixagem_longo as mix

    print("Mixando o som (trilha e volume final)...", flush=True)
    plano = mix.planejar(roteiro, pecas, inicios, {ep: s["palavras"] for ep, s in sinais.items()}, cfg, perfil, serie)
    avisos += plano["avisos"]
    cru, som = temp / "trilha.raw", temp / "som_final.m4a"
    try:
        tocou = bool(plano["janelas"]) and mix.gravar_trilha(ffmpeg, plano["janelas"], plano["conversa"],
                                                             plano["piadas"], plano["conf"], inicios[-1], cru)
        medida = mix.finalizar(ffmpeg, ee.entrada_do_som(bases, temp), cru if tocou else None, som,
                               *mix.config_final(cfg))  # fmt: skip
    finally:
        cru.unlink(missing_ok=True)
    if aviso := mix.aviso_do_volume(medida):
        avisos.append(aviso)
    if tocou:
        mix.registrar_usadas(serie, plano["janelas"])
    return som, medida, plano["janelas"] if tocou else []


def _formato(videos: dict, segundos: dict) -> tuple:
    """(largura, altura, fps, {ep: (largura, altura)}). videos = {ep: caminho}; segundos = {ep: quanto dele entra}.
    Tudo igual: o formato dos videos. Diferentes (720p com 1080p, 30 com 60 fps): o maior, ate 1080p, em 16:9, e o FPS
    com mais tempo de video (ate a 1.20.0 valia o do primeiro episodio, mesmo que fosse o pior)."""
    from nucleo.video import dimensoes_video
    from videos_longos.gerar_compilacao import formato
    from videos_longos.pedido_edicao import fps_fracao

    with ThreadPoolExecutor(max_workers=4) as linhas:
        medidas = dict(zip(videos, linhas.map(lambda v: (*dimensoes_video(v), fps_fracao(v)), videos.values())))
    tamanhos = {ep: m[:2] for ep, m in medidas.items()}
    if len(set(medidas.values())) == 1:
        return *next(iter(medidas.values())), tamanhos
    return *formato([(*m, segundos.get(ep, 0)) for ep, m in medidas.items()]), tamanhos


def area_na_tela(area, tamanho: tuple, largura: int, altura: int):
    """A area [x, y, w, h] (de 0 a 1) de um video de 'tamanho', na tela final. Video de proporcao diferente ganha
    barras, e a camera dele nao fica mais no mesmo lugar da tela."""
    if not area:
        return area
    w, h = tamanho
    escala = min(largura / w, altura / h)
    lw, lh = w * escala / largura, h * escala / altura  # quanto da tela o video ocupa
    if lw > 0.999 and lh > 0.999:
        return area
    x, y, cw, ch = (float(v) for v in area)
    return [(1 - lw) / 2 + x * lw, (1 - lh) / 2 + y * lh, cw * lw, ch * lh]


def _contexto(pasta: Path, cod: str | None) -> dict:
    """Tudo o que os videos do kit usam em comum: episodios, sinais, identidade, formato, camera, som."""
    from autoedit import zonas as zn
    from autoedit.base import areas_do_projeto
    from nucleo.video import achar_programa
    from videos_longos import editar_episodio as ee
    from videos_longos import outro as outro_mod
    from videos_longos import perfil_serie, roteiro_melhores
    from videos_longos.serie_melhores import fontes as fontes_da_serie

    cfg = carregar_config()
    roteiro = roteiro_melhores.guardado(pasta)
    if not roteiro or not roteiro.get("ordem"):
        raise RuntimeError("Ainda não tem roteiro: rode a análise da série antes (fazer: analisar).")
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    perfil = perfil_serie.carregar(str(projeto.get("perfil") or projeto.get("serie") or ""))
    if projeto.get("top10") is not None:
        perfil = {**perfil, "top10": bool(projeto["top10"])}
    fontes = {f["ep"]: {**f, "zonas": zn.da_fonte(f["pasta"])} for f in fontes_da_serie(pasta)}
    na_ordem = set(roteiro["ordem"])
    usados = sorted({m["ep"] for m in roteiro["candidatos"] if m["id"] in na_ordem})
    faltam = [str(fontes[ep]["video"]) if ep in fontes else f"episódio {ep}" for ep in usados
              if ep not in fontes or not Path(fontes[ep]["video"]).exists()]  # fmt: skip
    if faltam:
        raise RuntimeError("Não achei estes vídeos (foram movidos ou apagados?): " + ", ".join(faltam))
    ident = transicoes.identidade(perfil, cfg)
    sinais = {ep: _sinais(fontes[ep]) for ep in usados}
    ffmpeg = achar_programa("ffmpeg")
    segundos = {}
    for m in roteiro["candidatos"]:
        if m["id"] in na_ordem:
            segundos[m["ep"]] = segundos.get(m["ep"], 0.0) + float(m["fim"]) - float(m["inicio"])
    largura, altura, fps, tamanhos = _formato({ep: Path(fontes[ep]["video"]) for ep in usados}, segundos)
    cod = cod or ee.escolher_codificador(ffmpeg)
    som, aviso_som = som_de_transicao(sinais, ident)
    cameras = {ep: area_na_tela(areas_do_projeto(fontes[ep]["pasta"], cfg)[0], tamanhos[ep], largura, altura)
               for ep in usados}  # fmt: skip
    lado = {ep: transicoes.lado_do_selo(c) for ep, c in cameras.items()}  # o selo vai longe da camera do episodio
    temp = pasta / "_temp" / "pecas"
    temp.mkdir(parents=True, exist_ok=True)
    do_ano = projeto.get("modo") == "retrospectiva"  # selo "Jogo · mes"; live sem jogo e sem data certa = sem selo
    selos = {ep: str(fontes[ep].get("rotulo") or "") if do_ano else int(ep) for ep in usados}
    if video_inteiro.ligado(cfg, projeto):  # nenhum texto na tela
        selos = {ep: "" for ep in usados}
    for ep in usados:
        (temp / f"selo_ep{int(ep):03d}.ass").write_text(
            transicoes.ass_selo(selos[ep], 3600 * 6, largura, altura, ident, lado[ep]), encoding="utf-8")
    arq, info, texto, _ = outro_mod.situacao(True)
    print(texto, flush=True)
    outro = {"video": arq, "duracao": info["duracao"], "tem_audio": info["tem_audio"]} if arq and info else None
    return {"pasta": pasta, "cfg": cfg, "roteiro": roteiro, "projeto": projeto, "perfil": perfil, "fontes": fontes,
            "ident": ident, "sinais": sinais, "ffmpeg": ffmpeg, "largura": largura, "altura": altura, "fps": fps,
            "cod": cod, "som": som, "cameras": cameras, "lado": lado, "selos": selos, "temp": temp, "outro": outro,
            "cod_args": ee.args_video(cod), "serie": str(projeto.get("serie") or pasta.name),
            "conf": roteiro_melhores.config_do_projeto(roteiro_melhores.config_roteiro(cfg, perfil), pasta, perfil, cfg),
            "textos": {ep: imagem_melhores.palavras_com_texto(fontes[ep]["pasta"]) for ep in usados},
            "avisos": ([aviso_som] if aviso_som else []) + ([] if outro else [texto.strip(" ⚠")])}  # fmt: skip


def _renderizar(pecas: list, bases: list, c: dict, nome: str):
    """Renderiza as pecas que faltam (as prontas ficam de uma vez para a outra)."""
    from videos_longos import editar_episodio as ee
    ffmpeg, temp, L, A = c["ffmpeg"], c["temp"], c["largura"], c["altura"]
    total, feitas, trava = len(pecas), [0], threading.Lock()

    def uma(k: int) -> int:
        p, base, r = pecas[k], bases[k], 0
        ok = base.with_suffix(".ok")
        if not (ok.exists() and ee.pedaco_inteiro(base, float(quadros(p["dur"], c["fps"]) / c["fps"]))):
            ok.unlink(missing_ok=True)
            if p["tipo"] in ("cartela", "fim"):
                base.with_suffix(".ass").write_text(
                    transicoes.ass_cartela(p["texto"], p.get("cartao", p["dur"]), L, A, c["ident"]), encoding="utf-8")
                r = _quadro_da_cartela(ffmpeg, p, base, c)
                if r != 0:
                    return r
            if "ep_b" in p:
                trechos = [(0, p["j"], c["selos"][p["ep"]], c["lado"][p["ep"]]),
                           (p["j"], p["dur"] + 1, c["selos"][p["ep_b"]], c["lado"][p["ep_b"]])]  # fmt: skip
                base.with_suffix(".ass").write_text(transicoes.ass_selos(trechos, L, A, c["ident"]), encoding="utf-8")
            if p.get("textos"):
                (temp / f"{base.name}_t.ass").write_text(
                    imagem_melhores.ass_textos(p["textos"], L, A, c["ident"], c["lado"][p["ep"]]), encoding="utf-8")
            r = _rodar(comando(p, ffmpeg, base, c), temp)
            if r != 0 and c["cod"] != "x264":
                print(f"\n   [AVISO] a placa de vídeo falhou na peça {k + 1}; tentando no processador...", flush=True)
                r = _rodar(comando(p, ffmpeg, base, {**c, "cod_args": ee.args_video("x264")}), temp)
            if r == 0:
                ee.esperar_o_disco(base)
                ok.write_text("ok", encoding="utf-8")
        with trava:
            feitas[0] += 1
            print(f"[{feitas[0]}/{total}] {nome}: peça {k + 1} ({p['tipo']})" + ("" if r == 0 else " FALHOU"),
                  flush=True)  # fmt: skip
        return r

    with ThreadPoolExecutor(max_workers=min(ee.partes_simultaneas(), max(1, total))) as linhas:
        erros = [f.result() for f in as_completed([linhas.submit(uma, k) for k in range(total)])]
    if any(erros):
        raise RuntimeError("Alguma peça do vídeo falhou (veja acima). Rode de novo: o que ficou pronto é aproveitado.")


def nome_do_arquivo(titulo: str) -> str:
    """O titulo vira o nome do arquivo. "(Parte 2)" e "(versao curta)" nunca sao cortados: com um titulo comprido, um
    video gravaria por cima do outro (acontecia com a Parte 2 ate a 1.20.0)."""
    fim = re.search(r" \((Parte \d+|versão curta)\)$", titulo)
    fim = fim.group() if fim else ""
    return nome_seguro(titulo.removesuffix(fim), 90 - len(fim)) + fim


def _selo_da_peca(p: dict, c: dict) -> dict:
    """O que o selo muda na imagem da peca: o lado e, na retrospectiva, o texto ("EP 3" ja esta no numero dela)."""
    out = {}
    for ep, fim in ((p["ep"], ""), (p.get("ep_b"), "_b")):
        if ep is not None:
            out["lado" + fim] = c["lado"][ep]
            if isinstance(c["selos"][ep], str):
                out["selo" + fim] = c["selos"][ep]
    return out


def _um_video(v: dict, c: dict) -> tuple:
    """Um video do kit (completo, parte ou Top 10), do plano ao .mp4. (dados para o melhores.json, pecas usadas)."""
    from videos_longos import editar_episodio as ee
    from videos_longos import mixagem_longo
    from videos_longos.pedido_edicao import metadados_capitulos

    roteiro, avisos, fps = efeitos_do_nivel(v["roteiro"], c["conf"]), [], c["fps"]
    pecas = planejar(roteiro, c["fontes"], c["ident"], c["cfg"], c["sinais"], v["cartelas"], c["outro"], fps)
    nivelar(c["ffmpeg"], pecas, c["temp"])
    inicios = tempos_das_pecas(pecas, fps)
    tem_meme = c["cfg"].get("mm_memes", True) and any(
        isinstance(e, dict) and e.get("tipo") == "meme" for e in roteiro.get("efeitos") or []
    )
    escolha = memes.Escolha(c["pasta"].name) if tem_meme else None
    efeitos = imagem_melhores.enfeitar(pecas, inicios, roteiro, c["cfg"], c["conf"], c["cameras"], escolha,
                                       {ep: s["palavras"] for ep, s in c["sinais"].items()}, (c["largura"], c["altura"]))  # fmt: skip
    if escolha:
        nivelar_memes(c["ffmpeg"], pecas)
        avisos += escolha.avisos
        c.setdefault("memes", set()).update(escolha.aqui)
    extra = {"l": c["largura"], "a": c["altura"], "fps": str(fps), "cod": c["cod"], "ident": c["ident"],
             "som": [str(c["som"][0]), c["som"][1]] if c["som"] else None}  # fmt: skip
    bases = [c["temp"] / chave(p, {**extra, **_selo_da_peca(p, c), "arquivos": _arquivos_da_peca(p)}) for p in pecas]
    _renderizar(pecas, bases, c, v["rotulo"])
    duracao = inicios[-1]
    caps = capitulos_finais(pecas, inicios, roteiro)
    saida = c["pasta"] / PASTA_VIDEO / f"{nome_do_arquivo(v['titulo'])}.mp4"
    saida.parent.mkdir(parents=True, exist_ok=True)
    meta = metadados_capitulos([(x["tempo"], x["titulo"], None) for x in caps], duracao, v["titulo"])
    som, medida, trilha = _mixar(c["ffmpeg"], bases, pecas, inicios, roteiro, c["sinais"], c["cfg"], c["perfil"],
                                 c["serie"], c["temp"], avisos)  # fmt: skip
    temp_saida = saida.with_name("_gerando_episodio.mp4")
    if ee.juntar(c["ffmpeg"], bases, c["temp"], temp_saida, meta, som=som) != 0 or not temp_saida.exists():
        raise RuntimeError("Não consegui juntar as peças do vídeo.")
    if errado := ee.duracao_errada(temp_saida, duracao):
        for base in bases:  # nao da para confiar em nenhuma: a proxima vez confere todas de novo
            base.with_suffix(".ok").unlink(missing_ok=True)
        raise RuntimeError(f"O vídeo saiu com o tamanho errado ({errado}). Clique em gerar de novo.")
    temp_saida.replace(saida)
    linhas = mixagem_longo.mapa(pecas, inicios)
    legendas, mais = imagem_melhores.gravar_legendas(saida, mixagem_longo.palavras_no_video(linhas, c["textos"]),
                                                     str(c["perfil"].get("jogo") or c["serie"]), c["cfg"])  # fmt: skip
    momentos, por_id = [], {m["id"]: m for m in roteiro["candidatos"]}
    for t0, t1, i, ep, *_ in linhas:
        if momentos and momentos[-1]["id"] == i:
            momentos[-1]["fim_video"] = round(t1, 2)
        else:  # titulo, tipo e trecho vao junto: o roteiro pode mudar depois de publicado (canal/partes.py)
            m = por_id.get(i) or {}
            momentos.append({"id": i, "ep": ep, "inicio_video": round(t0, 2), "fim_video": round(t1, 2),
                             "titulo": str(m.get("titulo") or ""), "tipo": str(m.get("tipo") or ""),
                             "trecho": [m.get("inicio"), m.get("fim")]})  # fmt: skip
    return {
        "id": v["id"], "rotulo": v["rotulo"], "arquivo": str(saida), "titulo": v["titulo"], "titulo_en": v["titulo_en"],
        "descricao": v["descricao"], "descricao_en": v["descricao_en"], "duracao": round(duracao, 2),
        "eps": sorted({m["ep"] for m in momentos}), "capitulos": caps, "pecas": len(pecas), "volume": medida,
        "efeitos": efeitos, "outro": Path(c["outro"]["video"]).name if c["outro"] else "",
        "legendas": [str(a) for a in legendas], "avisos": avisos + mais, "momentos": momentos,
        "musica": [{**x, "inicio": round(x["inicio"], 2), "fim": round(x["fim"], 2)} for x in trilha],
    }, bases  # fmt: skip


def gerar(pasta: Path, cod: str | None = None, so: str = "", comparar: bool = False) -> dict:
    """Renderiza os videos do kit pelo roteiro.json (so = "completo", "curta" ou "top10": so ele; comparar = tambem a
    versao curta) e grava o melhores.json: {"videos": [...], "avisos", "shorts", "thumbs"}."""
    from autoedit import banco_momentos
    from videos_longos import aprendizado_serie, duas_duracoes, kit_serie

    pasta = Path(pasta)
    antes = ler_json(pasta / ARQ_FINAL, {}) or {}
    c = _contexto(pasta, cod)
    comparar = comparar or so == duas_duracoes.CURTA
    lista = kit_serie.videos(c["roteiro"], c["conf"], c["serie"], c["perfil"], comparar)
    if comparar and not any(v["id"] == duas_duracoes.CURTA for v in lista):
        c["avisos"].append("As duas durações dariam quase o mesmo vídeo (pouco material bom): fiz só a completa.")
        so = "completo" if so == duas_duracoes.CURTA else so
    if c["conf"]["top10"] and not any(v["id"] == "top10" for v in lista):
        c["avisos"].append(f"São menos de {kit_serie.TOP_MINIMO} momentos: não dá para fazer um Top 10.")
    prontos, usadas = [], set()
    fazer = [v for v in lista if not so or v["id"].split("_")[0] == so]
    if not fazer:
        raise RuntimeError("Esse vídeo não existe nesta série.")
    for v in fazer:
        print(f"\n=== {v['rotulo']}: {v['titulo']}", flush=True)
        dados, bases = _um_video(v, c)
        prontos.append(dados)
        usadas |= {b.name for b in bases}
    ids = {v["id"] for v in lista} | {duas_duracoes.CURTA}
    if so:  # os outros videos do kit continuam como estavam
        prontos += [v for v in antes.get("videos") or [] if v.get("id") in ids - {x["id"] for x in prontos}
                    and Path(str(v.get("arquivo"))).exists()]  # fmt: skip
        prontos.sort(key=lambda v: v["id"])
    else:
        for arq in c["temp"].iterdir():  # pecas de um roteiro antigo: nao servem mais
            nome = arq.name.split(".")[0].removesuffix("_t")
            if len(nome) == 16 and nome not in usadas:
                arq.unlink(missing_ok=True)
        ficam = {Path(v["arquivo"]).name for v in prontos}
        velhos = [Path(str(v.get("arquivo"))) for v in antes.get("videos") or []]
        velhos = [a for a in velhos if a.name not in ficam and a.exists() and a.parent == pasta / PASTA_VIDEO]
        if velhos:
            mover_para_antigos(pasta / PASTA_VIDEO, velhos)
    memes.registrar_usados(pasta.name, c.get("memes") or (), somar=bool(so))
    aprendizado_serie.registrar(c["roteiro"], c["serie"], c["perfil"])  # o que saiu e entrou na revisao
    n_shorts, projetos = kit_serie.sugerir_shorts(pasta, c["roteiro"], c["fontes"], c["cfg"])
    saida = {"videos": prontos, "avisos": c["avisos"] + [f"{v['rotulo']}: {a}" for v in prontos for a in v["avisos"]],
             "shorts": {"novos": n_shorts, "projetos": projetos}, "assinatura": assinatura_do_roteiro(c["roteiro"]),
             "gerado_em": datetime.now().isoformat(timespec="seconds"),
             "thumbs": kit_serie.thumbs(pasta, c["roteiro"], c["fontes"], prontos[0]["titulo"])}  # fmt: skip
    gravar_json(pasta / ARQ_FINAL, saida)
    banco_momentos.guardar_projeto(pasta)  # em que video cada momento foi usado (nunca da erro)
    return saida


def assinatura_do_roteiro(roteiro: dict) -> str:
    """Muda quando a revisao mexe no que aparece no video (a tela avisa "mudou depois de gerar")."""
    por_id = {m["id"]: [m["inicio"], m["fim"]] for m in roteiro.get("candidatos") or []}
    partes = [[[i, por_id.get(i)] for i in roteiro.get("ordem") or []],
              *(roteiro.get(k) for k in ("blocos", "efeitos", "musica", "top10", "titulo", "partes")),
              *([roteiro["agradecimento"]] if roteiro.get("agradecimento") else [])]  # fmt: skip
    return hashlib.sha1(json.dumps(partes, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def main():
    if len(sys.argv) < 2:
        raise SystemExit("Uso: render_melhores <pasta do projeto da série> [--so completo|curta|top10] [--comparar]")
    so = sys.argv[sys.argv.index("--so") + 1] if "--so" in sys.argv[:-1] else ""
    r = gerar(Path(sys.argv[1]), so=so, comparar="--comparar" in sys.argv)
    print("\n" + "=" * 60)
    for v in r["videos"]:
        print(f" {v['rotulo']}: {v['arquivo']} ({tempo_txt(v['duracao'])})")
        for c in v["capitulos"]:
            print(f"   {c['tempo_txt']}  {c['titulo']}")
    if r["shorts"]["novos"]:
        print(f" {r['shorts']['novos']} sugestão(ões) de Short nos episódios.")
    for a in r["avisos"]:
        print(f" [AVISO] {a}")
    print("=" * 60)


if __name__ == "__main__":
    rodar(main)
