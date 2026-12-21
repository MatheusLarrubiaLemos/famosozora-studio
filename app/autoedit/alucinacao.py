# FILTRO DE ALUCINACAO DO WHISPER (1.20.0, Fase 1E): em trecho de musica ou silencio o Whisper as vezes "escuta"
# frases que ninguem falou ("Obrigado por assistir", "Legendas pela comunidade Amara.org"...). Nos melhores
# momentos isso engana: parece fala (o trecho ganha nota) e parece fim de episodio. Aqui o Studio marca esses
# segmentos como "alucinacao" (viram zona proibida na Fase 2). Um segmento e alucinacao quando:
#   - o texto dele e SO uma frase tipica dessas (ou o mesmo texto repetido varias vezes seguidas) E
#   - o Whisper mesmo duvida (no_speech_prob alto ou avg_logprob baixo; so nas transcricoes da 1.20.0 em diante)
#     OU ele esta sozinho (sem outra fala perto) OU o mesmo texto se repete seguido.
import re
import unicodedata

FRASES = (
    "obrigado por assistir", "obrigada por assistir", "obrigado pela atencao", "obrigado", "obrigada",
    "legendas pela comunidade amara org", "legenda pela comunidade amara org", "legendas por",
    "transcricao e legendas", "inscreva se", "inscrevase", "tchau tchau",
    "thanks for watching", "thank you for watching", "thank you", "subtitles by the amara org community",
    "please subscribe",
)  # fmt: skip
FRACAS = ("obrigado", "obrigada", "thank you", "tchau tchau")  # comuns de verdade: sozinhas nao bastam
SEM_FALA_ALTO = 0.5  # no_speech_prob acima disso = o Whisper acha que nao tem voz
CONFIANCA_BAIXA = -1.0  # avg_logprob abaixo disso = o Whisper nao tem certeza do que ouviu
SOZINHO = 2.0  # segundos sem nenhuma outra fala antes e depois
REPETIDO = 3  # o mesmo texto seguido tantas vezes


def simples(texto: str) -> str:
    """Minusculas, sem acento nem pontuacao ("Obrigado por assistir!" -> "obrigado por assistir")."""
    t = unicodedata.normalize("NFD", str(texto or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", t)).strip()


def e_frase_tipica(texto: str) -> bool:
    t = simples(texto)
    if not t:
        return False
    for f in FRASES:
        if t == f or (t.startswith(f) and len(t) <= len(f) + 12) or re.fullmatch(f"(?:{re.escape(f)} ?)+", t):
            return True
    return False


def marcar(segmentos: list) -> list:
    """[{inicio, fim, texto, motivo}] dos segmentos que sao alucinacao (segmentos = os do transcricao.json)."""
    segs = sorted((s for s in segmentos or [] if isinstance(s, dict)), key=lambda s: float(s.get("inicio", 0)))
    textos = [simples(s.get("texto")) for s in segs]
    out = []
    for k, s in enumerate(segs):
        a, b = float(s.get("inicio", 0)), float(s.get("fim", 0))
        repetido = _repeticoes(textos, k) >= REPETIDO
        if not (e_frase_tipica(s.get("texto")) or (repetido and textos[k])):
            continue
        motivos = []
        if float(s.get("nsp", 0) or 0) >= SEM_FALA_ALTO:
            motivos.append("o Whisper não ouviu voz")
        if s.get("lp") is not None and float(s["lp"]) <= CONFIANCA_BAIXA:
            motivos.append("o Whisper não tinha certeza")
        antes = float(segs[k - 1].get("fim", 0)) if k > 0 else None
        depois = float(segs[k + 1].get("inicio", 0)) if k + 1 < len(segs) else None
        if (antes is None or a - antes >= SOZINHO) and (depois is None or depois - b >= SOZINHO):
            motivos.append("frase sozinha")
        if repetido:
            motivos.append("repetida")
        if textos[k] in FRACAS and motivos == ["frase sozinha"]:
            continue  # "obrigado" sozinho e normal (agradecer o chat): so com o Whisper duvidando ou repetido
        if motivos and (e_frase_tipica(s.get("texto")) or len(motivos) >= 2):
            out.append({"inicio": round(a, 3), "fim": round(b, 3), "texto": str(s.get("texto") or "").strip(),
                        "motivo": ", ".join(motivos)})  # fmt: skip
    return out


def _repeticoes(textos: list, k: int) -> int:
    """Quantas vezes o texto k aparece seguido (contando ele)."""
    n, j = 1, k - 1
    while j >= 0 and textos[j] == textos[k]:
        n, j = n + 1, j - 1
    j = k + 1
    while j < len(textos) and textos[j] == textos[k]:
        n, j = n + 1, j + 1
    return n
