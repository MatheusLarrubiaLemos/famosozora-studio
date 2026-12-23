# Montagem do Short no ffmpeg: abertura + corte + final borrado, musica de fundo, efeitos sonoros e codificador.
# Audio: a musica abaixa sozinha quando alguem fala (ducking), entra e sai com fade, e se for menor que o Short
# repete com crossfade (sem "pulo" na emenda). Os efeitos entram no tempo certo, cada um com o seu volume.
# Tudo roda no processador (filtros de audio do ffmpeg): nao precisa de placa de video.
import math
import subprocess
from fractions import Fraction

from nucleo import codificador, efeitos_video
from nucleo.comum import config_compartilhada
from nucleo.video import ALT, LARG, SEM_JANELA, filtro_layout, misturar, nvenc_funciona, som_no_tempo

CFG = config_compartilhada()


def args_video(cod: str) -> list:
    """'nvenc' = placa de video NVIDIA (rapido); 'qsv' = placa Intel; 'x264' = processador."""
    if cod == "qsv":
        return codificador.args_qsv(CFG["qualidade_crf"], "medium", CFG, "shorts")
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
            str(int(CFG["qualidade_crf"]) + 1),
            "-b:v",
            "0",
            "-profile:v",
            "high",
        ]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", str(CFG["qualidade_crf"])]


def testar_nvenc(ffmpeg) -> bool:
    return nvenc_funciona(ffmpeg, CFG, args_video("nvenc"), "1080x1920")


def escolher_codificador(ffmpeg) -> str:
    """Devolve "nvenc", "qsv" ou "x264", cada um so depois de funcionar de verdade no tamanho do Short."""
    return codificador.escolher(ffmpeg, CFG, args_video, "1080x1920", "shorts", nvenc=lambda: testar_nvenc(ffmpeg))


def duracao_transicao() -> float:
    if str(CFG.get("transicao", "fade")).lower() in ("nenhuma", "corte", "off", "false"):
        return 0.0
    return max(0.0, min(1.0, float(CFG.get("duracao_transicao", 0.45))))


FADE_EMENDA = 0.015  # fade de audio em cada emenda de um pedaco cortado dentro do Short (tira o estalo)


def pecas_mantidas(internos, total_bruto: float) -> list:
    """[(a, b)] relativos ao inicio do corte que FICAM (o contrario dos 'internos', ate o fim do final)."""
    out, pos = [], 0.0
    for a, b in sorted(internos):
        if a > pos + 0.01:
            out.append((pos, a))
        pos = max(pos, b)
    if total_bruto > pos + 0.01:
        out.append((pos, total_bruto))
    return out


