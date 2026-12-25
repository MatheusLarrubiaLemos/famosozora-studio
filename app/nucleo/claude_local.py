# Pedir ao Claude com um clique, sem copiar e colar: usa o Claude Code instalado no PC no modo sem janela
# ("claude -p"), com a sua assinatura. Manda o pedido + a transcricao e recebe o JSON de volta.
# - Live grande demais para um pedido so: divide a transcricao em partes e junta as respostas.
# - Erro de rede (ou o Claude Code falhou): tenta de novo sozinho, ate 3 vezes.
# - Login do Claude Code vencido (ou nunca feito) ou limite do plano: para na hora, sem tentar de novo, e explica.
# - Gastar pouco: cada pedido vai "enxuto" (ENXUTO), a transcricao vai compacta (compactar) e o conserto de um JSON nao
#   manda a transcricao de novo (conserto=True). O gasto de verdade fica em GASTO (gasto_txt).
# - JSON quebrado ou com tempos errados: pede de novo UMA vez, explicando o erro; se vier errado de novo, avisa.
# - Da para cancelar a qualquer momento (o processo do Claude e fechado).
# - Live dividida em partes: as partes sao pedidas AO MESMO TEMPO (2 por padrao; "claude_pedidos_simultaneos"
#   no config.json; 1 = uma de cada vez). Se uma parte der erro, as outras param.
import json
import os
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from nucleo.comum import DADOS_APP, ler_tempo
from publicacao import claude_pc

TENTATIVAS = 3
ESPERA_ENTRE_TENTATIVAS = (5, 20)  # segundos antes da 2a e da 3a tentativa
LIMITE_PARTE = 250_000  # caracteres de transcricao por pedido (uma live de ~3 h cabe num pedido so)
TEMPO_MAXIMO = 30 * 60  # um pedido nao pode passar de 30 minutos
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SIMULTANEOS = 2  # partes pedidas ao Claude ao mesmo tempo (padrao)
# sem isto cada pedido carrega as instrucoes de programador do Claude Code, os conectores, os plugins e as skills do dono:
# ~7.800 tokens medidos num PC sem nada instalado, contra ~1.250 assim
ENXUTO = ["--strict-mcp-config", "--disable-slash-commands", "--system-prompt",
          "Voce ajuda a editar videos de gameplay em portugues. Faca so o que o pedido diz e responda no formato que ele "
          "pede, sem explicar nada."]  # fmt: skip
LINHA_COMPACTA = 12.0  # segundos: falas seguidas ate este tamanho viram uma linha so na transcricao compacta
GASTO = {"pedidos": 0, "lidos": 0, "escritos": 0}  # tokens deste processo, como o Claude Code contou
_trava_gasto = threading.Lock()


class Cancelado(Exception):
    """Voce apertou Cancelar."""


class ErroClaude(Exception):
    """Algo deu errado conversando com o Claude. A mensagem ja vem em portugues simples."""


class ErroParar(ErroClaude):
    """Tentar de novo agora nao adianta, e seguir sem o Claude deixaria o trabalho pela metade: quem pediu tem de parar."""


class ErroLimite(ErroParar):
    """O limite de uso do plano do Claude acabou."""


class ErroLogin(ErroParar):
    """O Claude Code esta sem login, ou o login venceu. Tentar de novo nao adianta: so o dono pode entrar na conta."""


SINAIS_SEM_LOGIN = ("failed to authenticate", "auth login", "run /login", "not logged in", "invalid api key",
                    "authentication_error", "oauth token has expired", "oauth token revoked")  # fmt: skip


def comando_de_login() -> str:
    """O que digitar no PowerShell para entrar na conta. Com o caminho do programa: em muitos PCs o PowerShell nao
    acha o "claude" pelo nome. A pasta do usuario vira $HOME (o texto pode ir num relato de bug, que e publico)."""
    claude = claude_pc.achar_claude_code()
    if not claude:
        return "claude auth login"
    return f'& "{claude.replace(str(Path.home()), "$HOME")}" auth login'


