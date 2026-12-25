# A TELA CANAL (1.24.0): o que fazer hoje, os videos do canal comparados com os parecidos e a retencao de cada um em cima
# dos cortes. As contas ficam em app/canal/; a tela, em web/canal.js. A pasta canal\ so e importada quando um botao daqui e
# apertado: este arquivo e consultado em TODO botao do Studio.
import threading
import time
from datetime import datetime
from pathlib import Path

from interface_web import acoes
from interface_web.acoes import Aviso, rodar_funcao, rodar_script, tarefas
from nucleo.comum import gravar_json

CORRIGIR, CHAT = "canal.corrigir", "canal.chat"
OLHAR_LIVE_S = 300
_vigia_chat = {"linha": None}
MODULO, LIGAR, APRENDER = "canal.coletar", "Ligar o canal", "Aprender com os números"
HOJE_VALE_S = 25  # a tela e relida a cada 5 s; a lista de hoje le todos os projetos, entao vale um pouco mais
GUARDAR_DIAS = 30  # respostas da ponte com dados do YouTube (o prazo e das regras da API)
SOZINHO_HORAS = 20  # com o canal ligado, os numeros se atualizam ao abrir o Studio, no maximo uma vez por dia
META_ASSISTIU, ALERTA_ASSISTIU, SHORTS_PARA_REGUA = 70, 60, 30
_hoje = {"em": 0.0, "lista": []}
# de onde vieram as visualizacoes (nomes do YouTube Analytics)
ORIGENS = {"SHORTS": "Feed dos Shorts", "SHORTS_CONTENT_LINKS": "Link em um Short", "YT_SEARCH": "Busca do YouTube",
           "RELATED_VIDEO": "Vídeos sugeridos", "SUBSCRIBER": "Página inicial e inscrições", "YT_CHANNEL": "Página do canal",
           "PLAYLIST": "Playlists", "NOTIFICATION": "Notificações", "EXT_URL": "Outros sites e apps", "END_SCREEN": "Tela final",
           "NO_LINK_OTHER": "Direto ou desconhecido", "NO_LINK_EMBEDDED": "Player em outro site", "YT_OTHER_PAGE": "Outras "
           "páginas do YouTube", "HASHTAGS": "Hashtags", "SOUND_PAGE": "Página do som", "LIVE_REDIRECT": "Vindo de uma live",
           "ADVERTISING": "Anúncios", "PROMOTED": "Promoções", "VIDEO_REMIXES": "Remixes", "CAMPAIGN_CARD": "Cards"}  # fmt: skip


def _config() -> dict:
    from nucleo.comum import carregar_config

    return carregar_config()


def _rodando(nome: str = "", modulo: str = "") -> bool:
    return any(
        t["situacao"] == "rodando" and (t["nome"] == nome or modulo and t["modulo"] == modulo) for t in tarefas()
    )


def _hoje_e_agora(situacao: dict) -> list:
    from canal import hoje

    if time.monotonic() - _hoje["em"] > HOJE_VALE_S:
        _hoje.update(lista=hoje.lista(situacao), em=time.monotonic())
    return _hoje["lista"]


def _ha_quanto(no_ar: str) -> tuple:
    """("há 5 dias", "qua 23/12/2026") de um horario do YouTube."""
    from publicacao.horario import DIAS_DA_SEMANA, agora, em_brasilia

    try:
        q = em_brasilia(no_ar.replace("Z", "+00:00"))
    except ValueError:
        return "", ""
    dias = (agora().date() - q.date()).days
    ha = "hoje" if dias == 0 else "ontem" if dias == 1 else f"há {dias} dias" if 0 < dias < 60 else (
        f"há {dias // 30} meses" if dias < 730 else f"há {dias // 365} anos") if dias > 0 else "vai sair"  # fmt: skip
    return ha, f"{DIAS_DA_SEMANA[q.weekday()]} {q:%d/%m/%Y}"


