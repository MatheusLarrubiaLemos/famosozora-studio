# O ENVIO DIRETO VISTO PELAS TELAS (1.24.0): qual jeito de publicar vale agora, o envio de teste, mandar o que o dono
# confirmou, continuar o que parou no meio e mudar a data. Quem manda de verdade e o app/canal/envio.py, num processo separado:
# ele le a fila (nunca grava nela) e deixa o resultado.json no pacote de cada video, que o fila.conferir le.
# Sem permissao, sem o teste ou por escolha do dono, vale o jeito de sempre: o Claude no Chrome.
import threading
from datetime import datetime, timedelta
from pathlib import Path

from interface_web import acoes
from interface_web.acoes import Aviso, rodar_funcao, rodar_script
from nucleo.comum import ler_ajustes, salvar_ajustes

MODULO = "canal.envio"
CLAUDE, DIRETO = "claude", "direto"
RECOMECOS = 2  # vezes que o Studio continua sozinho um envio que parou no meio
_recomecou = {}  # {id do item: quantas vezes}
_abrindo = threading.Lock()  # a tela relida enquanto o processo abre nao pode abrir outro


def _tarefas_do_envio() -> list:
    """As desta vez que o Studio esta aberto, da mais nova para a mais velha (o teste nao conta)."""
    return [t for t in acoes.tarefas() if t["modulo"] == MODULO and t["nome"] != acoes.TESTE_DO_ENVIO]


def rodando() -> bool:
    """Nesta janela do Studio ou em outra."""
    from canal import envio

    return any(t["situacao"] == "rodando" for t in _tarefas_do_envio()) or envio.enviando_agora()


def _indo(item: dict) -> bool:
    return item["status"] == "enviando" and item.get("modo") == DIRETO and rodando()


def sem_os_que_vao(itens: list) -> list:
    return [i for i in itens if not _indo(i)]


def barrar_enviando(itens: list):
    """Mexer num video que esta subindo agora deixaria ele no canal sem ninguem saber."""
    if any(_indo(i) for i in itens):
        raise Aviso("Esse vídeo está sendo enviado agora. Pare o envio antes (Rodando agora) ou espere terminar.")


# ------------------------------------------------------------------ o jeito de publicar
def modo() -> str:
    """DIRETO so se o dono escolheu, a permissao continua valendo e o teste deu certo."""
    if ler_ajustes().get("publicar_envio") != DIRETO:
        return CLAUDE
    from canal import envio, login

    s = login.situacao()
    return DIRETO if s["pode_publicar"] and not s["problema"] and envio.ler_teste() else CLAUDE


def frase_do_modo() -> str:
    """Como os videos vao, para a tela de revisao."""
    from publicacao import claude_pc

    if modo() == DIRETO:
        return "direto pelo Studio (sobe privado e entra no ar na hora marcada)"
    pelo_claude = ("Claude Code + Claude in Chrome (agenda sozinho)" if claude_pc.modo_efetivo() == "claude_code" else
                   "Cowork / app do Claude (você cola o pedido)")  # fmt: skip
    if ler_ajustes().get("publicar_envio") == DIRETO:
        return f"{pelo_claude}, porque o envio direto está sem permissão (Canal > Conta)"
    return pelo_claude


def tela() -> dict:
    """O que a janela Canal > Conta e as Configuracoes mostram sobre o envio."""
    from canal import envio, login
    from publicacao.horario import texto_horario

    teste, s = envio.ler_teste(), login.situacao()
    return {"modo": modo(), "pode": s["pode_publicar"] and not s["problema"], "teste": {**teste, "quando": texto_horario(teste["em"])}
            if teste else None, "testando": any(t["nome"] == acoes.TESTE_DO_ENVIO and t["situacao"] == "rodando" for t in acoes.tarefas())}  # fmt: skip