def sem_login() -> ErroLogin:
    """O erro pronto, numa linha so (a tela mostra apenas a linha do "[ERRO]")."""
    return ErroLogin("O login do Claude neste computador venceu ou não foi feito. Para entrar de novo: "
                     "Configurações > Claude > Entrar na conta do Claude. Depois, rode de novo. (Se o botão "
                     f"não abrir nada: no PowerShell, cole  {comando_de_login()} )")  # fmt: skip


# "You've hit your session limit", "reached your Sonnet limit", "usage limit reached"... (429 rate_limit nao: passa sozinho)
LIMITE_DO_PLANO = re.compile(
    r"(hit|reached) your .{0,40}limit|(usage|session|weekly|5-hour|spend) limit|out of (extra usage|usage credits)", re.I
)


def _erro_de_parar(texto: str) -> ErroParar | None:
    """O limite do plano ou o login, se for isso que a mensagem do Claude Code diz."""
    if LIMITE_DO_PLANO.search(texto):
        return ErroLimite("O limite de uso do seu plano do Claude acabou por enquanto. Espere o limite voltar e rode de "
                          "novo: na análise da live e na escolha dos Shorts, o que ele já respondeu ficou guardado e "
                          "continua de onde parou. "
                          f"(O Claude disse: {' '.join(texto.split())[:200]})")  # fmt: skip
    return sem_login() if falta_login(texto) else None


def falta_login(texto: str) -> bool:
    """A mensagem de erro do Claude Code (em ingles) e de login vencido ou que falta?"""
    texto = texto.lower()
    return any(s in texto for s in SINAIS_SEM_LOGIN)


def esperar_o_claude(erro: Exception) -> bool:
    """Na edicao automatica, sem limite ou sem login o passo para e tenta de novo depois, em vez de seguir com o plano B (os picos
    de volume, o roteiro simples): ninguem esta olhando para perceber a diferenca. Nos cliques do dono, segue como sempre."""
    return isinstance(erro, ErroParar) and os.environ.get("STUDIO_AUTOMATICO") == "1"


def disponivel() -> bool:
    return claude_pc.achar_claude_code() is not None


def comando(claude: str, modelo: str = "", ler_pasta=None, enxuto: bool = True) -> list:
    """claude -p, resposta em JSON, SEM ferramentas (ele so le o pedido e responde) e sem guardar a conversa.
    ler_pasta = pasta com imagens para ele olhar (Auto-Edit): libera SO a ferramenta Read, so nessa pasta.
    O pedido vai pela entrada do programa, por isso as opcoes de varios valores (--add-dir) podem ficar no fim."""
    if ler_pasta:
        cmd = [claude, "-p", "--output-format", "json", "--tools", "Read", "--no-session-persistence"]
    else:
        cmd = [claude, "-p", "--output-format", "json", "--tools", "", "--no-session-persistence"]
    if enxuto:
        cmd += ENXUTO
    modelo, _, esforco = modelo.partition(":")  # "sonnet:medium" = o modelo e o quanto ele pensa antes de responder
    if modelo:
        cmd += ["--model", modelo]
    if esforco and enxuto:
        cmd += ["--effort", esforco]
    if ler_pasta:
        cmd += ["--allowedTools", "Read", "--add-dir", str(ler_pasta)]
    return cmd


def _pasta_neutra() -> str | None:
    """Onde o Claude Code abre: uma pasta vazia, para ele nao ler o CLAUDE.md de projeto nenhum a cada pedido."""
    pasta = DADOS_APP / "claude"
    try:
        pasta.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    return str(pasta)


