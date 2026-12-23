# MOTOR da interface nova (telas em HTML, abertas pelo pywebview: plano em docs/INTERFACE_NOVA.md).
# Um servidorzinho SO DESTE PC (endereco 127.0.0.1, porta escolhida na hora) que entrega as telas (pasta web/) e os
# dados dos projetos, usando o mesmo codigo do resto do Studio: a conta do que sai e do que acelera e a do
# autoedit/trechos.py, as versoes vem do autoedit/versoes.py e a gravacao e a do editor/arquivos.py (GravadorLongo).
#
# Grava SO quando voce aperta "Salvar edicao" (POST /api/salvar): o edicao.json de antes vira edicao.anterior.json,
# como no editor antigo. Le so projetos da pasta de trabalho (nada de caminho de fora).
import json
import mimetypes
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from autoedit import trechos as tr
from nucleo.comum import PASTA_SHORTS, ler_json, ler_tempo, nome_de_pasta
from nucleo.registro import registrar
from shorts.cortes import ja_escolheu, ler_cortes
from versao import VERSAO

PASTA_WEB = Path(__file__).resolve().parent / "web"
DESLIGAR_SEM_SINAL = 25  # segundos sem nenhum pedido da tela (depois do primeiro) = a janela fechou
NOME_OK = re.compile(r"^folha_\d{3}\.png$")

_estado = {"ultimo_pedido": None}
_protegidos = {}  # {"qual", "faixas"}: a ultima conta de protegidos()


# ------------------------------------------------------------------ projetos
def pasta_de(nome: str) -> Path | None:
    """A pasta do projeto, conferindo que o nome nao sai da pasta de trabalho (nada de "..")."""
    if not nome_de_pasta(nome):
        return None
    pasta = PASTA_SHORTS / nome
    return pasta if (pasta / "projeto.json").exists() else None


def _resumo(pasta: Path) -> dict:
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    edicao = ler_json(pasta / "edicao.json", {}) or {}
    analise = pasta / "analise"
    prontos = pasta / "prontos"
    shorts = len(list(prontos.glob("*.mp4"))) if prontos.exists() else 0
    cortes = ler_cortes(pasta, gravar_migracao=False) or {}
    etapas = {
        "transcrito": (pasta / "transcricao.json").exists(),
        # so sugestoes da serie esperando a nota ainda nao sao cortes escolhidos
        "cortes": bool(cortes.get("cortes") and ja_escolheu(cortes)) or bool(edicao.get("trechos") or edicao.get("remover")),
        "shorts": shorts > 0,
        "publicado": bool(projeto.get("episodio_publicado")),
    }
    return {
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
                    out.append(_resumo(pasta))
                except OSError:
                    continue
    out.sort(key=lambda p: p["modificado"], reverse=True)
    return out


def protegidos(dados: dict, pasta: Path) -> list:
    """[(a, b)] que sugestao automatica nao corta: a introducao e o que o Claude mandou manter, com as pontas na pausa, como na
    geracao. A tela pede a conta a cada mudanca: a ultima resposta fica guardada (a transcricao de 9 h demora para abrir)."""
    from videos_longos.pedido_edicao import carregar_palavras, protegidos_da_edicao

    arq = pasta / "transcricao.json"
    qual = json.dumps([str(pasta), arq.stat().st_mtime_ns if arq.exists() else 0,
                       *(dados.get(k) for k in ("versao_edicao", "introducao", "manter"))])  # fmt: skip
    if _protegidos.get("qual") != qual:
        em_volta = protegidos_da_edicao(dados)
        _protegidos.update(qual=qual, faixas=em_volta and protegidos_da_edicao(dados, carregar_palavras(pasta)))
    return _protegidos["faixas"]


def resolver(trechos_crus: list, duracao: float, prot: list, do_claude: list = ()) -> dict:
    """A conta do Studio (autoedit/trechos.py): o que sai, o que acelera e quanto o video fica. do_claude = [(a, b)] dos
    cortes da edicao do Claude: eles nao sao trechos do editor, mas tambem saem do episodio."""
    lista = tr.normalizar(trechos_crus, duracao)
    res = tr.com_cortes(tr.resolver(lista, duracao, prot), do_claude)
    return {
        "trechos": lista,
        "resultado": [{"inicio": a, "fim": b, "acao": acao, "velocidade": v} for a, b, acao, v in res],
        "duracao_final": tr.MapaTempo(res).final(duracao),
    }


def _duracao(pasta: Path) -> float:
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    analise = ler_json(pasta / "analise" / "analise.json", {}) or {}
    return float(projeto.get("duracao") or analise.get("duracao") or 0)


def dados_editor(pasta: Path) -> dict:
    from editor.arquivos import ler_edicao_longo, saem_pelo_claude

    dados = ler_edicao_longo(pasta)
    analise = pasta / "analise"
    duracao = _duracao(pasta)
    som = ler_json(analise / "som.json", {}) or {}
    mini = ler_json(analise / "miniaturas" / "miniaturas.json", {}) or {}
    prot = protegidos(dados, pasta)
    capitulos = []
    for c in dados.get("capitulos") or []:
        try:
            capitulos.append({"tempo": ler_tempo(c.get("tempo", c.get("inicio"))), "texto": c.get("titulo", "")})
        except (TypeError, ValueError):
            continue
    marcadores = [m for m in dados.get("marcadores") or [] if isinstance(m, dict) and "tempo" in m]
    do_claude = saem_pelo_claude(dados)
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
        "cortes_do_claude": {"n": len(do_claude), "segundos": sum(b - a for a, b in do_claude)},
        **resolver(dados.get("trechos") or [], duracao, prot, do_claude),
    }


