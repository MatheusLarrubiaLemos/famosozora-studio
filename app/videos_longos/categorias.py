# AS CATEGORIAS DE JOGO: o quanto o Studio pode cortar de um episodio de serie. Cinco categorias cobrem jogo novo sem programar
# nada; os numeros ficam em padrao/categorias_jogo.json. So contas: nada de ffmpeg nem de Claude aqui.
# regras_do_projeto(pasta) e a UNICA fonte das regras de corte de um episodio: a analise, o editor, a geracao e o corretor usam ela,
# para a conta ser a mesma em todo lugar. Sem pedido.json (projeto antigo), ela devolve a predefinicao "longo" de sempre.
import re
import unicodedata
from pathlib import Path

from nucleo.comum import PASTA_PADRAO, ler_json

ARQUIVO = PASTA_PADRAO / "categorias_jogo.json"
SEGURA = "plataforma"  # a que menos corta: vale para jogo desconhecido
PARADA = 0.002  # movimento abaixo disso = a mesma imagem. A predefinicao usa 0,012, e mexer numa lista de menu da menos que isso
NUNCA = 1e9  # segundos: "nunca sai sozinho" (e nao infinito, que nao existe em JSON)
PAPO = ("fica", "avisa", "tirar")
# se o arquivo sumir ou estragar, o Studio continua com a categoria que menos corta
_RESERVA = {"nome": "Plataforma e ação", "exemplo": "", "frase": "", "tela_parada_s": None, "menu_s": 15, "menu_e_jogo": False,
            "resume_farm": False, "farm_de": [], "papo_chato": "fica", "corretor_tira_parado": False, "corte_max": 0.25,
            "junta_tentativas": False, "jogos": []}  # fmt: skip


def todas() -> dict:
    """{categoria: numeros}. Campo faltando ou de tipo errado (arquivo editado a mao) vale o da categoria mais segura."""
    lidas = (ler_json(ARQUIVO, {}) or {}).get("categorias")
    out = {}
    for nome, dados in (lidas if isinstance(lidas, dict) else {}).items():
        dados = dados if isinstance(dados, dict) else {}
        out[nome] = {k: _conferido(k, dados.get(k, v), v) for k, v in _RESERVA.items()}
    out.setdefault(SEGURA, dict(_RESERVA))
    return out


def _conferido(chave: str, valor, reserva):
    if chave == "tela_parada_s" and valor is None:
        return None
    if chave in ("tela_parada_s", "menu_s", "corte_max"):
        numero = isinstance(valor, (int, float)) and not isinstance(valor, bool) and valor > 0
        return valor if numero else reserva
    if chave == "papo_chato":
        return valor if valor in PAPO else reserva
    return valor if isinstance(valor, type(reserva)) else reserva


def da(categoria) -> dict:
    """Os numeros da categoria. Desconhecida ou vazia = a que menos corta."""
    lista = todas()
    return lista.get(str(categoria or ""), lista[SEGURA])


def existe(categoria) -> bool:
    return isinstance(categoria, str) and categoria in todas()


def _simples(texto) -> str:
    texto = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", texto))


def sugerida(jogo: str) -> str:
    """A categoria deste jogo pela lista pequena do arquivo ("" = nao conheco: quem chama pergunta ou usa a SEGURA)."""
    nome = f" {_simples(jogo)} "
    achadas = [(len(j), cat) for cat, d in todas().items() for j in map(_simples, d["jogos"]) if j and f" {j} " in nome]
    return max(achadas)[1] if achadas else ""


# ------------------------------------------------------------------ as regras de corte
def regras(categoria) -> dict:
    """A predefinicao "longo" (a do dono, se ele mudou) com os minimos da categoria por cima e os campos novos. Um minimo so pode
    subir: a categoria nunca corta mais do que a predefinicao cortaria."""
    from autoedit import predefinicoes

    d, base = da(categoria), predefinicoes.da("longo")
    parada = NUNCA if d["tela_parada_s"] is None else float(d["tela_parada_s"])
    return {
        **base,
        "silencio_min": max(float(base["silencio_min"]), parada),
        "sem_acao_min": max(float(base["sem_acao_min"]), parada),
        "sem_jogo_min": max(float(base["sem_jogo_min"]), float(d["menu_s"])),
        "movimento_baixo": min(float(base["movimento_baixo"]), PARADA),  # so tela igual conta como parada
        "silencio_so_sem_acao": True,  # jogar calado com a tela mexendo nunca e silencio
        "acelerar_em_vez_de_cortar": False,
        "categoria": str(categoria) if existe(categoria) else SEGURA,
        "por_motivo": True,  # um menu comprido nao leva junto a tela parada que veio do lado
        "menu_e_jogo": d["menu_e_jogo"],
        "junta_tentativas": d["junta_tentativas"],
    }


def pedido_do_episodio(pasta) -> dict | None:
    """O pedido deste projeto, se ele e de um episodio e os pedidos estao ligados. None = tudo como antes do pedido existir."""
    from nucleo import pedido

    d = pedido.valendo(Path(pasta))
    return d if d and d["tipo"] == "episodio" else None


def regras_do_projeto(pasta) -> dict:
    """As regras de corte do video longo deste projeto. Sem pedido, a predefinicao "longo" (o mesmo resultado de sempre)."""
    from autoedit import predefinicoes

    d = pedido_do_episodio(pasta)
    if not d:
        return predefinicoes.da("longo")
    from aprendizado import sinais_longo

    r = sinais_longo.nas_regras(regras(d["categoria"]), sinais_longo.da_serie(d["serie"], d["categoria"]))
    return {**r, "papo_chato": papo(d)}


def papo(d: dict) -> str:
    """ "fica", "avisa" ou "tirar": a escolha do dono no pedido; sem ela, a da categoria."""
    return d.get("papo_chato") if d.get("papo_chato") in PAPO else da(d.get("categoria"))["papo_chato"]
