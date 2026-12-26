# EMBALAGEM de um video longo (1.24.0): 5 opcoes de titulo, o resumo da descricao revisado e 3 thumbs, para o dono escolher
# na revisao antes de publicar. Vale para o episodio, os melhores momentos da serie e a retrospectiva; a live que ainda vai
# acontecer usa as mesmas pecas (publicacao/pacote_live.py).
#
# O Claude escreve; o codigo confere: cada titulo traz a PROVA (palavras ditas no video ou o titulo de um momento dele), que
# tem que existir; titulo que so grita, repetido ou com palavrao forte nao entra; o portugues passa pelo revisor.
# Nada e trocado sozinho. Fica em <projeto>\embalagem\<id do video>\: embalagem.json e as imagens.
#
# Uso: python -m publicacao.embalagem "<projeto>" <pedido.json>   (o pedido e gravado pela tela: ver pedir_na_tela)
import json
import sys
import threading
from bisect import bisect_right
from pathlib import Path

from nucleo import claude_local
from nucleo.comum import carregar_config, com_ingles, gravar_json, ler_json, nome_seguro, rodar, tempo_txt
from publicacao import jeito_do_canal, revisor

PASTA, ARQUIVO = "embalagem", "embalagem.json"
TITULOS, THUMBS = 5, 3
MOMENTOS = 24  # quantos momentos vao no pedido
LETRAS = 90_000  # fala que vai no pedido: do video longo inteiro vao falas espalhadas e as dos momentos


# ------------------------------------------------------------------ o que acontece neste video
def _no_video(mapa: list, t: float) -> float | None:
    """O segundo do video pronto em que passa o segundo t da live, ou None (foi cortado)."""
    k = bisect_right([m[2] for m in mapa], t) - 1
    if k < 0:
        return None
    inicio, dura, na_live, vel = mapa[k]
    dentro = (t - na_live) / (vel or 1)
    return inicio + dentro if dentro <= dura else None


def _do_episodio(pasta: Path, ep: dict) -> tuple:
    """(momentos, falas) de um episodio: so o que ficou no video."""
    from autoedit import banco_momentos, base, eventos
    from nucleo.miniatura import video_do_projeto
    from videos_longos.pedido_edicao import amostra_da_transcricao

    projeto, mapa = ler_json(pasta / "projeto.json", {}) or {}, [m for m in ep.get("mapa") or [] if len(m) == 4]
    video, duracao = video_do_projeto(pasta), float(projeto.get("duracao") or 0)
    camera, _ = base.areas_do_projeto(pasta)
    ouvido = eventos.guardados(pasta)
    momentos = []
    for m in sorted(banco_momentos.momentos_do_projeto(pasta, duracao), key=lambda m: -(m.get("nota") or 0)):
        reacoes = eventos.na_janela(ouvido, m["inicio"], m["fim"], eventos.REACOES)
        pico = m.get("pico") or (
            max(reacoes, key=lambda e: e["forca"])["inicio"] if reacoes else (m["inicio"] + m["fim"]) / 2
        )
        onde = _no_video(mapa, pico) if mapa else pico
        if onde is None or not video or any(abs(x["t"] - pico) < 15 for x in momentos):
            continue
        momentos.append({"video": str(video), "t": round(pico, 2), "no_video": round(onde, 1), "camera": camera,
                         "ideia": str(m.get("titulo") or ""), "sons": sorted({e["tipo"] for e in reacoes}),
                         "nota": m.get("nota") or 0})  # fmt: skip
    if not momentos and video:  # episodio feito so com os cortes: os sons mais fortes que ficaram
        for e in sorted((ouvido or {}).get("eventos") or [], key=lambda e: -e["forca"]):
            onde = _no_video(mapa, e["inicio"]) if mapa else e["inicio"]
            if (
                e["tipo"] in eventos.REACOES
                and onde is not None
                and all(abs(x["t"] - e["inicio"]) >= 60 for x in momentos)
            ):
                momentos.append({"video": str(video), "t": e["inicio"], "no_video": round(onde, 1), "camera": camera, "ideia": "",
                                 "sons": [e["tipo"]], "nota": 0})  # fmt: skip
            if len(momentos) >= MOMENTOS:
                break
    if not momentos and video and duracao:
        for k in range(1, 7):
            t = duracao * k / 7
            onde = _no_video(mapa, t) if mapa else t
            if onde is not None:
                momentos.append({"video": str(video), "t": t, "no_video": round(onde, 1), "camera": camera, "ideia": "", "sons": [],
                                 "nota": 0})  # fmt: skip
    de, ate = (mapa[0][2], mapa[-1][2] + mapa[-1][1] * mapa[-1][3]) if mapa else (None, None)
    return momentos, amostra_da_transcricao(eventos.transcricao_com_marcas(pasta, de, ate), LETRAS)


