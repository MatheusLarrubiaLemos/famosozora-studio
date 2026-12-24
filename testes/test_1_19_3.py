# Testes da 1.19.3: a analise da live mais rapida sem perder qualidade. A imagem le so os quadros-chave da versao
# leve; som + imagem + miniaturas rodam juntos; as 3 partes do Claude rodam juntas; a versao leve comeca junto com
# a transcricao (no "Transcrever + analisar"). A tela continua vendo uma linha de andamento so.
import threading
import time
from pathlib import Path

import pytest


@pytest.fixture
def sem_pesos():
    from autoedit import base

    yield base
    base.usar_pesos(None)


def test_grupo_mostra_uma_linha_so_com_a_porcentagem_do_grupo(capsys, sem_pesos):
    from autoedit import analisar
    from nucleo.progresso import ler_linha

    base = sem_pesos
    base.usar_pesos(analisar.PESOS_LONGO)  # 40, 12, 18, 4 ...
    base.progresso(1, 8, "Versão leve para o editor", 1.0)
    with base.em_grupo("Som, imagem e miniaturas", (2, 3, 4)):
        base.progresso(2, 8, "Som", 1.0)  # 1.0 sempre aparece (nao espera os 0,3 s)
        base.progresso(3, 8, "Imagem", 1.0)
    linhas = capsys.readouterr().out.strip().splitlines()
    lido = ler_linha(linhas[-1])
    # a linha e do grupo: parte 2 de 8, com o som (12) e a imagem (18) prontos e as miniaturas (4) nao
    assert lido["etapa"] == "Som, imagem e miniaturas" and (lido["parte"], lido["total"]) == (2, 8)
    assert "88.2%" in linhas[-1]  # (12 + 18) / 34 do grupo
    assert lido["pct"] == 70.0  # 40 + 12 + 18 de 100 no total
    # fora do grupo, volta ao jeito de sempre
    base.progresso(5, 8, "Cenas", 1.0)
    assert ler_linha(capsys.readouterr().out.strip())["etapa"] == "Cenas"


def test_etapas_guardadas_contam_como_prontas(capsys, sem_pesos):
    base = sem_pesos
    base.usar_pesos((40, 12, 18, 4, 10, 6, 6, 4))
    base.progresso(5, 8, "Cenas", 0.0)  # 1 a 4 vieram do que ja estava guardado (nao avisaram nada)
    assert "total 74.0%" in capsys.readouterr().out


def test_calado_nao_escreve_e_entrega_a_fracao(capsys, sem_pesos):
    base = sem_pesos
    vistas = []
    with base.calado(vistas.append):
        base.progresso(1, 8, "Versão leve", 0.25)
    assert vistas == [0.25] and capsys.readouterr().out == ""
    base.progresso(1, 8, "Versão leve", 1.0)  # fora do calado: escreve
    assert "Versão leve" in capsys.readouterr().out


def test_juntas_roda_ao_mesmo_tempo_e_o_erro_para_as_outras():
    from autoedit.analisar import juntas

    barreira = threading.Barrier(3, timeout=5)  # so passa se as 3 estiverem rodando ao mesmo tempo
    evento = threading.Event()
    r = juntas({k: (lambda k=k: (barreira.wait(), k)[1]) for k in "abc"}, evento)
    assert r == {"a": "a", "b": "b", "c": "c"} and not evento.is_set()

    parou = []

    def demorada():
        for _ in range(500):
            if evento.is_set():
                parou.append(True)
                return "parei"
            time.sleep(0.01)
        return "nao parou"

    def com_erro():
        time.sleep(0.05)
        raise ValueError("deu ruim")

    with pytest.raises(ValueError):
        juntas({"demorada": demorada, "erro": com_erro}, evento)
    assert parou  # o erro de uma avisou a outra na hora


def test_imagem_le_tudo_de_novo_se_faltarem_quadros_chave(monkeypatch, tmp_path):
    from autoedit import sinais_video

    video = tmp_path / "proxy.mp4"
    video.write_bytes(b"x")
    chamadas = []

    def medir_falso(video, dur, inicio, fim, camera, gameplay, cancelar, etapa, so_chave):
        chamadas.append(so_chave)
        n = 10 if so_chave else int(dur * sinais_video.QPS)  # a versao leve veio sem os quadros-chave esperados
        return {"inicio": 0.0, "passo": 0.5, "movimento": [0.1] * n, "brilho": [0.5] * n, "trocas": []}

    monkeypatch.setattr(sinais_video, "_medir", medir_falso)
    r = sinais_video.medir(video, tmp_path, 100.0, so_quadros_chave=True)
    assert chamadas == [True, False] and len(r["movimento"]) == 200
    chamadas.clear()
    (tmp_path / "imagem.json").unlink()
    sinais_video.medir(video, tmp_path, 100.0)  # o video original (janela de Short): le todos, como antes
    assert chamadas == [False]


