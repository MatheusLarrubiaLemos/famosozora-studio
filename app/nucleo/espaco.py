# Espaco em disco (sem tela, da para testar): quanto o Studio esta usando, por projeto e por categoria, e o que
# sugerir mandar para a Lixeira quando passa do limite ("limite_espaco_gb" no config.json) ou quando o disco da
# pasta de trabalho esta com pouco espaco livre ("espaco_livre_minimo_gb").
#   Categorias de cada projeto (shorts\<nome>\):
#     copia_leve -> analise\proxy.mp4, miniaturas e mosaicos (o editor refaz sozinho; os .json da analise ficam)
#     episodio   -> videos de episodio\ + _temp\ + antigos\
#     shorts     -> videos de prontos\ + antigos\
#     original   -> a live (projeto.json["video"]); pode estar fora da pasta de trabalho
#     resto      -> o resto do projeto (transcricao, JSONs, legendas...)
# Um arquivo com hard link (o Short e o pacote de publicar\) conta uma vez so (limpeza.tamanho_dos_itens).
# Os tamanhos ficam num cache pela data das pastas (no maximo 10 min): conferir de novo nao varre tudo outra vez.
# A tela fica em interface/janela_espaco.py; o aviso no Inicio, em interface/janela_principal.py.
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path

from nucleo import limpeza
from nucleo.comum import PASTA_CANAL, ler_json

GB = 1_000_000_000
LIMITE_PADRAO_GB = 150
LIVRE_MINIMO_PADRAO_GB = 50
CRESCER_PARA_AVISAR_DE_NOVO = 1.10  # "Depois" esconde o aviso ate o uso crescer mais 10%

CATEGORIAS = (("copia_leve", "Cópia leve do editor"), ("episodio", "Episódio"), ("shorts", "Shorts"),
              ("original", "Vídeo original"), ("resto", "Resto do projeto"))  # fmt: skip
NOMES = dict(CATEGORIAS)
SITUACOES = {"publicado": "publicado", "agendado": "agendado / na fila", "nao_publicado": "não publicado"}
ATIVOS = ("na fila", "enviando", "agendado")  # ainda nao estao no ar (igual a publicacao/fila.py)


# ------------------------------------------------------------------ o que entra em cada categoria
def itens_da_categoria(pasta: Path, categoria: str) -> list:
    """Arquivos e pastas de uma categoria (o que vai para a Lixeira se ela for marcada)."""
    pasta = Path(pasta)
    if categoria == "copia_leve":
        return limpeza.copia_leve(pasta)
    if categoria == "episodio":
        return limpeza.gerados(pasta / "episodio")
    if categoria == "shorts":
        return limpeza.gerados(pasta / "prontos")
    if categoria == "original":
        video = limpeza.video_original(pasta)
        return [video] if video else []
    if categoria == "projeto":
        return [pasta] if pasta.exists() else []
    raise ValueError(f"categoria desconhecida: {categoria}")


def original_dentro(pasta: Path) -> bool:
    """O video original esta dentro da pasta do projeto? (ai o "projeto inteiro" leva ele junto)"""
    video = limpeza.video_original(pasta)
    return bool(video and Path(pasta) in video.parents)


# ------------------------------------------------------------------ tamanhos (com cache)
_CACHE: dict = {}
_TRAVA = threading.Lock()
CACHE_SEGUNDOS = 600
# as pastas cuja data muda quando entra ou sai um arquivo que pesa (so stat, sem varrer as milhares de miniaturas)
SUBPASTAS = ("", "prontos", "prontos/antigos", "episodio", "episodio/_temp", "episodio/antigos", "analise",
             "analise/miniaturas", "analise/mosaicos")  # fmt: skip


def _marca(pasta: Path) -> tuple:
    marca = []
    for sub in SUBPASTAS:
        try:
            marca.append((pasta / sub).stat().st_mtime_ns)
        except OSError:
            marca.append(None)
    video = limpeza.video_original(pasta)
    try:
        marca.append((str(video), video.stat().st_size) if video else None)
    except OSError:
        marca.append(None)
    return tuple(marca)


def limpar_cache():
    with _TRAVA:
        _CACHE.clear()


