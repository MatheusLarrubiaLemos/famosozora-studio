# Audio de cada Short: monta a sugestao (musica do clima e os efeitos e trocas de musica do Claude) e transforma
# a edicao que vale (a sua ou a sugestao) na lista de arquivos e tempos que a mixagem do ffmpeg usa.
import re
import subprocess

from nucleo.comum import config_compartilhada
from nucleo.video import SEM_JANELA, achar_programa, duracao_video, misturar, som_no_tempo
from shorts import biblioteca
from shorts.cortes import clima_do, sons_do
from shorts.edicao import normalizar, vazia

CFG = config_compartilhada()
_DURACOES = {}


def duracao_arquivo(arquivo) -> float:
    chave = str(arquivo)
    if chave not in _DURACOES:
        _DURACOES[chave] = duracao_video(arquivo)
    return _DURACOES[chave]


def maximo_de_efeitos() -> int:
    try:
        return max(0, int(CFG.get("maximo_efeitos", 3)))
    except (TypeError, ValueError):
        return 3


def no_corte(t: float, m: dict) -> float:
    """Segundos desde o comeco do corte no video original -> segundos no corte montado: sem os pedacos cortados dentro dele
    ("internos") e com o tempo em que a imagem para ("congela", o efeito de congelar)."""
    saiu = sum(min(b, t) - a for a, b in m.get("internos") or [] if a < t)
    parou = sum(d for c, d in m.get("congela") or [] if c < t - 0.001)
    return t - saiu + parou


def _no_original(u: float, m: dict) -> float:
    """O contrario de no_corte: segundos no corte montado -> segundos desde o comeco dele no video original."""
    internos = sorted(m.get("internos") or [])
    for c, d in sorted(m.get("congela") or []):
        parada = c - sum(min(b, c) - a for a, b in internos if a < c)
        if u > parada:
            u -= min(d, u - parada)
    for a, b in internos:
        if u >= a:
            u += b - a
    return u


def tempo_no_short(t: float, m: dict):
    """Tempo do video original -> tempo do Short (com a abertura na frente). None se cai fora do Short.
    Se o momento esta no corte, vale o corte (a abertura costuma repetir um momento do proprio corte)."""
    abertura, D = m.get("abertura"), m.get("D", 0.0)
    inicio_do_corte = (abertura[1] - D) if abertura else 0.0
    if m["ini"] <= t < m["fim"]:
        if any(a < t - m["ini"] < b for a, b in m.get("internos") or []):
            return None  # este pedaco foi cortado de dentro do Short
        return round(inicio_do_corte + no_corte(t - m["ini"], m), 3)
    if abertura and abertura[0] <= t < abertura[0] + abertura[1] - D:
        return round(t - abertura[0], 3)
    return None


def _linha_do_tempo(m: dict) -> dict:
    """Onde o corte comeca dentro do Short (depois da abertura), quanto o Short dura, o que saiu de dentro dele e onde a
    imagem para: o editor usa para levar os tempos do Short para o video original e de volta."""
    abertura = m.get("abertura")
    return {"inicio_no_short": round(abertura[1] - m.get("D", 0.0), 3) if abertura else 0.0,
            "total": round(m.get("total") or (m["fim"] - m["ini"]), 3),
            "abertura": abertura[0] if abertura else None,
            **{k: [list(x) for x in m.get(k) or []] for k in ("internos", "congela")}}  # fmt: skip


def mesma_linha_do_tempo(corte: dict, m: dict) -> bool:
    """Os tempos guardados com este "corte" ainda servem para o Short de agora? (o gancho, as paradas e o que saiu de dentro
    dele sao os mesmos)"""
    if corte.get("inicio_no_short") is None:
        return True  # arquivo sem essa anotacao: vale como esta
    agora = _linha_do_tempo(m)
    if (corte.get("congela") or []) != agora["congela"]:
        return False
    if corte.get("internos", agora["internos"]) != agora["internos"]:  # (arquivo antigo nao anota: vale o de agora)
        return False
    pontos = [(corte.get(k), agora[k]) for k in ("inicio_no_short", "abertura")]
    return all(a == b or (a is not None and b is not None and abs(float(a) - float(b)) < 0.02) for a, b in pontos)


def _lugar(t: float, corte: dict) -> dict:
    """O momento do video original que toca no tempo t do Short; se e no gancho (ele costuma repetir um momento do proprio
    corte) e ha quantos segundos a imagem estava parada."""
    no_video = video_do_short(corte, t)
    no_gancho = corte.get("abertura") is not None and t < float(corte.get("inicio_no_short") or 0.0)
    parado = 0.0 if no_gancho else round(t - short_do_video(corte, no_video), 3)
    return {"no_video": round(no_video, 3), "no_gancho": no_gancho, "parado": parado}


