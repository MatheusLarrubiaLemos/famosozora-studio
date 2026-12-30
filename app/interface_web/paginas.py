# DADOS E BOTOES das telas Publicacao, Reels e TikTok, Configuracoes e Liberar espaco da interface nova (telas em
# HTML, docs/INTERFACE_NOVA.md). Usa os motores (publicacao/fila.py, publicacao/claude_pc.py,
# redes_sociais/*, nucleo/espaco.py); aqui so transforma em texto pronto para a tela e faz o que cada botao pede.
import os
import uuid
from pathlib import Path

from interface_web.acoes import Aviso  # a mesma frase-de-aviso dos outros botoes
from nucleo.comum import carregar_config, ler_ajustes, salvar_ajustes, salvar_config
from nucleo.registro import registrar

TEXTO_STATUS = {"na fila": "na fila", "enviando": "com o Claude...", "agendado": "agendado", "publicado": "no ar",
                "erro": "erro"}  # fmt: skip
STATUS_REDE = {"pendente": "—", "postando": "postando...", "postado": "postado", "erro": "erro",
               "conferir": "conferir", "precisa_login": "entrar de novo", "pulado": "pulado"}  # fmt: skip




# ====================================================================== PUBLICACAO: a fila
def fila_da_tela() -> dict:
    from interface_web import envio
    from publicacao import fila
    from publicacao.horario import para_caixa, texto_horario
    from publicacao.pacote import codigo_enviado

    todos = fila.ordenados()
    itens = [i for i in todos if not i.get("oculto")]
    ativos = [i for i in itens if i["status"] != "publicado"]
    no_ar = [i for i in itens if i["status"] == "publicado"][::-1]
    linhas = [{"id": i["id"], "quando": texto_horario(i["horario"]), "tipo": "Short" if i["tipo"] == "short" else "Longo",
               "titulo": fila.titulo_na_lista(i), "status": i["status"],
               "situacao": "enviando..." if i["status"] == "enviando" and i.get("modo") == fila.DIRETO
               else TEXTO_STATUS.get(i["status"], i["status"]), "link": i.get("link") or "",
               "erro": i.get("erro") or "", "pacote": bool(i.get("pacote")), "projeto": i.get("projeto", ""),
               "avisos": i.get("avisos") or [], "enviado": bool(codigo_enviado(i)), "caixa": para_caixa(i["horario"])}
              for i in ativos + no_ar]  # fmt: skip
    return {"itens": linhas, "escondidos": len(todos) - len(itens), "modo": envio.frase_do_modo(),
            "direto": envio.modo() == envio.DIRETO}  # fmt: skip


def conferir_fila() -> list:
    """Ve se o Claude (ou o envio direto) terminou algum (resultado.json) e devolve as frases para avisar no canto."""
    from interface_web import envio
    from publicacao import fila
    from publicacao.horario import texto_horario
    from publicacao.rascunhos import marcar_no_projeto

    avisos, enviava = [], envio.rodando()  # antes de conferir: o envio pode terminar entre uma coisa e outra
    try:
        mudados = fila.conferir()
    except Exception:
        return avisos
    for item, _antes in mudados:
        if item["status"] in ("agendado", "publicado"):
            try:
                marcar_no_projeto(item)
            except Exception as e:  # noqa: BLE001 - um projeto com problema nao pode calar o aviso dos outros
                registrar(f"publicação: não consegui anotar em {item.get('projeto')}", e)
        if item["status"] == "agendado":
            falta = "; ".join(item.get("avisos") or [])
            avisos.append({"texto": f"Agendado: {item['titulo'][:50]} · {texto_horario(item['horario'])}"
                           + (f". Faltou: {falta[:160]}" if falta else ""), "tipo": "aviso" if falta else "ok"})  # fmt: skip
        elif item["status"] == "erro":
            avisos.append({"texto": f"Erro ao publicar: {item['titulo'][:50]} · {item['erro'][:120]}", "tipo": "erro"})
    try:
        return avisos + envio.vigiar(enviava)
    except Exception as e:  # noqa: BLE001 (a lista tem que abrir)
        registrar("envio direto: não consegui conferir", e)
        return avisos


def acao_fila(acao: str, ids: list, dados: dict) -> dict:
    """Os botoes da tela Publicacao (o que o botao direito da tela antiga fazia)."""
    from interface_web import envio
    from publicacao import fila
    from publicacao.pacote import codigo_enviado, texto_pedido
    from publicacao.rascunhos import marcar_no_projeto

    itens = [it for it in (fila.pegar(i) for i in ids) if it]
    if acao == "fila_limpar":
        n = fila.limpar_concluidos()
        return {"texto": f"Lista limpa: {n} vídeo(s) escondidos." if n else "Nada para limpar."}
    if acao == "fila_mostrar_escondidos":
        fila.mostrar_escondidos()
        return {}
    if acao == "fila_apagar_tudo":
        from nucleo.limpeza import tamanho_txt
        from publicacao import pacote

        envio.barrar_enviando(fila.itens())
        tirados = fila.apagar_tudo()
        pares = [(i["id"], pasta) for i in tirados if (pasta := pacote.pasta_segura(i))]
        texto = f"Fila apagada: {len(tirados)} vídeo(s) tirados."
        if pares:
            r = pacote.mandar_pacotes_para_lixeira(pares)
            texto += f" Pacotes na Lixeira ({tamanho_txt(sum(b for _, ok, b in r if ok))})."
        return {"texto": texto}
    if not itens:
        raise Aviso("Escolha um vídeo da lista.")
    it = itens[0]
    if acao in ("fila_tirar", "fila_publicado", "fila_agendado"):
        envio.barrar_enviando(itens)
    if acao == "fila_tirar":
        for i in itens:
            fila.remover(i["id"])
        return {"texto": "Tirado da fila. O vídeo e o pacote continuam na pasta."}
    if acao == "fila_publicado":
        for i in itens:
            if i["status"] != "publicado":
                marcar_no_projeto(fila.atualizar(i["id"], status="publicado", erro=""))
        return {}
    if acao == "fila_agendado":
        marcar_no_projeto(fila.atualizar(it["id"], status="agendado", link=str(dados.get("link") or "").strip(), erro=""))
        return {}
    if acao == "fila_copiar_pedido":
        if codigo_enviado(it):
            raise Aviso("Esse vídeo já foi enviado pelo Studio: o pedido faria o Claude enviar de novo.")
        return {"copiar": texto_pedido([it]), "texto": "Pedido copiado. Cole (Ctrl+V) na conversa com o Claude."}
    if acao == "fila_abrir":
        from interface_web.acoes import abrir

        if it.get("link"):
            import webbrowser

            webbrowser.open(it["link"])
            return {}
        return {"ok": abrir(it.get("pacote") or "")}
    if acao == "fila_assistir":
        from interface_web.acoes import abrir

        return {"ok": abrir(it.get("video_pacote") or it["video"])}
    if acao == "fila_mandar_de_novo":
        podem = [i for i in itens if i["status"] in ("na fila", "enviando", "erro")]
        if dados.get("todos_com_erro"):
            podem = [i for i in fila.ordenados() if i["status"] in ("erro", "enviando") and not i.get("oculto")]
        podem = envio.sem_os_que_vao(podem)
        if not podem:
            raise Aviso("Nenhum vídeo para mandar de novo.")
        return {"tarefa": publicar(podem).id}
    raise Aviso("Esse botão não existe.")


