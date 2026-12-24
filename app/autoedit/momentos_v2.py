# MOMENTOS v2 (1.20.0, Fase 3): o pedido novo de melhores momentos, UM POR EPISODIO de uma serie.
# O Claude recebe a transcricao do episodio, os 30 maiores picos de volume, as zonas proibidas da regra, o jogo e o
# genero (perfil da serie) e as secoes B3 e B4 do manual (docs/MANUAL MELHORES MOMENTOS.md). Ele devolve os
# momentos com o arco completo (setup -> pico -> reacao), nota, tipo, clima, titulo e o porque, e os trechos que
# nao devem entrar (viram zonas proibidas). O validador confere tudo e o pedir_json pede de novo com os erros.
# Sem o Claude: nota pelos picos de volume e pela energia da voz (nao pela quantidade de fala), fora das zonas.
# Se o detector de sons (eventos.py) ja escutou a live, a transcricao do pedido leva as marcas dele ([RISADA 3s]...). O
# que o dono marcou durante a live e os picos do chat vem do pistas.py (todo ponto marcado por ele vira momento).
# Guarda em <projeto do episodio>\analise\momentos_v2.json (cache: video, transcricao, zonas e modelo).
# marcar_janelas() faz o mesmo lendo so alguns pedacos da live (a triagem do ano: videos_longos/triagem.py) e guarda em
# analise\momentos_janelas.json.
import hashlib
import json
import re
import threading
from bisect import bisect_left
from pathlib import Path

from autoedit import zonas as zn
from autoedit.base import PASSO, assinatura, cache_valido, gravar_cache, pasta_analise
from nucleo.comum import PASTA_APP, carregar_config, ler_json, ler_tempo, tempo_txt

VERSAO = 2
ARQUIVO = "momentos_v2.json"
TIPOS = ("fail", "clutch", "virada", "chefe", "susto", "risada", "historia", "tentativas", "descoberta")
CLIMAS = ("engracado", "caotico", "epico", "tenso", "emocionante", "calmo")
PICOS_NO_PEDIDO = 30  # os maiores picos de volume que vao no pedido (episodio de mais de 2 h: 15 por hora)
PICOS_SEPARADOS = 10.0  # dois picos do pedido ficam a pelo menos isso um do outro (s)
POR_HORA = (6, 10)  # candidatos por hora de episodio: o minimo pedido, mesmo para um video curto
SOBRA = (1.6, 2.2)  # quantas vezes o que cabe no video: o Studio pede mais e descarta os mornos (1.21.0)
MOMENTO_TIPICO = 40.0  # segundos de um momento comum (para saber quantos pedir)
MIN_POR_HORA, MIN_POR_HORA_LIMITES = 6.0, (0.5, 15.0)  # minutos de video por hora de gameplay (mm_min_por_hora)
CONTEXTO_MAX = 30  # letras do "contexto_tela"
SOBRA_NA_ZONA = 2.0  # o momento pode encostar ate isso numa zona (a borda recua depois); mais = erro
SOBREPOR = 0.5  # dois momentos podem se tocar ate isso (s)
SINAIS_SETUP, SINAIS_REACAO = 10.0, 5.0  # sem o Claude: momento de 10 s antes do pico ate 5 s depois
SINAIS_SEPARADOS = 20.0  # sem o Claude: dois momentos ficam a pelo menos isso um do outro (s)
VERSAO_JANELAS = 1
ARQUIVO_JANELAS = "momentos_janelas.json"
CANDIDATO_A_CADA = 75.0  # lendo so pedacos da live: ate um candidato para cada 75 s deles
FALA_COLADA = 0.5  # fala a menos disso da beirada do pedaco pode ser so o fim (ou o comeco) de uma palavra (s)
APARAR_MAX = 15.0  # o quanto a beirada pode andar ate achar uma pausa (s)
MARCA_DE_SOM = re.compile(r"\[(?:RISADA|GRITO|SUSTO|SILÊNCIO|COMEMORAÇÃO|CHORO|\d+ VOZES)\b")
SOBRE_AS_MARCAS = (
    "Sobre as marcas: [RISADA 3s], [GRITO], [SUSTO], [COMEMORAÇÃO 2s], [CHORO 2s], [SILÊNCIO 4s] e [2 VOZES] no meio da "
    "transcrição não são falas. São pistas de um programa que escuta o som da live, e ele erra: confunde barulho do jogo "
    "com reação e deixa passar muita risada. Use as marcas para achar o pico e o fim da reação, mas decida pelo que "
    "acontece ali. A falta de marca não quer dizer falta de graça.\n\n"
)
MANUAIS = (PASTA_APP / "MANUAL MELHORES MOMENTOS.md", PASTA_APP / "docs" / "MANUAL MELHORES MOMENTOS.md")

FORMATO = """{
  "trechos_nao_usar": [{"inicio": "00:00:00", "fim": "00:00:25", "tipo": "intro"}],
  "momentos": [
    {"inicio_setup": "00:12:05", "pico": "00:12:17", "fim_reacao": "00:12:22", "nota": 9, "tipo": "fail",
     "clima": "engracado", "titulo": "a ponte que sumiu", "contexto_tela": "5ª tentativa",
     "tentativas": [{"inicio": "00:11:40", "fim": "00:11:52"}], "reacao_forte": true, "progresso": false,
     "por_que": "cai da ponte pela quinta vez e explode de raiva", "por_que_longo": ""}
  ]
}"""


def config_momentos(cfg: dict | None = None) -> dict:
    """Os numeros do config.json que o pedido usa (mm_*)."""
    cfg = cfg if cfg is not None else carregar_config()

    def numero(chave, padrao):
        try:
            return float(cfg.get(chave, padrao))
        except (TypeError, ValueError):
            return float(padrao)

    return {"modelo": str(cfg.get("mm_modelo_momentos") or "sonnet"), "minimo": numero("mm_momento_min", 12),
            "maximo": numero("mm_momento_max", 120), "por_hora": por_hora(minutos_por_hora(cfg))}  # fmt: skip


