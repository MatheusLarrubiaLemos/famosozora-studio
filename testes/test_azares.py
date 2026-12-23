# O que acontece quando algo foge do comum na serie e na retrospectiva (revisao adversaria da 1.21.0): dois jogos com o
# mesmo comeco de nome, jogo com nome em japones, video trocado por outro com o mesmo nome, dois episodios com o mesmo
# numero, episodio que ficou de fora, video sem som, musica o tempo todo e "analisar de novo" por cima do que o dono ja
# tinha revisado.
import shutil
import subprocess
from pathlib import Path

import pytest

from nucleo.comum import gravar_json, ler_json
from videos_longos import roteiro_retrospectiva as rr


# ------------------------------------------------------------------ nomes de jogo
def test_dois_jogos_nunca_ficam_com_o_mesmo_nome():
    botw, totk = "The Legend of Zelda: Breath of the Wild", "The Legend of Zelda: Tears of the Kingdom"
    fontes = [{"ep": k, "jogo": j, "data": f"2026-0{k}-05"} for k, j in enumerate((botw, totk, "Hytale", totk), 1)]
    jogos = rr.jogos_do_ano(fontes)
    assert [j["curto"] for j in jogos] == ["Breath of the Wild", "Tears of the Kingdom", "Hytale"]
    assert rr.cartela_do_jogo(jogos[1]["curto"], jogos[1]["datas"], "2026") == "Tears of the Kingdom · fevereiro e abril"
    # sozinho no ano, o comeco do nome basta (como sempre)
    assert rr.jogos_do_ano(fontes[:1])[0]["curto"] == "The Legend of Zelda"
    # um deles sem subtitulo, e dois que so mudam no fim
    curtos = rr.nomes_curtos(["The Legend of Zelda", botw])
    assert sorted(curtos.values()) == ["Breath of the Wild", "The Legend of Zelda"]
    curtos = rr.nomes_curtos(["Final Fantasy VII Remake Intergrade", "Final Fantasy VII Remake Integrated Edition"])
    assert len(set(curtos.values())) == 2 and all(len(c) <= rr.NOME_MAX for c in curtos.values())


def test_jogo_com_nome_em_outro_alfabeto():
    a, b = "ゼルダの伝説 ティアーズ", "ポケットモンスター スカーレット"
    jogos = rr.jogos_do_ano([{"ep": 1, "jogo": a, "data": ""}, {"ep": 2, "jogo": b, "data": ""},
                             {"ep": 3, "jogo": "🎮🎮", "data": ""}, {"ep": 4, "jogo": "🧟", "data": ""},
                             {"ep": 5, "jogo": f" {a}", "data": ""}])  # fmt: skip
    assert [(j["jogo"], j["eps"]) for j in jogos] == [(a, [1, 5]), (b, [2]), ("🎮🎮", [3]), ("🧟", [4])]
    assert rr.chave_do_jogo("HYTALE!") == rr.chave_do_jogo("hytale ") == "hytale"
    assert rr.chave_do_jogo("Pokémon: Scarlet") == "pokemon scarlet" and rr.chave_do_jogo("") == rr.chave_do_jogo(None) == ""


# ------------------------------------------------------------------ o video foi trocado
def _projeto(pasta: Path, **dados) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    gravar_json(pasta / "transcricao.json", {"segmentos": [{"inicio": 1, "fim": 2, "texto": "uma fala qualquer aqui"}]})
    gravar_json(pasta / "projeto.json", dados)
    return pasta