def _da_serie(pasta: Path, ident: str) -> tuple:
    """(momentos, falas) dos melhores momentos ou da retrospectiva: o que esta no roteiro deste video."""
    from autoedit import base, eventos
    from videos_longos import kit_serie, serie_melhores

    roteiro = ler_json(pasta / "roteiro.json", {}) or {}
    por_id = {m["id"]: m for m in roteiro.get("candidatos") or [] if isinstance(m, dict) and m.get("id")}
    ordem = [i for i in roteiro.get("ordem") or [] if i in por_id]
    if ident == "top10":
        ordem = kit_serie.lista_do_top(roteiro)
    fontes = {f.get("ep"): f for f in serie_melhores.fontes(pasta)}
    momentos, falas = [], []
    for i in ordem:
        m = por_id[i]
        f = fontes.get(m.get("ep"))
        if not f or not Path(f["video"]).is_file():
            continue
        camera, _ = base.areas_do_projeto(f["pasta"])
        t = float(m.get("pico") or m["inicio"])
        momentos.append({"video": str(f["video"]), "t": t, "no_video": None, "camera": camera, "ideia": str(m.get("titulo") or ""),
                         "sons": sorted({e["tipo"] for e in eventos.na_janela(eventos.guardados(f["pasta"]), m["inicio"], m["fim"],
                                                                             eventos.REACOES)}),
                         "nota": m.get("nota") or 0,
                         "fala": eventos.transcricao_com_marcas(f["pasta"], m["inicio"], m["fim"])})  # fmt: skip
    momentos.sort(key=lambda m: -m["nota"])
    for m in momentos:
        falas.append(f"({m['ideia']})\n{m.pop('fala').strip()}")
    return momentos, "\n".join(falas)[:LETRAS]


def material(item: dict) -> dict:
    """Tudo o que o pedido precisa saber deste rascunho da revisao."""
    from nucleo.comum import PASTA_SHORTS
    from publicacao import ordem_shorts

    pasta, ident = PASTA_SHORTS / item["projeto"], str((item.get("episodio") or {}).get("id") or "ep")
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    ep = ler_json(Path(item["video"]).with_name("episodio.json"), {}) or {}
    if projeto.get("tipo") == "melhores_serie":
        momentos, falas = _da_serie(pasta, ident)
    else:
        momentos, falas = _do_episodio(pasta, ep)
    for k, m in enumerate(momentos[:MOMENTOS], 1):
        m["id"] = f"M{k:02d}"
    serie = item.get("serie") or {}
    jogo = ordem_shorts.Jogos().nome(pasta.name) or str(serie.get("nome") or "")
    return {"nome": pasta.name, "jogo": jogo, "serie": str(serie.get("nome") or ""), "numero": serie.get("episodio"),
            "titulo": item.get("titulo") or "", "resumo": str((item.get("partes") or {}).get("resumo") or ""),
            "capitulos": [str(c.get("titulo") or "") for c in ep.get("capitulos") or []], "momentos": momentos[:MOMENTOS],
            "falas": falas, "outros": revisor.titulos_do_canal({item.get("id")})[:60],
            "maiusculas": jeito_do_canal.em_maiusculas(),
            "melhores": projeto.get("tipo") == "melhores_serie" and projeto.get("modo") != "retrospectiva" and ident != "top10"}  # fmt: skip


# ------------------------------------------------------------------ o pedido
def _linha_do_momento(m: dict) -> str:
    onde = f" · {tempo_txt(m['no_video'])} do vídeo" if m.get("no_video") is not None else ""
    return f"{m['id']}{onde}: {m['ideia'] or 'sem título'}" + (f" [{', '.join(m['sons'])}]" if m.get("sons") else "")


