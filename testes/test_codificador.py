# Testes da escolha do codificador (nucleo/codificador.py): placa NVIDIA, placa Intel ou processador. Aqui nao ha
# placa Intel: os rapidos usam um ffmpeg de mentira; o lento confere a queda para o x264 com o ffmpeg de verdade.
import json
import subprocess
from pathlib import Path

import pytest

from nucleo import codificador as C
from nucleo import video

CFG = {"codificar_na_gpu": "auto", "codificador_intel": "medir"}


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """PC de mentira: diz quais codificadores funcionam e guarda a medicao numa pasta temporaria."""
    funcionam = set()
    monkeypatch.setattr(C, "ARQ_MEDICAO", tmp_path / "codificador_intel.json")
    monkeypatch.setattr(video, "tem_placa_nvidia", lambda: False)

    def rodar(cmd, **k):
        cod = cmd[cmd.index("-c:v") + 1]
        return subprocess.CompletedProcess(cmd, 0 if cod in funcionam else 1, "", "")

    monkeypatch.setattr(video.subprocess, "run", rodar)
    return funcionam


def _aprovar(ajuste=-3):
    perfil = {"aprovado": True, "ajuste": ajuste}
    C.ARQ_MEDICAO.write_text(json.dumps({"versao": C.VERSAO, "perfis": {"episodio": perfil}}), encoding="utf-8")


def _args(cod):
    return C.args_qsv(20, "veryfast", CFG, "episodio") if cod == "qsv" else ["-c:v", f"h264_{cod}"]


def _escolher(cfg=CFG, perfil="episodio"):
    return C.escolher("ffmpeg", cfg, _args, "1920x1080", perfil)


def test_ordem_nvenc_qsv_x264(pc):
    pc.update({"h264_nvenc", "h264_qsv"})
    _aprovar()
    assert _escolher() == "nvenc"
    pc.remove("h264_nvenc")
    assert _escolher() == "qsv"
    pc.clear()
    assert _escolher() == "x264"  # aprovado, mas parou de funcionar


def test_intel_so_depois_de_medir(pc):
    pc.add("h264_qsv")
    assert _escolher() == "x264"
    _aprovar()
    assert _escolher() == "qsv"
    assert _escolher(perfil="shorts") == "x264"  # cada uso e aprovado separado
    assert _escolher({**CFG, "codificador_intel": "nunca"}) == "x264"
    assert _escolher({**CFG, "codificar_na_gpu": False}) == "x264"
    C.ARQ_MEDICAO.unlink()
    assert _escolher({**CFG, "codificador_intel": "sempre"}) == "qsv"


def test_args_do_qsv(pc):
    _aprovar(-3)
    args = C.args_qsv(20, "ultrafast", CFG, "episodio")
    assert args[args.index("-global_quality") + 1] == "17"
    assert args[args.index("-preset") + 1] == "veryfast"  # o qsv nao tem ultrafast
    assert args[-2:] == ["-pix_fmt", "nv12"] and "-look_ahead" not in args
    assert "-look_ahead" in C.args_qsv(20, "medium", {"codificador_intel_look_ahead": True}, "shorts")


def test_aprovacao_pela_qualidade_tamanho_e_tempo():
    x264 = {"ssim": 0.980, "bytes": 1000, "tempo_s": 10}
    tentativas = [
        {"ajuste": -5, "ssim": 0.985, "bytes": 1600, "tempo_s": 3},  # grande demais
        {"ajuste": -3, "ssim": 0.981, "bytes": 1200, "tempo_s": 3},
        {"ajuste": -1, "ssim": 0.978, "bytes": 1100, "tempo_s": 3},  # dentro da folga e menor
        {"ajuste": 1, "ssim": 0.970, "bytes": 800, "tempo_s": 3},  # pior
    ]
    assert C.aprovar(x264, tentativas, {}) == {"aprovado": True, "ajuste": -1}
    assert not C.aprovar(x264, [tentativas[3]], {})["aprovado"]
    assert not C.aprovar(x264, [{**tentativas[1], "tempo_s": 11}], {})["aprovado"]  # mais lento nao compensa


