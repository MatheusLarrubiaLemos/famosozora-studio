# EMBALAGEM do video longo (publicacao/embalagem.py, publicacao/thumbs.py, interface_web/embalagem.py): titulos com prova,
# resumo revisado, thumbs do proprio video, avisos na revisao e o "publicar assim mesmo".
import subprocess
from pathlib import Path

import pytest

from interface_web import acoes, automacao, paginas
from interface_web import embalagem as tela
from nucleo import claude_local, comum
from nucleo.comum import gravar_json
from publicacao import embalagem, fila, rascunhos, thumbs
from videos_longos import serie_melhores  # noqa: F401 (guarda a pasta dos projetos ao abrir)

FALA = """TRANSCRICAO
[00:00:10-00:00:14] hoje a gente vai atras do dragao azul na mina
[00:01:00-00:01:05] cavei reto pra baixo e perdi tres horas de ferro
[00:05:00-00:05:04] nao acredito que ele roubou meu cavalo
"""


@pytest.fixture
def projeto(monkeypatch, tmp_path):
    for modulo in (comum, rascunhos, automacao):
        monkeypatch.setattr(modulo, "PASTA_SHORTS", tmp_path / "shorts", raising=False)
    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "configuracoes")
    from canal import videos

    monkeypatch.setattr(
        videos, "guardados", lambda: {"videos": [{"codigo": "AAAAAAAAAAA", "titulo": "Achei a mina de ouro"}]}
    )
    p = tmp_path / "shorts" / "Live do dragao"
    (p / "episodio").mkdir(parents=True)
    (p / "analise").mkdir()
    video = tmp_path / "live.mp4"
    video.write_bytes(b"x")
    (p / "episodio" / "ep.mp4").write_bytes(b"x")
    gravar_json(
        p / "projeto.json",
        {"video": str(video), "duracao": 600, "jogo": "Mina Azul", "camera_area": [0, 0.75, 0.25, 0.25]},
    )
    (p / "transcricao_para_claude.txt").write_text(FALA, encoding="utf-8")
    gravar_json(p / "episodio" / "episodio.json", {"arquivo": "ep.mp4", "mapa": [[0, 100, 0, 1.0], [100, 100, 280, 1.0]],
                                                   "capitulos": [{"inicio": 0, "titulo": "A mina"}]})  # fmt: skip
    momentos = [{"id": "m1", "inicio": 58, "pico": 63, "fim": 70, "nota": 9, "titulo": "Perdeu o ferro na lava"},
                {"id": "m2", "inicio": 200, "pico": 210, "fim": 220, "nota": 10, "titulo": "Cortado do episodio"},
                {"id": "m3", "inicio": 298, "pico": 302, "fim": 306, "nota": 8, "titulo": "O dragao rouba o cavalo"}]  # fmt: skip
    from autoedit import banco_momentos

    monkeypatch.setattr(banco_momentos, "momentos_do_projeto", lambda pasta, duracao=0.0: momentos)
    return p


def _item(p, **mais):
    item = fila.novo_item("longo", p.name, p / "episodio" / "ep.mp4", "Live do dragao", "2099-01-05T18:00:00-03:00")
    item.update(episodio={"id": "ep1", "numero": 1, "total": 1}, partes={"resumo": "Resumo velho.", "resumo_en": ""},
                descricao="Resumo velho.\n\n0:00 A mina\n\nMe sigão!", **mais)  # fmt: skip
    return item


CERTO = {"titulos": [{"titulo": "Cavei reto pra baixo e perdi 3 horas de ferro", "prova": "Cavei reto pra baixo e perdi três horas"},
                     {"titulo": "O dragão roubou meu cavalo na mina", "prova": "ele roubou meu cavalo"},
                     {"titulo": "VOCÊ NÃO VAI ACREDITAR", "prova": "ele roubou meu cavalo"},
                     {"titulo": "Matei o rei da montanha", "prova": "matei o rei da montanha"},
                     {"titulo": "Achei a mina de ouro", "prova": "vai atras do dragao azul"}],
         "resumo": "Fui atras do dragao na Mina Azul e perdi o ferro. O video ficou ruim.\nNo fim ele rouba meu cavalo, nao da nem tempo.",
         "thumbs": [{"momento": "M02", "texto": "cadê meu cavalo"}, {"momento": "M99", "texto": "x"}]}  # fmt: skip


def test_material_so_tem_o_que_ficou_no_video(projeto):
    mat = embalagem.material(_item(projeto))
    assert [m["ideia"] for m in mat["momentos"]] == ["Perdeu o ferro na lava", "O dragao rouba o cavalo"]
    assert [m["no_video"] for m in mat["momentos"]] == [63, 122]  # 302 da live = 22 s dentro do 2o pedaco
    assert (
        mat["jogo"] == "Mina Azul"
        and mat["momentos"][0]["camera"] == [0, 0.75, 0.25, 0.25]
        and "cavalo" in mat["falas"]
    )
    pedido = embalagem.texto_pedido(mat)
    assert "M02 · 00:02:02 do vídeo: O dragao rouba o cavalo" in pedido and "Achei a mina de ouro" in pedido
    assert "titulos_en" not in pedido


