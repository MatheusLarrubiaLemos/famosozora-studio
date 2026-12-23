# Prepara as lives que vao servir de FONTE para uma retrospectiva (videos_longos/compilacao.py), em lote e em
# segundo plano (processo separado). Cada live so precisa de duas coisas: a transcricao e os melhores momentos
# (analise\melhores.json). Proxy, imagem, miniaturas e cenas NAO sao feitos (e bem mais rapido que "Analisar a live").
# Antes de escolher os momentos, o detector de sons escuta a live: as risadas e gritos que ele acha vao no pedido.
#   - Videos BAIXADOS do YouTube (as lives antigas que nao estao mais no PC; o Studio nao baixa nada da internet):
#     cada um vira um projeto leve em shorts\<nome do arquivo>\ com projeto.json "fonte_baixada": true e a serie /
#     o numero do episodio que voce conferiu na lista (o numero vem do nome do arquivo: "GTA SA #12" = 12).
#   - Lives que ainda estao no PC: so faz o que falta (transcrever, se nao tiver; os melhores momentos).
# Um erro numa live nao para as outras.
#
# Uso: python -m videos_longos.preparar_fontes <lista.json>        [{"video": ..., "serie": ..., "ep": 12}, ...]
#      python -m videos_longos.preparar_fontes --projetos <pasta> [<pasta> ...]
import sys
import threading
from pathlib import Path

from nucleo.comum import EXTENSOES_VIDEO, PASTA_SHORTS, gravar_json, ler_json, nome_seguro, pausar_e_sair, rodar
from videos_longos.compilacao import data_do_nome, numero_do_nome


def videos_da_pasta(pasta: Path) -> list:
    """Os videos de uma pasta (sem entrar nas subpastas), em ordem de nome."""
    pasta = Path(pasta)
    if not pasta.is_dir():
        return []
    return sorted((f for f in pasta.iterdir() if f.is_file() and f.suffix.lower() in EXTENSOES_VIDEO),
                  key=lambda f: f.name.lower())  # fmt: skip


def sugerir_lista(videos: list, serie: str = "") -> list:
    """A lista que a tela mostra para voce conferir antes de comecar: [{video, serie, ep, data}], o numero do
    episodio tirado do nome do arquivo (None = nao achou; voce completa). Em ordem de episodio."""
    out = [{"video": str(v), "serie": str(serie or "").strip(), "ep": numero_do_nome(Path(v).stem),
            "data": data_do_nome(Path(v).stem)} for v in videos]  # fmt: skip
    return sorted(out, key=lambda e: (e["ep"] is None, e["ep"] or 0, Path(e["video"]).name.lower()))


def pasta_da_fonte(video: Path) -> tuple:
    """(pasta do projeto, erro). Erro = ja existe um projeto com esse nome feito de OUTRO video."""
    pasta = PASTA_SHORTS / nome_seguro(Path(video).stem)
    anterior = (ler_json(pasta / "projeto.json", {}) or {}).get("video")
    if anterior and Path(anterior).resolve() != Path(video).resolve():
        return pasta, (f"já existe um projeto '{pasta.name}' feito de outro vídeo ({anterior}). "
                       "Renomeie o arquivo baixado e tente de novo.")  # fmt: skip
    return pasta, ""


def anotar_fonte(pasta: Path, entrada: dict):
    """projeto.json da fonte baixada: o video, "fonte_baixada", a serie/numero conferidos e a data."""
    pasta.mkdir(parents=True, exist_ok=True)
    novo = not (pasta / "projeto.json").exists()
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    video = Path(entrada["video"])
    projeto["video"] = str(video.resolve())
    if novo or projeto.get("fonte_baixada"):  # uma live normal do Studio (mesmo video) continua nos Shorts
        projeto["fonte_baixada"] = True
    if entrada.get("serie") and entrada.get("ep"):
        projeto["serie"] = {"nome": str(entrada["serie"]).strip(), "episodio": int(entrada["ep"])}
    data = entrada.get("data") or data_do_nome(video.stem)
    if data:
        projeto["data"] = str(data)[:10]
    gravar_json(pasta / "projeto.json", projeto)


def outro_arquivo(projeto: dict, video: Path, duracao: float = 0) -> bool:
    """O projeto foi feito de OUTRO arquivo com o mesmo nome? Pelo tamanho anotado ao transcrever ou, nas transcricoes de
    antes da 1.21.0 (que nao tem o tamanho), pela duracao. duracao = a do video, se ja se sabe."""
    from autoedit.base import assinatura
    from nucleo.video import duracao_video

    tamanho = assinatura(video)["tamanho"]
    if not tamanho or projeto.get("video_tamanho"):  # (o video sumiu: quem chama avisa)
        return bool(tamanho) and projeto["video_tamanho"] != tamanho
    antes = float(projeto.get("duracao") or 0)
    agora = (duracao or duracao_video(video)) if antes else 0
    return bool(agora) and abs(agora - antes) > 0.25


def trocou_o_video(pasta: Path, video: Path, duracao: float = 0) -> bool:
    """O video do projeto foi trocado (baixado ou exportado de novo, com o mesmo nome) depois de transcrito? Com a
    transcricao do antigo, os cortes caiam no meio das palavras e a legenda saia errada, sem nenhum aviso."""
    return (pasta / "transcricao.json").exists() and outro_arquivo(ler_json(pasta / "projeto.json", {}) or {}, video, duracao)