def versoes(pasta: Path) -> list:
    """Padrao / Enxuto / Bem enxuto / Melhores / Resumao, com quanto cada uma dura (a mesma conta do editor)."""
    from autoedit import versoes as vs
    from editor.arquivos import ler_edicao_longo, saem_pelo_claude

    dados = ler_edicao_longo(pasta)
    out = []
    for chave, (sugestoes, dur) in vs.todas(
        pasta, _duracao(pasta), protegidos(dados, pasta), do_claude=saem_pelo_claude(dados)
    ).items():
        out.append({"chave": chave, "nome": vs.NOMES[chave], "duracao_final": dur, "sugestoes": sugestoes})
    return out


class _EstadoParaGravar:
    """O pouco que o GravadorLongo precisa do "estado" do editor antigo (editor/estado.py)."""

    def __init__(self, trechos: list, marcadores: list, introducao):
        self.trechos, self.marcadores, self.introducao = trechos, marcadores, introducao
        self.mudou_desde_salvar = True

    def para_dict(self) -> dict:
        return {"trechos": self.trechos, "marcadores": self.marcadores, "introducao": self.introducao}


_gravadores = {}  # um por projeto: a copia edicao.anterior.json e feita so na 1a gravacao de cada vez que abre


def salvar(pasta: Path, trechos: list, marcadores: list, versao: str | None) -> dict:
    """Grava os trechos e marcadores no edicao.json (o resto do arquivo, como capitulos e o "remover" do Claude,
    fica como estava). Devolve a conta nova (para a tela conferir que gravou o mesmo que mostra)."""
    from editor.arquivos import GravadorLongo, ler_edicao_longo, saem_pelo_claude
    from videos_longos.pedido_edicao import gravar_edicao, para_interno

    duracao = _duracao(pasta)
    atual = ler_edicao_longo(pasta)
    lista = tr.normalizar(trechos, duracao)
    marcas = [
        {"tempo": round(float(m["tempo"]), 3), "tipo": str(m.get("tipo") or "nota"), "texto": str(m.get("texto") or "")}
        for m in marcadores or []
        if isinstance(m, dict) and "tempo" in m and m.get("tipo") != "capitulo_claude"
    ]
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    video = Path(projeto["video"]) if projeto.get("video") else None
    gravador = _gravadores.setdefault(str(pasta), GravadorLongo(pasta))
    gravador.gravar(_EstadoParaGravar(lista, marcas, atual.get("introducao")), bool(atual.get("serie")), None, video)
    if versao:
        arq = pasta / "edicao.json"
        dados = para_interno(ler_edicao_longo(pasta))
        dados["versao_edicao"] = versao
        gravar_edicao(arq, dados)
    registrar(f"interface nova: edição salva em {pasta.name} ({len(lista)} trechos)")
    return resolver(lista, duracao, protegidos(atual, pasta), saem_pelo_claude(atual))


