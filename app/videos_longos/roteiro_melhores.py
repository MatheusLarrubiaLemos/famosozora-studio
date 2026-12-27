# ROTEIRO DOS MELHORES MOMENTOS DE SERIE (1.20.0, Fase 4): decide quanto o video dura, pre-seleciona os momentos
# e monta o roteiro (ordem, blocos por episodio, cartelas, climax, musica, Top 10, titulo, capitulos, thumbs).
#   1. Duracao: horas de gameplay x mm_min_por_hora (6 min por hora desde a 1.21.0; antes eram 2, e 44 min foi pouco
#      para muitas horas), limitado pelo "material bom" (soma dos momentos de nota >= mm_nota_minima); piso de 60 min
#      (so se houver material); acima de mm_teto_parte (150 min) propoe Parte 1 / Parte 2 por arco (grupos de
#      episodios seguidos).
#   2. Pre-selecao pelo Studio: o melhor de cada episodio e depois os de maior nota, ate 2x o alvo. Um episodio leva no
#      maximo o dobro da parte justa dele (pelo tamanho) e uns 25% do video.
#   3. O Claude (mm_modelo_roteiro) monta o roteiro com as regras B1, B2, B6, B7 e B9 do manual; o validador confere
#      (1o momento forte, cada bloco abrindo forte, episodios em ordem, tetos de efeitos, termina no pico).
#      Sem o Claude: o Studio monta um roteiro simples com as mesmas regras.
# A ordem do roteiro VALE (nada de reordenar por tempo depois). Saida: <projeto da serie>\roteiro.json.
import math
import threading
from collections import Counter
from pathlib import Path

from autoedit import momentos_v2
from autoedit import zonas as zn
from nucleo import efeitos_video, memes
from nucleo import pedido as pedido_do_video
from nucleo.comum import carregar_config, gravar_json, ler_json, ler_tempo, rodar, tempo_txt
from publicacao import jeito_do_canal
from videos_longos import dois_sinais, perfil_serie, video_inteiro

VERSAO = 1
ARQUIVO = "roteiro.json"
EFEITOS = ("camera", "zoom", "flash", "lento", "texto")
# os do nivel de zoeira (nucleo/efeitos_video.ZOEIRA): meme do dono, preto e branco na falha e o deslize na entrada da piada
MEME, FALHA, NA_PIADA = "meme", "falha", "whip"
EFEITOS_ZOEIRA = (MEME, FALHA, NA_PIADA)
MEME_DO_TIPO = {"fail": "falha", "tentativas": "falha", "risada": "risada", "susto": "susto", "clutch": "vitoria",
                "virada": "vitoria", "chefe": "vitoria"}  # fmt: skip
TIPOS_DE_PIADA = ("risada", "fail", "susto")
PREPARACAO_MAX = 12.0  # o corte melhor comeca no maximo tanto antes de onde comecava (s)
FRASE_MAX = 8.0  # ...e espera no maximo tanto a frase acabar (s)
REACAO_MAX = 10.0  # ...ou a risada
MOTIVOS_MUSICA = ("cartela", "montagem", "climax", "acao")
FAIXA_DURACAO = (0.75, 1.25)  # o roteiro do Claude fica entre 75% e 125% do alvo
GENEROS_COM_FLASH = ("terror", "horror", "susto")  # o perfil libera flash no susto
CAPITULO_MINIMO = 10.0  # o YouTube pede capitulos de pelo menos 10 s
LEVE_NOTA = 8.0  # momento "leve" (manual B2) = nao avanca a historia E tem nota abaixo disso (piada forte nao e leve)
LEVE_A_CADA = 4  # no maximo 1 leve a cada tantos momentos do bloco (bloco curto: 1)
ABERTURA = "abertura"  # "papel" do bloco que comeca o video direto na acao (so na retrospectiva)


def config_roteiro(cfg: dict | None = None, perfil: dict | None = None) -> dict:
    """Os numeros do config.json (mm_*) que o roteiro usa, ja com o perfil da serie por cima."""
    cfg = cfg if cfg is not None else carregar_config()
    perfil = perfil or {}

    def num(chave, padrao, minimo=None, maximo=None):
        try:
            v = float(cfg.get(chave, padrao))
        except (TypeError, ValueError):
            v = float(padrao)
        if minimo is not None:
            v = max(minimo, v)
        return min(maximo, v) if maximo is not None else v

    top10, inteiro = perfil.get("top10"), video_inteiro.ligado(cfg)
    return {
        "inteiro": inteiro,  # um video so, sem cartelas (video_inteiro.py)
        "modelo": str(cfg.get("mm_modelo_roteiro") or "opus"),
        "min_por_hora": momentos_v2.minutos_por_hora(cfg),
        "nota_minima": num("mm_nota_minima", 7, 1, 10),
        "piso": num("mm_piso_min", 60, 0) * 60,
        "teto_parte": num("mm_teto_parte", 150, 30) * 60,
        "por_ep_max": int(num("mm_por_ep_max", 0, 0)),  # 0 = o Studio calcula pelo tamanho do episodio
        "teto_por_ep": num("mm_teto_por_ep", 0.25, 0.05, 1),
        "abertura": "trailer" if cfg.get("mm_abertura") == "trailer" else "direto",
        "ordem_por_episodio": bool(cfg.get("mm_ordem_por_episodio", True)),
        "cartela": 0.0 if inteiro else num("mm_cartela_duracao", 1.2, 0.5, 3),
        "respiro": num("mm_respiro", 0.7, 0, 2),
        "flash_min": num("mm_teto_flash_min", 15, 1),
        "camera_min": num("mm_teto_camera_min", 3, 0.5),
        "zoom_min": num("mm_teto_zoom_min", 1, 0.25),
        "meme_min": num("mm_teto_meme_min", 4, 0.5),
        "pb_min": float(efeitos_video.catalogo()["efeitos"].get(FALHA, {}).get("a_cada_min") or 6),
        "piada_min": 1.0,  # o deslize na entrada da piada (so no "doido")
        "texto_impacto": bool(cfg.get("mm_texto_impacto", False)),
        "top10": bool(cfg.get("mm_top10", True)) if top10 is None else bool(top10),
        "shorts_nota": num("mm_shorts_nota", 9, 1, 10),
        "alvo_perfil": perfil.get("duracao_alvo_min"),
        "flash_livre": any(g in str(perfil.get("genero") or "").lower() for g in GENEROS_COM_FLASH),
    }


def config_do_projeto(conf: dict, pasta, perfil: dict | None = None, cfg: dict | None = None) -> dict:
    """Os numeros do roteiro com o nivel de zoeira deste projeto e "confirmado" (o dono clicou em Fazer tudo no pedido dele)."""
    cfg = cfg if cfg is not None else carregar_config()
    conf = efeitos_video.com_zoeira(conf, efeitos_video.nivel_da_zoeira(pasta, perfil, cfg))
    return {**conf, "confirmado": pedido_do_video.confirmado(pedido_do_video.valendo(pasta, cfg))}


def com_ofertas(conf: dict, cfg: dict) -> tuple:
    """(conf com o que o roteiro pode pedir alem dos EFEITOS, avisos). Meme so existe se o nivel deixa e ha arquivo na pasta; o
    preto e branco da falha, so com pedido confirmado (projeto de antes do pedido continua com os efeitos de sempre)."""
    memes.preparar_pasta()
    tem, avisos = memes.listar() if conf["meme_min"] and cfg.get("mm_memes", True) else ({}, [])
    ofertas = ((MEME,) if tem else ()) + ((FALHA,) if conf.get("confirmado") else ())
    return {**conf, "ofertas": ofertas, "memes": list(tem)}, avisos


def regra_da_zoeira(conf: dict) -> str:
    """As linhas do pedido ao Claude sobre os efeitos do nivel de zoeira ("" = nenhum: o pedido fica igual ao de antes)."""
    out, ofertas = "", conf.get("ofertas") or ()
    if MEME in ofertas:
        out += (f"- efeitos do tipo meme (o canal tem os arquivos; você escolhe só a categoria e o instante): no máximo 1 a cada "
                f"{_numero(conf['meme_min'])} min, com \"categoria\" uma de {', '.join(conf['memes'])}. Só logo depois de uma piada "
                "ou reação que aparece em \"som\"; nunca em momento triste ou de história.\n")  # fmt: skip
    if FALHA in ofertas:
        out += (f"- efeitos do tipo falha (a imagem fica preto e branco por 1 s): no máximo 1 a cada {_numero(conf['pb_min'])} min, no "
                "instante de uma morte ou erro com reação em \"som\".\n")  # fmt: skip
    return out


