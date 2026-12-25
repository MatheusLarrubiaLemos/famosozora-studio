# RETROSPECTIVA DO ANO (1.21.0): cria o projeto e analisa as lives. Usa o mesmo motor dos melhores momentos de serie: o
# projeto tambem e do tipo "melhores_serie", com "modo": "retrospectiva", e cada live e uma fonte separada, com o jogo e a
# data dela. (A retrospectiva antiga, compilacao.py, so continua abrindo os projetos que ja existem.)
#   1. lives_do_pc(): toda live que esta no computador: as dos projetos do Studio, as da pasta videos\ e as das pastas que
#      o dono escolher (as playlists baixadas, um HD externo...), com a data, o jogo e a situacao de cada uma;
#   2. criar(): a pasta shorts\Retrospectiva 2026\ com as lives escolhidas, em ordem de data;
#   3. analisar(): a triagem (triagem.py) escuta tudo, transcreve so o que promete e marca os momentos; depois o roteiro
#      (roteiro_retrospectiva.py). Se parar no meio, a proxima vez aproveita o que ja foi feito.
# A revisao, o checklist, a geracao e a publicacao sao as da serie (revisao_serie, render_melhores, kit_serie).
#   projeto.json: {"tipo": "melhores_serie", "modo": "retrospectiva", "ano", "nome", "serie", "perfil", "agradecimento",
#                  "top10", "fontes": [{arquivo, ep, titulo_ep, jogo, data, data_certa, rotulo, duracao, projeto, fim_util}]}
#
# Uso: python -m videos_longos.retrospectiva <pasta da retrospectiva>
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from nucleo.comum import (
    EXTENSOES_VIDEO,
    PASTA_FILA,
    PASTA_OUTRO,
    PASTA_PUBLICAR,
    PASTA_SHORTS,
    PASTA_VIDEOS,
    gravar_json,
    ler_json,
    nome_seguro,
    rodar,
)
from nucleo.video import SEM_JANELA, achar_programa
from videos_longos import roteiro_melhores as rm
from videos_longos import roteiro_retrospectiva as rr
from videos_longos.serie_melhores import TIPO

LIVE_MINIMA = 180.0  # video menor que isso (s) nao e live nem episodio (e um Short, o outro do canal...)
CERTAS = ("anotada", "nome", "publicacao", "video")  # de onde veio a data; "arquivo" (a do Windows) pode ser so o dia
# em que o arquivo foi copiado ou baixado: a tela pede para conferir e o selo sai sem o mes
DE_PLAYLIST = re.compile(r"^\d{1,3}\s*-\s*\S")  # "01 - titulo": baixado do YouTube (a data dentro dele e a do download)
VIDEOS_MAX = 3000  # quantos arquivos uma pasta escolhida pode ter (escolher o C:\ inteiro por engano)
PASTAS_FORA = ("antigos", "_temp", "$recycle.bin", "system volume information", "node_modules")
_medidas = {}  # (caminho, tamanho, quando mudou) -> {"duracao", "gravado_em"}: cada arquivo e medido uma vez so


# ------------------------------------------------------------------ o que da para saber de uma live


def medir(video: Path) -> dict:
    """{"duracao" (s), "gravado_em" ("AAAA-MM-DD" guardado dentro do arquivo, ou "")}. Arquivo com problema: zeros."""
    try:
        st = Path(video).stat()
        chave = (str(video), st.st_size, st.st_mtime_ns)
        if chave not in _medidas:
            r = subprocess.run([achar_programa("ffprobe"), "-v", "error", "-show_entries",
                                "format=duration:format_tags=creation_time", "-of", "json", str(video)],
                               capture_output=True, text=True, timeout=60, creationflags=SEM_JANELA)  # fmt: skip
            f = (json.loads(r.stdout or "{}") or {}).get("format") or {}
            quando = str((f.get("tags") or {}).get("creation_time") or "")
            _medidas[chave] = {"duracao": float(f.get("duration") or 0), "gravado_em": _dia(quando)}
        return _medidas[chave]
    except (OSError, ValueError, SystemExit, subprocess.TimeoutExpired):
        return {"duracao": 0.0, "gravado_em": ""}


