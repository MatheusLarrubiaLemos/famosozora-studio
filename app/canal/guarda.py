# O QUE FICA GUARDADO DO CANAL e por quanto tempo, pelas regras do YouTube: titulo e descricao que vieram da API, 30 dias
# sem renovar; numeros, enquanto a autorizacao vale (o Studio confirma pelo menos a cada 30 dias). Desligou o canal, sai
# daqui tudo o que veio do YouTube e as contas feitas em cima (aprendido.json: ligando de novo, o Studio refaz). Fica o que e
# do dono ou do Studio: o que ele digitou (anotados.json), as notas dos Shorts e os pesos que ele aceitou (pesos_aceitos.json).
from datetime import UTC, datetime, timedelta

from canal import alcance, api, aprender, chat, corrigir, numeros, videos
from nucleo.comum import gravar_json, ler_json

ANOTADOS = "anotados.json"
DO_YOUTUBE = (videos.ARQUIVO, numeros.ARQUIVO, alcance.ARQUIVO, aprender.APRENDIDO, corrigir.ARQUIVO,
              "tecnicas_do_canal.json")  # o que os numeros disseram das tecnicas (aprendizado/testes_no_canal.py)


def apagar_tudo() -> int:
    """Apaga o que veio do YouTube (nao e midia: sao arquivos .json pequenos). Devolve quantos apagou."""
    quantos = chat.limpar_vencidos(tudo=True)
    for nome in DO_YOUTUBE:
        arq = api.pasta_dados() / nome
        if arq.exists():
            arq.unlink()
            quantos += 1
    from automatico import diario

    diario.tirar_do_canal()
    return quantos + _apagar_pedidos()


def _apagar_pedidos(antes_de: datetime | None = None) -> int:
    """Os pedidos ao Claude com pedacos de descricao (publicar\\pacotes)."""
    from publicacao.pacote import pasta_pacotes

    quantos = 0
    for arq in pasta_pacotes().glob("pedido_descricoes_*.txt"):
        try:
            if antes_de is None or arq.stat().st_mtime < antes_de.timestamp():
                arq.unlink()
                quantos += 1
        except OSError:
            continue  # aberto num programa: sai na proxima vez
    return quantos


def limpar_vencidos(agora: datetime | None = None) -> bool:
    """Chamado ao abrir o Studio. True = apagou alguma coisa."""
    if numeros.vencidos(agora):  # faz mais de 30 dias que o YouTube confirmou a autorizacao
        return bool(apagar_tudo())
    corrigir.limpar_vencidos(agora)
    chat.limpar_vencidos(agora)
    _apagar_pedidos((agora or datetime.now(UTC)) - timedelta(days=corrigir.VALE_DIAS))
    return videos.limpar_vencidos(agora)


# ------------------------------------------------------------------ o que so o dono ve no YouTube Studio
def anotados() -> dict:
    """{codigo: {"assistiu": 72.0, "em": quando}}: "assistiu em vez de deslizar", que o YouTube nao entrega a programas."""
    d = ler_json(api.pasta_dados() / ANOTADOS, None)
    return {str(k): v for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}


def anotar(codigo: str, assistiu: float | None):
    """assistiu em % (None = apaga a anotacao). Da ValueError fora de 0 a 100."""
    if assistiu is not None and not 0 <= assistiu <= 100:
        raise ValueError("Escreva um número de 0 a 100.")
    dados = anotados()
    if assistiu is None:
        dados.pop(codigo, None)
    else:
        dados[codigo] = {"assistiu": round(float(assistiu), 1), "em": datetime.now(UTC).isoformat(timespec="seconds")}
    api.pasta_dados().mkdir(parents=True, exist_ok=True)
    gravar_json(api.pasta_dados() / ANOTADOS, dados)
