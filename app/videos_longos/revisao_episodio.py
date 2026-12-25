# REVISAO DO EPISODIO (1.23.0): o que o dono ve e decide ANTES de gerar o episodio de uma live: as conversas que vao sair (e
# as que podem sair), os cartoes, a recapitulacao, os efeitos e os avisos. O plano e o mesmo da geracao (editar_episodio.py),
# e cada decisao vai para o edicao.json, no lugar que o editor e a geracao ja leem.
# Aqui so contas: nada de tela nem de ffmpeg (so le o tamanho do video). A tela e interface_web/episodio.py + web/episodio.js.
import math
from bisect import bisect_left
from itertools import accumulate
from pathlib import Path

from autoedit import bordas, papeis
from autoedit import trechos as tr
from nucleo.comum import carregar_config, ler_json, ler_tempo, tempo_txt
from videos_longos import costura, recapitulacao

VALE_A_PENA = 7  # conversa com interesse daqui para cima saindo do video vira aviso
QUASE_NADA = 0.99  # ficou mais que isso da live: provavelmente ninguem editou
FALA_NO_CORTE = 1.0  # sugestao automatica com menos fala que isso e silencio: continua saindo
SOBRA = 1.0  # ate isso de um pedaco "tirado" pode continuar no video (as bordas vao para uma pausa)
PAUSA_PERTO = 0.5  # "Tirar": sem pausa ate isso, o corte comeca (ou acaba) entre duas palavras mesmo
LETRAS_DO_CARTAO = 70
QUASE_TUDO = 0.5  # "Por no video": voltou menos que isto do pedaco, volta ele inteiro
PEDACO_MIN = 3.0  # ajustar as pontas nao deixa um pedaco menor que isto
NOMES = {"conversa": "Conversa", "progresso": "Jogo com fala", "preparacao": "Preparação", "desfecho": "Resultado",
         "contexto": "Contexto", "tempo_morto": "Espera"}  # fmt: skip


class NaoDa(RuntimeError):
    """O que impede a revisao, em portugues, para o dono ler."""


# --------------------------------------------------------------------------- o episodio como ele vai sair


def contexto(pasta: Path, k: int | None = None, cfg: dict | None = None) -> dict:
    """O plano do episodio k (1 = o primeiro) como a geracao vai fazer, com a costura, sem gerar nada."""
    from videos_longos import episodios, pausas, pecas_episodio
    from videos_longos import outro as outro_mod
    from videos_longos import pedido_edicao as pe

    pasta, cfg = Path(pasta), cfg if cfg is not None else carregar_config()
    if not (pasta / "edicao.json").exists():
        raise NaoDa(
            "Esta live ainda não tem edição. Abra ela no editor de vídeo (ele analisa e sugere os cortes sozinho)."
        )
    video, dur = pe.info_video(pasta)
    if not video.is_file():
        raise NaoDa("Não achei o vídeo original desta live. Ele foi movido, renomeado ou apagado?")
    dados, erros, _ = pe.ler_edicao(pasta, dur)
    if erros:
        raise NaoDa("A edição desta live tem problemas:\n- " + "\n- ".join(erros[:6]))
    palavras, acao, falta_medir = pe.carregar_palavras(pasta), None, False
    if pausas.ligado(cfg, dados) and not pe.autoedit_ativo(dados):  # sem o som medido, a geracao mede antes de cortar
        atividade = pausas.atividade_guardada(pasta, video)
        falta_medir = atividade is None
        acao = pausas.momentos_de_acao(atividade, pausas.ajuste(cfg, "episodio_acao_sensibilidade"))
    plano = pe.montar_plano(dados, dur, pe.fps_fracao(video), palavras, cfg, acao=acao)
    lista = episodios.da_edicao(dados, dur)
    k = min(max(1, int(k or 1)), len(lista)) if len(lista) > 1 else None
    ini, fim = (float(lista[k - 1]["inicio"]), float(lista[k - 1]["fim"])) if k else (0.0, float(dur))
    um = episodios.dados_do_episodio(dados, lista, (k or 1) - 1)
    if k:
        plano = pe.restringir(plano, (ini, fim))
    if not plano["trechos"]:
        raise NaoDa(f"O episódio ficou vazio: tudo entre {tempo_txt(ini)} e {tempo_txt(fim)} da live foi cortado.")
    _, tem_outro, texto_outro, certo = outro_mod.situacao(dados.get("incluir_outro", True) is not False)
    if tem_outro:  # o outro entra no fim em velocidade normal, e nada fica por cima da transicao (igual a geracao)
        plano = costura.fim_normal(plano)
    faltou = []
    recap = recapitulacao.obter(pasta, um, cfg, k, lista if k else None, so_guardada=True, avisar=faltou.append, plano=plano,
                                palavras=palavras)  # fmt: skip
    m = costura.material(pasta, video, um, cfg, recap, pecas_episodio.transicao_do_outro(cfg) if tem_outro else 0.0)
    return {"pasta": pasta, "cfg": cfg, "dados": um, "live": dados, "plano": costura.costurar(plano, m), "k": k,
            "episodios": lista, "inicio": ini, "fim": fim, "leitura": m["leitura"], "palavras": m["palavras"],
            "duracao": float(dur), "falta_medir": falta_medir, "sem_recapitulacao": " ".join(faltou).replace("[AVISO] ", ""),
            "sem_outro": "" if certo else texto_outro.replace("⚠", "").strip()}  # fmt: skip


