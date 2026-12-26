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
from nucleo.comum import carregar_config, gravar_json, ler_json, tempo_txt
from publicacao import jeito_do_canal
from videos_longos import dois_sinais, perfil_serie, video_inteiro

VERSAO = 1
ARQUIVO = "roteiro.json"
EFEITOS = ("camera", "zoom", "flash", "lento", "texto")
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
        "texto_impacto": bool(cfg.get("mm_texto_impacto", False)),
        "top10": bool(cfg.get("mm_top10", True)) if top10 is None else bool(top10),
        "shorts_nota": num("mm_shorts_nota", 9, 1, 10),
        "alvo_perfil": perfil.get("duracao_alvo_min"),
        "flash_livre": any(g in str(perfil.get("genero") or "").lower() for g in GENEROS_COM_FLASH),
    }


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
               + ("flash livre nos sustos (série de terror)" if conf["flash_livre"]
                  else f"flash 1 a cada {conf['flash_min']:g} min")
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
        f"- efeitos ({', '.join(EFEITOS)}; tempo relativo ao começo do momento): {efeitos}.\n" + dois_sinais.REGRA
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
    for k, e in enumerate(efeitos, 1):
        if not isinstance(e, dict) or e.get("tipo") not in EFEITOS or e.get("id") not in na_ordem:
            erros.append(f"efeito {k}: tipo precisa ser um de {', '.join(EFEITOS)} num id da ordem")
            continue
        conta[e["tipo"]] += 1
    minutos = max(1.0, total / 60)
    tetos = {"camera": max(1.0, minutos / conf["camera_min"]), "zoom": max(1.0, minutos / conf["zoom_min"]),
             "flash": 10**6 if conf["flash_livre"] else max(1.0, minutos / conf["flash_min"]),
             "texto": max(1.0, minutos / 10) if conf["texto_impacto"] else 0}  # fmt: skip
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
    for i in ordem:
        m = por_id[i]
        rel = max(0.0, float(m.get("pico", m["inicio"])) - m["inicio"])
        tipo = "camera" if m.get("reacao_forte") else "zoom"
        cabe = sobra[tipo] and t + rel - ultimo.get(tipo, -1e9) >= conf[f"{tipo}_min"] * 60
        if cabe and sons and sons.confirma(m, m["inicio"] + rel):
            out.append({"id": i, "tipo": tipo, "tempo": round(rel, 1)})
            ultimo[tipo] = t + rel
            sobra[tipo] -= 1
        t += _dur(m)
    return out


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
            t += video_inteiro.regras_de(m)["respiro"] if conf.get("inteiro") else conf["respiro"]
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
    conf = config_roteiro(cfg, perfil)
    momentos, titulos_ep, para_horas = [], {}, []
    for e in episodios:
        titulos_ep[e["ep"]] = e.get("titulo") or ""
        momentos += [m for m in momentos_v2.guardados(e["pasta"]) or [] if m.get("id")]
        para_horas.append({**e, "zonas": zn.da_fonte(e["pasta"])})
    horas_ep = {e["ep"]: horas_de_gameplay([e]) for e in para_horas}
    duracao = duracao_alvo(momentos, sum(horas_ep.values()), conf)
    candidatos, avisos = pre_selecionar(momentos, duracao["alvo"], conf, horas_ep)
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
        texto = pedido(candidatos, titulos_ep, duracao, perfil, serie, conf, partes, sons)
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
    roteiro["efeitos"], sairam = dois_sinais.conferir(roteiro.get("efeitos"), por_id, sons)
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
