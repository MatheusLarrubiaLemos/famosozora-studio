# O CORRETOR, a parte que mexe nos arquivos (1.29.0): sem o dono revisando, alguem precisa revisar. Para cada Short e episodio
# pronto: olhar (os numeros, as contas e um "olho de editor" do Claude), consertar no maximo UMA vez, conferir de novo e ficar
# com a melhor das duas versoes. As contas e os consertos ficam em automatico/problemas.py; a ordem, no motor.
# Estado e versao anterior de cada video: <projeto>\corretor\ (estado.json, NN\ de cada Short, ep_ID\ de cada episodio).
# Fases: "bom" (nada a fazer) | "consertar" | "gerando" | "comparar" | "pronto" (com o que aconteceu em "resultado").
# O que o dono mexeu nunca e tocado, e a versao anterior so vai para a Lixeira quando a nova ganha.
import json
import os
import shutil
import threading
from functools import partial
from pathlib import Path

from automatico import diario, passos, problemas
from interface_web import acoes
from nucleo import claude_local
from nucleo.comum import carregar_config, gravar_json, ler_json, ler_tempo, trocar_arquivo
from nucleo.registro import registrar

SHORT, LONGO = "short", "longo"
POR_PEDIDO = 4  # Shorts em cada pedido ao Claude
EMENDAS = 8  # emendas olhadas por episodio: as que mais pulam tempo
PONTA_S = 60.0  # do comeco e do fim do episodio que o olho le
VOLTA_DA_EMENDA = 12.0  # segundos de fala antes e depois de cada emenda
_trava = threading.RLock()


def ligado(cfg: dict | None = None) -> bool:
    return bool((cfg if cfg is not None else carregar_config()).get("automatico_corretor"))


# ------------------------------------------------------------------ o estado de cada video
def _pasta(p: Path) -> Path:
    return p / "corretor"


def estado(p: Path) -> dict:
    d = ler_json(_pasta(p) / "estado.json", {})
    return d if isinstance(d, dict) else {}


def _guardar(p: Path, chave: str, um: dict):
    with _trava:
        _pasta(p).mkdir(parents=True, exist_ok=True)
        gravar_json(_pasta(p) / "estado.json", {**estado(p), chave: um})


def _chave(tipo: str, it: dict) -> str:
    return f"{SHORT}:{it['n']}" if tipo == SHORT else f"{LONGO}:{passos.ident(it)}"


def _rascunhos(item: dict, tipo: str) -> list:
    return passos.rascunhos_shorts(item) if tipo == SHORT else passos.rascunhos_longos(item)


def _na_fase(item: dict, tipo: str, *fases) -> list:
    """[(chave, estado)] dos videos deste item que estao nestas fases."""
    e = estado(passos.pasta(item))
    return [(k, v) for k, v in sorted(e.items()) if k.startswith(tipo + ":") and v.get("fase") in fases]


# ------------------------------------------------------------------ 1. olhar
def por_olhar(item: dict, tipo: str) -> list:
    e = estado(passos.pasta(item))
    return [it for it in _rascunhos(item, tipo) if _chave(tipo, it) not in e]


def olhar(item: dict, tipo: str):
    nome = "Conferir os Shorts com olho de editor" if tipo == SHORT else "Conferir o episódio com olho de editor"

    def trabalho(t):
        olhar_agora(item, tipo, t.cancelar, lambda texto, *a: t.escrever(f"{texto}\n"))

    return acoes.rodar_funcao(nome, trabalho, item["projeto"], automatico=True)


