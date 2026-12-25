# UM VIDEO INTEIRO (1.29.0): os melhores momentos da serie saem como UM video, com historia e ritmo do comeco ao fim, e nao
# como uma pilha de cortes separados por cartelas. Aqui ficam as regras; quem usa: roteiro_melhores.py (a ordem),
# render_melhores.py (as emendas e as pausas), imagem_melhores.py (sem textos) e mixagem_longo.py (a musica).
#   - a historia anda na ordem em que aconteceu, sem puxar o melhor para a frente;
#   - dois momentos quase colados viram uma cena so, sem corte;
#   - cada cena tem o seu ritmo, pelo clima: na correria as pausas somem e o corte e seco; no drama o silencio fica;
#   - nenhuma cartela, nenhum selo e nenhum texto na tela: a troca de episodio e uma emenda como as outras;
#   - a musica entra quando o ritmo muda, segura a cena e depois respira.
# Desligar (voltar as cartelas): "mm_video_inteiro": false no config.json. A retrospectiva do ano nao muda: nela cada bloco e
# um jogo, e sem o nome na tela ninguem saberia que jogo e aquele.
JUNTAR_CENA = 25.0  # dois momentos com ate isso entre eles viram uma cena so (s)
CENA_MAX = 240.0  # ...se a cena nao passar disto

# respiro = quanto sobra no fim da cena antes de cortar (s); silencio_min = pausa a partir da qual a espera sai (s);
# musica = por quanto tempo ela segura a cena depois que entra (s)
RITMOS = {
    "frenetico": {"respiro": 0.15, "silencio_min": 1.7, "musica": 90.0},
    "solto": {"respiro": 0.35, "silencio_min": 2.2, "musica": 40.0},
    "drama": {"respiro": 1.0, "silencio_min": 4.0, "musica": 90.0},
    "calmo": {"respiro": 0.7, "silencio_min": 3.0, "musica": 25.0},
}
DO_CLIMA = {"caotico": "frenetico", "epico": "frenetico", "engracado": "solto", "tenso": "drama", "emocionante": "drama",
            "calmo": "calmo"}  # fmt: skip


def ligado(cfg: dict, roteiro: dict | None = None) -> bool:
    return bool(cfg.get("mm_video_inteiro", True)) and (roteiro or {}).get("modo") != "retrospectiva"


def ritmo_de(m: dict) -> str:
    return DO_CLIMA.get(str(m.get("clima") or ""), "solto")


def regras_de(m: dict) -> dict:
    return RITMOS[ritmo_de(m)]


def em_ordem(ids: list, por_id: dict) -> list:
    """Os momentos na ordem em que aconteceram."""
    return sorted(ids, key=lambda i: (por_id[i]["ep"], por_id[i]["inicio"]))


def juntar_cenas(ordem: list, candidatos: list, zonas: dict) -> list:
    """Os candidatos com o fim de cada momento esticado ate o comeco do proximo do video, quando os dois sao quase a mesma
    cena. zonas = {ep: [{"inicio", "fim"}]}: intro, espera e despedida nunca entram no meio."""
    por_id = {m["id"]: dict(m) for m in candidatos}
    comeco = None  # onde comecou a cena que esta crescendo
    for i, j in zip(ordem, ordem[1:]):
        a, b = por_id[i], por_id[j]
        comeco = a["inicio"] if comeco is None else comeco
        vao = b["inicio"] - a["fim"]
        proibido = any(
            float(z["inicio"]) < b["inicio"] and float(z["fim"]) > a["fim"] for z in zonas.get(a["ep"]) or []
        )
        if a["ep"] == b["ep"] and 0 < vao <= JUNTAR_CENA and not proibido and b["fim"] - comeco <= CENA_MAX:
            a["fim"] = b["inicio"]
        else:
            comeco = None
    return [por_id[m["id"]] for m in candidatos]


def janelas_da_musica(linhas: list, por_id: dict, frases: list, menor: float = 28.0) -> list:
    """Onde a musica toca: ela entra quando o ritmo da historia muda, segura a cena e depois para. linhas = o mapa do video
    (mixagem_longo.mapa). frases = [(inicio, fim)]: nenhuma musica comeca no meio de uma."""
    from videos_longos.mixagem_longo import JANELA_MIN, _comeco_sem_frase

    partes = []  # [inicio, fim, clima]: cenas seguidas do mesmo clima
    for t0, t1, i, *_ in linhas:
        clima = (por_id.get(i) or {}).get("clima") or "engracado"
        if partes and partes[-1][2] == clima:
            partes[-1][1] = t1
        else:
            partes.append([t0, t1, clima])
    cheias = []  # uma cena curta no meio nao troca a musica
    for p in partes:
        if cheias and (p[1] - p[0] < menor or cheias[-1][2] == p[2]):
            cheias[-1][1] = p[1]
        else:
            cheias.append(p)
    out = []
    for a, b, clima in cheias:
        x = _comeco_sem_frase(a, b, frases)
        x = a if x is None else x
        if out:
            x = max(x, out[-1]["fim"])
        fim = min(b, x + regras_de({"clima": clima})["musica"])
        if fim - x >= JANELA_MIN:
            out.append({"inicio": x, "fim": fim, "clima": clima, "motivo": "ritmo"})
    return out


PEDIDO = """
ATENÇÃO, ESTE É O MAIS IMPORTANTE: o resultado é UM VÍDEO INTEIRO, com começo, meio e fim, e não uma lista de melhores momentos.
Onde as regras do manual falarem em cartela, bloco que abre com o mais forte ou clímax fora de ordem, vale o que está aqui:
- Primeiro ache a HISTÓRIA da série: o que o jogador quer, o que atrapalha, quando piora, quando vira e como acaba. Depois escolha
  os momentos que contam essa história. Um lance bom que não tem ligação com nada pode ficar de fora.
- A ordem é a ordem em que aconteceu, no vídeo inteiro. Nada de puxar o melhor para a frente.
- Causa e consequência: se entra a vitória, entra antes uma tentativa que deu errado; se entra a raiva, entra o que causou.
  Prefira momentos seguidos da mesma cena a pedaços soltos de cenas diferentes.
- Ritmo que varia: junte sequências frenéticas (caotico, epico), depois segure (tenso, emocionante) e alivie (engracado). O clima de
  cada momento decide o corte e a música dele; evite muitos minutos seguidos do mesmo clima.
- Nenhum texto na tela: não existe cartela. O campo "cartela" vira só o nome do capítulo no YouTube.
- "musica" fica vazio ([]): o Studio põe a trilha pelo clima das cenas.
"""
