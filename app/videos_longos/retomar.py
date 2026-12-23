# Episodio pela metade: o "Gerar o episodio" guarda cada pedaco pronto em episodio\_temp\episodio (plano.json +
# feitas.json); numa live separada em varios episodios, cada um tem o seu: episodio\_temp\epK. Se o Studio fechou
# (ou o PC desligou) no meio, ao abrir de novo o Studio usa isto para perguntar se quer continuar de onde parou.
# Rodar o "Gerar o episodio" de novo ja continua sozinho (editar_episodio.py).
# 1.23.0: os pedacos ficam guardados por alguns dias tambem DEPOIS de pronto ("pronto" no plano.json;
# "episodio_guardar_pedacos_dias" no config.json, 0 = nao guarda): mudou um cartao ou um corte, so o pedaco dele e refeito.
# Eles saem sozinhos no prazo, quando o episodio e publicado, ou se o disco estiver com pouco espaco (limpar_prontos).
import shutil
from datetime import datetime
from pathlib import Path

from nucleo.comum import gravar_json, ler_json


def pasta_temp(pasta_projeto: Path) -> Path:
    """O temporario do episodio pela metade (o primeiro que achar), ou o de uma live nao dividida se nao tiver."""
    candidatas = pastas_temp(pasta_projeto)
    return next((t for t in candidatas if _pela_metade(t)), candidatas[0])


def pastas_temp(pasta_projeto: Path) -> list:
    """episodio\\_temp\\episodio e, em ordem de numero, episodio\\_temp\\ep1, ep2..."""
    raiz = Path(pasta_projeto) / "episodio" / "_temp"
    eps = [p for p in raiz.glob("ep*") if p.is_dir() and p.name[2:].isdigit()] if raiz.exists() else []
    return [raiz / "episodio"] + sorted(eps, key=lambda p: int(p.name[2:]))


def _pela_metade(temp: Path) -> tuple | None:
    plano = ler_json(temp / "plano.json", None)
    if not isinstance(plano, dict) or not plano.get("partes") or plano.get("pronto"):
        return None
    total = len(plano["partes"])
    feitas = ler_json(temp / "feitas.json", []) or []
    prontos = sum(1 for k in feitas if (temp / f"parte_{int(k):04d}.mp4").exists())
    return prontos, total


def pela_metade(pasta_projeto: Path) -> tuple | None:
    """(pedacos prontos, total de pedacos) se o episodio deste projeto ficou pela metade; senao None."""
    return _pela_metade(pasta_temp(pasta_projeto))


def argumentos(pasta_projeto: Path) -> list:
    """O que passar ao editar_episodio para continuar: [] (live nao dividida) ou ["--episodio", "K"]."""
    temp = pasta_temp(pasta_projeto)
    return ["--episodio", temp.name[2:]] if temp.name.startswith("ep") and temp.name[2:].isdigit() else []


def marca(pasta_projeto: Path) -> str:
    """Identifica ESTA vez que ficou pela metade (para nao perguntar de novo se a pessoa disse "agora nao")."""
    temp = pasta_temp(pasta_projeto)
    arq = temp / "plano.json"
    extra = "" if temp.name == "episodio" else f"|{temp.name}"
    try:
        return f"{Path(pasta_projeto).name}{extra}|{arq.stat().st_mtime_ns}"
    except OSError:
        return ""


# ------------------------------------------------------------------ os pedacos de um episodio que ja saiu
def _dias(cfg: dict) -> float:
    try:
        return max(0.0, float(cfg.get("episodio_guardar_pedacos_dias", 3) or 0))
    except (TypeError, ValueError):
        return 3.0


def _pouco_disco(pasta: Path, cfg: dict) -> bool:
    from nucleo import espaco

    return espaco.livre_no_disco(pasta) < espaco.limites(cfg)[1]


def guardar_prontos(temp: Path, cfg: dict) -> bool:
    """O episodio saiu: marca os pedacos como prontos e deixa guardados. False = nao e para guardar (desligado no config.json ou
    pouco espaco livre no disco): quem chamou apaga, como sempre foi."""
    plano = ler_json(temp / "plano.json", None)
    if not _dias(cfg) or not isinstance(plano, dict) or _pouco_disco(temp, cfg):
        return False
    gravar_json(temp / "plano.json", {**plano, "pronto": datetime.now().isoformat(timespec="seconds")})
    for arq in temp.iterdir():  # so os pedacos: o som final e as listas nao servem mais
        if arq.is_file() and not arq.name.startswith("parte_") and arq.suffix != ".json":
            arq.unlink(missing_ok=True)
    return True


def limpar_ao_abrir() -> int:
    """O Studio abriu: solta os pedacos guardados que ja nao servem (todos os projetos de uma vez; so olha as pastas _temp)."""
    from nucleo.comum import PASTA_SHORTS, carregar_config
    from publicacao import fila

    pastas = [raiz.parents[1] for raiz in PASTA_SHORTS.glob("*/episodio/_temp")] if PASTA_SHORTS.exists() else []
    if not pastas:
        return 0
    publicados = {i.get("projeto") for i in fila.itens() if i.get("tipo") == "longo" and i.get("status") == "publicado"}
    return limpar_prontos(pastas, carregar_config(), publicados)


def limpar_prontos(pastas: list, cfg: dict, publicados=()) -> int:
    """Apaga os pedacos guardados que passaram do prazo, os de episodio ja publicado (nomes em publicados) e, com pouco disco, todos.
    Pedaco de episodio pela metade nunca sai daqui. Devolve quantos episodios limpou."""
    n, agora = 0, datetime.now()
    for pasta in map(Path, pastas):
        for temp in pastas_temp(pasta):
            plano = ler_json(temp / "plano.json", None) if (temp / "plano.json").exists() else None
            if not isinstance(plano, dict) or not plano.get("pronto"):
                continue
            try:
                velho = (agora - datetime.fromisoformat(plano["pronto"])).total_seconds() > _dias(cfg) * 86400
            except (TypeError, ValueError):
                velho = True
            if velho or pasta.name in publicados or _pouco_disco(pasta, cfg):
                shutil.rmtree(temp, ignore_errors=True)
                n += 1
                try:
                    temp.parent.rmdir()  # so se ficou vazio
                except OSError:
                    pass
    return n
