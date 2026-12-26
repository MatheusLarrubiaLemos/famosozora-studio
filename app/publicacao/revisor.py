# REVISOR de titulo, descricao e texto da thumb (1.24.0): confere na hora, sem o Claude, o que ja deu problema no canal:
#   - titulo que so grita e nao conta nada, titulo todo em maiusculas (se o canal nao usa), titulo repetido, titulo de live sem o jogo;
#   - palavrao forte em titulo ou thumb (o YouTube corta os anuncios; na fala pode);
#   - erro de portugues conhecido na descricao (um "increvam-se" no texto padrao vai para todos os videos);
#   - texto que fala mal do proprio video.
# Cada achado: {"nivel": "para" ou "avisa", "campo": "titulo" | "descricao" | "thumb", "texto": a frase para o dono,
#   "trecho": o pedaco errado, "troca": como fica ("" = quem decide e o dono)}.
# "para" = a revisao so deixa passar se o dono disser que e assim mesmo. O revisor nunca muda um texto sozinho.
import re

from autoedit.alucinacao import simples

# os que o YouTube trata como palavrao forte (os leves, como "droga" e "merda", ficam de fora de proposito)
FORTES = {"porra", "caralho", "caralhos", "caraio", "krl", "puta", "putas", "puto", "putaria", "fdp", "pqp", "vsf", "vtnc", "tnc",
          "buceta", "boceta", "cu", "cuzao", "cuzinho", "arrombado", "arrombada", "foder", "foda", "fodas", "fodeu", "fodido",
          "fodida", "fodendo", "fodase", "viado", "cacete", "piroca", "rola", "punheta", "fuck", "fucking", "shit", "bitch"}  # fmt: skip
LEVES_NO_JOGO = {"rola", "cacete"}  # tambem sao palavras comuns ("a pedra rola"): avisa em vez de parar

# palavras de titulo que sozinhas nao contam nada
VAZIAS = set("""a o as os um uma uns de do da dos das em no na nos nas e ou que com por para pra pro pras pros se eu ele ela nos eles
elas meu minha seu sua isso isto esse essa este esta aqui ali la foi e eh era ser estar esta estou to ta tao muito muita mais menos
demais nao nunca sempre voce voces vcs gente galera pessoal olha olhem veja vejam ver vem assista assistam acreditar acredita
acreditam acreditei vai vao vou insano insana insanos insanas insanidade epico epica epicos epicas incrivel incriveis absurdo
absurda absurdos bizarro bizarra surreal loucura louco louca doideira caos caotico caotica melhor melhores pior piores momento
momentos video videos live lives stream gameplay jogando jogo jogos parte ep episodio final especial aconteceu acontece deu ruim
bom merda choque chocante chocado chocou tenso emocionante hilario engracado engracada engracados rir risada quase morri morrendo
impossivel perfeito perfeita top mundo historia serie the of""".split())  # fmt: skip

# erro -> certo (sem maiusculas). So o que e erro sempre: na duvida, quem revisa e o Claude, com a sua aprovacao.
ERROS = {
    "increvam-se": "inscrevam-se", "increva-se": "inscreva-se", "increve-se": "inscreva-se", "inscrevão-se": "inscrevam-se",
    "increvam": "inscrevam", "increva": "inscreva", "me sigão": "me sigam", "sigão": "sigam", "curtão": "curtam",
    "deixão": "deixam", "assistão": "assistam", "compartilhão": "compartilhem", "ativão": "ativem", "comentão": "comentem",
    "esqueção": "esqueçam", "vejão": "vejam", "concerteza": "com certeza", "com serteza": "com certeza", "derrepente": "de repente",
    "voçê": "você", "voçês": "vocês", "voce": "você", "voces": "vocês", "nao": "não", "entao": "então", "tambem": "também",
    "video": "vídeo", "videos": "vídeos", "episodio": "episódio", "episodios": "episódios", "proximo": "próximo",
    "ultimo": "último", "historia": "história", "opnião": "opinião", "excessão": "exceção", "previlégio": "privilégio",
    "paralizar": "paralisar", "anciosos": "ansiosos", "ancioso": "ansioso", "mim siga": "me siga", "mim sigam": "me sigam",
    "atravez": "através", "enchergar": "enxergar", "consegui-mos": "conseguimos", "enquando": "enquanto", "apartir": "a partir",
    "afim de ver": "a fim de ver", "exelente": "excelente", "surpreza": "surpresa", "dessepção": "decepção",
}  # fmt: skip
_ERRADAS = re.compile(r"(?<![\w#@/.-])(" + "|".join(re.escape(e) for e in sorted(ERROS, key=len, reverse=True))
                      + r")(?![\w/@-]|\.\w)", re.I)  # fmt: skip
