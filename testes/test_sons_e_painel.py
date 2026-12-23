# Sons criados pelo Studio e painel dos efeitos (Configuracoes): o dono ouve e aprova um por um, a origem de cada arquivo
# fica anotada, e cada efeito pode ser desligado, ajustado e visto num video dele.
# Os testes "lento" usam o ffmpeg de verdade: os sons tem que tocar no celular e a amostra tem que mostrar o efeito.
import json
import subprocess
import wave

import numpy as np
import pytest

from nucleo import comum, efeitos_video, pacote_sons
from shorts import biblioteca


@pytest.fixture
def pastas(tmp_path, monkeypatch):
    """As pastas do "PC" num lugar so do teste (sons, efeitos e configuracoes)."""
    efeitos, dados, config = tmp_path / "efeitos", tmp_path / "dados", tmp_path / "config"
    config.mkdir()
    for modulo in (comum, biblioteca):
        monkeypatch.setattr(modulo, "PASTA_EFEITOS", efeitos)
        monkeypatch.setattr(modulo, "PASTA_EFEITOS_APP", tmp_path / "do_app")
    monkeypatch.setattr(comum, "DADOS_APP", dados)
    monkeypatch.setattr(efeitos_video, "PASTA_CONFIG", config)
    return tmp_path


@pytest.fixture
def sem_ffmpeg(monkeypatch):
    monkeypatch.setattr(pacote_sons, "_amostras", lambda som: np.sin(np.arange(4800) / 9) * 0.5)


# ------------------------------------------------------------------ os sons
def test_cada_som_do_catalogo_tem_opcao_no_pacote():
    pede = {e["som"] for e in efeitos_video.catalogo()["efeitos"].values() if e["som"]}
    tem = {s["categoria"] for s in pacote_sons.SONS}
    assert pede <= tem and "transicao" in tem
    assert len({s["id"] for s in pacote_sons.SONS}) == len(pacote_sons.SONS)
    assert all(s["quando"].endswith(".") and s["dura"] <= 3 for s in pacote_sons.SONS)


def test_so_vai_para_os_videos_o_que_o_dono_aprovou(pastas, sem_ffmpeg, monkeypatch):
    feitos = pacote_sons.criar()
    assert len(feitos) == len(pacote_sons.SONS) and not pacote_sons.criar()  # da segunda vez ja estao prontos
    with wave.open(str(feitos[0])) as w:
        assert (w.getnchannels(), w.getframerate(), w.getnframes()) == (1, 48000, 4800)
    d = pacote_sons.lista()
    assert d["faltam"] == len(pacote_sons.SONS) and biblioteca.listar("efeito") == {}

    pacote_sons.aprovar("ding")
    assert list(biblioteca.listar("efeito")["ding"]) == ["ding/studio_ding.wav"]
    guardado = json.loads((comum.PASTA_EFEITOS / pacote_sons.ARQ_ORIGEM).read_text(encoding="utf-8"))
    assert "não precisa de crédito" in guardado["sons"]["ding/studio_ding.wav"]["licenca"]

    lixeira = []
    monkeypatch.setattr(
        "nucleo.limpeza.mandar_para_lixeira", lambda arqs, *a: lixeira.extend(arqs) or [a.unlink() for a in arqs]
    )
    pacote_sons.recusar("blip")
    assert not lixeira  # nunca tinha sido aprovado: nao tem o que tirar
    pacote_sons.recusar("ding")
    assert [a.name for a in lixeira] == ["studio_ding.wav"] and biblioteca.listar("efeito").get("ding") is None
    situacao = {s["id"]: s["situacao"] for s in pacote_sons.lista()["pacote"]}
    assert situacao["blip"] == situacao["ding"] == "recusado" and situacao["deslize"] == "ouvir"
    pacote_sons.aprovar("blip")  # mudou de ideia
    assert {s["id"]: s["situacao"] for s in pacote_sons.lista()["pacote"]}["blip"] == "aprovado"
    with pytest.raises(RuntimeError):
        pacote_sons.aprovar("nao_existe")


