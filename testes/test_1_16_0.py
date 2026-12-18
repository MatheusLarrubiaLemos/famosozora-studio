# Testes da versao 1.16.0: tema escuro todo cinza (sem laranja), balao de informacao (mouse parado 3 s, texto
# sublinhado) e a legenda do Short mudando no video na hora em que voce digita.
import time

import pytest
from test_telas import studio  # noqa: F401  (a fixture do Studio de teste)


def _cinza(cor: str) -> bool:
    r, g, b = (int(cor[k : k + 2], 16) for k in (1, 3, 5))
    return max(r, g, b) - min(r, g, b) <= 8


def test_tema_todo_cinza_sem_laranja():
    tema = pytest.importorskip("interface.tema")
    # 1.18.0: o DESTAQUE virou laranja-fogo (testes/test_1_18_0.py); o resto continua cinza
    for nome in ("FUNDO", "PAINEL", "CAMPO", "BORDA", "BOTAO", "BOTAO_HOVER", "SELECAO", "DESTAQUE_TEXTO",
                 "TEXTO", "TEXTO_2", "BALAO"):  # fmt: skip
        assert _cinza(getattr(tema, nome)), nome
    assert tema.contraste(tema.TEXTO, tema.FUNDO) >= 12  # letra bem clara no fundo escuro
    assert tema.LARANJA == tema.DESTAQUE  # o nome antigo continua valendo (codigo da aba Reels e TikTok)


@pytest.mark.lento
def test_balao_de_informacao_espera_3_s_e_sublinha_o_texto():
    tk = pytest.importorskip("tkinter")
    from interface import dica as modulo

    try:
        raiz = tk.Tk()
    except tk.TclError:
        pytest.skip("sem tela")
    try:
        assert modulo.ESPERA_MS == 3000
        rotulo = tk.Label(raiz, text="Cores")
        rotulo.pack()
        modulo.info(rotulo, [("■ silêncio", "#D9534F"), ("clique para pular", None)])
        assert "silêncio" in rotulo.texto_da_dica
        from tkinter import font as tkfont

        assert tkfont.Font(font=rotulo.cget("font")).actual("underline")  # sublinhado = tem balao
        raiz.update()
        balao = rotulo._balao
        balao._mostrar()
        assert balao.janela is not None and balao.janela.winfo_exists()
        balao._esconder()
        assert balao.janela is None
        modulo.info(rotulo, "")  # sem texto: tira o sublinhado e nao abre nada
        assert not tkfont.Font(font=rotulo.cget("font")).actual("underline")
        balao._mostrar()
        assert balao.janela is None
    finally:
        raiz.destroy()


@pytest.mark.lento
def test_legenda_muda_no_video_enquanto_digita(studio):  # noqa: F811
    from interface.editor_legendas import EditorLegendas
    from shorts import revisao

    st, registro, erros = studio
    st.mostrar("shorts")
    st.aba_shorts.tree.selection_set("teste das telas")
    st.raiz.update()
    ed = EditorLegendas(st, st.aba_shorts.selecionado())
    st.raiz.update()
    mostradas = []
    ed._legenda_na_previa = lambda palavras=None: mostradas.append(palavras if palavras is not None else ed.palavras)
    ed.tree.selection_set("0")
    ed.mostrar_linha()
    original = revisao.texto_da_linha(ed.palavras, ed.linhas[0])
    # digitando na caixa: o video e a lista mostram o texto novo na hora, mas nada e guardado ainda
    ed.caixa.delete("1.0", "end")
    ed.caixa.insert("1.0", "sem hora eu abri")
    ed.previa_ao_vivo()
    assert " ".join(w["p"] for w in mostradas[-1][ed.linhas[0][0] : ed.linhas[0][0] + 4]) == "sem hora eu abri"
    assert ed.tree.set("0", "texto") == "sem hora eu abri"
    assert revisao.texto_da_linha(ed.palavras, ed.linhas[0]) == original and not ed.mudou
    # trocar de fala sem Enter: o que foi digitado fica guardado (e o Ctrl+Z desfaz)
    ed.tree.selection_set("1")
    ed.mostrar_linha()
    assert revisao.texto_da_linha(ed.palavras, ed.linhas[0]) == "sem hora eu abri" and ed.mudou
    ed.desfazer()
    assert revisao.texto_da_linha(ed.palavras, ed.linhas[0]) == original
    # caixinha da lista (duplo clique): tambem ao vivo; Esc volta a lista ao texto de antes
    ed.tree.selection_set("0")
    ed.mostrar_linha()
    ent = ed.editar_celula("texto")
    ent.delete(0, "end")
    ent.insert(0, "outra coisa")
    ed.previa_ao_vivo(ent.get)
    assert ed.tree.set("0", "texto") == "outra coisa"
    ed.fechar_edicao(False)
    assert ed.tree.set("0", "texto") == original
    assert not erros, erros
    ed.mudou = False
    ed.jan.destroy()