_DOBRADA = re.compile(r"\b(de|da|do|que|e|o|a|os|as|em|no|na|para|com|um|uma|se|não)[ \t]+\1\b", re.I)
_LINK = re.compile(r"https?://\S+|www\.\S+|\S+@\S+|[#@][\w-]+", re.I)
_FALA_MAL = [re.compile(p) for p in (
    r"\b(?:isso|isto|assistir|ver|video|live|episodio)(?: \w+){0,2} (?:deve ser|e|foi|ficou|vai ser|esta|ta) (?:uma? )?"
        r"(?:tortura|porcaria|lixo|merda|horrivel|horroroso|pessimo|chatice)\b",
    r"\b(?:video|live|episodio|edicao|audio|som|qualidade)(?: \w+){0,2} (?:ruim|ruins|horrivel|pessim[oa]|chat[oa]|lixo)\b",
    r"\b(?:desculp\w+|perdao|foi mal|ignorem?)(?: \w+){0,4} (?:audio|som|qualidade|video|edicao|live|lag|microfone)\b",
    r"\bnao (?:assista|assistam|vale a pena|ficou bom|presta)\b", r"\b(?:se|quem) (?:aguentar|conseguir) assistir\b",
)]  # fmt: skip
IGUAL = 0.8  # titulos com 80% das palavras em comum sao o mesmo titulo para quem le a lista


def _achado(nivel: str, campo: str, texto: str, trecho: str = "", troca: str = "") -> dict:
    return {"nivel": nivel, "campo": campo, "texto": texto, "trecho": trecho, "troca": troca}


# ------------------------------------------------------------------ palavrao
def palavroes(texto) -> list:
    """Os palavroes fortes do texto, do jeito que foram escritos ("p0rra" e "PORRA!!" tambem)."""
    trocas = str.maketrans("0134@$", "oieaas")
    out = []
    for palavra in re.findall(r"[^\s|/:,;()\[\]]+", str(texto or "")):
        for forma in (simples(palavra), simples(palavra.translate(trocas))):
            if forma.replace(" ", "") in FORTES or any(p in FORTES for p in forma.split()):
                out.append(palavra.strip(".,!?\"'“”"))
                break
    return out


# ------------------------------------------------------------------ titulo
def miolo(titulo) -> list:
    """As palavras do titulo que contam alguma coisa (sem o "#4" e sem as que servem para qualquer video)."""
    return [
        p for p in simples(re.sub(r"#\s*\d+", " ", str(titulo or ""))).split() if p not in VAZIAS and not p.isdigit()
    ]


def grito_vazio(titulo, jogo: str = "") -> bool:
    """O titulo so faz barulho? Tirando o jogo e as palavras que servem para qualquer video, sobra menos de 2."""
    do_jogo = set(simples(jogo).split())
    return len([p for p in miolo(titulo) if p not in do_jogo]) < 2


def tudo_maiusculo(titulo: str) -> bool:
    letras = [c for c in titulo if c.isalpha()]
    return len(letras) >= 12 and sum(c.isupper() for c in letras) > 0.7 * len(letras)


def _base(titulo) -> set:
    return set(simples(re.sub(r"[#\d]+", " ", str(titulo or ""))).split())


def titulo_repetido(titulo, outros, serie: str = "") -> str:
    """O titulo (de 'outros') que diz a mesma coisa que este, ou "". O numero e o nome da serie nao contam."""
    da_serie = set(simples(serie).split()) | {"ep", "episodio", "parte"}
    este = _base(titulo) - da_serie
    for outro in outros:
        dele = _base(outro) - da_serie
        if (este or dele) and len(este & dele) >= IGUAL * len(este | dele):
            return str(outro)
        if not este and not dele and _base(titulo) == _base(outro):
            return str(outro)
    return ""


