# EPISODIO DE SERIE DE PONTA A PONTA (lento; docs/PLANO SERIES.md, Fase 1), com ffmpeg de verdade e sem Claude: 90 segundos de jogo
# mexendo, sem fala e com som baixo, passam inteiros pela analise, pela geracao e pelo corretor. O mesmo com a tela parada: fica em
# plataforma e sai em farm.
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.lento
APP = Path(__file__).resolve().parent.parent / "app"
FALA, MEIO = 30, 90
DUR = 2 * FALA + MEIO


def _video(arq: Path, mexe: bool):
    """Fala (tela mexendo), 90 s sem fala, fala. O som do jogo e um chiado bem baixo o tempo todo."""
    v = f"testsrc2=s=320x180:r=30:d={DUR}"
    parado = "" if mexe else f",loop=loop={MEIO * 30}:size=1:start={FALA * 30},trim=duration={DUR}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", v + parado, "-f", "lavfi", "-i",
                    f"anoisesrc=color=pink:amplitude=0.004:r=48000:d={DUR}", "-f", "lavfi", "-i",
                    f"sine=frequency=220:sample_rate=48000:duration={DUR},volume='0.6*(lt(t,{FALA})+gt(t,{FALA + MEIO}))':eval=frame",
                    "-filter_complex", "[1:a][2:a]amix=2:normalize=0[a]", "-map", "0:v", "-map", "[a]", "-c:v", "libx264",
                    "-preset", "ultrafast", "-g", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(arq)], check=True)  # fmt: skip


def _projeto(raiz: Path, nome: str, video: Path, categoria: str) -> Path:
    from nucleo import pedido
    from nucleo.comum import gravar_json

    p = raiz / nome
    p.mkdir()
    ditas = [t / 2 for t in range(DUR * 2 - 1) if t / 2 + 0.3 < FALA or t / 2 >= FALA + MEIO]
    gravar_json(p / "projeto.json", {"video": str(video), "duracao": DUR})
    gravar_json(p / "transcricao.json", {"segmentos": [
        {"inicio": t, "fim": t + 0.3, "texto": "oi", "palavras": [{"i": t, "f": t + 0.3, "p": " oi"}]} for t in ditas]})  # fmt: skip
    pedido.gravar(p, {"tipo": "episodio", "serie": "Jogo", "episodio": 1, "categoria": categoria})
    return p


@pytest.fixture(scope="module")
def gerados(tmp_path_factory):
    """Os quatro casos ao mesmo tempo: cada um e o comando do botao, que analisa sozinho antes de gerar."""
    from nucleo.comum import PASTA_CONFIG, carregar_config, gravar_json

    raiz, casos, rodando = tmp_path_factory.mktemp("series"), {}, []
    for mexe in (True, False):
        _video(raiz / f"mexe_{mexe}.mp4", mexe)
    assert PASTA_CONFIG and carregar_config()
    dados = raiz / "local" / "FamosoZora Studio"
    dados.mkdir(parents=True)
    gravar_json(dados / "ajustes.json", {"pasta_trabalho": str(raiz / "trabalho")})
    gravar_json(
        dados / "config_deste_pc.json",
        {"detector_sons": False, "codificar_na_gpu": False, "episodio_preset": "ultrafast"},
    )
    env = dict(
        os.environ,
        LOCALAPPDATA=str(raiz / "local"),
        STUDIO_SEM_CLAUDE="1",
        PYTHONPATH=str(APP),
        PYTHONIOENCODING="utf-8",
    )
    for categoria in ("plataforma", "farm"):
        for mexe in (True, False):
            p = _projeto(raiz, f"{categoria}_{mexe}", raiz / f"mexe_{mexe}.mp4", categoria)
            casos[categoria, mexe] = p
            rodando.append(subprocess.Popen([sys.executable, "-m", "videos_longos.editar_episodio", str(p)], cwd=APP, env=env,
                                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))  # fmt: skip
    saidas = [r.communicate(timeout=300)[0] for r in rodando]
    assert all(r.returncode == 0 for r in rodando), "\n\n".join(s[-1500:] for s in saidas)
    return casos


def _ficou(p: Path) -> float:
    ep = json.loads((p / "episodio" / "episodio.json").read_text(encoding="utf-8"))
    arq = p / "episodio" / ep["arquivo"]
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(arq)],
        capture_output=True,
        text=True,
    )
    assert float(r.stdout) == pytest.approx(ep["duracao"], abs=0.5)
    return float(r.stdout)


@pytest.mark.parametrize("categoria,mexe", [("plataforma", True), ("plataforma", False), ("farm", True)])
def test_passa_inteiro(gerados, categoria, mexe):
    assert (gerados[categoria, mexe] / "analise" / "analise.json").exists()
    assert _ficou(gerados[categoria, mexe]) > DUR - 0.5


def test_tela_parada_sai_no_farm(gerados):
    assert _ficou(gerados["farm", False]) < DUR - MEIO + 5


@pytest.mark.parametrize(
    "categoria,mexe,parados", [("plataforma", True, 0), ("plataforma", False, 0), ("farm", True, 0)]
)
def test_o_corretor_tambem_nao_tira(gerados, categoria, mexe, parados):
    from automatico import corretor
    from nucleo.comum import carregar_config, gravar_json, ler_json
    from videos_longos import pausas

    p = gerados[categoria, mexe]
    ep = ler_json(p / "episodio" / "episodio.json")
    pausas.medir_atividade("ffmpeg", Path(ler_json(p / "projeto.json")["video"]), p, lambda *_: None)
    gravar_json(p / "analise" / "eventos.json", {"versao": 1, "eventos": []})
    item = {"video": str(p / "episodio" / ep["arquivo"]), "tipo": "longo", "projeto": p.name, "titulo": "x"}
    mapa = [list(m) for m in ep["mapa"]]
    from publicacao import conferencia

    com = pytest.MonkeyPatch()
    com.setattr(conferencia, "_mapa", lambda it: mapa)
    com.setattr(corretor, "_medidas", lambda *a: [])
    try:
        lista = corretor._do_episodio(p, item, carregar_config())["problemas"]
        assert len([x for x in lista if x["tipo"] == "trecho_parado"]) == parados
        (p / "pedido.json").rename(
            p / "guardado.json"
        )  # sem o pedido, a conta antiga (so o som) tirava: o teste ve mesmo
        lista = corretor._do_episodio(p, item, carregar_config())["problemas"]
        assert [x for x in lista if x["tipo"] == "trecho_parado"]
    finally:
        (p / "guardado.json").rename(p / "pedido.json")
        com.undo()
