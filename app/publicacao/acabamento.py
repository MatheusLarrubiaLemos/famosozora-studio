# ACABAMENTO dos videos longos (1.24.0): o que o YouTube nao deixa um programa fazer e que ainda falta depois que o video sai:
# a TELA FINAL (o proximo video e o inscrever-se nos ultimos segundos) e o TESTAR E COMPARAR (ate 3 thumbs disputando).
# O Studio lista os que faltam, manda o Claude fazer no YouTube Studio (so os marcados) e o dono marca o que ja fez.
# <pasta de trabalho>\configuracoes\acabamento.json: {"versao": 1, "videos": {codigo: {passo: "feito" | "dispensado"}}}
import threading
from datetime import datetime, timedelta
from pathlib import Path

from nucleo.comum import gravar_json, ler_json
from publicacao import fila, ligacoes
from publicacao.horario import agora, em_brasilia
from publicacao.relacionado import codigo_do_video

TELA_FINAL, COMPARAR = "tela_final", "comparar"
NOMES = {TELA_FINAL: "Tela final", COMPARAR: "Testar e comparar as thumbs"}
DIAS = 60  # video mais velho que isso nao cobra mais
_trava = threading.RLock()


def _arquivo() -> Path:
    return fila.arquivo().with_name("acabamento.json")


def ler() -> dict:
    d = ler_json(_arquivo(), {}) or {}
    videos = d.get("videos") if isinstance(d, dict) else None
    return {c: v for c, v in videos.items() if isinstance(v, dict)} if isinstance(videos, dict) else {}


def anotar(codigo: str, passo: str, situacao: str):
    """situacao: "feito", "dispensado" ou "" (volta para a lista)."""
    if passo not in NOMES or situacao not in ("feito", "dispensado", ""):
        raise ValueError("Esse passo não existe.")
    with _trava:
        dados = ler()
        nota = dados.setdefault(codigo, {})
        nota.pop(passo, None)
        if situacao:
            nota[passo] = situacao
        gravar_json(_arquivo(), {"versao": 1, "videos": {c: v for c, v in dados.items() if v}})


def _proximo(item: dict) -> str:
    """O link que combina na tela final: a playlist da serie, onde o proximo episodio entra sozinho."""
    serie = item.get("serie") if isinstance(item.get("serie"), dict) else {}
    return ligacoes.link_da_playlist(item.get("playlist") or serie.get("nome")) if item.get("playlist") or serie else ""


def _thumbs(item: dict) -> list:
    """As thumbs para o teste: a que foi e as outras sugestoes guardadas do mesmo video."""
    from publicacao import embalagem

    s = embalagem.guardada(item["projeto"], str((item.get("episodio") or {}).get("id") or "ep"))
    todas = [str(item.get("thumb") or ""), *(t["arquivo"] for t in s.get("thumbs") or [])]
    return [t for t in dict.fromkeys(todas) if t and Path(t).is_file()][:3]


def pendencias(ref: datetime | None = None) -> list:
    """[{"codigo", "titulo", "faltam": [passos], "playlist", "thumbs"}] dos videos longos no ar, do mais novo ao mais velho."""
    hoje, notas, out = ref or agora(), ler(), []
    for i in fila.itens():
        codigo = codigo_do_video(i.get("link"))
        if i.get("tipo") != "longo" or i.get("status") != "publicado" or not codigo:
            continue
        try:
            saiu = em_brasilia(i["horario"])
        except (KeyError, TypeError, ValueError):
            continue
        if hoje - saiu > timedelta(days=DIAS):
            continue
        thumbs, nota = _thumbs(i), notas.get(codigo, {})
        passos = [TELA_FINAL, *([COMPARAR] if len(thumbs) > 1 else [])]
        faltam = [p for p in passos if not nota.get(p)]
        if faltam:
            out.append({"codigo": codigo, "titulo": i["titulo"], "faltam": faltam, "saiu": i["horario"], "thumbs": thumbs,
                        "playlist": _proximo(i)})  # fmt: skip
    return sorted(out, key=lambda p: p["saiu"], reverse=True)


def texto_pedido(escolhidos: list) -> str:
    """escolhidos = pendencias com "faltam" so com os passos marcados."""
    partes = ["Claude, termine estes vídeos no meu canal do YouTube (FamosoZora) pelo YouTube Studio, usando o Chrome (Claude in "
              "Chrome). Eu já estou logado e já aprovei o que está abaixo.", "",
              "Faça SÓ o que está pedido em cada vídeo. Não mude título, descrição, data nem visibilidade. Se uma opção não aparecer na "
              "minha conta, pule e me diga.", ""]  # fmt: skip
    for k, p in enumerate(escolhidos, 1):
        partes += [f"===== VÍDEO {k} de {len(escolhidos)} =====", f"Título: {p['titulo']}",
                   f"Página: https://studio.youtube.com/video/{p['codigo']}/edit"]  # fmt: skip
        if TELA_FINAL in p["faltam"]:
            alvo = f"a playlist {p['playlist']}" if p["playlist"] else "“Melhor para o espectador”"
            partes.append(f"- Tela final: nos últimos 20 segundos, ponha um vídeo ou playlist ({alvo}) e o botão Inscrever-se, sem "
                          "cobrir rosto nem texto. Salve.")  # fmt: skip
        if COMPARAR in p["faltam"]:
            partes.append("- Testar e comparar (na Miniatura): crie um teste com estas imagens e inicie:")
            partes += [f"    {t}" for t in p["thumbs"]]
        partes.append("")
    return "\n".join([*partes, "No fim, me diga em português o que deu certo em cada vídeo e o que não deu."])


def mandar(marcados: dict, copiar=None, so_arquivo: bool = False) -> dict:
    """marcados = {codigo: [passos]}. Da ValueError sem nada marcado e RuntimeError se nao achar o Claude."""
    from publicacao import claude_pc
    from publicacao.pacote import pasta_pacotes

    escolhidos = [{**p, "faltam": [x for x in p["faltam"] if x in marcados.get(p["codigo"], [])]} for p in pendencias()]
    escolhidos = [p for p in escolhidos if p["faltam"]]
    if not escolhidos:
        raise ValueError("Marque pelo menos um passo.")
    destino = pasta_pacotes()
    destino.mkdir(parents=True, exist_ok=True)
    pedido, texto = destino / f"pedido_acabamento_{datetime.now():%Y-%m-%d_%H-%M-%S}.txt", texto_pedido(escolhidos)
    pedido.write_text(texto, encoding="utf-8")
    return {"pedido": pedido, "quantos": len(escolhidos), "texto": texto,
            "aviso": claude_pc.abrir_pedido(pedido, texto, copiar, so_arquivo)}  # fmt: skip
