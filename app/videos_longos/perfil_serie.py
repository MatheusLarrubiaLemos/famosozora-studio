# PERFIL DE SERIE (1.20.0, Fase 1B): o que muda de uma serie para outra nos melhores momentos de serie (o jogo, o
# genero, palavras de intro/despedida proprias do jogo, clima da musica, duracao alvo, Top 10, modelo de
# titulo, cor de destaque). A identidade do canal (fonte, cores, cartela) NAO fica aqui: e igual em todas.
# Cada perfil e um arquivo na pasta de trabalho: perfis_series\<nome da serie>.json.
# Serie nova = copia do perfil padrao do canal (perfis_series\_padrao.json, se voce criou um; senao o que vem com o
# app em padrao\perfil_serie_padrao.json). Da para reaproveitar o perfil de outra serie (criar(..., base=outra)).
import hashlib
import json
from pathlib import Path

from nucleo.comum import PASTA_CANAL, PASTA_PADRAO, gravar_json, ler_json, nome_seguro

PASTA = PASTA_CANAL / "perfis_series"
ARQ_PADRAO_APP = PASTA_PADRAO / "perfil_serie_padrao.json"
NOME_PADRAO_CANAL = "_padrao"  # perfis_series\_padrao.json = o padrao do canal (opcional)
MODOS_MUSICA = ("pontual", "cama")
# campos que nao existem mais (legenda no video e so dos Shorts): o perfil antigo perde ao abrir
SAIRAM = ("legenda_queimada",)
# o que o pedido do video lembra de cada serie (nucleo/pedido.py): conferido la, null = ainda nao respondeu
DO_PEDIDO = ("categoria", "shorts", "corretor", "tirar_saidas", "tirar_esperas", "resumir_farm", "papo_chato", "zoeira")
LISTAS = ("palavras_intro", "palavras_despedida", "clima_musica")


def padrao() -> dict:
    """O perfil que uma serie nova copia: o padrao do canal (se existir) por cima do que vem com o app."""
    base = ler_json(ARQ_PADRAO_APP, {}) or {}
    canal = ler_json(arquivo(NOME_PADRAO_CANAL), {}) or {}
    return normalizar({**base, **(canal if isinstance(canal, dict) else {})})


def arquivo(nome: str) -> Path:
    """O arquivo da serie. Dois nomes diferentes que viram o mesmo nome de arquivo ("Mario: 2" e "Mario 2") nao se misturam."""
    nome = " ".join(str(nome or "").split())
    base = nome_seguro(nome) or NOME_PADRAO_CANAL
    if nome and nome != NOME_PADRAO_CANAL and base.casefold() == NOME_PADRAO_CANAL:  # "_Padrao" nao e o padrao do canal
        base += " (série)"
    arq = PASTA / f"{base}.json"
    if nome and nome != NOME_PADRAO_CANAL and arq.exists():
        dono = ler_json(arq, None)
        dono = " ".join(str(dono.get("nome") or "").split()) if isinstance(dono, dict) else ""
        if dono and dono.casefold() != nome.casefold() and nome_seguro(dono).casefold() == base.casefold():
            return PASTA / f"{base} ({hashlib.md5(nome.casefold().encode()).hexdigest()[:6]}).json"  # noqa: S324
    return arq


def normalizar(dados: dict) -> dict:
    """Confere os campos (o arquivo pode ter sido editado a mao): o que estiver errado volta para o padrao do app."""
    base = ler_json(ARQ_PADRAO_APP, {}) or {}
    out = dict(base)
    for chave, valor in (dados or {}).items():
        if chave in SAIRAM:
            continue
        if chave not in base:
            out[chave] = valor  # campo novo de uma versao futura: guarda como esta
            continue
        if chave in LISTAS:
            if isinstance(valor, str):
                valor = [v.strip() for v in valor.split(",")]
            if isinstance(valor, list):
                out[chave] = [str(v).strip() for v in valor if str(v).strip()]
        elif chave == "top10":
            out[chave] = bool(valor)
        elif chave == "musica_modo":
            out[chave] = valor if valor in MODOS_MUSICA else base[chave]
        elif chave == "duracao_alvo_min":
            try:
                out[chave] = None if valor in (None, "", 0) else max(5.0, min(240.0, float(valor)))
            except (TypeError, ValueError):
                out[chave] = None
        elif chave in DO_PEDIDO or chave == "ultimo_episodio":
            from nucleo import pedido

            try:
                out[chave] = pedido._valor("episodio" if chave == "ultimo_episodio" else chave, valor)
            except (TypeError, ValueError, OverflowError):
                out[chave] = None
        else:
            out[chave] = "" if valor is None else str(valor).strip()
    return out


def existe(nome: str) -> bool:
    return arquivo(nome).exists()


def carregar(nome: str) -> dict:
    """O perfil da serie (se ainda nao existe: o padrao, com o nome da serie; NAO grava nada)."""
    dados = ler_json(arquivo(nome), None)
    if not isinstance(dados, dict):
        return {**padrao(), "nome": str(nome or "").strip()}
    return normalizar(dados)


def salvar(nome: str, dados: dict) -> Path:
    PASTA.mkdir(parents=True, exist_ok=True)
    arq = arquivo(nome)
    gravar_json(arq, {**normalizar(dados), "nome": str(nome or "").strip()})
    return arq


def criar(nome: str, base: str = "") -> dict:
    """Perfil de uma serie nova: copia o de 'base' (outra serie, para reaproveitar) ou o padrao do canal.
    Se a serie ja tem perfil, devolve o dela (nunca escreve por cima)."""
    if existe(nome):
        return carregar(nome)
    modelo = carregar(base) if base and existe(base) else padrao()
    salvar(nome, {**modelo, "pedido_em": "", "ultimo_episodio": None, "ultima_observacao": ""})  # a memoria dos episodios e so da outra
    return carregar(nome)


def listar() -> list:
    """Os nomes das series que tem perfil (sem o padrao do canal)."""
    if not PASTA.exists():
        return []
    nomes = []
    for arq in sorted(PASTA.glob("*.json")):
        if arq.stem == NOME_PADRAO_CANAL:
            continue
        try:
            nomes.append(str(json.loads(arq.read_text(encoding="utf-8")).get("nome") or arq.stem))
        except (OSError, ValueError):
            continue
    return sorted(nomes, key=str.lower)


def titulo(perfil: dict, serie: str, ingles: bool = False) -> str:
    """O titulo pelo modelo do perfil ({JOGO} = o jogo do perfil ou o nome da serie)."""
    jogo = (perfil.get("jogo") or serie or "").strip().upper()
    chave = "modelo_titulo_en" if ingles else "modelo_titulo"
    modelo = perfil.get(chave) or padrao().get(chave) or "{JOGO}"
    return modelo.replace("{JOGO}", jogo).replace("{SERIE}", str(serie or "").strip())


def titulos_do_dono(perfil: dict, serie: str) -> dict:
    """{"titulo", "titulo_en"} dos modelos que o dono escreveu no perfil. Modelo vazio ou igual ao que vem com o programa nao
    entra: ninguem escolheu, entao quem escreve o titulo e o Claude, no jeito do canal."""
    base, out = ler_json(ARQ_PADRAO_APP, {}) or {}, {}
    for chave, modelo in (("titulo", "modelo_titulo"), ("titulo_en", "modelo_titulo_en")):
        if perfil.get(modelo) and perfil[modelo] != base.get(modelo):
            out[chave] = titulo(perfil, serie, ingles=chave == "titulo_en")
    return out
