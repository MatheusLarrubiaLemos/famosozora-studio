# Passo 4 da escolha dos Shorts: os TEXTOS, so dos trechos aprovados (nota e juiz). O corte ja esta com o comeco e o fim
# certos; aqui o Claude recebe a fala com o tempo de poucas em poucas palavras e escreve titulo, descricao, legenda
# corrigida, texto da tela, gancho, sons e efeitos. O codigo confere: o gancho nunca chega na virada, o texto da tela nao
# entrega o final, som nao cai em cima de fala, efeito so com dois sinais de acordo (nucleo/efeitos_video.aprovar) e
# hashtag generica sai. O que veio errado depois da 2a tentativa e tirado (campo opcional), sem perder o Short.
# "foco" e "area" (onde esta a acao na tela) vem de quem olhou a tela, nao se pede de novo.
import re
from bisect import bisect_right
from pathlib import Path

from aprendizado import aplicar
from nucleo import efeitos_video
from nucleo.comum import com_ingles, ler_tempo
from shorts import cortes as ct
from shorts.avaliar import o_que_se_ve
from shorts.conversa import exigente_uma_vez
from shorts.material import Material, hora
from shorts.pedido_cortes import GANCHO, texto_sons

POR_PEDIDO = 4  # cortes por pedido (a legenda inteira volta na resposta)
TEXTO_TELA = (3, 7)  # palavras
PERTO_DA_VIRADA = 0.2  # o gancho acaba pelo menos isso antes da virada
HASHTAGS = (2, 4)
GENERICAS = {"shorts", "short", "gaming", "games", "game", "gamer", "gameplay", "viral", "viralizou", "fyp", "foryou",
             "parati", "humor", "engracado", "youtubeshorts", "youtube", "live", "stream", "streamer"}  # fmt: skip


def _simples(texto) -> str:
    from autoedit.alucinacao import simples

    return simples(texto)


# ------------------------------------------------------------------ o pedido
def _texto_dos_efeitos(cat: dict) -> str:
    nomes = {"silencio_explosao": "silêncio que estoura", "comemoracao": "comemoração"}
    linhas = []
    for tipo, e in cat["efeitos"].items():
        if e.get("ligado", True):
            combina = ", ".join(nomes.get(x, x) for x in e.get("combina") or [])
            linhas.append(f'  "{tipo}": {e.get("nome", tipo)}' + (f"; combina com {combina}" if combina else "")
                          + (f"; não use se {e['nao_usar']}" if e.get("nao_usar") else ""))  # fmt: skip
    return "\n".join(linhas)


def bloco(c: dict, mat: Material) -> str:
    tela = o_que_se_ve(c.get("olhar"))
    return (
        f"===== {c['id']} =====\nCorte: {hora(c['inicio'])} a {hora(c['fim'])}. A virada é em {hora(c['virada'])}.\n"
        + f"Quem leu a live inteira resumiu: {c['titulo']}. {c['por_que']}".rstrip(". ")
        + (f". O que tem de bom: {c['motivo']}\n" if c.get("motivo") else "\n")
        + (f"NA TELA: {tela}\n" if tela else "")
        + aplicar.linha_do_bloco(c)
        + "FALA:\n"
        + (mat.trecho(c["inicio"], c["fim"], por_linha=4) or "(sem fala)")
    )


