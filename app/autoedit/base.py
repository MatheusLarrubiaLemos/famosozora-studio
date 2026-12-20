# Pecas comuns do Auto-Edit: pasta analise\ do projeto, "assinatura" do video (para saber se o cache ainda vale),
# area do jogo (o video menos a camera), leitura de dados crus do ffmpeg e o aviso de progresso que a tela le.
import subprocess
import threading
from contextlib import contextmanager
from pathlib import Path

from nucleo.comum import carregar_config, gravar_json, ler_json

PASSO = 0.1  # segundos por medida na linha do tempo de decisao
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Cancelado(Exception):
    """O usuario apertou Cancelar."""


def pasta_analise(pasta_projeto: Path) -> Path:
    p = Path(pasta_projeto) / "analise"
    p.mkdir(parents=True, exist_ok=True)
    return p


def assinatura(video: Path) -> dict:
    """Tamanho e data do video: se mudarem, a analise guardada nao vale mais."""
    try:
        st = Path(video).stat()
        return {"tamanho": st.st_size, "modificado": int(st.st_mtime)}
    except OSError:
        return {"tamanho": 0, "modificado": 0}


def cache_valido(arq: Path, video: Path, versao: int, extra: dict | None = None):
    """Le o JSON guardado se ele for deste video, desta versao do calculo e com os mesmos ajustes."""
    dados = ler_json(arq)
    if not isinstance(dados, dict):
        return None
    if dados.get("versao") != versao or dados.get("assinatura") != assinatura(video):
        return None
    if extra is not None and dados.get("ajustes") != extra:
        return None
    return dados


def gravar_cache(arq: Path, video: Path, versao: int, dados: dict, extra: dict | None = None):
    gravar_json(arq, {"versao": versao, "assinatura": assinatura(video), "ajustes": extra, **dados})


def areas_do_projeto(pasta_projeto: Path | None, cfg: dict | None = None) -> tuple:
    """(camera_area, gameplay_area) normalizadas [x, y, w, h]. O projeto.json pode ter as suas (desde a 1.9.0);
    sem elas vale a do canal (config.json)."""
    cfg = cfg or carregar_config()
    proj = ler_json(Path(pasta_projeto) / "projeto.json", {}) if pasta_projeto else {}
    proj = proj if isinstance(proj, dict) else {}
    cam = proj.get("camera_area") or cfg.get("camera_area")
    jogo = proj.get("gameplay_area") or cfg.get("gameplay_area")
    return cam, jogo


def mascara_jogo(largura: int, altura: int, camera, gameplay):
    """Mascara (numpy bool) dos pixels que sao do JOGO numa imagem largura x altura.
    Com gameplay_area: so ela. Sem: a imagem inteira menos a camera (a camera sempre mexe e enganaria)."""
    import numpy as np

    m = np.ones((altura, largura), dtype=bool)

    def caixa(area):
        x, y, w, h = (float(v) for v in area)
        x0, y0 = int(round(x * largura)), int(round(y * altura))
        x1, y1 = int(round((x + w) * largura)), int(round((y + h) * altura))
        return max(0, x0), max(0, y0), min(largura, x1), min(altura, y1)

    if gameplay:
        m[:] = False
        x0, y0, x1, y1 = caixa(gameplay)
        m[y0:y1, x0:x1] = True
    if camera:
        x0, y0, x1, y1 = caixa(camera)
        folga = 2  # pixels a mais em volta da camera (a borda borrada da compressao tambem mexe)
        m[max(0, y0 - folga) : y1 + folga, max(0, x0 - folga) : x1 + folga] = False
    if m.sum() < largura * altura * 0.05:  # area errada (quase nada sobrou): usa a imagem toda
        m[:] = True
    return m


_ultimo_aviso = {"t": 0.0, "linha": ""}
_pesos = {"lista": None}  # peso de cada etapa (1.15.1): as etapas nao demoram igual
# 1.19.3: algumas etapas rodam AO MESMO TEMPO (som + imagem + miniaturas; as 3 do Claude). Cada uma avisa a sua
# fracao; a linha mostrada junta o grupo inteiro numa so (senao a tela ficaria pulando de uma etapa para outra).
_feito = {}  # etapa -> fracao ja feita (0 a 1)
_grupo = {"nome": None, "etapas": ()}  # grupo de etapas que esta rodando junto agora
_trava = threading.Lock()
_local = threading.local()  # .desvio = funcao(fracao): esta linha de fundo nao escreve na tela (versao leve adiantada)


