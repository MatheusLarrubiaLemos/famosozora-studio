# OS BOTOES DO EDITOR nas telas novas (1.30.0): cortar do ponto I ao O, dividir, aceitar as sugestoes, marcadores,
# introducao, "Cortar mais", separar a live em episodios... e a janela "Ajustar o corte" do Short (comeco, fim e pedacos
# que saem de dentro). A tela guarda a edicao que voce esta mexendo e manda ela inteira em cada botao; aqui monta o
# "cerebro" do editor (editor/estado.py), faz a mudanca e devolve tudo recalculado. Assim o Desfazer fica na propria
# tela e nada e gravado antes do Salvar.
from pathlib import Path

from autoedit import trechos as tr
from interface_web.acoes import Aviso, _pasta
from nucleo.comum import carregar_config, ler_json

MAIS_DE_UM_TIPO = {"papo_fora": ("papo_fora", "duvida")}  # na tela, "Papo fora" mostra os dois
_palavras = {}  # {"qual", "lista"}: a ultima transcricao lida (a de 9 h demora para abrir)


def palavras_de(pasta: Path) -> list:
    """[(inicio, fim)] de cada palavra falada (para os cortes grudarem nas pausas)."""
    from autoedit.analisar import palavras_do_projeto

    arq = pasta / "transcricao.json"
    qual = (str(pasta), arq.stat().st_mtime_ns if arq.exists() else 0)
    if _palavras.get("qual") != qual:
        _palavras.update(qual=qual, lista=sorted((float(w[0]), float(w[1])) for w in palavras_do_projeto(pasta)))
    return _palavras["lista"]


def _trocas(pasta: Path) -> list:
    from nucleo.etapas import lido

    return (lido(pasta / "analise" / "imagem.json", ler_json, {}) or {}).get("trocas") or []


# ================================================================== a edicao que a tela mandou
def montar_longo(pasta: Path, est: dict, com_palavras: bool = False):
    from editor.arquivos import ler_edicao_longo
    from editor.estado import EstadoEditor
    from interface_web import servidor
    from videos_longos import categorias

    e = EstadoEditor("longo", servidor._duracao(pasta), categorias.regras_do_projeto(pasta), est.get("trechos") or [],
                     est.get("marcadores") or [], est.get("introducao"), episodios=est.get("episodios") or [],
                     palavras=palavras_de(pasta) if com_palavras else (),
                     trocas=_trocas(pasta) if com_palavras else ())  # fmt: skip
    e.versao = est.get("versao")
    e.marcadores = [m for m in e.marcadores if "tempo" in m]
    dados = {**ler_edicao_longo(pasta), "introducao": e.introducao, "versao_edicao": e.versao}
    e.protegidos_extra = servidor.protegidos(dados, pasta)  # ja com a introducao e as pontas na pausa
    return e, dados


def conta_longo(pasta: Path, e, dados: dict) -> dict:
    """Tudo o que a tela mostra, recalculado: o que sai, quanto o video fica, os episodios e o resumo dos cortes."""
    from editor.arquivos import saem_pelo_claude
    from videos_longos import episodios as eps

    res = tr.com_cortes(tr.resolver(e.trechos, e.duracao, e.protegidos_extra), saem_pelo_claude(dados))
    mapa = tr.MapaTempo(res)
    lista = e.lista_episodios()
    duracoes = [round(max(0.0, mapa.final(x["fim"]) - mapa.final(x["inicio"])), 3) for x in lista]
    try:
        gerados = eps.situacao_gerados(pasta, lista)
    except Exception:  # noqa: BLE001 - sem a situacao, a lista aparece do mesmo jeito
        gerados = [eps.FALTA] * len(lista)
    minimo = eps.duracao_minima(carregar_config())
    nomes = {eps.GERADO: "gerado", eps.GERAR_DE_NOVO: "gerar de novo"}
    return {
        "trechos": e.trechos,
        "resultado": [{"inicio": a, "fim": b, "acao": acao, "velocidade": v} for a, b, acao, v in res],
        "duracao_final": mapa.final(e.duracao),
        "protegidos": [{"inicio": a, "fim": b} for a, b in e.protegidos_extra],
        "marcadores": e.marcadores,
        "introducao": e.introducao,
        "episodios": e.episodios,
        "lista_episodios": [{**x, "duracao": d, "gerado": nomes.get(g, ""), "curto": len(lista) > 1 and d < minimo}
                            for x, d, g in zip(lista, duracoes, gerados)],  # fmt: skip
        "resumo": e.texto_relatorio(),
        "dica": e.dica_de_regra(),
    }