def pedido_dos_textos(nome: str, aprovados: list, mat: Material, categorias: list, diretrizes: str) -> str:
    cfg, cat = mat.cfg, efeitos_video.catalogo()
    ingles = com_ingles(cfg)
    try:
        maximo_sons = max(0, int(cfg.get("maximo_efeitos", 3)))
    except (TypeError, ValueError):
        maximo_sons = 3
    hashtag = f' (ex.: #{re.sub(r"[^A-Za-z0-9]", "", mat.jogo)})' if mat.jogo else ""
    return (
        f'Você vai escrever os textos de {len(aprovados)} Short(s) da live "{nome}" do canal FamosoZora'
        + (f' (jogo: "{mat.jogo}")' if mat.jogo else "")
        + ". Os trechos já foram escolhidos e o começo e o fim já estão certos: não mude os tempos.\n"
        "Quem vai ver nunca viu o canal e decide em 2 segundos se fica.\n"
        'Quem escreve é o dono do canal, que é quem está jogando ("eu"). A fala não diz quem falou cada frase: para saber '
        "quem fez o quê, siga o resumo de quem leu a live inteira; na dúvida, escreva sem dizer quem.\n\n"
        "PARA CADA UM\n"
        '- "titulo" e "youtube_titulo" (até 100 caracteres): honesto e chamativo, só sobre o que acontece no corte, com as '
        "palavras de quem conta para um amigo. Não prometa o que não acontece. NÃO coloque o nome do vídeo, da live, do "
        "episódio nem do canal. Palavrão forte não entra no título nem no texto da tela (na legenda, fica).\n"
        '- "texto_tela": de 3 a 7 palavras que aparecem nos primeiros 2 a 3 segundos. Dá o contexto ou cria a expectativa '
        'e NÃO conta o que acontece. Ex.: "ele só tinha uma bala".\n'
        '- "youtube_descricao": 1 ou 2 frases próprias deste corte (não repita o título) + "▶ Vídeo completo: {link}" + 2 '
        f"a 4 hashtags do jogo ou do assunto{hashtag}. Nada de hashtag genérica (#shorts, #gaming, #viral, #humor).\n"
        '- "tags": de 3 a 8 palavras de busca.\n'
        + (
            '- "youtube_titulo_en" e "youtube_descricao_en": os dois em inglês.\n'
            if ingles
            else "- Tudo em português.\n"
        )
        + '- "legenda": tudo o que é falado no corte, do começo ao fim, com as palavras que o programa errou corrigidas e '
        "FIEL à fala (gíria e palavrão ficam). Sem hora e sem as marcas [RISADA 3s]. Palavra que você não tem certeza vai "
        "entre dois colchetes: [[assim]].\n"
        f'- "clima": um de {" | ".join(ct.CLIMAS)} (escolhe a música de fundo).\n'
        '- "motivo": 1 frase, por que o trecho prende.\n'
        f'- "abertura": o GANCHO, ou null. {GANCHO}\n'
        '- "enquadramento": "reacao" = câmera dele em cima e o jogo embaixo (a graça está na reação ou na fala); "jogo" = o '
        'jogo na tela cheia, com corte para o rosto na hora da reação (a graça está no que se vê); "" = tanto faz.\n'
        + texto_sons(categorias, maximo_sons)
        + '- "efeitos_video": de 0 a 2, só no segundo exato da virada ou da reação, e só se deixar mais engraçado. '
        'Formato: {"tipo": "susto", "tempo": "00:12:41.2", "motivo": "...", "prova": "palavras ditas nesse segundo"}. '
        "O Studio só aplica se dois sinais concordarem (a fala, o som, a tela, a marca do dono). Tipos:\n"
        + _texto_dos_efeitos(cat)
        + '\n- "correcoes" (fora da lista, uma vez só): palavras que o programa sempre erra nesta live.\n\n'
        "=== DIRETRIZES DO CANAL (no que discordar das regras acima, valem as de cima) ===\n"
        + diretrizes.strip()
        + "\n\n=== FORMATO DA RESPOSTA ===\nResponda SÓ com um JSON válido, com um item para CADA trecho:\n"
        '{"correcoes": {"palavra errada": "certa"}, "textos": [{"id": "C01", "titulo": "...", "youtube_titulo": "...", '
        '"youtube_descricao": "...", "tags": ["..."], '
        + ('"youtube_titulo_en": "...", "youtube_descricao_en": "...", ' if ingles else "")
        + '"legenda": "...", "clima": "engracado", "motivo": "...", "texto_tela": "...", "abertura": null, '
        '"enquadramento": "", "sons": [], "efeitos_video": []}]}\n\n=== TRECHOS ===\n'
        + "\n\n".join(bloco(c, mat) for c in aprovados)
    )


