# RENDER DOS MELHORES MOMENTOS DE SERIE (1.20.0, Fase 6): o roteiro (roteiro.json) vira o video.
# O video e uma lista de PECAS, cada uma renderizada sozinha (com cache: o que ja ficou pronto nao e refeito, e se o
# app fechar no meio ele continua de onde parou), e no fim tudo e juntado sem recodificar o video (concat):
#   - cartela: na troca de episodio, o 1o quadro do bloco desfocado + "EP 3 · titulo" (videos_longos/transicoes.py);
#   - trecho: um pedaco de um momento, com o selo "EP 3" no canto (dentro do momento, so a espera de verdade sai:
#     3 s ou mais sem fala e com o som baixo, a predefinicao "Melhores (TV)");
#   - emenda: o fim do momento A + o comeco do B numa peca so, com sobreposicao de verdade (L-cut: o som de A
#     continua 0,3 s por cima de B; whip/flash: xfade). Antes era so concat de pedacos.
# A ordem e a do roteiro (nada de reordenar por tempo). Cada episodio vem do seu proprio video.
#   - final: o fim do ultimo momento + o outro do canal, com xfade (uma vez so, no fim do video).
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

from nucleo.comum import carregar_config, gravar_json, ler_json, mover_para_antigos, nome_seguro, rodar, tempo_txt
from videos_longos import imagem_melhores

VERSAO = 4  # muda quando o jeito de montar uma peca mudar (refaz todas)
TAXA = 48000
FADE = 0.015  # fade de audio nas pontas de uma peca que nao emenda direto na proxima (tira o estalo)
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


