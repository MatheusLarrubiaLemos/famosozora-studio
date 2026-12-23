# KIT DE TRANSICOES E IDENTIDADE dos melhores momentos de serie (1.20.0, Fase 6).
# Uma familia so, curta e com proposito (manual B6): corte seco, L-cut (o som do momento anterior continua 0,3 s por
# cima do proximo), cartela na troca de episodio ("EP 3 · titulo" sobre o proprio video desfocado), whip (deslize
# rapido, so na troca de episodio) e flash (3 a 4 quadros brancos, so no climax).
# A identidade do canal (fonte, cores, tamanhos) fica num arquivo so: padrao/identidade_melhores.json. Todas as
# series usam ele; o perfil da serie so pode trocar a cor de destaque.
# Aqui so se MONTAM os textos (.ass) e os filtros do ffmpeg; quem roda e o videos_longos/render_melhores.py.
import copy
import json
import re

from nucleo.comum import PASTA_PADRAO, carregar_config
from nucleo.video import misturar

ARQUIVO = "identidade_melhores.json"
TIPOS = ("seco", "lcut", "cartela", "whip", "flash")
PADRAO = {
    "versao": 1,
    "fonte": "",
    "cor_texto": "#FFFFFF",
    "cor_contorno": "#000000",
    "cor_destaque": "#FFC400",
    "troca_episodio": "cartela",
    "entre_momentos": "lcut",
    "cartela": {"duracao": 1.2, "desfoque": 18, "escurecer": -0.18, "zoom": 0.04, "tamanho_texto": 0.08},
    "selo": {"tamanho": 0.032, "opacidade": 0.65, "margem": 0.03},
    "juncao": 1.5,
    "lcut": 0.3,
    "whip": 0.25,
    "flash": 0.12,
    "som_transicao_db": -20,
    "som_antes_do_corte": 0.05,
}


