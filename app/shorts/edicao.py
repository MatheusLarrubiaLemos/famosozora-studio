# Edicao de cada Short (musica, efeitos sonoros e nome de quem fala), separada da sugestao do Claude.
# Arquivos (na pasta do projeto):
#   edicao_shorts\NN_sugestao.json  -> o que saiu da geracao (sugestao do Claude, ja com os arquivos escolhidos)
#   edicao_shorts\NN_edicao.json    -> o que voce mudou no editor (so existe se voce mexeu)
#   edicao_shorts\NN_conferido.json -> o que o Studio viu no video pronto (comeco ruim, final, volume), refeito a cada geracao
# "Restaurar sugestao do Claude" = apagar o NN_edicao.json.
# VERSAO 2 (1.22.0): os dois guardam tambem a montagem na tela (shorts/plano_visual.py), cada um na sua chave, fora do que o
# editor de audio le e grava:
#   sugestao: "plano" = o que o Studio decidiu (abertura, texto, enquadramento, efeitos e final);
#   edicao: "meu_plano" = so o que voce mudou nisso (com o trecho a que pertence).
# A edicao tambem pode ter "fora_do_short": sons que voce pos num pedaco que saiu do Short (o gancho desligado, por exemplo).
# Eles nao tocam e voltam sozinhos se o pedaco voltar.
# Arquivo da versao 1 continua valendo: sem "plano", o Short e refeito do jeito que era.
# (O nome "edicao.json" solto na pasta do projeto ja e do video longo; por isso esta pasta separada.)
import copy
from pathlib import Path

from nucleo.comum import gravar_json, ler_json

PASTA = "edicao_shorts"
VERSAO = 2


def vazia(ini: float | None = None, fim: float | None = None) -> dict:
    return {
        "versao": VERSAO,
        "corte": {"inicio": ini, "fim": fim} if ini is not None else None,
        "musica": {"ligada": True, "arquivo": "", "volume": None},  # volume None = o do config.json
        "trocas_musica": [],  # [{"tempo": 30.1, "arquivo": "epico/virada.mp3"}] (tempo do Short)
        "efeitos_ligados": True,
        "efeitos": [],  # [{"tempo", "categoria", "arquivo", "volume", "motivo"}] (tempo do Short)
        "mostrar_nome_falante": False,
    }


def normalizar(dados) -> dict:
    """Completa o que faltar com os valores padrao (arquivo antigo ou escrito a mao)."""
    base = vazia()
    if not isinstance(dados, dict):
        return base
    out = copy.deepcopy(base)
    for k in base:
        if k in dados and k != "versao":
            out[k] = copy.deepcopy(dados[k])
    if not isinstance(out["musica"], dict):
        out["musica"] = base["musica"]
    out["musica"] = {**base["musica"], **out["musica"]}
    for k in ("efeitos", "trocas_musica"):
        out[k] = sorted(
            (
                [x for x in out[k] if isinstance(x, dict) and _numero(x.get("tempo")) is not None]
                if isinstance(out[k], list)
                else []
            ),
            key=lambda x: float(x["tempo"]),
        )
    guardados = dados.get("fora_do_short")  # sons seus cujo lugar saiu do Short (audio_short.no_tempo_de_agora)
    guardados = [x for x in guardados if isinstance(x, dict) and x.get("lista") in ("efeitos", "trocas_musica")
                 and _numero(x.get("no_video")) is not None] if isinstance(guardados, list) else []  # fmt: skip
    if guardados:
        out["fora_do_short"] = copy.deepcopy(guardados)
    out["efeitos_ligados"] = bool(out["efeitos_ligados"])
    out["mostrar_nome_falante"] = bool(out["mostrar_nome_falante"])
    return out


