# O PROPRIO STUDIO nas telas novas (1.30.0): o que ate a 1.29.0 so existia no Studio de antes. Atualizar sem sair da
# tela, escolher a pasta de trabalho (tambem na primeira vez), pessoas e cores da legenda, marcar a camera e o jogo do
# Short, as regras dos cortes automaticos, atualizar as dependencias (modo desenvolvedor) e reportar um bug.
# A tela fica em web/programa.js. As acoes que mudam ajustes comecam com "config_": a ponte de automacao nao as faz.
import base64
import subprocess
import tempfile
import threading
import webbrowser
from pathlib import Path

from interface_web import acoes
from interface_web.acoes import Aviso
from nucleo.comum import FERRAMENTAS, PASTA_APP, ler_ajustes, salvar_ajustes
from nucleo.registro import registrar

ATUALIZAR = "Atualizar o Studio"
BAT_DEV = PASTA_APP / "Studio (modo desenvolvedor).bat"
ALTURA_CAMERA = 600  # padrao do canal: camera 1080x600 em cima, jogo 1080x1320 embaixo
LARG, ALT = 1080, 1920
# as cores sugeridas para cada pessoa (as mesmas de sempre: claras, dao para ler com a borda preta da legenda)
CORES = ["#FFFFFF", "#8CE6FF", "#FF96C8", "#96FF9B", "#FFB46E", "#C8A0FF", "#5AB4FF", "#FF6464"]

_quadro = {}  # o video que esta sendo marcado: {"video", "src_w", "src_h", "instante"}


# ------------------------------------------------------------------ fechar e abrir de novo
def fechar_janela(espera: float = 1.0):
    """Fecha a janela daqui a pouco, sem perguntar de novo (a tela ja perguntou)."""
    janela = acoes.JANELA["webview"]
    if janela is not None:
        acoes.JANELA["pode_fechar"] = True
        threading.Timer(espera, janela.destroy).start()


def reabrir():
    """Abre o Studio de novo e fecha este (pasta de trabalho nova, codigo novo)."""
    pyw = acoes.PY.with_name("pythonw.exe") if acoes.PY.with_name("pythonw.exe").exists() else acoes.PY
    subprocess.Popen([str(pyw), str(FERRAMENTAS / "main.py")], cwd=str(FERRAMENTAS), creationflags=acoes.SEM_JANELA)
    fechar_janela(0.5)


# ------------------------------------------------------------------ atualizar
def _baixar_e_instalar(t):
    """App instalado: baixa o instalador (com a %), abre ele e fecha o Studio."""
    from nucleo import atualizacao

    t.escrever("Procurando a versão nova...")
    r = atualizacao.buscar_release()
    if not r or not r.get("url_instalador"):
        raise RuntimeError("Não achei o instalador da versão nova no GitHub. Tente pela página do download.")
    ultimo = [-1]

    def andou(feito, total):
        if t.cancelar.is_set():
            raise RuntimeError("Atualização cancelada.")
        pct = int(feito * 100 / total) if total else 0
        if pct != ultimo[0]:
            ultimo[0] = pct
            t.escrever(f"Baixando a versão {r['versao']} {pct}%")

    arq = atualizacao.baixar_instalador(r, andou)
    acoes.parar_para_fechar(menos=t.id)
    try:
        atualizacao.abrir_instalador(arq)
    except Exception:
        acoes.desistiu_de_fechar()
        raise
    t.aviso_final = "O instalador abriu. O Studio vai fechar para ele trocar os arquivos."
    fechar_janela(1.5)


def _baixar_codigo(t):
    """Modo desenvolvedor: git pull da main (so avanca, nunca mistura) e abre o Studio de novo."""
    from nucleo import atualizacao

    t.escrever("Baixando o código novo do GitHub...")
    erro = atualizacao.baixar_codigo()
    if erro:
        raise RuntimeError(erro)
    acoes.parar_para_fechar(menos=t.id)
    try:
        reabrir()
    except Exception:
        acoes.desistiu_de_fechar()
        raise


