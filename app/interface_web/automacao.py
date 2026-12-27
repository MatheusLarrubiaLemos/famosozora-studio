# PONTE PARA O CLAUDE (Cowork, Claude Code ou qualquer automacao): o Studio faz as tarefas por ARQUIVOS, sem
# ninguem precisar clicar na tela. Enquanto o Studio esta aberto, ele olha a pasta "automacao" dentro da pasta de
# trabalho:
#   automacao\pedidos\<qualquer nome>.json   o Claude escreve {"acao": "...", "dados": {...}}
#   automacao\respostas\<mesmo nome>.json    o Studio responde (ok, tarefa, aviso, erros...)
#   automacao\estado.json                    retrato de tudo (projetos, etapas, tarefas rodando), a cada 3 s
#   automacao\para_o_claude\                 pedidos prontos (cortes, edicao) para o Claude ler
#   automacao\LEIA-ME PARA O CLAUDE.md       o manual (gravado de novo toda vez que o Studio abre)
# As acoes sao as mesmas dos botoes (interface_web/acoes.executar), mas so as da lista PERMITIDAS (a tabela do manual):
# as que abrem janela do Windows, apagam coisas, mudam configuracao ou postam nas redes ficam com a pessoa. Mais as
# proprias da automacao: juntar uma pasta inteira, gravar os cortes/edicao que o Claude escolheu e publicar sem a janela
# de revisao. Detalhes em docs/AUTOMACAO.md.
import threading
import time
from datetime import datetime
from pathlib import Path

from nucleo.comum import (
    PASTA_APP,
    PASTA_CANAL,
    PASTA_SHORTS,
    PASTA_VIDEOS,
    gravar_json,
    ler_json,
    nome_de_pasta,
    trocar_arquivo,
)
from nucleo.registro import registrar

PASTA = PASTA_CANAL / "automacao"
PEDIDOS = PASTA / "pedidos"
RESPOSTAS = PASTA / "respostas"
PARA_O_CLAUDE = PASTA / "para_o_claude"
ESTADO = PASTA / "estado.json"
LEIA_ME = PASTA / "LEIA-ME PARA O CLAUDE.md"
# o manual: no app instalado os guias ficam na raiz do app; no modo desenvolvedor, na pasta docs
MANUAIS = (PASTA_APP / "AUTOMACAO.md", PASTA_APP / "docs" / "AUTOMACAO.md")

INTERVALO = 1.0  # segundos entre uma olhada e outra na pasta de pedidos
ESTADO_A_CADA = 3.0  # segundos entre um estado.json e outro
ESPERAR_JSON = 10.0  # pedido com JSON quebrado: espera este tanto (pode estar sendo gravado) antes de recusar
GUARDAR_RESPOSTAS = 200  # respostas mais antigas que isso vao embora (sao so textinhos)

# So estas passam pela ponte: e a tabela "Todas as acoes" do docs/AUTOMACAO.md (um teste confere que as duas dizem o
# mesmo). Botao novo na tela NAO entra sozinho: antes entrava, e a ponte podia postar no Reels e no TikTok e apagar o
# login do robo sem ninguem confirmar.
PERMITIDAS = {
    "estado", "videos_da_pasta", "juntar", "transcrever_videos", "transcrever", "transcrever_longo", "transcrever_tudo",
    "medir_transcricao", "analisar", "pedido_cortes", "salvar_cortes", "cortes", "gerar", "renderizar", "renderizar_do_zero", "montagem_abrir",
    "montagem_mudar", "pedido_edicao",
    "salvar_edicao", "melhores_momentos_serie", "retrospectiva_do_ano", "serie_abrir", "serie_mudar", "serie_checklist",
    "serie_pasta", "serie_nova", "serie_analisar", "serie_perfil", "serie_duracoes", "serie_escolher", "serie_retencao",
    "serie_aprender", "escolher_versao", "gerar_episodio", "previa_episodio", "link", "publicar", "publicar_confirmar",
    "episodio_revisar", "episodio_mudar", "episodio_desfazer", "episodio_recapitular",
    "fila", "relacionados", "relacionado_pedir", "relacionado_alvo", "relacionado_feito", "relacionado_dispensar",
    "escolha_ver", "escolha_trocar", "escolha_sugestoes", "efeitos", "efeito_ver", "sons", "estoque", "canal",
    "canal_video", "canal_aprendido", "aprender_tecnicas", "canal_atualizar", "canal_correcoes", "jogos", "jogos_guardar", "embalagem_pedir", "conferir_medir", "conferir_ver",
    "embalagem_ver", "embalagem_usar", "live_pedir", "live_ver", "acabamento", "tarefa", "parar",
    "responder", "dispensar", "automatico_estado", "automatico_pausar", "automatico_continuar", "automatico_diario", "novo_video_opcoes",
    "novo_video_serie", "novo_video_preparar",
}  # fmt: skip

_vigia = {"linha": None, "parar": None}