def uso_do_projeto(pasta: Path) -> dict:
    """Bytes de cada categoria + "projeto" (a pasta inteira) de um projeto. Guardado pela data das pastas."""
    pasta = Path(pasta)
    marca = _marca(pasta)
    with _TRAVA:
        guardado = _CACHE.get(str(pasta))
        if guardado and guardado[0] == marca and time.monotonic() - guardado[1] < CACHE_SEGUNDOS:
            return dict(guardado[2])
    uso = {c: limpeza.tamanho_dos_itens(itens_da_categoria(pasta, c)) for c in ("copia_leve", "episodio", "shorts")}
    originais = itens_da_categoria(pasta, "original")
    uso["original"] = limpeza.tamanho_dos_itens(originais)
    uso["original_caminho"] = str(originais[0]) if originais else ""
    uso["projeto"] = limpeza.tamanho_dos_itens([pasta])
    dentro = original_dentro(pasta)
    uso["original_dentro"] = dentro
    pesados = uso["copia_leve"] + uso["episodio"] + uso["shorts"] + (uso["original"] if dentro else 0)
    uso["resto"] = max(0, uso["projeto"] - pesados)
    # o que o projeto ocupa contando a live (dentro da pasta ela ja esta no "projeto")
    uso["total"] = uso["projeto"] + (0 if dentro else uso["original"])
    with _TRAVA:
        _CACHE[str(pasta)] = (marca, time.monotonic(), dict(uso))
    return uso


def ultimo_uso(pasta: Path) -> float:
    """Quando o projeto foi mexido pela ultima vez (timestamp). So olha a data de alguns arquivos e pastas."""
    pasta = Path(pasta)
    datas = []
    for nome in ("projeto.json", "cortes.json", "edicao.json", "prontos", "episodio"):
        try:
            datas.append((pasta / nome).stat().st_mtime)
        except OSError:
            pass
    if not datas:
        try:
            datas.append(pasta.stat().st_mtime)
        except OSError:
            datas.append(0.0)
    return max(datas)


