# PECAS DO EPISODIO COSTURADO (1.23.0, Fase 4): do plano da costura (videos_longos/costura.py) para os pedacos que o ffmpeg
# renderiza, e o comando de cada um. Quem roda, guarda e junta continua sendo o editar_episodio.py: cada pedaco vira um
# .mp4 e um .wav do MESMO tamanho, entao juntar nao recodifica nada e da para continuar de onde parou.
# Um pedaco = (quadro, quantos quadros, fade_in, fade_out, velocidade, continua_ini, continua_fim[, extra]). "continua" = o
# som emenda direto com o vizinho, sem fade. O "extra" so existe quando ha algo da costura ali (so numeros e textos: vai para
# o plano.json, que diz se o pedaco mudou desde a ultima vez):
#   "antes":  [t, seg]   o som da live em t passa por cima do comeco e some (L-cut: a cena de antes ainda se ouve)
#   "depois": [t, seg]   o som da live em t aparece no fim do pedaco (J-cut: ouve-se a proxima cena antes de ve-la)
#   "fx", "textos", "sons"   efeito, contador das tentativas e efeito sonoro [t, arquivo, db], no tempo do pedaco
#   "tipo": "cartao"     "20 minutos procurando a chave depois...", por cima do ultimo quadro parado e desfocado
#   "tipo": "recap"      um clipe do episodio anterior ("video", "de", "ganho")
# Os efeitos ficam em pedacos pequenos, so deles: o resto do episodio sai pelo caminho simples de sempre, sem custar mais.
# Os pedacos longos sao divididos numa grade fixa da live (a cada 5 min): mexer num corte so refaz os pedacos em volta dele.
import copy
from bisect import bisect_right
from pathlib import Path

from nucleo.video import misturar, som_no_tempo
from videos_longos import costura, imagem_melhores, transicoes

VERSAO = 1  # mudou o jeito de montar um pedaco com "extra": os prontos com extra sao refeitos
TAXA = 48000
RECAP_TEXTO = "No episódio anterior"
RECAP_COR = 0.8  # um pouco menos de cor: da para ver que e lembranca


# --------------------------------------------------------------------------- do plano para os pedacos


def _por_cima(plano: dict) -> dict:
    """{k do trecho: [{"qa", "qb", "fx", "textos", "sons"}]}: o que aparece por cima da imagem, em janelas de quadros que nao
    se cruzam (as que ficam a menos de 1 s viram uma so). Uma passada so pelos trechos."""
    fps, trechos, itens = plano["fps"], plano["trechos"], []
    for e in plano.get("efeitos") or []:
        sons = [[e["som"]["tempo"], *e["arquivo_som"]]] if e.get("som") and e.get("arquivo_som") else []
        itens.append({"a": e["a"], "b": e["b"], "fx": [(e["a"], e["fx"])], "textos": [], "sons": sons})
    for c in plano.get("contadores") or []:
        itens.append({"a": c["a"], "b": c["b"], "fx": [], "textos": [(c["a"], c["b"], c["texto"])], "sons": []})
    inicios, out, um_s = [q for q, _ in trechos], {}, int(round(fps))
    for i in sorted(itens, key=lambda x: x["a"]):
        k = bisect_right(inicios, i["a"] * fps + 0.5) - 1
        if k < 0:
            continue
        q, n = trechos[k]
        qa, qb = max(q, int(i["a"] * fps)), min(q + n, int(i["b"] * fps) + 1)
        if qb <= qa:
            continue
        lista = out.setdefault(k, [])
        if lista and qa - lista[-1]["qb"] < um_s:
            junto = lista[-1]
            junto["qb"] = max(junto["qb"], qb)
            for chave in ("fx", "textos", "sons"):
                junto[chave] = junto[chave] + i[chave]
        else:
            lista.append({"qa": qa, "qb": qb, **{c: list(i[c]) for c in ("fx", "textos", "sons")}})
    return out