def olhar_agora(item: dict, tipo: str, cancelar=None, avisar=print, pedir=None):
    """Junta os problemas de cada video novo. O pedido ao Claude leva ate POR_PEDIDO videos."""
    p, cfg = passos.pasta(item), carregar_config()
    vez, dono = [], do_dono(p, tipo)
    for it in por_olhar(item, tipo):
        chave = _chave(tipo, it)
        if chave in dono:
            _guardar(p, chave, {"fase": "bom", "do_dono": True, "problemas": []})
            continue
        vez.append((chave, it, _material(p, it, tipo, cfg)))
    for k in range(0, len(vez), POR_PEDIDO):
        lote = vez[k : k + POR_PEDIDO]
        do_olho = _perguntar(p, lote, tipo, cfg, cancelar or threading.Event(), avisar, pedir)
        for chave, it, mat in lote:
            lista = mat["problemas"] + do_olho.get(chave, [])
            novo = _texto_novo(p, it, lista, mat, cancelar, avisar, pedir) if tipo == SHORT else ""
            fase = "consertar" if problemas.para_consertar(lista) else "bom"
            _guardar(p, chave, {"fase": fase, "problemas": lista, "titulo": it["titulo"], "texto_novo": novo})
            for x in lista:
                if x["certeza"] == "baixa":
                    diario.anotar(
                        f"Reparei em “{it['titulo']}”, sem certeza: {x['por_que']} Deixei como estava.", item["projeto"]
                    )


def _texto_novo(p: Path, it: dict, lista: list, mat: dict, cancelar, avisar, pedir) -> str:
    """Outro texto para a tela, se o de agora esta errado ou conta o final. "" = nao precisa, ou o novo tambem nao serviu."""
    from shorts.texto_final import texto_de_tela

    if not any(x["tipo"] in problemas.DO_TEXTO for x in problemas.para_consertar(lista)):
        return ""
    try:
        r = (pedir or claude_local.pedir_json)(problemas.pedido_do_texto(mat["fala"], mat["texto_tela"]), problemas.erros_do_texto,
                                               cancelar or threading.Event(), avisar)  # fmt: skip
    except claude_local.ErroClaude as e:
        if passos.decisoes.tipo_do_erro(str(e)):
            raise  # o limite do plano: espera e olha de novo depois
        return ""
    return texto_de_tela(r["texto"], _corte(p, int(it["n"])))


def do_dono(p: Path, tipo: str) -> set:
    """As chaves dos videos em que o dono mexeu, que estao na fila ou no ar: estes ninguem toca."""
    if tipo == LONGO:
        return (
            {f"{LONGO}:{x}" for x in _ids(p)}
            if passos.anotado(p).get("do_dono") or passos.mexida_pelo_dono(p)
            else set()
        )
    from shorts import cortes

    lista = (cortes.ler_cortes(p, gravar_migracao=False) or {}).get("cortes") or []
    fora = {n for n, porque in cortes.em_uso(p).items() if porque != "gerado"}
    fora |= {n for n, c in enumerate(lista, 1) if cortes.do_dono(c)}
    return {f"{SHORT}:{n}" for n in fora}


def _ids(p: Path) -> list:
    from publicacao.rascunhos import episodios_da_live

    return [str(e.get("id") or "ep") for e in episodios_da_live(p)]


def _medidas(it: dict, tipo: str, cfg: dict) -> list:
    """O que os numeros do arquivo mostram (volume, tela preta, som fora), sem o que e do proprio jogo."""
    from publicacao import conferencia, medir_video
    from qualidade import medidas

    m = medir_video.guardado(it["video"]).get("medida")
    if not m:
        return []
    nome = "short" if tipo == SHORT else "episodio"
    feito = conferencia.como_foi_feito(it)
    achados = medidas.julgar(m, nome, feito["esperados"], medidas.limites_de(nome, cfg))
    return problemas.das_medidas([conferencia._do_jogo(a, m, feito) for a in achados])


def _corte(p: Path, n: int) -> dict:
    from shorts.cortes import ler_cortes

    return ((ler_cortes(p, gravar_migracao=False) or {}).get("cortes") or [])[n - 1]


def _medir_corte(p: Path, n: int, corte: dict, cfg: dict) -> dict:
    from shorts import plano_visual

    dur = float((ler_json(p / "projeto.json", {}) or {}).get("duracao") or 0)
    return plano_visual.medir(corte, n, dur, p, cfg)


def _material(p: Path, it: dict, tipo: str, cfg: dict) -> dict:
    """{"problemas": dos numeros e das contas, "duracao", "fala", "texto_tela", "quadros": [(segundo, nome)]}"""
    return _do_short(p, it, cfg) if tipo == SHORT else _do_episodio(p, it, cfg)