def o_que_sai(ctx: dict) -> list:
    """[(inicio, fim)] da live que nao entra neste episodio."""
    plano, pos, out = ctx["plano"], ctx["inicio"], []
    for q, n in plano.get("trechos_base") or plano["trechos"]:
        a, b = float(q / plano["fps"]), float((q + n) / plano["fps"])
        if a - pos > 0.1:
            out.append((pos, a))
        pos = b
    if ctx["fim"] - pos > 0.1:
        out.append((pos, ctx["fim"]))
    return out


# --------------------------------------------------------------------------- o que a tela mostra


class _Motivos:
    """Por que cada pedaco sai (ligados) ou e so sugestao (desligados): os cortes do Claude e os trechos do editor."""

    def __init__(self, live: dict, ligados: bool):
        self.lista = [(ler_tempo(c["inicio"]), ler_tempo(c["fim"]), str(c.get("motivo") or ""))
                      for c in live.get("cortes") or [] if (c.get("ativo", True) is not False) == ligados]  # fmt: skip
        self.lista += [(t["inicio"], t["fim"], str(t.get("nota") or tr.NOMES_MOTIVO.get(t["motivo"], "")))
                       for t in live.get("trechos") or [] if t["acao"] == ("cortar" if ligados else "manter")]  # fmt: skip
        self.lista.sort()
        self._inicios = [a for a, _, _ in self.lista]
        self._maior = max((b - a for a, b, _ in self.lista), default=0.0)

    def de(self, a: float, b: float) -> str:
        """O motivo do corte que mais cobre [a, b)."""
        melhor, texto = 0.0, ""
        for x, y, t in self.lista[bisect_left(self._inicios, a - self._maior) : bisect_left(self._inicios, b)]:
            if t and min(b, y) - max(a, x) > melhor:
                melhor, texto = min(b, y) - max(a, x), t
        return texto


def _item(c: dict, motivos: _Motivos) -> dict:
    return {"inicio": c["inicio"], "fim": c["fim"], "segundos": c["segundos"], "fala": c["fala"],
            "tipo": NOMES.get(c["papel"], "Fala"), "resumo": c["resumo"] or motivos.de(c["inicio"], c["fim"]),
            "texto": c["texto"], "interesse": c["interesse"]}  # fmt: skip


def _cortes_do_claude(ctx: dict) -> list:
    """Todos os cortes da edicao do Claude, ligados ou nao, com ou sem conversa dentro (o que a janela "Trechos que saem" do
    Studio de antes mostrava)."""
    out = []
    for c in papeis._em_segundos(ctx["live"].get("cortes")):
        a, b = max(ctx["inicio"], c["inicio"]), min(ctx["fim"], c["fim"])
        if b - a > 0.1:
            out.append({"inicio": a, "fim": b, "segundos": round(b - a, 1), "motivo": str(c.get("motivo") or ""),
                        "ligado": c.get("ativo", True) is not False})  # fmt: skip
    return out