@pytest.mark.lento
def test_menu_da_esquerda_abre_e_fecha_deslizando(studio):  # noqa: F811
    from interface import animacao
    from interface import janela_principal as jp
    from nucleo.comum import ler_ajustes

    st, registro, erros = studio
    st.raiz.update()
    assert st.lateral_aberta and int(st.lateral.cget("width")) == jp.LARGURA_LATERAL
    st.alternar_lateral()  # fechar: a largura vai diminuindo aos poucos (animacao), nao de uma vez
    larguras = []
    for _ in range(300):
        time.sleep(0.005)
        st.raiz.update()
        larguras.append(int(st.lateral.cget("width")))
        if st.conteudo.winfo_manager() == "place":  # no meio do caminho a tela ao lado so desliza (nao e redesenhada)
            larguras.append("solta")
        if larguras[-1] == jp.LARGURA_LATERAL_FECHADA and not animacao.animando(st.lateral):
            break
    assert larguras[-1] == jp.LARGURA_LATERAL_FECHADA
    assert len({w for w in larguras if w != "solta"}) > 3  # passou por larguras no meio do caminho
    assert "solta" in larguras
    assert st.conteudo.winfo_manager() == "pack" and st.conteudo.pack_info()["expand"]  # voltou para o lugar
    assert not st.lateral_aberta and not st.logo.winfo_ismapped() and not st.rodape_lateral.winfo_manager()
    assert ler_ajustes().get("menu_lateral_fechado") is True  # lembra para a proxima vez
    st.mostrar("shorts")  # fechado, os itens continuam funcionando
    assert st.tela_atual == "shorts"
    st.alternar_lateral(animar=False)
    st.raiz.update()
    assert st.lateral_aberta and int(st.lateral.cget("width")) == jp.LARGURA_LATERAL
    assert st.rodape_lateral.winfo_manager() == "pack" and st.bloco_lateral.winfo_manager() == "pack"
    assert ler_ajustes().get("menu_lateral_fechado") is False
    assert not erros, erros


@pytest.mark.lento
def test_animacao_devolve_o_vizinho_no_mesmo_lugar_do_pack():
    """interface/animacao.py: durante a animacao o vizinho fica solto (place); no fim volta ao pack com as mesmas
    opcoes e na mesma ordem (antes do que vinha depois dele)."""
    tk = pytest.importorskip("tkinter")
    from interface import animacao

    try:
        raiz = tk.Tk()
    except tk.TclError:
        pytest.skip("sem tela")
    try:
        raiz.geometry("600x300")
        painel = tk.Frame(raiz, width=200)
        painel.pack_propagate(False)
        painel.pack(side="left", fill="y")
        vizinho = tk.Frame(raiz)
        vizinho.pack(side="left", fill="both", expand=True, padx=(12, 0))
        depois = tk.Frame(raiz, width=30)
        depois.pack(side="left", fill="y")
        raiz.update()
        fim = []
        animacao.deslizar(painel, 200, 60, vizinho=vizinho, ao_terminar=lambda: fim.append(1), duracao_ms=80)
        assert vizinho.winfo_manager() == "place" and animacao.animando(painel)
        for _ in range(200):
            time.sleep(0.005)
            raiz.update()
            if fim:
                break
        assert fim and not animacao.animando(painel) and int(painel.cget("width")) == 60
        assert raiz.pack_slaves() == [painel, vizinho, depois]
        assert vizinho.pack_info()["expand"] and str(vizinho.pack_info()["padx"]) in ("12 0", "(12, 0)")
        animacao.deslizar(painel, 60, 200, vizinho=vizinho, duracao_ms=0)  # sem animar: vai direto
        assert int(painel.cget("width")) == 200 and vizinho.winfo_manager() == "pack"
    finally:
        raiz.destroy()


@pytest.mark.lento
def test_lista_de_lives_do_editor_desliza(studio):  # noqa: F811
    from test_editor_telas import _abrir_longo

    from editor.janela_editor import LARGURA_LIVES
    from interface import animacao

    st, registro, erros = studio
    ed = _abrir_longo(st)  # espera o editor terminar de abrir (o carregamento roda em segundo plano)
    ed.recolher_lives(False, lembrar=False)
    st.raiz.update()
    ed.recolher_lives(True)
    for _ in range(200):
        time.sleep(0.005)
        st.raiz.update()
        if not animacao.animando(ed.esquerda):
            break
    assert ed.esquerda_fechada.winfo_manager() == "pack" and not ed.esquerda.winfo_manager()
    assert ed.meio.winfo_manager() == "pack"
    ed.recolher_lives(False)
    for _ in range(200):
        time.sleep(0.005)
        st.raiz.update()
        if not animacao.animando(ed.esquerda):
            break
    assert ed.esquerda.winfo_manager() == "pack" and int(ed.esquerda.cget("width")) == LARGURA_LIVES
    assert ed.meio.winfo_manager() == "pack" and not ed.esquerda_fechada.winfo_manager()
    assert not erros, erros
    ed.fechar()


@pytest.fixture
def menu_fechado_salvo():
    """Deixa gravado que o menu da esquerda ficou fechado da ultima vez (antes de o Studio abrir)."""
    from nucleo.comum import salvar_ajustes

    salvar_ajustes({"menu_lateral_fechado": True})


@pytest.mark.lento
def test_studio_abre_com_o_menu_da_esquerda_fechado(menu_fechado_salvo, studio):  # noqa: F811
    # bug da 1.16.1: abrir o Studio com o menu fechado da ultima vez dava "'Studio' object has no attribute
    # 'conteudo'" (o menu tentava deslizar a tela ao lado antes de ela existir)
    from interface import janela_principal as jp

    st, registro, erros = studio
    st.raiz.update()
    assert not st.lateral_aberta and int(st.lateral.cget("width")) == jp.LARGURA_LATERAL_FECHADA
    st.alternar_lateral(animar=False)  # e abre de novo normalmente
    st.raiz.update()
    assert st.lateral_aberta and st.conteudo.winfo_manager() == "pack"
    assert not erros, erros