def _do_short(p: Path, it: dict, cfg: dict) -> dict:
    from publicacao import conferencia
    from shorts.audio_short import tempo_no_short
    from shorts.material import Material

    n = int(it["n"])
    corte, mat = _corte(p, n), Material(p, cfg)
    m = _medir_corte(p, n, corte, cfg)
    vel, total = m["velocidade"], m["total_final"]
    mat.eventos = _eventos(p)

    def no_video(t):
        s = tempo_no_short(t, m)
        return None if s is None else s / vel

    pontas = [
        (t, 0.0 if onde != "no fim" else total)
        for t, onde in conferencia._pontos_do_short(m)
        if onde != conferencia.NA_ABERTURA
    ]
    lista = [*_medidas(it, SHORT, cfg), *problemas.das_emendas([w[:2] for w in mat.palavras], pontas, conferencia.corta),
             *problemas.do_short(corte, m, mat)]  # fmt: skip
    fala = [(no_video((a + b) / 2), w) for a, b, w in mat.palavras_em(m["ini"], m["fim"])]
    fala += [
        (no_video(e["inicio"]), f"[{e['tipo'].upper()}]") for e in mat.eventos if m["ini"] <= e["inicio"] < m["fim"]
    ]
    try:
        virada = no_video(ler_tempo(corte["virada"]))
    except (KeyError, TypeError, ValueError):
        virada = None
    quadros = [(0.3, "começo"), (2.0, "2 s"), (total * 0.35, "")]
    quadros += (
        [(virada, "momento"), (min(total - 0.2, virada + 1.5), "depois")]
        if virada is not None
        else [(total / 2, "meio")]
    )
    quadros += [
        ((no_video(e["tempo"]) or 0) + 0.2, "efeito") for e in (m["plano"] or {}).get("efeitos") or [] if e["ligado"]
    ][:2]
    texto = ((m["plano"] or {}).get("texto_tela") or {}) if m["plano"] else {}
    return {"problemas": lista, "duracao": total, "fala": _linhas([x for x in fala if x[0] is not None]),
            "texto_tela": texto.get("texto") if texto.get("ligado") else "",
            "quadros": sorted([*quadros, (total - 0.3, "fim")])}  # fmt: skip


def _eventos(p: Path) -> list:
    from autoedit import eventos

    return eventos.na_janela(eventos.guardados(p) or [], 0, 1e9)  # em lista, na ordem


def _linhas(palavras: list) -> str:
    """ "12.4  oito palavras por linha" com o segundo do video pronto."""
    palavras, out = sorted(palavras, key=lambda x: x[0]), []
    for k in range(0, len(palavras), 8):
        grupo = palavras[k : k + 8]
        out.append(f"{grupo[0][0]:.1f}  " + " ".join(w for _, w in grupo))
    return "\n".join(out)


def _acao(p: Path, cfg: dict) -> list | None:
    """Onde o som do jogo sobe. None = nunca foi medido: sem isto nao da para dizer que um trecho esta parado."""
    from videos_longos import pausas

    video = Path(str((ler_json(p / "projeto.json", {}) or {}).get("video") or ""))
    atividade = pausas.atividade_guardada(p, video)
    if atividade is None:
        return None
    return pausas.momentos_de_acao(atividade, pausas.ajuste(cfg, "episodio_acao_sensibilidade"))