def regua_do_assistiu(anotados: dict) -> dict:
    """Ate 30 Shorts anotados valem as metas de partida (70 e 60); depois, a mediana do proprio canal."""
    from statistics import median

    valores = [x["assistiu"] for x in anotados.values() if isinstance(x.get("assistiu"), (int, float))]
    if len(valores) < SHORTS_PARA_REGUA:
        return {"boa": META_ASSISTIU, "alerta": ALERTA_ASSISTIU, "do_canal": False, "quantos": len(valores)}
    meio = median(valores)
    return {"boa": round(meio, 1), "alerta": round(meio * 0.85, 1), "do_canal": True, "quantos": len(valores)}


# ------------------------------------------------------------------ a tela
def tela() -> dict:
    from canal import comparar, guarda, login, numeros, partes, videos
    from publicacao.horario import texto_horario

    situacao, dados = login.situacao(), videos.guardados()
    if isinstance(situacao["desde"], (int, float)):
        situacao["desde"] = f"{datetime.fromtimestamp(situacao['desde']):%d/%m/%Y}"
    contas = _config().get("canal_contas")
    guardados, anotados = numeros.ler()["videos"], guarda.anotados()
    comparados = comparar.tudo(dados["videos"], guardados)
    try:
        onde = partes.projetos() if dados["videos"] else {}
    except Exception:  # noqa: BLE001 (um projeto estragado nao pode esconder a tela inteira)
        onde = {}
    linhas = []
    for v in dados["videos"]:
        ha, data = _ha_quanto(v["no_ar"] or v["vai_ao_ar"])
        c, registro = comparados.get(v["codigo"]) or {}, guardados.get(v["codigo"]) or {}
        linha = {"codigo": v["codigo"], "titulo": v["titulo"], "formato": v["formato"], "ha": ha, "data": data,
                 "capa": v["capa"], "views": v["views"], "duracao": v["duracao"], "privado": v["situacao"] == "private",
                 "janela": c.get("janela"), "views_janela": c.get("views"), "media_pct": c.get("media_pct"),
                 "projeto": (onde.get(v["codigo"]) or {}).get("projeto") or "", "curva": bool((registro.get("curva") or {}).get("pontos")),
                 "assistiu": (anotados.get(v["codigo"]) or {}).get("assistiu")}  # fmt: skip
        if contas:
            linha.update(lado=c.get("lado") or "", vezes=c.get("vezes"), mediana=c.get("mediana"), de=c.get("de"))
        linhas.append(linha)
    q = videos.quando(dados["atualizado_em"])
    from interface_web import envio

    return {"situacao": situacao, "contas": contas, "chat": bool(_config().get("canal_chat")), "envio": envio.tela(), "canal": {k: dados["canal"].get(k) for k in ("nome", "inscritos")},
            "atualizado": texto_horario(q) if q else "", "hoje": _hoje_e_agora(situacao), "videos": linhas,
            "regua": regua_do_assistiu(anotados), "rodando": _rodando(modulo=MODULO)}  # fmt: skip


def _achar(codigo: str) -> dict:
    from canal import videos

    v = next((v for v in videos.guardados()["videos"] if v["codigo"] == codigo), None)
    if not v:
        raise Aviso("Esse vídeo não está na lista do canal. Clique em Atualizar números.")
    return v


