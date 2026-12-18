# O que o Studio de hoje esta RODANDO AGORA (lote de Shorts, transcricao, episodio...), num arquivo pequeno em
# DADOS_APP, para a interface nova (que roda em outro processo) mostrar no Inicio.
# O Studio grava a cada 4 s enquanto tem algo rodando (e uma vez quando para). Quem le so confia no arquivo se ele
# foi gravado ha pouco (VALIDO_POR): com o Studio fechado ou travado, o arquivo velho e ignorado.
import time
from pathlib import Path

from nucleo.comum import DADOS_APP, gravar_json, ler_json

ARQ = DADOS_APP / "rodando_agora.json"
VALIDO_POR = 15  # segundos


def gravar(tarefas: list, arq: Path | None = None, agora: float | None = None):
    """tarefas = [{nome, frase, pct, falta}] (o "abrir" da tela antiga fica de fora: nao vira texto)."""
    limpas = [
        {
            "nome": str(t.get("nome") or ""),
            "frase": str(t.get("frase") or ""),
            "pct": None if t.get("pct") is None else round(float(t["pct"]), 1),
            "falta": str(t.get("falta") or ""),
        }
        for t in tarefas or []
    ]
    arq = arq or ARQ
    try:
        arq.parent.mkdir(parents=True, exist_ok=True)
        gravar_json(arq, {"em": agora if agora is not None else time.time(), "tarefas": limpas})
    except OSError:
        pass  # nao e grave: so a tela nova fica sem o "Rodando agora"


def ler(arq: Path | None = None, agora: float | None = None) -> list:
    """As tarefas rodando, ou [] se o arquivo nao existe ou esta velho (Studio fechado)."""
    dados = ler_json(arq or ARQ, {}) or {}
    em = dados.get("em")
    agora = agora if agora is not None else time.time()
    if not isinstance(em, (int, float)) or agora - em > VALIDO_POR:
        return []
    return [t for t in dados.get("tarefas") or [] if isinstance(t, dict)]