def _numero(x) -> str:
    return f"{float(x):.3g}".replace(".", ",")


def _regra_do_flash(conf: dict) -> str:
    if conf["flash_min"] is None:
        return "flash NENHUM"
    return ("flash livre nos sustos (série de terror)" if conf["flash_livre"] else f"flash 1 a cada {conf['flash_min']:g} min")


def _dur(m: dict) -> float:
    return float(m["fim"]) - float(m["inicio"])


def bloco_de(m: dict):
    """O bloco do momento: na serie, o episodio dele. Na retrospectiva (roteiro_retrospectiva.py) um bloco e um jogo,
    um tema, a abertura ou o final, e "ep" continua sendo so de qual video ele sai."""
    return m["ep"] if m.get("bloco") is None else m["bloco"]


def bloco_da_peca(p: dict):
    """O mesmo, numa peca do render (o "_" do nome diz que ele nao muda a imagem: trocar de bloco nao refaz a peca)."""
    return p.get("_bloco", p["ep"])


def rotulo_de(m: dict) -> str:
    """De onde o momento vem, para o selo, a revisao e os avisos: "EP 3", ou "Hytale · marco" na retrospectiva."""
    return str(m.get("rotulo") or "") or f"EP {m['ep']}"


# --------------------------------------------------------------------------- 1. duracao


def horas_de_gameplay(episodios: list) -> float:
    """Soma do que sobra de cada episodio fora das zonas (intro, despedida, outro...), em horas.
    episodios = [{"duracao", "fim_util", "zonas"}]."""
    total = 0.0
    for e in episodios:
        util = float(e.get("fim_util") or e.get("duracao") or 0)
        total += max(0.0, util - zn.segundos_em_zona([(0.0, util)], zn.juntar(list(e.get("zonas") or []))))
    return total / 3600.0


def duracao_alvo(momentos: list, horas: float, conf: dict) -> dict:
    """{alvo, material_bom, horas, partes_sugeridas, texto} em segundos. O material manda: nunca passa do que
    os momentos bons aguentam."""
    bom = sum(_dur(m) for m in momentos if m["nota"] >= conf["nota_minima"])
    try:
        pedido = float(conf.get("alvo_perfil") or 0) * 60  # o dono escreveu a duracao: vale ela
    except (TypeError, ValueError):
        pedido = 0.0
    # sem pedido: minutos por hora, com o piso. Com pouco material o piso vira "tudo o que e bom" (nao espreme)
    alvo = min(pedido or max(horas * conf["min_por_hora"] * 60, conf["piso"]), bom)
    partes = max(1, math.ceil(alvo / conf["teto_parte"])) if alvo else 1
    texto = f"material bom: {_hm(bom)} · alvo: {_hm(alvo)}" + (f" · {partes} partes" if partes > 1 else "")
    return {"alvo": round(alvo, 1), "material_bom": round(bom, 1), "horas": round(horas, 2),
            "partes_sugeridas": partes, "texto": texto}  # fmt: skip


def _hm(seg: float) -> str:
    minutos = int(round(seg / 60))
    return f"{minutos // 60}h{minutos % 60:02d}" if minutos >= 60 else f"{minutos} min"


# --------------------------------------------------------------------------- 2. pre-selecao


def tetos_por_episodio(eps: list, limite: float, conf: dict, horas_ep: dict | None = None) -> tuple:
    """({ep: segundos}, {ep: quantos}): ate onde um episodio pode ir na pre-selecao. A parte justa dele e pelo
    tamanho (horas_ep); ele leva ate 'teto_por_ep' do total (ou 1,5x a parte justa, se ela for grande) e ate o dobro
    dos momentos que a parte justa daria (mm_por_ep_max > 0 = o numero que o dono escreveu)."""
    horas_ep = horas_ep or {}
    todas = sum(horas_ep.get(ep, 0) for ep in eps)
    tempo, quantos = {}, {}
    for ep in eps:
        justo = horas_ep.get(ep, 0) / todas if todas > 0 else 1.0 / len(eps)
        tempo[ep] = max(conf["teto_por_ep"], 1.5 * justo) * limite  # com poucos episodios o teto de 25% nao cabe
        quantos[ep] = conf["por_ep_max"] or max(5, math.ceil(2 * justo * limite / momentos_v2.MOMENTO_TIPICO))
    return tempo, quantos


def pre_selecionar(momentos: list, alvo: float, conf: dict, horas_ep: dict | None = None) -> tuple:
    """Os candidatos (ate 2x o alvo), com pelo menos 1 de cada episodio bom e nenhum episodio tomando conta.
    Devolve (candidatos na ordem do episodio e do tempo, avisos)."""
    if not momentos or alvo <= 0:
        return [], []
    eps = sorted({m["ep"] for m in momentos})
    limite = 2.0 * alvo
    teto_tempo, teto_quantos = tetos_por_episodio(eps, limite, conf, horas_ep)
    por_ep, tempo_ep, escolhidos, total, avisos = Counter(), Counter(), [], 0.0, []
    pegos = set()

    def cabe(m):
        ep = m["ep"]
        return por_ep[ep] < teto_quantos[ep] and tempo_ep[ep] + _dur(m) <= teto_tempo[ep]

    def pega(m):
        nonlocal total
        escolhidos.append(m)
        pegos.add(m["id"])
        por_ep[m["ep"]] += 1
        tempo_ep[m["ep"]] += _dur(m)
        total += _dur(m)

    for ep in eps:  # o melhor de cada episodio (se for bom)
        melhor = max((m for m in momentos if m["ep"] == ep), key=lambda m: (m["nota"], -m["inicio"]))
        if melhor["nota"] >= conf["nota_minima"]:
            pega(melhor)
        else:
            avisos.append(f"Episódio {ep}: nenhum momento com nota {conf['nota_minima']:g} ou mais (fica de fora).")
    for m in sorted(momentos, key=lambda m: (-m["nota"], m["ep"], m["inicio"])):
        if total >= limite:
            break
        if m["id"] in pegos or not cabe(m) or (total >= 1.5 * alvo and m["nota"] < conf["nota_minima"]):
            continue
        pega(m)
    return sorted(escolhidos, key=lambda m: (m["ep"], m["inicio"])), avisos


def dividir_em_partes(candidatos: list, alvo: float, conf: dict) -> list:
    """Parte 1 / Parte 2...: grupos de episodios seguidos com o material parecido. [{de_ep, ate_ep}]."""
    eps = sorted({m["ep"] for m in candidatos})
    n = max(1, math.ceil(alvo / conf["teto_parte"])) if alvo else 1
    if n <= 1 or len(eps) < 2:
        return [{"de_ep": eps[0], "ate_ep": eps[-1]}] if eps else []
    n = min(n, len(eps))
    por_ep = Counter()
    for m in candidatos:
        por_ep[m["ep"]] += _dur(m)
    total, partes, atual, soma = sum(por_ep.values()), [], [], 0.0
    for k, ep in enumerate(eps):
        atual.append(ep)
        soma += por_ep[ep]
        faltam_partes = n - len(partes) - 1
        faltam_eps = len(eps) - k - 1
        if faltam_partes and (soma >= total * (len(partes) + 1) / n or faltam_eps == faltam_partes):
            partes.append({"de_ep": atual[0], "ate_ep": atual[-1]})
            atual = []
    if atual:
        partes.append({"de_ep": atual[0], "ate_ep": atual[-1]})
    return partes


# --------------------------------------------------------------------------- 3. roteiro

FORMATO = """{
  "ordem": ["ep01_03", "ep01_01", "ep02_02"],
  "partes": [{"de_ep": 1, "ate_ep": 2}],
  "blocos": [{"ep": 1, "cartela": "EP 1 · começando a aventura", "clima_musica": "engracado", "abre_com": "ep01_03"}],
  "climax": ["ep02_02"],
  "efeitos": [{"id": "ep02_02", "tipo": "camera", "tempo": "00:00:12", "texto": "só no tipo texto"}],
  "musica": [{"id_ou_cartela": "cartela:1", "inicio_rel": 0, "fim_rel": 8, "clima": "engracado", "motivo": "cartela"}],
  "top10": [{"posicao": 1, "id": "ep02_02"}],
  "titulo": "...", "titulo_en": "...", "descricao": "...", "descricao_en": "...",
  "capitulos": [{"tempo_relativo": "00:00:00", "titulo": "EP 1 · começando a aventura",
                 "titulo_en": "EP 1 · the adventure begins"}],
  "thumbs": [{"id": "ep02_02", "tempo": "00:00:12", "ideia": "rosto gritando + a ponte caindo"}],
  "shorts": [{"id": "ep02_02"}]
}"""