# ---------------------------------------------------------------- "Video relacionado" dos Shorts (a pendencia)
def relacionados_da_tela() -> dict:
    """Os Shorts que ja foram para o YouTube e estao sem o "Video relacionado" (publicacao/relacionado.py): quantos ja
    dao para ligar, quantos esperam o video longo e quantos nao tem um."""
    from publicacao import relacionado
    from publicacao.horario import texto_horario

    def quando(texto):
        try:
            return texto_horario(texto)
        except (TypeError, ValueError):
            return ""

    r = relacionado.ler_resultados()  # o Claude terminou algum pedido?
    avisos = []
    if r["feitos"]:
        avisos.append({"texto": f"Vídeo relacionado: o Claude ligou {r['feitos']} Short(s) ao vídeo longo.", "tipo": "ok"})
    if r["faltas"]:
        avisos.append({"texto": f"Vídeo relacionado: {r['faltas']} Short(s) ficaram sem (o motivo está na lista).",
                       "tipo": "aviso"})  # fmt: skip
    itens, conta = [], {relacionado.NO_AR: 0, relacionado.VAI_SAIR: 0, relacionado.SEM_LONGO: 0}
    for p in relacionado.pendencias():
        conta[p["estado"]] += 1
        pode = p["estado"] == relacionado.NO_AR
        situacao = p["espera"]
        if pode and p["pedido_em"]:
            situacao = f"com o Claude desde {quando(p['pedido_em'])}"
        elif pode:
            situacao = f"não deu: {p['motivo']}" if p["motivo"] else "já dá para ligar"
        itens.append({"chave": p["chave"], "titulo": p["titulo"], "link": p["link"], "projeto": p["projeto"],
                      "quando": quando(p["horario"]), "alvo": p["alvo"], "alvo_titulo": p["alvo_titulo"], "pode": pode,
                      "pedido": pode and bool(p["pedido_em"]), "erro": bool(p["motivo"]), "situacao": situacao})  # fmt: skip
    return {"itens": itens, "prontos": conta[relacionado.NO_AR], "esperando": conta[relacionado.VAI_SAIR],
            "sem_longo": conta[relacionado.SEM_LONGO], "avisos": avisos}  # fmt: skip


def acao_relacionado(acao: str, dados: dict) -> dict:
    """Os botoes da lista: pedir ao Claude (so os marcados), ja esta ligado, nao precisa e escolher o video."""
    from interface_web import acoes
    from publicacao import relacionado

    chaves = [str(c) for c in dados.get("chaves") or []]
    if not chaves:
        raise Aviso("Marque pelo menos um Short da lista.")
    if acao == "relacionado_pedir":
        try:
            r = relacionado.mandar(chaves, acoes.copiar, bool(dados.get("so_arquivo")))
        except (ValueError, RuntimeError, OSError) as e:
            raise Aviso(str(e)) from None
        return {"texto": r["aviso"], "quantos": r["quantos"], "pedido": str(r["pedido"])}
    if acao == "relacionado_feito":
        relacionado.anotar(chaves, situacao=relacionado.FEITO)
        return {"texto": f"{len(chaves)} Short(s) marcados como ligados."}
    if acao == "relacionado_dispensar":
        relacionado.anotar(chaves, situacao=relacionado.DISPENSADO)
        return {"texto": f"{len(chaves)} Short(s) saíram da lista."}
    if acao == "relacionado_alvo":
        codigo = relacionado.codigo_do_video(dados.get("link"))
        if not codigo:
            raise Aviso("Esse link não é de um vídeo do YouTube. Copie o link do vídeo (ex.: https://youtu.be/...).")
        relacionado.anotar(chaves, alvo=f"https://youtu.be/{codigo}")
        return {}
    raise Aviso("Esse botão não existe.")


def publicar(itens: list, so_arquivo: bool = False):
    """Manda pelo jeito que vale agora: o proprio Studio (envio.py) ou o Claude no Chrome. O que o Studio ja enviou nunca vai
    para o Claude: subiria duas vezes."""
    from interface_web import envio
    from publicacao.pacote import codigo_enviado

    enviados = [i for i in itens if codigo_enviado(i)]
    if envio.modo() == envio.DIRETO:
        return envio.mandar(itens)
    if enviados and not envio.tela()["pode"]:
        raise Aviso("Tem vídeo que o Studio já enviou e não terminou. Para terminar, dê de novo a permissão de enviar "
                    "(Canal > Conta) ou marque a data no YouTube Studio.")  # fmt: skip
    tarefa = envio.mandar(enviados) if enviados else None
    novos = [i for i in itens if i not in enviados]
    return enviar_ao_claude(novos, so_arquivo) if novos else tarefa


def enviar_ao_claude(itens: list, so_arquivo: bool = False):
    """Monta os pacotes (pode copiar o video inteiro: roda numa linha separada) e manda o pedido ao Claude.
    Vira uma tarefa ("Publicar no YouTube") que aparece no Rodando agora; o aviso final diz o que fazer.
    so_arquivo=True (automacao): so grava o pedido, sem abrir o Claude nem copiar (o Claude ja esta trabalhando)."""
    from interface_web import acoes
    from publicacao import claude_pc, fila

    def trabalho(t):
        total = max(1, len(itens))

        def progresso(k, _total, fracao):
            t.escrever(f"[{k + 1}/{total}] Montando o pacote {k + 1} de {total} · {round(100 * (k + fracao) / total)}%\n")

        try:
            claude_pc.preparar(itens, progresso)
        except Exception as e:
            for it in itens:
                fila.atualizar(it["id"], status="erro", erro=f"não consegui montar o pacote: {e}")
            raise
        copiado = {}
        try:
            r = claude_pc.enviar(itens, copiar=lambda texto: copiado.update(texto=texto), so_arquivo=so_arquivo)
        except (RuntimeError, OSError) as e:
            for it in itens:
                fila.atualizar(it["id"], status="erro", erro=str(e))
            raise
        if copiado.get("texto"):
            acoes.copiar(copiado["texto"])
        t.aviso_final = r["aviso"]
        return r

    return acoes.rodar_funcao("Publicar no YouTube", trabalho, itens[0].get("projeto", "") if itens else "")


# ====================================================================== PUBLICAR: a revisao antes de publicar
_revisoes = {}  # id -> lista de rascunhos (ainda nao gravados na fila)
_perguntados = {}  # id -> as frases que ja foram mostradas em "Publicar assim mesmo?"


def _da_serie(it: dict) -> bool:
    """Video de melhores momentos (Completo, Parte 1, Top 10): cada um e um arquivo solto, que da para excluir sozinho."""
    from nucleo.comum import PASTA_SHORTS, ler_json

    projeto = ler_json(PASTA_SHORTS / str(it.get("projeto") or "_") / "projeto.json", {}) or {}
    return it["tipo"] == "longo" and projeto.get("tipo") == "melhores_serie"


