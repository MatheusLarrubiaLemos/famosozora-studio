# O QUE FAZER HOJE NO CANAL: a lista curta que abre a tela Canal, do mais urgente para o menos. Junta a fila de publicacao, o
# estoque de Shorts, as series e, se o canal estiver ligado, o que o YouTube diz. Funciona tambem SEM ligar o canal.
# Cada item: {"codigo", "nivel": "agora"|"logo"|"bom", "titulo", "detalhe", "botao", "ir": {"tela" ou "acao"}}
from datetime import timedelta

from nucleo.registro import registrar

ESTOQUE_BAIXO = 3  # Shorts prontos sem data
LONGO_PARADO = 21  # dias sem video longo
SERIE_PARADA = 14  # dias sem episodio novo da serie
LIVE_NOVA = 14  # dias: live mais velha que isso nao cobra o que falta
SERIE_LARGADA = 90  # serie sem episodio ha mais que isso acabou: nao cobra
NUMEROS_VELHOS = 4  # dias


def _dias(n: int) -> str:
    return "1 dia" if n == 1 else f"{n} dias"


def _item(codigo, nivel, titulo, detalhe="", botao="", **ir) -> dict:
    return {"codigo": codigo, "nivel": nivel, "titulo": titulo, "detalhe": detalhe, "botao": botao, "ir": ir}


def _data(texto):
    from publicacao.horario import em_brasilia

    try:
        return em_brasilia(texto)
    except (TypeError, ValueError):
        return None


def do_short(estoque: dict, dias_vazios: list) -> list:
    """Hoje tem Short? E o estoque, da para quantos dias?"""
    prontos, out = estoque["prontos"], []
    if dias_vazios:
        quais = ", ".join(dias_vazios[:3]) + ("..." if len(dias_vazios) > 3 else "")
        nivel = "agora" if dias_vazios[0] in ("hoje", "amanhã") else "logo"
        if prontos:
            out.append(_item("sem_short", nivel, f"Sem Short: {quais}", f"Há {prontos} prontos esperando data."
                             if prontos > 1 else "Há 1 pronto esperando data.", "Marcar os prontos", acao="publicar_todos"))  # fmt: skip
        else:
            out.append(_item("sem_short", nivel, f"Sem Short: {quais}", "Não há nenhum pronto. Escolha os cortes de uma live: "
                             "se nada passar da nota, melhor ficar sem do que publicar um fraco.", "Ver os projetos", tela="shorts"))  # fmt: skip
    if prontos < ESTOQUE_BAIXO and not (dias_vazios and not prontos):
        ate = f" A fila vai até {estoque['ate']}." if estoque.get("ate") else ""
        n = (
            "Nenhum Short pronto"
            if not prontos
            else "Só 1 Short pronto" if prontos == 1 else f"Só {prontos} Shorts prontos"
        )
        out.append(
            _item(
                "estoque",
                "logo",
                f"{n} no estoque",
                f"Um por dia gasta depressa.{ate}",
                "Ver os projetos",
                tela="shorts",
            )
        )
    elif prontos >= ESTOQUE_BAIXO:
        out.append(
            _item("estoque", "bom", f"{prontos} Shorts prontos no estoque", f"Dá para {_dias(prontos)}, um por dia.")
        )
    return out


def do_longo(datas: list, prontos: list, agora) -> list:
    """datas = quando cada video longo foi (ou vai) ao ar; prontos = projetos com episodio gerado e nao publicado."""
    passados, futuros = [d for d in datas if d <= agora], sorted(d for d in datas if d > agora)
    faz = (agora - max(passados)).days if passados else None
    if futuros:
        from publicacao.horario import texto_horario

        return [_item("longo", "bom", f"Próximo vídeo longo: {texto_horario(futuros[0])}")]
    if prontos:
        nome = f"“{prontos[0]}”" + (f" e mais {len(prontos) - 1}" if len(prontos) > 1 else "")
        nivel = "agora" if faz is None or faz >= LONGO_PARADO else "logo"
        detalhe = f"O último vídeo longo saiu há {_dias(faz)}." if faz else ""
        return [
            _item(
                "longo",
                nivel,
                f"Vídeo longo pronto para publicar: {nome}",
                detalhe,
                "Ver a publicação",
                tela="publicacao",
            )
        ]
    if faz is not None and faz >= LONGO_PARADO:
        return [_item("longo", "agora", f"{_dias(faz).capitalize()} sem vídeo longo", "Nada pronto e nada marcado. Uma live já "
                      "transcrita vira episódio mais depressa.", "Ver os vídeos longos", tela="longos")]  # fmt: skip
    return []


