# MOTOR dos prototipos da interface nova: um servidorzinho local (so neste PC, endereco 127.0.0.1) que entrega
# as telas em HTML (pasta prototipos/web) e os dados dos projetos, usando o codigo DE VERDADE do Studio (app/).
# A moldura (pywebview, a escolhida; na 1.17.0 tambem houve Electron e Tauri para comparar) so abre uma janela
# apontando para ele. Plano da troca da interface: docs/INTERFACE_NOVA.md.
#
# SO LE: nada aqui grava nos seus projetos. O que voce mexe no editor do prototipo fica so na memoria.
# Ele se desliga sozinho quando a janela fecha (a tela manda um "estou aqui" a cada 5 s).
#
# Uso: python prototipos/motor/servidor.py [--porta 47615] [--sem-desligar]
import json
import mimetypes
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

RAIZ = Path(__file__).resolve().parents[2]  # pasta do GitHub
sys.path.insert(0, str(RAIZ / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import demo  # noqa: E402

from autoedit import trechos as tr  # noqa: E402
from nucleo.comum import PASTA_SHORTS, ler_json, ler_tempo  # noqa: E402
from versao import VERSAO  # noqa: E402

PORTA_PADRAO = 47615
PASTA_WEB = RAIZ / "prototipos" / "web"
DESLIGAR_SEM_SINAL = 25  # segundos sem nenhum pedido da tela (depois do primeiro) = a janela fechou
NOME_OK = re.compile(r"^folha_\d{3}\.png$")

_estado = {"ultimo_pedido": None, "demo": "parada", "demo_erro": ""}


# ------------------------------------------------------------------ projetos
def pasta_de(origem: str, nome: str) -> Path | None:
    """A pasta do projeto, conferindo que o nome nao sai da pasta (nada de "..")."""
    base = demo.pasta_projeto_demo().parent if origem == "demo" else PASTA_SHORTS
    if not nome or "/" in nome or "\\" in nome or nome.startswith("."):
        return None
    pasta = base / nome
    return pasta if (pasta / "projeto.json").exists() else None


def _resumo(origem: str, pasta: Path) -> dict:
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    edicao = ler_json(pasta / "edicao.json", {}) or {}
    analise = pasta / "analise"
    prontos = pasta / "prontos"
    shorts = len(list(prontos.glob("*.mp4"))) if prontos.exists() else 0
    cortes = ler_json(pasta / "cortes.json", {}) or {}
    etapas = {
        "transcrito": (pasta / "transcricao.json").exists(),
        "cortes": bool(cortes.get("cortes")) or bool(edicao.get("trechos") or edicao.get("remover")),
        "shorts": shorts > 0,
        "publicado": bool(projeto.get("episodio_publicado")),
    }
    return {
        "origem": origem,
        "nome": pasta.name,
        "duracao": float(projeto.get("duracao") or 0),
        "analisado": (analise / "som.json").exists() and (analise / "proxy.mp4").exists(),
        "shorts": shorts,
        "etapas": etapas,
        "modificado": max((p.stat().st_mtime for p in pasta.glob("*.json")), default=pasta.stat().st_mtime),
        # capa do cartao: a miniatura do video (imagem inteira) ou a 3a imagem da 1a folha de miniaturas da timeline
        "capa": (
            "imagem"
            if (pasta / "miniatura.png").exists()
            else "folha" if (analise / "miniaturas" / "folha_001.png").exists() else None
        ),
    }


def listar_projetos() -> list:
    out = []
    if PASTA_SHORTS.exists():
        for pasta in PASTA_SHORTS.iterdir():
            if pasta.is_dir() and (pasta / "projeto.json").exists():
                try:
                    out.append(_resumo("canal", pasta))
                except OSError:
                    continue
    out.sort(key=lambda p: p["modificado"], reverse=True)
    if demo.demo_pronta():
        out.append(_resumo("demo", demo.pasta_projeto_demo()))
    return out


def protegidos(dados: dict) -> list:
    out = []
    intro = dados.get("introducao")
    if isinstance(intro, dict):
        try:
            out.append((ler_tempo(intro["inicio"]), ler_tempo(intro["fim"])))
        except (KeyError, TypeError, ValueError):
            pass
    for m in dados.get("manter") or []:
        try:
            out.append((ler_tempo(m["inicio"]), ler_tempo(m["fim"])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def resolver(trechos_crus: list, duracao: float, prot: list) -> dict:
    """A conta DE VERDADE do Studio (autoedit/trechos.py): o que sai, o que acelera e quanto o video fica."""
    lista = tr.normalizar(trechos_crus, duracao)
    res = tr.resolver(lista, duracao, prot)
    return {
        "trechos": lista,
        "resultado": [{"inicio": a, "fim": b, "acao": acao, "velocidade": v} for a, b, acao, v in res],
        "duracao_final": tr.duracao_final(lista, duracao, prot),
    }


def dados_editor(pasta: Path) -> dict:
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    dados = ler_json(pasta / "edicao.json", {}) or {}
    analise = pasta / "analise"
    duracao = float(projeto.get("duracao") or (ler_json(analise / "analise.json", {}) or {}).get("duracao") or 0)
    som = ler_json(analise / "som.json", {}) or {}
    mini = ler_json(analise / "miniaturas" / "miniaturas.json", {}) or {}
    prot = protegidos(dados)
    capitulos = []
    for c in dados.get("capitulos") or []:
        try:
            capitulos.append({"tempo": ler_tempo(c.get("tempo", c.get("inicio"))), "texto": c.get("titulo", "")})
        except (TypeError, ValueError):
            continue
    marcadores = [m for m in dados.get("marcadores") or [] if isinstance(m, dict) and "tempo" in m]
    return {
        "nome": pasta.name,
        "duracao": duracao,
        "tem_video": (analise / "proxy.mp4").exists(),
        "onda": som.get("onda") or "",
        "onda_ms": som.get("onda_ms") or 10,
        "miniaturas": mini if mini.get("folhas") else None,
        "protegidos": [{"inicio": a, "fim": b} for a, b in prot],
        "marcadores": marcadores,
        "capitulos": capitulos,
        "versao_edicao": dados.get("versao_edicao") or "padrao",
        **resolver(dados.get("trechos") or [], duracao, prot),
    }


def versoes(pasta: Path) -> list:
    """Padrao / Enxuto / Bem enxuto / Melhores / Resumao, com quanto cada uma dura (a mesma conta do editor)."""
    from autoedit import versoes as vs

    dados = ler_json(pasta / "edicao.json", {}) or {}
    duracao = dados_editor(pasta)["duracao"]
    prot = protegidos(dados)
    out = []
    for chave, (sugestoes, dur) in vs.todas(pasta, duracao, prot).items():
        out.append({"chave": chave, "nome": vs.NOMES[chave], "duracao_final": dur, "sugestoes": sugestoes})
    return out


def preparar_demo():
    if demo.demo_pronta() or _estado["demo"] == "criando":
        _estado["demo"] = "pronta" if demo.demo_pronta() else _estado["demo"]
        return
    _estado["demo"] = "criando"
    try:
        demo.criar_demo(avisar=lambda *_: None)
        _estado["demo"] = "pronta"
    except Exception as e:  # o prototipo continua abrindo, so sem a demonstracao
        _estado["demo"], _estado["demo_erro"] = "erro", str(e)


# ------------------------------------------------------------------ servidor
class Pedido(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # sem poluir a janela
        pass

    def _json(self, dados, codigo=200):
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def _arquivo(self, arq: Path, cache=True):
        """Manda o arquivo; com "Range" manda so o pedaco pedido (e o que deixa o video pular para qualquer ponto)."""
        if not arq.is_file():
            return self._json({"erro": "não achei"}, 404)
        tamanho = arq.stat().st_size
        tipo = mimetypes.guess_type(arq.name)[0] or "application/octet-stream"
        ini, fim = 0, tamanho - 1
        faixa = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if faixa and (faixa.group(1) or faixa.group(2)):
            if faixa.group(1):
                ini = int(faixa.group(1))
                fim = min(int(faixa.group(2)), tamanho - 1) if faixa.group(2) else tamanho - 1
            else:
                ini = max(0, tamanho - int(faixa.group(2)))
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {ini}-{fim}/{tamanho}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", tipo + ("; charset=utf-8" if tipo.startswith("text/") else ""))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(fim - ini + 1))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(arq, "rb") as f:
            f.seek(ini)
            falta = fim - ini + 1
            try:
                while falta > 0:
                    bloco = f.read(min(1024 * 1024, falta))
                    if not bloco:
                        break
                    self.wfile.write(bloco)
                    falta -= len(bloco)
            except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
                pass  # o player pulou para outro ponto e largou este pedaco: normal

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        _estado["ultimo_pedido"] = time.monotonic()
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        caminho = url.path
        try:
            if caminho == "/api/ping":
                return self._json({"ok": True})
            if caminho == "/api/info":
                return self._json({"versao": VERSAO, "demo": _estado["demo"], "demo_erro": _estado["demo_erro"],
                                   "pasta_trabalho": str(PASTA_SHORTS.parent)})  # fmt: skip
            if caminho == "/api/projetos":
                return self._json({"projetos": listar_projetos(), "demo": _estado["demo"]})
            pasta = pasta_de(q.get("o", ""), q.get("p", ""))
            if caminho.startswith(("/api/editor", "/api/versoes", "/midia/")) and pasta is None:
                return self._json({"erro": "projeto não encontrado"}, 404)
            if caminho == "/api/editor":
                return self._json(dados_editor(pasta))
            if caminho == "/api/versoes":
                return self._json({"versoes": versoes(pasta)})
            if caminho == "/midia/video":
                return self._arquivo(pasta / "analise" / "proxy.mp4")
            if caminho == "/midia/folha":
                nome = q.get("f", "")
                if not NOME_OK.match(nome):
                    return self._json({"erro": "nome inválido"}, 400)
                return self._arquivo(pasta / "analise" / "miniaturas" / nome)
            if caminho == "/midia/capa":
                capa = pasta / "miniatura.png"
                return self._arquivo(capa if capa.exists() else pasta / "analise" / "miniaturas" / "folha_001.png")
            # telas (HTML, CSS, JS)
            arq = (PASTA_WEB / (caminho.lstrip("/") or "index.html")).resolve()
            if PASTA_WEB.resolve() not in arq.parents and arq != PASTA_WEB.resolve():
                return self._json({"erro": "fora da pasta"}, 403)
            return self._arquivo(arq, cache=False)
        except Exception as e:
            return self._json({"erro": str(e)}, 500)

    def do_POST(self):
        _estado["ultimo_pedido"] = time.monotonic()
        url = urlparse(self.path)
        tamanho = int(self.headers.get("Content-Length") or 0)
        try:
            corpo = json.loads(self.rfile.read(tamanho) or b"{}")
        except ValueError:
            return self._json({"erro": "pedido inválido"}, 400)
        try:
            if url.path == "/api/resolver":
                pasta = pasta_de(corpo.get("o", ""), corpo.get("p", ""))
                if pasta is None:
                    return self._json({"erro": "projeto não encontrado"}, 404)
                info = dados_editor(pasta)
                prot = [(p["inicio"], p["fim"]) for p in info["protegidos"]]
                return self._json(resolver(corpo.get("trechos") or [], info["duracao"], prot))
            return self._json({"erro": "não existe"}, 404)
        except Exception as e:
            return self._json({"erro": str(e)}, 500)


def _vigia(servidor):
    """Desliga o motor quando a tela some (janela fechada)."""
    while True:
        time.sleep(3)
        ultimo = _estado["ultimo_pedido"]
        if ultimo is not None and time.monotonic() - ultimo > DESLIGAR_SEM_SINAL:
            servidor.shutdown()
            return


def iniciar(porta: int = PORTA_PADRAO, desligar_sozinho: bool = True) -> ThreadingHTTPServer:
    """Liga o motor (em segundo plano) e devolve o servidor. Usado pelo pywebview, que roda tudo num processo so."""
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Pedido)
    servidor.daemon_threads = True
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    threading.Thread(target=preparar_demo, daemon=True).start()
    if desligar_sozinho:
        threading.Thread(target=_vigia, args=(servidor,), daemon=True).start()
    return servidor


def main():
    args = sys.argv[1:]
    porta = int(args[args.index("--porta") + 1]) if "--porta" in args else PORTA_PADRAO
    try:
        servidor = ThreadingHTTPServer(("127.0.0.1", porta), Pedido)
    except OSError:
        print(f"A porta {porta} já está em uso (o motor já está ligado?).")
        return
    servidor.daemon_threads = True
    threading.Thread(target=preparar_demo, daemon=True).start()
    if "--sem-desligar" not in args:
        threading.Thread(target=_vigia, args=(servidor,), daemon=True).start()
    print(f"Motor ligado em http://127.0.0.1:{porta}/", flush=True)
    servidor.serve_forever()


if __name__ == "__main__":
    main()
