# LINKS ENTRE OS VIDEOS de uma serie, na descricao (1.24.0): o episodio anterior e a playlist entram sozinhos no rascunho do
# episodio novo. O link do PROXIMO so existe depois que ele sai: ele entra na lista de correcoes dos videos antigos
# (canal/corrigir.py), que o dono aprova.
# O codigo da playlist no YouTube fica guardado quando o Studio poe um video nela (envio direto) ou quando le as playlists do
# canal: ajustes deste PC, chave "playlists_do_canal": {nome sem maiusculas: codigo}.
import re

from nucleo.comum import ler_ajustes, salvar_ajustes
from publicacao import fila

ANTERIOR, PROXIMO, SERIE = "▶ Episódio anterior", "▶ Próximo episódio", "▶ Série completa"


def _chave(nome) -> str:
    return " ".join(str(nome or "").split()).casefold()


def lembrar_playlist(nome: str, codigo: str):
    guardadas = ler_ajustes().get("playlists_do_canal")
    guardadas = dict(guardadas) if isinstance(guardadas, dict) else {}
    if nome and codigo and guardadas.get(_chave(nome)) != codigo:
        salvar_ajustes({"playlists_do_canal": {**guardadas, _chave(nome): codigo}})


def link_da_playlist(nome) -> str:
    guardadas = ler_ajustes().get("playlists_do_canal")
    codigo = (guardadas if isinstance(guardadas, dict) else {}).get(_chave(nome))
    return f"https://www.youtube.com/playlist?list={codigo}" if codigo else ""


def episodios(itens: list | None = None) -> dict:
    """{serie: {numero: item}} dos episodios que ja tem link (agendados ou no ar). O mesmo numero duas vezes: vale o ultimo."""
    out = {}
    for i in itens if itens is not None else fila.itens():
        serie = i.get("serie") if isinstance(i.get("serie"), dict) else {}
        if (
            i.get("tipo") == "longo"
            and i.get("link")
            and i.get("status") in ("agendado", "publicado")
            and serie.get("nome")
        ):
            try:
                out.setdefault(_chave(serie["nome"]), {})[int(serie.get("episodio") or 0)] = i
            except (TypeError, ValueError):
                continue
    return out


def linhas(item: dict, itens: list | None = None) -> list:
    """As linhas de link do rascunho deste episodio (so as que da para ter hoje)."""
    serie = item.get("serie") if isinstance(item.get("serie"), dict) else {}
    if not serie.get("nome"):
        return []
    numero = int(serie.get("episodio") or 0)
    antes = episodios(itens).get(_chave(serie["nome"]), {}).get(numero - 1)
    playlist = link_da_playlist(item.get("playlist") or serie["nome"])
    return ([f"{ANTERIOR} (#{numero - 1}): {antes['link']}"] if antes else []) + (
        [f"{SERIE}: {playlist}"] if playlist else []
    )


def sem_as_linhas(descricao: str) -> str:
    """A descricao sem as linhas de link que o Studio pos (para por de novo quando a serie ou o numero muda)."""
    marcas = re.compile(rf"^(?:{re.escape(ANTERIOR)}|{re.escape(SERIE)})\b.*$")
    limpas = [x for x in str(descricao or "").split("\n") if not marcas.match(x)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(limpas)).strip()


def depois_do_resumo(descricao: str, novas: list) -> str:
    """Poe as linhas logo depois do 1o paragrafo: a busca mostra o resumo, e o link fica antes do "mostrar mais"."""
    descricao = str(descricao or "").strip()
    if not novas:
        return descricao
    comeco, _, resto = descricao.partition("\n\n")
    return "\n\n".join(p for p in (comeco, "\n".join(novas), resto.strip()) if p)


def aplicar(item: dict):
    """Refaz as linhas de link do rascunho. Chamado quando a serie dele muda."""
    limpa = sem_as_linhas(item.get("descricao"))
    novas = linhas(item)
    if novas or limpa != str(item.get("descricao") or "").strip():
        item["descricao"] = depois_do_resumo(limpa, novas)
