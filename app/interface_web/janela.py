# Abre a INTERFACE do Studio (telas em HTML, desenho "Grafite + Foco") numa janela do pywebview, que usa o Edge
# WebView2 que ja vem no Windows. Desde a 1.19.0 e assim que o Studio abre (main.py chama abrir_studio()); o
# motor (servidor.py) liga dentro deste processo e desliga junto com a janela. Tambem da para abrir direto no editor
# de um projeto (o Studio de antes chama):   python -m interface_web.janela [nome do projeto]
# Fechar com edicao sem salvar, ou com tarefa rodando, pergunta antes. Enquanto a janela esta aberta, a ponte para o
# Claude (interface_web/automacao.py) atende os pedidos da pasta automacao\.
import sys
from urllib.parse import quote

from nucleo.comum import rodar
from nucleo.registro import registrar

TITULO = "FamosoZora Studio"


def _avisar_erro(texto: str):
    """Sem o pywebview ou o WebView2, avisa numa caixinha (a janela nova nem chegou a abrir)."""
    try:
        import tkinter as tk
        from tkinter import messagebox

        raiz = tk.Tk()
        raiz.withdraw()
        messagebox.showerror("FamosoZora Studio", texto)
        raiz.destroy()
    except Exception:
        print(texto)


def abrir_studio(projeto: str = "", avisar: bool = False) -> bool:
    """Abre a janela e so volta quando ela fechar. False = nao conseguiu abrir (o main.py abre o Studio de antes).
    avisar=True: explica o erro numa caixinha (quando nao tem o Studio de antes para cair)."""
    from interface.tema import FUNDO
    from interface_web import acoes, automacao, servidor

    try:
        import webview
    except ImportError as e:
        registrar("interface nova: pywebview não instalado", e)
        if avisar:
            _avisar_erro("A interface nova precisa da biblioteca pywebview, que não está instalada.\n\n"
                         "No modo desenvolvedor, abra o “Studio (modo desenvolvedor).bat” de novo para instalar.")  # fmt: skip
        return False
    motor = servidor.iniciar()
    if not projeto:  # so no Studio (o editor aberto pelo Studio de antes e outro processo: nao atende duas vezes)
        automacao.iniciar()  # a ponte para o Claude (pasta automacao\ na pasta de trabalho; docs/AUTOMACAO.md)
    porta = motor.server_address[1]
    url = f"http://127.0.0.1:{porta}/" + (f"?p={quote(projeto)}" if projeto else "")
    janela = webview.create_window(TITULO, url, width=1440, height=900, min_size=(1100, 700), background_color=FUNDO)
    acoes.JANELA["webview"] = janela  # para escolher arquivos (Adicionar live, thumb...) e fechar ao atualizar

    def ao_fechar():
        """Com edicao sem salvar ou tarefa rodando, pergunta antes de fechar (devolver False = nao fecha)."""
        try:
            mudou = janela.evaluate_js("window.temMudancas ? window.temMudancas() : false")
        except Exception:
            mudou = False
        if mudou and not janela.create_confirmation_dialog(
                "Fechar sem salvar?", "Você mexeu na edição e não salvou. Fechar assim mesmo (perde o que mudou)?"):  # fmt: skip
            return False
        if acoes.rodando_alguma():
            if not janela.create_confirmation_dialog(
                    "Tem tarefa rodando", "Ainda tem tarefa rodando (veja em Rodando agora).\n\n"
                    "Fechar o Studio PARA essas tarefas (o que já foi feito fica). Fechar assim mesmo?"):  # fmt: skip
                return False
            acoes.parar_todas()
        return True

    janela.events.closing += ao_fechar
    abriu = True
    try:
        webview.start()
    except Exception as e:
        abriu = False
        registrar("interface nova: a janela não abriu", e)
        if avisar:
            _avisar_erro("Não consegui abrir a janela nova. Ela usa o “Microsoft Edge WebView2”, que vem no "
                         "Windows 10 e 11; se ele foi removido, instale de novo pelo site da Microsoft.\n\n"
                         f"Detalhe: {e}")  # fmt: skip
    finally:
        acoes.JANELA["webview"] = None
        automacao.desligar()
        motor.shutdown()
    return abriu


def main():
    abrir_studio(sys.argv[1] if len(sys.argv) > 1 else "", avisar=True)


if __name__ == "__main__":
    rodar(main)