def _dia(quando: str) -> str:
    """ "2026-03-14T23:10:00.000000Z" (hora de Londres) -> o dia no relogio deste PC. Data impossivel: ""."""
    try:
        dia = datetime.fromisoformat(quando.replace("Z", "+00:00")).astimezone()
    except (ValueError, OSError, OverflowError):
        return ""
    return dia.strftime("%Y-%m-%d") if dia.year >= 2005 else ""  # 1904 e 1970 sao "sem data"


def data_da_live(video: Path, projeto: dict | None = None, gravado_em: str = "") -> tuple:
    """(AAAA-MM-DD, de onde veio): "anotada", "nome" (do arquivo), "publicacao", "video" (guardada dentro do arquivo) ou
    "arquivo" (a do Windows, ou a de dentro de um video baixado). ("", "") se nem o arquivo existe."""
    from videos_longos.compilacao import data_do_nome

    projeto = projeto or {}
    if DE_PLAYLIST.match(Path(video).stem):
        gravado_em = ""
    publicado = projeto.get("episodio_publicado") if isinstance(projeto.get("episodio_publicado"), dict) else {}
    for data, origem in ((projeto.get("data"), "anotada"), (data_do_nome(Path(video).stem), "nome"),
                         (publicado.get("horario"), "publicacao"), (gravado_em, "video")):  # fmt: skip
        if re.match(r"20\d\d-\d\d-\d\d", str(data or "")):
            return str(data)[:10], origem
    try:
        return datetime.fromtimestamp(Path(video).stat().st_mtime).strftime("%Y-%m-%d"), "arquivo"
    except OSError:
        return "", ""


def jogos_conhecidos(projetos: list | None = None) -> list:
    """Os nomes de jogo que o Studio ja conhece: os anotados nos projetos, os dos perfis de serie e os nomes das series
    (serie sem perfil). Do mais comprido para o mais curto ("Zelda BOTW" antes de "Zelda")."""
    from videos_longos import perfil_serie

    nomes = [str(perfil_serie.carregar(n).get("jogo") or "") for n in perfil_serie.listar()]
    for p in projetos if projetos is not None else [dados for _pasta, dados in _projetos()]:
        nomes += [str(p.get("jogo") or ""), _jogo_da_serie(p)]
    unicos = {rr.chave_do_jogo(n): " ".join(n.split()) for n in reversed(nomes) if rr.chave_do_jogo(n)}
    return sorted(unicos.values(), key=lambda n: (-len(n), n.lower()))


def _jogo_da_serie(projeto: dict) -> str:
    """O jogo da serie do projeto: o do perfil dela ou, sem perfil, o nome da serie ("Hytale")."""
    from videos_longos import perfil_serie

    serie = projeto.get("serie") if isinstance(projeto.get("serie"), dict) else {}
    nome = str(serie.get("nome") or "").strip()
    if not nome:
        return ""
    return str(perfil_serie.carregar(nome).get("jogo") or "") if perfil_serie.existe(nome) else nome


def jogo_da_live(video: Path, projeto: dict, conhecidos: list) -> str:
    """O jogo da live: o anotado, o da serie dela, um jogo conhecido que aparece no nome do arquivo (ou no da pasta) ou,
    numa playlist baixada ("01 - titulo"), o nome da pasta. "" = nao sei (o dono escreve na tela)."""
    video = Path(video)
    jogo = str(projeto.get("jogo") or "").strip() or _jogo_da_serie(projeto)
    if jogo:
        return jogo
    for nome in (video.stem, video.parent.name):
        no_nome = f" {rr.chave_do_jogo(nome)} "
        achou = next((j for j in conhecidos if f" {rr.chave_do_jogo(j)} " in no_nome), "")
        if achou:
            return achou
    return video.parent.name if DE_PLAYLIST.match(video.stem) and video.parent != PASTA_VIDEOS else ""


# ------------------------------------------------------------------ as lives que estao no PC


def _projetos() -> list:
    """[(pasta, projeto.json)] dos projetos de um video so (retrospectivas e series ficam de fora)."""
    if not PASTA_SHORTS.exists():
        return []
    out = []
    for p in sorted(PASTA_SHORTS.iterdir()):
        dados = ler_json(p / "projeto.json", None) if p.is_dir() else None
        if isinstance(dados, dict) and dados.get("video") and dados.get("tipo") not in (TIPO, "compilacao"):
            out.append((p, dados))
    return out


