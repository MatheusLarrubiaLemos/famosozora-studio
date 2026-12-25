# TRILHA E MIXAGEM DO VIDEO LONGO (1.20.0, Fase 7; manual B7). O video ja esta em pecas (render_melhores.py); aqui:
#   1. nivela cada momento com UM ganho so (voz + jogo a -16 LUFS): o silencio antes do grito continua silencio;
#   2. decide ONDE a musica toca. "pontual" (padrao): cartelas, montagens, climax e acao sem fala, de 10% a 25% do
#      video. "cama": o video todo, trocando de faixa so quando o clima muda;
#   3. abaixa a musica pelos TEMPOS DAS PALAVRAS (nao pelo volume: voz e jogo vem na mesma faixa) e a faz sumir na
#      hora da piada (de 0,3 s antes ate 1,5 s depois do pico);
#   4. acerta o volume final: -14 LUFS e pico de no maximo -1,5 dBTP. E medir -> um ganho so -> limitador -> medir de
#      novo. (O loudnorm do ffmpeg, mesmo com linear=true, troca sozinho para o modo que achata quando ha gritos.)
# As faixas saem de musicas\<clima>\ (shorts/biblioteca.py) e ficam registradas em musicas_usadas.json (pasta de
# trabalho), para nao repetir a mesma musica entre as series mais recentes.
import re
import subprocess
from bisect import bisect_left, bisect_right
from datetime import datetime
from pathlib import Path

from nucleo.comum import PASTA_CANAL, gravar_json, ler_json
from videos_longos import video_inteiro
from videos_longos.roteiro_melhores import bloco_da_peca, bloco_de

TAXA = 48000
MUSICA_BLOCO = 60 * TAXA  # a trilha e feita de minuto em minuto
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ARQ_USADAS = PASTA_CANAL / "musicas_usadas.json"
CLIPE_LUFS = -16.0  # cada momento fica neste volume antes da mistura
GANHO_MAX = 12.0  # nunca sobe/desce um momento mais que isso (sobe so chiado)
PRIORIDADE = {"cartela": 0, "climax": 1, "montagem": 2, "acao": 3}  # a ultima sai primeiro quando passa do teto
TIPOS_PIADA = ("risada", "fail", "susto")
ACAO_MIN, ACAO_MAX = 10.0, 40.0
JANELA_MIN = 4.0
ENTRADA, SAIDA = 0.06, 0.8  # a musica abaixa em 60 ms quando a fala comeca e volta em 800 ms
SERIES_RECENTES = 3


def config_mix(cfg: dict, perfil: dict | None = None) -> dict:
    def num(chave, padrao, a, b):
        try:
            return max(a, min(b, float(cfg.get(chave, padrao))))
        except (TypeError, ValueError):
            return float(padrao)

    perfil = perfil or {}
    fracao = cfg.get("mm_musica_fracao") or [0.10, 0.25]
    try:
        fracao = (max(0.0, float(fracao[0])), min(1.0, float(fracao[1])))
    except (TypeError, ValueError, IndexError):
        fracao = (0.10, 0.25)
    modo = "cama" if "cama" in (perfil.get("musica_modo"), cfg.get("mm_musica_modo")) else "pontual"
    if cfg.get("mm_musica_modo") == "nenhuma":
        modo = "nenhuma"
    return {"modo": modo, "fracao": fracao, "db_fala": num("mm_musica_db_fala", -22, -40, -6),
            "db_acao": num("mm_musica_db_acao", -12, -30, 0), "min_faixa": num("mm_musica_min_faixa", 28, 5, 300),
            "crossfade": num("mm_musica_crossfade", 2.0, 0.1, 10),
            "sem_repetir": num("mm_musica_sem_repetir_min", 20, 0, 600) * 60,
            "paleta": [c for c in perfil.get("clima_musica") or [] if c]}  # fmt: skip


# --------------------------------------------------------------------------- onde cada coisa cai no video final