def _podem_sair(ctx: dict, tirados: papeis.Tirados, desligados: _Motivos) -> list:
    """O que FICA no episodio, mas e sugestao desligada (papo sem interesse) ou algo que o dono mandou manter. "segundos" =
    quanto o video encurta se ele sair (as pausas la de dentro ja podem ter saido)."""
    faixas = [(max(ctx["inicio"], a), min(ctx["fim"], b)) for a, b, _ in desligados.lista]
    achadas = papeis.conversas_que_saem([(a, b) for a, b in faixas if b > a], ctx["palavras"], ctx["leitura"])
    out = []
    for c in sorted(achadas["conversas"] + achadas["outras"], key=lambda c: c["inicio"]):
        ficam = tirados.ficam(c["inicio"], c["fim"])
        if ficam >= papeis.FALA_MINIMA:
            out.append({**c, "segundos": round(ficam, 1)})
    return out


def _pausas(ctx: dict) -> dict:
    """As pausas sem fala e sem acao que o Studio tira sozinho. valem = False: a analise do editor ja cuida delas."""
    from videos_longos import pausas
    from videos_longos.pedido_edicao import autoedit_ativo

    tiradas = ctx["plano"].get("pausas") or {}
    return {"n": int(tiradas.get("n") or 0), "segundos": round(float(tiradas.get("segundos") or 0), 1),
            "ligadas": pausas.ligado(ctx["cfg"], ctx["live"]), "valem": not autoedit_ativo(ctx["live"])}  # fmt: skip


OUVIDOS = {"risada": "risada", "grito": "grito", "susto": "susto", "comemoracao": "comemoração"}  # o que o Studio ouviu


def _efeitos(ctx: dict) -> list:
    from nucleo import efeitos_video

    nomes = efeitos_video.catalogo()["efeitos"]
    fora = [float(t) for t in costura.escolhas_do_dono(ctx["dados"]).get("efeitos_fora") or []]
    todos = [(e["tempo"], e["tipo"], e.get("prova", ""), True, e.get("ouvido", "")) for e in ctx["plano"].get("efeitos") or []]
    if ctx["plano"].get("cheia"):  # melhores momentos: a costura ja separou os que o dono desligou
        todos += [(e["tempo"], e["tipo"], e["prova"], False, e["ouvido"]) for e in ctx["plano"].get("efeitos_desligados") or []]
        fora = []
    todos += [(e["tempo"], e["tipo"], e.get("prova", ""), False, "") for e in ctx["leitura"].get("efeitos") or []
              if ctx["inicio"] <= e["tempo"] < ctx["fim"] and any(abs(e["tempo"] - t) <= costura.DO_DONO for t in fora)]  # fmt: skip
    return [{"tempo": t, "nome": (nomes.get(tipo) or {}).get("nome", tipo), "prova": prova, "ligado": ligado,
             "ouvido": OUVIDOS.get(ouvido, "")} for t, tipo, prova, ligado, ouvido in sorted(todos)]  # fmt: skip


def _recapitulacao(ctx: dict) -> dict:
    """Como esta a recapitulacao deste episodio: se entra, por que ajuda, de qual anterior e as falas ja escolhidas."""
    pasta, um, k, lista = ctx["pasta"], ctx["dados"], ctx["k"], ctx["episodios"]
    entra, por_que = recapitulacao.precisa(um, ctx["leitura"], ctx["cfg"], k, (ctx["inicio"], ctx["fim"]), ctx["plano"],
                                           ctx["palavras"])  # fmt: skip
    quer, escolhido = costura.escolha_da_recapitulacao(um)
    ant = recapitulacao.anterior(pasta, um, k, lista if k else None)
    fora = recapitulacao.por_que_fora(um, ctx["leitura"], ctx["cfg"], k, ctx["plano"]) if por_que and not entra else ""
    no_video = ctx["plano"].get("recap") or {}
    d = {"entra": entra, "fora": fora, "escolha": quer, "por_que": por_que, "anterior": None, "escolhido": escolhido,
         "montada": False, "clipes": [], "aviso": ctx["sem_recapitulacao"], "da_mesma_live": bool(k and k > 1),
         "no_video": bool(no_video.get("clipes")), "na_abertura": no_video.get("antes_de") == 0}  # fmt: skip
    if not ant:
        return d
    d["anterior"] = {"nome": ant["nome"], "titulo": ant["titulo"]}
    pronta = recapitulacao.guardadas(pasta).get(str(um.get("episodio_id") or ""))
    if pronta and recapitulacao.vale(pronta, ant, por_que):
        video = str((ler_json(ant["pasta"] / "projeto.json", {}) or {}).get("video") or "")
        d.update(montada=True, aviso=str(pronta.get("aviso") or "") or d["aviso"], clipes=[
            {"inicio": c["a"], "fim": c["b"], "frase": c["frase"], "por_que": c.get("por_que", ""), "video": video}
            for c in pronta["clipes"]])  # fmt: skip
    return d


