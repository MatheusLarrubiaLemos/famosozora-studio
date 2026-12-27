# MELHORES MOMENTOS DE SERIE (1.20.0): o projeto de uma serie inteira, feito da pasta que a skill de playlist cria
# (<Area de Trabalho>\<Nome da playlist>\01 - titulo.mp4, 02 - ...). Diferente do "Juntar partes" + versao
# "Melhores momentos" (que tratava a playlist como UMA live e misturava intro, despedida e outro de todos os
# episodios), aqui cada episodio e uma FONTE separada, com o seu numero, titulo e o fim sem o outro do canal.
# Fase 1 (esta): o projeto (tipo "melhores_serie") e o preparo de cada episodio:
#   transcrever (se falta) -> achar o outro do canal no fim (videos_longos/outro.py) -> marcar as frases que o
#   Whisper inventou (autoedit/alucinacao.py). Cada episodio e um projeto leve proprio em shorts\<nome do arquivo>\:
#   se o mesmo episodio ja foi preparado (para outra serie ou outro video), aproveita (cache por episodio).
# Fase 2: as zonas proibidas de cada episodio (autoedit/zonas.py). Fase 3: o Claude marca os momentos de cada
# episodio (autoedit/momentos_v2.py), ate 2 ao mesmo tempo. Fase 4: o roteiro (videos_longos/roteiro_melhores.py,
# roteiro.json na pasta da serie). As proximas fases (render) usam o que fica aqui.
#   projeto.json da serie: {"tipo": "melhores_serie", "nome", "serie", "perfil", "pasta_playlist", "top10",
#                           "fontes": [{arquivo, ep, titulo_ep, duracao, projeto, fim_util}]}
#
# Uso: python -m videos_longos.serie_melhores <pasta da playlist> --serie "<nome>" [--perfil "<nome>"] [--sem-top10]
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from autoedit.base import assinatura, cache_valido, gravar_cache, pasta_analise
from nucleo.comum import EXTENSOES_VIDEO, PASTA_CANAL, PASTA_SHORTS, gravar_json, ler_json, nome_seguro, rodar

TIPO = "melhores_serie"
VERSAO_PREPARO = 1  # muda quando o preparo de um episodio mudar (refaz o analise\episodio_serie.json)
ARQ_PREPARO = "episodio_serie.json"  # em <projeto do episodio>\analise\: o fim sem o outro e as alucinacoes
PASTA_RESULTADOS = PASTA_CANAL / "automacao" / "resultados"  # o andamento para o Claude (ponte) ler


# ------------------------------------------------------------------ a pasta da playlist
def episodios_da_pasta(pasta: Path) -> list:
    """[{video, ep, titulo}] dos videos da pasta, em ordem de episodio. O "<Nome> (completa).mp4" (feito pelo
    Juntar partes) fica de fora. O numero e o titulo saem do nome do arquivo ("01 - titulo.mp4"); video sem numero ganha um
    que ninguem usa. Dois com o mesmo numero: quem chama confere com numeros_repetidos."""
    from videos_longos.juntar import episodio_do_nome, ordem_natural, titulos_limpos

    pasta = Path(pasta)
    if not pasta.is_dir():
        return []
    videos = sorted((f for f in pasta.iterdir() if f.is_file() and f.suffix.lower() in EXTENSOES_VIDEO
                     and "(completa)" not in f.stem.lower() and not f.name.startswith(("_", "."))),
                    key=ordem_natural)  # fmt: skip
    nomes = [episodio_do_nome(v.stem) for v in videos]
    titulos = titulos_limpos([t for _, t in nomes])
    usados, out = {n for n, _ in nomes if n}, []
    for k, (v, (n, _), t) in enumerate(zip(videos, nomes, titulos), 1):
        if not n:
            n = k if k not in usados else max(usados) + 1
            usados.add(n)
        out.append({"video": v, "ep": n, "titulo": t})
    return sorted(out, key=lambda e: e["ep"])


def numeros_repetidos(eps: list) -> str:
    """"" ou o aviso de que dois episodios tem o mesmo numero. Eles eram tratados como um so, e um sumia do video."""
    por_numero = {}
    for e in eps:
        por_numero.setdefault(e["ep"], []).append(Path(e["video"]).name)
    for ep, nomes in sorted(por_numero.items()):
        if len(nomes) > 1:
            lista = ", ".join(f"“{n}”" for n in nomes[:-1]) + f" e “{nomes[-1]}”"
            return (f"Mais de um vídeo com o número {ep}: {lista}. Cada episódio precisa do seu número no começo do nome "
                    "(01, 02, 03...). Renomeie e tente de novo.")  # fmt: skip
    return ""


