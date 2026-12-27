# Separador de episodios, Fase 2: ONDE dividir a live em varios episodios.
# Com o Claude Code do PC (mesmo esquema da "Edicao do Claude", edicao_com_claude.py): manda a transcricao SO do que
# fica depois dos cortes (com os tempos da live original, marcas do tempo do video editado e avisos de onde saiu
# muita coisa), a duracao final prevista e os melhores momentos (analise\melhores.json). O Claude divide pelo
# CONTEXTO (missao terminou, mudou de objetivo, pausa e volta, trocou de jogo, chegou alguem) e escreve o titulo, a
# descricao, as tags e os capitulos de cada episodio. Live grande vai em partes (ao mesmo tempo) e, no fim, um pedido
# so com os textos de todos os episodios.
# Sem o Claude: sugestoes_pelos_sinais() so SUGERE divisas nos cortes e pausas maiores (voce aceita uma a uma);
# nada e dividido sozinho.
# Nao renderiza nada; a divisao vai para o campo "episodios" do edicao.json (salvar_divisao).
#
# Uso sozinho (sem a tela): python -m videos_longos.dividir_com_claude <pasta do projeto> [--sinais]
import shutil
import sys
import threading
from bisect import bisect_right
from pathlib import Path

from nucleo import claude_local
from nucleo import pedido as observacoes
from nucleo.comum import carregar_config, ler_json, ler_tempo, tempo_txt
from videos_longos import episodios as eps

MARCA_A_CADA = 15 * 60.0  # uma linha "=== 0:15:00 do video editado ===" a cada 15 min do episodio editado
CORTE_VISIVEL = 60.0  # corte maior que isso aparece na transcricao ("... saiu 12 min ...")
MOMENTOS_MAX = 300  # melhores momentos no pedido (os de nota mais alta)
SINAIS_CORTE_MIN = 60.0  # sem o Claude: corte de 1 min ou mais e candidato a divisa
SINAIS_PAUSA_MIN = 45.0  # sem o Claude: 45 s sem fala (dentro do que fica) e candidato
SINAIS_MAX = 12  # no maximo tantas sugestoes pelos sinais

FORMATO = """{
  "episodios": [
    {"inicio": "00:00:00", "continua": false, "motivo": "começo da live",
     "titulo": "...", "descricao": "...", "tags": ["..."],
     "capitulos": [{"tempo": "00:00:00", "titulo": "..."}, {"tempo": "00:21:40", "titulo": "..."}]},
    {"inicio": "01:42:10", "continua": false, "motivo": "acabou a missão do trem; volta da pausa com objetivo novo",
     "titulo": "...", "descricao": "...", "tags": ["..."],
     "capitulos": [{"tempo": "01:42:10", "titulo": "..."}]}
  ]
}"""


# ================================================================== o que vai no pedido
def plano_da_live(pasta: Path, cfg: dict | None = None) -> dict:
    """{dados, plano, palavras, duracao} com os cortes de AGORA (do editor, do Auto-Edit ou do Claude). Live ainda
    sem edicao = sem cortes. Usa o som do jogo ja medido (atividade.json), se tiver; nunca mede agora (seria lento)."""
    from videos_longos import pausas
    from videos_longos.pedido_edicao import (
        autoedit_ativo,
        carregar_palavras,
        fps_fracao,
        info_video,
        ler_edicao,
        marcar_pedido,
        montar_plano,
    )

    cfg = cfg or carregar_config()
    video, duracao = info_video(pasta)
    if not video.exists():
        raise claude_local.ErroClaude(f"Não achei o vídeo da live: {video}")
    if (Path(pasta) / "edicao.json").exists():
        dados, erros, _ = ler_edicao(pasta, duracao)
        if erros:
            raise claude_local.ErroClaude("O edicao.json tem problemas:\n- " + "\n- ".join(erros[:8]))
    else:
        dados = marcar_pedido(pasta, {"cortes": [], "capitulos": []})
    palavras = carregar_palavras(pasta)
    acao = None
    atividade = ler_json(Path(pasta) / "atividade.json", None)
    if isinstance(atividade, dict) and atividade.get("video") == str(video) and not autoedit_ativo(dados):
        try:
            acao = pausas.momentos_de_acao(atividade, pausas.ajuste(cfg, "episodio_acao_sensibilidade"))
        except Exception:
            acao = None
    plano = montar_plano(dados, duracao, fps_fracao(video), palavras, cfg, acao=acao)
    # corte de pausas sem o som do jogo medido: o Gerar mede e guarda as cenas de acao, entao la sai um pouco menos
    aproximado = acao is None and not autoedit_ativo(dados) and pausas.ligado(cfg, dados) and bool(palavras)
    return {"dados": dados, "plano": plano, "palavras": palavras, "duracao": duracao, "aproximado": aproximado}