def atualizar() -> dict:
    from nucleo.comum import APP_INSTALADO

    if any(t["nome"] == ATUALIZAR and t["situacao"] == "rodando" for t in acoes.tarefas()):
        raise Aviso("A atualização já está rodando.")
    return {"tarefa": acoes.rodar_funcao(ATUALIZAR, _baixar_e_instalar if APP_INSTALADO else _baixar_codigo).id}


def pagina_do_download() -> dict:
    from nucleo.comum import REPO_URL

    webbrowser.open(REPO_URL + "/releases/latest")
    return {}


# ------------------------------------------------------------------ primeira vez e pasta de trabalho
def primeira_vez() -> dict | None:
    """O que perguntar ao abrir: {"pasta"} na primeira vez, {"gpu": True} se tem placa NVIDIA ainda desligada."""
    from nucleo.comum import APP_INSTALADO, DADOS_APP, PASTA_CANAL
    from nucleo.video import tem_placa_nvidia

    ajustes = ler_ajustes()
    if not ajustes.get("pasta_trabalho"):
        return {"pasta": str(PASTA_CANAL)}
    if APP_INSTALADO and not ajustes.get("perguntou_gpu") and tem_placa_nvidia():
        if not any((DADOS_APP / "gpu" / "nvidia").glob("*/bin/*.dll")):
            return {"gpu": True}
    return None


def usar_pasta_padrao() -> dict:
    from nucleo.comum import PASTA_CANAL, preparar_pasta_trabalho

    salvar_ajustes({"pasta_trabalho": str(PASTA_CANAL)})
    preparar_pasta_trabalho()
    return {}


def mudar_pasta() -> dict:
    """Escolhe outra pasta de trabalho. O Studio abre de novo, ja nela (os videos de antes ficam onde estao)."""
    from nucleo.comum import PASTA_CANAL

    if acoes.rodando_alguma():
        raise Aviso("Tem tarefa rodando. Espere terminar (ou pare em Rodando agora) antes de trocar a pasta.")
    nova = acoes.escolher_pasta()
    if nova is None:
        return {"mudou": False}
    if nova == PASTA_CANAL and ler_ajustes().get("pasta_trabalho"):
        return {"mudou": False, "texto": "Já é essa a pasta de trabalho."}
    salvar_ajustes({"pasta_trabalho": str(nova)})
    reabrir()
    return {"mudou": True, "texto": "Pasta trocada. O Studio vai abrir de novo."}


# ------------------------------------------------------------------ pessoas e cores da legenda
def pessoas_da_tela() -> dict:
    from shorts import pessoas

    lista = [{**p, "dificil": pessoas.dificil_de_ler(p["cor"])} for p in pessoas.ler_pessoas()]
    return {"pessoas": lista, "cores": CORES}


def mudar_pessoa(dados: dict) -> dict:
    from shorts import pessoas

    op, nome = str(dados.get("op") or ""), str(dados.get("nome") or "")
    try:
        if op == "adicionar":
            pessoas.adicionar(nome, str(dados.get("cor") or CORES[1]))
        elif op == "renomear":
            pessoas.renomear(nome, str(dados.get("novo") or ""))
        elif op == "cor":
            pessoas.mudar_cor(nome, str(dados.get("cor") or ""))
        elif op == "padrao":
            pessoas.definir_padrao(nome)
        elif op == "excluir":
            pessoas.excluir(nome)
        else:
            raise Aviso("Esse botão não existe.")
    except ValueError as e:
        raise Aviso(str(e)) from None
    return pessoas_da_tela()


# ------------------------------------------------------------------ marcar a camera e o jogo (formato do Short)
def _ffmpeg_quadro(filtro: list) -> str:
    """Um quadro do video que esta sendo marcado, com o filtro pedido, pronto para a tela (imagem em texto)."""
    from nucleo.video import SEM_JANELA, achar_programa

    with tempfile.TemporaryDirectory(prefix="famosozora_camera_") as pasta:
        saida = Path(pasta) / "quadro.jpg"
        r = subprocess.run([achar_programa("ffmpeg"), "-v", "error", "-y", "-ss", f"{_quadro['instante']:.2f}", "-i",
                            _quadro["video"], "-frames:v", "1", *filtro, "-q:v", "3", str(saida)], capture_output=True,
                           text=True, errors="replace", creationflags=SEM_JANELA)  # fmt: skip
        if r.returncode != 0 or not saida.exists():
            registrar(f"marcar a câmera: {r.stderr[-400:]}")
            raise Aviso("Não consegui tirar a imagem desse vídeo. Tente com outro.")
        return "data:image/jpeg;base64," + base64.b64encode(saida.read_bytes()).decode("ascii")