# ================================================================== as mudancas (valem para o longo e para o Short)
def _mudar(e, op: str, d: dict) -> dict:
    """Faz a mudanca no estado. Devolve o que a tela precisa saber alem da conta nova: {"selecionado"}, {"pergunta"}
    (a tela confirma e pede de novo com "forcar") ou {"recado"}."""
    k = int(d["k"]) if d.get("k") is not None else None
    if k is not None and op in ("acao", "aceitar", "recusar", "apagar", "borda") and not 0 <= k < len(e.trechos):
        raise Aviso("Escolha um trecho.")

    def protegido(a, b) -> bool:
        return not d.get("forcar") and e.toca_protegido(a, b)

    pergunta = {"pergunta": "Este pedaço está protegido (é a introdução ou algo que o Claude mandou manter). Cortar "
                            "mesmo assim?"}  # fmt: skip
    if op == "trechos":  # a tela ja montou a lista (trocar de versao)
        return {}
    if op == "cortar":
        a, b = sorted((float(d["a"]), float(d["b"])))
        if protegido(a, b):
            return pergunta
        novo = e.cortar(a, b, bool(d.get("forcar")))
        if novo is None:
            raise Aviso("Esse pedaço é curto demais para cortar.")
        return {"selecionado": novo}
    if op == "acao":
        t, acao = e.trechos[k], str(d.get("como"))  # ("acao" e o nome do botao no /api/acao)
        if acao != "manter" and protegido(t["inicio"], t["fim"]):
            return pergunta
        e.definir_acao(k, acao, d.get("velocidade"), bool(d.get("forcar")))
        return {"selecionado": k}
    if op in ("aceitar", "recusar"):
        (e.aceitar if op == "aceitar" else e.recusar)(k)
        return {"selecionado": k}
    if op == "aceitar_tipo":
        motivo = str(d.get("motivo") or "")
        n = sum(e.aceitar_tipo(m) for m in MAIS_DE_UM_TIPO.get(motivo, (motivo or None,)))
        return {"recado": f"{n} sugestão(ões) aceita(s)." if n else "Não tem sugestão esperando você."}
    if op == "apagar":
        e.apagar_trecho(k)
        return {"selecionado": -1}
    if op == "dividir":
        t = float(d["t"])
        if not e.dividir(t):
            raise Aviso("Para dividir, deixe o vídeo parado em cima de um trecho.")
        return {"selecionado": e.trecho_em(t)}
    if op == "borda":  # a tela ja mostrou o arrasto; aqui a borda gruda na palavra ou na troca de cena mais perto
        lado, t = str(d["lado"]), e.trechos[k]
        e.mover_borda(k, lado, t[lado], not d.get("livre"))
        e.fim_do_arrasto()
        return {"selecionado": next((i for i, x in enumerate(e.trechos) if x is t), k)}
    if op == "limite":
        e.mover_limite(str(d["lado"]), float(d["t"]), not d.get("livre"))
        e.fim_do_arrasto()
        return {}
    if op == "marcador":
        e.adicionar_marcador(float(d["t"]), str(d.get("tipo") or "nota"), str(d.get("texto") or "").strip())
        return {}
    if op == "marcador_tirar":
        t = float(d["t"])
        perto = min(range(len(e.marcadores)), key=lambda i: abs(e.marcadores[i]["tempo"] - t), default=None)
        if perto is not None and abs(e.marcadores[perto]["tempo"] - t) < 0.5:
            e.remover_marcador(perto)
        return {}
    if op == "introducao":
        a, b = d.get("a"), d.get("b")
        e.definir_introducao(*(sorted((float(a), float(b))) if a is not None and b is not None else (None,)))
        return {}
    if op == "episodios":
        e.trocar_episodios(d.get("lista") or [])
        return {}
    if op == "ep_mover":
        e.mover_divisa(k, float(d["t"]), not d.get("livre"), 2.0)
        e.fim_do_arrasto()
        return {}
    if op == "ep_dividir":
        erro = e.dividir_episodio(float(d["t"]))
    elif op == "ep_juntar":
        erro = e.juntar_episodio(k)
    elif op == "ep_aprovar":
        erro = e.aprovar_episodio(k, bool(d.get("sim")))
    elif op == "ep_titulo":
        erro = e.renomear_episodio(k, str(d.get("titulo") or ""))
    else:
        raise Aviso("Essa mudança não existe.")
    if erro:
        raise Aviso(erro)
    return {}