def _do_episodio(p: Path, it: dict, cfg: dict) -> dict:
    from bisect import bisect_left

    from autoedit import eventos
    from publicacao import conferencia
    from shorts.material import Material

    mat, mapa, sons, acao = Material(p, cfg), conferencia._mapa(it), eventos.guardados(p), _acao(p, cfg)
    palavras = [w[:2] for w in mat.palavras]
    pontas = conferencia.pontos_cortados(mapa)
    cortadas = problemas.das_emendas(palavras, pontas, conferencia.corta)
    for x in cortadas:  # o segundo na live, para devolver a palavra inteira
        x["na_live_em"] = next(t for t, v in pontas if round(max(0.0, v), 2) == x["tempo"])
    parados = (
        problemas.trechos_parados(mapa, palavras, _eventos(p), acao)
        if sons is not None and acao is not None and palavras
        else []
    )
    lista = [*_medidas(it, LONGO, cfg), *cortadas, *problemas.do_episodio(parados)]
    total = (mapa[-1][0] + mapa[-1][1]) if mapa else 0.0
    # o que o olho le: o comeco, o fim e as emendas que mais pulam tempo (a live inteira gastaria demais do plano)
    pulos = sorted(((y[2] - (x[2] + x[1] * x[3]), y[0]) for x, y in zip(mapa, mapa[1:])), reverse=True)[:EMENDAS]
    janelas = [
        (0.0, PONTA_S),
        (total - PONTA_S, total),
        *((t - VOLTA_DA_EMENDA, t + VOLTA_DA_EMENDA) for _, t in pulos),
    ]
    juntas = []
    for a, b in sorted(janelas):
        if juntas and a <= juntas[-1][1]:
            juntas[-1][1] = max(juntas[-1][1], b)
        else:
            juntas.append([a, b])
    fala, inicios = [], [m[0] for m in mapa]
    for a, b in juntas:
        pedaco = []
        for no_video, dura, na_live, vel in mapa[max(0, bisect_left(inicios, a) - 1) :]:
            if no_video > b:
                break
            x, y = max(a, no_video), min(b, no_video + dura)
            pedaco += [(no_video + ((w[0] + w[1]) / 2 - na_live) / vel, w[2])
                       for w in mat.palavras_em(na_live + (x - no_video) * vel, na_live + (y - no_video) * vel)] if y > x else []  # fmt: skip
        fala.append(f"[de {max(0.0, a):.0f} s a {min(total, b):.0f} s]\n" + (_linhas(pedaco) or "(ninguém fala)"))
    quadros = [(1.0, "começo"), (total - 2, "fim"), *((t + 0.5, "depois da emenda") for _, t in pulos)]
    return {"problemas": lista, "duracao": total, "fala": "\n".join(fala), "texto_tela": "", "quadros": sorted(quadros)}


def _perguntar(p: Path, lote: list, tipo: str, cfg: dict, cancelar, avisar, pedir=None) -> dict:
    """{chave: [problemas]} do olho de editor. A folha de quadros sai do projeto assim que ele responde."""
    from qualidade.medidas import folha_de_quadros

    ids = {str(k): chave for k, (chave, _, _) in enumerate(lote, 1)}
    folhas_em = _pasta(p) / "folhas"
    folhas, videos = [], []
    try:
        for k, (_, it, mat) in enumerate(lote, 1):
            nome = f"video {k}.jpg"
            folha_de_quadros(Path(it["video"]), mat["quadros"], folhas_em / nome)
            folhas.append(nome)
            videos.append({"id": str(k), **{c: mat[c] for c in ("duracao", "fala", "texto_tela")}})
        if not videos:
            return {}
        tipos = problemas.DO_SHORT if tipo == SHORT else problemas.DO_EPISODIO
        texto = problemas.pedido(videos, tipos, folhas)
        resposta = (pedir or claude_local.pedir_json)(texto, problemas.validar(videos, tipos), cancelar, avisar,
                                                      str(cfg.get("modelo_analise") or ""), ler_pasta=folhas_em)  # fmt: skip
        return {ids[k]: v for k, v in problemas.do_olho(resposta).items()}
    finally:
        shutil.rmtree(folhas_em, ignore_errors=True)  # so quadros do proprio video, feitos agora


# ------------------------------------------------------------------ 2. consertar
def por_consertar(item: dict, tipo: str) -> list:
    """Os que ainda vao ser consertados. O que estava "gerando" e ja tem o video novo passa para "comparar"."""
    p = passos.pasta(item)
    for chave, e in _na_fase(item, tipo, "gerando"):
        novo = _video_de(p, chave)
        if novo and passos.chave_do_video(novo) != e["antes"]["chave"]:
            _guardar(p, chave, {**e, "fase": "comparar"})
    return [k for k, _ in _na_fase(item, tipo, "consertar", "gerando")]