def _avisos(ctx: dict, saem: list, conversas: list, so_momentos: bool) -> list:
    """[{"texto", "botao": {"texto", "inicio", "fim"} | None}]: o que vale olhar antes de gerar."""
    out, plano, leitura = [], ctx["plano"], ctx["leitura"]
    if plano["dur_final"] >= QUASE_NADA * (ctx["fim"] - ctx["inicio"]):
        out.append({"texto": "Quase nada vai sair: o episódio fica do tamanho da live. Se não era isso, abra o editor e "
                             "analise a live para o Studio sugerir os cortes."})  # fmt: skip
    for f in [] if so_momentos else papeis.desfechos_sem_preparacao(saem, leitura):
        d, p = f["desfecho"], f["preparacao"]
        if not (ctx["inicio"] <= d["inicio"] < ctx["fim"] and p["fim"] > ctx["inicio"] + 1):
            continue
        a = max(ctx["inicio"], p["inicio"], p["fim"] - papeis.PREPARACAO_GUARDA)
        out.append({"texto": f"“{d['resumo']}” fica no vídeo, mas o que explica isso saiu: “{p['resumo']}”.",
                    "botao": {"texto": "Devolver a explicação", "inicio": a, "fim": p["fim"]}})  # fmt: skip
    for c in conversas:
        if c["papel"] == "conversa" and (c["interesse"] or 0) >= VALE_A_PENA:
            out.append({"texto": f"Uma conversa que parece boa vai sair: “{c['resumo']}”.",
                        "botao": {"texto": "Manter a conversa", "inicio": c["inicio"], "fim": c["fim"]}})  # fmt: skip
    for a in plano.get("avisos") or []:
        out.append({"texto": a})
        if a == costura.AVISO_INTRO:
            i = costura.introducao_de(ctx["dados"], leitura)
            out[-1]["botao"] = {"texto": "Devolver a introdução", "inicio": float(i["inicio"]), "fim": float(i["fim"])}
    if ctx["sem_outro"]:
        out.append({"texto": ctx["sem_outro"]})
    if ctx["falta_medir"]:
        out.append({"texto": "O tempo final ainda pode aumentar um pouco: na hora de gerar, o Studio mede o som do jogo e não "
                             "corta as pausas que têm ação."})  # fmt: skip
    return [{"botao": None, **a} for a in out]


def mostrar(ctx: dict) -> dict:
    """Tudo o que a tela "Revisar o episodio" mostra."""
    plano, saem = ctx["plano"], papeis.Tirados(o_que_sai(ctx))
    so_momentos = ctx["dados"].get("versao_edicao") in tr.VERSOES_SEM_PROTEGIDOS
    achadas = papeis.conversas_que_saem(saem, ctx["palavras"], ctx["leitura"])
    ligados, desligados = _Motivos(ctx["live"], True), _Motivos(ctx["live"], False)
    podem = [] if so_momentos else _podem_sair(ctx, saem, desligados)
    from videos_longos import pecas_episodio

    return {
        "titulo": str(ctx["dados"].get("titulo") or ""), "episodio": ctx["k"], "so_momentos": so_momentos,
        "episodios": [{"n": n, "titulo": ep.get("titulo") or f"Episódio {n}"} for n, ep in enumerate(ctx["episodios"], 1)],
        "duracao": round(plano["dur_final"], 1), "original": round(ctx["fim"] - ctx["inicio"], 1),
        "lida": bool(ctx["leitura"].get("blocos")), "costura": pecas_episodio.resumo(plano),
        "saem": [] if so_momentos else [_item(c, ligados) for c in achadas["conversas"]],
        "saem_s": achadas["segundos"],
        "espera": [] if so_momentos else [_item(c, ligados) for c in achadas["outras"]],
        "espera_s": achadas["segundos_outras"],
        "podem": [_item(c, desligados) for c in podem], "podem_s": round(sum(c["segundos"] for c in podem), 1),
        "cortes": _cortes_do_claude(ctx),
        "pausas": _pausas(ctx),
        "com_outro": ctx["live"].get("incluir_outro", True) is not False,
        "cartoes": [{c: x[c] for c in ("tempo", "de", "tirado", "no_video", "texto", "ativo", "origem", "motivo")}
                    for x in plano.get("lugares_de_cartao") or []],
        "recapitulacao": None if so_momentos else _recapitulacao(ctx),
        "efeitos": _efeitos(ctx), "avisos": _avisos(ctx, saem, achadas["conversas"], so_momentos),
    }  # fmt: skip


