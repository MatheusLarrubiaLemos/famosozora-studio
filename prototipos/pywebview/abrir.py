# Moldura PYWEBVIEW do prototipo: aqui tudo e Python, num processo so. O motor (prototipos/motor/servidor.py) liga
# dentro deste mesmo programa e a janela usa o Edge WebView2 que ja vem no Windows (o mesmo navegador do Tauri).
# Precisa da biblioteca "pywebview" (o "Prototipo pywebview.bat" instala sozinho no .venv).
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "motor"))

import servidor  # noqa: E402
import webview  # noqa: E402

PORTA = servidor.PORTA_PADRAO


def main():
    try:
        motor = servidor.iniciar(PORTA, desligar_sozinho=False)  # fecha junto com a janela
    except OSError:
        motor = None  # ja esta ligado (outra moldura aberta): usa o mesmo
    webview.create_window(
        "FamosoZora Studio — protótipo (pywebview)",
        f"http://127.0.0.1:{PORTA}/?moldura=pywebview",
        width=1440,
        height=900,
        min_size=(1100, 700),
        background_color="#161616",
    )
    webview.start()
    if motor:
        motor.shutdown()


if __name__ == "__main__":
    main()