def _videos_da_pasta(pasta: Path) -> list:
    """Os videos de uma pasta e das de dentro, menos os que o proprio Studio gera (Shorts, episodios, pacotes) e o
    "(completa)" de uma playlist (valem os episodios dela)."""
    proibidas = [p.resolve() for p in (PASTA_SHORTS, PASTA_PUBLICAR, PASTA_OUTRO, PASTA_FILA)]
    out, fila = [], [Path(pasta)]
    while fila and len(out) < VIDEOS_MAX:
        atual = fila.pop()
        try:
            itens = sorted(atual.iterdir())
        except OSError:
            continue  # pasta sem permissao, atalho quebrado
        for f in itens:
            if f.name.startswith(("_", ".")):
                continue
            if f.is_dir():
                if f.name.lower() not in PASTAS_FORA and f.resolve() not in proibidas and not f.is_symlink():
                    fila.append(f)
            elif f.suffix.lower() in EXTENSOES_VIDEO and "(completa)" not in f.stem.lower():
                out.append(f)
    return out


def _sem_partes_repetidas(achados: dict) -> dict:
    """Live gravada em partes e juntada no Studio: fica o video juntado, sem as partes dele. (So as partes, se so elas
    ja sao projetos.) achados = {caminho: (video, pasta do projeto ou None, projeto.json)}."""
    from videos_longos.juntar import ler_partes

    saem = set()
    for quem, (video, pasta, _dados) in achados.items():
        partes = [_mesmo(video.with_name(str(x.get("arquivo") or "_"))) for x in ler_partes(video)]
        if pasta is None and any(x in achados and achados[x][1] for x in partes):
            saem.add(quem)
        else:
            saem.update(partes)
    return {quem: x for quem, x in achados.items() if quem not in saem}


def _mesmo(a: Path) -> str:
    """O caminho para comparar (no Windows, maiuscula e minuscula sao o mesmo arquivo)."""
    try:
        return str(Path(a).resolve()).lower()
    except OSError:
        return str(a).lower()


def lives_do_pc(pastas=()) -> list:
    """Toda live que pode entrar na retrospectiva, em ordem de data: [{"arquivo", "nome", "projeto" (pasta em shorts\\, ""
    = ainda nao e um projeto), "serie", "jogo", "data", "data_certa", "duracao", "situacao": "pronta" (ja tem momentos) |
    "transcrita" | "nova"}]. O mesmo arquivo em dois lugares (nome, tamanho e duracao iguais) aparece uma vez so."""
    projetos = _projetos()
    conhecidos = jogos_conhecidos([dados for _pasta, dados in projetos])
    achados = {}  # caminho -> (video, pasta do projeto ou None, projeto.json)
    for pasta, dados in projetos:
        video = Path(str(dados["video"]))
        if video.is_file():
            velho = achados.get(_mesmo(video))
            if not velho or _situacao(pasta) < _situacao(velho[1]):  # dois projetos do mesmo video: o mais adiantado
                achados[_mesmo(video)] = (video, pasta, dados)
    for raiz in [PASTA_VIDEOS, *(Path(p) for p in pastas)]:
        for video in _videos_da_pasta(raiz) if raiz.is_dir() else []:
            achados.setdefault(_mesmo(video), (video, None, {}))
    itens = list(_sem_partes_repetidas(achados).values())
    with ThreadPoolExecutor(max_workers=6) as linhas:  # o ffprobe e rapido, mas sao centenas de arquivos
        medidas = list(linhas.map(lambda x: medir(x[0]), itens))
    out, vistos = [], set()
    for (video, pasta, dados), m in sorted(zip(itens, medidas), key=lambda x: x[0][1] is None):  # projeto primeiro
        duracao = m["duracao"] or float(dados.get("duracao") or 0)
        if duracao < LIVE_MINIMA:
            continue
        copia = (video.name.lower(), video.stat().st_size, round(duracao))
        if copia in vistos:
            continue
        vistos.add(copia)
        data, origem = data_da_live(video, dados, m["gravado_em"])
        serie = dados.get("serie") if isinstance(dados.get("serie"), dict) else {}
        out.append({"arquivo": str(video), "nome": video.stem, "projeto": pasta.name if pasta else "",
                    "serie": str(serie.get("nome") or ""), "jogo": jogo_da_live(video, dados, conhecidos),
                    "data": data, "data_certa": origem in CERTAS, "duracao": round(duracao, 1),
                    "situacao": ("pronta", "transcrita", "nova")[_situacao(pasta)]})  # fmt: skip
    return sorted(out, key=lambda x: (x["data"], x["nome"].lower()))