def video(codigo: str) -> dict:
    """Tudo o que a janela de um video mostra."""
    from canal import alcance, comparar, guarda, numeros, partes, retencao

    v = _achar(codigo)
    contas = _config().get("canal_contas")
    todos, dados = numeros.ler()["videos"], alcance.ler()
    registro = todos.get(codigo) or {}
    try:
        onde = partes.projetos().get(codigo)
    except Exception:  # noqa: BLE001 (sem o projeto, valem os capitulos da descricao)
        onde = None
    pedacos, dura, dias = partes.do_video(v, onde), float(v["duracao"]), (registro.get("curva") or {}).get("dias")
    pontos, na_curva = retencao.da_curva(registro)
    ha, data = _ha_quanto(v["no_ar"] or v["vai_ao_ar"])
    saida = {"codigo": codigo, "titulo": v["titulo"], "formato": v["formato"], "ha": ha, "data": data, "duracao": dura,
             "views": v["views"], "projeto": (onde or {}).get("projeto") or "", "arquivo": partes.no_pc(v, onde),
             "partes": pedacos, "nomes": partes.PAPEIS, "pontos": pontos, "dias_da_curva": dias,
             "aos": {"segundos": 3 if v["formato"] == "short" else 30}, "janelas": [], "origem": [], "achados": [],
             "contas": contas, "assistiu": (guarda.anotados().get(codigo) or {}).get("assistiu"),
             "regua": regua_do_assistiu(guarda.anotados())}  # fmt: skip
    saida["aos"]["valor"] = retencao.aos(pontos, dura, saida["aos"]["segundos"]) if contas else None  # e conta do Studio
    dia = datetime.fromisoformat(registro["no_ar"]).date() if registro.get("no_ar") else None
    for n in numeros.JANELAS:
        if j := (registro.get("janelas") or {}).get(str(n)):
            cliques = alcance.do_video(dados, codigo, dia, n) if dia else None
            saida["janelas"].append({"dias": n, **j, **({"cliques": cliques} if cliques else {})})
    fontes = (registro.get("origem") or {}).get("fontes") or {}
    total = sum(fontes.values())
    saida["origem"] = [{"nome": ORIGENS.get(k, k.replace("_", " ").capitalize()), "views": n, **({"pct": round(100 * n / total, 1)} if contas else {})}
                       for k, n in sorted(fontes.items(), key=lambda x: -x[1]) if total]  # fmt: skip
    if contas:
        comeco = min(retencao.COMECO_S, dura / 10)
        saida["achados"] = partes.ligar(retencao.acontecimentos(pontos, dura, na_curva, comeco), pedacos)
        saida["poucas"] = bool(pontos) and na_curva < retencao.POUCAS_VIEWS
        iguais = [{"codigo": c, "formato": f} for c, f in _formatos().items()]
        saida["comparado"] = comparar.tudo(iguais, todos).get(codigo) or {}
    return saida


def _formatos() -> dict:
    from canal import videos

    return {v["codigo"]: v["formato"] for v in videos.guardados()["videos"]}


# ------------------------------------------------------------------ os botoes
def escolher_credencial() -> dict:
    from canal import login

    baixados = Path.home() / "Downloads"
    escolhidos = acoes.escolher_arquivos("Escolha o arquivo que o Google Cloud baixou", "credencial", False,
                                         str(baixados) if baixados.is_dir() else "")  # fmt: skip
    if not escolhidos:
        return {}
    try:
        login.guardar_credencial(escolhidos[0])
    except ValueError as e:
        raise Aviso(str(e)) from None
    return {"texto": "Credencial guardada, cifrada pelo Windows. O arquivo baixado já pode ser apagado."}


def ligar(publicar: bool) -> dict:
    """Abre a pagina do Google no navegador do dono e espera a resposta (numa linha separada)."""
    from canal import login

    if _rodando(LIGAR):
        raise Aviso(
            "Já estou esperando você terminar no navegador. Se fechou a página, espere um pouco ou pare a tarefa."
        )
    if not login.situacao()["credencial"]:
        raise Aviso("Falta o arquivo do Google Cloud (passo 1).")

    def trabalho(t):
        t.andamento.etapa = "Termine no navegador que abriu: entre com a conta do canal"
        login.entrar(publicar=publicar, cancelar=t.cancelar.is_set)
        _hoje["em"] = 0.0

    return {"tarefa": rodar_funcao(LIGAR, trabalho).id}


