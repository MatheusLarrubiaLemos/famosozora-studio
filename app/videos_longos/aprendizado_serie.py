# APRENDER COM CADA SERIE (1.20.0, Fase 11): o que o dono tirou e colocou na revisao dos melhores momentos de serie,
# e onde o publico foi embora depois de publicado. Fica em aprendizado_melhores.json (pasta de trabalho).
# Nas proximas series, um resumo curto (ate ~1.500 letras) vai junto no pedido do Claude (momentos e roteiro).
#   - registrar(): chamado ao gerar o video. Compara o roteiro que o Claude montou com o que ficou. Gerar de novo
#     troca o registro da mesma serie (nada conta duas vezes).
#   - retencao: com o canal ligado, o Studio mede sozinho as quedas e os picos de cada momento (canal/aprender.py). Sem o
#     canal, o Claude le o grafico no YouTube Studio e grava retencao.json na pasta da serie; o Studio descobre em qual
#     momento caiu cada queda. Os dois valem juntos: nada do que ja foi aprendido a mao se perde.
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from nucleo.comum import PASTA_CANAL, gravar_json, ler_json, ler_tempo, tempo_txt

ARQUIVO = PASTA_CANAL / "aprendizado_melhores.json"
ARQ_RETENCAO = "retencao.json"
LETRAS = 1500
SERIES_GUARDADAS = 40


def ler() -> dict:
    dados = ler_json(ARQUIVO, {}) or {}
    series = dados.get("series") if isinstance(dados, dict) else None
    return {"versao": 1, "series": series if isinstance(series, dict) else {}}


def _gravar(dados: dict):
    series = dados["series"]
    for nome in sorted(series, key=lambda n: str(series[n].get("quando")))[: max(0, len(series) - SERIES_GUARDADAS)]:
        del series[nome]
    gravar_json(ARQUIVO, dados)


def _linha(m: dict, motivo: str = "") -> dict:
    return {"id": m["id"], "tipo": m.get("tipo") or "", "clima": m.get("clima") or "", "nota": m.get("nota"),
            "titulo": str(m.get("titulo") or "")[:80], "motivo": str(motivo or "").strip()[:160]}  # fmt: skip


def registrar(roteiro: dict, serie: str, perfil: dict) -> dict | None:
    """Guarda o que saiu, o que entrou e o que ficou na revisao. Sem revisao (nada mudou), so conta o que ficou."""
    original = [i for i in roteiro.get("ordem_original") or []]
    if not original:
        return None
    por_id = {m["id"]: m for m in roteiro.get("candidatos") or []}
    final, motivos = set(roteiro.get("ordem") or []), roteiro.get("motivos") or {}
    antes = set(original)
    dados = ler()
    velho = dados["series"].get(serie) or {}
    dados["series"][serie] = {
        "quando": datetime.now().isoformat(timespec="seconds"), "jogo": str(perfil.get("jogo") or serie),
        "genero": str(perfil.get("genero") or ""), "revisado": bool(roteiro.get("revisado")),
        "tirou": [_linha(por_id[i], motivos.get(i)) for i in original if i not in final and i in por_id],
        "pos": [_linha(por_id[i], motivos.get(i)) for i in roteiro["ordem"] if i not in antes and i in por_id],
        "ficou": dict(Counter(por_id[i].get("tipo") or "" for i in final & antes if i in por_id)),
        "quedas": velho.get("quedas") or []}  # fmt: skip
    _gravar(dados)
    return dados["series"][serie]


def _com_o_canal(series: dict) -> dict:
    """As series com as quedas e os picos medidos nos numeros do canal. A leitura feita a mao continua valendo para os videos
    que o Studio nao mediu."""
    from canal import aprender

    juntas = {nome: dict(s) for nome, s in series.items()}
    for nome, medido in aprender.das_series().items():
        s = juntas.setdefault(nome, {"jogo": nome, "quando": ""})
        novas = [q for q in medido.get("quedas") or [] if isinstance(q, dict)]
        s["picos"] = [q for q in medido.get("picos") or [] if isinstance(q, dict)]
        medidos = {q.get("video") for q in [*novas, *s["picos"]]}
        s["quedas"] = [*novas, *(q for q in s.get("quedas") or [] if q.get("video") not in medidos)]
    return juntas