def texto_pedido(mat: dict) -> str:
    ingles, numero = com_ingles(), f" (episódio {mat['numero']} da série {mat['serie']})" if mat.get("serie") else ""
    jogo = f'O jogo é "{mat["jogo"]}". ' if mat["jogo"] else ""
    return (
        f'Você vai escrever o título, o resumo e o texto da thumb de um vídeo longo do canal FamosoZora: "{mat["nome"]}"{numero}. '
        f"{jogo}Quem escreve é o dono do canal, que é quem joga (\"eu\"). Quem vai ler nunca viu o canal.\n\n"
        f"TÍTULOS ({TITULOS} opções, bem diferentes entre si)\n"
        "- Cada um conta um FATO do vídeo e a CONSEQUÊNCIA dele, com as palavras de quem conta para um amigo"
        + (f", e fala o jogo ({mat['jogo']}) quando couber" if mat["jogo"] else "") + ". Ex.: \"Cavei reto pra baixo e perdi 3 horas de "
        "ferro\".\n"
        "- Só o que acontece mesmo neste vídeo. Não prometa o que não aparece e não conte o final de graça.\n"
        '- Nada de grito vazio ("VOCÊ NÃO VAI ACREDITAR", "INSANO", "olha no que deu"), sem palavrão forte.\n'
        "- Até 70 letras de preferência (o máximo é 100). Sem o número do episódio: o Studio põe.\n"
        "- Não repita os títulos que já existem (a lista está abaixo).\n"
        '- "prova": de 4 a 15 palavras copiadas IGUAIS da FALA (ou o texto de um MOMENTO) que mostram que o fato acontece.\n'
        + (jeito_do_canal.titulos_dos_melhores() if mat.get("melhores") else jeito_do_canal.dos_titulos())
        + "\n"
        "RESUMO (o começo da descrição)\n"
        + "- 1 a 3 frases curtas: do que é o vídeo, o que eu tento fazer e o que dá de errado ou de engraçado. A primeira frase é a que aparece na "
        "busca: põe o jogo e o assunto nela.\n"
        "- Português certo, sem capítulos, sem links e sem hashtag (o Studio põe). Nunca fale mal do vídeo nem peça desculpa por ele.\n"
        + jeito_do_canal.das_descricoes()
        + "\n"
        f"THUMBS ({THUMBS} ideias, de momentos diferentes)\n"
        '- "momento": o código (M01...) do momento com a reação mais forte ou a cena mais fácil de entender numa imagem pequena.\n'
        '- "texto": de 1 a 4 palavras que completam o título sem repetir ele. Sem palavrão forte.\n\n'
        "Responda SÓ com um JSON:\n"
        '{"titulos": [{"titulo": "...", "prova": "...", "por_que": "uma frase"}], "resumo": "...", '
        + ('"titulos_en": ["na mesma ordem"], "resumo_en": "...", ' if ingles else "")
        + '"thumbs": [{"momento": "M01", "texto": "..."}]}\n\n'
        + (f"=== RESUMO DE HOJE (pode aproveitar e corrigir) ===\n{mat['resumo']}\n\n" if mat["resumo"] else "")
        + ("=== CAPÍTULOS ===\n" + "\n".join(mat["capitulos"]) + "\n\n" if mat["capitulos"] else "")
        + "=== MOMENTOS (os melhores primeiro) ===\n" + ("\n".join(map(_linha_do_momento, mat["momentos"])) or "(nenhum marcado)")
        + "\n\n=== TÍTULOS QUE JÁ EXISTEM NO CANAL ===\n" + ("\n".join(mat["outros"][:40]) or "(nenhum)")
        + "\n\n=== FALA DO VÍDEO ===\n" + (mat["falas"] or "(sem fala)")
    )  # fmt: skip


# ------------------------------------------------------------------ conferir
def _procurar(mat: dict) -> str:
    """Tudo o que serve de prova, sem acento nem marca, numa linha so."""
    import re

    limpo = re.sub(r"\[[^\]]*\]", " ", mat["falas"])
    return (
        " "
        + revisor.simples(
            limpo + " " + " ".join(m["ideia"] for m in mat["momentos"]) + " " + " ".join(mat["capitulos"])
        )
        + " "
    )


def erro_do_titulo(t, mat: dict, texto: str, prontos: list) -> str:
    """Por que este titulo nao serve, ou ""."""
    titulo = " ".join(str((t if isinstance(t, dict) else {}).get("titulo") or "").split())
    if not titulo or len(titulo) > 100 or any(c in titulo for c in "<>"):
        return f"“{titulo[:60]}”: o título precisa ter de 1 a 100 letras, sem < nem >"
    prova = revisor.simples(t.get("prova") or "")
    if len(prova.split()) < 3 or f" {prova} " not in texto:
        return (
            f"“{titulo}”: a prova “{t.get('prova')}” não está na fala nem nos momentos; copie igual ou troque o título"
        )
    ruins = [a["texto"] for a in revisor.do_titulo(titulo, [*mat["outros"], *prontos], mat["jogo"], mat["serie"],
                                                  maiusculas=mat.get("maiusculas", False))]  # fmt: skip
    return f"“{titulo}”: {ruins[0]}" if ruins else ""


