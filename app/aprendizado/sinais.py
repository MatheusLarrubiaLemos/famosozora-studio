# OS SINAIS QUE O DONO DA SEM PERCEBER (1.31.0), em <pasta de trabalho>\automatico\sinais.json: o Short pronto que ele descartou e o que
# ele mudou num Short antes de postar. A mesma mudanca em 5 Shorts vira ajuste (aprendizado\do_dono.json) e os proximos ja saem
# assim. Postar sem mexer nao conta: ele pode so nao ter visto.
from datetime import datetime
from pathlib import Path
from statistics import median

from aprendizado import estudo
from nucleo.comum import PASTA_CANAL, PASTA_SHORTS, gravar_json, ler_json, ler_tempo
from nucleo.registro import registrar

VEZES = 5
RECENTES = 20  # a mudanca tem que aparecer entre os ultimos Shorts postados: gosto antigo nao vira regra
PONTA_S = 0.3  # mexer menos que isto numa ponta nao diz nada
PONTA_MAX = 3.0


def arquivo() -> Path:
    return PASTA_CANAL / "automatico" / "sinais.json"


def ler() -> list:
    d = ler_json(arquivo(), [])
    return [x for x in d if isinstance(x, dict)] if isinstance(d, list) else []


def guardar(sinal: dict):
    with estudo.gravando():
        arquivo().parent.mkdir(parents=True, exist_ok=True)
        gravar_json(
            arquivo(),
            [*estudo.ler_para_gravar(arquivo(), list), {**sinal, "em": datetime.now().isoformat(timespec="seconds")}][
                -2000:
            ],
        )


def tirar(projeto: str, video: str):
    """O dono voltou atras: o descarte deixa de contar."""
    with estudo.gravando():
        if dados := estudo.ler_para_gravar(arquivo(), list):
            fica = [s for s in dados if not isinstance(s, dict) or s.get("o_que") != "descartou" or (s.get("projeto"), s.get("video")) != (projeto, video)]  # fmt: skip
            gravar_json(arquivo(), fica)


def tecnicas_do_short(projeto: str, video: str) -> dict | None:
    """O que o aprendizado tinha posto neste Short ("short:3"), para o descarte contar contra o teste certo."""
    from shorts.cortes import ler_cortes

    try:
        tipo, _, n = str(video).partition(":")
        if tipo != "short":
            return None
        usou = ler_cortes(PASTA_SHORTS / projeto, gravar_migracao=False)["cortes"][int(n) - 1].get("aprendizado")
        return {"com": sorted(usou.get("com") or {}), "sem": sorted(usou.get("sem") or []), "em": usou.get("em")} if usou else None  # fmt: skip
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return None


# ------------------------------------------------------------------ o que ele mudou antes de postar
def mudancas(pasta: Path, n: int) -> dict | None:
    """{"fim": segundos a mais (ou a menos), "comeco": ..., "sem_texto": True, "sem_gancho": True, "sem_efeito:risada": True,
    "enquadramento:jogo": True}: o que o dono mudou neste Short. {} = nada. None = Short de antes disto existir."""
    from shorts import edicao
    from shorts.cortes import ler_cortes

    corte = ((ler_cortes(pasta, gravar_migracao=False) or {}).get("cortes") or [])[n - 1]
    do_studio = corte.get("trecho_do_studio")
    if not do_studio:
        return None
    a, b = ler_tempo(corte["inicio"]), ler_tempo(corte["fim"])
    out = {}
    for nome, mexeu in (("comeco", a - do_studio[0]), ("fim", b - do_studio[1])):
        if PONTA_S <= abs(mexeu) <= PONTA_MAX:
            out[nome] = round(mexeu, 2)
    meu = edicao.ler_meu_plano(pasta, n, a, b)
    if meu.get("texto_tela") == "":
        out["sem_texto"] = True
    if meu.get("abertura") is False:
        out["sem_gancho"] = True
    usado = ((edicao.ler_plano(pasta, n) or {}).get("enquadramento") or {}).get("usado")
    if (
        meu.get("enquadramento") in ("reacao", "jogo") and meu["enquadramento"] != usado
    ):  # igual ao do Studio: nao mudou nada
        out[f"enquadramento:{meu['enquadramento']}"] = True
    for id_, ligado in (meu.get("efeitos") or {}).items():
        if ligado is False:
            out[f"sem_efeito:{id_.rsplit('-', 1)[0]}"] = True
    return out


def _ja_vinha(projeto: str, n: int) -> list:
    """Os ajustes do dono com que este Short ja nasceu. Um Short escolhido antes do ajuste nao diz que falta mais."""
    from shorts.cortes import ler_cortes

    usou = ler_cortes(PASTA_SHORTS / projeto, gravar_migracao=False)["cortes"][n - 1].get("aprendizado") or {}
    return sorted(usou.get("do_dono") or {})