def conversas_na_geracao(pasta: Path, dados: dict, plano: dict, intervalo: tuple) -> list | None:
    """O mesmo resumo com o que a geracao ja tem na mao (editar_episodio.py): plano costurado e [inicio, fim] do episodio.
    None = nao ha o que dizer: nas versoes "Melhores momentos" e "Resumao" quase tudo sai de proposito."""
    from videos_longos.imagem_melhores import palavras_com_texto

    if dados.get("versao_edicao") in tr.VERSOES_SEM_PROTEGIDOS:
        return None
    return resumo_das_conversas({"plano": plano, "inicio": intervalo[0], "fim": intervalo[1], "live": dados,
                                 "palavras": palavras_com_texto(pasta), "leitura": papeis.ler(pasta)})  # fmt: skip


def resumo_das_conversas(ctx: dict, maximo: int = 12) -> list:
    """As frases do que vai sair COM conversa, para quem gera sem abrir a tela (o programa de antes e a automacao)."""
    achadas = papeis.conversas_que_saem(o_que_sai(ctx), ctx["palavras"], ctx["leitura"])
    if not achadas["conversas"]:
        return []
    n, ligados = len(achadas["conversas"]), _Motivos(ctx["live"], True)
    out = [f"Conversas que saem deste episódio: {n} ({tempo_txt(achadas['segundos'])} ao todo)."]
    for c in sorted(achadas["conversas"], key=lambda c: -c["segundos"])[:maximo]:
        x = _item(c, ligados)
        out.append(f"  {tempo_txt(c['inicio'])}  {tempo_txt(c['segundos'])}  {x['resumo'] or x['texto']}")
    return out + ([f"  e mais {n - maximo}"] if n > maximo else [])


# --------------------------------------------------------------------------- as decisoes do dono


class _Fala:
    """Quantos segundos de fala tem em [a, b)?"""

    def __init__(self, palavras: list):
        self.inicios = [w[0] for w in palavras]
        self.soma = [0.0, *accumulate(max(0.0, min(2.0, w[1] - w[0])) for w in palavras)]

    def segundos(self, a: float, b: float) -> float:
        return self.soma[bisect_left(self.inicios, b - 0.05)] - self.soma[bisect_left(self.inicios, a - 0.05)]


def _partir(t: dict, a: float, b: float) -> list:
    """O que sobra do trecho t fora de [a, b)."""
    return [{**t, "inicio": round(x, 3), "fim": round(y, 3)} for x, y in ((t["inicio"], a), (b, t["fim"]))
            if y - x >= papeis.CORTE_QUE_SOBRA]  # fmt: skip


def _pedaco(c: dict, x: float, y: float, **mais) -> dict:
    """O pedaco [x, y) do corte c. A ponta nova ja esta entre duas palavras e fica marcada ("justo"): a geracao nao procura
    outra pausa para ela, senao o fim da conversa voltava para o video (ou saia um pedaco do que o dono mandou manter)."""
    era = c.get("justo") or ()
    justo = [p for p, nova in (("inicio", x != c["inicio"]), ("fim", y != c["fim"])) if nova or p in era]
    novo = {**c, "inicio": x, "fim": y, **mais}
    novo.pop("justo", None)
    return {**novo, "justo": justo} if justo else novo


