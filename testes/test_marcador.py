# Testes do marcador feito durante a live (autoedit/marcador.py) e da analise do chat (autoedit/chat_da_live.py).
# Os rapidos nao usam ffmpeg; o lento cria um MP4 com capitulos de verdade e le de volta.
import json
import subprocess
from pathlib import Path

import pytest

from autoedit import chat_da_live as C
from autoedit import marcador as M


def _video(pasta: Path, nome: str = "live.mp4") -> Path:
    v = pasta / nome
    v.write_bytes(b"x")
    return v


def _ler(tmp_path, texto, nome="live.mp4", duracao=4 * 3600, avisos=None):
    video = _video(tmp_path, nome)
    arq = tmp_path / f"{video.stem}.marcas.txt"
    arq.write_text(texto, encoding="utf-8")
    return M.do_arquivo(arq, video, duracao, avisar=(avisos if avisos is not None else []).append)


def test_formatos_tolerantes_e_sinonimos(tmp_path):
    marcas = _ler(
        tmp_path,
        "# minha live\n\n1:02:33;risada;caiu da ponte\n10:00, Vitória\n  90 susto o bicho pulou\n"
        "500;discussão sobre pizza\n3753,5;RAGE\n700\nsem tempo nenhum\n",
    )
    resumo = sorted((m["t"], m["tipo"], m["texto"]) for m in marcas)
    assert resumo == [
        (90, "susto", "o bicho pulou"),
        (500, "marca", "discussão sobre pizza"),
        (600, "vitoria", ""),
        (700, "marca", ""),
        (3753, "risada", "caiu da ponte"),
        (3753.5, "raiva", ""),
    ]
    assert {m["origem"] for m in marcas} == {"arquivo"}


def test_arquivo_do_bloco_de_notas_antigo(tmp_path):
    video = _video(tmp_path)
    (tmp_path / "live.marcas.txt").write_bytes("60;vitória;é isso".encode("cp1252"))
    assert M.do_arquivo(tmp_path / "live.marcas.txt", video, 100)[0]["texto"] == "é isso"


def test_hora_do_relogio_pelo_nome_do_obs_e_passando_da_meia_noite(tmp_path):
    marcas = _ler(tmp_path, "23:40:00;risada\n00:10:00\n", nome="2026-12-22 23-30-00.mkv", duracao=2 * 3600)
    assert [(m["t"], m["origem"]) for m in marcas] == [(600, "relogio"), (2400, "relogio")]


def test_hora_com_data_e_com_linha_de_inicio(tmp_path):
    marcas = _ler(tmp_path, "inicio: 20:00:03\n20:00:13\n21:00:03;fail\n")
    assert [m["t"] for m in marcas] == [10, 3600]
    marcas = _ler(tmp_path, "2026-12-23 00:00:10\n", nome="2026-12-22 23-59-00.mkv")
    assert [m["t"] for m in marcas] == [70]


def test_sem_saber_a_hora_de_inicio_nao_chuta(tmp_path):
    avisos = []
    assert _ler(tmp_path, "relogio\n20:15:00\n", nome="minha live.mp4", avisos=avisos) == []
    assert "inicio:" in avisos[0]
    # nome de replay ou de video juntado nao diz a hora de inicio
    for nome in ("Replay 2026-12-22 20-00-03.mkv", "2026-12-22 20-00-03_juntado.mp4"):
        assert M.inicio_pelo_nome(Path(nome)) is None
    assert M.inicio_pelo_nome(Path("2026-12-22 20-00-03 (2).mkv")).hour == 20
    assert M.inicio_pelo_nome(Path("2026-13-40 20-00-03.mkv")) is None


def test_em_duvida_entre_posicao_e_relogio_avisa(tmp_path):
    avisos = []
    marcas = _ler(tmp_path, "1:30:00\n", nome="2026-12-22 01-00-00.mkv", duracao=3 * 3600, avisos=avisos)
    assert [m["t"] for m in marcas] == [5400] and "relogio" in avisos[0]
    marcas = _ler(tmp_path, "relogio\n1:30:00\n", nome="2026-12-22 01-00-00.mkv", duracao=3 * 3600)
    assert [m["t"] for m in marcas] == [1800]


def test_marca_fora_do_video_nao_entra(tmp_path):
    avisos = []
    assert [m["t"] for m in _ler(tmp_path, "50\n5000\n", duracao=100, avisos=avisos)] == [50]
    assert "1 marca" in avisos[0]


