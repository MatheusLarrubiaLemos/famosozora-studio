# MELHORES MOMENTOS DE SERIE nas telas novas (1.20.0, Fase 10): criar (uma ou varias series na fila), revisar o
# roteiro (tirar, por, trocar, mover, ajustar, efeitos), o checklist antes de gerar, o perfil e a retencao.
# As contas ficam em videos_longos/revisao_serie.py; a tela, em web/serie.js. 1.21.0: a retrospectiva do ano usa a mesma
# revisao (projeto com "modo": "retrospectiva"; ela e criada em interface_web/retrospectiva.py).
import re
from datetime import datetime
from pathlib import Path

from interface_web.acoes import Aviso, copiar, escolher_pasta, rodar_script, tarefas
from nucleo.comum import PASTA_CANAL, PASTA_SHORTS, gravar_json, nome_de_pasta, tempo_txt
from videos_longos import revisao_serie as rev
from videos_longos import roteiro_melhores as rm
from videos_longos import roteiro_retrospectiva as rr
from videos_longos import serie_melhores as sm
from videos_longos.imagem_melhores import tempo_do_efeito

MODULOS = ("videos_longos.serie_melhores", "videos_longos.render_melhores", "videos_longos.retrospectiva")
CAMPOS_PERFIL = ("jogo", "genero", "musica_modo", "clima_musica", "duracao_alvo_min", "top10",
                 "palavras_intro", "palavras_despedida", "modelo_titulo", "modelo_titulo_en")  # fmt: skip


def _pasta(nome: str) -> Path:
    pasta = PASTA_SHORTS / nome
    if not nome_de_pasta(nome) or not sm.e_serie(pasta):
        raise Aviso("Série não encontrada.")
    return pasta


def _roteiro(pasta: Path) -> dict:
    dados = rm.guardado(pasta)
    if not dados:
        raise Aviso("Ainda não tem roteiro: analise antes (ou espere a análise terminar, em Rodando agora).")
    return dados


def _rodando(nome: str) -> bool:
    """A fila de series roda sem projeto: enquanto ela roda, nenhuma serie e mexida."""
    return any(t["situacao"] == "rodando" and t["modulo"] in MODULOS and t["projeto"] in (nome, "") for t in tarefas())


def _livre(nome: str):
    if _rodando(nome):
        raise Aviso("Este projeto está sendo analisado ou gerado agora (veja em Rodando agora).")


# --------------------------------------------------------------------------- criar


def series_da_pasta(pasta: Path) -> list:
    """A pasta escolhida e a playlist, ou uma pasta com varias playlists dentro (cada uma vira uma serie da fila)."""
    from nucleo.limpeza import tamanho_txt

    achadas = []
    dentro = [] if sm.episodios_da_pasta(pasta) else sorted(p for p in pasta.iterdir() if p.is_dir())
    for p in [pasta, *dentro]:
        eps = sm.episodios_da_pasta(p)
        if repetidos := sm.numeros_repetidos(eps):
            raise Aviso(f"Pasta {p.name}: {repetidos}")
        if eps:
            achadas.append({"pasta": str(p), "serie": p.name, "episodios": len(eps),
                            "tamanho": tamanho_txt(sum(e["video"].stat().st_size for e in eps)),
                            "ja_existe": sm.e_serie(sm.pasta_da_serie(p.name))})  # fmt: skip
    if not achadas:
        raise Aviso(f"Não achei episódios (01 - título.mp4, 02 - ...) na pasta {pasta.name}.")
    return achadas


def opcoes() -> dict:
    from videos_longos import compilacao, outro, perfil_serie

    return {"perfis": perfil_serie.listar(), "series": compilacao.series_existentes(),
            "tem_outro": bool(outro.achar_outro())}  # fmt: skip


def nova(series: list, perfil: str, top10) -> object:
    pedidos, nomes = [], set()
    for s in series:
        nome, pasta = str((s or {}).get("serie") or "").strip(), str((s or {}).get("pasta") or "")
        if not nome:
            raise Aviso("Dê um nome para cada série.")
        projeto = sm.pasta_da_serie(nome)
        if projeto.name.lower() in nomes:
            raise Aviso(f"Duas séries com o mesmo nome: {nome}.")
        nomes.add(projeto.name.lower())
        if projeto.exists() and not sm.e_serie(projeto):
            raise Aviso(f"Já existe outro projeto chamado “{projeto.name}”. Troque o nome da série.")
        if pasta and not Path(pasta).is_dir():
            raise Aviso(f"Não achei a pasta {pasta}.")
        _livre(projeto.name)
        pedidos.append({"pasta": pasta, "serie": nome, "perfil": str(perfil or ""),
                        "top10": None if top10 is None else bool(top10)})  # fmt: skip
    return _fila(pedidos)