def ha_quanto_tempo(quando: float, agora: float | None = None) -> str:
    """'hoje', 'ontem', 'há 5 dias', 'há 3 semanas', 'há 3 meses', 'há 1 ano'."""
    dias = int(max(0.0, (agora if agora is not None else time.time()) - quando) // 86400)
    if dias == 0:
        return "hoje"
    if dias == 1:
        return "ontem"
    if dias < 14:
        return f"há {dias} dias"
    if dias < 60:
        return f"há {dias // 7} semanas"
    if dias < 365:
        return f"há {dias // 30} meses"
    anos = dias // 365
    return f"há {anos} ano" + ("s" if anos > 1 else "")


def gb_txt(n_bytes: int) -> str:
    """'162 GB' (sem casa decimal a partir de 10 GB), '4,3 GB', '350 MB'."""
    if n_bytes >= 10 * GB:
        return f"{n_bytes / GB:.0f} GB"
    return limpeza.tamanho_txt(n_bytes) if n_bytes else "0 GB"


# ------------------------------------------------------------------ publicado ou nao
def _no_passado(horario, ref: datetime) -> bool:
    from publicacao.horario import em_brasilia

    try:
        return em_brasilia(horario) <= ref
    except (TypeError, ValueError):
        return False


def situacao(pasta: Path, itens_da_fila: list, redes: dict | None = None, cfg: dict | None = None,
             ref: datetime | None = None) -> dict:  # fmt: skip
    """Situacao da publicacao do projeto:
      {"codigo": publicado | agendado | nao_publicado, "texto", "pendentes": [itens da fila que ainda nao sairam],
       "shorts_publicados", "episodio_publicado", "tudo_publicado"}
    Short publicado = no ar no YouTube (horario passou) e, se a aba Reels e TikTok esta ligada, ja postado nas
    redes (ou fora da janela de dias da aba). Episodio publicado = no ar no YouTube.
    redes = redes_sociais.json lido (None = le aqui); cfg = config (None = carregar_config)."""
    from nucleo.comum import carregar_config
    from publicacao.horario import agora

    pasta = Path(pasta)
    ref = ref or agora()
    cfg = cfg if cfg is not None else carregar_config()
    nome = pasta.name
    meus = []
    for it in itens_da_fila or []:
        video = Path(str(it.get("video") or ""))
        if it.get("projeto") == nome or pasta in video.parents:
            meus.append(it)
    pendentes = [it for it in meus if it.get("status") in ATIVOS]

    # redes sociais: Short do YouTube ainda esperando o TikTok/Reels (dentro da janela da aba) nao conta como pronto
    redes_ativas, dias_redes = [], 7
    if cfg.get("redes_sociais_ativo", True) is not False:
        redes_ativas = [r for r in (cfg.get("redes_sociais_redes") or ["tiktok", "instagram"])
                        if r in ("tiktok", "instagram")]  # fmt: skip
        dias_redes = max(1, int(cfg.get("redes_sociais_dias_na_lista") or 7))
        if redes is None and redes_ativas:
            try:
                from redes_sociais import estado

                redes = estado.ler()
            except Exception:
                redes = {}
    estados_redes = (redes or {}).get("itens", {}) if isinstance(redes, dict) else {}

    def esperando_redes(it) -> bool:
        if not redes_ativas:
            return False
        est = estados_redes.get(it.get("id")) or {}
        if all((est.get(r) or {}).get("status") in ("postado", "pulado") for r in redes_ativas):
            return False
        from publicacao.horario import em_brasilia

        try:
            return (ref - em_brasilia(it["horario"])).days < dias_redes
        except (KeyError, TypeError, ValueError):
            return False

    # Shorts: cada video de prontos\ precisa estar no ar
    prontos = pasta / "prontos"
    mp4 = [f.name for f in prontos.glob("*.mp4") if not f.name.startswith("_")] if prontos.exists() else []
    pub = ler_json(prontos / "publicacao.json", {}) or {}
    por_arquivo = {s.get("arquivo"): s for s in (pub.get("shorts") or []) if isinstance(s, dict)}
    fila_por_arquivo = {Path(str(it.get("video") or "")).name: it for it in meus if it.get("tipo") == "short"}
    algum_publicado = False

    def short_no_ar(arquivo: str) -> bool:
        it = fila_por_arquivo.get(arquivo)
        if it is not None:
            no_ar = it.get("status") == "publicado" or (it.get("status") == "agendado"
                                                        and _no_passado(it.get("horario"), ref))  # fmt: skip
            return no_ar and not esperando_redes(it)
        s = por_arquivo.get(arquivo) or {}
        return bool((s.get("postado") or {}).get("youtube")) and _no_passado(s.get("agendado_para"), ref)

    no_ar = [short_no_ar(a) for a in mp4]
    algum_publicado = any(no_ar)
    shorts_publicados = bool(mp4) and all(no_ar)

    # episodio: no ar no YouTube
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    marcado = projeto.get("episodio_publicado")
    longos = [it for it in meus if it.get("tipo") == "longo"]
    episodio_publicado = any(it.get("status") == "publicado" for it in longos) or (
        isinstance(marcado, dict) and _no_passado(marcado.get("horario"), ref)
    )
    if any(it.get("status") in ATIVOS for it in longos):
        episodio_publicado = False
    tem_episodio = bool(limpeza.gerados(pasta / "episodio"))
    algum_publicado = algum_publicado or episodio_publicado or any(it.get("status") == "publicado" for it in meus)

    if pendentes:
        codigo = "agendado"
    elif algum_publicado and (shorts_publicados or not mp4) and (episodio_publicado or not tem_episodio):
        codigo = "publicado"
    else:
        codigo = "nao_publicado"
    # "tudo publicado" (para sugerir o video original): nada pendente e, se tem edicao do video longo, o episodio
    # ja saiu (senao a live ainda pode virar episodio)
    tudo = codigo == "publicado" and (episodio_publicado or not (pasta / "edicao.json").exists())
    texto = SITUACOES[codigo]
    if codigo == "nao_publicado" and episodio_publicado and tem_episodio:
        texto = "só o episódio publicado"
    elif codigo == "nao_publicado" and shorts_publicados:
        texto = "só os Shorts publicados"
    return {"codigo": codigo, "texto": texto, "pendentes": pendentes,
            "shorts_publicados": shorts_publicados, "episodio_publicado": episodio_publicado, "tudo_publicado": tudo}  # fmt: skip


# ------------------------------------------------------------------ o Studio inteiro
def livre_no_disco(pasta: Path | None = None) -> int:
    """Bytes livres no disco da pasta de trabalho (ou da pasta mais perto que exista)."""
    p = Path(pasta or PASTA_CANAL)
    while not p.exists() and p.parent != p:
        p = p.parent
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return 0


def total_do_studio(projetos: list) -> int:
    """Bytes do Studio: as pastas dos projetos + as lives originais que estao fora delas (cada live uma vez)."""
    total, lives = 0, set()
    for p in projetos:
        uso = p["uso"]
        total += uso["projeto"]
        if uso["original"] and not uso.get("original_dentro"):
            video = uso.get("original_caminho") or str(p["pasta"])
            if video not in lives:
                lives.add(video)
                total += uso["original"]
    return total


def pastas_rodando(pastas: list, comandos: str) -> set:
    """As pastas de projeto que aparecem nos comandos das tarefas rodando agora (texto juntado)."""
    return {str(p) for p in pastas if str(p) in comandos}


def ler_projetos(pastas: list, itens_da_fila: list | None = None, rodando: set | None = None) -> list:
    """Cada projeto com o uso, o ultimo uso e a situacao, do MAIS ANTIGO para o mais novo:
    [{pasta, nome, uso, ultimo_uso, situacao, rodando}]."""
    from nucleo.comum import carregar_config

    if itens_da_fila is None:
        from publicacao import fila

        itens_da_fila = fila.itens()
    cfg = carregar_config()
    try:
        from redes_sociais import estado

        redes = estado.ler()
    except Exception:
        redes = {}
    rodando = rodando or set()
    saida = []
    for pasta in pastas:
        pasta = Path(pasta)
        if not pasta.is_dir():
            continue
        saida.append({"pasta": pasta, "nome": pasta.name, "uso": uso_do_projeto(pasta), "ultimo_uso": ultimo_uso(pasta),
                      "situacao": situacao(pasta, itens_da_fila, redes, cfg),
                      "rodando": str(pasta) in rodando})  # fmt: skip
    saida.sort(key=lambda p: p["ultimo_uso"])
    return saida


def limites(cfg: dict | None = None) -> tuple:
    """(limite em bytes, livre minimo em bytes) do config.json. 0 = desligado."""
    from nucleo.comum import carregar_config

    cfg = cfg if cfg is not None else carregar_config()

    def numero(chave, padrao):
        try:
            return max(0.0, float(cfg.get(chave, padrao) or 0))
        except (TypeError, ValueError):
            return float(padrao)

    return int(numero("limite_espaco_gb", LIMITE_PADRAO_GB) * GB), int(numero("espaco_livre_minimo_gb",
                                                                             LIVRE_MINIMO_PADRAO_GB) * GB)  # fmt: skip


def retrato(pastas: list, itens_da_fila: list | None = None, rodando: set | None = None,
            livre: int | None = None) -> dict:  # fmt: skip
    """Tudo o que o aviso e a tela "Liberar espaco" precisam (roda em segundo plano: varre pastas)."""
    projetos = ler_projetos(pastas, itens_da_fila, rodando)
    total = total_do_studio(projetos)
    livre = livre_no_disco() if livre is None else livre
    limite, minimo = limites()
    passou = bool(limite) and total > limite
    pouco_livre = bool(minimo) and livre < minimo
    precisa = max(total - limite if limite else 0, minimo - livre if minimo else 0, 0)
    return {"projetos": projetos, "total": total, "livre": livre, "limite": limite, "minimo": minimo,
            "passou": passou, "pouco_livre": pouco_livre, "alerta": passou or pouco_livre, "precisa": precisa,
            "sugestao": sugerir(projetos, limite, precisa_liberar=precisa if pouco_livre else 0)}  # fmt: skip


def texto_do_aviso(r: dict) -> str:
    """'Studio usando 162 GB (limite 150 GB) · disco com 38 GB livres'."""
    texto = f"Studio usando {gb_txt(r['total'])}"
    if r["limite"]:
        texto += f" (limite {gb_txt(r['limite'])})"
    return texto + f" · disco com {gb_txt(r['livre'])} livres"


# ------------------------------------------------------------------ sugestao do que mandar para a Lixeira
def pode_mexer(p: dict) -> bool:
    """Projeto com tarefa rodando ou com video na fila (agendado/enviando, ainda nao saiu) nunca entra na sugestao."""
    return not p.get("rodando") and not p["situacao"]["pendentes"]


def sugerir(projetos: list, limite: int, precisa_liberar: int = 0) -> list:
    """O que mandar para a Lixeira ate ficar abaixo do limite (e/ou liberar 'precisa_liberar' bytes):
    [(pasta, categoria, bytes)]. projetos = ler_projetos() (do mais antigo para o mais novo).
      1a volta, do mais antigo para o mais novo: a copia leve do editor, o episodio ja publicado e os Shorts ja
         publicados;
      2a volta: o video original, so de projeto todo publicado.
    Nunca: projeto com tarefa rodando, nem item na fila/enviando/agendado que ainda nao saiu. Para assim que basta.
    limite 0 e nada para liberar = nada. Conta em ordem (uma passada por projeto), sem comparar todos com todos."""
    total = total_do_studio(projetos)
    alvo = max(total - limite if limite else 0, precisa_liberar or 0)
    if alvo <= 0:
        return []
    escolhidos, liberado = [], 0

    def pegar(p, categoria):
        nonlocal liberado
        n = p["uso"].get(categoria) or 0
        if n > 0:
            escolhidos.append((p["pasta"], categoria, n))
            liberado += n
        return liberado >= alvo

    for p in projetos:
        if not pode_mexer(p):
            continue
        sit = p["situacao"]
        if pegar(p, "copia_leve"):
            return escolhidos
        if sit["episodio_publicado"] and pegar(p, "episodio"):
            return escolhidos
        if sit["shorts_publicados"] and pegar(p, "shorts"):
            return escolhidos
    for p in projetos:
        if pode_mexer(p) and p["situacao"]["tudo_publicado"] and pegar(p, "original"):
            return escolhidos
    return escolhidos


def liberado_pela_escolha(projetos: list, marcados: set) -> int:
    """Bytes que a escolha libera. marcados = {(str(pasta), categoria)}. "projeto" = a pasta inteira (com tudo o
    que esta dentro); o video original fora da pasta conta a parte."""
    total = 0
    for p in projetos:
        chave = str(p["pasta"])
        uso = p["uso"]
        if (chave, "projeto") in marcados:
            total += uso["projeto"]
            if (chave, "original") in marcados and not uso.get("original_dentro"):
                total += uso["original"]
            continue
        for categoria in ("copia_leve", "episodio", "shorts", "original"):
            if (chave, categoria) in marcados:
                total += uso.get(categoria) or 0
    return total


# ------------------------------------------------------------------ "Depois" do aviso
def dispensado(r: dict, anotado: dict | None) -> bool:
    """O "Depois" ainda vale? Vale ate o uso crescer mais 10% (ou o espaco livre cair mais 10%)."""
    if not isinstance(anotado, dict):
        return False
    uso, livre = float(anotado.get("uso") or 0), float(anotado.get("livre") or 0)
    if r["passou"] and r["total"] > uso * CRESCER_PARA_AVISAR_DE_NOVO:
        return False
    if r["pouco_livre"] and r["livre"] < livre / CRESCER_PARA_AVISAR_DE_NOVO:
        return False
    return True


# ------------------------------------------------------------------ mandar para a Lixeira (tela "Liberar espaço")
ORDEM = ("copia_leve", "episodio", "shorts", "original")  # as caixinhas de cada projeto (+ "Projeto inteiro")


def mandar(pedidos: list) -> tuple:
    """Em segundo plano: manda cada escolha para a Lixeira. pedidos = [(projeto de espaco.ler_projetos,
    [categorias])]. Devolve (bytes liberados, [erros], [(id, ok, bytes)] dos pacotes de publicacao)."""
    from nucleo import limpeza
    from nucleo.registro import registrar
    from publicacao import fila
    from publicacao.pacote import mandar_pacotes_para_lixeira, pacotes_dos_videos

    liberado, erros, levados = 0, [], []
    for p, cats in pedidos:
        pasta, uso = p["pasta"], p["uso"]
        if "projeto" in cats:
            modo = "tudo" if "original" in cats else "projeto"
            itens = limpeza.itens_para_excluir(pasta, modo)
            try:
                liberado += limpeza.excluir_projeto(pasta, modo)
                levados += itens
            except OSError as e:
                erros.append(str(e))
            continue
        for cat in cats:
            itens = itens_da_categoria(pasta, cat)
            if not itens:
                continue
            if limpeza.mandar_para_lixeira(itens):
                liberado += uso.get(cat) or 0
                levados += itens
            else:
                erros.append(f"“{p['nome']}”: {NOMES[cat].lower()} não foi.")
    pacotes = []
    if levados:  # os pacotes de publicacao dos videos daqui que ja estao no ar (o video do pacote e o mesmo arquivo)
        try:
            pares = pacotes_dos_videos(fila.itens(), levados)
            pacotes = mandar_pacotes_para_lixeira(pares) if pares else []
        except Exception as e:
            registrar("liberar espaço: pacotes de publicação", e)
        liberado += sum(b for _, ok, b in pacotes if ok)
        erros += ["Um pacote de publicação não foi para a Lixeira (algum arquivo aberto?)."
                  for _, ok, _ in pacotes if not ok]  # fmt: skip
    return liberado, erros, pacotes