def _dividir(q: int, n: int, janelas: list, fps, maximo: float, final: float) -> list:
    """O trecho em pedacos [(quadro, quantos, janela ou None)]: cada janela de efeito sozinha, o resto na grade fixa e, no
    ultimo trecho (final > 0), o fim separado: ali entra o outro, sem efeito nenhum. Efeito perto do fim: o pedaco do outro
    comeca depois dele (a costura ja tirou do plano os que cairiam em cima da transicao)."""
    fim, um_s = q + n, int(round(fps))
    ate, out, pos = fim, [], q
    if final:
        ate = fim - int(round(final * fps))
        ate = max([q if ate - q < um_s else ate, *(j["qb"] for j in janelas)])
    faixas = []
    for j in janelas:
        qa, qb = j["qa"], j["qb"]
        qa = pos if qa - pos < um_s else qa  # nunca sobra uma fatia de poucos quadros
        qb = ate if ate - qb < um_s else qb
        if qa > pos:
            faixas.append((pos, qa, None))
        faixas.append((qa, qb, j))
        pos = qb
    if pos < ate:
        faixas.append((pos, ate, None))
    grade = int(maximo * fps)
    for a, b, j in faixas:
        if j is None and grade:
            ponto, folga = (a // grade + 1) * grade, max(1, grade // 10)
            while ponto <= b - folga:
                if ponto - a >= folga:
                    out.append((a, ponto - a, None))
                    a = ponto
                ponto += grade
        out.append((a, b - a, j))
    if final:
        out.append((ate, fim - ate, None))
    return out


def _no_pedaco(j: dict, q: int, n: int, vel: float, fps) -> dict:
    """Os tempos da janela (da live) no tempo do pedaco. Em trecho acelerado o contador fica o mesmo tempo na tela."""
    t0, dur, extra = float(q / fps), float(n / fps) / vel, {}
    fx = (
        [{**f, "a": round(a + f["a"] - t0, 4), "b": round(a + f["b"] - t0, 4)} for a, f in j["fx"]]
        if vel == 1.0
        else []
    )
    textos = []
    for a, b, texto in j["textos"]:
        x = max(0.0, (a - t0) / vel)
        textos.append([round(x, 3), round(min(dur, x + b - a), 3), "contexto", texto])
    sons = [[round(max(0.0, (t - t0) / vel), 3), str(arq), db] for t, arq, db in j["sons"]]
    for nome, lista in (("fx", fx), ("textos", textos), ("sons", sons)):
        if lista:
            extra[nome] = lista
    return extra


def _cartao(plano: dict, k: int) -> tuple:
    """O pedaco do cartao que vem antes do trecho k: o ultimo quadro do trecho de antes, parado."""
    c, e, fps = plano["cartoes"][k], (plano.get("emendas") or {}).get(k) or {}, plano["fps"]
    q, n = plano["trechos"][k - 1]
    extra = {"tipo": "cartao", "texto": c["texto"]}
    if e.get("sobra"):
        extra["antes"] = [round(float((q + n) / fps), 6), e["sobra"]]
    if e.get("entra"):
        extra["depois"] = [round(float(plano["trechos"][k][0] / fps) - e["entra"], 6), e["entra"]]
    if plano.get("som_cartao"):
        extra["sons"] = [[0.0, *plano["som_cartao"]]]
    return (q + n - 1, c["quadros"], 0.0, 0.0, 1.0, False, False, extra)


def _clipes(recap: dict) -> list:
    out, ultimo = [], len(recap["clipes"]) - 1
    for i, c in enumerate(recap["clipes"]):
        extra = {"tipo": "recap", "video": str(c["video"]), "arquivo": c.get("arquivo") or {}, "de": round(float(c["a"]), 3),
                 "ganho": round(float(c.get("ganho") or 0), 2), "som": _limites(*(c.get("folga") or (1e9, 1e9)))}  # fmt: skip
        out.append((0, c["quadros"], costura.ESCURO if i == 0 else 0.0, costura.ESCURO if i == ultimo else 0.0, 1.0, False,
                    False, extra))  # fmt: skip
    return out


def partes(plano: dict, fade: float, maximo: float, final: float = 0.0) -> list:
    """O episodio costurado em pedacos, na ordem. fade = o fade curto das emendas sem nada da costura; maximo = tamanho da
    grade (s; 0 = sem dividir); final = segundos do ultimo pedaco (0 = sem outro)."""
    fps, trechos, recap = plano["fps"], plano["trechos"], plano.get("recap")
    emendas, secas = plano.get("emendas") or {}, plano.get("secas") or set()
    cartoes, velocidades = plano.get("cartoes") or {}, plano.get("velocidades") or {}
    por_cima, total, out = _por_cima(plano), len(trechos), []

    def escurece(k: int, dur: float, entrando: bool) -> float:
        """Quanto a imagem escurece na emenda k (a que fica antes do trecho k), no lado de quem entra ou de quem sai."""
        if recap and recap["antes_de"] == k and not (entrando and k in cartoes):  # recapitulacao, cartao e so entao a cena
            seg = costura.ESCURO
        elif not 0 < k < total or k in cartoes or k in secas and k not in emendas:
            return 0.0
        else:
            seg = (emendas[k]["seg"] if emendas[k]["tipo"] == "escuro" else 0.0) if k in emendas else fade
        return seg if dur >= seg * 4 else 0.0  # trecho muito curto: sem fade, para nao piscar

    for k, (q, n) in enumerate(trechos):
        if recap and recap["antes_de"] == k:
            out += _clipes(recap)
        if k in cartoes:
            out.append(_cartao(plano, k))
        vel, dur, ultimo = float(velocidades.get(k, 1.0)), float(n / fps), k == total - 1
        entra, sai = emendas.get(k) or {}, emendas.get(k + 1) or {}
        janelas = por_cima.get(k) or []
        if vel != 1.0:  # acelerado nunca e dividido (o atempo mudaria nas emendas)
            tudo = {c: [x for j in janelas for x in j[c]] for c in ("fx", "textos", "sons")}
            pedacos = [(q, n, tudo if janelas else None)]
        else:
            pedacos = _dividir(q, n, janelas, fps, maximo, final if ultimo else 0.0)
        # o som de antes passa por cima do comeco (L), ou o de depois ja vinha tocando (J): sem fade naquele lado
        colado_ini = entra.get("tipo") == "j" or (k in cartoes and bool(entra.get("entra")))
        colado_fim = sai.get("tipo") == "l" or (k + 1 in cartoes and bool(sai.get("sobra")))
        for i, (a, m, j) in enumerate(pedacos):
            primeiro, derradeiro, extra = i == 0, i == len(pedacos) - 1, {}
            if primeiro and entra.get("tipo") == "l":
                qa, na = trechos[k - 1]
                extra["antes"] = [round(float((qa + na) / fps), 6), entra["seg"]]
            if derradeiro and sai.get("tipo") == "j":
                extra["depois"] = [round(float(trechos[k + 1][0] / fps) - sai["seg"], 6), sai["seg"]]
            if j:
                extra.update(_no_pedaco(j, a, m, vel, fps))
            p = (a, m, escurece(k, dur, True) if primeiro else 0.0, escurece(k + 1, dur, False) if derradeiro else 0.0, vel,
                 colado_ini if primeiro else True, colado_fim if derradeiro else True)  # fmt: skip
            out.append((*p, extra) if extra else p)
    return out


def limitar(lista: list, segundos: float, fps) -> list:
    """So os primeiros segundos (a previa). Pedaco com efeito, cartao ou recapitulacao que nao cabe inteiro fica de fora."""
    resta, out = int(segundos * fps), []
    for p in lista:
        extra = p[7] if len(p) > 7 else {}
        usa = p[1] if extra.get("tipo") else int(p[1] / p[4])
        if usa > resta:
            if extra.get("tipo") or extra.get("fx") or extra.get("textos") or resta < fps:
                break
            sobra = {c: v for c, v in extra.items() if c != "depois"}
            p = (p[0], max(1, int(resta * p[4])), p[2], 0.0, p[4], p[5], False, *([sobra] if sobra else []))
            usa = resta
        out.append(p)
        resta -= usa
        if resta <= 0:
            break
    return out


# --------------------------------------------------------------------------- os sons


def resolver_sons(plano: dict, volume: list, ident: dict) -> tuple:
    """(plano com "som_cartao" e "arquivo_som" dos efeitos, avisos). O volume e medido contra o pico da voz da live; o mesmo
    momento usa sempre o mesmo arquivo (gerar de novo nao troca o som)."""
    from shorts import biblioteca
    from videos_longos import render_melhores as rm

    avisos, picos = [], {}
    plano = {**plano, "efeitos": [dict(e) for e in plano.get("efeitos") or []], "som_cartao": None}
    if plano.get("cartoes"):
        som, _ = rm.som_de_transicao({0: {"volume": volume}}, ident)
        plano["som_cartao"] = [str(som[0]), som[1]] if som else None
    com_som = [e for e in plano["efeitos"] if e.get("som")]
    if com_som:
        pastas, voz = biblioteca.listar("efeito"), max(volume or [0.8]) * 60 - 60
        for e in com_som:
            opcoes = pastas.get(e["som"]["categoria"]) or {}
            if not opcoes:
                avisos.append(f"Não há nenhum som na pasta efeitos\\{e['som']['categoria']}: esse efeito sai sem som.")
                continue
            arq = opcoes[biblioteca.sortear(sorted(opcoes), f"{e['som']['categoria']}-{e['tempo']:.1f}")]
            if arq not in picos:
                picos[arq] = rm._pico_do_efeito(arq)
            e["arquivo_som"] = [str(arq), round(voz + e["som"]["db"] - picos[arq], 2)]
    return plano, list(dict.fromkeys(avisos))


# --------------------------------------------------------------------------- o comando de cada pedaco


def ass_cartao(texto: str, dur: float, L: int, A: int, ident: dict) -> str:
    """O cartao: o tempo do salto grande, na cor de destaque; embaixo, o que se fez. Lugar novo: uma linha so."""
    tempo, resto = costura.destaque(texto)
    maior = max((len(p) for p in texto.split()), default=1)
    # palavra enorme sem espaco nao quebra a linha: a letra diminui ate ela caber
    tam, margem = max(22, int(min(A * 0.075, L * 0.8 / (0.7 * maior)))), int(L * 0.1)
    branco, preto = transicoes.cor_ass(ident["cor_texto"]), transicoes.cor_ass(ident["cor_contorno"])
    estilo = (f"Style: Cartao,{ident['fonte']},{tam},{branco},{branco},{preto},&H80000000,-1,0,0,0,100,100,0,0,1,"
              f"{max(2, tam // 14)},2,5,{margem},{margem},0,1")  # fmt: skip
    cor = "{\\1c&H" + transicoes.cor_ass(ident["cor_destaque"])[4:] + "&}"
    volta = "{\\1c&H" + branco[4:] + "&}"
    if tempo and resto:
        linha = f"{cor}{{\\fs{int(tam * 1.35)}}}{transicoes.esc_ass(tempo)}\\N{volta}{{\\fs{int(tam * 0.8)}}}" + (
            transicoes.esc_ass(resto))  # fmt: skip
    else:
        linha = (cor if tempo else "") + transicoes.esc_ass(texto)
    ms = int(min(220, dur * 250))
    return "\n".join(transicoes._cabecalho(L, A, [estilo]) + [
        f"Dialogue: 0,{transicoes._t(0)},{transicoes._t(dur)},Cartao,,0,0,0,,{{\\fad({ms},{ms})}}{linha}"]) + "\n"  # fmt: skip


def legenda(parte: tuple, fps, cena: dict) -> str:
    """O .ass deste pedaco ("" = sem texto na tela)."""
    extra, L, A, ident = parte[7], cena["largura"], cena["altura"], cena["ident"]
    if extra.get("tipo") == "cartao":
        return ass_cartao(extra["texto"], float(parte[1] / fps), L, A, ident)
    if extra.get("tipo") == "recap":
        maior = copy.deepcopy(ident)
        maior["selo"].update(tamanho=0.042, opacidade=0.9)
        return transicoes.ass_selo(RECAP_TEXTO, float(parte[1] / fps), L, A, maior, cena["lado"])
    return imagem_melhores.ass_textos(extra["textos"], L, A, ident, cena["lado"]) if extra.get("textos") else ""


def _imagem(parte: tuple, fps, base: Path, cena: dict, dur: float) -> tuple:
    """(entrada 0, filtro que termina em [v] ou "", filtros simples do -vf)."""
    q, n, fade_in, fade_out, vel, _, _, extra = parte
    L, A = cena["largura"], cena["altura"]
    fades = ([f"fade=t=in:st=0:d={fade_in:.3f}"] if fade_in > 0 else []) + (
        [f"fade=t=out:st={max(0.0, dur - fade_out):.4f}:d={fade_out:.3f}"] if fade_out > 0 else [])  # fmt: skip
    texto = [f"subtitles={base.name}.ass"]
    if extra.get("tipo") == "cartao":
        entrada = ["-ss", f"{float(q / fps):.6f}", "-t", "1"]
        return entrada, transicoes.filtro_cartela(L, A, n, fps, cena["ident"], f"{base.name}.ass", parado=True), []
    if extra.get("tipo") == "recap":
        from videos_longos.render_melhores import _escala

        cadeia = [_escala(L, A, fps, True), f"eq=saturation={RECAP_COR}", *texto, *fades, "format=yuv420p"]
        return ["-ss", f"{extra['de']:.6f}", "-t", f"{dur + 1:.3f}"], f"[0:v:0]{','.join(cadeia)}[v]", []
    entrada = ["-ss", f"{float(q / fps):.6f}", "-t", f"{float(n / fps) + 1:.3f}"]
    rapido = [f"setpts=PTS/{vel:.4f}", f"fps={fps}"] if vel != 1.0 else []  # sem o fps a imagem atrasa 2 quadros
    if not extra.get("fx") and not extra.get("textos"):
        return entrada, "", rapido + fades
    meio = imagem_melhores.filtros("v0", "v1", extra.get("fx") or [], L, A, fps)
    depois = [*(texto if extra.get("textos") else []), *fades, "format=yuv420p"]
    return entrada, (f"[0:v:0]{','.join([*rapido, f'fps={fps}:start_time=0', 'format=yuv420p'])}[v0];{meio};"
                     f"[v1]{','.join(depois)}[v]"), []  # fmt: skip


def _limites(antes: float, depois: float) -> list:
    """[entra, sai]: o maximo de tempo que o som deste pedaco pode levar para aparecer e para sumir, conforme a pausa que
    existe antes da primeira palavra e depois da ultima."""
    return [round(max(0.0, min(9.0, folga - costura.FOLGA_PALAVRA)), 3) for folga in (antes, depois)]


def proteger_palavras(lista: list, fps, palavras: list) -> list:
    """Na emenda a imagem some e aparece em 0,2 s, e o som ia junto: uma palavra dita perto do corte perdia o fim ou o
    comeco. Aqui, onde a pausa nao basta, o pedaco ganha extra["som"] = o limite de cada lado (a imagem nao muda).
    palavras = [(inicio, fim)] da live em ordem."""
    falas, out = costura.Falas(palavras), []
    for p in lista:
        q, n, fade_in, fade_out, vel, cola_ini, cola_fim = p[:7]
        extra = p[7] if len(p) > 7 else {}
        if extra.get("tipo"):  # cartao nao tem som dele; o clipe da recapitulacao ja vem com o limite
            out.append(p)
            continue
        entra = extra["antes"][1] if extra.get("antes") else 0.0 if cola_ini else fade_in
        sai = extra["depois"][1] if extra.get("depois") else 0.0 if cola_fim else fade_out
        som = _limites(falas.ate_a_primeira(float(q / fps)) / vel, falas.desde_a_ultima(float((q + n) / fps)) / vel)
        out.append((*p[:7], {**extra, "som": som}) if som[0] < entra or som[1] < sai else p)
    return out


def comando(ffmpeg, video, parte: tuple, fps, base: Path, args_video: list, cena: dict) -> list:
    """O comando que gera base.mp4 + base.wav (PCM do mesmo tamanho) de um pedaco com "extra". Rodar DENTRO da pasta de base
    (o .ass vai pelo nome: o ":" do disco quebra o filtro no Windows)."""
    _q, n, fade_in, fade_out, vel, cola_ini, cola_fim, extra = parte
    tipo = extra.get("tipo") or ""
    n_saida = n if tipo else max(1, int(round(n / vel)))
    dur, amostras = float(n_saida / fps), int(round(n_saida / fps * TAXA))
    limpo, formato = som_no_tempo(TAXA), "aformat=sample_fmts=flt:channel_layouts=stereo"
    ponta = 0.015 if cena.get("fade_audio") is None else max(0.005, float(cena["fade_audio"]))
    entrada, filtro_v, vf = _imagem(parte, fps, base, cena, dur)
    entradas = [*entrada, "-i", extra["video"] if tipo == "recap" else str(video)]
    antes, depois = extra.get("antes"), extra.get("depois")

    # o som do proprio pedaco
    if tipo == "cartao":
        sons = [f"anullsrc=r={TAXA}:cl=stereo,atrim=end_sample={amostras},{formato}[s0]"]
    else:
        limite = extra.get("som") or (9.0, 9.0)
        entra = max(ponta, min(limite[0], antes[1] if antes else 0.0 if cola_ini else fade_in))
        sai = max(ponta, min(limite[1], depois[1] if depois else 0.0 if cola_fim else fade_out))
        entra, sai = 0.0 if cola_ini and not antes else entra, 0.0 if cola_fim and not depois else sai
        ritmo = f",atempo={vel:.4f}" if vel != 1.0 else ""
        volume = f",volume={extra['ganho']:.2f}dB" if extra.get("ganho") else ""
        fades = (f",afade=t=in:st=0:d={entra:.3f}" if entra else "") + (
            f",afade=t=out:st={max(0.0, dur - sai):.4f}:d={sai:.3f}" if sai else "")  # fmt: skip
        sons = [f"[0:a:0]{limpo}{ritmo}{volume},{formato},apad,atrim=end_sample={amostras}{fades}[s0]"]
    # o que passa por cima: a cena de antes sumindo, a proxima chegando, os efeitos sonoros
    for quando, trecho in (("antes", antes), ("depois", depois)):
        if trecho:
            t, seg = trecho
            i = entradas.count("-i")
            entradas += ["-ss", f"{max(0.0, t):.6f}", "-t", f"{seg + 0.5:.3f}", "-i", str(video)]
            jeito = "out" if quando == "antes" else "in"
            atraso = "" if quando == "antes" else f",adelay={max(0, amostras - int(round(seg * TAXA)))}S:all=1"
            sons.append(f"[{i}:a:0]{limpo},{formato},apad,atrim=end_sample={int(round(seg * TAXA))},"
                        f"afade=t={jeito}:st=0:d={seg:.3f}{atraso}[s{len(sons)}]")  # fmt: skip
    for t, arq, db in extra.get("sons") or []:
        i = entradas.count("-i")
        entradas += ["-i", str(arq)]
        sons.append(f"[{i}:a:0]aresample={TAXA},{formato},volume={db:.2f}dB,adelay={int(round(t * TAXA))}S:all=1"
                    f"[s{len(sons)}]")  # fmt: skip
    nomes = [f"[s{k}]" for k in range(len(sons))]
    juntar = misturar(nomes, amostras) + "," if len(sons) > 1 else nomes[0]
    filtro_a = ";".join(sons) + f";{juntar}aformat=sample_fmts=s16:channel_layouts=stereo[a]"
    escala = fps.numerator * (1000 if fps.denominator == 1 else 1)
    return [str(ffmpeg), "-hide_banner", "-nostdin", "-loglevel", "error", "-y", *entradas,
            "-filter_complex", f"{filtro_v};{filtro_a}" if filtro_v else filtro_a,
            "-map", "[v]" if filtro_v else "0:v:0", "-frames:v", str(n_saida), *(["-vf", ",".join(vf)] if vf else []),
            *args_video, "-pix_fmt", "yuv420p", "-fps_mode", "cfr", "-r", str(fps), "-video_track_timescale", str(escala),
            "-an", str(base.with_suffix(".mp4")), "-map", "[a]", "-vn", "-c:a", "pcm_s16le",
            str(base.with_suffix(".wav"))]  # fmt: skip


# --------------------------------------------------------------------------- do projeto para a costura (editar_episodio.py)


def transicao_do_outro(cfg: dict) -> float:
    """Segundos da transicao para o outro ("outro_transicao" no config.json)."""
    from videos_longos.outro import TRANSICAO

    try:
        return max(0.05, float(cfg.get("outro_transicao", TRANSICAO)))
    except (TypeError, ValueError):
        return TRANSICAO


def preparar(ctx: dict, cfg: dict, recap: dict | None = None) -> dict:
    """O ctx do editar_episodio.py com o plano costurado e a "cena" (tamanho do video, identidade do canal, lado do selo).
    Costura desligada no config.json: o ctx como veio."""
    from autoedit import momentos_v2
    from nucleo.video import dimensoes_video

    m = costura.material(ctx["pasta"], ctx["video"], ctx["dados"], cfg, recap,
                         transicao_do_outro(cfg) if ctx.get("outro") else 0.0)  # fmt: skip
    plano = costura.costurar(ctx["plano"], m)
    if plano is ctx["plano"]:
        return ctx
    ident = transicoes.identidade({}, cfg)
    plano, avisos = resolver_sons(plano, momentos_v2.volumes_guardados(ctx["pasta"], ctx["video"]), ident)
    plano["avisos"] = [*plano["avisos"], *avisos]
    L, A = dimensoes_video(ctx["video"])
    return {**ctx, "plano": plano, "cena": {"largura": L, "altura": A, "ident": ident, "fade_audio": plano.get("fade_audio"),
                                            "lado": transicoes.lado_do_selo(m["camera"])}}  # fmt: skip


def assinatura_da_cena(cena: dict) -> dict:
    """O que, mudando, obriga a refazer os pedacos com algo da costura."""
    return {
        "versao": VERSAO,
        "ident": cena["ident"],
        "lado": cena["lado"],
        "tamanho": [cena["largura"], cena["altura"]],
    }


def resumo(plano: dict) -> str:
    """ "3 cartões · 5 emendas com o som atravessando · 2 efeitos": o que a costura pos neste episodio ("" = nada)."""

    def conta(n: int, um: str, varios: str) -> list:
        return [f"{n} {um if n == 1 else varios}"] if n else []

    emendas = [e["tipo"] for e in (plano.get("emendas") or {}).values()]
    partes_ = conta(len(plano.get("cartoes") or {}), "cartão", "cartões")
    partes_ += conta(emendas.count("l") + emendas.count("j"), "emenda com o som atravessando",
                     "emendas com o som atravessando")  # fmt: skip
    partes_ += conta(len(plano.get("efeitos") or []), "efeito", "efeitos")
    partes_ += conta(len(plano.get("contadores") or []), "tentativa numerada", "tentativas numeradas")
    if plano.get("cheia"):
        partes_ += conta(len(plano.get("musica") or []), "entrada de música", "entradas de música")
    if plano.get("recap"):
        partes_.append(f"recapitulação de {float(plano['recap']['quadros'] / plano['fps']):.0f} s")
    return " · ".join(partes_)


def parados(plano: dict, palavras: list, n_ultimo: int, dur_outro: float, transicao: float) -> int:
    """Quantos quadros o ultimo fica parado para a ultima palavra acabar antes de o outro comecar a entrar. palavras =
    [(inicio, fim)] da live em ordem; n_ultimo = quadros do pedaco que termina no outro."""
    from videos_longos.outro import juncao

    fps = plano["fps"]
    q, n = plano["trechos"][-1]
    comeco, fim = float(q / fps), float((q + n) / fps)
    k = bisect_right(palavras, (fim - 0.02,)) - 1
    if k < 0 or palavras[k][1] <= comeco:
        return 0
    acaba, out = min(palavras[k][1], fim) + 0.12, 0
    for _ in range(2):  # pedaco curtinho: com mais quadros a transicao tambem pode crescer
        d, _mais = juncao(n_ultimo + out, fps, dur_outro, transicao)
        out = max(0, int(-(-(acaba - (fim - d)) * fps // 1)))
    return out


def so_a_emenda(plano: dict, tempo: float, cada_lado: float = 5.0) -> dict | None:
    """O plano so com o fim do trecho de antes e o comeco do de depois do corte que tem o instante "tempo" da live (para
    assistir so a emenda, com o cartao e o som dela). None = nao ha emenda ali."""
    fps, trechos = plano["fps"], plano["trechos"]
    k = bisect_right([q for q, _ in trechos], int(round(tempo * fps)))
    if not 0 < k < len(trechos) or tempo < float(sum(trechos[k - 1]) / fps) - 1:
        return None
    vel, m = plano.get("velocidades") or {}, int(cada_lado * fps)
    (qa, na), (qb, nb) = trechos[k - 1], trechos[k]
    ma, mb = min(na, int(m * vel.get(k - 1, 1))), min(nb, int(m * vel.get(k, 1)))
    um = {
        campo: {1: plano[campo][k]} if k in (plano.get(campo) or {}) else {}
        for campo in ("emendas", "cartoes", "inseridos")
    }
    return {**plano, **um, "trechos": [(qa + na - ma, ma), (qb, mb)], "secas": {1} if k in plano["secas"] else set(),
            "velocidades": {i: vel[j] for i, j in ((0, k - 1), (1, k)) if j in vel}, "recap": None, "efeitos": [],
            "contadores": [], "musica": []}  # fmt: skip


def trilha(ffmpeg, plano: dict, entrada: list, palavras: list, cfg: dict, serie: str, destino: Path) -> tuple:
    """(arquivo com a musica da recapitulacao e da montagem das tentativas, ou None; avisos). entrada = o som do episodio
    ja junto (editar_episodio.entrada_do_som): o volume da musica e medido contra a voz daquele pedaco."""
    from videos_longos import mixagem_longo as mix
    from videos_longos.episodios import tempo_final

    janelas = [x for x in plano.get("musica") or [] if x["fim"] - x["inicio"] >= mix.JANELA_MIN]
    if not janelas:
        return None, []
    conf = mix.config_mix(cfg)
    janelas, avisos = mix.escolher_faixas(janelas, conf, serie, mix.usadas_antes(serie))
    if not janelas:
        return None, avisos
    for x in janelas:
        m = mix.medir(ffmpeg, ["-ss", f"{x['inicio']:.3f}", "-t", f"{x['fim'] - x['inicio']:.3f}", *entrada])
        x["ganho"] = round(max(-20.0, min(12.0, m["i"] - mix.CLIPE_LUFS)), 1) if m else 0.0
    final = tempo_final(plano)
    conversa = mix.falas([(final(a), final(b)) for a, b in palavras], 0.9)
    conversa += [(x["inicio"], x["fim"]) for x in janelas if x["motivo"] == "recapitulacao"]  # os clipes sao de fala
    piadas = [final(e["tempo"]) for e in plano.get("efeitos") or []]
    if not mix.gravar_trilha(ffmpeg, janelas, sorted(conversa), piadas, conf, janelas[-1]["fim"], destino):
        return None, avisos
    mix.registrar_usadas(serie, janelas)
    return destino, avisos