# ------------------------------------------------------------------ caminhos
def relativo(caminho) -> str:
    """O caminho a partir da pasta de trabalho (o Cowork ve a pasta com outro endereco: assim serve para os dois)."""
    try:
        return Path(caminho).resolve().relative_to(PASTA_CANAL.resolve()).as_posix()
    except (ValueError, OSError):
        return str(caminho)


def caminho_do_claude(texto: str) -> Path:
    """Caminho que o Claude mandou: absoluto, ou relativo a pasta de trabalho ("videos/live 01.mp4")."""
    texto = str(texto or "").strip().replace("\\", "/")
    p = Path(texto)
    return p if p.is_absolute() or (len(texto) > 1 and texto[1] == ":") else PASTA_CANAL / texto


# ------------------------------------------------------------------ estado.json
def videos_soltos() -> list:
    """Os videos da pasta videos\\ (e das subpastas): o Claude escolhe daqui o que transcrever ou juntar."""
    from nucleo.comum import EXTENSOES_VIDEO, nome_seguro

    if not PASTA_VIDEOS.exists():
        return []
    saida = []
    for arq in sorted(PASTA_VIDEOS.rglob("*")):
        if arq.is_file() and arq.suffix.lower() in EXTENSOES_VIDEO:
            saida.append({"caminho": relativo(arq), "pasta": relativo(arq.parent),
                          "tem_projeto": (PASTA_SHORTS / nome_seguro(arq.stem)).is_dir(),
                          "tamanho_mb": round(arq.stat().st_size / 1e6)})  # fmt: skip
    return saida


def _resumo_projeto(item: dict) -> dict:
    etapas = [
        f"{'[x]' if e['feito'] else ('[>]' if e['vez'] else '[ ]')} {e['nome']}" for e in item.get("etapas") or []
    ]
    return {"nome": item["nome"], "situacao": item.get("situacao", ""), "proximo_passo": item.get("codigo", ""),
            "acao_do_proximo_passo": (item.get("botao") or {}).get("acao", ""), "etapas": etapas,
            "pasta": relativo(PASTA_SHORTS / item["nome"])}  # fmt: skip


def estado() -> dict:
    from interface_web import acoes, dados
    from versao import VERSAO

    return {
        "atualizado_em": datetime.now().isoformat(timespec="seconds"),
        "studio_aberto": True,
        "versao": VERSAO,
        "pasta_de_trabalho": str(PASTA_CANAL),
        "manual": LEIA_ME.name,
        "tarefas": [{k: t[k] for k in ("id", "nome", "projeto", "situacao", "pct", "falta", "frase", "erro",
                                       "pergunta", "aviso", "seguinte")} for t in acoes.tarefas()],  # fmt: skip
        "shorts": [_resumo_projeto(i) for i in dados.lista("shorts")],
        "videos_longos": [_resumo_projeto(i) for i in dados.lista("longos")],
        "videos_soltos": videos_soltos(),
    }


def gravar_estado(aberto: bool = True):
    try:
        e = estado() if aberto else {**(ler_json(ESTADO, {}) or {}), "studio_aberto": False,
                                     "atualizado_em": datetime.now().isoformat(timespec="seconds")}  # fmt: skip
        gravar_json(ESTADO, e, no_disco=False)
    except Exception as erro:  # noqa: BLE001 - o estado nao pode derrubar o Studio
        registrar("automação: não consegui gravar o estado.json", erro)


# ------------------------------------------------------------------ as acoes proprias da automacao
def _projeto(nome: str) -> Path:
    from interface_web.acoes import Aviso

    pasta = PASTA_SHORTS / str(nome or "")
    if not nome_de_pasta(nome) or not pasta.is_dir():
        raise Aviso(f"Projeto não encontrado: {nome!r}. Veja os nomes em estado.json.")
    return pasta


def videos_da_pasta(pasta: Path) -> list:
    """Os videos de uma pasta, na ordem das partes ("01", "02", "#13"... pelo numero, nao pela letra)."""
    from nucleo.comum import EXTENSOES_VIDEO
    from videos_longos.juntar import ordem_natural

    if not pasta.is_dir():
        return []
    return sorted(
        (a for a in pasta.iterdir() if a.is_file() and a.suffix.lower() in EXTENSOES_VIDEO), key=ordem_natural
    )


def juntar(dados: dict) -> dict:
    """Junta as partes de uma live: "pasta" (todos os videos dela, em ordem) ou "partes" (lista, na ordem dada)."""
    from interface_web import extras
    from interface_web.acoes import Aviso
    from nucleo.comum import nome_seguro
    from videos_longos.juntar import nome_das_partes

    if dados.get("pasta"):  # o video ja juntado fica na mesma pasta das partes: nao entra de novo
        partes = [v for v in videos_da_pasta(caminho_do_claude(dados["pasta"])) if "(completa)" not in v.stem]
    else:
        partes = [caminho_do_claude(c) for c in dados.get("partes") or []]
    faltando = [relativo(p) for p in partes if not p.is_file()]
    if faltando:
        raise Aviso("Não achei estes vídeos: " + ", ".join(faltando[:5]))
    if len(partes) < 2:
        raise Aviso('Para juntar, preciso de pelo menos 2 vídeos (na pasta ou na lista "partes").')
    nome = str(dados.get("nome") or "") or nome_das_partes(partes)
    t = extras.juntar([str(p) for p in partes], nome, bool(dados.get("transcrever", True)))
    final = Path(t.args[0])
    return {"tarefa": t.id, "partes": [relativo(p) for p in partes], "video_final": relativo(final),
            "projeto": nome_seguro(final.stem),
            "texto": "Juntando. Quando terminar, a tarefa mostra em \"seguinte\" o id da transcrição (que já analisa)."
            if dados.get("transcrever", True) else "Juntando."}  # fmt: skip


