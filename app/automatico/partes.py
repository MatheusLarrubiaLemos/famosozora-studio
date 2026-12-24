# LIVE EM PARTES: decide quais gravacoes sao pedacos da mesma live. Na duvida, NAO junta: tratar como duas gravacoes se
# conserta; juntar errado estraga as duas. So contas (nao le arquivo nenhum); quem junta e videos_longos/juntar.py.
# Uma gravacao aqui = {"arquivo", "duracao", "largura", "altura", "fps", "faixas_de_som", "acabou" (data do arquivo)}.
import re
from pathlib import Path

from automatico.vigia import inicio_pelo_nome

ENTRE_PARTES = 15 * 60.0  # de uma parte para a outra passam menos de 15 minutos
SOBRE = 90.0  # uma comecar antes de a outra acabar: ate isso e so arredondamento
_NUMERO = re.compile(r"^(.*?)(\d{1,3})\)?\s*$")


def _numerado(nome: str) -> tuple | None:
    """("live de sabado parte ", 2), se o nome acaba num numero."""
    m = _NUMERO.match(Path(nome).stem)
    if not m or not re.sub(r"[\W_]", "", m.group(1)):
        return None
    return re.sub(r"[\s\-_#(]+$", "", m.group(1)).casefold(), int(m.group(2))


def comecou(g: dict) -> float:
    pelo_nome = inicio_pelo_nome(Path(g["arquivo"]).name)
    return pelo_nome if pelo_nome is not None else float(g["acabou"]) - float(g["duracao"])


def nomes_seguidos(antes: str, depois: str) -> bool:
    """Os dois nomes tem data e hora (o segundo mais tarde) ou o mesmo nome com numeros seguidos."""
    a, b = inicio_pelo_nome(Path(antes).name), inicio_pelo_nome(Path(depois).name)
    if a is not None and b is not None:
        return b > a
    if a is not None or b is not None:
        return False
    a, b = _numerado(antes), _numerado(depois)
    return bool(a and b and a[0] == b[0] and b[1] == a[1] + 1)


def continua(antes: dict, depois: dict) -> bool:
    """A segunda gravacao e a continuacao da primeira? Todos os sinais precisam bater."""
    if any(antes[k] != depois[k] for k in ("largura", "altura", "faixas_de_som")):
        return False
    if abs(antes["fps"] - depois["fps"]) > 0.05 or not nomes_seguidos(antes["arquivo"], depois["arquivo"]):
        return False
    buraco = comecou(depois) - (comecou(antes) + float(antes["duracao"]))
    return -SOBRE <= buraco < ENTRE_PARTES


def agrupar(gravacoes: list) -> list:
    """[[gravacoes da mesma live, em ordem], ...], da mais antiga para a mais nova."""
    grupos = []
    for g in sorted(gravacoes, key=lambda g: (comecou(g), str(g["arquivo"]))):
        if grupos and continua(grupos[-1][-1], g):
            grupos[-1].append(g)
        else:
            grupos.append([g])
    return grupos


def pode_vir_outra(ultima: dict, gravando: list, espera: float, agora: float, vista_ha: float) -> bool:
    """Segura o grupo? Sim se o nome aceita continuacao e ela pode estar chegando: a gravacao acabou ha menos de "espera"
    (pelo relogio do arquivo E pelo tempo que o Studio ja esta vendo ela), ou outra com o nome seguinte ainda cresce.
    gravando = os arquivos que ainda nao terminaram."""
    if any(nomes_seguidos(ultima["arquivo"], g) and _comeca_perto(ultima, g) for g in gravando):
        return True
    nome = Path(ultima["arquivo"]).name
    if inicio_pelo_nome(nome) is None and _numerado(nome) is None:
        return False
    parada = agora - float(ultima["acabou"])
    if parada < 0:  # relogio do PC errado: vale so o tempo que o Studio ja viu
        parada = 0.0
    return max(parada, vista_ha) < espera


def _comeca_perto(antes: dict, arquivo) -> bool:
    inicio = inicio_pelo_nome(Path(arquivo).name)
    return inicio is None or -SOBRE <= inicio - (comecou(antes) + float(antes["duracao"])) < ENTRE_PARTES
