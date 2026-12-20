# Testes da 1.19.1: a transcricao diz no log onde roda de verdade (placa NVIDIA ou processador), avisa quando a
# placa de video e Intel/AMD (o Whisper nao usa), escolhe as threads do processador e o "Juntar partes" da
# interface nova transcreve sozinho depois de juntar (quando a caixinha esta marcada).
import sys
import types

import pytest


class _ModeloFalso:
    def __init__(self, caminho, device, compute_type, **k):
        self.caminho, self.device, self.compute_type, self.extra = caminho, device, compute_type, k

    def transcribe(self, audio, **k):
        return iter([]), None


@pytest.fixture
def whisper_falso(monkeypatch):
    """Troca o faster-whisper por um modelo falso (nao baixa nada, nao precisa de placa)."""
    from nucleo import whisper

    criados = []

    def criar(*a, **k):
        m = _ModeloFalso(*a, **k)
        criados.append(m)
        return m

    modulo = types.ModuleType("faster_whisper")
    modulo.WhisperModel = criar
    monkeypatch.setitem(sys.modules, "faster_whisper", modulo)
    monkeypatch.setattr(whisper, "_baixar_modelo", lambda nome: nome)
    return criados


CFG = {"idioma": "pt", "dispositivo": "auto", "modelo_gpu": "large-v3-turbo", "modelo_cpu": "small"}


def test_sem_nvidia_nao_tenta_a_placa_e_avisa_da_iris(whisper_falso, monkeypatch, capsys):
    from nucleo import whisper

    monkeypatch.setattr(whisper, "_cuda_disponivel", lambda: False)
    monkeypatch.setattr(whisper, "placas_sem_suporte", lambda: ["Intel(R) Iris(R) Xe Graphics"])
    modelo, onde = whisper.carregar_whisper(CFG, ["large-v3-turbo"])
    saida = capsys.readouterr().out
    assert onde == "cpu" and [m.device for m in whisper_falso] == ["cpu"]  # nem tentou a CUDA
    assert "na placa de vídeo NVIDIA" not in saida
    assert "Intel(R) Iris(R) Xe Graphics encontrada, mas o Whisper não usa essa placa" in saida
    assert "Carregando o modelo small no processador (CPU," in saida and "int8" in saida
    assert modelo.compute_type == "int8"


def test_com_nvidia_usa_a_placa(whisper_falso, monkeypatch, capsys):
    from nucleo import whisper

    monkeypatch.setattr(whisper, "_cuda_disponivel", lambda: True)
    monkeypatch.setattr(whisper, "_liberar_dlls_cuda", lambda: None)
    _, onde = whisper.carregar_whisper(CFG, ["large-v3-turbo"])
    assert onde == "cuda" and whisper_falso[0].compute_type == "float16"
    assert "na placa de vídeo NVIDIA (CUDA, float16)" in capsys.readouterr().out


def test_dispositivo_cpu_nem_procura_placa(whisper_falso, monkeypatch):
    from nucleo import whisper

    monkeypatch.setattr(whisper, "_cuda_disponivel", lambda: pytest.fail("nao devia procurar a NVIDIA"))
    monkeypatch.setattr(whisper, "placas_sem_suporte", lambda: pytest.fail("nao devia procurar placas"))
    _, onde = whisper.carregar_whisper({**CFG, "dispositivo": "cpu"}, ["large-v3-turbo"])
    assert onde == "cpu"


# ------------------------------------------------------------------ threads do processador
def test_threads_automatico_e_escolhido(whisper_falso, monkeypatch, capsys):
    import os

    from nucleo import whisper

    monkeypatch.setattr(whisper, "nucleos_fisicos", lambda: 4)
    assert whisper.threads_do_processador({"whisper_threads": 0}) == 4  # automatico: um por nucleo fisico
    assert whisper.threads_do_processador({}) == 4
    assert whisper.threads_do_processador({"whisper_threads": "x"}) == 4  # valor estranho: automatico
    assert whisper.threads_do_processador({"whisper_threads": 2}) == 2
    assert whisper.threads_do_processador({"whisper_threads": 9999}) == (os.cpu_count() or 9999)  # nunca passa do PC

    monkeypatch.setattr(whisper, "_cuda_disponivel", lambda: False)
    monkeypatch.setattr(whisper, "placas_sem_suporte", lambda: [])
    modelo, _ = whisper.carregar_whisper({**CFG, "whisper_threads": 0}, ["large-v3-turbo"])
    assert modelo.extra["cpu_threads"] == 4
    assert "no processador (CPU, 4 threads, int8)" in capsys.readouterr().out