def projeto_do_episodio(video: Path) -> Path:
    """A pasta do projeto leve do episodio (cache por episodio): shorts\\<nome do arquivo>\\. Se ja existe um
    projeto desse nome feito de OUTRO arquivo com o MESMO tamanho, e o mesmo episodio copiado em outra pasta:
    aproveita. Tamanho diferente = outro video: ganha " (2)", " (3)"... (nunca mistura)."""
    from videos_longos.preparar_fontes import outro_arquivo

    video = Path(video)
    base = nome_seguro(video.stem) or "episodio"
    k = 1
    while True:
        pasta = PASTA_SHORTS / (base if k == 1 else f"{base} ({k})")
        projeto = ler_json(pasta / "projeto.json", {}) or {}
        anterior = projeto.get("video")
        if not anterior:
            return pasta
        try:
            if Path(anterior).resolve() == video.resolve():
                return pasta
        except OSError:
            pass
        antigo = assinatura(Path(anterior))["tamanho"]
        if antigo == assinatura(video)["tamanho"] or (not antigo and not outro_arquivo(projeto, video)):
            return pasta  # o mesmo episodio (mesmo que o arquivo antigo tenha sumido): aproveita a transcricao e a analise
        k += 1


# ------------------------------------------------------------------ o projeto da serie
def pasta_da_serie(serie: str) -> Path:
    return PASTA_SHORTS / nome_seguro(f"{str(serie or '').strip() or 'Série'} - melhores momentos")


def e_serie(pasta: Path) -> bool:
    return (ler_json(Path(pasta) / "projeto.json", {}) or {}).get("tipo") == TIPO


def episodios_dos_projetos(serie: str) -> list:
    """Os episodios de uma serie que ja esta nos projetos do Studio (projeto.json "serie"), com o video no PC."""
    from videos_longos.compilacao import da_serie

    return [{"video": Path(str(f["video"])), "ep": int(f["ep"] or k), "titulo": f["nome"], "projeto": f["nome"]}
            for k, f in enumerate(da_serie(serie), 1) if f["video_existe"]]  # fmt: skip


def criar(pasta_playlist: Path | None, serie: str, perfil: str = "", top10: bool | None = None, so=None) -> Path:
    """Cria (ou atualiza) o projeto da serie com os episodios da pasta (None = os projetos do Studio com essa
    serie). so = os numeros dos episodios que entram (None = todos). Cria tambem o perfil da serie (copia do padrao do canal) se ele ainda nao existe. Devolve a pasta."""
    from nucleo.video import duracao_video
    from videos_longos import perfil_serie

    serie = str(serie or "").strip() or Path(pasta_playlist or "Série").name
    eps = episodios_da_pasta(pasta_playlist) if pasta_playlist else episodios_dos_projetos(serie)
    if not eps:
        raise RuntimeError(f"Não achei vídeos na pasta {pasta_playlist}." if pasta_playlist else
                           f"Nenhum projeto da série {serie} tem o vídeo no PC.")  # fmt: skip
    if so:
        eps = [e for e in eps if e["ep"] in so]
        if not eps:
            raise RuntimeError(f"Nenhum dos episódios escolhidos da série {serie} está no PC.")
    if repetidos := numeros_repetidos(eps):
        raise RuntimeError(repetidos)
    nome_perfil = str(perfil or "").strip() or serie
    dados_perfil = perfil_serie.criar(nome_perfil)  # perfil de outra serie = reaproveita; novo = copia do padrao
    pasta = pasta_da_serie(serie)
    atual = ler_json(pasta / "projeto.json", {}) or {}
    if atual and atual.get("tipo") != TIPO:
        raise RuntimeError(f"Já existe um projeto '{pasta.name}' que não é de melhores momentos de série.")
    antigas = {f.get("arquivo"): f for f in atual.get("fontes") or [] if isinstance(f, dict)}
    fontes = []
    for e in eps:
        arquivo = e["video"].name if pasta_playlist else str(e["video"])  # de projetos: o caminho inteiro
        velha = antigas.get(arquivo) or {}
        fontes.append({**velha, "arquivo": arquivo, "ep": e["ep"], "titulo_ep": e["titulo"],
                       "duracao": round(duracao_video(e["video"]) or float(velha.get("duracao") or 0), 3),
                       "projeto": e.get("projeto") or projeto_do_episodio(e["video"]).name})  # fmt: skip
    pasta.mkdir(parents=True, exist_ok=True)
    gravar_json(pasta / "projeto.json", {
        **atual, "tipo": TIPO, "nome": f"{serie} - melhores momentos", "serie": serie, "perfil": nome_perfil,
        "pasta_playlist": str(Path(pasta_playlist).resolve()) if pasta_playlist else "",
        "top10": bool(dados_perfil.get("top10", True)) if top10 is None else bool(top10), "fontes": fontes,
        "criado_em": atual.get("criado_em") or datetime.now().isoformat(timespec="seconds"),
        "atualizado_em": datetime.now().isoformat(timespec="seconds")})  # fmt: skip
    return pasta