def _para_tela(it: dict, todos: list, contexto, direto: bool = False, titulos=()) -> dict:
    from interface_web.embalagem import achados
    from publicacao import fila, series
    from publicacao.horario import para_caixa, texto_horario
    from publicacao.pacote import LIMITE_TITULO
    from publicacao.rascunhos import longo_junto, tem_marca
    from publicacao.relacionado import frase_da_revisao

    avisos = []
    if it["tipo"] == "short" and tem_marca(it):
        longo = longo_junto(it, todos)
        if longo:
            avisos.append("O link do vídeo longo entra sozinho na descrição: [link do vídeo longo] vira o link dele na "
                          "hora de agendar.")  # fmt: skip
            if it["horario"] < longo["horario"]:
                avisos.append("Este Short sai antes do vídeo longo: o link só abre quando o longo ficar público.")
        else:
            avisos.append("O vídeo longo deste projeto ainda não tem link, então o Short vai com o link do canal. "
                          "Para ir com o link do longo, publique o episódio junto (Publicar o episódio).")  # fmt: skip
    serie = it.get("serie") or {}
    if it["tipo"] == "longo" and serie and not series.tem_o_numero(it["titulo"], serie.get("episodio")):
        avisos.append(f"Clique em “Aplicar no título e na data” para pôr o Ep. {serie.get('episodio')} no título.")
    video = it.get("video") or ""
    return {"id": it["id"], "tipo": it["tipo"], "projeto": it.get("projeto", ""), "titulo": it["titulo"],
            "titulo_lista": fila.titulo_na_lista(it), "horario": para_caixa(it["horario"]),
            "quando": texto_horario(it["horario"]), "descricao": it.get("descricao") or "",
            "tags": ", ".join(it.get("tags") or []), "playlist": it.get("playlist", ""), "thumb": it.get("thumb") or "",
            "serie": {"nome": serie.get("nome", ""), "episodio": serie.get("episodio", "") or "",
                      "dia": series.nome_do_dia(serie.get("dia"))},
            "video": video, "tem_video": bool(video) and Path(video).exists(), "avisos": avisos,
            "relacionado": frase_da_revisao(it, contexto, direto) if it["tipo"] == "short" else "",
            "pode_thumb": direto or it["tipo"] == "longo", "pode_excluir": _da_serie(it),
            "achados": achados(it, [*titulos, *(x["titulo"] for x in todos if x is not it)]),
            "limite": LIMITE_TITULO}  # fmt: skip


def _retrato_revisao(id_: str) -> dict:
    from interface_web import embalagem, envio
    from publicacao import ordem_shorts, series
    from publicacao.relacionado import Contexto

    itens = _revisoes[id_]
    direto = envio.modo() == envio.DIRETO
    contexto = Contexto(itens)  # le a fila e os projetos uma vez so, para todos os Shorts da revisao
    titulos = embalagem.outros_titulos(itens)
    return {"id": id_, "itens": [_para_tela(i, itens, contexto, direto, titulos) for i in itens], "series": sorted(series.todas()),
            "aviso": ordem_shorts.aviso_de_sequencia(itens),
            "dias": [series.SEM_DIA, *series.NOMES_DOS_DIAS],
            "modo": envio.frase_do_modo(), "direto": direto}  # fmt: skip


def abrir_revisao(itens: list) -> dict:
    id_ = uuid.uuid4().hex[:10]
    _revisoes[id_] = itens
    return _retrato_revisao(id_)


def _info(nome: str) -> dict:
    from interface_web.acoes import _pasta
    from nucleo.projetos import info_projeto

    return info_projeto(_pasta(nome))


def revisar_shorts(nome: str, numeros=None) -> dict:
    from publicacao.rascunhos import rascunhos_de_shorts, shorts_prontos

    info = _info(nome)
    prontos = shorts_prontos(info)
    numeros = prontos if not numeros else [n for n in numeros if n in prontos]
    if not numeros:
        raise Aviso("Nenhum Short para publicar: os prontos já foram publicados ou estão na fila (veja na tela "
                    "Publicação).")  # fmt: skip
    return abrir_revisao(rascunhos_de_shorts(info, numeros))


def revisar_todos_os_shorts() -> dict:
    """O estoque inteiro: cobre primeiro os dias que ficaram sem Short e intercala os jogos (publicacao/ordem_shorts.py)."""
    from nucleo.projetos import listar_projetos
    from publicacao import fila, ordem_shorts
    from publicacao.horario import dias_para_o_estoque
    from publicacao.rascunhos import rascunhos_de_shorts, shorts_prontos

    ocupados = fila.horarios_de_shorts()
    itens = []
    for info in reversed(listar_projetos()):  # os projetos mais antigos primeiro
        if info.get("tipo") == "compilacao":
            continue
        numeros = shorts_prontos(info)
        if numeros:
            itens += rascunhos_de_shorts(info, numeros, ocupados + [i["horario"] for i in itens])
    if not itens:
        raise Aviso("Nenhum Short pronto para publicar: todos já foram publicados ou estão na fila (veja na tela "
                    "Publicação).")  # fmt: skip
    datas = dias_para_o_estoque(ocupados, len(itens), ordem_shorts.hora_dos_shorts())
    return abrir_revisao(ordem_shorts.organizar(itens, datas=datas))


def precisa_textos_do_episodio(nome: str) -> bool:
    """Episodio pronto sem titulo (feito so no editor): o Claude escreve antes de abrir a revisao."""
    from nucleo import claude_local
    from nucleo.comum import ler_json
    from publicacao.rascunhos import episodio_do_projeto
    from videos_longos.pedido_edicao import para_interno

    info = _info(nome)
    pasta = info["pasta"]
    if info.get("tipo") == "compilacao":
        return False
    dados = para_interno(ler_json(pasta / "edicao.json", {}) or {}) or {}
    if str(dados.get("titulo") or "").strip() or not episodio_do_projeto(pasta):
        return False
    return (pasta / "transcricao_para_claude.txt").exists() and claude_local.disponivel()


def pedir_textos_do_episodio(nome: str, automatico: bool = False):
    from interface_web import acoes
    from videos_longos.edicao_com_claude import salvar_textos, textos_longo

    pasta = _info(nome)["pasta"]
    cfg = carregar_config()

    def trabalho(t):
        def progresso(parte, total, texto=""):
            t.escrever(f"[{parte}/{total}] {texto}\n")

        return textos_longo(pasta, nome, cfg, t.cancelar, progresso, lambda texto, *a: t.escrever(str(texto) + "\n"))

    return acoes.rodar_funcao(
        "Título do episódio", trabalho, nome, lambda textos: salvar_textos(pasta, textos), automatico
    )


def revisar_longo(nome: str, com_shorts: bool | None = None) -> dict:
    """O rascunho do episodio (ou um por episodio, se a live foi separada). com_shorts=None: so pergunta."""
    from publicacao import fila
    from publicacao.horario import texto_horario
    from publicacao.rascunhos import (
        episodios_da_live,
        rascunho_longo,
        rascunhos_da_serie,
        rascunhos_de_longos,
        rascunhos_de_shorts,
        shorts_prontos,
    )

    info = _info(nome)
    if info.get("tipo") == "melhores_serie":  # completo (ou partes) + Top 10
        if info.get("proximo_longo") == "serie_escolher":
            raise Aviso("Esta série tem duas durações prontas: escolha antes qual vai ao ar (“Assistir e escolher”).")
        itens = rascunhos_da_serie(info)
        if not itens:
            raise Aviso("Nenhum vídeo deste projeto esperando publicação: gere o vídeo antes (os já agendados estão na "
                        "tela Publicação).")  # fmt: skip
        return abrir_revisao(itens)
    prontos = shorts_prontos(info)
    varios = len(episodios_da_live(info["pasta"])) > 1
    if varios:
        itens, avisos = rascunhos_de_longos(info)
        if not itens:
            raise Aviso(" ".join(avisos) or "Nenhum episódio esperando publicação: gere os episódios no editor "
                        "(os já agendados estão na tela Publicação).")  # fmt: skip
    else:
        item = rascunho_longo(info)
        if not item:
            raise Aviso("Gere o episódio antes de publicar.")
        ja = fila.na_fila(item["video"])
        if ja:
            raise Aviso(f"Esse episódio já está na fila ({ja['status']}, {texto_horario(ja['horario'])}).")
        itens = [item]
    if prontos and com_shorts is None:
        return {"pergunta_shorts": len(prontos), "varios": varios}
    if prontos and com_shorts:
        if varios:
            depois_de = {i["episodio"]["id"]: i["horario"] for i in itens}
            itens += rascunhos_de_shorts(info, prontos, referencia=itens[0]["horario"], depois_de=depois_de)
        else:
            itens += rascunhos_de_shorts(info, prontos, referencia=itens[0]["horario"])
    return abrir_revisao(itens)