def das_series(series: dict, ultimos: dict, marcadas: set, agora) -> list:
    """series = publicacao/series.todas(); ultimos = {serie: data do ultimo episodio}; marcadas = as que ja tem um na fila."""
    from publicacao.series import nome_do_dia

    out = []
    for nome, s in series.items():
        ultimo = ultimos.get(nome)
        parada = (agora - ultimo).days if ultimo else None
        if nome in marcadas or parada is None or not SERIE_PARADA <= parada < SERIE_LARGADA:
            continue
        numero, dia = int(s.get("episodio") or 0) + 1, s.get("dia")
        fixo = f" Ela sai toda {nome_do_dia(dia)}." if isinstance(dia, int) and dia < 5 else (
            f" Ela sai todo {nome_do_dia(dia)}." if isinstance(dia, int) else "")  # fmt: skip
        out.append(_item("serie", "logo", f"{nome}: {_dias(parada)} sem episódio", f"O próximo é o #{numero}.{fixo}",
                         "Ver os vídeos longos", tela="longos"))  # fmt: skip
    return out


def titulos_iguais(videos: list) -> list:
    """Tres lives (ou longos) seguidas com o mesmo titulo: quem ve a lista acha que e a mesma, e a busca nao acha o jogo."""
    import re

    out = []
    for formato, nome in (("live", "lives"), ("longo", "vídeos longos")):
        titulos = [re.sub(r"[\W\d_]+", " ", v["titulo"]).strip().lower() for v in videos if v["formato"] == formato][:3]
        if len(titulos) == 3 and titulos[0] and len(set(titulos)) == 1:
            out.append(_item("titulo_igual", "logo", f"As últimas 3 {nome} têm o mesmo título" if formato == "live" else
                             f"Os últimos 3 {nome} têm o mesmo título", "Ponha o jogo e o desafio do dia: é o que faz a pessoa "
                             "clicar e a busca achar."))  # fmt: skip
    return out


def lista(situacao: dict | None = None) -> list:
    """Tudo junto, lendo a fila, o estoque e os numeros guardados. Uma parte que falhe nao derruba as outras."""
    from publicacao import fila, relacionado, semana, series
    from publicacao.horario import agora as relogio
    from publicacao.ordem_shorts import estoque

    agora, itens, out = relogio(), fila.itens(), []

    def juntar(nome, fazer):
        try:
            out.extend(fazer())
        except Exception as e:  # noqa: BLE001 (a lista ajuda; nunca pode impedir a tela de abrir)
            registrar(f"tela Canal: não consegui montar a parte “{nome}”", e)

    juntar("Shorts", lambda: do_short(estoque(), [d["rotulo"] for d in semana.dias_da_semana() if not d["shorts"]]))
    longos = [i for i in itens if i["tipo"] != "short" and i["status"] != "erro"]
    canal = _do_canal() if situacao and situacao.get("ligado") else []
    juntar("vídeo longo", lambda: do_longo(_datas(longos, canal), _longos_prontos(), agora))
    juntar("séries", lambda: das_series(series.todas(), *_episodios_das_series(longos, agora), agora))
    juntar("links", lambda: _sem_link(relacionado.pendencias()))
    juntar("depois da live", lambda: _depois_da_live(agora))
    juntar("acabamento", _acabamento)
    juntar("títulos", lambda: titulos_iguais(canal))
    juntar("previsões", lambda: _previsoes(agora))
    if situacao:
        juntar("números", lambda: _numeros(situacao, agora))
        juntar("nota dos Shorts", _aprendizado)
        juntar("descrições", _descricoes)
    ordem = {"agora": 0, "logo": 1, "bom": 2}
    return sorted(out, key=lambda i: ordem[i["nivel"]])


def _previsoes(agora) -> list:
    """Os videos previstos na janela "Que jogo gravar" que ja tem 28 dias e ninguem disse como foram."""
    from canal import jogos

    todas = jogos.ler()["previsoes"]
    prontas = jogos.esperando(todas, jogos.do_canal(todas), agora.date())
    if not prontas:
        sem = jogos.sem_video(todas, agora.date())
        if not sem:
            return []
        return [_item("previsao", "bom", f"O vídeo de {sem[0]['jogo']} já saiu?", "Você disse que ia gravar. Ponha o link e a data para a "
                      "nota ser conferida, ou tire da lista.", "Abrir", acao="jogos")]  # fmt: skip
    return [_item("previsao", "bom", f"Como foi o vídeo de {prontas[0]['jogo']}?", "Já passaram 28 dias. Sua resposta mostra se a "
                  "nota do jogo acerta.", "Responder", acao="jogos")]  # fmt: skip


def _aprendizado() -> list:
    from canal import aprender, comparar

    if not comparar.ligadas() or not aprender.dos_shorts()["sugestao"]:
        return []
    return [_item("aprendizado", "logo", "O Studio tem uma sugestão para a nota dos Shorts", "Ela saiu dos números dos seus Shorts. "
                  "Só muda se você aceitar, e dá para desfazer.", "Ver a sugestão", acao="aprendido")]  # fmt: skip


