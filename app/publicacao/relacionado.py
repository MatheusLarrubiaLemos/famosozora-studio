# VIDEO RELACIONADO dos Shorts: o unico link clicavel que leva de um Short para o video longo (o link escrito na
# descricao de um Short nao abre). O YouTube nao deixa um programa preencher esse campo (nao existe na API dele) e so
# aceita um video que ja esta no ar (publico ou nao listado). Por isso:
#   - no pedido de publicacao (pacote.py), o Short cujo video longo JA ESTA no ar sai com o campo preenchido;
#   - os outros viram PENDENCIA: a tela Publicacao mostra quantos faltam (os Shorts antigos tambem) e, quando o longo
#     entra no ar, manda ao Claude um pedido curto SO com os Shorts que voce marcar.
# O que ja foi feito fica em <pasta de trabalho>\configuracoes\videos_relacionados.json, pelo codigo do Short no
# YouTube (continua valendo depois de limpar a fila ou excluir o projeto):
#   {"versao": 1, "shorts": {codigo: {"situacao": "feito"|"dispensado", "alvo": link escolhido por voce,
#    "motivo": por que o Claude nao conseguiu, "pedido_em": quando foi pedido}},
#    "pedidos": [{"resultado": arquivo que o Claude grava, "quando": ..., "shorts": [codigos sem resposta]}]}
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path

from nucleo.comum import LINK_DO_LONGO, gravar_json, ler_json
from publicacao import fila
from publicacao.horario import agora, em_brasilia, iso, texto_horario

VERSAO = 1
FEITO, DISPENSADO = "feito", "dispensado"
NO_AR, VAI_SAIR, SEM_LONGO = "no_ar", "vai_sair", "sem_longo"  # o video longo do Short: ja da, ainda nao, nao sei qual
ESPERAR_PEDIDO_DIAS = 3  # pedido sem resposta ha mais tempo que isso: o Short volta a aparecer como "ja da"

_CODIGO = re.compile(r"(?:youtu\.be/|[?&]v=|/shorts/|/live/|/embed/|/video/)([\w-]{11})(?![\w-])")
_trava = threading.RLock()  # a tela e a automacao podem mexer no arquivo ao mesmo tempo


def codigo_do_video(link) -> str:
    """O codigo de 11 letras do video num link do YouTube (youtu.be, watch, shorts, live, Studio), ou ""."""
    achado = _CODIGO.search(str(link or ""))
    return achado.group(1) if achado else ""


# ------------------------------------------------------------------ o que ja foi feito
def arquivo() -> Path:
    return fila.arquivo().with_name("videos_relacionados.json")


def ler() -> dict:
    arq = arquivo()
    dados = ler_json(arq, None)
    if not isinstance(dados, dict):
        if arq.exists():  # arquivo estragado: guarda uma copia e comeca de novo
            arq.replace(arq.with_suffix(".estragado.json"))
        dados = {}
    shorts, pedidos = dados.get("shorts"), dados.get("pedidos")
    return {
        "versao": VERSAO,
        "shorts": (
            {str(k): dict(v) for k, v in shorts.items() if isinstance(v, dict)} if isinstance(shorts, dict) else {}
        ),
        "pedidos": [p for p in pedidos if isinstance(p, dict)] if isinstance(pedidos, list) else [],
    }


def _gravar(dados: dict):
    arq = arquivo()
    arq.parent.mkdir(parents=True, exist_ok=True)
    gravar_json(arq, dados)


def anotar(chaves: list, **campos):
    """Anota o mesmo nestes Shorts. Ficando "feito" ou "dispensado", o pedido e o motivo antigos saem."""
    with _trava:
        dados = ler()
        for chave in chaves:
            nota = dados["shorts"].setdefault(str(chave), {})
            nota.update(campos, quando=iso(agora()))
            if campos.get("situacao"):
                nota.pop("pedido_em", None)
                nota.pop("motivo", None)
        _gravar(dados)


def marcar_itens(itens: list):
    """O Claude ligou o video relacionado na hora de agendar (resultado.json do pacote): estes ja estao prontos."""
    anotar([chave_do_short(do_item(i)) for i in itens], situacao=FEITO)