MARCADO = " | MARCADO PELO DONO"


def sobre_os_marcados(candidatos: list) -> str:
    """O aviso do pedido sobre os momentos que o dono marcou durante a live (autoedit/pistas.py); "" se nao tem nenhum."""
    if not any(m.get("marcado") for m in candidatos):
        return ""
    return ("Os candidatos com MARCADO PELO DONO são pontos em que ele apertou o botão durante a live. É a pista mais "
            "forte que existe: só deixe um deles de fora se ele repetir outro que já entrou.\n\n")  # fmt: skip


def _linha_candidato(m: dict, som: str = "") -> str:
    return (f"{m['id']} | EP {m['ep']} | {_dur(m):.0f} s | nota {m['nota']:g} | {m.get('tipo') or '-'} | "
            f"{m.get('clima') or '-'} | {m.get('titulo') or '-'} | progresso: {'sim' if m.get('progresso') else 'não'}"
            f" | som: {som or '-'} | {m.get('por_que') or ''}" + (MARCADO if m.get("marcado") else ""))  # fmt: skip


def _regras_da_ordem(conf: dict) -> str:
    """O que o validador cobra da ordem, no pedido do roteiro."""
    if conf["inteiro"]:
        return ("- ordem: ids dos candidatos, sem repetir, na ordem em que aconteceram (episódio e, dentro dele, o tempo). "
                "blocos: um por episódio, com abre_com = o 1º momento dele na ordem.\n"
                f"- Momento leve (progresso: não E nota abaixo de {LEVE_NOTA:g}): no máximo 1 a cada {LEVE_A_CADA} do episódio "
                "(episódio curto: 1). Piada forte não é leve.\n")  # fmt: skip
    return (
        "- ordem: ids dos candidatos, sem repetir. Um bloco por episódio, episódios em ordem; dentro do bloco, o "
        "abre_com primeiro e depois ordem cronológica (o último momento do vídeo pode ser o clímax fora de ordem). "
        "Prefira abrir com o primeiro momento forte do episódio, na ordem em que aconteceu: puxar um de mais adiante só "
        "vale se ele não entregar o desfecho do que vem depois.\n"
        "- o 1º momento do vídeo tem nota 8 ou mais; cada bloco abre com nota 7 ou mais; o vídeo termina num "
        f"momento de nota 8 ou mais. Momento leve (progresso: não E nota abaixo de {LEVE_NOTA:g}): no máximo 1 a cada "
        f"{LEVE_A_CADA} do bloco (bloco curto: 1). Piada forte não é leve.\n"
    )  # fmt: skip


def pedido(candidatos: list, titulos_ep: dict, duracao: dict, perfil: dict, serie: str, conf: dict,
           partes: list, sons=None) -> str:  # fmt: skip
    """sons = o que o detector ouviu em cada momento (dois_sinais.Sons)."""
    regras = momentos_v2.secoes_do_manual("B1", "B2", "B6", "B7", "B9")
    eps = "\n".join(f"- EP {ep}: {t}" for ep, t in sorted(titulos_ep.items()))
    efeitos = (f"camera no máximo 1 a cada {conf['camera_min']:g} min, zoom 1 a cada {conf['zoom_min']:g} min, "
               + _regra_do_flash(conf)
               + ("" if conf["texto_impacto"] else "; tipo texto DESLIGADO (não use)"))  # fmt: skip
    return (
        "Você é o editor-chefe do canal FamosoZora. Monte o ROTEIRO do vídeo de MELHORES MOMENTOS DA SÉRIE "
        f"\"{serie}\" (jogo: {perfil.get('jogo') or serie}, gênero: {perfil.get('genero') or 'não informado'}).\n"
        f"Duração: {duracao['texto']}. Escolha momentos que somem perto do alvo ({tempo_txt(duracao['alvo'])}); "
        f"descarte os mornos (kill your darlings). Nota abaixo de {conf['nota_minima']:g} só entra se for o melhor do "
        "episódio ou se a história não fizer sentido sem ele: melhor um vídeo mais curto que um momento morno.\n"
        + (f"O material passa do teto: divida em {len(partes)} partes por arco (episódios seguidos).\n"
           if len(partes) > 1 else "")
        + "Regras do manual do editor (siga à risca):\n" + regras + "\n\n"
        + (video_inteiro.PEDIDO + "\n" if conf["inteiro"] else "")
        + (f"{perfil['aprendizado']}\n\n" if perfil.get("aprendizado") else "")
        + "O que o Studio confere na sua resposta:\n"
        + _regras_da_ordem(conf)
        + f"- abertura: {conf['abertura']} (direto = sem trailer, sem intro: começa no 1º momento).\n"
        f"- efeitos ({', '.join(EFEITOS)}; tempo relativo ao começo do momento): {efeitos}.\n" + dois_sinais.REGRA + regra_da_zoeira(conf)
        + f"- musica: motivo um de {', '.join(MOTIVOS_MUSICA)}; clima um de {', '.join(momentos_v2.CLIMAS)}; "
        "id_ou_cartela = um id ou \"cartela:<ep>\"; tempos relativos (s).\n"
        + ("- top10: as 10 melhores posições (1 = a melhor), ids da ordem.\n" if conf["top10"] else
           "- top10: deixe a lista vazia (desligado nesta série).\n")
        + "- capitulos: um por bloco, na ordem, com o texto da cartela e o titulo_en (o Studio calcula os tempos).\n"
        "- thumbs: 3 ideias nos momentos de maior reação. shorts: os momentos que viram Short sozinhos.\n"
        + jeito_do_canal.titulos_dos_melhores() + jeito_do_canal.das_descricoes() + "\n"
        + "Episódios:\n" + eps + "\n\n"
        + sobre_os_marcados(candidatos) +
        "Candidatos (id | episódio | duração | nota | tipo | clima | título | progresso | som | por quê):\n"
        + "\n".join(_linha_candidato(m, sons.do_momento(m) if sons else "") for m in candidatos)
        + "\n\nResponda SÓ com um JSON válido neste formato:\n" + FORMATO
    )  # fmt: skip


def leve(m: dict) -> bool:
    """Momento que nao avanca a historia e tambem nao e forte (manual B2.3)."""
    return not m.get("progresso", True) and m["nota"] < LEVE_NOTA


