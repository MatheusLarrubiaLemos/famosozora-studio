# Passo 5 (video longo): pedido de edicao para o Claude (copiar e colar, ou automatico com a transcricao junto),
# leitura/validacao do edicao.json, ajuste das bordas no silencio, plano do episodio (trechos que ficam) e capitulos.
# Formato do edicao.json (versao 3, desde a 1.9.0; sem gancho no video longo):
#   {"versao": 3, "remover": [{"inicio", "fim", "motivo"}], "manter": [...], "capitulos": [{"tempo", "titulo",
#    "titulo_en"}], "titulo", "descricao", "tags", ...                      <- o que o Claude escreve
#    "tipo": "longo", "video_original", "predefinicao": {"nome", "versao"}, "introducao": {"inicio", "fim"},
#    "serie": bool, "trechos": [...], "marcadores": [...], "historico_versao_app"}  <- Auto-Edit e editor
#    "episodios": [{"id", "inicio", "fim", "titulo", ...}]  <- separador de episodios (videos_longos/episodios.py)
# Arquivos antigos sao convertidos sozinhos, com copia: versao 1 ("cortes", "abertura") e versao 2 (sem os campos
# do Auto-Edit) -> edicao.bak.json (ou edicao.v2.bak.json, se a de antes ja existir).
# Dentro do programa a lista do Claude que sai continua se chamando "cortes".
# Nao renderiza nada: quem renderiza e o editar_episodio.py.
import json
import re
from fractions import Fraction
from pathlib import Path

from nucleo.comum import CANAL_URL, carregar_config, com_ingles, ler_json, ler_tempo, tempo_txt
from nucleo.video import duracao_video, fps_video

CORTE_CURTO = 30.0  # cortes menores que isso ganham aviso na revisao
TRECHO_MINIMO = 1.0  # trecho mantido menor que isso entre dois cortes: os dois cortes viram um so
ABERTURA_MIN, ABERTURA_MAX = 15.0, 30.0
CAPITULO_MIN = 10.0  # regra do YouTube: cada capitulo com 10 s ou mais
CAPITULOS_MIN = 3  # regra do YouTube: no minimo 3 capitulos

VERSAO_EDICAO = 3
EXEMPLO = """{
  "versao": 3,
  "remover": [
    {"inicio": "00:00:00", "fim": "00:01:13", "motivo": "controle nao funcionava, jogo parado"},
    {"inicio": "00:20:05", "fim": "00:21:10", "motivo": "papo sobre a conta de luz, com o jogo parado", "ativo": false}
  ],
  "manter": [
    {"inicio": "00:42:10", "fim": "00:43:05", "motivo": "cutscene do chefe, sem fala mas importante"}
  ],
  "capitulos": [
    {"tempo": "00:01:14", "titulo": "Aula de quimica", "titulo_en": "Chemistry class"}
  ],
  "titulo": "...", "descricao": "...",
  "titulo_en": "...", "descricao_en": "...",
  "promessa": "00:02:40",
  "opcoes_titulo": ["...", "...", "..."],
  "ideia_miniatura": "numero do episodio + 2 ou 3 palavras + personagem principal do dia",
  "tags": ["..."]
}"""


def exemplo() -> str:
    """O EXEMPLO do edicao.json; sem os campos em ingles quando a traducao esta desligada ("traducao_ingles")."""
    if com_ingles():
        return EXEMPLO
    sem_caps_en = EXEMPLO.replace(', "titulo_en": "Chemistry class"', "")
    return sem_caps_en.replace('  "titulo_en": "...", "descricao_en": "...",\n', "")


def _json_textos() -> str:
    """O JSON de resposta dos pedidos so de textos (resumo de live dividida e textos sem cortes)."""
    ingles = ' "titulo_en": "...", "descricao_en": "...",' if com_ingles() else ""
    return ('Responda SÓ com um JSON: {"titulo": "...", "descricao": "...",' + ingles
            + ' "opcoes_titulo": ["...", "...", "..."], "ideia_miniatura": "...", "tags": ["..."], '
            '"promessa": "00:02:40"}\n("promessa" = o tempo do vídeo ORIGINAL em que começa a aparecer o que o título '
            "promete; o título tem que ser cumprido cedo.)")  # fmt: skip


# ================================================================== pedido para o Claude
def texto_pedido(nome: str, pasta: Path, arq_diretrizes: Path, duracao: float) -> str:
    return (
        f'Claude, edita o vídeo longo do projeto "{nome}": transforma a live bruta num episódio '
        "editado, estilo programa de TV.\n"
        f"Pasta: {pasta}\n"
        f"Duração do vídeo original: {tempo_txt(duracao)}\n"
        "Leia a transcrição no arquivo transcricao_para_claude.txt dessa pasta (é grande: leia o arquivo, "
        "não peça pra eu colar). Ela tem o formato [início-fim] fala.\n"
        f"Siga as DIRETRIZES DO CANAL ({arq_diretrizes}). Resumo: o YouTube virou TV; o vídeo longo aprofunda; "
        "é bem editado mas não picotado; o foco é sempre a parte em que estou jogando.\n\n"
        + criterios()
        + "Salve como edicao.json nessa pasta, neste formato (tempos do vídeo original, HH:MM:SS):\n"
        f"{exemplo()}\n\n"
        "Se você não conseguir salvar no meu PC, me mande só o JSON completo num bloco de código "
        'que eu colo no Studio (botão "Colar edicao.json").'
    )


