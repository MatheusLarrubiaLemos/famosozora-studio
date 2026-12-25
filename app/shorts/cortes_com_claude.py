# "Escolher os cortes com o Claude": o que as telas, o lote e a ponte de automacao chamam.
#   gerar_cortes       a escolha inteira, em passos (shorts/escolha.py), sem gravar o cortes.json
#   salvar_cortes      grava o cortes.json: Short que ja existe (gerado, editado, na fila ou no ar) fica no numero dele,
#                      os novos entram nos numeros livres ou no fim. O anterior vira cortes_anterior.json
#   avaliar_sugestoes  da a nota so nos Shorts que a serie sugeriu, e salva
#   lista e trocar     os candidatos com nota e motivo, e a troca de um Short por outro deles (ou so mais um Short)
#   validador e juntar a resposta unica (pedido de copiar e colar e da ponte: pedido_cortes.py)
import shutil
from pathlib import Path

from nucleo import claude_local
from nucleo.comum import gravar_json, ler_json, ler_tempo
from shorts import cortes as ct
from shorts import duracao as tamanho
from shorts import escolha
from shorts.cortes import VERSAO, nota100_do
from shorts.pedido_cortes import MAXIMOS

DURACAO_MINIMA = 5.0


def validador(duracao: float, cfg: dict | None = None):
    """Funcao que confere a resposta do Claude e devolve a lista de problemas (vazia = tudo certo).
    O Short pronto (gancho + corte + final) tem de caber no maximo do config.json, acelerando no maximo ate a
    velocidade maxima (shorts/duracao.py)."""
    cfg = cfg or {}
    maxima, vel = tamanho.duracao_maxima(cfg), tamanho.velocidade_maxima(cfg)

    def validar(dados) -> list:
        if not isinstance(dados, dict) or not isinstance(dados.get("cortes"), list):
            return ['a resposta precisa ser um objeto { ... } com a lista "cortes"']
        erros = []
        for k, c in enumerate(dados["cortes"], 1):
            if not isinstance(c, dict):
                erros.append(f"corte {k}: não é um objeto {{ ... }}")
                continue
            try:
                ini, fim = ler_tempo(c["inicio"]), ler_tempo(c["fim"])
            except (KeyError, TypeError, ValueError):
                erros.append(f'corte {k}: "inicio" e "fim" precisam ser tempos como 00:12:03.5')
                continue
            if fim <= ini:
                erros.append(f"corte {k}: o fim vem antes do início")
            elif fim - ini < DURACAO_MINIMA:
                erros.append(f"corte {k}: tem só {fim - ini:.1f} s")
            else:
                gancho = _duracao_do_gancho(c.get("abertura"))
                total = tamanho.total_do_short(cfg, fim - ini, gancho)
                if total > maxima * vel + 0.5:
                    erros.append(
                        f"corte {k}: o Short pronto teria {total:.0f} s (corte de {fim - ini:.0f} s"
                        + (f" + gancho de {gancho:.0f} s" if gancho else "")
                        + f" + final) e passa de {maxima:.0f} s mesmo acelerado {vel:g}x. "
                        "Encurte: comece direto na ação e termine logo depois do ponto alto"
                    )
            if duracao and fim > duracao + 1:
                erros.append(f"corte {k}: termina depois do fim do vídeo")
            ab = c.get("abertura")
            if ab:
                try:
                    a0, a1 = ler_tempo(ab["inicio"]), ler_tempo(ab["fim"])
                    if a1 <= a0 or (duracao and a1 > duracao + 1):
                        erros.append(f"corte {k}: a abertura tem tempos errados")
                    elif c.get("virada") and a1 > ler_tempo(c["virada"]):  # cortes antigos nao dizem a virada
                        erros.append(f"corte {k}: a abertura entrega o final: ela precisa acabar antes da virada")
                except (KeyError, TypeError, ValueError):
                    erros.append(f'corte {k}: "abertura" precisa de "inicio" e "fim" (e a "virada", de um tempo)')
            if len(str(c.get("youtube_titulo") or c.get("titulo") or "")) > 100:
                erros.append(f"corte {k}: o youtube_titulo passa de 100 caracteres")
            if c.get("texto_tela") and not 3 <= len(str(c["texto_tela"]).split()) <= 7:
                erros.append(f'corte {k}: "texto_tela" precisa ter de 3 a 7 palavras')
        if dados.get("correcoes") is not None and not isinstance(dados["correcoes"], dict):
            erros.append('"correcoes" precisa ser um objeto {"errada": "certa"}')
        return erros

    return validar