def fontes(pasta: Path) -> list:
    """As fontes do projeto da serie, com o caminho do video ("video") e a pasta do projeto do episodio."""
    projeto = ler_json(Path(pasta) / "projeto.json", {}) or {}
    base = Path(str(projeto.get("pasta_playlist") or ""))
    return [{**f, "video": base / f["arquivo"], "pasta": PASTA_SHORTS / f["projeto"]}
            for f in projeto.get("fontes") or [] if isinstance(f, dict) and f.get("arquivo")]  # fmt: skip


# ------------------------------------------------------------------ preparar cada episodio
def anotar_episodio(fonte: dict, serie: str):
    """projeto.json do episodio: o video, "fonte_baixada" e a serie/numero (sem apagar o que ja tinha)."""
    pasta = Path(fonte["pasta"])
    pasta.mkdir(parents=True, exist_ok=True)
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    novo = not projeto
    projeto["video"] = str(Path(fonte["video"]).resolve())
    if novo or projeto.get("fonte_baixada"):
        projeto["fonte_baixada"] = True
    projeto["serie"] = {"nome": serie, "episodio": int(fonte["ep"])}
    if not projeto.get("duracao") and fonte.get("duracao"):
        projeto["duracao"] = fonte["duracao"]
    gravar_json(pasta / "projeto.json", projeto)


def preparar_episodio(fonte: dict, outro=None, info_outro=None) -> dict:
    """Transcreve (se falta), acha o outro no fim e marca as alucinacoes. Guarda em analise\\episodio_serie.json
    (cache: so refaz se o video, o outro ou esta versao mudarem). Devolve {fim_util, outro, alucinacoes, aviso}."""
    from autoedit import alucinacao
    from videos_longos import outro as outro_mod
    from videos_longos.preparar_fontes import transcrever_se_falta

    pasta, video = Path(fonte["pasta"]), Path(fonte["video"])
    if not video.exists():
        raise RuntimeError(f"não achei o vídeo: {video}")
    transcrever_se_falta(pasta, video)
    outro = outro if outro is not None else outro_mod.achar_outro()
    arq_trans = pasta / "transcricao.json"
    ajustes = {"outro": assinatura(outro) if outro else None,
               "transcricao": int(arq_trans.stat().st_mtime) if arq_trans.exists() else 0}  # fmt: skip
    arq = pasta_analise(pasta) / ARQ_PREPARO
    pronto = cache_valido(arq, video, VERSAO_PREPARO, ajustes)
    if pronto:
        print("Episódio já preparado antes: aproveitei.", flush=True)
        return pronto
    duracao = float(fonte.get("duracao") or 0)
    if not duracao:
        from nucleo.video import duracao_video

        duracao = duracao_video(video)
    achado = outro_mod.achar_no_fim(video, duracao, outro, info_outro)
    segs = (ler_json(arq_trans, {}) or {}).get("segmentos") or []
    alucinacoes = alucinacao.marcar(segs)
    dados = {"duracao": duracao, "fim_util": achado["fim_util"], "outro": achado, "alucinacoes": alucinacoes,
             "aviso": achado["aviso"]}  # fmt: skip
    gravar_cache(arq, video, VERSAO_PREPARO, dados, ajustes)
    return {"versao": VERSAO_PREPARO, **dados}