def criterios() -> str:
    """As regras da edicao do video longo (iguais no pedido de copiar e colar e no automatico)."""
    if com_ingles():
        caps_idioma = "títulos curtos em português (titulo) e inglês (titulo_en)"
        textos_en = "titulo_en e descricao_en, "
    else:
        caps_idioma, textos_en = "títulos curtos em português (titulo)", ""
    return (
        "ESTILO: programa de TV. Bem editado, mas SEM picotar: corte só onde realmente não acontece nada.\n"
        "- SEM GANCHO: o vídeo começa normal, do começo. A intro (a apresentação do começo) FICA.\n"
        "- Sai: espera parada antes de tudo começar, problema de som, câmera ou internet, menus e carregamentos longos, "
        "tela parada.\n"
        "- Fica: tudo em que estou jogando, incluindo conversa e piada durante o jogo.\n"
        "- CONVERSA NÃO É TEMPO MORTO: fofoca, história, opinião e piada com os amigos ou com o chat FICAM, mesmo com o "
        "jogo parado. Se um papo não interessa a quem não conhece o canal, ponha ele em \"remover\" com \"ativo\": false: "
        "ele aparece para eu decidir, não sai sozinho.\n"
        "- HISTÓRIA INTEIRA: se um resultado fica (venceu, morreu, descobriu, deu errado), fica também o que preparou ele. "
        "Nunca deixe um desfecho sem a preparação.\n"
        "- Tentativas repetidas da mesma missão: ficam a primeira, a que chegou mais perto, a que deu certo e as que "
        "tiveram reação boa.\n"
        "- Nenhum trecho removido menor que 30 s. Todo corte começa e termina em fim de frase. "
        "Corte pequeno deixa o vídeo picotado. O Studio põe uma transição suave (fade curto) em cada emenda.\n"
        "- PAUSAS: o Studio corta SOZINHO as pausas em que eu fico calado (deixa 3 s antes de eu voltar a falar, "
        "1 s depois de eu parar e os picos de som do jogo). Você NÃO precisa marcar essas pausas. Mas se um "
        "momento SEM FALA for importante (cutscene da história, chefe, perseguição, momento tenso, final de "
        'missão), coloque em "manter" para ele não ser cortado.\n'
        "- Você só vê a transcrição, não a tela: eu reviso cada trecho no Studio antes de gerar. "
        'Explique cada um no campo "motivo".\n\n'
        "TAMBÉM QUERO\n"
        "- capitulos: tempos do vídeo ORIGINAL (o Studio converte pro episódio editado), o primeiro no começo "
        f"do jogo, no mínimo 3, {caps_idioma}.\n"
        "- titulo: honesto e chamativo, com o objetivo do episódio. Palavrão forte não entra no título (na fala, fica). Se for série, cite o episódio.\n"
        f"- descricao (sem os capítulos, o Studio coloca), {textos_en}3 opcoes_titulo, "
        "ideia_miniatura (número do episódio + 2 ou 3 palavras + personagem principal do dia) e poucas tags.\n"
        "- promessa: o tempo (do vídeo ORIGINAL) em que o vídeo começa a mostrar o que o título promete. O título tem que "
        "ser cumprido cedo: se a promessa só aparece muito depois do começo, escolha outro título.\n"
        + _padrao_do_canal()
        + _o_que_o_publico_fez()
        + "\n"
    )


def _o_que_o_publico_fez() -> str:
    """O que a retencao dos episodios ja publicados ensinou (canal/aprender.py). Vazio = sem o canal ligado, menos de 20
    episodios medidos ou nada que passe do acaso."""
    from aprendizado import aplicar
    from canal.aprender import para_o_episodio

    return "".join(f"\n{texto}\n" for texto in (para_o_episodio(), aplicar.texto_do_longo()) if texto)


def _padrao_do_canal() -> str:
    """O jeito do canal nos titulos e na descricao, com o texto padrao do fim (Configuracoes), que o Studio poe sozinho e o
    Claude NAO repete. Issue #7/#8."""
    from publicacao import jeito_do_canal

    return jeito_do_canal.dos_titulos() + jeito_do_canal.das_descricoes()


def pedido_automatico(nome: str, duracao: float, diretrizes: str, transcricao: str, parte: int = 1, total: int = 1,
                      intervalo=("", "")) -> str:  # fmt: skip
    """Pedido completo para o 'claude -p': regras, diretrizes, formato e a transcricao (ou uma parte dela)."""
    sobre_parte = ""
    if total > 1:
        sobre_parte = (f"ATENÇÃO: a live é longa e veio dividida. Esta é a PARTE {parte} de {total} (de {intervalo[0]} "
                       f"a {intervalo[1]}). Marque o que sai e os capítulos SÓ desta parte (tempos do vídeo inteiro). "
                       "Título, descrição e tags podem ficar vazios: eles são pedidos no fim, com o resumo de "
                       "todas as partes.\n\n")  # fmt: skip
    return (
        f'Você vai editar o vídeo longo "{nome}" do canal FamosoZora: transformar a live bruta num episódio.\n'
        f"Duração do vídeo original: {tempo_txt(duracao)}\n\n"
        + criterios()
        + sobre_parte
        + "=== DIRETRIZES DO CANAL ===\n"
        + diretrizes.strip()
        + "\n\n=== FORMATO DA RESPOSTA ===\n"
        "Responda SÓ com um JSON válido neste formato (tempos do vídeo original, HH:MM:SS; sem texto antes ou "
        "depois):\n" + exemplo() + "\n\n=== TRANSCRIÇÃO ([início-fim] fala) ===\n" + transcricao
    )


def pedido_resumo(nome: str, capitulos: list, removidos: int) -> str:
    """Live dividida em partes: no fim, pede so o titulo, a descricao e as tags, com o resumo dos capitulos."""
    lista = "\n".join(f"- {c.get('tempo') or c.get('inicio')}: {c.get('titulo', '')}" for c in capitulos)
    return (
        f'Os capítulos do episódio "{nome}" (canal FamosoZora, gameplay) ficaram assim:\n{lista}\n'
        f"({removidos} trechos sem jogo foram removidos.)\n\n"
        "Escreva o título, a descrição e as tags do episódio. Título honesto e chamativo, com o objetivo do "
        "episódio; palavrão forte não entra no título (na fala, fica); se for série, cite o episódio. Descrição sem os capítulos (o Studio coloca).\n"
        + _json_textos()
    )


def amostra_da_transcricao(texto: str, limite: int) -> str:
    """A transcricao inteira, se couber em 'limite' caracteres; senao, falas espalhadas pela live toda (do comeco
    ao fim, na ordem) ate o limite. Para o Claude entender do que foi o episodio sem mandar 9 horas de texto."""
    if len(texto) <= limite:
        return texto
    linhas = texto.splitlines()
    topo = []
    while linhas and not linhas[0].startswith("["):
        topo.append(linhas.pop(0))
    if not linhas:
        return texto[:limite]
    cabem = max(1, int(len(linhas) * (limite - sum(map(len, topo))) / max(1, sum(map(len, linhas)) + len(linhas))))
    passo = len(linhas) / cabem
    escolhidas = [linhas[int(k * passo)] for k in range(cabem)]
    return "\n".join(topo + ["(amostra: falas espalhadas pela live toda, na ordem)"] + escolhidas)[:limite]