def testar() -> dict:
    """O dono pediu, na tela, o envio de um video de 5 segundos como privado."""
    r = tela()
    if not r["pode"]:
        raise Aviso("Falta a permissão de enviar: clique em “Dar a permissão” e marque todas na página do Google.")
    if r["testando"] or rodando():
        raise Aviso("Já tem um envio rodando. Espere terminar (veja em Rodando agora).")
    return {"tarefa": rodar_script(MODULO, "--teste").id}


def escolher(qual: str) -> dict:
    from canal import envio

    if qual == DIRETO:
        if not tela()["pode"]:
            raise Aviso("Falta a permissão de enviar (Canal > Conta).")
        if not envio.ler_teste():
            raise Aviso("Antes, faça o envio de teste: ele prova que o vídeo chega privado no seu canal.")
    salvar_ajustes({"publicar_envio": DIRETO if qual == DIRETO else CLAUDE})
    return tela()


# ------------------------------------------------------------------ mandar
def _marcar(item: dict, **campos):
    """O sinal para o processo: ele manda tudo o que estiver assim. O resultado do envio anterior sai ANTES: com ele la, a
    proxima leitura da fila voltaria o video para "agendado" e nada seria feito."""
    from publicacao import fila

    pacote = campos.get("pacote") or item.get("pacote")
    if pacote:
        try:
            Path(pacote, "resultado.json").unlink(missing_ok=True)
        except OSError:
            raise Aviso("O Windows está segurando um arquivo deste vídeo. Tente de novo daqui a pouco.") from None
    return fila.atualizar(item["id"], status="enviando", modo=DIRETO, erro="", avisos=[],
                          enviado_em=datetime.now().isoformat(timespec="seconds"), **campos)  # fmt: skip


def _por_para_andar() -> str:
    """Ja tem um rodando? Ele mesmo pega os novos. Devolve o id da tarefa que comecou (ou "")."""
    with _abrindo:
        return "" if rodando() else rodar_script(MODULO).id


def mandar(itens: list):
    """O que o dono confirmou na revisao (ou pediu para mandar de novo): monta os pacotes, sem copiar o video, e poe o envio
    para andar. Devolve a tarefa."""
    from publicacao import fila
    from publicacao.pacote import montar_pacote

    def trabalho(t):
        for k, it in enumerate(itens):
            t.escrever(f"[{k + 1}/{len(itens)}] Preparando {k + 1} de {len(itens)}\n")
            _recomecou.pop(it["id"], None)
            try:
                montar_pacote(it, com_video=False)
                _marcar(it, pacote=it["pacote"], video_pacote="")
            except Exception as e:  # noqa: BLE001 (o motivo vai para a lista; os outros continuam)
                fila.atualizar(it["id"], status="erro", erro=f"não consegui montar o pacote: {e}")
        t.seguinte = _por_para_andar()

    return rodar_funcao("Publicar no YouTube", trabalho, itens[0].get("projeto", "") if itens else "")


def vigiar(tinha_rodando: bool) -> list:
    """Chamado depois de conferir a fila. O que ficou marcado sem ninguem mandando (o Studio fechou, a tarefa quebrou)
    continua sozinho; o que o dono parou, espera por ele. tinha_rodando = antes de conferir. Devolve os avisos."""
    from publicacao import fila

    if tinha_rodando or rodando():
        return []
    parados = [i for i in fila.itens() if i["status"] == "enviando" and i.get("modo") == DIRETO]
    if not parados:
        return []
    ultima = next(iter(_tarefas_do_envio()), None)
    frase = "“Mandar de novo” continua de onde parou."
    if ultima and ultima["situacao"] == "parado":
        for i in parados:
            fila.atualizar(i["id"], status="erro", erro=f"Você parou o envio. {frase}")
        return []
    podem = [i for i in parados if _recomecou.get(i["id"], 0) < RECOMECOS]
    for i in parados:
        if i not in podem:
            motivo = (ultima or {}).get("erro") or "O envio parou no meio."
            fila.atualizar(i["id"], status="erro", erro=f"{motivo} {frase}")
    if not podem:
        return []
    for i in podem:
        _recomecou[i["id"]] = _recomecou.get(i["id"], 0) + 1
    _por_para_andar()
    return [{"texto": f"Continuando o envio de {len(podem)} vídeo(s) que tinha parado no meio.", "tipo": "info"}]


