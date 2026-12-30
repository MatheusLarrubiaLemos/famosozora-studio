# REVISAR OS SHORTS na interface nova (telas em HTML, docs/INTERFACE_NOVA.md): a lista de Shorts do projeto e a
# legenda de cada um em linhas (inicio, fim, quem fala, texto), com o que o Claude marcou como incerto e as palavras
# censuradas. As contas sao as do
# shorts/revisao.py: trocar o texto ou o tempo de uma linha, inserir, excluir, censurar uma palavra, salvar
# (NN_editada.json) e sugerir as correcoes para o correcoes.txt. A tela guarda a legenda que voce esta mexendo e
# manda ela inteira a cada mudanca (assim o Desfazer fica na propria tela).
import copy
from pathlib import Path

from interface_web.acoes import Aviso, _pasta
from nucleo.comum import ler_json, tempo_txt


def _tempo(seg: float) -> str:
    return tempo_txt(seg, ms=True)[3:-2]  # MM:SS.d


def _agenda(pasta: Path, shorts: list) -> dict:
    """{arquivo: 'dd/mm'} dos Shorts agendados (ou no ar) no YouTube ou na fila de publicacao."""
    from publicacao import fila
    from publicacao.horario import em_brasilia

    dias = {}
    try:
        itens = fila.itens()
    except Exception:
        itens = []
    for it in itens:
        if it.get("tipo") == "short" and it.get("projeto") == pasta.name and it.get("status") != "erro":
            dias[Path(str(it.get("video", ""))).name] = it.get("horario")
    for s in shorts:
        if s.get("agendado_para"):
            dias[s.get("arquivo", "")] = s["agendado_para"]
    saida = {}
    for arq, quando in dias.items():
        try:
            saida[arq] = em_brasilia(quando).strftime("%d/%m")
        except Exception:
            continue
    return saida


def _mudou_depois_de_gerar(pasta: Path, s: dict) -> bool:
    pronto = pasta / "prontos" / s.get("arquivo", "")
    if not pronto.exists():
        return False
    n = s["n"]
    arqs = [pasta / "legendas" / f"{n:02d}_editada.json", pasta / "edicao_shorts" / f"{n:02d}_edicao.json",
            pasta / "edicao_shorts" / f"{n:02d}_autoedit.json"]  # fmt: skip
    datas = [a.stat().st_mtime for a in arqs if a.exists()]
    return bool(datas) and max(datas) > pronto.stat().st_mtime + 1


def lista_de_shorts(nome: str) -> dict:
    """Os Shorts do projeto, os mais fortes (nota do Claude) primeiro."""
    from interface_web.escolha import tem_escolha
    from shorts import edicao as edicao_short
    from shorts import revisao
    from shorts.cortes import clima_do, ler_cortes, nota100_do, nota_do

    pasta = _pasta(nome)
    shorts = (ler_json(pasta / "prontos" / "publicacao.json", {}) or {}).get("shorts", [])
    dados = ler_cortes(pasta, gravar_migracao=False) or {"cortes": []}
    cortes = dados["cortes"] if isinstance(dados["cortes"], list) else []

    def corte(n):
        return cortes[n - 1] if 0 < n <= len(cortes) and isinstance(cortes[n - 1], dict) else {}

    def nota(c) -> tuple:
        """(a nota que a tela mostra, de quanto): os cortes de antes so tem a de 1 a 10."""
        if "nota100" in c:
            return round(nota100_do(c)), 100
        return (round(nota_do(c)), 10) if "nota" in c else (None, 10)

    shorts.sort(key=lambda s: (-nota100_do(corte(s["n"])), s["n"]))
    agenda = _agenda(pasta, shorts)
    saida = []
    for s in shorts:
        c = corte(s["n"])
        editado = bool(revisao.ler_editada(pasta, s["n"]) or edicao_short.arq_edicao(pasta, s["n"]).exists()
                       or (pasta / "edicao_shorts" / f"{s['n']:02d}_autoedit.json").exists())  # fmt: skip
        arq = pasta / "prontos" / s.get("arquivo", "")
        saida.append({"n": s["n"], "arquivo": s.get("arquivo", ""), "duracao": s.get("duracao"),
                      "nota": nota(c)[0], "nota_de": nota(c)[1], "prova": c.get("prova") or "", "clima": clima_do(c) or "",
                      "motivo": c.get("motivo") or "", "editado": editado,
                      "mudou": editado and _mudou_depois_de_gerar(pasta, s), "agendado": agenda.get(s.get("arquivo", "")),
                      "existe": arq.exists(), "video": str(arq) if arq.exists() else ""})  # fmt: skip
    return {"nome": nome, "shorts": saida, "tem_escolha": tem_escolha(pasta)}