def mapa(pecas: list, inicios: list) -> list:
    """[(t0, t1, id, ep, a, vel)]: de t0 a t1 do video final toca o momento 'id', que comeca em 'a' no episodio."""
    out = []
    for p, t in zip(pecas, inicios):
        if p["tipo"] == "trecho":
            vel = float(p.get("vel") or 1)
            out.append((t, t + p["dur"], p["id"], p["ep"], p["a"], vel))
        elif p["tipo"] == "final":  # so o fim do ultimo momento; o resto e o outro
            out.append((t, t + p["j"], p["id_a"], p["ep"], p["a"], 1.0))
        elif p["tipo"] == "emenda":
            out.append((t, t + p["j"], p["id_a"], p["ep"], p["a"], 1.0))
            out.append((t + p["j"], t + 2 * p["j"], p["id_b"], p.get("ep_b", p["ep"]), p["b"], 1.0))
    return out


def no_video(linhas: list, ident: str, t: float) -> float | None:
    """O tempo do video final em que cai o segundo t (do episodio) do momento. Tempo cortado: o ponto mais perto."""
    melhor = None
    for t0, t1, i, _ep, a, vel in linhas:
        if i != ident:
            continue
        b = a + (t1 - t0) * vel
        x = min(max(t, a), b)
        if melhor is None or abs(x - t) < melhor[0]:
            melhor = (abs(x - t), t0 + (x - a) / vel)
    return melhor[1] if melhor else None


def palavras_no_video(linhas: list, palavras: dict) -> list:
    """As palavras ([(i, f, ...)] em ordem, por episodio) nos tempos do video final: [(i, f, ...)]."""
    inicios = {ep: [w[0] for w in ws] for ep, ws in palavras.items()}
    out = []
    for t0, t1, _i, ep, a, vel in linhas:
        ws = palavras.get(ep) or []
        b = a + (t1 - t0) * vel
        for k in range(bisect_left(inicios.get(ep) or [], a - 0.05), bisect_right(inicios.get(ep) or [], b)):
            w = ws[k]
            x, y = t0 + (max(a, w[0]) - a) / vel, t0 + (min(b, w[1]) - a) / vel
            if y - x > 0.02:
                out.append((round(x, 3), round(y, 3), *w[2:]))
    return out


def falas(palavras: list, juntar: float) -> list:
    """Palavras com menos de 'juntar' s entre elas viram uma fala so."""
    out = []
    for w in palavras:
        if out and w[0] - out[-1][1] <= juntar:
            out[-1][1] = max(out[-1][1], w[1])
        else:
            out.append([w[0], w[1]])
    return [tuple(x) for x in out]


# --------------------------------------------------------------------------- onde a musica toca


def _comeco_sem_frase(a: float, b: float, frases: list, espera: float = 4.0) -> float | None:
    """Nenhuma musica comeca no meio de uma frase: vai para o fim dela (ou o comeco, se o fim ficar longe).
    espera = ate quantos segundos ela pode atrasar."""
    k = bisect_right([x for x, _ in frases], a) - 1
    if k < 0 or frases[k][1] <= a:
        return a
    x, y = frases[k]
    if y - a <= espera and b - y >= JANELA_MIN:
        return y
    return max(0.0, x - 0.05) if a - x <= 4.0 else None


