# Tem alguem na camera? (docs/PLANO SERIES.md, 8.2): so candidatos vao ao Claude, na duvida tem alguem, e NENHUMA foto da camera
# fica no disco (no fim, no erro, no cancelar e quando o processo morreu no meio).
import re
import subprocess
import threading

import numpy as np
import pytest

from autoedit import presenca
from autoedit.base import Cancelado
from nucleo import claude_local
from nucleo.comum import gravar_json, ler_json

CAMERA = [0.7, 0.7, 0.25, 0.25]


@pytest.fixture
def projeto(tmp_path, sem_ffprobe):
    p = tmp_path / "Jogo"
    p.mkdir()
    video = tmp_path / "live.mp4"
    video.write_bytes(b"x")
    gravar_json(p / "projeto.json", {"video": str(video), "duracao": 600.0})
    return p, video


def _sobrou():
    return [a for a in presenca.RAIZ_FOTOS.rglob("*")] if presenca.RAIZ_FOTOS.exists() else []


def _falsa(monkeypatch, mov):
    """Movimento inventado e fotos de mentira (mas gravadas no disco de verdade)."""
    tiradas = []

    def fotografar(fonte, area, a, b, destino, parar):
        destino.write_bytes(b"rosto")
        tiradas.append(destino)
        return True

    monkeypatch.setattr(presenca, "movimento", lambda *a, **k: list(mov))
    monkeypatch.setattr(presenca, "_fotografar", fotografar)
    return tiradas


def _mov(*pedacos):
    return [m for segundos, m in pedacos for _ in range(segundos)]


def _responde(*fotos):
    def pedir(texto, validar):
        r = {"trechos": [{"trecho": int(n), "fotos": list(fotos)} for n in re.findall(r"- trecho (\d+):", texto)]}
        assert validar(r) == []
        return r

    return pedir


# ------------------------------------------------------------------ de graca
def test_so_camera_parada_por_15_segundos_e_candidata():
    mov = _mov((100, 0.03), (14, 0.001), (50, 0.03), (40, 0.001), (100, 0.03))
    assert presenca.parados(mov, 304.0) == [(164.0, 204.0)]
    assert presenca.parados(_mov((700, 0.001)), 700.0) == [(0.0, 233.33), (233.33, 466.67), (466.67, 700.0)]
    assert presenca.parados([], 100.0) == []
    assert presenca.parados(_mov((300, 0.01), (30, 0.0045)), 330.0) == [
        (300.0, 330.0)
    ]  # pessoa quieta: vai para o Claude ver


@pytest.mark.parametrize("area", [None, [], [0, 0, 0, 0], [0.1, 0.1], "x", [2, 2, 1, 1]])
def test_sem_camera_nao_adivinha(projeto, area):
    pasta, video = projeto
    r = presenca.procurar(video, video, pasta, 600.0, area, pedir=lambda *a: pytest.fail("nao era para perguntar"))
    assert r["situacao"] == "sem câmera" == presenca.ler(pasta)["situacao"] and presenca.ler(pasta)["sem_ninguem"] == []


# ------------------------------------------------------------------ o que as respostas provam
@pytest.mark.parametrize("fotos,sai", [
    (("nao", "nao", "nao"), (200.0, 260.0, "alta")), (("não", "Não", "sim"), (210.0, 230.0, "media")),
    (("sim", "nao", "nao"), (230.0, 250.0, "media")), (("nao", "sim", "nao"), None), (("sim", "sim", "sim"), None),
    (("não dá", "nao_da", "nao_da"), None), (("nao", "nao_da", "nao"), None)])  # fmt: skip
def test_na_duvida_tem_alguem(projeto, monkeypatch, fotos, sai):
    pasta, video = projeto
    _falsa(monkeypatch, _mov((200, 0.03), (60, 0.001), (340, 0.03)))
    presenca.procurar(video, video, pasta, 600.0, CAMERA, pedir=_responde(*fotos))
    r = presenca.ler(pasta)
    assert r["situacao"] == "ok" and (r["candidatos"], r["olhados"]) == (1, 1)
    assert [(v["inicio"], v["fim"], v["confianca"]) for v in r["sem_ninguem"]] == ([sai] if sai else [])


