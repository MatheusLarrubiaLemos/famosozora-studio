# Episodio pela metade: o "Gerar o episodio" guarda cada pedaco pronto em episodio\_temp\episodio (plano.json +
# feitas.json); numa live separada em varios episodios, cada um tem o seu: episodio\_temp\epK. Se o Studio fechou
# (ou o PC desligou) no meio, ao abrir de novo o Studio usa isto para perguntar se quer continuar de onde parou.
# Rodar o "Gerar o episodio" de novo ja continua sozinho (editar_episodio.py).
from pathlib import Path

from nucleo.comum import ler_json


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
    if not isinstance(plano, dict) or not plano.get("partes"):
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