def test_titulo_sem_prova_repetido_ou_que_so_grita_nao_passa(projeto):
    mat = embalagem.material(_item(projeto))
    conferir = embalagem.validar(mat)
    erros = " | ".join(conferir(CERTO))
    assert "ACREDITAR" in erros and "“matei o rei da montanha” não está" in erros and "igual ao de outro" in erros
    assert "M99" in erros and "fala mal" in erros
    assert conferir(CERTO) == []  # na 2a vez so o essencial: o que continuou errado sai no limpar
    limpo = embalagem.limpar(CERTO, mat)
    assert [t["titulo"] for t in limpo["titulos"]] == [
        "Cavei reto pra baixo e perdi 3 horas de ferro",
        "O dragão roubou meu cavalo na mina",
    ]
    assert limpo["resumo"] == "No fim ele rouba meu cavalo, não da nem tempo."
    assert limpo["thumbs"] == [{"momento": "M02", "texto": "cadê meu cavalo"}]
    assert embalagem.validar(mat)({"titulos": []}) and embalagem.validar(mat)([])


def _sem_ffmpeg(monkeypatch):
    feitas = []

    def montar(momento, texto, destino, ident, etiqueta=""):
        Path(destino).write_bytes(b"png")
        feitas.append((momento["id"], texto, etiqueta))
        return True

    monkeypatch.setattr(thumbs, "montar", montar)
    monkeypatch.setattr(thumbs, "melhor_instante", lambda video, t, camera=None: t)
    monkeypatch.setattr(thumbs, "desenho", lambda imagem: [])
    return feitas


def test_da_revisao_ao_titulo_escolhido(projeto, monkeypatch):
    feitas = _sem_ffmpeg(monkeypatch)
    item = _item(projeto)
    rev = paginas.abrir_revisao([item])
    da_tela = rev["itens"][0]
    assert any(a["troca"] == "Me sigam" for a in da_tela["achados"])
    quem = {"id": rev["id"], "item": item["id"]}
    pedidos = []
    monkeypatch.setattr(
        tela, "rodar_script", lambda modulo, *a, projeto="": pedidos.append((modulo, a)) or type("T", (), {"id": "t1"})
    )
    assert acoes.executar("embalagem_pedir", quem)["tarefa"] == "t1"
    assert pedidos[0][0] == "publicacao.embalagem" and Path(pedidos[0][1][1]).exists()
    embalagem.fazer(
        comum.ler_json(Path(pedidos[0][1][1])), pedir=lambda pedido, validar, *a: CERTO, avisar=lambda t: None
    )
    assert feitas == [("M02", "cadê meu cavalo", ""), ("M01", "", "")]  # falta uma: entra o de maior nota, sem texto
    s = acoes.executar("embalagem_ver", quem)["sugestoes"]
    assert len(s["titulos"]) == 2 and len(s["thumbs"]) == 2 and "Só 2 de 5" in s["aviso"]
    r = acoes.executar("embalagem_usar", {**quem, "qual": "titulo", "n": 1})["revisao"]["itens"][0]
    assert r["titulo"] == "O dragão roubou meu cavalo na mina"
    r = acoes.executar("embalagem_usar", {**quem, "qual": "resumo"})["revisao"]["itens"][0]
    assert (
        r["descricao"].startswith("No fim ele rouba")
        and "Resumo velho" not in r["descricao"]
        and "0:00 A mina" in r["descricao"]
    )
    r = acoes.executar("embalagem_usar", {**quem, "qual": "thumb", "n": 0})["revisao"]["itens"][0]
    assert r["thumb"].endswith(".png")
    r = acoes.executar("embalagem_corrigir", quem)["revisao"]["itens"][0]
    assert "Me sigam!" in r["descricao"] and not r["achados"]
    assert "não existe mais" in acoes.executar("embalagem_usar", {**quem, "qual": "titulo", "n": 9})["aviso"]


def test_com_serie_o_titulo_escolhido_ganha_o_numero(projeto, monkeypatch):
    _sem_ffmpeg(monkeypatch)
    item = _item(projeto, serie={"nome": "Mina Azul", "episodio": 4, "dia": None})
    rev = paginas.abrir_revisao([item])
    embalagem.fazer(item, pedir=lambda pedido, validar, *a: CERTO, avisar=lambda t: None)
    r = acoes.executar("embalagem_usar", {"id": rev["id"], "item": item["id"], "qual": "titulo", "n": 1})["revisao"][
        "itens"
    ][0]
    assert r["titulo"] == "O dragão roubou meu cavalo na mina - Mina Azul - Ep. 4"