def janelas_pontuais(roteiro: dict, pecas: list, inicios: list, linhas: list, palavras: list, conf: dict) -> tuple:
    """([{inicio, fim, clima, motivo}] no video final, avisos)."""
    por_id = {m["id"]: m for m in roteiro.get("candidatos") or []}
    climas = {b.get("ep"): b.get("clima_musica") for b in roteiro.get("blocos") or [] if isinstance(b, dict)}
    fim = max((t1 for _t0, t1, *_ in linhas), default=0.0)
    limites = {}
    for t0, t1, i, *_ in linhas:
        x = limites.setdefault(i, [t0, t1])
        x[0], x[1] = min(x[0], t0), max(x[1], t1)
    cartelas = [(p, t) for p, t in zip(pecas, inicios) if p["tipo"] == "cartela"]
    pedidas, j = {}, []
    for m in roteiro.get("musica") or []:
        alvo = str((m or {}).get("id_ou_cartela") or "")
        if alvo.startswith("cartela:"):
            pedidas[alvo[8:]] = m
        elif alvo in limites and m.get("motivo") in PRIORIDADE:
            t0, t1 = limites[alvo]
            a, b = t0 + _seg(m.get("inicio_rel"), 0), t0 + _seg(m.get("fim_rel"), 1e9)
            if m["motivo"] == "climax":
                a, b = _do_climax(por_id[alvo], linhas, t0, t1)
            j.append({"inicio": max(t0, a), "fim": min(t1, b), "clima": m.get("clima"), "motivo": m["motivo"]})
    for p, t in cartelas:
        m = pedidas.get(str(bloco_da_peca(p))) or {}
        dur = min(10.0, max(5.0, _seg(m.get("fim_rel"), 8.0)))
        clima = m.get("clima") or climas.get(bloco_da_peca(p)) or (por_id.get(p.get("id")) or {}).get("clima")
        j.append({"inicio": t, "fim": min(fim, t + p["dur"] + dur), "clima": clima, "motivo": "cartela"})
    feitos = {round(x["inicio"]) for x in j if x["motivo"] == "climax"}
    for i in roteiro.get("climax") or []:
        if i in limites:
            a, b = _do_climax(por_id[i], linhas, *limites[i])
            if round(a) not in feitos:
                j.append({"inicio": a, "fim": b, "clima": por_id[i].get("clima"), "motivo": "climax"})
    montagens = {}
    for p, t in zip(pecas, inicios):  # a montagem das tentativas do meio (imagem_melhores.tentativas)
        if p.get("contador"):
            x = montagens.setdefault(p["id"], [t, t])
            x[1] = t + min(p["dur"], 3.0)
    for i, (a, b) in montagens.items():
        j.append({"inicio": a, "fim": b, "clima": (por_id.get(i) or {}).get("clima"), "motivo": "montagem"})
    pos, conversa = 0.0, falas(palavras, 1.0)
    for a, b in [*conversa, (fim, fim)]:  # acao sem fala de 10 s ou mais
        if a - pos >= ACAO_MIN:
            quem = next((x for x in linhas if x[0] <= pos + 1 < x[1]), None)
            clima = (por_id.get(quem[2]) or {}).get("clima") if quem else None
            j.append({"inicio": pos + 0.5, "fim": min(a, pos + ACAO_MAX), "clima": clima, "motivo": "acao"})
        pos = max(pos, b)
    frases = falas(palavras, 0.35)
    prontas = []
    for x in sorted(j, key=lambda x: PRIORIDADE[x["motivo"]]):  # a mais importante fica; a outra cede o lugar
        a = _comeco_sem_frase(x["inicio"], x["fim"], frases, 60.0 if x["motivo"] == "climax" else 4.0)
        if a is None:
            continue
        x = {**x, "inicio": a, "clima": x["clima"] or "engracado"}
        for y in prontas:
            if x["inicio"] < y["fim"] and x["fim"] > y["inicio"]:
                if x["inicio"] >= y["inicio"]:
                    x["inicio"] = y["fim"] + 0.5
                else:
                    x["fim"] = y["inicio"] - 0.5
        if x["fim"] - x["inicio"] >= JANELA_MIN:
            prontas.append(x)
    # o ajuste acima pode ter empurrado o comeco para dentro de uma frase: confere de novo
    prontas = [x for x in prontas if _comeco_sem_frase(x["inicio"], x["fim"], frases) == x["inicio"]
               or x["motivo"] == "cartela"]  # fmt: skip
    return _no_teto(prontas, fim, conf)


def _ate_o_agradecimento(janelas: list, pecas: list, inicios: list) -> list:
    """Retrospectiva: a musica que toca no ultimo momento continua por baixo do agradecimento e some quando o outro
    entra (parar a musica na hora do "obrigado" soaria como erro)."""
    fim = next(((p, t) for p, t in zip(pecas, inicios) if p["tipo"] == "fim"), None)
    if fim and janelas and abs(janelas[-1]["fim"] - fim[1]) < 1.0:
        janelas[-1] = {**janelas[-1], "fim": fim[1] + fim[0]["cartao"] + fim[0]["j"] / 2}
    return janelas


def _seg(v, padrao: float) -> float:
    from nucleo.comum import ler_tempo

    if v is None:
        return padrao
    try:
        return float(ler_tempo(v))
    except (TypeError, ValueError):
        return padrao


def _do_climax(m: dict, linhas: list, t0: float, t1: float) -> tuple:
    pico = no_video(linhas, m["id"], float(m.get("pico", m["inicio"])))
    return max(t0, (pico or t0) - 3.0), t1


