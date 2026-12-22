# QUALIDADE nas telas novas (Configuracoes > Qualidade): marcar Shorts bons e ruins (o kit ouro), comparar a versao
# anterior do Studio com a nova e medir a placa Intel (nucleo/codificador.py). As contas ficam em qualidade/kit_ouro.py e qualidade/comparar.py; a tela, em
# web/qualidade.js. A pasta qualidade\ so e importada quando um botao daqui e apertado: este arquivo e consultado em TODO
# botao do Studio, e um problema nela nao pode parar os outros.
from interface_web.acoes import Aviso, rodar_script, tarefas
from nucleo.comum import PASTA_SHORTS

MODULO = "qualidade.comparar"


def _kit(feito) -> dict:
    """Faz a mudanca e devolve o contador (os Shorts da fila so vao ao abrir a janela)."""
    from qualidade import kit_ouro

    try:
        item = feito(kit_ouro)
    except RuntimeError as e:
        raise Aviso(str(e)) from None
    return {"item": item, "resumo": kit_ouro.resumo()}


def abrir_kit() -> dict:
    from qualidade import kit_ouro

    try:
        return {"fila": kit_ouro.candidatos(), "resumo": kit_ouro.resumo()}
    except RuntimeError as e:
        raise Aviso(str(e)) from None


def opcoes() -> dict:
    """Os projetos que da para comparar (os mexidos por ultimo primeiro) e com qual versao."""
    from qualidade.comparar import MATERIAIS, materiais_do_projeto, versao_anterior

    pastas = [(p, materiais_do_projeto(p)) for p in PASTA_SHORTS.glob("*") if p.is_dir()]
    pastas = sorted((x for x in pastas if x[1]), key=lambda x: x[0].stat().st_mtime, reverse=True)
    if not pastas:
        raise Aviso("Nenhum projeto com cortes, episódio revisado ou roteiro de série para comparar.")
    return {"projetos": [{"nome": p.name, "materiais": m} for p, m in pastas], "antes": versao_anterior(),
            "nomes": {m: x["nome"] for m, x in MATERIAIS.items()}}  # fmt: skip


def comparar(dados: dict) -> dict:
    from qualidade.comparar import MATERIAIS, montar_pedido

    if any(t["situacao"] == "rodando" and t["modulo"] == MODULO for t in tarefas()):
        raise Aviso("Já tem uma comparação rodando (veja em Rodando agora).")
    materiais = [m for m in dados.get("materiais") or [] if m in MATERIAIS]
    if not materiais:
        raise Aviso("Marque pelo menos uma coisa para comparar.")
    projeto, shorts = str(dados.get("projeto") or ""), int(dados.get("shorts") or 0)
    try:
        montar_pedido(projeto, so=materiais, shorts=shorts)  # confere agora: o aviso aparece na hora
    except (RuntimeError, OSError) as e:
        raise Aviso(str(e)) from None
    t = rodar_script(MODULO, "--projeto", projeto, "--so", ",".join(materiais), "--shorts", shorts)
    return {"tarefa": t.id}


def medir_intel() -> dict:
    from nucleo import codificador

    if any(t["situacao"] == "rodando" and t["modulo"] == "nucleo.codificador" for t in tarefas()):
        raise Aviso("A medição já está rodando (veja em Rodando agora).")
    video = codificador.video_para_medir()
    if not video:
        raise Aviso("Não achei nenhum vídeo para medir. Ponha um vídeo do canal na pasta de vídeos e tente de novo.")
    return {"tarefa": rodar_script("nucleo.codificador", "--medir", video).id, "video": video.name}


def executar(acao: str, dados: dict) -> dict | None:
    """As acoes desta tela (chamado pelo acoes.executar). None = nao e daqui."""
    if acao == "kit_abrir":
        return abrir_kit()
    if acao == "kit_marcar":
        return _kit(lambda k: k.marcar(str(dados.get("id")), str(dados.get("valor")), str(dados.get("porque") or "")))
    if acao == "kit_desfazer":
        return _kit(lambda k: k.desfazer())
    if acao == "qualidade_opcoes":
        return opcoes()
    if acao == "qualidade_comparar":
        return comparar(dados)
    if acao == "qualidade_intel":
        return medir_intel()
    return None
