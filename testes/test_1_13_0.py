# Testes da versao 1.13.0: etapas de cada projeto, numeros dos cartoes, frase do erro das tarefas e Juntar videos.
from pathlib import Path

import pytest


# ------------------------------------------------------------------ Fase 2: trilha de etapas (sem tela)
def _info(**k):
    base = {"pasta": Path("/nao/existe"), "nome": "x", "transcrito": False, "tem_cortes": False, "n_cortes": 0,
            "n_shorts": 0, "postados": 0, "n_pub": 0, "limpo": False, "projeto": {}, "episodio": "-"}  # fmt: skip
    base.update(k)
    return base


@pytest.mark.parametrize(
    "info, numeros, atual",
    [
        (_info(), {}, "transcrito"),
        (_info(transcrito=True), {}, "cortes"),
        (_info(transcrito=True, tem_cortes=True, n_cortes=0), {}, "cortes"),  # o Claude nao achou corte bom
        (_info(transcrito=True, tem_cortes=True, n_cortes=3, n_shorts=1), {}, "gerados"),
        (_info(transcrito=True, tem_cortes=True, n_cortes=2, n_shorts=2), {"revisados": 1}, "revisados"),
        (_info(transcrito=True, tem_cortes=True, n_cortes=2, n_shorts=2), {"revisados": 2, "agendados": 1}, "agendados"),
        (_info(transcrito=True, tem_cortes=True, n_cortes=2, n_shorts=2), {"revisados": 2, "agendados": 2}, None),
    ],
)
def test_etapas_dos_shorts(info, numeros, atual):
    from nucleo import etapas

    assert etapas.etapa_atual(etapas.etapas_shorts(info, numeros)) == atual


@pytest.mark.parametrize(
    "info, numeros, atual",
    [
        (_info(), {}, "transcrito"),
        (_info(transcrito=True), {"analisado": False}, "analisado"),
        (_info(transcrito=True), {"analisado": True, "sugestoes": 10, "revisadas": 4}, "revisados"),
        (_info(transcrito=True), {"analisado": True, "sugestoes": 10, "revisadas": 10}, "episodio"),
        (_info(transcrito=True, episodio="ok"), {"analisado": True}, "agendado"),
        (_info(transcrito=True, episodio="ok", projeto={"episodio_publicado": {"horario": "x"}}), {}, None),
    ],
)
def test_etapas_do_video_longo(info, numeros, atual):
    from nucleo import etapas

    assert etapas.etapa_atual(etapas.etapas_longo(info, numeros)) == atual


def test_numeros_dos_shorts_le_publicacao_e_fila(tmp_path):
    """Revisado = mexido no editor ou ja mandado agendar; agendado = postado no YouTube ou na fila (sem erro)."""
    import json

    from nucleo import etapas

    (tmp_path / "prontos").mkdir()
    (tmp_path / "legendas").mkdir()
    (tmp_path / "legendas" / "01_editada.json").write_text("{}")
    shorts = [{"n": 1, "arquivo": "01 - a.mp4"}, {"n": 2, "arquivo": "02 - b.mp4", "postado": {"youtube": True},
              "agendado_para": "2099-01-02T12:00:00-03:00"}, {"n": 3, "arquivo": "03 - c.mp4"}]  # fmt: skip
    (tmp_path / "prontos" / "publicacao.json").write_text(json.dumps({"shorts": shorts}))
    fila = [{"tipo": "short", "projeto": "proj", "video": str(tmp_path / "prontos" / "03 - c.mp4"), "status": "erro"}]
    num = etapas.numeros_shorts({"pasta": tmp_path, "nome": "proj", "n_shorts": 3}, fila)
    assert (num["revisados"], num["agendados"]) == (2, 1)  # o 3 deu erro na fila: nao conta
    assert num["proximo_dia"].year == 2099
    fila[0]["status"] = "na fila"
    etapas.limpar_cache()
    num = etapas.numeros_shorts({"pasta": tmp_path, "nome": "proj", "n_shorts": 3}, fila)
    assert (num["revisados"], num["agendados"]) == (3, 2)


