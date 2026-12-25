# O ESTUDO dos videos de referencia (1.31.0). O dono joga videos em <pasta de trabalho>\aprender\ (ou aprender\shorts\ e
# aprender\longos\); quando a edicao automatica nao tem mais nada para fazer, o motor roda este modulo, um video por vez:
#   medir (medir_referencia.py) -> um pedido ao Claude (ler_referencia.py) -> conferir com as medidas -> so numeros ficam.
# Fica em <pasta de trabalho>\aprendizado\: referencias.json (codigo do arquivo, tecnicas e numeros; nada da fala, da imagem ou do nome
# do video), conhecimento.json e fora_da_lista.json. Quadros e a fala ficam em _temp e sao apagados no fim do estudo, quando o video sai da
# pasta, quando o estudo desiste dele ou em 7 dias. O nome do arquivo so aparece no diario do dono, nunca no studio.log.
# Uso (so pelo motor): python -m aprendizado.estudo <video> <short|longo>
import contextlib
import json
import re
import shutil
import sys
import threading
import time
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from aprendizado import conhecimento, ler_referencia, medir_referencia, tecnicas
from nucleo.comum import (
    CANAL_URL,
    EXTENSOES_VIDEO,
    PASTA_CANAL,
    PASTA_SHORTS,
    carregar_config,
    gravar_json,
    ler_json,
    rodar,
)
from nucleo.trava import trava

SHORT_ATE = 180.0  # segundos: em pe e ate aqui = Short
INTEIRO_ATE = 240.0  # video ate aqui e transcrito inteiro; maior, so o comeco, o fim e a volta das maiores reacoes
COMECO, FIM, VOLTA, REACOES = 60.0, 45.0, 12.0, 8
QUADROS_SHORT = 12
FATIA = 2 * 1024 * 1024
MENOR, MAIOR = 5.0, 4 * 3600.0  # segundos
TEMP_DIAS = 7
TITULO_MIN = 12  # letras: um titulo menor que isto pode estar por acaso no nome de outro video


def ligado(cfg: dict | None = None) -> bool:
    return bool((cfg if cfg is not None else carregar_config()).get("aprender_ligado"))


def pasta_aprender() -> Path:
    return PASTA_CANAL / "aprender"


def pasta_dados() -> Path:
    return PASTA_CANAL / "aprendizado"


def criar_pastas():
    for nome in ("shorts", "longos", "estudados"):
        (pasta_aprender() / nome).mkdir(parents=True, exist_ok=True)


def ler_para_gravar(arq: Path, tipo=dict):
    """O arquivo, para mudar e gravar de volta. Nunca devolve vazio por engano: se o Windows (antivirus, nuvem) segurar, tenta de
    novo e depois da OSError; se estiver estragado, guarda uma copia antes de comecar outro."""
    for vez in range(6):
        try:
            texto = arq.read_text(encoding="utf-8")
            break
        except FileNotFoundError:
            return tipo()
        except OSError:
            if vez == 5:
                raise
            time.sleep(0.3)
    try:
        d = json.loads(texto)
    except ValueError:
        d = None
    if isinstance(d, tipo):
        return d
    shutil.copy2(arq, arq.with_suffix(".estragado.json"))
    return tipo()


@contextlib.contextmanager
def gravando():
    """Um de cada vez le, muda e grava os arquivos do aprendizado: a janela e o motor sao processos diferentes. Trechos curtos."""
    with trava(pasta_dados() / "gravando.trava", esperar=10) as minha:
        if not minha:
            raise OSError("os arquivos do aprendizado estão ocupados. Tente de novo em instantes.")
        yield


def registros() -> dict:
    """{codigo do arquivo: {"formato", "canal", "em", "tecnicas"} ou {"nao_conta": porque}}."""
    d = ler_json(pasta_dados() / "referencias.json", {})
    return d if isinstance(d, dict) else {}


def conhecido() -> dict:
    d = ler_json(pasta_dados() / "conhecimento.json", {})
    return d if isinstance(d, dict) else {}


# ------------------------------------------------------------------ que videos estudar
def esperando() -> list:
    """[(video, formato ou "")] que estao na pasta, sem os ja estudados (eles mudam de pasta)."""
    base, out = pasta_aprender(), []
    for pasta, formato in ((base / "shorts", tecnicas.SHORT), (base / "longos", tecnicas.LONGO), (base, "")):
        try:
            arqs = sorted(a for a in pasta.iterdir() if a.suffix.lower() in EXTENSOES_VIDEO and a.is_file())
        except OSError:
            continue
        out += [(a, formato) for a in arqs if not a.name.startswith(("_", "."))]
    return out


