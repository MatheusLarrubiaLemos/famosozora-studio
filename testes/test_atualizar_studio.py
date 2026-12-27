# Atualizar o Studio: a janela tem que fechar (e não travar) ao clicar em "Atualizar", e a procura tem que contar
# quando não conseguiu falar com o GitHub, em vez de dizer que está tudo atualizado.
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from interface_web import abertura, janela
from nucleo import atualizacao, comum

APP = Path(__file__).resolve().parents[1] / "app"

ABRIR_E_FECHAR = '''
import os, threading, time
from interface_web import acoes, janela

def arrastar(tela):  # um video solto na janela: a tela tem que receber o caminho dele e perguntar para que e
    from webview.dom import _dnd_state
    video = os.path.join(os.environ["LOCALAPPDATA"], "solto.mp4")
    open(video, "wb").close()
    _dnd_state["paths"].append(("solto.mp4", video))  # o que o Windows avisa quando o arquivo vem do Explorer
    # as perguntas da primeira vez (placa de video...) saem da frente; e um arquivo de mentira nao passa pelo Windows
    print(tela.evaluate_js("""(() => {
        const antes = document.querySelector(".dialogo-caixa"); const texto = antes ? antes.innerText : "";
        for (const t of [0, 300, 600]) setTimeout(() => window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" })), t);
        let como = "trocado";
        try { chrome.webview.postMessageWithAdditionalObjects = () => 0; } catch (e) { como = String(e); }
        window.addEventListener("error", (e) => { window.falhou = String(e.message); });
        return texto.slice(0, 80) + " | " + como; })()"""), _dnd_state, flush=True)
    time.sleep(2)
    tela.evaluate_js("""(() => { const d = new DataTransfer(); d.items.add(new File(["x"], "solto.mp4"));
        document.body.dispatchEvent(new DragEvent("drop", { dataTransfer: d, bubbles: true, cancelable: true })); })()""")
    time.sleep(3)
    print(tela.evaluate_js("window.falhou || 'sem erro'"), _dnd_state, flush=True)
    aberta = str(tela.evaluate_js("(document.querySelector('#janela:not(.escondida)') || {}).innerText || ''"))
    print("PERGUNTOU" if "solto.mp4" in aberta and "Melhores momentos" in aberta else "NAO PERGUNTOU " + aberta[:200], flush=True)

def fechar():
    while acoes.JANELA["webview"] is None:
        time.sleep(0.2)
    acoes.JANELA["webview"].events.loaded.wait(40)
    time.sleep(2)
    print("ABRIU", flush=True)
    arrastar(acoes.JANELA["webview"])
    acoes.JANELA["webview"].destroy()  # o mesmo que o botão "Atualizar" faz

threading.Thread(target=fechar, daemon=True).start()
print("FECHOU" if janela.abrir_studio() else "NAO ABRIU", flush=True)
'''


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
    assert "\nPERGUNTOU" in saida.replace("\r", ""), saida


CLICAR_NO_X = """
import ctypes, faulthandler, runpy, sys, threading, time
faulthandler.enable()
from interface_web import acoes, janela

def clicar():
    while acoes.JANELA["webview"] is None:
        time.sleep(0.2)
    tela = acoes.JANELA["webview"]
    tela.events.loaded.wait(40)
    time.sleep(2)
    if "ocupada" in sys.argv:  # a tela pedindo coisas ao motor sem parar, como com um video tocando
        tela.evaluate_js("setInterval(() => fetch('/api/projetos').catch(() => 0), 15); 1")
        time.sleep(1)
    print("CLICOU", time.time(), flush=True)
    ctypes.windll.user32.PostMessageW(ctypes.windll.user32.FindWindowW(None, janela.TITULO), 0x10, 0, 0)

threading.Thread(target=clicar, daemon=True).start()
runpy.run_path("main.py", run_name="__main__")
"""