def do_titulo(titulo, outros=(), jogo: str = "", serie: str = "", live: bool = False, maiusculas=False) -> list:
    """maiusculas = o canal escreve o titulo todo em maiusculas (jeito_do_canal.em_maiusculas): ai nao e defeito."""
    titulo, out = str(titulo or "").strip(), []
    if not titulo:
        return out
    fortes = palavroes(titulo)
    if fortes:
        certeza = any(simples(p).replace(" ", "") not in LEVES_NO_JOGO for p in fortes)
        out.append(_achado("para" if certeza else "avisa", "titulo", f"Palavrão no título ({', '.join(fortes)}): o YouTube corta "
                           "os anúncios do vídeo. Na fala, pode.", fortes[0]))  # fmt: skip
    igual = titulo_repetido(titulo, outros, serie)
    if igual:
        out.append(_achado("para", "titulo", f"Título igual ao de outro vídeo seu (“{igual[:70]}”). Quem vê a lista acha que é o "
                           "mesmo.", igual))  # fmt: skip
    if grito_vazio(titulo, jogo or serie):
        out.append(_achado("avisa", "titulo", "O título não conta o que acontece. Diga um fato do vídeo: o que deu certo, o que deu "
                           "errado, quem apareceu."))  # fmt: skip
    if not maiusculas and tudo_maiusculo(titulo):
        out.append(
            _achado(
                "avisa",
                "titulo",
                "O título está quase todo em maiúsculas. Deixe em maiúsculas só a palavra mais forte.",
            )
        )
    if live and jogo and not set(simples(jogo).split()) & _base(titulo):
        out.append(_achado("avisa", "titulo", f"O título da live não fala o jogo ({jogo}): a busca não acha."))
    return out


# ------------------------------------------------------------------ descricao
def erros_de_portugues(texto) -> list:
    """[(inicio, fim, como fica)] dos erros que o Studio conhece. Link, @perfil e #hashtag ficam como estao."""
    texto = str(texto or "")
    fora = [m.span() for m in _LINK.finditer(texto)]
    out = []
    for m in [*_ERRADAS.finditer(texto), *_DOBRADA.finditer(texto)]:
        if any(a < m.end() and m.start() < b for a, b in fora):
            continue
        errado = m.group(0)
        certo = ERROS.get(errado.lower()) or m.group(1)
        if errado.isupper() and len(errado) > 1:
            certo = certo.upper()
        elif errado[0].isupper():
            certo = certo[0].upper() + certo[1:]
        out.append((m.start(), m.end(), certo))
    return sorted(out)


def corrigir(texto) -> str:
    """O texto sem os erros que o Studio conhece (o resto fica igual, letra por letra)."""
    texto = str(texto or "")
    for a, b, certo in reversed(erros_de_portugues(texto)):
        texto = texto[:a] + certo + texto[b:]
    return texto


def fala_mal(texto) -> str:
    """A linha em que o texto fala mal do proprio video, ou ""."""
    for linha in str(texto or "").splitlines():
        limpa = simples(linha)
        if any(p.search(limpa) for p in _FALA_MAL):
            return linha.strip()
    return ""


def da_descricao(texto) -> list:
    texto = str(texto or "")
    out = [_achado("avisa", "descricao", f"Português: “{texto[a:b]}” → “{certo}”.", texto[a:b], certo)
           for a, b, certo in erros_de_portugues(texto)]  # fmt: skip
    linha = fala_mal(texto)
    if linha:
        out.append(
            _achado(
                "avisa",
                "descricao",
                f"A descrição fala mal do próprio vídeo (“{linha[:80]}”): quem ia clicar desiste.",
                linha,
            )
        )
    return out


def da_thumb(texto) -> list:
    fortes = palavroes(texto)
    out = (
        [
            _achado(
                "para",
                "thumb",
                f"Palavrão na thumb ({', '.join(fortes)}): o YouTube corta os anúncios do vídeo.",
                fortes[0],
            )
        ]
        if fortes
        else []
    )
    if len(str(texto or "").split()) > 4:
        out.append(
            _achado("avisa", "thumb", "Texto comprido na thumb: até 4 palavras, senão não dá para ler no celular.")
        )
    return out


# ------------------------------------------------------------------ um video da revisao
def titulos_do_canal(menos=()) -> list:
    """Os titulos que ja estao no canal ou na fila, do mais novo para o mais velho (menos = codigos e ids que nao contam)."""
    from canal import videos
    from publicacao import fila
    from publicacao.relacionado import codigo_do_video

    menos, itens = set(menos), fila.itens()
    da_fila = [i for i in itens if i.get("id") not in menos and i.get("status") != "erro"]
    codigos = {codigo_do_video(i.get("link")) for i in itens} - {""}
    no_canal = [v["titulo"] for v in videos.guardados()["videos"] if v["codigo"] not in menos | codigos]
    return [str(i.get("titulo") or "") for i in reversed(da_fila)] + no_canal


def do_item(item: dict, outros=()) -> list:
    """Tudo o que ha para acertar num video da revisao (titulo e descricao)."""
    from publicacao import jeito_do_canal

    serie = str((item.get("serie") or {}).get("nome") or "")
    # so le os titulos do canal quando o titulo grita (a revisao confere a cada letra digitada)
    maiusculas = tudo_maiusculo(str(item.get("titulo") or "")) and jeito_do_canal.em_maiusculas()
    return do_titulo(item.get("titulo"), outros, serie=serie, maiusculas=maiusculas) + da_descricao(item.get("descricao"))