# ------------------------------------------------------------------ servidor
class Pedido(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # sem poluir o log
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
        if arq.suffix == ".js":
            tipo = "text/javascript"  # o Windows as vezes diz outra coisa para .js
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

    def _de_fora(self) -> bool:
        """Este pedido veio de um site aberto no navegador, e nao das telas do Studio? O motor so escuta este PC, mas
        qualquer pagina aberta no navegador tambem "esta" neste PC, e podia apertar os botoes do Studio (gerar, publicar,
        apagar) sem ninguem ver. O navegador sempre diz de onde o pedido vem; as telas e os outros programas do Studio
        passam. Vale tambem para o site que usa um endereco proprio apontando para ca (por isso confere o Host)."""
        porta = self.server.server_address[1]
        casa = {f"127.0.0.1:{porta}", f"localhost:{porta}"}
        if (self.headers.get("Host") or "") not in casa:
            return True
        if not self.path.startswith(("/api/", "/midia/")):
            return False  # so as telas (HTML, CSS, JS): nao mostram nem mudam nada sozinhas
        origem, de_onde = self.headers.get("Origin"), self.headers.get("Sec-Fetch-Site")
        return (origem is not None and origem not in {f"http://{c}" for c in casa}) or (
            de_onde is not None and de_onde not in ("same-origin", "none"))  # fmt: skip

    def _recusar(self):
        self.close_connection = True  # o corpo do pedido nao foi lido: a conversa acaba aqui
        return self._json({"erro": "pedido de fora do Studio"}, 403)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if self._de_fora():
            return self._recusar()
        _estado["ultimo_pedido"] = time.monotonic()
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        caminho = url.path
        try:
            if caminho == "/api/ping":
                return self._json({"ok": True})
            if caminho == "/api/info":
                return self._json({"versao": VERSAO, "pasta_trabalho": str(PASTA_SHORTS.parent)})
            if caminho == "/api/projetos":
                return self._json({"projetos": listar_projetos()})
            if caminho == "/api/inicio":
                from interface_web import acoes
                from interface_web.inicio import dados_inicio

                acoes.atualizar_rodando()
                return self._json(dados_inicio())
            if caminho == "/api/lista":  # telas Shorts e Videos longos (interface_web/dados.py)
                from interface_web import dados

                return self._json({"projetos": dados.lista(q.get("tipo", "shorts"))})
            if caminho == "/api/tarefas":  # o que esta rodando (interface_web/acoes.py)
                from interface_web import acoes

                return self._json({"tarefas": acoes.tarefas()})
            if caminho == "/api/tarefa":
                from interface_web import acoes

                return self._json(acoes.detalhes(q.get("id", "")))
            if caminho == "/midia/arq":  # um video ou imagem da pasta de trabalho (assistir na propria tela)
                from interface_web.acoes import _arquivo_permitido

                arq = _arquivo_permitido(q.get("c", ""))
                return self._arquivo(arq) if arq else self._json({"erro": "não achei"}, 404)
            if caminho == "/midia/mini":  # um quadro do video (miniatura), feito na primeira vez
                from interface_web.acoes import _arquivo_permitido
                from nucleo.miniatura import gerar_miniatura_do_video, miniatura_do_video

                arq = _arquivo_permitido(q.get("c", ""))
                if arq is None:
                    return self._json({"erro": "não achei"}, 404)
                largura, altura = int(q.get("l", 192)), int(q.get("a", 108))
                segundo = float(q["s"]) if q.get("s") else None
                mini = miniatura_do_video(arq, largura, altura, segundo) or gerar_miniatura_do_video(
                    arq, largura, altura, segundo)
                return self._arquivo(Path(mini)) if mini else self._json({"erro": "sem imagem"}, 404)
            pasta = pasta_de(q.get("p", ""))
            if caminho.startswith(("/api/", "/midia/")) and pasta is None:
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
                if not capa.exists():
                    capa = pasta / "analise" / "miniaturas" / "folha_001.png"
                if not capa.exists():  # sem capa nem analise: um quadro do video original (feito uma vez so)
                    from interface_web.acoes import video_do_projeto
                    from nucleo.miniatura import gerar_miniatura_do_video, primeiro_momento

                    video, segundo = video_do_projeto(pasta), None
                    if not video:  # serie e retrospectiva: o momento que abre o video
                        video, segundo = primeiro_momento(pasta)
                    if video:
                        capa = Path(gerar_miniatura_do_video(video, 192, 108, segundo) or capa)
                return self._arquivo(capa)
            # telas (HTML, CSS, JS)
            arq = (PASTA_WEB / (caminho.lstrip("/") or "index.html")).resolve()
            if PASTA_WEB.resolve() not in arq.parents:
                return self._json({"erro": "fora da pasta"}, 403)
            return self._arquivo(arq, cache=False)
        except Exception as e:
            registrar("interface nova: erro ao responder", e)
            return self._json({"erro": str(e)}, 500)

    def do_POST(self):
        if self._de_fora():
            return self._recusar()
        _estado["ultimo_pedido"] = time.monotonic()
        url = urlparse(self.path)
        tamanho = int(self.headers.get("Content-Length") or 0)
        try:
            corpo = json.loads(self.rfile.read(tamanho) or b"{}")
        except ValueError:
            return self._json({"erro": "pedido inválido"}, 400)
        if url.path == "/api/acao":  # um botao das telas novas (interface_web/acoes.py)
            from interface_web import acoes

            try:
                return self._json(acoes.executar(str(corpo.get("acao") or ""), corpo))
            except Exception as e:
                registrar("interface nova: o botão deu erro", e)
                return self._json({"ok": False, "erro": str(e)}, 500)
        pasta = pasta_de(corpo.get("p", ""))
        if pasta is None:
            return self._json({"erro": "projeto não encontrado"}, 404)
        try:
            if url.path == "/api/resolver":
                from editor.arquivos import ler_edicao_longo, saem_pelo_claude

                atual = ler_edicao_longo(pasta)
                prot, saem = protegidos(atual, pasta), saem_pelo_claude(atual)
                return self._json(resolver(corpo.get("trechos") or [], _duracao(pasta), prot, saem))
            if url.path == "/api/salvar":
                return self._json(salvar(pasta, corpo.get("trechos") or [], corpo.get("marcadores") or [],
                                         corpo.get("versao")))  # fmt: skip
            return self._json({"erro": "não existe"}, 404)
        except Exception as e:
            registrar("interface nova: erro ao gravar", e)
            return self._json({"erro": str(e)}, 500)


def _vigia(servidor):
    """Desliga o motor quando a tela some (janela fechada sem avisar)."""
    while True:
        time.sleep(3)
        ultimo = _estado["ultimo_pedido"]
        if ultimo is not None and time.monotonic() - ultimo > DESLIGAR_SEM_SINAL:
            servidor.shutdown()
            return


def iniciar(porta: int = 0, desligar_sozinho: bool = False) -> ThreadingHTTPServer:
    """Liga o motor em segundo plano (porta 0 = uma livre qualquer) e devolve o servidor.
    O endereco fica em servidor.server_address."""
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Pedido)
    servidor.daemon_threads = True
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    if desligar_sozinho:
        threading.Thread(target=_vigia, args=(servidor,), daemon=True).start()
    return servidor