def transcrever_videos(dados: dict) -> dict:
    from interface_web import acoes

    videos = [str(caminho_do_claude(v)) for v in dados.get("videos") or []]
    return {"tarefa": acoes.transcrever_videos(videos, bool(dados.get("longo"))).id}


PASTA_MEDICOES = "automacao/medicoes"  # o resultado da medicao fica na pasta de trabalho, onde o Cowork enxerga


def medir_transcricao(dados: dict) -> dict:
    """Mede a velocidade da transcricao neste PC (nucleo/medir_transcricao.py) como uma tarefa do "Rodando agora".
    Nao mexe em nenhum projeto: o resultado vai para automacao/medicoes/<data>/resultado.json."""
    import re

    from interface_web import acoes

    video = caminho_do_claude(dados.get("video") or "")
    if not str(dados.get("video") or "").strip() or not video.is_file():
        raise acoes.Aviso(f"Não achei o vídeo: {dados.get('video') or '(vazio)'}. Use um caminho de videos_soltos.")
    try:
        minutos = float(dados.get("minutos") or 5)
    except (TypeError, ValueError):
        raise acoes.Aviso("\"minutos\" tem que ser um número (ex.: 5).") from None
    if not 0.5 <= minutos <= 30:
        raise acoes.Aviso("\"minutos\" vai de 0.5 a 30 (cada rodada transcreve esse tanto).")
    modelos = str(dados.get("modelos") or "small,large-v3-turbo").replace(" ", "")
    threads = str(dados.get("threads") or "logicos,fisicos").replace(" ", "")
    if not re.fullmatch(r"[a-z0-9.\-]+(,[a-z0-9.\-]+)*", modelos):
        raise acoes.Aviso("\"modelos\": nomes separados por vírgula (ex.: small,large-v3-turbo).")
    if not re.fullmatch(r"(\d+|fisicos|logicos)(,(\d+|fisicos|logicos))*", threads):
        raise acoes.Aviso("\"threads\": números ou fisicos/logicos, separados por vírgula (ex.: logicos,fisicos).")
    saida = PASTA_CANAL / PASTA_MEDICOES
    t = acoes.rodar_script("nucleo.medir_transcricao", video, "--minutos", f"{minutos:g}", "--modelos", modelos,
                           "--threads", threads, "--saida", saida)  # fmt: skip
    return {"tarefa": t.id, "resultado_em": PASTA_MEDICOES,
            "texto": "Medindo. Cada rodada transcreve o começo do vídeo; quando a tarefa terminar, leia o "
                     "resultado.json da pasta mais nova em " + PASTA_MEDICOES + "."}  # fmt: skip


def pedido_cortes(nome: str) -> dict:
    """Grava o pedido de cortes (regras, diretrizes e formato) para o Claude ler e responder com salvar_cortes."""
    from interface_web.acoes import Aviso, diretrizes
    from nucleo.comum import carregar_config
    from shorts.biblioteca import categorias_com_arquivos
    from shorts.pedido_cortes import pedido_automatico

    pasta = _projeto(nome)
    transcricao = pasta / "transcricao_para_claude.txt"
    if not transcricao.exists():
        raise Aviso('Esse vídeo ainda não foi transcrito. Peça a ação "transcrever" antes.')
    arq_dir = diretrizes()
    texto = pedido_automatico(nome, carregar_config(), categorias_com_arquivos("efeito"),
                              arq_dir.read_text(encoding="utf-8") if arq_dir.exists() else "",
                              f"(está no arquivo {relativo(transcricao)}, dentro da pasta de trabalho: leia o arquivo "
                              "INTEIRO)")  # fmt: skip
    texto += ("\n\n=== COMO ENTREGAR ===\nNão grave o cortes.json direto. Crie um arquivo em automacao/pedidos/ "
              '(ex.: cortes-1.json) com {"acao": "salvar_cortes", "dados": {"p": ' + _json(nome) + ', "cortes": '
              "<o JSON da resposta>}}. O Studio confere e responde em automacao/respostas/ (se tiver erro, ele diz "
              "qual: conserte e mande de novo).\n")  # fmt: skip
    return {"pedido": _gravar_para_o_claude(f"{nome} - cortes.txt", texto), "transcricao": relativo(transcricao)}


