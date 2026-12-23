# COFRE: a credencial do Google Cloud e a autorizacao do canal, em %LOCALAPPDATA%\FamosoZora Studio\canal\*.cofre.
# O proprio Windows cifra (DPAPI): so a sua conta, neste PC, consegue abrir. Copiado para outro PC, o arquivo nao serve
# para nada. Fora do Windows (so quem desenvolve o Studio) o arquivo fica sem cifra, legivel apenas pelo dono dele.
# NADA daqui pode ir para a tela, o studio.log, o relato de bug ou o repositorio.
import json
import os
from pathlib import Path

from nucleo.comum import DADOS_APP, trocar_arquivo

MARCA_WINDOWS, MARCA_ABERTO = b"FZ-DPAPI\n", b"FZ-ABERTO\n"
SEM_PERGUNTAR = 0x1  # CRYPTPROTECT_UI_FORBIDDEN: o Windows nunca abre janela por causa disto


def pasta() -> Path:
    return DADOS_APP / "canal"


def _arquivo(nome: str) -> Path:
    return pasta() / f"{nome}.cofre"


def _dpapi(dados: bytes, abrir: bool) -> bytes:
    """O Windows cifra (ou abre) com a chave da conta de quem esta usando o PC."""
    import ctypes
    from ctypes import wintypes

    class Bloco(ctypes.Structure):
        _fields_ = [("tamanho", wintypes.DWORD), ("dados", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    funcao = crypt32.CryptUnprotectData if abrir else crypt32.CryptProtectData
    memoria = ctypes.create_string_buffer(dados, len(dados))
    entrada = Bloco(len(dados), ctypes.cast(memoria, ctypes.POINTER(ctypes.c_char)))
    saida = Bloco()
    if not funcao(ctypes.byref(entrada), None, None, None, None, SEM_PERGUNTAR, ctypes.byref(saida)):
        raise OSError(
            f"o Windows não conseguiu {'abrir' if abrir else 'proteger'} o cofre (erro {ctypes.get_last_error()})"
        )
    try:
        return ctypes.string_at(saida.dados, saida.tamanho)
    finally:
        kernel32.LocalFree(saida.dados)


def guardar(nome: str, dados: dict):
    """Grava inteiro de uma vez: se o PC desligar no meio, o arquivo antigo continua valendo."""
    texto = json.dumps(dados, ensure_ascii=False).encode("utf-8")
    conteudo = MARCA_WINDOWS + _dpapi(texto, abrir=False) if os.name == "nt" else MARCA_ABERTO + texto
    arq = _arquivo(nome)
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_name(f"{arq.name}.{os.getpid()}.gravando")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600), "wb") as f:
        f.write(conteudo)
        f.flush()
        os.fsync(f.fileno())
    trocar_arquivo(tmp, arq)


def ler(nome: str) -> dict | None:
    """O que foi guardado, ou None: nunca foi, esta estragado, ou veio de outro PC (e so ligar o canal de novo)."""
    try:
        conteudo = _arquivo(nome).read_bytes()
        if conteudo.startswith(MARCA_WINDOWS):
            conteudo = _dpapi(conteudo[len(MARCA_WINDOWS) :], abrir=True)
        elif conteudo.startswith(MARCA_ABERTO):
            conteudo = conteudo[len(MARCA_ABERTO) :]
        else:
            return None
        dados = json.loads(conteudo.decode("utf-8"))
    except (OSError, ValueError, AttributeError):
        return None
    return dados if isinstance(dados, dict) else None


def apagar(nome: str):
    _arquivo(nome).unlink(missing_ok=True)
