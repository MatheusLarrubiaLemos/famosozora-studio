# CORRECAO DOS VIDEOS ANTIGOS (1.24.0): a lista do que da para arrumar nas descricoes que ja estao no canal. So muda o que o
# dono marcar, video por video, e o texto de antes fica guardado para desfazer.
#   1) erros de portugues que o revisor conhece ("increvam-se", "me sigao"), que o texto padrao espalhou por todos;
#   2) o link do proximo episodio, que nao existia quando o video saiu;
#   3) descricao que fala mal do proprio video: so AVISA, porque quem reescreve e o dono.
# Vai pelo YouTube direto (permissao de enviar dada em Canal > Conta) ou por um pedido ao Claude no navegador. Nos dois casos
# entra so a TROCA de cada pedaco: se a descricao mudou no canal desde a leitura, o que nao bater fica de fora.
#
# <pasta de trabalho>\canal\correcoes.json: {"versao": 1, "feitas": {codigo: {"em", "antes", "depois", "por"}},
#   "dispensados": [codigos]}. O texto de antes vale 30 dias (regra do YouTube para o que vem da API).
# Uso: python -m canal.corrigir <pedido.json>    (o pedido e a lista de codigos que a tela gravou)
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from canal import api, videos
from canal.login import PrecisaEntrar
from nucleo.comum import gravar_json, ler_json, rodar
from publicacao import ligacoes, revisor
from publicacao.relacionado import codigo_do_video

