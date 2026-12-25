# Ponto de entrada do FamosoZora Studio. App instalado: o atalho roda este arquivo. Pasta do GitHub: use o
# "Studio (modo desenvolvedor).bat". Desde a 1.19.0 o Studio abre na INTERFACE NOVA (telas em HTML, desenho
# "Grafite + Foco", app/interface_web/). Cai no Studio de antes (Tkinter, app/interface/) quando:
#   - passa "--classico" (o botao "Studio de antes" da interface nova; "--atualizar" ja procura a versao nova);
#   - "interface_classica": true no ajustes do Studio (Configuracoes > "Abrir sempre no Studio de antes");
#   - e a primeira vez (falta escolher a pasta de trabalho) ou falta o pywebview / o WebView2 do Windows.
import sys


def usar_interface_nova() -> bool:
    from nucleo.comum import ler_ajustes

    if "--classico" in sys.argv:
        return False
    ajustes = ler_ajustes()
    if ajustes.get("interface_classica") or not ajustes.get("pasta_trabalho"):
        return False
    try:
        import webview  # noqa: F401 - so confere se esta instalado
    except ImportError:
        return False
    return True


if __name__ == "__main__":
    if usar_interface_nova():
        from interface.janela_principal import sincronizar_antes_de_abrir
        from interface_web import janela

        try:
            sincronizar_antes_de_abrir()  # modo desenvolvedor: confere o GitHub antes de abrir (como antes)
        except SystemExit:
            sys.exit(0)
        if janela.abrir_studio():
            janela.sair()
    from interface.janela_principal import abrir_studio

    abrir_studio(atualizar="--atualizar" in sys.argv)
