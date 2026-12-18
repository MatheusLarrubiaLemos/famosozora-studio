# Testes da 1.15.0/1.15.1: transcricao de live longa em blocos (a % aparece desde o comeco e os tempos das falas
# continuam certos depois de cada bloco).
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np


class _WhisperFalso:
    """Uma fala a cada 60 s do audio recebido; guarda o tamanho de cada bloco."""

    def __init__(self):
        self.blocos = []

    def transcribe(self, audio, **op):
        dur = len(audio) / 16000
        self.blocos.append(dur)
        segs = []
        t = 10.0
        while t + 2 < dur:
            w = SimpleNamespace(start=t, end=t + 1.5, word=" oi")
            segs.append(SimpleNamespace(start=t, end=t + 2, text=" oi", words=[w]))
            t += 60
        return iter(segs), None


def test_live_longa_transcreve_em_blocos(monkeypatch, capsys):
    from nucleo import progresso, transcrever

    total = 2 * 3600.0 + 125
    silencio = 1800.0 - 7.3  # o ponto mais quieto perto do fim do 1o bloco

    def extrair(video, inicio=None, duracao=None):
        assert inicio is not None, "live longa nao pode mandar o audio inteiro de uma vez"
        fim = min(total, inicio + duracao)
        n = int(round((fim - inicio) * 16000))
        audio = np.full(n, 0.3, dtype=np.float32)
        quieto = int((silencio - inicio) * 16000)
        if 0 <= quieto < n:
            audio[max(0, quieto - 3200) : quieto + 3200] = 0.0
        return audio

    modelo = _WhisperFalso()
    monkeypatch.setattr(transcrever, "modelo_whisper", lambda: modelo)
    monkeypatch.setattr(transcrever, "ler_vocabulario", lambda: [])
    monkeypatch.setattr(transcrever, "extrair_audio", extrair)
    dados = transcrever.transcrever_audio("live.mp4", total)
    assert len(modelo.blocos) == 5 and max(modelo.blocos) <= transcrever.BLOCO_S + transcrever.MARGEM_S
    assert abs(modelo.blocos[0] - silencio) < 0.2  # cortou no silencio, nao no meio de uma fala
    assert abs(sum(modelo.blocos) - total) < 1  # nada do audio ficou de fora nem foi transcrito duas vezes
    inicios = [s["inicio"] for s in dados]
    assert inicios == sorted(inicios) and inicios[-1] > 7000  # tempos somados ao inicio de cada bloco
    assert dados[-1]["palavras"][0]["i"] == dados[-1]["inicio"]
    linhas = capsys.readouterr().out.splitlines()
    pcts = [progresso.ler_linha(linha)["pct"] for linha in linhas if progresso.ler_linha(linha)]
    assert pcts[0] == 0.0 and pcts == sorted(pcts) and 99 < pcts[-1] <= 100  # a % so anda para frente


def test_video_curto_continua_inteiro(monkeypatch):
    from nucleo import transcrever

    chamadas = []
    monkeypatch.setattr(transcrever, "modelo_whisper", _WhisperFalso)
    monkeypatch.setattr(transcrever, "ler_vocabulario", lambda: [])
    monkeypatch.setattr(transcrever, "extrair_audio",
                        lambda *a, **k: chamadas.append((a, k)) or np.zeros(16000 * 600, dtype=np.float32))  # fmt: skip
    dados = transcrever.transcrever_audio("curto.mp4", 600.0)
    assert chamadas == [(("curto.mp4",), {})] and len(dados) == 10


def test_ponto_de_corte_escolhe_o_silencio():
    from nucleo.transcrever import ponto_de_corte

    audio = np.ones(16000 * 60, dtype=np.float32)
    audio[16000 * 33 : 16000 * 34] = 0
    assert 33 * 16000 <= ponto_de_corte(audio, 30 * 16000, 10 * 16000) < 34 * 16000
    assert ponto_de_corte(audio[:100], 50, 10) == 50  # pouco audio: fica no alvo