def usar_pesos(pesos):
    """Peso de cada etapa da analise (ex.: a versao leve pesa muito mais que as miniaturas). Com pesos, a linha
    ganha "| total xx%" e a tela Tarefa calcula o tempo que falta com ela (antes contava as 8 etapas como iguais e,
    na versao leve de uma live de 14 h, dizia "falta 11 h"). None = sem pesos."""
    with _trava:
        _pesos["lista"] = list(pesos) if pesos else None
        _feito.clear()
        _grupo.update(nome=None, etapas=())


@contextmanager
def em_grupo(nome: str, etapas):
    """Enquanto as etapas do grupo rodam juntas, a tela ve UMA linha: "[primeira/total] nome  xx%", com a % do
    grupo inteiro (pela soma dos pesos)."""
    with _trava:
        _grupo.update(nome=nome, etapas=tuple(etapas))
    try:
        yield
    finally:
        with _trava:
            _grupo.update(nome=None, etapas=())


@contextmanager
def calado(desvio):
    """Nesta linha de fundo (thread), progresso() nao escreve nada: so entrega a fracao para desvio(fracao).
    Usado pela versao leve feita durante a transcricao (a tela mostra a transcricao, nao as duas misturadas)."""
    _local.desvio = desvio
    try:
        yield
    finally:
        _local.desvio = None


def _feito_do_total(etapa: int, pesos: list) -> float:
    """% do total: cada etapa conta o que ja fez; as que nunca avisaram contam como prontas se vem antes desta
    (estavam guardadas) e como zero se vem depois."""
    total = 0.0
    for k, peso in enumerate(pesos, 1):
        fr = _feito.get(k, 1.0 if k < etapa else 0.0)
        total += peso * fr
    return total / sum(pesos) * 100


def progresso(etapa: int, total: int, nome: str, fracao: float):
    """Linha que a tela de analise le: [etapa/total] nome  xx% (no maximo umas 3 por segundo)."""
    import time

    fracao = max(0.0, min(1.0, fracao))
    desvio = getattr(_local, "desvio", None)
    if desvio is not None:
        desvio(fracao)
        return
    with _trava:
        _feito[etapa] = fracao
        pesos = _pesos["lista"]
        no_meio = 0 < fracao < 1  # comeco e fim de cada etapa sempre aparecem (mesmo dentro de um grupo)
        if _grupo["nome"] and etapa in _grupo["etapas"]:
            etapas = _grupo["etapas"]
            pg = [pesos[k - 1] if pesos and len(pesos) == total and 1 <= k <= total else 1 for k in etapas]
            fracao = sum(p * _feito.get(k, 0.0) for p, k in zip(pg, etapas)) / max(1e-9, sum(pg))
            etapa, nome = min(etapas), _grupo["nome"]
        agora = time.monotonic()
        if no_meio and agora - _ultimo_aviso["t"] < 0.3:
            return
        _ultimo_aviso["t"] = agora
        linha = f"[{etapa}/{total}] {nome}  {fracao * 100:5.1f}%"
        if pesos and len(pesos) == total and 1 <= etapa <= total:
            linha += f"  |  total {_feito_do_total(etapa, pesos):.1f}%"
        _ultimo_aviso["linha"] = linha  # o "analisando.json" (analisar.py) mostra esta linha para o editor
        print(linha, flush=True)


def ultima_linha_de_progresso() -> str:
    return _ultimo_aviso["linha"]


def ler_cru(cmd: list, bytes_por_bloco: int, ao_ler, cancelar=None):
    """Roda o ffmpeg e entrega a saida crua em blocos de tamanho fixo (audio ou quadros). Erro = RuntimeError."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=SEM_JANELA)
    resto = b""
    try:
        while True:
            if cancelar is not None and cancelar():
                p.kill()
                raise Cancelado()
            pedaco = p.stdout.read(bytes_por_bloco * 16)
            if not pedaco:
                break
            resto += pedaco
            n = len(resto) // bytes_por_bloco
            if n:
                ao_ler(resto[: n * bytes_por_bloco])
                resto = resto[n * bytes_por_bloco :]
        erro = p.stderr.read().decode("utf-8", "ignore")
        p.wait()
    finally:
        if p.poll() is None:
            p.kill()
    if p.returncode != 0:
        raise RuntimeError("o ffmpeg falhou: " + erro[-400:])