def test_video_trocado_com_o_mesmo_nome_e_transcrito_de_novo(tmp_path, monkeypatch, capsys):
    from nucleo import transcrever
    from nucleo import video as nv
    from videos_longos import preparar_fontes as pf

    video = tmp_path / "01.mp4"
    video.write_bytes(b"x" * 100)
    dur, pedidos = {"s": 60.0}, []
    monkeypatch.setattr(nv, "duracao_video", lambda v: dur["s"])
    monkeypatch.setattr(transcrever, "transcrever_audio", lambda v, t: pedidos.append(t) or [])
    pasta = _projeto(tmp_path / "p", video=str(video), video_tamanho=100, duracao=60.0)
    pf.transcrever_se_falta(pasta, video)
    assert not pedidos and "já tinha" in capsys.readouterr().out
    video.write_bytes(b"y" * 130)  # baixado de novo, com outro corte
    pf.transcrever_se_falta(pasta, video)
    assert pedidos == [60.0] and "mudou" in capsys.readouterr().out
    assert ler_json(pasta / "projeto.json")["video_tamanho"] == 130
    pf.transcrever_se_falta(pasta, video)
    assert len(pedidos) == 1  # agora a transcricao ja e a dele
    # transcricao de antes da 1.21.0: so tem a duracao
    velha = _projeto(tmp_path / "v", video=str(video), duracao=60.0)
    assert not pf.trocou_o_video(velha, video)
    dur["s"] = 58.2
    assert pf.trocou_o_video(velha, video) and not pf.trocou_o_video(velha, video, 60.1)
    dur["s"] = 60.0
    pf.transcrever_se_falta(velha, video)  # serve: e o tamanho fica anotado para a proxima vez
    assert len(pedidos) == 1 and ler_json(velha / "projeto.json")["video_tamanho"] == 130
    velha = _projeto(tmp_path / "v", video=str(video), duracao=60.0)
    dur["s"] = 0  # nao deu para medir: nao joga a transcricao fora
    assert not pf.trocou_o_video(velha, video) and not pf.trocou_o_video(velha, tmp_path / "sumiu.mp4")


def test_serie_nova_com_nome_repetido_nao_pega_o_projeto_da_antiga(tmp_path, monkeypatch):
    from nucleo import video as nv
    from videos_longos import serie_melhores as sm

    monkeypatch.setattr(sm, "PASTA_SHORTS", tmp_path / "shorts")
    monkeypatch.setattr(nv, "duracao_video", lambda v: 90.0)
    novo = tmp_path / "serie B" / "01.mp4"
    novo.parent.mkdir()
    novo.write_bytes(b"b" * 50)
    apagado = str(tmp_path / "serie A" / "01.mp4")
    _projeto(tmp_path / "shorts" / "01", video=apagado, video_tamanho=70, duracao=90.0)
    assert sm.projeto_do_episodio(novo).name == "01 (2)"
    _projeto(tmp_path / "shorts" / "01", video=apagado, video_tamanho=50, duracao=90.0)
    assert sm.projeto_do_episodio(novo).name == "01"  # o mesmo arquivo, que mudou de pasta
    _projeto(tmp_path / "shorts" / "01", video=apagado, duracao=44.0)
    assert sm.projeto_do_episodio(novo).name == "01 (2)"  # projeto antigo: so tem a duracao
    _projeto(tmp_path / "shorts" / "01", video=apagado)
    assert sm.projeto_do_episodio(novo).name == "01"  # nao da para saber: aproveita, como sempre


def test_triagem_nao_usa_a_transcricao_de_um_video_trocado(tmp_path):
    from videos_longos import triagem

    video = tmp_path / "live.mp4"
    video.write_bytes(b"x" * 100)
    pasta = _projeto(tmp_path / "live", video=str(video), video_tamanho=100, duracao=60.0)
    assert triagem._transcrita(pasta, video, 60.0) and not triagem._transcrita(None, video, 60.0)
    video.write_bytes(b"x" * 101)
    assert not triagem._transcrita(pasta, video, 60.0)


def test_peca_pronta_nao_vale_para_outro_arquivo(tmp_path):
    from videos_longos import render_melhores as r

    video = tmp_path / "01.mp4"
    video.write_bytes(b"x" * 100)
    peca = {"tipo": "trecho", "video": str(video), "a": 1.0, "b": 5.0}
    antes = r.chave(peca, {"arquivos": r._arquivos_da_peca(peca)})
    assert r.chave(peca, {"arquivos": r._arquivos_da_peca(peca)}) == antes
    video.write_bytes(b"x" * 101)
    assert r.chave(peca, {"arquivos": r._arquivos_da_peca(peca)}) != antes
    assert set(r._arquivos_da_peca({"tipo": "emenda", "video_a": str(video), "video_b": str(video)})) == {"video_a", "video_b"}