def planejar(roteiro: dict, fontes: dict, ident: dict, cfg: dict, sinais: dict | None = None,
             cartelas: dict | None = None, outro: dict | None = None) -> list:  # fmt: skip
    """As pecas do video, na ordem. fontes = {ep: {"video", "fim_util", "zonas"}}; sinais = {ep: {"palavras",
    "volume", "passo"}} (para as esperas; None = sem tirar espera). Cada peca: {"tipo": "cartela" | "trecho" |
    "emenda" | "final", ...} com a duracao em segundos ("dur"). cartelas = {id: texto}: uma cartela em cada momento
    (Top 10). outro = {"video", "duracao", "tem_audio"}: entra no fim, com transicao."""
    from autoedit import predefinicoes

    por_id = {m["id"]: m for m in roteiro.get("candidatos") or []}
    ordem = [i for i in roteiro.get("ordem") or [] if i in por_id]
    blocos = {b.get("ep"): b for b in roteiro.get("blocos") or [] if isinstance(b, dict)}
    flash = {e.get("id") for e in roteiro.get("efeitos") or [] if isinstance(e, dict) and e.get("tipo") == "flash"}
    regras = predefinicoes.da("melhores")
    respiro = float(cfg.get("mm_respiro", 0.7) or 0)
    lentos = {e.get("id") for e in roteiro.get("efeitos") or [] if isinstance(e, dict) and e.get("tipo") == "lento"}
    lentos = lentos & set(roteiro.get("climax") or []) if imagem_melhores.ligados(cfg)["lento"] else set()
    J, cartela = float(ident["juncao"]), float(ident["cartela"]["duracao"])
    entre = ident["entre_momentos"]
    momentos = []
    for k, i in enumerate(ordem):
        m, fonte = por_id[i], fontes[por_id[i]["ep"]]
        a, b = float(m["inicio"]), float(m["fim"])
        mesmo_bloco = not cartelas and k + 1 < len(ordem) and por_id[ordem[k + 1]]["ep"] == m["ep"]
        if mesmo_bloco and respiro:  # o respiro depois do momento: sem entrar numa zona nem no outro
            limite = float(fonte.get("fim_util") or b + respiro)
            for z in fonte.get("zonas") or []:
                if float(z["inicio"]) >= b:
                    limite = min(limite, float(z["inicio"]) - 0.05)
            b = max(b, min(b + respiro, limite))
        momentos.append({"id": i, "ep": m["ep"], "video": str(fonte["video"]), "a": a, "b": b})
    pecas = []
    for k, m in enumerate(momentos):
        antes = momentos[k - 1] if k else None
        depois = momentos[k + 1] if k + 1 < len(momentos) else None
        novo_bloco = bool(cartelas) or antes is None or antes["ep"] != m["ep"]
        if novo_bloco:
            texto = (cartelas or {}).get(m["id"]) or (blocos.get(m["ep"]) or {}).get("cartela") or f"EP {m['ep']}"
            pecas.append({"tipo": "cartela", "ep": m["ep"], "video": m["video"], "t": m["a"], "texto": texto,
                          "id": m["id"], "dur": cartela})  # fmt: skip
        cabeca = m.get("_cabeca", 0.0)
        cauda, emenda = 0.0, None
        if depois is None and outro:
            j = round(min(float(cfg.get("outro_transicao", 0.6) or 0.1), (m["b"] - m["a"]) / 3, outro["duracao"] / 2), 3)
            cauda = max(0.1, j)
            emenda = {"tipo": "final", "ep": m["ep"], "id_a": m["id"], "video_a": m["video"], "j": cauda,
                      "a": round(m["b"] - cauda, 3), "outro": str(outro["video"]), "dur": round(outro["duracao"], 3),
                      "tem_audio": bool(outro.get("tem_audio"))}  # fmt: skip
        elif depois is not None and depois["ep"] == m["ep"] and not cartelas:
            trans = "flash" if depois["id"] in flash else entre
            j = round(min(J, (m["b"] - m["a"]) / 3, (depois["b"] - depois["a"]) / 3), 3)
            meio = float(ident["whip"] if trans == "whip" else ident["flash"]) / 2 if trans in ("whip", "flash") else 0
            cauda, depois["_cabeca"] = j, j
            emenda = {"tipo": "emenda", "trans": trans, "id_a": m["id"], "id_b": depois["id"], "ep": m["ep"], "video_a": m["video"], "a": round(m["b"] - j, 3),
                      "video_b": depois["video"], "b": round(depois["a"], 3), "j": j, "meio": round(meio, 3),
                      "lcut": float(ident["lcut"]) if trans == "lcut" else 0.0, "dur": 2 * j}  # fmt: skip
        x, y = m["a"] + cabeca, m["b"] - cauda
        sinal = (sinais or {}).get(m["ep"])
        tirar = esperas(x, y, sinal["palavras"], sinal["volume"], sinal["passo"], regras) if sinal else []
        montagem = imagem_melhores.tentativas(por_id[m["id"]], x, y)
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
        for n, (p, q, mais) in enumerate(pedacos):
            pecas.append({"tipo": "trecho", "ep": m["ep"], "id": m["id"], "video": m["video"], "a": round(p, 3),
                          "b": round(q, 3), "dur": round((q - p) / mais.get("vel", 1), 3),
                          "fade_in": not (n == 0 and cabeca), "fade_out": not (n == len(pedacos) - 1 and cauda),
                          "espera_antes": n > 0, **mais})  # fmt: skip
        if emenda:
            pecas.append(emenda)
    return pecas


def chave(peca: dict, extra: dict) -> str:
    texto = json.dumps({**{k: v for k, v in peca.items() if not k.startswith("_")}, **extra, "v": VERSAO},
                       sort_keys=True, ensure_ascii=False)  # fmt: skip
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()[:16]


def quadros(dur: float, fps: Fraction) -> int:
    return max(1, int(round(Fraction(dur).limit_denominator(100000) * fps)))


def tempos_das_pecas(pecas: list, fps: Fraction) -> list:
    """Onde cada peca comeca no video final (s), contando os quadros de verdade de cada uma."""
    out, t = [], Fraction(0)
    for p in pecas:
        out.append(float(t))
        t += Fraction(quadros(p["dur"], fps)) / fps
    out.append(float(t))
    return out


