# O que o Studio faz AO ABRIR na interface nova (1.19.0), o mesmo que a janela de antes fazia sozinha:
# procurar versao nova (app instalado: GitHub Releases; modo desenvolvedor: codigo novo no GitHub), mostrar as
# novidades depois de atualizar, mandar para a Lixeira os pacotes de publicacao de video no ar ha 7 dias e avisar
# se o espaco passou do limite. Com o canal ligado, busca os numeros do YouTube uma vez por dia. A tela chama "abertura" uma vez ao abrir e "procurar_atualizacao" de hora em hora.
from nucleo.registro import registrar


def procurar_atualizacao() -> dict | None:
    """{"versao", "texto"} se tem versao nova (ou codigo novo no modo desenvolvedor); None se nao tem."""
    from interface.utilidades import achar_git
    from nucleo.atualizacao import buscar_release, eh_mais_nova, situacao_git
    from nucleo.comum import APP_INSTALADO, ler_ajustes
    from versao import VERSAO

    if not ler_ajustes().get("verificar_atualizacoes", True):
        return None
    try:
        if APP_INSTALADO:
            r = buscar_release()
            if r and r.get("versao") and eh_mais_nova(r["versao"], VERSAO):
                return {
                    "versao": r["versao"],
                    "texto": f"Tem versão nova do Studio: {r['versao']} (você está na {VERSAO}).",
                }
            return None
        s = situacao_git(achar_git())
        if s and s.get("atras"):
            return {"versao": "código novo", "texto": "Tem código novo no GitHub (de outro PC ou de uma versão nova)."}
    except Exception as e:
        registrar("interface nova: procurar atualização", e)
    return None


def _novidades() -> str:
    """O CHANGELOG da versao nova, uma vez so depois de atualizar (como a janela "Novidades" de antes)."""
    from interface.utilidades import ARQ_NOVIDADES
    from nucleo.comum import ler_ajustes, salvar_ajustes
    from versao import VERSAO

    vista = ler_ajustes().get("ultima_versao_vista")
    if vista == VERSAO:
        return ""
    salvar_ajustes({"ultima_versao_vista": VERSAO})
    if not vista:  # primeira vez que abre: nada de "novidades"
        return ""
    try:
        texto = ARQ_NOVIDADES.read_text(encoding="utf-8")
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


def abertura() -> dict:
    """Tudo de uma vez (a tela pede logo depois de abrir, sem travar nada: roda na linha do pedido)."""
    from interface_web import canal, envio
    from nucleo.comum import ler_ajustes

    _limpar_pedacos()
    return {"novidades": _novidades(), "atualizacao": procurar_atualizacao(), "espaco": _aviso_de_espaco(),
            "pacotes": _limpar_pacotes(), "numeros": canal.ao_abrir(), "envio": envio.ao_abrir(), "sem_pasta": not ler_ajustes().get("pasta_trabalho")}  # fmt: skip


def executar(acao: str, dados: dict):
    if acao == "abertura":
        return abertura()
    if acao == "procurar_atualizacao":
        return {"atualizacao": procurar_atualizacao()}
    return None