def minutos_por_hora(cfg: dict) -> float:
    """Quantos minutos de video cada hora de gameplay rende (mm_min_por_hora). Quem segura e o material bom."""
    menor, maior = MIN_POR_HORA_LIMITES
    try:
        return min(maior, max(menor, float(cfg.get("mm_min_por_hora", MIN_POR_HORA))))
    except (TypeError, ValueError):
        return MIN_POR_HORA


def por_hora(minutos: float) -> tuple:
    """(de, ate): quantos candidatos pedir por hora de episodio para um video de 'minutos' por hora de gameplay.
    1.21.0: antes eram sempre 6 a 10. Com 6 min por hora cabem uns 9 momentos no video: pedindo 10, nao sobrava o
    que descartar e os mornos entravam."""
    cabem = minutos * 60 / MOMENTO_TIPICO
    return max(POR_HORA[0], round(SOBRA[0] * cabem)), max(POR_HORA[1], round(SOBRA[1] * cabem))


def secoes_do_manual(*nomes: str) -> str:
    """O texto das secoes do manual (ex.: "B3", "B4"), do titulo "### B3." ate o proximo titulo."""
    arq = next((a for a in MANUAIS if a.exists()), None)
    if arq is None:
        return ""
    linhas, out, dentro = arq.read_text(encoding="utf-8").splitlines(), [], False
    for linha in linhas:
        if linha.startswith("### ") or linha.startswith("## ") or linha.strip() == "---":
            dentro = any(linha.startswith(f"### {n}.") for n in nomes)
        if dentro:
            out.append(linha)
    return "\n".join(out).strip()


# --------------------------------------------------------------------------- sinais de audio


def volumes_guardados(pasta: Path, video: Path) -> list:
    """O volume a cada PASSO (0 a 1) que o Studio ja mediu desta live, sem medir nada ([] = ainda nao mediu): o som.json
    ou o que o detector de sons guardou."""
    from autoedit import eventos, proxy, sinais_audio

    pa = Path(pasta) / "analise"
    arq = pa / sinais_audio.nome_arquivo(0.0, None)
    som = cache_valido(arq, video, sinais_audio.VERSAO)
    leve = ler_json(pa / "proxy.json", {}) or {}
    if som is None and leve.get("versao") == proxy.VERSAO and leve.get("assinatura") == assinatura(video):
        # a analise da live mede na versao leve dela. A versao leve pode ter ido para a Lixeira (tela Liberar espaco):
        # a medida continua valendo
        guardado, arq_leve = ler_json(arq, {}) or {}, proxy.arq_proxy(pa)
        if guardado.get("versao") == sinais_audio.VERSAO and (
            not arq_leve.exists() or guardado.get("assinatura") == assinatura(arq_leve)
        ):
            som = guardado
    if som and som.get("volume"):
        return list(som["volume"])
    leitura = cache_valido(pa / eventos.ARQ_LEITURA, video, eventos.VERSAO_LEITURA)
    return (eventos._numeros(leitura["volume"]) / 255).round(3).tolist() if leitura else []


def volumes(pasta: Path, video: Path, duracao: float) -> list:
    """O volume a cada PASSO (0 a 1): o que ja foi medido ou, se ainda nao foi, mede agora (sem o VAD)."""
    from autoedit import sinais_audio

    return volumes_guardados(pasta, video) or list(
        sinais_audio.medir(video, pasta_analise(pasta), duracao, usar_vad=False).get("volume") or []
    )


def _suave(vol: list, janela: int = 10):
    """Media movel de ~1 s (numpy: uma passada so)."""
    import numpy as np

    v = np.asarray(vol, dtype=float)
    if len(v) < janela:
        return v
    return np.convolve(v, np.ones(janela) / janela, mode="same")


def picos(vol: list, quantos: int, separados: float, zonas=(), passo: float = PASSO) -> list:
    """Os 'quantos' maiores picos de volume, a pelo menos 'separados' s um do outro e fora das zonas.
    Devolve [(tempo, nivel 0..1)] na ordem do tempo. Uma ordenacao + uma passada (nada de todos contra todos)."""
    import numpy as np

    if not vol:
        return []
    v = _suave(vol)
    ordem = np.argsort(-v, kind="stable")
    ocupado = np.zeros(len(v), dtype=bool)  # em volta de cada pico escolhido
    raio = max(1, int(separados / passo))
    zonas = sorted(((float(z["inicio"]), float(z["fim"])) for z in zonas), key=lambda z: z[0])
    out = []
    for k in ordem:
        if len(out) >= quantos:
            break
        if ocupado[k]:
            continue
        t = k * passo
        if any(a <= t < b for a, b in zonas):
            continue
        out.append((round(t, 1), round(float(v[k]), 3)))
        ocupado[max(0, k - raio) : k + raio + 1] = True
    return sorted(out)


def energia_da_voz(vol: list, falas: list, passo: float = PASSO) -> list:
    """Para cada PASSO: o volume se tem fala ali, 0 se nao (a voz gritando conta; falar muito, nao)."""
    import numpy as np

    v = np.asarray(_suave(vol), dtype=float)
    fala = np.zeros(len(v), dtype=bool)
    for a, b in falas:
        fala[max(0, int(a / passo)) : max(0, int(b / passo)) + 1] = True
    return np.where(fala[: len(v)], v, 0.0)


