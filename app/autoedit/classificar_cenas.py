# O Claude OLHA a tela (Fase 1D): a cada 10 s, uma miniatura da area do jogo; 16 miniaturas viram um MOSAICO
# (analise\mosaicos\mosaico_001.jpg...), com o numero de cada uma escrito (quando da). O Claude Code do PC le os
# mosaicos (ferramenta Read, so nessa pasta) e diz quais miniaturas NAO sao jogo:
#   menu | loading | espera | area_de_trabalho   (+ confianca alta/media/baixa); o resto conta como gameplay
# "cutscene" conta como gameplay (a historia do jogo fica). Para gastar pouco do plano do Claude:
#   - so vao as miniaturas em que os sinais de som e imagem nao tem certeza (sem fala), juntas, sem as outras no meio;
#   - seguidas e quase iguais (um menu parado) vao UMA vez, e a resposta vale para todas (grupos);
#   - no maximo MAX_MINIATURAS por live: passou disso, ficam os trechos mais compridos (um pulo de 10 s quase nao muda nada);
#   - cada resposta fica guardada: parou no meio, a proxima analise continua dali.
# Sem Claude: pula e avisa. Saida: analise\cenas.json  {"cenas": [{"tempo": s, "tipo", "confianca"}]}
import hashlib
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

from autoedit.base import SEM_JANELA, cache_valido, gravar_cache, progresso
from nucleo.comum import carregar_config, ler_tempo, trocar_arquivo
from nucleo.video import achar_programa

