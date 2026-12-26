# PACOTE DA LIVE (1.24.0): titulo com o jogo e o desafio, descricao e thumb para a live que ainda vai acontecer. O dono diz o
# que vai fazer; o Claude escreve 5 titulos e a descricao; as thumbs usam os momentos do mesmo jogo guardados no banco.
# Como ninguem sabe o que vai acontecer na live, o titulo so pode falar do que o dono escreveu: numero que ele nao digitou
# e titulo sem o nome do jogo nao entram. A live e criada por ele no YouTube: daqui ele copia.
#
# <pasta de trabalho>\configuracoes\pacote_live\: pacote.json e as imagens (o pacote novo troca o velho).
# Uso: python -m publicacao.pacote_live <pedido.json>
import json
import re
import sys
import threading
from pathlib import Path

from nucleo import claude_local
from nucleo.comum import carregar_config, gravar_json, ler_descricao_padrao, ler_json, nome_seguro, rodar
from publicacao import embalagem, fila, jeito_do_canal, revisor

PASTA, ARQUIVO = "pacote_live", "pacote.json"
MOMENTOS = 12


def pasta() -> Path:
    return fila.arquivo().with_name(PASTA)


def guardado() -> dict:
    d = ler_json(pasta() / ARQUIVO, {}) or {}
    if not isinstance(d, dict) or not isinstance(d.get("titulos"), list):
        return {}
    return {**d, "thumbs": [t for t in d.get("thumbs") or [] if Path(str(t.get("arquivo"))).is_file()]}


def _momentos(jogo: str) -> list:
    """Os melhores momentos deste jogo que ainda tem o video no PC, no maximo 3 por live (para as thumbs nao sairem iguais)."""
    from autoedit import banco_momentos, base

    out, por_live, cameras = [], {}, {}
    for m in banco_momentos.consultar(jogo=jogo, so_com_video=True, limite=200):
        nome = m["projeto"]
        if por_live.get(nome, 0) >= 3 or m["fonte"] == "sinais":
            continue
        por_live[nome] = por_live.get(nome, 0) + 1
        if nome not in cameras:
            cameras[nome] = base.areas_do_projeto(m["pasta"])[0]
        out.append({"id": f"M{len(out) + 1:02d}", "video": str(m["video"]), "t": float(m["pico"] or (m["inicio"] + m["fim"]) / 2),
                    "no_video": None, "camera": cameras[nome], "ideia": str(m["titulo"] or ""), "sons": [], "nota": m["nota"] or 0,
                    "live": nome})  # fmt: skip
        if len(out) >= MOMENTOS:
            break
    return out


def material(pedido: dict) -> dict:
    jogo = " ".join(str(pedido.get("jogo") or "").split())
    return {"nome": f"Live de {jogo}", "jogo": jogo, "desafio": str(pedido.get("desafio") or "").strip(), "titulo": "",
            "com": " ".join(str(pedido.get("com") or "").split()), "momentos": _momentos(jogo), "outros": revisor.titulos_do_canal()[:60],
            "maiusculas": jeito_do_canal.em_maiusculas()}  # fmt: skip


def texto_pedido(mat: dict) -> str:
    com = f"Com quem: {mat['com']}\n" if mat["com"] else ""
    momentos = "\n".join(f"{m['id']}: {m['ideia'] or 'sem título'} (live {m['live']})" for m in mat["momentos"])
    thumbs = (
        "THUMBS (3 ideias, de momentos diferentes da lista)\n"
        '- "momento": o código de uma cena antiga do mesmo jogo que combina com a live de hoje.\n'
        '- "texto": de 1 a 4 palavras sobre o desafio DE HOJE. Sem palavrão forte.\n\n'
    )
    return (
        "Você vai escrever o título e a descrição de uma LIVE que ainda vai acontecer no canal FamosoZora. Quem escreve é o dono do "
        "canal, que é quem joga (\"eu\"). Quem vai ler nunca viu o canal.\n\n"
        f"Jogo: {mat['jogo']}\nO que vai acontecer: {mat['desafio']}\n{com}\n"
        "TÍTULOS (5 opções, bem diferentes entre si)\n"
        f"- Todos falam o jogo ({mat['jogo']}) e o desafio de hoje, com palavras simples.\n"
        "- Use SÓ o que está escrito acima. A live ainda não aconteceu: não invente número, resultado, prêmio nem convidado.\n"
        '- Nada de "LIVE DE HOJE", grito vazio ou palavrão forte. Até 70 letras de preferência (máximo 100).\n'
        "- Não repita os títulos que já existem.\n"
        + jeito_do_canal.dos_titulos()
        + "\n"
        "DESCRIÇÃO\n- 2 a 3 frases: o jogo, o que eu vou tentar hoje e o que pode dar errado. A primeira frase tem o jogo e o desafio.\n"
        "- Português certo, sem links e sem hashtag (o Studio põe). Nunca fale mal da live.\n\n"
        + (thumbs if mat["momentos"] else "")
        + 'Responda SÓ com um JSON:\n{"titulos": [{"titulo": "...", "por_que": "uma frase"}], "resumo": "..."'
        + (', "thumbs": [{"momento": "M01", "texto": "..."}]' if mat["momentos"] else "") + "}\n\n"
        + (f"=== CENAS ANTIGAS DESTE JOGO ===\n{momentos}\n\n" if mat["momentos"] else "")
        + "=== TÍTULOS QUE JÁ EXISTEM NO CANAL ===\n" + ("\n".join(mat["outros"][:40]) or "(nenhum)")
    )  # fmt: skip