def _numero(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def arq_sugestao(pasta: Path, n: int) -> Path:
    return pasta / PASTA / f"{n:02d}_sugestao.json"


def arq_edicao(pasta: Path, n: int) -> Path:
    return pasta / PASTA / f"{n:02d}_edicao.json"


def _cru(arq: Path) -> dict:
    """O arquivo como esta gravado ({} = nao existe ou esta com erro)."""
    dados = ler_json(arq, None)
    return dados if isinstance(dados, dict) else {}


def _gravar(arq: Path, dados: dict, mais: dict):
    """Grava a parte do audio e o que mais houver ("plano", "meu_plano"...); o que for vazio nao entra."""
    arq.parent.mkdir(exist_ok=True)
    gravar_json(arq, {**dados, **{k: v for k, v in mais.items() if v}})


def salvar_sugestao(pasta: Path, n: int, dados: dict, plano: dict | None = None):
    _gravar(arq_sugestao(pasta, n), normalizar(dados), {"plano": plano})


def salvar_edicao(pasta: Path, n: int, dados: dict):
    """O que voce mudou no audio. O que voce mudou na montagem (meu_plano) continua no arquivo."""
    arq = arq_edicao(pasta, n)
    _gravar(arq, normalizar(dados), {"meu_plano": _cru(arq).get("meu_plano")})


def ler_sugestao(pasta: Path, n: int):
    d = _cru(arq_sugestao(pasta, n))
    return normalizar(d) if d else None


def ler_edicao(pasta: Path, n: int):
    """O que voce mudou no audio, ou None (o arquivo so com mudanca na montagem nao tem a parte do audio)."""
    d = _cru(arq_edicao(pasta, n))
    return normalizar(d) if d and set(d) != {"versao", "meu_plano"} else None


def restaurar_sugestao(pasta: Path, n: int):
    """O audio volta a ser o da sugestao. O que voce mudou na montagem fica."""
    arq = arq_edicao(pasta, n)
    meu = _cru(arq).get("meu_plano")
    if meu:
        _gravar(arq, {"versao": VERSAO}, {"meu_plano": meu})
    else:
        arq.unlink(missing_ok=True)


# ------------------------------------------------------------------ a montagem na tela (shorts/plano_visual.py)
def ler_plano(pasta: Path, n: int, ini: float | None = None, fim: float | None = None) -> dict | None:
    """O plano guardado na sugestao, se ela tiver um (a da versao 1 nao tem). Com ini e fim: so se for deste trecho."""
    d = _cru(arq_sugestao(pasta, n))
    vale = isinstance(d.get("plano"), dict) and (ini is None or mesmo_corte(d, ini, fim))
    return d["plano"] if vale else None


def ler_meu_plano(pasta: Path, n: int, ini: float, fim: float) -> dict:
    """So o que voce mudou na montagem deste trecho ({} = nada). Mexer um pouco no comeco ou no fim do corte nao perde."""
    from shorts.cortes import mesmo_trecho

    meu = _cru(arq_edicao(pasta, n)).get("meu_plano")
    try:
        dele = isinstance(meu, dict) and mesmo_trecho(float(meu["inicio"]), float(meu["fim"]), ini, fim)
    except (KeyError, TypeError, ValueError):
        return {}
    return {k: v for k, v in meu.items() if k not in ("inicio", "fim")} if dele else {}


def salvar_meu_plano(pasta: Path, n: int, ini: float, fim: float, meu: dict):
    """Troca o que voce mudou na montagem, sem mexer no que voce mudou no audio. Vazio = volta ao que o Studio decidiu."""
    arq = arq_edicao(pasta, n)
    antes = {k: v for k, v in _cru(arq).items() if k != "meu_plano"}
    if meu:
        _gravar(arq, {**antes, "versao": VERSAO}, {"meu_plano": {"inicio": ini, "fim": fim, **meu}})
    elif set(antes) - {"versao"}:
        _gravar(arq, antes, {})
    else:
        arq.unlink(missing_ok=True)


def anotar_conferencia(pasta: Path, n: int, conferido: dict):
    """O que o Studio viu no video pronto, para a tela mostrar: {"avisos": [frases], "final": "inscreva" ou "seco", "corte":
    trecho_usado(), "lufs", "pico"}. Num arquivo so disso: refazer o Short nao mexe na sugestao."""
    arq = pasta / PASTA / f"{n:02d}_conferido.json"
    arq.parent.mkdir(exist_ok=True)
    gravar_json(arq, {"versao": 1, **conferido})


def trecho_usado(m: dict) -> dict:
    """De que pedacos da live o Short foi feito: fica no NN_conferido.json, para saber se o corte mudou depois."""
    return {"inicio": round(m["ini"], 2), "fim": round(m["fim"], 2),
            "tirados": [[round(a, 2), round(b, 2)] for a, b in m["internos"]]}  # fmt: skip


def ler_conferencia(pasta: Path, n: int) -> dict:
    return _cru(pasta / PASTA / f"{n:02d}_conferido.json")


def mesmo_corte(dados: dict | None, ini: float, fim: float) -> bool:
    """A edicao e deste trecho? (se voce pediu cortes novos, o Short NN pode ter virado outro trecho)"""
    c = (dados or {}).get("corte") or {}
    if c.get("inicio") is None:
        return True  # arquivo sem o trecho anotado: vale
    return abs(float(c["inicio"]) - ini) < 0.05 and abs(float(c["fim"]) - fim) < 0.05


def valendo(pasta: Path, n: int, ini: float, fim: float):
    """A edicao que vale no render: a sua (se for deste trecho), senao a sugestao, senao None."""
    for d in (ler_edicao(pasta, n), ler_sugestao(pasta, n)):
        if d is not None and mesmo_corte(d, ini, fim):
            return d
    return None