def salvar_cortes(nome: str, resposta) -> dict:
    from interface_web.acoes import Aviso
    from nucleo.comum import carregar_config
    from shorts.cortes import limpar_titulos
    from shorts.cortes_com_claude import juntar as juntar_cortes
    from shorts.cortes_com_claude import salvar_cortes as gravar_cortes
    from shorts.cortes_com_claude import validador

    pasta = _projeto(nome)
    duracao = float((ler_json(pasta / "projeto.json", {}) or {}).get("duracao") or 0)
    erros = validador(duracao, carregar_config())(resposta)
    if erros:
        raise Aviso("Os cortes têm problemas: " + "; ".join(erros[:10]))
    cortes = juntar_cortes([resposta])
    limpar_titulos(cortes["cortes"], nome)
    gravar_cortes(pasta, cortes)
    return {
        "texto": f"{len(cortes['cortes'])} cortes gravados. Próximo passo: \"gerar\".",
        "cortes": len(cortes["cortes"]),
    }


def pedido_edicao(nome: str) -> dict:
    """Grava o pedido de edicao do video longo para o Claude ler e responder com salvar_edicao."""
    from interface_web.acoes import Aviso, diretrizes
    from videos_longos.pedido_edicao import info_video, pedido_automatico

    pasta = _projeto(nome)
    transcricao = pasta / "transcricao_para_claude.txt"
    if not transcricao.exists():
        raise Aviso('Essa live ainda não foi transcrita. Peça a ação "transcrever_longo" antes.')
    _, duracao = info_video(pasta)
    arq_dir = diretrizes()
    texto = pedido_automatico(nome, duracao, arq_dir.read_text(encoding="utf-8") if arq_dir.exists() else "",
                              f"(está no arquivo {relativo(transcricao)}, dentro da pasta de trabalho: leia o arquivo "
                              "INTEIRO)")  # fmt: skip
    texto += ("\n\n=== COMO ENTREGAR ===\nNão grave o edicao.json direto. Crie um arquivo em automacao/pedidos/ "
              '(ex.: edicao-1.json) com {"acao": "salvar_edicao", "dados": {"p": ' + _json(nome) + ', "edicao": '
              "<o JSON da resposta>}}. O Studio confere e responde em automacao/respostas/.\n")  # fmt: skip
    return {"pedido": _gravar_para_o_claude(f"{nome} - edicao.txt", texto), "transcricao": relativo(transcricao)}


def salvar_edicao(nome: str, resposta) -> dict:
    from interface_web.acoes import Aviso
    from videos_longos.edicao_com_claude import salvar_edicao as gravar_edicao
    from videos_longos.edicao_com_claude import validador
    from videos_longos.pedido_edicao import info_video, normalizar

    pasta = _projeto(nome)
    _, duracao = info_video(pasta)
    erros = validador(duracao)(resposta)
    if erros:
        raise Aviso("A edição tem problemas: " + "; ".join(erros[:10]))
    dados, _, avisos = normalizar(resposta, duracao)
    mudou = gravar_edicao(pasta, dados)  # as regras da casa: conversa vira sugestao, desfecho fica com a explicacao
    return {"texto": "edicao.json gravado. Próximo passo: \"episodio_revisar\" (o que vai sair) e depois \"gerar_episodio\".",
            "avisos": [*avisos, *mudou]}  # fmt: skip


def escolher_versao(nome: str, versao: str) -> dict:
    """O mesmo que clicar numa versao no editor (Padrao, Enxuto, Melhores momentos...) e salvar: ficam os cortes
    manuais da pessoa + as sugestoes da versao. Depois e so "gerar_episodio"."""
    from autoedit import decidir_serie, trechos
    from autoedit.versoes import NOMES
    from editor.arquivos import ler_edicao_longo
    from interface_web import servidor
    from interface_web.acoes import Aviso

    pasta = _projeto(nome)
    if versao not in NOMES:
        raise Aviso(f"Versão desconhecida: {versao!r}. Use uma destas: {', '.join(NOMES)}.")
    if not (pasta / "analise").is_dir():
        raise Aviso("Essa live ainda não foi analisada. Peça a ação \"analisar\" antes (ou juntar/transcrever_longo, "
                    "que já analisam).")  # fmt: skip
    v = {x["chave"]: x for x in servidor.versoes(pasta)}[versao]
    if v["sugestoes"] is None:
        raise Aviso(f"A versão \"{NOMES[versao]}\" precisa dos melhores momentos da análise, que ainda não existem. "
                    "Peça \"analisar\" de novo e espere terminar.")  # fmt: skip
    atual = ler_edicao_longo(pasta)
    manuais = [t for t in atual.get("trechos") or [] if isinstance(t, dict) and t.get("origem") == "manual"]
    recusados = [t for t in trechos.normalizar(atual.get("trechos")) if t["revisado"] and t["origem"] != "manual"
                 and t["motivo"] in decidir_serie.MOTIVOS]  # fmt: skip
    novas = trechos.mesclar_reanalise(recusados, v["sugestoes"]) if recusados else v["sugestoes"]  # o que ele recusou nao volta
    servidor.salvar(pasta, manuais + [dict(s) for s in novas], atual.get("marcadores") or [], versao)
    minutos = round((v["duracao_final"] or 0) / 60)
    return {"texto": f"Versão \"{NOMES[versao]}\" gravada (o episódio fica com uns {minutos} min). Próximo passo: "
                     "\"gerar_episodio\".", "duracao_final": v["duracao_final"]}  # fmt: skip