def _fila(pedidos: list):
    if not pedidos:
        raise Aviso("Escolha pelo menos uma série.")
    arq = PASTA_CANAL / "automacao" / f"fila_series_{datetime.now():%Y%m%d_%H%M%S_%f}.json"
    arq.parent.mkdir(parents=True, exist_ok=True)
    gravar_json(arq, pedidos)
    projeto = sm.pasta_da_serie(pedidos[0]["serie"]).name if len(pedidos) == 1 else ""
    return rodar_script("videos_longos.serie_melhores", "--fila", arq, projeto=projeto)


def analisar_de_novo(nome: str):
    from nucleo.comum import ler_json

    pasta = _pasta(nome)
    _livre(nome)
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    if projeto.get("modo") == rr.MODO:
        return rodar_script("videos_longos.retrospectiva", pasta, projeto=nome)
    return _fila([{"projeto": str(pasta), "serie": projeto.get("serie") or nome}])


# --------------------------------------------------------------------------- revisar


def abrir(nome: str, rot: dict | None = None, c: dict | None = None) -> dict:
    pasta = _pasta(nome)
    rot, c = rot or _roteiro(pasta), c or rev.contexto(pasta)
    por_id = {m["id"]: m for m in rot["candidatos"]}
    na_ordem = set(rot["ordem"])
    efeitos, quando = {}, {}
    for e in rot.get("efeitos") or []:
        efeitos.setdefault(e["id"], []).append(e["tipo"])
        if m := por_id.get(e["id"]):  # o Claude escreve "00:00:04"; a conta e a mesma do render, para a tela mostrar o lugar certo
            quando.setdefault(e["id"], []).append(
                {"tipo": e["tipo"], "tempo": round(tempo_do_efeito(e, m) - m["inicio"], 2)})  # fmt: skip
    shorts, top = {s["id"] for s in rot.get("shorts") or []}, {t["id"]: t["posicao"] for t in rot.get("top10") or []}
    climax, do_ano = set(rot.get("climax") or []), rev.e_do_ano(rot)

    def linha(m):
        ep = c["eps"].get(m["ep"]) or {}
        # bloco = onde ele esta no video; grupo = o episodio ou o jogo (a reserva do mesmo grupo aparece primeiro)
        return {"id": m["id"], "ep": m["ep"], "bloco": rm.bloco_de(m), "grupo": m.get("bloco_jogo", m["ep"]),
                "rotulo": rm.rotulo_de(m), "sem_short": do_ano and rr.e_leve(ep),
                "titulo": m.get("titulo") or "", "tipo": m.get("tipo") or "",
                "clima": m.get("clima") or "", "nota": m.get("nota"), "duracao": round(m["fim"] - m["inicio"], 1),
                "inicio": m["inicio"], "fim": m["fim"], "de": f"{tempo_txt(m['inicio'])} → {tempo_txt(m['fim'])}",
                "video": str(ep.get("video") or ""), "existe": Path(str(ep.get("video") or "_")).is_file(),
                "porque": m.get("por_que") or "", "efeitos": efeitos.get(m["id"], []), "quando_efeito": quando.get(m["id"], []),
                "short": m["id"] in shorts, "top": top.get(m["id"]), "climax": m["id"] in climax}  # fmt: skip

    reservas = sorted((m for m in rot["candidatos"] if m["id"] not in na_ordem), key=lambda m: -m["nota"])
    blocos = {b["ep"]: b for b in rot.get("blocos") or []}
    linhas = []
    for ep, e in sorted(c["eps"].items()):
        total = float(e.get("duracao") or 0) or 1.0
        linhas.append({"ep": ep, "rotulo": (e.get("rotulo") if do_ano else "") or f"EP {ep}",
                       "titulo": e.get("titulo_ep") or "", "duracao": total,
                       "fora": str(ep) in ((rot.get("analise") or {}).get("de_fora") or {}),
                       "zonas": [[z["inicio"], z["fim"], z.get("tipo") or z.get("motivo") or "proibida"]
                                 for z in e.get("zonas") or []]})  # fmt: skip
    return {"nome": nome, "serie": c["serie"], "titulo": rot.get("titulo") or "", "rodando": _rodando(nome),
            "modo": rot.get("modo") or "serie", "agradecimento": rot.get("agradecimento") or "",
            "resumo": rev.resumo(rot), "segundos": float(rot.get("duracao_video") or 0),
            "momentos": [linha(por_id[i]) for i in rot["ordem"] if i in por_id],
            "reservas": [linha(m) for m in reservas], "blocos": blocos, "episodios": linhas,
            "partes": len(rot.get("partes") or []) if len(rot.get("partes") or []) > 1 else 0,
            "efeitos": [e for e in rm.EFEITOS if e != "texto"], "climas": climas(),
            "desfazer": len(rot.get("desfazer") or []), "avisos": _avisos(rot)}  # fmt: skip