def desligar() -> dict:
    from canal import api, cofre, envio, guarda, login
    from interface_web import automacao
    from interface_web import envio as tela_envio

    if tela_envio.rodando():
        raise Aviso("Um vídeo está sendo enviado agora. Pare o envio antes (Rodando agora) ou espere terminar.")
    abertas = [t["id"] for t in tarefas() if t["situacao"] == "rodando" and (t["modulo"].startswith("canal.") or t["nome"] == LIGAR)]
    for id_ in abertas:  # quem ainda estivesse lendo gravaria tudo de volta
        acoes.parar(id_)
    limite = time.monotonic() + 5
    while time.monotonic() < limite and any(t["id"] in abertas and t["situacao"] == "rodando" for t in tarefas()):
        time.sleep(0.05)
    avisou = login.sair()
    guarda.apagar_tudo()
    cofre.apagar(envio.SESSOES)  # os enderecos dos envios pela metade valem como senha
    (api.pasta_dados() / envio.TESTE).unlink(missing_ok=True)  # outra conta precisa do teste dela
    tela_envio.salvar_ajustes({"publicar_envio": tela_envio.CLAUDE})
    automacao.apagar_respostas("canal")
    _hoje["em"] = 0.0
    return {"texto": "Canal desligado, e os números que vieram do YouTube saíram deste PC." if avisou else
            "Desligado aqui, mas não consegui avisar o Google (sem internet?). Para garantir, tire o acesso em "
            "myaccount.google.com/permissions."}  # fmt: skip


def atualizar() -> dict:
    from canal import login

    if _rodando(modulo=MODULO):
        raise Aviso("Já estou buscando os números (veja em Rodando agora).")
    s = login.situacao()
    if s["problema"] or not s["ligado"]:
        raise Aviso(s["problema"] or "Primeiro ligue o canal.")
    _hoje["em"] = 0.0
    return {"tarefa": rodar_script(MODULO).id}


def ao_abrir() -> str | None:
    """Chamado quando o Studio abre: apaga o que venceu e, uma vez por dia, busca os numeros. Nunca da erro."""
    from nucleo.registro import registrar

    try:
        from datetime import UTC, timedelta

        from canal import api, guarda, login, videos
        from interface_web import automacao

        if not api.pasta_dados().is_dir() and not login.situacao()["ligado"]:
            return None
        guarda.limpar_vencidos()
        vigiar_chat()
        automacao.apagar_respostas("canal", dias=GUARDAR_DIAS)
        s = login.situacao()
        if (
            not s["ligado"]
            or s["problema"]
            or not _config().get("canal_atualizar_sozinho", True)
            or _rodando(modulo=MODULO)
        ):
            return None
        lido = videos.quando(videos.guardados()["atualizado_em"])
        if lido and datetime.now(UTC) - lido < timedelta(hours=SOZINHO_HORAS):
            return None
        return rodar_script(MODULO).id
    except Exception as e:  # noqa: BLE001 (os numeros esperam; o Studio tem que abrir)
        registrar("canal: não consegui atualizar ao abrir", e)
        return None


# ------------------------------------------------------------------ o chat da live
def ligar_chat(sim: bool) -> dict:
    from canal import comparar
    from nucleo.comum import salvar_config

    if sim and not comparar.ligadas():
        raise Aviso("O chat faz parte das contas do Studio. Ligue elas primeiro, no passo 3.")
    salvar_config({"canal_chat": bool(sim)})
    vigiar_chat()
    return {}


def olhar_live() -> str | None:
    """Tem live no ar e ninguem acompanhando o chat? Comeca. Nunca da erro."""
    from nucleo.registro import registrar

    try:
        from canal import chat, login

        s = login.situacao()
        if not chat.ligado(_config()) or not s["ligado"] or s["problema"] or _rodando(modulo=CHAT) or not chat.live_agora():
            return None
        return rodar_script(CHAT).id
    except Exception as e:  # noqa: BLE001 (sem internet agora: tenta de novo daqui a pouco)
        registrar("canal: não consegui ver se há live no ar", e)
        return None