# ------------------------------------------------------------------ analisar de novo
def test_roteiro_revisado_volta_com_o_desfazer(tmp_path):
    from videos_longos import revisao_serie as rev
    from videos_longos import roteiro_melhores as rm

    gravar_json(tmp_path / "projeto.json", {"agradecimento": "Obrigado!"})
    base = {"versao": rm.VERSAO, "candidatos": [{"id": "a"}, {"id": "b"}], "blocos": [], "avisos": ["um aviso"]}
    rm.gravar(tmp_path, {**base, "ordem": ["a", "b"], "titulo": "T1", "revisado": False})
    assert "desfazer" not in rm.guardado(tmp_path)
    rm.gravar(tmp_path, {**base, "ordem": ["b", "a"], "titulo": "T1", "revisado": False})  # ninguem mexeu: nada a guardar
    assert "desfazer" not in rm.guardado(tmp_path) and rm.guardado(tmp_path)["avisos"] == ["um aviso"]
    rev.gravar(tmp_path, rm.guardado(tmp_path), {**rm.guardado(tmp_path), "titulo": "Meu título", "revisado": True,
                                                 "agradecimento": "Valeu!"})  # fmt: skip
    assert ler_json(tmp_path / "projeto.json")["agradecimento"] == "Valeu!"  # vale para a proxima analise
    dele = rm.guardado(tmp_path)
    novo = rm.gravar(tmp_path, {**base, "ordem": ["a"], "candidatos": [{"id": "a"}], "titulo": "T2", "revisado": False,
                                "agradecimento": "Valeu!"})  # fmt: skip
    assert novo["titulo"] == "T2" and "Desfazer" in novo["avisos"][0]
    volta = rev.desfazer(tmp_path, novo)
    assert volta["revisado"] and [volta[k] for k in ("ordem", "titulo", "candidatos")] == [
        dele[k] for k in ("ordem", "titulo", "candidatos")]  # fmt: skip
    assert rev.desfazer(tmp_path, volta)["titulo"] == "T1"  # e as mudancas de antes continuam na pilha


# ------------------------------------------------------------------ dois com o mesmo numero, e o que ficou de fora
def test_dois_episodios_com_o_mesmo_numero(tmp_path, monkeypatch):
    """Eram tratados como um so: metade dos momentos sumia, ou a cena saia com o som do outro video."""
    from interface_web import automacao
    from interface_web import serie as tela
    from interface_web.acoes import Aviso
    from videos_longos import serie_melhores as sm

    pasta = tmp_path / "Playlist"
    pasta.mkdir()
    for nome in ("01 - a.mp4", "02 - b.mp4", "02 - b parte 2.mp4", "03 - c.mp4"):
        (pasta / nome).write_bytes(b"x")
    aviso = sm.numeros_repetidos(sm.episodios_da_pasta(pasta))
    assert "número 2" in aviso and "“02 - b.mp4”" in aviso and "“02 - b parte 2.mp4”" in aviso and "Renomeie" in aviso
    with pytest.raises(RuntimeError, match="número 2"):
        sm.criar(pasta, "Numero Repetido", top10=False)
    assert not sm.pasta_da_serie("Numero Repetido").exists()
    with pytest.raises(Aviso, match="Playlist: Mais de um vídeo com o número 2"):
        tela.series_da_pasta(pasta)
    r = automacao.executar("melhores_momentos_serie", {"pasta": str(pasta), "serie": "Numero Repetido"})
    assert not r["ok"] and "número 2" in r["aviso"]
    # video sem numero ganha um que ninguem usa (e nao o de outro episodio)
    (pasta / "02 - b parte 2.mp4").rename(pasta / "especial.mp4")
    eps = sm.episodios_da_pasta(pasta)
    assert not sm.numeros_repetidos(eps) and [e["ep"] for e in eps] == [1, 2, 3, 4]
    assert next(e for e in eps if e["ep"] == 4)["video"].name == "especial.mp4"
    so_nomes = tmp_path / "Sem numero"
    so_nomes.mkdir()
    for nome in ("b.mp4", "a.mp4", "c.mp4"):
        (so_nomes / nome).write_bytes(b"x")
    assert [(e["ep"], e["video"].name) for e in sm.episodios_da_pasta(so_nomes)] == [(1, "a.mp4"), (2, "b.mp4"), (3, "c.mp4")]