def _sugerir_de_novo(e, pasta: Path, op: str, d: dict) -> dict:
    """"Cortar mais" (uma rodada mais rigida, so no que ficou) e "Refazer as sugestoes" com as regras de agora."""
    from autoedit import analisar, predefinicoes

    if not (pasta / "analise" / "som.json").exists() and e.tipo == "longo":
        raise Aviso("Esta live ainda não foi analisada. Clique em “Analisar a live” primeiro.")
    # "Cortar mais" e um pedido do dono: aperta a predefinicao, e nao a categoria do jogo
    regras = e.regras if op == "refazer" else predefinicoes.da(e.tipo)
    rodada = max(2, int(d.get("rodada") or 2))
    if op == "cortar_mais":
        regras = predefinicoes.mais_rigida(regras, rodada)
    novas = analisar.sugerir(pasta, e.tipo, regras, e.inicio, e.fim, e.duracao)
    if op == "refazer":
        e.reanalisar(novas)
        n = sum(1 for t in e.trechos if t["origem"] != "manual")
        texto = f"{n} sugestão(ões) com as regras de agora." if n else "Não achei nada para tirar com as regras de agora."
        return {"recado": texto + " Os seus cortes ficaram.", "selecionado": -1}
    entraram = e.cortar_mais(novas, rodada)
    if not entraram:
        return {"recado": "Não achei mais nada para tirar sem cortar o jogo. Se ainda quiser tirar, marque à mão: I no "
                         "começo, O no fim e X."}  # fmt: skip
    minutos = round(sum(t["fim"] - t["inicio"] for t in entraram) / 60)
    return {"rodada": rodada, "selecionado": -1, "recado": f"{len(entraram)} sugestão(ões) nova(s) no que tinha ficado"
            + (f" (uns {minutos} min)." if minutos else ".")}  # fmt: skip


COM_PALAVRAS = ("borda", "limite", "ep_dividir", "ep_mover", "short")


def mudar_longo(nome: str, est: dict, op: str, d: dict) -> dict:
    pasta = _pasta(nome)
    e, dados = montar_longo(pasta, est, op in COM_PALAVRAS)
    if op == "short":
        from editor.arquivos import criar_short_daqui

        t = float(d["t"])
        n = criar_short_daqui(pasta, t, e.duracao, "", e.palavras)
        if not any(m.get("tipo") == "short" and abs(m["tempo"] - t) < 1 for m in e.marcadores):
            e.adicionar_marcador(t, "short", f"Short {n}")
        extra = {"recado": f"Short {n} criado. Ele aparece na tela Shorts para ajustar e gerar."}
    elif op in ("cortar_mais", "refazer"):
        extra = _sugerir_de_novo(e, pasta, op, d)
    else:
        extra = _mudar(e, op, d)
    if "pergunta" in extra:
        return extra
    if op == "introducao":  # a introducao nova passa a ser protegida
        e, dados = montar_longo(pasta, {**est, "introducao": e.introducao})
    return {**conta_longo(pasta, e, dados), **extra}