def _numeros_novos(texto: str, mat: dict) -> set:
    dele = f"{mat['jogo']} {mat['desafio']} {mat['com']}"
    return set(re.findall(r"\d+", texto)) - set(re.findall(r"\d+", dele))


def erro_do_titulo(t, mat: dict, prontos: list) -> str:
    titulo = " ".join(str((t if isinstance(t, dict) else {}).get("titulo") or "").split())
    if not titulo or len(titulo) > 100 or any(c in titulo for c in "<>"):
        return f"“{titulo[:60]}”: o título precisa ter de 1 a 100 letras, sem < nem >"
    novos = _numeros_novos(titulo, mat)
    if novos:
        return f"“{titulo}”: o número {sorted(novos)[0]} não está no que o dono escreveu"
    ruins = [a["texto"] for a in revisor.do_titulo(titulo, [*mat["outros"], *prontos], mat["jogo"], live=True,
                                                  maiusculas=mat.get("maiusculas", False))]  # fmt: skip
    return f"“{titulo}”: {ruins[0]}" if ruins else ""


def validar(mat: dict):
    from shorts.conversa import exigente_uma_vez

    def essencial(d) -> list:
        if not isinstance(d, dict) or not isinstance(d.get("titulos"), list) or not d["titulos"]:
            return ['falta a lista "titulos"']
        return [] if str(d.get("resumo") or "").strip() else ['falta o "resumo"']

    def detalhes(d) -> list:
        erros, prontos = [], []
        for t in d["titulos"]:
            erro = erro_do_titulo(t, mat, prontos)
            erros += [erro] if erro else []
            prontos += [] if erro else [t["titulo"]]
        if revisor.fala_mal(d["resumo"]) or _numeros_novos(str(d["resumo"]), mat):
            erros.append("o resumo fala mal da live ou traz um número que o dono não escreveu")
        return erros + embalagem.erros_das_thumbs(d.get("thumbs"), mat)

    return exigente_uma_vez(essencial, detalhes)


def fazer(pedido: dict, pedir=None, avisar=print) -> dict:
    avisar("[1/4] Pedindo os títulos ao Claude")
    destino, mat, aviso = pasta(), material(pedido), ""
    destino.mkdir(parents=True, exist_ok=True)
    pedir = pedir or claude_local.pedir_json
    try:
        r = pedir(
            texto_pedido(mat),
            validar(mat),
            threading.Event(),
            avisar,
            str(carregar_config().get("modelo_claude") or ""),
        )
        titulos = []
        for t in r["titulos"]:
            if not erro_do_titulo(t, mat, [x["titulo"] for x in titulos]):
                titulos.append(
                    {"titulo": revisor.corrigir(" ".join(t["titulo"].split())), "por_que": str(t.get("por_que") or "")}
                )
        resumo, thumbs = revisor.corrigir(r["resumo"]).strip(), embalagem.thumbs_que_servem(r.get("thumbs"), mat)
        if revisor.fala_mal(resumo) or _numeros_novos(resumo, mat):
            resumo = f"{mat['jogo']}: {mat['desafio']}"
        if len(titulos) < embalagem.TITULOS:
            aviso = f"Só {len(titulos)} de {embalagem.TITULOS} títulos passaram na conferência."
    except claude_local.ErroClaude as e:
        titulos, resumo, thumbs = [], f"{mat['jogo']}: {mat['desafio']}", []
        aviso = f"Sem os títulos: {e}"
    descricao = "\n\n".join(p for p in (resumo, ler_descricao_padrao()) if p)
    imagens = embalagem.fazer_thumbs(destino, nome_seguro(mat["nome"], 60), mat, thumbs, avisar)
    if not imagens:
        aviso = f"{aviso} Sem thumbs: não há momento guardado deste jogo com o vídeo ainda no PC.".strip()
    feito = {"versao": 1, "jogo": mat["jogo"], "desafio": mat["desafio"], "com": mat["com"], "titulos": titulos[: embalagem.TITULOS],
             "descricao": descricao, "thumbs": imagens, "aviso": aviso}  # fmt: skip
    gravar_json(destino / ARQUIVO, feito)
    return feito


# ------------------------------------------------------------------ depois da live
def depois_da_live(infos: list) -> list:
    """O que falta fazer com cada live ja transcrita (infos = nucleo/projetos.info_projeto): [{"projeto", "falta": [frases],
    "tela"}]. So quem ainda tem alguma coisa a fazer."""
    out = []
    frases = {"cortes": "escolher os Shorts", "gerar": "gerar os Shorts", "revisar": "publicar os Shorts"}
    longas = {"editar": "fazer o episódio", "revisar": "gerar o episódio", "publicar": "publicar o episódio"}
    for i in infos:
        if not i["transcrito"] or i["tipo"] or i["fonte_baixada"]:
            continue
        curto, longo = frases.get(i["proximo"]), longas.get(i["proximo_longo"])
        if curto or longo:
            out.append(
                {
                    "projeto": i["nome"],
                    "falta": [f for f in (longo, curto) if f],
                    "tela": "longos" if longo else "shorts",
                }
            )
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit("uso: python -m publicacao.pacote_live <pedido.json>")
    arq = Path(sys.argv[1])
    pedido = json.loads(arq.read_text(encoding="utf-8"))
    arq.unlink(missing_ok=True)
    r = fazer(pedido)
    print(f"Pronto: {len(r['titulos'])} títulos e {len(r['thumbs'])} thumbs. {r['aviso']}".strip())


if __name__ == "__main__":
    rodar(main)