def _video_de(p: Path, chave: str) -> Path | None:
    tipo, quem = chave.split(":", 1)
    if tipo == SHORT:
        return next(iter(sorted((p / "prontos").glob(f"{int(quem):02d} - *.mp4"))), None)
    pasta_ep, _ = _onde_fica(p, quem)
    nome = (ler_json(pasta_ep / "episodio.json", {}) or {}).get("arquivo") if pasta_ep else ""
    return pasta_ep / nome if nome and (pasta_ep / nome).is_file() else None


def _onde_fica(p: Path, ident: str) -> tuple:
    """(pasta do episodio, k ou None quando a live tem um so)."""
    from videos_longos.episodios import pasta_saida

    ids = _ids(p)
    if ident not in ids:
        return None, None
    k = ids.index(ident) + 1
    return pasta_saida(p, k, len(ids)), (k if len(ids) > 1 else None)


def consertar(item: dict, tipo: str):
    """Aplica o conserto do proximo video e manda gerar de novo. None = nao precisou gerar nada."""
    p, cfg = passos.pasta(item), carregar_config()
    chave = por_consertar(item, tipo)[0]
    e = estado(p)[chave]
    if e["fase"] == "gerando":  # o Studio fechou, ou a geracao deu erro: volta tudo e tenta mais uma vez
        voltar(p, chave)
        if int(e.get("vezes") or 1) >= 2:
            _guardar(p, chave, {**e, "fase": "pronto", "resultado": "ficou a versão anterior"})
            diario.anotar(
                f"O conserto de “{e.get('titulo')}” não gerou o vídeo. Fiquei com a versão que já estava pronta.",
                item["projeto"],
            )
            return None
    if chave in do_dono(p, tipo):
        _guardar(p, chave, {**e, "fase": "pronto", "resultado": "você mexeu"})
        return None
    return (_consertar_short if tipo == SHORT else _consertar_episodio)(item, p, chave, e, cfg)


def _consertar_short(item: dict, p: Path, chave: str, e: dict, cfg: dict):
    from shorts import plano_visual
    from shorts.cortes import descartar_corte, ler_cortes
    from shorts.material import Material

    n = int(chave.split(":")[1])
    corte, mat = _corte(p, n), Material(p, cfg)
    mat.eventos = _eventos(p)
    m = _medir_corte(p, n, corte, cfg)
    r = problemas.consertar_short(corte, m, e["problemas"], mat, cfg, bool(plano_visual.areas(p, cfg)[0]))
    por_que = " ".join(dict.fromkeys(x["por_que"] for x in problemas.para_consertar(e["problemas"])))
    if r["acao"] == "descartar":
        descartar_corte(p, n)
        item.setdefault("descartados", []).append(chave)
        _guardar(p, chave, {**e, "fase": "pronto", "resultado": "descartado", "feitos": r["feitos"]})
        diario.anotar(f"Descartei o Short “{e.get('titulo')}”: {r['feitos'][0]}. {por_que}", item["projeto"])
        return None
    if r["acao"] == "nada":
        _guardar(p, chave, {**e, "fase": "pronto", "resultado": "sem conserto"})
        diario.anotar(
            f"Reparei em “{e.get('titulo')}”: {por_que} Não tenho conserto seguro para isso, deixei como estava.",
            item["projeto"],
        )
        return None
    if r["texto"]:
        r["corte"]["texto_tela"] = e.get("texto_novo") or ""  # sem texto e melhor que um texto que conta o final
        r["feitos"].append("troquei o texto da tela" if e.get("texto_novo") else "tirei o texto da tela")
    antes = _copiar_short(p, chave, n, corte, e["problemas"])
    _guardar(p, chave, {**e, "fase": "gerando", "antes": antes, "depois": r["corte"], "feitos": r["feitos"],
                        "vezes": int(e.get("vezes") or 0) + 1})  # fmt: skip
    dados = ler_cortes(p)
    dados["cortes"][n - 1] = r["corte"]
    gravar_json(p / "cortes.json", dados)
    return passos.rodar_modulo("shorts.gerar_shorts", p, "--so", n, "--do-zero", projeto=item["projeto"])


def _copia(p: Path, chave: str) -> Path:
    tipo, quem = chave.split(":", 1)
    return _pasta(p) / (f"{int(quem):02d}" if tipo == SHORT else f"ep_{quem}")


