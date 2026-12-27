# APRENDER COM O DONO NOS EPISODIOS DE SERIE (docs/PLANO SERIES.md, Fase 6). Nada de botao novo: o Studio compara o que ele decidiu
# (analise\decisoes_serie.json, uma foto dos cortes automaticos) com o que o dono deixou na hora de postar, e junta os "Errado" de Prontos.
#   - Devolveu 2 cortes do mesmo motivo na mesma serie: corta menos aquilo NELA (primeiro so os mais compridos, depois so sugere).
#   - Cortou a mao 5 vezes a mesma coisa, em 3 episodios: corta um pouco mais, dentro da faixa.
#   - Mudou 2 vezes o cartao do farm do mesmo jeito: a serie passa a escrever assim.
#   - Tres series da mesma categoria com a mesma licao: vira o comeco das outras series dela, neste PC.
# So muda numeros. O que nunca sai (decidir_serie.protegidos), as travas e o modo "so marcar" continuam mandando. Postar sem mexer nao
# ensina nada: ele pode so nao ter visto.
import re
from datetime import datetime
from pathlib import Path

from aprendizado import estudo
from nucleo.comum import PASTA_SHORTS, carregar_config, gravar_json, ler_json
from nucleo.registro import registrar

FOTO = "decisoes_serie.json"
MENOS, MAIS, MAIS_EPISODIOS, SERIES = 2, 5, 3, 3
MOLDES = 2
SO_SUGERE = 2  # nivel: -1 corta um pouco mais, 1 so os mais compridos, 2 nunca sozinho
DOS_ACONTECIMENTOS = {"espera": "espera_amigo", "farm": "farm"}  # o que o dono corta a mao e o Studio sabe cortar
DAS_REGRAS = {"silencio": "silencio_min", "sem_acao": "sem_acao_min", "sem_jogo": "sem_jogo_min"}
DA_SERIE = {
    "espera_inicio": 15.0,
    "saida": 15.0,
    "espera_amigo": 30.0,
    "farm": 180.0,
}  # o tamanho de onde o dobro parte
NOMES = {"espera_inicio": "a espera do começo", "saida": "as saídas", "espera_amigo": "a espera por amigo", "farm": "o farm",
         "silencio": "os silêncios", "sem_acao": "a tela parada", "sem_jogo": "o menu e a tela de carregamento"}  # fmt: skip


def ligado(cfg: dict | None = None) -> bool:
    return bool((cfg if cfg is not None else carregar_config()).get("aprender_series", True))


def _arq_sinais() -> Path:
    return estudo.pasta_dados() / "series_sinais.json"


def _arq_ajustes() -> Path:
    return estudo.pasta_dados() / "series.json"


def _agora() -> str:
    return datetime.now().isoformat(timespec="microseconds")


def _simples(serie) -> str:
    return " ".join(str(serie or "").split()).casefold()


def _dicio(arq: Path) -> dict:
    d = ler_json(arq, {})
    return _so_os_bons(d) if isinstance(d, dict) else {}


def _so_os_bons(d: dict) -> dict:
    """Os ajustes que dao para usar (o arquivo pode ter sido mexido a mao)."""

    def bom(a):
        numeros = all(a.get(k) is None or isinstance(a[k], (int, float)) for k in ("nivel", "minimo"))
        return numeros and a.get("motivo") in (*NOMES, "cartao") and isinstance(a.get("molde") or "", str)

    return {str(k): v for k, v in d.items() if isinstance(v, dict) and bom(v)}


def _vale(a: dict) -> bool:
    """Este ajuste muda alguma coisa? O nivel 0 tambem, quando passa por cima do que a serie tinha (ou do que vinha da categoria)."""
    return bool(a.get("molde") or a.get("nivel") or (a.get("nivel") == 0 and "era" in a))


