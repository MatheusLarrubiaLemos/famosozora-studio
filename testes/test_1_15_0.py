# Testes da 1.15.0/1.15.1: transcricao de live longa em blocos (a % aparece desde o comeco e os tempos das falas
# continuam certos depois de cada bloco).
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