def _filtros_internos(entrada_v: str, entrada_a: str, pecas: list, fps) -> list:
    """Tira os pedacos cortados dentro do Short: corta cada pedaco que fica (trim exato) e junta (concat)."""
    n = len(pecas)
    f = [f"{entrada_v}split={n}" + "".join(f"[iv{k}]" for k in range(n)),
         f"{entrada_a}asplit={n}" + "".join(f"[ia{k}]" for k in range(n))]  # fmt: skip
    for k, (a, b) in enumerate(pecas):
        d = b - a
        f.append(f"[iv{k}]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[pv{k}]")
        f.append(f"[ia{k}]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS,"
                 f"afade=t=in:st=0:d={FADE_EMENDA},afade=t=out:st={max(0.0, d - FADE_EMENDA):.3f}:d={FADE_EMENDA}"
                 f"[pa{k}]")  # fmt: skip
    f.append("".join(f"[pv{k}][pa{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=1[int_v][int_a]")
    return f


def _enquadrar(trechos, camera, src_w, src_h, entrada, sufixo, fps) -> str:
    """A imagem 9:16 de um pedaco do video (o corte ou o gancho), sem o rotulo de saida. trechos = os enquadramentos no
    tempo (plano_visual.enquadrar), trocados em corte seco; vazio = o layout das configuracoes, do comeco ao fim.
    As trocas sao contadas em quadros e o som nem passa por aqui: nada sai do lugar."""
    if not trechos:
        return filtro_layout(CFG, src_w, src_h, LARG, ALT, entrada, sufixo) + f",setsar=1,format=yuv420p,fps={fps}"
    taxa = Fraction(str(fps))
    normal = f",setsar=1,format=yuv420p,setpts=N*{taxa.denominator}/{taxa.numerator}/TB,fps={fps}"

    def layout(q, de_onde, s):
        jeito = {"reacao": "camera"}.get(q["jeito"], q["jeito"])
        cfg = {**CFG, "layout": jeito, "camera_area": camera, "gameplay_area": q["janela"], "jogo_inteiro": q["inteira"]}
        return filtro_layout(cfg, src_w, src_h, LARG, ALT, de_onde, s)

    f = f"[{entrada}]fps=fps={fps}:start_time=0"
    if len(trechos) == 1:
        return f"{f}[q{sufixo}];" + layout(trechos[0], f"q{sufixo}", sufixo) + normal
    nomes = [f"{sufixo}{k}" for k in range(len(trechos))]
    f += f",split={len(nomes)}" + "".join(f"[q{n}]" for n in nomes)
    for q, n in zip(trechos, nomes):
        fim = "" if q is trechos[-1] else f":end_frame={round(q['b'] * taxa)}"
        f += f";[q{n}]trim=start_frame={round(q['a'] * taxa)}{fim},setpts=PTS-STARTPTS[t{n}];"
        f += layout(q, f"t{n}", n) + f",setsar=1,format=yuv420p[r{n}]"
    return f + ";" + "".join(f"[r{n}]" for n in nomes) + f"concat=n={len(nomes)}:v=1:a=0" + normal


def _filtros_video_e_audio(src_w, src_h, ini_abertura, ini_corte, abertura, dur, final, fps, internos=None, fusao=None,
                           quadros=None, camera=None):  # fmt: skip
    """Enquadramento 9:16 e audio do corte e da abertura, e a transicao entre os dois.
    internos = [(a, b)] relativos ao inicio do corte que saem (editor do Short); dur ja vem sem eles.
    fusao = segundos da mistura entre a abertura e o corte (None = a do config).
    quadros = o enquadramento no tempo (plano_visual.enquadrar); sem ele, o layout das configuracoes.
    Devolve (filtros, T): T = instante em que o corte termina e comeca o final."""
    f = []
    quadros = quadros or {}
    do_corte = _enquadrar(quadros.get("corte"), camera, src_w, src_h, f"{ini_corte}:v", "M", fps)
    dm = dur + final
    D = (duracao_transicao() if fusao is None else fusao) if abertura else 0.0
    tipo = str(CFG.get("transicao", "fade")).lower()
    tipo = "fade" if tipo in ("", "suave", "auto") else tipo
    if internos:
        bruto = dm + sum(b - a for a, b in internos)
        f.append(do_corte + ",setpts=PTS-STARTPTS[brutoM_v]")
        f.append(f"[{ini_corte}:a:0]{som_no_tempo(48000)},aformat=sample_fmts=fltp:channel_layouts=stereo,apad,"
                 f"atrim=0:{bruto:.3f},asetpts=PTS-STARTPTS[brutoM_a]")  # fmt: skip
        f += _filtros_internos("[brutoM_v]", "[brutoM_a]", pecas_mantidas(internos, bruto), fps)
        f.append(f"[int_v]trim=duration={dm:.3f},setpts=PTS-STARTPTS,settb=AVTB[segM_v]")
        f.append(f"[int_a]apad,atrim=0:{dm:.3f},asetpts=PTS-STARTPTS[segM_a]")
    else:
        f.append(do_corte + f",trim=duration={dm:.3f},setpts=PTS-STARTPTS,settb=AVTB[segM_v]")
        f.append(
            f"[{ini_corte}:a:0]{som_no_tempo(48000)},aformat=sample_fmts=fltp:channel_layouts=stereo,apad,"
            f"atrim=0:{dm:.3f},asetpts=PTS-STARTPTS[segM_a]"
        )
    if not abertura:
        f.append("[segM_v]null[vc]")
        f.append("[segM_a]anull[ac]")
        return f, dur
    a_ini, a_dur = abertura
    do_gancho = [quadros["abertura"]] if quadros.get("abertura") else None
    f.append(_enquadrar(do_gancho, camera, src_w, src_h, f"{ini_abertura}:v", "A", fps)
             + f",trim=duration={a_dur:.3f},setpts=PTS-STARTPTS,settb=AVTB[segA_v]")  # fmt: skip
    f.append(
        f"[{ini_abertura}:a:0]{som_no_tempo(48000)},aformat=sample_fmts=fltp:channel_layouts=stereo,apad,"
        f"atrim=0:{a_dur:.3f},asetpts=PTS-STARTPTS[segA_a]"
    )
    if D > 0:  # transicao suave: uma cena se mistura na outra (antes era um flash branco)
        f.append(f"[segA_v][segM_v]xfade=transition={tipo}:duration={D:.3f}:offset={a_dur - D:.3f}[vc]")
        f.append(f"[segA_a][segM_a]acrossfade=d={D:.3f}:c1=qsin:c2=qsin[ac]")
    else:
        f.append("[segA_v][segA_a][segM_v][segM_a]concat=n=2:v=1:a=1[vc][ac]")
    return f, a_dur + dur - D


def _filtros_dos_efeitos(paradas, efeitos, fps) -> tuple:
    """A imagem que para (com o som do video parado junto) e os efeitos por cima da montagem, antes da legenda.
    paradas = [(quando, segundos)], no tempo do Short ja com as paradas de antes; efeitos = plano_visual.efeitos_no_short.
    Tudo contado em quadros inteiros: a imagem e o som ganham exatamente o mesmo tempo. Devolve (filtros, video, audio)."""
    f, v, a, taxa = [], "vc", "ac", Fraction(str(fps))
    for k, (quando, segundos) in enumerate(paradas or []):
        q, n = round(quando * taxa), round(segundos * taxa)
        if q < 1 or n < 1:
            continue
        antes, parado = round(q * 48000 / taxa), round((q + n) * 48000 / taxa)
        f.append(efeitos_video.congelar(v, f"vc{k}", float((q - Fraction(1, 2)) / taxa), float(n / taxa) - 0.0005, fps,
                                        f"cg{k}"))  # fmt: skip
        f.append(f"[{a}]asplit[ap{k}][aq{k}];[ap{k}]atrim=end_sample={antes},afade=t=out:st="
                 f"{max(0.0, antes / 48000 - FADE_EMENDA):.4f}:d={FADE_EMENDA},apad,atrim=end_sample={parado}[ar{k}];"
                 f"[aq{k}]atrim=start_sample={antes},asetpts=PTS-STARTPTS,afade=t=in:st=0:d={FADE_EMENDA}[as{k}];"
                 f"[ar{k}][as{k}]concat=n=2:v=0:a=1[ac{k}]")  # fmt: skip
        v, a = f"vc{k}", f"ac{k}"
    if efeitos:
        f.append(efeitos_video.grafo(v, "vfx", efeitos, LARG, ALT, fps, "fx"))
        v = "vfx"
    return f, f"[{v}]", f"[{a}]"


def _filtros_censura(calar, bip: bool, total: float, entrada: str = "[ac]"):
    """Censura no audio: cala (ou troca por um bip) os trechos das palavras censuradas.
    Devolve (filtros, nome do audio que segue adiante)."""
    if not calar:
        return [], entrada
    quando = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in calar)
    f = [f"{entrada}volume=0:enable='{quando}'[ac_calado]"]
    if not bip:
        return f, "[ac_calado]"
    f.append(
        "sine=frequency=1000:sample_rate=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"  # o tom sai baixo (1/8): por isso o volume 1.5
        f"volume=1.5,volume=0:enable='not({quando})'[bip]"
    )
    f.append(misturar(["[ac_calado]", "[bip]"], round(total * 48000)) + "[ac_bip]")
    return f, "[ac_bip]"