def rodar_claude(pedido: str, cancelar: threading.Event, modelo: str = "", tempo_maximo: float = TEMPO_MAXIMO,
                 ler_pasta=None, enxuto: bool = True) -> str:  # fmt: skip
    """Manda o pedido (pela entrada do programa, sem limite de tamanho) e devolve o texto da resposta."""
    claude = claude_pc.achar_claude_code()
    if not claude:
        raise ErroClaude("Não achei o Claude Code neste computador.")
    try:
        proc = subprocess.Popen(comando(claude, modelo, ler_pasta, enxuto), cwd=_pasta_neutra(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                creationflags=SEM_JANELA)  # fmt: skip
    except OSError as e:
        raise ErroClaude(f"Não consegui abrir o Claude Code ({e}).") from e
    caixa = {}
    leitor = threading.Thread(target=lambda: caixa.update(saida=proc.communicate(pedido)), daemon=True)
    leitor.start()
    inicio = time.monotonic()
    while leitor.is_alive():
        if cancelar.is_set() or time.monotonic() - inicio > tempo_maximo:
            proc.kill()
            leitor.join(5)
            if cancelar.is_set():
                raise Cancelado()
            raise ErroClaude(f"O Claude demorou mais de {tempo_maximo // 60:.0f} minutos e eu parei.")
        leitor.join(0.2)
    saida, erro = caixa.get("saida", ("", ""))
    if enxuto and proc.returncode and "unknown option" in (erro or "").lower():  # Claude Code antigo: do jeito de antes
        return rodar_claude(pedido, cancelar, modelo, tempo_maximo, ler_pasta, enxuto=False)
    return ler_resposta(saida, erro, proc.returncode)


def ler_resposta(saida: str, erro: str, codigo: int) -> str:
    """Tira o texto da resposta do JSON que o 'claude -p --output-format json' devolve."""
    try:
        dados = json.loads(saida)
    except (json.JSONDecodeError, TypeError):
        dica = (erro or saida or "").strip()[-400:]
        if parar := _erro_de_parar(dica):
            raise parar from None
        if "login" in dica.lower() or "auth" in dica.lower():
            raise sem_login() from None
        raise ErroClaude(f"O Claude Code não respondeu direito (código {codigo}). {dica}") from None
    if dados.get("is_error") or dados.get("subtype") not in (None, "success"):
        motivo = str(dados.get("result") or dados.get("subtype"))
        if parar := _erro_de_parar(motivo):
            raise parar
        raise ErroClaude(f"O Claude Code avisou um erro: {motivo[:400]}")
    _somar_gasto(dados.get("usage"))
    return str(dados.get("result") or "")


def _somar_gasto(uso):
    if not isinstance(uso, dict):
        return
    lidos = sum(int(uso.get(c) or 0) for c in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    with _trava_gasto:
        GASTO["pedidos"] += 1
        GASTO["lidos"] += lidos
        GASTO["escritos"] += int(uso.get("output_tokens") or 0)


def gasto_txt() -> str:
    """'O Claude gastou: 5 pedidos, 210 mil tokens lidos e 24 mil escritos.' ou vazio (nao pediu nada)."""
    if not GASTO["pedidos"]:
        return ""
    lidos, escritos = (f"{max(1, round(GASTO[c] / 1000))} mil" for c in ("lidos", "escritos"))
    return f"O Claude gastou: {GASTO['pedidos']} pedido(s), {lidos} tokens lidos e {escritos} escritos."


def com_tentativas(pedido: str, cancelar: threading.Event, avisar=None, modelo: str = "", ler_pasta=None) -> str:
    """rodar_claude, tentando de novo sozinho ate 3 vezes se der erro (rede, Claude ocupado...)."""
    ultimo = None
    for k in range(TENTATIVAS):
        if cancelar.is_set():
            raise Cancelado()
        if k and avisar:
            avisar(f"Tentando de novo ({k + 1} de {TENTATIVAS})... motivo: {ultimo}")
        try:
            if ler_pasta:
                return rodar_claude(pedido, cancelar, modelo, ler_pasta=ler_pasta)
            return rodar_claude(pedido, cancelar, modelo)
        except ErroParar:
            raise
        except ErroClaude as e:
            ultimo = e
            if "Não achei" in str(e):
                raise
            if k < TENTATIVAS - 1:
                fim = time.monotonic() + ESPERA_ENTRE_TENTATIVAS[min(k, len(ESPERA_ENTRE_TENTATIVAS) - 1)]
                while time.monotonic() < fim:
                    if cancelar.is_set():
                        raise Cancelado() from None
                    time.sleep(0.2)
    raise ErroClaude(f"Tentei {TENTATIVAS} vezes e não deu. Último erro: {ultimo}")


def conferir_login() -> dict:
    """O Claude responde neste PC? Faz um pedido minusculo de verdade: o "claude auth status" pode dizer que ha uma
    conta mesmo quando o login ja venceu. Devolve {"ok", "texto"} para a tela."""
    try:
        rodar_claude("Responda só: ok", threading.Event(), "haiku", tempo_maximo=90)
    except ErroLogin:
        return {"ok": False, "texto": "O Claude NÃO está logado neste computador (ou o login venceu). "
                                      "Clique em “Entrar na conta do Claude”."}  # fmt: skip
    except ErroClaude as e:
        return {"ok": False, "texto": f"Não deu para confirmar o login. {e}"}
    return {"ok": True, "texto": "Tudo certo: o Claude está logado e respondeu."}


def extrair_json(texto: str):
    from videos_longos.pedido_edicao import extrair_json as extrair

    return extrair(texto)


def pedir_json(pedido: str, validar, cancelar: threading.Event, avisar=None, modelo: str = "", ler_pasta=None,
               conserto=None):  # fmt: skip
    """Pede, le o JSON e confere com validar(dados) -> lista de erros. Se vier quebrado, pede de novo uma vez.
    conserto(dados, erros) -> True quando da para consertar so com a resposta: a segunda vez nao manda o pedido todo (a
    transcricao) outra vez."""
    texto = com_tentativas(pedido, cancelar, avisar, modelo, ler_pasta)
    for vez in (1, 2):
        try:
            dados = extrair_json(texto)
            erros = validar(dados)
        except (json.JSONDecodeError, ValueError) as e:
            erros = [f"o JSON não abre ({e})"]
            dados = None
        if not erros:
            return dados
        if vez == 2:
            raise ErroClaude("O Claude mandou a resposta com problemas duas vezes:\n- " + "\n- ".join(erros[:8]))
        if avisar:
            avisar("A resposta veio com problemas; pedindo de novo ao Claude...")
        if conserto and isinstance(dados, dict) and conserto(dados, erros):
            texto = com_tentativas(
                "Esta resposta em JSON tem problemas:\n- " + "\n- ".join(erros[:40])
                + "\n\nConserte SÓ isso, sem inventar nada (se um item não der para consertar, tire o item), e responda só "
                "com o JSON inteiro consertado, numa linha, sem recuo.\n\n"
                + json.dumps(dados, ensure_ascii=False, separators=(",", ":")),
                cancelar, avisar, modelo,
            )  # fmt: skip
            continue
        texto = com_tentativas(
            pedido + "\n\nATENÇÃO: a sua resposta anterior veio com estes problemas:\n- " + "\n- ".join(erros[:12])
            + "\nResponda de novo SÓ com o JSON corrigido, completo e válido.",
            cancelar, avisar, modelo, ler_pasta,
        )  # fmt: skip
    return None


def simultaneos(cfg: dict | None) -> int:
    """Quantas partes pedir ao Claude ao mesmo tempo ("claude_pedidos_simultaneos" no config.json; padrao 2)."""
    try:
        return max(1, min(4, int((cfg or {}).get("claude_pedidos_simultaneos") or SIMULTANEOS)))
    except (TypeError, ValueError):
        return SIMULTANEOS


class Parar:
    """Junta o Cancelar da tela com o "uma parte deu erro": qualquer um dos dois faz as outras partes pararem."""

    def __init__(self, cancelar: threading.Event):
        self.cancelar = cancelar
        self.erro = threading.Event()

    def is_set(self) -> bool:
        return self.cancelar.is_set() or self.erro.is_set()


def pedir_partes(pedidos: list, validar, cancelar: threading.Event, avisar=None, modelo: str = "",
                 ao_terminar_parte=None, quantas_juntas: int = SIMULTANEOS) -> list:  # fmt: skip
    """Pede varias partes (pedir_json de cada uma), ate 'quantas_juntas' AO MESMO TEMPO. Antes era uma depois da
    outra: uma live de 6 h esperava o Claude terminar a parte 1 para comecar a 2. Devolve as respostas na ordem
    das partes. ao_terminar_parte(feitas) avisa o progresso. Se uma parte der erro, as outras param e o erro sobe."""
    if len(pedidos) <= 1 or quantas_juntas <= 1:
        respostas = []
        for k, pedido in enumerate(pedidos, 1):
            respostas.append(pedir_json(pedido, validar, cancelar, avisar, modelo))
            if ao_terminar_parte:
                ao_terminar_parte(k)
        return respostas
    parar = Parar(cancelar)
    respostas = [None] * len(pedidos)
    primeiro_erro, feitas = None, 0

    def uma(k):
        if parar.is_set():  # cancelou ou outra parte ja deu erro: nem chama o Claude
            raise Cancelado()
        try:
            respostas[k] = pedir_json(pedidos[k], validar, parar, avisar, modelo)
        except Cancelado:
            raise
        except Exception:
            parar.erro.set()  # avisa as outras partes na hora
            raise

    with ThreadPoolExecutor(max_workers=min(quantas_juntas, len(pedidos))) as linhas:
        futuros = [linhas.submit(uma, k) for k in range(len(pedidos))]
        for futuro in as_completed(futuros):
            try:
                futuro.result()
            except Cancelado:
                continue  # parou porque voce cancelou ou porque outra parte deu erro (esse erro e o que sobe)
            except Exception as e:
                if primeiro_erro is None:
                    primeiro_erro = e
                parar.erro.set()
                continue
            feitas += 1
            if ao_terminar_parte:
                ao_terminar_parte(feitas)
    if cancelar.is_set():
        raise Cancelado()
    if primeiro_erro is not None:
        raise primeiro_erro
    return respostas


def dividir_transcricao(texto: str, limite: int = LIMITE_PARTE) -> list:
    """Divide a transcricao ([inicio-fim] fala, uma por linha) em partes de ate 'limite' caracteres.
    O cabecalho (VIDEO, DURACAO, Formato) vai em todas as partes. Nunca corta uma fala no meio."""
    linhas = texto.splitlines()
    cabecalho = []
    while linhas and not linhas[0].startswith("["):
        cabecalho.append(linhas.pop(0))
    topo = "\n".join(cabecalho).strip()
    partes, atual, tamanho = [], [], 0
    for linha in linhas:
        if atual and tamanho + len(linha) + 1 > limite:
            partes.append(atual)
            atual, tamanho = [], 0
        atual.append(linha)
        tamanho += len(linha) + 1
    if atual or not partes:
        partes.append(atual)
    return [(topo + "\n\n" if topo else "") + "\n".join(p) for p in partes]


_LINHA = re.compile(r"\[(\d+:\d\d:\d\d)-(\d+:\d\d:\d\d)\] ?(.*)")


def compactar(texto: str, tamanho: float = LINHA_COMPACTA) -> str:
    """A transcricao com menos tokens e as mesmas palavras: falas seguidas viram uma linha so, com a hora em que ela
    comeca ("[00:01:05] ..."). Pausa de mais de 2 s ou linha com mais de 'tamanho' segundos: linha nova. A mesma frase
    repetida em seguida (o Whisper as vezes emperra) fica uma vez. Linha de outro tipo fica como esta."""
    out, falas, inicio, fim, hora, ultima = [], [], 0.0, 0.0, "", None

    def fechar():
        if falas:
            out.append(f"[{hora}] " + " ".join(falas))
            falas.clear()

    for linha in texto.splitlines():
        m = _LINHA.match(linha)
        if not m:
            fechar()
            out.append("Formato: [inicio] fala" if linha.startswith("Formato:") else linha)
            ultima = None
            continue
        a, b, fala = ler_tempo(m[1]), ler_tempo(m[2]), m[3].strip()
        if falas and fala == ultima and a - fim <= 2 and not fala.startswith("["):
            fim = b
            continue
        ultima = fala
        if falas and (a - fim > 2 or b - inicio > tamanho):
            fechar()
        if not falas:
            inicio, hora = a, m[1]
        falas.append(fala)
        fim = b
    fechar()
    return "\n".join(out)


def intervalo_da_parte(parte: str) -> tuple:
    """(inicio, fim) em texto, da primeira e da ultima fala da parte. Ex.: ('00:00:00', '01:12:30')."""
    falas = [linha for linha in parte.splitlines() if linha.startswith("[") and "-" in linha
             and not linha.startswith("[===")]  # fmt: skip  (1.20.0: "[=== EPISÓDIO 3 ===]" nao e fala)
    if not falas:
        return ("?", "?")
    ini = falas[0][1:].split("-")[0]
    fim = falas[-1].split("]")[0].split("-")[-1]
    return ini, fim