def _fica(plano: dict):
    """Funcao t -> True se o instante t (live original) fica no video editado. Bissecao nos trechos."""
    fps = plano["fps"]
    trechos = plano["trechos"]
    inicios = [q for q, _ in trechos]

    def fica(t: float) -> bool:
        q = t * fps
        k = bisect_right(inicios, q) - 1
        return k >= 0 and q < trechos[k][0] + trechos[k][1]

    return fica


def transcricao_do_que_fica(segmentos: list, plano: dict) -> str:
    """A transcricao so com as falas que ficam no video editado ([inicio-fim] fala, tempos da live), com uma marca do
    tempo do video editado a cada 15 min e um aviso onde saiu muita coisa (pausa, espera, volta da live).
    As marcas comecam com "[" e nao tem hifen: o claude_local.dividir_transcricao trata linha sem "[" no comeco como
    cabecalho (repetido em todas as partes) e le o intervalo da parte pelo "-" das falas. Uma passada so."""
    fica, final = _fica(plano), eps.tempo_final(plano)
    sai = [c for c in eps.cortes_do_plano(plano) if c[1] - c[0] >= CORTE_VISIVEL]
    linhas, j, proxima_marca = [], 0, 0.0
    for s in sorted(segmentos, key=lambda s: float(s.get("inicio", 0))):
        a, b = float(s.get("inicio", 0)), float(s.get("fim", 0))
        texto = str(s.get("texto", "")).strip()
        if not texto or not fica((a + b) / 2):
            continue
        while j < len(sai) and sai[j][1] <= a:
            ca, cb = sai[j]
            linhas.append(f"[... saiu {tempo_txt(cb - ca)} da live aqui: de {tempo_txt(ca)} até {tempo_txt(cb)} ...]")
            j += 1
        u = final(a)
        if u >= proxima_marca:
            linhas.append(f"[=== {tempo_txt(u)} do vídeo editado ===]")
            proxima_marca = (u // MARCA_A_CADA + 1) * MARCA_A_CADA
        linhas.append(f"[{tempo_txt(a)}-{tempo_txt(b)}] {texto}")
    return "\n".join(linhas)


def momentos_que_ficam(pasta: Path, plano: dict) -> list:
    """Os melhores momentos (analise\\melhores.json) que ficam no video editado: [(inicio, fim, nota, titulo)] em
    ordem de tempo, no maximo MOMENTOS_MAX (os de nota mais alta)."""
    from autoedit.melhores_momentos import guardados

    fica = _fica(plano)
    momentos = [m for m in guardados(pasta) or [] if fica((float(m["inicio"]) + float(m["fim"])) / 2)]
    momentos = sorted(momentos, key=lambda m: -float(m.get("nota", 0)))[:MOMENTOS_MAX]
    return sorted(((float(m["inicio"]), float(m["fim"]), float(m.get("nota", 0)), str(m.get("titulo") or ""))
                   for m in momentos), key=lambda m: m[0])  # fmt: skip


def _texto_momentos(momentos: list, a: float = 0.0, b: float = float("inf")) -> str:
    dentro = [m for m in momentos if a <= m[0] < b]
    if not dentro:
        return "(sem a lista de melhores momentos)"
    return "\n".join(f"[{tempo_txt(i)}-{tempo_txt(f)}] nota {nota:g}: {titulo}" for i, f, nota, titulo in dentro)


def pedido(nome: str, duracao: float, dur_final: float, minimo: float, transcricao: str, momentos: str,
           parte: int = 1, total: int = 1, intervalo=("", "")) -> str:  # fmt: skip
    """Pedido completo para o 'claude -p' (uma parte da live, se ela veio dividida)."""
    from videos_longos.pedido_edicao import _padrao_do_canal

    sobre_parte = ""
    if total > 1:
        sobre_parte = (
            f"ATENÇÃO: a live é longa e veio em partes. Esta é a PARTE {parte} de {total} (de {intervalo[0]} a "
            f"{intervalo[1]}). Divida SÓ esta parte (tempos da live inteira). Se o começo desta parte continua o "
            'episódio da parte anterior, o PRIMEIRO item tem "continua": true e "inicio" = o começo desta parte. '
            "Título, descrição e tags podem ficar vazios: eles são pedidos no fim, com todos os episódios juntos.\n\n"
        )
    return (
        f'Você vai separar a live "{nome}" do canal FamosoZora (gameplay) em EPISÓDIOS para o YouTube.\n'
        f"Duração da live: {tempo_txt(duracao)}. Depois dos cortes que já foram feitos, sobram {tempo_txt(dur_final)}"
        " de vídeo editado (a transcrição abaixo já é só o que fica).\n\n"
        "COMO DIVIDIR\n"
        "- Quem manda é o CONTEXTO, não o relógio: divida onde uma situação termina e outra começa (missão "
        "terminou, mudou de objetivo, pausa e volta, trocou de jogo, chegou alguém na call). Uma segunda "
        'apresentação no meio da live ("fala galera, voltamos...") é um ótimo lugar.\n'
        "- Cada episódio começa direto no ponto da divisa (o Studio NÃO põe vinheta nem texto): o começo precisa "
        "fazer sentido sozinho para quem não viu o anterior, e o fim precisa ter um desfecho.\n"
        "- Não existe duração certa."
        + (f" Só evite episódio com menos de {int(minimo // 60)} min de vídeo editado (use as marcas "
           '"[=== ... do vídeo editado ===]" para medir).' if minimo > 0 else "")
        + " Se a live inteira é uma história só, devolva UM episódio.\n"
        "- A divisa pode cair dentro de um trecho que já saiu (as linhas \"[... saiu ...]\"): a emenda fica "
        "invisível. Senão, numa pausa entre falas. Nunca no meio de uma fala.\n"
        '- "inicio" de cada episódio = tempo da LIVE ORIGINAL (HH:MM:SS), em ordem; o primeiro é 00:00:00. '
        'O fim de um é o "inicio" do próximo. Explique cada divisa no "motivo".\n\n'
        "PARA CADA EPISÓDIO\n"
        "- titulo: honesto e chamativo, com o objetivo ou o momento marcante DAQUELE episódio. Palavrão forte não entra no título.\n"
        "- descricao (sem os capítulos, o Studio coloca) e poucas tags.\n"
        "- capitulos: tempos da live original, o primeiro no começo do episódio, no mínimo 3 se o episódio for "
        "longo, cada um com 10 s ou mais de vídeo editado.\n"
        "- Use os MELHORES MOMENTOS abaixo (nota 1-10) para saber o que é forte em cada episódio: um episódio "
        "sem nenhum momento bom é sinal de divisa ruim.\n"
        + _padrao_do_canal()
        + "\n"
        + sobre_parte
        + "=== FORMATO DA RESPOSTA ===\n"
        "Responda SÓ com um JSON válido neste formato (sem texto antes ou depois):\n" + FORMATO
        + "\n\n=== MELHORES MOMENTOS (tempos da live) ===\n" + momentos
        + "\n\n=== TRANSCRIÇÃO DO QUE FICA ([início-fim] fala, tempos da live) ===\n" + transcricao
    )  # fmt: skip


def pedido_textos(nome: str, resumo: str) -> str:
    """Live em partes: no fim, um pedido so com os textos de todos os episodios (o Claude ve todos juntos)."""
    return (
        f'A live "{nome}" do canal FamosoZora (gameplay) foi separada nestes episódios:\n{resumo}\n\n'
        "Escreva o título, a descrição e as tags de CADA episódio, na mesma ordem. Título honesto e chamativo, com o "
        "objetivo ou o momento marcante daquele episódio; palavrão forte não entra no título. Descrição sem os capítulos (o Studio "
        "coloca).\n"
        'Responda SÓ com um JSON: {"episodios": [{"titulo": "...", "descricao": "...", "tags": ["..."]}]} '
        "com um item por episódio."
    )


# ================================================================== respostas
def validador(duracao: float, com_textos: bool):
    def validar(dados) -> list:
        if not isinstance(dados, dict) or not isinstance(dados.get("episodios"), list) or not dados["episodios"]:
            return ['a resposta precisa ser {"episodios": [...]} com pelo menos um episódio']
        erros = []
        for k, ep in enumerate(dados["episodios"], 1):
            if not isinstance(ep, dict):
                erros.append(f"episódio {k}: formato inválido")
                continue
            try:
                t = ler_tempo(ep["inicio"])
            except (KeyError, TypeError, ValueError):
                erros.append(f'episódio {k}: "inicio" inválido (use HH:MM:SS)')
                continue
            if t < 0 or (duracao and t >= duracao):
                erros.append(f"episódio {k}: começa em {ep['inicio']}, fora da live ({tempo_txt(duracao)})")
            if com_textos and not str(ep.get("titulo") or "").strip():
                erros.append(f"episódio {k}: falta o título")
        return erros

    return validar


def validador_textos(quantos: int):
    def validar(dados) -> list:
        lista = dados.get("episodios") if isinstance(dados, dict) else None
        if not isinstance(lista, list) or len(lista) != quantos:
            return [f'a resposta precisa ser {{"episodios": [...]}} com {quantos} itens, um por episódio']
        return [f"episódio {k}: falta o título" for k, ep in enumerate(lista, 1)
                if not isinstance(ep, dict) or not str(ep.get("titulo") or "").strip()]  # fmt: skip

    return validar


def juntar_partes(respostas: list) -> list:
    """Junta os episodios de todas as partes, em ordem. O primeiro item de uma parte com "continua": true nao e uma
    divisa: os capitulos dele vao para o ultimo episodio da parte anterior."""
    out = []
    for k, r in enumerate(respostas):
        lista = sorted((ep for ep in (r or {}).get("episodios") or [] if isinstance(ep, dict)),
                       key=lambda ep: ler_tempo(ep["inicio"]))  # fmt: skip
        for j, ep in enumerate(lista):
            ep = {**ep, "inicio": ler_tempo(ep["inicio"])}
            if out and k > 0 and j == 0 and ep.get("continua"):
                anterior = out[-1]
                anterior["capitulos"] = list(anterior.get("capitulos") or []) + list(ep.get("capitulos") or [])
                for campo in ("titulo", "descricao", "tags", "motivo"):
                    if not anterior.get(campo) and ep.get(campo):
                        anterior[campo] = ep[campo]
                continue
            out.append(ep)
    if out:
        out[0]["inicio"] = 0.0
    return out


def finalizar(brutos: list, plano: dict, palavras, duracao: float, origem: str = "claude") -> list:
    """Divisas do Claude -> lista pronta: cada divisa gruda num corte que ja sai ou numa pausa entre palavras, os
    capitulos viram segundos, e tudo passa pelo normalizar() (sem buraco, sem sobreposicao). Nada vem aprovado."""
    sai = eps.cortes_do_plano(plano)
    itens = []
    for k, ep in enumerate(brutos):
        inicio = 0.0 if k == 0 else eps.grudar(float(ep["inicio"]), sai, palavras)
        if itens and inicio - itens[-1]["inicio"] < eps.EPISODIO_MIN:  # grudou no mesmo corte da divisa anterior:
            inicio = float(ep["inicio"])  # fica onde o Claude pos (senao este episodio sumiria)
        caps = []
        for c in ep.get("capitulos") or []:
            try:
                caps.append({**c, "tempo": ler_tempo(c.get("tempo", c.get("inicio")))})
            except (TypeError, ValueError):
                continue
        if caps:  # o primeiro capitulo e o comeco do episodio (a divisa pode ter andado um pouco)
            caps.sort(key=lambda c: c["tempo"])
            caps[0]["tempo"] = max(caps[0]["tempo"], inicio)
            if caps[0]["tempo"] - inicio < 10:
                caps[0]["tempo"] = inicio
        itens.append({**ep, "inicio": inicio, "capitulos": caps, "origem": origem, "aprovado": False})
    return eps.normalizar(itens, duracao)


def resumo_dos_episodios(lista: list, duracoes: list, momentos: list) -> str:
    """Uma linha por episodio (com os capitulos e os melhores momentos dele) para o pedido final dos textos."""
    blocos = []
    for k, (ep, dur) in enumerate(zip(lista, duracoes), 1):
        caps = "; ".join(c["titulo"] for c in ep.get("capitulos") or []) or "-"
        fortes = sorted((m for m in momentos if ep["inicio"] <= m[0] < ep["fim"]), key=lambda m: -m[2])[:8]
        blocos.append(f"EPISÓDIO {k} (live {tempo_txt(ep['inicio'])}-{tempo_txt(ep['fim'])}, {tempo_txt(dur)} "
                      f"editado). Motivo da divisa: {ep.get('motivo') or '-'}. Capítulos: {caps}. "
                      "Melhores momentos: " + ("; ".join(f"{m[3]} (nota {m[2]:g})" for m in fortes) or "-"))  # fmt: skip
    return "\n".join(blocos)


# ================================================================== com o Claude
def sugerir_com_claude(pasta: Path, nome: str, cfg: dict, cancelar, progresso=None, avisar=None):
    """Pede a divisao ao Claude. Devolve (lista de episodios pronta para salvar, avisos). Da ErroClaude ou
    Cancelado. Mesmo jeito de chamar que o edicao_com_claude.editar_longo (a janela do Claude usa os dois)."""
    pasta = Path(pasta)
    transcricao = ler_json(pasta / "transcricao.json", {}) or {}
    segmentos = transcricao.get("segmentos") or []
    if not segmentos:
        raise claude_local.ErroClaude("Essa live ainda não foi transcrita (falta a transcricao.json).")
    if progresso:
        progresso(0, 1, "Lendo os cortes da live...")
    base = plano_da_live(pasta, cfg)
    plano, duracao = base["plano"], base["duracao"]
    minimo = eps.duracao_minima(cfg)
    momentos = momentos_que_ficam(pasta, plano)
    texto = transcricao_do_que_fica(segmentos, plano)
    limite = int(cfg.get("claude_limite_caracteres") or claude_local.LIMITE_PARTE)
    modelo = str(cfg.get("modelo_claude") or "")
    partes = claude_local.dividir_transcricao(texto, limite)
    total = len(partes) + (1 if len(partes) > 1 else 0)
    pedidos = []
    observacao = observacoes.para_o_claude(pasta)
    for k, parte in enumerate(partes, 1):
        intervalo = claude_local.intervalo_da_parte(parte)
        try:
            a, b = ler_tempo(intervalo[0]), ler_tempo(intervalo[1])
        except ValueError:
            a, b = 0.0, float("inf")
        pedidos.append(pedido(nome, duracao, plano["dur_final"], minimo, parte, _texto_momentos(momentos, a, b + 1),
                              k, len(partes), intervalo) + observacao)  # fmt: skip
    juntas = claude_local.simultaneos(cfg)
    if progresso:
        progresso(0, total, "Pedindo a divisão em episódios ao Claude"
                  + (f" ({len(partes)} partes, {min(juntas, len(partes))} ao mesmo tempo)..." if len(partes) > 1
                     else "..."))  # fmt: skip

    def parte_pronta(feitas):
        if progresso and len(partes) > 1:
            progresso(feitas, total, f"Pedindo a divisão ao Claude ({feitas} de {len(partes)} partes prontas)...")

    respostas = claude_local.pedir_partes(pedidos, validador(duracao, len(partes) == 1), cancelar, avisar, modelo,
                                          parte_pronta, juntas)  # fmt: skip
    lista = finalizar(juntar_partes(respostas), plano, base["palavras"], duracao)
    duracoes = eps.duracoes_finais(plano, lista)
    if len(partes) > 1 and lista:
        if progresso:
            progresso(len(partes), total, "Pedindo o título, a descrição e as tags de cada episódio...")
        textos = claude_local.pedir_json(pedido_textos(nome, resumo_dos_episodios(lista, duracoes, momentos)),
                                         validador_textos(len(lista)), cancelar, avisar, modelo)  # fmt: skip
        for ep, t in zip(lista, textos["episodios"]):
            for campo in ("titulo", "descricao", "tags"):
                if t.get(campo):
                    ep[campo] = t[campo]
        lista = eps.normalizar(lista, duracao)
    if progresso:
        progresso(total, total, "Pronto.")
    avisos = eps.avisos(lista, duracoes, cfg)
    if base.get("aproximado"):
        avisos.append("As durações são aproximadas: o som do jogo ainda não foi medido (ele é medido no Gerar e "
                      "guarda as cenas de ação), então os episódios podem sair um pouco mais longos.")  # fmt: skip
    if not momentos:
        avisos.append("A live ainda não tem os melhores momentos (Analisar a live): o Claude dividiu só pela fala.")
    return lista, avisos


# ================================================================== sem o Claude (sinais)
def sugestoes_pelos_sinais(pasta: Path, cfg: dict | None = None, base: dict | None = None) -> list:
    """Sem o Claude: lugares onde VALE a pena dividir, para voce aceitar um a um (nada e dividido sozinho).
    Candidatos: cortes grandes (pausa, espera, volta da live) e silencios longos no que fica; os mais fortes
    primeiro, sem deixar episodio mais curto que o minimo. Devolve [{"tempo", "motivo", "forca", "antes"}] em ordem
    de tempo ("antes" = duracao editada do comeco da live ate ali). Trocas de cena (analise\\imagem.json) perto
    da divisa servem de ponto exato."""
    cfg = cfg or carregar_config()
    base = base or plano_da_live(Path(pasta), cfg)
    plano, palavras = base["plano"], base["palavras"]
    final, fica = eps.tempo_final(plano), _fica(plano)
    candidatos = []
    for a, b in eps.cortes_do_plano(plano):
        if b - a >= SINAIS_CORTE_MIN and a > 0 and b < base["duracao"]:
            candidatos.append(((a + b) / 2, f"saiu {tempo_txt(b - a)} aqui (pausa ou espera)", b - a))
    fim_ant = None
    for i, f in palavras:
        if fim_ant is not None and i - fim_ant >= SINAIS_PAUSA_MIN and fica((i + fim_ant) / 2):
            candidatos.append(((i + fim_ant) / 2, f"{tempo_txt(i - fim_ant)} sem fala", (i - fim_ant) * 0.5))
        fim_ant = f if fim_ant is None else max(fim_ant, f)
    trocas = sorted(float(t) for t in (ler_json(Path(pasta) / "analise" / "imagem.json", {}) or {}).get("trocas") or [])
    minimo = eps.duracao_minima(cfg)
    total = plano["dur_final"]
    aceitos = []
    for t, motivo, forca in sorted(candidatos, key=lambda c: -c[2]):
        u = final(t)
        if u < minimo or total - u < minimo or any(abs(u - final(x["tempo"])) < minimo for x in aceitos):
            continue
        if trocas and fica(t):  # silencio no meio do que fica: a troca de cena mais perto (ate 10 s) e o ponto
            k = bisect_right(trocas, t)
            perto = [x for x in trocas[max(0, k - 1) : k + 1] if abs(x - t) <= 10]
            if perto:
                t = min(perto, key=lambda x: abs(x - t))
        aceitos.append({"tempo": round(t, 3), "motivo": motivo, "forca": round(forca, 1), "antes": round(u, 1)})
        if len(aceitos) >= SINAIS_MAX:
            break
    return sorted(aceitos, key=lambda x: x["tempo"])


# ================================================================== gravar
def salvar_divisao(pasta: Path, lista: list):
    """Grava a divisao no campo "episodios" do edicao.json, sem mexer no resto (cortes, trechos, textos da live).
    Se ja tinha um edicao.json, a copia vai para edicao.antes_de_dividir.json (o edicao_anterior.json e a copia da
    Edicao do Claude: nao e sobrescrito). Live sem edicao ganha um edicao.json so com a divisao."""
    from videos_longos.pedido_edicao import VERSAO_EDICAO, gravar_edicao, para_interno

    pasta = Path(pasta)
    arq = pasta / "edicao.json"
    if arq.exists():
        shutil.copy2(arq, pasta / "edicao.antes_de_dividir.json")
        dados = para_interno(ler_json(arq, {}) or {})
    else:
        dados = {"versao": VERSAO_EDICAO, "cortes": [], "capitulos": []}
    dados["episodios"] = lista  # com um so, guarda do mesmo jeito: o titulo que o Claude escreveu vale
    gravar_edicao(arq, dados)


# ================================================================== sozinho (sem a tela)
def main():
    from nucleo.comum import pausar_e_sair

    args = sys.argv[1:]
    if not args:
        print("Uso: dividir_com_claude <pasta do projeto> [--sinais]")
        pausar_e_sair(1)
    pasta = Path(args[0])
    cfg = carregar_config()
    if "--sinais" in args or not claude_local.disponivel():
        if "--sinais" not in args:
            print("Sem o Claude Code neste PC: só as sugestões pelos sinais (nada é dividido).")
        sugestoes = sugestoes_pelos_sinais(pasta, cfg)
        if not sugestoes:
            print("Nenhum lugar bom para dividir pelos sinais (corte ou pausa grande).")
        for s in sugestoes:
            print(f"- {tempo_txt(s['tempo'])} da live ({tempo_txt(s['antes'])} do editado): {s['motivo']}")
        return

    def progresso(feitas, total, texto):
        print(f"[{feitas}/{total}] {texto}")

    lista, avisos = sugerir_com_claude(pasta, pasta.name, cfg, threading.Event(), progresso, print)
    salvar_divisao(pasta, lista)
    duracoes = eps.duracoes_finais(plano_da_live(pasta, cfg)["plano"], lista)
    print(f"\nO Claude sugeriu {len(lista)} episódio(s) (gravado no edicao.json, nenhum aprovado ainda):")
    for k, (ep, dur) in enumerate(zip(lista, duracoes), 1):
        print(f"{k}. {tempo_txt(ep['inicio'])}-{tempo_txt(ep['fim'])} ({tempo_txt(dur)} editado): {ep['titulo']}")
        if ep.get("motivo"):
            print(f"   motivo: {ep['motivo']}")
    for a in avisos:
        print(f"[AVISO] {a}")


if __name__ == "__main__":
    from nucleo.comum import rodar

    rodar(main)