def _analise_falsa(monkeypatch, tmp_path, barreira_234=None, barreira_567=None):
    """analisar_longo com cada etapa trocada por uma falsa que anota o que rodou."""
    from autoedit import (
        analisar,
        classificar_cenas,
        classificar_fala,
        decidir_cortes,
        melhores_momentos,
        proxy,
        sinais_audio,
        sinais_video,
        versoes,
    )

    video = tmp_path / "live.mp4"
    video.write_bytes(b"x")
    rodou = []

    def etapa_falsa(nome, resultado, barreira=None):
        def f(*a, **k):
            if barreira is not None:
                barreira.wait()
            rodou.append((nome, k.get("so_quadros_chave")))
            return resultado

        return f

    monkeypatch.setattr(analisar, "info_projeto", lambda pasta: (video, 100.0))
    monkeypatch.setattr(analisar, "palavras_do_projeto", lambda pasta: [])
    monkeypatch.setattr(proxy, "gerar_proxy", etapa_falsa("proxy", tmp_path / "proxy.mp4"))
    monkeypatch.setattr(sinais_audio, "medir", etapa_falsa("som", {"som": 1}, barreira_234))
    monkeypatch.setattr(sinais_video, "medir", etapa_falsa("imagem", {"imagem": 1}, barreira_234))
    monkeypatch.setattr(proxy, "gerar_miniaturas", etapa_falsa("miniaturas", {}, barreira_234))
    monkeypatch.setattr(decidir_cortes, "Linha", lambda *a: type("L", (), {"sem_certeza": None, "palavras": []})())
    monkeypatch.setattr(classificar_cenas, "classificar", etapa_falsa("cenas", {"cenas": []}, barreira_567))
    monkeypatch.setattr(classificar_fala, "classificar",
                        etapa_falsa("fala", {"papo_fora": [], "introducao": None}, barreira_567))  # fmt: skip
    monkeypatch.setattr(melhores_momentos, "classificar", etapa_falsa("melhores", {"momentos": []}, barreira_567))
    monkeypatch.setattr(versoes, "sugestoes", lambda *a: [])
    monkeypatch.setattr(analisar, "gravar_no_edicao", lambda *a: None)
    return analisar, rodou


def test_analise_roda_os_grupos_ao_mesmo_tempo(monkeypatch, tmp_path):
    # a barreira so deixa passar se as 3 etapas do primeiro grupo estiverem rodando juntas (senao: erro em 5 s)
    analisar, rodou = _analise_falsa(monkeypatch, tmp_path, threading.Barrier(3, timeout=5))
    r = analisar.analisar_longo(tmp_path)
    nomes = [n for n, _ in rodou]
    assert nomes[0] == "proxy" and set(nomes[1:4]) == {"som", "imagem", "miniaturas"}
    assert set(nomes[4:]) == {"cenas", "fala", "melhores"}
    assert nomes.index("fala") < nomes.index("melhores")  # a leitura da conversa ja traz os momentos
    assert ("imagem", True) in rodou  # a imagem le so os quadros-chave da versao leve
    assert {"som", "imagem", "miniaturas", "cenas", "fala", "melhores"} <= set(r["tempos"])


def test_analise_espera_a_versao_leve_adiantada(monkeypatch, tmp_path, capsys):
    from autoedit import proxy

    analisar, rodou = _analise_falsa(monkeypatch, tmp_path)
    liberar = threading.Event()
    gerar_falso = proxy.gerar_proxy

    def gerar_devagar(video, pa, dur, cancelar=None, etapa=(1, 1)):
        from autoedit.base import progresso

        progresso(*etapa, "Versão leve para o editor", 0.5)  # no fundo: so vai para a fracao (calado)
        liberar.wait(5)
        return gerar_falso(video, pa, dur, cancelar, etapa)

    monkeypatch.setattr(proxy, "gerar_proxy", gerar_devagar)
    adiantada = proxy.VersaoLeveAdiantada(tmp_path / "live.mp4", tmp_path, 100.0)
    time.sleep(0.2)
    assert adiantada.rodando() and adiantada.fracao == 0.5
    assert capsys.readouterr().out == ""  # a tela continua mostrando a transcricao
    threading.Timer(1.5, liberar.set).start()
    monkeypatch.setattr(proxy, "gerar_proxy", gerar_falso)  # a etapa 1 da analise: a versao leve ja esta pronta
    r = analisar.analisar_longo(tmp_path, adiantada=adiantada)
    assert "[1/8] Versão leve para o editor   50.0%" in capsys.readouterr().out  # mostrou a % enquanto esperava
    assert r["tempos"]["espera_versao_leve"] >= 1.0 and not adiantada.rodando()