def camera_abrir(video: str = "") -> dict:
    """Tira um quadro do video (o pedido, ou um que o dono escolhe) para marcar em cima."""
    from nucleo.comum import carregar_config
    from nucleo.video import dimensoes_video, duracao_video

    if not video:
        escolhidos = acoes.escolher_arquivos("Escolha um vídeo com a câmera aparecendo", "video", False)
        if not escolhidos:
            return {"cancelou": True}
        video = escolhidos[0]
    try:
        largura, altura = dimensoes_video(Path(video))
        dur = duracao_video(Path(video))
    except Exception as e:
        registrar("marcar a câmera: não li o vídeo", e)
        raise Aviso("Não consegui abrir esse vídeo.") from None
    _quadro.clear()
    _quadro.update(video=str(video), src_w=largura, src_h=altura, instante=dur * 0.3 if dur > 0 else 10)
    cfg = carregar_config()
    return {"imagem": _ffmpeg_quadro(["-vf", "scale=1280:-2"]), "largura": largura, "altura": altura,
            "nome": Path(video).name, "formato_camera": LARG / ALTURA_CAMERA, "formato_jogo": LARG / (ALT - ALTURA_CAMERA),
            "camera": cfg.get("camera_area"), "jogo": cfg.get("gameplay_area")}  # fmt: skip


def _area(valor, obrigatoria: bool):
    """[x, y, largura, altura] em fracoes do quadro (0 a 1), conferido."""
    if valor is None and not obrigatoria:
        return None
    try:
        x, y, w, h = (round(float(v), 5) for v in valor)
    except (TypeError, ValueError):
        raise Aviso("Marque o retângulo antes de confirmar.") from None
    if w < 0.02 or h < 0.02 or x < 0 or y < 0 or x + w > 1.001 or y + h > 1.001:
        raise Aviso("O retângulo ficou pequeno demais ou para fora da imagem. Marque de novo.")
    return [x, y, w, h]


def camera(dados: dict, salvar: bool) -> dict:
    """A previa do Short com as areas marcadas; salvar=True grava (vale para os proximos Shorts)."""
    from nucleo.comum import carregar_config, salvar_config
    from nucleo.video import filtro_layout

    areas = {"layout": "camera", "camera_area": _area(dados.get("camera"), True),
             "gameplay_area": _area(dados.get("jogo"), False), "altura_camera": ALTURA_CAMERA}  # fmt: skip
    if salvar:
        salvar_config(areas)
        return {"texto": "Câmera salva. Os próximos Shorts já saem assim."}
    if not _quadro:
        raise Aviso("Escolha o vídeo de novo.")
    cfg = {**carregar_config(), **areas}
    filtro = filtro_layout(cfg, _quadro["src_w"], _quadro["src_h"], LARG, ALT) + ",scale=405:720[v]"
    return {"imagem": _ffmpeg_quadro(["-filter_complex", filtro, "-map", "[v]"])}


# ------------------------------------------------------------------ regras dos cortes automaticos
def regras() -> dict:
    from autoedit import predefinicoes, versoes

    tipos = []
    for tipo in predefinicoes.TIPOS:
        r = predefinicoes.da(tipo)
        campos = [{"chave": c, "texto": t, "liga": conv is bool, "valor": r.get(c)}
                  for c, t, conv in predefinicoes.CAMPOS]  # fmt: skip
        tipos.append({"tipo": tipo, "nome": r["nome"], "campos": campos})
    from nucleo.comum import carregar_config

    return {"tipos": tipos, "versoes": [[c, n] for c, n in versoes.VERSOES],
            "versao": carregar_config().get("autoedit_versao_padrao") or versoes.PADRAO,
            "serie_modo": carregar_config().get("serie_modo") or "marcar"}  # fmt: skip