# ------------------------------------------------------------------ a foto do que o Studio decidiu
def fotografar(pasta, trechos: list, sugestoes: list = ()):
    """Guarda os cortes como o automatico deixou. So em episodio de serie com pedido; nunca atrapalha quem chamou.
    sugestoes = o que a analise de novo queria cortar: o que o dono ja tinha devolvido continua contando como devolvido.
    """
    from videos_longos import categorias

    try:
        d = categorias.pedido_do_episodio(pasta)
        if not d or not (Path(pasta) / "analise").is_dir():
            return
        recusou = {}
        for t in trechos:
            if t.get("revisado") and t.get("acao") == "manter":
                recusou.setdefault(t.get("motivo"), []).append((t["inicio"], t["fim"]))
        recusou = {m: _unir(onde) for m, onde in recusou.items()}
        voltaram = [s for s in sugestoes if s["motivo"] in recusou
                    and _cobre(s["inicio"], s["fim"], _perto(recusou[s["motivo"]], s["inicio"], s["fim"])) >= 0.5]  # fmt: skip
        cortes = [{k: t.get(k) for k in ("inicio", "fim", "motivo", "acao", "nota", "sinais", "teria", "cartao")}
                  for t in [*(t for t in trechos if not t.get("revisado")), *voltaram] if t.get("origem") != "manual" and (t.get("acao") == "cortar" or t.get("teria"))]  # fmt: skip
        gravar_json(
            Path(pasta) / "analise" / FOTO,
            {
                "serie": d["serie"],
                "categoria": d["categoria"],
                "em": _agora(),
                "versao": _versao(pasta),
                "cortes": cortes,
            },
        )
    except Exception as e:  # noqa: BLE001
        registrar("aprendizado: não consegui guardar o que o Studio decidiu", e)


def _versao(pasta) -> str:
    return str((ler_json(Path(pasta) / "edicao.json", {}) or {}).get("versao_edicao") or "padrao")


# ------------------------------------------------------------------ o que o dono mudou
def _cobre(a: float, b: float, pedacos: list) -> float:
    return sum(max(0.0, min(b, y) - max(a, x)) for x, y in pedacos) / (b - a) if b > a else 0.0


def mudancas(pasta) -> list:
    """[{"tipo": "devolveu" | "cortou" | "cartao", "motivo", "inicio", "dura", "molde"}] deste episodio. [] = nada, ou sem a foto."""
    from autoedit import olhar_live, papeis
    from autoedit.decidir_serie import _pausado
    from autoedit.trechos import normalizar

    pasta = Path(pasta)
    foto = ler_json(pasta / "analise" / FOTO, None)
    if not isinstance(foto, dict):
        return []
    dados = ler_json(pasta / "edicao.json", {}) or {}
    trechos = normalizar(dados.get("trechos"))
    if foto.get("versao", "padrao") != _versao(
        pasta
    ):  # trocou para Enxuto, Momentos...: os cortes sumiram pela versao, e nao por ele
        return _moldes(dados, trechos)
    saem = _unir((t["inicio"], t["fim"]) for t in trechos if t["acao"] == "cortar")
    eram = [c for c in foto.get("cortes") or [] if c.get("acao") == "cortar"]
    out = []
    for c in eram:
        a, b = float(c["inicio"]), float(c["fim"])
        if c["motivo"] in NOMES and _cobre(a, b, _perto(saem, a, b)) < 0.5:
            out.append({"tipo": "devolveu", "motivo": c["motivo"], "inicio": a, "dura": round(b - a, 1)})
    # o que o Studio so marcou ("eu teria cortado") ele ja sabia: cortar isso a mao nao ensina a cortar mais
    ja_saia = _unir((float(c["inicio"]), float(c["fim"])) for c in foto.get("cortes") or [])
    vistos = {}
    for x in olhar_live.acontecimentos(pasta):
        if x["tipo"] in DOS_ACONTECIMENTOS and not _pausado(x):  # (jogo pausado e saida, nao espera por amigo)
            vistos.setdefault(DOS_ACONTECIMENTOS[x["tipo"]], []).append((x["inicio"], x["fim"]))
    a_mao = [(t["inicio"], t["fim"]) for t in trechos if t["acao"] == "cortar" and t["origem"] == "manual"]
    # os que ele tirou em "Revisar o episodio" ficam nos "cortes", com as duas pontas marcadas (revisao_episodio.tirar)
    a_mao += [(c["inicio"], c["fim"]) for c in papeis._em_segundos(dados.get("cortes"))
              if c.get("ativo", True) is not False and set(c.get("justo") or ()) >= {"inicio", "fim"}]  # fmt: skip
    for a, b in a_mao:
        if _cobre(a, b, _perto(ja_saia, a, b)) > 0.5:
            continue
        motivo = next((m for m, onde in vistos.items() if _cobre(a, b, _perto(onde, a, b)) >= 0.6), "")
        if motivo:
            out.append({"tipo": "cortou", "motivo": motivo, "inicio": a, "dura": round(b - a, 1)})
    return out + _moldes(dados, trechos)


def _unir(pedacos) -> list:
    from autoedit.decidir_serie import _juntar

    return _juntar(pedacos)


def _perto(lista: list, a: float, b: float) -> list:
    from autoedit.decidir_serie import _dentro

    return _dentro(lista, a, b)


