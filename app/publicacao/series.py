# Series do canal (ex.: "Hytale"): o Studio lembra, para cada serie, o numero do ultimo episodio publicado, o dia
# fixo da semana em que ela sai, o horario e a playlist. Ao publicar o proximo episodio, ele ja vem com o numero
# certo no titulo ("... - Hytale - Ep. 4"), agendado no dia fixo e na playlist da serie.
# Fica nos ajustes deste PC (ajustes.json), na chave "series": {"Hytale": {"episodio": 3, "dia": 2, "hora": "18:00",
# "playlist": "Hytale"}}, e "ultima_serie" (a serie sugerida para o proximo episodio). "dia": 0 = segunda ... 6 =
# domingo, ou None (sem dia fixo).
# No projeto (projeto.json) fica "serie": {"nome": "Hytale", "episodio": 4}: o numero que aquele episodio recebeu.
import re
from datetime import datetime, timedelta
from pathlib import Path

from nucleo.comum import gravar_json, ler_ajustes, ler_json, salvar_ajustes
from publicacao.horario import FOLGA_MINUTOS, _hora, agora, em_brasilia

LIMITE_TITULO = 100
NOMES_DOS_DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
SEM_DIA = "sem dia fixo"
# o numero no fim do titulo, do jeito de hoje ("- Ep. 4") e dos de antes ("#4", "Episódio 4")
RE_NUMERO = re.compile(r"\s*(?:[-–|·]\s*)?(?:#\s*|\bep(?:is[oó]dio)?\.?\s*#?\s*)(\d+)\s*$", re.IGNORECASE)
RE_JOGO_NO_FIM = re.compile(r"^(.*\S)\s*(?:\||\s[-–])\s+([^|]+?)$")  # "titulo | JOGO" ou "titulo - JOGO"


def todas() -> dict:
    series = ler_ajustes().get("series")
    return series if isinstance(series, dict) else {}


def da_serie(nome: str) -> dict:
    return dict(todas().get(str(nome or "").strip()) or {})


def ultima() -> str:
    return str(ler_ajustes().get("ultima_serie") or "")


def nome_do_dia(dia) -> str:
    return NOMES_DOS_DIAS[dia] if isinstance(dia, int) and 0 <= dia < 7 else SEM_DIA


def dia_do_nome(texto: str):
    """'quarta' -> 2; 'sem dia fixo' (ou qualquer outra coisa) -> None."""
    texto = str(texto or "").strip().lower()
    return next((k for k, nome in enumerate(NOMES_DOS_DIAS) if texto and nome.startswith(texto[:3])), None)


def proximo_dia_fixo(dia: int, hora: str = "18:00", referencia: datetime | None = None) -> datetime:
    """O proximo 'dia' da semana (0 = segunda) no horario 'hora' (Brasilia), pelo menos 1 hora a partir de agora."""
    h, m = _hora(hora or "18:00")
    ref = em_brasilia(referencia) if referencia else agora()
    candidato = ref.replace(hour=h, minute=m, second=0, microsecond=0) + timedelta(days=(dia - ref.weekday()) % 7)
    if candidato < ref + timedelta(minutes=FOLGA_MINUTOS):
        candidato += timedelta(days=7)
    return candidato


def titulo_sem_numero(titulo: str) -> str:
    return RE_NUMERO.sub("", str(titulo or "")).strip()


def titulo_com_numero(titulo: str, nome: str, numero: int) -> str:
    """O jeito do canal (issue #58): 'Construí uma base' + Hytale + 4 -> 'Construí uma base - Hytale - Ep. 4'. O jogo que o titulo
    ja traz no fim ('... | HYTALE') fica como esta escrito; se ele fala o jogo no meio da frase, vai so o numero. Encurta o
    comeco para caber nas 100 letras do YouTube."""
    base, nome = titulo_sem_numero(titulo), str(nome or "").strip()
    jogo = ""
    if (m := RE_JOGO_NO_FIM.match(base)) and _mesmo_jogo(m.group(2), nome):
        base, jogo = m.group(1).rstrip(" |-–"), m.group(2).strip()
    elif nome and nome.lower() not in base.lower():
        jogo = nome
    fim = (f" - {jogo}" if jogo else "") + f" - Ep. {int(numero)}"
    if len(base) + len(fim) > LIMITE_TITULO:
        base = base[: LIMITE_TITULO - len(fim) - 1].rstrip() + "…"
    return base + fim