def _guardar(it: dict, campos: dict):
    """Passa o que esta nas caixas da tela para o rascunho. Da Aviso se a data ou o numero da serie estiverem errados."""
    from publicacao import series
    from publicacao.horario import iso, ler_caixa

    try:
        quando = ler_caixa(str(campos.get("horario") or ""))
    except ValueError as e:
        raise Aviso(f"Data e hora: {e}") from None
    if it["tipo"] == "longo":
        s = campos.get("serie") or {}
        nome = " ".join(str(s.get("nome") or "").split())
        if nome:
            try:
                numero = int(s.get("episodio"))
            except (TypeError, ValueError):
                numero = 0
            if numero < 1:
                raise Aviso("Série: o número do episódio precisa ser 1, 2, 3...")
            it["serie"] = {"nome": nome, "episodio": numero, "dia": series.dia_do_nome(str(s.get("dia") or ""))}
        else:
            it.pop("serie", None)
    if campos.get("motivo") is not None:
        it["motivo_repetido"] = " ".join(str(campos["motivo"]).split())[:200]
    if campos.get("thumb") is not None:
        it["thumb"] = str(campos.get("thumb") or "") or it.get("thumb")
    it.update(titulo=" ".join(str(campos.get("titulo") or "").split()), horario=iso(quando),
              descricao=str(campos.get("descricao") or "").strip(), playlist=str(campos.get("playlist") or "").strip(),
              tags=[t.strip().lstrip("#") for t in str(campos.get("tags") or "").split(",") if t.strip()])  # fmt: skip


def mudar_revisao(id_: str, campos_por_item: dict, aplicar_serie: str = "") -> dict:
    """Guarda as caixas (de todos os itens que a tela mandou) e, com aplicar_serie, poe o #N e o dia fixo."""
    from publicacao import series

    if id_ not in _revisoes:
        raise Aviso("Essa revisão já foi fechada. Abra de novo.")
    itens = {i["id"]: i for i in _revisoes[id_]}
    for k, campos in (campos_por_item or {}).items():
        if k in itens:
            _guardar(itens[k], campos)
    if aplicar_serie and aplicar_serie in itens:
        it = itens[aplicar_serie]
        serie = dict(it.get("serie") or {})
        if serie:
            serie["playlist"] = series.da_serie(serie["nome"]).get("playlist", "")
        series.aplicar(it, serie)
    return _retrato_revisao(id_)


def tirar_da_revisao(id_: str, item: str, campos_por_item: dict, excluir: bool = False) -> dict:
    """Tira um video da revisao (issue #41). excluir = manda tambem o arquivo para a Lixeira (so os de melhores momentos; episodio
    e Short tem o Excluir deles). O que estava escrito nas caixas dos outros videos fica."""
    itens = _revisoes.get(id_)
    if itens is None:
        raise Aviso("Essa revisão já foi fechada. Abra de novo.")
    it = next((i for i in itens if i["id"] == item), None)
    if it is None:
        raise Aviso("Esse vídeo não está mais na lista.")
    texto = "Tirado da lista. O vídeo continua no PC."
    for outro in itens:  # antes de excluir: data errada na caixa de outro video avisa sem ter mexido em nada
        if outro is not it and outro["id"] in (campos_por_item or {}):
            _guardar(outro, campos_por_item[outro["id"]])
    if excluir:
        _excluir_da_serie(it)
        texto = "O vídeo foi para a Lixeira."
    _revisoes[id_] = [i for i in itens if i is not it]
    return {"revisao": _retrato_revisao(id_), "texto": texto}


def _excluir_da_serie(it: dict):
    from interface_web import serie
    from nucleo.limpeza import mandar_para_lixeira
    from publicacao import fila

    if not _da_serie(it):
        raise Aviso("Este vídeo não dá para excluir por aqui.")
    serie._livre(it["projeto"])
    video = Path(it["video"])
    if fila.na_fila(video):
        raise Aviso("Esse vídeo já está na fila de publicação (veja a tela Publicação).")
    if not mandar_para_lixeira([video]):
        raise Aviso("Não consegui mandar para a Lixeira. Feche o vídeo se ele estiver aberto e tente de novo.")
    mandar_para_lixeira([Path(a) for a in it.get("legendas") or []])


def proximo_da_serie(nome: str) -> dict:
    from publicacao import series

    conhecida = series.da_serie(nome)
    if not conhecida:
        return {}
    return {"episodio": int(conhecida.get("episodio") or 0) + 1, "dia": series.nome_do_dia(conhecida.get("dia"))}


def _no_meio_do_conserto(itens: list) -> list:
    """O corretor do modo automatico esta mexendo neste video? Ele para antes, ou a pessoa espera: o que vai ao ar e o que ela viu."""
    from automatico import motor, passos

    erros = []
    for it in itens:
        chave = f"short:{it.get('n')}" if it["tipo"] == "short" else f"longo:{passos.ident(it)}"
        if porque := motor.motor().vai_publicar(str(it.get("projeto") or ""), chave):
            erros.append(f"{it['titulo'][:40] or it['video']}: {porque}")
    return erros