def test_o_que_ficou_de_fora_aparece_na_revisao(serie_na_tela):
    """O episodio que a analise nao conseguiu ler so aparecia no registro da tarefa: o video saia sem ele, em silencio."""
    from interface_web import serie as tela
    from videos_longos import revisao_serie as rev
    from videos_longos import roteiro_melhores as rm

    pasta, texto = serie_na_tela, "Todos os episódios entraram na análise"
    itens = {i["texto"]: i for i in rev.checklist(rm.guardado(pasta), rev.contexto(pasta))}
    assert texto not in itens  # roteiro de antes: ninguem sabe
    rm.anotar_analise(pasta, ["O chat não foi lido.", "EP 2 ficou de fora: não achei o vídeo."], {2: "EP 2 (parte)"})
    d = tela.abrir(pasta.name)
    assert d["avisos"][0] == "EP 2 ficou de fora: não achei o vídeo." and "O chat não foi lido." in d["avisos"]
    assert [e["fora"] for e in d["episodios"]] == [False, True, False]
    item = {i["texto"]: i for i in rev.checklist(rm.guardado(pasta), rev.contexto(pasta))}[texto]
    assert not item["ok"] and "EP 2 (parte)" in item["detalhe"]
    rm.anotar_analise(pasta, [], {})  # analisado de novo, agora com todos
    assert {i["texto"]: i["ok"] for i in rev.checklist(rm.guardado(pasta), rev.contexto(pasta))}[texto]
    tela.executar("serie_mudar", {"p": pasta.name, "op": "titulo", "valor": "Outro"})
    assert "analise" in rm.guardado(pasta)  # mexer no roteiro nao apaga o aviso


def test_cartela_comprida_fica_tempo_de_ler():
    from videos_longos import transicoes as tr

    assert tr.segundos_da_cartela("EP 3 · O castelo", 1.2) == 1.2 == tr.segundos_da_cartela("", 1.2)
    top10 = "TOP 7 · O dia em que a ponte caiu com todo mundo em cima"
    assert 2.9 <= tr.segundos_da_cartela(top10, 1.2) <= 3.0 == tr.segundos_da_cartela("um " * 40, 1.2)


# ================================================================== lentos: com ffmpeg de verdade
def _ffmpeg(*args):
    prog = shutil.which("ffmpeg")
    if not prog:
        pytest.skip("ffmpeg nao encontrado")
    r = subprocess.run([prog, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *map(str, args)], capture_output=True)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-800:]
    return prog


@pytest.mark.lento
def test_video_sem_nenhum_som_sai_com_aviso(tmp_path):
    """So silencio na serie inteira: antes o render rodava ate o fim e parava com erro, sem video."""
    from nucleo.video import extrair_audio
    from videos_longos import mixagem_longo as mix

    mudo, saida = tmp_path / "mudo.wav", tmp_path / "final.m4a"
    prog = _ffmpeg("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", 4, mudo)
    m = mix.finalizar(prog, ["-i", str(mudo)], None, saida)
    assert m["mudo"] and not m["ok"] and saida.stat().st_size > 0 and "sem nenhum som" in mix.aviso_do_volume(m)
    tom = tmp_path / "tom.wav"
    _ffmpeg("-f", "lavfi", "-i", "sine=frequency=500:duration=6", "-ac", 2, tom)
    m = mix.finalizar(prog, ["-i", str(tom)], None, saida)
    assert m["ok"] and abs(m["i"] + 14) <= 0.7 and mix.aviso_do_volume(m) == ""
    assert "-20" in mix.aviso_do_volume({"i": -20, "tp": -3, "ok": False})
    so_imagem = tmp_path / "sem_trilha.mp4"
    _ffmpeg("-f", "lavfi", "-i", "color=c=blue:s=160x90:r=10:d=1", "-pix_fmt", "yuv420p", so_imagem)
    with pytest.raises(RuntimeError, match="não tem som"):
        extrair_audio(so_imagem)