def sem_o_video() -> list:
    """Os projetos cujo video ja foi apagado ou movido: nao da para usar na retrospectiva (so baixando de novo)."""
    return [p.name for p, dados in _projetos() if not Path(str(dados["video"])).is_file()]


def _situacao(pasta: Path | None) -> int:
    """0 = ja tem os momentos; 1 = transcrita; 2 = so o video."""
    from autoedit import momentos_v2

    if pasta is None:
        return 2
    if momentos_v2.guardados(pasta):
        return 0
    return 1 if (Path(pasta) / "transcricao.json").exists() else 2


# ------------------------------------------------------------------ o projeto


def e_retrospectiva(pasta: Path) -> bool:
    projeto = ler_json(Path(pasta) / "projeto.json", {}) or {}
    return projeto.get("tipo") == TIPO and projeto.get("modo") == rr.MODO


def nome_padrao(ano: str) -> str:
    return f"Retrospectiva {ano}"


def criar(ano: str, lives: list, nome: str = "", duracao_min=None, agradecimento: str | None = None,
          top10: bool | None = None) -> Path:  # fmt: skip
    """Cria shorts\\Retrospectiva 2026\\ com as lives escolhidas [{"arquivo", "jogo", "data", "data_certa"}]. Nome ja
    usado = ganha " (2)" (nunca escreve por cima). duracao_min = None: o Studio decide pelo material (30 a 60 min).
    agradecimento = a frase do fim (None = "Obrigado por 2026!"; "" = sem frase). O jogo e a data conferidos ficam
    anotados tambem no projeto da live, para as proximas vezes."""
    from videos_longos import perfil_serie

    ano = str(ano or "").strip()
    if not re.fullmatch(r"20\d\d", ano):
        raise ValueError("Escreva o ano com 4 números (ex.: 2026).")
    if not lives:
        raise ValueError("Escolha pelo menos uma live.")
    dos_projetos = {_mesmo(Path(str(d["video"]))): (p, d) for p, d in reversed(_projetos())}
    vistos, escolhidas = set(), []
    for x in lives:
        video = Path(str(x.get("arquivo") or ""))
        if not video.is_file() or video.suffix.lower() not in EXTENSOES_VIDEO:
            raise ValueError(f"Não achei o vídeo {video.name or 'de uma das lives'} no PC.")
        if _mesmo(video) not in vistos:
            vistos.add(_mesmo(video))
            escolhidas.append((video, x, *dos_projetos.get(_mesmo(video), (None, {}))))
    pasta, k = PASTA_SHORTS / nome_seguro(str(nome or "").strip() or nome_padrao(ano)), 2
    base = pasta.name
    while pasta.exists() and any(pasta.iterdir()):
        pasta, k = PASTA_SHORTS / f"{base} ({k})", k + 1
    pasta.mkdir(parents=True, exist_ok=True)
    em_ordem = sorted(escolhidas, key=lambda e: (str(e[1].get("data") or "9999"), e[0].name.lower()))
    fontes, leves = [], set()
    curtos = rr.nomes_curtos([x.get("jogo") for _v, x, _p, _d in em_ordem])  # dois jogos nunca com o mesmo nome no selo
    for ep, (video, x, proj, dados) in enumerate(em_ordem, 1):
        jogo, data = " ".join(str(x.get("jogo") or "").split()), str(x.get("data") or "")[:10]
        certa = bool(x.get("data_certa", True)) and bool(rr.mes(data))
        if proj:
            _anotar(proj, dados, jogo, data if certa else "")
            projeto = proj.name
        else:
            projeto = f"{pasta.name}/{rr.PASTA_LEVES}/{_nome_livre(video.stem, leves)}"
        fontes.append({"arquivo": str(video), "ep": ep, "titulo_ep": video.stem, "jogo": jogo or "Outras lives", "data": data,
                       "data_certa": certa, "rotulo": rr.rotulo(curtos[rr.chave_do_jogo(jogo)], data if certa else "", ano),
                       "duracao": round(medir(video)["duracao"] or float(dados.get("duracao") or 0), 3),
                       "projeto": projeto})  # fmt: skip
    agora = datetime.now().isoformat(timespec="seconds")
    perfil = perfil_serie.criar(pasta.name)
    perfil_serie.salvar(pasta.name, {
        **perfil, "jogo": "", "duracao_alvo_min": duracao_min,
        "modelo_titulo": f"RETROSPECTIVA {ano}: OS MELHORES MOMENTOS DO ANO",
        "modelo_titulo_en": f"{ano} REWIND: THE BEST MOMENTS OF THE YEAR"})  # fmt: skip
    gravar_json(pasta / "projeto.json", {
        "tipo": TIPO, "modo": rr.MODO, "ano": ano, "nome": pasta.name, "serie": pasta.name, "perfil": pasta.name,
        "pasta_playlist": "", "top10": bool(perfil.get("top10", True)) if top10 is None else bool(top10),
        "agradecimento": f"Obrigado por {ano}!" if agradecimento is None else str(agradecimento).strip()[:60],
        "fontes": fontes, "criado_em": agora, "atualizado_em": agora})  # fmt: skip
    return pasta