def pedido_textos(nome: str, transcricao: str) -> str:
    """So os textos do episodio (titulo, descricao, tags...), sem cortes. Usado quando o episodio foi feito so no
    editor (Auto-Edit), sem a "Edicao do Claude": antes, a tela de publicar ficava so com o nome do video."""
    return (
        f'Live de gameplay "{nome}" do canal FamosoZora. A transcrição (ou uma amostra dela) está abaixo.\n\n'
        "Escreva o título, a descrição e as tags do episódio editado para o YouTube. Título honesto e chamativo, com "
        "o objetivo ou o momento marcante do episódio; palavrão forte não entra no título (na fala, fica); se for série, cite o episódio. Descrição curta, "
        "sem capítulos (o Studio coloca) e sem inventar o que não aparece na transcrição.\n"
        + _json_textos()
        + f"\n\nTRANSCRIÇÃO:\n{transcricao}"
    )


# ================================================================== formato (versao 1/2 -> 3)
def para_interno(dados):
    """Qualquer versao do edicao.json -> formato de dentro do programa ("cortes", capitulos com "inicio").
    O gancho ("abertura") do video longo nao existe mais desde a 1.5.0: e descartado."""
    if not isinstance(dados, dict):
        return dados
    d = dict(dados)
    if "remover" in d:
        d["cortes"] = d.pop("remover")
    caps = []
    for c in d.get("capitulos") or []:
        if isinstance(c, dict) and "tempo" in c and "inicio" not in c:
            c = {**c, "inicio": c["tempo"]}
            c.pop("tempo")
        caps.append(c)
    if "capitulos" in d:
        d["capitulos"] = caps
    d.pop("abertura", None)
    return d


def tem_edicao_do_claude(dados) -> bool:
    """O edicao.json tem algo que o CLAUDE escreveu (cortes, capitulos ou titulo)? Desde a 1.9.0 o Auto-Edit e o
    editor tambem criam o edicao.json (so com os trechos deles): o arquivo existir nao quer dizer que o Claude editou."""
    d = para_interno(dados) if isinstance(dados, dict) else {}
    return bool(d and (d.get("cortes") or d.get("capitulos") or str(d.get("titulo") or "").strip()))


# campos que a "Edicao do Claude" de novo NAO apaga (o separador de episodios tambem: a divisao continua)
CAMPOS_AUTOEDIT = ("tipo", "video_original", "predefinicao", "introducao", "serie", "trechos", "marcadores",
                   "historico_versao_app", "episodios", "costura", "versao_edicao", "aprendizado")  # fmt: skip


def campos_novos(dados: dict) -> dict:
    """Campos da versao 3 que faltarem (Auto-Edit e editor), com o valor padrao."""
    from versao import VERSAO

    return {"tipo": dados.get("tipo") or "longo", "video_original": dados.get("video_original") or "",
            "predefinicao": dados.get("predefinicao"), "introducao": dados.get("introducao"),
            "serie": bool(dados.get("serie")), "trechos": list(dados.get("trechos") or []),
            "marcadores": list(dados.get("marcadores") or []), "historico_versao_app": VERSAO}  # fmt: skip


def para_disco(dados: dict) -> dict:
    """Formato de dentro do programa -> edicao.json versao 3 (o que vai para o arquivo)."""
    d = {k: v for k, v in dados.items() if k not in ("cortes", "abertura", "versao", "tem_pedido")}
    d.update(campos_novos(dados))
    saida = {"versao": VERSAO_EDICAO, "remover": list(dados.get("cortes") or [])}
    caps = []
    for c in dados.get("capitulos") or []:
        c = dict(c)
        if "inicio" in c:
            c = {"tempo": c.pop("inicio"), **c}
        caps.append(c)
    d["capitulos"] = caps
    saida.update(d)
    return saida


def gravar_edicao(arq: Path, dados: dict):
    """Grava o edicao.json no formato novo (versao 3)."""
    from nucleo.comum import gravar_json

    gravar_json(arq, para_disco(dados))


def migrar_arquivo(pasta: Path) -> bool:
    """edicao.json antigo (versao 1 ou 2): guarda uma copia (.bak.json) e grava na versao 3. True se migrou."""
    import shutil

    arq = Path(pasta) / "edicao.json"
    try:
        bruto = json.loads(arq.read_text(encoding="utf-8"))
    except Exception:
        return False
    if not isinstance(bruto, dict) or bruto.get("versao") == VERSAO_EDICAO:
        return False
    bak = Path(pasta) / "edicao.bak.json"
    if bak.exists():
        bak = Path(pasta) / f"edicao.v{bruto.get('versao', 1)}.bak.json"
    if not bak.exists():
        shutil.copy2(arq, bak)
    gravar_edicao(arq, para_interno(bruto))
    return True


# ================================================================== leitura e validacao
def fmt_tempo(seg: float) -> str:
    """HH:MM:SS, com decimal so se precisar (aceito pelo ler_tempo)."""
    seg = round(max(0.0, float(seg)), 2)  # arredonda ANTES de separar: 12,997 virava "00:00:12", quase 1 s para tras
    resto = round(seg - int(seg), 2)
    return tempo_txt(seg) + (f"{resto:.2f}"[1:] if resto >= 0.01 else "")


