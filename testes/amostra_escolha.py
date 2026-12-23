# Lives INVENTADAS e um Claude de mentira, para testar e medir a escolha dos Shorts sem usar live de verdade.
#   - ler_live / montar: le testes/amostras_escolha/live_*.txt (o formato esta no topo delas) e cria um projeto de Shorts
#     como o Studio faria depois de transcrever e ouvir a live. O que foi plantado (momentos bons e armadilhas) vem junto.
#   - falado: um projeto pequeno a partir de [(segundo, "fala")], para os testes rapidos.
#   - ClaudeFalso: responde a cada passo da escolha (leitura, nota, juiz e textos) com base numa lista de lances. Usado
#     nos testes rapidos e nos de ponta a ponta (la ele roda dentro do programa "instalado").
# Quem mede com o Claude de verdade e o testes/medir_escolha.py.
import json
import random
import re
from pathlib import Path

PASTA = Path(__file__).resolve().parent / "amostras_escolha"
POR_LETRA, POR_PALAVRA = 0.055, 0.12  # segundos: da umas 2,5 palavras por segundo
_PECA = re.compile(r"<(\w+)(?: ([\d.]+))?>|(\S+)")


def _hora(t: float) -> str:
    return f"{int(t) // 3600:02d}:{int(t) // 60 % 60:02d}:{int(t) % 60:02d}"


def _segundos(texto: str) -> float:
    total = 0.0
    for parte in str(texto).split(":"):
        total = total * 60 + float(parte)
    return total


# ------------------------------------------------------------------ as lives inventadas
def ler_live(nome: str) -> dict:
    """{"nome", "duracao", "falas" (segmentos como os do Whisper), "eventos", "marcas", "plantados"}. plantados =
    [{"nome", "bom", "inicio", "fim", "virada"}]. nome = "live_a" ou o caminho de outro .txt no mesmo formato."""
    arq = Path(nome) if str(nome).endswith(".txt") else PASTA / f"{nome}.txt"
    falas, eventos, marcas, plantados, t, aberto = [], [], [], [], 0.0, None
    for linha in arq.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("# "):
            continue
        if linha == "#fim":
            aberto["fim"] = t
            plantados.append(aberto)
            aberto = None
            continue
        if linha.startswith("#"):
            tipo, qual = linha[1:].split(" ", 1)
            aberto = {"nome": qual, "bom": tipo == "bom", "inicio": None, "virada": None}
            continue
        if linha.startswith("@marca"):
            marcas.append({"t": round(t + 3, 2), "tipo": linha.split(" ", 1)[1], "texto": "", "origem": "arquivo"})
            continue
        t += 0.5
        virada = False
        while linha[0] in "*>(":  # os sinais do comeco da linha, em qualquer ordem
            if linha[0] == "(":
                pausa, linha = linha[1:].split(")", 1)
                t += float(pausa)
            else:
                virada = virada or linha[0] == "*"
                linha = linha[1:]
            linha = linha.strip()
        comeco, palavras = t, []
        for tipo, dura, palavra in _PECA.findall(linha):
            if tipo:
                dura = float(dura or 1)
                eventos.append(
                    {"tipo": tipo, "inicio": round(t + 0.1, 2), "fim": round(t + 0.1 + dura, 2), "forca": 0.8}
                )
                t += 0.1 + 0.6 * dura  # quem fala costuma voltar antes de a risada acabar
                continue
            fim = t + POR_PALAVRA + POR_LETRA * len(palavra)
            palavras.append({"i": round(t, 2), "f": round(fim, 2), "p": palavra, "c": 0.9})
            t = fim + 0.02
        if aberto and aberto["inicio"] is None:
            aberto["inicio"] = comeco
        if aberto and virada:
            aberto["virada"] = palavras[0]["i"] if palavras else comeco
        if palavras:
            falas.append({"inicio": palavras[0]["i"], "fim": palavras[-1]["f"], "palavras": palavras,
                          "texto": " ".join(p["p"] for p in palavras)})  # fmt: skip
    return {"nome": arq.stem, "duracao": round(t + 5, 2), "falas": falas, "eventos": eventos, "marcas": marcas,
            "plantados": plantados}  # fmt: skip