def melhores_momentos_serie(dados: dict) -> dict:
    """Melhores momentos de uma SERIE (1.20.0) a partir da pasta da playlist baixada (01 - titulo.mp4, 02 - ...).
    "fazer": "analisar" prepara cada episodio (transcreve, tira o outro, marca o que o Whisper inventou) numa tarefa;
    o andamento fica em automacao/resultados/<projeto>.json. "gerar" renderiza o video pelo roteiro (Fase 6)."""
    from interface_web import acoes
    from interface_web.acoes import Aviso
    from videos_longos import serie_melhores

    pasta = caminho_do_claude(dados.get("pasta") or "")
    if not str(dados.get("pasta") or "").strip() or not pasta.is_dir():
        raise Aviso(f"Não achei a pasta da playlist: {dados.get('pasta') or '(vazio)'}.")
    eps = serie_melhores.episodios_da_pasta(pasta)
    if not eps:
        raise Aviso("Essa pasta não tem vídeos de episódios (01 - título.mp4, 02 - ...).")
    if repetidos := serie_melhores.numeros_repetidos(eps):
        raise Aviso(repetidos)
    serie = str(dados.get("serie") or "").strip() or pasta.name
    fazer = str(dados.get("fazer") or "analisar")
    if fazer == "gerar":  # 1.20.0 (Fase 6): o video pelo roteiro ja analisado
        from videos_longos import roteiro_melhores

        projeto = serie_melhores.pasta_da_serie(serie)
        if not roteiro_melhores.guardado(projeto):
            raise Aviso("Ainda não tem roteiro desta série: rode antes com \"fazer\": \"analisar\".")
        r = _gerar_pelo_roteiro(projeto, dados)
        r["texto"] += (" Com as duas durações prontas, peça para a pessoa assistir e escolher na tela (ou mande a "
                       "escolha dela com \"serie_escolher\")." if dados.get("comparar") else "")  # fmt: skip
        return r
    if fazer != "analisar":
        raise Aviso('"fazer" precisa ser "analisar" ou "gerar".')
    args = [pasta, "--serie", serie]
    if str(dados.get("perfil") or "").strip():
        args += ["--perfil", str(dados["perfil"]).strip()]
    if dados.get("top10") is False:
        args.append("--sem-top10")
    projeto = serie_melhores.pasta_da_serie(serie)
    t = acoes.rodar_script("videos_longos.serie_melhores", *args, projeto=projeto.name)
    return {"tarefa": t.id, "projeto": projeto.name, "episodios": [{"ep": e["ep"], "titulo": e["titulo"],
            "arquivo": e["video"].name} for e in eps],
            "resultado_em": relativo(serie_melhores.PASTA_RESULTADOS / f"{projeto.name}.json"),
            "texto": f"Preparando {len(eps)} episódio(s). Acompanhe a tarefa ou o arquivo de resultado."}  # fmt: skip


def _gerar_pelo_roteiro(projeto: Path, dados: dict) -> dict:
    """Confere o roteiro da serie (ou da retrospectiva) e poe a geracao dos videos para rodar."""
    from interface_web import serie as tela
    from interface_web.acoes import Aviso
    from videos_longos import roteiro_melhores

    r = tela.gerar(projeto.name, bool(dados.get("mesmo_assim")), str(dados.get("so") or ""), bool(dados.get("comparar")))
    if not r["gerando"]:
        erros = [f"{x['texto']}: {x['detalhe']}" for x in r["checklist"] if not x["ok"]]
        raise Aviso("O checklist achou problemas: " + " | ".join(erros) + ". Conserte com \"serie_mudar\" ou mande "
                    "de novo com \"mesmo_assim\": true (conte à pessoa o que ficou).")  # fmt: skip
    return {"tarefa": r["tarefa"], "projeto": projeto.name, "roteiro": relativo(projeto / roteiro_melhores.ARQUIVO),
            "texto": "Gerando pelo roteiro. Acompanhe a tarefa; no fim, o resultado fica em melhores.json na pasta do "
                     "projeto."}  # fmt: skip


