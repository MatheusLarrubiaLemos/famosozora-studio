# EMBALAGEM nas telas novas (1.24.0): os avisos do revisor na revisao antes de publicar, as 5 opcoes de titulo, o resumo
# revisado e as 3 thumbs (publicacao/embalagem.py); o pacote da live (pacote_live.py) e o acabamento do video que ja saiu
# (acabamento.py). A tela fica em web/embalagem.js. Nada muda sem o clique do dono.
import shutil
import threading
import uuid
from pathlib import Path

from interface_web.acoes import Aviso, rodar_script, tarefas
from nucleo.comum import gravar_json
from nucleo.registro import registrar

MODULO, LIVE = "publicacao.embalagem", "publicacao.pacote_live"


def achados(it: dict, outros: list) -> list:
    """O que o revisor achou neste video, para a tela (nunca da erro: a revisao tem que abrir)."""
    from publicacao import revisor

    try:
        return revisor.do_item(it, outros)
    except Exception as e:  # noqa: BLE001
        registrar("revisor: não consegui conferir um título", e)
        return []


def outros_titulos(itens: list) -> list:
    from publicacao import revisor

    try:
        return revisor.titulos_do_canal({i["id"] for i in itens})
    except Exception as e:  # noqa: BLE001
        registrar("revisor: não consegui ler os títulos do canal", e)
        return []


def que_param(itens: list) -> list:
    """As frases do que pede um "publicar assim mesmo": palavrao no titulo e titulo repetido (tambem entre os desta revisao)."""
    outros, out = outros_titulos(itens), []
    for k, it in enumerate(itens):
        vizinhos = [x["titulo"] for x in itens[:k]]
        out += [f"{it['titulo'][:50]}: {a['texto']}" for a in achados(it, outros + vizinhos) if a["nivel"] == "para"]
    return out


def lembrar_thumbs(itens: list):
    """Guarda o desenho das thumbs que foram para o YouTube (ffmpeg: numa linha separada, sem segurar a tela)."""
    com = [
        (Path(i["thumb"]), i["titulo"], str((i.get("serie") or {}).get("nome") or "")) for i in itens if i.get("thumb")
    ]

    def guardar():
        from publicacao import thumbs

        for arq, titulo, serie in com:
            try:
                thumbs.lembrar(arq, titulo, serie)
            except Exception as e:  # noqa: BLE001 (so serve para avisar de thumb parecida)
                registrar("thumbs: não consegui guardar o desenho", e)

    if com:
        threading.Thread(target=guardar, daemon=True).start()


def _item(dados: dict) -> dict:
    from interface_web import paginas

    it = next((i for i in paginas._revisoes.get(str(dados.get("id"))) or [] if i["id"] == str(dados.get("item"))), None)
    if not it:
        raise Aviso("Essa revisão já foi fechada. Abra de novo.")
    if it["tipo"] != "longo":
        raise Aviso("As sugestões são para o vídeo longo. O Short já sai com o título escolhido no corte.")
    return it


def _ident(it: dict) -> str:
    return str((it.get("episodio") or {}).get("id") or "ep")


def ver(dados: dict) -> dict:
    from publicacao import embalagem

    it = _item(dados)
    rodando = next((t["id"] for t in tarefas() if t["situacao"] == "rodando" and t["modulo"] == MODULO
                    and t["projeto"] == it["projeto"]), "")  # fmt: skip
    return {
        "sugestoes": embalagem.guardada(it["projeto"], _ident(it)),
        "tarefa_rodando": rodando,
        "titulo": it["titulo"],
    }


def pedir(dados: dict) -> dict:
    from publicacao import embalagem

    it = _item(dados)
    if ver(dados)["tarefa_rodando"]:
        raise Aviso("As sugestões deste projeto já estão sendo feitas.")
    pasta = embalagem.pasta_de(it["projeto"], _ident(it))
    pasta.mkdir(parents=True, exist_ok=True)
    pedido = pasta / f"pedido_{uuid.uuid4().hex[:6]}.json"
    gravar_json(pedido, it)
    return {"tarefa": rodar_script(MODULO, it["projeto"], str(pedido), projeto=it["projeto"]).id}


def usar(dados: dict) -> dict:
    """Poe uma sugestao no rascunho: qual = "titulo", "thumb" ou "resumo", n = qual delas (a partir de 0)."""
    from publicacao import embalagem, series

    it = _item(dados)
    s, qual = embalagem.guardada(it["projeto"], _ident(it)), str(dados.get("qual"))
    try:
        n = int(dados.get("n") or 0)
        escolhido = s["resumo"] if qual == "resumo" else s[{"titulo": "titulos", "thumb": "thumbs"}[qual]][n]
    except (IndexError, KeyError, TypeError, ValueError):
        raise Aviso("Essa sugestão não existe mais. Peça de novo.") from None
    if qual == "titulo":
        serie = it.get("serie") or {}
        it["titulo"] = (
            series.titulo_com_numero(escolhido["titulo"], serie["nome"], serie["episodio"])
            if serie
            else escolhido["titulo"]
        )
        it["titulo_en"] = escolhido.get("titulo_en") or it.get("titulo_en", "")
    elif qual == "thumb":
        origem = Path(
            escolhido["arquivo"]
        )  # copia: "Fazer outras" troca as imagens, e a escolhida nao pode mudar sozinha
        destino = origem.with_name(f"escolhida {uuid.uuid4().hex[:8]}{origem.suffix}")
        shutil.copy2(origem, destino)
        it["thumb"] = str(destino)
    elif escolhido:
        partes = it.setdefault("partes", {})
        it["descricao"] = embalagem.trocar_resumo(it.get("descricao"), partes.get("resumo"), escolhido)
        partes["resumo"] = escolhido
        if s.get("resumo_en") and it.get("descricao_en"):
            it["descricao_en"] = embalagem.trocar_resumo(it["descricao_en"], partes.get("resumo_en"), s["resumo_en"])
            partes["resumo_en"] = s["resumo_en"]
    return _retrato(dados)