def _no_teto(janelas: list, fim: float, conf: dict) -> tuple:
    minimo, maximo = (f * fim for f in conf["fracao"])
    avisos = []

    def soma():
        return sum(x["fim"] - x["inicio"] for x in janelas)

    while soma() > maximo:  # primeiro sai a acao, depois a montagem, depois o climax; a cartela so encurta
        fora = max((x for x in janelas if x["motivo"] != "cartela"),
                   key=lambda x: (PRIORIDADE[x["motivo"]], -x["fim"] + x["inicio"]), default=None)  # fmt: skip
        if fora is None:
            for x in janelas:
                x["fim"] = min(x["fim"], x["inicio"] + 6.2)
            break
        sobra = soma() - maximo
        if fora["fim"] - fora["inicio"] - sobra >= JANELA_MIN:
            fora["fim"] -= sobra
            break
        janelas.remove(fora)
    if fim and soma() > maximo + 1:
        avisos.append(f"A música ficou em {100 * soma() / fim:.0f}% do vídeo (há muitas cartelas para um vídeo curto).")
    if fim and soma() < minimo:
        avisos.append(f"A música ficou em só {100 * soma() / fim:.0f}% do vídeo (quase não há trecho sem fala).")
    return sorted(janelas, key=lambda x: x["inicio"]), avisos


def janelas_da_cama(roteiro: dict, linhas: list, conf: dict) -> list:
    """A musica no video todo: uma janela por clima de bloco; bloco menor que 'min_faixa' fica com o anterior.
    As janelas se cruzam: 2 s no mesmo clima, 1 s em clima diferente."""
    climas = {b.get("ep"): b.get("clima_musica") for b in roteiro.get("blocos") or [] if isinstance(b, dict)}
    bloco = {m["id"]: bloco_de(m) for m in roteiro.get("candidatos") or []}
    out = []
    for t0, t1, i, ep, *_ in linhas:
        clima = climas.get(bloco.get(i, ep)) or "engracado"
        if out and (out[-1]["clima"] == clima or t1 - t0 < 0.01):
            out[-1]["fim"] = t1
        else:
            out.append({"inicio": out[-1]["fim"] if out else 0.0, "fim": t1, "clima": clima, "motivo": "cama"})
    juntas = []
    for x in out:
        if juntas and x["fim"] - x["inicio"] < conf["min_faixa"]:
            juntas[-1]["fim"] = x["fim"]
        else:
            juntas.append(x)
    return juntas


# --------------------------------------------------------------------------- qual faixa


def escolher_faixas(janelas: list, conf: dict, serie: str, usadas: list) -> tuple:
    """Poe "faixa" (epico/tema1.mp3) em cada janela. Sem repetir a mesma em 'sem_repetir' s e evitando as das
    series mais recentes, se houver outra. Devolve (janelas com faixa, avisos)."""
    from shorts import biblioteca

    todas = {c: list(a) for c, a in biblioteca.listar("musica").items() if a}
    if not todas:
        return [], ["Não há nenhuma música na pasta musicas: o vídeo sai sem trilha."] if janelas else []
    recentes = {f for u in usadas[-SERIES_RECENTES:] for f in u.get("faixas") or []}
    avisos, faltam, ultima, out = [], set(), {}, []
    for k, x in enumerate(janelas):
        clima = x["clima"]
        if conf["paleta"] and clima not in conf["paleta"] and x["motivo"] not in ("climax", "ritmo"):
            clima = conf["paleta"][0]  # a mesma familia de musica na serie toda (perfil)
        opcoes = todas.get(clima)
        if not opcoes:
            faltam.add(clima)
            opcoes = todas.get(biblioteca.GERAL)
        if not opcoes:
            continue
        livres = [o for o in opcoes if x["inicio"] - ultima.get(o, -1e9) >= conf["sem_repetir"]]
        novas = [o for o in livres if o not in recentes]
        if novas or livres:
            faixa = biblioteca.sortear(novas or livres, f"{serie}-{k}")
        else:  # poucas musicas: a que tocou ha mais tempo
            faixa = min(opcoes, key=lambda o: (ultima.get(o, -1e9), o))
        ultima[faixa] = x["fim"]
        out.append({**x, "faixa": faixa})
    for c in sorted(faltam):
        avisos.append(f"A pasta musicas\\{c} está vazia: usei a geral no lugar."
                      if todas.get(biblioteca.GERAL) else f"A pasta musicas\\{c} está vazia: esses trechos ficaram "
                      "sem música.")  # fmt: skip
    return out, avisos