def para_o_pedido(jogo: str = "", pasta: Path | None = None) -> str:
    """O que vai em perfil["aprendizado"]: o que o dono mostrou nas series e as tecnicas aprendidas (aprendizado/aplicar.py)."""
    from aprendizado import aplicar

    texto = aplicar.texto_do_longo()
    if texto and pasta is not None:
        aplicar.anotar_serie(pasta)
    return "\n\n".join(t for t in (resumo(jogo), texto) if t)


def resumo(jogo: str = "", limite: int = LETRAS) -> str:
    """O texto que vai no pedido do Claude, ou "" se ainda nao ha o que ensinar. As series do mesmo jogo vem antes."""
    series = sorted(_com_o_canal(ler()["series"]).values(), key=lambda s: str(s.get("quando")), reverse=True)
    series.sort(key=lambda s: str(s.get("jogo") or "").lower() != str(jogo or "").lower())
    revisadas = [s for s in series if s.get("revisado")]
    tirou, ficou, pos = Counter(), Counter(), Counter()
    for s in revisadas:
        tirou.update(x["tipo"] for x in s.get("tirou") or [])
        pos.update(x["tipo"] for x in s.get("pos") or [])
        ficou.update(s.get("ficou") or {})
    linhas = []
    for tipo, n in tirou.most_common():
        total = n + ficou[tipo]
        if tipo and n >= 2 and n / total >= 0.4:
            linhas.append(f"- costuma TIRAR {tipo} ({n} de {total})")
    mantem = [t for t, n in ficou.most_common() if t and n >= 3 and tirou[t] / (n + tirou[t]) <= 0.15]
    if mantem:
        linhas.append(f"- quase sempre MANTÉM: {', '.join(mantem[:5])}")
    if pos:
        linhas.append("- costuma PÔR de volta: " + ", ".join(f"{t} ({n})" for t, n in pos.most_common(3) if t))
    for chave, fez in (("picos", "voltou para ver de novo"), ("quedas", "foi embora ou pulou")):
        tipos = Counter(q.get("tipo") for s in series for q in s.get(chave) or [] if q.get("tipo"))
        if tipos:
            linhas.append(f"- o público {fez} em (é pista, não regra): " + ", ".join(f"{t} ({n}x)" for t, n in tipos.most_common(4)))
    for s in series:
        achados = [*(s.get("picos") or [])[:4], *(s.get("quedas") or [])]
        for q in sorted(achados, key=lambda q: -float(q.get("queda") or 0)):
            if q.get("titulo"):
                nome = {"pico": "pico", "pulo": "pulo"}.get(q.get("o_que"), "queda")
                linhas.append(f"- {nome} de {q.get('queda')}% em \"{q['titulo']}\" ({q.get('tipo') or '?'}, "
                              f"{q.get('duracao', 0):.0f} s)" + (f": {q['nota']}" if q.get("nota") else ""))  # fmt: skip
        for x in s.get("tirou") or []:
            if x.get("motivo"):
                linhas.append(f"- tirou \"{x['titulo']}\" ({x['tipo']}, nota {x['nota']}): {x['motivo']}")
        for x in s.get("pos") or []:
            if x.get("motivo"):
                linhas.append(f"- pôs \"{x['titulo']}\" ({x['tipo']}, nota {x['nota']}): {x['motivo']}")
    if not linhas:
        return ""
    texto = "O que o dono do canal já mostrou que prefere (revisões e retenção das séries anteriores):"
    for linha in linhas:
        if len(texto) + len(linha) + 1 > limite:
            break
        texto += "\n" + linha
    return texto


# --------------------------------------------------------------------------- retencao do YouTube