def _moldes(dados: dict, trechos: list) -> list:
    """O dono reescreveu o cartao de um farm: o jeito dele, com {tempo} e {o_que} no lugar do que muda de um para outro."""
    from videos_longos.costura import escolhas_do_dono, mesmo_corte, tempo_falado

    out = []
    for c in escolhas_do_dono(dados).get("cartoes") or []:
        texto = " ".join(str((c or {}).get("texto") or "").split()) if isinstance(c, dict) else ""
        for t in trechos if texto and c.get("ativo", True) is not False else []:
            if (
                t["motivo"] != "farm"
                or t["acao"] != "cortar"
                or not t.get("cartao")
                or not mesmo_corte(c, t["inicio"], t["fim"])
            ):
                continue
            molde = re.sub(re.escape(t["cartao"]), "{o_que}", texto, count=1, flags=re.IGNORECASE)
            molde = re.sub(
                re.escape(tempo_falado(t["fim"] - t["inicio"])), "{tempo}", molde, count=1, flags=re.IGNORECASE
            )
            # sobrou um tempo escrito a mao (com numero ou por extenso): nao serve para o proximo
            if (
                "{o_que}" in molde
                and molde != "{tempo} {o_que} depois..."
                and not re.search(r"\d|\b(hora|minuto|segundo)s?\b", molde, re.IGNORECASE)
                and len(molde) <= 60
            ):
                out.append({"tipo": "cartao", "motivo": "cartao", "inicio": t["inicio"], "dura": 0.0, "molde": molde})
    return out


# ------------------------------------------------------------------ guardar
def _chave(projeto: str, x: dict) -> str:
    """O mesmo corte do mesmo projeto e uma licao so, postado duas vezes ou respondido "Errado" e depois devolvido."""
    return f"{projeto}|{x['tipo']}|{x['motivo']}|{round(float(x['inicio']) / 10)}"


def ao_postar(itens: list):
    """O dono confirmou a publicacao: guarda o que ele mudou em cada episodio. Nunca atrapalha a publicacao."""
    if not ligado():
        return
    for projeto in dict.fromkeys(str(i.get("projeto") or "") for i in itens if i.get("tipo") == "longo"):
        try:
            pasta = PASTA_SHORTS / projeto
            foto = ler_json(pasta / "analise" / FOTO, None) if projeto else None
            if isinstance(foto, dict) and foto.get("serie"):
                _guardar(projeto, foto["serie"], foto.get("categoria"), mudancas(pasta))
        except Exception as e:  # noqa: BLE001
            registrar("aprendizado: não consegui guardar o que mudou no episódio", e)


def respondeu(projeto: str, trecho: dict, certo: bool):
    """O "Errado" do modo que so marca vale igual a devolver. "Certo" nao ensina a cortar mais: so tira um "Errado" de antes."""
    if not ligado():
        return
    try:
        from videos_longos import categorias

        d = categorias.pedido_do_episodio(PASTA_SHORTS / projeto)
        if d and d["serie"]:
            x = {
                "tipo": "devolveu",
                "motivo": trecho["motivo"],
                "inicio": trecho["inicio"],
                "dura": round(trecho["fim"] - trecho["inicio"], 1),
            }
            _guardar(projeto, d["serie"], d["categoria"], [] if certo else [x], tirar=x if certo else None)
    except Exception as e:  # noqa: BLE001 - a resposta ja esta guardada
        registrar("aprendizado: não consegui aprender com a resposta", e)


def _ja_contado(sinais: dict, projeto: str, x: dict) -> str:
    """A chave do mesmo corte, se ele ja foi contado (analisar de novo pode andar o comeco uns decimos)."""
    comeco = f"{projeto}|{x['tipo']}|{x['motivo']}|"
    return next((k for k, s in sinais.items() if k.startswith(comeco) and isinstance(s, dict)
                 and abs(float(s.get("inicio") or 0) - float(x["inicio"])) < 10), "")  # fmt: skip


def _guardar(projeto: str, serie: str, categoria, lista: list, tirar: dict | None = None):
    if not lista and not tirar:
        return
    with estudo.gravando():
        estudo.pasta_dados().mkdir(parents=True, exist_ok=True)
        sinais = estudo.ler_para_gravar(_arq_sinais())
        if tirar and (
            k := _ja_contado(sinais, projeto, tirar)
        ):  # fica anotado: responder "Errado" outra vez nao conta de novo
            sinais[k] = {**sinais[k], "vale": False}
        for x in lista:  # ja contado antes: fica a data da primeira vez
            if k := _ja_contado(sinais, projeto, x):
                sinais[k] = {**sinais[k], "vale": True}
            else:
                sinais[_chave(projeto, x)] = {
                    **x,
                    "projeto": projeto,
                    "serie": serie,
                    "categoria": categoria,
                    "em": _agora(),
                }
        gravar_json(_arq_sinais(), dict(list(sinais.items())[-3000:]))
        ajustes = _so_os_bons(estudo.ler_para_gravar(_arq_ajustes()))
        if _juntar_licoes(ajustes, [s for s in sinais.values() if isinstance(s, dict) and s.get("vale", True)]):
            gravar_json(_arq_ajustes(), ajustes)


