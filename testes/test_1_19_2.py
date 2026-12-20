# Testes da 1.19.2: a transcricao diz no log onde roda de verdade (placa NVIDIA ou processador), avisa quando a
# placa de video e Intel/AMD (o Whisper nao usa) e escolhe as threads do processador (Configuracoes > Transcricao).
import sys
import types
from pathlib import Path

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


def test_threads_na_tela_de_configuracoes(config_temporaria):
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


# ------------------------------------------------------------------ medir a velocidade da transcricao
def test_medir_threads_e_parecido(monkeypatch):
    from nucleo import medir_transcricao as m
    from nucleo import whisper

    monkeypatch.setattr(whisper, "nucleos_fisicos", lambda: 4)
    monkeypatch.setattr(m.os, "cpu_count", lambda: 8)
    assert m.threads_pedidas("logicos,fisicos") == [8, 4]
    assert m.threads_pedidas("fisicos, 4, 6") == [4, 6]  # sem repetir
    with pytest.raises(SystemExit):
        m.threads_pedidas("muitas")
    assert m.parecido("Oi galera tudo bem", "oi galera tudo bem") == 1.0
    assert 0.5 < m.parecido("oi galera tudo bem", "oi galera tudo certo") < 1.0


@pytest.mark.lento
def test_medir_de_ponta_a_ponta(tmp_path, monkeypatch, whisper_falso, capsys):
    """Video curto de verdade (ffmpeg), Whisper falso: roda o script inteiro e grava o resultado e os textos."""
    import json
    import shutil
    import subprocess

    from nucleo import medir_transcricao as m
    from nucleo import transcrever, whisper

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg nao encontrado")
    video = tmp_path / "live.mp4"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=6",
                    "-f", "lavfi", "-i", "color=c=black:s=160x90:r=10:d=6", "-c:a", "aac", "-c:v", "libx264",
                    "-shortest", str(video)], check=True)  # fmt: skip

    class Seg:
        text = " oi galera "

    _ModeloFalso.transcribe = lambda self, audio, **k: (iter([Seg()]), None)
    monkeypatch.setattr(whisper, "placas_sem_suporte", lambda: ["Intel(R) Iris(R) Xe Graphics"])
    monkeypatch.setattr(m, "DADOS_APP", tmp_path / "dados")
    monkeypatch.setattr(transcrever, "ler_vocabulario", lambda: [])
    monkeypatch.setattr(sys, "argv", ["medir", str(video), "--minutos", "0.05", "--modelos", "tiny,small",
                                      "--threads", "1,2"])  # fmt: skip
    try:
        m.main()
    finally:
        _ModeloFalso.transcribe = lambda self, audio, **k: (iter([]), None)
    saida = capsys.readouterr().out
    assert "Intel(R) Iris(R) Xe Graphics (o Whisper não usa)" in saida and "Velocidade =" in saida
    pasta = next((tmp_path / "dados" / "medicoes").iterdir())
    r = json.loads((pasta / "resultado.json").read_text(encoding="utf-8"))
    assert [(x["modelo"], x["threads"]) for x in r["rodadas"]] == [("tiny", 1), ("tiny", 2), ("small", 1), ("small", 2)]
    assert all(x["texto_igual_ao_primeiro"] == 1.0 for x in r["rodadas"])
    assert (pasta / "small - 2 threads.txt").read_text(encoding="utf-8") == "oi galera"
    assert [c.extra["cpu_threads"] for c in whisper_falso] == [1, 2, 1, 2]


# ------------------------------------------------------------------ medir pela ponte do Claude (Cowork)
def test_medir_pela_ponte(tmp_path, monkeypatch):
    """O Cowork pede "medir_transcricao" por arquivo: vira a tarefa do script, com o resultado na pasta de trabalho
    (automacao/medicoes, onde o Cowork enxerga). Valores errados viram aviso, sem rodar nada."""
    from interface_web import acoes, automacao
    from nucleo.comum import PASTA_CANAL, PASTA_VIDEOS

    PASTA_VIDEOS.mkdir(parents=True, exist_ok=True)
    (PASTA_VIDEOS / "live.mp4").write_bytes(b"x")
    pedidos = []

    def falso(modulo, *args, projeto="", depois=None):
        pedidos.append((modulo, [str(a) for a in args]))
        return acoes.Tarefa("Medir a transcrição", projeto, modulo, args)

    monkeypatch.setattr(acoes, "rodar_script", falso)
    r = automacao.executar("medir_transcricao", {"video": "videos/live.mp4"})
    assert r["ok"] and r["tarefa"] and r["resultado_em"] == "automacao/medicoes", r
    modulo, args = pedidos[0]
    assert modulo == "nucleo.medir_transcricao" and Path(args[0]) == PASTA_VIDEOS / "live.mp4"
    assert args[1:] == ["--minutos", "5", "--modelos", "small,large-v3-turbo", "--threads", "logicos,fisicos",
                        "--saida", str(PASTA_CANAL / "automacao" / "medicoes")]  # fmt: skip
    for ruim, trecho in (({"video": "videos/nao_existe.mp4"}, "Não achei o vídeo"),
                         ({"video": "videos/live.mp4", "minutos": "muito"}, "número"),
                         ({"video": "videos/live.mp4", "minutos": 90}, "0.5 a 30"),
                         ({"video": "videos/live.mp4", "modelos": "small; del"}, "modelos"),
                         ({"video": "videos/live.mp4", "threads": "todas"}, "threads")):  # fmt: skip
        r = automacao.executar("medir_transcricao", ruim)
        assert not r["ok"] and trecho in r["aviso"], (ruim, r)
    assert len(pedidos) == 1  # nenhum pedido errado rodou
    assert "`medir_transcricao`" in (Path(__file__).resolve().parent.parent / "docs" / "AUTOMACAO.md").read_text(
        encoding="utf-8"
    )
