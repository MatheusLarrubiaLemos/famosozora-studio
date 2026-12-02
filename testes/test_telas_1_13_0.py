# Telas da versao 1.13.0 (lento, precisa de tkinter; no Linux, rodar com xvfb-run): trilha de etapas nas abas,
# cartoes com numeros, Inicio, tela Tarefa, sino dos avisos, revisao antes de agendar e Juntar videos.
# Rodar: python -m pytest -m lento testes/test_telas_1_13_0.py
import json

import pytest
from conftest import PASTA_TRABALHO
from test_telas import _esperar, studio  # noqa: F401  (o "studio" e uma fixture do pytest)

pytestmark = pytest.mark.lento
PROJETO = PASTA_TRABALHO / "shorts" / "teste das telas"


def _selecionar(st, aba, nome="teste das telas"):
    st.atualizar(forcar=True)
    aba.tree.selection_set(nome)
    aba.selecao_mudou()
    st.raiz.update()


# ------------------------------------------------------------------ Fase 2: trilha de etapas
def test_trilha_mostra_a_etapa_certa_nos_shorts(studio):  # noqa: F811
    st, registro, erros = studio
    st.mostrar("shorts")
    aba = st.aba_shorts
    _selecionar(st, aba)
    # o projeto de teste tem 2 Shorts gerados, nenhum revisado: a etapa de agora e "Revisados"
    assert [s for _, s, *_ in aba.trilha.linhas] == ["feito", "feito", "feito", "agora", "falta"]
    assert aba.trilha.winfo_manager() == "pack"
    assert str(aba.btn_principal.cget("text")) == "Revisar os Shorts"
    # os dois Shorts revisados no editor: a etapa de agora vira "Agendados" e o botao laranja agenda
    for n in (1, 2):
        (PROJETO / "legendas" / f"{n:02d}_editada.json").write_text("{}")
    _selecionar(st, aba)
    assert aba.trilha.situacao("revisados") == "feito" and aba.trilha.situacao("agendados") == "agora"
    assert str(aba.btn_principal.cget("text")) == "Publicar os Shorts"
    # clicar numa etapa feita faz a acao dela de novo (aqui: gerar os Shorts = roda o script)
    antes = len(registro)
    assert aba.trilha.clicar("gerados")
    assert any("roda" in r or "pergunta" in r for r in registro[antes:]), registro[antes:]
    assert not aba.trilha.clicar("nao_existe")
    # nada selecionado: a trilha some e o botao vira "Adicionar live"
    aba.limpar_selecao()
    st.raiz.update()
    assert aba.trilha.winfo_manager() == ""
    assert str(aba.btn_principal.cget("text")) == "Adicionar live"
    assert not erros, erros


def test_trilha_do_video_longo_e_adicionar_live_no_topo(studio):  # noqa: F811
    st, registro, erros = studio
    st.mostrar("longos")
    aba = st.aba_longos
    _selecionar(st, aba)
    assert aba.trilha.situacao("transcrito") == "feito" and aba.trilha.situacao("analisado") == "agora"
    # o "Adicionar live" e o "Juntar videos" ficam no topo (sempre), nao dependem do projeto
    assert str(aba.btn_adicionar.cget("text")).strip() == "+  Adicionar live"
    # sem os 5 botoes numerados do "PASSO A PASSO"
    textos = [str(w.cget("text")) for w in aba.direita.winfo_children() if w.winfo_class() == "TLabel"]
    assert "PASSO A PASSO" not in textos
    # analisado + 2 sugestoes revisadas de 2: a etapa de agora e "Episodio gerado"
    (PROJETO / "analise").mkdir(exist_ok=True)
    (PROJETO / "analise" / "som.json").write_text("{}")
    (PROJETO / "analise" / "imagem.json").write_text("{}")
    dados = json.loads((PROJETO / "edicao.json").read_text(encoding="utf-8"))
    dados["trechos"] = [{"inicio": 10, "fim": 20, "acao": "cortar", "motivo": "silencio", "origem": "auto",
                         "revisado": True}, {"inicio": 30, "fim": 40, "acao": "cortar", "motivo": "silencio",
                                             "origem": "auto", "revisado": True}]  # fmt: skip
    (PROJETO / "edicao.json").write_text(json.dumps(dados), encoding="utf-8")
    _selecionar(st, aba)
    assert aba.trilha.situacao("revisados") == "feito" and aba.trilha.situacao("episodio") == "agora"
    assert not erros, erros


# ------------------------------------------------------------------ Fase 3: cartao com numeros de verdade
def test_cartao_dos_shorts_mostra_os_numeros_e_a_coluna_situacao(studio):  # noqa: F811
    st, registro, erros = studio
    st.mostrar("shorts")
    aba = st.aba_shorts
    pub = json.loads((PROJETO / "prontos" / "publicacao.json").read_text(encoding="utf-8"))
    pub["shorts"][0].update(postado={"youtube": True}, agendado_para="2099-03-06T12:00:00-03:00")
    (PROJETO / "prontos" / "publicacao.json").write_text(json.dumps(pub), encoding="utf-8")
    _selecionar(st, aba)
    texto = str(aba.lbl_passo.cget("text"))
    assert "2 gerados  ·  1 revisado  ·  1 agendado" in texto, texto
    assert "Próximo no ar:" in texto and "06/03" in texto
    # uma coluna "Situacao" no lugar de "Etapa" + "Status"
    titulos = [aba.tree.heading(c)["text"] for c in aba.tree["columns"]]
    assert "Situação" in titulos and "Etapa" not in titulos and "Status" not in titulos
    assert aba.tree.set("teste das telas", "status") == "Revisar os Shorts"
    assert not erros, erros


def test_cartao_do_video_longo_mostra_os_numeros(studio):  # noqa: F811
    st, registro, erros = studio
    st.mostrar("longos")
    aba = st.aba_longos
    dados = json.loads((PROJETO / "edicao.json").read_text(encoding="utf-8"))
    dados["trechos"] = [{"inicio": 100, "fim": 160, "acao": "cortar", "motivo": "silencio", "origem": "auto",
                         "revisado": True}, {"inicio": 200, "fim": 260, "acao": "cortar", "motivo": "silencio",
                                             "origem": "auto"}]  # fmt: skip
    (PROJETO / "edicao.json").write_text(json.dumps(dados), encoding="utf-8")
    _selecionar(st, aba)
    texto = str(aba.lbl_passo.cget("text"))
    assert "Duração: 00:10:00  →  00:08:00 (prevista)" in texto, texto
    assert "Sugestões de corte revisadas: 1 de 2" in texto
    assert "Outro no final:" in texto
    assert "O Auto-Edit sugere" not in str(aba.lbl_extra.cget("text"))
    assert not erros, erros