# ------------------------------------------------------------------ virar numero
def _juntar_licoes(ajustes: dict, sinais: list) -> bool:
    grupos, mudou = {}, False
    for s in sinais:
        grupos.setdefault((_simples(s["serie"]), s["motivo"]), []).append(s)
    for (serie, motivo), lista in grupos.items():
        k = f"{serie}|{motivo}"
        antes = ajustes.get(k) or {}
        novos = [s for s in lista if s["em"] > str(antes.get("em") or "")]
        base = {"serie": novos[0]["serie"], "categoria": novos[-1]["categoria"], "motivo": motivo} if novos else {}
        if motivo == "cartao":
            moldes = [s["molde"] for s in novos]
            molde = next((m for m in moldes if moldes.count(m) >= MOLDES), "")
            if molde and molde != antes.get("molde"):
                ajustes[k] = {
                    **base,
                    "molde": molde,
                    "vezes": moldes.count(molde),
                    "em": _agora(),
                    "era": _de_antes(antes),
                }
                mudou = True
            continue
        # sem licao propria, a serie parte do que ela estava usando: o da categoria
        herda = (
            {}
            if antes.get("nivel") is not None or not novos
            else ajustes.get(f"categoria:{base['categoria']}|{motivo}") or {}
        )
        nivel = int(antes.get("nivel") or herda.get("nivel") or 0)
        voltou = [s for s in novos if s["tipo"] == "devolveu"]
        cortou = [s for s in novos if s["tipo"] == "cortou"]
        if len(voltou) >= MENOS and nivel < SO_SUGERE:
            novo, vezes = nivel + 1, len(voltou)
            minimo = max(2 * DA_SERIE.get(motivo, 0.0), *(s["dura"] for s in voltou))
        elif (
            not voltou and len(cortou) >= MAIS and len({s["projeto"] for s in cortou}) >= MAIS_EPISODIOS and nivel > -1
        ):
            novo, vezes = nivel - 1, len(cortou)  # do "nunca" volta para "so os compridos", com o tamanho que valia la
            minimo = max(2 * DA_SERIE.get(motivo, 0.0), float((antes.get("era") or {}).get("minimo") or 0))
        else:
            continue
        ajustes[k] = {
            **base,
            "nivel": novo,
            "minimo": minimo if novo == 1 else None,
            "vezes": vezes,
            "como": "devolveu" if novo > nivel else "cortou",
            "em": _agora(),
            "era": _de_antes(antes),
        }
        mudou = True
    return _da_categoria(ajustes) or mudou


def _numeros(a: dict) -> dict:
    return {k: a[k] for k in ("nivel", "minimo", "molde") if a.get(k) is not None}


def _de_antes(a: dict) -> dict:
    """Tudo o que o Desfazer devolve, com o "era" de antes dentro (da para desfazer mais de uma vez)."""
    return {k: a[k] for k in ("nivel", "minimo", "molde", "vezes", "como", "era") if a.get(k) is not None}