def test_camera_sempre_mexendo_nao_gasta_claude(projeto, monkeypatch):
    pasta, video = projeto
    _falsa(monkeypatch, _mov((600, 0.03)))
    r = presenca.procurar(video, video, pasta, 600.0, CAMERA, pedir=lambda *a: pytest.fail("nao era para perguntar"))
    assert r["situacao"] == "ok" and r["sem_ninguem"] == [] and r["candidatos"] == 0


def test_resposta_que_faltou_conta_como_alguem(projeto, monkeypatch):
    pasta, video = projeto
    _falsa(monkeypatch, _mov(*[(30, 0.03), (20, 0.001)] * 12))

    def pedir(texto, validar):
        if "trecho 11:" in texto:
            raise claude_local.ErroClaude("quebrou")
        return {"trechos": [{"trecho": 1, "fotos": ["nao"] * 3}, {"trecho": 99, "fotos": ["nao"] * 3}]}

    r = presenca.procurar(video, video, pasta, 600.0, CAMERA, pedir=pedir)
    assert (
        r["situacao"] == "incompleta" and len(r["sem_ninguem"]) == 1 and r["olhados"] == 1 and "quebrou" in r["aviso"]
    )
    assert _sobrou() == []
    r = presenca.procurar(video, video, pasta, 600.0, CAMERA, pedir=_responde("nao", "nao", "nao"))  # tenta de novo
    assert r["situacao"] == "ok" and len(r["sem_ninguem"]) == 12


# ------------------------------------------------------------------ nenhuma foto fica
@pytest.mark.parametrize("erro", [None, claude_local.ErroLimite, claude_local.ErroLogin, claude_local.Cancelado, Cancelado,
                                  claude_local.ErroClaude, KeyboardInterrupt])  # fmt: skip
def test_nenhuma_foto_sobra(projeto, monkeypatch, erro):
    pasta, video = projeto
    tiradas = _falsa(monkeypatch, _mov(*[(30, 0.03), (20, 0.001)] * 12))

    def pedir(texto, validar):
        assert all(a.exists() for a in tiradas[-10:]) and _sobrou()  # durante o pedido elas existem
        if erro:
            raise erro("parou")
        return _responde("sim", "sim", "sim")(texto, validar)

    if erro in (None, claude_local.ErroClaude):
        presenca.procurar(video, video, pasta, 600.0, CAMERA, pedir=pedir)
    else:
        with pytest.raises(erro):
            presenca.procurar(video, video, pasta, 600.0, CAMERA, pedir=pedir)
        assert presenca.ler(pasta)["situacao"] == "não olhei"
    assert tiradas and _sobrou() == [] and not list(pasta.rglob("*.jpg"))


def test_sobra_de_processo_morto_e_apagada(projeto):
    morto = subprocess.Popen(["python3", "-c", ""])
    morto.wait()
    vivo = subprocess.Popen(["python3", "-c", "import time; time.sleep(60)"])
    try:
        for nome, pid in (("morta_camera", morto.pid), ("viva_camera", vivo.pid)):
            (presenca.RAIZ_FOTOS / nome).mkdir(parents=True)
            (presenca.RAIZ_FOTOS / nome / "processo.txt").write_text(str(pid))
            (presenca.RAIZ_FOTOS / nome / "trecho_001.jpg").write_bytes(b"rosto")
        with presenca.fotos_passageiras(projeto[0], "camera") as aqui:  # qualquer analise limpa a dos outros
            assert presenca.limpar_sobras() == 0 and aqui.is_dir()  # e nunca a que esta em uso
            assert sorted(p.name for p in presenca.RAIZ_FOTOS.iterdir()) == sorted([aqui.name, "viva_camera"])
    finally:
        vivo.kill()
        vivo.wait()
    assert presenca.limpar_sobras() == 1 and _sobrou() == []