def _partir_corte(c: dict, x: float, y: float) -> list:
    """O que sobra do corte c fora de [x, y), sem deixar pedacinhos."""
    return [_pedaco(c, p, q) for p, q in ((c["inicio"], x), (y, c["fim"])) if q - p >= papeis.CORTE_QUE_SOBRA]


def manter(dados: dict, a: float, b: float, palavras: list, duracao: float, inteiro: bool = False):
    """O pedaco [a, b) da live FICA no episodio, seja quem for que tirou: o corte do Claude vira sugestao desligada, e a
    sugestao automatica com fala vira "manter" (o mesmo que a tecla M do editor). Silencio la dentro continua saindo.
    inteiro = devolve ate o que nao tem fala, com as pontas exatas."""
    fala = _Fala(palavras)
    if not inteiro:
        a, b = bordas.ajustar(a, b, bordas.Pausas([w[:2] for w in palavras]), duracao)  # nenhuma palavra pela metade
    cortes, trechos = [], []
    for c in papeis._em_segundos(dados.get("cortes")):
        if c.get("ativo", True) is False or c["fim"] <= a or c["inicio"] >= b:
            cortes.append(c)
            continue
        x, y = max(a, c["inicio"]), min(b, c["fim"])
        cortes += [*_partir_corte(c, x, y), _pedaco(c, x, y, ativo=False)]
    for t in tr.normalizar(dados.get("trechos"), duracao):
        x, y = max(a, t["inicio"]), min(b, t["fim"])
        if t["acao"] != "cortar" or y - x < 0.05 or (not inteiro and fala.segundos(x, y) < FALA_NO_CORTE):
            trechos.append(t)
            continue
        dentro = {**t, "inicio": round(x, 3), "fim": round(y, 3), "acao": "manter", "revisado": True}
        dentro.pop("forcar", None)
        trechos += [*_partir(t, x, y), dentro]
    dados["cortes"], dados["trechos"] = papeis._em_texto(cortes), sorted(trechos, key=lambda t: (t["inicio"], t["fim"]))


def _continua(dados: dict, a: float, b: float, duracao: float, palavras: list) -> float:
    """Quantos segundos de [a, b) ainda ficam no episodio."""
    from videos_longos.pedido_edicao import trechos_resolvidos

    saem = [
        (c["inicio"], c["fim"]) for c in papeis._em_segundos(dados.get("cortes")) if c.get("ativo", True) is not False
    ]
    saem += [(x, y) for x, y, acao, _ in trechos_resolvidos(dados, duracao, palavras) if acao == "cortar"]
    return papeis.Tirados(saem).ficam(a, b)


def tirar(dados: dict, a: float, b: float, palavras: list, duracao: float, motivo: str = "",
          inteiro: bool = False):  # fmt: skip
    """O pedaco [a, b) da live SAI do episodio: liga as sugestoes que ja existem ali; sem nenhuma (ou numa parte
    protegida, como a introducao), vira um corte novo. inteiro = as pontas ja sao cortes: sai exatamente [a, b)."""
    if not inteiro:
        pausas = bordas.Pausas([w[:2] for w in palavras])
        # sempre para dentro: o corte nao pega nada do que vem antes ou depois. E pouco, senao o que o dono tirou continuava
        a, b = bordas.para_dentro(a, b, pausas, maximo=PAUSA_PERTO)
    cortes, trechos = [], []
    for c in papeis._em_segundos(dados.get("cortes")):
        x, y = max(a, c["inicio"]), min(b, c["fim"])
        if c.get("ativo", True) is not False or y - x < papeis.CORTE_QUE_SOBRA:
            cortes.append(c)
            continue
        ligado = _pedaco(c, x, y)
        ligado.pop("ativo", None)
        cortes += [*_partir_corte(c, x, y), ligado]
    for t in tr.normalizar(dados.get("trechos"), duracao):
        x, y = max(a, t["inicio"]), min(b, t["fim"])
        if t["acao"] != "manter" or y - x < papeis.CORTE_QUE_SOBRA:
            trechos.append(t)
            continue
        trechos += [
            *_partir(t, x, y),
            {**t, "inicio": round(x, 3), "fim": round(y, 3), "acao": "cortar", "revisado": True},
        ]
    dados["cortes"], dados["trechos"] = papeis._em_texto(cortes), sorted(trechos, key=lambda t: (t["inicio"], t["fim"]))
    if _continua(dados, a, b, duracao, palavras) > (0.05 if inteiro else SOBRA):
        novo = {"inicio": a, "fim": b, "motivo": motivo or "papo que você tirou",
                "justo": ["inicio", "fim"]}  # fmt: skip
        dados["cortes"] = papeis._em_texto([*papeis._em_segundos(dados["cortes"]), novo])


