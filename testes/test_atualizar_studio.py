# Atualizar o Studio: a janela tem que fechar (e não travar) ao clicar em "Atualizar", e a procura tem que contar
# quando não conseguiu falar com o GitHub, em vez de dizer que está tudo atualizado.
import os
import subprocess
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"

ABRIR_E_FECHAR = """
import threading, time
from interface_web import acoes, janela

def fechar():
    while acoes.JANELA["webview"] is None:
        time.sleep(0.2)
    acoes.JANELA["webview"].events.loaded.wait(40)
    time.sleep(2)
    print("ABRIU", flush=True)
    acoes.JANELA["webview"].destroy()  # o mesmo que o botão "Atualizar" faz

threading.Thread(target=fechar, daemon=True).start()
print("FECHOU" if janela.abrir_studio() else "NAO ABRIU", flush=True)
"""


@pytest.mark.skipif(sys.platform != "win32", reason="a janela de verdade só existe no Windows")
def test_a_janela_de_verdade_fecha_sem_travar(tmp_path):
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path / "dados"), PYTHONPATH=str(APP), PYTHONIOENCODING="utf-8")
    trabalho = tmp_path / "trabalho"
    trabalho.mkdir()
    ajustar = f"from nucleo.comum import salvar_ajustes; salvar_ajustes({{'pasta_trabalho': {str(trabalho)!r}}})"
    subprocess.run([sys.executable, "-c", ajustar], env=env, cwd=APP, check=True, timeout=60)
    p = subprocess.Popen([sys.executable, "-c", ABRIR_E_FECHAR], env=env, cwd=APP, text=True, encoding="utf-8",
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)  # fmt: skip
    try:
        saida, _ = p.communicate(timeout=75)
    except subprocess.TimeoutExpired:
        p.kill()
        saida, _ = p.communicate()
        pytest.fail(f"a janela travou ao fechar:\n{saida}")
    assert "ABRIU" in saida and "FECHOU" in saida, saida