def _ouvir(fonte: dict) -> bool:
    """Risadas, gritos, sustos e silencios do episodio (autoedit/eventos.py): entram na transcricao que o Claude le para
    marcar os momentos. E um extra: False = nao deu para ouvir, e o episodio segue sem eles."""
    from autoedit import eventos
    from nucleo.comum import carregar_config

    if not carregar_config().get("detector_sons", True):
        return True
    print("Procurando risadas, gritos e sustos...", flush=True)
    return eventos.detectar(Path(fonte["video"]), Path(fonte["pasta"])) is not None


def _resultado(pasta: Path, dados: dict):
    """automacao\\resultados\\<projeto da serie>.json: o andamento e o resultado, para o Claude (ponte) ler."""
    try:
        PASTA_RESULTADOS.mkdir(parents=True, exist_ok=True)
        gravar_json(PASTA_RESULTADOS / f"{Path(pasta).name}.json",
                    {"atualizado_em": datetime.now().isoformat(timespec="seconds"), **dados})  # fmt: skip
    except OSError:
        pass


def config_da_marcacao(cfg: dict, perfil: dict, horas: float) -> dict:
    """O config com os minutos por hora que esta serie precisa: se o dono escreveu a duracao no perfil e ela pede mais
    que o normal, o Claude marca mais momentos por hora (senao nao haveria o que escolher)."""
    from autoedit import momentos_v2

    try:
        pedido = float(perfil.get("duracao_alvo_min") or 0) / horas if horas > 0 else 0.0
    except (TypeError, ValueError):
        pedido = 0.0
    return {**cfg, "mm_min_por_hora": max(pedido, momentos_v2.minutos_por_hora(cfg))}


def _marcar_momentos(prontos: list, perfil: dict, pedir=None) -> None:
    """Fase 3: o Claude marca os momentos de cada episodio, ate 2 episodios ao mesmo tempo. Completa cada item
    (momentos, fonte, zonas; aviso_momentos se algo deu errado). Um episodio com erro nao para os outros."""
    from autoedit import momentos_v2
    from autoedit import zonas as zn
    from nucleo import claude_local
    from nucleo.comum import carregar_config
    from nucleo.registro import registrar

    cfg = config_da_marcacao(carregar_config(), perfil, sum(r["fim_util"] for _f, r, _i in prontos) / 3600)

    def um(f, r, item):
        try:
            m = momentos_v2.marcar(f["pasta"], f["video"], r["duracao"], {"ep": f["ep"], "titulo": f["titulo_ep"]},
                                   perfil, pedir=pedir, cfg=cfg)  # fmt: skip
        except claude_local.Cancelado:
            raise
        except Exception as e:  # noqa: BLE001 - um episodio com erro fica sem momentos; os outros seguem
            if claude_local.esperar_o_claude(e):
                raise
            registrar(f"melhores momentos de série: momentos do episódio {f['ep']}", e)
            item["aviso_momentos"] = f"não consegui marcar os momentos ({e})"
            return
        z = zn.guardadas(f["pasta"])
        item.update({"momentos": len(m["momentos"]), "fonte_momentos": m["fonte"],
                     "nota_media": round(sum(x["nota"] for x in m["momentos"]) / len(m["momentos"]), 1)
                     if m["momentos"] else None,
                     "zonas": {t: round(sum(x["fim"] - x["inicio"] for x in z if x["tipo"] == t), 1)
                               for t in sorted({x["tipo"] for x in z})}})  # fmt: skip
        if m.get("aviso"):
            item["aviso_momentos"] = m["aviso"]
        print(f"   Episódio {f['ep']}: {len(m['momentos'])} momento(s) ({m['fonte']})", flush=True)

    juntos = max(1, min(2, claude_local.simultaneos(cfg)))
    with ThreadPoolExecutor(max_workers=juntos) as linhas:
        for futuro in [linhas.submit(um, *x) for x in prontos]:
            futuro.result()


