# REVISAR OS SHORTS, as abas "Quem fala" e "Som" (1.30.0): ligar cada voz do Short a uma pessoa (com a cor dela), a
# musica (trocar, sortear do clima, volume, tirar), os efeitos sonoros (por, trocar, mudar o tempo e o volume), ouvir um
# pedacinho antes de decidir e excluir um Short. Como na legenda (legendas.py), a tela guarda o que voce esta mexendo,
# manda inteiro a cada botao e so grava no Salvar.
import copy
import random
import subprocess
from pathlib import Path

from interface_web.acoes import Aviso, _pasta, video_do_projeto
from nucleo.comum import DADOS_APP, config_compartilhada, tempo_txt

PASTA_OUVIR = DADOS_APP / "temp" / "ouvir"  # os trechinhos cortados para ouvir na tela


# ================================================================== quem fala
def vozes_do_short(palavras: list) -> list:
    """[(voz, quantas palavras)] na ordem em que cada voz aparece."""
    conta = {}
    for w in palavras:
        if "s" in w:
            conta[str(w["s"])] = conta.get(str(w["s"]), 0) + 1
    return list(conta.items())


def trecho_de_amostra(palavras: list, voz: str, maximo: float = 6.0):
    """O maior pedaco seguido em que so essa voz fala: (inicio, fim) no video original, ou None."""
    melhor, atual = None, None
    for w in palavras:
        if str(w.get("s")) == voz:
            atual = [atual[0], w["f"]] if atual and w["i"] - atual[1] < 0.8 else [w["i"], w["f"]]
            if not melhor or atual[1] - atual[0] > melhor[1] - melhor[0]:
                melhor = list(atual)
        else:
            atual = None
    if not melhor:
        return None
    return max(0.0, melhor[0] - 0.2), min(melhor[1] + 0.2, melhor[0] + maximo)


def nome_da_voz(voz: str) -> str:
    return f"Voz {int(voz[1:]) + 1} (abertura)" if voz.startswith("a") else f"Voz {int(voz) + 1}"


def vozes_da_tela(palavras: list, ligacoes: dict) -> list:
    from shorts import pessoas

    cadastro = pessoas.ler_pessoas()
    padrao = pessoas.pessoa_padrao(cadastro)
    saida = []
    for voz, quantas in vozes_do_short(palavras):
        p = pessoas.achar(ligacoes.get(voz), cadastro) or padrao
        saida.append({"voz": voz, "nome": nome_da_voz(voz), "quantas": quantas, "pessoa": p["nome"], "cor": p["cor"],
                      "dificil": pessoas.dificil_de_ler(p["cor"]), "amostra": trecho_de_amostra(palavras, voz)})  # fmt: skip
    return saida


# ================================================================== a edicao de som que vale agora
def sugestao(pasta: Path, n: int, trecho) -> dict:
    """O que saiu da geracao (a sugestao do Claude). Short de antes da 1.4.0: monta agora."""
    from shorts import edicao
    from shorts.gerar_shorts import sugestao_sem_render

    ini, fim = trecho
    for ler in (edicao.ler_sugestao, sugestao_sem_render):
        sug = ler(pasta, n)
        if sug is not None and (ini is None or edicao.mesmo_corte(sug, ini, fim)):
            return edicao.normalizar(sug)
    return edicao.vazia(ini, fim)


def edicao_do_short(pasta: Path, n: int, trecho) -> dict:
    from shorts import edicao

    ed = edicao.ler_edicao(pasta, n)
    if ed is not None and (trecho[0] is None or edicao.mesmo_corte(ed, *trecho)):
        return ed
    return copy.deepcopy(sugestao(pasta, n, trecho))


def gravar_edicao(pasta: Path, n: int, trecho, ed: dict):
    """Igual a sugestao: nao guarda copia (assim uma sugestao nova volta a valer)."""
    from shorts import edicao

    if edicao.normalizar(ed) == edicao.normalizar(sugestao(pasta, n, trecho)):
        edicao.restaurar_sugestao(pasta, n)
    else:
        edicao.salvar_edicao(pasta, n, ed)