def confirmar_revisao(id_: str, campos_por_item: dict, so_arquivo: bool = False, assim_mesmo: bool = False) -> dict:
    """Poe na fila e manda. {"erros": [...]} = nao da; {"perguntar": [...]} = so com o dono dizendo que e assim mesmo."""
    from interface_web import embalagem
    from publicacao import conferencia, fila, series
    from publicacao.horario import agora, iso
    from publicacao.pacote import problemas_do_item
    from publicacao.rascunhos import ligar_links_dos_shorts

    mudar_revisao(id_, campos_por_item)
    itens = _revisoes[id_]
    erros, dias = [], set()
    for it in itens:
        nome = it["titulo"][:40] or it["video"]
        erros += [f"{nome}: {p}" for p in problemas_do_item(it)]
        if fila.na_fila(Path(it["video"])):
            erros.append(f"{nome}: já está na fila de publicação (veja a tela Publicação)")
        if it["horario"] <= iso(agora()):
            erros.append(f"{nome}: a data e hora já passou")
        if it["tipo"] == "short":
            dia = it["horario"][:10]
            if dia in dias:
                erros.append(f"{nome}: dois Shorts no mesmo dia ({dia[8:10]}/{dia[5:7]}). Um por dia.")
            dias.add(dia)
    if erros:
        return {"erros": _ate_12(erros)}
    # o "assim mesmo" so vale para o que ja foi mostrado: defeito novo (ou nunca dito a ninguem) pergunta
    param = embalagem.que_param(itens) + conferencia.que_param(itens)
    vistos = _perguntados.get(id_, set()) if assim_mesmo else set()
    novos = [p for p in param if p not in vistos]
    if novos:
        _perguntados[id_] = vistos | set(novos)
        return {"perguntar": _ate_12(novos)}
    if erros := _no_meio_do_conserto(itens):
        return {"erros": erros}
    _perguntados.pop(id_, None)
    if _revisoes.pop(id_, None) is None:  # dois cliques ao mesmo tempo: so o primeiro vale
        raise Aviso("Essa revisão já foi confirmada.")
    from aprendizado import sinais, sinais_longo
    from canal import partes

    for it in itens:
        if it["tipo"] == "short" and (como_era := partes.ao_publicar(it)):
            it["partes"] = como_era
        if it.get("playlist"):
            salvar_ajustes({f"ultima_playlist_{it['tipo']}": it["playlist"]})
        series.lembrar(it)
    ligar_links_dos_shorts(itens)
    fila.adicionar(itens)
    sinais.ao_postar(itens)  # o que voce mudou antes de postar ensina o Studio (aprendizado/sinais.py)
    sinais_longo.ao_postar(itens)  # e o que voce devolveu ou cortou a mais nos episodios (aprendizado/sinais_longo.py)
    embalagem.lembrar_thumbs(itens)
    conferencia.lembrar_motivos(itens)
    return {"tarefa": publicar(itens, so_arquivo).id, **({"assim_mesmo": param} if param else {})}


def _ate_12(frases: list) -> list:
    """Cabe na tela, mas diz quantas ficaram de fora e de quais videos."""
    resto = frases[12:]
    if not resto:
        return frases
    nomes = list(dict.fromkeys(f.split(": ", 1)[0] for f in resto))
    return [*frases[:12], f"E mais {len(resto)}, em: {', '.join(f'“{n}”' for n in nomes)}."]


def fechar_revisao(id_: str):
    _perguntados.pop(id_, None)
    _revisoes.pop(id_, None)


# ====================================================================== REELS E TIKTOK
def _ativas(cfg: dict) -> list:
    from redes_sociais.estado import REDES

    return [r for r in (cfg.get("redes_sociais_redes") or list(REDES)) if r in REDES] or list(REDES)


def _linhas_redes(mais_antigos=False, escondidos=False) -> tuple:
    from publicacao import fila
    from publicacao.horario import agora
    from redes_sociais import estado, lista

    dados = estado.ler()
    cfg = carregar_config()
    return lista.linhas(fila.itens(), dados, agora(), cfg, mais_antigos, escondidos), dados, cfg


def robo_rodando() -> bool:
    from interface_web import acoes
    from redes_sociais import estado

    vivo = any(t["modulo"].startswith("redes_sociais.") and t["situacao"] == "rodando" for t in acoes.tarefas())
    return vivo or estado.robo_rodando()


def redes_da_tela(mais_antigos=False) -> dict:
    from redes_sociais import estado, legenda, lista
    from redes_sociais.estado import NOME_REDE, REDES

    try:
        for _id, rede, status in estado.consertar_robos_mortos(robo_rodando()):
            registrar(f"redes sociais: robo parou no meio ({rede} -> {status})")
    except Exception as e:
        registrar("redes sociais: conferir robo parado", e)
    try:
        linhas, dados, cfg = _linhas_redes(mais_antigos)
    except Exception as e:
        registrar("redes sociais: nao consegui montar a lista", e)
        linhas, dados, cfg = [], estado.vazio(), carregar_config()
    ativas = _ativas(cfg)
    saida = []
    for linha in linhas:
        est = linha["estado"]
        if linha["video"] is None:
            sit = "vídeo não encontrado"
        elif linha["nao_confirmado"]:
            sit = "YouTube não confirmou"
        elif not linha["liberado"]:
            sit = f"libera às {linha['horario'].strftime('%H:%M')}"
        else:
            sit = "concluído" if linha["concluido"] else "liberado"
        status = [est[r]["status"] for r in REDES]
        cor = ("erro" if "erro" in status else "atencao" if any(s in ("conferir", "precisa_login", "postando")
               for s in status) or linha["nao_confirmado"] else "feito" if linha["concluido"]
               else "liberado" if linha["liberado"] else "espera")  # fmt: skip
        texto = legenda.base(linha["fila"], est.get("legenda_editada"))
        saida.append({"id": linha["id"], "quando": linha["horario"].strftime("%d/%m %H:%M"),
                      "titulo": linha["fila"].get("titulo", ""), "situacao": sit, "cor": cor,
                      "redes": {r: {"status": est[r]["status"], "texto": STATUS_REDE.get(est[r]["status"], ""),
                                    "erro": est[r].get("erro") or ""} for r in REDES},
                      "legenda": texto, "legenda_editada": bool(est.get("legenda_editada")),
                      "contas": {r: f"{legenda.tamanho(legenda.para_rede(texto, r)[0])}/{legenda.LIMITE}" for r in REDES},
                      "motivo": lista.motivo_desligado(linha, ativas), "liberado": linha["liberado"],
                      "tem_video": linha["video"] is not None, "link": linha["fila"].get("link") or ""})  # fmt: skip
    contas = {r: bool(dados["contas"][r].get("conectado")) for r in REDES}
    return {"linhas": saida, "contas": contas, "nomes": NOME_REDE, "ativas": ativas, "robo": robo_rodando(),
            "tem_robo": _tem_robo(), "dias": int(cfg.get("redes_sociais_dias_na_lista") or 7),
            "ajustes": {"navegador": cfg.get("redes_sociais_navegador") or "auto",
                        "janela": cfg.get("redes_sociais_janela") or "normal",
                        "modo": cfg.get("redes_sociais_modo") or "automatico",
                        "maximo": int(cfg.get("redes_sociais_maximo_por_dia") or 3)}}  # fmt: skip


def _tem_robo() -> bool:
    try:
        from redes_sociais.navegador import tem_biblioteca

        return tem_biblioteca()
    except Exception:
        return False