def test_continua_de_onde_parou(projeto, monkeypatch):
    pasta, video = projeto
    _falsa(monkeypatch, _mov(*[(30, 0.03), (20, 0.001)] * 12))
    pedidos = []

    def pedir_json(texto, validar, *a, **k):
        pedidos.append(re.findall(r"- trecho (\d+):", texto)[0])
        if len(pedidos) == 2:
            raise claude_local.ErroLimite("acabou")
        return _responde("nao", "nao", "nao")(texto, validar)

    monkeypatch.setattr(claude_local, "disponivel", lambda: True)
    monkeypatch.setattr(claude_local, "pedir_json", pedir_json)
    with pytest.raises(claude_local.ErroLimite):
        presenca.procurar(video, video, pasta, 600.0, CAMERA)
    presenca.procurar(video, video, pasta, 600.0, CAMERA)
    assert pedidos == ["1", "11", "11"] and len(presenca.ler(pasta)["sem_ninguem"]) == 12
    presenca.procurar(video, video, pasta, 600.0, CAMERA)
    assert len(pedidos) == 3 and not (pasta / "analise" / "presenca_respostas.json").exists()


# ------------------------------------------------------------------ com o ffmpeg de verdade
@pytest.mark.lento
def test_de_verdade_a_cadeira_vazia(tmp_path):
    """O jogo mexe o tempo todo. A camera mexe, para (cadeira vazia, cinza) de 60 a 130 e para com alguem (branco) de 180 a 220."""
    pasta, video = tmp_path / "100% p", tmp_path / "v.mp4"
    pasta.mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=10:d=260", "-f", "lavfi", "-i",
                    "testsrc=s=160x90:r=10:d=260", "-f", "lavfi", "-i", "color=c=gray:s=160x90:r=10:d=260", "-f", "lavfi", "-i",
                    "color=c=white:s=160x90:r=10:d=260", "-filter_complex",
                    "[0][1]overlay=448:252[a];[a][2]overlay=448:252:enable='between(t,60,130)'[b];"
                    "[b][3]overlay=448:252:enable='between(t,180,220)'", "-g", "5", str(video)], check=True)  # fmt: skip
    gravar_json(pasta / "projeto.json", {"video": str(video)})
    vistos = []

    def pedir(texto, validar):
        out = []
        for n, arq in re.findall(r"- trecho (\d+): (.+)", texto):
            r = subprocess.run(["ffmpeg", "-v", "error", "-i", arq, "-vf", "scale=3:1:flags=area,format=gray", "-f", "rawvideo", "-"],
                               capture_output=True, check=True)  # fmt: skip
            brilho = np.frombuffer(r.stdout, dtype=np.uint8)
            out.append(
                {
                    "trecho": int(n),
                    "fotos": ["sim" if b > 200 else "nao" if 100 < b < 150 else "nao_da" for b in brilho],
                }
            )
        vistos.append(out)
        assert validar({"trechos": out}) == []
        return {"trechos": out}

    r = presenca.procurar(video, video, pasta, 260.0, [0.7, 0.7, 0.25, 0.25], pedir=pedir, so_quadros_chave=True)
    print(r, vistos)
    assert len(vistos[0]) == 2 and vistos[0][1]["fotos"] == ["sim"] * 3
    assert len(r["sem_ninguem"]) == 1
    vazio = r["sem_ninguem"][0]
    assert 60 <= vazio["inicio"] <= 62 and 128 <= vazio["fim"] <= 130.5 and vazio["confianca"] == "alta"
    assert _sobrou() == [] and ler_json(pasta / "analise" / "presenca.json")["situacao"] == "ok"


@pytest.mark.lento
def test_cancelar_enquanto_mede(tmp_path):
    video, evento = tmp_path / "v.mp4", threading.Event()
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=10:d=30", str(video)], check=True
    )
    evento.set()
    (tmp_path / "p").mkdir()
    with pytest.raises(Cancelado):
        presenca.procurar(video, video, tmp_path / "p", 30.0, CAMERA, evento, pedir=_responde("nao", "nao", "nao"))
    assert _sobrou() == []