VERSAO = 1
VERSAO_PEDIDO = 1  # mudou como os mosaicos sao montados: as respostas guardadas pela metade nao valem mais
A_CADA = 10.0
MODELO = "haiku:low"  # modelo:esforco (claude_local.comando); reconhecer um menu e tarefa simples
POR_MOSAICO = 16  # 4 x 4
MAX_MINIATURAS = 640  # 40 mosaicos
MOSAICOS_POR_PEDIDO = 10
LARGURA_CINZA, ALTURA_CINZA = 32, 18  # a versao minuscula de cada miniatura, para comparar uma com a outra
QUASE_IGUAL = 4.0  # diferenca media (0 a 255) ate aqui: a tela nao mudou
TIPOS = ("gameplay", "menu", "loading", "espera", "area_de_trabalho", "cutscene", "outro")
SEM_JOGO = ("menu", "loading", "espera", "area_de_trabalho")
SEGUNDOS_POR_MOSAICO = 8  # estimativa de quanto o Claude demora para olhar um mosaico
FONTES = ("C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def _fonte():
    for f in FONTES:
        if Path(f).exists():
            return f
    return None


def _filtro_area(camera, gameplay) -> str:
    """Filtro que deixa so a area do jogo (gameplay_area recortada, ou a camera pintada de preto)."""
    partes = []
    if gameplay:
        x, y, w, h = gameplay
        partes.append(f"crop=iw*{w:.4f}:ih*{h:.4f}:iw*{x:.4f}:ih*{y:.4f}")
    elif camera:
        x, y, w, h = camera
        partes.append(f"drawbox=x=iw*{x:.4f}:y=ih*{y:.4f}:w=iw*{w:.4f}:h=ih*{h:.4f}:color=black:t=fill")
    return ",".join(partes + [""])


def _ffmpeg(*args, cwd=None):
    cmd = [achar_programa("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error", "-y", *map(str, args)]
    return subprocess.run(cmd, capture_output=True, creationflags=SEM_JANELA, cwd=cwd)


def _numerados(pasta: Path, nome: str) -> str:
    """O caminho para o ffmpeg numerar os arquivos: um "%" no nome da live ("Zerei 100%") nao pode virar numeracao."""
    return str(pasta).replace("%", "%%") + "/" + nome


def grupos(numeros: list, cinza=None, maximo: int = MAX_MINIATURAS) -> list:
    """Junta as miniaturas seguidas e quase iguais: [[5, 6, 7], [20], ...] (a primeira de cada grupo e a que o Claude
    ve). cinza = as miniaturas em tamanho minusculo (numpy), ou None = nao compara. Mais grupos que o maximo: ficam os
    mais compridos; os de uma miniatura so entram espalhados pela live, ate completar."""
    import numpy as np

    out = []
    for n in numeros:
        igual = False
        if out and cinza is not None and n == out[-1][-1] + 1 and n < len(cinza):
            igual = np.abs(cinza[n].astype(np.int16) - cinza[out[-1][0]].astype(np.int16)).mean() <= QUASE_IGUAL
        if igual:
            out[-1].append(n)
        else:
            out.append([n])
    if len(out) <= maximo:
        return out
    longos = sorted((g for g in out if len(g) > 1), key=lambda g: (-len(g), g[0]))[:maximo]
    soltos, vagas = [g for g in out if len(g) == 1], maximo - len(longos)
    if vagas:
        longos += [soltos[k * len(soltos) // vagas] for k in range(min(vagas, len(soltos)))]
    return sorted(longos)


def montar(escolhidas: Path, destino: Path, numero: str):
    """Junta as fotos (escolhidas\\000001.jpg...) em mosaicos 4x4 (destino\\mosaico_001.jpg...), com o numero de cada uma
    escrito. numero = a conta do ffmpeg para o numero da foto n (que comeca do 0)."""
    entrada = ("-framerate", "1", "-i", _numerados(escolhidas, "%06d.jpg"))
    saida = ("-q:v", "4", _numerados(destino, "mosaico_%03d.jpg"))
    fonte_txt, r = _fonte(), None
    if fonte_txt:
        fonte_esc = fonte_txt.replace(":", "\\:")
        texto = (f"drawtext=fontfile='{fonte_esc}':text='%{{eif\\:{numero}\\:d}}':x=6:y=6:fontsize=28:"
                 "fontcolor=yellow:box=1:boxcolor=black@0.7,")  # fmt: skip
        r = _ffmpeg(*entrada, "-vf", f"{texto}tile=4x4", *saida)
    if r is None or r.returncode != 0:  # sem o texto (fonte com problema): tenta de novo
        r = _ffmpeg(*entrada, "-vf", "tile=4x4", *saida)
    if r.returncode != 0:
        raise RuntimeError("não consegui montar os mosaicos: " + r.stderr.decode("utf-8", "ignore")[-300:])


def gerar_mosaicos(fonte: Path, pasta_analise: Path, duracao: float, sem_certeza, camera=None, gameplay=None,
                   etapa=(1, 1)) -> list:  # fmt: skip
    """Cria os mosaicos so com o que precisa ser olhado (lidos do proxy, rapido).
    Devolve [(arquivo, [os tempos que cada miniatura representa])]."""
    import numpy as np

    n_mini = max(1, math.ceil(duracao / A_CADA - 0.01))
    numeros = [n for n in range(n_mini) if sem_certeza(n * A_CADA, (n + 1) * A_CADA)]
    pasta = Path(pasta_analise) / "mosaicos"
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in pasta.glob("mosaico_*.jpg"):
        velho.unlink(missing_ok=True)
    if not numeros:
        return []
    soltas, escolhidas = pasta / "miniaturas", pasta / "escolhidas"
    for p in (soltas, escolhidas):
        shutil.rmtree(p, ignore_errors=True)
        p.mkdir(exist_ok=True)
        for velho in p.iterdir():  # a pasta estava presa (antivirus, Explorer): pelo menos os arquivos de antes saem
            velho.unlink(missing_ok=True)
    try:
        r = _ffmpeg("-i", fonte, "-an", "-filter_complex",
                    f"[0:v]fps=1/{A_CADA},{_filtro_area(camera, gameplay)}split[a][b];[a]scale=320:180[mini];"
                    f"[b]scale={LARGURA_CINZA}:{ALTURA_CINZA},format=gray[cinza]",
                    "-map", "[mini]", "-q:v", "3", _numerados(soltas, "%06d.jpg"),
                    "-map", "[cinza]", "-f", "rawvideo", soltas / "cinza.raw")  # fmt: skip
        if r.returncode != 0:
            raise RuntimeError("não consegui montar os mosaicos: " + r.stderr.decode("utf-8", "ignore")[-300:])
        cinza = np.fromfile(soltas / "cinza.raw", dtype=np.uint8)
        cinza = cinza[: len(cinza) // (LARGURA_CINZA * ALTURA_CINZA) * (LARGURA_CINZA * ALTURA_CINZA)]
        cinza = cinza.reshape(-1, LARGURA_CINZA * ALTURA_CINZA)
        feitos = grupos([n for n in numeros if (soltas / f"{n + 1:06d}.jpg").exists()], cinza)
        if not feitos:
            return []
        for k, g in enumerate(feitos, 1):
            trocar_arquivo(soltas / f"{g[0] + 1:06d}.jpg", escolhidas / f"{k:06d}.jpg")
        montar(escolhidas, pasta, "mod(n\\,16)+1")
    finally:
        for p in (soltas, escolhidas):
            shutil.rmtree(p, ignore_errors=True)
    tempos = [[n * A_CADA for n in g] for g in feitos]
    arquivos = sorted(pasta.glob("mosaico_*.jpg"))
    progresso(*etapa, "Mosaicos para o Claude", 1.0)
    return [(arq, tempos[k * POR_MOSAICO : (k + 1) * POR_MOSAICO]) for k, arq in enumerate(arquivos)]


def pedido(mosaicos: list) -> str:
    """Texto do pedido. mosaicos = [(arquivo, tempos das miniaturas)]; o numero do mosaico e o do nome do arquivo."""
    linhas = [f"- mosaico {_numero(arq)} ({len(tempos)} miniaturas): {arq}" for arq, tempos in mosaicos]
    return (
        "Você vai olhar mosaicos de uma live de gameplay do canal FamosoZora. Cada mosaico tem até 16 miniaturas da "
        "TELA DO JOGO (a câmera foi tirada), em 4 linhas de 4, da esquerda para a direita e de cima para baixo "
        "(a 1ª é a do canto de cima à esquerda; quando dá, o número está escrito em amarelo). Cada miniatura é de um "
        "momento diferente da live.\n\nAbra TODOS os arquivos de uma vez, com a ferramenta Read, e diga só quais "
        "miniaturas NÃO são jogo. Tipos: menu (menu do jogo, inventário, configurações), loading (tela de carregamento "
        "ou preta), espera (tela de 'já volto', lobby parado, fila), area_de_trabalho (Windows, navegador, outro "
        "programa). Jogando, andando, lutando ou cena da história do jogo: não coloque na resposta.\n\n"
        "Arquivos:\n" + "\n".join(linhas) + "\n\n"
        "Responda SÓ com um JSON, numa linha, juntando as miniaturas do mesmo mosaico e do mesmo tipo: "
        '{"cenas":[{"mosaico":3,"miniaturas":[5,6],"tipo":"menu","confianca":"alta"}]} '
        '(confianca: alta, media ou baixa; tudo é jogo: {"cenas":[]}).'
    )


def _numero(arq) -> int:
    return int(Path(arq).stem.split("_")[-1])


def _mosaico(c: dict) -> int:
    """O numero do mosaico da resposta: 3, "3", "mosaico 3" ou "mosaico_003.jpg"."""
    return int(re.search(r"\d+", str(c["mosaico"])).group())


def validar(dados) -> list:
    if not isinstance(dados, dict) or not isinstance(dados.get("cenas"), list):
        return ['falta a lista "cenas"']
    erros = []
    for k, c in enumerate(dados["cenas"], 1):
        if not isinstance(c, dict) or str(c.get("tipo", "")).lower() not in TIPOS:
            erros.append(f"cena {k}: tipo inválido ({c.get('tipo') if isinstance(c, dict) else c})")
            continue
        try:
            if "tempo" in c:
                ler_tempo(c["tempo"])
            else:
                _mosaico(c)
                if not isinstance(c["miniaturas"], list) or not [int(m) for m in c["miniaturas"]]:
                    raise ValueError
        except (KeyError, TypeError, ValueError, AttributeError):
            erros.append(f'cena {k}: precisa de "mosaico" (o número) e "miniaturas" (a lista de números)')
    return erros


def _cenas_da_resposta(resposta: dict, mosaicos: list) -> list:
    """[{"tempo", "tipo", "confianca"}], uma por miniatura de 10 s (o grupo inteiro recebe a resposta da primeira)."""
    por_numero, out = {_numero(arq): tempos for arq, tempos in mosaicos}, []
    for c in resposta.get("cenas") or []:
        try:
            if "tempo" in c:
                tempos = [ler_tempo(c["tempo"])]
            else:
                do_mosaico = por_numero[_mosaico(c)]
                tempos = [t for m in c["miniaturas"] if 1 <= int(m) <= len(do_mosaico) for t in do_mosaico[int(m) - 1]]
        except (KeyError, TypeError, ValueError):
            continue
        conf = str(c.get("confianca", "media")).lower()
        conf = conf if conf in ("alta", "media", "baixa") else "media"
        out += [{"tempo": t, "tipo": str(c.get("tipo", "outro")).lower(), "confianca": conf} for t in tempos]
    return out


def classificar(video: Path, fonte: Path, pasta_analise: Path, duracao: float, sem_certeza, camera=None,
                gameplay=None, cancelar_evento=None, avisar=print, etapa=(1, 1), pedir=None) -> dict:  # fmt: skip
    """Classifica as cenas incertas com o Claude (ou le do cache). pedir = funcao de teste no lugar do Claude.
    Devolve {"cenas": [...], "aviso": texto ou ""}. Modelo: "modelo_cenas" do config.json (MODELO)."""
    from nucleo import claude_local

    arq = Path(pasta_analise) / "cenas.json"
    ajustes = {"camera": camera, "jogo": gameplay}
    pronto = cache_valido(arq, video, VERSAO, ajustes)
    if pronto:
        return pronto
    if pedir is None and not claude_local.disponivel():
        return {"cenas": [], "aviso": "Claude Code não encontrado: a análise das cenas (menu, loading...) foi pulada."}
    try:
        mosaicos = gerar_mosaicos(fonte, pasta_analise, duracao, sem_certeza, camera, gameplay, etapa=etapa)
    except (OSError, RuntimeError, ValueError) as e:  # nao derruba a leitura da conversa, que roda junto
        return {"cenas": [], "aviso": f"Não consegui montar as imagens para o Claude olhar ({e}). Segui sem essa parte."}
    cenas, guardadas = [], Path(pasta_analise) / "cenas_respostas.json"
    if mosaicos:
        from shorts.conversa import Conversa

        avisar(f"O Claude vai olhar {len(mosaicos)} mosaico(s).")
        cfg = carregar_config()
        info = Path(video).stat()
        quais = hashlib.sha1(json.dumps([t for _, t in mosaicos]).encode()).hexdigest()  # mudou a miniatura: pede de novo
        conversa = Conversa(guardadas, cfg, cancelar_evento, avisar,
                            {**ajustes, "video": [info.st_size, int(info.st_mtime)], "olhar": VERSAO_PEDIDO, "quais": quais},
                            str(cfg.get("modelo_cenas") or MODELO),
                            {"ler_pasta": Path(pasta_analise) / "mosaicos"})  # fmt: skip
        for k in range(0, len(mosaicos), MOSAICOS_POR_PEDIDO):
            parte = mosaicos[k : k + MOSAICOS_POR_PEDIDO]
            try:
                resposta = pedir(pedido(parte), validar) if pedir else conversa.pedir("cenas", pedido(parte), validar)
            except (claude_local.Cancelado, claude_local.ErroParar):  # sem login ou sem limite: a analise para e avisa
                raise
            except Exception as e:
                return {"cenas": cenas, "aviso": f"O Claude não conseguiu olhar as cenas ({e}). Segui sem essa parte."}
            cenas += _cenas_da_resposta(resposta, parte)
            progresso(*etapa, "O Claude olhando as cenas", min(1.0, (k + len(parte)) / len(mosaicos)))
    cenas.sort(key=lambda c: c["tempo"])
    dados = {"cenas": cenas, "aviso": ""}
    gravar_cache(arq, video, VERSAO, dados, ajustes)
    guardadas.unlink(missing_ok=True)
    return {"versao": VERSAO, **dados}


def sem_jogo(cenas: list) -> list:
    """[(inicio, fim, confianca)] das cenas que NAO sao jogo (cada miniatura vale 10 s)."""
    return [(c["tempo"], c["tempo"] + A_CADA, c["confianca"]) for c in cenas if c["tipo"] in SEM_JOGO]