def _filtros_final_e_legenda(final: float, T: float, voz_base: str, legenda: str, entrada: str = "[vc]"):
    """Final borrado (a partir de T) e a legenda por cima. Devolve (filtros, audio da voz)."""
    if final > 0:
        f = [
            f"{entrada}split=2[vn][vb];"
            f"[vb]boxblur=24:3:enable='gte(t,{T - 0.2:.3f})',eq=brightness=-0.12,"
            f"format=yuva420p,fade=t=in:st={T:.3f}:d=0.6:alpha=1[vbf];"
            f"[vn][vbf]overlay=format=auto[vo]"
        ]
        voz = f"{voz_base}afade=t=out:st={T:.3f}:d=0.9"
    else:
        f = [f"{entrada}null[vo]"]
        voz = f"{voz_base}anull"
    f.append(f"[vo]subtitles={legenda},format=yuv420p[v]")
    return f, voz


CROSSFADE = 1.5  # segundos de mistura na emenda da musica (e na troca de musica)
MUSICA_CURTA = 4.0  # musica menor que isso: so repete, sem crossfade


def volumes_musica(volume=None):
    """(volume durante o corte, volume no final). volume None = o do config.json; o final sobe na mesma proporcao."""
    base, final = float(CFG["volume_musica"]), float(CFG["volume_musica_final"])
    if volume is None:
        return base, final
    v = max(0.0, float(volume))
    return v, (final * v / base) if base > 0 else final