def usadas_antes(serie: str) -> list:
    dados = ler_json(ARQ_USADAS, []) or []
    return [u for u in dados if isinstance(u, dict) and u.get("serie") != serie]


def registrar_usadas(serie: str, janelas: list):
    faixas = sorted({x["faixa"] for x in janelas})
    if faixas:
        gravar_json(ARQ_USADAS, usadas_antes(serie)[-30:] + [{
            "serie": serie, "quando": datetime.now().isoformat(timespec="seconds"), "faixas": faixas}])  # fmt: skip


# --------------------------------------------------------------------------- volume da musica a cada instante


def pontos_do_volume(a: float, b: float, conversa: list, piadas: list, conf: dict, fade: float = 0.7) -> dict:
    """Os pontos (tempo, ganho) da musica de a ate b. "fala": alto na acao, baixo quando tem fala. "piada": some de
    0,3 s antes ate 1,5 s depois do pico. "ponta": entra e sai com fade. O volume e a multiplicacao dos tres."""
    alto, baixo = 10 ** (conf["db_acao"] / 20), 10 ** (conf["db_fala"] / 20)
    fala = []
    for x, y in conversa[max(0, bisect_left([c[1] for c in conversa], a - 2)) :]:
        if x > b + 1:
            break
        fala += [(x - ENTRADA, alto), (x, baixo), (y, baixo), (y + SAIDA, alto)]
    grupos = []
    for p in sorted(p for p in piadas if a - 3 < p < b + 1):
        if grupos and p - 0.45 <= grupos[-1][1] + 1.0:
            grupos[-1][1] = p + 1.5
        else:
            grupos.append([p - 0.3, p + 1.5])
    piada = [q for x, y in grupos for q in ((x - 0.15, 1.0), (x, 0.0), (y, 0.0), (y + 1.0, 1.0))]
    fade = min(fade, (b - a) / 3)
    return {"fala": fala or [(a, alto)], "piada": piada or [(a, 1.0)],
            "ponta": [(a, 0.0), (a + fade, 1.0), (b - fade, 1.0), (b, 0.0)]}  # fmt: skip


def curva(pontos: dict, a: float, n: int, taxa: int = TAXA):
    import numpy as np

    t = a + np.arange(n) / taxa
    out = np.ones(n, dtype=np.float32)
    for lista in pontos.values():
        out *= np.interp(t, [p[0] for p in lista], [p[1] for p in lista]).astype(np.float32)
    return out


# --------------------------------------------------------------------------- ffmpeg


def _ffmpeg(ffmpeg: str, args: list, **kw):
    return subprocess.run([ffmpeg, "-hide_banner", "-nostdin", "-y", *args], capture_output=True,
                          creationflags=SEM_JANELA, **kw)  # fmt: skip


def _ler_medida(texto: str) -> dict | None:
    """O resumo do ebur128 -> {"i": LUFS, "tp": dBTP}. Silencio puro = None."""
    resumo = texto[texto.rfind("Summary:") :]
    i, tp = re.search(r"I:\s+(-?[\d.]+) LUFS", resumo), re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", resumo)
    if not i or float(i.group(1)) <= -69:
        return None
    return {"i": float(i.group(1)), "tp": float(tp.group(1)) if tp else 0.0}


def medir(ffmpeg: str, entrada: list, filtro: str = "") -> dict | None:
    """Mede o volume (LUFS e pico real) de uma entrada do ffmpeg."""
    usa = ["-filter_complex", f"{filtro};[mix]ebur128=peak=true[m]", "-map", "[m]"] if filtro else [
        "-map", "0:a:0", "-af", "ebur128=peak=true"]  # fmt: skip
    r = _ffmpeg(ffmpeg, [*entrada, *usa, "-vn", "-f", "null", "-"])
    return _ler_medida(r.stderr.decode("utf-8", "replace")) if r.returncode == 0 else None


