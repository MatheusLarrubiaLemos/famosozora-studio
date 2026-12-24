# MEDIR OS VIDEOS DA REVISAO (1.25.0): a parte demorada do "Pronto para publicar?". Roda noutro processo:
#   python -m publicacao.medir_video <pedido.json>      ({"itens": [os rascunhos da revisao]})
# Para cada video: 1) mede o arquivo pronto (qualidade/medidas.py: volume, tela preta, imagem congelada, claroes, som e
# imagem juntos); 2) o Claude olha 4 quadros dos 7 primeiros segundos e a thumb (sangue, crianca, tela de carregamento).
# O resultado fica em configuracoes\conferidos\, com o tamanho e a data do video: mudou o arquivo, mede de novo.
# Quem diz se esta bom e publicacao/conferencia.py. Aqui nada e publicado nem mudado.
import hashlib
import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

from autoedit.base import assinatura
from nucleo.comum import carregar_config, gravar_json, ler_json, rodar
from nucleo.registro import registrar
from publicacao import fila

VERSAO = 1
COMECO_S = 7.0  # a regra do YouTube fala dos 7 primeiros segundos
QUADROS = (0.2, 2.2, 4.4, 6.6)
POR_PEDIDO = 6  # videos em cada pedido ao Claude (ate 2 imagens por video)
GUARDAR_DIAS = 60
TENTAR_DE_NOVO_H = 12  # o Claude nao olhou (sem internet, sem uso): so pede de novo depois disto, ou em "Conferir de novo"
RESPOSTAS = ("sim", "nao", "talvez")
PERGUNTAS = ("sangue", "crianca", "carregando")


def pasta() -> Path:
    return fila.PASTA_FILA / "conferidos"


def _arquivo(video) -> Path:
    nome = hashlib.sha1(str(Path(video)).casefold().encode("utf-8")).hexdigest()[:20]
    return pasta() / f"{nome}.json"


def guardado(video) -> dict:
    """{"medida": {...} ou None, "erro": "", "olhar": {...} ou None, "thumb": {...} de quem foi olhada}; {} = nunca medido (ou
    o video mudou depois)."""
    dados = ler_json(_arquivo(video), {}) or {}
    vale = dados.get("versao") == VERSAO and dados.get("assinatura") == assinatura(Path(video))
    return dados if vale else {}


def _guardar(video, era: dict | None = None, **novo) -> bool:
    """era = a assinatura do video ANTES de medir: se ele foi gerado de novo no meio, o resultado e do velho e nao vale."""
    if era is not None and era != assinatura(Path(video)):
        print("[AVISO] O vídeo mudou enquanto era conferido: ele vai ser conferido de novo.")
        return False
    antes = guardado(video)
    pasta().mkdir(parents=True, exist_ok=True)
    base = {"medida": None, "erro": "", "olhar": None, "thumb": None, **antes}
    gravar_json(_arquivo(video), {**base, **novo, "versao": VERSAO, "assinatura": assinatura(Path(video)),
                                  "video": Path(video).name})  # fmt: skip
    return True


def esquecer(itens: list):
    """Confere tudo de novo da proxima vez."""
    for it in itens:
        _arquivo(it["video"]).unlink(missing_ok=True)


def _marca_da_thumb(item: dict):
    return assinatura(Path(item["thumb"])) if item.get("thumb") else None


def olhar_de(item: dict) -> dict | None:
    """O que o Claude viu no comeco e NESTA thumb (None = ninguem olhou, ou a thumb foi trocada depois)."""
    g = guardado(item["video"])
    return g.get("olhar") if g.get("olhar") and g.get("thumb") == _marca_da_thumb(item) else None


def falta_olhar(item: dict, cfg: dict | None = None) -> bool:
    if not (cfg if cfg is not None else carregar_config()).get("conferir_olhar", True) or olhar_de(item):
        return False
    tentou = guardado(item["video"]).get("tentou") or {}
    return tentou.get("thumb") != _marca_da_thumb(item) or time.time() - tentou.get("em", 0) > TENTAR_DE_NOVO_H * 3600


def falta(item: dict, cfg: dict | None = None) -> bool:
    """Este video ainda precisa ser medido ou olhado?"""
    g = guardado(item["video"])
    return not (g.get("medida") or g.get("erro")) or falta_olhar(item, cfg)


# ------------------------------------------------------------------ 1) medir
def medir(item: dict, avancar=None):
    from publicacao import conferencia
    from qualidade import medidas

    video = Path(item["video"])
    era = assinatura(video)
    try:
        feito = conferencia.como_foi_feito(item)
        m = medidas.medir(video, avancar, emendas=[*feito["cortes"], *feito["efeitos"]])
        _guardar(video, era, medida=m, erro="")
    except (OSError, RuntimeError, ValueError, SystemExit) as e:  # SystemExit: sem o ffmpeg
        registrar("pronto para publicar: não consegui medir um vídeo", e)
        _guardar(video, era, medida=None, erro=str(e)[:200] or "não consegui ler o vídeo")


# ------------------------------------------------------------------ 2) olhar
def pedido(nomes: list) -> str:
    linhas = "\n".join(f"- {n}: {', '.join(arqs)}" for n, arqs in nomes)
    return f"""Você confere vídeos de gameplay antes de irem para o YouTube. Abra com a ferramenta Read as imagens desta pasta.
"inicio" = 4 quadros dos 7 primeiros segundos do vídeo. "thumb" = a miniatura.

{linhas}

Para cada vídeo, responda "sim", "nao" ou "talvez":
- "sangue": aparece violência gráfica (muito sangue, ferimento aberto, corpo mutilado, mesmo que seja do jogo)? Tiro, espada,
  explosão e monstro de jogo comuns são "nao".
- "crianca": aparece uma pessoa DE VERDADE (na câmera, não personagem) que parece ser criança ou adolescente?
- "carregando": o começo mostra tela preta, de carregamento ou menu parado no lugar do jogo ou do rosto?
- "por_que": até 12 palavras em português dizendo o que você viu ("" se tudo for "nao").
Não descreva nem tente identificar as pessoas.

Responda SÓ com JSON: {{"videos": [{{"id": "V1", "sangue": "nao", "crianca": "nao", "carregando": "nao", "por_que": ""}}]}}"""