def acao_redes(acao: str, ids: list, dados: dict) -> dict:
    from interface_web import acoes
    from redes_sociais import estado, lista
    from redes_sociais.estado import NOME_REDE, REDES

    rede = str(dados.get("rede") or "")
    if acao in ("redes_conectar", "redes_testar", "redes_navegador"):
        if not _tem_robo():
            raise Aviso("Falta a parte do robô. Atualize o Studio.")
        if robo_rodando():
            raise Aviso("O robô está rodando agora. Espere ele terminar.")
        args = {"redes_conectar": ("redes_sociais.conectar", rede), "redes_testar": ("redes_sociais.postar", "--teste", rede),
                "redes_navegador": ("redes_sociais.conectar", "--abrir")}[acao]  # fmt: skip
        return {"tarefa": acoes.rodar_script(*args).id}
    if acao == "redes_ajustes":
        redes = [r for r in (dados.get("redes") or []) if r in REDES]
        if not redes:
            raise Aviso("Escolha pelo menos uma rede.")
        try:
            limite = max(1, min(10, int(dados.get("maximo"))))
        except (TypeError, ValueError):
            limite = 3
        salvar_config({"redes_sociais_navegador": dados.get("navegador") if dados.get("navegador") in ("chrome", "msedge") else "auto",
                       "redes_sociais_janela": "minimizada" if dados.get("janela") == "minimizada" else "normal",
                       "redes_sociais_modo": "assistido" if dados.get("modo") == "assistido" else "automatico",
                       "redes_sociais_redes": redes, "redes_sociais_maximo_por_dia": limite})  # fmt: skip
        return {"texto": "Ajustes do robô salvos."}
    if acao == "redes_apagar_login":
        from nucleo.limpeza import mandar_para_lixeira
        from redes_sociais.navegador import PASTA_PERFIS

        if robo_rodando():
            raise Aviso("O robô está rodando agora. Espere ele terminar.")
        if PASTA_PERFIS.exists() and not mandar_para_lixeira([PASTA_PERFIS]):
            raise Aviso("Não consegui mandar para a Lixeira. Feche a janela do robô e tente de novo.")
        for r in REDES:
            estado.marcar_conta(r, False)
        return {"texto": "Login do robô apagado (foi para a Lixeira)."}
    if acao == "redes_mostrar_escondidos":
        n = sum(1 for i in estado.ler()["itens"].values() if i.get("escondido"))

        def mostrar(d):
            for i in d["itens"].values():
                i["escondido"] = False

        if n:
            estado.alterar(mostrar)
        return {"texto": f"{n} Short(s) voltaram para a lista." if n else "Nenhum Short escondido."}
    linhas, dados_redes, cfg = _linhas_redes(True, True)
    escolhidas = [linha for linha in linhas if linha["id"] in ids]
    if not escolhidas:
        raise Aviso("Escolha um Short da lista.")
    linha = escolhidas[0]
    if acao == "redes_postar":
        if not _tem_robo():
            raise Aviso("Falta a parte do robô. Atualize o Studio.")
        if robo_rodando():
            raise Aviso("O robô já está rodando. Espere ele terminar.")
        ativas = _ativas(cfg)
        so = [r for r in (dados.get("so") or []) if r in REDES]
        redes = so or ativas
        alvos = [x for x in escolhidas if x["liberado"] and x["video"] is not None
                 and lista.redes_para_postar(x, ativas, redes)]  # fmt: skip
        if not alvos:
            raise Aviso("Nada para postar: selecione um Short liberado que ainda não foi postado.")
        faltam = [r for r in redes if not dados_redes["contas"][r].get("conectado")]
        if faltam:
            raise Aviso(f"O robô ainda não está conectado no {' e '.join(NOME_REDE[r] for r in faltam)}. "
                        "Conecte em “Contas do robô”.")  # fmt: skip
        maximo = int(cfg.get("redes_sociais_maximo_por_dia") or 3)
        cheias = [NOME_REDE[r] for r in redes if estado.postados_hoje(dados_redes, r) >= maximo]
        if cheias:
            raise Aviso(f"Hoje já foram {maximo} no {' e '.join(cheias)} (o limite do dia, para não parecer spam). "
                        "Poste amanhã, ou mude o limite em “Contas do robô”.")  # fmt: skip
        args = [x["id"] for x in alvos] + (["--redes", ",".join(redes)] if so else [])
        return {"tarefa": acoes.rodar_script("redes_sociais.postar", *args).id}
    if acao == "redes_legenda":
        from redes_sociais import legenda

        texto = str(dados.get("texto") or "").strip()
        if not texto:
            raise Aviso("A legenda não pode ficar vazia.")
        novo = None if texto == legenda.base(linha["fila"]) else texto
        estado.alterar(lambda d: estado.garantir_item(d, linha["fila"]).update(legenda_editada=novo))
        return {}
    if acao == "redes_voltar_legenda":
        estado.alterar(lambda d: estado.garantir_item(d, linha["fila"]).update(legenda_editada=None))
        return {}
    if acao == "redes_ja_esta":
        def mudar(d):
            estado.garantir_item(d, linha["fila"])
            estado.rede(d, linha["id"], rede).update(status="postado", erro="", postado_em=estado.agora_txt())

        estado.alterar(mudar)
        return {}
    if acao == "redes_status":
        status = "pulado" if dados.get("status") == "pulado" else "pendente"

        def mudar(d):
            estado.garantir_item(d, linha["fila"])
            estado.rede(d, linha["id"], rede).update(status=status, erro="", passo="")

        estado.alterar(mudar)
        return {}
    if acao == "redes_esconder":
        for x in escolhidas:
            estado.alterar(lambda d, x=x: estado.garantir_item(d, x["fila"]).update(escondido=True))
        return {}
    if acao == "redes_assistir":
        return {"ok": acoes.abrir(linha["video"]) if linha["video"] else False}
    if acao == "redes_print":
        for r in REDES:
            p = linha["estado"][r].get("print")
            if p and Path(p).is_file():
                return {"ok": acoes.abrir(p)}
        raise Aviso("Esse Short não tem print.")
    raise Aviso("Esse botão não existe.")


# ====================================================================== CONFIGURACOES
MM_LIGA = {"mm_top10": "Fazer o Top 10", "mm_comparar_duracao": "Oferecer a versão curta junto, para eu escolher a duração",
           "mm_camera_destaque": "Câmera em destaque na grande reação",
           "mm_zoom": "Zoom leve", "mm_camera_lenta": "Câmera lenta curta (só no clímax)",
           "mm_texto_contexto": "Texto pequeno de contexto (“5ª tentativa”)"}  # fmt: skip
MM_NUMERO = {"mm_min_por_hora": ("Minutos de vídeo por hora de gameplay", 0.5, 15),
             "mm_nota_minima": ("Nota mínima do material bom", 5, 9.5),
             "mm_piso_min": ("Duração mínima (min), se houver material bom", 0, 180),
             "mm_teto_parte": ("Passou disto (min), vira 2 partes", 30, 600),
             "mm_momento_min": ("Momento mais curto (s)", 5, 60), "mm_momento_max": ("Momento mais longo (s)", 30, 300),
             "mm_por_ep_max": ("Máximo de momentos por episódio (0 = o Studio calcula)", 0, 60)}  # fmt: skip
MM_ESCOLHA = {
    "mm_modelo_momentos": ("Quem marca os momentos", {"sonnet": "Sonnet (padrão)", "opus": "Opus", "haiku": "Haiku (mais barato)"}),
    "mm_modelo_roteiro": ("Quem monta o roteiro", {"opus": "Opus (padrão)", "sonnet": "Sonnet"}),
    "mm_musica_modo": ("Música", {"pontual": "Alguns pontos (padrão)", "cama": "O tempo todo, baixinha",
                                  "nenhuma": "Sem música"})}  # fmt: skip


def _melhores(cfg: dict) -> dict:
    return {"liga": [[c, t, bool(cfg.get(c))] for c, t in MM_LIGA.items()],
            "numeros": [[c, t[0], cfg.get(c)] for c, t in MM_NUMERO.items()],
            "escolhas": [[c, t, op, cfg.get(c)] for c, (t, op) in MM_ESCOLHA.items()]}  # fmt: skip