def test_le_as_notas_do_ffmpeg():
    assert C.ler_nota("[Parsed_ssim_0 @ 0x1] SSIM Y:0.98 (17.0) U:0.99 (20.1) All:0.983210 (17.7)", "ssim") == 0.98321
    assert C.ler_nota("[libvmaf @ 0x1] VMAF score: 95.123456", "vmaf") == 95.123456
    assert C.ler_nota("nada", "ssim") is None


def test_episodio_e_short_usam_o_qsv_quando_liberado(pc, monkeypatch):
    from shorts import montagem
    from videos_longos import editar_episodio as ee

    pc.add("h264_qsv")
    for modulo in (ee, montagem):
        monkeypatch.setitem(modulo.CFG, "codificador_intel", "sempre")
        assert modulo.escolher_codificador("ffmpeg") == "qsv"
        assert "h264_qsv" in modulo.args_video("qsv")
        monkeypatch.setitem(modulo.CFG, "codificador_intel", "medir")
        assert modulo.escolher_codificador("ffmpeg") == "x264"


def test_episodio_cai_para_o_x264_se_o_qsv_falhar_no_meio(tmp_path, monkeypatch):
    from videos_longos import editar_episodio as ee

    usados = []

    def render(ffmpeg, v, q, n, fps, base, cod, *a, **k):
        usados.append(cod)
        return 0 if cod == "x264" else 1

    monkeypatch.setattr(ee, "render_parte", render)
    bases = ee.render_lista("ffmpeg", tmp_path / "v.mp4", [(0, 30, 0.0, 0.0)], 30, tmp_path, "qsv",
                            ee.Progresso(1.0, ""))  # fmt: skip
    assert usados == ["qsv", "x264"] and len(bases) == 1


@pytest.mark.parametrize("funciona_no_meio", [False, True])
def test_versao_leve_na_placa_intel(tmp_path, monkeypatch, funciona_no_meio):
    from autoedit import proxy

    (tmp_path / "live.mp4").write_bytes(b"x")
    usados = []

    def rodar(cmd, *a):
        usados.append(cmd[cmd.index("-c:v") + 1])
        if usados[-1] == "libx264" or funciona_no_meio:
            Path(cmd[-1]).write_bytes(b"proxy")
            return 0
        return 1

    monkeypatch.setattr(proxy, "_rodar", rodar)
    monkeypatch.setattr(proxy, "achar_programa", lambda n: "ffmpeg")
    monkeypatch.setattr(proxy, "assinatura", lambda v: "a")
    monkeypatch.setattr(proxy, "nvenc_funciona", lambda *a: False)
    monkeypatch.setattr(proxy, "carregar_config", lambda: {"codificador_intel": "sempre"})
    monkeypatch.setattr(video, "codificador_funciona", lambda *a: True)
    proxy.gerar_proxy(tmp_path / "live.mp4", tmp_path, 100.0)
    assert usados == (["h264_qsv"] if funciona_no_meio else ["h264_qsv", "libx264"])
    codificador = json.loads((tmp_path / "proxy.json").read_text(encoding="utf-8"))["codificador"]
    assert codificador == ("qsv" if funciona_no_meio else "x264")


@pytest.mark.lento
def test_sem_placa_intel_o_ffmpeg_de_verdade_cai_para_o_x264_e_a_medicao_reprova(tmp_path, monkeypatch):
    ffmpeg = video.achar_programa("ffmpeg")
    if video.codificador_funciona(ffmpeg, C.args_qsv(20, "veryfast", {}, "episodio", 0), "640x360"):
        pytest.skip("este PC tem a placa Intel funcionando")
    monkeypatch.setattr(C, "ARQ_MEDICAO", tmp_path / "codificador_intel.json")
    assert C.escolher(ffmpeg, {"codificador_intel": "sempre"}, _args, "640x360") == "x264"
    amostra = tmp_path / "amostra.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=4", "-c:v", "libx264",
                    "-preset", "ultrafast", str(amostra)], check=True)  # fmt: skip
    dados = C.medir(amostra, segundos=2)
    for perfil in C.PERFIS:
        p = dados["perfis"][perfil]
        assert not p["aprovado"] and p["intel"] == [] and 0.9 < p["x264"]["ssim"] <= 1
    assert not C.intel_liberado({}, "episodio")