def _corretor():
    from nucleo.ortografia import Corretor

    if not hasattr(_corretor, "c"):
        _corretor.c = Corretor()
    return _corretor.c


def linhas(pasta: Path, n: int, palavras: list, censurar_lista: bool, ini=None, ligacoes=None) -> list:
    """A legenda em linhas, pronta para a tela. ligacoes = {voz: pessoa} que a tela esta mexendo (None = as gravadas)."""
    from shorts import pessoas, revisao
    from shorts.censura import indices_da_lista, ler_censura, mascarar

    quem = pessoas.QuemFala(pessoas.ler_ligacoes(pasta, n) if ligacoes is None else ligacoes)
    da_lista = indices_da_lista(palavras, ler_censura()) if censurar_lista else set()
    corretor = _corretor()
    saida = []
    for posicoes in revisao.dividir_em_linhas(palavras):
        ws = [palavras[p] for p in posicoes]
        pessoa = quem.pessoa(ws[0])
        saida.append({"posicoes": posicoes, "inicio": _tempo(ws[0]["i"]), "fim": _tempo(ws[-1]["f"]),
                      "i": ws[0]["i"], "f": ws[-1]["f"], "t": ws[0]["i"] - (ini or 0),
                      "quem": pessoa["nome"], "cor": pessoa.get("cor") or "",
                      "pela_voz": "s" in ws[0] and not ws[0].get("pessoa"), "tem_voz": "s" in ws[0],
                      "texto": " ".join(w["p"] for w in ws),
                      "mostra": " ".join(mascarar(w["p"]) if (w.get("cx") or p in da_lista) else w["p"]
                                         for p, w in zip(posicoes, ws)),
                      "palavras": [{"p": w["p"], "cx": bool(w.get("cx") or p in da_lista)} for p, w in zip(posicoes, ws)],
                      "incerta": any(w.get("inc") for w in ws),
                      "erro": corretor.disponivel and any(corretor.parece_errada(w["p"]) for w in ws)})  # fmt: skip
    return saida


def abrir_short(nome: str, n: int) -> dict:
    from shorts import pessoas, revisao

    pasta = _pasta(nome)
    original = revisao.ler_original(pasta, n)
    trecho = (original.get("inicio"), original.get("fim")) if original else (None, None)
    editada = revisao.editada_do_trecho(pasta, n, *trecho)
    originais = original["palavras"] if original else []
    palavras = copy.deepcopy(editada["palavras"] if editada else originais)
    censurar = bool(editada and editada.get("censurar_lista"))
    ligacoes = pessoas.ler_ligacoes(pasta, n, *trecho)
    return {"n": n, "palavras": palavras, "censurar": censurar, "trecho": list(trecho), "ligacoes": ligacoes,
            "pessoas": [p["nome"] for p in pessoas.ler_pessoas()],
            "editada": bool(editada), "linhas": linhas(pasta, n, palavras, censurar, trecho[0], ligacoes)}  # fmt: skip