def ao_postar(itens: list):
    """O dono confirmou a publicacao: guarda o que ele tinha mudado em cada Short. Nunca atrapalha a publicacao."""
    for it in itens:
        try:
            if it.get("tipo") != "short":
                continue
            mudou = mudancas(PASTA_SHORTS / it["projeto"], int(it["n"]))
            if mudou is not None:
                guardar({"o_que": "postou", "projeto": it["projeto"], "video": f"short:{int(it['n'])}", "mudou": mudou,
                         "ja_vinha": _ja_vinha(it["projeto"], int(it["n"]))})  # fmt: skip
        except Exception as e:  # noqa: BLE001
            registrar("aprendizado: não consegui guardar o que mudou no Short", e)
    try:
        _aprender()
    except Exception as e:  # noqa: BLE001
        registrar("aprendizado: não consegui juntar os sinais", e)


# ------------------------------------------------------------------ virar ajuste
def _arq() -> Path:
    return estudo.pasta_dados() / "do_dono.json"


def do_dono() -> dict:
    """{mudanca: {"valor", "videos", "em", "desfeito"}}."""
    d = ler_json(_arq(), {})
    return {str(k): v for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}


def valendo() -> dict:
    """{mudanca: valor} que os proximos Shorts ja levam."""
    return {k: v.get("valor") for k, v in do_dono().items() if not v.get("desfeito")}


def _aprender():
    with estudo.gravando():
        _juntar()


def _para_gravar() -> dict:
    return {str(k): v for k, v in estudo.ler_para_gravar(_arq()).items() if isinstance(v, dict)}


def _juntar():
    guardados, ultimos = _para_gravar(), {}
    for s in ler():  # refazer e postar de novo o mesmo Short conta uma vez so
        if s.get("o_que") == "postou":
            ultimos.pop((s.get("projeto"), s.get("video")), None)
            ultimos[s.get("projeto"), s.get("video")] = s
    recentes, juntos = list(ultimos.values())[-RECENTES:], {}
    for s in recentes:
        for k, v in (s.get("mudou") or {}).items():
            juntos.setdefault(k, []).append((s["em"], v))
    mudou = False
    for k, vezes in juntos.items():
        antes = guardados.get(k) or {}
        desde = str(antes.get("desfeito") or "")
        vezes = [v for em, v in vezes if em > desde]
        if antes and not antes.get("desfeito"):  # ja vale, e ele continua mexendo do mesmo lado: soma o que falta
            vezes = [v for s in recentes if s["em"] > antes["em"] and k in (s.get("ja_vinha") or [])
                     for kk, v in (s.get("mudou") or {}).items() if kk == k]  # fmt: skip
        if k in ("fim", "comeco"):
            lado = 1 if sum(v > 0 for v in vezes) * 2 >= len(vezes) else -1
            vezes = [v for v in vezes if v * lado > 0]
        if len(vezes) < VEZES or (antes and not antes.get("desfeito") and k not in ("fim", "comeco")):
            continue
        valor = True
        if k in ("fim", "comeco"):
            base = float(antes.get("valor") or 0) if antes and not antes.get("desfeito") else 0.0
            valor = round(max(-PONTA_MAX, min(PONTA_MAX, base + median(vezes))), 2)
        guardados[k] = {"valor": valor, "videos": len(vezes), "em": datetime.now().isoformat(timespec="seconds")}
        if k.startswith("enquadramento:"):  # os dois jeitos nao valem juntos: fica o de agora
            for outro in [
                x for x in guardados if x.startswith("enquadramento:") and x != k and not guardados[x].get("desfeito")
            ]:
                del guardados[outro]
        mudou = True
    if mudou:
        estudo.pasta_dados().mkdir(parents=True, exist_ok=True)
        gravar_json(_arq(), guardados)


def desfazer(chave: str):
    with estudo.gravando():
        d = _para_gravar()
        if chave not in d or d[chave].get("desfeito"):
            raise ValueError("Isso já não está valendo.")
        d[chave]["desfeito"] = datetime.now().isoformat(timespec="seconds")
        gravar_json(_arq(), d)


FRASES = {"sem_texto": "tirar o texto do começo", "sem_gancho": "tirar o gancho do começo",
          "enquadramento:jogo": "mostrar só o jogo", "enquadramento:reacao": "mostrar câmera e jogo"}  # fmt: skip


def frase(chave: str, valor) -> str:
    if chave in FRASES:
        return FRASES[chave]
    if chave.startswith("sem_efeito:"):
        from nucleo.efeitos_video import catalogo

        tipo = chave.split(":", 1)[1]
        return f"tirar o efeito “{(catalogo()['efeitos'].get(tipo) or {}).get('nome', tipo)}”"
    segundos = f"{abs(float(valor or 0)):.1f} s".replace(".", ",")
    if chave == "fim":
        return f"{'esticar' if float(valor or 0) > 0 else 'encurtar'} o fim em {segundos}"
    return f"começar {segundos} {'depois' if float(valor or 0) > 0 else 'antes'}"