def retrospectiva_do_ano(dados: dict) -> dict:
    """A RETROSPECTIVA do ano (1.21.0): "fazer": "lives" lista as lives que estao no PC, com a data e o jogo de cada uma
    (para conferir com o YouTube Studio); "criar" cria o projeto com as escolhidas e comeca a analise; "gerar" confere o
    roteiro e renderiza. Revisar e mudar: as mesmas acoes da serie (serie_abrir, serie_mudar...)."""
    from interface_web import retrospectiva as tela
    from interface_web.acoes import Aviso
    from videos_longos import retrospectiva, roteiro_melhores, serie_melhores

    fazer = str(dados.get("fazer") or "lives")
    if fazer == "gerar":
        projeto = PASTA_SHORTS / str(dados.get("p") or "")
        if not nome_de_pasta(dados.get("p")) or not retrospectiva.e_retrospectiva(projeto):
            raise Aviso('Diga em "p" o nome do projeto da retrospectiva (o "nome" do estado.json).')
        if not roteiro_melhores.guardado(projeto):
            raise Aviso("A análise desta retrospectiva ainda não terminou (veja a tarefa ou o arquivo de resultado).")
        return _gerar_pelo_roteiro(projeto, dados)
    ano = str(dados.get("ano") or datetime.now().year)
    pastas = [str(caminho_do_claude(p)) for p in dados.get("pastas") or []]
    if fazer == "lives":
        r = tela.lives({"ano": ano, "pastas": pastas})
        do_ano = [x for x in r["lives"] if not x["data"] or x["data"].startswith(ano) or not x["data_certa"]]
        return {**r, "lives": [{**x, "arquivo": relativo(x["arquivo"])} for x in do_ano],
                "texto": f"{len(do_ano)} live(s) de {ano} (ou com a data incerta). Confira com a pessoa o jogo e a data das "
                         "que têm data_certa = false antes de mandar \"criar\"."}  # fmt: skip
    if fazer != "criar":
        raise Aviso('"fazer" precisa ser "lives", "criar" ou "gerar".')
    lives = [{**x, "arquivo": str(caminho_do_claude(x["arquivo"])), "data_certa": bool(x.get("data_certa", True))}
             for x in dados.get("lives") or [] if isinstance(x, dict) and x.get("arquivo")]  # fmt: skip
    r = tela.nova({**dados, "ano": ano, "lives": lives})
    return {**r, "resultado_em": relativo(serie_melhores.PASTA_RESULTADOS / f"{r['projeto']}.json"),
            "texto": f"Analisando {len(lives)} live(s): pode demorar horas. Acompanhe a tarefa ou o arquivo de resultado; "
                     "se parar no meio, \"serie_analisar\" continua."}  # fmt: skip


def publicar(dados: dict) -> dict:
    """Publicar sem a janela de revisao: monta o rascunho (como o botao), muda o que veio em "campos" e confirma.
    O pedido de publicacao fica num arquivo (o Studio nao abre o app do Claude nem copia nada)."""
    from interface_web import conferencia, envio, paginas
    from interface_web.acoes import Aviso

    p = str(dados.get("p") or "")
    if dados.get("longo"):
        r = paginas.revisar_longo(p, bool(dados.get("com_shorts", False)))
    else:
        r = paginas.revisar_shorts(p, dados.get("numeros"))
    id_ = r.get("id")
    if not id_:
        raise Aviso(r.get("aviso") or "Nada para publicar nesse projeto.")
    conferindo = conferencia.medir(paginas._revisoes[id_])
    if conferindo:  # a imagem e o som sao medidos antes: confirma depois que a tarefa acabar
        return {"revisao": r, "tarefa": conferindo, "texto": CONFERINDO.format(id_)}
    falta_o_sim = envio.modo() == envio.DIRETO and dados.get("confirmado_pela_pessoa") is not True
    if dados.get("so_rascunho") or falta_o_sim:  # confirma depois com "publicar_confirmar"
        return {"revisao": r, **({"texto": FALTA_O_SIM} if falta_o_sim else {})}
    return publicar_confirmar(id_, dados)


CONFERINDO = ('O Studio está conferindo a imagem e o som antes. Quando a tarefa acabar, veja "conferir_ver" (com "id": "{0}" e o '
              '"item") e peça "publicar_confirmar" com "id": "{0}".')
FALTA_O_SIM = ('O envio direto está ligado: confirmar manda o vídeo para o YouTube na hora. Mostre à pessoa o título e o '
               'horário de cada vídeo, espere o sim dela e peça "publicar_confirmar" com "confirmado_pela_pessoa": true.')  # fmt: skip