def salvar_regras(tipo: str, novas: dict, voltar: bool = False) -> dict:
    from autoedit import predefinicoes

    if tipo not in predefinicoes.TIPOS:
        raise Aviso("Esse tipo não existe.")
    if voltar:
        predefinicoes.voltar_ao_padrao(tipo)
        return regras()
    limpo, erros = predefinicoes.validar(novas, tipo)
    if erros:
        raise Aviso("\n".join(erros))
    predefinicoes.salvar(tipo, limpo)
    return regras()


def versao_padrao(codigo: str) -> dict:
    from autoedit import versoes
    from nucleo.comum import salvar_config

    if codigo not in dict(versoes.VERSOES):
        raise Aviso("Essa versão não existe.")
    salvar_config({"autoedit_versao_padrao": codigo})
    return {}


def dependencias() -> dict:
    if not BAT_DEV.exists():
        raise Aviso("Isso é só do modo desenvolvedor.")
    subprocess.Popen(["cmd", "/c", "start", "", str(BAT_DEV), "instalar"], cwd=str(PASTA_APP))
    return {}


# ------------------------------------------------------------------ reportar um bug
def _contexto(dados: dict) -> dict:
    """O que estava na tela quando o bug aconteceu (a tela manda; aqui so confere o tamanho)."""
    saida = {}
    for chave, valor in list((dados.get("contexto") or {}).items())[:12]:
        saida[str(chave)[:60]] = [str(v)[:200] for v in valor[:10]] if isinstance(valor, list) else str(valor)[:200]
    saida["Rodando agora"] = [f"{t['nome']}: {t['frase']}" for t in acoes.tarefas() if t["situacao"] == "rodando"]
    saida["Parou com erro"] = [f"{t['nome']}: {t['erro']}" for t in acoes.tarefas() if t["situacao"] == "erro"][:5]
    return saida


def reportar_bug(dados: dict) -> dict:
    from nucleo import relato_bug

    descricao = str(dados.get("descricao") or "").strip()
    if not descricao:
        raise Aviso("Escreva o que aconteceu antes de enviar.")
    relato_bug.trilha.clear()
    relato_bug.trilha.extend((str(h)[:8], str(a)[:160]) for h, a in (dados.get("cliques") or [])[-40:])
    relato_bug.erros_recentes.clear()
    relato_bug.erros_recentes.extend((str(h)[:8], str(e)[-4000:]) for h, e in (dados.get("erros") or [])[-5:])
    contexto, com_log = _contexto(dados), bool(dados.get("log", True))
    guardado = relato_bug.salvar(
        relato_bug.titulo_do_relato(descricao), relato_bug.montar_texto(descricao, contexto, com_log)
    )
    webbrowser.open(relato_bug.endereco_que_cabe(descricao, contexto, com_log))
    return {"arquivo": str(guardado or "")}


def executar(acao: str, dados: dict) -> dict | None:
    if acao == "atualizar":
        return atualizar()
    if acao == "atualizar_pagina":
        return pagina_do_download()
    if acao == "primeira_vez":
        return {"perguntar": primeira_vez()}
    if acao == "config_pasta_padrao":
        return usar_pasta_padrao()
    if acao == "config_mudar_pasta":
        return mudar_pasta()
    if acao == "config_gpu_perguntou":
        salvar_ajustes({"perguntou_gpu": True})
        return {}
    if acao == "pessoas":
        return pessoas_da_tela()
    if acao == "config_pessoa":
        return mudar_pessoa(dados)
    if acao == "camera_abrir":
        return camera_abrir(str(dados.get("video") or ""))
    if acao == "camera_previa":
        return camera(dados, salvar=False)
    if acao == "config_camera":
        return camera(dados, salvar=True)
    if acao == "regras":
        return regras()
    if acao == "config_regras":
        return salvar_regras(str(dados.get("tipo") or ""), dados.get("regras") or {}, bool(dados.get("voltar")))
    if acao == "config_versao_padrao":
        return versao_padrao(str(dados.get("versao") or ""))
    if acao == "config_dependencias":
        return dependencias()
    if acao == "reportar_bug":
        return reportar_bug(dados)
    return None
