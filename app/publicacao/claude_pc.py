# O Claude no seu computador: acha o Claude Code (o programa "claude" do terminal) e o app do Claude
# (Cowork), e manda o pedido de publicacao. Dois jeitos (escolha em Configuracoes > Claude):
#   - "claude_code": abre uma janela com o Claude Code + Claude in Chrome (claude --chrome) ja com o pedido.
#     Ele agenda sozinho; voce so acompanha e aprova o que ele pedir.
#   - "cowork": copia o pedido e abre o app do Claude. Voce cola (Ctrl+V) no Cowork e envia.
#   - "auto" (padrao): usa o Claude Code se ele estiver instalado; senao, o Cowork.
# Todos os "publicadores" tem a mesma cara: preparar (monta os pacotes), enviar e consultar_status.
import os
import shutil
import subprocess
import webbrowser
from pathlib import Path

from nucleo.comum import PASTA_PUBLICAR, carregar_config, ler_ajustes
from publicacao import fila
from publicacao.pacote import gravar_pedido, juntar_para_enviar, montar_pacote, pasta_enviar, texto_pedido

MODOS = {"auto": "Automático (Claude Code se tiver; senão Cowork)",
         "claude_code": "Claude Code + Claude in Chrome (sozinho)",
         "cowork": "Cowork / app do Claude (copiar e colar)"}  # fmt: skip
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def achar_claude_code():
    """Caminho do Claude Code (programa 'claude' do terminal), ou None.
    Cuidado: o app do Claude (Cowork) tambem se chama claude.exe, mas fica em AnthropicClaude e nao serve aqui."""
    if os.environ.get("STUDIO_SEM_CLAUDE"):  # os testes ligam isto: sem ele, gastariam o plano do dono sem ninguem ver
        return None
    candidatos = [shutil.which("claude")]
    casa = Path.home()
    appdata = Path(os.environ.get("APPDATA", casa / "AppData" / "Roaming"))
    candidatos += [casa / ".local" / "bin" / "claude.exe", casa / ".local" / "bin" / "claude",
                   appdata / "npm" / "claude.cmd", casa / ".claude" / "local" / "claude.exe"]  # fmt: skip
    for c in candidatos:
        if c and Path(c).is_file() and "anthropicclaude" not in str(c).lower():
            return str(c)
    return None


def exigir_claude_code() -> str:
    """O caminho do Claude Code, ou RuntimeError dizendo o que fazer."""
    claude = achar_claude_code()
    if not claude:
        raise RuntimeError("Não achei o Claude Code neste computador. Instale o Claude Code, ou escolha "
                           "'Cowork' em Configurações > Claude.")  # fmt: skip
    return claude


def versao_claude_code(caminho: str | None = None) -> str | None:
    """'2.1.0 (Claude Code)' ou None se nao respondeu."""
    caminho = caminho or achar_claude_code()
    if not caminho:
        return None
    try:
        r = subprocess.run([caminho, "--version"], capture_output=True, text=True, timeout=30,
                           encoding="utf-8", errors="replace", creationflags=SEM_JANELA)  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return None
    saida = (r.stdout or "").strip().splitlines()
    return saida[0] if r.returncode == 0 and saida else None


