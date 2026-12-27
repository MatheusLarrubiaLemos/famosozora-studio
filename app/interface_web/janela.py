# Abre a INTERFACE do Studio (telas em HTML, desenho "Grafite + Foco") numa janela do pywebview, que usa o Edge
# WebView2 que ja vem no Windows. E assim que o Studio abre (main.py chama abrir_studio()); o
# motor (servidor.py) liga dentro deste processo e desliga junto com a janela. Tambem da para abrir direto no editor
# de um projeto:   python -m interface_web.janela [nome do projeto]
# Fechar com edicao sem salvar, ou com tarefa rodando, pergunta antes. Enquanto a janela esta aberta, a ponte para o
# Claude (interface_web/automacao.py) atende os pedidos da pasta automacao\.
import sys
import threading
from urllib.parse import quote

from interface_web import acoes
from nucleo.comum import rodar
from nucleo.registro import registrar

TITULO = "FamosoZora Studio"
FUNDO = "#161616"  # a cor da janela antes de a tela carregar (a mesma --fundo do web/estilo.css)


def _avisar_erro(texto: str):
    """Sem o pywebview ou o WebView2 a janela nem chega a abrir: o aviso sai numa caixinha do proprio Windows."""
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, texto, TITULO, 0x10)  # 0x10 = o icone de erro
    except (AttributeError, OSError):  # (fora do Windows)
        print(texto)


def _tem_mudancas(janela) -> bool:
    """Pergunta para a tela se tem edicao sem salvar. Se a tela nao responder em 5 s, segue como se nao tivesse."""
    resposta = []

    def perguntar():
        try:
            resposta.append(janela.evaluate_js("window.temMudancas ? window.temMudancas() : false"))
        except Exception as e:
            registrar("interface nova: a tela não respondeu ao fechar", e)

    linha = threading.Thread(target=perguntar, daemon=True)
    linha.start()
    linha.join(5)
    return bool(resposta and resposta[0])


def _oferecer_minimizar(janela) -> bool:
    """O modo automatico esta trabalhando: a tela pergunta "Minimizar e continuar" ou fechar (a resposta chega em
    acoes "janela_fechar"). False = nao esta trabalhando, ou a tela nao respondeu (ai vale a pergunta de sempre)."""
    try:
        from automatico import motor

        if not motor.motor().trabalhando() or motor.outro_studio():
            return False
    except Exception as e:
        registrar("interface nova: não consegui perguntar ao modo automático", e)
        return False
    resposta = []

    def perguntar():
        try:
            resposta.append(janela.evaluate_js("window.perguntarFechar ? window.perguntarFechar() : false"))
        except Exception as e:
            registrar("interface nova: a tela não mostrou a pergunta de fechar", e)

    linha = threading.Thread(target=perguntar, daemon=True)
    linha.start()
    linha.join(5)
    return bool(resposta and resposta[0])


def _ao_fechar(janela):
    """O que roda quando a janela vai fechar (devolver False = ainda nao fecha).
    O aviso de fechar chega na linha que desenha a janela, e a resposta da tela passa por essa mesma linha: perguntar e
    esperar ali travava o Studio (era o que acontecia ao clicar em "Atualizar"). Por isso ele segura o fechamento,
    pergunta em outra linha e, com tudo certo, manda fechar de novo."""
    estado = {"pode": False, "perguntando": False}

    def conferir():
        try:
            if _tem_mudancas(janela) and not janela.create_confirmation_dialog(
                    "Fechar sem salvar?", "Você mexeu na edição e não salvou. Fechar assim mesmo (perde o que mudou)?"):  # fmt: skip
                return
            if _oferecer_minimizar(janela):
                return
            if acoes.rodando_alguma():
                if not janela.create_confirmation_dialog(
                        "Tem tarefa rodando", "Ainda tem tarefa rodando (veja em Rodando agora).\n\n"
                        "Fechar o Studio PARA essas tarefas (o que já foi feito fica). Fechar assim mesmo?"):  # fmt: skip
                    return
                acoes.parar_para_fechar()
            estado["pode"] = True
        except Exception as e:  # um erro aqui nao pode deixar a janela impossivel de fechar
            registrar("interface nova: erro ao fechar", e)
            estado["pode"] = True
        finally:
            estado["perguntando"] = False
        janela.destroy()

    def ao_fechar():
        if estado["pode"] or acoes.JANELA.get("pode_fechar"):  # (pode_fechar: atualizar e trocar de pasta)
            return True
        if not estado["perguntando"]:  # clicar no X de novo nao pergunta duas vezes
            estado["perguntando"] = True
            threading.Thread(target=conferir, daemon=True).start()
        return False

    return ao_fechar