def ganho_do_clipe(ffmpeg: str, video: str, a: float, b: float) -> float:
    """Quanto subir ou descer o momento inteiro (dB) para a media ficar em -16 LUFS."""
    m = medir(ffmpeg, ["-ss", f"{a:.3f}", "-t", f"{max(1.0, b - a):.3f}", "-i", str(video)])
    return round(max(-GANHO_MAX, min(GANHO_MAX, CLIPE_LUFS - m["i"])), 1) if m else 0.0


def gravar_trilha(ffmpeg: str, janelas: list, conversa: list, piadas: list, conf: dict, total: float,
                  destino: Path) -> bool:  # fmt: skip
    """A trilha inteira (silencio onde nao toca) num arquivo de som cru do tamanho do video. False = sem musica.
    "ganho" na janela (dB) = quanto a voz dali esta acima ou abaixo de CLIPE_LUFS (no episodio a live nao e nivelada)."""
    import numpy as np

    from shorts import biblioteca

    trilha = np.memmap(destino, dtype=np.int16, mode="w+", shape=(int(round(total * TAXA)) + 1, 2))
    volumes, posicao, tocou = {}, {}, False
    for k, x in enumerate(janelas):
        arq = biblioteca.caminho("musica", x["faixa"])
        if arq is None:
            continue
        a, b, fade = x["inicio"], x["fim"], 0.7
        if x["motivo"] == "cama":  # as janelas se cruzam na troca
            mesmo = k and janelas[k - 1]["clima"] == x["clima"]
            fade = conf["crossfade"] if mesmo else 1.0
            a = max(0.0, a - fade / 2)
            b = min(total, b + fade / 2)
        n = min(int(round((b - a) * TAXA)), len(trilha) - int(a * TAXA))
        if n <= 0:
            continue
        if x["faixa"] not in volumes:
            m = medir(ffmpeg, ["-i", str(arq)])
            volumes[x["faixa"]] = 10 ** ((CLIPE_LUFS - (m["i"] if m else CLIPE_LUFS)) / 20)
        pontos, ini, feito = pontos_do_volume(a, b, conversa, piadas, conf, fade), int(a * TAXA), 0
        forca = volumes[x["faixa"]] * 10 ** (float(x.get("ganho") or 0) / 20)
        # um minuto de cada vez: com a janela inteira na memoria, uma hora de musica pedia uns 8 GB e travava o PC
        cmd = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-stream_loop", "-1", "-ss",
               f"{posicao.get(x['faixa'], 0):.2f}", "-i", str(arq), "-t", f"{n / TAXA:.4f}", "-vn", "-f", "f32le", "-ar",
               str(TAXA), "-ac", "2", "-"]  # fmt: skip
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=SEM_JANELA) as proc:
            while feito < n:
                cru = proc.stdout.read(min(n - feito, MUSICA_BLOCO) * 8)
                som = np.frombuffer(cru[: len(cru) // 8 * 8], dtype=np.float32).reshape(-1, 2)
                if not len(som):
                    break
                ganho = curva(pontos, a + feito / TAXA, len(som)) * forca
                onde = slice(ini + feito, ini + feito + len(som))
                pedaco = trilha[onde].astype(np.float32) + som * ganho[:, None] * 32767
                trilha[onde] = np.clip(pedaco, -32768, 32767).astype(np.int16)
                feito += len(som)
        if not feito:
            continue
        posicao[x["faixa"]] = posicao.get(x["faixa"], 0) + n / TAXA  # na proxima vez, continua de onde parou
        tocou = True
    trilha.flush()
    del trilha
    return tocou


def finalizar(ffmpeg: str, entrada: list, trilha: Path | None, saida: Path, alvo: float = -14.0,
              teto: float = -1.5) -> dict:  # fmt: skip
    """entrada (voz + jogo, a entrada 0 do ffmpeg) + trilha -> saida (.m4a) no volume final. Mede, da UM ganho,
    limita os picos e confere; fora de +-1 LUFS (ou pico acima de -1 dBTP) refaz. {"i", "tp", "ok"}; video sem nenhum
    som = {"mudo": True} (sai mudo mesmo, com aviso de quem chamou)."""
    entradas, base = list(entrada), f"[0:a:0]aresample={TAXA},aformat=sample_fmts=flt:channel_layouts=stereo"
    if trilha:
        entradas += ["-f", "s16le", "-ar", str(TAXA), "-ac", "2", "-i", str(trilha)]
        base += "[v];[1:a]aformat=sample_fmts=flt[t];[v][t]amix=inputs=2:duration=first:normalize=0"

    def gravar(filtro: str):
        r = _ffmpeg(ffmpeg, ["-loglevel", "error", *entradas, "-filter_complex", f"{base}{filtro}[mix]", "-map", "[mix]",
                             "-vn", "-c:a", "aac", "-b:a", "192k", str(saida)])  # fmt: skip
        if r.returncode != 0:
            raise RuntimeError("a mixagem falhou: " + r.stderr.decode("utf-8", "replace")[-400:])

    antes = medir(ffmpeg, entradas, base + "[mix]")
    if antes is None:  # so silencio: nao ha volume para acertar
        gravar(",anull")
        return {"i": None, "tp": None, "ok": False, "mudo": True}
    ganho, limite, medida = alvo - antes["i"], teto, None
    for _ in range(4):
        gravar(f",volume={ganho:.2f}dB,aresample=192000,alimiter=limit={10 ** (limite / 20):.4f}:attack=5:"
               f"release=80:level=false:latency=true,aresample={TAXA}")  # fmt: skip
        medida = medir(ffmpeg, ["-i", str(saida)])
        if medida is None:
            break
        if abs(medida["i"] - alvo) <= 0.7 and medida["tp"] <= -1.0:
            return {**medida, "ok": True}
        ganho += max(-6.0, min(6.0, alvo - medida["i"]))
        if medida["tp"] > -1.0:
            limite -= medida["tp"] + 1.2
    ok = bool(medida) and abs(medida["i"] - alvo) <= 1.0 and medida["tp"] <= -1.0
    return {**(medida or {"i": None, "tp": None}), "ok": ok}


def aviso_do_volume(medida: dict) -> str:
    """O que contar ao dono sobre o volume final ("" = esta certo)."""
    if medida.get("mudo"):
        return "O vídeo saiu sem nenhum som: confira se os vídeos usados têm áudio."
    return "" if medida["ok"] else (f"O volume final ficou em {medida['i']} LUFS (pico {medida['tp']} dBTP), fora do padrão "
                                    "do YouTube (-14 LUFS): confira o som.")  # fmt: skip


def config_final(cfg: dict) -> tuple:
    try:
        return max(-24.0, min(-9.0, float(cfg.get("alvo_lufs", -14)))), max(-6.0, min(-1.0, float(
            cfg.get("teto_tp", -1.5))))  # fmt: skip
    except (TypeError, ValueError):
        return -14.0, -1.5


def planejar(roteiro: dict, pecas: list, inicios: list, palavras: dict, cfg: dict, perfil: dict, serie: str) -> dict:
    """Tudo o que a trilha precisa, sem tocar no ffmpeg: {janelas, conversa, piadas, conf, avisos}."""
    conf = config_mix(cfg, perfil)
    linhas = mapa(pecas, inicios)
    ws = palavras_no_video(linhas, palavras)
    if conf["modo"] == "nenhuma":
        janelas, avisos = [], []
    elif conf["modo"] == "cama":
        janelas, avisos = janelas_da_cama(roteiro, linhas, conf), []
    elif video_inteiro.ligado(cfg, roteiro) and not any(p["tipo"] == "cartela" for p in pecas):
        cenas = {m["id"]: m for m in roteiro.get("candidatos") or []}
        janelas, avisos = video_inteiro.janelas_da_musica(linhas, cenas, falas(ws, 0.35), conf["min_faixa"]), []
    else:
        janelas, avisos = janelas_pontuais(roteiro, pecas, inicios, linhas, ws, conf)
    janelas = _ate_o_agradecimento(janelas, pecas, inicios)
    janelas, outros = escolher_faixas(janelas, conf, serie, usadas_antes(serie))
    por_id = {m["id"]: m for m in roteiro.get("candidatos") or []}
    usados = {x[2] for x in linhas}
    piadas = [no_video(linhas, i, float(por_id[i].get("pico", por_id[i]["inicio"]))) for i in usados
              if i in por_id and por_id[i].get("tipo") in TIPOS_PIADA]  # fmt: skip
    return {"janelas": janelas, "conversa": falas(ws, 0.9), "piadas": sorted(p for p in piadas if p is not None),
            "conf": conf, "avisos": avisos + outros}  # fmt: skip