def _da_categoria(ajustes: dict) -> bool:
    """Tres series da mesma categoria que aprenderam a cortar menos a mesma coisa: as outras series dela ja comecam assim."""
    grupos, mudou = {}, False
    for a in ajustes.values():
        if a.get("serie") and int(a.get("nivel") or 0) >= 1:
            grupos.setdefault((a.get("categoria"), a["motivo"]), []).append(a)
    for (categoria, motivo), lista in grupos.items():
        k = f"categoria:{categoria}|{motivo}"
        antes = ajustes.get(k) or {}
        novas = [a for a in lista if a["em"] > str(antes.get("em") or "")]
        if len(novas) >= SERIES and not antes.get("nivel"):
            minimos = sorted(float(a.get("minimo") or 0) for a in lista)
            ajustes[k] = {"categoria": categoria, "motivo": motivo, "nivel": 1, "minimo": max(2 * DA_SERIE.get(motivo, 0.0), minimos[len(minimos) // 2]),
                          "vezes": len(lista), "em": _agora(), "era": _numeros(antes)}  # fmt: skip
            mudou = True
    return mudou


# ------------------------------------------------------------------ usar
def da_serie(serie, categoria, cfg: dict | None = None) -> dict:
    """{motivo: {"nivel", "minimo"}, "cartao": {"molde"}} desta serie; o que ela nunca respondeu vem da categoria."""
    if not ligado(cfg):
        return {}
    ajustes, out = _dicio(_arq_ajustes()), {}
    for motivo in (*NOMES, "cartao"):
        a = ajustes.get(f"{_simples(serie)}|{motivo}") or {}
        if a.get("nivel") is None and not a.get("molde"):  # nunca respondeu, ou desfez: vale o que a categoria aprendeu
            a = ajustes.get(f"categoria:{categoria}|{motivo}") or {}
        if a.get("nivel") or a.get("molde"):
            out[motivo] = _numeros(a)
    return out


def nas_regras(regras: dict, aprendido: dict) -> dict:
    """Os minimos da categoria com o que a serie ensinou por cima. So sobem: a categoria e o piso."""
    from videos_longos.categorias import NUNCA

    novas = dict(regras)
    for motivo, campo in DAS_REGRAS.items():
        a = aprendido.get(motivo) or {}
        if int(a.get("nivel") or 0) >= SO_SUGERE:
            novas[campo] = NUNCA
        elif int(a.get("nivel") or 0) == 1:
            novas[campo] = max(2 * float(regras[campo]), float(a.get("minimo") or 0))
    return novas


def nos_cortes(cortes: list, aprendido: dict) -> list:
    """As decisoes da serie (decidir_serie) com o que ela ensinou: curto demais, ou motivo recusado, vira so sugestao."""
    out = []
    for c in cortes:
        a = aprendido.get(c["motivo"]) or {}
        nivel = int(a.get("nivel") or 0)
        curto = nivel == 1 and c["motivo"] != "farm" and c["fim"] - c["inicio"] <= float(a.get("minimo") or 0)
        out.append({**c, "teria": False, "confianca": "baixa"} if nivel >= SO_SUGERE or curto else c)
    return out


def farm_mostra(mostra: float, aprendido: dict) -> float:
    """Quanto do farm aparece antes do pulo."""
    nivel = int((aprendido.get("farm") or {}).get("nivel") or 0)
    return max(mostra, min(120.0, 2 * mostra)) if nivel == 1 else max(15.0, mostra / 2) if nivel < 0 else mostra


# ------------------------------------------------------------------ a janela "O que o Studio aprendeu"
def frase(a: dict) -> str:
    onde = f"Em {a['serie']}" if a.get("serie") else "Em série nova da mesma categoria"
    if a.get("molde"):
        return f"{onde}, escrevo o cartão do farm assim: “{a['molde'].replace('{tempo}', '3 minutos').replace('{o_que}', 'minerando ferro')}”."
    nome, nivel = NOMES.get(a["motivo"], a["motivo"]), int(a.get("nivel") or 0)
    if nivel >= SO_SUGERE:
        return f"{onde}, não corto mais {nome}: só sugiro."
    if nivel == 1:
        return f"{onde}, mostro mais do farm antes de pular." if a["motivo"] == "farm" else f"{onde}, só corto {nome} quando é bem comprida."  # fmt: skip
    if nivel == 0:
        return f"{onde}, voltei a cortar {nome} no tamanho de sempre."
    return f"{onde}, mostro menos do farm antes de pular." if a["motivo"] == "farm" else f"{onde}, corto {nome} a partir de um tempo menor."  # fmt: skip


def para_a_tela() -> list:
    out = []
    for k, a in _dicio(_arq_ajustes()).items():
        if _vale(a):
            n = a.get("vezes") or 0
            de = (f"{n} séries suas" if not a.get("serie") else f"{n} cartões que você reescreveu" if a.get("molde")
                  else f"você devolveu {n} vezes" if a.get("como", "devolveu" if a["nivel"] > 0 else "cortou") == "devolveu" else f"você cortou {n} vezes à mão")  # fmt: skip
            out.append({"chave": f"serie:{k}", "faz": frase(a), "de_onde": de, "desde": a.get("em")})
    return out


def desfazer(chave: str):
    """Volta exatamente ao numero de antes. O que ja tinha sido contado nao conta de novo."""
    k = chave.removeprefix("serie:")
    with estudo.gravando():
        d = _so_os_bons(estudo.ler_para_gravar(_arq_ajustes()))
        a = d.get(k)
        if not a or not _vale(a):
            raise ValueError("Isso já não está valendo.")
        limpo = {x: v for x, v in a.items() if x not in ("nivel", "minimo", "molde", "vezes", "como", "era")}
        d[k] = {**limpo, **(a.get("era") or {}), "em": _agora()}
        gravar_json(_arq_ajustes(), d)