def publicar_confirmar(id_: str, dados: dict) -> dict:
    from interface_web import envio, paginas
    from interface_web.acoes import Aviso

    campos, direto = dados.get("campos") or {}, envio.modo() == envio.DIRETO
    if direto and dados.get("confirmado_pela_pessoa") is not True:
        raise Aviso(FALTA_O_SIM)
    if id_ not in paginas._revisoes:
        raise Aviso('Esse rascunho não existe mais (o Studio fechou?). Peça "publicar" de novo.')
    completos = {}
    for item in paginas._retrato_revisao(id_)["itens"]:  # o que o Claude nao mandou fica como o Studio sugeriu
        base = {k: item[k] for k in ("titulo", "horario", "descricao", "tags", "playlist", "thumb")}  # e o "motivo", se vier
        if item["tipo"] == "longo" and item["serie"]["nome"]:
            base["serie"] = item["serie"]
        mudou = (campos or {}).get(item["id"]) or {}
        completos[item["id"]] = {**base, **(mudou if isinstance(mudou, dict) else {})}
    r = paginas.confirmar_revisao(id_, completos, so_arquivo=True, assim_mesmo=dados.get("assim_mesmo") is True)
    if r.get("erros"):
        raise Aviso("Não deu para publicar: " + "; ".join(r["erros"]))
    if r.get("perguntar"):
        raise Aviso("Não publiquei: " + "; ".join(r["perguntar"]) + ' Arrume (o título vai em "campos"; a imagem e o som, '
                    '"conferir_medir"; o motivo de repetir, "motivo" em "campos"). O rascunho continua aberto '
                    f'("publicar_confirmar" com "id": "{id_}") ou, se a pessoa disser que é assim mesmo, mande "assim_mesmo": true.')  # fmt: skip
    if direto:
        return {**r, "texto": "O Studio está enviando direto para o YouTube (privado, com a hora marcada no fim). Não envie "
                              "nada pelo navegador. Acompanhe com \"fila\"."}  # fmt: skip
    return {**r, "texto": "Foi para a fila. Quando a tarefa terminar, o campo \"aviso\" dela diz onde está o pedido "
                          "de publicação (o que fazer no YouTube Studio)."}  # fmt: skip


def relacionado_pedir(dados: dict) -> dict:
    """Ligar o "Video relacionado" dos Shorts pela ponte: so grava o pedido (quem pediu le e faz no YouTube Studio)."""
    from interface_web import paginas

    r = paginas.acao_relacionado("relacionado_pedir", {**dados, "so_arquivo": True})
    return {"quantos": r["quantos"], "pedido": relativo(r["pedido"]),
            "texto": "Leia o pedido e faça só o que ele diz: ele muda apenas o campo \"Vídeo relacionado\" dos Shorts "
                     "que a pessoa aprovou."}  # fmt: skip


def _json(valor) -> str:
    import json

    return json.dumps(valor, ensure_ascii=False)


def _gravar_para_o_claude(nome_arquivo: str, texto: str) -> str:
    PARA_O_CLAUDE.mkdir(parents=True, exist_ok=True)
    arq = PARA_O_CLAUDE / nome_arquivo
    tmp = arq.with_name(arq.name + ".gravando")
    tmp.write_text(texto, encoding="utf-8")
    trocar_arquivo(tmp, arq)
    return relativo(arq)


def executar(acao: str, dados: dict) -> dict:
    """Um pedido da ponte. Devolve {ok, ...} como o /api/acao (Aviso vira {ok: False, aviso})."""
    from interface_web import acoes

    p = str(dados.get("p") or "")
    try:
        if acao not in PERMITIDAS:
            raise acoes.Aviso(f"A ação \"{acao}\" não funciona pela automação. As que funcionam estão na tabela do manual "
                              f"({LEIA_ME.name}). O resto (abrir janela, apagar, mudar configuração, postar nas redes) a "
                              "pessoa faz na tela.")  # fmt: skip
        proprias = {
            "estado": lambda: {"estado": estado()},
            "tarefa": lambda: {"tarefa": acoes.detalhes(str(dados.get("id") or ""))},
            "videos_da_pasta": lambda: {"videos": [relativo(v) for v in videos_da_pasta(caminho_do_claude(
                dados.get("pasta") or "videos"))]},  # fmt: skip
            "juntar": lambda: juntar(dados),
            "transcrever_videos": lambda: transcrever_videos(dados),
            "medir_transcricao": lambda: medir_transcricao(dados),
            "pedido_cortes": lambda: pedido_cortes(p),
            "salvar_cortes": lambda: salvar_cortes(p, dados.get("cortes")),
            "pedido_edicao": lambda: pedido_edicao(p),
            "salvar_edicao": lambda: salvar_edicao(p, dados.get("edicao")),
            "escolher_versao": lambda: escolher_versao(p, str(dados.get("versao") or "")),
            "melhores_momentos_serie": lambda: melhores_momentos_serie(dados),
            "retrospectiva_do_ano": lambda: retrospectiva_do_ano(dados),
            "publicar": lambda: publicar(dados),
            "publicar_confirmar": lambda: publicar_confirmar(str(dados.get("id") or ""), dados),
            "relacionado_pedir": lambda: relacionado_pedir(dados),
        }
        if acao in proprias:
            return {"ok": True, **proprias[acao]()}
    except acoes.Aviso as e:
        return {"ok": False, "aviso": str(e)}
    if acao == "transcrever" and dados.get("video"):
        dados = {**dados, "video": str(caminho_do_claude(dados["video"]))}
    if acao == "serie_pasta":  # na tela abre a caixa do Windows; aqui a pasta vem no pedido
        pasta = caminho_do_claude(dados.get("pasta") or "")
        if not str(dados.get("pasta") or "").strip() or not pasta.is_dir():
            return {"ok": False, "aviso": "Mande \"pasta\": a pasta da playlist (ou a que tem várias dentro)."}
        dados = {**dados, "pasta": str(pasta)}
    elif acao == "serie_nova":
        dados = {**dados, "series": [{**s, "pasta": str(caminho_do_claude(s["pasta"])) if s.get("pasta") else ""}
                                     for s in dados.get("series") or [] if isinstance(s, dict)]}  # fmt: skip
    elif acao == "serie_retencao":
        dados = {**dados, "so_texto": True}  # nao mexe na area de transferencia da pessoa
    return acoes.executar(acao, dados)


