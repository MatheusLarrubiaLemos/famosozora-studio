# A escolha dos Shorts, passo a passo, do material da live ate os cortes prontos:
#   1. ouvir (risadas e gritos)  2. ler (candidatos.py)  3. olhar a tela (autoedit/olhar_tela.py, se houver)
#   4. dar a nota (avaliar.py)   5. juiz (juiz.py)       6. textos so dos aprovados (texto_final.py)
# Nada passou na nota: nenhum Short, e a regua nao desce. O resultado de TODOS os candidatos, aprovados ou nao, com o
# motivo, fica em <projeto>\analise\shorts_candidatos.json (a tela mostra e da para trocar um Short por outro):
#   {"versao", "linha" (nota minima), "candidatos": [{"id", "inicio", "fim", "virada" (segundos), "titulo", "por_que",
#    "fontes", "pontos" (dos sinais), "olhar", "nota100", "pontos_nota", "prova", "prova_tipo", "motivo", "explicacao_s",
#    "vetos": [{"tipo", "por_que", "quem"}], "juiz", "final", "situacao": "aprovado"|"reserva"|"reprovado",
#    "por_que_nao", "corte" (o corte pronto, contrato do cortes.json), "sugestao"}], "sinais" (os pontos), "conta_do_juiz"}
import threading
from pathlib import Path

from nucleo import claude_local
from nucleo.comum import gravar_json, ler_json, ler_tempo
from shorts import avaliar, candidatos, juiz, material, texto_final
from shorts import cortes as ct
from shorts.conversa import Conversa, fechar

VERSAO = 1
ARQUIVO = "shorts_candidatos.json"
CONVERSA = "shorts_conversa.json"  # as respostas do Claude da rodada que ainda nao terminou
CONVERSA_SUGESTOES = "shorts_conversa_sugestoes.json"
PASSOS = 6
USADO = {"gerado": "já é o Short {}", "editado": "já é o Short {}, que você editou",
         "na fila": "já está na fila de publicação (Short {})", "publicado": "já foi publicado (Short {})"}  # fmt: skip
NO_CANAL = ("na fila", "publicado")


# ------------------------------------------------------------------ o arquivo dos candidatos
def guardados(pasta: Path) -> dict:
    """O shorts_candidatos.json ({} = projeto que ainda nao passou por esta escolha)."""
    dados = ler_json(Path(pasta) / "analise" / ARQUIVO, None)
    if not isinstance(dados, dict) or not isinstance(dados.get("candidatos"), list):
        return {}
    return {**dados, "candidatos": [c for c in dados["candidatos"] if isinstance(c, dict) and c.get("id")]}


def guardar(pasta: Path, dados: dict):
    (Path(pasta) / "analise").mkdir(parents=True, exist_ok=True)
    gravar_json(Path(pasta) / "analise" / ARQUIVO, dados)


# ------------------------------------------------------------------ o que ja existe no projeto
def trecho_do(c: dict) -> tuple | None:
    try:
        return ler_tempo(c["inicio"]), ler_tempo(c["fim"])
    except (KeyError, TypeError, ValueError):
        return None


def sugestoes_para_avaliar(pasta: Path, cortes: list) -> list:
    """As sugestoes da serie que esperam a nota: as guardadas a parte ("serie:<id>") e as que a versao antiga pos direto
    no cortes.json ("corte:<numero>")."""
    out = [{**s, "id": f"serie:{s.get('id')}"} for s in ct.ler_sugeridos(pasta) if not s.get("situacao")]
    out += [{**c, "id": f"corte:{n}", "por_que": c.get("motivo")} for n, c in enumerate(cortes, 1) if ct.esperando(c)]
    certas = []
    for s in out:
        t = trecho_do(s)
        if t and t[1] - t[0] >= candidatos.DURACAO_MINIMA:
            certas.append({**s, "inicio": t[0], "fim": t[1]})
    return certas


def trechos_usados(cortes: list, em_uso: dict) -> list:
    """[(inicio, fim, porque, virada ou None)] do que nao pode virar Short de novo: o que ja e Short e o que o dono excluiu.
    Publicado e excluido do PC continua no canal: vale como publicado."""
    out = []
    for n, c in enumerate(cortes, 1):
        t = trecho_do(c) if isinstance(c, dict) else None
        if not t or t[1] <= t[0]:
            continue
        no_canal = em_uso.get(n) in NO_CANAL
        if ct.descartado(c) and not no_canal:
            if do_dono_excluido(c):
                out.append((*t, f"você já excluiu este trecho (Short {n})", _virada(c)))
        elif n in em_uso and not ct.esperando(c):
            out.append((*t, USADO[em_uso[n]].format(n), _virada(c)))
    return out