@pytest.mark.lento
def test_quadro_parado_nao_muda_de_cor(tmp_path):
    """Gravacao de verdade vem marcada como bt709. O quadro parado do fim (agradecimento) passava por um .png e voltava
    com a cor um pouco trocada: dava um pulo visivel na emenda com o momento."""
    import subprocess
    from fractions import Fraction

    import numpy as np

    from nucleo.video import achar_programa
    from videos_longos import editar_episodio as ee
    from videos_longos import render_melhores as rm
    from videos_longos import transicoes

    ffmpeg, video = achar_programa("ffmpeg"), tmp_path / "live.mp4"
    subprocess.run([ffmpeg, "-loglevel", "error", "-y", "-f", "lavfi", "-i", "smptehdbars=size=640x360:rate=30:duration=2",
                    "-f", "lavfi", "-t", "2", "-i", "anullsrc=r=48000:cl=stereo", "-vf",
                    "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=colorspace=bt709:"
                    "color_primaries=bt709:color_trc=bt709:range=tv", "-c:v", "libx264", "-crf", "10", str(video)],
                   check=True)  # fmt: skip
    peca = {"tipo": "fim", "ep": 1, "id": "x", "video": str(video), "t": 1.5, "b": 1.5, "cauda": 0.0, "cartao": 1.0, "j": 0.5,
            "dur": 1.5, "outro": None, "tem_audio": False, "texto": "Valeu"}  # fmt: skip
    ctx = {"largura": 640, "altura": 360, "fps": Fraction(30), "ident": transicoes.identidade({}, {}), "som": None,
           "cod_args": ee.args_video("x264")}  # fmt: skip
    base = tmp_path / "peca"
    base.with_suffix(".ass").write_text(transicoes.ass_cartela("Valeu", 1.0, 640, 360, ctx["ident"]), encoding="utf-8")
    assert rm._quadro_da_cartela(ffmpeg, peca, base, ctx) == 0
    assert rm._rodar(rm.comando(peca, ffmpeg, base, ctx), tmp_path) == 0

    def quadro(arq, t):
        cru = subprocess.run([ffmpeg, "-loglevel", "error", "-ss", str(t), "-i", str(arq), "-frames:v", "1", "-f",
                              "rawvideo", "-pix_fmt", "yuv420p", "-"], capture_output=True, check=True).stdout  # fmt: skip
        return np.frombuffer(cru, np.uint8).astype(int)

    diferenca = np.abs(quadro(video, 1.5) - quadro(base.with_suffix(".mp4"), 0))
    assert diferenca.mean() < 1.0  # com o .png: 5,1


@pytest.mark.lento
def test_musica_o_tempo_todo_e_feita_em_pedacos(tmp_path, monkeypatch):
    """A janela inteira ia para a memoria (134 MB por minuto): numa hora de video o PC travava. Em pedacos, o som e o mesmo."""
    import numpy as np

    from shorts import biblioteca
    from videos_longos import mixagem_longo as mix

    prog = _ffmpeg("-f", "lavfi", "-i", "sine=f=220:d=7:r=48000", "-ac", 2, tmp_path / "musica.wav")
    monkeypatch.setattr(biblioteca, "caminho", lambda *a: tmp_path / "musica.wav")
    janelas = [{"inicio": 0.0, "fim": 9.0, "clima": "calmo", "motivo": "cama", "faixa": "calmo/a.mp3"},
               {"inicio": 9.0, "fim": 20.0, "clima": "tenso", "motivo": "cama", "faixa": "calmo/a.mp3"}]  # fmt: skip
    trilhas = []
    for bloco in (60, 0.37):
        monkeypatch.setattr(mix, "MUSICA_BLOCO", int(bloco * mix.TAXA))
        destino = tmp_path / f"trilha{bloco}.raw"
        conf = mix.config_mix({"mm_musica_modo": "cama"}, {})
        assert mix.gravar_trilha(prog, janelas, [(2.0, 5.0), (12.0, 13.0)], [7.5], conf, 20.0, destino)
        trilhas.append(np.fromfile(destino, np.int16).astype(int))
    assert len(trilhas[0]) == len(trilhas[1]) and np.abs(trilhas[0] - trilhas[1]).max() <= 1
    toca = np.abs(trilhas[0].reshape(-1, 2)[:, 0])
    por_seg = [int(toca[k * mix.TAXA : (k + 1) * mix.TAXA].max()) for k in range(20)]
    calada = [k for k, v in enumerate(por_seg) if not v]
    assert set(calada) <= {5, 6, 7, 8}, por_seg  # so some em volta da piada
    assert 0 < por_seg[3] < por_seg[10] / 2 and por_seg[18] > 0  # baixinha por baixo da fala, e continua ate o fim