def validador(ids: list):
    def validar(dados) -> list:
        lista = dados.get("videos") if isinstance(dados, dict) else None
        if not isinstance(lista, list):
            return ['falta a lista "videos"']
        por_id = {str(x.get("id")): x for x in lista if isinstance(x, dict)}
        erros = [f"faltou o vídeo {i}" for i in ids if i not in por_id]
        for i in ids:
            for p in PERGUNTAS:
                if i in por_id and por_id[i].get(p) not in RESPOSTAS:
                    erros.append(f'{i}: "{p}" tem que ser "sim", "nao" ou "talvez"')
        return erros

    return validar


def olhar(itens: list, cfg: dict, pedir=None, avisar=print, andou=None):
    """O Claude olha o comeco e a thumb. Sem resposta, o video fica sem essa parte (a tela pede para o dono olhar)."""
    from nucleo import claude_local
    from qualidade.medidas import folha_de_quadros

    def desistir(estes):
        for it in estes:
            _guardar(it["video"], tentou={"em": time.time(), "thumb": _marca_da_thumb(it)})

    lotes = [itens[k : k + POR_PEDIDO] for k in range(0, len(itens), POR_PEDIDO)]
    for n, lote in enumerate(lotes, 1):
        if andou:
            andou(n, len(lotes))
        with tempfile.TemporaryDirectory(prefix="studio_conferir_") as temp:
            nomes, por_id, eram = [], {}, {}
            for k, it in enumerate(lote, 1):
                arqs, ident = [], f"V{k}"
                eram[ident] = (assinatura(Path(it["video"])), _marca_da_thumb(it))
                try:
                    arqs.append(
                        folha_de_quadros(Path(it["video"]), QUADROS, Path(temp) / f"{ident}_inicio.png", 4).name
                    )
                    if it.get("thumb"):
                        copia = Path(temp) / f"{ident}_thumb{Path(it['thumb']).suffix.lower()}"
                        shutil.copy2(it["thumb"], copia)
                        arqs.append(copia.name)
                except (OSError, RuntimeError, ValueError, SystemExit) as e:
                    registrar("pronto para publicar: não consegui tirar os quadros", e)
                    desistir([it])
                    continue
                nomes.append((ident, arqs))
                por_id[ident] = it
            if not nomes:
                continue
            texto, validar = pedido(nomes), validador(list(por_id))
            try:
                if pedir:
                    r = pedir(texto, validar, Path(temp))
                else:
                    r = claude_local.pedir_json(texto, validar, threading.Event(), avisar, ler_pasta=Path(temp))
            except (claude_local.ErroClaude, OSError) as e:
                avisar(f"[AVISO] O Claude não olhou as imagens ({str(e)[:160]}). Olhe você o começo e a thumb.")
                desistir([x for resto in lotes[n - 1 :] for x in resto])
                return
            for x in r["videos"]:
                it = por_id.get(str(x.get("id")))
                if it and eram[str(x["id"])][1] == _marca_da_thumb(it):
                    visto = {**{p: x[p] for p in PERGUNTAS}, "por_que": str(x.get("por_que") or "")[:160]}
                    _guardar(it["video"], eram[str(x["id"])][0], olhar=visto, thumb=_marca_da_thumb(it))


# ------------------------------------------------------------------ tudo
def limpar_velhos():
    limite = time.time() - GUARDAR_DIAS * 86400
    for arq in pasta().glob("*.json") if pasta().is_dir() else []:
        try:
            if arq.stat().st_mtime < limite:
                arq.unlink()
        except OSError:
            pass


def conferir(itens: list, cfg: dict, pedir=None):
    limpar_velhos()
    itens = [i for i in itens if Path(i["video"]).is_file()]
    medir_estes = [i for i in itens if not guardado(i["video"]).get("medida")]
    total, ultimo = len(medir_estes) + 1, [0.0]
    for k, it in enumerate(medir_estes, 1):

        def avancar(f, k=k, nome=Path(it["video"]).stem[:40]):
            if time.monotonic() - ultimo[0] > 0.7:
                ultimo[0] = time.monotonic()
                print(f"[{k}/{total}] Conferindo {nome}  {100 * f:5.1f}%", flush=True)

        medir(it, avancar)
    if cfg.get("conferir_olhar", True):
        faltam = [i for i in itens if falta(i, cfg)]
        olhar(faltam, cfg, pedir, andou=lambda n, de: print(f"[{total}/{total}] O Claude está olhando o começo e as thumbs  "
                                                            f"{100 * (n - 1) / de:5.1f}%", flush=True))  # fmt: skip


def main():
    arq = Path(sys.argv[1])
    dados = json.loads(arq.read_text(encoding="utf-8"))
    arq.unlink(missing_ok=True)
    cfg = carregar_config()
    if dados.get("so_medir"):  # o modo automatico: so os numeros, sem gastar um pedido ao Claude
        cfg["conferir_olhar"] = False
    conferir(dados["itens"], cfg)
    print("Conferido.")


if __name__ == "__main__":
    rodar(main)