# ================================================================== episodios
def separar(nome: str):
    """Pede ao Claude para separar a live em episodios (numa tarefa). O resultado fica guardado para a tela buscar: ela
    poe no editor (e da para desfazer) ou, se o editor ja fechou, grava direto."""
    from interface_web import acoes
    from nucleo import claude_local
    from videos_longos.dividir_com_claude import sugerir_com_claude

    pasta = _pasta(nome)
    if not claude_local.disponivel():
        raise Aviso("Não achei o Claude Code neste computador.")

    def trabalho(t):
        def progresso(parte, total, texto=""):
            t.escrever(f"{texto or 'O Claude está lendo a live...'}\n")

        lista, avisos = sugerir_com_claude(pasta, nome, carregar_config(), t.cancelar, progresso, lambda x: t.escrever(f"{x}\n"))
        _separados[str(pasta)] = {"lista": lista, "avisos": avisos}

    return acoes.rodar_funcao("Separar em episódios", trabalho, projeto=nome)


_separados = {}  # {pasta: {"lista", "avisos"}} esperando a tela


def separados(nome: str, gravar: bool) -> dict:
    from videos_longos.dividir_com_claude import salvar_divisao

    pasta = _pasta(nome)
    r = _separados.pop(str(pasta), None)
    if not r:
        raise Aviso("O Claude não devolveu nenhuma divisão.")
    if gravar:
        salvar_divisao(pasta, r["lista"])
    return r


def lugares_para_dividir(nome: str) -> list:
    """Sem o Claude: os lugares bons para dividir, pelos silencios e cortes grandes."""
    from videos_longos.dividir_com_claude import sugestoes_pelos_sinais

    return sugestoes_pelos_sinais(_pasta(nome), carregar_config())


def antes_de_gerar(nome: str, est: dict) -> list:
    """O que vale perguntar antes de gerar (sem outro, serie sem introducao, live sem analise)."""
    from videos_longos import categorias, outro

    pasta = _pasta(nome)
    avisos = []
    arq, _, texto, _ = outro.situacao(True)
    if not arq:
        avisos.append(texto.replace("⚠ ", ""))
    if est.get("serie") and not est.get("introducao"):
        avisos.append("É episódio de série e não tem introdução marcada.")
    if not est.get("trechos"):
        pausas = (ler_json(pasta / "edicao.json", {}) or {}).get("cortar_pausas") is True  # o dono ligou na revisao
        inteira = categorias.pedido_do_episodio(pasta) and not pausas
        avisos.append("Não tem nenhum corte marcado: " + ("a live sai inteira." if inteira else "só saem as pausas sem fala."))
    return avisos


def gerar_episodios(nome: str, numeros: list, de_novo: bool = False) -> dict:
    """Gera os episodios aprovados (ou os pedidos em "numeros"), um de cada vez, numa tarefa so."""
    from editor.arquivos import ler_edicao_longo
    from interface_web import servidor
    from interface_web.acoes import gerar_episodio
    from videos_longos import episodios as eps

    pasta = _pasta(nome)
    lista = eps.da_edicao(ler_edicao_longo(pasta), servidor._duracao(pasta))
    if numeros:
        fazer = [int(n) for n in numeros if 0 < int(n) <= len(lista)]
    else:
        aprovados = [k for k, x in enumerate(lista) if x.get("aprovado")]
        if not aprovados:
            raise Aviso("Nenhum episódio aprovado ainda. Assista cada um e clique em Aprovar.")
        gerados = eps.situacao_gerados(pasta, lista)
        fazer = [k + 1 for k in aprovados if de_novo or gerados[k] != eps.GERADO]
        if not fazer:
            return {"todos_prontos": True}
    if not fazer:
        raise Aviso("Esse episódio não existe mais.")
    extra = ["--episodio", ",".join(str(n) for n in fazer)] if len(lista) > 1 else []
    return {"tarefa": gerar_episodio(nome, *extra).id, "quantos": len(fazer)}