def test_marcas_txt_numa_pasta_com_varios_videos_nao_vale(tmp_path):
    video, avisos = _video(tmp_path), []
    _video(tmp_path, "outra.mp4")
    (tmp_path / "marcas.txt").write_text("10\n", encoding="utf-8")
    projeto = tmp_path / "projeto"
    projeto.mkdir()
    assert M.ler(video, projeto, duracao=100, avisar=avisos.append) == []
    assert any("live.marcas.txt" in a for a in avisos)
    (projeto / "marcas.txt").write_text("20\n", encoding="utf-8")  # na pasta do projeto e so deste video
    assert [m["t"] for m in M.ler(video, projeto, duracao=100, avisar=avisos.append)] == [20]


def _ffprobe_falso(monkeypatch, capitulos):
    saida = json.dumps({"chapters": [{"start_time": str(t), "tags": {"title": n}} for t, n in capitulos]})
    monkeypatch.setattr(M, "achar_programa", lambda nome: nome)
    monkeypatch.setattr(M.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, saida.encode()))


def test_capitulos_do_obs_e_repetidas(tmp_path, monkeypatch):
    video = _video(tmp_path)
    _ffprobe_falso(monkeypatch, [(0, "Iniciar"), (30.5, "Sem nome 1"), (100, "Unnamed 2"), (200, "susto na caverna")])
    (tmp_path / "live.marcas.txt").write_text("31;risada;tombo\n300\n", encoding="utf-8")
    marcas = M.ler(video, duracao=1000)
    assert [(m["t"], m["tipo"], m["texto"], m["origem"]) for m in marcas] == [
        (30.5, "risada", "tombo", "capitulo"),  # a menos de 2 s: uma marca so, com o tipo do arquivo
        (100, "marca", "", "capitulo"),
        (200, "susto", "na caverna", "capitulo"),
        (300, "marca", "", "arquivo"),
    ]


def test_cache_refaz_quando_o_texto_muda(tmp_path, monkeypatch):
    video = _video(tmp_path)
    _ffprobe_falso(monkeypatch, [])
    monkeypatch.setattr(M, "duracao_video", lambda v: 100.0)
    arq = tmp_path / "live.marcas.txt"
    arq.write_text("10\n", encoding="utf-8")
    projeto = tmp_path / "projeto"
    assert [m["t"] for m in M.obter(video, projeto)] == [10]
    assert (projeto / "analise" / "marcas.json").exists()
    lidas = []
    monkeypatch.setattr(M, "ler", lambda *a, **k: lidas.append(1) or [])
    assert [m["t"] for m in M.obter(video, projeto)] == [10] and not lidas
    arq.write_text("10\n20\n", encoding="utf-8")
    M.obter(video, projeto)
    assert lidas


def test_janela_e_perto():
    cfg = {"marcador_antes_s": 45, "marcador_depois_s": 10, "marcador_pico_s": 8}
    assert M.janela({"t": 100}, cfg) == (55, 92, 110)
    assert M.janela(5, cfg) == (0, 0, 15)
    assert M.janela(100) == (55, 92, 110)  # o padrao do config.json
    marcas = [{"t": t} for t in (10, 50, 90)]
    assert M.perto(marcas, 40, 0, 10) == [{"t": 50}]
    assert M.perto(marcas, 50, 40, 40) == marcas
    assert M.perto([], 1, 1, 1) == []


def test_gravar_e_ler_de_volta_sem_passar_por_cima(tmp_path):
    video = _video(tmp_path, "Live completa.mp4")
    marcas = [{"t": 61.5, "tipo": "risada", "texto": "caiu #1 da\nponte", "origem": "capitulo"},
              {"t": 3700.0, "tipo": "marca", "texto": "", "origem": "arquivo"},
              {"t": 3800.0, "tipo": "marca", "texto": "discussão; e a pizza", "origem": "arquivo"}]  # fmt: skip
    arq = M.gravar_arquivo(video, marcas)
    lidas = M.do_arquivo(arq, video, 7200)
    assert [(m["t"], m["tipo"], m["texto"]) for m in lidas] == [
        (61.5, "risada", "caiu 1 da ponte"),
        (3700.0, "marca", ""),
        (3800.0, "marca", "discussão; e a pizza"),
    ]
    assert M.gravar_arquivo(video, marcas[:1]) is None and len(M.do_arquivo(arq, video, 7200)) == 3  # o do dono fica
    assert M.gravar_arquivo(_video(tmp_path, "outra.mp4"), []) is None and not (tmp_path / "outra.marcas.txt").exists()


def test_as_marcas_de_cada_parte_ganham_o_tempo_do_video_juntado(tmp_path):
    from videos_longos import juntar

    partes = [_video(tmp_path, f"parte {k}.mp4") for k in (1, 2, 3)]
    (tmp_path / "parte 1.marcas.txt").write_text("10;risada\n", encoding="utf-8")
    (tmp_path / "parte 3.marcas.txt").write_text("5;susto;o bicho\n", encoding="utf-8")
    marcas = juntar.marcas_do_juntado(partes, [{"duracao": 100.0}, {"duracao": 50.5}, {"duracao": 60.0}])
    assert [(m["t"], m["tipo"], m["texto"]) for m in marcas] == [(10.0, "risada", ""), (155.5, "susto", "o bicho")]