def test_analise_diz_o_total_com_o_peso_de_cada_etapa(capsys):
    """A versao leve (etapa 1 de 8) pesa muito mais que as outras: a tela nao pode contar as 8 como iguais (dizia
    "falta 11 h" numa live de 14 h)."""
    from autoedit import analisar, base
    from nucleo.progresso import Andamento, ler_linha

    base.usar_pesos(analisar.PESOS_LONGO)
    try:
        base.progresso(1, 8, "Versão leve para o editor", 0.5)
    finally:
        base.usar_pesos(None)
    linha = capsys.readouterr().out.strip()
    lido = ler_linha(linha)
    assert lido["etapa"] == "Versão leve para o editor" and (lido["parte"], lido["total"]) == (1, 8)
    assert lido["pct"] == 20.0  # metade da etapa que pesa 40 de 100 (antes: 6,25%)
    # o tempo que falta: 1 min para fazer 1% do total -> faltam ~99 min (contando as 8 iguais seriam ~3 h 20 min)
    relogio = [0.0]
    a = Andamento("Transcrever", relogio=lambda: relogio[0])
    a.ler_ultima("[1/8] Versão leve para o editor  0.0%  |  total 0.0%")
    relogio[0] = 60.0
    a.ler_ultima("[1/8] Versão leve para o editor  2.5%  |  total 1.0%")
    assert a.retrato()["texto_falta"] == "falta 1 h 39 min" and a.pct == 1.0
    base.progresso(2, 8, "Som", 0.5)  # sem pesos: a linha e a de sempre
    assert "total" not in capsys.readouterr().out


def test_versao_leve_tenta_a_placa_inteira_e_depois_os_outros_jeitos(tmp_path, monkeypatch):
    from autoedit import proxy

    video = tmp_path / "live.mp4"
    video.write_bytes(b"x")
    usados = []

    def rodar_falso(cmd, dur, etapa, nome, cancelar):
        jeito = "gpu" if "scale_cuda" in " ".join(cmd) else ("x264" if "libx264" in cmd else "nvenc")
        usados.append(jeito)
        if jeito in respostas_ok:
            Path(cmd[-1]).write_bytes(b"proxy")
            return 0
        return 1

    monkeypatch.setattr(proxy, "_rodar", rodar_falso)
    monkeypatch.setattr(proxy, "achar_programa", lambda n: "ffmpeg")
    monkeypatch.setattr(proxy, "assinatura", lambda v: "a")
    monkeypatch.setattr(proxy, "nvenc_funciona", lambda *a: True)
    respostas_ok = {"gpu"}
    (tmp_path / "a1").mkdir()
    proxy.gerar_proxy(video, tmp_path / "a1", 100.0)
    assert usados == ["gpu"]
    usados.clear()
    respostas_ok = {"x264"}
    (tmp_path / "a2").mkdir()
    proxy.gerar_proxy(video, tmp_path / "a2", 100.0)
    assert usados == ["gpu", "nvenc", "x264"]
    assert json.loads((tmp_path / "a2" / "proxy.json").read_text(encoding="utf-8"))["codificador"] == "x264"
    monkeypatch.setattr(proxy, "nvenc_funciona", lambda *a: False)
    usados.clear()
    (tmp_path / "a3").mkdir()
    proxy.gerar_proxy(video, tmp_path / "a3", 100.0)
    assert usados == ["x264"]  # sem placa: direto no processador


def test_andamento_da_analise_parada_a_forca_nao_conta(tmp_path, monkeypatch):
    """1.15.2 (issue #29): depois do Parar, o arquivo de andamento ficava "vivo" por 30 s e o editor achava que a
    analise ainda rodava."""
    import time

    from autoedit import analisar
    from nucleo.comum import gravar_json
    from redes_sociais import estado

    (tmp_path / "analise").mkdir()
    gravar_json(tmp_path / "analise" / analisar.ARQ_ANDAMENTO,
                {"linha": "[1/8] Versão leve  5.0%  |  total 2.0%", "atualizado": time.time(), "pid": 4242})  # fmt: skip
    monkeypatch.setattr(estado, "pid_vivo", lambda pid: True)
    assert analisar.andamento(tmp_path)["linha"].startswith("[1/8]")
    from interface.aba_videos_longos import texto_analisando

    assert texto_analisando(tmp_path) == "Analisando 2%"
    monkeypatch.setattr(estado, "pid_vivo", lambda pid: False)
    assert analisar.andamento(tmp_path) is None and texto_analisando(tmp_path) == ""


def test_player_fechado_nao_da_erro_ao_pausar():
    from editor.player import PlayerMpv

    class MpvFechado:
        def __setattr__(self, nome, valor):
            raise RuntimeError("libmpv core has been shutdown")

    p = PlayerMpv.__new__(PlayerMpv)
    object.__setattr__(p, "mpv", MpvFechado())
    p.pausar()
    p.tocar()
