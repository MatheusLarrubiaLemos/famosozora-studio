# DUAS DURACOES DA MESMA SERIE (1.21.0): para o dono decidir ASSISTINDO, e nao por um numero no escuro. Do mesmo
# roteiro saem o video completo (mm_min_por_hora, 6 min por hora de gameplay) e uma versao curta na duracao da 1.20.0
# (2 min por hora). Os pedacos iguais nos dois sao renderizados uma vez so (cache de pecas do render_melhores.py).
#   - versao_curta(): fica o melhor de cada episodio, o comeco e o fim do video e depois os de maior nota;
#   - escolher(): a escolhida vira o "completo" (o que e publicado e o link dos Shorts); a outra vai para a pasta
#     "antigos" do projeto. Se ele quiser, a escolha vale para as proximas series (config.json).
# Enquanto ele nao escolhe, o Studio nao deixa publicar a serie (projetos.py: "serie_escolher").
from pathlib import Path

from nucleo.comum import carregar_config, gravar_json, ler_json, mover_para_antigos, salvar_config, tempo_txt
from videos_longos import roteiro_melhores as rm

CURTA = "curta"  # o id da versao curta no melhores.json
ROTULO = "Versão curta"
MIN_POR_HORA, PISO_MIN = 2.0, 20.0  # a duracao da 1.20.0: 2 min por hora, com 20 min no minimo
QUASE_IGUAL = 0.75  # se a curta passar disto da completa, nao ha o que comparar


def alvo_da_curta(roteiro: dict) -> float:
    """Quanto a versao curta deve durar (s)."""
    horas = float((roteiro.get("duracao") or {}).get("horas") or 0)
    return max(horas * MIN_POR_HORA, PISO_MIN) * 60


def versao_curta(roteiro: dict, conf: dict) -> dict | None:
    """O mesmo roteiro, mais curto. None = ficaria quase do tamanho do completo (pouco material)."""
    from videos_longos import revisao_serie

    por_id = {m["id"]: m for m in roteiro.get("candidatos") or []}
    ordem = [i for i in roteiro.get("ordem") or [] if i in por_id]
    alvo, total = alvo_da_curta(roteiro), sum(rm._dur(por_id[i]) for i in ordem)
    if len(ordem) < 3 or alvo >= QUASE_IGUAL * total:
        return None
    blocos = rm.blocos_da_ordem(ordem, por_id)
    melhores = [max(ids, key=lambda i: por_id[i]["nota"]) for _b, ids in blocos]
    ficam, soma = set(), 0.0

    def pega(i):
        nonlocal soma
        if i not in ficam:
            ficam.add(i)
            soma += rm._dur(por_id[i])

    pega(ordem[0])
    pega(ordem[-1])
    por_nota = sorted(ordem, key=lambda i: -por_id[i]["nota"])  # estavel: empate fica na ordem do video
    for lista in (sorted(melhores, key=lambda i: -por_id[i]["nota"]), por_nota):
        for i in lista:
            if soma >= alvo:
                break
            if i not in ficam and soma + rm._dur(por_id[i]) <= alvo * 1.1:
                pega(i)
    nova = []
    for _b, ids in blocos:
        sobrou = [i for i in ids if i in ficam]
        if sobrou and ids[0] not in ficam and sobrou[-1] != ordem[-1]:  # quem abria o bloco saiu
            abre = rm.quem_abre([por_id[i] for i in sobrou])["id"]
            sobrou = [abre, *(i for i in sobrou if i != abre)]
        nova += sobrou
    return revisao_serie.refazer({**roteiro, "ordem": nova, "partes": []}, {**conf, "top10": False})


def video_da_curta(roteiro: dict, conf: dict) -> dict | None:
    """A versao curta no formato da lista do kit (kit_serie.videos)."""
    from videos_longos.kit_serie import com_fim

    curta = versao_curta(roteiro, conf)
    if curta is None:
        return None
    textos = {k: str(roteiro.get(k) or "") for k in ("titulo", "titulo_en", "descricao", "descricao_en")}
    return {"id": CURTA, "rotulo": ROTULO, **textos, "titulo": com_fim(textos["titulo"], "(versão curta)"),
            "roteiro": curta, "cartelas": None}  # fmt: skip


# --------------------------------------------------------------------------- a escolha


def _gerados(pasta: Path) -> tuple:
    """(melhores.json, completo (ou as partes), curta) que estao no PC."""
    dados = ler_json(Path(pasta) / "melhores.json", {}) or {}
    videos = [v for v in dados.get("videos") or [] if Path(str(v.get("arquivo") or "_")).is_file()]
    longos = [v for v in videos if str(v.get("id") or "").split("_")[0] == "completo"]
    return dados, longos, next((v for v in videos if v.get("id") == CURTA), None)