def pedir_melhores(nome: str):
    """O Claude escolhe os melhores momentos da live (para as versoes Melhores momentos e Resumao)."""
    from autoedit import melhores_momentos
    from autoedit.base import pasta_analise
    from interface_web import acoes
    from nucleo import claude_local

    pasta = _pasta(nome)
    if not claude_local.disponivel():
        raise Aviso("Não achei o Claude Code neste computador.")
    video = acoes.video_do_projeto(pasta)
    if not video:
        raise Aviso("Não achei o vídeo original desta live.")

    def trabalho(t):
        t.escrever("O Claude está lendo a live inteira para escolher os melhores momentos...\n")
        r = melhores_momentos.classificar(Path(video), pasta, pasta_analise(pasta)) or {}
        if not r.get("momentos"):
            raise RuntimeError(f"Não deu para escolher os melhores momentos. {r.get('aviso', '')}".strip())

    return acoes.rodar_funcao("Escolher os melhores momentos", trabalho, projeto=nome)


# ================================================================== Short: ajustar o corte
def _estado_short(pasta: Path, n: int, est: dict | None):
    from autoedit import predefinicoes
    from editor import arquivos
    from editor.estado import EstadoEditor
    from interface_web import servidor
    from nucleo.comum import ler_tempo

    corte = arquivos.corte_do_short(pasta, n)
    if corte is None:
        raise Aviso(f"O Short {n} não existe mais no cortes.json.")
    a, b = ler_tempo(corte["inicio"]), ler_tempo(corte["fim"])
    dur = servidor._duracao(pasta) or b + arquivos.FOLGA_SHORT
    ini, fim = max(0.0, a - arquivos.FOLGA_SHORT), min(dur, b + arquivos.FOLGA_SHORT)
    regras = predefinicoes.da("short")
    palavras = [p for p in palavras_de(pasta) if p[1] > ini and p[0] < fim]
    trocas = [t for t in _trocas(pasta) if ini < t < fim]
    novo = est is None
    if novo:
        salvo = arquivos.ler_short(pasta, n)
        lim = (salvo or {}).get("limites") or [None, None]
        if lim[0] is None or abs(lim[0] - a) > 0.06 or abs(lim[1] - b) > 0.06:
            salvo = None  # o corte mudou depois: comeca de novo
        est = {"trechos": (salvo or {}).get("trechos"), "marcadores": (salvo or {}).get("marcadores"), "limites": (a, b)}
        novo = salvo is None
    e = EstadoEditor("short", dur, regras, est.get("trechos") or [], est.get("marcadores") or [], inicio=ini, fim=fim,
                     palavras=palavras, trocas=trocas, limites=est.get("limites") or (a, b))  # fmt: skip
    return e, novo


def _conta_short(e) -> dict:
    return {"trechos": e.trechos, "limites": list(e.limites), "marcadores": e.marcadores, "duracao_final": e.duracao_final(),
            "resultado": [{"inicio": a, "fim": b, "acao": acao, "velocidade": v} for a, b, acao, v in e.resolvidos()],
            "resumo": e.texto_relatorio()}  # fmt: skip