def erros_das_thumbs(thumbs, mat: dict) -> list:
    ids, out = {m["id"] for m in mat["momentos"]}, []
    for t in thumbs if isinstance(thumbs, list) else []:
        t = t if isinstance(t, dict) else {}
        if t.get("momento") not in ids:
            out.append(f"thumb: o momento “{t.get('momento')}” não existe na lista")
        out += [f"thumb “{t.get('texto')}”: {a['texto']}" for a in revisor.da_thumb(t.get("texto"))]
    return out


def validar(mat: dict):
    from shorts.conversa import exigente_uma_vez

    texto = _procurar(mat)

    def essencial(dados) -> list:
        if not isinstance(dados, dict) or not isinstance(dados.get("titulos"), list) or not dados["titulos"]:
            return ['falta a lista "titulos"']
        return [] if str(dados.get("resumo") or "").strip() else ['falta o "resumo"']

    def detalhes(dados) -> list:
        erros, prontos = [], []
        for t in dados["titulos"]:
            erro = erro_do_titulo(t, mat, texto, prontos)
            if erro:
                erros.append(erro)
            else:
                prontos.append(t["titulo"])
        if len(dados["titulos"]) < TITULOS:
            erros.append(f"são {TITULOS} títulos, vieram {len(dados['titulos'])}")
        linha = revisor.fala_mal(dados["resumo"])
        if linha:
            erros.append(f"o resumo fala mal do próprio vídeo (“{linha[:80]}”)")
        return erros + erros_das_thumbs(dados.get("thumbs"), mat)

    return exigente_uma_vez(essencial, detalhes)


def thumbs_que_servem(pedidas, mat: dict) -> list:
    """As ideias de thumb de momentos que existem, sem repetir; texto que nao serve fica de fora (sai so a imagem)."""
    ids, thumbs = {m["id"] for m in mat["momentos"]}, []
    for t in pedidas if isinstance(pedidas, list) else []:
        if isinstance(t, dict) and t.get("momento") in ids and t["momento"] not in {x["momento"] for x in thumbs}:
            certo = not revisor.da_thumb(t.get("texto"))
            thumbs.append(
                {"momento": t["momento"], "texto": " ".join(str(t.get("texto") or "").split()) if certo else ""}
            )
    return thumbs[:THUMBS]


def limpar(dados: dict, mat: dict) -> dict:
    """So o que passou na conferencia: {"titulos": [{"titulo", "prova", "por_que", "titulo_en"}], "resumo", "resumo_en",
    "thumbs": [{"momento", "texto"}]}."""
    texto, titulos = _procurar(mat), []
    ingles = dados.get("titulos_en") if isinstance(dados.get("titulos_en"), list) else []
    for k, t in enumerate(dados["titulos"]):
        if not erro_do_titulo(t, mat, texto, [x["titulo"] for x in titulos]):
            titulos.append({"titulo": revisor.corrigir(" ".join(t["titulo"].split())), "prova": str(t.get("prova") or ""),
                            "por_que": str(t.get("por_que") or ""), "titulo_en": str(ingles[k]) if k < len(ingles) else ""})  # fmt: skip
    resumo = "\n".join(x for x in revisor.corrigir(dados["resumo"]).replace("<", "").replace(">", "").splitlines()
                       if not revisor.fala_mal(x)).strip()  # fmt: skip
    return {
        "titulos": titulos[:TITULOS],
        "resumo": resumo,
        "resumo_en": str(dados.get("resumo_en") or ""),
        "thumbs": thumbs_que_servem(dados.get("thumbs"), mat),
    }