def mudar(nome: str, n: int, palavras: list, censurar: bool, op: str, k: int, valor, ligacoes=None) -> dict:
    """Uma mudanca na linha k (a tela manda a legenda inteira e recebe a nova)."""
    from shorts import revisao

    pasta = _pasta(nome)
    original = revisao.ler_original(pasta, n) or {}
    grupos = revisao.dividir_em_linhas(palavras)
    nova_k = k
    if op == "censura_lista":
        censurar = bool(valor)
    elif op == "voz":  # ligar uma voz do Short a uma pessoa (a pessoa padrao = sem ligacao)
        from shorts import pessoas

        voz, pessoa = str(valor["voz"]), str(valor.get("pessoa") or "")
        ligacoes = {k: v for k, v in (ligacoes or {}).items() if k != voz}
        if pessoa and pessoa != pessoas.pessoa_padrao()["nome"]:
            ligacoes[voz] = pessoa
    elif not 0 <= k < len(grupos):
        raise Aviso("Escolha uma linha.")
    elif op == "texto":
        texto = " ".join(str(valor or "").split())
        if not texto:
            if len(grupos) == 1:
                raise Aviso("A legenda não pode ficar vazia.")
            palavras = revisao.excluir_linha(palavras, grupos[k])
        else:
            palavras = revisao.trocar_texto_da_linha(palavras, grupos[k], texto)
    elif op in ("inicio", "fim"):
        from nucleo.comum import ler_tempo

        ws = [palavras[p] for p in grupos[k]]
        base = tempo_txt(ws[0]["i"] if op == "inicio" else ws[-1]["f"], ms=True)[:3]  # a hora (H:) que a tela esconde
        try:
            seg = ler_tempo(str(valor) if str(valor).count(":") >= 2 else base + str(valor))
        except (TypeError, ValueError):
            raise Aviso("Use minuto:segundo, ex.: 01:23.4") from None
        ini, fim = (seg, ws[-1]["f"]) if op == "inicio" else (ws[0]["i"], seg)
        try:
            palavras = revisao.mudar_tempo_da_linha(palavras, grupos[k], ini, fim)
        except ValueError as e:
            raise Aviso(str(e)) from None
    elif op == "excluir":
        try:
            palavras = revisao.excluir_linha(palavras, grupos[k])
        except ValueError as e:
            raise Aviso(str(e)) from None
        nova_k = max(0, min(k, len(grupos) - 2))  # fica na linha que veio para o lugar: Delete de novo tira a seguinte
    elif op == "inserir":
        palavras, _pos = revisao.inserir_linha_depois(palavras, grupos[k])
        nova_k = k + 1
    elif op == "quem":  # corrige o detector so nesta linha ("" = volta a ser quem a voz diz)
        palavras = copy.deepcopy(palavras)
        for pos in grupos[k]:
            palavras[pos].pop("pessoa", None)
            if valor:
                palavras[pos]["pessoa"] = str(valor)
    elif op == "censurar_sempre":  # a palavra vai para o censura.txt e passa a sair censurada em todo Short
        from shorts.censura import adicionar_a_lista

        j = int(valor)
        if 0 <= j < len(grupos[k]):
            adicionar_a_lista(palavras[grupos[k][j]]["p"])
            censurar = True
    elif op == "censurar":
        j = int(valor)
        if 0 <= j < len(grupos[k]):
            palavras = copy.deepcopy(palavras)
            w = palavras[grupos[k][j]]
            if w.get("cx"):
                w.pop("cx", None)
            else:
                w["cx"] = True
    else:
        raise Aviso("Essa mudança não existe.")
    return {"palavras": palavras, "censurar": censurar, "k": nova_k, "ligacoes": ligacoes,
            "linhas": linhas(pasta, n, palavras, censurar, original.get("inicio"), ligacoes)}  # fmt: skip