def _formato(entrada: str) -> str:
    return f"[{entrada}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"


def tamanho_da_faixa(faixas: list, i: int, total: float) -> float:
    """Quanto a faixa i toca: ate a proxima troca (mais o crossfade) ou ate o fim do Short."""
    ini = faixas[i]["inicio"]
    prox = faixas[i + 1]["inicio"] if i + 1 < len(faixas) else None
    L = (prox - ini + CROSSFADE) if prox is not None else (total - ini)
    return max(0.1, min(L, total - ini))


def copias_da_faixa(fx: dict, L: float) -> int:
    """Quantas vezes a musica entra emendada (com crossfade) para cobrir L segundos."""
    dur = fx.get("dur") or 0
    if dur < MUSICA_CURTA or dur >= L:
        return 1
    return min(40, math.ceil((L - CROSSFADE) / (dur - CROSSFADE)))


def _filtros_faixas(faixas: list, total: float) -> list:
    """Cada faixa de musica (a principal e as trocas) cobre o seu pedaco do Short; viram [musbruta].
    faixa = {"entradas": [n, ...] (o mesmo arquivo aberto uma vez por repeticao), "inicio": s, "dur": duracao}
    (o ffmpeg nao consegue emendar com crossfade copias de uma entrada so: por isso o arquivo entra varias vezes)"""
    f, saidas = [], []
    for i, fx in enumerate(faixas):
        ini = fx["inicio"]
        prox = faixas[i + 1]["inicio"] if i + 1 < len(faixas) else None
        L = tamanho_da_faixa(faixas, i, total)
        if len(fx["entradas"]) > 1:
            nomes = [f"m{i}_{k}" for k in range(len(fx["entradas"]))]
            for e, n in zip(fx["entradas"], nomes):
                f.append(_formato(e) + f"[{n}]")
            atual = nomes[0]
            for k, n in enumerate(nomes[1:], 1):
                f.append(f"[{atual}][{n}]acrossfade=d={CROSSFADE}:c1=qsin:c2=qsin[m{i}_x{k}]")
                atual = f"m{i}_x{k}"
            f.append(f"[{atual}]anull[m{i}_cheia]")
        else:
            f.append(_formato(fx["entradas"][0]) + f"[m{i}_cheia]")
        entra = 1.0 if i == 0 else CROSSFADE
        sai = f",afade=t=out:st={max(0.0, L - CROSSFADE):.3f}:d={CROSSFADE}" if prox is not None else ""
        atraso = int(round(ini * 1000))
        f.append(
            f"[m{i}_cheia]atrim=0:{L:.3f},asetpts=PTS-STARTPTS,afade=t=in:st=0:d={entra}{sai}"
            + (f",adelay={atraso}|{atraso}" if atraso > 0 else "")
            + f"[m{i}]"
        )
        saidas.append(f"[m{i}]")
    if len(saidas) == 1:
        f.append(f"{saidas[0]}apad,atrim=0:{total:.3f}[musbruta]")
    else:
        f.append(misturar(saidas, round(total * 48000)) + "[musbruta]")
    return f