def _do_lugar(som: dict, corte: dict):
    """O contrario: em que tempo do Short de agora este som toca. None = o lugar dele nao esta mais no Short."""
    if som.get("no_gancho"):
        t = -1.0 if corte["abertura"] is None else round(som["no_video"] - corte["abertura"], 3)
        return max(0.0, t) if -0.01 < t < corte["inicio_no_short"] else None
    t = som["no_video"] - corte["inicio"]
    if any(a < t < b for a, b in corte["internos"]):
        return None
    parada = any(abs(c - t) < 0.002 for c, _ in corte["congela"])
    return round(short_do_video(corte, som["no_video"]) + (som.get("parado", 0.0) if parada else 0.0), 3)


def no_tempo_de_agora(ed: dict, m: dict) -> dict:
    """A edicao foi feita com outra montagem (voce ligou ou desligou o gancho, ou cortou um pedaco de dentro do Short): cada som
    continua no momento do video em que voce o colocou. O som que ficou sem lugar (o gancho em que ele estava foi desligado) nao
    toca, mas fica guardado na edicao ("fora_do_short") e volta quando o lugar voltar."""
    antes = ed.get("corte") or {}
    if mesma_linha_do_tempo(antes, m):
        return ed
    corte = {"inicio": m["ini"], "fim": m["fim"], **_linha_do_tempo(m)}
    antes = {"internos": corte["internos"], **antes}
    sons = [{**som, "lista": lista, **_lugar(float(som["tempo"]), antes)}
            for lista in ("efeitos", "trocas_musica") for som in ed.get(lista) or []]  # fmt: skip
    novas = {"efeitos": [], "trocas_musica": [], "fora_do_short": []}
    for som in sons + (ed.get("fora_do_short") or []):
        t = _do_lugar(som, corte)
        if t is None:
            novas["fora_do_short"].append(som)
        else:
            limpo = {k: v for k, v in som.items() if k not in ("lista", "no_video", "no_gancho", "parado")}
            novas[som["lista"]].append({**limpo, "tempo": t})
    if novas["fora_do_short"]:
        print("   [AVISO] um som seu ficou guardado: o lugar dele nao esta mais neste Short (ele volta se voce desfizer)")
    return normalizar({**ed, "corte": corte, **novas})


PICO_DA_FALA = -6.0  # dB, quando nao da para medir


def pico_da_fala(video, ini: float, fim: float) -> float:
    """O ponto mais alto do som deste trecho do video, em dB (0 = o maximo). O som de cada efeito fica abaixo dele."""
    r = subprocess.run([achar_programa("ffmpeg"), "-nostdin", "-hide_banner", "-ss", f"{max(0.0, ini):.3f}", "-t",
                        f"{max(0.1, fim - ini):.3f}", "-i", str(video), "-map", "0:a:0", "-vn", "-af",
                        f"{som_no_tempo(48000)},volumedetect", "-f", "null", "-"],
                       capture_output=True, creationflags=SEM_JANELA)  # fmt: skip
    achei = re.search(rb"max_volume: (-?[\d.]+) dB", r.stderr)
    return max(-40.0, float(achei[1])) if achei else PICO_DA_FALA


def sons_da_montagem(m: dict) -> list:
    """Os efeitos ligados que tem som e arquivo na biblioteca: [(efeito, [arquivos])]. Cada categoria toca uma vez."""
    out, usadas = [], set()
    for e in (m.get("plano") or {}).get("efeitos") or []:
        cat = (e.get("som") or {}).get("categoria")
        if e["ligado"] and cat and cat not in usadas and tempo_no_short(e["tempo"], m) is not None:
            arquivos = list((biblioteca.listar("efeito").get(cat) or {}).keys())
            if arquivos:
                usadas.add(cat)
                out.append((e, arquivos))
    return out


# o que cada efeito faz com a musica (campo "musica" do catalogo): (volume que fica, quanto antes, quanto depois, segundos para
# descer, segundos para voltar). "entra", "tensa" e "piano" pedem outra musica, e o Short tem uma so: ela segue igual
NA_MUSICA = {"corta": (0.0, 0.0, 0.4, 0.04, 0.6), "para": (0.0, 0.0, 0.3, 0.15, 0.6),
             "silencio_antes": (0.0, 0.7, 0.2, 0.25, 0.5), "abaixa": (0.35, 0.0, 0.0, 0.25, 0.5)}  # fmt: skip