def _nome_livre(nome: str, usados: set) -> str:
    """Um nome de pasta que ainda nao foi usado (duas lives com o mesmo nome em pastas diferentes)."""
    base, k = nome_seguro(nome, 60), 2
    livre = base
    while livre.lower() in usados:
        livre, k = f"{base} ({k})", k + 1
    usados.add(livre.lower())
    return livre


def _anotar(pasta: Path, dados: dict, jogo: str, data: str):
    """Guarda no projeto da live o jogo e a data que o dono conferiu (so o que mudou)."""
    novo = {**dados, **({"jogo": jogo} if jogo else {}), **({"data": data} if data else {})}
    if novo != dados:
        gravar_json(Path(pasta) / "projeto.json", novo)


def estimar(ano: str, lives: list, cfg: dict | None = None) -> dict:
    """Quanto a analise deve demorar neste PC, antes de criar o projeto: {"lives", "horas", ..., "texto"} (triagem.py)."""
    from videos_longos import triagem

    dos_projetos = {_mesmo(Path(str(d["video"]))): p for p, d in reversed(_projetos())}
    provisoria = PASTA_SHORTS / nome_padrao(ano) / rr.PASTA_LEVES  # so para saber se ja tem analise pronta
    para_medir = []
    for ep, x in enumerate(lives, 1):
        video = Path(str(x.get("arquivo") or ""))
        para_medir.append({"ep": ep, "video": video, "titulo_ep": video.stem, "jogo": str(x.get("jogo") or ""), "serie": "",
                           "pasta": dos_projetos.get(_mesmo(video)) or provisoria / nome_seguro(video.stem, 60),
                           "data": str(x.get("data") or ""),
                           "duracao": float(x.get("duracao") or 0) or medir(video)["duracao"]})  # fmt: skip
    return triagem.estimar(para_medir, cfg)


def fontes(pasta: Path) -> list:
    """As lives do projeto, com o caminho do video ("video") e a pasta da analise ("pasta")."""
    from videos_longos.serie_melhores import fontes as da_serie

    return da_serie(pasta)


# ------------------------------------------------------------------ analisar


