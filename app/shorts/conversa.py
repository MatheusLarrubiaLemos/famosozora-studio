# A conversa da escolha dos Shorts com o Claude, sem pagar duas vezes pela mesma resposta: cada resposta boa fica
# guardada em <projeto>\analise\ assim que chega, pela "impressao digital" do pedido. Caiu a internet, faltou luz ou voce
# cancelou no meio: a proxima vez continua de onde parou. Mudou a transcricao, o video ou a versao: o pedido e outro e
# tudo e pedido de novo. Rodada que terminou e foi salva nao e reaproveitada (escolher de novo e escolher DE NOVO).
import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from nucleo import claude_local
from nucleo.comum import gravar_json, ler_json

VERSAO = 1  # mudou a conta dos passos (nao o texto dos pedidos): refaz tudo
GUARDADO = "O que o Claude já respondeu ficou guardado: ao pedir de novo, ele continua de onde parou."


class Conversa:
    """Pede e guarda. arq = None: nao guarda nada (pedido solto)."""

    def __init__(self, arq: Path | None, cfg: dict, cancelar=None, avisar=None, assinatura=None,
                 modelo: str | None = None, extras: dict | None = None):  # fmt: skip
        self.arq, self.cfg, self.avisar = arq, cfg, avisar
        self.cancelar = cancelar or threading.Event()
        self.modelo = str(cfg.get("modelo_claude") or "") if modelo is None else modelo
        self.extras = extras or {}  # o que mais vai para o claude_local.pedir_json (ler_pasta, conserto)
        self.pedidos = self.reaproveitadas = 0  # quantos foram ao Claude agora e quantos ja estavam guardados
        self._trava = threading.Lock()
        guardado = ler_json(arq, None) if arq else None
        self._topo = {"versao": VERSAO, "assinatura": assinatura}
        vale = isinstance(guardado, dict) and all(guardado.get(k) == v for k, v in self._topo.items())
        self.respostas = dict(guardado.get("respostas") or {}) if vale and not guardado.get("salva") else {}

    def _chave(self, pedido: str) -> str:
        return hashlib.sha1(f"{self.modelo}\n{pedido}".encode()).hexdigest()

    def pedir(self, passo: str, pedido: str, validar, parar=None):
        """A resposta (JSON conferido por validar) deste pedido: a guardada ou uma nova."""
        chave = self._chave(pedido)
        if chave in self.respostas:
            self.reaproveitadas += 1
            return self.respostas[chave]["dados"]
        dados = claude_local.pedir_json(pedido, validar, parar or self.cancelar, self.avisar, self.modelo, **self.extras)
        with self._trava:
            self.pedidos += 1
            self.respostas[chave] = {"passo": passo, "dados": dados}
            self._gravar()
        return dados

    def pedir_varios(self, passo: str, pares: list, ao_terminar=None) -> list:
        """As respostas de varios pedidos [(pedido, validar)], na ordem, alguns ao mesmo tempo ("claude_pedidos_
        simultaneos"). Um deu erro: os outros param, o que ja chegou fica guardado e o erro sobe."""
        parar, respostas, erro, feitas = claude_local.Parar(self.cancelar), [None] * len(pares), None, 0

        def um(k):
            if parar.is_set():
                raise claude_local.Cancelado()
            respostas[k] = self.pedir(passo, *pares[k], parar=parar)

        with ThreadPoolExecutor(max_workers=max(1, min(claude_local.simultaneos(self.cfg), len(pares)))) as linhas:
            for futuro in as_completed([linhas.submit(um, k) for k in range(len(pares))]):
                try:
                    futuro.result()
                except claude_local.Cancelado:
                    continue  # voce cancelou, ou outro pedido deu erro (esse erro e o que sobe)
                except Exception as e:  # noqa: BLE001 (o erro sobe depois que os outros pararem)
                    erro = erro or e
                    parar.erro.set()
                    continue
                feitas += 1
                if ao_terminar:
                    ao_terminar(feitas, len(pares))
        if self.cancelar.is_set():
            raise claude_local.Cancelado()
        if isinstance(erro, claude_local.ErroParar):  # limite ou login: a mensagem ja diz o que fazer
            raise erro
        if isinstance(erro, claude_local.ErroClaude) and self.arq and self.respostas:
            raise claude_local.ErroClaude(f"{erro}\n\n{GUARDADO}") from erro
        if erro is not None:
            raise erro
        return respostas

    def _gravar(self, **mais):
        if self.arq:
            self.arq.parent.mkdir(parents=True, exist_ok=True)
            gravar_json(self.arq, {**self._topo, **mais, "respostas": self.respostas})


def fechar(arq: Path):
    """A rodada terminou e foi salva: a proxima comeca do zero."""
    dados = ler_json(arq, None)
    if isinstance(dados, dict) and not dados.get("salva"):
        gravar_json(arq, {**dados, "salva": True, "respostas": {}})


def exigente_uma_vez(essencial, detalhes=None):
    """Validador para o pedir_json, que pede de novo UMA vez. Na 1a resposta cobra tudo (essencial + detalhes); na 2a,
    so o essencial: detalhe que continuar errado o codigo conserta ou tira, em vez de perder a escolha inteira."""
    vez = [0]

    def validar(dados) -> list:
        vez[0] += 1
        erros = essencial(dados)
        return erros or (detalhes(dados) if detalhes and vez[0] == 1 else [])

    return validar