def _com_capitulos(video: Path, segundos: int, capitulos: list, tamanho="64x64"):
    from nucleo.video import achar_programa

    meta = video.with_suffix(".txt")
    partes = [";FFMETADATA1"]
    for a, b, nome in capitulos:
        partes += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={a}", f"END={b}", f"title={nome}"]
    meta.write_text("\n".join(partes) + "\n", encoding="utf-8")
    subprocess.run(
        [achar_programa("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", f"color=c=black:s={tamanho}:r=10:d={segundos}",
         "-i", str(meta), "-map", "0:v", "-map_chapters", "1", "-c:v", "libx264", "-preset", "ultrafast", str(video)],
        check=True,
    )  # fmt: skip


@pytest.mark.lento
def test_le_capitulos_de_um_mp4_de_verdade(tmp_path):
    video = tmp_path / "live.mp4"
    _com_capitulos(video, 12, [(0, 4000, "Start"), (4000, 9000, "Unnamed 1"), (9000, 12000, "risada")])
    assert [(m["t"], m["tipo"]) for m in M.ler(video)] == [(4.0, "marca"), (9.0, "risada")]


@pytest.mark.lento
def test_juntar_partes_nao_perde_as_marcas(tmp_path, monkeypatch):
    """Nos dois jeitos de juntar. So a 2a parte tem capitulos: e quando o ffmpeg copiaria eles no tempo errado."""
    from videos_longos import juntar

    monkeypatch.setattr(juntar, "ARQ_ULTIMO_JUNTADO", tmp_path / "ultimo.txt")
    capitulos = [(0, 3000, "Start"), (3000, 6000, "risada")]
    _com_capitulos(tmp_path / "p1.mp4", 6, [])
    _com_capitulos(tmp_path / "p2.mp4", 6, capitulos)
    _com_capitulos(tmp_path / "p2 menor.mp4", 6, capitulos, "48x48")
    for saida, segunda in (("rapido.mp4", "p2.mp4"), ("recodificado.mp4", "p2 menor.mp4")):
        video = juntar.juntar(tmp_path / saida, [tmp_path / "p1.mp4", tmp_path / segunda])
        assert [(m["t"], m["tipo"], m["origem"]) for m in M.ler(video)] == [(9.0, "risada", "arquivo")], saida


# ------------------------------------------------------------------ chat da live

CFG_CHAT = {"chat_atraso_seg": 20, "chat_minimo_mensagens": 40}


def _chat(pasta, mensagens):
    linhas = [json.dumps({"t": t, "autor": a, "texto": x}, ensure_ascii=False) for t, a, x in mensagens]
    (pasta / "chat.jsonl").write_text("\n".join(linhas + ["linha estragada", "[1]"]) + "\n", encoding="utf-8")


@pytest.mark.parametrize(
    "texto", ["kkkkk", "KKKK que isso", "kk", "hahaha", "ahahah", "rsrs", "huehue", "😂", "morrikkk"]
)
def test_reconhece_riso(texto):
    assert C.eh_riso(texto)


@pytest.mark.parametrize("texto", ["boa noite", "ok", "aha", "parsa", "hahn", "que jogo é esse", "Bahia"])
def test_nao_confunde_palavra_com_riso(texto):
    assert not C.eh_riso(texto)


def test_pico_de_risada_descontando_o_atraso(tmp_path):
    normal = [(t, f"a{t % 7}", "oi") for t in range(0, 3600, 20)]
    risada = [(1800 + k, f"b{k}", "kkkkkk") for k in range(20)]
    _chat(tmp_path, normal + risada)
    achados = C.picos(tmp_path, CFG_CHAT)
    assert len(achados) == 1
    p = achados[0]
    assert abs(p["t"] - 1790) <= 30 and p["forca"] == 1.0 and p["risos"] == 20
    assert set(p) == {"t", "forca", "mensagens", "risos"}  # nada de quem falou


def test_uma_pessoa_repetindo_nao_faz_pico(tmp_path):
    _chat(tmp_path, [(t, f"a{t % 7}", "oi") for t in range(0, 3600, 20)] + [(1800 + k, "x", "kkkk") for k in range(50)])
    assert C.picos(tmp_path, CFG_CHAT) == []


def test_chat_pequeno_ou_sem_arquivo_nao_opina(tmp_path):
    assert C.picos(tmp_path, CFG_CHAT) == []
    _chat(tmp_path, [(100 + k, f"a{k}", "kkkk") for k in range(10)])
    assert C.picos(tmp_path, CFG_CHAT) == []
