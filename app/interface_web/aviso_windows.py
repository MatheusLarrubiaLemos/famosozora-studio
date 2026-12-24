# UM AVISO DO WINDOWS (aquele cartao no canto da tela), sem biblioteca nova: usa o icone perto do relogio, que aparece so
# enquanto o aviso esta na tela. Fora do Windows, ou se der errado, nao faz nada: o Studio tambem mostra o aviso na tela dele.
import sys
import threading
import time

from nucleo.registro import registrar

NA_TELA = 12.0  # segundos ate o icone sumir


def mostrar(texto: str, titulo: str = "FamosoZora Studio"):
    if sys.platform != "win32":
        return

    def fazer():
        try:
            _balao(str(texto), titulo)
        except Exception as e:  # noqa: BLE001 - um aviso que nao apareceu nao pode atrapalhar nada
            registrar("não consegui mostrar o aviso do Windows", e)

    threading.Thread(target=fazer, daemon=True).start()


def _balao(texto: str, titulo: str):
    import ctypes
    from ctypes import wintypes

    class Dados(ctypes.Structure):  # NOTIFYICONDATAW
        _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT), ("uFlags", wintypes.UINT),
                    ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON), ("szTip", wintypes.WCHAR * 128),
                    ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256),
                    ("uVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                    ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HICON)]  # fmt: skip

    u32, shell = ctypes.WinDLL("user32"), ctypes.WinDLL("shell32")
    u32.CreateWindowExW.restype = wintypes.HWND
    u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4,
                                    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]  # fmt: skip
    u32.LoadIconW.restype, u32.LoadIconW.argtypes = wintypes.HICON, [wintypes.HINSTANCE, wintypes.LPVOID]
    u32.DestroyWindow.argtypes = [wintypes.HWND]
    shell.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(Dados)]
    dono = u32.CreateWindowExW(
        0, "STATIC", titulo, 0, 0, 0, 0, 0, None, None, None, None
    )  # janela invisivel, so para o icone
    d = Dados()
    d.cbSize, d.hWnd, d.uID = ctypes.sizeof(Dados), dono, 1
    d.uFlags = 0x2 | 0x4 | 0x10  # icone, dica e aviso
    d.hIcon = u32.LoadIconW(None, ctypes.c_void_p(32512))  # o icone padrao de programa
    d.szTip, d.szInfoTitle, d.szInfo, d.dwInfoFlags = titulo[:127], titulo[:63], texto[:255], 0x1
    try:
        if shell.Shell_NotifyIconW(0, ctypes.byref(d)):
            time.sleep(NA_TELA)
            shell.Shell_NotifyIconW(2, ctypes.byref(d))
    finally:
        u32.DestroyWindow(dono)
