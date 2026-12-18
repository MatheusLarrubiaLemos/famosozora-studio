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
    for nome in ("FUNDO", "PAINEL", "CAMPO", "BORDA", "BOTAO", "BOTAO_HOVER", "SELECAO", "DESTAQUE", "DESTAQUE_TEXTO",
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
        if larguras[-1] == jp.LARGURA_LATERAL_FECHADA and st._animacao_lateral is None:
            break
    assert larguras[-1] == jp.LARGURA_LATERAL_FECHADA
    assert len(set(larguras)) > 3 or st._animacao_lateral is None  # passou por larguras no meio do caminho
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
