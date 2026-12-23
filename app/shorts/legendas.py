# Legendas dos Shorts: pega as palavras da transcricao, encaixa o texto corrigido pelo Claude
# no tempo de cada palavra e escreve o arquivo .ass (legenda, titulo, gancho e final).
import difflib
import os
import re
import shutil
import struct
import subprocess
import unicodedata
from functools import lru_cache
from itertools import combinations
from pathlib import Path

from nucleo.comum import config_compartilhada, gravar_json, ler_json, ler_vocabulario
from nucleo.video import ALT, LARG, extrair_audio
from nucleo.whisper import carregar_whisper
from shorts.pessoas import QuemFala, chave_voz, cor_ass

CFG = config_compartilhada()


def norm(p: str) -> str:
    p = unicodedata.normalize("NFD", p.lower())
    p = "".join(c for c in p if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", p)


def palavras_brutas(segmentos, ini, fim):
    out = []
    for s in segmentos:
        if s["fim"] < ini or s["inicio"] > fim:
            continue
        for w in s.get("palavras", []):
            if w["f"] > ini and w["i"] < fim:
                out.append(dict(w))
    return out


def aplicar_correcoes(palavras, correcoes: dict):
    if not correcoes:
        return palavras
    mapa = {norm(k): v for k, v in correcoes.items()}
    for w in palavras:
        m = re.match(r"^(\W*)(.*?)(\W*)$", w["p"])
        chave = norm(m.group(2)) if m else norm(w["p"])
        if chave in mapa:
            w["p"] = f"{m.group(1)}{mapa[chave]}{m.group(3)}" if m else mapa[chave]
    return palavras


PAUSA = 0.6  # silencio maior que isso entre duas palavras conta como pausa (a legenda nao pode cobrir)
TEMPO_POR_PALAVRA = 0.35  # palavra que o Whisper nao ouviu: quanto tempo ela ganha, colada na fala vizinha


def duracao_maxima(palavra: str) -> float:
    """Quanto tempo uma palavra pode durar na legenda (mais letras = mais tempo; folga para fala arrastada)."""
    return max(0.6, 0.35 + 0.09 * len(norm(palavra)))


def encurtar_esticadas(palavras: list) -> list:
    """O Whisper as vezes marca o comeco de uma palavra bem antes de ela ser falada (em geral a primeira depois
    de um silencio), e a legenda aparecia adiantada. Palavra longa demais: o comeco vai para perto do fim."""
    for w in palavras:
        limite = duracao_maxima(w["p"])
        if w["f"] - w["i"] > limite:
            w["i"] = round(w["f"] - limite, 3)
    return palavras


def _distribuir_na_fala(tokens, brutas):
    """Reparte as palavras novas pelo tempo em que ha FALA nas palavras originais, pulando as pausas."""
    blocos = []  # trechos de fala seguidos: [inicio, fim]
    for w in brutas:
        if blocos and w["i"] - blocos[-1][1] <= PAUSA:
            blocos[-1][1] = max(blocos[-1][1], w["f"])
        else:
            blocos.append([w["i"], w["f"]])
    if len(blocos) <= 1:
        return _distribuir(tokens, brutas[0]["i"], brutas[-1]["f"])
    falado = sum(b - a for a, b in blocos)
    out = []
    for w in _distribuir(tokens, 0.0, falado):  # tempo "so de fala" -> tempo de verdade
        meio, resto, lugar = (w["i"] + w["f"]) / 2, 0.0, blocos[-1]
        for a, b in blocos:
            if meio <= resto + (b - a):
                lugar = (a, b)
                break
            resto += b - a
        a, b = lugar
        out.append({"i": max(a, a + w["i"] - resto), "f": min(b, a + w["f"] - resto), "p": w["p"]})
    return out


def _distribuir(tokens, ini, fim):
    pesos = [max(1, len(norm(t))) for t in tokens]
    total = sum(pesos)
    out, t = [], ini
    for tok, p in zip(tokens, pesos):
        d = (fim - ini) * p / total
        out.append({"i": t, "f": t + d, "p": tok})
        t += d
    return out


def _tokens_legenda(texto: str):
    """Separa as palavras da legenda. Trechos entre [[ ]] sao "nao tenho certeza":
    nesses, vale o que o audio (Whisper) entendeu."""
    toks, incerto = [], []
    for m in re.finditer(r"\[\[(.+?)\]\]|(\S+)", texto):
        palavras = m.group(1).split() if m.group(1) is not None else [m.group(2)]
        for t in palavras:
            if not norm(t) and toks:  # pontuacao solta: gruda na palavra anterior
                toks[-1] += t
                continue
            if norm(t):
                toks.append(t)
                incerto.append(m.group(1) is not None)
    return toks, incerto


FALA_ESQUECIDA = 5  # palavras seguidas: menos que isto, foi correcao (repeticao, "ne", "tipo"); mais, foi esquecimento


def alinhar(brutas, texto: str):
    """Usa o texto corrigido (escrito pelo Claude) com o tempo das palavras do Whisper."""
    alvo, incerto = _tokens_legenda(texto)
    if not brutas or not alvo:
        return brutas
    a = [norm(w["p"]) for w in brutas]
    b = [norm(t) for t in alvo]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    if sm.ratio() < 0.3:
        print("   [AVISO] a legenda corrigida ficou muito diferente do audio; usando a transcricao.")
        return brutas
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                w = brutas[i1 + k]
                nova = {"i": w["i"], "f": w["f"], "p": alvo[j1 + k]}
                if incerto[j1 + k]:
                    nova["inc"] = True  # o Claude nao teve certeza: o editor destaca em amarelo
                out.append(nova)
        elif tag == "replace":
            if any(incerto[j1:j2]):
                out += [dict(w, inc=True) for w in brutas[i1:i2]]
            else:
                out += _distribuir_na_fala(alvo[j1:j2], brutas[i1:i2])
        elif tag == "insert":
            toks = [t for t, inc in zip(alvo[j1:j2], incerto[j1:j2]) if not inc]
            if not toks:
                continue
            n = len(toks)
            ini = out[-1]["f"] if out else (brutas[0]["i"] - 0.25 * n)
            fim = brutas[i1]["i"] if i1 < len(brutas) else ini + 0.3 * n
            if i1 < len(brutas) and fim - ini > TEMPO_POR_PALAVRA * n + PAUSA:
                ini = fim - TEMPO_POR_PALAVRA * n  # tem silencio antes: cola na fala que vem depois
            if fim - ini < 0.12 * n:
                fim = ini + 0.12 * n
            out += _distribuir(toks, ini, fim)
        elif i2 - i1 >= FALA_ESQUECIDA:
            out += brutas[i1:i2]  # a legenda corrigida veio pela metade: aqui vale a transcricao
        # palavra solta que nao esta na legenda corrigida -> some
    ultimo = -1e9
    for w in out:
        w["i"] = max(w["i"], ultimo)
        w["f"] = max(w["f"], w["i"] + 0.06)
        ultimo = w["i"]
    return out


VERSAO_CACHE = 2  # 2: retranscricao com o filtro de silencio e conferida com a original (a 1 podia escorregar)
JANELA_CONFERE = 30.0  # confere o tempo das palavras em pedacos de 30 s (o tamanho do pedaco do Whisper)
DIFERENCA_MAXIMA = 1.0  # se num pedaco as palavras ficaram, no meio, mais de 1 s longe da original: descarta


def combina_com_a_original(novas: list, originais: list) -> bool:
    """A retranscricao tem os tempos parecidos com os da transcricao original? Em trecho longo, com barulho de
    jogo e musica, o Whisper as vezes vai "escorregando" e a legenda sai toda fora do tempo. Compara as mesmas
    palavras nas duas, em pedacos de 30 s: se em algum pedaco a diferenca for grande, nao combina."""
    if len(originais) < 8 or not novas:
        return bool(novas)  # pouca fala para comparar
    a = [norm(w["p"]) for w in originais]
    b = [norm(w["p"]) for w in novas]
    pares = []
    for bloco in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(bloco.size):
            o, n = originais[bloco.a + k], novas[bloco.b + k]
            if a[bloco.a + k]:
                pares.append((o["i"], abs(o["i"] - n["i"])))
    if len(pares) < 0.3 * min(len(a), len(b)):
        return False  # quase nada bate: a retranscricao saiu muito diferente
    inicio = originais[0]["i"]
    pedacos = {}
    for t, dif in pares:
        pedacos.setdefault(int((t - inicio) // JANELA_CONFERE), []).append(dif)
    for difs in pedacos.values():
        difs.sort()
        if len(difs) >= 3 and difs[len(difs) // 2] > DIFERENCA_MAXIMA:
            return False
    return True


class Retranscritor:
    """Transcreve de novo so o trecho do corte, com o modelo mais preciso (se tiver placa de video).
    Usa as mesmas opcoes da transcricao do video (filtro de silencio) e confere o resultado com a original:
    se os tempos escorregaram, fica a original. O resultado fica guardado em retranscricao_cache.json."""

    def __init__(self, pasta: Path):
        self.modo = str(CFG.get("retranscrever_cortes", "auto")).lower()
        self.arq = pasta / "retranscricao_cache.json"
        self.cache = self._ler_cache()
        self.modelo = None
        self.tentou = False
        self.vocab = ", ".join(ler_vocabulario())

    def _ler_cache(self) -> dict:
        """Cache da versao atual. O de versao antiga (podia ter tempos escorregados) vira .bak.json e e refeito."""
        dados = ler_json(self.arq, {}) or {}
        if isinstance(dados, dict) and dados.get("versao") == VERSAO_CACHE:
            return dados.get("trechos") or {}
        if dados:
            gravar_json(self.arq.with_name("retranscricao_cache.bak.json"), dados)
        return {}

    def _gravar_cache(self):
        gravar_json(self.arq, {"versao": VERSAO_CACHE, "trechos": self.cache})

    def palavras(self, video: Path, ini: float, fim: float, originais: list | None = None):
        """Palavras do trecho retranscritas, ou None/[] para usar a transcricao original."""
        chave = f"{ini:.2f}-{fim:.2f}"
        if chave in self.cache:
            return [dict(w) for w in self.cache[chave]]
        if self.modo in ("false", "nao", "não", "0", "off"):
            return None
        if not self.tentou:
            self.tentou = True
            try:
                print("Legenda de alta precisao: vou transcrever cada corte de novo.")
                permitir_cpu = self.modo in ("true", "sim", "1", "on", "cpu")
                self.modelo, _ = carregar_whisper(CFG, [CFG["modelo_precisao"], CFG["modelo_gpu"]], permitir_cpu)
                if self.modelo is None:
                    print("(sem placa de video: usando a transcricao original)\n")
            except Exception as e:
                print(f"[AVISO] Nao consegui carregar o Whisper ({e}). Usando a transcricao original.\n")
                self.modelo = None
        if self.modelo is None:
            return None
        try:
            audio = extrair_audio(video, ini, fim - ini)
            op = dict(  # as mesmas opcoes da transcricao do video (sem elas, trecho longo escorregava)
                language=CFG["idioma"],
                word_timestamps=True,
                beam_size=5,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 500},
                condition_on_previous_text=False,
            )
            if self.vocab:
                op["hotwords"] = self.vocab
            try:
                segs, _ = self.modelo.transcribe(audio, **op)
            except TypeError:
                op.pop("hotwords", None)
                segs, _ = self.modelo.transcribe(audio, **op)
            out = [
                {"i": round(ini + w.start, 3), "f": round(ini + w.end, 3), "p": w.word.strip()}
                for s in segs
                for w in (s.words or [])
                if w.word.strip()
            ]
        except Exception as e:
            print(f"   [AVISO] retranscricao falhou ({e}); usando a original.")
            return None
        if originais is not None and not combina_com_a_original(out, originais):
            print("   [AVISO] a retranscricao saiu com os tempos fora do lugar; usando a transcricao original.")
            out = []  # guardado vazio: nas proximas vezes usa a original direto
        self.cache[chave] = out
        self._gravar_cache()
        return [dict(w) for w in out]


def palavras_do_trecho(segmentos, retrans, video, ini, fim, legenda, correcoes):
    originais = palavras_brutas(segmentos, ini, fim)
    palavras = retrans.palavras(video, ini, fim, originais)
    if not palavras:
        palavras = originais
    palavras = encurtar_esticadas(aplicar_correcoes(palavras, correcoes))
    if legenda:
        palavras = alinhar(palavras, legenda)
    return [w for w in palavras if w["f"] > ini and w["i"] < fim]


def relativas(palavras, base, dur):
    out = []
    for w in palavras:
        i, f = max(0.0, w["i"] - base), min(dur, w["f"] - base)
        if f > i:
            out.append({**w, "i": i, "f": f})
    return out


def esc_ass(t: str) -> str:
    return t.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def texto_multilinha(t: str) -> str:
    partes = re.split(r"\\n|\n|\|", t)
    return r"\N".join(esc_ass(p.strip()) for p in partes if p.strip())


def ass_tempo(seg: float) -> str:
    seg = max(0.0, seg)
    h = int(seg // 3600)
    m = int(seg % 3600 // 60)
    s = seg % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def agrupar(palavras, por_grupo):
    grupos, atual = [], []
    for w in palavras:
        if atual and (
            len(atual) >= por_grupo or w["i"] - atual[-1]["f"] > 0.6 or chave_voz(w) != chave_voz(atual[-1])
        ):  # trocou quem fala: legenda nova
            grupos.append(atual)
            atual = []
        atual.append(w)
        if w["p"] and w["p"][-1] in ".!?":
            grupos.append(atual)
            atual = []
    if atual:
        grupos.append(atual)
    return grupos


# ------------------------------------------------------------------ onde o texto pode ficar e quanto ele ocupa
AREA_SEGURA = (110, 290, 930, 1300)  # x1, y1, x2, y2 em 1080x1920: fora disso o celular tapa com botoes e o nome do canal
POSICAO_ANTIGA = 520  # "posicao_legenda" que vinha com o Studio: a legenda descia ate y 1400 (fora da area segura)
SOMBRA = 2
RESPIRO = 14  # espaco entre um texto e outro, ou entre o texto e a camera
MAIOR_NO_GRITO = 1.18  # a palavra gritada cresce 18% enquanto e falada
LETRA_SEM_FONTE = 0.62  # sem achar o arquivo da fonte: largura de cada letra em partes do tamanho (com folga)


def area_segura() -> tuple:
    """(x1, y1, x2, y2) onde o texto pode ficar ("shorts_area_segura" do config). Numero errado = o que vem no Studio."""
    try:
        x1, y1, x2, y2 = (float(v) for v in CFG.get("shorts_area_segura") or AREA_SEGURA)
    except (TypeError, ValueError):
        return AREA_SEGURA
    cabe = 0 <= x1 and x1 + 300 <= x2 <= LARG and 0 <= y1 and y1 + 300 <= y2 <= ALT
    return (x1, y1, x2, y2) if cabe else AREA_SEGURA


def margem_lateral() -> int:
    """A mesma margem dos dois lados: o texto continua no meio da tela e nao entra embaixo dos botoes da direita."""
    x1, _, x2, _ = area_segura()
    return int(max(x1, LARG - x2))


def base_da_legenda(com_camera: bool) -> float:
    """Ate que altura (y) a legenda desce. Com a camera em cima, ela para um pouco acima do meio do jogo: no meio fica a
    mira (ou o personagem), que o texto tapava."""
    base = area_segura()[3]
    if com_camera:
        alto = int(CFG.get("altura_camera", 600))
        base = min(base, max((alto + ALT) / 2 - 80, area_segura()[1] + 300))
    return base


def posicao_do_dono() -> int | None:
    """A "posicao_legenda" que o dono escolheu (vale sempre a dele), ou None se ele nunca mudou."""
    try:
        valor = int(CFG.get("posicao_legenda", POSICAO_ANTIGA))
    except (TypeError, ValueError):
        return None
    return None if valor == POSICAO_ANTIGA else valor


def aviso_da_posicao() -> str:
    """Frase para o registro quando a posicao escolhida pelo dono deixa a legenda onde o celular tapa ("" = tudo bem)."""
    dele, y2 = posicao_do_dono(), area_segura()[3]
    if dele is None or ALT - dele <= y2:
        return ""
    return (f"a legenda esta na posicao que voce escolheu (posicao_legenda = {dele}), mais baixa que a area livre do celular: "
            f"o nome do canal pode tapar. Para o Studio cuidar disso, volte para {POSICAO_ANTIGA}.")  # fmt: skip


def topo_da_legenda(base: float, mostrar_nome: bool = False) -> float:
    """Ate que altura a legenda sobe quando ocupa duas linhas (mais o nome de quem fala)."""
    dele, tam = posicao_do_dono(), int(CFG["tamanho_legenda"])
    pe = ALT - dele if dele is not None else base
    return pe - 2 * tam - (max(30, tam // 2) if mostrar_nome else 0) - 2 * float(CFG.get("borda_legenda", 4))


def _ler_fonte(arq: Path) -> dict:
    """{"altura", "largura": funcao(letra)} de um arquivo .ttf, .otf ou .ttc, nas medidas dele. altura = a que vale como
    "Fontsize" no .ass (a mesma conta da libass, conferida com texto desenhado)."""
    b = arq.read_bytes()

    def u16(p, n=1):
        v = struct.unpack_from(f">{n}H", b, p)
        return v if n > 1 else v[0]

    comeco = struct.unpack_from(">I", b, 12)[0] if b[:4] == b"ttcf" else 0
    tab = {}
    for k in range(u16(comeco + 4)):
        nome, _, onde, _ = struct.unpack_from(">4sIII", b, comeco + 12 + 16 * k)
        tab[nome.decode("latin-1")] = onde
    sobe, desce = struct.unpack_from(">hh", b, tab["hhea"] + 4)
    altura = sobe - desce
    if "OS/2" in tab:
        altura = sum(u16(tab["OS/2"] + 74, 2)) or altura
    medidas, mapa, cmap = u16(tab["hhea"] + 34), None, tab["cmap"]
    for k in range(u16(cmap + 2)):
        plataforma, _, onde = struct.unpack_from(">HHI", b, cmap + 4 + 8 * k)
        if plataforma in (0, 3) and u16(cmap + onde) == 4:
            mapa = cmap + onde
    if mapa is None:
        raise ValueError("fonte sem a tabela de letras que o Studio le")
    n = u16(mapa + 6) // 2
    fins, comecos = u16(mapa + 14, n), u16(mapa + 16 + 2 * n, n)
    soma, desvio = u16(mapa + 16 + 4 * n, n), mapa + 16 + 6 * n

    def largura(letra: str) -> int:
        c = ord(letra)
        for k in range(n):
            if c <= fins[k]:
                break
        else:
            k = None
        g = 0
        if k is not None and comecos[k] <= c:
            pulo = u16(desvio + 2 * k)
            g = c if pulo == 0 else u16(desvio + 2 * k + pulo + 2 * (c - comecos[k]))
            g = (g + soma[k]) & 0xFFFF if g or pulo == 0 else 0
        return u16(tab["hmtx"] + 4 * min(g, medidas - 1))

    return {"altura": altura, "largura": largura}


def _arquivo_da_fonte(nome: str) -> Path | None:
    """O arquivo que o ffmpeg vai usar para esta fonte, em negrito: no Windows, pela lista de fontes instaladas; no Linux,
    pelo fontconfig (o mesmo que ele usa)."""
    try:
        import winreg
    except ImportError:
        programa = shutil.which("fc-match")
        if not programa:
            return None
        r = subprocess.run([programa, "-f", "%{file}", f"{nome}:bold"], capture_output=True, text=True)
        return Path(r.stdout) if r.stdout else None
    pastas = {winreg.HKEY_LOCAL_MACHINE: Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Fonts",
              winreg.HKEY_CURRENT_USER: Path(os.environ.get("LOCALAPPDATA", "")) / r"Microsoft\Windows\Fonts"}  # fmt: skip
    achadas = {}
    for raiz, pasta in pastas.items():
        try:
            with winreg.OpenKey(raiz, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as chave:
                for k in range(winreg.QueryInfoKey(chave)[1]):
                    rotulo, arquivo, _ = winreg.EnumValue(chave, k)
                    for parte in re.sub(r"\(.*?\)", "", str(rotulo)).split("&"):
                        achadas.setdefault(parte.strip().lower(), pasta / str(arquivo))
        except OSError:
            continue
    return achadas.get(f"{nome} bold".lower()) or achadas.get(nome.lower())


@lru_cache(maxsize=8)
def _medidas(nome: str):
    """A funcao que diz a largura de uma letra, em partes do tamanho da fonte. Sem achar o arquivo: uma conta com folga."""
    try:
        fonte = _ler_fonte(_arquivo_da_fonte(nome))
        return lru_cache(maxsize=1024)(lambda letra: fonte["largura"](letra) / fonte["altura"])
    except Exception:  # noqa: BLE001 (fonte estranha ou que nao existe neste PC: medir por alto nao pode parar o Short)
        return lambda letra: LETRA_SEM_FONTE * (0.6 if letra in " .,!?:;'-iIl1" else 1.0)


def largura_do_texto(texto: str, tamanho: float) -> float:
    """Quantos pixels este texto ocupa na tela, com a fonte do config neste tamanho."""
    medida = _medidas(str(CFG["fonte"]))
    return tamanho * sum(medida(letra) for letra in texto)


def encaixar(palavras: list, tamanho: float, limite: float, linhas: int = 2) -> tuple:
    """(tamanho da letra, [lista de palavras de cada linha]) para caber em `limite` pixels de largura e ate `linhas` linhas.
    Usa o menor numero de linhas; entre as divisoes possiveis, a mais igual. A letra so diminui se nada couber (palavra
    comprida). palavras = [(texto, aumento)]: aumento 1.12 = esta palavra ainda cresce 12%."""
    larguras = [largura_do_texto(p, tamanho) * aumento for p, aumento in palavras]
    espaco, melhor = largura_do_texto(" ", tamanho), None
    for quantas in range(1, min(linhas, len(palavras)) + 1):
        for cortes in combinations(range(1, len(palavras)), quantas - 1):
            pontas = list(zip((0, *cortes), (*cortes, len(palavras))))
            maior = max(sum(larguras[a:b]) + espaco * (b - a - 1) for a, b in pontas)
            chave = (round(maior, 2), quantas, [-c for c in cortes])  # empate: a linha de cima fica com mais palavras
            if melhor is None or chave < melhor[0]:
                melhor = (chave, pontas)
        if melhor[0][0] <= limite:
            break
    if melhor[0][0] > limite:
        tamanho = max(12, int(tamanho * limite / melhor[0][0]))
    return tamanho, melhor[1]


def _cabecalho_ass(fonte: str, borda: float, base: float) -> list:
    """Inicio do arquivo .ass: tamanho da tela e os estilos (legenda, titulo, texto na tela, gancho e final). Todos com a
    mesma margem dos lados (a da area segura); base = ate que altura a legenda desce."""
    lado, topo = margem_lateral(), int(area_segura()[1]) + 10
    dele = posicao_do_dono()
    pe = dele if dele is not None else round(ALT - base + borda + SOMBRA)
    return [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {LARG}",
        f"PlayResY: {ALT}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Legenda,{fonte},{CFG['tamanho_legenda']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,"
        f"-1,0,0,0,100,100,0,0,1,{borda},{SOMBRA},2,{lado},{lado},{pe},1",
        f"Style: Titulo,{fonte},{CFG['tamanho_titulo']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,"
        f"-1,0,0,0,100,100,0,0,1,6,2,8,{lado},{lado},{topo},1",
        f"Style: Tela,{fonte},{TAMANHO_TELA},&H00FFFFFF,&H00FFFFFF,&H00000000,&H60000000,"
        f"-1,0,0,0,100,100,0,0,1,{CONTORNO_TELA},3,8,{lado},{lado},0,1",
        f"Style: Gancho,{fonte},{CFG['tamanho_gancho']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,"
        f"-1,0,0,0,100,100,1,0,1,4,3,5,{lado},{lado},0,1",
        f"Style: FinalTopo,{fonte},56,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,"
        f"-1,0,0,0,100,100,1,0,1,5,2,5,{lado},{lado},0,1",
        f"Style: FinalCTA,{fonte},104,&H00FFFFFF,&H00FFFFFF,&H002020E0,&H002020E0,"
        f"-1,0,0,0,100,100,2,0,3,20,0,5,{lado},{lado},0,1",
        f"Style: FinalURL,{fonte},60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,"
        f"-1,0,0,0,100,100,0,0,1,5,2,5,{lado},{lado},0,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]


TAMANHO_TELA = 88  # letra do texto na tela dos primeiros segundos (diminui sozinha se nao couber)
MENOR_TELA = 44  # menor que isso nao da para ler no celular
CONTORNO_TELA = 7


def _so_letras(texto: str, maiusc: bool) -> str:
    """O texto sem emoji (a fonte nao tem) e, se for o caso, em maiusculas."""
    texto = "".join(ch for ch in str(texto) if ord(ch) < 0x2000)
    return texto.upper() if maiusc else texto


def _letra_do_texto_tela() -> int:
    """"tamanho_texto_tela" do config. Numero errado = o que vem no Studio."""
    try:
        return max(MENOR_TELA, min(200, int(CFG.get("tamanho_texto_tela", TAMANHO_TELA))))
    except (TypeError, ValueError):
        return TAMANHO_TELA


def _linhas_texto_tela(texto: str, dura: float, topo: float, fundo: float, maiusc: bool) -> list:
    """O texto curto que diz do que se trata, nos primeiros segundos, entre as alturas topo e fundo. Ja aparece inteiro no
    quadro 0 (que e a capa do Short no feed): nada de entrada suave. [] = nao coube em tamanho que de para ler."""
    palavras = [(p, 1.0) for p in esc_ass(_so_letras(texto, maiusc)).split()]
    if not palavras or dura <= 0:
        return []
    limite = LARG - 2 * margem_lateral() - 2 * CONTORNO_TELA
    for tamanho in range(_letra_do_texto_tela(), MENOR_TELA - 1, -4):
        letra, linhas = encaixar(palavras, tamanho, limite, 3)
        if letra * len(linhas) + 2 * CONTORNO_TELA <= fundo - topo:
            break
    else:
        return []
    corpo = r"\N".join(" ".join(p for p, _ in palavras[a:b]) for a, b in linhas)
    y = round(topo + CONTORNO_TELA)
    return [f"Dialogue: 3,{ass_tempo(0)},{ass_tempo(dura)},Tela,,0,0,0,,"
            f"{{\\an8\\pos({LARG // 2},{y})\\fad(0,200)\\fs{letra}}}{corpo}"]  # fmt: skip


def _linhas_gancho_e_titulo(
    gancho: str, titulo: str, fim_conteudo: float, layout: str, maiusc: bool, depois_de: float = 0.0
) -> list:
    """Texto do gancho no comeco (desligado por padrao) e o titulo fixo na tela (fora do layout camera). depois_de = o texto
    na tela dos primeiros segundos acaba ali: o titulo espera por ele."""
    L = []
    y_gancho = int(CFG.get("altura_camera", 600)) if layout == "camera" else (400 if layout == "desfocado" else 360)
    dur_gancho = min(float(CFG["duracao_gancho"]), fim_conteudo)
    if gancho and CFG.get("mostrar_texto_gancho") and not depois_de:  # desligado por padrao (era a caixa amarela)
        g = texto_multilinha(gancho.upper())
        anim = r"{\an5\pos(540,%d)\fad(250,300)}" % y_gancho
        L.append(f"Dialogue: 3,{ass_tempo(0)},{ass_tempo(dur_gancho)},Gancho,,0,0,0,,{anim}{g}")

    if CFG["mostrar_titulo"] and titulo and layout != "camera":
        t0 = max(dur_gancho if gancho and not depois_de else 0, depois_de)
        if fim_conteudo > t0:
            t = _so_letras(titulo, maiusc)
            L.append(
                f"Dialogue: 0,{ass_tempo(t0)},{ass_tempo(fim_conteudo)},Titulo,,0,0,0,,{{\\fad(200,0)}}{esc_ass(t)}"
            )
    return L


def _etiqueta_falante(nome: str, tam: int) -> str:
    """Nome pequeno de quem fala, como uma linha a mais no topo da propria legenda (na cor da pessoa).
    Assim ele fica sempre logo acima do texto, mesmo quando a legenda quebra em duas linhas. tam = letra da legenda."""
    borda = float(CFG.get("borda_legenda", 4))
    pequeno = max(30, int(tam * 0.5))
    return (
        f"{{\\fs{pequeno}\\bord{max(2.0, borda * 0.75):g}\\1a&H00&}}{esc_ass(nome)}"
        f"\\N{{\\fs{tam}\\bord{borda:g}\\1a&H30&}}"
    )


def _linhas_legenda(blocos, maiusc: bool, quem: QuemFala, mostrar_nome: bool) -> list:
    """A legenda palavra por palavra: a palavra falada fica cheia (as outras levemente apagadas), cada pessoa com a
    sua cor. Desde a 1.11.4 ela NAO cresce mais (a cor ja mostra; "legenda_palavra_maior": true traz de volta), a nao ser
    a palavra gritada (w["grito"], marcada por quem gera o Short)."""
    L = []
    por, normal = max(1, int(CFG["palavras_por_legenda"])), int(CFG["tamanho_legenda"])
    limite = LARG - 2 * margem_lateral() - 2 * (float(CFG.get("borda_legenda", 4)) + SOMBRA)
    maior = bool(CFG.get("legenda_palavra_maior"))
    for offset, palavras, dur_bloco in blocos:
        grupos = agrupar(palavras, por)
        for gi, g in enumerate(grupos):
            fim_g = g[-1]["f"]
            prox = grupos[gi + 1][0]["i"] if gi + 1 < len(grupos) else dur_bloco
            if prox - fim_g < 0.35:
                fim_g = prox
            fim_g = min(fim_g, dur_bloco)
            textos = [esc_ass(w["p"].upper() if maiusc else w["p"]) for w in g]
            pessoa = quem.pessoa(g[0])
            cor = cor_ass(pessoa["cor"])
            cresce = [MAIOR_NO_GRITO if w.get("grito") else 1.12 if maior else 1.0 for w in g]
            tam, linhas = encaixar(list(zip(textos, cresce)), normal, limite, 2 if por <= 4 else 3)
            menor = f"\\fs{tam}" if tam != normal else ""  # palavra comprida: esta legenda sai com a letra menor
            etiqueta = _etiqueta_falante(pessoa["nome"], tam) if mostrar_nome and not pessoa["padrao"] else ""
            for wi, w in enumerate(g):
                ini = w["i"]
                fim = g[wi + 1]["i"] if wi + 1 < len(g) else fim_g
                fim = min(fim, dur_bloco)
                if fim <= ini:
                    continue
                # palavra falada agora: cheia (e maior, se for gritada ou ligado no config); as outras: levemente apagadas
                x = round(100 * cresce[wi])
                abre = f"{{\\1a&H00&\\fscx{x}\\fscy{x}}}" if x > 100 else "{\\1a&H00&}"
                fecha = "{\\1a&H30&\\fscx100\\fscy100}" if x > 100 else "{\\1a&H30&}"
                partes = [(f"{abre}{tx}{fecha}" if k == wi else tx) for k, tx in enumerate(textos)]
                corpo = r"\N".join(" ".join(partes[a:b]) for a, b in linhas)  # a quebra e a mesma em todas as palavras
                L.append(
                    f"Dialogue: 1,{ass_tempo(offset + ini)},{ass_tempo(offset + fim)},Legenda,,0,0,0,,"
                    f"{{\\c{cor}\\1a&H30&{menor}}}{etiqueta}{corpo}"
                )
    return L


def _linha_do_final(chave: str, tamanho: int, folga: float) -> str:
    """Uma linha do final, com a letra menor se ela nao couber na area segura (endereco comprido, por exemplo)."""
    texto = esc_ass(str(CFG.get(chave, "")))
    if not texto:
        return ""
    letra, linhas = encaixar([(p, 1.0) for p in texto.split()], tamanho, LARG - 2 * margem_lateral() - folga)
    if letra == tamanho and len(linhas) == 1:
        return texto
    palavras = texto.split()
    return f"{{\\fs{letra}}}" + r"\N".join(" ".join(palavras[a:b]) for a, b in linhas)


def _linhas_final(t_final, total: float) -> list:
    """Final do Short: VIDEO COMPLETO NO CANAL / INSCREVA-SE / endereco do canal."""
    L = []
    if t_final is None or total <= t_final:
        return L
    l1 = _linha_do_final("final_linha_1", 56, 30)
    l2 = _linha_do_final("final_linha_2", 104, 120)  # tem a caixa em volta e entra 12% maior
    l3 = _linha_do_final("final_linha_3", 60, 30)
    if l1:
        L.append(
            f"Dialogue: 4,{ass_tempo(t_final + 0.05)},{ass_tempo(total)},FinalTopo,,0,0,0,,"
            r"{\an5\pos(540,760)\fad(300,0)}" + l1
        )
    if l2:
        L.append(
            f"Dialogue: 4,{ass_tempo(t_final + 0.25)},{ass_tempo(total)},FinalCTA,,0,0,0,,"
            r"{\an5\pos(540,905)\fad(150,0)\fscx40\fscy40\t(0,220,\fscx112\fscy112)\t(220,380,\fscx100\fscy100)}" + l2
        )
    if l3:
        L.append(
            f"Dialogue: 4,{ass_tempo(t_final + 0.55)},{ass_tempo(total)},FinalURL,,0,0,0,,"
            r"{\an5\pos(540,1050)\fad(300,0)}" + l3
        )
    return L


def montar_ass(
    blocos, gancho: str, titulo: str, total: float, t_final, quem=None, mostrar_nome=False, texto_tela=None, camera=None
):
    """Arquivo de legenda .ass do Short inteiro: estilos, texto na tela, gancho, titulo, legenda e final.
    quem = QuemFala (cor e nome de cada pessoa); sem ele, todos sao a pessoa padrao.
    texto_tela = {"texto", "dura"}: o texto dos primeiros segundos. camera = [(inicio, fim)] em que a camera esta na parte
    de cima da tela (None = o Short inteiro, se o layout for "camera"): os textos ficam longe do rosto."""
    maiusc = bool(CFG["legenda_maiuscula"])
    layout = CFG["layout"] if (CFG["layout"] != "camera" or CFG.get("camera_area")) else "desfocado"
    fim_conteudo = t_final if t_final is not None else total
    if camera is None:
        camera = [(0.0, total)] if layout == "camera" else []
    base = base_da_legenda(bool(camera))
    L = _cabecalho_ass(CFG["fonte"], float(CFG.get("borda_legenda", 4)), base)
    dura = min(float((texto_tela or {}).get("dura") or 0), fim_conteudo)
    na_tela = []
    if texto_tela and texto_tela.get("texto"):
        topo = area_segura()[1]
        if any(a < dura for a, _ in camera):  # logo abaixo da camera: nem no rosto, nem na legenda
            topo = max(topo, int(CFG.get("altura_camera", 600)) + RESPIRO)
        na_tela = _linhas_texto_tela(texto_tela["texto"], dura, topo, topo_da_legenda(base, mostrar_nome) - RESPIRO, maiusc)
    L += na_tela
    L += _linhas_gancho_e_titulo(gancho, titulo, fim_conteudo, layout, maiusc, dura if na_tela else 0.0)
    L += _linhas_legenda(blocos, maiusc, quem or QuemFala(), mostrar_nome)
    L += _linhas_final(t_final, total)
    return "\n".join(L) + "\n"
