# Ponto de entrada do FamosoZora Studio. App instalado: o atalho roda este arquivo. Pasta do GitHub: use o
# "Studio (modo desenvolvedor).bat". Abre as telas em HTML (app/interface_web/) numa janela do pywebview. Desde a
# 1.30.0 so existe este Studio: o de antes (Tkinter) saiu, e tudo o que ele fazia esta nestas telas.
import sys

if __name__ == "__main__":
    from interface_web import janela

    sys.exit(0 if janela.abrir_studio() else 1)