def _arquivos_do_short(p: Path, n: int) -> list:
    return [a for pasta in ("legendas", "edicao_shorts") for a in sorted((p / pasta).glob(f"{n:02d}_*.json"))]


def _copiar_short(p: Path, chave: str, n: int, corte: dict, lista: list) -> dict:
    destino, video = _copia(p, chave), _video_de(p, chave)
    shutil.rmtree(destino, ignore_errors=True)
    destino.mkdir(parents=True)
    for a in _arquivos_do_short(p, n):
        (destino / a.parent.name).mkdir(exist_ok=True)
        shutil.copy2(a, destino / a.parent.name / a.name)
    shutil.copy2(video, destino / video.name)
    pub = (ler_json(p / "prontos" / "publicacao.json", {}) or {}).get("shorts") or []
    return {"corte": corte, "arquivo": video.name, "chave": passos.chave_do_video(video), "pontos": problemas.pontos(lista),
            "publicacao": next((s for s in pub if s.get("n") == n), None)}  # fmt: skip


def _consertar_episodio(item: dict, p: Path, chave: str, e: dict, cfg: dict):
    from publicacao import conferencia
    from videos_longos import pedido_edicao
    from videos_longos import revisao_episodio as rev

    it = next(x for x in passos.rascunhos_longos(item) if _chave(LONGO, x) == chave)
    r = problemas.consertar_episodio(e["problemas"], conferencia._mapa(it), pedido_edicao.carregar_palavras(p))
    if not r["mudancas"] and not r["refazer"] and not r["som"]:
        por_que = " ".join(dict.fromkeys(x["por_que"] for x in problemas.para_consertar(e["problemas"])))
        _guardar(p, chave, {**e, "fase": "pronto", "resultado": "sem conserto"})
        diario.anotar(f"Reparei no episódio “{e.get('titulo')}”: {por_que} Não tenho conserto seguro para isso, deixei como estava.",
                      item["projeto"])  # fmt: skip
        return None
    antes = _copiar_episodio(p, chave, e["problemas"])
    novo = {**e, "fase": "gerando", "antes": antes, "feitos": r["feitos"], "vezes": int(e.get("vezes") or 0) + 1}
    _guardar(p, chave, {**novo, "depois": antes["edicao"]})
    for o_que, a, b in r["mudancas"]:
        rev.mudar(p, None, o_que, {"inicio": a, "fim": b, "motivo": "trecho parado: sem fala, reação nem ação"})
    passos.edicao_e_minha(p)
    _guardar(p, chave, {**novo, "depois": passos.marca(p / "edicao.json")})
    _, k = _onde_fica(p, chave.split(":", 1)[1])
    if r["refazer"]:
        _refazer_pedacos(p, k, r["refazer"])
    return passos.rodar_modulo(
        "videos_longos.editar_episodio", p, *(["--episodio", k] if k else []), projeto=item["projeto"]
    )


def _copiar_episodio(p: Path, chave: str, lista: list) -> dict:
    destino, video = _copia(p, chave), _video_de(p, chave)
    shutil.rmtree(destino, ignore_errors=True)
    destino.mkdir(parents=True)
    try:
        os.link(video, destino / video.name)  # nao gasta espaco: o render novo troca o arquivo, nao escreve por cima
    except OSError:
        shutil.copy2(video, destino / video.name)
    for nome in ("episodio.json", "textos_episodio.txt"):
        if (video.parent / nome).is_file():
            shutil.copy2(video.parent / nome, destino / nome)
    shutil.copy2(p / "edicao.json", destino / "edicao.json")
    return {"arquivo": video.name, "chave": passos.chave_do_video(video), "pontos": problemas.pontos(lista),
            "edicao": passos.marca(p / "edicao.json")}  # fmt: skip