def test_sem_o_claude_ainda_faz_as_thumbs(projeto, monkeypatch):
    _sem_ffmpeg(monkeypatch)

    def pedir(*a):
        raise claude_local.ErroClaude("não achei o Claude Code")

    r = embalagem.fazer(_item(projeto), pedir=pedir, avisar=lambda t: None)
    assert not r["titulos"] and len(r["thumbs"]) == 2 and "não achei o Claude Code" in r["aviso"]


def test_confirmar_pergunta_antes_de_palavrao_e_titulo_repetido(projeto, monkeypatch):
    monkeypatch.setattr("publicacao.conferencia.que_param", lambda itens: [])  # a conferencia do video tem teste proprio
    monkeypatch.setattr(paginas, "publicar", lambda itens, so_arquivo=False: type("T", (), {"id": "t9"}))
    monkeypatch.setattr(paginas, "salvar_ajustes", lambda d: None)
    rev = paginas.abrir_revisao([_item(projeto)])
    base = {k: rev["itens"][0][k] for k in ("horario", "descricao", "tags", "playlist", "thumb")}
    for titulo in ("Que porra de dragão foi essa", "Achei a mina de ouro"):
        campos = {rev["itens"][0]["id"]: {**base, "titulo": titulo}}
        r = acoes.executar("revisao_confirmar", {"id": rev["id"], "campos": campos})
        assert len(r["perguntar"]) == 1 and not fila.itens()
    with pytest.raises(acoes.Aviso, match="assim_mesmo"):
        automacao.publicar_confirmar(rev["id"], {"campos": campos})
    r = acoes.executar("revisao_confirmar", {"id": rev["id"], "campos": campos, "assim_mesmo": True})
    assert r["tarefa"] == "t9" and fila.itens()[0]["titulo"] == "Achei a mina de ouro"


def test_trocar_resumo_que_o_dono_ja_mudou_nao_apaga_o_dele():
    assert embalagem.trocar_resumo("Meu texto.\n\n0:00 A", "Resumo velho.", "Novo.") == "Novo.\n\nMeu texto.\n\n0:00 A"
    assert embalagem.trocar_resumo("", "", "Novo.") == "Novo."


def test_texto_da_thumb_o_maior_possivel():
    linhas, letra = thumbs._linhas("CAIU DA PONTE", 600, 500)
    assert len(linhas) == 3 and letra > 100
    assert thumbs._linhas("IMPOSSÍVEL", 600, 500)[0] == ["IMPOSSÍVEL"]
    assert thumbs.semelhanca([1, 2, 3], [10, 20, 30]) == pytest.approx(1) and thumbs.semelhanca([], []) == 0


@pytest.mark.lento
def test_thumb_de_verdade_e_a_parecida(tmp_path, monkeypatch):
    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "configuracoes")
    video = tmp_path / "v.mp4"
    # o jogo muda de cena no segundo 4; a camera (canto de baixo, a esquerda) fica borrada menos perto de 2,4 s
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=10:d=4", "-f", "lavfi", "-i",
                    "mandelbrot=s=1280x720:r=10", "-f", "lavfi", "-i", "testsrc=s=320x180:r=10:d=8", "-filter_complex",
                    "[1]trim=duration=4,setsar=1[b];[0]setsar=1[a];[a][b]concat[j];[2]boxblur=12:enable='lt(t,2.3)+gt(t,2.7)'[c];"
                    "[j][c]overlay=0:540", "-t", "8", "-pix_fmt", "yuv420p", "-preset", "ultrafast", str(video)], check=True)  # fmt: skip
    camera = [0, 0.75, 0.25, 0.25]
    assert 2.2 <= thumbs.melhor_instante(video, 2.0, camera) <= 2.8
    from videos_longos import transicoes

    ident, feitas = transicoes.identidade(), []
    for k, (t, texto) in enumerate(((2.4, "caiu da ponte"), (2.4, "perdi tudo"), (6, "caiu da ponte"))):
        arq = tmp_path / f"pasta com espaço e 'aspas' {k}" / "thumb.png"
        assert thumbs.montar({"video": video, "t": t, "camera": camera}, texto, arq, ident, "#4")
        feitas.append(arq)
    thumbs.lembrar(feitas[0], "Episódio 3", "Série")
    assert thumbs.parecida(feitas[1]) == "Episódio 3" and thumbs.parecida(feitas[2]) == ""
    assert thumbs.parecida(feitas[1], menos="Episódio 3") == ""
    assert not thumbs.montar({"video": tmp_path / "nao_existe.mp4", "t": 1}, "x", tmp_path / "x.png", ident)