def corrigir(dados: dict) -> dict:
    """Arruma os erros de portugues que o revisor conhece na descricao deste rascunho."""
    from interface_web import paginas
    from publicacao import revisor

    it = next((i for i in paginas._revisoes.get(str(dados.get("id"))) or [] if i["id"] == str(dados.get("item"))), None)
    if not it:
        raise Aviso("Essa revisão já foi fechada. Abra de novo.")
    it["descricao"] = revisor.corrigir(it.get("descricao"))
    return _retrato(dados)


# ------------------------------------------------------------------ o pacote da live
def live_ver() -> dict:
    from publicacao import pacote_live

    rodando = next((t["id"] for t in tarefas() if t["situacao"] == "rodando" and t["modulo"] == LIVE), "")
    return {"pacote": pacote_live.guardado(), "tarefa_rodando": rodando, "jogos": _jogos()}


def _jogos() -> list:
    from videos_longos import retrospectiva

    try:
        return sorted(retrospectiva.jogos_conhecidos(), key=str.casefold)
    except Exception as e:  # noqa: BLE001 (e so a lista de sugestoes do campo)
        registrar("pacote da live: não consegui listar os jogos", e)
        return []


def live_pedir(dados: dict) -> dict:
    from publicacao import pacote_live

    pedido = {k: str(dados.get(k) or "").strip()[:300] for k in ("jogo", "desafio", "com")}
    if not pedido["jogo"] or not pedido["desafio"]:
        raise Aviso("Escreva o jogo e o que vai acontecer na live.")
    if live_ver()["tarefa_rodando"]:
        raise Aviso("O pacote da live já está sendo feito.")
    pasta = pacote_live.pasta()
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / f"pedido_{uuid.uuid4().hex[:6]}.json"
    gravar_json(arq, pedido)
    return {"tarefa": rodar_script(LIVE, str(arq)).id}


def live_pasta() -> dict:
    from interface_web.acoes import abrir
    from publicacao import pacote_live

    pasta = pacote_live.pasta()
    pasta.mkdir(parents=True, exist_ok=True)
    abrir(pasta)
    return {}


# ------------------------------------------------------------------ o acabamento (tela final, testar e comparar)
def acabamento_ver() -> dict:
    from publicacao import acabamento

    return {"itens": [{**p, "faltam": [{"passo": x, "nome": acabamento.NOMES[x]} for x in p["faltam"]]}
                      for p in acabamento.pendencias()]}  # fmt: skip


def acabamento_fazer(dados: dict) -> dict:
    """fazer: "pedir" (ao Claude), "feito" ou "dispensado"; marcados = {codigo: [passos]}."""
    from interface_web.acoes import copiar
    from publicacao import acabamento

    marcados = {str(c): [str(x) for x in p] for c, p in (dados.get("marcados") or {}).items() if p}
    if not marcados:
        raise Aviso("Marque pelo menos um passo.")
    fazer = str(dados.get("fazer"))
    try:
        if fazer == "pedir":
            r = acabamento.mandar(marcados, copiar, bool(dados.get("so_arquivo")))
            return {"texto": r["aviso"], "quantos": r["quantos"], "pedido": str(r["pedido"])}
        if fazer not in ("feito", "dispensado"):
            raise Aviso("Esse botão não existe.")
        for codigo, passos in marcados.items():
            for passo in passos:
                acabamento.anotar(codigo, passo, fazer)
    except (ValueError, RuntimeError, OSError) as e:
        raise Aviso(str(e)) from None
    return {"texto": "Anotado."}


def _retrato(dados: dict) -> dict:
    from interface_web import paginas

    return {"revisao": paginas._retrato_revisao(str(dados.get("id")))}


def executar(acao: str, dados: dict) -> dict | None:
    """As acoes desta tela (chamado pelo acoes.executar). None = nao e daqui."""
    sem_dados = {"live_ver": live_ver, "live_pasta": live_pasta, "acabamento": acabamento_ver}
    if acao in sem_dados:
        return sem_dados[acao]()
    botoes = {
        "live_pedir": live_pedir,
        "acabamento_fazer": acabamento_fazer,
        "embalagem_ver": ver,
        "embalagem_pedir": pedir,
        "embalagem_usar": usar,
        "embalagem_corrigir": corrigir,
    }
    return botoes[acao](dados) if acao in botoes else None