def _clima(pasta: Path, n: int) -> str:
    from editor.arquivos import corte_do_short
    from shorts.cortes import clima_do

    return clima_do(corte_do_short(pasta, n) or {})


def som_da_tela(pasta: Path, n: int, ed: dict, palavras: list) -> dict:
    """A aba Som pronta para desenhar: a musica, os efeitos (com o aviso de quem cai em cima de uma fala)."""
    from shorts import audio_short, biblioteca
    from shorts.montagem import volumes_musica

    mus, corte = ed["musica"], ed.get("corte") or {}
    padrao = float(config_compartilhada().get("volume_efeitos", 0.8))
    falas = [(audio_short.short_do_video(corte, w["i"]), audio_short.short_do_video(corte, w["f"])) for w in palavras]
    efeitos = []
    for e in ed.get("efeitos") or []:
        t, arq = float(e["tempo"]), biblioteca.caminho("efeito", e.get("arquivo", ""))
        efeitos.append({"tempo": t, "arquivo": e.get("arquivo") or "", "motivo": e.get("motivo") or "",
                        "volume": round((padrao if e.get("volume") is None else float(e["volume"])) * 100),
                        "som": str(arq) if arq else "", "na_fala": any(a < t + 0.6 and b > t for a, b in falas)})  # fmt: skip
    arq = biblioteca.caminho("musica", mus.get("arquivo", ""))
    limite = audio_short.maximo_de_efeitos()
    avisos = []
    if len(efeitos) > limite:
        avisos.append(f"Mais de {limite} efeitos: cuidado com a cara de edição exagerada.")
    if any(e["na_fala"] for e in efeitos):
        avisos.append("Tem efeito em cima de uma fala: pode cobrir a voz.")
    return {"musica": {"ligada": bool(mus.get("ligada", True)), "arquivo": mus.get("arquivo") or "",
                       "som": str(arq) if arq else "", "volume": round(volumes_musica(mus.get("volume"))[0] * 100)},
            "clima": _clima(pasta, n) or "sem clima", "efeitos_ligados": bool(ed.get("efeitos_ligados", True)),
            "trocas": [{"tempo": float(t["tempo"]), "arquivo": t.get("arquivo") or ""} for t in ed.get("trocas_musica") or []],
            "efeitos": efeitos, "avisos": avisos, "mostrar_nome": bool(ed.get("mostrar_nome_falante")),
            "total": float(corte.get("total") or 0)}  # fmt: skip


def _numero(d: dict, minimo: float, maximo: float) -> float:
    try:
        v = float(str(d.get("valor")).replace(",", ".").replace("%", "").strip())
    except ValueError:
        raise Aviso(f"“{d.get('valor')}” não é um número.") from None
    return max(minimo, min(maximo, v))