def _duracao_do_gancho(ab) -> float:
    """Duracao da abertura (gancho) do corte; 0 se nao tem ou se os tempos estao errados."""
    try:
        return max(0.0, ler_tempo(ab["fim"]) - ler_tempo(ab["inicio"])) if ab else 0.0
    except (KeyError, TypeError, ValueError):
        return 0.0


def _somar_pontos(corte: dict) -> dict:
    """Corte com os pontos de cada criterio: quem soma a nota e o codigo (nota de 0 a 100, e ela dividida por 10)."""
    pontos = corte.get("pontos")
    try:
        soma = round(sum(max(0.0, min(maximo, float(pontos[k]))) for k, maximo in MAXIMOS.items()))
    except (KeyError, TypeError, ValueError):
        return corte
    return {**corte, "nota100": soma, "nota": round(soma / 10, 1)}


def juntar(respostas: list) -> dict:
    """Junta as respostas das partes: todos os cortes em ordem de tempo; se dois se sobrepuserem muito
    (na emenda entre duas partes), fica o de nota maior."""
    cortes, correcoes = [], {}
    for r in respostas:
        cortes += [_somar_pontos(c) for c in r.get("cortes", []) if isinstance(c, dict)]
        correcoes.update(r.get("correcoes") or {})
    cortes.sort(key=lambda c: ler_tempo(c["inicio"]))
    final = []
    for c in cortes:
        if final:
            a = final[-1]
            ini, fim = ler_tempo(c["inicio"]), ler_tempo(c["fim"])
            a_ini, a_fim = ler_tempo(a["inicio"]), ler_tempo(a["fim"])
            if ct.mesmo_trecho(ini, fim, a_ini, a_fim):
                if nota100_do(c) > nota100_do(a):
                    final[-1] = c
                continue
        final.append(c)
    return {"versao": VERSAO, "correcoes": correcoes, "cortes": final}


# ------------------------------------------------------------------ a escolha em passos
def _conferir_transcricao(pasta: Path):
    if not (Path(pasta) / "transcricao_para_claude.txt").exists():
        raise claude_local.ErroClaude("Esse vídeo ainda não foi transcrito (falta o transcricao_para_claude.txt).")


def gerar_cortes(pasta: Path, nome: str, cfg: dict, categorias: list, diretrizes: Path, cancelar,
                 progresso=None, avisar=None) -> dict:  # fmt: skip
    """Escolhe os cortes com o Claude, em passos (escolha.py), e devolve o cortes.json pronto (ainda nao salvo).
    progresso(parte, total, texto). Da claude_local.ErroClaude ou claude_local.Cancelado; parou no meio, a proxima vez
    continua de onde parou."""
    _conferir_transcricao(pasta)
    return escolha.escolher(escolha.Rodada(pasta, nome, cfg, categorias, diretrizes, cancelar, progresso, avisar))


def salvar_cortes(pasta: Path, dados: dict):
    """Grava o cortes.json. Se ja tinha um, ele vira cortes_anterior.json (nada se perde). Cortes que ja viraram Short,
    que voce editou, que estao na fila ou publicados ficam no numero deles."""
    _gravar(Path(pasta), dados, ficam_todos=False)


def _gravar(pasta: Path, dados: dict, ficam_todos: bool):
    arq = pasta / "cortes.json"
    if arq.exists():
        shutil.copy2(arq, pasta / "cortes_anterior.json")
    antigo = ct.ler_cortes(pasta) or {}
    motivos = {c["sugestao"]: c.get("por_que_nao") or "" for c in escolha.guardados(pasta).get("candidatos") or []
               if c.get("sugestao") and c.get("situacao") != "aprovado"}  # fmt: skip
    novo = encaixar(antigo, dados, ct.em_uso(pasta), motivos, ficam_todos)
    gravar_json(arq, novo)
    _tirar_videos_velhos(pasta, antigo.get("cortes"), novo["cortes"])
    escolha.terminou(pasta)