def pausas_da_musica(m: dict) -> list:
    """Onde a musica para ou abaixa por causa de um efeito: [(inicio, fim, volume que fica, desce, volta)] no tempo do Short.
    Se sobrarem menos de 2 s de Short depois, ela nem volta."""
    from aprendizado import aplicar
    from nucleo.efeitos_video import catalogo

    plano = m.get("plano")
    out, cat, fim = [], aplicar.no_catalogo(catalogo(), plano)["efeitos"], m["total"] - m["final"]
    for e in (m.get("plano") or {}).get("efeitos") or []:
        t = tempo_no_short(e["tempo"], m)
        if e["ligado"] and t is not None and e.get("musica") in NA_MUSICA:
            fica, antes, depois, desce, volta = aplicar.na_musica(e["musica"], NA_MUSICA[e["musica"]], plano)
            ate = t + max(e["congela"], float((cat.get(e["tipo"]) or {}).get("dura", 1.0))) + depois
            out.append((max(0.0, t - antes), m["total"] + volta if ate > fim - 2 else ate, fica, desce, volta))
    return out


def sugestao(corte: dict, m: dict, musica: str, semente: str = "", pico: float = PICO_DA_FALA) -> dict:
    """O que sai da geracao para o Short: a musica do clima do corte, os sons dos efeitos da imagem e os sons que o Claude
    sugeriu (efeitos e trocas de musica), ja com os arquivos escolhidos e no tempo do Short.
    pico = pico_da_fala deste trecho: o som de um efeito fica "som_db" (Configuracoes > Efeitos) abaixo dele."""
    ed = vazia(m["ini"], m["fim"])
    ed["corte"].update(_linha_do_tempo(m))
    ed["musica"]["arquivo"] = musica or ""
    efeitos_disponiveis = biblioteca.listar("efeito")
    usados, limite = set(), maximo_de_efeitos()
    for e, arquivos in sons_da_montagem(m)[:limite]:  # (os arquivos da biblioteca tem o pico em -1 dB)
        arq = biblioteca.sortear(arquivos, f"{semente}-{m['n']}-{e['id']}", usados)
        usados.add(arq)
        volume = round(min(1.5, 10 ** ((pico + float(e["som"]["db"]) + 1) / 20)), 3)
        ed["efeitos"].append({"tempo": tempo_no_short(e["tempo"], m), "categoria": e["som"]["categoria"], "arquivo": arq,
                              "volume": volume, "motivo": f"efeito: {e['nome']}", "do_efeito": e["id"]})  # fmt: skip
    da_montagem = [x["tempo"] for x in ed["efeitos"]]
    for k, som in enumerate(sons_do(corte)):
        t = tempo_no_short(som["tempo"], m)
        if t is None:
            print(f"   [AVISO] som em {som['tempo']:.1f}s fica fora do Short; ignorado.")
            continue
        if som["tipo"] == "musica":
            opcoes = biblioteca.opcoes_de_musica(clima_do(som) or clima_do(corte))
            arq = biblioteca.sortear(opcoes, f"{semente}-{m['n']}-troca{k}", {musica})
            if arq and arq != musica and not ed["trocas_musica"]:  # uma troca de musica por Short
                ed["trocas_musica"].append({"tempo": t, "arquivo": arq, "motivo": som.get("motivo", "")})
            continue
        cat = str(som.get("categoria", "")).strip().lower()
        arquivos = list((efeitos_disponiveis.get(cat) or {}).keys())
        if not arquivos:
            print(f"   [AVISO] categoria de efeito '{cat}' sem arquivos na pasta efeitos; ignorado.")
            continue
        if any(abs(t - x) < 1.0 for x in da_montagem):
            continue  # o efeito da imagem ja tem o som dele aqui
        if len(ed["efeitos"]) >= limite:
            print(f"   [AVISO] mais de {limite} efeitos sugeridos; fiquei com os {limite} primeiros.")
            break
        arq = biblioteca.sortear(arquivos, f"{semente}-{m['n']}-{k}", usados)
        usados.add(arq)
        ed["efeitos"].append({"tempo": t, "categoria": cat, "arquivo": arq, "volume": None,
                              "motivo": som.get("motivo", "")})  # fmt: skip
    ed["efeitos"].sort(key=lambda x: x["tempo"])
    return ed


def short_do_video(corte: dict, t: float) -> float:
    """Tempo do video original (dentro do corte) -> tempo do Short."""
    return round(float(corte.get("inicio_no_short") or 0.0) + no_corte(t - float(corte.get("inicio") or 0.0), corte), 3)