def _filtros_efeitos(efeitos: list) -> tuple:
    """Cada efeito no seu tempo, com o seu volume. efeito = {"entrada": n, "tempo": s, "volume": v}."""
    f, nomes = [], []
    for j, e in enumerate(efeitos):
        atraso = int(round(max(0.0, e["tempo"]) * 1000))
        f.append(
            _formato(e["entrada"]) + f",volume={max(0.0, float(e['volume'])):.3f}"
            + (f",adelay={atraso}|{atraso}" if atraso > 0 else "") + f"[e{j}]"
        )  # fmt: skip
        nomes.append(f"[e{j}]")
    return f, nomes


def _volume_nas_pausas(pausas) -> str:
    """Conta do volume da musica nos efeitos que mandam ela parar ou abaixar (audio_short.pausas_da_musica)."""
    return "".join(
        f"*(1-{1 - fica:.3f}*min(clip((t-{a:.3f})/{desce:.3f},0,1),clip(({b + volta:.3f}-t)/{volta:.3f},0,1)))"
        for a, b, fica, desce, volta in pausas or []
    )


def _filtros_audio_final(voz: str, faixas: list, volume, efeitos: list, total: float, T: float, pausas=None,
                         limitar=True) -> list:  # fmt: skip
    """Voz + musica (que abaixa quando alguem fala, para quando um efeito manda e sobe no final) + efeitos -> [a].
    limitar=False = o volume ainda vai ser acertado depois (juntar_som): nada de cortar os picos aqui."""
    if not faixas and not efeitos:
        return [voz + "[a]"]
    f = [voz + (",asplit=2[voz][sc]" if faixas else "[voz]")]
    mix = ["[voz]"]
    if faixas:
        vb, vf = volumes_musica(volume)
        f += _filtros_faixas(faixas, total)
        para = f"volume='1{_volume_nas_pausas(pausas)}':eval=frame," if pausas else ""
        f.append(
            f"[musbruta]volume='{vb:.3f}+({vf:.3f}-{vb:.3f})*clip((t-{T:.3f})/0.8,0,1)':eval=frame,{para}"
            f"afade=t=out:st={max(0.0, total - 1.2):.3f}:d=1.2[mus]"
        )
        # ducking: a musica abaixa quando tem fala (mais forte que na 1.3.0, que quase nao abaixava com voz baixa)
        limiar, forca = float(CFG.get("ducking_limiar", 0.015)), float(CFG.get("ducking_forca", 10))
        f.append(f"[mus][sc]sidechaincompress=threshold={limiar}:ratio={forca}:attack=15:release=400[musd]")
        mix.append("[musd]")
    ef, nomes = _filtros_efeitos(efeitos)
    f += ef
    mix += nomes
    f.append(f"{misturar(mix, round(total * 48000))}{',alimiter=limit=0.97' if limitar else ''}[a]")
    return f