def _refazer_pedacos(p: Path, k: int | None, tempos: list):
    """Os pedacos com defeito saem da lista de prontos: so eles sao renderizados de novo."""
    from fractions import Fraction

    from nucleo.video import fps_video
    from videos_longos.episodios import pasta_temp

    temp = pasta_temp(p, k or 1, 2 if k else 1)
    partes = (ler_json(temp / "plano.json", {}) or {}).get("partes") or []
    if partes:
        fps = float(Fraction(fps_video(Path((ler_json(p / "projeto.json", {}) or {})["video"]))))
        ruins = problemas.pedacos_com(tempos, partes, fps)
        gravar_json(temp / "feitas.json", [x for x in ler_json(temp / "feitas.json", []) or [] if int(x) not in ruins])


# ------------------------------------------------------------------ 3. comparar: fica a melhor das duas
def por_comparar(item: dict, tipo: str) -> list:
    return [k for k, _ in _na_fase(item, tipo, "comparar")]


def comparar(item: dict, tipo: str):
    def trabalho(t):
        comparar_agora(item, tipo, t.cancelar, lambda texto, *a: t.escrever(f"{texto}\n"))

    return acoes.rodar_funcao("Conferir o que foi consertado", trabalho, item["projeto"], automatico=True)


def comparar_agora(item: dict, tipo: str, cancelar=None, avisar=print, pedir=None):
    p, cfg = passos.pasta(item), carregar_config()
    por_chave = {_chave(tipo, it): it for it in _rascunhos(item, tipo)}
    vez = [(k, por_chave[k], _material(p, por_chave[k], tipo, cfg)) for k in por_comparar(item, tipo) if k in por_chave]
    for k in range(0, len(vez), POR_PEDIDO):
        lote = vez[k : k + POR_PEDIDO]
        do_olho = _perguntar(p, lote, tipo, cfg, cancelar or threading.Event(), avisar, pedir)
        for chave, _, mat in lote:
            _decidir(item, p, chave, mat["problemas"] + do_olho.get(chave, []))
    for chave in por_comparar(item, tipo):  # foi para a publicacao no meio: fica como esta
        if chave not in por_chave:
            _guardar(p, chave, {**estado(p)[chave], "fase": "pronto", "resultado": "publicado"})


def _decidir(item: dict, p: Path, chave: str, agora: list):
    e = estado(p)[chave]
    feitos, titulo = ", ".join(e["feitos"]), e.get("titulo")
    if problemas.pontos(agora) < e["antes"]["pontos"]:
        _guardar(p, chave, {**e, "fase": "pronto", "resultado": "consertado", "sobrou": agora})
        _jogar_fora(p, chave)
        diario.anotar(f"Consertei “{titulo}”: {feitos}.", item["projeto"])
        return
    voltou = voltar(p, chave)
    _guardar(
        p,
        chave,
        {**e, "fase": "pronto", "resultado": "ficou a versão anterior" if voltou else "você mexeu", "sobrou": agora},
    )
    if voltou:
        diario.anotar(
            f"Tentei consertar “{titulo}” ({feitos}), mas não ficou melhor. Voltei para a versão anterior.",
            item["projeto"],
        )


def _jogar_fora(p: Path, chave: str):
    from nucleo.limpeza import mandar_para_lixeira

    if not mandar_para_lixeira([_copia(p, chave)]):
        registrar(f"corretor: a versão anterior de {chave} ficou em {_copia(p, chave)}", None)


def voltar(p: Path, chave: str) -> bool:
    """Poe a versao anterior de volta. False = o dono mexeu no meio: vale o que ele fez."""
    e, copia = estado(p)[chave], _copia(p, chave)
    antes = e["antes"]
    if not (copia / antes["arquivo"]).is_file():
        return False
    ok = _voltar_short(p, chave, e, copia) if chave.startswith(SHORT) else _voltar_episodio(p, chave, e, copia)
    if ok:
        shutil.rmtree(copia, ignore_errors=True)  # so copias: os originais ja voltaram para o lugar
    return ok