def abrir_corte(nome: str, n: int) -> dict:
    """A janela "Ajustar o corte": o Short com 10 s de folga de cada lado, a onda do som e as falas."""
    import base64

    from autoedit import analisar
    from autoedit.proxy import arq_proxy, mp4_inteiro
    from autoedit.sinais_audio import onda
    from interface_web.acoes import video_do_projeto
    from nucleo.registro import registrar
    from shorts.revisao import dividir_em_linhas

    pasta = _pasta(nome)
    video = video_do_projeto(pasta)
    if not video or not Path(video).exists():
        raise Aviso("Não achei o vídeo original desta live (foi movido, renomeado ou apagado?).")
    e, novo = _estado_short(pasta, n, None)
    aviso, som = "", None
    try:  # mede so este pedaco (alguns segundos), se a live nao foi analisada
        som = analisar.analisar_janela(pasta, e.inicio, e.fim).get("som")
    except Exception as erro:  # noqa: BLE001 - sem os sinais ainda da para ajustar olhando o video
        registrar("ajustar o corte do Short: medir o som", erro)
        aviso = "Não consegui medir o som deste pedaço: dá para ajustar, mas sem a onda e sem as sugestões."
    picos, ms = b"", 10
    if som:
        ms = som.get("onda_ms") or 10
        picos = onda(som)
        desde = float(som.get("inicio") or 0.0)
        picos = picos[max(0, int((e.inicio - desde) * 1000 / ms)) : max(0, int((e.fim - desde) * 1000 / ms))]
    falas = []
    segmentos = (ler_json(pasta / "transcricao.json", {}) or {}).get("segmentos") or []
    palavras = [{"i": p["i"], "f": p["f"], "p": p["p"]} for s in segmentos for p in s.get("palavras") or []
                if {"i", "f", "p"} <= set(p) and p["f"] > e.inicio and p["i"] < e.fim]  # fmt: skip
    for posicoes in dividir_em_linhas(palavras):
        ws = [palavras[p] for p in posicoes]
        falas.append({"inicio": ws[0]["i"], "fim": ws[-1]["f"], "texto": " ".join(str(w["p"]).strip() for w in ws)})
    leve = arq_proxy(pasta / "analise")
    return {"n": n, "inicio": e.inicio, "fim": e.fim, "video": str(leve if mp4_inteiro(leve) else video), "falas": falas,
            "onda": base64.b64encode(bytes(picos)).decode(), "onda_ms": ms, "novo": novo, "tem_som": bool(som),
            "aviso": aviso, **_conta_short(e)}  # fmt: skip


def mudar_corte(nome: str, n: int, est: dict, op: str, d: dict) -> dict:
    pasta = _pasta(nome)
    e, _ = _estado_short(pasta, n, est)
    extra = _sugerir_de_novo(e, pasta, op, d) if op in ("cortar_mais", "refazer") else _mudar(e, op, d)
    return extra if "pergunta" in extra else {**_conta_short(e), **extra}


def salvar_corte(nome: str, n: int, est: dict) -> dict:
    from editor.arquivos import gravar_short

    pasta = _pasta(nome)
    e, _ = _estado_short(pasta, n, est)
    gravar_short(pasta, n, e, e.regras)
    return {"ok": True}


# ================================================================== o roteador
def executar(acao: str, dados: dict) -> dict | None:
    p, est = str(dados.get("p") or ""), dados.get("estado") or {}
    if acao == "editor_mudar":
        return mudar_longo(p, est, str(dados.get("op") or ""), dados)
    if acao == "episodios_separar":
        return {"tarefa": separar(p).id}
    if acao == "episodios_separados":
        return separados(p, bool(dados.get("gravar")))
    if acao == "episodios_lugares":
        return {"lugares": lugares_para_dividir(p)}
    if acao == "episodios_antes":
        return {"avisos": antes_de_gerar(p, est)}
    if acao == "episodios_gerar":
        return gerar_episodios(p, dados.get("numeros") or [], bool(dados.get("de_novo")))
    if acao == "melhores_pedir":
        return {"tarefa": pedir_melhores(p).id}
    if acao == "copia_leve":
        from interface_web.acoes import rodar_script

        return {"tarefa": rodar_script("autoedit.proxy", _pasta(p), projeto=p).id}
    if acao == "corte_abrir":
        return abrir_corte(p, int(dados.get("n") or 0))
    if acao == "corte_mudar":
        return mudar_corte(p, int(dados.get("n") or 0), est, str(dados.get("op") or ""), dados)
    if acao == "corte_salvar":
        return salvar_corte(p, int(dados.get("n") or 0), est)
    return None