def analisar(pasta: Path, pedir=None, pedir_roteiro=None) -> dict:
    """Prepara todos os episodios da serie e marca os momentos de cada um (um erro num episodio nao para os
    outros) e monta o roteiro (Fase 4). pedir / pedir_roteiro = o Claude de teste (pedir(pedido, validar)).
    Devolve o resultado."""
    from autoedit import banco_momentos
    from nucleo.registro import registrar
    from videos_longos import outro as outro_mod
    from videos_longos import perfil_serie, roteiro_melhores

    pasta = Path(pasta)
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    if projeto.get("modo") == "retrospectiva":  # as lives do ano: escuta tudo e transcreve so o que promete
        from videos_longos import retrospectiva

        return retrospectiva.analisar(pasta, pedir, pedir_roteiro)
    perfil = perfil_serie.carregar(str(projeto.get("perfil") or projeto.get("serie") or ""))
    if projeto.get("top10") is not None:
        perfil = {**perfil, "top10": bool(projeto["top10"])}
    serie = str(projeto.get("serie") or "")
    from videos_longos import aprendizado_serie

    perfil = {**perfil, "aprendizado": aprendizado_serie.para_o_pedido(str(perfil.get("jogo") or serie), pasta)}
    lista = fontes(pasta)
    outro = outro_mod.achar_outro()
    info = outro_mod.info_outro(outro) if outro else None
    n = len(lista) + 3
    base = {"serie": serie, "projeto": pasta.name, "perfil": projeto.get("perfil"), "fazer": "analisar",
            "duracao_calculada": None, "arquivos": []}  # fmt: skip
    episodios, avisos, prontos, surdos = [], [], [], 0
    for k, f in enumerate(lista, 1):
        print(f"[{k}/{n}] Episódio {f['ep']}: {f['titulo_ep']}", flush=True)
        _resultado(pasta, {**base, "etapa": f"preparando o episódio {f['ep']} de {len(lista)}",
                           "pct": round(100 * (k - 1) / n), "episodios": episodios, "avisos": avisos})  # fmt: skip
        try:
            anotar_episodio(f, serie)
            r = preparar_episodio(f, outro, info)
            f["fim_util"] = r["fim_util"]
            surdos += not _ouvir(f)
            item = {"ep": f["ep"], "titulo": f["titulo_ep"], "duracao": r["duracao"], "fim_util": r["fim_util"],
                    "outro_achado": r["outro"]["achou"], "alucinacoes": len(r["alucinacoes"]),
                    "aviso": r["aviso"]}  # fmt: skip
            prontos.append((f, r, item))
            if r["aviso"]:
                print(f"[AVISO] Episódio {f['ep']}: {r['aviso']}", flush=True)
                avisos.append(f"Episódio {f['ep']}: {r['aviso']}")
        except Exception as e:  # noqa: BLE001 - um episodio com erro fica de fora; os outros seguem
            registrar(f"melhores momentos de série: episódio {f['ep']}", e)
            print(f"[ERRO] Episódio {f['ep']}: {e}\n       Ele fica de fora; sigo com os outros.", flush=True)
            item = {"ep": f["ep"], "titulo": f["titulo_ep"], "erro": str(e)}
            avisos.append(f"Episódio {f['ep']} ficou de fora: {e}")
        episodios.append(item)
    if surdos:
        avisos.append(f"O detector de risadas e gritos não funcionou em {surdos} episódio(s): neles a escolha dos momentos "
                      "usou só a fala e o volume.")  # fmt: skip
    print(f"[{n - 2}/{n}] O Claude marcando os momentos de cada episódio", flush=True)
    _resultado(pasta, {**base, "etapa": "marcando os momentos de cada episódio", "pct": round(100 * (n - 3) / n),
                       "episodios": episodios, "avisos": avisos})  # fmt: skip
    _marcar_momentos(prontos, perfil, pedir)
    avisos += [f"Episódio {i['ep']}: {i['aviso_momentos']}" for _f, _r, i in prontos if i.get("aviso_momentos")]
    print(f"[{n - 1}/{n}] O Claude montando o roteiro", flush=True)
    _resultado(pasta, {**base, "etapa": "montando o roteiro", "pct": round(100 * (n - 2) / n),
                       "episodios": episodios, "avisos": avisos})  # fmt: skip
    roteiro = roteiro_melhores.montar(
        pasta, [{"ep": f["ep"], "titulo": f["titulo_ep"], "pasta": f["pasta"], "duracao": r["duracao"],
                 "fim_util": r["fim_util"]} for f, r, _i in prontos], perfil, serie, pedir=pedir_roteiro)  # fmt: skip
    roteiro_melhores.anotar_analise(pasta, avisos, {i["ep"]: f"EP {i['ep']}" + (f" ({i['titulo']})" if i["titulo"] else "")
                                                    for i in episodios if i.get("erro")})  # fmt: skip
    avisos += roteiro.get("avisos") or []
    base["duracao_calculada"] = roteiro.get("duracao_video")
    base["roteiro"] = {"fonte": roteiro.get("fonte"), "duracao": (roteiro.get("duracao") or {}).get("texto"),
                       "momentos": len(roteiro.get("ordem") or []), "partes": roteiro.get("partes") or [],
                       "titulo": roteiro.get("titulo"), "arquivo": str(pasta / roteiro_melhores.ARQUIVO)}  # fmt: skip
    print(f"   {base['roteiro']['duracao']} · {base['roteiro']['momentos']} momento(s) no roteiro", flush=True)
    print(f"[{n}/{n}] Guardando", flush=True)
    projeto["fontes"] = [{k: v for k, v in f.items() if k not in ("video", "pasta")} for f in lista]
    gravar_json(pasta / "projeto.json", projeto)
    banco_momentos.guardar_projeto(pasta)  # o banco de momentos do ano (nunca da erro)
    resultado = {**base, "etapa": "roteiro pronto",
                 "pct": 100, "episodios": episodios, "avisos": avisos}  # fmt: skip
    _resultado(pasta, resultado)
    return resultado