def pelos_sinais(vol: list, falas: list, duracao: float, zonas=(), cfg: dict | None = None) -> list:
    """Sem o Claude: um momento em volta de cada pico forte (volume + energia da voz), com nota de 1 a 10."""
    import numpy as np

    conf = config_momentos(cfg)
    if not vol or duracao <= 0:
        return []
    horas = duracao / 3600.0
    quantos = max(3, round(conf["por_hora"][1] * horas))
    v = np.asarray(_suave(vol), dtype=float)
    voz = energia_da_voz(vol, falas)
    base = float(np.median(v)) if len(v) else 0.0
    mistura = 0.6 * np.clip(v - base, 0, None) + 0.4 * np.clip(voz - base, 0, None)
    escolhidos = picos(list(mistura), quantos, SINAIS_SEPARADOS, zonas)
    maior = max((n for _, n in escolhidos), default=0.0) or 1.0
    out = []
    for t, nivel in escolhidos:
        a, b = max(0.0, t - SINAIS_SETUP), min(duracao, t + SINAIS_REACAO)
        dentro = zn.encaixar(a, b, list(zonas), conf["minimo"]) if zonas else (a, b)
        if dentro is None or nivel <= 0:
            continue
        a, b = dentro
        out.append({"inicio": round(a, 2), "fim": round(b, 2), "pico": round(min(max(t, a), b), 2),
                    "nota": round(1 + 9 * nivel / maior, 1), "tipo": "", "clima": "", "titulo": "",
                    "contexto_tela": "", "tentativas": [], "reacao_forte": nivel / maior >= 0.7, "progresso": True,
                    "por_que": "pico de volume e de voz", "fonte": "sinais"})  # fmt: skip
    return out


# --------------------------------------------------------------------------- o pedido ao Claude


def _linhas_zonas(zonas: list) -> str:
    if not zonas:
        return "(nenhuma marcada pela regra)"
    return "\n".join(f"- {tempo_txt(z['inicio'])} a {tempo_txt(z['fim'])}: {z['tipo']}" for z in zonas)


def _linhas_picos(lista: list) -> str:
    if not lista:
        return "(sem medida de volume)"
    maior = max(n for _, n in lista) or 1.0
    return "\n".join(f"- {tempo_txt(t)} ({round(100 * n / maior)}%)" for t, n in lista)


def com_marcas(pasta: Path) -> tuple:
    """(a transcricao do pedido, a assinatura das marcas do detector de sons nela). Sem marca nenhuma: a transcricao
    como sempre foi e "" (a analise guardada antes de o detector existir continua valendo)."""
    from autoedit import eventos

    arq = Path(pasta) / "transcricao_para_claude.txt"
    texto = eventos.transcricao_com_marcas(pasta)
    if not texto or texto == arq.read_text(encoding="utf-8"):
        return texto, ""
    return texto, hashlib.sha1(texto.encode("utf-8")).hexdigest()[:12]


def sobre_as_marcas(transcricao: str) -> str:
    """O aviso do pedido sobre as marcas do detector; vazio se a transcricao nao tem nenhuma."""
    return SOBRE_AS_MARCAS if MARCA_DE_SOM.search(transcricao) else ""