@pytest.mark.skipif(sys.platform != "win32", reason="a janela de verdade só existe no Windows")
@pytest.mark.parametrize("como", ["parada", "ocupada"])
def test_clicar_no_x_fecha_rapido_e_sem_quebrar(tmp_path, como):
    """O programa inteiro, do jeito que o dono fecha: o processo some logo e termina sem erro (código 0)."""
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path / "dados"), PYTHONPATH=str(APP), PYTHONIOENCODING="utf-8")
    trabalho = tmp_path / "trabalho"
    trabalho.mkdir()
    ajustar = f"from nucleo.comum import salvar_ajustes; salvar_ajustes({{'pasta_trabalho': {str(trabalho)!r}}})"
    subprocess.run([sys.executable, "-c", ajustar], env=env, cwd=APP, check=True, timeout=60)
    medidas = []
    for _ in range(3):  # quebrar ao fechar pode ser de vez em quando
        p = subprocess.Popen([sys.executable, "-c", CLICAR_NO_X, como], env=env, cwd=APP, text=True, encoding="utf-8",
                             errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)  # fmt: skip
        try:
            saida, _ = p.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
            saida, _ = p.communicate()
            saida += "\nTRAVOU"
        fim = time.time()
        clicou = [float(x.split()[1]) for x in saida.splitlines() if x.startswith("CLICOU")]
        medidas.append((p.returncode, round(fim - clicou[0], 1) if clicou else None, saida[-1500:]))
    print(medidas)
    assert all(codigo == 0 and seg is not None and seg < 8 for codigo, seg, _ in medidas), medidas


class _Janela:
    """Imita a janela do Windows: a resposta da tela só chega depois que o aviso de fechar devolve o controle."""

    def __init__(self, mudou=False, sim=True):
        self.mudou, self.sim, self.perguntas = mudou, sim, []
        self.livre, self.fechada = threading.Event(), threading.Event()

    def evaluate_js(self, _js):
        assert self.livre.wait(3), "perguntou para a tela com a janela presa"
        return self.mudou

    def create_confirmation_dialog(self, titulo, _texto):
        self.perguntas.append(titulo)
        return self.sim

    def destroy(self):
        self.livre.clear()
        if self.ao_fechar() is not False:
            self.fechada.set()
        self.livre.set()


@pytest.mark.parametrize(
    "mudou, tarefa, sim, fecha, perguntas",
    [
        (False, False, True, True, []),
        (True, False, True, True, ["Fechar sem salvar?"]),
        (True, False, False, False, ["Fechar sem salvar?"]),
        (False, True, False, False, ["Tem tarefa rodando"]),
        (False, True, True, True, ["Tem tarefa rodando"]),
    ],
)
def test_fechar_pergunta_sem_prender_a_janela(monkeypatch, mudou, tarefa, sim, fecha, perguntas):
    parou = []
    monkeypatch.setattr(janela.acoes, "rodando_alguma", lambda: tarefa)
    monkeypatch.setattr(janela.acoes, "parar_todas", lambda _menos="": parou.append(1))
    j = _Janela(mudou, sim)
    j.ao_fechar = janela._ao_fechar(j)
    j.destroy()
    assert j.fechada.wait(4 if fecha else 0.5) is fecha
    assert j.perguntas == perguntas and bool(parou) is (tarefa and sim)


@pytest.fixture
def instalado(monkeypatch):
    monkeypatch.setattr(comum, "APP_INSTALADO", True)
    monkeypatch.setattr(comum, "ler_ajustes", lambda: {"verificar_atualizacoes": False})


@pytest.mark.parametrize(
    "release, situacao", [(None, "falhou"), ({"versao": "0.0.1"}, "igual"), ({"versao": "999.0.0"}, "nova")]
)
def test_a_procura_diz_o_que_aconteceu(monkeypatch, instalado, release, situacao):
    monkeypatch.setattr(atualizacao, "buscar_release", lambda: release)
    r = abertura.executar("procurar_atualizacao", {"manual": True})
    assert r["situacao"] == situacao and bool(r["atualizacao"]) is (situacao == "nova")
    assert bool(r.get("motivo")) is (situacao == "falhou")
    assert abertura.procurar_atualizacao()["situacao"] == "desligada"  # sozinho, respeita a caixinha


def test_consulta_barrada_acha_a_versao_pela_pagina(monkeypatch):
    class Pagina:
        __enter__ = lambda self: self  # noqa: E731
        __exit__ = lambda self, *a: None  # noqa: E731
        geturl = lambda self: atualizacao.REPO_URL + "/releases/tag/v1.26.0"  # noqa: E731

    def abrir_url(endereco, *a):
        if "api.github.com" in endereco:
            raise OSError("HTTP Error 403: rate limit exceeded")
        return Pagina()

    monkeypatch.setattr(atualizacao, "abrir_url", abrir_url)
    r = atualizacao.buscar_release()
    assert r["versao"] == "1.26.0" and r["url_instalador"].endswith("/v1.26.0/FamosoZora-Studio-Setup-1.26.0.exe")