def vigiar_chat():
    """Uma linha separada que olha de 5 em 5 minutos se comecou uma live. Desligado: nao faz pedido nenhum."""
    if _vigia_chat["linha"] is not None and _vigia_chat["linha"].is_alive():
        return

    def andar():
        while _config().get("canal_chat"):
            olhar_live()
            time.sleep(OLHAR_LIVE_S)

    if _config().get("canal_chat"):
        _vigia_chat["linha"] = threading.Thread(target=andar, daemon=True, name="chat da live")
        _vigia_chat["linha"].start()


def escolher_contas(sim: bool) -> dict:
    from nucleo.comum import salvar_config

    salvar_config({"canal_contas": bool(sim)})
    _hoje["em"] = 0.0
    if sim:  # os numeros ja podem estar aqui: aprende com eles agora, sem esperar a proxima coleta
        rodar_funcao(APRENDER, _aprender)
    return {}


def _aprender(t):
    from canal import aprender

    t.andamento.etapa = "Vendo em que pontos o público saiu e voltou"
    aprender.depois_da_coleta(t.escrever)
    _hoje["em"] = 0.0


# ------------------------------------------------------------------ o que o Studio aprendeu
def aprendido() -> dict:
    """A janela "O que o Studio aprendeu": a nota dos Shorts (com a sugestao, se houver), onde o publico sai e volta nos videos
    longos e quanto cada formato segura no comeco."""
    from canal import aprender, comparar, numeros, partes, videos
    from interface_web import prontos
    from interface_web.escolha import NOMES_DOS_PONTOS

    if not comparar.ligadas():
        if (t := prontos.tecnicas())["linhas"] or t["do_dono"]:  # o que veio dos videos de referencia nao precisa do canal
            return {"tecnicas": t}
        raise Aviso("As contas do Studio estão desligadas. Elas são ligadas em Canal > Conta > Como usar os números.")
    todos = videos.guardados()["videos"]
    titulos = {v["codigo"]: v["titulo"] for v in todos}
    comecos = aprender.comecos(todos, numeros.ler()["videos"])
    for c in comecos.values():
        for lado in ("mais", "menos"):
            c[lado] = [{"codigo": codigo, "titulo": titulos.get(codigo) or codigo, "pct": pct} for codigo, pct in c[lado]]
    trechos = {g: aprender.por_trecho(g) for g in ("episodio", "serie")}
    for t in trechos.values():
        for x in t["linhas"]:
            x["nome"] = partes.PAPEIS.get(x["papel"]) or x["papel"].replace("_", " ")
    return {"shorts": aprender.dos_shorts(), "criterios": NOMES_DOS_PONTOS, "trechos": trechos, "comecos": comecos,
            "minimo_longos": aprender.LONGOS, "tecnicas": prontos.tecnicas()}  # fmt: skip


def mudar_peso(fazer: str, criterio: str, lado) -> dict:
    from canal import aprender

    _hoje["em"] = 0.0
    try:
        if fazer == "aceitar":
            aprender.aceitar(criterio, int(lado))
        elif fazer == "recusar":
            aprender.recusar()
        elif fazer == "desfazer":
            aprender.desfazer()
    except (TypeError, ValueError) as e:
        raise Aviso(str(e)) from None
    return aprendido()


def escolher_final(valor: str) -> dict:
    from canal import aprender

    _hoje["em"] = 0.0
    try:
        aprender.escolher_final(valor)
    except ValueError as e:
        raise Aviso(str(e)) from None
    return aprendido()


def anotar(codigo: str, valor) -> dict:
    from canal import guarda

    _achar(codigo)
    texto = str(valor if valor is not None else "").replace("%", "").replace(",", ".").strip()
    try:
        guarda.anotar(codigo, float(texto) if texto else None)
    except ValueError:
        raise Aviso("Escreva só o número, de 0 a 100 (como 72).") from None
    return {"regua": regua_do_assistiu(guarda.anotados())}


