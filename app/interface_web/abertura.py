# O que o Studio faz AO ABRIR (1.19.0):
# procurar versao nova (app instalado: GitHub Releases; modo desenvolvedor: codigo novo no GitHub), mostrar as
# novidades depois de atualizar, mandar para a Lixeira os pacotes de publicacao de video no ar ha 7 dias e avisar
# se o espaco passou do limite. Com o canal ligado, busca os numeros do YouTube uma vez por dia. A tela chama "abertura" uma vez ao abrir e "procurar_atualizacao" de hora em hora.
from nucleo.registro import registrar


def procurar_atualizacao(manual: bool = False) -> dict:
    """{"atualizacao": {"versao", "texto"} ou None, "situacao": "nova", "igual", "falhou" ou "desligada", "motivo"}.
    manual=True (o botao das Configuracoes): procura mesmo com a procura sozinha desligada."""
    from nucleo.atualizacao import achar_git, buscar_release, eh_mais_nova, situacao_git
    from nucleo.comum import APP_INSTALADO, ler_ajustes
    from versao import VERSAO

    def nova(versao, texto):
        return {"atualizacao": {"versao": versao, "texto": texto}, "situacao": "nova"}

    def falhou(motivo):
        return {"atualizacao": None, "situacao": "falhou", "motivo": motivo}

    if not manual and not ler_ajustes().get("verificar_atualizacoes", True):
        return {"atualizacao": None, "situacao": "desligada"}
    try:
        if APP_INSTALADO:
            r = buscar_release()
            if not r or not r.get("versao"):
                return falhou("Não consegui falar com o GitHub. Veja a internet (ou o antivírus) e tente de novo.")
            if eh_mais_nova(r["versao"], VERSAO):
                return nova(r["versao"], f"Tem versão nova do Studio: {r['versao']} (você está na {VERSAO}).")
        else:
            s = situacao_git(achar_git())
            if not s:
                return falhou("Não consegui conferir pelo git. Abra o GitHub Desktop: “Fetch origin” e “Pull origin”.")
            if s.get("atras"):
                return nova("código novo", "Tem código novo no GitHub (de outro PC ou de uma versão nova).")
    except Exception as e:
        registrar("interface nova: procurar atualização", e)
        return falhou(f"A procura deu erro: {e}")
    return {"atualizacao": None, "situacao": "igual"}


def _novidades() -> str:
    """O CHANGELOG da versao nova, uma vez so depois de atualizar."""
    from nucleo.comum import PASTA_APP, ler_ajustes, salvar_ajustes
    from versao import VERSAO

    vista = ler_ajustes().get("ultima_versao_vista")
    if vista == VERSAO:
        return ""
    salvar_ajustes({"ultima_versao_vista": VERSAO})
    if not vista:  # primeira vez que abre: nada de "novidades"
        return ""
    try:
        texto = (PASTA_APP / "CHANGELOG.md").read_text(encoding="utf-8")
    except OSError:
        return ""
    # so a secao das versoes depois da que voce tinha
    partes, saida = texto.split("\n## "), []
    for p in partes[1:]:
        if p.startswith(f"[{vista}]"):
            break
        saida.append("## " + p.strip())
    return "\n\n".join(saida)[:20000]


def _limpar_pedacos():
    """Os pedacos do episodio ficam uns dias guardados, para refazer so o que mudar. Passou do prazo, saem."""
    from videos_longos import retomar

    try:
        retomar.limpar_ao_abrir()
    except Exception as e:
        registrar("limpar pedaços do episódio", e)


def _limpar_pacotes():
    """Pacotes de publicacao de video no ar ha mais de 7 dias vao para a Lixeira (em segundo plano)."""
    from interface_web import acoes
    from nucleo.comum import carregar_config
    from nucleo.limpeza import tamanho_txt
    from publicacao import fila, pacote

    try:
        dias = carregar_config().get("publicar_limpar_pacotes_dias", pacote.DIAS_PARA_LIMPAR)
        pares = pacote.pacotes_para_limpar(fila.itens(), dias)
    except Exception as e:
        registrar("limpar pacotes: nao consegui ler a fila", e)
        return None
    if not pares:
        return None

    def trabalho(t):
        t.frase = "Mandando para a Lixeira os pacotes de vídeos que já estão no ar..."
        resultado = pacote.mandar_pacotes_para_lixeira(pares)
        limpos = [id_ for id_, ok, _ in resultado if ok]
        pacote.marcar_pacotes_limpos(limpos)
        livre = sum(b for _, ok, b in resultado if ok)
        t.frase = f"{len(limpos)} pacote(s) de vídeos que já estão no ar foram para a Lixeira ({tamanho_txt(livre)})."

    return acoes.rodar_funcao("Limpar pacotes antigos", trabalho).id


def _aviso_de_espaco() -> str:
    from nucleo import espaco
    from nucleo.projetos import listar_projetos

    try:
        r = espaco.retrato([i["pasta"] for i in listar_projetos()])
    except Exception as e:
        registrar("espaço: não consegui medir ao abrir", e)
        return ""
    return espaco.texto_do_aviso(r) if r["alerta"] else ""


def codigo_daqui() -> str:
    """Modo desenvolvedor: avisa que tem codigo mudado neste PC que ainda nao foi para o GitHub ("" = nada)."""
    from nucleo.atualizacao import achar_git, situacao_git
    from nucleo.comum import APP_INSTALADO, ler_ajustes

    if APP_INSTALADO or not ler_ajustes().get("verificar_atualizacoes", True):
        return ""
    s = situacao_git(achar_git(), buscar=False)
    if not s or not (s["mudancas"] or s["a_frente"]):
        return ""
    return ("Este PC tem código que ainda não foi para o GitHub "
            f"({s['mudancas']} arquivo(s) mudado(s), {s['a_frente']} commit(s) para enviar).")  # fmt: skip


def abertura() -> dict:
    """Tudo de uma vez (a tela pede logo depois de abrir, sem travar nada: roda na linha do pedido)."""
    from interface_web import canal, envio

    _limpar_pedacos()
    return {"novidades": _novidades(), "atualizacao": procurar_atualizacao()["atualizacao"], "espaco": _aviso_de_espaco(),
            "pacotes": _limpar_pacotes(), "numeros": canal.ao_abrir(), "envio": envio.ao_abrir(), "codigo": codigo_daqui()}  # fmt: skip


def executar(acao: str, dados: dict):
    if acao == "abertura":
        return abertura()
    if acao == "procurar_atualizacao":
        return procurar_atualizacao(manual=bool(dados.get("manual")))
    return None