def pedido(transcricao: str, episodio: dict, perfil: dict, zonas: list, lista_picos: list, duracao: float,
           cfg: dict | None = None, parte: int = 1, total: int = 1, janelas: list | None = None,
           pistas: str = "") -> str:  # fmt: skip
    """O texto do pedido de um episodio (ou de uma parte dele, se a transcricao for grande demais).
    episodio["do_ano"] = True: e uma live da retrospectiva, e nao o episodio de uma serie.
    janelas = [(inicio, fim)]: a transcricao so tem estes pedacos da live (marcar_janelas).
    pistas = o que o dono marcou na live e os picos do chat (pistas.para_o_pedido)."""
    conf = config_momentos(cfg)
    horas = max(duracao, 60.0) / 3600.0 / max(1, total)  # episodio dividido: cada parte pede so a parte dela
    de, ate = max(3, round(conf["por_hora"][0] * horas)), max(5, round(conf["por_hora"][1] * horas))
    quantos = f"de {de} a {ate} candidatos (peça mais do que vai usar: o Studio descarta metade)"
    jogo = str(perfil.get("jogo") or perfil.get("nome") or "o jogo da série")
    genero = str(perfil.get("genero") or "não informado")
    objetivo = (
        "Vamos montar um vídeo de MELHORES MOMENTOS DA SÉRIE. Agora você vai ler UM episódio e marcar os candidatos a "
        f"melhores momentos dele.\nSérie: {perfil.get('nome') or ''} · Jogo: {jogo} · Gênero: {genero}\n"
        f"Episódio {episodio.get('ep', '?')}: {episodio.get('titulo') or ''} · duração {tempo_txt(duracao)}\n\n"
    )
    regua = ""
    if episodio.get("do_ano"):
        objetivo = (
            "Vamos montar a RETROSPECTIVA DO ANO: um vídeo só, com os melhores momentos de muitas lives e jogos. Agora "
            "você vai ler UMA live (ou episódio) e marcar os candidatos a melhores momentos dela.\n"
            f"Jogo: {perfil.get('jogo') or 'não informado'} · Gênero: {genero} · Data: {episodio.get('data') or '-'}\n"
            f"Live: {episodio.get('titulo') or ''} · duração {tempo_txt(duracao)}\n\n"
        )
        regua = " A nota compara com o ano inteiro, e não só com esta live: 10 é um dos melhores momentos do ano."
    so_pedacos = ""
    if janelas:
        ate = max(2, round(sum(b - a for a, b in janelas) / CANDIDATO_A_CADA / max(1, total)))
        quantos = f"até {ate} candidatos (o Studio descarta os mais fracos)"
        so_pedacos = (
            "ATENÇÃO: a transcrição abaixo NÃO é a live inteira. São pedaços que o Studio separou porque ouviu alguma "
            "reação ali ou porque aquele ponto já tinha sido escolhido antes. Cada pedaço começa com uma linha "
            '"[=== PEDAÇO 2: 00:41:10 a 00:43:50 ===]". Cada momento tem que caber inteiro em UM pedaço, com o começo e '
            "o fim. Pedaço sem nada de bom: não marque nada dele.\n\n"
        )
    sobre = (f"ATENÇÃO: a transcrição veio dividida; esta é a PARTE {parte} de {total}. Marque só o que está nesta "
             "parte (tempos do episódio inteiro).\n\n") if total > 1 else ""  # fmt: skip
    return (
        "Você é editor do canal FamosoZora (gameplay com reação e humor). " + objetivo
        + "Regras do manual do editor (siga à risca):\n" + secoes_do_manual("B3", "B4") + "\n\n"
        + (f"{perfil['aprendizado']}\n\n" if perfil.get("aprendizado") else "")
        + "Como responder:\n"
        f"- Marque {quantos}. Seja exigente na nota (10 = imperdível; momento morno é nota baixa).{regua}\n"
        "- Cada momento tem o arco completo: inicio_setup (quando a situação começa) < pico (o lance) < fim_reacao "
        f"(o fim da reação). De {int(conf['minimo'])} a {int(conf['maximo'])} s; passou de {int(conf['maximo'])} s "
        "só se o arco pedir, explicando em por_que_longo.\n"
        "- Nenhum momento pode cair nas zonas proibidas abaixo nem nos seus trechos_nao_usar. Momentos não se "
        "sobrepõem.\n"
        f"- tipo: um de {', '.join(TIPOS)}. clima: um de {', '.join(CLIMAS)}.\n"
        f"- contexto_tela: opcional, até {CONTEXTO_MAX} letras (ex.: \"5ª tentativa\"). tentativas: só no tipo "
        "tentativas, cada tentativa com início e fim.\n"
        "- progresso: true se o momento avança a história (passou de fase, venceu o chefe, achou algo).\n"
        "- trechos_nao_usar: intro, despedida, outro, menu, loading, lobby, papo (fora do jogo) e alucinacao "
        "(frase inventada pela transcrição) que você achar além das zonas abaixo.\n\n"
        "Zonas proibidas já marcadas pela regra:\n" + _linhas_zonas(zonas) + "\n\n"
        "Os maiores picos de volume do episódio (um clutch silencioso não aparece na fala; olhe estes também):\n"
        + _linhas_picos(lista_picos) + "\n\n" + pistas + sobre_as_marcas(transcricao) + so_pedacos + sobre
        + "Responda SÓ com um JSON válido neste formato (tempos HH:MM:SS do episódio):\n" + FORMATO
        + "\n\n=== TRANSCRIÇÃO ===\n" + transcricao
    )  # fmt: skip


def _tempo(valor) -> float:
    return ler_tempo(valor)


def _sobra_em_zona(a: float, b: float, zonas: list) -> tuple:
    """(segundos dentro da zona mais invadida, a zona)."""
    pior, qual = 0.0, None
    for z in zonas:
        dentro = min(b, float(z["fim"])) - max(a, float(z["inicio"]))
        if dentro > pior:
            pior, qual = dentro, z
    return pior, qual