# ------------------------------------------------------------------ as thumbs
def fazer_thumbs(pasta: Path, nome: str, mat: dict, pedidas: list, avisar=print) -> list:
    """Ate 3 imagens: os momentos que o Claude escolheu e, faltando, os de maior reacao (so com o "#4")."""
    from publicacao import thumbs
    from videos_longos import transicoes
    from videos_longos.perfil_serie import carregar

    perfil = {}
    if mat.get("serie") or mat.get("jogo"):
        try:
            perfil = carregar(mat.get("serie") or mat["jogo"])
        except (OSError, ValueError):
            pass
    ident, por_id = transicoes.identidade(perfil), {m["id"]: m for m in mat["momentos"]}
    ja = {t["momento"] for t in pedidas}
    lista = [*pedidas, *({"momento": i, "texto": ""} for i in por_id if i not in ja)]
    etiqueta, out = f"#{mat['numero']}" if mat.get("numero") else "", []
    for velha in pasta.glob("thumb *.png"):
        velha.unlink(missing_ok=True)
    for t in lista:
        if len(out) >= THUMBS:
            break
        m = por_id[t["momento"]]
        avisar(f"[{len(out) + 2}/{THUMBS + 1}] Montando a thumb {len(out) + 1} de {THUMBS}")
        arq = pasta / f"thumb {len(out) + 1} - {nome_seguro(nome, 60)}.png"
        instante = thumbs.melhor_instante(Path(m["video"]), m["t"], m.get("camera"))
        if thumbs.montar({**m, "t": instante}, t["texto"], arq, ident, etiqueta):
            out.append({"arquivo": str(arq), "momento": m["id"], "ideia": m["ideia"], "texto": t["texto"], "no_video": m.get("no_video"),
                        "parecida": thumbs.parecida(arq, mat["titulo"]), "sem_camera": not m.get("camera")})  # fmt: skip
    return out


# ------------------------------------------------------------------ guardar e ler
def pasta_de(projeto: str, ident: str) -> Path:
    from nucleo.comum import PASTA_SHORTS

    return PASTA_SHORTS / projeto / PASTA / (nome_seguro(ident, 40) or "ep")


def guardada(projeto: str, ident: str) -> dict:
    """As sugestoes ja feitas deste video ({} = nenhuma). Imagem que sumiu nao aparece."""
    d = ler_json(pasta_de(projeto, ident) / ARQUIVO, {}) or {}
    if not isinstance(d, dict) or not isinstance(d.get("titulos"), list):
        return {}
    return {**d, "thumbs": [t for t in d.get("thumbs") or [] if Path(str(t.get("arquivo"))).is_file()]}


def fazer(item: dict, pedir=None, avisar=print) -> dict:
    """Faz as sugestoes de um rascunho e grava. Sem o Claude: so as thumbs, sem texto, e o aviso."""
    ident = str((item.get("episodio") or {}).get("id") or "ep")
    pasta, cfg = pasta_de(item["projeto"], ident), carregar_config()
    pasta.mkdir(parents=True, exist_ok=True)
    avisar(f"[1/{THUMBS + 1}] Lendo o que acontece no vídeo e pedindo os títulos ao Claude")
    mat = material(item)
    pedir = pedir or claude_local.pedir_json
    try:
        r = pedir(texto_pedido(mat), validar(mat), threading.Event(), avisar, str(cfg.get("modelo_claude") or ""))
        feito, aviso = limpar(r, mat), ""
        if len(feito["titulos"]) < TITULOS:
            aviso = f"Só {len(feito['titulos'])} de {TITULOS} títulos passaram na conferência (os outros não tinham prova no vídeo, se "\
                    "repetiam ou só gritavam)."  # fmt: skip
    except claude_local.ErroClaude as e:
        feito, aviso = {"titulos": [], "resumo": "", "resumo_en": "", "thumbs": []}, f"Sem os títulos: {e}"
    feito["thumbs"] = fazer_thumbs(pasta, mat["nome"], mat, feito["thumbs"], avisar)
    if not feito["thumbs"]:
        aviso = f"{aviso} Não consegui tirar quadros: o vídeo original não está mais no PC.".strip()
    elif any(t["sem_camera"] for t in feito["thumbs"]):
        aviso = f"{aviso} Para a câmera sair grande na thumb, marque onde ela fica em Configurações.".strip()
    gravar_json(pasta / ARQUIVO, {"versao": 1, "aviso": aviso, **feito})
    return {"aviso": aviso, **feito}


def trocar_resumo(descricao: str, antigo: str, novo: str) -> str:
    """A descricao com o resumo novo no lugar do antigo; se o dono ja mexeu no antigo, o novo entra em cima."""
    descricao, antigo, novo = str(descricao or ""), str(antigo or "").strip(), str(novo or "").strip()
    if antigo and antigo in descricao:
        return descricao.replace(antigo, novo, 1)
    return f"{novo}\n\n{descricao}".strip()


def main():
    if len(sys.argv) < 3:
        sys.exit('uso: python -m publicacao.embalagem "<projeto>" <pedido.json>')
    arq = Path(sys.argv[2])
    item = json.loads(arq.read_text(encoding="utf-8"))
    arq.unlink(missing_ok=True)
    r = fazer(item)
    print(
        f"Pronto: {len(r['titulos'])} títulos e {len(r['thumbs'])} thumbs." + (f" {r['aviso']}" if r["aviso"] else "")
    )


if __name__ == "__main__":
    rodar(main)