def com_erros_do_detector(eventos: list, duracao: float, semente: int = 7) -> list:
    """O detector de verdade erra: aqui ele perde 1 em cada 5 sons e inventa um a cada 4 minutos."""
    sorteio = random.Random(semente)
    out = [e for e in eventos if sorteio.random() > 0.2]
    for _ in range(int(duracao // 240)):
        a = sorteio.uniform(30, duracao - 30)
        out.append({"tipo": sorteio.choice(["risada", "grito", "risada"]), "inicio": round(a, 2),
                    "fim": round(a + sorteio.uniform(0.8, 2.5), 2), "forca": round(sorteio.uniform(0.4, 0.8), 2)})  # fmt: skip
    return sorted(out, key=lambda e: e["inicio"])


def montar(pasta: Path, live: dict, jogo: str = "", erros: bool = True) -> Path:
    """O projeto de Shorts desta live (sem o video: ninguem olha a tela)."""
    eventos = com_erros_do_detector(live["eventos"], live["duracao"]) if erros else live["eventos"]
    return gravar_projeto(pasta, live["falas"], live["duracao"], eventos, live["marcas"], jogo)


# ------------------------------------------------------------------ projetos
def falado(pasta: Path, frases: list, duracao: float = 0, eventos=(), marcas=(), jogo: str = "", video=None) -> Path:
    """Projeto pequeno: cada palavra das frases [(segundo, "texto")] leva 0,3 s, com 0,05 s entre elas."""
    falas = []
    for t, texto in frases:
        palavras = [{"i": round(t + 0.35 * k, 2), "f": round(t + 0.35 * k + 0.3, 2), "p": p}
                    for k, p in enumerate(texto.split())]  # fmt: skip
        falas.append({"inicio": palavras[0]["i"], "fim": palavras[-1]["f"], "texto": texto, "palavras": palavras})
    return gravar_projeto(pasta, falas, duracao or falas[-1]["fim"] + 5, eventos, marcas, jogo, video)


def gravar_projeto(pasta: Path, falas: list, duracao: float, eventos=(), marcas=(), jogo: str = "", video=None) -> Path:
    pasta = Path(pasta)
    (pasta / "prontos").mkdir(parents=True, exist_ok=True)
    (pasta / "analise").mkdir(exist_ok=True)
    projeto = {"duracao": duracao, **({"jogo": jogo} if jogo else {}), **({"video": str(video)} if video else {})}
    _json(pasta / "projeto.json", projeto)
    _json(pasta / "transcricao.json", {"segmentos": falas})
    linhas = [f"[{_hora(f['inicio'])}-{_hora(f['fim'])}] {f['texto']}" for f in falas]
    (pasta / "transcricao_para_claude.txt").write_text(
        f"VIDEO: {pasta.name}.mp4\nDURACAO: {_hora(duracao)}\nFormato: [inicio-fim] fala\n\n"
        + "\n".join(linhas)
        + "\n",
        encoding="utf-8",
    )
    gravar_eventos(pasta, eventos, video)
    if marcas:
        _json(pasta / "analise" / "marcas.json", {"marcas": list(marcas)})
    return pasta


def gravar_eventos(pasta: Path, eventos, video=None):
    """O eventos.json como o detector de sons deixaria (com a assinatura do video, se houver)."""
    from autoedit import base
    from autoedit import eventos as detector

    topo = {"versao": detector.VERSAO, **({"assinatura": base.assinatura(Path(video))} if video else {})}
    (Path(pasta) / "analise").mkdir(parents=True, exist_ok=True)
    _json(Path(pasta) / "analise" / detector.ARQ_EVENTOS, {**topo, "eventos": [
        {"classe": e["tipo"], "sinais": [], "forca": 0.8, **e} for e in eventos]})  # fmt: skip


def _json(arq: Path, dados):
    arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------ o Claude de mentira
CRITERIOS = ("virada", "entende", "prende", "reacao", "celular")


def lance(inicio, fim, virada, prova, pontos=8, **mais) -> dict:
    """Um lance que o ClaudeFalso conhece. pontos = de 0 a 10 (igual em todos os criterios, ou um dicionario). Em mais:
    titulo, vetos, so_lendo (nenhum sinal apontou), manda (o juiz: "sim", "talvez" ou "nao"; ou uma lista, uma resposta
    para cada vez), graca (quem ganha a comparacao)."""
    return {"inicio": inicio, "fim": fim, "virada": virada, "prova": prova, "pontos": pontos, "titulo": f"Lance {inicio}",
            "vetos": [], "so_lendo": False, "manda": "sim", "explicacao_s": 2, **mais}  # fmt: skip


class ClaudeFalso:
    """Responde como o Claude em cada passo. pedidos = [(passo, texto)] do que foi perguntado."""

    def __init__(self, lances: list, primeiro_sempre: bool = False, quebrar=None):
        self.lances, self.primeiro_sempre = lances, primeiro_sempre
        self.pedidos, self.quebrar = [], quebrar  # quebrar(passo, quantos ja foram) -> True = "caiu a internet"

    def passos(self) -> list:
        return [p for p, _ in self.pedidos]

    def pedir_json(self, pedido, validar, cancelar, avisar=None, modelo="", ler_pasta=None):
        """No lugar do claude_local.pedir_json: confere a resposta do mesmo jeito (duas vezes com erro = ErroClaude)."""
        from nucleo.claude_local import ErroClaude

        dados = self.responder(pedido)
        erros = validar(dados)
        if erros and (erros := validar(dados)):
            raise ErroClaude("; ".join(erros))
        return json.loads(json.dumps(dados))

    def rodar_claude(self, pedido, cancelar, modelo="", **k) -> str:
        """No lugar do claude_local.rodar_claude (o texto cru da resposta)."""
        return json.dumps(self.responder(pedido), ensure_ascii=False)

    def responder(self, pedido: str) -> dict:
        passo = next((p for p, chave in (("leitura", '"dos_sinais"'), ("nota", '"avaliacoes"'), ("juiz", '"mandaria"'),
                                         ("textos", '"textos"')) if chave in pedido), None)  # fmt: skip
        assert passo, "pedido que o Claude falso nao conhece: " + pedido[:200]
        self.pedidos.append((passo, pedido))
        if self.quebrar and self.quebrar(passo, self.passos().count(passo)):
            from nucleo.claude_local import ErroClaude

            raise ErroClaude("caiu a internet")
        return getattr(self, "_" + passo)(pedido)

    def _leitura(self, pedido: str) -> dict:
        fala = pedido.split("=== TRANSCRIÇÃO", 1)[1]
        horas = [_segundos(h) for h in re.findall(r"^\[([\d:]+)-", fala, re.M)]
        pontos = [(p, _segundos(h)) for p, h in re.findall(r"^(P\d+) \[([\d:]+)\]", pedido, re.M)]
        r = {"dos_sinais": [], "so_lendo": []}
        for x in self.lances:
            if not horas or not min(horas) <= x["virada"] <= max(horas) + 30:
                continue
            item = {"inicio": x["inicio"], "fim": x["fim"], "virada": x["virada"], "titulo": x["titulo"], "por_que": "ri",
                    "forca": x.get("forca", 3)}  # fmt: skip
            if not x["so_lendo"]:
                item["pontos"] = [p for p, t in pontos if x["inicio"] - 5 <= t <= x["fim"] + 10]
            r["so_lendo" if x["so_lendo"] else "dos_sinais"].append(item)
        return r

    def _lance_de(self, inicio: float, fim: float) -> dict | None:
        junto = {k: min(fim, x["fim"]) - max(inicio, x["inicio"]) for k, x in enumerate(self.lances)}
        melhor = max(junto, key=junto.get, default=None)
        return self.lances[melhor] if melhor is not None and junto[melhor] > 0 else None

    def _nota(self, pedido: str) -> dict:
        out = []
        for id_, a, fala, b in re.findall(
            r"===== (C\d+) =====.*?>>> COMEÇA O TRECHO \(([\d:.]+)\)[^\n]*\n(.*?)<<< TERMINA O TRECHO \(([\d:.]+)\)",
            pedido,
            re.S,
        ):
            x = self._lance_de(_segundos(a), _segundos(b))
            if x is None:  # trecho que ninguem planejou: uma conversa qualquer
                ditas = re.sub(r"\[[^\]]*\]", " ", fala).split()
                x = lance(_segundos(a), _segundos(b), _segundos(a) + 5, " ".join(ditas[:4]), 2)
            pontos = x["pontos"] if isinstance(x["pontos"], dict) else dict.fromkeys(CRITERIOS, x["pontos"])
            out.append({"id": id_, "inicio": x["inicio"], "fim": x["fim"], "virada": x["virada"], "pontos": pontos,
                        "explicacao_s": x["explicacao_s"], "prova": x["prova"], "vetos": x["vetos"], "motivo": "ri"})  # fmt: skip
        return {"avaliacoes": out}

    def _juiz(self, pedido: str) -> dict:
        quem = {}
        for nome, fala in re.findall(r"^===== ([TV]\d+) =====\n(.*?)(?=^=====|\Z)", pedido, re.S | re.M):
            limpa = re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", " ", fala))
            quem[nome] = next((x for x in self.lances if x["prova"] in limpa or x["prova"] in fala), None)

        def graca(nome):
            x = quem.get(nome) or {}
            p = x.get("pontos") or 0
            return x.get("graca", sum(p.values()) if isinstance(p, dict) else 5 * p)

        pares = []
        for k, a, b in re.findall(r"^par (\d+): (\w+) ou (\w+)$", pedido, re.M):
            melhor = a if self.primeiro_sempre or graca(a) > graca(b) else b if graca(b) > graca(a) else "empate"
            pares.append({"par": int(k), "melhor": melhor, "por_que": "ri mais"})

        def manda(x):
            m = (x or {}).get("manda", "sim")
            return m if isinstance(m, str) else m[(self.passos().count("juiz") - 1) % len(m)]

        return {"pares": pares, "trechos": [{"id": n, "mandaria": manda(x), "por_que": "ri"} for n, x in quem.items()]}

    def _textos(self, pedido: str) -> dict:
        out = []
        for id_, a, b in re.findall(r"^===== (C\d+) =====\nCorte: ([\d:.]+) a ([\d:.]+)\.", pedido, re.M):
            x = self._lance_de(_segundos(a), _segundos(b))
            out.append({"id": id_, "titulo": x["titulo"], "youtube_titulo": x["titulo"], "youtube_descricao":
                        "Olha no que deu.\n\n▶ Vídeo completo: {link}\n\n#JogoInventado #coop", "tags": ["jogo"],
                        "legenda": "tudo o que foi dito", "clima": "engracado", "motivo": "ri", "texto_tela":
                        "ele tinha um plano", "abertura": None, "enquadramento": "reacao", "sons": [],
                        "efeitos_video": [], **(x.get("textos") or {})})  # fmt: skip
        return {"correcoes": {"errada": "certa"}, "textos": out}