def validador(duracao: float, zonas: list, cfg: dict | None = None, janelas: list | None = None):
    """A funcao validar(dados) -> [erros] para o pedir_json (o Claude recebe os erros e responde de novo).
    janelas = [(inicio, fim)]: cada momento tem que caber inteiro numa delas (com 1 s de folga: a borda recua depois)."""
    conf = config_momentos(cfg)

    def validar(dados) -> list:
        if not isinstance(dados, dict) or not isinstance(dados.get("momentos"), list):
            return ['a resposta precisa ser {"trechos_nao_usar": [...], "momentos": [...]}']
        erros, proibidas = [], list(zonas)
        trechos = dados.get("trechos_nao_usar") or []
        if not isinstance(trechos, list):
            return ["trechos_nao_usar precisa ser uma lista"]
        for k, t in enumerate(trechos, 1):
            try:
                a, b = _tempo(t["inicio"]), _tempo(t["fim"])
            except (KeyError, TypeError, ValueError):
                erros.append(f"trecho_nao_usar {k}: início ou fim inválido")
                continue
            if b <= a:
                erros.append(f"trecho_nao_usar {k}: o fim vem antes do início")
            if t.get("tipo") not in zn.TIPOS:
                erros.append(f"trecho_nao_usar {k}: tipo precisa ser um de {', '.join(zn.TIPOS)}")
            proibidas.append({"inicio": a, "fim": b, "tipo": t.get("tipo") or "papo"})
        arcos = []
        for k, m in enumerate(dados["momentos"], 1):
            if not isinstance(m, dict):
                erros.append(f"momento {k}: precisa ser um objeto")
                continue
            try:
                a, p, b = _tempo(m["inicio_setup"]), _tempo(m["pico"]), _tempo(m["fim_reacao"])
            except (KeyError, TypeError, ValueError):
                erros.append(f"momento {k}: inicio_setup, pico ou fim_reacao inválido")
                continue
            if not a < p < b:
                erros.append(f"momento {k}: precisa de inicio_setup < pico < fim_reacao")
            if a < 0 or b > duracao + 1:
                erros.append(f"momento {k}: fora do episódio (ele tem {tempo_txt(duracao)})")
            elif janelas and not any(x - 1 <= a and b <= y + 1 for x, y in janelas):
                erros.append(f"momento {k}: não cabe inteiro em nenhum dos pedaços enviados (um momento não passa de um "
                             "pedaço para o outro)")  # fmt: skip
            dur = b - a
            if dur < conf["minimo"]:
                erros.append(f"momento {k}: tem {dur:.0f} s; o mínimo é {conf['minimo']:.0f} s")
            if dur > conf["maximo"] and not str(m.get("por_que_longo") or "").strip():
                erros.append(f"momento {k}: tem {dur:.0f} s (máximo {conf['maximo']:.0f} s): encurte ou explique "
                             "em por_que_longo")  # fmt: skip
            try:
                nota = float(m.get("nota"))
                if not 1 <= nota <= 10:
                    raise ValueError
            except (TypeError, ValueError):
                erros.append(f"momento {k}: nota precisa ser de 1 a 10")
            if m.get("tipo") not in TIPOS:
                erros.append(f"momento {k}: tipo precisa ser um de {', '.join(TIPOS)}")
            if m.get("clima") not in CLIMAS:
                erros.append(f"momento {k}: clima precisa ser um de {', '.join(CLIMAS)}")
            if not str(m.get("titulo") or "").strip():
                erros.append(f"momento {k}: falta o titulo")
            if not str(m.get("por_que") or "").strip():
                erros.append(f"momento {k}: falta o por_que")
            if len(str(m.get("contexto_tela") or "")) > CONTEXTO_MAX:
                erros.append(f"momento {k}: contexto_tela passa de {CONTEXTO_MAX} letras")
            for chave in ("reacao_forte", "progresso"):
                if chave in m and not isinstance(m[chave], bool):
                    erros.append(f"momento {k}: {chave} precisa ser true ou false")
            tent = m.get("tentativas") or []
            if not isinstance(tent, list):
                erros.append(f"momento {k}: tentativas precisa ser uma lista")
                tent = []
            for j, t in enumerate(tent, 1):
                try:
                    ta, tb = _tempo(t["inicio"]), _tempo(t["fim"])
                    if not (a - 0.5 <= ta < tb <= b + 0.5):
                        erros.append(f"momento {k}, tentativa {j}: precisa ficar dentro do momento")
                except (KeyError, TypeError, ValueError):
                    erros.append(f"momento {k}, tentativa {j}: início ou fim inválido")
            invadiu, zona = _sobra_em_zona(a, b, proibidas)
            if invadiu > SOBRA_NA_ZONA:
                erros.append(f"momento {k}: invade {invadiu:.0f} s da zona proibida {zona['tipo']} "
                             f"({tempo_txt(zona['inicio'])} a {tempo_txt(zona['fim'])})")  # fmt: skip
            arcos.append((a, b, k))
        arcos.sort()
        for (_a1, b1, k1), (a2, _b2, k2) in zip(arcos, arcos[1:]):
            if a2 < b1 - SOBREPOR:
                erros.append(f"os momentos {k1} e {k2} se sobrepõem")
        return erros

    return validar


def normalizar(respostas: list, duracao: float) -> tuple:
    """As respostas (uma por parte) -> (momentos, trechos_nao_usar), tempos em segundos e ids estaveis
    ("ep03_01"). Momento de uma parte que sobrepoe o de outra: fica o de nota maior."""
    momentos, trechos = [], []
    for r in respostas:
        r = r or {}
        for t in r.get("trechos_nao_usar") or []:
            trechos.append({"inicio": round(_tempo(t["inicio"]), 3), "fim": round(_tempo(t["fim"]), 3),
                            "tipo": t.get("tipo") if t.get("tipo") in zn.TIPOS else "papo"})  # fmt: skip
        for m in r.get("momentos") or []:
            a, p, b = _tempo(m["inicio_setup"]), _tempo(m["pico"]), _tempo(m["fim_reacao"])
            momentos.append({
                "inicio": round(max(0.0, a), 3), "pico": round(p, 3), "fim": round(min(duracao, b), 3),
                "nota": max(1.0, min(10.0, float(m["nota"]))), "tipo": m["tipo"], "clima": m["clima"],
                "titulo": str(m.get("titulo") or "").strip(), "contexto_tela": str(m.get("contexto_tela") or ""),
                "tentativas": [[round(_tempo(t["inicio"]), 3), round(_tempo(t["fim"]), 3)]
                               for t in m.get("tentativas") or []],
                "reacao_forte": bool(m.get("reacao_forte")), "progresso": bool(m.get("progresso", True)),
                "por_que": str(m.get("por_que") or "").strip(),
                "por_que_longo": str(m.get("por_que_longo") or "").strip(), "fonte": "claude",
            })  # fmt: skip
    ficam = []
    for m in sorted(momentos, key=lambda m: (-m["nota"], m["inicio"])):
        if all(m["fim"] <= x["inicio"] + SOBREPOR or m["inicio"] >= x["fim"] - SOBREPOR for x in ficam):
            ficam.append(m)
    ficam.sort(key=lambda m: m["inicio"])
    return ficam, trechos


def com_ids(momentos: list, ep: int) -> list:
    return [{"id": f"ep{int(ep):02d}_{k:02d}", "ep": int(ep), **m} for k, m in enumerate(momentos, 1)]


def nas_fronteiras(momentos: list, palavras: list, duracao: float) -> list:
    """Fase 5: comeco e fim de cada momento na fronteira de palavra ou silencio (autoedit/bordas.py).
    1.21.0: dois vizinhos nunca passam a repetir a mesma cena. Cada borda pode andar ate 8 s atras de uma pausa e, com
    fala corrida, uma cruzava com a outra."""
    from autoedit import bordas

    if not palavras:
        return momentos
    p = bordas.Pausas(palavras)
    novos = [{**m, "inicio": a, "fim": b}
             for m in momentos for a, b in [bordas.ajustar(m["inicio"], m["fim"], p, duracao)]]  # fmt: skip
    fila = sorted(range(len(momentos)), key=lambda k: momentos[k]["inicio"])
    for x, y in zip(fila, fila[1:]):
        if novos[y]["inicio"] < novos[x]["fim"]:
            t = bordas.divisa(momentos[x]["fim"], momentos[y]["inicio"], p)
            if novos[x]["inicio"] < t < novos[y]["fim"]:
                novos[x]["fim"] = novos[y]["inicio"] = t
    return [{**m, "inicio": round(m["inicio"], 3), "fim": round(m["fim"], 3),
             "pico": round(min(max(m["pico"], m["inicio"]), m["fim"]), 3)} for m in novos]  # fmt: skip