def _depois_da_live(agora) -> list:
    """A live mais nova que ainda tem coisa a fazer: a fila pronta dela (episodio e Shorts)."""
    from nucleo.projetos import listar_projetos
    from publicacao import pacote_live

    novas = []
    for i in listar_projetos():
        try:
            quando = (i["pasta"] / "transcricao.json").stat().st_mtime
        except OSError:
            continue
        if agora.timestamp() - quando < LIVE_NOVA * 86400:
            novas.append((quando, i))
    faltam = pacote_live.depois_da_live([i for _q, i in sorted(novas, key=lambda x: -x[0])])
    if not faltam:
        return []
    f = faltam[0]
    outras = f" Mais {len(faltam) - 1} live(s) também têm o que fazer." if len(faltam) > 1 else ""
    return [_item("depois_da_live", "logo", f"Live “{f['projeto']}”: falta {' e '.join(f['falta'])}", outras.strip(),
                  "Ver os vídeos longos" if f["tela"] == "longos" else "Ver os Shorts", tela=f["tela"])]  # fmt: skip


def _acabamento() -> list:
    from publicacao import acabamento

    p = acabamento.pendencias()
    if not p:
        return []
    return [_item("acabamento", "logo", f"{len(p)} vídeos longos sem o acabamento" if len(p) > 1 else f"“{p[0]['titulo'][:60]}” está sem "
                  "o acabamento", "Tela final e teste de thumbs: o YouTube só deixa fazer no site dele.", "Ver o que falta",
                  acao="acabamento")]  # fmt: skip


def _descricoes() -> list:
    from canal import corrigir

    n = len(corrigir.propostas())
    if not n:
        return []
    return [_item("descricoes", "logo", f"{n} descrições para arrumar" if n > 1 else "1 descrição para arrumar",
                  "Erro de português, link do próximo episódio ou frase que fala mal do vídeo. Só muda o que você marcar.",
                  "Ver a lista", acao="correcoes")]  # fmt: skip


def _do_canal() -> list:
    from canal import videos

    return videos.guardados()["videos"]


def _datas(longos: list, canal: list) -> list:
    """Quando cada video longo foi ou vai ao ar: pela fila e, com o canal ligado, tambem os que nao sairam do Studio."""
    from canal.videos import quando
    from publicacao.horario import em_brasilia

    datas = [d for d in (_data(i.get("horario")) for i in longos) if d]
    do_youtube = (quando(v["no_ar"] or v["vai_ao_ar"]) for v in canal if v["formato"] == "longo")
    return datas + [em_brasilia(d) for d in do_youtube if d]


def _longos_prontos() -> list:
    from nucleo.projetos import listar_projetos

    return [p["nome"] for p in listar_projetos() if p.get("proximo_longo") == "publicar"]


def _episodios_das_series(longos: list, agora) -> tuple:
    """({serie: data do ultimo episodio no ar}, {series com episodio marcado para depois})."""
    ultimos, marcadas = {}, set()
    for i in longos:
        nome = str((i.get("serie") or {}).get("nome") or "") if isinstance(i.get("serie"), dict) else ""
        quando = _data(i.get("horario"))
        if not nome or not quando:
            continue
        if quando > agora - timedelta(minutes=1):
            marcadas.add(nome)
        else:
            ultimos[nome] = max(quando, ultimos.get(nome, quando))
    return ultimos, marcadas


def _sem_link(pendentes: list) -> list:
    from publicacao.relacionado import NO_AR

    n = sum(p["estado"] == NO_AR and not p["pedido_em"] for p in pendentes)
    if not n:
        return []
    return [_item("sem_link", "logo", f"{n} Shorts sem o link do vídeo longo" if n > 1 else "1 Short sem o link do vídeo longo",
                  "O “Vídeo relacionado” é o único link que leva do Short para o vídeo longo.", "Ligar agora", acao="relacionados")]  # fmt: skip


def _numeros(situacao: dict, agora) -> list:
    from canal import videos

    if situacao.get("problema"):
        return [
            _item(
                "ligar",
                "agora",
                "O YouTube pediu para entrar de novo",
                situacao["problema"],
                "Entrar",
                acao="canal_ligar",
            )
        ]
    if not situacao.get("ligado"):
        return []
    lido = videos.quando(videos.guardados()["atualizado_em"])
    if lido is None:
        return [
            _item(
                "atualizar",
                "agora",
                "Buscar os números do canal",
                "A primeira vez demora alguns minutos.",
                "Buscar",
                acao="canal_atualizar",
            )
        ]
    velho = (agora - lido).days
    if velho < NUMEROS_VELHOS:
        return []
    return [
        _item(
            "atualizar",
            "logo",
            f"Os números do canal são de {_dias(velho)} atrás",
            "",
            "Atualizar",
            acao="canal_atualizar",
        )
    ]