# ------------------------------------------------------------------ os Shorts que ja foram para o YouTube
def do_item(item: dict) -> dict:
    """Um Short da fila, so com o que interessa aqui."""
    return {"projeto": str(item.get("projeto") or ""), "n": item.get("n"),
            "arquivo": Path(str(item.get("video") or "")).name, "titulo": str(item.get("titulo") or ""),
            "link": str(item.get("link") or ""), "horario": str(item.get("horario") or ""),
            "descricao": str(item.get("descricao") or ""), "link_do_longo": item.get("link_do_longo")}  # fmt: skip


def _do_projeto(pasta: Path, s: dict) -> dict:
    """Um Short do publicacao.json do projeto (vale tambem para os antigos, que ja sairam da fila)."""
    yt = (s.get("textos") or {}).get("youtube") or {}
    arq = str(s.get("arquivo") or "")
    return {"projeto": pasta.name, "n": s.get("n"), "arquivo": arq,
            "titulo": str(yt.get("titulo") or Path(arq).stem), "link": str(s.get("link_youtube") or ""),
            "horario": str(s.get("agendado_para") or ""), "descricao": str(yt.get("descricao") or "")}  # fmt: skip


def chave_do_short(short: dict) -> str:
    """O codigo do Short no YouTube; sem o link (marcado a mao), o projeto e o arquivo dele."""
    return codigo_do_video(short["link"]) or f"{short['projeto']}/{short['arquivo']}"