def ao_abrir() -> list:
    """O Studio abriu: continua o que tinha parado no meio. Nunca da erro."""
    from nucleo.registro import registrar
    from publicacao import fila

    try:
        if not any(i.get("modo") == DIRETO and i["status"] == "enviando" for i in fila.itens()):
            return []
        fila.conferir()
        return vigiar(False)
    except Exception as e:  # noqa: BLE001 (o Studio tem que abrir)
        registrar("envio direto: não consegui continuar ao abrir", e)
        return []


# ------------------------------------------------------------------ depois de enviado
def completar(ids: list) -> dict:
    """A thumb, a playlist ou a legenda que nao entrou: tenta de novo so isso."""
    from publicacao import fila
    from publicacao.pacote import codigo_enviado

    itens = [i for i in (fila.pegar(x) for x in ids) if i and codigo_enviado(i)]
    if not itens:
        raise Aviso("Esse vídeo não foi enviado pelo Studio: termine no YouTube Studio.")
    _precisa_da_permissao()
    for i in itens:
        _marcar(i)
    return {"tarefa": _por_para_andar(), "texto": "Completando o que faltou... (veja em Rodando agora)"}


def _precisa_da_permissao():
    if not tela()["pode"]:
        raise Aviso("Falta a permissão de enviar (Canal > Conta).")


def mudar_data(id_: str, texto: str) -> dict:
    """Outra data para um video da fila. O que o Studio ja enviou muda tambem no YouTube."""
    from publicacao import fila
    from publicacao.horario import agora, em_brasilia, iso, ler_caixa, texto_horario
    from publicacao.pacote import codigo_enviado

    item = fila.pegar(id_)
    if not item or item["status"] == "publicado":
        raise Aviso("Esse vídeo já está no ar (ou saiu da fila).")
    enviado = codigo_enviado(item)
    if item["status"] in ("agendado", "enviando") and not enviado:
        raise Aviso("Esse foi agendado pelo Claude: mude a data no YouTube Studio.")
    if item["status"] == "enviando":
        raise Aviso("Espere o envio terminar para mudar a data.")
    try:
        quando = ler_caixa(texto)
    except ValueError as e:
        raise Aviso(str(e)) from None
    if quando < agora() + timedelta(minutes=10):
        raise Aviso("Escolha um horário daqui a pelo menos 10 minutos.")
    if item["tipo"] == "short":
        no_dia = [i for i in fila.itens() if i["tipo"] == "short" and i["id"] != id_ and i["status"] != "erro"
                  and em_brasilia(i["horario"]).date() == quando.date()]  # fmt: skip
        if no_dia:
            raise Aviso(f"Já tem um Short nesse dia (“{no_dia[0]['titulo'][:40]}”). Um por dia.")
    novo = {"horario": iso(quando)}
    if enviado:
        _precisa_da_permissao()
        _marcar(item, **novo)
        return {"tarefa": _por_para_andar(), "texto": f"Mudando no YouTube para {texto_horario(quando)}..."}
    fila.atualizar(id_, **novo)
    return {"texto": f"Data nova: {texto_horario(quando)}. Falta mandar (“Mandar de novo”)."}


def executar(acao: str, dados: dict) -> dict | None:
    """As acoes do envio direto (chamado pelo acoes.executar). None = nao e daqui."""
    if not acao.startswith("envio_"):
        return None
    ids = [str(i) for i in dados.get("ids") or []]
    botoes = {
        "envio_testar": testar,
        "envio_escolher": lambda: escolher(str(dados.get("modo") or "")),
        "envio_completar": lambda: completar(ids),
        "envio_data": lambda: mudar_data(ids[0] if ids else "", str(dados.get("horario") or "")),
    }
    return botoes[acao]() if acao in botoes else None