# ------------------------------------------------------------------ arrumar as descricoes dos videos antigos
def correcoes() -> dict:
    from canal import corrigir, login

    s, d = login.situacao(), corrigir.ler()
    return {"itens": corrigir.propostas(), "pode": s["pode_publicar"] and not s["problema"], "rodando": _rodando(modulo=CORRIGIR),
            "feitas": [{"codigo": c, "titulo": f.get("titulo") or c} for c, f in d["feitas"].items()]}  # fmt: skip


def corrigir_videos(fazer: str, dados: dict) -> dict:
    """fazer: "aplicar" (o Studio muda no canal), "pedir" (o Claude muda no navegador), "dispensar" ou "desfazer"."""
    from canal import api, corrigir
    from canal.login import PrecisaEntrar

    codigos = [str(c) for c in dados.get("codigos") or []]
    if not codigos:
        raise Aviso("Marque pelo menos um vídeo.")
    _hoje["em"] = 0.0
    if fazer == "aplicar":
        r = correcoes()
        if not r["pode"]:
            raise Aviso("Falta a permissão de mudar vídeos (Canal > Conta).")
        if r["rodando"]:
            raise Aviso("Já tem uma correção rodando. Espere terminar.")
        api.pasta_dados().mkdir(parents=True, exist_ok=True)
        pedido = api.pasta_dados() / "correcoes_pedido.json"
        gravar_json(pedido, codigos)
        return {"tarefa": rodar_script(CORRIGIR, str(pedido)).id}
    try:
        if fazer == "pedir":
            r = corrigir.mandar(codigos, copiar=acoes.copiar, so_arquivo=bool(dados.get("so_arquivo")))
            return {"texto": r["aviso"], "quantos": r["quantos"], "pedido": str(r["pedido"])}
        if fazer == "desfazer":
            return {"texto": f"Voltei a descrição de “{corrigir.desfazer(codigos[0])}”."}
        corrigir.dispensar(codigos)
        return {"texto": "Tirei da lista."}
    except (ValueError, RuntimeError, api.ErroCanal, PrecisaEntrar) as e:
        raise Aviso(str(e)) from None


def abrir_no_youtube(codigo: str, segundos) -> dict:
    import re
    import webbrowser

    if not re.fullmatch(r"[\w-]{11}", codigo):
        raise Aviso("Não achei esse vídeo.")
    webbrowser.open(f"https://youtu.be/{codigo}" + (f"?t={int(segundos)}" if segundos else ""))
    return {}


def executar(acao: str, dados: dict) -> dict | None:
    """As acoes desta tela (chamado pelo acoes.executar). None = nao e daqui."""
    if not acao.startswith("canal"):
        return None
    codigo = str(dados.get("codigo") or "")
    botoes = {
        "canal": tela,
        "canal_video": lambda: video(codigo),
        "canal_credencial": escolher_credencial,
        "canal_ligar": lambda: ligar(bool(dados.get("publicar"))),
        "canal_desligar": desligar,
        "canal_atualizar": atualizar,
        "canal_contas": lambda: escolher_contas(bool(dados.get("sim"))),
        "canal_chat": lambda: ligar_chat(bool(dados.get("sim"))),
        "canal_anotar": lambda: anotar(codigo, dados.get("assistiu")),
        "canal_abrir": lambda: abrir_no_youtube(codigo, dados.get("t")),
        "canal_aprendido": aprendido,
        "canal_correcoes": correcoes,
        "canal_corrigir": lambda: corrigir_videos(str(dados.get("fazer")), dados),
        "canal_final": lambda: escolher_final(str(dados.get("valor") or "")),
        "canal_peso": lambda: mudar_peso(str(dados.get("fazer")), str(dados.get("criterio") or ""), dados.get("lado")),
    }
    return botoes[acao]() if acao in botoes else None