def test_o_dono_anota_de_onde_vieram_os_sons_dele(pastas):
    (comum.PASTA_EFEITOS / "impacto").mkdir(parents=True)
    (comum.PASTA_EFEITOS / "impacto" / "Batida.mp3").write_bytes(b"x")
    meu = pacote_sons.lista()["pasta"]
    assert meu == [{"rel": "impacto/Batida.mp3", "arquivo": str(comum.PASTA_EFEITOS / "impacto" / "Batida.mp3"),
                    "origem": "", "licenca": "", "tipo": ""}]  # fmt: skip
    pacote_sons.anotar_origem("impacto/Batida.mp3", "freesound", " https://freesound.org/s/1 ")
    meu = pacote_sons.lista()["pasta"][0]
    assert meu["origem"] == "Freesound (CC0): https://freesound.org/s/1" and meu["licenca"].startswith("CC0")
    for rel, tipo in (
        ("impacto/Batida.mp3", "outro"),
        ("impacto/sumiu.mp3", "dono"),
        ("impacto/Batida.mp3", "roubado"),
    ):
        with pytest.raises(RuntimeError):
            pacote_sons.anotar_origem(rel, tipo)


# ------------------------------------------------------------------ o painel dos efeitos
def test_painel_mostra_muda_e_volta_ao_padrao(pastas):
    d = efeitos_video.para_tela()
    por = {e["tipo"]: e for e in d["efeitos"]}
    assert por["raiva"]["faz"].startswith(
        "Entra rápido no rosto (1,25x) por 1 s, com um tremor curto, fica avermelhado"
    )
    assert por["falha"]["faz"].startswith("Congela a imagem por 0,9 s") and "zoom" not in por["falha"]["numeros"]
    assert "som_db" not in por["risada"]["numeros"] and por["susto"]["numeros"]["som_db"] == -6
    assert not any(e["mudou"] for e in d["efeitos"]) and d["da_para_voltar"]

    efeitos_video.mudar("raiva", "zoom", "1,4")
    efeitos_video.mudar("raiva", "ligado", False)
    efeitos_video.mudar("geral", "short_efeitos", "1")
    d = efeitos_video.para_tela()
    raiva = {e["tipo"]: e for e in d["efeitos"]}["raiva"]
    assert (
        raiva["numeros"]["zoom"] == 1.4 and not raiva["ligado"] and raiva["mudou"] and d["geral"]["short_efeitos"] == 1
    )
    efeitos_video.voltar_ao_padrao("raiva")
    raiva = {e["tipo"]: e for e in efeitos_video.para_tela()["efeitos"]}["raiva"]
    assert raiva["numeros"]["zoom"] == 1.25 and raiva["ligado"] and not raiva["mudou"]
    for errado in (("raiva", "zoom", 9), ("raiva", "zoom", "x"), ("raiva", "cor", "azul"), ("nada", "zoom", 1.2),
                   ("geral", "sinais_minimos", 0)):  # fmt: skip
        with pytest.raises(RuntimeError):
            efeitos_video.mudar(*errado)


def test_a_tela_e_a_ponte_usam_as_mesmas_acoes(pastas, sem_ffmpeg, monkeypatch):
    from interface_web import acoes, automacao, efeitos

    monkeypatch.setattr(efeitos, "rodar_script", lambda modulo, *a, **k: type("T", (), {"id": f"{modulo} {a}"})())
    assert acoes.executar("config", {})["sons_para_ouvir"] == len(pacote_sons.SONS)
    r = acoes.executar("config_efeito_mudar", {"tipo": "susto", "campo": "dura", "valor": 0.8})
    assert r["ok"] and {e["tipo"]: e for e in r["efeitos"]}["susto"]["numeros"]["dura"] == 0.8
    r = acoes.executar("config_efeito_mudar", {"tipo": "susto", "campo": "dura", "valor": 99})
    assert not r["ok"] and r["aviso"] == "Use um número de 0,3 a 8."
    assert acoes.executar("sons", {})["faltam"] == len(pacote_sons.SONS)
    assert acoes.executar("config_som_aprovar", {"id": "freada"})["faltam"] == len(pacote_sons.SONS) - 1
    som = comum.PASTA_EFEITOS / "falha" / "studio_freada.wav"
    monkeypatch.setattr("nucleo.comum.PASTA_EFEITOS", comum.PASTA_EFEITOS)
    assert acoes._arquivo_permitido(str(som)) == som.resolve()  # a tela consegue tocar
    assert acoes.executar("efeito_ver", {"tipo": "susto"})["tarefa"].startswith("nucleo.amostra_efeito")
    assert not acoes.executar("efeito_ver", {"tipo": "nada"})["ok"]
    # pela ponte da para ver, mas aprovar som e mudar efeito e so do dono, na tela
    assert automacao.executar("efeitos", {})["ok"] and automacao.executar("sons", {})["ok"]
    for acao in ("config_som_aprovar", "config_som_recusar", "config_efeito_mudar"):
        assert not automacao.executar(acao, {"id": "ding", "tipo": "raiva", "campo": "ligado", "valor": False})["ok"]


