# Issues #41 a #45: tirar ou excluir um video na revisao antes de publicar, o calendario do campo de data e o Excluir no botao
# direito das listas; marcar todos e a barra clicavel em Liberar espaco. O navegador e o do test_studio_unico.
import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from test_studio_unico import _foto, navegador, sem_tarefas  # noqa: F401 (fixtures)

from interface_web import acoes, automacao, paginas
from nucleo import limpeza
from nucleo.comum import PASTA_SHORTS, gravar_json
from publicacao import fila
from publicacao.horario import agora
from videos_longos import render_melhores, roteiro_melhores

NOME = "Kit de tirar - melhores momentos"


@pytest.fixture
def kit(monkeypatch, tmp_path):
    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "configuracoes")
    lixo = []

    def lixeira(caminhos):
        for c in map(Path, caminhos):
            if c.exists():
                lixo.append(c.name)
                c.unlink()
        return True

    monkeypatch.setattr(limpeza, "mandar_para_lixeira", lixeira)
    pasta = PASTA_SHORTS / NOME
    (pasta / "episodio").mkdir(parents=True)
    rot = {
        "versao": 1,
        "ordem": ["a"],
        "candidatos": [{"id": "a", "ep": 1, "inicio": 0, "fim": 30, "nota": 9}],
        "blocos": [],
    }
    gravar_json(pasta / "roteiro.json", rot)
    gravar_json(pasta / "projeto.json", {"tipo": "melhores_serie", "serie": "Kit", "fontes": [{}]})
    videos = []
    for i, rotulo in (("completo", "Completo"), ("top10", "Top 10")):
        arq, srt = pasta / "episodio" / f"{i}.mp4", pasta / "episodio" / f"{i}.srt"
        arq.write_bytes(b"x")
        srt.write_text("1", encoding="utf-8")
        videos.append({"id": i, "rotulo": rotulo, "arquivo": str(arq), "titulo": f"Caí da ponte {i}", "descricao": "d",
                       "legendas": [str(srt)], "capitulos": []})  # fmt: skip
    guardado = roteiro_melhores.guardado(pasta) or rot
    gravar_json(
        pasta / "melhores.json", {"videos": videos, "assinatura": render_melhores.assinatura_do_roteiro(guardado)}
    )
    yield pasta, lixo
    shutil.rmtree(pasta, ignore_errors=True)


def test_tirar_da_lista_deixa_o_video_no_pc(kit):
    rev = paginas.revisar_longo(NOME)
    completo, top = rev["itens"]
    assert completo["pode_excluir"] and top["pode_excluir"]
    campos = {completo["id"]: {**completo, "titulo": "Mudei o título"}, top["id"]: {"horario": "data errada"}}
    r = acoes.executar("revisao_tirar", {"id": rev["id"], "item": top["id"], "campos": campos})
    assert [i["titulo"] for i in r["revisao"]["itens"]] == ["Mudei o título"]
    assert kit[1] == [] and len(paginas.revisar_longo(NOME)["itens"]) == 2  # aparece de novo no proximo Publicar
    assert "aviso" in acoes.executar("revisao_tirar", {"id": rev["id"], "item": top["id"]})


def test_excluir_o_top_10_nao_mexe_no_completo(kit):
    pasta, lixo = kit
    rev = paginas.revisar_longo(NOME)
    r = acoes.executar("revisao_tirar", {"id": rev["id"], "item": rev["itens"][1]["id"], "excluir": True})
    assert lixo == ["top10.mp4", "top10.srt"] and (pasta / "episodio" / "completo.mp4").exists()
    assert len(r["revisao"]["itens"]) == 1 == len(paginas.revisar_longo(NOME)["itens"])
    assert paginas._info(NOME)["numeros_longo"]["videos"] == ["Completo"]  # publicar so ele fecha o projeto


def test_excluir_recusa_o_que_esta_na_fila_e_o_que_nao_e_de_serie(kit, tmp_path):
    rev = paginas.revisar_longo(NOME)
    it = paginas._revisoes[rev["id"]][1]
    fila.adicionar([it])
    assert "na fila" in acoes.executar("revisao_tirar", {"id": rev["id"], "item": it["id"], "excluir": True})["aviso"]
    solto = fila.novo_item("longo", "Outro projeto", tmp_path / "ep.mp4", "Ep", "2099-01-05T18:00:00-03:00")
    rev = paginas.abrir_revisao([solto])
    assert not rev["itens"][0]["pode_excluir"]
    assert "aviso" in acoes.executar("revisao_tirar", {"id": rev["id"], "item": solto["id"], "excluir": True})
    assert kit[1] == [] and "não funciona pela automação" in automacao.executar("revisao_tirar", {})["aviso"]


