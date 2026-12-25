# PEDIDOS AO CLAUDE (1.30.0): a edicao do video longo (o Claude marca os cortes
# grandes), copiar o pedido para colar numa conversa, colar a resposta dele (cortes ou edicao) e analisar varias lives,
# uma depois da outra.
import json
from pathlib import Path

from interface_web import acoes
from interface_web.acoes import Aviso, _pasta


def pedir_edicao(nome: str):
    """O Claude le a transcricao e marca o que sai (cortes grandes, capitulos, titulo). Grava o edicao.json."""
    from nucleo import claude_local
    from nucleo.comum import carregar_config
    from videos_longos.edicao_com_claude import editar_longo, salvar_edicao

    pasta = _pasta(nome)
    if not (pasta / "transcricao_para_claude.txt").exists():
        raise Aviso("Essa live ainda não foi transcrita.")
    if not claude_local.disponivel():
        raise Aviso(
            "Não achei o Claude Code neste computador. Use “Copiar o pedido da edição” e cole na conversa com ele."
        )
    if any(t.fim is None and t.nome == "Editar com o Claude" and t.projeto == nome for t in acoes._tarefas.values()):
        raise Aviso("O Claude já está editando esta live.")

    def trabalho(t):
        dados, avisos = editar_longo(pasta, nome, carregar_config(), acoes.diretrizes(), t.cancelar,
                                     lambda parte, total, texto="": t.escrever(f"[{parte}/{total}] {texto}\n"),
                                     lambda texto, *a: t.escrever(f"{texto}\n"))  # fmt: skip
        mudou = salvar_edicao(pasta, dados)  # guarda a de antes em edicao_anterior.json e aplica as regras da casa
        t.aviso_final = (f"Edição pronta: {len(dados.get('cortes') or [])} trecho(s) para tirar e "
                         f"{len(dados.get('capitulos') or [])} capítulo(s). " + " ".join([*avisos, *mudou][:4])).strip()  # fmt: skip

    return acoes.rodar_funcao("Editar com o Claude", trabalho, nome)


def texto_do_pedido(nome: str) -> dict:
    from videos_longos.pedido_edicao import info_video, texto_pedido

    pasta = _pasta(nome)
    if not (pasta / "transcricao_para_claude.txt").exists():
        raise Aviso("Essa live ainda não foi transcrita.")
    texto = texto_pedido(nome, pasta, acoes.diretrizes(), info_video(pasta)[1])
    return {"texto": texto, "copiado": acoes.copiar(texto)}


def colar(nome: str, tipo: str, texto: str) -> dict:
    """A resposta que o Claude deu numa conversa: confere e grava (cortes.json ou edicao.json)."""
    from interface_web import automacao
    from videos_longos.pedido_edicao import extrair_json

    if not texto.strip():
        raise Aviso("Cole a resposta do Claude na caixa.")
    try:
        resposta = extrair_json(texto)
    except (ValueError, json.JSONDecodeError):
        raise Aviso(
            "Não achei a lista na resposta (ela vem entre chaves { }). Copie a resposta inteira do Claude."
        ) from None
    r = (automacao.salvar_edicao if tipo == "edicao" else automacao.salvar_cortes)(nome, resposta)
    if tipo == "edicao":
        return {"texto": "Edição gravada. Confira em “Revisar e gerar”.", "avisos": r["avisos"]}
    return {"texto": f"{r['cortes']} cortes gravados. Agora é só gerar os Shorts.", "avisos": []}


def analisar_varias(nomes: list, sem_claude: bool = False):
    """Uma analise de cada vez: a proxima comeca quando a de antes termina (dando certo ou nao)."""
    pastas = [_pasta(n) for n in nomes]
    if not pastas:
        raise Aviso("Marque pelo menos uma live.")

    def trabalho(t):
        from shorts.lote import rodar_processo

        erros = []
        for k, pasta in enumerate(pastas, 1):
            t.escrever(f"[{k}/{len(pastas)}] {pasta.name}\n")
            comando = ["autoedit.analisar", str(pasta), *(["--sem-claude"] if sem_claude else [])]
            codigo, linhas = rodar_processo(comando, t.cancelar, lambda linha: t.escrever(f"{linha}\n"))
            if codigo:
                erros.append(f"{pasta.name} ({(linhas or ['erro'])[-1].strip()[:80]})")
        t.aviso_final = f"{len(pastas) - len(erros)} de {len(pastas)} lives analisadas." + (
            " Deu erro em: " + "; ".join(erros) if erros else "")  # fmt: skip

    for pasta in pastas:
        acoes._avisar_o_automatico(pasta.name, "autoedit.analisar")  # se a edicao automatica estiver numa delas, ela cede a vez
    t = acoes.rodar_funcao("Analisar várias lives", trabalho)
    t.projetos = {pasta.name for pasta in pastas}
    return t


def soltos(caminhos: list) -> dict:
    """Videos arrastados do Explorer para dentro da janela: so os que sao video mesmo."""
    from nucleo.comum import EXTENSOES_VIDEO

    videos = [c for c in caminhos if Path(c).suffix.lower() in EXTENSOES_VIDEO and Path(c).is_file()]
    if not videos:
        raise Aviso("Só dá para soltar vídeos (mp4, mkv, mov...).")
    return {"videos": videos}


def executar(acao: str, dados: dict) -> dict | None:
    p = str(dados.get("p") or "")
    if acao == "edicao_pedir":
        return {"tarefa": pedir_edicao(p).id}
    if acao == "edicao_copiar_pedido":
        return texto_do_pedido(p)
    if acao == "claude_colar":
        return colar(p, str(dados.get("tipo") or "cortes"), str(dados.get("texto") or ""))
    if acao == "analisar_varias":
        return {"tarefa": analisar_varias(dados.get("nomes") or [], bool(dados.get("sem_claude"))).id}
    if acao == "videos_soltos":
        return soltos(dados.get("caminhos") or [])
    if acao == "tela_cheia":
        if acoes.JANELA["webview"] is not None:
            acoes.JANELA["webview"].toggle_fullscreen()
        return {}
    return None