class Contexto:
    """O que o Studio sabe dos videos ja mandados: a fila e cada projeto sao lidos uma vez so por conta."""

    def __init__(self, itens: list | None = None, ref: datetime | None = None):
        from nucleo.comum import PASTA_SHORTS

        self.ref = em_brasilia(ref) if ref else agora()
        self.itens = list(itens or []) + fila.itens()
        self.por_id = {i["id"]: i for i in reversed(self.itens) if i.get("id")}
        self.pastas = {}
        if PASTA_SHORTS.is_dir():
            self.pastas = {p.name: p for p in PASTA_SHORTS.iterdir() if (p / "projeto.json").is_file()}
        self._episodios = {}
        self.longos = self._ler_longos()

    def _ler_longos(self) -> dict:
        """{codigo: {"titulo", "horario", "no_ar", "projeto", "id" (do episodio ou do video da serie)}} dos videos longos
        que o Studio agendou."""
        longos = {}
        for pasta in self.pastas.values():
            projeto = ler_json(pasta / "projeto.json", {}) or {}
            if not isinstance(projeto, dict):
                continue
            pub = projeto.get("episodios_publicados")
            videos = list(pub.items()) if isinstance(pub, dict) else []
            for ident, v in [*videos, ("", projeto.get("episodio_publicado"))]:
                codigo = codigo_do_video(v.get("link")) if isinstance(v, dict) else ""
                if codigo and not (longos.get(codigo) or {}).get("id"):
                    longos[codigo] = {"titulo": "", "horario": str(v.get("horario") or ""), "no_ar": False,
                                      "projeto": pasta.name, "id": str(ident)}  # fmt: skip
        for i in self.itens:  # a fila tambem sabe o titulo e se voce marcou como publicado
            codigo = codigo_do_video(i.get("link")) if i.get("tipo") == "longo" else ""
            if codigo:
                antes, ep = longos.get(codigo) or {}, i.get("episodio")
                longos[codigo] = {"titulo": str(i.get("titulo") or ""), "horario": str(i.get("horario") or ""),
                                  "no_ar": i.get("status") == "publicado", "sem_data": i.get("status") in ("erro", "enviando"),
                                  "projeto": str(i.get("projeto") or antes.get("projeto") or ""),
                                  "id": antes.get("id") or str((ep if isinstance(ep, dict) else {}).get("id") or "")}  # fmt: skip
        return longos

    def _link_do_longo(self, short: dict) -> str:
        """O link do video longo do Short; LINK_DO_LONGO = existe, mas ainda nao esta no YouTube; "" = nao sei."""
        from publicacao.rascunhos import episodios_da_live, link_dos_shorts

        junto = self.por_id.get(short.get("link_do_longo"))
        if junto:  # saiu junto com o video longo: e ele
            return junto.get("link") or LINK_DO_LONGO
        pasta = self.pastas.get(short["projeto"])
        if pasta:
            if pasta not in self._episodios:
                self._episodios[pasta] = episodios_da_live(pasta)
            link = link_dos_shorts(pasta, short.get("n"), self._episodios[pasta])
            if codigo_do_video(link) or link == LINK_DO_LONGO:
                return link
        codigo = codigo_do_video(short["descricao"])  # projeto excluido: o link que foi na descricao
        return f"https://youtu.be/{codigo}" if codigo else ""

    def alvo(self, short: dict, escolhido: str = "") -> dict:
        """Para onde este Short deve levar: {"link", "titulo", "estado", "espera"}. estado: NO_AR (da para ligar agora),
        VAI_SAIR (o YouTube so aceita video que ja esta no ar: "espera" diz quando) ou SEM_LONGO (nao sei qual e)."""
        link = escolhido or self._link_do_longo(short)
        codigo = codigo_do_video(link)
        if link == LINK_DO_LONGO:
            return {"link": "", "titulo": "", "estado": VAI_SAIR, "espera": "o vídeo longo ainda não foi publicado"}
        if not codigo or codigo == codigo_do_video(short["link"]):
            return {"link": "", "titulo": "", "estado": SEM_LONGO, "espera": "não sei qual é o vídeo longo: escolha um"}
        longo = self.longos.get(codigo) or {}  # link posto a mao: o Studio nao sabe a data, entao vale como no ar
        espera = ""
        if longo.get("sem_data"):  # enviado pelo Studio, mas ainda privado e sem data
            espera = "o vídeo longo ainda não tem data no YouTube"
        elif longo.get("horario") and not longo["no_ar"]:
            try:
                if em_brasilia(longo["horario"]) > self.ref:
                    espera = f"o vídeo longo entra no ar {texto_horario(longo['horario'])}"
            except (TypeError, ValueError):
                pass  # data estragada: vale como no ar (se nao estiver, o Claude anota que faltou)
        return {"link": f"https://youtu.be/{codigo}", "titulo": longo.get("titulo") or "",
                "estado": VAI_SAIR if espera else NO_AR, "espera": espera}  # fmt: skip

    def shorts_no_youtube(self) -> list:
        """Os Shorts agendados ou no ar: os da fila (o mais novo primeiro) e os dos projetos, sem repetir."""
        da_fila = [i for i in self.itens if i.get("tipo") == "short" and i.get("status") in ("agendado", "publicado")]
        achados = [do_item(i) for i in sorted(da_fila, key=lambda i: str(i.get("horario") or ""), reverse=True)]
        for pasta in self.pastas.values():
            pub = ler_json(pasta / "prontos" / "publicacao.json", {}) or {}
            for s in (pub.get("shorts") or []) if isinstance(pub, dict) else []:
                if isinstance(s, dict) and (s.get("postado") or {}).get("youtube"):
                    achados.append(_do_projeto(pasta, s))
        vistos, saida = set(), []
        for s in achados:
            nomes = {chave_do_short(s), f"{s['projeto']}/{s['arquivo']}"}
            if not nomes & vistos:
                saida.append(s)
            vistos |= nomes
        return saida