def test_nucleos_fisicos_sempre_da_um_numero():
    from nucleo import whisper

    assert whisper.nucleos_fisicos() >= 1


def test_threads_na_tela_de_configuracoes():
    from interface_web import paginas
    from interface_web.acoes import Aviso
    from nucleo.comum import carregar_config

    c = paginas.config_da_tela()
    assert c["whisper_threads"] == 0 and c["nucleos_fisicos"] >= 1 and c["nucleos_logicos"] >= 1
    paginas.acao_config("config_salvar", {"chave": "whisper_threads", "valor": "1"})
    assert carregar_config()["whisper_threads"] == 1
    for ruim in ("-1", "abc", "100000"):
        with pytest.raises(Aviso):
            paginas.acao_config("config_salvar", {"chave": "whisper_threads", "valor": ruim})
    paginas.acao_config("config_salvar", {"chave": "whisper_threads", "valor": ""})  # vazio = automatico
    assert carregar_config()["whisper_threads"] == 0


# ------------------------------------------------------------------ Juntar partes -> transcrever (interface nova)
def _esperar_tarefa(t, segundos=120):
    import time

    limite = time.time() + segundos
    while t.fim is None and time.time() < limite:
        time.sleep(0.2)
    assert t.fim is not None, "a tarefa nao terminou a tempo"


@pytest.mark.lento
@pytest.mark.parametrize("marcada", [True, False])
def test_juntar_com_a_caixinha_marcada_transcreve_depois(tmp_path, monkeypatch, marcada):
    """2 videos curtos de verdade (ffmpeg): juntar pela interface nova e, com a caixinha marcada, a transcricao (com
    a analise) comeca sozinha com o video juntado. Desmarcada, nao transcreve."""
    import shutil
    import subprocess
    import time

    from interface_web import extras

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg nao encontrado")
    partes = []
    for n, cor in enumerate(("red", "blue"), 1):
        arq = tmp_path / f"live parte {n}.mp4"
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        f"color=c={cor}:s=320x180:r=25:d=2", "-f", "lavfi", "-i", "sine=f=440:d=2",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(arq)],
                       check=True)  # fmt: skip
        partes.append(str(arq))

    pedidos = []
    monkeypatch.setattr(extras, "transcrever_videos", lambda videos, longo: pedidos.append((videos, longo)))
    t = extras.juntar(partes, "live completa", transcrever=marcada)
    _esperar_tarefa(t)
    assert t.fim == 0, "\n".join(t.linhas[-20:])
    saida = tmp_path / "live completa.mp4"
    assert saida.exists() and saida.stat().st_size > 0
    time.sleep(0.3)  # o passo seguinte roda logo depois de a tarefa marcar o fim
    assert pedidos == ([([str(saida)], True)] if marcada else [])


def test_passo_seguinte_so_quando_termina_sem_erro(monkeypatch):
    """O ao_terminar so roda se o processo terminou bem (e nao foi parado); se ele falhar, nada quebra."""
    import sys as _sys

    from interface_web import acoes

    feitos = []
    monkeypatch.setattr(acoes, "PY_CONSOLE", _sys.executable)
    import time

    # "python -m this" termina bem; um modulo que nao existe termina com erro
    for modulo, esperado in (("this", ["ok"]), ("modulo_que_nao_existe_1191", [])):
        feitos.clear()
        t = acoes.rodar_script(modulo, ao_terminar=lambda: feitos.append("ok"))
        _esperar_tarefa(t, 30)
        time.sleep(0.2)
        assert feitos == esperado

    def quebra():
        raise RuntimeError("sem video")

    t = acoes.rodar_script("this", ao_terminar=quebra)
    _esperar_tarefa(t, 30)
    assert t.fim == 0 and not t.erro  # o erro do passo seguinte vai para o log, a tarefa continua "pronta"