def fora_das_zonas(momentos: list, zonas: list, cfg: dict | None = None, palavras: list | None = None) -> list:
    """Recua as bordas de cada momento para fora das zonas finais (regra + Claude); sai se ficar curto demais. A borda
    que recuou vai para uma pausa da fala, para dentro do momento (1.21.0: antes ela cortava a palavra ao meio)."""
    from autoedit import bordas

    minimo = config_momentos(cfg)["minimo"]
    p, out = bordas.Pausas(palavras) if palavras and zonas else None, []
    for m in momentos:
        dentro = zn.encaixar(m["inicio"], m["fim"], zonas, minimo) if zonas else (m["inicio"], m["fim"])
        if dentro is None:
            continue
        a, b = dentro
        if p and (a, b) != (m["inicio"], m["fim"]):
            a, b = bordas.para_dentro(a, b, p, a > m["inicio"], b < m["fim"])
        out.append({**m, "inicio": round(a, 3), "fim": round(b, 3), "pico": round(min(max(m["pico"], a), b), 3)})
    return out


def _marca(zonas: list) -> str:
    texto = json.dumps([[round(z["inicio"], 1), round(z["fim"], 1), z["tipo"]] for z in zonas])
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()[:12]


def _ainda_vale(guardado: dict | None, ajustes: dict) -> dict | None:
    """Os momentos guardados servem se tudo e igual e ja foram pedidos pelo menos tantos por hora quanto agora
    (quem diminui a duracao do video nao precisa perguntar de novo ao Claude). Os marcados antes de o Studio saber
    escutar risadas e gritos (sem "marcas") tambem servem: so por isso a serie inteira nao e pedida outra vez."""
    velhos = (guardado or {}).get("ajustes")
    if not isinstance(velhos, dict):
        return None
    novos = ajustes if "marcas" in velhos else {k: v for k, v in ajustes.items() if k != "marcas"}
    if {**velhos, "por_hora": 0} != {**novos, "por_hora": 0}:
        return None
    return guardado if velhos.get("por_hora", POR_HORA[1]) >= ajustes["por_hora"] else None


def marcar(pasta: Path, video: Path, duracao: float, episodio: dict, perfil: dict | None = None,
           pedir=None, cancelar=None, avisar=print, cfg: dict | None = None) -> dict:  # fmt: skip
    """Os momentos de UM episodio (projeto leve do episodio). pedir(pedido, validar) = o Claude de teste.
    Devolve {"momentos", "trechos_nao_usar", "zonas", "fonte": "claude" | "sinais", "aviso"}."""
    from autoedit import banco_momentos, pistas
    from autoedit.analisar import palavras_do_projeto
    from nucleo import claude_local

    pasta, video, perfil = Path(pasta), Path(video), perfil or {}
    cfg = cfg if cfg is not None else carregar_config()
    conf = config_momentos(cfg)
    ep = int(episodio.get("ep") or 1)
    da_live = pistas.ler(pasta, video, duracao, cfg)  # o que o dono marcou durante a live e os picos do chat
    zonas_regra = zn.calcular(pasta, duracao, perfil)["zonas"]  # sem as do Claude (elas sao refeitas no fim)
    arq_txt = pasta / "transcricao_para_claude.txt"
    transcricao, marcas = com_marcas(pasta)
    usar_claude = pedir is not None or claude_local.disponivel()
    ajustes = {"transcricao": int(arq_txt.stat().st_mtime) if arq_txt.exists() else 0, "zonas": _marca(zonas_regra),
               "modelo": conf["modelo"], "jogo": perfil.get("jogo") or "", "genero": perfil.get("genero") or "",
               "limites": [conf["minimo"], conf["maximo"]], "por_hora": conf["por_hora"][1]}  # fmt: skip
    if marcas:  # so entra quando existe: o que foi guardado sem o detector nao e pedido de novo por nada
        ajustes["marcas"] = marcas
    if sinal := pistas.assinatura(da_live):
        ajustes["pistas"] = sinal
    arq = pasta_analise(pasta) / ARQUIVO
    pronto = _ainda_vale(cache_valido(arq, video, VERSAO), ajustes)
    if pronto and not (pronto.get("fonte") == "sinais" and usar_claude):  # sem o Claude antes, com ele agora: refaz
        zn.calcular(pasta, duracao, perfil, pronto.get("trechos_nao_usar") or [])
        return pronto
    vol = volumes(pasta, video, duracao)
    aviso, fonte, trechos = "", "claude", []
    if usar_claude and arq_txt.exists():
        lista_picos = picos(vol, max(PICOS_NO_PEDIDO, round(15 * duracao / 3600)), PICOS_SEPARADOS)
        partes = claude_local.dividir_transcricao(transcricao)
        pedidos = [pedido(p, episodio, perfil, zonas_regra, lista_picos, duracao, cfg, k, len(partes),
                          pistas=pistas.para_o_pedido(da_live)) for k, p in enumerate(partes, 1)]  # fmt: skip
        validar = validador(duracao, zonas_regra, cfg)
        try:
            if pedir:
                respostas = [pedir(p, validar) for p in pedidos]
            else:
                parar = cancelar or threading.Event()
                respostas = [claude_local.pedir_json(p, validar, parar, avisar, conf["modelo"]) for p in pedidos]
            momentos, trechos = normalizar(respostas, duracao)
        except claude_local.Cancelado:
            raise
        except Exception as e:  # noqa: BLE001 - o Claude falhou: fica pelos sinais, com aviso
            if claude_local.esperar_o_claude(e):
                raise
            fonte, aviso = "sinais", f"O Claude não conseguiu marcar os momentos ({e}); usei os picos de volume."
    else:
        fonte = "sinais"
        aviso = (
            "Sem o Claude Code: os momentos foram escolhidos pelos picos de volume e de voz."
            if arq_txt.exists()
            else "Sem transcrição: os momentos foram escolhidos pelos picos de volume."
        )
    zonas_finais = zn.calcular(pasta, duracao, perfil, trechos)["zonas"]
    if fonte == "sinais":
        momentos = pelos_sinais(vol, palavras_do_projeto(pasta), duracao, zonas_finais, cfg)
    momentos = pistas.completar(momentos, da_live["marcas"])
    palavras = palavras_do_projeto(pasta)
    momentos = com_ids(fora_das_zonas(nas_fronteiras(momentos, palavras, duracao), zonas_finais, cfg, palavras), ep)
    dados = {"ep": ep, "momentos": momentos, "trechos_nao_usar": trechos, "fonte": fonte, "aviso": aviso}
    gravar_cache(arq, video, VERSAO, dados, ajustes)
    banco_momentos.guardar_projeto(pasta)  # o banco de momentos do ano (nunca da erro)
    return {"versao": VERSAO, "ajustes": ajustes, **dados}