def transcrever_se_falta(pasta: Path, video: Path):
    if trocou_o_video(pasta, video):
        print("O vídeo mudou desde a última transcrição: transcrevendo de novo.")
    elif (pasta / "transcricao.json").exists():
        print("Transcrição: já tinha.")
        projeto = ler_json(pasta / "projeto.json", {}) or {}
        if projeto and not projeto.get("video_tamanho"):  # transcrito antes da 1.21.0: daqui para a frente da para saber
            gravar_json(pasta / "projeto.json", {**projeto, "video_tamanho": video.stat().st_size})
        return
    from nucleo import transcrever
    from nucleo.video import duracao_video

    total = duracao_video(video)
    dados = transcrever.transcrever_audio(video, total)
    transcrever.gravar_arquivos(pasta, video, total, dados)


def melhores_se_falta(pasta: Path, video: Path) -> str:
    """Os melhores momentos (cache: se ja tem, nao pede de novo). Devolve o aviso (vazio = tudo certo)."""
    from autoedit import melhores_momentos
    from autoedit.base import pasta_analise

    r = melhores_momentos.classificar(video, pasta, pasta_analise(pasta), threading.Event(), print)
    print(f"Melhores momentos: {len(r.get('momentos') or [])}.")
    return str(r.get("aviso") or "")


def preparar_uma(pasta: Path, video: Path) -> list:
    """Transcreve (se falta), escuta as reacoes e escolhe os melhores momentos. Devolve os avisos."""
    if not video.exists():
        raise RuntimeError(f"não achei o vídeo: {video}")
    from autoedit import banco_momentos, eventos, melhores_momentos

    transcrever_se_falta(pasta, video)
    if melhores_momentos.guardados(pasta) is None:  # ja escolhidos antes: marca nova faria pedir tudo de novo
        print("Procurando risadas, gritos e sustos...", flush=True)
        eventos.detectar(video, pasta)  # e um extra: se nao der, ele mesmo avisa aqui no registro e a live segue
    aviso = melhores_se_falta(pasta, video)
    banco_momentos.guardar_projeto(pasta)  # o banco de momentos do ano (nunca da erro)
    return [aviso] if aviso else []


ARQ_BAIXADOS = "fontes_baixadas.json"  # na pasta da retrospectiva: os videos baixados que ela usa (com o numero)


def preparar_da_compilacao(pasta_comp: Path) -> list:
    """Antes de montar a retrospectiva: prepara as lives dela que ainda nao tem os melhores momentos (os videos
    baixados viram projeto leve na hora). Devolve os nomes que deram erro (ficam de fora)."""
    from videos_longos import compilacao

    com_erro = []
    for e in ler_json(Path(pasta_comp) / ARQ_BAIXADOS, []) or []:  # os baixados: projeto leve com o numero de agora
        if not (isinstance(e, dict) and e.get("video")):
            continue
        pasta, erro = pasta_da_fonte(Path(e["video"]))
        if erro:
            print(f"[ERRO] {Path(e['video']).name}: {erro}")
            com_erro.append(pasta.name)
        else:
            anotar_fonte(pasta, e)
    faltam = [
        f for f in compilacao.fontes_do_projeto(pasta_comp) if not f["tem_melhores"] and f["nome"] not in com_erro
    ]
    for k, f in enumerate(faltam, 1):
        print(f"\n[{k}/{len(faltam) + 1}] Preparando {f['nome']} (transcrever + melhores momentos)", flush=True)
        try:
            for a in preparar_uma(f["pasta"], f["video"]):
                print(f"[AVISO] {f['nome']}: {a}")
        except Exception as e:
            from nucleo.registro import registrar

            registrar(f"preparar fonte da retrospectiva: {f['nome']}", e)
            print(f"[ERRO] {f['nome']}: {e}\n       Ela fica de fora; sigo com as outras.")
            com_erro.append(f["nome"])
    if faltam:
        print(f"\n[{len(faltam) + 1}/{len(faltam) + 1}] Escolhendo os momentos", flush=True)
    return com_erro


def ler_argumentos(args: list) -> list:
    """[(pasta, video, entrada ou None)] do que preparar."""
    if not args:
        print("Uso: preparar_fontes <lista.json>  |  preparar_fontes --projetos <pasta> [<pasta> ...]")
        pausar_e_sair(1)
    if args[0] == "--projetos":
        out = []
        for p in args[1:]:
            video = Path(str((ler_json(Path(p) / "projeto.json", {}) or {}).get("video") or ""))
            out.append((Path(p), video, None))
        return out
    entradas = ler_json(Path(args[0]), []) or []
    out = []
    for e in entradas:
        if isinstance(e, dict) and e.get("video"):
            pasta, _ = pasta_da_fonte(Path(e["video"]))
            out.append((pasta, Path(e["video"]), e))
    return out


def main():
    itens = ler_argumentos(sys.argv[1:])
    n, com_erro, avisos = len(itens), [], []
    for k, (pasta, video, entrada) in enumerate(itens, 1):
        print(f"\n[{k}/{n}] {video.name or pasta.name}", flush=True)
        try:
            if entrada is not None:
                _, erro = pasta_da_fonte(video)
                if erro:
                    raise RuntimeError(erro)
                anotar_fonte(pasta, entrada)
            avisos += [f"{pasta.name}: {a}" for a in preparar_uma(pasta, video)]
        except Exception as e:
            from nucleo.registro import registrar

            registrar(f"preparar fonte: {pasta.name}", e)
            print(f"[ERRO] {pasta.name}: {e}\n       Sigo para a próxima.")
            com_erro.append(pasta.name)
    print("\n" + "=" * 60)
    print(f" {n - len(com_erro)} de {n} live(s) prontas para a retrospectiva.")
    for a in avisos:
        print(f" [AVISO] {a}")
    for nome in com_erro:
        print(f" [ERRO] {nome}")
    print("=" * 60)
    if com_erro:
        pausar_e_sair(1)


if __name__ == "__main__":
    rodar(main)