# ------------------------------------------------------------------ conferir
def antes_do_final(c: dict) -> float:
    """O segundo em que a graca comeca a ser contada."""
    prova = c.get("prova_em")
    return min(c["virada"], prova) if prova is not None else c["virada"]


def gancho_valido(ab, c: dict) -> dict | None:
    """O gancho certo ({"inicio", "fim"} em segundos) ou None: dentro do corte, de 1 a 2,5 s, e acaba antes da virada e da
    frase dela (que pode ser dita um pouco antes do segundo marcado)."""
    try:
        a, b = ler_tempo(ab["inicio"]), ler_tempo(ab["fim"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (c["inicio"] - 0.5 <= a and 1.0 <= b - a <= 2.6 and b <= antes_do_final(c) - PERTO_DA_VIRADA):
        return None
    return {"inicio": a, "fim": min(b, a + 2.5)}


def entrega_o_final(texto: str, prova: str) -> bool:
    """O texto da tela repete a frase da virada? (mais da metade das palavras dele, tirando as pequenas)"""
    ditas = {p for p in _simples(prova).split() if len(p) > 3}
    dele = [p for p in _simples(texto).split() if len(p) > 3]
    return len(dele) > 1 and sum(p in ditas for p in dele) > len(dele) / 2


def texto_de_tela(texto, c: dict) -> str:
    texto = str(texto or "").strip().strip('"')
    certo = TEXTO_TELA[0] <= len(texto.split()) <= TEXTO_TELA[1] and len(texto) <= 60
    return texto if certo and not entrega_o_final(texto, c.get("prova") or "") else ""


def validar_textos(aprovados: list):
    por_id = {c["id"]: c for c in aprovados}

    def essencial(dados) -> list:
        if not isinstance(dados, dict) or not isinstance(dados.get("textos"), list):
            return ['a resposta precisa ser um objeto { ... } com a lista "textos"']
        vieram = {str(t.get("id")): t for t in dados["textos"] if isinstance(t, dict)}
        erros = [f"{x}: faltaram os textos" for x in por_id if x not in vieram]
        for x, t in vieram.items():
            if x in por_id and not str(t.get("youtube_titulo") or t.get("titulo") or "").strip():
                erros.append(f"{x}: faltou o título")
        if dados.get("correcoes") is not None and not isinstance(dados["correcoes"], dict):
            erros.append('"correcoes" precisa ser um objeto {"errada": "certa"}')
        return erros

    def detalhes(dados) -> list:
        erros = []
        for t in dados["textos"]:
            c = por_id.get(str(t.get("id"))) if isinstance(t, dict) else None
            if not c:
                continue
            x = c["id"]
            if len(str(t.get("youtube_titulo") or t.get("titulo"))) > 100:
                erros.append(f"{x}: o youtube_titulo passa de 100 caracteres")
            if not texto_de_tela(t.get("texto_tela"), c):
                erros.append(f'{x}: "texto_tela" precisa ter de 3 a 7 palavras e não pode repetir a frase da virada')
            if t.get("abertura") and not gancho_valido(t["abertura"], c):
                erros.append(f'{x}: a "abertura" precisa ter de 1 a 2,5 s, ficar dentro do corte e acabar antes da virada '
                             f"({hora(antes_do_final(c))}); se não houver um pedaço assim, use null")  # fmt: skip
            if not str(t.get("legenda") or "").strip():
                erros.append(f'{x}: faltou a "legenda"')
            if "{link}" not in str(t.get("youtube_descricao") or ""):
                erros.append(f'{x}: a "youtube_descricao" precisa ter {{link}} onde vai o link do vídeo completo')
        return erros

    return exigente_uma_vez(essencial, detalhes)


# ------------------------------------------------------------------ montar o corte (contrato do cortes.json versao 4)
def _descricao(texto, titulo: str, jogo: str) -> str:
    """A descricao com {link} e de 2 a 4 hashtags que servem para alguma coisa."""
    texto = str(texto or "").strip() or titulo
    tags = []
    for h in re.findall(r"#(\w+)", texto):
        if _simples(h) not in GENERICAS and h.lower() not in {t.lower() for t in tags}:
            tags.append(h)
    corpo = re.sub(r"[ \t]*#\w+", "", texto).strip()
    if "{link}" not in corpo:
        corpo += "\n\n▶ Vídeo completo: {link}"
    do_jogo = re.sub(r"\W", "", jogo)
    if len(tags) < HASHTAGS[0] and do_jogo and do_jogo.lower() not in {t.lower() for t in tags}:
        tags.insert(0, do_jogo)
    return corpo + ("\n\n" + " ".join(f"#{t}" for t in tags[: HASHTAGS[1]]) if tags else "")


def _sons(lista, c: dict, mat: Material, categorias: list) -> list:
    """Os sons dentro do corte, de categoria que tem arquivo, e nenhum em cima de fala: vai para a pausa mais perto (ate
    0,8 s) ou sai."""
    out = []
    for s in ct.sons_do({"sons": lista if isinstance(lista, list) else []}):
        if not c["inicio"] <= s["tempo"] < c["fim"]:
            continue
        if s["tipo"] == "efeito":
            if str(s.get("categoria") or "").strip().lower() not in categorias:
                continue
            livre = _pausa_perto(s["tempo"], mat)
            if livre is None:
                continue
            s["tempo"] = livre
        out.append({**s, "tempo": hora(s["tempo"])})
    return out


def _pausa_perto(t: float, mat: Material, janela: float = 0.8, minimo: float = 0.3) -> float | None:
    """t, se ninguem esta falando ali; senao a pausa (de 0,3 s ou mais) que comeca mais perto. None = so tem fala."""
    boas = [(a, b) for a, b in mat.pausas.perto(t, janela) if b - a >= minimo]
    if any(a <= t <= b - minimo / 2 for a, b in boas):
        return t
    return min((a + 0.05 for a, _ in boas), key=lambda x: abs(x - t), default=None)


def _efeitos(lista, c: dict, mat: Material) -> list:
    pedidos = []
    for e in lista if isinstance(lista, list) else []:
        try:
            t = ler_tempo(e["tempo"])
        except (KeyError, TypeError, ValueError):
            continue
        if c["inicio"] <= t <= c["fim"]:
            pedidos.append({"tipo": str(e.get("tipo") or ""), "tempo": t, "motivo": str(e.get("motivo") or ""),
                            "prova": str(e.get("prova") or "")})  # fmt: skip
    olhar = c.get("olhar") or {}
    tela = [{"tempo": c["virada"], "visivel": olhar.get("visivel") == "sim",
             "violencia": olhar.get("violencia") == "grafica"}] if olhar else []  # fmt: skip
    if olhar.get("violencia") == "grafica":  # vale para o corte inteiro, e nao so perto da virada
        return []
    contexto = {"eventos": mat.eventos, "palavras": mat.palavras_em(c["inicio"] - 5, c["fim"] + 5), "tela": tela,
                "marcadores": sorted(float(m["t"]) for m in mat.marcas)}  # fmt: skip
    aceitos, _ = efeitos_video.aprovar(pedidos, contexto, efeitos_video.catalogo(), "short")
    return [{**e, "tempo": hora(e["tempo"])} for e in aceitos]


def _sem_cortar_palavra(a: float, b: float, mat: Material) -> tuple:
    """O gancho [a, b] sem comecar nem acabar no meio de uma palavra (os tempos do pedido vem arredondados)."""
    k = bisect_right(mat.comecos, a) - 1
    if k >= 0 and a < mat.palavras[k][1]:
        a = mat.palavras[k][0]
    k = bisect_right(mat.comecos, b) - 1
    if k >= 0 and b < mat.palavras[k][1] and mat.palavras[k][0] >= a + 1.0:  # sobra gancho sem ela: ela sai
        b = mat.palavras[k][0]
    return a, b


def _tags(vieram) -> list:
    lista = re.split(r"[,;#\n]", vieram) if isinstance(vieram, str) else vieram if isinstance(vieram, list) else []
    return [str(x).strip() for x in lista if str(x).strip()][:10]


def montar_corte(c: dict, t: dict, mat: Material, nome: str, categorias: list) -> dict:
    """O corte pronto para o cortes.json (versao 4): o candidato aprovado + os textos do Claude, ja conferidos."""
    titulo = str(t.get("titulo") or t.get("youtube_titulo")).strip()
    olhar = c.get("olhar") or {}
    gancho = gancho_valido(t.get("abertura"), c) if t.get("abertura") else None
    if gancho:
        a, b = _sem_cortar_palavra(gancho["inicio"], gancho["fim"], mat)
        gancho = {"inicio": _exata(a), "fim": _exata(b)}
    corte = {
        "inicio": _exata(c["inicio"]),
        "fim": _exata(c["fim"]),
        "titulo": titulo[:100],
        "youtube_titulo": str(t.get("youtube_titulo") or titulo).strip()[:100],
        "youtube_descricao": _descricao(t.get("youtube_descricao"), titulo, mat.jogo),
        "tags": _tags(t.get("tags")),
        "legenda": str(t.get("legenda") or "").strip(),
        "clima": ct.clima_do(t),
        "motivo": str(t.get("motivo") or c.get("motivo") or ""),
        "nota": round(c["nota100"] / 10, 1),
        "nota100": c["nota100"],
        "pontos": c["pontos_nota"],
        "notas": c.get("notas"),  # 0 a 10 em cada criterio, sem o peso da epoca: e o que da para comparar meses depois
        "avaliado_em": c.get("avaliado_em"),
        "prova": c["prova"],
        "virada": _exata(c["virada"]),
        "prova_em": _exata(c["prova_em"]) if c.get("prova_em") is not None else None,
        "abertura": gancho,
        "texto_tela": texto_de_tela(t.get("texto_tela"), c),
        "enquadramento": t.get("enquadramento") if t.get("enquadramento") in ("reacao", "jogo") else "",
        "foco": olhar.get("foco"),
        "area": olhar.get("area"),
        "sons": _sons(t.get("sons"), c, mat, categorias),
        "efeitos_video": _efeitos(t.get("efeitos_video"), c, mat),
        "fontes": c["fontes"],
    }
    if com_ingles(mat.cfg):
        corte["youtube_titulo_en"] = str(t.get("youtube_titulo_en") or "")[:100]
        corte["youtube_descricao_en"] = _descricao(t.get("youtube_descricao_en"), corte["youtube_titulo_en"], mat.jogo)
    corte.update({k: c[k] for k in ("origem", "video_relacionado") if c.get(k)})
    ct.limpar_titulos([corte], nome)  # seguranca: titulo sem o nome do video colado no fim
    return aplicar.no_corte(corte, c)


def _exata(t: float) -> str:
    from videos_longos.pedido_edicao import fmt_tempo

    return fmt_tempo(round(float(t), 2))


def escrever(aprovados: list, nome: str, mat: Material, conversa, categorias: list, diretrizes: str,
             ao_terminar=None) -> tuple:  # fmt: skip
    """({id: corte pronto}, correcoes) dos trechos aprovados."""
    aplicar.preparar_shorts(aprovados, Path(mat.pasta).name, mat, mat.cfg)
    lotes = [aprovados[k : k + POR_PEDIDO] for k in range(0, len(aprovados), POR_PEDIDO)]
    pares = [(pedido_dos_textos(nome, lote, mat, categorias, diretrizes), validar_textos(lote)) for lote in lotes]
    prontos, correcoes = {}, {}
    for lote, resposta in zip(lotes, conversa.pedir_varios("textos", pares, ao_terminar)):
        textos = {str(t.get("id")): t for t in resposta["textos"] if isinstance(t, dict)}
        prontos.update({c["id"]: montar_corte(c, textos[c["id"]], mat, nome, categorias) for c in lote})
        correcoes.update({str(k): str(v) for k, v in (resposta.get("correcoes") or {}).items()})
    return prontos, correcoes