def _salvar_melhores(chave: str, valor):
    if chave in MM_LIGA:
        salvar_config({chave: bool(valor)})
    elif chave in MM_NUMERO:
        nome, a, b = MM_NUMERO[chave]
        try:
            numero = float(str(valor).replace(",", "."))
        except ValueError:
            raise Aviso("Use só números.") from None
        if not a <= numero <= b:
            raise Aviso(f"{nome}: use de {a:g} a {b:g}.")
        salvar_config({chave: int(numero) if numero == int(numero) else numero})
    elif chave in MM_ESCOLHA and valor in MM_ESCOLHA[chave][1]:
        salvar_config({chave: valor})
    else:
        raise Aviso("Esse ajuste não existe.")


def config_da_tela() -> dict:
    from interface_web import efeitos, envio
    from nucleo import codificador, espaco
    from nucleo.comum import APP_INSTALADO, MODELOS_CPU, PASTA_CANAL, com_ingles
    from nucleo.whisper import nucleos_fisicos
    from publicacao import claude_pc
    from shorts.cortes import maximo_de_shorts
    from versao import VERSAO

    cfg = carregar_config()
    return {"pasta": str(PASTA_CANAL), "sons_para_ouvir": efeitos.quantos_para_ouvir(), "versao": VERSAO, "instalado": APP_INSTALADO,
            "limite_espaco_gb": cfg.get("limite_espaco_gb", espaco.LIMITE_PADRAO_GB),
            "espaco_livre_minimo_gb": cfg.get("espaco_livre_minimo_gb", espaco.LIVRE_MINIMO_PADRAO_GB),
            "modo_claude": claude_pc.modo_escolhido(), "modos": claude_pc.MODOS, "ingles": com_ingles(),
            "envio": envio.tela(),
            "verificar_atualizacoes": bool(ler_ajustes().get("verificar_atualizacoes", True)),
            "maximo_shorts": maximo_de_shorts(cfg) or "", "whisper_threads": cfg.get("whisper_threads", 0), "modelo_cpu": cfg.get("modelo_cpu"),
            "modelos_cpu": MODELOS_CPU, "melhores": _melhores(cfg), "intel": codificador.resumo(cfg),
            "nucleos_fisicos": nucleos_fisicos(), "nucleos_logicos": os.cpu_count() or 1}  # fmt: skip


# os guias que os botoes abrem (docs\ no codigo; no app instalado, o montar_app.ps1 copia para a pasta do app)
GUIAS = {"novidades": "CHANGELOG.md", "como_usar": "COMO USAR.md", "publicar": "PUBLICAR.md", "diretrizes": "DIRETRIZES DO CANAL.md",
         "redes": "REDES SOCIAIS.md", "obs": "GRAVAR NO OBS.md", "canal": "LIGAR O CANAL.html"}  # fmt: skip


def acao_config(acao: str, dados: dict) -> dict:
    from interface_web import acoes
    from nucleo.comum import PASTA_CANAL, PASTA_CONFIG, PASTA_EFEITOS, PASTA_MUSICAS, PASTA_OUTRO, PASTA_PUBLICAR

    if acao == "config_abrir":
        from nucleo.comum import arquivo_descricao_padrao, preparar_pasta_outro

        qual = str(dados.get("qual") or "")
        if qual == "outro":
            preparar_pasta_outro()
        alvos = {"trabalho": PASTA_CANAL, "outro": PASTA_OUTRO, "musicas": PASTA_MUSICAS, "efeitos": PASTA_EFEITOS,
                 "publicar": PASTA_PUBLICAR, "vocabulario": PASTA_CONFIG / "vocabulario.txt",
                 "correcoes": PASTA_CONFIG / "correcoes.txt", "config": PASTA_CONFIG / "config.json",
                 "descricao": arquivo_descricao_padrao()}  # fmt: skip
        alvo = alvos.get(qual)
        if alvo is None:
            raise Aviso("Esse botão não existe.")
        if qual in ("musicas", "efeitos", "publicar"):
            Path(alvo).mkdir(parents=True, exist_ok=True)
        if not acoes.abrir(alvo):
            raise Aviso(f"Não achei {alvo}.")
        return {}
    if acao == "config_guia":
        from nucleo.comum import PASTA_APP

        nome = GUIAS.get(str(dados.get("qual") or ""), "COMO USAR.md")
        for arq in (PASTA_APP / nome, PASTA_APP / "docs" / nome):
            if arq.exists():
                acoes.abrir(arq)
                return {}
        raise Aviso(f"Não achei o guia {nome}.")
    if acao == "config_salvar":
        chave, valor = str(dados.get("chave") or ""), dados.get("valor")
        if chave in ("limite_espaco_gb", "espaco_livre_minimo_gb"):
            try:
                numero = float(str(valor).replace(",", "."))
            except ValueError:
                raise Aviso("Use só números (0 = desligado).") from None
            if numero < 0:
                raise Aviso("Use só números (0 = desligado).")
            salvar_config({chave: int(numero) if numero == int(numero) else numero})
        elif chave == "publicar_modo":
            from publicacao import claude_pc

            salvar_ajustes({"publicar_modo": valor if valor in claude_pc.MODOS else "auto"})
        elif chave == "traducao_ingles":
            salvar_config({"traducao_ingles": bool(valor)})
        elif chave == "maximo_shorts":
            texto = str(valor or "").strip()
            if texto and not (texto.isdigit() and int(texto) > 0):
                raise Aviso("Use um número inteiro (ex.: 8) ou deixe vazio.")
            salvar_config({"maximo_shorts": int(texto) if texto else None})
        elif chave == "modelo_cpu":
            from nucleo.comum import MODELOS_CPU

            if valor not in MODELOS_CPU:
                raise Aviso("Esse modelo não existe.")
            salvar_config({"modelo_cpu": valor, "modelo_cpu_escolhido": True})
        elif chave == "whisper_threads":
            texto = str(valor or "0").strip()
            if not texto.isdigit() or int(texto) > (os.cpu_count() or 64):
                raise Aviso(f"Use um número de 0 (automático) até {os.cpu_count() or 64}.")
            salvar_config({"whisper_threads": int(texto)})
        elif chave == "verificar_atualizacoes":
            salvar_ajustes({"verificar_atualizacoes": bool(valor)})
        elif chave.startswith("mm_"):
            _salvar_melhores(chave, valor)
        else:
            raise Aviso("Esse ajuste não existe.")
        return {}
    if acao == "config_login_claude":  # abre a janela do Claude Code para entrar na conta
        from publicacao import claude_pc

        claude_pc.abrir_login()
        return {}
    if acao == "config_conferir_login":
        from nucleo import claude_local

        r = claude_local.conferir_login()
        return {"logado": r["ok"], "texto": r["texto"]}
    if acao == "config_testar_claude":
        from publicacao import claude_pc

        caminho = claude_pc.achar_claude_code()
        versao = claude_pc.versao_claude_code(caminho) if caminho else None
        app = claude_pc.achar_app_claude()
        linhas = [f"Claude Code: {versao}" if versao else
                  (f"Achei o Claude Code em {caminho}, mas ele não respondeu." if caminho else
                   "Claude Code não encontrado (instale em claude.com/code, ou use o Cowork)."),
                  "App do Claude (Cowork) encontrado." if app else
                  "App do Claude não encontrado (o Studio abre o Claude no navegador).",
                  "Lembre: o Claude Code precisa do Claude in Chrome instalado no Chrome para publicar."]  # fmt: skip
        return {"texto": "\n".join(linhas), "ok": bool(versao) or bool(app)}
    if acao == "config_gpu":
        return {"tarefa": acoes.rodar_script("nucleo.ativar_gpu").id}
    raise Aviso("Esse botão não existe.")