# --------------------------------------------------------------------------- so alguns pedacos da live


def _parte_util(a: float, b: float, pausas) -> tuple:
    """O pedaco sem a fala que o corte do som pode ter partido: se alguem fala colado na beirada, ela anda ate a pausa
    mais perto (ou, sem pausa, ate o comeco/fim de uma palavra inteira)."""
    from autoedit.bordas import LONGE

    p = pausas.dentro(a)
    if a > 0.05 and p and p[1] - a < FALA_COLADA:
        q = pausas.depois(p[1] + 0.001)
        k = bisect_left(pausas.comecos, a + APARAR_MAX)
        limite = pausas.comecos[k] if k < len(pausas.comecos) else b
        a = min(q[0] + LONGE if q else limite, limite)
    p = pausas.dentro(b)
    if p and p[0] > a and b - p[0] < FALA_COLADA:
        q = pausas.antes(p[0] - 0.001)
        antes = [f for _i, f in pausas.palavras[: bisect_left(pausas.comecos, b - APARAR_MAX)]][-1:]
        limite = antes[0] if antes else a
        b = max(q[1] - LONGE if q else limite, limite)
    return round(a, 3), round(b, 3)


def _em_qual(pedacos: list, t: float) -> dict | None:
    return next((p for p in pedacos if p["inicio"] - 1 <= t <= p["fim"] + 1), None)


def _dentro_do_pedaco(momentos: list, pedacos: list, minimo: float) -> list:
    """Cada momento fica dentro do pedaco em que esta o pico dele: a borda que passou recua; sobrou pouco, ele sai."""
    out = []
    for m in momentos:
        p = _em_qual(pedacos, m["pico"])
        a, b = (max(m["inicio"], p["inicio"]), min(m["fim"], p["fim"])) if p else (0.0, 0.0)
        if b - a >= minimo:
            out.append({**m, "inicio": round(a, 3), "fim": round(b, 3), "pico": round(min(max(m["pico"], a), b), 3)})
    return out