@pytest.mark.lento
def test_botao_direito_calendario_e_tirar_na_tela(navegador, kit):  # noqa: F811
    pag = navegador
    pag.click('[data-tela="longos"]')
    linha = pag.locator(f'#tela-longos [data-nome="{NOME}"]')
    linha.click(button="right")
    _foto(pag, "direito_lista")
    pag.click(".menu-direito >> text=Excluir…")
    pag.locator(".janela-topo h2", has_text="Excluir").wait_for()
    pag.keyboard.press("Escape")
    pag.click('#tela-longos [data-detalhe] [data-acao="publicar_episodio"] >> nth=0')
    pag.locator(".pub-item").nth(1).wait_for()
    # calendario: o mes que vem, dia 15, e a hora
    campo = pag.locator("[name=horario]")
    campo.click()
    pag.locator(".calendario").wait_for()
    _foto(pag, "calendario")
    pag.keyboard.press("Escape")
    assert (
        not pag.locator(".calendario").count() and pag.locator(".pub-item").count() == 2
    )  # o Esc fecha so o calendario
    campo.click()
    pag.fill(".calendario input", "19:30")
    pag.click('.calendario [data-mes="1"]')
    pag.click('.calendario [data-dia="15"]')
    amanha = agora() + timedelta(days=1)  # a sugestao e amanha: o "mes que vem" conta a partir dela
    ano, mes = (amanha.year + 1, 1) if amanha.month == 12 else (amanha.year, amanha.month + 1)
    assert campo.input_value() == f"15/{mes:02d}/{ano} 19:30"
    pag.locator("[data-dia].sub", has_text=f"15/{mes:02d} às 19:30").wait_for()
    # tirar o Top 10 com o botao direito, excluindo o arquivo
    pag.fill("[name=titulo]", "Caí da ponte e perdi tudo")
    pag.locator(".pub-item").nth(1).click(button="right")
    pag.click(".menu-direito >> text=Tirar ou excluir…")
    _foto(pag, "tirar")
    pag.click("text=Excluir o vídeo >> nth=-1")
    pag.wait_for_function("document.querySelectorAll('.pub-item').length === 1")
    _foto(pag, "um_so")
    assert kit[1] == ["top10.mp4", "top10.srt"]
    assert pag.input_value("[name=titulo]") == "Caí da ponte e perdi tudo" and "2 vídeos" not in pag.inner_text(
        ".janela-topo"
    )
    # tirar o ultimo fecha a revisao
    pag.click(".pub-tirar")
    pag.click(".dialogo-botoes >> text=Tirar da lista")
    pag.wait_for_function("document.getElementById('janela').classList.contains('escondida')")
    assert (kit[0] / "episodio" / "completo.mp4").exists()


@pytest.mark.lento
def test_liberar_espaco_marca_todos_e_pela_barra(navegador, monkeypatch):  # noqa: F811
    def proj(nome, aviso="", travado=False):
        caixas = [{"cat": c, "nome": c, "tamanho": "1 GB", "marcado": False} for c in ("original", "projeto")]
        return {"nome": nome, "situacao": "Publicado", "codigo": "publicado", "ultimo_uso": "hoje", "aviso": aviso,
                "travado": travado, "caixas": caixas}  # fmt: skip

    projetos = [proj(f"Live {i}") for i in range(10)] + [
        proj("Na fila", "Tem vídeo daqui na fila"),
        proj("Rodando", "Espere", True),
    ]
    monkeypatch.setattr(paginas, "espaco_da_tela", lambda: {"total": "9 GB", "livre": "45 GB", "limite": "", "passou": False,
                        "pouco_livre": False, "minimo": "20 GB", "pct": 0, "projetos": projetos})  # fmt: skip
    monkeypatch.setattr(paginas, "espaco_conta", lambda m: {"texto": f"{len(m)} marcados", "livre": len(m)})
    mandados = []
    monkeypatch.setattr(paginas, "espaco_mandar", lambda m: mandados.append(m) or {"ok": True})
    pag = navegador
    pag.evaluate("() => { app.janelas.espaco(); }")
    total = lambda n: pag.locator("[data-total]", has_text=f"{n} marcados").wait_for()  # noqa: E731
    barra = pag.locator(".espaco-projeto").nth(0)
    barra.locator("strong").click()  # o nome do projeto, longe do quadradinho
    assert barra.locator("input:checked").count() == 2
    barra.locator("strong").click()
    assert barra.locator("input:checked").count() == 0
    barra.locator(".opcao span").first.click()  # o texto da caixinha marca so ela
    assert barra.locator("input:checked").count() == 1
    pag.locator(".espaco-projeto.travado strong").click()
    assert pag.locator("input[data-cat]:checked").count() == 1
    pag.click('#janela [data-b="todos"]')
    total(20)
    assert pag.locator("[data-com-aviso] input:checked").count() == 0  # fila e tarefa rodando ficam de fora
    _foto(pag, "marcar_todos")
    pag.click('#janela [data-b="ok"]')
    pag.locator(".dialogo-lista", has_text="e mais 2 projeto(s)").wait_for()
    pag.click(".dialogo-botoes >> text=Cancelar")
    assert not mandados  # sem confirmar, nada vai
    pag.click('#janela [data-b="nenhum"]')
    assert pag.locator("input[data-cat]:checked").count() == 0