def analisar(pasta: Path, pedir=None, pedir_roteiro=None, cancelar=None) -> dict:
    """Escuta as lives, transcreve so o que promete, marca os momentos (triagem.py) e monta o roteiro. pedir /
    pedir_roteiro = o Claude de teste (pedir(pedido, validar)). Uma live com problema nao para as outras."""
    from autoedit import banco_momentos
    from videos_longos import aprendizado_serie, perfil_serie, triagem
    from videos_longos.serie_melhores import _resultado

    pasta = Path(pasta)
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    perfil = {**perfil_serie.carregar(str(projeto.get("perfil") or pasta.name)), "top10": bool(projeto.get("top10", True)),
              "aprendizado": aprendizado_serie.para_o_pedido("", pasta)}  # fmt: skip
    lista = fontes(pasta)
    if not lista:
        raise RuntimeError("Esta retrospectiva não tem nenhuma live.")
    base = {"serie": projeto.get("serie"), "projeto": pasta.name, "perfil": projeto.get("perfil"), "fazer": "analisar",
            "modo": rr.MODO, "duracao_calculada": None, "arquivos": []}  # fmt: skip
    print(f"Retrospectiva de {projeto.get('ano')}: {len(lista)} live(s)", flush=True)

    def progresso(pct, texto=""):  # a triagem e quase todo o trabalho: 95% do total
        total = max(0.0, min(95.0, 0.95 * float(pct or 0)))
        print(f"{texto or 'Procurando os melhores momentos'}  |  total {total:.1f}%", flush=True)
        _resultado(pasta, {**base, "etapa": texto, "pct": round(total), "episodios": [], "avisos": []})

    para_triar = [{**f, "video": Path(f["video"]), "serie": str(f.get("serie") or "")} for f in lista]
    r = triagem.triar(para_triar, pasta, pedir=pedir, cancelar=cancelar, progresso=progresso)
    avisos, episodios, prontas = list(r.get("avisos") or []), [], []
    for f, x in zip(lista, r["fontes"]):
        ms = x.get("momentos") or []
        episodios.append({"ep": f["ep"], "titulo": f["titulo_ep"], "jogo": f["jogo"], "duracao": x.get("duracao"),
                          "modo": x.get("modo"), "momentos": len(ms), "fonte_momentos": x.get("fonte"),
                          **({"aviso": x["aviso"]} if x.get("aviso") else {})})  # fmt: skip
        if x.get("aviso"):
            avisos.append(f"{f['titulo_ep']}: {x['aviso']}")
        f.update({"fim_util": x.get("fim_util") or f["duracao"], "duracao": x.get("duracao") or f["duracao"],
                  "projeto": _caminho_do_projeto(Path(x["pasta"]))})  # fmt: skip
        prontas.append(
            {**f, "pasta": Path(x["pasta"]), "momentos": ms, "data": f["data"] if f.get("data_certa") else ""}
        )
    print("O Claude montando o roteiro  |  total 96.0%", flush=True)
    _resultado(pasta, {**base, "etapa": "montando o roteiro", "pct": 96, "episodios": episodios, "avisos": avisos})
    roteiro = rr.montar(pasta, prontas, perfil, projeto, pedir=pedir_roteiro, cancelar=cancelar)
    rm.anotar_analise(pasta, avisos, {f["ep"]: f["titulo_ep"] for f, x in zip(lista, r["fontes"]) if x.get("modo") == "erro"})
    avisos += roteiro.get("avisos") or []
    base["duracao_calculada"] = roteiro.get("duracao_video")
    base["roteiro"] = {"fonte": roteiro.get("fonte"), "duracao": (roteiro.get("duracao") or {}).get("texto"),
                       "momentos": len(roteiro.get("ordem") or []), "partes": [], "titulo": roteiro.get("titulo"),
                       "arquivo": str(pasta / rm.ARQUIVO)}  # fmt: skip
    projeto["fontes"] = [{k: v for k, v in f.items() if k not in ("video", "pasta")} for f in lista]
    projeto["horas"] = {k: round(float(v or 0), 2) for k, v in (r.get("horas") or {}).items()}
    gravar_json(pasta / "projeto.json", {**projeto, "atualizado_em": datetime.now().isoformat(timespec="seconds")})
    print(f"{base['roteiro']['duracao']} · {base['roteiro']['momentos']} momento(s) no roteiro", flush=True)
    banco_momentos.guardar_projeto(pasta)  # o banco de momentos do ano (nunca da erro)
    resultado = {**base, "etapa": "roteiro pronto", "pct": 100, "episodios": episodios, "avisos": avisos}
    _resultado(pasta, resultado)
    return resultado


def _caminho_do_projeto(pasta: Path) -> str:
    """A pasta da analise, a partir de shorts\\ ("Minha live" ou "Retrospectiva 2026/_fontes/Minha live")."""
    try:
        return pasta.relative_to(PASTA_SHORTS).as_posix()
    except ValueError:
        return str(pasta)


def main():
    if len(sys.argv) < 2:
        raise SystemExit("Uso: retrospectiva <pasta da retrospectiva>")
    pasta = Path(sys.argv[1])
    r = analisar(pasta)
    com = [e for e in r["episodios"] if e["momentos"]]
    print("\n" + "=" * 60)
    print(f" {len(com)} de {len(r['episodios'])} live(s) com momentos: {pasta.name}")
    for aviso in r["avisos"]:
        print(f" [AVISO] {aviso}")
    print("=" * 60)
    if not r["roteiro"]["momentos"]:
        raise RuntimeError("Nenhum momento bom nas lives escolhidas: escolha outras lives e tente de novo.")


if __name__ == "__main__":
    rodar(main)
