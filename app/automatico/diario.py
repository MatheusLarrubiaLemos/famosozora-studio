# O DIARIO do modo automatico: tudo o que ele decidiu sozinho e por que, em portugues, para o dono ler (e desfazer) depois.
# Fica em automatico\diario.json, na pasta de trabalho, com as ultimas 500 decisoes.
import threading
from datetime import datetime
from pathlib import Path

from nucleo.comum import PASTA_CANAL, gravar_json, ler_json
from nucleo.registro import registrar

GUARDAR = 500
_trava = threading.Lock()


def pasta() -> Path:
    return PASTA_CANAL / "automatico"


def arquivo() -> Path:
    return pasta() / "diario.json"


def ler(quantas: int = GUARDAR) -> list:
    """As decisoes, da mais nova para a mais velha."""
    dados = ler_json(arquivo(), [])
    dados = [d for d in dados if isinstance(d, dict)] if isinstance(dados, list) else []
    return dados[::-1][:quantas]


def anotar(texto: str, projeto: str = "", tipo: str = "decisao"):
    """tipo: "decisao", "problema" ou "pronto". Um erro aqui nunca para a edicao."""
    with _trava:
        try:
            dados = ler()[::-1]
            dados.append({"quando": datetime.now().isoformat(timespec="seconds"), "projeto": projeto, "tipo": tipo,
                          "texto": str(texto)})  # fmt: skip
            pasta().mkdir(parents=True, exist_ok=True)
            gravar_json(arquivo(), dados[-GUARDAR:])
        except OSError as e:
            registrar("modo automático: não consegui gravar o diário", e)