def capitulos_finais(pecas: list, inicios: list, roteiro: dict) -> list:
    """Um capitulo por cartela, nos tempos de verdade, o 1o em 0:00 e cada um com 10 s ou mais."""
    blocos = {b.get("ep"): b for b in roteiro.get("blocos") or [] if isinstance(b, dict)}
    out = []
    for p, t in zip(pecas, inicios):
        if p["tipo"] != "cartela":
            continue
        bloco = blocos.get(p["ep"]) or {}
        t = 0.0 if not out else t
        if out and t - out[-1]["tempo"] < 10:
            continue
        out.append({"tempo": round(t, 2), "tempo_txt": tempo_txt(t), "titulo": bloco.get("capitulo") or p["texto"],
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


def _escala(largura: int, altura: int, fps: Fraction) -> str:
    return (f"scale={largura}:{altura}:force_original_aspect_ratio=decrease,pad={largura}:{altura}:(ow-iw)/2:"
            f"(oh-ih)/2,setsar=1,fps={fps},format=yuv420p")  # fmt: skip


def _saida_video(cod_args: list, fps: Fraction, n: int, destino: Path) -> list:
    escala = fps.numerator * (1000 if fps.denominator == 1 else 1)
    return ["-frames:v", str(n), *cod_args, "-pix_fmt", "yuv420p", "-fps_mode", "cfr", "-r", str(fps),
            "-video_track_timescale", str(escala), "-an", str(destino)]  # fmt: skip


def _audio_final(amostras: int, fade_in: bool, fade_out: bool) -> str:
    dur = amostras / TAXA
    af = f"aresample={TAXA},aformat=sample_fmts=flt:channel_layouts=stereo,apad,atrim=end_sample={amostras}"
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
        return topo + ["-ss", f"{peca['a']:.6f}", "-t", f"{peca['dur'] * vel + 1:.3f}", "-i", peca["video"],
                       "-filter_complex", f"{video};[v1]{legendas},format=yuv420p[v]",
                       "-map", "[v]", *_saida_video(ctx["cod_args"], fps, n, mp4),
                       "-map", "0:a:0", "-vn", "-af", ("volume=0," if vel != 1 else _ganho(peca.get("ganho"))) + _audio_final(amostras, peca["fade_in"], peca["fade_out"]),
                       "-c:a", "pcm_f32le", str(wav)]  # fmt: skip
    if peca["tipo"] == "emenda":
        from videos_longos import transicoes

        j, meio, lcut = peca["j"], peca["meio"], peca["lcut"]
        dur_a_v, dur_a_s = j + meio, j + meio + lcut
        dur_b = j + meio
        video, audio = transicoes.filtro_juncao(peca["trans"], j + meio, ctx["ident"])
        selo = f"selo_ep{int(peca['ep']):03d}.ass"
        esc = _escala(L, A, fps)
        filtros = (f"[0:v]trim=duration={dur_a_v:.4f},setpts=PTS-STARTPTS,{esc}[va];"
                   f"[1:v]trim=duration={dur_b:.4f},setpts=PTS-STARTPTS,{esc}[vb];"
                   f"[0:a]atrim=duration={dur_a_s:.4f},asetpts=PTS-STARTPTS,"
                   f"{_ganho(peca.get('ganho_a'))}aresample={TAXA},aformat=channel_layouts=stereo[aa];"
                   f"[1:a]atrim=duration={dur_b:.4f},asetpts=PTS-STARTPTS,"
                   f"{_ganho(peca.get('ganho_b'))}aresample={TAXA},aformat=channel_layouts=stereo[ab];"
                   f"{video.replace('[v]', '[vj]')};[vj]subtitles={selo},format=yuv420p[v];{audio.replace('[a]', '[aj]')}")
        entradas = ["-ss", f"{peca['a']:.6f}", "-t", f"{dur_a_s + 1:.3f}", "-i", peca["video_a"],
                    "-ss", f"{max(0.0, peca['b'] - meio):.6f}", "-t", f"{dur_b + 1:.3f}", "-i", peca["video_b"]]
        som = ctx.get("som") if peca["trans"] in ("whip", "flash") else None
        if som:
            atraso = max(0, int((j + meio - float(ctx["ident"]["som_antes_do_corte"])) * 1000))
            entradas += ["-i", str(som[0])]
            filtros += (f";[2:a]aresample={TAXA},volume={som[1]:.2f}dB,adelay={atraso}:all=1[fx];"
                        "[aj][fx]amix=inputs=2:duration=first:normalize=0[am]")
            fim_audio = "[am]"
        else:
            fim_audio = "[aj]"
        filtros += f";{fim_audio}{_audio_final(amostras, False, False)}[a]"
        return topo + entradas + ["-filter_complex", filtros, "-map", "[v]",
                                  *_saida_video(ctx["cod_args"], fps, n, mp4), "-map", "[a]", "-vn",
                                  "-c:a", "pcm_f32le", str(wav)]  # fmt: skip
    if peca["tipo"] == "final":  # o fim do ultimo momento some enquanto o outro aparece
        j, dur = peca["j"], n / fps
        esc, selo = _escala(L, A, fps), f"selo_ep{int(peca['ep']):03d}.ass"
        som_b = f"[1:a]{_ganho(peca.get('ganho_b'))}aresample={TAXA},aformat=channel_layouts=stereo,apad," if peca[
            "tem_audio"] else f"anullsrc=r={TAXA}:cl=stereo,"  # fmt: skip
        filtros = (f"[0:v]trim=duration={j:.4f},setpts=PTS-STARTPTS,{esc},subtitles={selo},format=yuv420p[va];"
                   f"[1:v]setpts=PTS-STARTPTS,{esc},tpad=stop_mode=clone:stop_duration=1[vb];"
                   f"[va][vb]xfade=transition=fade:duration={j:.3f}:offset=0[v];"
                   f"[0:a]atrim=duration={j:.4f},asetpts=PTS-STARTPTS,{_ganho(peca.get('ganho_a'))}aresample={TAXA},"
                   f"aformat=channel_layouts=stereo,afade=t=out:st=0:d={j:.3f}[aa];"
                   f"{som_b}atrim=duration={float(dur):.4f},afade=t=in:st=0:d={j:.3f}[ab];"
                   f"[ab][aa]amix=inputs=2:duration=first:normalize=0,{_audio_final(amostras, False, True)}[a]")  # fmt: skip
        return topo + ["-ss", f"{peca['a']:.6f}", "-t", f"{j + 1:.3f}", "-i", peca["video_a"], "-i", peca["outro"],
                       "-filter_complex", filtros, "-map", "[v]", *_saida_video(ctx["cod_args"], fps, n, mp4),
                       "-map", "[a]", "-vn", "-c:a", "pcm_f32le", str(wav)]  # fmt: skip
    # cartela: o 1o quadro do bloco (extraido antes em <base>.png) parado, desfocado, com o texto
    from videos_longos import transicoes

    legenda = base.with_suffix(".ass").name
    filtros = transicoes.filtro_cartela(L, A, n, fps, ctx["ident"], legenda)
    entradas = ["-loop", "1", "-framerate", str(fps), "-t", f"{peca['dur'] + 0.5:.3f}", "-i",
                base.with_suffix(".png").name, "-f", "lavfi", "-t", f"{peca['dur'] + 0.5:.3f}", "-i",
                f"anullsrc=r={TAXA}:cl=stereo"]  # fmt: skip
    som = ctx.get("som")
    if som:
        entradas += ["-i", str(som[0])]
        filtros += (f";[2:a]aresample={TAXA},volume={som[1]:.2f}dB[fx];"
                    "[1:a][fx]amix=inputs=2:duration=first:normalize=0[am]")
        fim_audio = "[am]"
    else:
        fim_audio = "[1:a]"
    filtros += f";{fim_audio}{_audio_final(amostras, False, True)}[a]"
    return topo + entradas + ["-filter_complex", filtros, "-map", "[v]", *_saida_video(ctx["cod_args"], fps, n, mp4),
                              "-map", "[a]", "-vn", "-c:a", "pcm_f32le", str(wav)]  # fmt: skip


def _quadro_da_cartela(ffmpeg: str, peca: dict, base: Path, ctx: dict) -> int:
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{peca['t']:.3f}", "-i",
           peca["video"], "-frames:v", "1", "-vf", _escala(ctx["largura"], ctx["altura"], ctx["fps"]),
           str(base.with_suffix(".png"))]  # fmt: skip
    return _rodar(cmd, base.parent)


def nivelar(ffmpeg: str, pecas: list, temp: Path):
    """Um ganho so por momento (a media em -16 LUFS), igual em todas as pecas dele. As medidas ficam guardadas."""
    from videos_longos import mixagem_longo

    limites = {}
    for p in pecas:
        for i, video, a, b in ([(p["id"], p["video"], p["a"], p["b"])] if p["tipo"] == "trecho" else
                               [(p["id_a"], p["video_a"], p["a"], p["a"] + p["j"]),
                                (p["id_b"], p["video_b"], p["b"], p["b"] + p["j"])] if p["tipo"] == "emenda" else
                               [(p["id_a"], p["video_a"], p["a"], p["a"] + p["j"])]
                               + ([("outro", p["outro"], 0.0, p["dur"])] if p["tem_audio"] else [])
                               if p["tipo"] == "final" else []):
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
        elif p["tipo"] == "final":
            p["ganho_a"], p["ganho_b"] = ganhos[p["id_a"]], ganhos.get("outro", 0)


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
    from autoedit import sinais_audio
    from autoedit.base import PASSO, cache_valido
    from videos_longos.pedido_edicao import carregar_palavras

    pasta = Path(fonte["pasta"])
    som = cache_valido(pasta / "analise" / sinais_audio.nome_arquivo(0.0, None), Path(fonte["video"]),
                       sinais_audio.VERSAO) or {}  # fmt: skip
    return {"palavras": carregar_palavras(pasta), "volume": list(som.get("volume") or []),
            "passo": float(som.get("passo") or PASSO)}  # fmt: skip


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
    if not medida["ok"]:
        avisos.append(f"O volume final ficou em {medida['i']} LUFS (pico {medida['tp']} dBTP), fora do padrão do "
                      "YouTube (-14 LUFS): confira o som.")  # fmt: skip
    if tocou:
        mix.registrar_usadas(serie, plano["janelas"])
    return som, medida, plano["janelas"] if tocou else []


def _contexto(pasta: Path, cod: str | None) -> dict:
    """Tudo o que os videos do kit usam em comum: episodios, sinais, identidade, formato, camera, som."""
    from autoedit import zonas as zn
    from autoedit.base import areas_do_projeto
    from nucleo.video import achar_programa, dimensoes_video
    from videos_longos import editar_episodio as ee
    from videos_longos import outro as outro_mod
    from videos_longos import perfil_serie, roteiro_melhores, transicoes
    from videos_longos.pedido_edicao import fps_fracao
    from videos_longos.serie_melhores import fontes as fontes_da_serie

    cfg = carregar_config()
    roteiro = roteiro_melhores.guardado(pasta)
    if not roteiro or not roteiro.get("ordem"):
        raise RuntimeError("Ainda não tem roteiro: rode a análise da série antes (fazer: analisar).")
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    perfil = perfil_serie.carregar(str(projeto.get("perfil") or projeto.get("serie") or ""))
    if projeto.get("top10") is not None:
        perfil = {**perfil, "top10": bool(projeto["top10"])}
    fontes = {f["ep"]: {**f, "zonas": zn.guardadas(f["pasta"])} for f in fontes_da_serie(pasta)}
    usados = sorted({m["ep"] for m in roteiro["candidatos"] if m["id"] in set(roteiro["ordem"])})
    faltam = [str(fontes[ep]["video"]) if ep in fontes else f"episódio {ep}" for ep in usados
              if ep not in fontes or not Path(fontes[ep]["video"]).exists()]  # fmt: skip
    if faltam:
        raise RuntimeError("Não achei estes vídeos (foram movidos ou apagados?): " + ", ".join(faltam))
    ident = transicoes.identidade(perfil, cfg)
    sinais = {ep: _sinais(fontes[ep]) for ep in usados}
    ffmpeg = achar_programa("ffmpeg")
    primeiro = Path(fontes[usados[0]]["video"])
    largura, altura = dimensoes_video(primeiro)
    fps = fps_fracao(primeiro)
    cod = cod or ("nvenc" if ee.testar_nvenc(ffmpeg) else "x264")
    som, aviso_som = som_de_transicao(sinais, ident)
    cameras = {ep: areas_do_projeto(fontes[ep]["pasta"], cfg)[0] for ep in usados}
    lado = {ep: transicoes.lado_do_selo(c) for ep, c in cameras.items()}  # o selo vai longe da camera do episodio
    temp = pasta / "_temp" / "pecas"
    temp.mkdir(parents=True, exist_ok=True)
    for ep in usados:
        (temp / f"selo_ep{int(ep):03d}.ass").write_text(
            transicoes.ass_selo(ep, 3600 * 6, largura, altura, ident, lado[ep]), encoding="utf-8")
    arq, info, texto, _ = outro_mod.situacao(True)
    print(texto, flush=True)
    outro = {"video": arq, "duracao": info["duracao"], "tem_audio": info["tem_audio"]} if arq and info else None
    return {"pasta": pasta, "cfg": cfg, "roteiro": roteiro, "projeto": projeto, "perfil": perfil, "fontes": fontes,
            "ident": ident, "sinais": sinais, "ffmpeg": ffmpeg, "largura": largura, "altura": altura, "fps": fps,
            "cod": cod, "som": som, "cameras": cameras, "lado": lado, "temp": temp, "outro": outro,
            "cod_args": ee.args_video(cod), "serie": str(projeto.get("serie") or pasta.name),
            "conf": roteiro_melhores.config_roteiro(cfg, perfil),
            "textos": {ep: imagem_melhores.palavras_com_texto(fontes[ep]["pasta"]) for ep in usados},
            "avisos": ([aviso_som] if aviso_som else []) + ([] if outro else [texto.strip(" ⚠")])}  # fmt: skip


def _renderizar(pecas: list, bases: list, c: dict, nome: str):
    """Renderiza as pecas que faltam (as prontas ficam de uma vez para a outra)."""
    from videos_longos import editar_episodio as ee
    from videos_longos import transicoes

    ffmpeg, temp, L, A = c["ffmpeg"], c["temp"], c["largura"], c["altura"]
    total, feitas, trava = len(pecas), [0], threading.Lock()

    def uma(k: int) -> int:
        p, base, r = pecas[k], bases[k], 0
        ok = base.with_suffix(".ok")
        if not (ok.exists() and base.with_suffix(".mp4").exists() and base.with_suffix(".wav").exists()):
            if p["tipo"] == "cartela":
                base.with_suffix(".ass").write_text(
                    transicoes.ass_cartela(p["texto"], p["dur"], L, A, c["ident"]), encoding="utf-8")
                r = _quadro_da_cartela(ffmpeg, p, base, c)
                if r != 0:
                    return r
            if p.get("textos"):
                (temp / f"{base.name}_t.ass").write_text(
                    imagem_melhores.ass_textos(p["textos"], L, A, c["ident"], c["lado"][p["ep"]]), encoding="utf-8")
            r = _rodar(comando(p, ffmpeg, base, c), temp)
            if r != 0 and c["cod"] == "nvenc":
                print(f"\n   [AVISO] a placa de vídeo falhou na peça {k + 1}; tentando no processador...", flush=True)
                r = _rodar(comando(p, ffmpeg, base, {**c, "cod_args": ee.args_video("x264")}), temp)
            if r == 0:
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


def _um_video(v: dict, c: dict) -> tuple:
    """Um video do kit (completo, parte ou Top 10), do plano ao .mp4. (dados para o melhores.json, pecas usadas)."""
    from videos_longos import editar_episodio as ee
    from videos_longos import mixagem_longo
    from videos_longos.pedido_edicao import metadados_capitulos

    roteiro, avisos, fps = v["roteiro"], [], c["fps"]
    pecas = planejar(roteiro, c["fontes"], c["ident"], c["cfg"], c["sinais"], v["cartelas"], c["outro"])
    nivelar(c["ffmpeg"], pecas, c["temp"])
    inicios = tempos_das_pecas(pecas, fps)
    efeitos = imagem_melhores.enfeitar(pecas, inicios, roteiro, c["cfg"], c["conf"], c["perfil"], c["cameras"],
                                       c["textos"])  # fmt: skip
    extra = {"l": c["largura"], "a": c["altura"], "fps": str(fps), "cod": c["cod"], "ident": c["ident"],
             "som": [str(c["som"][0]), c["som"][1]] if c["som"] else None}  # fmt: skip
    bases = [c["temp"] / chave(p, {**extra, "lado": c["lado"][p["ep"]]}) for p in pecas]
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
    temp_saida.replace(saida)
    linhas = mixagem_longo.mapa(pecas, inicios)
    legendas, mais = imagem_melhores.gravar_legendas(saida, mixagem_longo.palavras_no_video(linhas, c["textos"]),
                                                     str(c["perfil"].get("jogo") or c["serie"]), c["cfg"])  # fmt: skip
    momentos = []
    for t0, t1, i, ep, *_ in linhas:
        if momentos and momentos[-1]["id"] == i:
            momentos[-1]["fim_video"] = round(t1, 2)
        else:
            momentos.append({"id": i, "ep": ep, "inicio_video": round(t0, 2), "fim_video": round(t1, 2)})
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
    aprendizado_serie.registrar(c["roteiro"], c["serie"], c["perfil"])  # o que saiu e entrou na revisao
    n_shorts, projetos = kit_serie.sugerir_shorts(pasta, c["roteiro"], c["fontes"], c["cfg"])
    saida = {"videos": prontos, "avisos": c["avisos"] + [f"{v['rotulo']}: {a}" for v in prontos for a in v["avisos"]],
             "shorts": {"novos": n_shorts, "projetos": projetos}, "assinatura": assinatura_do_roteiro(c["roteiro"]),
             "gerado_em": datetime.now().isoformat(timespec="seconds"),
             "thumbs": kit_serie.thumbs(pasta, c["roteiro"], c["fontes"], prontos[0]["titulo"])}  # fmt: skip
    gravar_json(pasta / ARQ_FINAL, saida)
    return saida


def assinatura_do_roteiro(roteiro: dict) -> str:
    """Muda quando a revisao mexe no que aparece no video (a tela avisa "mudou depois de gerar")."""
    por_id = {m["id"]: [m["inicio"], m["fim"]] for m in roteiro.get("candidatos") or []}
    partes = [[[i, por_id.get(i)] for i in roteiro.get("ordem") or []],
              *(roteiro.get(k) for k in ("blocos", "efeitos", "musica", "top10", "titulo", "partes"))]  # fmt: skip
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