# ------------------------------------------------------------------ a vigia da pasta de pedidos
def _responder(arq: Path, pedido, resposta: dict):
    RESPOSTAS.mkdir(parents=True, exist_ok=True)
    acao = pedido.get("acao") if isinstance(pedido, dict) else None
    gravar_json(RESPOSTAS / arq.name, {"pedido": arq.stem, "acao": acao,
                                       "respondido_em": datetime.now().isoformat(timespec="seconds"), **resposta})  # fmt: skip
    try:
        arq.unlink()
    except OSError:
        pass


def atender(arq: Path, agora: float | None = None) -> bool:
    """Atende um pedido. False = ainda nao (o arquivo parece estar sendo gravado)."""
    import json

    agora = time.time() if agora is None else agora
    try:
        pedido = json.loads(arq.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        try:
            idade = agora - arq.stat().st_mtime
        except OSError:
            return True
        if idade < ESPERAR_JSON:
            return False
        _responder(arq, None, {"ok": False, "aviso": f"O pedido não é um JSON válido: {e}"})
        return True
    if not isinstance(pedido, dict) or not str(pedido.get("acao") or "").strip():
        _responder(arq, pedido, {"ok": False, "aviso": 'O pedido precisa ser {"acao": "...", "dados": {...}}.'})
        return True
    dados = pedido.get("dados") if isinstance(pedido.get("dados"), dict) else {}
    try:
        resposta = executar(str(pedido["acao"]).strip(), dados)
    except Exception as e:  # noqa: BLE001 - erro do programa vira resposta (o Claude ve e a pessoa tambem, no log)
        registrar(f"automação: a ação {pedido.get('acao')} deu erro", e)
        resposta = {"ok": False, "aviso": f"Erro do Studio: {e}"}
    _responder(arq, pedido, resposta)
    return True


def _limpar_respostas():
    antigas = sorted(RESPOSTAS.glob("*.json"), key=lambda a: a.stat().st_mtime)[:-GUARDAR_RESPOSTAS]
    for a in antigas:
        try:
            a.unlink()
        except OSError:
            pass


def apagar_respostas(prefixo: str, dias: float = 0):
    """Tira as respostas das acoes que comecam assim (as do canal levam dados do YouTube: ver canal/guarda.py)."""
    for arq in RESPOSTAS.glob("*.json"):
        try:
            if time.time() - arq.stat().st_mtime >= 86400 * dias and str((ler_json(arq, {}) or {}).get("acao")).startswith(prefixo):
                arq.unlink()
        except OSError:
            pass


def olhar_uma_vez():
    if not PEDIDOS.exists():
        return
    for arq in sorted(PEDIDOS.glob("*.json"), key=lambda a: a.stat().st_mtime):
        atender(arq)


def preparar_pasta():
    for pasta in (PEDIDOS, RESPOSTAS, PARA_O_CLAUDE):
        pasta.mkdir(parents=True, exist_ok=True)
    try:
        manual = next((m for m in MANUAIS if m.exists()), None)
        if manual:
            LEIA_ME.write_text(manual.read_text(encoding="utf-8"), encoding="utf-8")
    except OSError as e:
        registrar("automação: não consegui gravar o LEIA-ME", e)


def iniciar():
    """Liga a vigia (uma linha separada, junto com a janela do Studio). Chamar de novo nao liga outra."""
    if _vigia["linha"] is not None and _vigia["linha"].is_alive():
        return
    parar = threading.Event()

    def vigiar():
        try:
            preparar_pasta()
            if RESPOSTAS.exists():
                _limpar_respostas()
        except OSError as e:
            registrar("automação: não consegui criar a pasta automacao", e)
            return
        ultimo_estado = 0.0
        while not parar.is_set():
            try:
                olhar_uma_vez()
            except Exception as e:  # noqa: BLE001
                registrar("automação: erro ao olhar os pedidos", e)
            if time.time() - ultimo_estado >= ESTADO_A_CADA:
                gravar_estado()
                ultimo_estado = time.time()
            parar.wait(INTERVALO)
        gravar_estado(aberto=False)

    _vigia["parar"] = parar
    _vigia["linha"] = threading.Thread(target=vigiar, daemon=True, name="automacao")
    _vigia["linha"].start()


def desligar():
    if _vigia["parar"] is not None:
        _vigia["parar"].set()
    if _vigia["linha"] is not None:
        _vigia["linha"].join(timeout=5)
    _vigia["linha"] = _vigia["parar"] = None