def test_cache_so_le_de_novo_quando_o_arquivo_muda(tmp_path):
    import os

    from nucleo import etapas

    arq = tmp_path / "a.txt"
    arq.write_text("1")
    lidas = []

    def ler(p):
        lidas.append(1)
        return p.read_text()

    assert etapas.lido(arq, ler) == "1" and etapas.lido(arq, ler) == "1"
    assert len(lidas) == 1
    arq.write_text("22")
    os.utime(arq, ns=(arq.stat().st_atime_ns, arq.stat().st_mtime_ns + 10**9))
    assert etapas.lido(arq, ler) == "22" and len(lidas) == 2
    assert etapas.lido(tmp_path / "nao_existe", ler, "padrao") == "padrao"


# ------------------------------------------------------------------ Fase 5: tela Tarefa
def test_frase_do_erro_pega_a_linha_erro_e_traduz():
    from interface_web.acoes import frase_do_erro

    texto = "andando 10%\nTraceback (most recent call last):\n  File x\n\n[ERRO] [Errno 28] No space left on device\n" \
            "Tire um print desta janela e mande pro Claude.\n(detalhes em log)\n"  # fmt: skip
    frase = frase_do_erro(texto, 1)
    assert frase.startswith("O disco está cheio")
    assert frase_do_erro("linha qualquer\nfalhou feio\n", 1) == "falhou feio"
    assert "código 3" in frase_do_erro("", 3)


# ------------------------------------------------------------------ Fase 9: juntar videos (sem tela)
def test_juntar_nome_livre_e_comando(tmp_path):
    from videos_longos import juntar

    (tmp_path / "live.mp4").write_bytes(b"x")
    assert juntar.nome_livre(tmp_path, "live.mp4").name == "live_2.mp4"  # nunca sobrescreve
    assert juntar.nome_livre(tmp_path, 'a:b?"c').name == "a_b__c.mp4"
    assert juntar.nome_livre(tmp_path, "  ").name == "video_juntado.mp4"
    igual = {"duracao": 10.0, "largura": 1920, "altura": 1080, "fps": 60.0, "tem_audio": True, "assinatura": "x"}
    partes = [tmp_path / "p1.mp4", tmp_path / "it's p2.mp4"]
    args = juntar.comando(partes, [igual, igual], tmp_path / "s.mp4", tmp_path / "lista.txt")
    assert "-c" in args and args[args.index("-c") + 1] == "copy"  # modo rapido
    assert "it'\\''s p2.mp4" in (tmp_path / "lista.txt").read_text(encoding="utf-8")
    outra = {**igual, "assinatura": "y", "tem_audio": False}
    args = juntar.comando(partes, [igual, outra], tmp_path / "s.mp4", tmp_path / "lista2.txt")
    filtro = args[args.index("-filter_complex") + 1]
    assert "libx264" in args and "scale=1920:1080" in filtro and "anullsrc" in filtro and "concat=n=2" in filtro


@pytest.mark.lento
def test_juntar_de_verdade_com_ffmpeg(tmp_path, monkeypatch):
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        pytest.skip("sem ffmpeg")
    from nucleo import comum
    from videos_longos import juntar

    partes = []
    for k, tamanho in enumerate(("320x240", "320x240", "160x120")):
        p = tmp_path / f"parte {k + 1}.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=size={tamanho}:rate=25",
                        "-f", "lavfi", "-i", "sine=frequency=440", "-t", "1", "-pix_fmt", "yuv420p", "-shortest",
                        str(p)], check=True)  # fmt: skip
        partes.append(p)
    saida = juntar.juntar(tmp_path / "rapido.mp4", partes[:2])  # iguais: so emenda
    assert 1.8 < juntar.info_video(saida)["duracao"] < 2.3
    saida = juntar.juntar(tmp_path / "recodificado.mp4", partes)  # a 3a e diferente: recodifica
    info = juntar.info_video(saida)
    assert 2.7 < info["duracao"] < 3.4 and (info["largura"], info["altura"]) == (320, 240)
    with pytest.raises(FileExistsError):
        juntar.juntar(saida, partes[:2])
    assert comum  # (importado so para garantir que o modulo carrega sem o Studio)