def identidade(perfil: dict | None = None, cfg: dict | None = None) -> dict:
    """A identidade do canal (padrao + o arquivo), com a cor de destaque do perfil da serie e a fonte das legendas
    dos Shorts quando o arquivo nao diz outra."""
    out = copy.deepcopy(PADRAO)
    try:
        dados = json.loads((PASTA_PADRAO / ARQUIVO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dados = {}
    for k, v in (dados if isinstance(dados, dict) else {}).items():
        if isinstance(out.get(k), dict) and isinstance(v, dict):
            out[k].update(v)
        elif k in out:
            out[k] = v
    cfg = cfg if cfg is not None else carregar_config()
    out["fonte"] = str(out.get("fonte") or cfg.get("fonte") or "Arial Black")
    cor = str((perfil or {}).get("cor_destaque") or "").strip()
    if _cor_valida(cor):
        out["cor_destaque"] = cor
    for chave in ("troca_episodio", "entre_momentos"):
        if out[chave] not in TIPOS:
            out[chave] = PADRAO[chave]
    try:
        out["cartela"]["duracao"] = min(1.5, max(1.0, float(cfg.get("mm_cartela_duracao", out["cartela"]["duracao"]))))
        out["lcut"] = min(0.5, max(0.0, float(cfg.get("mm_jl_cut", out["lcut"]))))
    except (TypeError, ValueError):
        pass
    return out


def _cor_valida(cor: str) -> bool:
    return len(cor) == 7 and cor.startswith("#") and all(c in "0123456789abcdefABCDEF" for c in cor[1:])


def cor_ass(cor: str, opacidade: float = 1.0) -> str:
    """'#RRGGBB' -> '&HAABBGGRR' do .ass (AA = transparencia: 00 opaco, FF invisivel)."""
    cor = cor if _cor_valida(cor) else "#FFFFFF"
    alfa = int(round((1 - max(0.0, min(1.0, opacidade))) * 255))
    return f"&H{alfa:02X}{cor[5:7]}{cor[3:5]}{cor[1:3]}".upper()


def esc_ass(texto: str) -> str:
    """O texto como ele e, sem comando do .ass: "\\N" quebrava a linha no meio do cartao e chaves mudam o estilo."""
    return str(texto or "").replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def _cabecalho(largura: int, altura: int, estilos: list) -> list:
    return ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {largura}", f"PlayResY: {altura}", "WrapStyle: 0",
            "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
            "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding", *estilos, "", "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]  # fmt: skip


def _t(seg: float) -> str:
    seg = max(0.0, seg)
    return f"{int(seg // 3600)}:{int(seg % 3600 // 60):02d}:{seg % 60:05.2f}"


def ass_cartela(texto: str, duracao: float, largura: int, altura: int, ident: dict) -> str:
    """A cartela "EP 3 · titulo": numero na cor de destaque, titulo em branco, entrando e saindo com fade."""
    tam = max(24, int(altura * float(ident["cartela"]["tamanho_texto"])))
    borda = max(2, tam // 14)
    estilo = (f"Style: Cartela,{ident['fonte']},{tam},{cor_ass(ident['cor_texto'])},{cor_ass(ident['cor_texto'])},"
              f"{cor_ass(ident['cor_contorno'])},&H80000000,-1,0,0,0,100,100,1,0,1,{borda},2,5,60,60,0,1")  # fmt: skip
    ep, _, resto = str(texto).partition("·")
    cor = "{\\1c&H" + cor_ass(ident["cor_destaque"])[4:] + "&}"
    linha = f"{cor}{esc_ass(ep.strip())}" + (f"{{\\1c&H{cor_ass(ident['cor_texto'])[4:]}&}} · {esc_ass(resto.strip())}"
                                            if resto.strip() else "")  # fmt: skip
    fade = int(min(250, duracao * 1000 / 4))
    L = _cabecalho(largura, altura, [estilo]) + [
        f"Dialogue: 0,{_t(0)},{_t(duracao)},Cartela,,0,0,0,,{{\\fad({fade},{fade})}}{linha}"]
    return "\n".join(L) + "\n"


def lado_do_selo(camera_area) -> str:
    """O selo vai no canto de cima LONGE da camera: camera na esquerda em cima -> selo na direita."""
    try:
        x, y, w, h = (float(v) for v in camera_area)
    except (TypeError, ValueError):
        return "esquerda"
    return "direita" if x + w / 2 < 0.5 and y + h / 2 < 0.5 else "esquerda"


def ass_selo(ep, duracao: float, largura: int, altura: int, ident: dict, lado: str = "esquerda") -> str:
    """O selo pequeno e semitransparente no canto de cima durante o bloco: "EP 3" (ep = o numero) ou o texto dado
    ("Hytale · março", na retrospectiva)."""
    return ass_selos([(0, duracao + 1, ep, lado)], largura, altura, ident)


def ass_selos(trechos: list, largura: int, altura: int, ident: dict) -> str:
    """Selos em sequencia: [(inicio, fim, numero ou texto, lado)]. Dois, na emenda entre momentos de lives diferentes.
    Texto vazio = sem selo naquele pedaco."""
    s, lado = ident["selo"], trechos[0][3]
    tam = max(14, int(altura * float(s["tamanho"])))
    margem = int(min(largura, altura) * float(s["margem"]))
    alinha = 9 if lado == "direita" else 7
    op = float(s["opacidade"])
    estilo = (f"Style: Selo,{ident['fonte']},{tam},{cor_ass(ident['cor_texto'], op)},{cor_ass(ident['cor_texto'], op)},"
              f"{cor_ass(ident['cor_contorno'], op * 0.8)},&HFF000000,-1,0,0,0,100,100,1,0,1,{max(1, tam // 12)},0,"
              f"{alinha},{margem},{margem},{margem},1")  # fmt: skip
    L = _cabecalho(largura, altura, [estilo])
    for a, b, quem, onde in trechos:
        canto = "" if onde == lado else "{\\an9}" if onde == "direita" else "{\\an7}"
        texto = f"EP {quem}" if isinstance(quem, int) else esc_ass(quem)
        if texto:
            L.append(f"Dialogue: 0,{_t(a)},{_t(b)},Selo,,0,0,0,,{canto}{texto}")
    return "\n".join(L) + "\n"


def segundos_da_cartela(texto: str, base: float) -> float:
    """O tempo da cartela, com folga para ler: 0,28 s por palavra (ate 3 s). "EP 3 · O castelo" fica no tempo normal; o titulo
    comprido do Top 10 passava em 1,2 s e ninguem lia."""
    palavras = len(re.findall(r"\w+", str(texto or "")))
    return round(max(base, min(3.0, 0.28 * palavras)), 2)


def filtro_cartela(largura: int, altura: int, quadros: int, fps, ident: dict, legenda: str, parado: bool = False) -> str:
    """O quadro parado (entrada [0:v]) desfocado a 1/4 do tamanho, um pouco escuro, com zoom leve e a legenda.
    parado = a entrada e o proprio video: vale so o 1o quadro dela, repetido (sem passar por um arquivo de imagem)."""
    c = ident["cartela"]
    zoom, raio = float(c["zoom"]), int(c["desfoque"])
    # a cor tem a metade do tamanho da imagem: metade do raio, e nunca mais do que cabe (video pequeno dava erro)
    desfoque = (f"boxblur=luma_radius='min({raio},min(w,h)/2)':luma_power=2:"
                f"chroma_radius='min({raio / 2:g},min(cw,ch)/2)':chroma_power=2")  # fmt: skip
    # o desfoque e ampliado para o DOBRO da tela antes do zoompan: ele anda de pixel em pixel, e no dobro do tamanho a
    # aproximacao lenta nao treme (medido em testes/medir_zoom.py)
    um, repete = ("trim=end_frame=1,", f"loop=loop={quadros + 1}:size=1:start=0,setpts=N/({fps})/TB,") if parado else ("", "")
    return (f"[0:v]{um}scale={max(2, largura // 4)}:{max(2, altura // 4)},{desfoque},"
            f"scale={largura * 2}:{altura * 2}:flags=bicubic,eq=brightness={float(c['escurecer']):.3f},{repete}"
            f"zoompan=z='1+{zoom:.4f}*on/{max(1, quadros)}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:"
            f"s={largura}x{altura}:fps={fps},subtitles={legenda},format=yuv420p[v]")  # fmt: skip


def filtro_juncao(tipo: str, j_a: float, ident: dict, meio: float | None = None, lcut: float | None = None) -> tuple:
    """(filtro de video, filtro de audio) da emenda entre os pedacos [a] (fim do momento A) e [b] (comeco do B).
    As entradas ja chegam do mesmo tamanho: [va][aa] e [vb][ab]. A duracao total fica a mesma do corte seco.
    No lcut o som [a] nao acaba sozinho: quem chama corta no tamanho da emenda (render_melhores._audio_final).
    meio / lcut = metade da transicao e quanto o som de A passa por cima, quando esta emenda tem menos espaco que o da
    identidade (a proxima palavra ja vem: render_melhores.planejar)."""
    if tipo in ("whip", "flash"):
        d = float(ident["whip"] if tipo == "whip" else ident["flash"]) if meio is None else 2 * meio
        trans = "slideleft" if tipo == "whip" else "fadewhite"
        off = max(0.0, j_a - d / 2)
        video = f"[va][vb]xfade=transition={trans}:duration={d:.3f}:offset={off:.3f}[v]"
        audio = f"[aa][ab]acrossfade=d={d:.3f}:c1=tri:c2=tri[a]"
        return video, audio
    video = "[va][vb]concat=n=2:v=1:a=0[v]"
    L = float(ident["lcut"]) if lcut is None else lcut
    if tipo == "lcut" and L > 0:
        # o som de A continua L segundos por cima do comeco de B (e some); o de B entra logo depois
        audio = (f"[aa]afade=t=out:st={j_a:.3f}:d={L:.3f}[aa2];"
                 f"[ab]afade=t=in:st=0:d={min(0.12, L):.3f},adelay={round(j_a * 48000)}S:all=1[ab2];"
                 f"{misturar(['[aa2]', '[ab2]'])}[a]")  # fmt: skip
        return video, audio
    # corte seco: 15 ms de cada lado, para nao dar estalo
    return video, (f"[aa]afade=t=out:st={max(0.0, j_a - 0.015):.3f}:d=0.015[aa2];[ab]afade=t=in:st=0:d=0.015[ab2];"
                   "[aa2][ab2]concat=n=2:v=0:a=1[a]")  # fmt: skip