def marcar_janelas(pasta: Path, video: Path, duracao: float, episodio: dict, janelas: list, perfil: dict | None = None,
                   reserva=(), preparo: dict | None = None, pedir=None, cancelar=None, avisar=print,
                   cfg: dict | None = None, marcas=()) -> dict:  # fmt: skip
    """Como o marcar(), lendo so alguns pedacos da live (a triagem do ano). janelas = [{"inicio", "fim", "pista" (o que ja
    se sabe daquele ponto; pode faltar)}]; nenhum momento passa de um pedaco para outro. preparo = onde o video acaba sem
    o outro do canal (zonas.achar). Guarda em analise\\momentos_janelas.json, pedaco por pedaco: o que o Claude ja leu nao
    e pedido de novo. reserva = momentos pelos sinais, para os pedacos que ficarem sem o Claude. marcas = o que o dono
    marcou durante a live (pistas.ler): cada ponto dele que estiver nos pedacos vira momento.
    Devolve {"momentos" (o mesmo formato do marcar), "trechos_nao_usar", "fonte", "aviso", "pedidos" (quantos fez)}."""
    from autoedit import banco_momentos, bordas, eventos, pistas
    from autoedit.analisar import palavras_do_projeto
    from nucleo import claude_local

    pasta, video, perfil = Path(pasta), Path(video), perfil or {}
    cfg = cfg if cfg is not None else carregar_config()
    conf, ep = config_momentos(cfg), int(episodio.get("ep") or 1)
    palavras = palavras_do_projeto(pasta)
    pausas = bordas.Pausas(palavras)
    regra = zn.achar(pasta, duracao, perfil, preparo=preparo)["zonas"]
    vale_para = [conf["modelo"], conf["minimo"], conf["maximo"], perfil.get("jogo") or "", perfil.get("genero") or ""]
    pedacos = []
    for j in janelas:
        a, b = _parte_util(float(j["inicio"]), float(j["fim"]), pausas)
        if b - a < conf["minimo"]:
            continue
        falas = [x for x in eventos.transcricao_com_marcas(pasta, a, b).splitlines() if x != "[...]"]
        pista = [f"({j['pista']})"] if j.get("pista") else []
        texto = "\n".join(pista + (falas or ["(ninguém fala neste pedaço)"]))
        zonas = [z for z in regra if z["fim"] > a and z["inicio"] < b]
        marca = json.dumps([round(a, 1), round(b, 1), texto, _marca(zonas), vale_para], ensure_ascii=False)
        pedacos.append({"inicio": a, "fim": b, "texto": texto, "zonas": zonas,
                        "marca": hashlib.sha1(marca.encode("utf-8")).hexdigest()[:12]})  # fmt: skip
    arq = pasta_analise(pasta) / ARQUIVO_JANELAS
    velho = cache_valido(arq, video, VERSAO_JANELAS) or {}
    lidos = {j["marca"] for j in velho.get("janelas") or [] if j.get("fonte") == "claude"}
    faltam = [p for p in pedacos if p["marca"] not in lidos]
    usar_claude = pedir is not None or claude_local.disponivel()
    aviso, novos, trechos, pedidos = "", [], [], []
    if faltam and usar_claude:
        limites = [(p["inicio"], p["fim"]) for p in faltam]
        inteira = len(limites) == 1 and limites[0][1] - limites[0][0] >= 0.9 * duracao
        corpo = faltam[0]["texto"] if inteira else "\n\n".join(
            f"[=== PEDAÇO {k}: {tempo_txt(p['inicio'])} a {tempo_txt(p['fim'])} ===]\n{p['texto']}"
            for k, p in enumerate(faltam, 1))  # fmt: skip
        zonas = [z for p in faltam for z in p["zonas"]]
        lista_picos = _picos_dentro(volumes_guardados(pasta, video), limites)
        partes = claude_local.dividir_transcricao(corpo)
        pedidos = [pedido(p, episodio, perfil, zonas, lista_picos, duracao, cfg, k, len(partes),
                          None if inteira else limites) for k, p in enumerate(partes, 1)]  # fmt: skip
        validar = validador(duracao, zonas, cfg, limites)
        parar = cancelar or threading.Event()
        try:
            respostas = [pedir(p, validar) if pedir else claude_local.pedir_json(p, validar, parar, avisar, conf["modelo"])
                         for p in pedidos]  # fmt: skip
            novos, trechos = normalizar(respostas, duracao)
        except claude_local.Cancelado:
            raise
        except Exception as e:  # noqa: BLE001 - o Claude falhou: estes pedacos ficam pelos sinais, com aviso
            usar_claude = False
            aviso = f"O Claude não conseguiu marcar os momentos ({e}); usei os sons e o que já tinha sido escolhido."
    elif faltam:
        aviso = "Sem o Claude Code: os momentos foram escolhidos pelos sons e pelo que já tinha sido escolhido."
    if faltam and not usar_claude:
        novos = [m for m in reserva if _em_qual(faltam, m["pico"])]
    novos = pistas.completar(novos, marcas, dentro=[(p["inicio"], p["fim"]) for p in faltam])
    finais = zn.achar(pasta, duracao, perfil, trechos, preparo=preparo)["zonas"]
    novos = _dentro_do_pedaco(nas_fronteiras(novos, palavras, duracao), faltam, conf["minimo"])
    novos = fora_das_zonas(novos, finais, cfg, palavras)
    # no arquivo ficam todos os pedacos ja lidos (tambem os que nao entraram desta vez); os refeitos trocam os velhos
    ficam = [j for j in velho.get("janelas") or []
             if not any(j["inicio"] < p["fim"] and p["inicio"] < j["fim"] for p in faltam)]  # fmt: skip
    velhos = [m for m in velho.get("momentos") or [] if _em_qual(ficam, m["pico"])]
    fonte = "claude" if usar_claude else "sinais"
    todos = sorted([{k: v for k, v in m.items() if k not in ("id", "ep")} for m in velhos + novos],
                   key=lambda m: m["inicio"])  # fmt: skip
    dados = {
        "ep": ep, "fonte": "sinais" if faltam and not usar_claude else "claude", "aviso": aviso,
        "momentos": com_ids(todos, ep),
        "janelas": ficam + [{**{k: p[k] for k in ("inicio", "fim", "marca")}, "fonte": fonte} for p in faltam],
        "trechos_nao_usar": [t for t in velho.get("trechos_nao_usar") or []
                             if _em_qual(ficam, (t["inicio"] + t["fim"]) / 2)] + trechos,
    }  # fmt: skip
    if faltam:
        gravar_cache(arq, video, VERSAO_JANELAS, dados)
        banco_momentos.guardar_projeto(pasta)  # o banco de momentos do ano (nunca da erro)
    return {**dados, "momentos": [m for m in dados["momentos"] if _em_qual(pedacos, m["pico"])], "pedidos": len(pedidos)}


def _picos_dentro(vol: list, limites: list) -> list:
    """Os maiores picos de volume que caem dentro dos pedacos [(inicio, fim)]: uns 3 por pedaco."""
    import numpy as np

    todos, so_dentro = np.asarray(vol, dtype=float), np.zeros(len(vol))
    for a, b in limites:
        so_dentro[int(a / PASSO) : int(b / PASSO)] = todos[int(a / PASSO) : int(b / PASSO)]
    quantos = min(PICOS_NO_PEDIDO, 3 * len(limites) + 3)
    return [(t, n) for t, n in picos(so_dentro.tolist(), quantos, PICOS_SEPARADOS) if n > 0]


def guardados(pasta: Path) -> list | None:
    """Os momentos ja marcados deste episodio (None = ainda nao marcou)."""
    dados = ler_json(Path(pasta) / "analise" / ARQUIVO, None)
    return dados.get("momentos") if isinstance(dados, dict) and dados.get("momentos") is not None else None