# ------------------------------------------------------------------ as pendencias
def pendencias(ref: datetime | None = None) -> list:
    """Os Shorts que ja foram para o YouTube e ainda estao sem o video relacionado: primeiro os que ja dao para ligar,
    depois os que esperam o video longo; em cada grupo, o mais novo primeiro."""
    contexto, notas, saida = Contexto(ref=ref), ler()["shorts"], []
    for s in contexto.shorts_no_youtube():
        chave = chave_do_short(s)
        nota = {**notas.get(f"{s['projeto']}/{s['arquivo']}", {}), **notas.get(chave, {})}
        if nota.get("situacao") in (FEITO, DISPENSADO):
            continue
        alvo = contexto.alvo(s, str(nota.get("alvo") or ""))
        saida.append({"chave": chave, "titulo": s["titulo"], "link": s["link"], "projeto": s["projeto"],
                      "horario": s["horario"], "alvo": alvo["link"], "alvo_titulo": alvo["titulo"],
                      "estado": alvo["estado"], "espera": alvo["espera"], "pedido_em": str(nota.get("pedido_em") or ""),
                      "motivo": str(nota.get("motivo") or "")})  # fmt: skip
    saida.sort(key=lambda p: p["horario"], reverse=True)
    saida.sort(key=lambda p: (NO_AR, VAI_SAIR, SEM_LONGO).index(p["estado"]))
    return saida


def frase_da_revisao(item: dict, contexto: Contexto, direto: bool = False) -> str:
    """O que a tela de revisao diz de um Short antes do Confirmar. direto: o Studio envia pela API, que nao tem esse campo."""
    alvo = contexto.alvo(do_item(item))
    if alvo["estado"] == NO_AR:
        nome = f"“{alvo['titulo']}”" if alvo["titulo"] else alvo["link"]
        if direto:
            return f"Vídeo relacionado: o envio direto não preenche. A tela Publicação lembra de ligar este Short a {nome}."
        return f"Vídeo relacionado: ao agendar, o Claude liga este Short a {nome}."
    if alvo["estado"] == VAI_SAIR:
        return ("Vídeo relacionado: o YouTube só aceita vídeo que já está no ar. Quando o longo sair, a tela "
                "Publicação lembra de ligar este Short a ele.")  # fmt: skip
    return "Vídeo relacionado: nenhum (este projeto não tem vídeo longo no YouTube)."


# ------------------------------------------------------------------ o pedido curto (so os que voce marcou)
def texto_pedido(escolhidos: list, resultado: Path) -> str:
    """O pedido para o Claude preencher so o campo "Video relacionado" destes Shorts no YouTube Studio."""
    partes = [
        "Claude, preencha o campo 'Vídeo relacionado' destes Shorts do meu canal do YouTube (FamosoZora) pelo YouTube "
        "Studio, usando o Chrome (Claude in Chrome). Eu já estou logado no canal e já aprovei cada um da lista.",
        "",
        "MUDE SÓ ESSE CAMPO: não mexa no título, na descrição, na data, na visibilidade nem em nenhum outro vídeo.",
        "",
        "Para CADA Short da lista, um por um:",
        "1. Abra a página dele no YouTube Studio e confira se o título é o da lista. Se não for, não mude nada: anote "
        "\"falta\" com o motivo e siga para o próximo.",
        "2. Nos detalhes do Short, em 'Vídeo relacionado', escolha o vídeo indicado (procure pelo título; o link diz "
        "qual é). Antes de confirmar, confira se é ele mesmo.",
        "3. Salve e confira se ficou salvo.",
        "4. Se o campo não aparecer, ou se o vídeo não estiver entre os que o YouTube oferece (ele só oferece vídeo "
        "público ou não listado), NÃO escolha outro no lugar: anote \"falta\" com o motivo.",
        f"5. A cada Short, grave de novo o arquivo {resultado} com TODOS os que você já olhou, assim:",
        '   {"shorts": [{"id": "ID DO SHORT", "situacao": "feito"}, '
        '{"id": "OUTRO ID", "situacao": "falta", "motivo": "o que aconteceu"}]}',
        "",
        "Os Shorts:",
    ]  # fmt: skip
    for k, p in enumerate(escolhidos, 1):
        codigo = codigo_do_video(p["link"])
        partes += [
            "",
            f"===== SHORT {k} de {len(escolhidos)} =====",
            f"ID: {p['chave']}",
            f"Título: {p['titulo']}",
            (
                f"Página no YouTube Studio: https://studio.youtube.com/video/{codigo}/edit"
                if codigo
                else "Página no YouTube Studio: não tenho o link; em Conteúdo > Shorts, procure pelo título."
            ),
            f"Vídeo relacionado: {p['alvo_titulo'] + ' · ' if p['alvo_titulo'] else ''}{p['alvo']}",
        ]
    partes += ["", "No fim, me diga em português quais deram certo e quais não."]
    return "\n".join(partes)


