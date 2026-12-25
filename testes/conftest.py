# Preparacao dos testes: antes de abrir qualquer parte do Studio, troca a pasta do app
# (%LOCALAPPDATA%\FamosoZora Studio) e a pasta de trabalho por pastas temporarias.
# Assim os testes nunca mexem nos seus videos, projetos, ajustes ou configuracoes de verdade.
import gc
import json
import os
import sys
import tempfile
import threading
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
TEMP = Path(tempfile.mkdtemp(prefix="famosozora_testes_"))
os.environ["STUDIO_SEM_CLAUDE"] = "1"  # nenhum teste chama o Claude de verdade, nem nos programas que ele abre
os.environ["LOCALAPPDATA"] = str(TEMP / "localappdata")
PASTA_TRABALHO = TEMP / "pasta_de_trabalho"
(TEMP / "localappdata" / "FamosoZora Studio").mkdir(parents=True)
(TEMP / "localappdata" / "FamosoZora Studio" / "ajustes.json").write_text(
    json.dumps({"pasta_trabalho": str(PASTA_TRABALHO), "ultima_versao_vista": "teste", "perguntou_gpu": True}),
    encoding="utf-8",
)
sys.path.insert(0, str(RAIZ / "app"))


def pytest_configure(config):
    config.addinivalue_line("markers", "lento: teste demorado (usa ffmpeg e Whisper; rode com -m lento)")


JANELAS = []  # a tela de teste que acabou de fechar (test_telas.studio)


def pytest_runtest_logfinish(nodeid, location):
    """Depois de um teste de tela: recolhe a janela dele aqui, na linha principal, e espera o que ela deixou rodando em
    segundo plano. Se o Python recolher a janela em outra linha, o Tcl derruba todos os testes de uma vez ("Aborted",
    "Tcl_AsyncDelete: async handler deleted by the wrong thread")."""
    if not JANELAS:
        return
    JANELAS.clear()
    gc.collect()
    for linha in threading.enumerate():
        if linha.daemon and "MPV" not in linha.name:  # (a do player vive ate o fim)
            linha.join(15)
    gc.collect()


@pytest.fixture
def pasta_temp(tmp_path):
    return tmp_path


@pytest.fixture
def config_temporaria(tmp_path, monkeypatch):
    """Faz as listas (correcoes, censura) deste "PC" ficarem numa pasta temporaria."""
    from autoedit import predefinicoes
    from nucleo import comum
    from shorts import censura, revisao

    pasta = tmp_path / "configuracoes"
    pasta.mkdir()
    for modulo in (comum, censura, revisao, predefinicoes):
        monkeypatch.setattr(modulo, "PASTA_CONFIG", pasta)
    return pasta


# usadas por mais de um arquivo de teste (1.20.0 e 1.21.0)
@pytest.fixture
def sem_ffprobe(monkeypatch):
    """Os videos destes testes sao de mentira (e o GitHub nao tem ffmpeg nos testes rapidos): nada de medir."""
    from nucleo import video
    from videos_longos import pedido_edicao

    for modulo in (video, pedido_edicao):  # (o pedido_edicao guarda a funcao com ele)
        monkeypatch.setattr(modulo, "duracao_video", lambda _arq: 0.0)


@pytest.fixture
def serie_na_tela(tmp_path, sem_ffprobe):
    """Uma serie com 3 episodios (videos de mentira), zonas, palavras e um roteiro pronto."""
    import shutil

    from autoedit import zonas as zn
    from nucleo.comum import PASTA_SHORTS, gravar_json
    from videos_longos import perfil_serie
    from videos_longos import revisao_serie as rev
    from videos_longos import serie_melhores as sm

    # comeca do zero: a pasta de trabalho dos testes e uma so, e outro teste pode ter publicado ou mudado o perfil
    shutil.rmtree(sm.pasta_da_serie("Jogo Y"), ignore_errors=True)
    perfil_serie.arquivo("Jogo Y").unlink(missing_ok=True)
    playlist = tmp_path / "Jogo Y"
    playlist.mkdir()
    for ep in (1, 2, 3):
        (playlist / f"{ep:02d} - parte.mp4").write_bytes(b"x" * ep)
    pasta = sm.criar(playlist, "Jogo Y")
    for f in sm.fontes(pasta):
        sm.anotar_episodio(f, "Jogo Y")
        projeto = json.loads((f["pasta"] / "projeto.json").read_text(encoding="utf-8"))
        gravar_json(f["pasta"] / "projeto.json", {**projeto, "duracao": 600})
        palavras = [{"i": 10.0 * k, "f": 10.0 * k + 0.6, "p": "oi"} for k in range(60)]
        gravar_json(f["pasta"] / "transcricao.json",
                    {"segmentos": [{"inicio": p["i"], "fim": p["f"], "texto": "oi", "palavras": [p]} for p in palavras]})
        (f["pasta"] / "analise").mkdir(exist_ok=True)
        gravar_json(f["pasta"] / "analise" / zn.ARQUIVO, {"versao": zn.VERSAO, "zonas": [
            {"inicio": 0, "fim": 20, "tipo": "intro"}, {"inicio": 560, "fim": 600, "tipo": "despedida"}]})  # fmt: skip
    projeto = json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))
    gravar_json(pasta / "projeto.json", {**projeto, "fontes": [{**f, "duracao": 600} for f in projeto["fontes"]]})
    cands = [{"id": f"ep{e:02d}_{k:02d}", "ep": e, "inicio": 61.0 + 100 * k, "fim": 98.0 + 100 * k, "nota": 9 - k,
              "pico": 80.0 + 100 * k, "titulo": f"lance {e}.{k}", "tipo": "papo" if k == 3 else "fail",
              "clima": "engracado"} for e in (1, 2, 3) for k in range(4)]  # fmt: skip
    ordem = [m["id"] for m in cands if not m["id"].endswith("_02")]
    rot = {"versao": 1, "candidatos": cands, "ordem": ordem, "ordem_original": list(ordem), "titulo": "T",
           "blocos": [{"ep": e, "cartela": f"EP {e}", "clima_musica": "engracado"} for e in (1, 2, 3)],
           "duracao": {"alvo": 300, "material_bom": 400, "texto": "x"}}  # fmt: skip
    rot = rev.refazer(rot, rev.contexto(pasta)["conf"])
    gravar_json(pasta / "roteiro.json", rot)
    assert (PASTA_SHORTS / pasta.name).is_dir()
    return pasta