def extrair_json(texto: str):
    """Le o JSON vindo da area de transferencia (aceita bloco ```json ... ``` e texto em volta)."""
    t = (texto or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    if "{" in t and "}" in t:
        t = t[t.index("{") : t.rindex("}") + 1]
    return json.loads(t)


def erro_json_amigavel(e: Exception) -> str:
    if isinstance(e, json.JSONDecodeError):
        return (
            f"O edicao.json tem um erro de formatação na linha {e.lineno}, coluna {e.colno} "
            f"({e.msg}).\nPeça pro Claude conferir e mandar de novo."
        )
    return f"Não consegui ler o edicao.json ({e}).\nPeça pro Claude conferir e mandar de novo."


def _tempo(valor, nome: str, erros: list):
    try:
        return ler_tempo(valor)
    except Exception:
        erros.append(f"{nome}: tempo inválido ({valor!r}). Use o formato 00:01:13.")
        return None


def _juntar_cortes(cortes: list, avisos: list) -> list:
    """Os cortes que se sobrepoem viram um so."""
    juntos = []
    for c in sorted(cortes, key=lambda c: c["inicio"]):
        if juntos and c["inicio"] <= juntos[-1]["fim"]:
            u = juntos[-1]
            avisos.append(
                f"Cortes sobrepostos juntados: {fmt_tempo(u['inicio'])} → {fmt_tempo(max(u['fim'], c['fim']))}."
            )
            justo = [p for p, quem in (("inicio", u), ("fim", max(u, c, key=lambda x: x["fim"])))
                     if p in quem.get("justo", ())]  # fmt: skip
            u["fim"], u["justo"] = max(u["fim"], c["fim"]), justo
            if c["motivo"] and c["motivo"] not in u["motivo"]:
                u["motivo"] = (u["motivo"] + " + " + c["motivo"]).strip(" +")
        else:
            juntos.append(dict(c))
    return juntos


def _normalizar_cortes(dados: dict, duracao: float, dur_txt: str, erros: list, avisos: list) -> list:
    """Confere cada corte, junta os sobrepostos e devolve a lista pronta para gravar."""
    cortes = []
    brutos = dados.get("cortes", [])
    if not isinstance(brutos, list):
        erros.append('"remover" precisa ser uma lista.')
        brutos = []
    for n, c in enumerate(brutos, 1):
        if not isinstance(c, dict):
            erros.append(f"Corte {n}: formato inválido.")
            continue
        ini = _tempo(c.get("inicio"), f"Corte {n} (início)", erros)
        fim = _tempo(c.get("fim"), f"Corte {n} (fim)", erros)
        if ini is None or fim is None:
            continue
        if fim <= ini:
            erros.append(f"Corte {n}: o fim ({c.get('fim')}) vem antes do início ({c.get('inicio')}).")
            continue
        if ini < 0 or (duracao and ini >= duracao):
            erros.append(f"Corte {n}: começa em {c.get('inicio')}, fora do vídeo (o vídeo tem {dur_txt}).")
            continue
        if duracao and fim > duracao:
            if fim > duracao + 2:
                erros.append(f"Corte {n}: termina em {c.get('fim')}, depois do fim do vídeo ({dur_txt}).")
                continue
            fim = duracao
        cortes.append(
            {
                "inicio": ini,
                "fim": fim,
                "motivo": str(c.get("motivo", "")).strip(),
                "ativo": c.get("ativo", True) is not False,
                "justo": [p for p in ("inicio", "fim") if p in (c.get("justo") or ())],
            }
        )
    juntos = _juntar_cortes([c for c in cortes if c["ativo"]], avisos)
    # sugestao desligada (papo sem interesse): sobra so o pedaco que nao sai de qualquer jeito, e nunca vira corte
    for c in _juntar_cortes([c for c in cortes if not c["ativo"]], avisos):
        pos = c["inicio"]
        for u in [u for u in juntos if u["ativo"] and u["inicio"] < c["fim"] and u["fim"] > c["inicio"]]:
            if u["inicio"] - pos >= TRECHO_MINIMO:
                juntos.append({**c, "inicio": pos, "fim": u["inicio"], "justo": []})
            pos = max(pos, u["fim"])
        if c["fim"] - pos >= TRECHO_MINIMO or pos == c["inicio"]:
            juntos.append({**c, "inicio": pos})
    prontos = []
    for c in sorted(juntos, key=lambda c: c["inicio"]):
        item = {"inicio": fmt_tempo(c["inicio"]), "fim": fmt_tempo(c["fim"]), "motivo": c["motivo"]}
        if not c["ativo"]:
            item["ativo"] = False
        if c["justo"]:
            item["justo"] = c["justo"]
        prontos.append(item)
    return prontos


def _normalizar_manter(dados: dict, duracao: float, avisos: list) -> list:
    """Momentos sem fala que o Claude quer manter (nao saem nos cortes de pausa). Item ruim so vira aviso."""
    out = []
    for n, m in enumerate(dados.get("manter") or [], 1):
        try:
            a, b = ler_tempo(m["inicio"]), ler_tempo(m["fim"])
        except (KeyError, TypeError, ValueError):
            avisos.append(f"Momento para manter {n}: tempo inválido (ignorado).")
            continue
        if b <= a or (duracao and a >= duracao):
            avisos.append(f"Momento para manter {n}: tempos errados (ignorado).")
            continue
        out.append({"inicio": fmt_tempo(a), "fim": fmt_tempo(min(b, duracao) if duracao else b),
                    "motivo": str(m.get("motivo", "")).strip()})  # fmt: skip
    return sorted(out, key=lambda m: ler_tempo(m["inicio"]))


def _normalizar_autoedit(dados: dict, duracao: float) -> dict:
    """Campos do Auto-Edit e do editor (versao 3): trechos, introducao, marcadores. Item ruim e descartado."""
    from autoedit import trechos as tr

    intro = dados.get("introducao")
    try:
        intro = {"inicio": float(intro["inicio"]), "fim": float(intro["fim"])} if intro else None
        if intro and intro["fim"] <= intro["inicio"]:
            intro = None
    except (KeyError, TypeError, ValueError):
        intro = None
    marcadores = []
    for m in dados.get("marcadores") or []:
        try:
            t = float(m["tempo"])
        except (KeyError, TypeError, ValueError):
            continue
        tipo = m.get("tipo") if m.get("tipo") in ("short", "capitulo", "nota") else "nota"
        marcadores.append({"tempo": round(t, 3), "tipo": tipo, "texto": str(m.get("texto", ""))})
    return {"trechos": tr.normalizar(dados.get("trechos"), duracao), "introducao": intro,
            "marcadores": sorted(marcadores, key=lambda m: m["tempo"])}  # fmt: skip


def _normalizar_capitulos(dados: dict, duracao: float, dur_txt: str, erros: list) -> list:
    """Confere os capitulos e devolve em ordem de tempo."""
    caps = []
    for n, c in enumerate(dados.get("capitulos", []) or [], 1):
        if not isinstance(c, dict):
            erros.append(f"Capítulo {n}: formato inválido.")
            continue
        t = _tempo(c.get("inicio"), f"Capítulo {n}", erros)
        if t is None:
            continue
        if not str(c.get("titulo", "")).strip():
            erros.append(f"Capítulo {n}: falta o título.")
            continue
        if duracao and t >= duracao:
            erros.append(f"Capítulo {n} ({c.get('inicio')}) começa depois do fim do vídeo ({dur_txt}).")
            continue
        caps.append({**c, "inicio": fmt_tempo(t)})
    caps.sort(key=lambda c: ler_tempo(c["inicio"]))
    return caps


def normalizar(dados, duracao: float):
    """Confere o edicao.json e devolve (dados_normalizados, erros, avisos).
    Cortes sobrepostos sao juntados; tempos fora do video dao erro."""
    erros, avisos = [], []
    if not isinstance(dados, dict):
        return None, ['O edicao.json precisa ser um objeto { ... } com a lista "remover".'], []
    dados = para_interno(dados)
    out = dict(dados)
    out["versao"] = VERSAO_EDICAO
    dur_txt = tempo_txt(duracao) if duracao else "?"

    out["cortes"] = _normalizar_cortes(dados, duracao, dur_txt, erros, avisos)
    out["manter"] = _normalizar_manter(dados, duracao, avisos)
    out.update(_normalizar_autoedit(dados, duracao))
    caps = out["capitulos"] = _normalizar_capitulos(dados, duracao, dur_txt, erros)
    if dados.get("promessa"):  # quando o titulo comeca a ser cumprido: so serve de aviso, tempo ruim nao barra nada
        try:
            t = ler_tempo(dados["promessa"])
            out["promessa"] = fmt_tempo(t) if 0 <= t < (duracao or 1e9) else ""
        except (TypeError, ValueError):
            out["promessa"] = ""

    if "episodios" in dados:
        from videos_longos import episodios

        out["episodios"] = episodios.normalizar(dados.get("episodios"), duracao)
    if not str(dados.get("titulo", "")).strip():
        avisos.append("O edicao.json não tem título.")
    if not caps:
        avisos.append("O edicao.json não tem capítulos.")
    return out, erros, avisos


def ler_edicao(pasta: Path, duracao: float):
    """(dados, erros, avisos) do edicao.json da pasta."""
    arq = Path(pasta) / "edicao.json"
    if not arq.exists():
        return None, ["Esse projeto ainda não tem edicao.json."], []
    migrar_arquivo(pasta)
    try:
        bruto = json.loads(arq.read_text(encoding="utf-8"))
    except Exception as e:
        return None, [erro_json_amigavel(e)], []
    dados, erros, avisos = normalizar(bruto, duracao)
    return (marcar_pedido(pasta, dados) if dados else dados), erros, avisos


def marcar_pedido(pasta: Path, dados: dict) -> dict:
    """"tem_pedido" avisa quem monta o plano que este e um episodio de serie (pausas.ligado). So na memoria: nao vai para o arquivo."""
    from videos_longos import categorias

    dados.pop("tem_pedido", None)
    return {**dados, "tem_pedido": True} if categorias.pedido_do_episodio(pasta) else dados


# ================================================================== video
def info_video(pasta: Path):
    """(caminho do video, duracao em s). O video original so e LIDO."""
    projeto = ler_json(Path(pasta) / "projeto.json", {}) or {}
    video = Path(projeto.get("video", ""))
    dur = float(projeto.get("duracao") or 0)
    if video.exists():
        dur = duracao_video(video) or dur
    return video, dur


def fps_fracao(video: Path) -> Fraction:
    """Quadros por segundo exatos (ex.: 60 ou 30000/1001)."""
    return Fraction(fps_video(video))


# ================================================================== bordas no silencio
def carregar_palavras(pasta: Path):
    segs = (ler_json(Path(pasta) / "transcricao.json", {}) or {}).get("segmentos", [])
    pal = [(float(w["i"]), float(w["f"])) for s in segs for w in s.get("palavras", []) if "i" in w and "f" in w]
    pal.sort()
    return pal


def pausas(palavras):
    """Lista de pausas (inicio, fim) entre palavras, incluindo antes da 1a e depois da ultima."""
    out = []
    fim_ant = 0.0
    for i, f in palavras:
        if i > fim_ant:
            out.append((fim_ant, i))
        fim_ant = max(fim_ant, f)
    out.append((fim_ant, 1e9))
    return out


def ponto_silencio(t: float, lista_pausas, janela: float) -> float:
    """Leva t para o meio da pausa entre palavras mais proxima (no maximo 'janela' segundos)."""
    if janela <= 0 or not lista_pausas:
        return t
    melhor, melhor_dist = None, None
    for a, b in lista_pausas:
        if b < t - janela:
            continue
        if a > t + janela:
            break
        dist = 0.0 if a <= t <= b else min(abs(t - a), abs(t - b))
        curta = (b - a) < 0.15  # micro-pausa entre palavras emendadas: so se nao tiver outra
        chave = (curta, dist)
        if melhor is None or chave < melhor_dist:
            melhor, melhor_dist = (a, b), chave
    if melhor is None:
        return t
    a, b = melhor
    if a <= t <= b and (b - a) > 2 * janela:
        # ja esta numa pausa longa: so afasta um pouco das palavras
        return min(max(t, a + 0.25), b - 0.25)
    alvo = (a + b) / 2
    lo, hi = max(a, t - janela), min(b, t + janela)
    return min(max(alvo, lo), hi)


def _corte_curto(ini: float, fim: float, palavras) -> tuple:
    """O corte pequeno com as pontas puxadas para dentro, para as beiradas das palavras (nenhuma sai pela metade)."""
    from bisect import bisect_left, bisect_right

    k = bisect_right(palavras, (ini, 1e9)) - 1
    if k >= 0 and palavras[k][0] < ini < palavras[k][1]:
        ini = palavras[k][1]
    k = bisect_left(palavras, (fim,)) - 1
    if k >= 0 and palavras[k][0] < fim < palavras[k][1]:
        fim = palavras[k][0]
    return (ini, fim) if fim > ini else (ini, ini)


# ================================================================== plano do episodio
def _q(t: float, fps: Fraction) -> int:
    return int(round(Fraction(t).limit_denominator(100000) * fps))


def montar_plano(dados: dict, duracao: float, fps: Fraction, palavras=None, cfg=None, so_ativos=True, acao=None,
                 intervalo=None):  # fmt: skip
    """Calcula o que fica e o que sai, ja com as bordas no silencio e alinhadas aos quadros.
    Alem dos cortes do Claude, corta sozinho as pausas sem fala (videos_longos/pausas.py). acao = [(a, b)] dos
    momentos de acao do jogo (que nunca saem); None = sem medir o som do jogo.
    intervalo = (a, b) no tempo da live: o plano so de UM episodio (a live inteira e editada do mesmo jeito; depois
    fica so o que cai dentro do intervalo). None = a live inteira.
    Retorna dict com:
      cortes  : [{n, inicio, fim, ini_aj, fim_aj, dur, motivo, ativo}]  (n = posicao no edicao.json)
      trechos : [(quadro_inicial, n_quadros)]  -> o que fica, em ordem
      secas   : posicoes em "trechos" que comecam depois de uma pausa cortada (corte seco, sem fade)
      pausas  : {"n": quantas pausas sairam, "segundos": quanto tempo elas somam}
      abertura: (quadro_inicial, n_quadros) ou None
      dur_final, dur_original, fps
    """
    from aprendizado import aplicar

    cfg = aplicar.por_cima(cfg or carregar_config(), dados)
    janela = float(cfg.get("episodio_ajuste_silencio", 2.0) or 0)
    lp = pausas(palavras) if palavras else []
    total_q = max(1, _q(duracao, fps) - 1)  # o ultimo quadro do arquivo nem sempre sai depois da busca

    cortes = []
    for n, c in enumerate(dados.get("cortes", []), 1):
        ini, fim = ler_tempo(c["inicio"]), ler_tempo(c["fim"])
        # "justo" = a ponta que uma decisao do dono (revisao do episodio) ja pos entre duas palavras: nao anda mais
        justo = c.get("justo") or ()
        ia = 0.0 if ini <= 0.05 else ini if "inicio" in justo else ponto_silencio(ini, lp, janela)
        fa = duracao if fim >= duracao - 0.05 else fim if "fim" in justo else ponto_silencio(fim, lp, janela)
        if fa <= ia:  # corte curto: as duas pontas foram para a mesma pausa. Fica so com as palavras inteiras dele
            ia, fa = _corte_curto(ini, fim, palavras or [])
        cortes.append(
            {
                "n": n,
                "inicio": ini,
                "fim": fim,
                "ini_aj": ia,
                "fim_aj": fa,
                "dur": fa - ia,
                "motivo": c.get("motivo", ""),
                "ativo": c.get("ativo", True) is not False,
            }
        )

    # intervalos que saem (em quadros): os do Claude (marcados) e os do Auto-Edit / editor (trechos "cortar")
    sai = []
    for c in cortes:
        if so_ativos and not c["ativo"]:
            continue
        a, b = max(0, _q(c["ini_aj"], fps)), min(total_q, _q(c["fim_aj"], fps))
        if b > a:
            sai.append((a, b, "claude"))
    resolvidos = trechos_resolvidos(_melhores_nas_fronteiras(dados, palavras, duracao), duracao, palavras)
    for a, b, acao_t, _ in resolvidos:
        if acao_t == "cortar":
            qa, qb = max(0, _q(a, fps)), min(total_q, _q(b, fps))
            if qb > qa:
                sai.append((qa, qb, "auto"))
    sai.sort()
    juntos = []
    for a, b, quem in sai:
        if juntos:
            ua, ub, uq = juntos[-1]
            claude = "claude" in (quem, uq)
            # sobra minuscula entre dois cortes do Claude: junta (os do Auto-Edit ja vem com as regras deles)
            if a <= ub or (claude and a - ub < TRECHO_MINIMO * fps):
                juntos[-1] = (ua, max(ub, b), "claude" if claude else "auto")
                continue
        juntos.append((a, b, quem))
    trechos, emendas, pos = [], [], 0
    for a, b, quem in juntos:
        if a > pos:
            trechos.append((pos, a - pos))
            emendas.append((quem, (b - a) / fps))  # o que saiu DEPOIS deste trecho
        pos = max(pos, b)
    if total_q - pos > 0:
        trechos.append((pos, total_q - pos))
        emendas.append(None)
    # sobra minuscula no comeco/fim do video: descarta
    if len(trechos) > 1:
        guardar = [k for k, t in enumerate(trechos) if t[1] >= TRECHO_MINIMO * fps]
        if guardar:
            trechos, emendas = [trechos[k] for k in guardar], [emendas[k] for k in guardar]
    if autoedit_ativo(dados):
        regras = regras_da_edicao(dados)
        trechos, secas, velocidades = _aplicar_autoedit(trechos, emendas, resolvidos, fps, regras)
        info_pausas = {"n": 0, "segundos": 0.0}
    else:
        regras, velocidades = None, {}
        trechos, secas, info_pausas = _cortar_pausas(trechos, dados, fps, palavras, cfg, acao)

    abertura = None
    ab = dados.get("abertura")
    if ab and cfg.get("episodio_usar_abertura", True):
        a, b = ler_tempo(ab["inicio"]), ler_tempo(ab["fim"])
        a = ponto_silencio(a, lp, min(janela, 1.0))
        b = ponto_silencio(b, lp, min(janela, 1.0))
        qa, qb = max(0, _q(a, fps)), min(total_q, _q(b, fps))
        if qb > qa:
            abertura = (qa, qb - qa)

    quadros = sum(Fraction(n) / Fraction(velocidades.get(k, 1)).limit_denominator(100) for k, (_, n) in
                  enumerate(trechos)) + (abertura[1] if abertura else 0)  # fmt: skip
    auto = [r for r in resolvidos if r[2] == "cortar"]
    plano = {
        "cortes": cortes,
        "trechos": trechos,
        "secas": secas,
        "velocidades": velocidades,
        "fade_audio": (float(regras["crossfade_ms"]) / 2000) if regras else None,
        "autoedit": {"n": len(auto), "segundos": round(sum(b - a for a, b, _, _ in auto), 1)},
        "pausas": info_pausas,
        "abertura": abertura,
        "fps": fps,
        "dur_original": duracao,
        "dur_final": float(quadros / fps),
    }
    return restringir(plano, intervalo) if intervalo else plano


def _melhores_nas_fronteiras(dados: dict, palavras, duracao: float) -> dict:
    """1.20.0 (Fase 5): os cortes "fora dos melhores" com as bordas na fronteira de palavra ou silencio (antes
    cortavam palavra ao meio). O corte [a, b): 'a' e o fim do momento que fica antes, 'b' o comeco do proximo. Borda que
    nao corta palavra fica onde esta (pode ter recuado de uma zona proibida: procurar pausa de novo voltaria para ela)."""
    from autoedit import bordas

    lista = dados.get("trechos") or []
    if not palavras or not any((t or {}).get("motivo") == "fora_melhores" for t in lista):
        return dados
    p = bordas.Pausas(palavras)
    novos = []
    for t in lista:
        if (t or {}).get("motivo") == "fora_melhores" and t.get("origem") != "manual":
            try:
                a, b = float(t["inicio"]), float(t["fim"])
            except (KeyError, TypeError, ValueError):
                novos.append(t)
                continue
            na = a if a <= 0.05 or bordas.na_ponta(a, p, 1) == a else bordas.fim(a, p)
            nb = b if b >= duracao - 0.05 or bordas.na_ponta(b, p, 1) == b else bordas.inicio(b, p)
            t = {**t, "inicio": round(na, 3), "fim": round(nb, 3)} if nb > na else t
        novos.append(t)
    return {**dados, "trechos": novos}


def restringir(plano: dict, intervalo) -> dict:
    """O plano so com o que cai dentro de intervalo = (a, b) (tempo da live original): um episodio de uma live
    dividida. Trecho que passa da divisa e aparado nela (o mesmo quadro: nada se perde nem se repete entre dois
    episodios); sobra menor que TRECHO_MINIMO na ponta e descartada. Uma passada so pelos trechos."""
    fps = plano["fps"]
    qa, qb = max(0, _q(intervalo[0], fps)), _q(intervalo[1], fps)
    secas, velocidades = plano.get("secas") or set(), plano.get("velocidades") or {}
    novos, novas_secas, novas_vel = [], set(), {}
    for k, (q, n) in enumerate(plano["trechos"]):
        a, b = max(q, qa), min(q + n, qb)
        if b <= a:
            continue
        if k in secas and a == q:
            novas_secas.add(len(novos))
        if k in velocidades:
            novas_vel[len(novos)] = velocidades[k]
        novos.append((a, b - a))
    if len(novos) > 1:  # sobra minuscula na ponta (a divisa caiu logo antes do fim / depois do comeco de um trecho)
        guardar = [k for k, (_, n) in enumerate(novos) if n >= TRECHO_MINIMO * fps or 0 < k < len(novos) - 1]
        if guardar and len(guardar) < len(novos):
            mapa = {velho: novo for novo, velho in enumerate(guardar)}
            novos = [novos[k] for k in guardar]
            novas_secas = {mapa[k] for k in novas_secas if k in mapa}
            novas_vel = {mapa[k]: v for k, v in novas_vel.items() if k in mapa}
    quadros = sum(Fraction(n) / Fraction(novas_vel.get(k, 1)).limit_denominator(100) for k, (_, n) in enumerate(novos))
    return {**plano, "trechos": novos, "secas": novas_secas, "velocidades": novas_vel, "abertura": None,
            "intervalo": (float(intervalo[0]), float(intervalo[1])), "dur_final": float(quadros / fps)}  # fmt: skip


# ================================================================== Auto-Edit (desde a 1.9.0)
def autoedit_ativo(dados: dict) -> bool:
    """Tem trechos do Auto-Edit ou do editor (analise feita ou cortes marcados a mao)? Entao valem os trechos, e o
    corte de pausas da 1.8.0 fica desligado (o Auto-Edit faz esse trabalho com as regras da predefinicao).
    So a "predefinicao" NAO basta: o editor grava ela ao salvar mesmo sem a live ter sido analisada, e antes isso
    desligava o corte de pausas sem o Auto-Edit cortar nada: o episodio saia do tamanho da live (9 h -> 9 h)."""
    return bool(dados.get("trechos"))


def regras_da_edicao(dados: dict) -> dict:
    from autoedit import predefinicoes

    return predefinicoes.da((dados.get("predefinicao") or {}).get("tipo") or dados.get("tipo") or "longo")


def protegidos_da_edicao(dados: dict, palavras=None) -> list:
    """[(a, b)] que sugestao automatica nao corta: a introducao do episodio e o que o Claude mandou manter.
    Nos melhores momentos (1.20.0): nada. palavras = as pontas vao para uma pausa da fala: o Claude responde em segundos
    cheios, e um corte aparado ali comecava no meio de uma palavra."""
    from autoedit.trechos import VERSOES_SEM_PROTEGIDOS

    if dados.get("versao_edicao") in VERSOES_SEM_PROTEGIDOS:
        return []
    out = list(momentos_para_manter(dados))
    intro = dados.get("introducao")
    if isinstance(intro, dict):
        try:
            a, b = float(intro["inicio"]), float(intro["fim"])
            if b > a:
                out.append((a, b))
        except (KeyError, TypeError, ValueError):
            pass
    if not out or not palavras:
        return out
    from autoedit import bordas

    pausas_da_fala = bordas.Pausas([w[:2] for w in palavras])
    return [bordas.ajustar(a, b, pausas_da_fala) for a, b in out]


def trechos_resolvidos(dados: dict, duracao: float, palavras=None) -> list:
    """[(a, b, acao, velocidade)] do que sai ou acelera pelos trechos do Auto-Edit / editor."""
    from autoedit import trechos as tr

    lista = tr.normalizar(dados.get("trechos"), duracao)
    return tr.resolver(lista, duracao, protegidos_da_edicao(dados, palavras)) if lista else []


def _aplicar_autoedit(trechos: list, emendas: list, resolvidos: list, fps: Fraction, regras: dict) -> tuple:
    """Divide os trechos que ficam onde tem aceleracao e marca as emendas sem fade na imagem (corte seco).
    Devolve (trechos, secas, velocidades {posicao: x})."""
    grande = float(regras.get("corte_grande", 30.0))
    fade_grande = float(regras.get("fade_corte_grande", 0.2))
    acel = [(_q(a, fps), _q(b, fps), vel) for a, b, acao, vel in resolvidos if acao == "acelerar"]
    novos, secas, velocidades = [], set(), {}
    seca_proximo = False
    for (q, n), emenda in zip(trechos, emendas):
        fim_q, pos = q + n, q
        pedacos = []
        for a, b, vel in acel:
            a, b = max(a, pos), min(b, fim_q)
            if b - a < 2:
                continue
            if a > pos:
                pedacos.append((pos, a - pos, 1.0))
            pedacos.append((a, b - a, vel))
            pos = b
        if fim_q > pos:
            pedacos.append((pos, fim_q - pos, 1.0))
        for k, (pq, pn, vel) in enumerate(pedacos):
            if seca_proximo or k > 0:  # emenda de corte pequeno do Auto-Edit, ou troca de velocidade
                secas.add(len(novos))
            if vel != 1.0:
                velocidades[len(novos)] = vel
            novos.append((pq, pn))
            seca_proximo = False
        if emenda:
            quem, segundos = emenda
            seca_proximo = quem == "auto" and (segundos < grande or fade_grande <= 0)
    return novos, secas, velocidades


def momentos_para_manter(dados: dict) -> list:
    """[(a, b)] dos momentos que o Claude mandou manter (sem fala, mas importantes): nunca saem nas pausas."""
    out = []
    for m in dados.get("manter") or []:
        try:
            a, b = ler_tempo(m["inicio"]), ler_tempo(m["fim"])
        except (KeyError, TypeError, ValueError):
            continue
        if b > a:
            out.append((a, b))
    return out


def _cortar_pausas(trechos: list, dados: dict, fps: Fraction, palavras, cfg: dict, acao) -> tuple:
    """Tira as pausas sem fala de dentro de cada trecho que fica. Devolve (trechos, secas, info)."""
    from videos_longos import pausas

    info = {"n": 0, "segundos": 0.0}
    if not palavras or not trechos or not pausas.ligado(cfg, dados):
        return trechos, set(), info
    manter = momentos_para_manter(dados)
    novos, secas = [], set()
    for q, n in trechos:
        fim_q = q + n
        cortes = pausas.pausas_para_cortar(palavras, float(q / fps), float(fim_q / fps), cfg, acao or [], manter)
        pos, depois_de_pausa = q, False
        for a, b in cortes:
            qa, qb = max(pos, _q(a, fps)), min(fim_q, _q(b, fps))
            if qb - qa < 1:
                continue
            if qa > pos:
                if depois_de_pausa:
                    secas.add(len(novos))
                novos.append((pos, qa - pos))
                depois_de_pausa = True  # o proximo pedaco deste trecho comeca num corte seco
            info["n"] += 1
            info["segundos"] += float((qb - qa) / fps)
            pos = qb
        if fim_q > pos:
            if depois_de_pausa:
                secas.add(len(novos))
            novos.append((pos, fim_q - pos))
    info["segundos"] = round(info["segundos"], 1)
    return novos, secas, info


def original_para_editado(t: float, plano: dict) -> float:
    """Tempo do video original -> tempo no episodio editado (soma os trechos mantidos antes + a abertura + o que a costura
    pos no meio: cartoes e recapitulacao). O que foi cortado cai na emenda, antes do cartao dela."""
    fps = plano["fps"]
    q = _q(t, fps)
    soma = Fraction(plano["abertura"][1] if plano["abertura"] else 0)
    velocidades, inseridos = plano.get("velocidades") or {}, plano.get("inseridos") or {}
    for k, (a, n) in enumerate(plano["trechos"]):
        if q <= a:
            break
        soma += inseridos.get(k, 0)
        soma += Fraction(min(n, q - a)) / Fraction(velocidades.get(k, 1)).limit_denominator(100)
    return float(soma / fps)


def capitulos_editados(dados: dict, plano: dict, total: float | None = None):
    """Converte os capitulos para o tempo do episodio e aplica as regras do YouTube.
    total = duracao do video final (com o outro, se tiver). Retorna (lista [(seg, titulo, titulo_en)], avisos)."""
    avisos = []
    total = plano["dur_final"] if total is None else total
    caps = []
    for c in dados.get("capitulos", []):
        t = original_para_editado(ler_tempo(c["inicio"]), plano)
        caps.append([t, str(c.get("titulo", "")).strip(), str(c.get("titulo_en", "") or "").strip()])
    caps.sort(key=lambda c: c[0])
    if not caps:
        return [], ["Sem capítulos."]
    if caps[0][0] > 0:
        caps[0][0] = 0.0  # regra do YouTube: o primeiro capitulo e sempre 0:00
    final = []
    for c in caps:
        if final and c[0] - final[-1][0] < CAPITULO_MIN:
            avisos.append(f'Capítulo "{c[1]}" ficou a menos de 10 s do anterior no episódio e foi tirado.')
            continue
        final.append(c)
    while len(final) > 1 and total - final[-1][0] < CAPITULO_MIN:
        avisos.append(f'Capítulo "{final[-1][1]}" ficou a menos de 10 s do fim e foi tirado.')
        final.pop()
    if len(final) < CAPITULOS_MIN:
        avisos.append(f"Só {len(final)} capítulo(s): o YouTube só mostra capítulos com 3 ou mais.")
    return [tuple(c) for c in final], avisos


def tempo_yt(seg: float) -> str:
    """Formato dos capitulos do YouTube: 0:00, 12:34, 1:02:03."""
    s = int(seg)
    h, m, s = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def metadados_capitulos(caps, total: float, titulo: str = "") -> str:
    """Arquivo FFMETADATA com os capitulos (vao dentro do .mp4)."""

    def esc(t):
        return re.sub(r"([=;#\\\n])", r"\\\1", t)

    L = [";FFMETADATA1"]
    if titulo:
        L.append(f"title={esc(titulo)}")
    for k, (t, tit, _) in enumerate(caps):
        fim = caps[k + 1][0] if k + 1 < len(caps) else total
        L += [
            "",
            "[CHAPTER]",
            "TIMEBASE=1/1000",
            f"START={int(t * 1000)}",
            f"END={int(fim * 1000)}",
            f"title={esc(tit)}",
        ]
    return "\n".join(L) + "\n"


# ================================================================== textos do episodio
def textos_episodio(dados: dict, caps, avisos_caps, arquivo: str, dur_final: float, projeto: str) -> str:
    def p(t):
        return str(t or "").replace("{canal}", CANAL_URL).replace("{link}", CANAL_URL).strip()

    def bloco_caps(en=False):
        return "\n".join(f"{tempo_yt(t)} {(ten or tit) if en else tit}" for t, tit, ten in caps)

    L = [f"TEXTOS DO EPISÓDIO - {projeto}", f"Arquivo: {arquivo}  ({tempo_txt(dur_final)})", ""]
    L += [
        "=" * 70,
        "YOUTUBE - PORTUGUÊS",
        "=" * 70,
        "[Título]",
        p(dados.get("titulo")),
        "",
        "[Descrição] (já com os capítulos)",
        p(dados.get("descricao")),
    ]
    if caps:
        L += ["", "Capítulos:", bloco_caps()]
    L.append("")
    if com_ingles() and (dados.get("titulo_en") or dados.get("descricao_en")):
        L += [
            "=" * 70,
            "YOUTUBE - INGLÊS (YouTube Studio → Idiomas → adicionar tradução)",
            "=" * 70,
            "[Title]",
            p(dados.get("titulo_en")),
            "",
            "[Description] (with chapters)",
            p(dados.get("descricao_en")),
        ]
        if caps:
            L += ["", "Chapters:", bloco_caps(en=True)]
        L.append("")
    opcoes = [o for o in dados.get("opcoes_titulo", []) or [] if str(o).strip()]
    if opcoes:
        L += ["=" * 70, "OPÇÕES DE TÍTULO", "=" * 70] + [f"{k}. {o}" for k, o in enumerate(opcoes, 1)] + [""]
    if dados.get("ideia_miniatura"):
        L += ["=" * 70, "IDEIA DA MINIATURA", "=" * 70, p(dados.get("ideia_miniatura")), ""]
    tags = dados.get("tags") or []
    if tags:
        L += ["=" * 70, "TAGS", "=" * 70, ", ".join(tags) if isinstance(tags, list) else str(tags), ""]
    if avisos_caps:
        L += ["=" * 70, "AVISOS DOS CAPÍTULOS", "=" * 70] + [f"- {a}" for a in avisos_caps] + [""]
    return "\n".join(L)
