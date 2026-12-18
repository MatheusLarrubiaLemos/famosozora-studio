# Abre a INTERFACE NOVA (telas em HTML) numa janela do pywebview, que usa o Edge WebView2 que ja vem no Windows.
# Roda como processo separado (regra do Studio): o Studio de hoje chama
#     python -m interface_web.janela [nome do projeto]
# e, com um projeto, a janela ja abre no editor de video dele. O motor (servidor.py) liga dentro deste processo e
# desliga junto com a janela. Fechar com edicao sem salvar pergunta antes.
import sys
from urllib.parse import quote

from nucleo.comum import rodar
from nucleo.registro import registrar

TITULO = "FamosoZora Studio — editor novo (em teste)"
# instalador oficial do Microsoft Edge WebView2 (o motor que desenha a interface nova no Windows)
LINK_WEBVIEW2 = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"


def _motor_do_windows() -> str:
    """Qual motor o pywebview vai usar no Windows. Sem o WebView2, ele cai sozinho no motor do Internet Explorer,
    que nao entende o visual novo (a tela sai toda torta e feia). Fora do Windows: ''."""
    if sys.platform != "win32":
        return ""
    try:
        from webview.platforms import winforms

        return str(getattr(winforms, "renderer", ""))
    except Exception as e:
        registrar("interface nova: não deu para ver o motor do Windows", e)
        return ""


def _avisar_erro(texto: str):
    """Sem o pywebview ou o WebView2, avisa numa caixinha (a janela nova nem chegou a abrir)."""
    try:
        import tkinter as tk
        from tkinter import messagebox

        raiz = tk.Tk()
        raiz.withdraw()
        messagebox.showerror("Editor novo", texto)
        raiz.destroy()
    except Exception:
        print(texto)


def main():
    from interface.tema import FUNDO
    from interface_web import servidor

    projeto = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        import webview
    except ImportError as e:
        registrar("interface nova: pywebview não instalado", e)
        _avisar_erro("O editor novo precisa da biblioteca pywebview, que não está instalada.\n\n"
                     "No modo desenvolvedor, abra o “Studio (modo desenvolvedor).bat” de novo para instalar.")  # fmt: skip
        return
    motor_windows = _motor_do_windows()
    registrar(f"interface nova: motor da janela = {motor_windows or 'padrão'}")
    if motor_windows and motor_windows != "edgechromium":
        _avisar_erro("O editor novo precisa do “Microsoft Edge WebView2”, e ele não está instalado neste PC (sem ele a "
                     "tela sai toda torta). Vou abrir a página da Microsoft para baixar: instale e abra o editor de "
                     "novo.\n\nEnquanto isso, use o “Editar” de sempre.")  # fmt: skip
        import webbrowser

        webbrowser.open(LINK_WEBVIEW2)
        return
    motor = servidor.iniciar()
    porta = motor.server_address[1]
    url = f"http://127.0.0.1:{porta}/?moldura=pywebview" + (f"&p={quote(projeto)}" if projeto else "")
    janela = webview.create_window(TITULO, url, width=1440, height=900, min_size=(1100, 700), background_color=FUNDO)

    def ao_fechar():
        """Com edicao sem salvar, pergunta antes de fechar (devolver False = nao fecha)."""
        try:
            mudou = janela.evaluate_js("window.temMudancas ? window.temMudancas() : false")
        except Exception:
            return True
        if not mudou:
            return True
        return bool(janela.create_confirmation_dialog(
            "Fechar sem salvar?", "Você mexeu na edição e não salvou. Fechar assim mesmo (perde o que mudou)?"))  # fmt: skip

    janela.events.closing += ao_fechar
    try:
        webview.start()
    except Exception as e:
        registrar("interface nova: a janela não abriu", e)
        _avisar_erro("Não consegui abrir a janela do editor novo. Ele usa o “Microsoft Edge WebView2”, que vem no "
                     "Windows 10 e 11; se ele foi removido, instale de novo pelo site da Microsoft.\n\n"
                     f"Detalhe: {e}")  # fmt: skip
    finally:
        motor.shutdown()


if __name__ == "__main__":
    rodar(main)