def _aceitar_arquivos(janela):
    """Arrastar um video do Explorer para dentro da janela: a tela pergunta se e para Shorts ou para video longo.
    So a janela sabe o caminho do arquivo (a pagina so recebe o nome)."""
    import json

    from webview.dom import DOMEventHandler

    def soltou(evento):
        arquivos = (evento.get("dataTransfer") or {}).get("files") or []
        caminhos = [a["pywebviewFullPath"] for a in arquivos if a.get("pywebviewFullPath")]
        if caminhos:
            janela.evaluate_js(f"window.app.soltou({json.dumps(caminhos)}); 1")  # (o "1": nao espera a pessoa responder)

    try:
        janela.dom.document.events.drop += DOMEventHandler(soltou)
    except Exception as e:  # noqa: BLE001 - sem isto o "Adicionar live" continua funcionando
        registrar("interface nova: não consegui ligar o arrastar de vídeos", e)


def abrir_studio(projeto: str = "") -> bool:
    """Abre a janela e so volta quando ela fechar. False = nao conseguiu abrir (ja avisou o porque)."""
    from interface_web import automacao, servidor
    from nucleo.comum import ler_ajustes, preparar_pasta_trabalho

    try:
        import webview
    except ImportError as e:
        registrar("interface nova: pywebview não instalado", e)
        _avisar_erro("O Studio precisa da biblioteca pywebview, que não está instalada.\n\n"
                     "App instalado: instale o Studio de novo por cima (nada seu se perde).\n"
                     "Modo desenvolvedor: abra o “Studio (modo desenvolvedor).bat” de novo.")  # fmt: skip
        return False
    if ler_ajustes().get("pasta_trabalho"):  # (na primeira vez a tela pergunta qual pasta usar: programa.py)
        try:
            preparar_pasta_trabalho()
            from nucleo import memes

            memes.preparar_pasta()
        except OSError as e:
            registrar("não consegui preparar a pasta de trabalho", e)
    motor = servidor.iniciar()
    if not projeto:  # so no Studio (o editor aberto direto num projeto e outro processo: nao atende duas vezes)
        from automatico import motor as automatico
        from interface_web import aviso_windows

        automatico.iniciar(aviso_windows.mostrar)  # o modo automatico (desligado, so espera o dono ligar)
        threading.Thread(target=acoes.apagar_fotos_da_analise, daemon=True).start()
        automacao.iniciar()  # a ponte para o Claude (pasta automacao\ na pasta de trabalho; docs/AUTOMACAO.md)
    porta = motor.server_address[1]
    url = f"http://127.0.0.1:{porta}/" + (f"?p={quote(projeto)}" if projeto else "")
    janela = webview.create_window(TITULO, url, width=1440, height=900, min_size=(1100, 700), background_color=FUNDO)
    acoes.JANELA["webview"] = janela  # para escolher arquivos (Adicionar live, thumb...) e fechar ao atualizar

    janela.events.closing += _ao_fechar(janela)
    janela.events.loaded += lambda: _aceitar_arquivos(janela)
    abriu = True
    try:
        webview.start()
    except Exception as e:
        abriu = False
        registrar("interface nova: a janela não abriu", e)
        _avisar_erro("Não consegui abrir a janela do Studio. Ela usa o “Microsoft Edge WebView2”, que vem no "
                     "Windows 10 e 11; se ele foi removido, instale de novo pelo site da Microsoft.\n\n"
                     f"Detalhe: {e}")  # fmt: skip
    finally:
        acoes.JANELA["webview"] = None
        automacao.desligar()
        if not projeto:
            automatico.desligar()
        motor.shutdown()
    return abriu


def main():
    abrir_studio(sys.argv[1] if len(sys.argv) > 1 else "")


if __name__ == "__main__":
    rodar(main)
