# Issue #46: a tela Videos longos nao mostra um por um os episodios que so alimentam os melhores momentos e as retrospectivas.
import shutil

import pytest
from test_studio_unico import _foto, navegador, sem_tarefas  # noqa: F401 (fixtures)

from interface_web import dados
from nucleo.comum import PASTA_SHORTS, gravar_json

SERIE, LIVE = "Fontes - melhores momentos", "Fontes live minha"
EPS = [f"{n:02d} - Episódio da fonte #{n}" for n in (1, 2, 3)]


@pytest.fixture
def playlist():
    projetos = {
        SERIE: {"tipo": "melhores_serie", "serie": "Fontes", "fontes": [{"ep": 1, "projeto": EPS[0]}]},
        LIVE: {"video": "x.mp4"},
    }
    projetos.update({nome: {"fonte_baixada": True, "serie": {"nome": "Fontes", "episodio": 1}} for nome in EPS})
    for nome, projeto in projetos.items():
        (PASTA_SHORTS / nome).mkdir(parents=True)
        gravar_json(PASTA_SHORTS / nome / "projeto.json", projeto)
    gravar_json(PASTA_SHORTS / EPS[2] / "edicao.json", {"versao": 3, "cortes": []})  # este o dono foi editar
    yield
    for nome in projetos:
        shutil.rmtree(PASTA_SHORTS / nome, ignore_errors=True)


def test_so_a_fonte_que_ninguem_editou_e_escondida(playlist):
    fonte = {i["nome"]: i["so_fonte"] for i in dados.lista("longos")}
    assert [fonte[n] for n in EPS] == [True, True, False]
    assert not fonte[SERIE] and not fonte[LIVE]  # a serie e a live de verdade ficam


@pytest.mark.lento
def test_a_tela_esconde_mostra_e_procura(navegador, playlist):  # noqa: F811
    pag = navegador
    pag.click('[data-tela="longos"]')

    def nomes():
        return set(pag.locator("#tela-longos [data-nome]").evaluate_all("(x) => x.map((e) => e.dataset.nome)"))

    botao = pag.locator("#tela-longos [data-fontes]")
    pag.locator("#tela-longos [data-fontes]", has_text="(2)").wait_for()
    assert {SERIE, LIVE, EPS[2]} <= nomes() and not {EPS[0], EPS[1]} & nomes()
    _foto(pag, "sem_fontes")
    botao.click()
    assert set(EPS) <= nomes()
    pag.click(f'#tela-longos [data-nome="{EPS[0]}"]')
    botao.click()  # esconder com um deles aberto: o cartao passa para um projeto da lista
    assert not {EPS[0], EPS[1]} & nomes()
    assert pag.locator("#tela-longos .proj-linha.escolhida").count() == 1
    pag.fill("#tela-longos [data-filtro]", "episodio da fonte #2")
    assert nomes() == {EPS[1]}  # procurar pelo nome acha
