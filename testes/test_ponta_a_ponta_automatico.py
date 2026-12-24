# O MODO AUTOMATICO DE PONTA A PONTA (lento, uns 2 minutos): uma gravacao colocada na pasta vira Shorts e episodio sem nenhum
# clique, com o motor, a analise e o ffmpeg de verdade (o Whisper e o Claude sao de mentira: testes/amostra_automatico.py).
# Outro "Studio", ao mesmo tempo, e morto no tranco no meio de varios passos, e o Claude dele comeca sem limite.
import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

import amostra_autoedit
import amostra_automatico as amostra
import pytest
from conftest import TEMP

pytestmark = [
    pytest.mark.lento,
    pytest.mark.skipif(os.name == "nt" or not shutil.which("ffmpeg"), reason='o "claude" de mentira so roda no Linux'),
]
NOME = "Zerei 100% #3, é tetra & fim"  # tudo o que ja deu problema em nome de arquivo
MATAR_EM = ("transcrever", "analisar", "gerar_shorts", "gerar_episodio", "embalar")


def _matar_no_meio(amb: dict) -> list:
    """Mata o Studio (sem aviso, como uma queda de luz) assim que cada passo comeca. Devolve onde matou."""
    matou = []
    for passo in MATAR_EM:
        proc = amostra.studio(amb, tempo=240)
        for linha in proc.stdout:
            if linha.startswith("ESTADO=") and passo in json.loads(linha[7:])["rodando"]:
                time.sleep(0.8)  # deixa o passo comecar a trabalhar
                proc.send_signal(signal.SIGKILL)
                matou.append(passo)
                break
            if passo == "analisar" and linha.startswith("ESTADO="):
                (amb["base"] / "sem_limite").unlink(missing_ok=True)
        proc.wait()
        proc.stdout.close()
    return matou


@pytest.fixture(scope="module")
def rodou():
    amb = {n: amostra.montar(TEMP / f"automatico_{n}") for n in ("direto", "caindo")}
    video = TEMP / "live da amostra.mp4"
    amostra_autoedit.gerar(video, largura=1280, altura=720)
    shutil.copy2(video, amb["caindo"]["gravacoes"] / "Live da amostra.mp4")
    shutil.copy2(video, amb["direto"]["gravacoes"] / f"{NOME}.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-t", "130", "-c", "copy",
                    str(amb["direto"]["gravacoes"] / "sem fala.mkv")], check=True)  # fmt: skip
    (amb["direto"]["gravacoes"] / "quebrada.mp4").write_bytes(b"isto nao e um video" * 5000)
    direto = amostra.studio(amb["direto"], itens=3)
    matou = _matar_no_meio(amb["caindo"])
    caindo = amostra.terminar(amostra.studio(amb["caindo"]))
    return {"amb": amb, "direto": amostra.terminar(direto), "caindo": caindo, "matou": matou}


def _duracao(arq) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(arq)],
                       capture_output=True, text=True)  # fmt: skip
    return float(r.stdout)


def test_a_gravacao_fica_pronta_sem_nenhum_clique(rodou):
    r, amb = rodou["direto"], rodou["amb"]["direto"]
    por_nome = {i["nome"]: i for i in r["itens"]}
    assert por_nome[NOME]["situacao"] == "pronto" and por_nome["quebrada.mp4"]["situacao"] == "precisa"
    muda = por_nome["sem fala"]  # live sem ninguem falando: nao trava a fila, e o que faltar vem explicado
    assert muda["situacao"] in ("pronto", "precisa"), r["diario"]
    prontos = {v["video"]: v for v in r["prontos"] if v["live"] == NOME}
    assert set(prontos) == {"short:1", "short:2", "longo:ep1"}
    assert all(_duracao(v["arquivo"]) > 5 and v["titulo"] for v in prontos.values())
    assert len(prontos["longo:ep1"]["titulos"]) == 5 and Path(prontos["longo:ep1"]["thumb"]).is_file()
    assert len(r["avisos"]) == 3  # um por gravacao
    # o original ficou onde estava, sem copia, e nada foi para a publicacao
    assert (amb["gravacoes"] / f"{NOME}.mp4").is_file()
    assert not list((amb["trabalho"] / "videos").glob("*.mp4"))
    assert not list((amb["trabalho"] / "publicar").glob("*/*")) if (amb["trabalho"] / "publicar").exists() else True


def test_caiu_no_meio_de_cada_passo_e_continuou(rodou):
    r, amb = rodou["caindo"], rodou["amb"]["caindo"]
    assert rodou["matou"] == list(MATAR_EM)
    assert [i["situacao"] for i in r["itens"]] == ["pronto"], r["diario"]
    assert {v["video"] for v in r["prontos"]} == {"short:1", "short:2", "longo:ep1"}
    prontos = amb["trabalho"] / "shorts" / "Live da amostra" / "prontos"
    assert not list(prontos.glob("_gerando*")) and len(list(prontos.glob("*.mp4"))) == 2
    pedidos = amostra.pedidos(amb)  # a leitura, a mais cara, nao e pedida de novo depois de guardada
    assert pedidos.count("fala") <= 2 and pedidos.count("jogos") == 1


def test_nao_sobra_programa_rodando(rodou):
    for a in rodou["amb"].values():
        for _ in range(30):
            sobrou = subprocess.run(["pgrep", "-f", str(a["base"])], capture_output=True, text=True).stdout.split()
            if not sobrou:
                break
            time.sleep(0.2)
        assert not sobrou