def _mesmo_jogo(a: str, b: str) -> bool:
    """"MARIO 64" e "Super Mario 64" sao o mesmo jogo: as palavras de um estao todas no outro."""
    from autoedit.alucinacao import simples

    a, b = set(simples(a).split()), set(simples(b).split())
    return bool(a and b) and (a <= b or b <= a)


def tem_o_numero(titulo: str, numero) -> bool:
    """O titulo ja diz este episodio? ("Ep. 4", "#4")"""
    return bool(re.search(rf"(?:#\s*|\bep(?:is[oó]dio)?\.?\s*){int(numero or 0)}\b", str(titulo or ""), re.IGNORECASE))


def sugestao(projeto: dict | None = None) -> dict:
    """A serie sugerida para o episodio: a que o projeto ja tem (publicando de novo) ou a ultima usada, com o
    proximo numero. {} se nao tem serie nenhuma ainda."""
    projeto = projeto or {}
    ja = projeto.get("serie") if isinstance(projeto.get("serie"), dict) else {}
    nome = str(ja.get("nome") or ultima()).strip()
    if not nome:
        return {}
    s = da_serie(nome)
    try:
        numero = int(ja.get("episodio") or 0) or int(s.get("episodio") or 0) + 1
    except (TypeError, ValueError):
        numero = 1
    dia = s.get("dia") if isinstance(s.get("dia"), int) else None
    return {"nome": nome, "episodio": max(1, numero), "dia": dia, "hora": str(s.get("hora") or ""),
            "playlist": str(s.get("playlist") or "")}  # fmt: skip


def aplicar(item: dict, serie: dict, referencia: datetime | None = None) -> dict:
    """Poe a serie no rascunho do video longo: numero no titulo, dia fixo no horario e a playlist da serie."""
    from publicacao import ligacoes
    from publicacao.horario import iso

    if not serie or not serie.get("nome"):
        item.pop("serie", None)
        ligacoes.aplicar(item)
        return item
    numero = max(1, int(serie.get("episodio") or 1))
    dia = serie.get("dia") if isinstance(serie.get("dia"), int) else None
    item["serie"] = {"nome": str(serie["nome"]).strip(), "episodio": numero, "dia": dia}
    item["titulo"] = titulo_com_numero(item.get("titulo", ""), serie["nome"], numero)
    if dia is not None:
        hora = serie.get("hora") or em_brasilia(item["horario"]).strftime("%H:%M")
        item["horario"] = iso(proximo_dia_fixo(dia, hora, referencia))
    if serie.get("playlist"):
        item["playlist"] = serie["playlist"]
    ligacoes.aplicar(item)  # o link do episodio anterior e o da playlist
    return item


def lembrar(item: dict):
    """Depois do Confirmar: anota a serie nos ajustes (proximo episodio = este + 1) e no projeto.json."""
    from nucleo.comum import PASTA_SHORTS

    serie = item.get("serie") if isinstance(item.get("serie"), dict) else None
    if item.get("tipo") != "longo" or not serie or not serie.get("nome"):
        return
    nome, numero = str(serie["nome"]).strip(), int(serie.get("episodio") or 1)
    series = todas()
    antes = dict(series.get(nome) or {})
    series[nome] = {
        "episodio": max(numero, int(antes.get("episodio") or 0)),
        "dia": serie.get("dia") if isinstance(serie.get("dia"), int) else None,
        "hora": em_brasilia(item["horario"]).strftime("%H:%M"),
        "playlist": str(item.get("playlist") or antes.get("playlist") or ""),
    }
    salvar_ajustes({"series": series, "ultima_serie": nome})
    arq = Path(PASTA_SHORTS) / item["projeto"] / "projeto.json"
    if arq.parent.is_dir():
        projeto = ler_json(arq, {}) or {}
        projeto["serie"] = {"nome": nome, "episodio": numero}
        gravar_json(arq, projeto)