RE_SEM_OUTRO = re.compile(r"^Episódio \d+: Não achei o outro")


def _avisos(rot: dict) -> list:
    """O que a pessoa precisa saber antes de revisar: o que ficou de fora primeiro, depois o resto da analise e o roteiro."""
    analise, do_roteiro = rot.get("analise") or {}, rot.get("avisos") or []
    todos = [*(a for a in do_roteiro if "Desfazer" in a), *(analise.get("avisos") or []), *do_roteiro]
    nomes = list((analise.get("de_fora") or {}).values())
    fora = [a for a in todos if "ficou de fora" in a or any(a.startswith(n) for n in nomes)]
    return _sem_repetir_o_do_outro(sorted(dict.fromkeys([*fora, *todos]), key=lambda a: a.startswith("O meme ")))[:8]


def _sem_repetir_o_do_outro(avisos: list) -> list:
    """Um aviso igual por episodio ("Nao achei o outro no fim do video") vira uma frase so."""
    iguais = [a for a in avisos if RE_SEM_OUTRO.match(a)]
    if len(iguais) < 2:
        return avisos
    junto = (f"Em {len(iguais)} episódios o Studio não reconheceu o encerramento do canal e cortou os últimos segundos por "
             "garantia. Não precisa fazer nada.")  # fmt: skip
    return [*(a for a in avisos if a not in iguais), junto]


def climas() -> list:
    from autoedit.momentos_v2 import CLIMAS

    return list(CLIMAS)


def mudar(nome: str, op: str, ident: str, valor) -> dict:
    pasta = _pasta(nome)
    _livre(nome)
    rot = _roteiro(pasta)
    c = rev.contexto(pasta)
    try:
        novo = (
            rev.desfazer(pasta, rot)
            if op == "desfazer"
            else rev.gravar(pasta, rot, rev.mudar(rot, op, c, ident, valor))
        )
    except (ValueError, TypeError) as e:
        raise Aviso(str(e) or "Não deu para fazer essa mudança.") from None
    return abrir(nome, novo, c)


def gerar(nome: str, mesmo_assim: bool, so: str = "", comparar: bool | None = None) -> dict:
    """Confere o checklist; com algo errado, devolve a lista (a tela pergunta) em vez de gerar. comparar = fazer
    tambem a versao curta (None = se valer a pena, a tela pergunta: {"comparar": {"completa", "curta"}})."""
    from videos_longos import duas_duracoes

    pasta = _pasta(nome)
    _livre(nome)
    rot, c = _roteiro(pasta), rev.contexto(pasta)
    lista = rev.checklist(rot, c)
    if not mesmo_assim and not all(x["ok"] for x in lista):
        return {"checklist": lista, "gerando": False}
    if comparar is None and not so:
        duas = duas_duracoes.convem_comparar(rot, c["conf"], c["cfg"])
        if duas:
            return {"checklist": lista, "gerando": False, "comparar": duas}
    args = ["--so", so] if so in ("completo", duas_duracoes.CURTA, "top10") else []
    args += ["--comparar"] if comparar else []
    t = rodar_script("videos_longos.render_melhores", pasta, *args, projeto=nome)
    return {"checklist": lista, "gerando": True, "tarefa": t.id}


def duracoes(nome: str) -> dict:
    """As duas versoes prontas para assistir e escolher."""
    from videos_longos import duas_duracoes

    versoes = duas_duracoes.para_escolher(_pasta(nome))
    if not versoes:
        raise Aviso("As duas durações ainda não estão prontas: clique em “Gerar os vídeos” e escolha fazer as duas.")
    return {"versoes": versoes}