def ajustar(dados: dict, a: float, b: float, valor, palavras: list, duracao: float):
    """Move as pontas do pedaco [a, b) que esta no episodio: valor = [quanto anda o comeco, quanto anda o fim], em segundos.
    Nenhuma palavra fica pela metade."""
    from videos_longos.revisao_serie import na_palavra

    try:
        da, db = (float(x) for x in valor)
    except (TypeError, ValueError):
        raise NaoDa("Faltou dizer quanto mexer no começo e no fim.") from None
    ws = [tuple(w[:2]) for w in palavras]
    x = na_palavra(max(0.0, a + da), da, ws) if da else a
    y = min(duracao, na_palavra(min(duracao, b + db), db, ws)) if db else b
    if y - x < PEDACO_MIN:
        raise NaoDa(f"O pedaço ficaria com menos de {PEDACO_MIN:.0f} segundos. Se ele não serve, tire ele do vídeo.")
    for de, ate in ((x, a), (b, y)):
        if ate - de > 0.05:
            manter(dados, de, ate, palavras, duracao, inteiro=True)
    for de, ate in ((a, x), (y, b)):
        if ate - de > 0.05:
            tirar(dados, de, ate, palavras, duracao, "ponta que você ajustou", inteiro=True)


def corte(dados: dict, a: float, b: float, ligado: bool):
    """Liga ou desliga o corte do Claude que esta em [a, b) (o que mais cobre o pedaco), sem mexer nas bordas dele."""
    cortes = papeis._em_segundos(dados.get("cortes"))
    dentro = [(min(b, c["fim"]) - max(a, c["inicio"]), i) for i, c in enumerate(cortes)]
    cobre, i = max(dentro, default=(0.0, -1))
    if cobre <= 0:
        raise NaoDa("Não achei mais este corte: a edição mudou. Feche a revisão e abra de novo.")
    cortes[i].pop("ativo", None)
    if not ligado:
        cortes[i]["ativo"] = False
    dados["cortes"] = papeis._em_texto(cortes)


def _tempo(pedido: dict, campo: str) -> float:
    try:
        t = float(pedido[campo])
        if not math.isfinite(t):
            raise ValueError(campo)
        return t
    except (KeyError, TypeError, ValueError):
        raise NaoDa(f"Faltou dizer o tempo ({campo}), em segundos da live.") from None


def cartao(dados: dict, tempo: float, texto: str, ativo: bool, de: float | None = None):
    """O cartao desta emenda como o dono quer (vale mais que o automatico). de = onde o pedaco que saiu comeca: com ele a
    escolha acha a emenda de novo mesmo se a ponta do corte andar (ligar ou desligar as pausas)."""
    texto = " ".join(str(texto or "").split())[:LETRAS_DO_CARTAO]
    if ativo and not texto:
        raise NaoDa("Escreva o texto do cartão (ou desligue ele).")
    e = costura.escolhas_do_dono(dados)
    outros = [c for c in e.get("cartoes") or [] if isinstance(c, dict)
              and abs(float(c.get("tempo", -1e9)) - tempo) > costura.DO_DONO
              and not (de is not None and costura.mesmo_corte(c, de, tempo))]  # fmt: skip
    novo = {"tempo": round(tempo, 3), "texto": texto, "ativo": bool(ativo)}
    if de is not None and de < tempo:
        novo["de"] = round(de, 3)
    dados["costura"] = {**e, "cartoes": sorted([*outros, novo], key=lambda c: float(c.get("tempo", 0)))}