def pedido_retencao(pasta: Path) -> str:
    """O pedido para o Claude (com o Chrome do dono) ler o grafico de retencao dos videos publicados da serie."""
    pasta = Path(pasta)
    videos = (ler_json(pasta / "melhores.json", {}) or {}).get("videos") or []
    pub = (ler_json(pasta / "projeto.json", {}) or {}).get("episodios_publicados") or {}
    linhas = [f"- id \"{v['id']}\": {v['titulo']} ({tempo_txt(v['duracao'])}) {pub[v['id']].get('link') or '(ache pelo título)'}"
              for v in videos if v.get("id") in pub]  # fmt: skip
    if not linhas:
        raise RuntimeError("Nenhum vídeo desta série foi publicado ainda.")
    formato = {
        "videos": [
            {
                "id": videos[0]["id"],
                "retencao_media_pct": 42,
                "quedas": [
                    {
                        "inicio": "00:12:30",
                        "fim": "00:13:10",
                        "queda_pct": 8,
                        "nota": "o que aparece na tela, em poucas palavras",
                    }
                ],
            }
        ]
    }
    return (
        "Claude, abra o YouTube Studio no meu Chrome (Claude in Chrome; eu já estou logado) e leia a RETENÇÃO destes "
        "vídeos. Só leia: não mude nada no canal.\n\n" + "\n".join(linhas) + "\n\n"
        "Para cada um: Conteúdo > o vídeo > Estatísticas > Envolvimento > Principais momentos para a retenção do "
        "público. Anote as quedas mais fortes do gráfico (até 10 por vídeo; não conte os primeiros 30 s nem o "
        "outro no fim): onde começa, onde termina e quantos pontos a linha caiu. Se o vídeo ainda não tiver dados, "
        "deixe quedas vazio.\n\n"
        f"Grave o resultado em:\n{pasta / ARQ_RETENCAO}\n\nneste formato:\n"
        + json.dumps(formato, ensure_ascii=False, indent=2)
    )  # fmt: skip


def aprender_retencao(pasta: Path, serie: str) -> list:
    """Le o retencao.json, acha o momento de cada queda e guarda no aprendizado. Devolve as quedas achadas."""
    from bisect import bisect_right

    pasta = Path(pasta)
    dados = ler_json(pasta / ARQ_RETENCAO, None)
    if not isinstance(dados, dict) or not isinstance(dados.get("videos"), list):
        raise RuntimeError("Ainda não há retenção para ler: peça ao Claude e espere ele gravar o retencao.json.")
    videos = {v["id"]: v for v in (ler_json(pasta / "melhores.json", {}) or {}).get("videos") or []}
    por_id = {m["id"]: m for m in (ler_json(pasta / "roteiro.json", {}) or {}).get("candidatos") or []}
    out = []
    for v in dados["videos"]:
        momentos = (videos.get((v or {}).get("id")) or {}).get("momentos") or []
        inicios = [m["inicio_video"] for m in momentos]
        for q in v.get("quedas") or []:
            try:
                t, queda = float(ler_tempo(q["inicio"])), round(float(q.get("queda_pct") or 0), 1)
            except (KeyError, TypeError, ValueError):
                continue
            k = bisect_right(inicios, t) - 1
            if k < 0 or t > momentos[k]["fim_video"] + 2:
                continue
            m = por_id.get(momentos[k]["id"])
            if m:
                out.append(
                    {
                        **_linha(m),
                        "video": v["id"],
                        "tempo": tempo_txt(t),
                        "queda": queda,
                        "duracao": round(m["fim"] - m["inicio"], 1),
                        "nota": str(q.get("nota") or "")[:120],
                    }
                )
    out.sort(key=lambda q: -q["queda"])
    todos = ler()
    s = todos["series"].setdefault(serie, {"jogo": serie, "tirou": [], "pos": [], "ficou": {}})
    s["quedas"], s["quando"] = out[:12], datetime.now().isoformat(timespec="seconds")
    _gravar(todos)
    return out