def _virada(c: dict) -> float | None:
    try:
        return ler_tempo(c["virada"])
    except (KeyError, TypeError, ValueError):
        return None


def _dos_shorts_feitos(pasta: Path, cortes: list, em_uso: dict) -> list:
    """O trecho dos Shorts em uso que o cortes.json nao tem mais (arquivo estragado ou apagado): cada Short gerado deixou o
    dele em edicao_shorts\\NN_sugestao.json."""
    from shorts import edicao

    out = []
    for n in em_uso:
        if n <= len(cortes) and isinstance(cortes[n - 1], dict) and (t := trecho_do(cortes[n - 1])) and t[1] > t[0]:
            continue
        t = trecho_do((ler_json(edicao.arq_sugestao(pasta, n), {}) or {}).get("corte") or {})
        if t:
            out.append((*t, USADO[em_uso[n]].format(n), None))
    return out


def ja_usado(inicio: float, fim: float, virada: float | None, usados: list) -> str:
    """Por que este trecho nao pode virar Short ("" = pode): e o mesmo lance de outro, ou a piada de um esta no outro."""
    for a, b, porque, *resto in usados:
        dele = resto[0] if resto else None
        repete = (dele is not None and inicio <= dele <= fim) or (virada is not None and a <= virada <= b)
        if repete or ct.mesmo_trecho(inicio, fim, a, b):
            return porque
    return ""


def do_dono_excluido(corte) -> bool:
    """Excluido pelo dono (o que a nota reprovou tem "descartado_motivo")."""
    return ct.descartado(corte) and not corte.get("descartado_motivo")