def video_do_short(corte: dict, t: float) -> float:
    """Tempo do Short -> tempo do video original (na abertura, se cair nela)."""
    no_short = float(corte.get("inicio_no_short") or 0.0)
    if t < no_short and corte.get("abertura") is not None:
        return float(corte["abertura"]) + t
    return float(corte.get("inicio") or 0.0) + _no_original(t - no_short, corte)


def comando_previa(ffmpeg, video, ed: dict, t: float, efeito=None, antes=2.0, depois=3.0, saida=None) -> list:
    """Previa so de audio, de 'antes' a 'depois' segundos em volta do tempo t do Short: a fala do video original,
    a musica do Short (abaixando na fala) e o efeito (se 'efeito' for dado: {"arquivo": Path, "volume": v})."""
    from shorts.montagem import volumes_musica

    corte = ed.get("corte") or {}
    t0 = max(0.0, t - antes)
    dur = antes + depois
    ini_video = video_do_short(corte, t0)
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{max(0.0, ini_video):.3f}", "-t", f"{dur:.3f}",
           "-i", str(video)]  # fmt: skip
    fmt = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    f = [f"[0:a:0]{fmt},apad,atrim=0:{dur:.3f}[voz0]"]
    mix = []
    mus = ed.get("musica") or {}
    arq_mus = biblioteca.caminho("musica", mus.get("arquivo", "")) if mus.get("ligada", True) else None
    if arq_mus:
        cmd += ["-stream_loop", "-1", "-i", str(arq_mus)]
        vb, _ = volumes_musica(mus.get("volume"))
        f.append("[voz0]asplit=2[voz][sc]")
        f.append(f"[1:a]{fmt},atrim={t0:.3f}:{t0 + dur:.3f},asetpts=PTS-STARTPTS,volume={vb:.3f}[mus]")
        limiar, forca = float(CFG.get("ducking_limiar", 0.015)), float(CFG.get("ducking_forca", 10))
        f.append(f"[mus][sc]sidechaincompress=threshold={limiar}:ratio={forca}:attack=15:release=400[musd]")
        mix = ["[voz]", "[musd]"]
    else:
        f.append("[voz0]anull[voz]")
        mix = ["[voz]"]
    if efeito:
        k = 2 if arq_mus else 1
        cmd += ["-i", str(efeito["arquivo"])]
        atraso = int(round((t - t0) * 1000))
        f.append(f"[{k}:a]{fmt},volume={float(efeito['volume']):.3f},adelay={atraso}|{atraso}[ef]")
        mix.append("[ef]")
    f.append(f"{misturar(mix, round(dur * 48000))},alimiter=limit=0.97[a]")
    return cmd + ["-filter_complex", ";".join(f), "-map", "[a]", "-c:a", "aac", "-b:a", "160k", str(saida)]


def para_mixagem(ed: dict, total: float) -> dict:
    """Edicao -> {"faixas", "volume", "efeitos", "avisos"} com os arquivos de verdade (os que sumiram viram aviso)."""
    avisos, faixas, efeitos = [], [], []
    mus = ed.get("musica") or {}
    if mus.get("ligada", True):
        if not mus.get("arquivo"):
            avisos.append("sem musica: nao achei nenhuma na pasta do clima nem em geral (o Short sai sem musica)")
        else:
            arq = biblioteca.caminho("musica", mus["arquivo"])
            if arq:
                faixas.append({"arquivo": arq, "inicio": 0.0, "dur": duracao_arquivo(arq)})
            else:
                avisos.append(f"a musica {mus['arquivo']} nao esta mais na pasta (o Short sai sem musica)")
        if faixas:
            for troca in ed.get("trocas_musica") or []:
                t = float(troca["tempo"])
                arq = biblioteca.caminho("musica", troca.get("arquivo", ""))
                if not arq:
                    avisos.append(f"troca de musica em {t:.1f}s: arquivo {troca.get('arquivo')} nao encontrado")
                elif 0.5 < t < total - 1.0:
                    faixas.append({"arquivo": arq, "inicio": t, "dur": duracao_arquivo(arq)})
    if ed.get("efeitos_ligados", True):
        for e in ed.get("efeitos") or []:
            arq = biblioteca.caminho("efeito", e.get("arquivo", ""))
            if not arq:
                avisos.append(
                    f"efeito em {float(e['tempo']):.1f}s: arquivo {e.get('arquivo') or '(nenhum)'} nao encontrado"
                )
                continue
            vol = e.get("volume")
            vol = float(CFG.get("volume_efeitos", 0.8)) if vol is None else float(vol)
            efeitos.append({"arquivo": arq, "tempo": float(e["tempo"]), "volume": vol})
    return {"faixas": faixas, "volume": mus.get("volume"), "efeitos": efeitos, "avisos": avisos}