ARQUIVO = "correcoes.json"
VALE_DIAS = 30
LIMITE = 5000
CAMPOS = ("title", "description", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage")


# ------------------------------------------------------------------ guardar
def ler() -> dict:
    d = ler_json(api.pasta_dados() / ARQUIVO, None)
    d = d if isinstance(d, dict) else {}
    feitas, fora = d.get("feitas"), d.get("dispensados")
    return {"versao": 1, "feitas": {k: v for k, v in feitas.items() if isinstance(v, dict)} if isinstance(feitas, dict) else {},
            "dispensados": [str(c) for c in fora] if isinstance(fora, list) else []}  # fmt: skip


def _gravar(d: dict):
    api.pasta_dados().mkdir(parents=True, exist_ok=True)
    gravar_json(api.pasta_dados() / ARQUIVO, d)


def limpar_vencidos(agora: datetime | None = None):
    """Apaga os textos de antes com mais de 30 dias (depois disso nao da mais para desfazer)."""
    d, limite = ler(), (agora or datetime.now(UTC)) - timedelta(days=VALE_DIAS)
    ficam = {c: v for c, v in d["feitas"].items() if (q := videos.quando(v.get("em"))) and q > limite}
    if len(ficam) != len(d["feitas"]):
        _gravar({**d, "feitas": ficam})


# ------------------------------------------------------------------ o que da para arrumar
def _proximos(itens: list | None = None) -> dict:
    """{codigo do episodio: (numero do proximo, link dele)} dos episodios de serie cujo proximo ja esta no ar."""
    out = {}
    for por_numero in ligacoes.episodios(itens).values():
        for n, item in por_numero.items():
            depois = por_numero.get(n + 1)
            if depois and depois.get("status") == "publicado":
                out[codigo_do_video(item["link"])] = (n + 1, depois["link"])
    return out


def arrumar(descricao: str, proximo: tuple | None = None, visto: str | None = None) -> str:
    """A descricao como ela fica. visto = o texto que o dono viu na lista: so entram as trocas que ele mostrava. Em linha
    escrita depois, troca que e so acento fica de fora ("video" pode ser ingles)."""
    novo = str(descricao or "")
    linhas = set((visto or "").splitlines())
    trocas = {(visto[a:b], certo) for a, b, certo in revisor.erros_de_portugues(visto)} if visto is not None else set()
    for a, b, certo in reversed(revisor.erros_de_portugues(novo)):
        fim = novo.find("\n", b)
        linha = novo[novo.rfind("\n", 0, a) + 1 : fim if fim >= 0 else len(novo)].rstrip("\r")
        so_acento = revisor.simples(novo[a:b]) == revisor.simples(certo)
        if visto is None or (novo[a:b], certo) in trocas and (linha in linhas or not so_acento):
            novo = novo[:a] + certo + novo[b:]
    if proximo and codigo_do_video(proximo[1]) not in novo:
        novo = ligacoes.depois_do_resumo(novo, [f"{ligacoes.PROXIMO} (#{proximo[0]}): {proximo[1]}"])
    return novo


def propostas(lista: list | None = None, itens: list | None = None) -> list:
    """[{"codigo", "titulo", "formato", "trocas": [{"de", "para"}], "proximo": link ou "", "aviso": a linha que fala mal}], do
    mais novo para o mais velho."""
    fora, proximos, out = set(ler()["dispensados"]), _proximos(itens), []
    for v in lista if lista is not None else videos.guardados()["videos"]:
        antes = v.get("descricao") or ""
        if v["codigo"] in fora or not antes.strip():
            continue
        proximo = proximos.get(v["codigo"])
        if proximo and codigo_do_video(proximo[1]) in antes:
            proximo = None
        trocas, vistas = [], set()
        for a, b, certo in revisor.erros_de_portugues(antes):
            if antes[a:b] not in vistas:
                vistas.add(antes[a:b])
                trocas.append({"de": antes[a:b], "para": certo})
        aviso = revisor.fala_mal(antes)
        if trocas or proximo or aviso:
            out.append({"codigo": v["codigo"], "titulo": v["titulo"], "formato": v["formato"], "trocas": trocas,
                        "proximo": proximo[1] if proximo else "", "aviso": aviso})  # fmt: skip
    return out


# ------------------------------------------------------------------ mudar no canal
def _mandar(codigo: str, atual: dict, descricao: str) -> str:
    """Troca so a descricao: o videos.update zera o que nao for mandado, entao vai tudo de volta como esta."""
    corpo = {k: atual[k] for k in CAMPOS if atual.get(k) not in (None, "")}
    corpo["description"] = descricao
    corpo.setdefault("defaultAudioLanguage", "pt-BR")  # sem ele, o YouTube marca o audio como ingles
    r = api.chamar("PUT", api.YOUTUBE + "videos", {"part": "snippet"}, corpo={"id": codigo, "snippet": corpo})
    return str((r.get("snippet") or {}).get("description") or "")


def _anotar_no_videos(codigo: str, descricao: str):
    arq = api.pasta_dados() / videos.ARQUIVO
    d = ler_json(arq, None)
    for v in d.get("videos") or [] if isinstance(d, dict) else []:
        if isinstance(v, dict) and v.get("codigo") == codigo:
            v["descricao"] = descricao
            gravar_json(arq, d)
            return


def _como_ficou(codigo: str) -> str | None:
    """A descricao que esta no canal agora, ou None se nao deu para ler."""
    try:
        achado = videos.detalhes([codigo], "snippet")
    except (api.ErroCanal, PrecisaEntrar):
        return None
    return str((achado[0].get("snippet") or {}).get("description") or "") if achado else None


def aplicar(codigos: list, avisar=print) -> dict:
    """Arruma no canal os videos marcados. {"feitos": [codigos], "iguais": quantos nao tinham mais nada, "erros": [frases]}."""
    vistos = {v["codigo"]: v.get("descricao") or "" for v in videos.guardados()["videos"]}  # o que a lista mostrou
    proximos, feitos, iguais, erros = _proximos(), [], 0, []
    for k, codigo in enumerate(codigos, 1):
        avisar(f"[{k}/{len(codigos)}] Arrumando as descrições")
        velha, novo = None, None  # velha = a correcao anterior deste video, se houve
        try:
            achado = videos.detalhes([codigo], "snippet")
            if not achado:
                raise api.ErroCanal(api.EXPLICA["videoNotFound"], 404, "videoNotFound")
            atual = achado[0].get("snippet") or {}
            antes = str(atual.get("description") or "")  # a de agora, e nao a guardada: o dono pode ter mudado
            novo = arrumar(antes, proximos.get(codigo), vistos.get(codigo))
            if novo == antes:
                iguais += 1
                _anotar_no_videos(codigo, antes)
                continue
            if len(novo) > LIMITE:
                raise api.ErroCanal(f"A descrição passaria de {LIMITE} letras.", 400, "invalidDescription")
            d = ler()  # o texto de antes fica guardado ANTES de mudar: se o PC cair no meio, da para desfazer
            velha = d["feitas"].get(codigo)
            segue = velha if velha and velha.get("depois") == antes else None  # em cima da outra: vale o texto original
            d["feitas"][codigo] = {"em": (segue or {}).get("em") or datetime.now(UTC).isoformat(timespec="seconds"),
                                   "antes": segue["antes"] if segue else antes, "depois": novo,
                                   "titulo": str(atual.get("title") or ""), "por": "studio"}  # fmt: skip
            _gravar(d)
            _mandar(codigo, atual, novo)
            _anotar_no_videos(codigo, novo)
            feitos.append(codigo)
        except (api.ErroCanal, PrecisaEntrar) as e:
            sem_resposta = isinstance(e, api.ErroCanal) and (e.codigo < 400 or e.codigo >= 500)
            if novo is not None and (ler()["feitas"].get(codigo) or {}).get("depois") == novo:
                ficou = _como_ficou(codigo) if sem_resposta else antes  # sem resposta, a mudanca pode ter entrado
                if ficou == novo:
                    _anotar_no_videos(codigo, novo)
                    feitos.append(codigo)
                    continue
                if ficou is not None:  # nao entrou: volta a anotacao que havia
                    d = ler()
                    d["feitas"].pop(codigo, None)
                    if velha:
                        d["feitas"][codigo] = velha
                    _gravar(d)
            erros.append(f"{codigo}: {e}")
            if isinstance(e, PrecisaEntrar) or e.codigo in (0, 401) or e.motivo in ("quotaExceeded", "dailyLimitExceeded", "insufficientPermissions"):
                break  # os outros dariam o mesmo erro
    return {"feitos": feitos, "iguais": iguais, "erros": erros}


def desfazer(codigo: str) -> str:
    """Volta a descricao de antes. Da ValueError se nao ha o que desfazer ou se alguem mudou o texto depois."""
    d = ler()
    f = d["feitas"].get(codigo)
    if not f:
        raise ValueError("Não tenho o texto de antes deste vídeo (ele fica guardado 30 dias).")
    achado = videos.detalhes([codigo], "snippet")
    atual = (achado[0].get("snippet") or {}) if achado else {}
    if str(atual.get("description") or "") != f["depois"]:
        raise ValueError("A descrição mudou no canal depois da correção. Não mexi em nada.")
    _mandar(codigo, atual, f["antes"])
    _anotar_no_videos(codigo, f["antes"])
    d["feitas"].pop(codigo)
    d["dispensados"] = [*d["dispensados"], codigo]
    _gravar(d)
    return str(f.get("titulo") or codigo)


def dispensar(codigos: list):
    d = ler()
    _gravar({**d, "dispensados": sorted({*d["dispensados"], *codigos})})


# ------------------------------------------------------------------ pelo Claude no navegador
def texto_pedido(escolhidas: list) -> str:
    partes = ["Claude, arrume a descrição destes vídeos no meu canal do YouTube (FamosoZora) pelo YouTube Studio, usando o Chrome "
              "(Claude in Chrome). Eu já estou logado e já aprovei cada mudança abaixo.", "",
              "Em cada vídeo: abra a página dele, faça SÓ as trocas da lista na descrição e clique em Salvar. Não mude o título, a "
              "miniatura, as tags, a data nem a visibilidade, e não melhore mais nada no texto. Se um pedaço não estiver lá, pule essa "
              "troca.", ""]  # fmt: skip
    for k, p in enumerate(escolhidas, 1):
        partes += [f"===== VÍDEO {k} de {len(escolhidas)} =====", f"Título: {p['titulo']}",
                   f"Página: https://studio.youtube.com/video/{p['codigo']}/edit"]  # fmt: skip
        partes += [f"Troque “{t['de']}” por “{t['para']}” (em todos os lugares em que aparece)." for t in p["trocas"]]
        if p["proximo"]:
            partes.append(f"Acrescente uma linha depois do primeiro parágrafo: {ligacoes.PROXIMO}: {p['proximo']}")
        partes.append("")
    return "\n".join([*partes, "No fim, me diga em português quais deram certo e quais não."])


def mandar(codigos: list, copiar=None, so_arquivo: bool = False) -> dict:
    """Grava o pedido com SO os videos marcados e abre o Claude. {"pedido", "quantos", "aviso", "texto"}."""
    from publicacao import claude_pc
    from publicacao.pacote import pasta_pacotes

    querem = set(codigos)
    escolhidas = [p for p in propostas() if p["codigo"] in querem and (p["trocas"] or p["proximo"])]
    if not escolhidas:
        raise ValueError("Nenhum desses vídeos tem o que trocar.")
    destino = pasta_pacotes()
    destino.mkdir(parents=True, exist_ok=True)
    pedido = destino / f"pedido_descricoes_{datetime.now():%Y-%m-%d_%H-%M-%S}.txt"
    texto = texto_pedido(escolhidas)
    pedido.write_text(texto, encoding="utf-8")
    return {"pedido": pedido, "quantos": len(escolhidas), "texto": texto,
            "aviso": claude_pc.abrir_pedido(pedido, texto, copiar, so_arquivo)}  # fmt: skip


def main():
    if len(sys.argv) < 2:
        sys.exit("uso: python -m canal.corrigir <pedido.json>")
    arq = Path(sys.argv[1])
    codigos = [str(c) for c in json.loads(arq.read_text(encoding="utf-8"))]
    arq.unlink(missing_ok=True)
    r = aplicar(codigos)
    if r["erros"] and not r["feitos"]:
        sys.exit("[ERRO] " + r["erros"][0])
    print(
        f"Pronto: {len(r['feitos'])} descrições arrumadas."
        + (f" {len(r['erros'])} não deram: {r['erros'][0]}" if r["erros"] else "")
    )


if __name__ == "__main__":
    rodar(main)