def salvar(nome: str, n: int, palavras: list, censurar: bool, ligacoes=None, edicao=None) -> dict:
    """Grava a legenda editada (igual ao original: apaga a editada), quem fala e o som. Devolve as correcoes para sugerir."""
    from interface_web import som_do_short
    from shorts import pessoas, revisao

    pasta = _pasta(nome)
    original = revisao.ler_original(pasta, n) or {}
    originais = original.get("palavras") or []
    if palavras:
        if palavras == originais and not censurar:
            revisao.apagar_editada(pasta, n)
        else:
            revisao.salvar_editada(pasta, n, palavras, censurar, original.get("inicio"), original.get("fim"))
    trecho = (original.get("inicio"), original.get("fim"))
    if ligacoes is not None:
        pessoas.salvar_ligacoes(pasta, n, ligacoes, *trecho)
    if edicao:
        som_do_short.gravar_edicao(pasta, n, trecho, edicao)
    pares = [list(p) for p in revisao.sugestoes_de_correcao(originais, palavras) if "*" not in p[1]]
    return {"correcoes": pares[:12]}


def gravar_correcoes(pares: list) -> int:
    from shorts import revisao

    return revisao.gravar_correcoes([tuple(p) for p in pares if isinstance(p, (list, tuple)) and len(p) == 2])


def voltar_ao_original(nome: str, n: int, ligacoes=None) -> dict:
    from shorts import revisao

    pasta = _pasta(nome)
    original = revisao.ler_original(pasta, n) or {}
    palavras = copy.deepcopy(original.get("palavras") or [])
    return {"palavras": palavras, "censurar": False, "k": 0,
            "ligacoes": ligacoes,
            "linhas": linhas(pasta, n, palavras, False, original.get("inicio"), ligacoes)}  # fmt: skip


# ------------------------------------------------------------------ a montagem do Short (1.22.0)
def montagem(nome: str, n: int) -> dict:
    """Como o Short esta montado (texto do comeco, gancho, o que aparece, efeitos, final), para a aba Montagem."""
    from shorts import plano_visual

    plano = plano_visual.ler(_pasta(nome), n)
    if plano:
        return {"plano": plano, "motivo": ""}
    return {"plano": None, "motivo": "Este Short foi gerado numa versão anterior do Studio. Para mudar a montagem, refaça ele "
                                     "com a de hoje. O corte continua o mesmo.", "refazer": True}  # fmt: skip


def mudar_montagem(nome: str, n: int, mudancas: dict) -> dict:
    """Uma decisao do dono sobre a montagem. So grava: o Short sai com ela ao renderizar de novo."""
    from shorts import plano_visual

    try:
        return {"plano": plano_visual.mudar(_pasta(nome), n, mudancas), "motivo": ""}
    except ValueError as e:
        raise Aviso(str(e)) from None


def executar(acao: str, dados: dict) -> dict | None:
    p = str(dados.get("p") or "")
    if acao == "shorts_do_projeto":
        return lista_de_shorts(p)
    n = int(dados.get("n") or 0)
    if acao == "montagem_abrir":
        return montagem(p, n)
    if acao == "montagem_mudar":
        return mudar_montagem(p, n, dados.get("mudancas") or {})
    if acao == "legenda_abrir":
        return abrir_short(p, n)
    if acao == "legenda_mudar":
        return mudar(p, n, dados.get("palavras") or [], bool(dados.get("censurar")), str(dados.get("op") or ""),
                     int(dados.get("k") or 0), dados.get("valor"), dados.get("ligacoes"))  # fmt: skip
    if acao == "legenda_salvar":
        return salvar(p, n, dados.get("palavras") or [], bool(dados.get("censurar")),
                      dados.get("ligacoes"), dados.get("edicao"))  # fmt: skip
    if acao == "legenda_original":
        return voltar_ao_original(p, n, dados.get("ligacoes"))
    if acao == "legenda_correcoes":
        return {"n": gravar_correcoes(dados.get("pares") or [])}
    return None