def escolher_duracao(nome: str, qual: str, sempre: bool) -> None:
    from videos_longos import duas_duracoes

    pasta = _pasta(nome)
    _livre(nome)
    try:
        duas_duracoes.escolher(pasta, qual, sempre)
    except ValueError as e:
        raise Aviso(str(e)) from None
    except OSError:
        raise Aviso("O Windows está segurando o vídeo (ele está aberto em algum player?). Feche e tente de novo.") from None


def perfil(nome: str, dados: dict | None) -> dict:
    from nucleo.comum import ler_json
    from videos_longos import perfil_serie

    pasta = _pasta(nome)
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    qual = str(projeto.get("perfil") or projeto.get("serie") or nome)
    atual = perfil_serie.carregar(qual)
    if dados is not None:
        _livre(nome)
        atual = {**atual, **{k: dados[k] for k in CAMPOS_PERFIL if k in dados}}
        perfil_serie.salvar(qual, atual)
        atual = perfil_serie.carregar(qual)
        if "top10" in dados:
            gravar_json(pasta / "projeto.json", {**projeto, "top10": bool(atual["top10"])})
    proprios = perfil_serie.titulos_do_dono(atual, qual)  # modelo que o dono nao escreveu aparece vazio (o Claude escreve)
    vazios = {m: "" for t, m in (("titulo", "modelo_titulo"), ("titulo_en", "modelo_titulo_en")) if t not in proprios}
    return {"perfil": {**{k: atual.get(k) for k in CAMPOS_PERFIL}, **vazios}, "nome_perfil": qual, "climas": climas(),
            "modo": projeto.get("modo") or "serie"}  # fmt: skip


def executar(acao: str, dados: dict) -> dict | None:
    from videos_longos import aprendizado_serie

    p = str(dados.get("p") or "")
    if acao == "serie_opcoes":
        return opcoes()
    if acao == "serie_pasta":
        pasta = Path(str(dados["pasta"])) if dados.get("pasta") else escolher_pasta()
        return {"series": series_da_pasta(pasta) if pasta else []}
    if acao == "serie_nova":
        return {"tarefa": nova(dados.get("series") or [], str(dados.get("perfil") or ""), dados.get("top10")).id}
    if acao == "serie_analisar":
        if not dados.get("mesmo_assim") and (rm.guardado(_pasta(p)) or {}).get("revisado"):
            return {"perguntar": "Você já mexeu neste roteiro. A análise monta outro no lugar dele (dá para voltar ao seu "
                                 "com o Desfazer, na revisão)."}  # fmt: skip
        return {"tarefa": analisar_de_novo(p).id}
    if acao == "serie_abrir":
        return {"dados": abrir(p)}
    if acao == "serie_mudar":
        return {"dados": mudar(p, str(dados.get("op") or ""), str(dados.get("id") or ""), dados.get("valor"))}
    if acao == "serie_checklist":
        pasta = _pasta(p)
        return {"checklist": rev.checklist(_roteiro(pasta), rev.contexto(pasta))}
    if acao == "serie_gerar":
        comparar = None if dados.get("comparar") is None else bool(dados["comparar"])
        return gerar(p, bool(dados.get("mesmo_assim")), str(dados.get("so") or ""), comparar)
    if acao == "serie_duracoes":
        return duracoes(p)
    if acao == "serie_escolher":
        escolher_duracao(p, str(dados.get("qual") or ""), bool(dados.get("sempre")))
        return {}
    if acao == "serie_perfil":
        return perfil(p, dados.get("perfil") if isinstance(dados.get("perfil"), dict) else None)
    if acao == "serie_retencao":  # o pedido para o Claude ler o grafico no YouTube Studio
        try:
            texto = aprendizado_serie.pedido_retencao(_pasta(p))
        except RuntimeError as e:
            raise Aviso(str(e)) from None
        return {"texto": texto, "copiado": copiar(texto) if not dados.get("so_texto") else False}
    if acao == "serie_aprender":
        pasta = _pasta(p)
        try:
            quedas = aprendizado_serie.aprender_retencao(pasta, rev.contexto(pasta)["serie"])
        except RuntimeError as e:
            raise Aviso(str(e)) from None
        return {"quedas": [f"{q['tempo']} · −{q['queda']:g}% · {q['titulo']} ({q['tipo']}, {q['duracao']:.0f} s)"
                           for q in quedas]}  # fmt: skip
    return None