def maximo_de_leves(quantos: int) -> int:
    return max(1, quantos // LEVE_A_CADA)


def quem_abre(bloco: list) -> dict:
    """O momento que abre o bloco: o PRIMEIRO forte (nota 8 ou mais) na ordem em que aconteceu; sem nenhum, o de maior
    nota. 1.21.0: antes era sempre o de maior nota, e num bloco comprido isso mostrava a vitoria antes das tentativas."""
    bloco = sorted(bloco, key=lambda m: m["inicio"])
    return next((m for m in bloco if m["nota"] >= 8), None) or max(bloco, key=lambda m: m["nota"])


def blocos_da_ordem(ordem: list, por_id: dict) -> list:
    """[(bloco, [ids])] na ordem do roteiro (um bloco = momentos seguidos do mesmo episodio; ver bloco_de)."""
    out = []
    for i in ordem:
        bloco = bloco_de(por_id[i])
        if out and out[-1][0] == bloco:
            out[-1][1].append(i)
        else:
            out.append((bloco, [i]))
    return out


def validador(candidatos: list, alvo: float, conf: dict):
    """validar(dados) -> [erros] do roteiro (o pedir_json pede de novo com os erros)."""
    por_id = {m["id"]: m for m in candidatos}
    bons = sum(_dur(m) for m in candidatos if m["nota"] >= conf["nota_minima"])
    aguenta = bons or sum(_dur(m) for m in candidatos)  # nunca cobra mais do que os momentos bons aguentam
    melhor_do_ep = {}
    for m in candidatos:
        melhor_do_ep[m["ep"]] = max(melhor_do_ep.get(m["ep"], 0), m["nota"])

    def validar(dados) -> list:
        if not isinstance(dados, dict) or not isinstance(dados.get("ordem"), list) or not dados["ordem"]:
            return ['a resposta precisa ter "ordem" com os ids dos momentos']
        erros, ordem = [], dados["ordem"]
        ruins = [i for i in ordem if i not in por_id]
        if ruins:
            return [f"ids que não estão nos candidatos: {', '.join(map(str, ruins[:8]))}"]
        if len(set(ordem)) != len(ordem):
            erros.append("a ordem repete momentos")
        blocos = blocos_da_ordem(ordem, por_id)
        eps = [ep for ep, _ in blocos]
        if conf["ordem_por_episodio"] and (eps != sorted(eps) or len(set(eps)) != len(eps)):
            erros.append(f"os episódios precisam vir em ordem, um bloco por episódio (veio {eps})")
        total = sum(_dur(por_id[i]) for i in ordem)
        base = min(alvo, aguenta)
        if not FAIXA_DURACAO[0] * base <= total <= FAIXA_DURACAO[1] * max(alvo, base):
            erros.append(f"os momentos somam {tempo_txt(total)}; o alvo é {tempo_txt(alvo)} (de "
                         f"{tempo_txt(FAIXA_DURACAO[0] * base)} a {tempo_txt(FAIXA_DURACAO[1] * max(alvo, base))})")  # fmt: skip
        primeiro, ultimo = por_id[ordem[0]], por_id[ordem[-1]]
        if conf["inteiro"]:
            if ordem != video_inteiro.em_ordem(ordem, por_id):
                erros.append("a ordem precisa ser a ordem em que os momentos aconteceram, no vídeo inteiro")
        elif primeiro["nota"] < min(8, melhor_do_ep[primeiro["ep"]]):
            erros.append(f"o 1º momento ({ordem[0]}) tem nota {primeiro['nota']:g}: abra com um de nota 8 ou mais")
        if not conf["inteiro"] and ultimo["nota"] < min(8, melhor_do_ep[ultimo["ep"]]):
            erros.append(f"o vídeo termina em {ordem[-1]} (nota {ultimo['nota']:g}): termine num pico (nota 8+)")
        for k, (ep, ids) in enumerate(blocos):
            abre = por_id[ids[0]]
            if not conf["inteiro"] and abre["nota"] < min(7, melhor_do_ep[ep]):
                erros.append(f"o bloco do EP {ep} abre com {ids[0]} (nota {abre['nota']:g}): abra com nota 7+")
            resto = ids[1:-1] if k == len(blocos) - 1 else ids[1:]  # o fim do video pode ser o climax
            inicios = [por_id[i]["inicio"] for i in resto]
            if inicios != sorted(inicios):
                erros.append(f"no bloco do EP {ep}, depois do abre_com, os momentos vão em ordem cronológica")
            leves = sum(1 for i in ids if leve(por_id[i]))
            if leves > maximo_de_leves(len(ids)):
                erros.append(f"o bloco do EP {ep} tem {leves} momentos leves (sem progresso e nota abaixo de "
                             f"{LEVE_NOTA:g}); com {len(ids)} momentos, o máximo é {maximo_de_leves(len(ids))}")  # fmt: skip
        erros += _validar_blocos(dados.get("blocos"), blocos)
        erros += _validar_efeitos(dados.get("efeitos") or [], por_id, set(ordem), total, conf)
        erros += _validar_musica(dados.get("musica") or [], set(ordem), {ep for ep, _ in blocos})
        erros += _validar_listas(dados, set(ordem), len(blocos), conf)
        return erros

    return validar


def _validar_blocos(blocos, da_ordem: list) -> list:
    if not isinstance(blocos, list) or len(blocos) != len(da_ordem):
        return [f"blocos: precisa de um por bloco da ordem ({len(da_ordem)})"]
    erros = []
    for b, (ep, ids) in zip(blocos, da_ordem):
        if not isinstance(b, dict) or b.get("ep") != ep:
            erros.append(f"blocos: o bloco do EP {ep} está fora de lugar")
            continue
        if not str(b.get("cartela") or "").strip():
            erros.append(f"blocos: falta a cartela do EP {ep}")
        if b.get("abre_com") != ids[0]:
            erros.append(f"blocos: o abre_com do EP {ep} precisa ser o 1º momento dele na ordem ({ids[0]})")
        if b.get("clima_musica") not in momentos_v2.CLIMAS:
            erros.append(f"blocos: clima_musica do EP {ep} precisa ser um de {', '.join(momentos_v2.CLIMAS)}")
    return erros


def _validar_efeitos(efeitos: list, por_id: dict, na_ordem: set, total: float, conf: dict) -> list:
    erros, conta = [], Counter()
    # "ofertas" = o que foi oferecido ao Claude; sem ela (a conferencia do roteiro pronto), vale tudo o que o Studio sabe fazer
    tipos = (*EFEITOS, *conf.get("ofertas", EFEITOS_ZOEIRA))
    for k, e in enumerate(efeitos, 1):
        if not isinstance(e, dict) or e.get("tipo") not in tipos or e.get("id") not in na_ordem:
            erros.append(f"efeito {k}: tipo precisa ser um de {', '.join(t for t in tipos if t != NA_PIADA)} num id da ordem")
            continue
        if e["tipo"] == MEME and e.get("categoria") not in conf.get("memes", memes.CATEGORIAS):
            erros.append(f"efeito {k}: a categoria do meme precisa ser uma de {', '.join(conf.get('memes', memes.CATEGORIAS))}")
        conta[e["tipo"]] += 1
    minutos = max(1.0, total / 60)
    tetos = {"camera": max(1.0, minutos / conf["camera_min"]), "zoom": max(1.0, minutos / conf["zoom_min"]),
             "flash": 0 if conf["flash_min"] is None else 10**6 if conf["flash_livre"] else max(1.0, minutos / conf["flash_min"]),
             "texto": max(1.0, minutos / 10) if conf["texto_impacto"] else 0,
             MEME: max(1.0, minutos / conf["meme_min"]) if conf["meme_min"] else 0,
             FALHA: max(1.0, minutos / conf["pb_min"]) if conf["pb_min"] else 0}  # fmt: skip
    if "ofertas" not in conf:  # o roteiro pronto: quem respeita estes dois tetos e o render (o dono tirou momentos, e o video encolheu)
        tetos.pop(MEME), tetos.pop(FALHA)
    for tipo, teto in tetos.items():
        if conta[tipo] > math.floor(teto):
            erros.append(f"efeitos: {conta[tipo]} de {tipo} passa do teto ({math.floor(teto)} neste vídeo)")
    return erros


def _validar_musica(musica: list, na_ordem: set, eps: set) -> list:
    erros = []
    for k, m in enumerate(musica, 1):
        alvo = str((m or {}).get("id_ou_cartela") or "")
        ok_alvo = alvo in na_ordem or (alvo.startswith("cartela:") and alvo[8:].isdigit() and int(alvo[8:]) in eps)
        if not ok_alvo or m.get("motivo") not in MOTIVOS_MUSICA or m.get("clima") not in momentos_v2.CLIMAS:
            erros.append(f"musica {k}: id_ou_cartela, motivo ou clima inválido")
    return erros


def _validar_listas(dados: dict, na_ordem: set, n_blocos: int, conf: dict) -> list:
    erros = []
    top = dados.get("top10") or []
    if conf["top10"]:
        quantos = min(10, len(na_ordem))
        posicoes = sorted(int(t.get("posicao", 0)) for t in top if isinstance(t, dict))
        if posicoes != list(range(1, quantos + 1)) or any(t.get("id") not in na_ordem for t in top):
            erros.append(f"top10: precisa das posições 1 a {quantos}, com ids da ordem")
        elif len({t["id"] for t in top}) != len(top):
            erros.append("top10: um momento aparece duas vezes")
    for chave in ("titulo", "titulo_en", "descricao", "descricao_en"):
        if not str(dados.get(chave) or "").strip():
            erros.append(f"falta {chave}")
    if len(dados.get("capitulos") or []) != n_blocos:
        erros.append(f"capitulos: um por bloco ({n_blocos})")
    for chave in ("thumbs", "shorts"):
        if any(not isinstance(x, dict) or x.get("id") not in na_ordem for x in dados.get(chave) or []):
            erros.append(f"{chave}: só ids da ordem")
    return erros


# --------------------------------------------------------------------------- sem o Claude


def _efeitos_do_studio(ordem: list, por_id: dict, conf: dict, sons=None) -> list:
    """Camera em destaque nas reacoes fortes e zoom leve nas outras, dentro dos tetos, espalhados pelo video. sons = so
    onde o som confirma a reacao (dois_sinais.Sons); sem eles nao da para saber: nenhum."""
    out, t, ultimo = [], 0.0, {}
    total = sum(_dur(por_id[i]) for i in ordem) / 60
    sobra = {"camera": max(1, math.floor(total / conf["camera_min"])), "zoom": max(1, math.floor(total / conf["zoom_min"]))}
    ofertas = conf.get("ofertas") or ()
    for tipo, chave in ((MEME, "meme_min"), (FALHA, "pb_min")):
        if tipo in ofertas:
            sobra[tipo] = max(1, math.floor(total / conf[chave]))

    def cabe(tipo, chave, quando):
        return sobra.get(tipo) and quando - ultimo.get(tipo, -1e9) >= conf[chave] * 60

    def entra(tipo, quando, efeito):
        out.append({**efeito, "tipo": tipo})
        ultimo[tipo] = quando
        sobra[tipo] -= 1

    for i in ordem:
        m = por_id[i]
        rel = max(0.0, float(m.get("pico", m["inicio"])) - m["inicio"])
        tipo = "camera" if m.get("reacao_forte") else "zoom"
        if m.get("tipo") in ("fail", "tentativas") and cabe(FALHA, "pb_min", t + rel):
            tipo = FALHA
        chave = "pb_min" if tipo == FALHA else f"{tipo}_min"
        categoria = MEME_DO_TIPO.get(m.get("tipo"))
        meme = categoria in (conf.get("memes") or ()) and cabe(MEME, "meme_min", t + rel)
        if (meme or cabe(tipo, chave, t + rel)) and sons and sons.confirma(m, m["inicio"] + rel):
            if cabe(tipo, chave, t + rel):
                entra(tipo, t + rel, {"id": i, "tempo": round(rel, 1)})
            if meme:
                entra(MEME, t + rel, {"id": i, "tempo": round(rel, 1), "categoria": categoria})
        if conf.get("zoeira") == "doido" and sons:  # no doido, as outras reacoes do momento tambem ganham zoom
            for r in _reacoes(sons, m):
                perto = [x for x in out if x["id"] == i and x["tipo"] != MEME and abs(x["tempo"] - r) < 4]
                if not perto and cabe("zoom", "zoom_min", t + r):
                    entra("zoom", t + r, {"id": i, "tempo": round(r, 1)})
        t += _dur(m)
    return out


def _reacoes(sons, m: dict) -> list:
    """Os instantes (do comeco do momento) em que o detector ouviu uma reacao, em ordem."""
    from autoedit import eventos

    achados = eventos.na_janela(sons._ler(m["ep"])[0], m["inicio"], m["fim"], dois_sinais.CONFIRMAM)
    return [e["inicio"] - m["inicio"] for e in achados if e["inicio"] >= m["inicio"]]


def efeitos_da_zoeira(efeitos: list, ordem: list, por_id: dict, conf: dict, sons) -> list:
    """Os efeitos ja conferidos (dois_sinais) com a regra da reacao tambem no meme e no preto e branco e, no "doido", o deslize na
    entrada dos momentos de piada: um por minuto, no maximo."""
    from videos_longos.imagem_melhores import tempo_do_efeito

    out = [e for e in efeitos if not isinstance(e, dict) or e.get("tipo") not in (MEME, FALHA)
           or sons.confirma(por_id[e["id"]], tempo_do_efeito(e, por_id[e["id"]]))]  # fmt: skip
    if conf["piada_min"] is None:
        return out
    com_flash, t, ultimo = {e.get("id") for e in out if isinstance(e, dict) and e.get("tipo") == "flash"}, 0.0, -1e9
    for i in ordem:
        m = por_id[i]
        piada = m.get("tipo") in TIPOS_DE_PIADA and i not in com_flash and t - ultimo >= conf["piada_min"] * 60
        if t and piada and sons.confirma(m, float(m.get("pico", m["inicio"]))):
            out.append({"id": i, "tipo": NA_PIADA, "tempo": 0.0})
            ultimo = t
        t += _dur(m)
    return out


def efeitos_do_nivel(roteiro: dict, conf: dict) -> dict:
    """O roteiro sem o que o nivel de agora nao usa (o dono pode ter mudado a zoeira depois do roteiro): no leve, nenhuma transicao
    diferente; o deslize da piada, so no doido. Os tetos de cada tipo sao do imagem_melhores.enfeitar."""
    fora = ({"flash"} if conf["flash_min"] is None else set()) | (set() if conf["piada_min"] else {NA_PIADA})
    efeitos = roteiro.get("efeitos") or []
    if not any(isinstance(e, dict) and e.get("tipo") in fora for e in efeitos):
        return roteiro
    return {**roteiro, "efeitos": [e for e in efeitos if not (isinstance(e, dict) and e.get("tipo") in fora)]}


# --------------------------------------------------------------------------- cortes melhores (so com pedido confirmado)


def acontecimentos(pasta) -> list:
    """O que foi visto na live inteira (analise\\acontecimentos.json), em ordem: [{"inicio", "fim", "tipo", "o_que", "confianca"}].
    [] se o arquivo nao existe. Item quebrado e pulado."""
    dados = ler_json(Path(pasta) / "analise" / "acontecimentos.json", None)
    if isinstance(dados, dict):
        dados = next((dados[k] for k in ("acontecimentos", "itens", "lista") if isinstance(dados.get(k), list)), None)
    out = []
    for x in dados if isinstance(dados, list) else []:
        try:
            a, b = float(ler_tempo(x["inicio"])), float(ler_tempo(x["fim"]))
            certeza = {"alta": 0.9, "media": 0.6, "média": 0.6, "baixa": 0.3}.get(x.get("confianca"), x.get("confianca"))
            certeza = 0.0 if certeza is None else float(certeza)
            if 0 <= a < b:
                out.append({"inicio": a, "fim": b, "tipo": str(x.get("tipo") or ""), "confianca": certeza,
                            "o_que": str(x.get("o_que") or "").strip()[:100]})  # fmt: skip
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return sorted(out, key=lambda x: x["inicio"])


CERTEZA_MIN = 0.6  # conquista ou derrota vista com menos certeza que isso nao vira candidato
CANDIDATO_MAX = 45.0  # de uma conquista comprida, o fim dela (e onde ela acontece)


def _dos_acontecimentos(momentos: list, vistos: list, ep, zonas: list, palavras: list, limite: float, limites: dict) -> list:
    """Os momentos + as conquistas e derrotas que ninguem marcou. A que ja esta num momento so diz que ele avanca a historia."""
    from autoedit import bordas

    momentos, novos = [dict(m) for m in momentos], []
    pausas = bordas.Pausas([w[:2] for w in palavras])
    for k, x in enumerate((x for x in vistos if x["tipo"] in ("conquista", "derrota") and x["confianca"] >= CERTEZA_MIN), 1):
        dentro = [m for m in momentos if m["inicio"] < x["fim"] and m["fim"] > x["inicio"]]
        if dentro:
            if x["tipo"] == "conquista":
                max(dentro, key=lambda m: min(m["fim"], x["fim"]) - max(m["inicio"], x["inicio"]))["progresso"] = True
            continue
        a, b = max(x["inicio"], x["fim"] - CANDIDATO_MAX), x["fim"]
        falta = max(0.0, limites["minimo"] - (b - a))
        a, b = bordas.ajustar(max(0.0, a - 0.7 * falta), min(limite, b + 0.3 * falta), pausas, limite)
        certo = zn.encaixar(a, b, zonas, limites["minimo"]) if b > a else None
        if certo is None or any(m["inicio"] < certo[1] and m["fim"] > certo[0] for m in [*momentos, *novos]):
            continue
        a, b = certo
        venceu = x["tipo"] == "conquista"
        novos.append({
            "id": f"ep{int(ep):02d}_a{k:02d}", "ep": ep, "inicio": round(a, 3), "fim": round(b, 3),
            "pico": round(min(max(x["fim"] - 1.0, a), b), 3), "nota": 7.5 if venceu else 7.0,
            "tipo": "clutch" if venceu else "fail", "clima": "epico" if venceu else "caotico", "titulo": x["o_que"],
            "contexto_tela": "", "tentativas": [], "reacao_forte": False, "progresso": venceu,
            "por_que": f"visto na tela: {x['o_que'] or x['tipo']}"})  # fmt: skip
    return sorted(momentos + novos, key=lambda m: m["inicio"])


def _juntar_tentativas(momentos: list, vistos: list, zonas: list, maximo: float) -> list:
    """Dois momentos da mesma tentativa viram um so (se couber num momento): um sem o outro nao tem graca."""
    faixas, out = [x for x in vistos if x["tipo"] == "tentativa"], []
    k = 0
    for m in momentos:
        while k < len(faixas) and faixas[k]["fim"] <= m["inicio"]:
            k += 1
        f = faixas[k] if k < len(faixas) and faixas[k]["inicio"] <= m["inicio"] else None
        antes = out[-1] if out else None
        if f and antes and antes["fim"] > f["inicio"] and m["fim"] - antes["inicio"] <= maximo and not any(
                float(z["inicio"]) < m["inicio"] and float(z["fim"]) > antes["fim"] for z in zonas):  # fmt: skip
            forte = max(antes, m, key=lambda x: x["nota"])
            out[-1] = {**forte, "inicio": antes["inicio"], "fim": max(antes["fim"], m["fim"]),
                       "tentativas": [*(antes.get("tentativas") or []), *(m.get("tentativas") or [])],
                       "progresso": bool(antes.get("progresso") or m.get("progresso")),
                       "reacao_forte": bool(antes.get("reacao_forte") or m.get("reacao_forte"))}  # fmt: skip
        else:
            out.append(m)
    return out


def _primeira_frase(desde: float, ate: float, palavras: list, inicios: list) -> float | None:
    """Onde comeca a primeira frase dita entre 'desde' e 'ate' (com um respiro antes). None = nenhuma frase comeca ali."""
    from bisect import bisect_left

    for k in range(bisect_left(inicios, desde), bisect_left(inicios, ate)):
        antes = palavras[k - 1][1] if k else -1e9
        if inicios[k] - antes >= 0.3:
            return max(desde, inicios[k] - 0.15)
    return None


def _comeco_do_assunto(m: dict, leitura: dict, palavras: list, inicios: list) -> float:
    """A preparacao ligada ao desfecho deste momento (papeis) ou, sem ela, a primeira fala do assunto. Nunca mais de PREPARACAO_MAX
    antes, e nunca depois de onde ja comecava."""
    from bisect import bisect_left, bisect_right

    a, cedo = float(m["inicio"]), max(0.0, float(m["inicio"]) - PREPARACAO_MAX)
    # os blocos da leitura vao em ordem e nao se cruzam: so interessam os que encostam no momento
    k = max(0, bisect_right(leitura["inicios"], a) - 1)
    blocos = [b for b in leitura["blocos"][k : bisect_left(leitura["inicios"], m["fim"])] if b["fim"] > a]
    por_id = leitura["por_id"]
    dele = [b for b in blocos if b["papel"] == "desfecho"]
    preparam = [por_id[i] for b in dele for i in b.get("depende_de") or [] if i in por_id]
    preparam = [p for p in preparam if p["inicio"] < a and p["fim"] > cedo]
    if preparam:
        comeco = min(p["inicio"] for p in preparam)
    else:
        bloco = next((b for b in blocos if b["inicio"] < a < b["fim"] and b["papel"] != "tempo_morto"), None)
        if bloco:
            comeco = bloco["inicio"]
        else:  # sem a leitura da live: o comeco da fala que ja vinha emendada (se ele estiver perto)
            k = bisect_left(inicios, a) - 1
            if k < 0 or a - palavras[k][1] > 1.2:
                return a
            while k > 0 and inicios[k] - palavras[k - 1][1] <= 1.2 and inicios[k] >= cedo:
                k -= 1
            return max(cedo, inicios[k] - 0.15) if inicios[k] >= cedo else a
    # os tempos da leitura sao segundos cheios: um segundo de folga para nao perder a primeira palavra
    achou = _primeira_frase(max(cedo, comeco - 1.0), a, palavras, inicios)
    return a if achou is None else achou


def _fim_da_reacao(m: dict, eventos_do_video: list, palavras: list, inicios: list) -> float:
    """O fim da risada (ou do grito) e da frase em que o momento acabava. Nunca antes de onde ja terminava."""
    from bisect import bisect_right

    from autoedit import eventos

    fim = b = float(m["fim"])
    for e in eventos.na_janela(eventos_do_video, b - 1.0, b + 1.0, eventos.REACOES):
        if e["inicio"] >= m["inicio"]:
            b = max(b, min(e["fim"], fim + REACAO_MAX))
    k = bisect_right(inicios, b + 0.6) - 1
    if k < 0 or palavras[k][1] <= b:
        return b
    acaba = palavras[k][1]
    while k + 1 < len(palavras) and inicios[k + 1] - acaba <= 0.6:
        k += 1
        acaba = max(acaba, palavras[k][1])
        if acaba - b > FRASE_MAX:
            return fim  # fala sem parar: o fim de antes ja estava numa pausa
    return acaba


def cortes_melhores(momentos: list, fonte: dict, conf: dict, cfg: dict, sons=None, novos: bool = True) -> list:
    """10.3 do plano: cada momento de UMA live comeca onde a graca se entende e termina depois da reacao, com mm_respiro. So estica:
    nada do que ja estava no momento sai. Nao entra em zona proibida nem no momento vizinho. fonte = {"ep", "pasta", "fim_util" ou
    "duracao"}. "corte_antigo" guarda [inicio, fim] de antes (qualidade/comparar.py). novos = False: so as bordas."""
    from bisect import bisect_right

    from autoedit import papeis
    from videos_longos.pedido_edicao import carregar_palavras

    if not momentos and not novos:
        return []
    pasta = Path(fonte["pasta"])
    palavras, leitura = carregar_palavras(pasta), papeis.ler(pasta)
    blocos = sorted(leitura.get("blocos") or [], key=lambda b: b["inicio"])
    leitura = {"blocos": blocos, "inicios": [b["inicio"] for b in blocos], "por_id": {b["id"]: b for b in blocos}}
    inicios = [w[0] for w in palavras]
    ouvidos = (sons or dois_sinais.Sons([fonte]))._ler(fonte["ep"])[0]
    zonas = zn.juntar(list(fonte.get("zonas") or zn.da_fonte(pasta)))
    limite = float(fonte.get("fim_util") or fonte.get("duracao") or 0) or max([m["fim"] for m in momentos] + [0.0])
    limites = momentos_v2.config_momentos(cfg)
    lista = sorted(momentos, key=lambda m: m["inicio"])
    if novos:
        vistos = acontecimentos(pasta)
        lista = _dos_acontecimentos(lista, vistos, fonte["ep"], zonas, palavras, limite, limites)
        lista = _juntar_tentativas(lista, vistos, zonas, limites["maximo"])
    out = []
    for k, m in enumerate(lista):
        a0, b0 = float(m["inicio"]), float(m["fim"])
        cedo = max([float(z["fim"]) for z in zonas if float(z["fim"]) <= a0 + 0.01] + ([out[-1]["fim"]] if out else []), default=0.0)
        tarde = min([limite, *(float(z["inicio"]) for z in zonas if float(z["inicio"]) >= b0 - 0.01),
                     *([lista[k + 1]["inicio"]] if k + 1 < len(lista) else [])])  # fmt: skip
        a, b = _comeco_do_assunto(m, leitura, palavras, inicios), _fim_da_reacao(m, ouvidos, palavras, inicios)
        if a < cedo:  # a preparacao ja aparece no momento de antes (ou esta numa zona): a primeira frase depois dele
            a = _primeira_frase(cedo, a0, palavras, inicios) or a0
        a = min(a, a0)
        b = b if b0 < b <= tarde else b0
        j = bisect_right(inicios, b - 0.01)
        proxima = inicios[j] - 0.05 if j < len(inicios) else limite
        respiro = max(0.0, min(conf["respiro"], proxima - b, tarde - b))
        maximo = max(b0 - a0, limites["maximo"])
        if b + respiro - a > maximo:  # nao cabe tudo: a reacao vale mais que a preparacao
            a = a0
        if b + respiro - a > maximo:
            b, respiro = b0, 0.0
        novo = {**m, "inicio": round(a, 3), "fim": round(b + respiro, 3)}
        if (novo["inicio"], novo["fim"]) != (round(a0, 3), round(b0, 3)):
            novo["corte_antigo"], novo["respiro"] = [a0, b0], round(respiro, 3)
        out.append(novo)
    return out


def variar_a_graca(ordem: list, por_id: dict, conf: dict) -> list:
    """Dois momentos seguidos com o mesmo tipo de graca: o segundo troca de lugar com o proximo, dentro do mesmo bloco. So quando o
    dono deixou a ordem livre (mm_ordem_por_episodio desligado); quem abre o bloco e o fim do video nao saem do lugar."""
    if conf["ordem_por_episodio"] or conf["inteiro"]:
        return ordem
    ordem = list(ordem)
    for k in range(1, len(ordem) - 2):
        a, b, c = (por_id[i] for i in ordem[k - 1 : k + 2])
        juntos = bloco_de(a) == bloco_de(b) == bloco_de(c)
        if juntos and a.get("tipo") and a.get("tipo") == b.get("tipo") != c.get("tipo"):
            ordem[k], ordem[k + 1] = ordem[k + 1], ordem[k]
    return ordem


def recortar(pasta: Path, novos: bool) -> int:
    """Para o teste cego (qualidade/comparar.py, sempre numa COPIA do projeto): o MESMO roteiro com os cortes de antes ou com os
    cortes melhores. Devolve quantos momentos do video sao diferentes entre os dois."""
    from videos_longos import revisao_serie

    rot, c = guardado(pasta), revisao_serie.contexto(pasta)
    if not rot or not rot.get("ordem"):
        raise RuntimeError("Ainda não tem roteiro: rode a análise da série antes.")
    antigos = []
    for m in rot["candidatos"]:
        a, b = m.get("corte_antigo") or (m["inicio"], m["fim"])
        antigos.append({**{k: v for k, v in m.items() if k not in ("corte_antigo", "respiro")}, "inicio": a, "fim": b})
    na_ordem, novo = set(rot["ordem"]), {}
    for ep in sorted({m["ep"] for m in antigos}):
        if ep in c["eps"]:
            # os que estao no video primeiro: um candidato de fora nao pode segurar a borda deles
            dele = [m for m in antigos if m["ep"] == ep and m["id"] in na_ordem]
            novo.update({m["id"]: m for m in cortes_melhores(dele, c["eps"][ep], c["conf"], c["cfg"], novos=False)})
    mudaram = sum(1 for m in novo.values() if m.get("corte_antigo"))
    candidatos = [novo.get(m["id"], m) for m in antigos] if novos else antigos
    if c["conf"]["inteiro"]:  # os cortes antigos perderam a emenda das cenas quase coladas: junta de novo
        zonas = {ep: zn.juntar(list(f.get("zonas") or [])) for ep, f in c["eps"].items()}
        candidatos = video_inteiro.juntar_cenas(rot["ordem"], candidatos, zonas)
    rot["candidatos"] = candidatos
    gravar_json(Path(pasta) / ARQUIVO, revisao_serie.refazer(rot, c["conf"]))
    return mudaram


def _sem_leves_demais(bloco: list) -> list:
    """Os ids do bloco, sem os momentos leves que passam do limite (saem os de menor nota; quem abre fica)."""
    leves = sorted((m for m in bloco[1:] if leve(m)), key=lambda m: -m["nota"])
    fortes = len(bloco) - len(leves)  # o que abre conta aqui: ele nunca sai
    cota = 1 if leve(bloco[0]) else 0  # ...mas, se ele for leve, ja gasta a cota
    while leves and len(leves) + cota > maximo_de_leves(fortes + len(leves)):
        leves.pop()
    ficam = {m["id"] for m in leves}
    return [m["id"] for k, m in enumerate(bloco) if k == 0 or not leve(m) or m["id"] in ficam]


def pelo_studio(candidatos: list, alvo: float, titulos_ep: dict, perfil: dict, serie: str, conf: dict,
                sons=None) -> dict:  # fmt: skip
    """Roteiro simples com as mesmas regras: as notas mais altas ate o alvo; um bloco por episodio abrindo com o
    primeiro momento forte dele; o resto em ordem cronologica; termina no melhor momento do ultimo bloco."""
    escolhidos, total = [], 0.0
    por_nota = sorted(candidatos, key=lambda m: (-m["nota"], m["ep"], m["inicio"]))
    melhor_do_ep = {}
    for m in por_nota:
        melhor_do_ep.setdefault(m["ep"], m["id"])
    primeiros = set(melhor_do_ep.values())  # o melhor de cada episodio entra antes: nenhum episodio bom some
    for m in sorted(por_nota, key=lambda m: m["id"] not in primeiros):
        if total >= alvo:
            break
        if escolhidos and total + _dur(m) > alvo * FAIXA_DURACAO[1]:
            continue
        if m["nota"] < conf["nota_minima"] and m["id"] not in primeiros:  # morno nao entra para completar a duracao
            continue
        escolhidos.append(m)
        total += _dur(m)
    ordem, blocos = [], []
    eps = sorted({m["ep"] for m in escolhidos})
    for k, ep in enumerate(eps):
        doep = sorted((m for m in escolhidos if m["ep"] == ep), key=lambda m: m["inicio"])
        abre = quem_abre(doep)
        resto = [m for m in doep if m is not abre]
        if k == len(eps) - 1 and resto:  # termina no pico
            fim = max(resto, key=lambda m: (m["nota"], m["inicio"]))
            if fim["nota"] >= 8 or fim["nota"] >= abre["nota"]:
                resto = [m for m in resto if m is not fim] + [fim]
        ids = _sem_leves_demais([abre, *resto])
        if conf["inteiro"]:
            ids = video_inteiro.em_ordem(ids, {m["id"]: m for m in doep})
        ordem += ids
        clima = Counter(m.get("clima") for m in doep if m.get("clima")).most_common(1)
        cartela = f"EP {ep} · {titulos_ep.get(ep, '')}".strip(" ·")
        blocos.append({"ep": ep, "cartela": cartela, "clima_musica": clima[0][0] if clima else "engracado",
                       "abre_com": ids[0]})  # fmt: skip
    por_nota = sorted(escolhidos, key=lambda m: (-m["nota"], m["ep"], m["inicio"]))
    melhor = por_nota[:1]
    return {
        "ordem": ordem,
        "partes": [],
        "blocos": blocos,
        "climax": [m["id"] for m in melhor],
        "efeitos": _efeitos_do_studio(ordem, {m["id"]: m for m in escolhidos}, conf, sons),
        "musica": [{"id_ou_cartela": f"cartela:{b['ep']}", "inicio_rel": 0, "fim_rel": 8, "clima": b["clima_musica"],
                    "motivo": "cartela"} for b in blocos] if not conf["inteiro"] else [],  # fmt: skip
        "top10": [{"posicao": k, "id": m["id"]} for k, m in enumerate(por_nota[:10], 1)] if conf["top10"] else [],
        "titulo": perfil_serie.titulo(perfil, serie),
        "titulo_en": perfil_serie.titulo(perfil, serie, ingles=True),
        "descricao": f"Os melhores momentos da série {serie}, episódio por episódio.",
        "descricao_en": f"The best moments of the {serie} series, episode by episode.",
        "capitulos": [{"titulo": b["cartela"]} for b in blocos],
        "thumbs": [{"id": m["id"], "tempo": round(m.get("pico", m["inicio"]) - m["inicio"], 1), "ideia": m["titulo"]}
                   for m in sorted(escolhidos, key=lambda m: (not m.get("reacao_forte"), -m["nota"]))[:3]],
        "shorts": [{"id": m["id"]} for m in por_nota if m["nota"] >= conf["shorts_nota"]],
    }  # fmt: skip


# --------------------------------------------------------------------------- linha do tempo e capitulos


def linha_do_tempo(ordem: list, por_id: dict, conf: dict, sem_cartela=()) -> list:
    """Onde cada momento cai no video final: [{id, ep, inicio_video, fim_video, cartela}] (cartela = comeca um bloco;
    respiro entre momentos). sem_cartela = os blocos que comecam direto na acao (a abertura da retrospectiva)."""
    out, t, antes = [], 0.0, None
    for i in ordem:
        m = por_id[i]
        novo = not out or bloco_de(m) != antes
        if novo:
            t += 0.0 if bloco_de(m) in sem_cartela else conf["cartela"]
        else:
            respiro = video_inteiro.regras_de(m)["respiro"] if conf.get("inteiro") else conf["respiro"]
            t += max(0.0, respiro - float(por_id[out[-1]["id"]].get("respiro") or 0))
        out.append({"id": i, "ep": m["ep"], "inicio_video": round(t, 2), "fim_video": round(t + _dur(m), 2),
                    "cartela": novo})  # fmt: skip
        t += _dur(m)
        antes = bloco_de(m)
    return out


def capitulos(linha: list, blocos: list, titulos: list | None = None, cartela: float = 1.2) -> list:
    """Um capitulo por bloco (comeca na cartela), o 1o em 00:00 (regra do YouTube), cada um com pelo menos 10 s."""
    inicios = [x["inicio_video"] - cartela for x in linha if x["cartela"]]
    out = []
    for k, b in enumerate(blocos):
        if k >= len(inicios):
            break
        tempo = 0.0 if k == 0 else max(0.0, inicios[k])
        if out and tempo - out[-1]["tempo"] < CAPITULO_MINIMO:
            continue
        titulo = (titulos[k] if titulos and k < len(titulos) else "") or b["cartela"]
        out.append({"tempo": round(tempo, 1), "tempo_txt": tempo_txt(tempo), "titulo": titulo})
    return out


# --------------------------------------------------------------------------- tudo junto

def montar(pasta: Path, episodios: list, perfil: dict, serie: str, pedir=None, cancelar=None, avisar=print,
           cfg: dict | None = None) -> dict:  # fmt: skip
    """Le os momentos de cada episodio, calcula a duracao, pre-seleciona e monta o roteiro (Claude ou Studio).
    episodios = [{"ep", "titulo", "pasta", "duracao", "fim_util"}]. Grava <pasta>\\roteiro.json."""
    from nucleo import claude_local

    cfg = cfg if cfg is not None else carregar_config()
    conf, dos_memes = com_ofertas(config_do_projeto(config_roteiro(cfg, perfil), pasta, perfil, cfg), cfg)
    momentos, titulos_ep, para_horas = [], {}, []
    for e in episodios:
        titulos_ep[e["ep"]] = e.get("titulo") or ""
        dele = [m for m in momentos_v2.guardados(e["pasta"]) or [] if m.get("id")]
        para_horas.append({**e, "zonas": zn.da_fonte(e["pasta"])})
        momentos += cortes_melhores(dele, para_horas[-1], conf, cfg) if conf["confirmado"] else dele
    horas_ep = {e["ep"]: horas_de_gameplay([e]) for e in para_horas}
    duracao = duracao_alvo(momentos, sum(horas_ep.values()), conf)
    candidatos, avisos = pre_selecionar(momentos, duracao["alvo"], conf, horas_ep)
    avisos += dos_memes
    if not candidatos:
        dados = {"versao": VERSAO, "fonte": "", "duracao": duracao, "candidatos": [], "ordem": [],
                 "avisos": avisos + ["Nenhum momento bom para montar o vídeo."]}  # fmt: skip
        gravar_json(Path(pasta) / ARQUIVO, dados)
        return dados
    partes = dividir_em_partes(candidatos, duracao["alvo"], conf)
    if conf["abertura"] == "trailer":
        avisos.append("A abertura com trailer está ligada: as diretrizes do canal dizem que vídeo longo não tem "
                      "gancho.")  # fmt: skip
    fonte, roteiro, sons = "claude", None, dois_sinais.Sons(episodios)
    if pedir is not None or claude_local.disponivel():
        texto = pedido(candidatos, titulos_ep, duracao, perfil, serie, conf, partes, sons) + pedido_do_video.para_o_claude(pasta)
        validar = validador(candidatos, duracao["alvo"], conf)
        try:
            if pedir:
                roteiro = pedir(texto, validar)
            else:
                roteiro = claude_local.pedir_json(texto, validar, cancelar or threading.Event(), avisar,
                                                  conf["modelo"])  # fmt: skip
        except claude_local.Cancelado:
            raise
        except Exception as e:  # noqa: BLE001 - o Claude falhou: o Studio monta um roteiro simples
            if claude_local.esperar_o_claude(e):
                raise
            avisos.append(f"O Claude não conseguiu montar o roteiro ({e}); o Studio montou um mais simples.")
    if roteiro is None:
        fonte = "studio"
        roteiro = pelo_studio(candidatos, duracao["alvo"], titulos_ep, perfil, serie, conf, sons)
        if not claude_local.disponivel() and pedir is None:
            avisos.append("Sem o Claude Code: o Studio montou o roteiro sozinho (mais simples).")
    roteiro.update(perfil_serie.titulos_do_dono(perfil, serie))  # o modelo que o dono escreveu vale mais que o do Claude
    por_id = {m["id"]: m for m in candidatos}
    if conf["inteiro"]:
        ordem = video_inteiro.em_ordem(roteiro["ordem"], por_id)
        zonas = {e["ep"]: zn.juntar(list(e.get("zonas") or [])) for e in para_horas}
        roteiro["ordem"], candidatos = ordem, video_inteiro.juntar_cenas(ordem, candidatos, zonas)
        por_id = {m["id"]: m for m in candidatos}
    elif conf["confirmado"]:
        roteiro["ordem"] = variar_a_graca(roteiro["ordem"], por_id, conf)
    roteiro["efeitos"], sairam = dois_sinais.conferir(roteiro.get("efeitos"), por_id, sons)
    roteiro["efeitos"] = efeitos_da_zoeira(roteiro["efeitos"], roteiro["ordem"], por_id, conf, sons)
    avisos += dois_sinais.aviso(sairam)
    linha = linha_do_tempo(roteiro["ordem"], por_id, conf)
    blocos = roteiro.get("blocos") or []
    titulos_cap = [str((c or {}).get("titulo") or "") for c in roteiro.get("capitulos") or []]
    for b, cap in zip(blocos, roteiro.get("capitulos") or []):  # o nome do capitulo fica no bloco (render)
        if isinstance(b, dict) and isinstance(cap, dict):
            b["capitulo"], b["capitulo_en"] = str(cap.get("titulo") or ""), str(cap.get("titulo_en") or "")
    dados = {
        "versao": VERSAO, "fonte": fonte, "serie": serie, "abertura": conf["abertura"], "duracao": duracao,
        "duracao_video": round(linha[-1]["fim_video"], 1) if linha else 0.0,
        "partes": roteiro.get("partes") or partes, "candidatos": candidatos, "linha_do_tempo": linha,
        **{k: roteiro.get(k) for k in ("ordem", "blocos", "climax", "efeitos", "musica", "top10", "titulo",
                                       "titulo_en", "descricao", "descricao_en", "thumbs", "shorts")},
        "ordem_original": list(roteiro["ordem"]), "revisado": False,
        "capitulos": capitulos(linha, blocos, titulos_cap, conf["cartela"]), "avisos": avisos,
    }  # fmt: skip
    return gravar(pasta, dados)


def gravar(pasta: Path, dados: dict) -> dict:
    """Grava o roteiro que a analise montou. Se por baixo dele ha um que o dono revisou, o de antes fica no Desfazer."""
    from videos_longos import revisao_serie

    dados = revisao_serie.por_cima_do_revisado(guardado(pasta) or {}, dados)
    gravar_json(Path(pasta) / ARQUIVO, dados)
    return dados


def anotar_analise(pasta: Path, avisos: list, de_fora: dict):
    """Guarda no roteiro o que a analise teve para contar: a tela da revisao e o checklist mostram. de_fora = {numero:
    nome} dos episodios (ou lives) que nao entraram. Antes isso so aparecia no registro da tarefa."""
    rot = guardado(pasta)
    if rot:
        gravar_json(Path(pasta) / ARQUIVO, {**rot, "analise": {
            "avisos": list(avisos), "de_fora": {str(k): v for k, v in de_fora.items()}}})  # fmt: skip


def guardado(pasta: Path) -> dict | None:
    dados = ler_json(Path(pasta) / ARQUIVO, None)
    return dados if isinstance(dados, dict) and dados.get("versao") == VERSAO else None


def main():
    """So o qualidade/comparar.py usa: python -m videos_longos.roteiro_melhores --cortes antigos|novos <pasta do projeto>."""
    import sys

    if len(sys.argv) != 4 or sys.argv[1] != "--cortes" or sys.argv[2] not in ("antigos", "novos"):
        raise SystemExit("Uso: roteiro_melhores --cortes antigos|novos <pasta do projeto da série>")
    print(f"{recortar(Path(sys.argv[3]), sys.argv[2] == 'novos')} momento(s) do vídeo mudam com os cortes novos.", flush=True)


if __name__ == "__main__":
    rodar(main)