def _tirar_videos_velhos(pasta: Path, antes, depois: list):
    """Sugestao da serie que ja tinha video (projeto da 1.20.0): se a nota mudou o corte ou reprovou, o video velho vai para a
    Lixeira. Ficando, haveria dois videos com o mesmo numero."""
    from nucleo.limpeza import mandar_para_lixeira
    from nucleo.registro import registrar

    velhos = []
    for n, (era, ficou) in enumerate(zip(antes if isinstance(antes, list) else [], depois), 1):
        if ct.esperando(era) and not ct.esperando(ficou) and (
                ct.descartado(ficou) or (escolha.trecho_do(era), era.get("titulo")) != (escolha.trecho_do(ficou), ficou.get("titulo"))):  # fmt: skip
            velhos += (pasta / "prontos").glob(f"{n:02d} - *.mp4")
    if not velhos:
        return
    if not mandar_para_lixeira(velhos):
        registrar(f"não consegui mandar {len(velhos)} Short(s) antigo(s) para a Lixeira ({pasta.name})")
        return
    arq = pasta / "prontos" / "publicacao.json"
    pub, nomes = ler_json(arq, None), {f.name for f in velhos}
    if isinstance(pub, dict) and isinstance(pub.get("shorts"), list):
        gravar_json(arq, {**pub, "shorts": [s for s in pub["shorts"] if s.get("arquivo") not in nomes]})


def encaixar(antigo: dict, dados: dict, em_uso: dict, motivos: dict, ficam_todos: bool = False) -> dict:
    """O cortes.json novo: "dados" (cortes escolhidos agora) por cima de "antigo", sem trocar o numero de quem ja e Short.
    em_uso = {numero: porque} (cortes.em_uso). motivos = {"corte:3": por que a sugestao da serie nao passou}.
    ficam_todos = True: nenhum corte antigo sai (so as sugestoes foram avaliadas)."""
    lista = antigo.get("cortes") if isinstance(antigo.get("cortes"), list) else []
    esperam = {n for n, c in enumerate(lista, 1) if ct.esperando(c)}
    fixos = {n for n, c in enumerate(lista, 1) if n not in esperam and (
        ficam_todos or n in em_uso or escolha.do_dono_excluido(c)
        or ct.do_dono(c))}  # fmt: skip
    certos = dict.fromkeys(fixos) | dict.fromkeys(esperam)  # {numero: corte que fica nele}
    for n in certos:
        certos[n] = lista[n - 1]
    # o trecho de um corte que fica nao entra de novo (o que a nota ja reprovou nao ocupa lugar nenhum)
    valem = [c for c in (lista[n - 1] for n in fixos) if isinstance(c, dict) and not c.get("descartado_motivo")]
    ocupados = [t for t in map(escolha.trecho_do, valem) if t]
    soltos = []
    for c in dados.get("cortes") or []:
        sugestao, t = str(c.get("sugestao") or ""), escolha.trecho_do(c)
        c = {k: v for k, v in c.items() if k != "sugestao"}
        n = int(sugestao[6:]) if sugestao.startswith("corte:") else None
        if n is None and t:  # quem escolheu nao sabia da sugestao, mas e o mesmo lance: fica no numero dela
            n = next((k for k in sorted(esperam) if _mesmo(lista[k - 1], t)), None)
        if n in esperam:
            esperam.discard(n)
            certos[n] = {**{k: lista[n - 1][k] for k in ("origem", "video_relacionado") if lista[n - 1].get(k)}, **c}
        elif not t or not any(ct.mesmo_trecho(*t, *u) for u in ocupados):
            soltos.append(c)
    for n in esperam:  # sugestao avaliada e reprovada: sai, com o motivo; a que ninguem avaliou continua esperando
        if f"corte:{n}" in motivos:
            certos[n] = {**{k: v for k, v in lista[n - 1].items() if k != "situacao"}, "descartado": True,
                         "descartado_motivo": motivos[f"corte:{n}"] or "não passou na nota"}  # fmt: skip
    final, n = [], 0
    while soltos or any(k > n for k in certos):
        n += 1
        if n in certos:
            final.append(certos[n])
        elif n <= len(lista) or n not in em_uso:
            if soltos:
                final.append(soltos.pop(0))
            else:  # buraco antes de um Short que nao pode mudar de numero
                velho = lista[n - 1] if isinstance(lista[n - 1], dict) else {}
                final.append({**velho, "descartado": True,
                              "descartado_motivo": "saiu quando os cortes foram escolhidos de novo"})  # fmt: skip
        else:
            final.append(_vago())
    correcoes = {**((antigo.get("correcoes") or {}) if certos else {}), **(dados.get("correcoes") or {})}
    extra = {"escolhido": True} if dados.get("escolhido") or antigo.get("escolhido") or not ficam_todos else {}
    return {"versao": VERSAO, **extra, "correcoes": correcoes, "cortes": final}