def ler_argumentos(args: list) -> dict:
    if not args or args[0].startswith("--"):
        raise SystemExit('Uso: serie_melhores <pasta da playlist> --serie "<nome>" [--perfil "<nome>"] [--sem-top10]')

    def valor(opcao):
        return args[args.index(opcao) + 1] if opcao in args and args.index(opcao) + 1 < len(args) else ""

    return {"pasta": Path(args[0]), "serie": valor("--serie"), "perfil": valor("--perfil"),
            "top10": False if "--sem-top10" in args else None}  # fmt: skip


def fila(arq: Path) -> list:
    """Varias series, uma depois da outra (um erro numa nao para as outras). O arquivo (feito pela tela) tem
    [{"pasta", "serie", "perfil", "top10"}] e some no fim. Devolve [(serie, erro ou "")]."""
    from nucleo import pedido
    from nucleo.registro import registrar

    pedidos, out = ler_json(arq, []) or [], []
    for k, x in enumerate(pedidos, 1):
        nome = str(x.get("serie") or Path(str(x.get("pasta"))).name)
        print(f"\n######## Série {k} de {len(pedidos)}: {nome}", flush=True)
        try:
            pasta = Path(str(x["projeto"])) if x.get("projeto") else criar(
                Path(str(x["pasta"])) if x.get("pasta") else None, nome, str(x.get("perfil") or ""), x.get("top10"),
                so=x.get("episodios"))
            if not x.get("do_pedido"):
                pedido.nao_repetir_doido(pasta)
            r = analisar(pasta)
            print(f" {nome}: {len(r['episodios'])} episódio(s), "
                  f"{r['roteiro']['momentos']} momento(s) no roteiro", flush=True)  # fmt: skip
            for aviso in r["avisos"]:
                print(f" [AVISO] {aviso}")
            out.append((nome, ""))
        except Exception as e:  # noqa: BLE001 - as outras series da fila seguem
            registrar(f"fila de séries: {nome}", e)
            print(f"[ERRO] {nome}: {e}", flush=True)
            out.append((nome, str(e)))
    Path(arq).unlink(missing_ok=True)
    if out and all(erro for _n, erro in out):
        raise RuntimeError("Nenhuma série da fila deu certo (veja acima).")
    return out


def main():
    if sys.argv[1:2] == ["--fila"] and len(sys.argv) > 2:
        fila(Path(sys.argv[2]))
        return
    from nucleo import pedido

    a = ler_argumentos(sys.argv[1:])
    pasta = criar(a["pasta"], a["serie"], a["perfil"], a["top10"])
    pedido.nao_repetir_doido(pasta)
    r = analisar(pasta)
    prontos = [e for e in r["episodios"] if "erro" not in e]
    print("\n" + "=" * 60)
    print(f" {len(prontos)} de {len(r['episodios'])} episódio(s) preparados: {pasta.name}")
    for aviso in r["avisos"]:
        print(f" [AVISO] {aviso}")
    print("=" * 60)


if __name__ == "__main__":
    rodar(main)