# ------------------------------------------------------------------ com o ffmpeg de verdade
def _amostras(arq) -> np.ndarray:
    with wave.open(str(arq)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768


@pytest.mark.lento
def test_sons_tocam_no_celular_e_nao_estalam(pastas):
    """Alto-falante de celular quase nao toca abaixo de 300 Hz: som so de grave sumiria no Short."""
    pacote_sons.criar()
    for som in pacote_sons.SONS:
        x = _amostras(pacote_sons.pasta_para_ouvir() / f"{som['id']}.wav")
        assert abs(len(x) / 48000 - som["dura"]) < 0.01 and abs(20 * np.log10(np.abs(x).max()) + 1) < 0.2, som["id"]
        assert abs(x[0]) < 0.01 and abs(x[-1]) < 0.01, f"{som['id']}: comeca ou termina com estalo"
        espectro = np.fft.rfft(x)
        espectro[np.fft.rfftfreq(len(x), 1 / 48000) < 300] = 0
        alto = np.fft.irfft(espectro, len(x))

        def maior(y):  # os 50 ms mais fortes
            return max(np.sqrt((y[k : k + 2400] ** 2).mean()) for k in range(0, max(1, len(y) - 2400), 480))

        assert 20 * np.log10(maior(alto) / maior(x)) > pacote_sons.NO_CELULAR, f"{som['id']}: some no celular"


@pytest.mark.lento
def test_amostra_mostra_o_efeito_num_video_do_dono(pastas, monkeypatch):
    from autoedit import eventos
    from autoedit.base import gravar_cache
    from nucleo import amostra_efeito
    from nucleo.video import duracao_video

    projetos = pastas / "shorts"
    pasta, video = projetos / "Live", pastas / "live.mp4"
    (pasta / "analise").mkdir(parents=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=30", "-f", "lavfi", "-i",
                    "sine=f=300:d=30,volume=0.05", "-shortest", "-preset", "ultrafast", str(video)], check=True)  # fmt: skip
    comum.gravar_json(pasta / "projeto.json", {"video": str(video), "camera_area": [0.02, 0.6, 0.25, 0.35]})
    gravar_cache(pasta / "analise" / eventos.ARQ_EVENTOS, video, eventos.VERSAO,
                 {"eventos": [{"tipo": "risada", "inicio": 5.0, "fim": 6.0, "forca": 0.9},
                              {"tipo": "grito", "inicio": 20.0, "fim": 21.0, "forca": 0.8}]})  # fmt: skip
    monkeypatch.setattr(comum, "PASTA_SHORTS", projetos)
    monkeypatch.setattr(comum, "PASTA_CANAL", pastas)
    d = amostra_efeito.montar("raiva", lambda *_: None)
    assert (d["segundo"], d["combina"], d["falta_som"]) == (20.0, True, True)  # o grito, nao a risada
    pronto = amostra_efeito.pasta_das_amostras() / "raiva.mp4"
    assert abs(duracao_video(pronto) - 5.0) < 0.15

    from interface_web import efeitos

    a = efeitos.efeitos()["amostras"]["raiva"]
    assert a["em_dia"] and a["arquivo"] == str(pronto)
    efeitos_video.mudar("raiva", "a_cada_min", 9)  # nao muda a imagem
    assert efeitos.efeitos()["amostras"]["raiva"]["em_dia"]
    efeitos_video.mudar("raiva", "zoom", 1.5)
    assert not efeitos.efeitos()["amostras"]["raiva"]["em_dia"]

    pacote_sons.aprovar("freada")
    d = amostra_efeito.montar("falha", lambda *_: None)  # congela: o video ganha o tempo parado, com o som do efeito
    assert d["som"] == "falha/studio_freada.wav" and not d["falta_som"]
    pronto = amostra_efeito.pasta_das_amostras() / "falha.mp4"
    assert abs(duracao_video(pronto) - 5.9) < 0.15

    def cinza(t):  # quanta cor tem o quadro
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(pronto), "-frames:v", "1", "-vf", "scale=64:36",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True)  # fmt: skip
        q = np.frombuffer(r.stdout, np.uint8).reshape(-1, 3).astype(int)
        return float((q.max(1) - q.min(1)).mean())

    assert cinza(1.0) > 60 and cinza(2.4) < 6 and cinza(3.5) > 60  # so o pedaco congelado fica em preto e branco