def _vago() -> dict:
    """Segura um numero que nao pode ser reaproveitado: sobrou um Short pronto com ele, de uma escolha antiga (o mp4, a
    lista de publicacao e a fila guardam o numero)."""
    return {"inicio": 0, "fim": 0, "titulo": "", "descartado": True,
            "descartado_motivo": "número de um Short de uma escolha antiga"}  # fmt: skip


def _mesmo(corte: dict, trecho: tuple) -> bool:
    t = escolha.trecho_do(corte)
    return bool(t) and ct.mesmo_trecho(*t, *trecho)


# ------------------------------------------------------------------ para as telas
def avaliar_sugestoes(pasta: Path, nome: str, cfg: dict, categorias: list, diretrizes: Path, cancelar,
                      progresso=None, avisar=None) -> dict:  # fmt: skip
    """Da a nota so nos Shorts que a serie sugeriu e que ainda esperam (sem ler a live inteira) e ja salva: os aprovados
    ganham textos proprios, os reprovados ficam guardados com o motivo. {"avaliadas", "aprovadas", "cortes"}."""
    _conferir_transcricao(pasta)
    pasta = Path(pasta)
    rodada = escolha.Rodada(pasta, nome, cfg, categorias, diretrizes, cancelar, progresso, avisar,
                            escolha.CONVERSA_SUGESTOES)  # fmt: skip
    quantas = len(rodada.mat.sugestoes)
    if not quantas:
        return {"avaliadas": 0, "aprovadas": 0, "cortes": []}
    dados = escolha.escolher_sugestoes(rodada)
    if dados["cortes"] or rodada.cortes:
        _gravar(pasta, dados, ficam_todos=True)
    else:  # nada passou e o projeto nem tem cortes.json: criar um vazio diria que a live ja foi escolhida
        escolha.terminou(pasta)
    return {"avaliadas": quantas, "aprovadas": len(dados["cortes"]), "cortes": dados["cortes"]}


def lista(pasta: Path) -> list:
    """Os candidatos da ultima escolha, do melhor para o pior: {"id", "inicio", "fim", "virada", "titulo", "nota100",
    "pontos", "prova", "motivo", "vetos", "situacao", "por_que_nao", "juiz": {"mandaria": "sim" | "talvez" | "nao" | "" (nao
    chegou ao juiz), "por_que"}, "fontes", "tem_textos", "short" (o numero do Short que esta com este trecho agora, ou
    None)}. Projeto que nunca passou por esta escolha: []."""
    dados = escolha.guardados(pasta)
    if not dados:
        return []
    cortes = (ct.ler_cortes(pasta, gravar_migracao=False) or {}).get("cortes") or []
    valem = [(n, escolha.trecho_do(c)) for n, c in enumerate(cortes, 1)
             if isinstance(c, dict) and not ct.descartado(c) and not ct.esperando(c)]  # fmt: skip
    out = []
    # a ordem e a da escolha: a nota mais o que o juiz somou ou tirou ("final")
    ordem = sorted(dados["candidatos"], key=lambda c: (c.get("situacao") == "reprovado",
                                                       -float(c.get("final") or c.get("nota100") or 0)))  # fmt: skip
    for c in ordem:
        short = next((n for n, t in valem if t and ct.mesmo_trecho(c["inicio"], c["fim"], *t)), None)
        out.append({
            "id": c["id"], "inicio": c["inicio"], "fim": c["fim"], "virada": c.get("virada"),
            "titulo": (c.get("corte") or {}).get("titulo") or c.get("titulo") or "", "nota100": c.get("nota100"),
            "pontos": c.get("pontos_nota") or {}, "prova": c.get("prova") or "", "motivo": c.get("motivo") or "",
            "vetos": c.get("vetos") or [], "situacao": c.get("situacao") or "", "por_que_nao": c.get("por_que_nao") or "",
            "juiz": {k: (c.get("juiz") or {}).get(k) or "" for k in ("mandaria", "por_que")},
            "fontes": c.get("fontes") or [], "tem_textos": bool(c.get("corte")), "short": short,
        })  # fmt: skip
    return out