def digital(arq: Path) -> str:
    """O codigo do conteudo: o mesmo video com outro nome da o mesmo codigo (tamanho e tres pedacos: nao le o arquivo todo)."""
    tamanho, h = arq.stat().st_size, sha256()
    h.update(str(tamanho).encode())
    with open(arq, "rb") as f:
        for onde in (0, max(0, tamanho // 2), max(0, tamanho - FATIA)):
            f.seek(onde)
            h.update(f.read(FATIA))
    return h.hexdigest()[:24]


def _limpo(texto) -> str:
    return re.sub(r"\W+", "", str(texto or "").casefold())


def e_do_canal(arq: Path) -> bool:
    """O video saiu do Studio ou esta no canal do dono? Estudar o proprio trabalho faria ele aprender consigo mesmo."""
    from canal import videos

    tamanho, nome, codigo = arq.stat().st_size, _limpo(arq.stem), None
    for v in videos.guardados()["videos"]:  # o nome de quem baixou costuma ter o codigo, o canal ou "(1080p)" junto
        titulo, no_youtube = _limpo(v.get("titulo")), str(v.get("codigo") or "")
        if (
            titulo
            and (titulo == nome or len(titulo) >= TITULO_MIN and titulo in nome)
            or len(no_youtube) >= 11
            and no_youtube in arq.stem
        ):
            return True
    for pasta in (PASTA_SHORTS, PASTA_CANAL / "publicar"):
        for a in pasta.rglob("*.mp4") if pasta.is_dir() else ():
            try:
                if a.stat().st_size != tamanho:
                    continue
                codigo = codigo or digital(arq)
                if digital(a) == codigo:
                    return True
            except OSError:
                continue
    return False


# ------------------------------------------------------------------ o estudo de um video (no processo separado)
def janelas(duracao: float, reacoes: list) -> list:
    """Os pedacos que o Whisper escuta, em ordem e sem repetir."""
    if duracao <= INTEIRO_ATE:
        return [(0.0, duracao)]
    fortes = sorted(reacoes, key=lambda r: -r["forca"])[:REACOES]
    lista = [(0.0, COMECO), (duracao - FIM, duracao)]
    lista += [(max(0.0, r["inicio"] - VOLTA), min(duracao, r["fim"] + VOLTA)) for r in fortes]
    out = []
    for a, b in sorted(lista):
        if out and a <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(b, out[-1][1]))
        else:
            out.append((a, b))
    return out


def _transcrever(video: Path, pedacos: list, avisar) -> list:
    """[(inicio, fim, palavra)] dos pedacos."""
    from nucleo.transcrever import transcrever_janelas

    total, out = sum(b - a for a, b in pedacos), []
    for _, _, falas in transcrever_janelas(
        video, pedacos, ao_andar=lambda s: avisar(f"[2/3] Ouvindo a fala  {100 * s / total:.0f}%")
    ):
        out += [(p["i"], p["f"], str(p["p"]).strip()) for s in falas for p in s.get("palavras") or []]
    return out


def medir(video: Path, avisar=print, temp: Path | None = None) -> dict:
    """{"medida", "palavras", "em_pe"}. Tudo no PC. temp = onde a parte da imagem e a fala esperam, se o estudo ceder a vez."""
    from autoedit import eventos

    avisar("[1/3] Medindo os cortes, os zooms e os textos")
    visto = medir_referencia.ler_visto(temp / "imagem.npz") if temp else None
    if visto is None:
        visto = medir_referencia.ver(video, menor=MENOR, maior=MAIOR)
        if temp:
            medir_referencia.guardar_visto(visto, temp / "imagem.npz")
    som, palavras, reacoes = None, [], []
    if visto["tem_som"]:
        avisar("[1/3] Medindo o som")
        som = medir_referencia.ouvir(video)

        def achar(palavras):
            return [
                e for e in eventos.calcular(som["leitura"], palavras, som["ajustes"]) if e["tipo"] in eventos.REACOES
            ]

        pedacos = [list(p) for p in janelas(visto["duracao"], achar([]))]
        fala = ler_json(temp / "fala.json", None) if temp else None
        if isinstance(fala, dict) and fala.get("pedacos") == pedacos:
            palavras = [tuple(p) for p in fala["palavras"]]
        else:
            palavras = _transcrever(video, pedacos, avisar)
            if temp:
                gravar_json(temp / "fala.json", {"pedacos": pedacos, "palavras": palavras})
        reacoes = achar([(a, b) for a, b, _ in palavras])
    m = medir_referencia.juntar(visto["olho"], visto["duracao"], som, [(a, b) for a, b, _ in palavras], reacoes)
    return {"medida": m, "palavras": palavras, "em_pe": visto["em_pe"]}


def estudar(video: Path, formato: str = "", avisar=print, pedir=None) -> dict:
    """Estuda um video e guarda o que ele ensinou. Se o Claude nao puder responder, as medidas esperam em _temp."""
    from qualidade.medidas import folha_de_quadros

    codigo, todos = digital(video), registros()
    if codigo in todos:
        return todos[codigo]
    if e_do_canal(video):
        return _guardar(codigo, {"nao_conta": "é um vídeo do seu canal"})
    temp, cfg = pasta_dados() / "_temp" / codigo, carregar_config()
    temp.mkdir(parents=True, exist_ok=True)
    feito = ler_json(temp / "medida.json", None)
    if not isinstance(feito, dict) or (feito.get("medida") or {}).get("versao") != medir_referencia.VERSAO:
        try:
            feito = medir(video, avisar, temp=temp)
        except medir_referencia.NaoServe as e:
            shutil.rmtree(temp, ignore_errors=True)
            return _guardar(codigo, {"nao_conta": str(e)})
        gravar_json(temp / "medida.json", feito)
    m = feito["medida"]
    formato = formato or (tecnicas.SHORT if feito["em_pe"] and m["duracao"] <= SHORT_ATE else tecnicas.LONGO)
    avisar("[3/3] O Claude está olhando como o vídeo foi editado")
    teto = QUADROS_SHORT if formato == tecnicas.SHORT else int(cfg.get("aprender_quadros") or 24)
    folha_de_quadros(video, ler_referencia.pontos(m, teto), temp / "quadros.jpg")
    if pedir is None:
        from nucleo.claude_local import pedir_json as pedir
    resposta = pedir(ler_referencia.pedido(m, feito["palavras"], formato, "quadros.jpg"), ler_referencia.validar(m, formato),
                     threading.Event(), avisar, str(cfg.get("modelo_analise") or ""), ler_pasta=temp)  # fmt: skip
    canal = ler_referencia.codigo_do_canal(resposta.get("marca"))
    if _e_a_minha(resposta.get("marca")):
        novo = {"nao_conta": "é um vídeo do seu canal"}
    else:
        novo = {
            "formato": formato,
            "canal": canal,
            "tecnicas": tecnicas.valores(tecnicas.conferir(resposta["tecnicas"], m, formato)),
        }
        _fora_da_lista(ler_referencia.ideias(resposta, feito["palavras"]))
    _guardar(codigo, novo)
    shutil.rmtree(temp, ignore_errors=True)
    return novo


def _e_a_minha(marca) -> bool:
    """A marca na tela e do canal do dono? ("@canal", "youtube.com/@canal", "Canal Shorts")"""
    from canal import videos

    canal, vista = videos.guardados()["canal"], _limpo(ler_referencia.sem_endereco(marca))
    nomes = map(_limpo, (CANAL_URL.split("@")[-1], canal.get("nome") if isinstance(canal, dict) else ""))
    return any(n and (n == vista or len(n) >= 5 and n in vista) for n in nomes)


def _guardar(codigo: str, novo: dict) -> dict:
    novo = {**novo, "em": datetime.now().isoformat(timespec="seconds"), "versao": medir_referencia.VERSAO}
    pasta_dados().mkdir(parents=True, exist_ok=True)
    arq = pasta_dados() / "referencias.json"
    gravar_json(arq, {**ler_para_gravar(arq), codigo: novo})
    return novo


def _fora_da_lista(ideias: list):
    """O que os videos fazem e o Studio ainda nao sabe: so uma lista para o dono ler. Nenhum pedido usa isto."""
    if not ideias:
        return
    arq = pasta_dados() / "fora_da_lista.json"
    antes = ler_json(arq, [])
    antes = [x for x in antes if isinstance(x, dict)] if isinstance(antes, list) else []
    for texto in ideias:
        if velha := next((x for x in antes if _limpo(x.get("ideia")) == _limpo(texto)), None):
            velha["vezes"] = int(velha.get("vezes") or 1) + 1
        else:
            antes.append({"ideia": texto, "vezes": 1})
    gravar_json(arq, antes[-200:])


# ------------------------------------------------------------------ depois do estudo (no motor)
def limpar_temp(tudo: bool = False, desistiu=()):
    """O que sobrou de um video que saiu da pasta, ja foi estudado, ficou 7 dias esperando ou nao deu certo (desistiu = os caminhos) nao
    fica no disco. tudo = o dono desligou o estudo."""
    temp = pasta_dados() / "_temp"
    if not temp.is_dir():
        return
    vivos = set()
    for video, _ in [] if tudo else esperando():
        try:
            if str(video) not in desistiu:
                vivos.add(digital(video))
        except OSError:
            continue
    feitos, velho = registros(), time.time() - TEMP_DIAS * 86400
    for d in temp.iterdir():
        if d.name not in vivos or d.name in feitos or d.stat().st_mtime < velho:
            shutil.rmtree(d, ignore_errors=True)  # so quadros e medidas, feitos por este modulo


def fechar(video: Path) -> str:
    """Leva o video estudado para aprender\\estudados e refaz o conhecimento. Devolve a frase para a tela ("" = nao foi estudado).
    Da OSError se o video estiver aberto: o motor tenta de novo."""
    codigo = digital(video)
    novo = ler_para_gravar(pasta_dados() / "referencias.json").get(codigo)  # OSError aqui: o motor tenta de novo
    if not novo:
        return ""
    guardados = pasta_aprender() / "estudados"
    guardados.mkdir(parents=True, exist_ok=True)
    destino, k = guardados / video.name, 1
    while destino.exists():
        k += 1
        destino = guardados / f"{video.stem} ({k}){video.suffix}"
    video.replace(destino)
    if novo.get("nao_conta"):
        return f"Não estudei “{video.name}”: {novo['nao_conta']}."
    antes = conhecido()
    depois = juntar(antes)
    return frase(antes, depois, novo["formato"])


def juntar(antes: dict | None = None) -> dict:
    """Refaz o conhecimento.json com tudo o que ja foi estudado."""
    todos = ler_para_gravar(pasta_dados() / "referencias.json")
    lista = [{"id": k, **v} for k, v in todos.items() if isinstance(v, dict) and v.get("formato")]
    novo = conhecimento.juntar(lista, antes=conhecido() if antes is None else antes)
    gravar_json(pasta_dados() / "conhecimento.json", novo)
    return novo


FRASES = {
    "respiro_antes": "dar uma pausa antes da reação",
    "respiro_depois": "segurar mais a reação antes de cortar",
    "comeco_na_acao": "começar direto na ação",
    "fim_na_reacao": "acabar logo depois da última reação",
    "ritmo_da_fala": "quanto as pausas da fala podem durar",
    "zoom_na_reacao": "dar zoom na hora da reação",
    "zoom_lento_na_tensao": "dar zoom devagar na tensão",
    "silencio_antes_do_susto": "tirar o som antes do susto",
    "musica_some_na_piada": "parar a música na piada",
    "musica_pontual": "quanto do vídeo leva música",
    "efeito_sonoro_na_virada": "pôr efeito sonoro no momento principal",
    "texto_curto_na_tela": "quanto tempo um texto curto fica na tela",
    "camera_cresce_na_reacao": "aumentar a câmera na reação",
    "contexto_em_cartao": "quando usar um cartão para explicar o que foi pulado",
    "tentativas_em_montagem": "juntar várias tentativas numa montagem",
    "volta_ao_jogo": "quanto tempo dá para ficar longe do jogo",
}


def quantos() -> dict:
    lista = [v for v in registros().values() if isinstance(v, dict)]
    return {f: sum(v.get("formato") == f for v in lista) for f in (tecnicas.SHORT, tecnicas.LONGO)}


def frase(antes: dict, depois: dict, formato: str) -> str:
    n = quantos()[formato]
    nome = "Shorts" if formato == tecnicas.SHORT else "vídeos longos"
    velhas = {x["tecnica"] for x in antes.get(formato) or []}
    novas = [FRASES[x["tecnica"]] for x in depois.get(formato) or [] if x["tecnica"] not in velhas]
    conta = (
        f"Já estudei {n} {nome}."
        if n > 1
        else f"Estudei o primeiro {'Short' if formato == tecnicas.SHORT else 'vídeo longo'}."
    )
    if novas:
        return f"{conta} Aprendi: {'; '.join(novas)}."
    if n < conhecimento.MINIMO:
        return f"{conta} Com {conhecimento.MINIMO} eu começo a tirar conclusões."
    return f"{conta} Este não mudou o que eu já sabia."


def estado() -> dict:
    """Para a tela Prontos."""
    c = conhecido()
    return {"pasta": str(pasta_aprender()), "esperando": len(esperando()), "estudados": quantos(),
            "aprendi": {f: [FRASES[x["tecnica"]] for x in c.get(f) or [] if x.get("tecnica") in FRASES]
                        for f in (tecnicas.SHORT, tecnicas.LONGO)}}  # fmt: skip


def main():
    if len(sys.argv) < 2 or not Path(sys.argv[1]).is_file():
        print("[ERRO] O vídeo de referência não está mais na pasta.")
        sys.exit(1)
    from nucleo.claude_local import ErroClaude

    try:
        estudar(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "")
    except (ErroClaude, RuntimeError, ValueError) as e:
        erro = str(e)  # vai para o studio.log, que pode ir num relato publico: sem o nome do video de outra pessoa
        for nome in (sys.argv[1], Path(sys.argv[1]).name):
            erro = erro.replace(nome, "de referência")
        print(f"[ERRO] {erro}")
        sys.exit(1)
    print("Vídeo estudado.  100%")


if __name__ == "__main__":
    rodar(main)