# ====================================================================== LIBERAR ESPACO
_espaco = {"retrato": None}


def espaco_da_tela() -> dict:
    from interface_web import acoes
    from nucleo import espaco, limpeza
    from nucleo.espaco import ORDEM
    from nucleo.projetos import listar_projetos

    pastas = [i["pasta"] for i in listar_projetos()]
    from nucleo.comum import PASTA_SHORTS

    rodando = {str(PASTA_SHORTS / t["projeto"]) for t in acoes.tarefas() if t["projeto"] and t["situacao"] == "rodando"}
    r = espaco.retrato(pastas, rodando=rodando)
    _espaco["retrato"] = r
    sugeridos = {(str(pasta), cat) for pasta, cat, _ in r["sugestao"]}
    projetos = []
    for p in r["projetos"]:
        uso, chave = p["uso"], str(p["pasta"])
        cats = [c for c in ORDEM if uso.get(c)] + (["projeto"] if uso["projeto"] else [])
        aviso = ("Tem uma tarefa rodando neste projeto: espere ela terminar para liberar espaço aqui." if p.get("rodando")
                 else "Tem vídeo daqui na fila de publicação (agendado ou com o Claude)." if p["situacao"]["pendentes"]
                 else "")  # fmt: skip
        projetos.append({"nome": p["nome"], "situacao": p["situacao"]["texto"], "codigo": p["situacao"]["codigo"],
                         "ultimo_uso": espaco.ha_quanto_tempo(p["ultimo_uso"]), "aviso": aviso,
                         "travado": bool(p.get("rodando")),
                         "caixas": [{"cat": c, "nome": "Projeto inteiro" if c == "projeto" else espaco.NOMES[c],
                                     "tamanho": limpeza.tamanho_txt(uso["projeto"] if c == "projeto" else uso[c]),
                                     "marcado": (chave, c) in sugeridos and not p.get("rodando")} for c in cats]})  # fmt: skip
    return {"total": espaco.gb_txt(r["total"]), "livre": espaco.gb_txt(r["livre"]),
            "limite": espaco.gb_txt(r["limite"]) if r["limite"] else "", "passou": r["passou"],
            "pouco_livre": r["pouco_livre"], "minimo": espaco.gb_txt(r["minimo"]),
            "pct": min(100.0, 100.0 * r["total"] / r["limite"]) if r["limite"] else 0, "projetos": projetos}  # fmt: skip


def _escolha(marcados: list) -> set:
    r = _espaco["retrato"]
    por_nome = {p["nome"]: str(p["pasta"]) for p in r["projetos"]}
    return {(por_nome[m["nome"]], m["cat"]) for m in marcados or [] if m.get("nome") in por_nome}


def espaco_conta(marcados: list) -> dict:
    from nucleo import espaco

    r = _espaco["retrato"]
    if not r:
        return {"texto": ""}
    livre = espaco.liberado_pela_escolha(r["projetos"], _escolha(marcados))
    fica = max(0, r["total"] - livre)
    texto = f"Vai liberar {espaco.gb_txt(livre)} → fica {espaco.gb_txt(fica)}" + (
        f" de {espaco.gb_txt(r['limite'])}" if r["limite"] else "")
    return {"texto": texto if livre else "Marque o que mandar para a Lixeira.", "livre": livre}


def espaco_mandar(marcados: list):
    from interface_web import acoes
    from nucleo import espaco
    from nucleo.espaco import ORDEM, mandar

    r = _espaco["retrato"]
    if not r:
        raise Aviso("Abra a tela de novo para medir o espaço.")
    escolha = _escolha(marcados)
    pedidos = []
    for p in r["projetos"]:
        if p.get("rodando"):
            continue
        cats = [c for c in (*ORDEM, "projeto") if (str(p["pasta"]), c) in escolha]
        if cats:
            pedidos.append((p, cats))
    if not pedidos:
        raise Aviso("Marque o que mandar para a Lixeira.")

    def trabalho(t):
        from publicacao.pacote import marcar_pacotes_limpos

        t.escrever("Mandando para a Lixeira...\n")
        liberado, erros, pacotes = mandar(pedidos)
        marcar_pacotes_limpos([id_ for id_, ok, _ in pacotes if ok])
        espaco.limpar_cache()
        t.aviso_final = (f"{espaco.gb_txt(liberado)} foram para a Lixeira. O espaço só volta quando você esvaziar a "
                         "Lixeira do Windows.") + ("\n" + "\n".join(erros[:8]) if erros else "")  # fmt: skip
        return liberado

    return acoes.rodar_funcao("Liberar espaço", trabalho)


# ====================================================================== o roteador dos botoes destas telas
def executar(acao: str, dados: dict) -> dict | None:
    """None = nao e um botao destas telas (o acoes.executar procura nos outros)."""
    ids = [str(i) for i in (dados.get("ids") or [])]
    if acao == "fila":
        avisos = conferir_fila()
        return {**fila_da_tela(), "avisos": avisos}
    if acao == "redes":
        return redes_da_tela(bool(dados.get("mais_antigos")))
    if acao == "config":
        return config_da_tela()
    if acao.startswith("fila_"):
        return acao_fila(acao, ids, dados)
    if acao == "relacionados":
        return relacionados_da_tela()
    if acao.startswith("relacionado_"):
        return acao_relacionado(acao, dados)
    if acao.startswith("redes_"):
        return acao_redes(acao, ids, dados)
    if acao.startswith("config_") and not acao.startswith(("config_efeito_", "config_som_")):  # essas: efeitos.py
        return acao_config(acao, dados)
    p = str(dados.get("p") or "")
    if acao == "publicar":
        return {"revisao": revisar_shorts(p, dados.get("numeros"))}
    if acao == "estoque":
        from publicacao import ordem_shorts

        return ordem_shorts.estoque()
    if acao == "publicar_todos":
        return {"revisao": revisar_todos_os_shorts()}
    if acao == "publicar_episodio":
        if dados.get("pedir_textos", True) and precisa_textos_do_episodio(p):
            return {"tarefa": pedir_textos_do_episodio(p).id, "depois": "publicar_episodio"}
        r = revisar_longo(p, dados.get("com_shorts"))
        return {"pergunta": r} if "pergunta_shorts" in r else {"revisao": r}
    if acao == "revisao_mudar":
        return {"revisao": mudar_revisao(str(dados.get("id")), dados.get("campos") or {},
                                         str(dados.get("aplicar_serie") or ""))}  # fmt: skip
    if acao == "revisao_tirar":
        return tirar_da_revisao(str(dados.get("id")), str(dados.get("item")), dados.get("campos") or {}, bool(dados.get("excluir")))
    if acao == "revisao_serie":
        return {"serie": proximo_da_serie(str(dados.get("nome") or ""))}
    if acao == "revisao_confirmar":
        return confirmar_revisao(str(dados.get("id")), dados.get("campos") or {},
                                 assim_mesmo=bool(dados.get("assim_mesmo")))
    if acao == "revisao_fechar":
        fechar_revisao(str(dados.get("id")))
        return {}
    if acao == "espaco":
        return {"espaco": espaco_da_tela()}
    if acao == "espaco_conta":
        return espaco_conta(dados.get("marcados") or [])
    if acao == "espaco_mandar":
        return {"tarefa": espaco_mandar(dados.get("marcados") or []).id}
    return None