# ------------------------------------------------------------------ os passos
class Rodada:
    """Uma escolha em andamento: o que se sabe da live, a conversa com o Claude e o aviso de progresso."""

    def __init__(self, pasta, nome, cfg, categorias, diretrizes, cancelar, progresso=None, avisar=None, arq=CONVERSA):
        self.pasta, self.nome, self.cfg, self.categorias = Path(pasta), nome, cfg, categorias or []
        self.diretrizes = (
            Path(diretrizes).read_text(encoding="utf-8") if diretrizes and Path(diretrizes).exists() else ""
        )
        self.cancelar, self._progresso = cancelar or threading.Event(), progresso
        self.avisar = avisar or (lambda *a: None)
        dados = ct.ler_cortes(self.pasta) or {}
        self.cortes = dados.get("cortes") if isinstance(dados.get("cortes"), list) else []
        em_uso = ct.em_uso(self.pasta)
        self.usados = trechos_usados(self.cortes, em_uso) + _dos_shorts_feitos(self.pasta, self.cortes, em_uso)
        if not dados and (self.pasta / "cortes.json").exists():
            self.avisar("[AVISO] O cortes.json deste vídeo estava com erro e não deu para ler. Confira se algum trecho escolhido "
                        "agora já não virou Short antes.")  # fmt: skip
        self.passo(1, "Ouvindo as risadas e os gritos da live...")
        self.mat = material.carregar(
            self.pasta,
            cfg,
            self.cancelar,
            self.avisar,
            lambda f: self.passo(1, f"Ouvindo as risadas e os gritos da live ({100 * f:.0f}%)..."),
        )
        self.mat.sugestoes = sugestoes_para_avaliar(self.pasta, self.cortes)
        self.conversa = self._conversa(arq)

    def _conversa(self, arq: str | None) -> Conversa:
        from autoedit.base import assinatura

        video = assinatura(self.mat.video) if self.mat.video else None
        return Conversa(self.pasta / "analise" / arq if arq else None, self.cfg, self.cancelar, self.avisar, video)

    def passo(self, qual: int, texto: str):
        if self.cancelar.is_set():
            raise claude_local.Cancelado()
        if self._progresso:
            self._progresso(qual - 1, PASSOS, texto)

    def ler(self) -> tuple:
        """(candidatos, pontos dos sinais): a leitura da live inteira, em partes se ela for longa."""
        texto = material.texto_da_live(self.mat)
        pontos = candidatos.pontos_dos_sinais(self.mat)
        fortes = candidatos.melhores_pontos(pontos, self.mat)
        partes = claude_local.dividir_transcricao(
            texto, int(self.cfg.get("claude_limite_caracteres") or claude_local.LIMITE_PARTE)
        )
        validar, pares, de = candidatos.validar_leitura(self.mat.fim), [], 0.0
        for k, parte in enumerate(partes, 1):
            intervalo = claude_local.intervalo_da_parte(parte)
            ate = ler_tempo(intervalo[1]) if k < len(partes) and intervalo[1] != "?" else float("inf")
            daqui = [p for p in fortes if de <= p["t"] < ate]
            de = ate
            pares.append((candidatos.pedido_de_leitura(self.nome, self.mat, self.diretrizes, parte, daqui, k, len(partes),
                                                       intervalo), validar))  # fmt: skip

        def andou(feitas, total):
            self.passo(2, f"O Claude está lendo a live ({feitas} de {total} partes)...")

        self.passo(2, "O Claude está lendo a live...")
        respostas = self.conversa.pedir_varios("leitura", pares, andou if len(pares) > 1 else None)
        achados = candidatos.juntar(respostas, fortes, self.mat)
        aproveitados = {x for c in achados for x in c["pontos"]}
        return achados, [{**p, "aproveitado": p["id"] in aproveitados} for p in fortes]

    def olhar(self, lista: list):
        """O que se ve na tela dos trechos com mais chance (olhar custa caro). Sem o video ou sem o modulo: segue sem."""
        quantos = int(self.cfg.get("shorts_olhar_maximo", 24) or 0)
        try:
            from autoedit import olhar_tela
        except ImportError:
            return
        if quantos <= 0 or self.mat.video is None or not lista:
            return
        self.passo(3, "O Claude está olhando a tela dos melhores trechos...")
        com_chance = sorted(lista, key=lambda c: (not c["garantido"], -c["chance"]))[:quantos]
        chave = {c["id"]: f"short_{c['inicio']:.1f}_{c['fim']:.1f}" for c in com_chance}  # o id muda a cada rodada
        momentos = [{"id": chave[c["id"]], "inicio": c["inicio"], "pico": c["virada"], "fim": c["fim"],
                     "titulo": c["titulo"]} for c in com_chance]  # fmt: skip
        try:
            r = olhar_tela.olhar(self.mat.video, momentos, self.pasta, jogo=self.mat.jogo, cfg=self.cfg,
                                 cancelar=self.cancelar, avisar=self.avisar)  # fmt: skip
        except Exception as e:  # noqa: BLE001 (olhar ajuda, mas nao pode impedir a escolha)
            if self.cancelar.is_set():
                raise claude_local.Cancelado() from e
            self.avisar(f"Não consegui olhar a tela dos trechos ({e}). Segui só com a fala e o som.")
            return
        if r.get("aviso"):
            self.avisar(str(r["aviso"]))
        for c in com_chance:
            c["olhar"] = (r.get("olhares") or {}).get(chave[c["id"]])

    def avaliar(self, lista: list) -> tuple:
        """(todos os candidatos com nota e situacao, conta do juiz). Aprovado = passou na nota e o juiz mandaria."""
        self.passo(4, f"Dando a nota de {len(lista)} trechos...")
        notas = avaliar.dar_notas(
            lista,
            self.mat,
            self.conversa,
            self.usados,
            lambda n, de: self.passo(4, f"Dando a nota de {len(lista)} trechos ({n} de {de})..."),
        )
        for c in notas:
            c["situacao"], c["por_que_nao"] = "reprovado", _por_que_nao(c, self.cfg)
        finalistas = _sem_repetidos([c for c in notas if avaliar.passou(c, self.cfg)])
        if not finalistas:
            return notas, {}
        self.passo(5, f"O juiz está comparando os {len(finalistas)} finalistas...")
        julgamentos, conta = juiz.julgar(finalistas, self.mat, self.conversa)
        finais = juiz.ordem_final(finalistas, julgamentos, self.cfg)
        maximo, entraram = ct.maximo_de_shorts(self.cfg), 0
        for c in finais:
            if c["juiz"]["mandaria"] == "nao":
                c["por_que_nao"] = f"o juiz não mandaria para um amigo: {c['juiz']['por_que']}".rstrip(": ")
            elif maximo is None or entraram < maximo or str(c.get("sugestao")).startswith("corte:"):
                c["situacao"], c["por_que_nao"] = "aprovado", ""
                entraram += 1
            else:
                c["situacao"], c["por_que_nao"] = "reserva", f"passou na nota, mas só cabem {maximo} Shorts por vídeo"
        por_id = {c["id"]: c for c in finais}
        return [por_id.get(c["id"], c) for c in notas], conta

    def escrever(self, aprovados: list) -> dict:
        """Os textos dos aprovados (cada um ganha "corte"). Devolve as correcoes de palavras."""
        self.passo(6, f"Escrevendo os textos de {len(aprovados)} Shorts...")
        prontos, correcoes = texto_final.escrever(
            aprovados, self.nome, self.mat, self.conversa, self.categorias, self.diretrizes,
            lambda n, de: self.passo(6, f"Escrevendo os textos dos Shorts ({n} de {de} pedidos)..."),
        )  # fmt: skip
        for c in aprovados:
            c["corte"] = prontos[c["id"]]
        return correcoes