def efeito(dados: dict, tempo: float, ligado: bool):
    e = costura.escolhas_do_dono(dados)
    fora = [float(t) for t in e.get("efeitos_fora") or [] if abs(float(t) - tempo) > costura.DO_DONO]
    dados["costura"] = {**e, "efeitos_fora": sorted(fora if ligado else [*fora, round(tempo, 3)])}


def _anterior(dados: dict, pasta: Path, nome: str):
    from nucleo.comum import nome_de_pasta

    nome = str(nome or "").strip()
    if nome and (
        not nome_de_pasta(nome) or nome == pasta.name or not (pasta.parent / nome / "transcricao.json").exists()
    ):
        raise NaoDa(f"Não dá para usar “{nome}” como episódio anterior: ele precisa ser outra live, já transcrita.")
    dados["costura"] = {**costura.escolhas_do_dono(dados), "anterior": nome}


def mudar(pasta: Path, k: int | None, o_que: str, pedido: dict):
    """Uma decisao do dono, gravada no edicao.json. o_que: "manter" e "tirar" (inicio, fim), "ajustar" (inicio, fim, valor), "corte" (inicio, fim, ligado),
    "pausas" (ligado), "cartao" (tempo, texto, ativo), "efeito" (tempo, ligado), "recapitulacao" (quer: true, false ou
    null = o Studio decide) e "anterior" (nome)."""
    from editor.arquivos import ler_edicao_longo
    from videos_longos import episodios, imagem_melhores
    from videos_longos import pedido_edicao as pe

    pasta = Path(pasta)
    if not (pasta / "edicao.json").exists():
        raise NaoDa("Esta live ainda não tem edição.")
    _, erros, _ = pe.ler_edicao(pasta, pe.info_video(pasta)[1])
    if erros:  # arquivo pela metade ou estragado: gravar por cima apagaria a edicao
        raise NaoDa("A edição desta live tem problemas:\n- " + "\n- ".join(erros[:6]))
    dados = pe.para_interno(ler_edicao_longo(pasta))
    if o_que in ("manter", "tirar", "corte", "ajustar"):
        a, b = _tempo(pedido, "inicio"), _tempo(pedido, "fim")
        if not 0 <= a < b:
            raise NaoDa("O fim precisa vir depois do começo.")
        palavras, duracao = imagem_melhores.palavras_com_texto(pasta), pe.info_video(pasta)[1]
        if o_que == "corte":
            corte(dados, a, b, pedido.get("ligado") is not False)
        elif o_que == "ajustar":
            ajustar(dados, a, b, pedido.get("valor"), palavras, duracao)
        elif o_que == "manter":
            inteiro = bool(pedido.get("inteiro"))
            manter(dados, a, b, palavras, duracao)
            if inteiro and _continua(dados, a, b, duracao, palavras) < QUASE_TUDO * (b - a):
                manter(dados, a, b, palavras, duracao, inteiro=True)  # quase sem fala: o dono quer assim mesmo
        else:
            tirar(dados, a, b, palavras, duracao, str(pedido.get("motivo") or "").strip(), bool(pedido.get("inteiro")))
    elif o_que == "pausas":
        dados["cortar_pausas"] = pedido.get("ligado") is not False  # vale por cima do config.json (pausas.ligado)
    elif o_que == "outro":
        dados["incluir_outro"] = pedido.get("ligado") is not False
    elif o_que == "cartao":
        de = _tempo(pedido, "de") if pedido.get("de") is not None else None
        cartao(dados, _tempo(pedido, "tempo"), pedido.get("texto"), pedido.get("ativo") is not False, de)
    elif o_que == "efeito":
        efeito(dados, _tempo(pedido, "tempo"), pedido.get("ligado") is not False)
    elif o_que == "recapitulacao":
        lista = episodios.da_edicao(dados, pe.info_video(pasta)[1])
        um = episodios.dados_do_episodio(dados, lista, min(max(1, int(k or 1)), len(lista)) - 1)
        quer = pedido.get("quer")
        dados["costura"] = costura.com_recapitulacao(um, quer if isinstance(quer, bool) else None)["costura"]
    elif o_que == "anterior":
        _anterior(dados, pasta, pedido.get("nome"))
    else:
        raise NaoDa(f"Não sei mudar “{o_que}”.")
    pe.gravar_edicao(pasta / "edicao.json", dados)