def abrir_login():
    """Abre a janela preta do proprio Claude Code para entrar na conta: ele abre o navegador, voce autoriza e a janela
    fecha sozinha. O Studio nao ve nem guarda a senha. RuntimeError se nao tiver o Claude Code."""
    claude = exigir_claude_code()
    try:
        subprocess.Popen([claude, "auth", "login"], creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    except OSError as e:
        raise RuntimeError(f"Não consegui abrir o Claude Code ({e}).") from e


def achar_app_claude():
    """O app do Claude para computador (onde fica o Cowork), ou None."""
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    for c in (local / "AnthropicClaude" / "claude.exe", local / "Programs" / "Claude" / "Claude.exe",
              local / "Programs" / "claude-desktop" / "Claude.exe"):  # fmt: skip
        if c.is_file():
            return str(c)
    return None


def modo_escolhido() -> str:
    m = ler_ajustes().get("publicar_modo", "auto")
    return m if m in MODOS else "auto"


def modo_efetivo() -> str:
    """O jeito que vai ser usado de verdade agora ('claude_code' ou 'cowork')."""
    m = modo_escolhido()
    if m == "auto":
        return "claude_code" if achar_claude_code() else "cowork"
    return m


# ------------------------------------------------------------------ os 3 passos de todo publicador
def preparar(itens: list, progresso=None) -> list:
    """Monta o pacote de cada item (video, thumb, dados) e grava na fila. progresso(k, total, fracao)."""
    for k, item in enumerate(itens):
        montar_pacote(item, (lambda f, k=k: progresso(k, len(itens), f)) if progresso else None)
        fila.atualizar(item["id"], pacote=item["pacote"], video_pacote=item.get("video_pacote", ""))
    return itens


def enviar(itens: list, copiar=None, so_arquivo: bool = False) -> dict:
    """Manda o pedido para o Claude. copiar(texto) poe o texto na area de transferencia (a tela passa essa funcao).
    so_arquivo=True (automacao pela pasta automacao\\): so grava o pedido; quem pediu (o Claude) le o arquivo.
    Devolve {"modo": ..., "pedido": arquivo, "aviso": texto para mostrar}. Da RuntimeError se nao der."""
    from datetime import datetime

    juntar_para_enviar(itens)  # todos os videos numa pasta so: voce arrasta de uma vez para o YouTube Studio
    pedido = gravar_pedido(itens)
    modo = "automacao" if so_arquivo else modo_efetivo()
    if modo == "automacao":
        aviso = (f"Pedido de publicação gravado em: {pedido}\nLeia esse arquivo e faça o que ele pede no YouTube "
                 "Studio (os vídeos estão na pasta \"ENVIAR ESTES VIDEOS\"). No fim, grave o resultado.json em cada "
                 "pacote, como o pedido explica.")  # fmt: skip
    elif modo == "claude_code":
        # o proprio Claude abre a pasta dos videos na hora de pedir (pedido, passo A)
        abrir_claude_code(exigir_claude_code(), pedido)
        aviso = ("Abri o Claude Code. Quando ele abrir a pasta \"ENVIAR ESTES VIDEOS\": selecione todos (Ctrl+A), "
                 "arraste para o YouTube Studio (Criar > Enviar vídeos) e responda 'pronto' na janela do Claude. "
                 "Depois ele confere e agenda um por um sozinho.")  # fmt: skip
    else:
        if copiar:
            copiar(texto_pedido(itens))
        abrir_app_claude()
        abrir_pasta_dos_videos(itens)  # o Cowork nao abre pastas no Windows: o Studio ja deixa aberta
        aviso = ("Copiei o pedido e abri a pasta \"ENVIAR ESTES VIDEOS\". No app do Claude, abra o Cowork, cole "
                 "(Ctrl+V) e envie. "
                 f"O pedido também está em:\n{pedido}")  # fmt: skip
    enviado = datetime.now().isoformat(timespec="seconds")
    for item in itens:
        fila.atualizar(item["id"], status="enviando", enviado_em=enviado, erro="", modo=modo)
    return {"modo": modo, "pedido": pedido, "aviso": aviso}


def abrir_pedido(pedido: Path, texto: str, copiar=None, so_arquivo: bool = False) -> str:
    """Um pedido que nao sobe video nenhum (ligar o "Video relacionado" dos Shorts): abre o Claude do jeito escolhido
    nas Configuracoes, com o pedido ja gravado. Devolve a frase para mostrar. Da RuntimeError se nao der."""
    modo = "automacao" if so_arquivo else modo_efetivo()
    if modo == "automacao":
        return f"Pedido gravado em: {pedido}\nLeia esse arquivo e faça o que ele pede no YouTube Studio."
    if modo == "claude_code":
        abrir_claude_code(exigir_claude_code(), pedido)
        return "Abri o Claude Code com o pedido. Acompanhe a janela dele e aprove o que ele pedir."
    if copiar:
        copiar(texto)
    abrir_app_claude()
    return f"Copiei o pedido. No app do Claude, abra o Cowork, cole (Ctrl+V) e envie. Ele também está em:\n{pedido}"


def consultar_status(item: dict) -> str:
    """A situacao atual do item (depois de conferir o resultado.json do pacote)."""
    fila.conferir()
    atual = fila.pegar(item["id"])
    return atual["status"] if atual else "erro"


# ------------------------------------------------------------------ abrir o Claude
def comando_claude_code(claude: str, pedido: Path) -> list:
    """O comando que abre o Claude Code com o pedido (a janela fica aberta para voce acompanhar)."""
    instrucao = (f'Leia o arquivo "{pedido.name}" nesta pasta e faça exatamente o que ele pede. '
                 "Use o Chrome (Claude in Chrome) para mexer no YouTube Studio.")  # fmt: skip
    # o pedido vem LOGO DEPOIS do claude: as versoes novas do Claude Code leem TUDO o que vem depois de
    # "--add-dir" como mais pastas, e o pedido virava um "nome de pasta" (a janela abria sem fazer nada).
    # O --add-dir fica no FIM, so com a pasta publicar\: ela ja vem liberada (o Claude precisa ler o video para
    # enviar ao YouTube e gravar o resultado.json), sem parar para pedir permissao.
    # "Bash(explorer.exe:*)" liberado: o Claude abre a pasta dos videos NA HORA de pedir para arrastar (antes o
    # Studio abria no comeco e ela ficava escondida atras das outras janelas). Fica ANTES do --add-dir (veja acima).
    # o modelo e so desta janela ("modelo_postar" do config.json, "modelo:esforco"): postar e seguir um pedido pronto,
    # nao precisa do modelo mais caro. Vazio = o padrao do Claude Code.
    modelo, _, esforco = str(carregar_config().get("modelo_postar") or "").strip().partition(":")
    escolha = (["--model", modelo] if modelo else []) + (["--effort", esforco] if esforco else [])
    base = [claude, instrucao, "--chrome", *escolha, "--allowedTools", "Bash(explorer.exe:*)", "--add-dir", str(PASTA_PUBLICAR)]
    if os.name == "nt":
        return ["cmd", "/c", "start", "Claude - publicando no YouTube", "/D", str(pedido.parent), "cmd", "/k", *base]
    return base


def abrir_claude_code(claude: str, pedido: Path):
    comando = comando_claude_code(claude, pedido)
    subprocess.Popen(comando, cwd=str(pedido.parent))


def abrir_pasta_dos_videos(itens: list):
    """Abre no Explorer a pasta com todos os videos do envio (voce seleciona todos e arrasta para o YouTube)."""
    if hasattr(os, "startfile"):
        try:
            os.startfile(str(pasta_enviar()))
        except OSError:
            pass


def abrir_app_claude():
    """Abre o app do Claude (Cowork). Sem o app, abre o Claude no navegador."""
    app = achar_app_claude()
    if app and hasattr(os, "startfile"):
        try:
            os.startfile(app)
            return
        except OSError:
            pass
    webbrowser.open("https://claude.ai/new")