def _por_que_nao(c: dict, cfg: dict) -> str:
    if c["vetos"]:
        return "; ".join(v["por_que"] or v["tipo"] for v in c["vetos"])
    linha = avaliar.linha_de_corte(cfg)
    if c["nota100"] < linha:
        return f"nota {c['nota100']} (o mínimo é {linha:g})"
    return "é o mesmo lance de outro trecho, de nota maior"


def _sem_repetidos(lista: list) -> list:
    """Acertar as bordas pode juntar dois candidatos no mesmo lance: fica o de nota maior."""
    out = []  # do melhor para o pior: cada um so entra se nao repete nenhum que ja entrou (sao poucas dezenas)
    for c in sorted(lista, key=lambda c: (-c["nota100"], not c.get("sugestao"), c["inicio"])):
        if not any(ct.mesmo_trecho(c["inicio"], c["fim"], o["inicio"], o["fim"]) for o in out):
            out.append(c)
    return sorted(out, key=lambda c: c["inicio"])


# ------------------------------------------------------------------ as duas escolhas
def escolher(rodada: Rodada) -> dict:
    """A escolha completa. Devolve {"versao", "escolhido", "correcoes", "cortes"} (do melhor para o pior, com "sugestao"
    quando o corte veio da serie), ainda sem gravar o cortes.json, e guarda os candidatos."""
    lista, pontos = rodada.ler()
    rodada.olhar(lista)
    return {"escolhido": True, **_terminar(rodada, lista, pontos, [])}


def escolher_sugestoes(rodada: Rodada) -> dict:
    """So as sugestoes da serie que esperam a nota, sem ler a live. Os outros candidatos guardados ficam como estao."""
    antes = guardados(rodada.pasta)
    numeros = [int(c["id"][1:]) for c in antes.get("candidatos") or [] if c["id"][1:].isdigit()]
    lista = candidatos.so_as_sugestoes(rodada.mat, max(numeros, default=0))
    if not lista:
        return {"versao": ct.VERSAO, "correcoes": {}, "cortes": []}
    rodada.olhar(lista)
    novas = {c["sugestao"] for c in lista}
    ficam = [c for c in antes.get("candidatos") or [] if c.get("sugestao") not in novas]
    return _terminar(rodada, lista, antes.get("sinais") or [], ficam)


def _terminar(rodada: Rodada, lista: list, pontos: list, ficam: list) -> dict:
    conta, correcoes = {}, {}
    if lista:
        lista, conta = rodada.avaliar(lista)
    aprovados = sorted((c for c in lista if c["situacao"] == "aprovado"), key=lambda c: -c["final"])
    if aprovados:
        correcoes = rodada.escrever(aprovados)
    guardar(rodada.pasta, {"versao": VERSAO, "linha": avaliar.linha_de_corte(rodada.cfg), "conta_do_juiz": conta,
                           "candidatos": sorted([*ficam, *lista], key=lambda c: c["inicio"]), "sinais": pontos})  # fmt: skip
    cortes = [{**c["corte"], **({"sugestao": c["sugestao"]} if c.get("sugestao") else {})} for c in aprovados]
    return {"versao": ct.VERSAO, "correcoes": correcoes, "cortes": cortes}


def terminou(pasta: Path):
    """Os cortes foram salvos: a proxima escolha nao reaproveita as respostas desta, e cada sugestao da serie avaliada
    fica anotada (nao e avaliada de novo)."""
    pasta = Path(pasta)
    for arq in (CONVERSA, CONVERSA_SUGESTOES):
        fechar(pasta / "analise" / arq)
    avaliadas = {c["sugestao"]: c for c in guardados(pasta).get("candidatos") or [] if c.get("sugestao")}
    sugestoes, mudou = ct.ler_sugeridos(pasta), False
    for s in sugestoes:
        c = avaliadas.get(f"serie:{s.get('id')}")
        if c and not s.get("situacao"):
            s["situacao"], s["motivo"] = c["situacao"], c.get("por_que_nao") or c.get("motivo") or ""
            mudou = True
    if mudou:
        gravar_json(pasta / "analise" / ct.ARQ_SUGERIDOS, {"versao": 1, "sugestoes": sugestoes})
