# EMBALAGEM nas telas novas (1.24.0): os avisos do revisor na revisao antes de publicar, as 5 opcoes de titulo, o resumo
# revisado e as 3 thumbs (publicacao/embalagem.py). A tela fica em web/embalagem.js. Nada muda sem o clique do dono.
import threading
import uuid
from pathlib import Path

from interface_web.acoes import Aviso, rodar_script, tarefas
from nucleo.comum import gravar_json
from nucleo.registro import registrar

MODULO = "publicacao.embalagem"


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
        it["thumb"] = escolhido["arquivo"]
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


def _retrato(dados: dict) -> dict:
    from interface_web import paginas

    return {"revisao": paginas._retrato_revisao(str(dados.get("id")))}


def executar(acao: str, dados: dict) -> dict | None:
    """As acoes desta tela (chamado pelo acoes.executar). None = nao e daqui."""
    botoes = {"embalagem_ver": ver, "embalagem_pedir": pedir, "embalagem_usar": usar, "embalagem_corrigir": corrigir}
    return botoes[acao](dados) if acao in botoes else None