def falta_escolher(videos: list) -> bool:
    """True = as duas versoes estao na lista do melhores.json e o dono ainda nao disse qual ficou melhor."""
    ids = {str(v.get("id") or "").split("_")[0] for v in videos if isinstance(v, dict)}
    return {CURTA, "completo"} <= ids


def para_escolher(pasta: Path) -> list:
    """O que a tela mostra: [{"id", "rotulo", "duracao", "momentos", "arquivos"}], a completa primeiro."""
    _dados, longos, curta = _gerados(pasta)
    if not longos or not curta:
        return []

    def linha(ident, rotulo, videos):
        return {"id": ident, "rotulo": rotulo, "duracao": tempo_txt(sum(float(v.get("duracao") or 0) for v in videos)),
                "momentos": sum(len(v.get("momentos") or []) for v in videos),
                "arquivos": [str(v["arquivo"]) for v in videos]}  # fmt: skip

    return [linha("completo", "Completa", longos), linha(CURTA, ROTULO, [curta])]


def escolher(pasta: Path, qual: str, sempre: bool = False) -> dict:
    """Fica so a versao escolhida (a outra vai para a pasta "antigos"). A curta passa a ser o "completo", e o roteiro
    fica com os momentos dela (o resto vira reserva; o Desfazer da revisao volta). sempre = as proximas series ja
    saem nessa duracao. Devolve o roteiro de agora."""
    from videos_longos import render_melhores, revisao_serie

    pasta = Path(pasta)
    dados, longos, curta = _gerados(pasta)
    if not longos or not curta:
        raise ValueError("Não há duas durações para escolher: gere as duas antes.")
    if qual not in ("completo", CURTA):
        raise ValueError("Escolha uma das duas versões.")
    roteiro, sai = rm.guardado(pasta), [curta] if qual == "completo" else longos
    if qual == CURTA:
        ids = [m["id"] for m in curta.get("momentos") or []]
        conf = revisao_serie.contexto(pasta)["conf"]
        novo = revisao_serie.refazer({**roteiro, "ordem": ids, "partes": []}, conf)
        # o Top 10 ja gerado continua o mesmo. E quem saiu, saiu pela duracao, nao por ser ruim: sai tambem da
        # "ordem_original", para o aprendizado (aprendizado_serie.registrar) nao contar como momento que voce tirou
        sairam = set(roteiro.get("ordem") or []) - set(ids)
        original = [i for i in roteiro.get("ordem_original") or [] if i not in sairam]
        duracao = roteiro.get("duracao") or {}
        novo = {**novo, "top10": roteiro.get("top10") or [], "ordem_original": original,
                "duracao": {**duracao, "alvo": round(alvo_da_curta(roteiro), 1)}}  # fmt: skip
        roteiro = revisao_serie.gravar(pasta, roteiro, novo)
        curta = {**curta, "id": "completo", "rotulo": "Completo", "titulo": str(roteiro.get("titulo") or "")}
    fora = {v["id"] for v in sai} | {CURTA}
    ficam = [v for v in dados["videos"] if v.get("id") not in fora]
    if qual == CURTA:
        ficam = [curta, *ficam]
    arquivos = [Path(a) for v in sai for a in [v["arquivo"], *(v.get("legendas") or [])]]
    mover_para_antigos(pasta / render_melhores.PASTA_VIDEO, arquivos)
    gravar_json(pasta / render_melhores.ARQ_FINAL, {
        **dados, "videos": ficam, "assinatura": render_melhores.assinatura_do_roteiro(roteiro)})  # fmt: skip
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    gravar_json(pasta / "projeto.json", {**projeto, "duracao_escolhida": "curta" if qual == CURTA else "completa"})
    if sempre:
        mudancas = {"mm_comparar_duracao": False}
        if qual == CURTA:
            mudancas.update({"mm_min_por_hora": int(MIN_POR_HORA), "mm_piso_min": int(PISO_MIN)})
        salvar_config(mudancas)
    return roteiro


def convem_comparar(roteiro: dict, conf: dict, cfg: dict | None = None) -> dict | None:
    """Vale oferecer as duas duracoes antes de gerar? {"completa", "curta"} (tempos em texto), ou None (o dono ja
    decidiu, escreveu a duracao no perfil, ou ha pouco material)."""
    cfg = cfg if cfg is not None else carregar_config()
    if not cfg.get("mm_comparar_duracao", True) or conf.get("alvo_perfil") or conf.get("modo"):
        return None  # "modo" = retrospectiva do ano: a duracao dela sai do material (e do que foi escrito ao criar)
    curta = versao_curta(roteiro, conf)
    if curta is None:
        return None
    return {"completa": rm._hm(roteiro.get("duracao_video") or 0), "curta": rm._hm(curta["duracao_video"])}