def mandar(chaves: list, copiar=None, so_arquivo: bool = False) -> dict:
    """Pede ao Claude para ligar SO estes Shorts (os que voce marcou na lista). copiar(texto) poe o texto na area de
    transferencia; so_arquivo=True (automacao) so grava o pedido. Devolve {"pedido", "quantos", "aviso", "texto"}.
    Da ValueError se nenhum deles pode ser ligado agora e RuntimeError se nao achar o Claude."""
    from publicacao import claude_pc
    from publicacao.pacote import pasta_pacotes

    querem = {str(c) for c in chaves}
    escolhidos = [p for p in pendencias() if p["chave"] in querem and p["estado"] == NO_AR]
    if not escolhidos:
        raise ValueError("Nenhum desses Shorts pode ser ligado agora: o vídeo longo precisa estar no ar.")
    quando = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    destino = pasta_pacotes()
    destino.mkdir(parents=True, exist_ok=True)
    resultado, pedido = destino / f"relacionado_{quando}.json", destino / f"pedido_relacionado_{quando}.txt"
    texto = texto_pedido(escolhidos, resultado)
    pedido.write_text(texto, encoding="utf-8")
    aviso = claude_pc.abrir_pedido(pedido, texto, copiar, so_arquivo)
    ids = [p["chave"] for p in escolhidos]
    with _trava:
        dados = ler()
        hora = iso(agora())
        dados["pedidos"].append({"resultado": str(resultado), "quando": hora, "shorts": ids})
        for chave in ids:
            nota = dados["shorts"].setdefault(chave, {})
            nota["pedido_em"] = hora
            nota.pop("motivo", None)
        _gravar(dados)
    return {"pedido": pedido, "quantos": len(ids), "aviso": aviso, "texto": texto}


def ler_resultados(ref: datetime | None = None) -> dict:
    """Le o que o Claude ja anotou nos pedidos mandados: {"feitos": quantos ficaram prontos agora, "faltas": quantos ele
    nao conseguiu}. Pedido sem resposta ha dias deixa de ser esperado (o Short volta para a lista)."""
    feitos = faltas = 0
    with _trava:
        dados = ler()
        if not dados["pedidos"]:
            return {"feitos": 0, "faltas": 0}
        ref = em_brasilia(ref) if ref else agora()
        ficam, mudou = [], False
        for pedido in dados["pedidos"]:
            r = ler_json(Path(str(pedido.get("resultado") or "")), {})
            linhas = r.get("shorts") if isinstance(r, dict) else None
            respostas = {str(x.get("id")): x for x in linhas or [] if isinstance(x, dict)}
            sem_resposta = []
            for chave in pedido.get("shorts") or []:
                resposta, nota = respostas.get(chave), dados["shorts"].setdefault(chave, {})
                if resposta is None:
                    sem_resposta.append(chave)
                    continue
                mudou = True
                nota.pop("pedido_em", None)
                if nota.get("situacao") == FEITO:
                    continue
                if str(resposta.get("situacao") or "").strip().lower() == FEITO:
                    nota.update(situacao=FEITO, quando=iso(ref))
                    nota.pop("motivo", None)
                    feitos += 1
                else:
                    nota["motivo"] = str(resposta.get("motivo") or "o Claude não conseguiu")[:200]
                    faltas += 1
            try:
                velho = ref - em_brasilia(pedido.get("quando")) > timedelta(days=ESPERAR_PEDIDO_DIAS)
            except (TypeError, ValueError):
                velho = True
            if sem_resposta and not velho:
                ficam.append({**pedido, "shorts": sem_resposta})
                continue
            mudou = True
            for chave in sem_resposta:
                dados["shorts"][chave].pop("pedido_em", None)
        if mudou:
            dados["pedidos"] = ficam
            _gravar(dados)
    return {"feitos": feitos, "faltas": faltas}