def montar_comando(
    ffmpeg,
    video,
    src_w,
    src_h,
    ini,
    dur,
    abertura,
    final,
    musica,
    total,
    saida_tmp,
    cod="x264",
    fps="30",
    legenda="temp_legenda.ass",
    calar=None,
    bip=False,
    audio=None,
    internos=None,
    velocidade=1.0,
    fusao=None,
    fim_seco=0.0,
    quadros=None,
    camera=None,
    paradas=None,
    efeitos_da_imagem=None,
    som=None,
):
    """Comando completo do ffmpeg para um Short: entradas, filtros (imagem, audio, censura, final,
    legenda, musica e efeitos) e a saida.
    audio = {"faixas": [{"arquivo", "inicio", "dur"}], "volume": v ou None, "efeitos": [{"arquivo", "tempo", "volume"}]}
    (musica = um arquivo so, do jeito antigo: vira uma faixa desde o inicio).
    velocidade > 1 = o Short pronto (ja com legenda, musica e efeitos) e acelerado para caber no tamanho maximo
    (shorts/duracao.py): tudo anda junto, entao legenda e som continuam no lugar.
    fusao = segundos da mistura entre a abertura e o corte (None = a do config). fim_seco = o Short acaba junto com o corte:
    o som todo abaixa nestes ultimos segundos (0,12), so para nao dar estalo. quadros = o que aparece em cada momento
    (plano_visual.enquadrar), com a camera [x, y, w, h] do projeto. paradas e efeitos_da_imagem: _filtros_dos_efeitos.
    som = arquivo .wav: a imagem sai sozinha em saida_tmp e o som inteiro, sem perda, nele (depois: juntar_som)."""
    if audio is None:
        audio = {"faixas": [{"arquivo": musica, "inicio": 0.0, "dur": None}] if musica else [], "volume": None}
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-stats", "-y"]
    entradas = 0
    ini_abertura = None
    if abertura:
        a_ini, a_dur = abertura
        cmd += ["-ss", f"{a_ini:.3f}", "-t", f"{a_dur + 0.5:.3f}", "-i", str(video)]
        ini_abertura, entradas = entradas, entradas + 1
    sai = sum(b - a for a, b in internos or [])
    cmd += ["-ss", f"{ini:.3f}", "-t", f"{dur + sai + final + 0.5:.3f}", "-i", str(video)]
    ini_corte, entradas = entradas, entradas + 1
    faixas, efeitos = [], []
    lista = audio.get("faixas") or []
    for i, fx in enumerate(lista):
        copias = copias_da_faixa(fx, tamanho_da_faixa(lista, i, total))
        repetir = (fx.get("dur") or 0) < MUSICA_CURTA  # curta ou sem duracao: o ffmpeg repete sozinho, sem crossfade
        cmd += (["-stream_loop", "-1"] if repetir else []) + ["-i", str(fx["arquivo"])]
        for _ in range(copias - 1):
            cmd += ["-i", str(fx["arquivo"])]
        faixas.append({**fx, "entradas": list(range(entradas, entradas + copias))})
        entradas += copias
    for e in audio.get("efeitos") or []:
        if 0 <= e["tempo"] < total:
            cmd += ["-i", str(e["arquivo"])]
            efeitos.append({**e, "entrada": entradas})
            entradas += 1

    f, T = _filtros_video_e_audio(src_w, src_h, ini_abertura, ini_corte, abertura, dur, final, fps, internos, fusao,
                                  quadros, camera)  # fmt: skip
    na_imagem, video_pronto, som_pronto = _filtros_dos_efeitos(paradas, efeitos_da_imagem, fps)
    T += sum(segundos for _, segundos in paradas or [])
    censura, voz_base = _filtros_censura(calar, bip, T + final, som_pronto)
    final_legenda, voz = _filtros_final_e_legenda(final, T, voz_base, legenda, video_pronto)
    f += na_imagem + censura + final_legenda + _filtros_audio_final(voz, faixas, audio.get("volume"), efeitos, total, T,
                                                                audio.get("pausas"), not som)  # fmt: skip

    saida_v, saida_a, dura = "[v]", "[a]", total
    if fim_seco > 0:
        f.append(f"[a]afade=t=out:st={max(0.0, total - fim_seco):.3f}:d={fim_seco:.3f}[aseco]")
        saida_a = "[aseco]"
    if velocidade and velocidade > 1.0001:
        f.append(f"[v]setpts=PTS/{velocidade:.4f}[vrapido]")
        f.append(f"{saida_a}atempo={velocidade:.4f}[arapido]")  # atempo: acelera sem a voz ficar fina
        saida_v, saida_a, dura = "[vrapido]", "[arapido]", total / velocidade
    if som:  # as duas trilhas com o mesmo tamanho, em quadros inteiros
        dura = float(round(dura * Fraction(str(fps))) / Fraction(str(fps)))
        return cmd + ["-filter_complex", ";".join(f), "-map", saida_v, *args_video(cod), "-an", "-t", f"{dura:.6f}",
                      str(saida_tmp), "-map", saida_a, "-vn", "-c:a", "pcm_f32le", "-t", f"{dura:.6f}", str(som)]  # fmt: skip
    cmd += ["-filter_complex", ";".join(f), "-map", saida_v, "-map", saida_a, *args_video(cod),
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", f"{dura:.3f}", str(saida_tmp)]  # fmt: skip
    return cmd


# ------------------------------------------------------------------ o volume do Short pronto
def juntar_som(ffmpeg, imagem, som, saida) -> dict | None:
    """Acerta o volume do som inteiro (o mesmo padrao do video longo: -14 LUFS, pico de no maximo -1,5 dB) e junta com a
    imagem, que so e copiada. E UM ganho para o Short todo: o grito continua mais alto que a fala. Devolve a medida
    {"i", "tp", "ok"}; sem conseguir medir, o som vai como estava ({}). None = nao deu para juntar."""
    from videos_longos import mixagem_longo as mix

    pronto, medida = som.with_suffix(".m4a"), {}
    try:
        medida = mix.finalizar(ffmpeg, ["-i", str(som)], None, pronto, *mix.config_final(CFG))
    except (RuntimeError, OSError) as e:
        print(f"   [AVISO] nao consegui acertar o volume ({e}); o som vai como estava.")
    copiar = ["-c:a", "copy"] if medida else ["-af", "alimiter=limit=0.97", "-c:a", "aac", "-b:a", "192k"]
    r = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(imagem), "-i",
                        str(pronto if medida else som), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", *copiar,
                        "-movflags", "+faststart", str(saida)], creationflags=SEM_JANELA)  # fmt: skip
    return medida if r.returncode == 0 else None