def _igual(a, b) -> bool:
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def _voltar_short(p: Path, chave: str, e: dict, copia: Path) -> bool:
    from shorts.cortes import ler_cortes

    n, antes = int(chave.split(":")[1]), e["antes"]
    dados = ler_cortes(p) or {}
    agora = (dados.get("cortes") or [None] * n)[n - 1]
    if not _igual(agora, e["depois"]) and not _igual(agora, antes["corte"]) or chave in do_dono(p, SHORT):
        return False
    dados["cortes"][n - 1] = antes["corte"]
    novo = _video_de(p, chave)
    _por_no_lugar(copia / antes["arquivo"], p / "prontos" / antes["arquivo"])
    if novo and novo.name != antes["arquivo"]:
        novo.unlink(missing_ok=True)
    for a in _arquivos_do_short(p, n):
        a.unlink()
    for pasta in ("legendas", "edicao_shorts"):
        for a in (copia / pasta).glob("*.json"):
            _por_no_lugar(a, p / pasta / a.name)
    arq = p / "prontos" / "publicacao.json"
    pub = ler_json(arq, {}) or {}
    if antes.get("publicacao") and isinstance(pub.get("shorts"), list):
        pub["shorts"] = [antes["publicacao"] if s.get("n") == n else s for s in pub["shorts"]]
        gravar_json(arq, pub)
    gravar_json(p / "cortes.json", dados)
    return True


def _voltar_episodio(p: Path, chave: str, e: dict, copia: Path) -> bool:
    if passos.marca(p / "edicao.json") not in (e["depois"], e["antes"]["edicao"]) and passos.mexida_pelo_dono(p):
        return False
    pasta_ep, _ = _onde_fica(p, chave.split(":", 1)[1])
    if not pasta_ep:
        return False
    for nome in (e["antes"]["arquivo"], "episodio.json", "textos_episodio.txt"):
        if (copia / nome).is_file():
            _por_no_lugar(copia / nome, pasta_ep / nome)
    _por_no_lugar(copia / "edicao.json", p / "edicao.json")
    passos.edicao_e_minha(p)
    return True


def _por_no_lugar(de: Path, para: Path):
    """Troca por uma copia: se o Windows estiver segurando o arquivo (video aberto), a versao guardada continua inteira."""
    para.parent.mkdir(parents=True, exist_ok=True)
    meio = para.with_name(f"{para.name}.voltando")
    meio.unlink(missing_ok=True)
    try:
        os.link(de, meio)
    except OSError:
        shutil.copy2(de, meio)
    trocar_arquivo(meio, para)


# ------------------------------------------------------------------ desistir (o passo falhou duas vezes)
def desistir(item: dict, tipo: str):
    """O corretor nunca atrapalha: se ele mesmo der erro, vale o video como estava antes."""
    p = passos.pasta(item)
    for chave, e in _na_fase(item, tipo, "consertar", "gerando", "comparar"):
        if e["fase"] != "consertar":
            voltar(p, chave)
        _guardar(p, chave, {**e, "fase": "pronto", "resultado": "ficou a versão anterior"})


# ------------------------------------------------------------------ o titulo
def sem_titulo_escolhido(item: dict) -> list:
    escolhas = item.get("escolhas") or {}
    return [it for it in passos.rascunhos_longos(item) if not (escolhas.get(passos.ident(it)) or {}).get("conferido")]


def escolher_titulo(item: dict):
    def trabalho(t):
        escolher_titulo_agora(item, t.cancelar, lambda texto, *a: t.escrever(f"{texto}\n"))

    return acoes.rodar_funcao("Escolher o título", trabalho, item["projeto"], automatico=True)


def escolher_titulo_agora(item: dict, cancelar=None, avisar=print, pedir=None):
    from publicacao import embalagem

    escolhas = item.setdefault("escolhas", {})
    for it in sem_titulo_escolhido(item):
        g, uma = embalagem.guardada(it["projeto"], passos.ident(it)), escolhas.setdefault(passos.ident(it), {})
        titulos = g.get("titulos") or []
        if len(titulos) > 1 and uma.get("titulo", 0) == 0:  # o dono ainda nao trocou
            r = (pedir or claude_local.pedir_json)(problemas.pedido_do_titulo(titulos, str(g.get("resumo") or "")),
                                                   partial(problemas.erros_do_titulo, quantos=len(titulos)),
                                                   cancelar or threading.Event(), avisar)  # fmt: skip
            uma["titulo"] = r["titulo"]
        uma["conferido"] = True