def mudar_som(pasta: Path, n: int, trecho, ed: dict, op: str, d: dict) -> dict:
    """Uma mudanca na musica ou nos efeitos. Devolve a edicao nova."""
    from shorts import audio_short, biblioteca, edicao

    if op == "restaurar":
        return copy.deepcopy(sugestao(pasta, n, trecho))
    ed = edicao.normalizar(copy.deepcopy(ed))
    mus, efeitos = ed["musica"], ed["efeitos"]
    corte = ed.get("corte") or {}
    total = float(corte.get("total") or 600)
    arquivo = str(d.get("arquivo") or "")
    if op in ("musica", "efeito_novo", "efeito_trocar") and not biblioteca.caminho(
        "musica" if op == "musica" else "efeito", arquivo
    ):
        raise Aviso("Esse som não está mais na pasta.")
    if op == "ligar_musica":
        mus["ligada"] = bool(d.get("valor"))
    elif op == "ligar_efeitos":
        ed["efeitos_ligados"] = bool(d.get("valor"))
    elif op == "mostrar_nome":
        ed["mostrar_nome_falante"] = bool(d.get("valor"))
    elif op == "musica":
        mus.update(arquivo=arquivo, ligada=True)
    elif op == "sortear":
        opcoes = [o for o in biblioteca.opcoes_de_musica(_clima(pasta, n)) if o != mus.get("arquivo")]
        if not opcoes:
            raise Aviso("Não há outra música para esse clima. Use “Trocar” para escolher qualquer uma.")
        mus.update(arquivo=random.choice(opcoes), ligada=True)
    elif op == "sem_musica":
        mus["arquivo"], ed["trocas_musica"] = "", []
    elif op == "volume_musica":
        mus["volume"] = round(_numero(d, 0, 100) / 100, 3)
    elif op == "sem_troca":
        ed["trocas_musica"] = []
    elif op == "efeito_novo":
        t = max(0.0, audio_short.short_do_video(corte, float(d["no_video"]))) if d.get("no_video") is not None else 0.0
        t = min(t, max(0.0, total - 0.1))
        efeitos.append({"tempo": round(t, 2), "categoria": arquivo.split("/", 1)[0], "arquivo": arquivo, "volume": None,
                        "motivo": f"você pôs em {tempo_txt(t)}"})  # fmt: skip
    else:
        k = int(d.get("k") if d.get("k") is not None else -1)
        if not 0 <= k < len(efeitos):
            raise Aviso("Escolha um efeito.")
        if op == "efeito_trocar":
            efeitos[k].update(arquivo=arquivo, categoria=arquivo.split("/", 1)[0])
        elif op == "efeito_tempo":
            efeitos[k]["tempo"] = round(_numero(d, 0, max(0.0, total - 0.1)), 2)
        elif op == "efeito_volume":
            efeitos[k]["volume"] = round(_numero(d, 0, 150) / 100, 3)
        elif op == "efeito_tirar":
            efeitos.pop(k)
        else:
            raise Aviso("Essa mudança não existe.")
    return edicao.normalizar(ed)


def sons_da_biblioteca(tipo: str, clima: str = "") -> list:
    """[{"categoria", "sons": [{"arquivo", "som"}]}], a do clima do Short primeiro."""
    from shorts import biblioteca

    biblioteca.preparar_pastas()
    todas = biblioteca.listar(tipo)
    ordem = sorted(todas, key=lambda c: (c != clima, c == getattr(biblioteca, "GERAL", "geral"), c))
    return [{"categoria": c, "sons": [{"arquivo": rel, "som": str(f)} for rel, f in todas[c].items()]} for c in ordem if todas[c]]


# ================================================================== ouvir
def _rodar(comando: list, saida: Path) -> str:
    from nucleo.video import SEM_JANELA

    r = subprocess.run(comando, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, creationflags=SEM_JANELA)
    if r.returncode or not saida.exists():
        raise Aviso("Não consegui preparar esse pedaço para ouvir: " + (r.stderr or "")[-200:].strip())
    return str(saida)


def _original(pasta: Path) -> Path:
    video = video_do_projeto(pasta)
    if not video or not Path(video).exists():
        raise Aviso("Não achei o vídeo original desta live (foi movido, renomeado ou apagado?).")
    return Path(video)