# ------------------------------------------------------------------ conferir o video pronto
COMECO = 0.5  # segundos do comeco que sao conferidos: e o que decide se quem desliza o feed para


def quadros_do_comeco(ffmpeg, arquivo):
    """Os quadros do primeiro meio segundo do Short pronto, pequenos (54x96) e em cinza."""
    import numpy as np

    r = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(arquivo), "-t", str(COMECO), "-an",
                        "-vf", "scale=54:96,format=gray", "-f", "rawvideo", "-"],
                       capture_output=True, creationflags=SEM_JANELA)  # fmt: skip
    dados = np.frombuffer(r.stdout, np.uint8)
    return dados[: len(dados) // (96 * 54) * (96 * 54)].reshape(-1, 96, 54).astype(float)


def julgar_comeco(quadros) -> list:
    """O que esta ruim no comeco do Short, em frases para o dono ([] = tudo certo): quadro 0 preto, liso (tela de carregamento)
    ou ainda aparecendo aos poucos. O texto e a legenda ocupam pouco da tela e nao mudam a conta."""
    import numpy as np

    if not len(quadros):
        return ["Não consegui conferir o começo do Short."]

    def parecido(q, com, folga):
        return float((np.abs(q - com) <= folga).mean())

    zero, ultimo = quadros[0], quadros[-1]
    if parecido(zero, 16, 14) > 0.75:
        return ["O Short começa numa tela preta: comece o corte um pouco depois."]
    if parecido(zero, float(np.median(zero)), 5) > 0.75:
        return ["O Short começa numa tela lisa, sem nada acontecendo: comece o corte um pouco depois."]
    junto = float(np.corrcoef(zero.ravel(), ultimo.ravel())[0, 1]) if zero.std() > 1 and ultimo.std() > 1 else 0.0
    if junto > 0.8 and zero.std() < 0.6 * ultimo.std():
        return ["O começo do Short ainda está aparecendo aos poucos: comece o corte um pouco depois."]
    return []