def test_versao_leve_adiantada_para_quando_a_transcricao_para(monkeypatch, tmp_path):
    from autoedit import proxy

    def gerar_ate_cancelar(video, pa, dur, cancelar=None, etapa=(1, 1)):
        while not cancelar():
            time.sleep(0.01)
        raise proxy.Cancelado()

    monkeypatch.setattr(proxy, "gerar_proxy", gerar_ate_cancelar)
    adiantada = proxy.VersaoLeveAdiantada(tmp_path / "live.mp4", tmp_path, 100.0)
    adiantada.parar()
    assert not adiantada.rodando() and isinstance(adiantada.erro, proxy.Cancelado)


def test_quando_adiantar_a_versao_leve(monkeypatch):
    from autoedit import proxy

    monkeypatch.setattr(proxy, "nvenc_funciona", lambda *a: True)
    assert proxy.adiantar_durante_transcricao({}, ffmpeg="ffmpeg")  # padrao "auto": com placa, sim
    assert not proxy.adiantar_durante_transcricao({"autoedit_versao_leve_junto": "nunca"}, ffmpeg="ffmpeg")
    monkeypatch.setattr(proxy, "nvenc_funciona", lambda *a: False)
    assert not proxy.adiantar_durante_transcricao({}, ffmpeg="ffmpeg")  # sem placa: o processador e do Whisper
    assert proxy.adiantar_durante_transcricao({"autoedit_versao_leve_junto": "sempre"}, ffmpeg="ffmpeg")


def test_transcrever_so_adianta_com_analisar(monkeypatch, tmp_path):
    from autoedit import proxy
    from nucleo import transcrever

    criadas = []
    monkeypatch.setattr(proxy, "adiantar_durante_transcricao", lambda cfg: True)
    monkeypatch.setattr(proxy, "VersaoLeveAdiantada", lambda *a: criadas.append(a) or "adiantada")
    monkeypatch.setattr(transcrever, "ANALISAR", False)
    assert transcrever.adiantar_versao_leve(tmp_path / "v.mp4", tmp_path, 10.0) is None
    monkeypatch.setattr(transcrever, "ANALISAR", True)
    assert transcrever.adiantar_versao_leve(tmp_path / "v.mp4", tmp_path, 10.0) == "adiantada"
    assert criadas and criadas[0][1] == Path(tmp_path) / "analise"


@pytest.mark.lento
def test_quadros_chave_dao_os_mesmos_cortes(tmp_path):
    """Com o ffmpeg de verdade: ler so os quadros-chave da versao leve sugere exatamente os mesmos cortes."""
    import amostra_autoedit

    from autoedit import decidir_cortes, predefinicoes, proxy, sinais_audio, sinais_video

    a = amostra_autoedit.gerar(tmp_path / "live.mp4")
    px = proxy.gerar_proxy(a["video"], tmp_path, a["duracao"])
    som = sinais_audio.medir(px, tmp_path, a["duracao"])
    palavras = [(w["i"], w["f"]) for w in a["palavras"]]
    imgs = [sinais_video._medir(px, a["duracao"], 0.0, None, a["camera_area"], None, None, (1, 1), chave)
            for chave in (False, True)]  # fmt: skip
    assert abs(len(imgs[0]["movimento"]) - len(imgs[1]["movimento"])) <= 2
    assert imgs[0]["trocas"] == imgs[1]["trocas"]
    for tipo in ("longo", "short"):
        cortes = [
            [
                (s["inicio"], s["fim"], s["acao"])
                for s in decidir_cortes.decidir(
                    decidir_cortes.Linha(0.0, a["duracao"], palavras, som, img), predefinicoes.da(tipo), []
                )
            ]
            for img in imgs
        ]
        assert cortes[0] == cortes[1] and cortes[0]