def conferir_troca(pasta: Path, n: int, id_: str, trecho: tuple | None = None) -> tuple:
    """(os candidatos guardados, o candidato pedido). RuntimeError, com a frase para o dono, quando a troca nao pode ser
    feita. Rapido (so le): a tela chama antes de comecar a tarefa. trecho = (inicio, fim) que estava na tela: numa escolha nova
    o mesmo codigo pode ser outro lance."""
    pasta = Path(pasta)
    dados = escolha.guardados(pasta)
    c = next((x for x in dados.get("candidatos") or [] if x["id"] == id_), None)
    if c is None:
        raise RuntimeError("Esse candidato não existe mais. Abra a lista de novo.")
    if trecho and not ct.mesmo_trecho(*trecho, c["inicio"], c["fim"]):
        raise RuntimeError("Os cortes foram escolhidos de novo e esta lista está velha. Abra a lista outra vez.")
    atual = ct.ler_cortes(pasta, gravar_migracao=False)
    if (pasta / "cortes.json").exists() and not (atual and isinstance(atual["cortes"], list)):
        raise RuntimeError("O cortes.json está com erro de formatação: conserte (ou peça os cortes de novo) antes.")
    if n:
        antigos = atual["cortes"] if atual else []
        if not 0 < n <= len(antigos) or ct.descartado(antigos[n - 1]):
            raise RuntimeError(f"O Short {n} não está mais na lista.")
        if ct.em_uso(pasta).get(n) in ("na fila", "publicado"):
            raise RuntimeError(f"O Short {n} está na fila de publicação ou já foi publicado: não dá para trocar.")
    repetido = next((x["short"] for x in lista(pasta) if x["id"] == id_), None)
    if repetido:
        raise RuntimeError(f"Esse trecho já é o Short {repetido}.")
    # so o que esta no canal impede: trazer de volta um trecho que voce mesmo tirou pode
    em_uso = {k: v for k, v in ct.em_uso(pasta).items() if v in escolha.NO_CANAL}
    no_canal = [x if k in em_uso else None for k, x in enumerate((atual or {}).get("cortes") or [], 1)]
    porque = escolha.ja_usado(c["inicio"], c["fim"], c.get("virada"), escolha.trechos_usados(no_canal, em_uso))
    if porque:
        raise RuntimeError(f"Esse trecho {porque}. Repetir a mesma piada no canal não vale a pena.")
    return dados, c


def trocar(pasta: Path, n: int, id_: str, nome: str, cfg: dict, categorias: list, diretrizes: Path, cancelar=None,
           avisar=None) -> int:  # fmt: skip
    """O Short n sai (o .mp4 vai para a Lixeira) e o candidato entra no FIM da lista, para ninguem mudar de numero.
    n = 0: ninguem sai, o candidato so entra. Candidato sem textos: pede ao Claude so os dele. Devolve o numero novo.
    Short na fila ou publicado nao sai. O corte que o dono pos assim leva "do_dono": o teto de Shorts nao tira ele."""
    pasta = Path(pasta)
    dados, c = conferir_troca(pasta, n, id_)
    correcoes = {}
    if not c.get("corte"):
        rodada = escolha.Rodada(pasta, nome, cfg, categorias, diretrizes, cancelar, None, avisar, arq=None)
        correcoes = rodada.escrever([c])
        escolha.guardar(pasta, dados)  # os textos ficam no candidato: trocar de novo nao paga outra vez
    from aprendizado import aplicar
    from nucleo.limpeza import excluir_short

    mp4 = next((f.name for f in (pasta / "prontos").glob(f"{n:02d} - *.mp4")), "") if n else ""
    if mp4:
        excluir_short(pasta, n, mp4)
    elif n:
        ct.descartar_corte(pasta, n)
    atual = ct.ler_cortes(pasta) or {"versao": VERSAO, "correcoes": {}, "cortes": []}
    em_uso = ct.em_uso(pasta)
    while len(atual["cortes"]) + 1 in em_uso:
        atual["cortes"].append(_vago())
    atual["cortes"].append({**aplicar.conferir_de_novo(c["corte"], cfg), "do_dono": True})
    atual["correcoes"] = {**atual["correcoes"], **correcoes}
    gravar_json(pasta / "cortes.json", atual)
    return len(atual["cortes"])