def ouvir(pasta: Path, n: int, ini: float, fim: float) -> str:
    """So o som deste pedaco da live, para tocar na propria tela."""
    from nucleo.video import achar_programa

    PASTA_OUVIR.mkdir(parents=True, exist_ok=True)
    saida = PASTA_OUVIR / f"fala_{n:02d}_{int(ini * 100)}.m4a"
    dur = max(0.3, min(30.0, fim - ini))
    return _rodar([achar_programa("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{max(0.0, ini):.3f}", "-t",
                   f"{dur:.3f}", "-i", str(_original(pasta)), "-map", "0:a:0", "-vn", "-c:a", "aac", str(saida)], saida)  # fmt: skip


def ouvir_com_efeito(pasta: Path, n: int, ed: dict, k: int) -> str:
    """O pedaco do Short com a fala, a musica e o efeito juntos."""
    from nucleo.video import achar_programa
    from shorts import audio_short, biblioteca

    efeitos = ed.get("efeitos") or []
    e = efeitos[k] if 0 <= k < len(efeitos) else {}
    arq = biblioteca.caminho("efeito", e.get("arquivo", ""))
    if not arq:
        raise Aviso("O arquivo desse efeito não está mais na pasta.")
    vol = float(config_compartilhada().get("volume_efeitos", 0.8)) if e.get("volume") is None else float(e["volume"])
    PASTA_OUVIR.mkdir(parents=True, exist_ok=True)
    saida = PASTA_OUVIR / f"efeito_{n:02d}_{k}.m4a"
    comando = audio_short.comando_previa(achar_programa("ffmpeg"), _original(pasta), ed, float(e["tempo"]),
                                         {"arquivo": arq, "volume": vol}, saida=saida)  # fmt: skip
    return _rodar(comando, saida)


# ================================================================== excluir um Short
def excluir_short(nome: str, n: int, fazer: bool) -> dict:
    """fazer=False: so o aviso para a pergunta (se ele esta na fila de publicacao)."""
    from nucleo import limpeza
    from nucleo.comum import ler_json
    from publicacao import fila

    pasta = _pasta(nome)
    shorts = (ler_json(pasta / "prontos" / "publicacao.json", {}) or {}).get("shorts", [])
    s = next((x for x in shorts if x.get("n") == n), None)
    if s is None:
        raise Aviso("Esse Short não está mais na lista.")
    arquivo = str(s.get("arquivo") or "")
    if not fazer:
        na_fila = [i for i in fila.itens() if i.get("projeto") == nome and Path(str(i.get("video", ""))).name == arquivo
                   and i.get("status") not in ("publicado", "erro")]  # fmt: skip
        return {"arquivo": arquivo, "aviso_fila": "Ele está na fila de publicação." if na_fila else ""}
    try:
        limpeza.excluir_short(pasta, n, arquivo)
    except OSError as e:
        raise Aviso(str(e)) from None
    return {"texto": f"{arquivo} foi para a Lixeira."}


# ================================================================== o roteador
def _trecho(pasta: Path, n: int) -> tuple:
    from shorts import revisao

    original = revisao.ler_original(pasta, n) or {}
    return original.get("inicio"), original.get("fim")


def executar(acao: str, dados: dict) -> dict | None:
    if not acao.startswith("som_") and acao != "short_excluir":
        return None
    p, n = str(dados.get("p") or ""), int(dados.get("n") or 0)
    if acao == "short_excluir":
        return excluir_short(p, n, bool(dados.get("fazer")))
    pasta, ed, palavras = _pasta(p), dados.get("edicao") or {}, dados.get("palavras") or []
    if acao == "som_abrir":
        ed = ed or edicao_do_short(pasta, n, _trecho(pasta, n))
        return {"edicao": ed, "som": som_da_tela(pasta, n, ed, palavras),
                "vozes": vozes_da_tela(palavras, dados.get("ligacoes") or {})}  # fmt: skip
    if acao == "som_mudar":
        ed = mudar_som(pasta, n, _trecho(pasta, n), ed, str(dados.get("op") or ""), dados)
        return {"edicao": ed, "som": som_da_tela(pasta, n, ed, palavras)}
    if acao == "som_biblioteca":
        tipo = "musica" if dados.get("tipo") == "musica" else "efeito"
        return {"categorias": sons_da_biblioteca(tipo, _clima(pasta, n) if tipo == "musica" else "")}
    if acao == "som_ouvir":
        return {"som": ouvir(pasta, n, float(dados["ini"]), float(dados["fim"]))}
    if acao == "som_ouvir_efeito":
        return {"som": ouvir_com_efeito(pasta, n, ed, int(dados.get("k") or 0))}
    return None
