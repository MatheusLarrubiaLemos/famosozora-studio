# Confere as telas botao por botao (lento, ~20 s): abre o Studio numa pasta de trabalho de teste, aperta cada
# botao das telas (Shorts, Videos longos, Inicio, Publicacao, Configuracoes) e os botoes de cada janela (Publicar, Revisar legendas, revisao do
# video longo). As perguntas sao respondidas sozinhas e nada e renderizado de verdade: o teste so registra
# o que cada botao FARIA. Se algum botao der erro, o teste falha e mostra qual.
# Rodar: python -m pytest -m lento -s testes/test_telas.py   (o -s mostra a tabela de resultados)
import json
import shutil
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace

import pytest
from conftest import JANELAS, PASTA_TRABALHO

pytestmark = pytest.mark.lento


def _projeto_de_teste():
    """Projeto falso com transcricao, 2 Shorts gerados, legendas e edicao do video longo."""
    p = PASTA_TRABALHO / "shorts" / "teste das telas"
    shutil.rmtree(p, ignore_errors=True)  # cada teste comeca com o projeto limpo
    (p / "prontos").mkdir(parents=True, exist_ok=True)
    (p / "legendas").mkdir(exist_ok=True)
    video = p / "video_falso.mp4"
    video.write_bytes(b"")
    palavras = [{"i": 10 + k * 0.4, "f": 10.3 + k * 0.4, "p": t}
                for k, t in enumerate("Mano, eu abri a água. Puta que pariu, velho.".split())]  # fmt: skip
    palavras[3]["inc"] = True
    for k, w in enumerate(palavras):  # duas vozes detectadas, para o painel Falantes ter o que mostrar
        w["s"] = 0 if k < 5 else 1

    def json_(nome, dados):
        (p / nome).write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")

    json_("projeto.json", {"video": str(video), "duracao": 600})
    json_("transcricao.json", {"segmentos": [{"inicio": 10, "fim": 14, "texto": "x", "palavras": palavras}]})
    json_(
        "cortes.json",
        {"cortes": [{"inicio": 10, "fim": 14, "titulo": "Um"}, {"inicio": 20, "fim": 24, "titulo": "Dois"}]},
    )
    json_("edicao.json", {"cortes": [{"inicio": "00:00:00", "fim": "00:01:00", "motivo": "menu"}],
                          "capitulos": [{"inicio": "00:01:00", "titulo": "Começo"}], "titulo": "Teste"})  # fmt: skip
    shorts = []
    for n, nome in ((1, "01 - Um.mp4"), (2, "02 - Dois.mp4")):
        (p / "prontos" / nome).write_bytes(b"x")
        (p / "legendas" / f"{n:02d}_original.json").write_text(
            json.dumps({"n": n, "arquivo": nome, "inicio": 10, "fim": 14, "palavras": palavras}), encoding="utf-8"
        )
        textos = {"youtube": {"titulo": nome, "descricao": "d {link}", "tags": ["a"], "titulo_en": "t", "descricao_en": "d"},
                  "tiktok": "tt", "instagram": "ig"}  # fmt: skip
        shorts.append({"n": n, "arquivo": nome, "duracao": 4, "textos": textos, "postado": {}})
    (p / "prontos" / "publicacao.json").write_text(json.dumps({"shorts": shorts}), encoding="utf-8")
    return p


@pytest.fixture
def studio(monkeypatch, tmp_path):
    """Studio aberto, com as perguntas respondidas sozinhas e as acoes externas so registradas."""
    from tkinter import colorchooser, filedialog, messagebox, simpledialog

    import editor.janela_editor
    import editor.painel_episodios
    import interface.aba_base
    import interface.aba_shorts
    import interface.aba_videos_longos
    import interface.editor_legendas
    import interface.janela_edicao
    import interface.janela_juntar
    import interface.janela_nova_retrospectiva
    import interface.janela_principal
    import interface.janela_publicar
    import interface.janela_retrospectiva
    import interface.pagina_redes_sociais  # redes sociais (1.12.0)
    import interface.utilidades
    from shorts import pessoas

    _projeto_de_teste()
    registro = []
    monkeypatch.setattr(messagebox, "showinfo", lambda t, m="", **k: registro.append(f"aviso: {t}"))
    monkeypatch.setattr(messagebox, "showerror", lambda t, m="", **k: registro.append(f"ERRO: {t}: {m[:120]}"))
    monkeypatch.setattr(messagebox, "askyesno", lambda t, m="", **k: (registro.append(f"pergunta: {t}"), False)[1])
    monkeypatch.setattr(messagebox, "askyesnocancel", lambda t, m="", **k: (registro.append(f"pergunta: {t}"), None)[1])
    monkeypatch.setattr(simpledialog, "askstring", lambda *a, **k: (registro.append("pergunta: link"), "youtu.be/x")[1])
    monkeypatch.setattr(
        colorchooser, "askcolor", lambda *a, **k: (registro.append("escolhe cor"), (None, "#00008b"))[1]
    )
    monkeypatch.setattr(pessoas, "PASTA_CONFIG", tmp_path)  # o cadastro de pessoas do teste fica numa pasta temporaria
    from nucleo import comum

    # o config.json do teste tambem (no modo desenvolvedor ele ficaria em app/padrao: o clique numa caixa de marcar
    # das Configuracoes mudaria o arquivo do repositorio)
    monkeypatch.setattr(comum, "PASTA_CONFIG", tmp_path / "configuracoes")
    from shorts import biblioteca

    for nome in ("PASTA_MUSICAS_APP", "PASTA_MUSICAS", "PASTA_EFEITOS_APP", "PASTA_EFEITOS"):  # sons de teste
        monkeypatch.setattr(biblioteca, nome, tmp_path / nome.lower())
    for arq in ("pasta_musicas/geral/fundo.mp3", "pasta_musicas/epico/tema.mp3", "pasta_efeitos/impacto/soco.wav"):
        (tmp_path / arq).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / arq).write_bytes(b"x")
    monkeypatch.setattr(filedialog, "askdirectory", lambda *a, **k: (registro.append("escolher pasta"), "")[1])
    monkeypatch.setattr(filedialog, "askopenfilenames", lambda *a, **k: (registro.append("escolher vídeos"), ())[1])
    monkeypatch.setattr(filedialog, "askopenfilename", lambda *a, **k: (registro.append("escolher arquivo"), "")[1])

    def fazer(texto):
        """Funcao falsa que so anota no registro o que o botao faria."""
        return lambda *a, **k: registro.append(texto + (f" {a[0]}" if a and isinstance(a[0], str) else ""))

    monkeypatch.setenv("FAMOSOZORA_SEM_MPV", "1")  # o editor de video abre sem o player (so as miniaturas)
    for modulo in (interface.aba_shorts, interface.aba_videos_longos, interface.janela_edicao,
                   interface.editor_legendas, interface.janela_principal, interface.utilidades,
                   editor.janela_editor, editor.painel_episodios, interface.pagina_redes_sociais,
                   interface.janela_juntar, interface.janela_nova_retrospectiva,
                   interface.janela_retrospectiva):  # fmt: skip  (redes sociais 1.12.0: nunca abre navegador)
        if hasattr(modulo, "rodar_script"):
            monkeypatch.setattr(modulo, "rodar_script", fazer("roda"))
    for modulo in (interface.aba_base, interface.janela_edicao, interface.editor_legendas, interface.janela_principal,
                   interface.janela_publicar, interface.pagina_redes_sociais,
                   interface.janela_retrospectiva):  # fmt: skip
        for nome in ("abrir", "abrir_texto", "mostrar_na_pasta"):
            if hasattr(modulo, nome):
                monkeypatch.setattr(modulo, nome, fazer(f"abre ({nome})"))
    # a analise da live (Auto-Edit) nao roda de verdade: so registra (o editor comeca ela sozinho numa live sem analise)
    import shorts.lote

    monkeypatch.setattr(shorts.lote, "rodar_processo", lambda args, cancelar, ao_ler=None: (
        registro.append("analisa a live: " + " ".join(map(str, args[:1]))), (0, []))[1])  # fmt: skip
    # troca so o "subprocess" destas telas (trocar o do Python inteiro quebraria o resto do programa)
    # a janela principal tambem abre programas (o .bat de desenvolvedor, o Studio de novo): so registra
    monkeypatch.setattr(interface.janela_principal, "subprocess", SimpleNamespace(
        Popen=fazer("roda programa"), run=fazer("roda programa"), CREATE_NO_WINDOW=0))  # fmt: skip
    import interface.pagina_publicacao
    from publicacao import claude_pc, fila

    fila.arquivo().unlink(missing_ok=True)  # cada teste comeca com a fila vazia
    for modulo in (interface.janela_principal, interface.pagina_publicacao, claude_pc):
        monkeypatch.setattr(modulo, "webbrowser", SimpleNamespace(open=fazer("abre navegador")))
    # o Claude Code "existe" no teste, mas so registra o comando (nada abre de verdade)
    monkeypatch.setattr(claude_pc, "achar_claude_code", lambda: "/fake/claude")
    from amostra_escolha import ClaudeFalso, lance

    from nucleo import claude_local

    dos_cortes = ClaudeFalso([lance(100, 130, 120, "caiu a ponte inteira", titulo="Novo")])

    def claude_falso(pedido, cancelar, modelo="", **k):  # "responde" como o Claude, sem chamar nada
        registro.append("pergunta ao Claude (falso)")
        if "remover" in pedido:
            return json.dumps({"versao": 2, "remover": [{"inicio": "00:00:00", "fim": "00:00:40", "motivo": "menu"}],
                               "capitulos": [{"tempo": "00:00:41", "titulo": "Começo"}], "titulo": "Ep"})  # fmt: skip
        if "separar a live" in pedido:
            return json.dumps({"episodios": [{"inicio": "00:00:00", "titulo": "A live inteira"}]})
        return dos_cortes.rodar_claude(pedido, cancelar)

    monkeypatch.setattr(claude_local, "rodar_claude", claude_falso)
    monkeypatch.setattr(claude_pc, "subprocess", SimpleNamespace(
        Popen=lambda comando, **k: registro.append("abre o Claude Code: " + " ".join(map(str, comando))),
        run=fazer("roda programa"), CREATE_NO_WINDOW=0))  # fmt: skip
    monkeypatch.setattr(claude_pc, "abrir_pasta_dos_videos", fazer("abre a pasta dos vídeos"))
    monkeypatch.setattr(interface.pagina_publicacao, "abrir", fazer("abre (abrir)"))
    monkeypatch.setattr(interface.pagina_publicacao, "mostrar_na_pasta", fazer("abre (mostrar_na_pasta)"))
    monkeypatch.setattr(simpledialog, "askstring", lambda *a, **k: (registro.append("pergunta: link"), "youtu.be/x")[1])
    monkeypatch.setattr(interface.janela_principal.Studio, "boas_vindas", lambda self: None)
    monkeypatch.setattr(
        interface.janela_principal.Studio,
        "verificar_atualizacao",
        lambda self, manual=False, sozinho=False: registro.append(
            "procura atualização" + (" (de hora em hora)" if sozinho else "")
        ),
    )

    def cortar(comando, *a, **k):  # finge que o ffmpeg cortou o trecho
        Path(comando[-1]).write_bytes(b"x")
        registro.append("corta o trecho no ffmpeg")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(interface.editor_legendas, "subprocess", SimpleNamespace(run=cortar, CREATE_NO_WINDOW=0))
    import interface.painel_audio

    monkeypatch.setattr(interface.painel_audio, "escolher_da_lista", lambda pai, titulo, opcoes, atual="": (
        registro.append(f"escolhe da lista: {titulo}"), opcoes[0] if opcoes else None)[1])  # fmt: skip

    monkeypatch.setattr(interface.janela_principal.Studio, "_aceitar_arquivos", lambda self, w: None)
    import interface.pagina_configuracoes

    for nome in ("abrir", "abrir_texto"):
        monkeypatch.setattr(interface.pagina_configuracoes, nome, fazer(f"abre ({nome})"))
    import interface.marcar_camera

    monkeypatch.setattr(interface.marcar_camera, "abrir_no_studio", fazer("abre marcar câmera"))
    from nucleo import espaco

    # o disco do PC de teste nao entra na conta: sem isso o aviso "pouco espaco livre" podia aparecer nas outras telas
    monkeypatch.setattr(espaco, "livre_no_disco", lambda pasta=None: 10**15)
    st = interface.janela_principal.Studio()
    st.sem_miniaturas = True
    # area de transferencia so do teste (a de verdade nao e lida nem trocada)
    edicao_valida = json.dumps({"cortes": [{"inicio": "00:00:00", "fim": "00:01:00", "motivo": "menu"}]})
    area = {"texto": edicao_valida}
    monkeypatch.setattr(st, "copiar", lambda texto: (area.update(texto=edicao_valida), registro.append("copia texto")))
    monkeypatch.setattr(st.raiz, "clipboard_get", lambda *a, **k: area["texto"])
    erros = []
    st.raiz.report_callback_exception = lambda tipo, valor, tb: erros.append(f"{tipo.__name__}: {valor}")
    st.raiz.update()
    yield st, registro, erros
    st.raiz.destroy()
    JANELAS.append(1)  # o conftest termina de apagar a janela


def _esperar(st, condicao, segundos=5.0):
    """Espera (deixando a tela trabalhar) ate a condicao ficar verdadeira: para o que roda em segundo plano."""
    import time

    fim = time.monotonic() + segundos
    while not condicao() and time.monotonic() < fim:
        st.raiz.update()
        time.sleep(0.02)
    return condicao()


def _janelas(st):
    """As "janelas" abertas: desde a 1.9.2 sao telas DENTRO do Studio (interface/telas.py)."""
    from interface import telas

    return telas.janelas(st)


def _eh_janela(w):
    from interface.telas import TelaInterna

    return isinstance(w, (tk.Toplevel, TelaInterna))


def _botoes(widget):
    """Todos os botoes dentro de uma janela, na ordem em que aparecem."""
    achados = []
    for filho in widget.winfo_children():
        if isinstance(filho, (ttk.Button, tk.Button, tk.Checkbutton, ttk.Checkbutton)):
            achados.append(filho)
        achados += _botoes(filho)
    return achados


def _todos(widget):
    return [widget] + [w for filho in widget.winfo_children() for w in _todos(filho)]


def _apertar(st, botao, registro, erros, tabela, onde):
    if not botao.winfo_exists():  # o painel se redesenhou depois do botao anterior: esse botao ja foi trocado
        return []
    nome = str(botao.cget("text")).strip()
    antes_janelas = {str(w) for w in _janelas(st) if _eh_janela(w)}
    antes_reg, antes_err = len(registro), len(erros)
    botao.invoke()
    st.raiz.update()
    novas = [w for w in _janelas(st) if _eh_janela(w) and str(w) not in antes_janelas]
    feito = registro[antes_reg:] + [f"abre a janela: {w.title()}" for w in novas]
    tabela.append((onde, nome, not erros[antes_err:], "; ".join(feito + erros[antes_err:]) or "-"))
    return novas


def test_cada_botao_de_cada_tela(studio):
    st, registro, erros = studio
    tabela = []
    for codigo, aba, nome_aba in (
        ("shorts", st.aba_shorts, "Aba Shorts"),
        ("longos", st.aba_longos, "Aba Vídeos longos"),
    ):
        st.mostrar(codigo)
        aba.tree.selection_set("teste das telas")
        st.raiz.update()
        for botao in _botoes(aba.direita):
            nome = str(botao.cget("text"))
            for janela in _apertar(st, botao, registro, erros, tabela, nome_aba):
                for b in _botoes(janela):
                    if not b.winfo_exists() or str(b.cget("text")).strip() in ("Depois", "Mandar para a Lixeira"):
                        continue
                    _apertar(st, b, registro, erros, tabela, f"  janela {janela.title()[:28]}")
                janela.destroy()
    for codigo, nome_tela in (("inicio", "Início"), ("publicacao", "Publicação"), ("redes", "Reels e TikTok"),
                              ("configuracoes", "Configurações")):  # redes sociais (1.12.0): + Reels e TikTok
        st.mostrar(codigo)
        st.raiz.update()
        for botao in _botoes(st.telas[codigo]):
            for janela in _apertar(st, botao, registro, erros, tabela, nome_tela):
                janela.destroy()
    print("\n\n| Onde | Botão | Funcionou? | O que fez |\n|---|---|---|---|")
    for onde, nome, ok, feito in tabela:
        print(f"| {onde} | {nome} | {'sim' if ok else 'NÃO'} | {feito} |")
    assert not erros, erros
    assert not [r for r in registro if r.startswith("ERRO")], registro
    assert len(tabela) > 40


def test_painel_falantes_e_janela_de_pessoas(studio):
    """Aperta os botoes de cada voz (ouvir, cor), liga uma voz a uma pessoa nova, troca quem fala numa linha
    e usa cada botao da janela Pessoas e cores."""
    from interface.editor_legendas import EditorLegendas
    from interface.janela_pessoas import JanelaPessoas
    from shorts import pessoas

    st, registro, erros = studio
    st.mostrar("shorts")
    st.aba_shorts.tree.selection_set("teste das telas")
    st.raiz.update()
    ed = EditorLegendas(st, st.aba_shorts.selecionado())
    st.raiz.update()
    linhas = ed.painel_falantes.linhas.winfo_children()
    assert len(linhas) == 2  # as duas vozes do projeto de teste
    for k in range(2):
        for b in _botoes(ed.painel_falantes.linhas.winfo_children()[k]):
            b.invoke()
            st.raiz.update()
    assert _esperar(st, lambda: "corta o trecho no ffmpeg" in registro) and "escolhe cor" in registro
    ed.painel_falantes.escolheu("1", "+ nova pessoa...")  # askstring do teste responde "youtu.be/x"
    assert ed.ligacoes == {"1": "youtu.be/x"} and ed.mudou
    ed.tree.selection_set("0")
    ed.trocar_quem_da_linha("youtu.be/x")
    assert all(ed.palavras[p].get("pessoa") == "youtu.be/x" for p in ed.linhas[0])
    ed.desfazer()
    assert not any(w.get("pessoa") for w in ed.palavras)
    assert ed.salvar()
    assert pessoas.ler_ligacoes(ed.pasta, ed.n) == {"1": "youtu.be/x"}
    ed.jan.destroy()

    jan = JanelaPessoas(st.raiz)
    jan.lista.selection_set(0)
    for b in _botoes(jan.jan):
        jan.lista.selection_set(0)
        b.invoke()
        st.raiz.update()
    assert not erros, erros
    assert pessoas.pessoa_padrao()["nome"]  # sempre sobra uma pessoa padrao
    jan.jan.destroy()


def test_audio_e_edicao_de_um_short(studio):
    """Aba Audio e edicao: troca a musica, adiciona, muda e exclui um efeito, desliga a musica, desfaz,
    salva (vai para o NN_edicao.json) e restaura a sugestao do Claude."""
    from interface.editor_legendas import EditorLegendas
    from shorts import edicao

    st, registro, erros = studio
    st.mostrar("shorts")
    st.aba_shorts.tree.selection_set("teste das telas")
    st.raiz.update()
    ed = EditorLegendas(st, st.aba_shorts.selecionado())
    st.raiz.update()
    pa = ed.painel_audio
    assert ed.edicao["musica"]["arquivo"] == "geral/fundo.mp3"  # Short antigo: a sugestao foi montada na hora
    assert edicao.ler_sugestao(ed.pasta, ed.n) is not None
    pa.trocar_musica()  # a lista do teste escolhe a primeira
    assert ed.edicao["musica"]["arquivo"] != "" and ed.mudou
    ed.tree.selection_set("1")
    pa.adicionar_efeito()
    assert ed.edicao["efeitos"][0]["arquivo"] == "impacto/soco.wav"
    for item in [i for i in pa.itens_efeito() + pa.itens_musica() if i]:  # cada item do botao direito
        if pa.tree.exists("0"):
            pa.tree.selection_set("0")
        if item[1]:
            item[1]()
            st.raiz.update()
    assert _esperar(st, lambda: "corta o trecho no ffmpeg" in registro)  # "Trecho com o efeito" montou a previa
    ed.desfazer()
    assert ed.salvar() and edicao.ler_edicao(ed.pasta, ed.n) is not None
    pa.restaurar()
    assert ed.salvar() and edicao.ler_edicao(ed.pasta, ed.n) is None  # igual a sugestao: nao guarda edicao
    assert not erros, erros
    ed.jan.destroy()


def test_editor_duplo_clique_menus_e_atalhos(studio):
    """Fase 2 da 1.5.0: editar o texto e o tempo ali mesmo, cada item do botao direito (linha, caixa, Short),
    inserir e excluir linha, e os atalhos de teclado."""
    from interface.editor_legendas import EditorLegendas
    from interface.menus import todos_os_itens
    from shorts import revisao

    st, registro, erros = studio
    st.mostrar("shorts")
    st.aba_shorts.tree.selection_set("teste das telas")
    st.raiz.update()
    ed = EditorLegendas(st, st.aba_shorts.selecionado())
    st.raiz.update()
    assert [str(b.cget("text")) for b in _botoes(ed.jan) if "Salvar" in str(b.cget("text"))]
    # duplo clique no texto: a caixinha abre com o texto da linha; Enter grava
    ed.tree.selection_set("0")
    ent = ed.editar_celula("texto")
    assert ent is not None and ent.get() == revisao.texto_da_linha(ed.palavras, ed.linhas[0])
    ent.delete(0, "end")
    ent.insert(0, "Mano, eu abri a porta.")
    ed.fechar_edicao(True)
    assert revisao.texto_da_linha(ed.palavras, ed.linhas[0]) == "Mano, eu abri a porta." and ed.mudou
    # Esc cancela
    ent = ed.editar_celula("texto")
    ent.insert(0, "lixo ")
    ed.fechar_edicao(False)
    assert revisao.texto_da_linha(ed.palavras, ed.linhas[0]) == "Mano, eu abri a porta."
    # tempo: o fim da linha 0 vai para 11.5 s
    ent = ed.editar_celula("fim")
    ent.delete(0, "end")
    ent.insert(0, "00:11.5")
    ed.fechar_edicao(True)
    assert abs(ed.palavras[ed.linhas[0][-1]]["f"] - 11.5) < 0.01
    # tempo invalido (invade a linha de baixo): avisa e nao muda
    ent = ed.editar_celula("fim")
    ent.delete(0, "end")
    ent.insert(0, "59:00")
    ed.fechar_edicao(True)
    assert abs(ed.palavras[ed.linhas[0][-1]]["f"] - 11.5) < 0.01 and "aviso: Tempo" in registro
    # inserir linha abaixo da 0 e digitar o texto dela
    n_linhas = len(ed.linhas)
    ed.tree.selection_set("0")
    ed.inserir_linha()
    ent = ed.editando[0]
    ent.delete(0, "end")
    ent.insert(0, "linha nova")
    ed.fechar_edicao(True)
    assert len(ed.linhas) == n_linhas + 1
    assert revisao.texto_da_linha(ed.palavras, ed.linhas[1]) == "linha nova"
    # excluir a linha nova; Ctrl+Z traz de volta
    ed.tree.selection_set("1")
    ed.excluir_linha()
    assert len(ed.linhas) == n_linhas
    ed.desfazer()
    assert len(ed.linhas) == n_linhas + 1
    # cada item do botao direito da linha, da caixa e do Short da lista
    ed.tree.selection_set("0")
    ed.mostrar_linha()
    for rotulo, k, menu in todos_os_itens(montar(ed, ed.itens_da_linha(0))):
        if "Excluir" in rotulo or "nova pessoa" in rotulo:
            continue
        ed.tree.selection_set("0")
        ed.mostrar_linha()
        menu.invoke(k)
        st.raiz.update()
        ed.fechar_edicao(False)
    assert _esperar(
        st, lambda: "corta o trecho no ffmpeg" in registro
    )  # "Assistir este trecho" / "Ouvir" montou o trecho
    for rotulo, k, menu in todos_os_itens(montar(ed, ed.itens_do_short())):
        if "Excluir" in rotulo:
            continue
        menu.invoke(k)
        st.raiz.update()
    # atalhos
    ed.tree.focus_set()
    ed.tree.selection_set("0")
    ed.tree.event_generate("<F2>")
    st.raiz.update()
    assert ed.editando is not None
    ed.fechar_edicao(False)
    assert ed.salvar()
    assert not erros, erros
    ed.jan.destroy()


def montar(ed, itens):
    from interface.menus import montar_menu

    return montar_menu(ed.jan, itens)


def test_excluir_varios_projetos_pelo_botao_direito(studio, monkeypatch):
    """Fase 4: seleciona 2 projetos (Ctrl+clique), abre o Excluir e confere cada opcao. Nada vai de verdade
    para a Lixeira: a funcao da Lixeira so anota o que mandaria."""
    import shutil

    from interface.menus import todos_os_itens
    from nucleo import limpeza

    st, registro, erros = studio
    origem = PASTA_TRABALHO / "shorts" / "teste das telas"
    copia = PASTA_TRABALHO / "shorts" / "segundo projeto"
    shutil.rmtree(copia, ignore_errors=True)
    shutil.copytree(origem, copia)
    lixeira = []
    monkeypatch.setattr(limpeza, "mandar_para_lixeira", lambda c: (lixeira.extend(c), True)[1])
    st.atualizar()
    st.mostrar("shorts")
    aba = st.aba_shorts
    aba.tree.selection_set(["teste das telas", "segundo projeto"])
    st.raiz.update()
    assert len(aba.selecionados()) == 2
    # o menu do botao direito com 2 selecionados: "Publicar os Shorts dos 2" e "Excluir 2 projetos..."
    evento = type("E", (), {"y": aba.tree.bbox("segundo projeto")[1] + 5})()
    itens = todos_os_itens(aba.menu_do_projeto(evento))
    assert [r for r, *_ in itens] == ["📅  Publicar os Shorts dos 2 selecionados", "🗑  Excluir 2 projetos..."]
    jan = aba.excluir()
    assert jan.modos == ["shorts", "projeto", "tudo"]
    jan.modo.set("shorts")
    jan.mudou()
    jan.confirmar()
    assert sorted(f.name for f in lixeira) == ["01 - Um.mp4", "01 - Um.mp4", "02 - Dois.mp4", "02 - Dois.mp4"]
    lixeira.clear()
    jan = aba.excluir()
    jan.modo.set("projeto")
    jan.mudou()
    jan.confirmar()
    assert sorted(f.name for f in lixeira) == ["segundo projeto", "teste das telas"]
    # um so projeto, no menu: todos os itens funcionam (menos o Excluir, ja testado)
    aba.tree.selection_set("teste das telas")
    st.raiz.update()
    evento = type("E", (), {"y": aba.tree.bbox("teste das telas")[1] + 5})()
    for rotulo, k, menu in todos_os_itens(aba.menu_do_projeto(evento)):
        if "Excluir" not in rotulo:
            menu.invoke(k)
            st.raiz.update()
    for w in _janelas(st):
        if _eh_janela(w):
            w.destroy()
    # na tela de videos longos, a 1a opcao e "so o episodio"
    st.mostrar("longos")
    st.aba_longos.tree.selection_set("teste das telas")
    jan = st.aba_longos.excluir()
    assert jan.modos[0] == "episodio"
    jan.jan.destroy()
    shutil.rmtree(copia, ignore_errors=True)
    assert not erros, erros


def test_liberar_espaco_aviso_tela_e_lixeira(studio, monkeypatch):
    """Espaco em disco: passou do limite = item no "Continuar" do Inicio; a tela "Liberar espaco" abre com a
    sugestao marcada, marcar/desmarcar muda o total e confirmar manda para a Lixeira (trocada por uma funcao que so
    anota). "Depois" esconde o aviso. Tambem abre pelas Configuracoes e pelo botao direito da lista."""
    from interface.menus import todos_os_itens
    from nucleo import comum, espaco, limpeza

    st, registro, erros = studio
    p = PASTA_TRABALHO / "shorts" / "teste das telas"
    (p / "analise").mkdir(exist_ok=True)
    (p / "analise" / "proxy.mp4").write_bytes(b"x" * 5000)  # a copia leve do editor
    (p / "analise" / "som.json").write_text("{}", encoding="utf-8")
    lixeira = []
    monkeypatch.setattr(limpeza, "mandar_para_lixeira", lambda c: (registro.append("manda para a Lixeira"),
                                                                    lixeira.extend(c), True)[2])  # fmt: skip
    monkeypatch.setattr(espaco, "limites", lambda cfg=None: (1000, 0))  # limite bem pequeno: passou
    comum.salvar_ajustes({"espaco_depois": None})
    espaco.limpar_cache()
    st.atualizar()
    st.espaco = None
    st.conferir_espaco()
    assert _esperar(st, lambda: st.espaco is not None)
    assert st.espaco["passou"]
    assert st.espaco_avisado  # o aviso foi para o sino (uma vez por abertura)
    st.mostrar("inicio")
    inicio = st.pagina_inicio
    inicio.atualizar_continuar()
    item = next(i for i in inicio.itens_continuar if i["chave"] == "espaco")
    assert "limite" in item["texto"] and "livres" in item["texto"]
    assert [b for b, _ in item["botoes"]] == ["Depois", "Liberar espaço"]

    jan = item["botoes"][-1][1]()
    assert _esperar(st, lambda: jan.retrato is not None)
    assert st.liberar_espaco() is jan  # abre uma vez so
    ch = str(p)
    assert jan.marcados[(ch, "copia_leve")].get()  # sugerida: o editor refaz sozinho
    assert not jan.marcados[(ch, "shorts")].get()  # os Shorts nao foram publicados: nao vem marcado
    antes = jan.liberado()
    assert antes == 5000 and "Vai liberar" in jan.lbl_total.cget("text")
    jan.marcados[(ch, "shorts")].set(True)
    jan.atualizar_total()
    assert jan.liberado() == antes + 2  # os 2 Shorts de 1 byte
    jan.marcados[(ch, "shorts")].set(False)
    jan.atualizar_total()
    assert jan.liberado() == antes
    jan.confirmar()
    assert _esperar(st, lambda: lixeira and not jan.trabalhando)
    assert [f.name for f in lixeira] == ["proxy.mp4"]
    jan.fechar()

    # "Depois": o item some ate o uso crescer mais 10%
    item = next(i for i in st.itens_para_continuar() if i["chave"] == "espaco")
    item["botoes"][0][1]()
    assert not [i for i in st.itens_para_continuar() if i["chave"] == "espaco"]
    comum.salvar_ajustes({"espaco_depois": None})

    # pelas Configuracoes e pelo botao direito da lista de projetos
    st.mostrar("configuracoes")
    st.raiz.update()
    assert _esperar(st, lambda: "Usando" in st.telas["configuracoes"].lbl_espaco.cget("text"))
    st.mostrar("shorts")
    aba = st.aba_shorts
    aba.tree.selection_set("teste das telas")
    st.raiz.update()
    evento = type("E", (), {"y": aba.tree.bbox("teste das telas")[1] + 5})()
    rotulo, k, menu = next(x for x in todos_os_itens(aba.menu_do_projeto(evento)) if "Liberar espaço" in x[0])
    menu.invoke(k)
    jan = st.liberar_espaco()
    assert jan.projeto_inicial == "teste das telas"
    assert _esperar(st, lambda: jan.retrato is not None)
    jan.fechar()
    assert not erros, erros


def test_publicar_shorts_revisar_confirmar_e_fila(studio):
    """Fase 1: abre a revisao com os 2 Shorts (um por dia), muda o titulo, confirma; o pacote e montado,
    o pedido vai para o "Claude Code" (falso) e a fila mostra. Depois o "Claude" grava o resultado.json."""
    import json

    from interface.menus import todos_os_itens
    from publicacao import fila

    st, registro, erros = studio
    info = st.projetos["teste das telas"]
    jan = st.publicar_shorts(info)
    assert len(jan.itens) == 2
    d1, d2 = (i["horario"][:10] for i in jan.itens)
    assert d1 < d2  # um por dia
    jan.titulo.delete(0, "end")
    jan.titulo.insert(0, "x" * 120)  # titulo grande demais: nao deixa publicar
    jan.confirmar()
    assert "aviso: Antes de publicar, arrume:" in registro and not fila.itens()
    jan.titulo.delete(0, "end")
    jan.titulo.insert(0, "Abri a água e deu ruim")
    jan.confirmar()
    for _ in range(100):  # espera montar os pacotes (em segundo plano)
        st.raiz.update()
        if not jan.enviando:
            break
        st.raiz.after(50)
    itens = fila.itens()
    assert [i["status"] for i in itens] == ["enviando", "enviando"] and itens[0]["titulo"] == "Abri a água e deu ruim"
    assert any("abre o Claude Code" in r and "--chrome" in r for r in registro)
    assert st.tela_atual == "publicacao"
    # de novo: nada para publicar (os 2 ja estao na fila)
    assert st.publicar_shorts(info) is None
    # o "Claude" terminou o primeiro
    pacote = itens[0]["pacote"]
    (Path(pacote) / "resultado.json").write_text(json.dumps({"status": "agendado", "link": "https://youtu.be/a"}))
    st.pagina_publicacao.conferir()
    assert fila.pegar(itens[0]["id"])["status"] == "agendado"
    pub = json.loads((info["pasta"] / "prontos" / "publicacao.json").read_text())
    assert pub["shorts"][0]["postado"]["youtube"] is True
    # cada item do botao direito da fila
    pag = st.pagina_publicacao
    pag.atualizar_lista()
    st.raiz.update()  # a pagina acabou de voltar para a frente (a revisao era uma tela interna): desenha a lista
    for id_ in pag.tree.get_children():
        st.mostrar("publicacao")  # um item do menu pode ter aberto uma tela interna por cima da lista
        st.raiz.update()
        pag.tree.selection_set(id_)
        evento = type("E", (), {"y": pag.tree.bbox(id_)[1] + 5})()
        for rotulo, k, menu in todos_os_itens(pag.menu_do_item(evento)):
            if "Tirar da fila" in rotulo:
                continue
            pag.tree.selection_set(id_)
            menu.invoke(k)
            st.raiz.update()
    assert any("abre navegador" in r for r in registro)
    assert not erros, erros


def test_gerar_cortes_e_editar_com_o_claude_num_clique(studio, monkeypatch):
    """Fase 5: os botoes mandam para o Claude (falso), mostram o progresso e salvam o resultado,
    guardando o arquivo anterior. Sem o Claude Code, cai no jeito antigo (copiar o pedido)."""
    from tkinter import messagebox

    from publicacao import claude_pc

    st, registro, erros = studio
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    pasta = PASTA_TRABALHO / "shorts" / "teste das telas"
    from amostra_escolha import falado

    projeto = json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))
    frases = [(100, "vai devagar que essa ponte balanca"), (120, "caiu a ponte inteira"), (125, "eu nao acredito nisso")]
    falado(pasta, frases, projeto["duracao"], video=projeto["video"])  # (ja "ouvida": o detector nao roda aqui)

    def esperar():
        for _ in range(200):
            st.raiz.update()
            janelas = [w for w in _janelas(st) if _eh_janela(w)
                       and w.title() in ("Gerar cortes com o Claude", "Editar com o Claude")]  # fmt: skip
            if not janelas:
                return
            st.raiz.after(30)
        raise AssertionError("o Claude falso nao terminou")

    st.mostrar("shorts")
    st.aba_shorts.tree.selection_set("teste das telas")
    st.aba_shorts.pedir_cortes()
    esperar()
    # os 2 cortes que ja tem Short pronto ficam no numero deles; o novo entra no fim (cortes.json versao 4)
    cortes = json.loads((pasta / "cortes.json").read_text(encoding="utf-8"))["cortes"]
    assert [c["titulo"] for c in cortes] == ["Um", "Dois", "Novo"] and cortes[2]["nota100"] == 80
    assert (pasta / "cortes_anterior.json").exists() and "pergunta ao Claude (falso)" in registro
    st.mostrar("longos")
    st.aba_longos.tree.selection_set("teste das telas")
    st.aba_longos.editar_com_claude()
    esperar()
    edicao = json.loads((pasta / "edicao.json").read_text(encoding="utf-8"))
    assert edicao["versao"] == 3 and edicao["remover"][0]["motivo"] == "menu"
    assert (pasta / "edicao_anterior.json").exists()
    assert any(_eh_janela(w) and "Editar vídeo longo" in w.title() for w in _janelas(st))
    # sem o Claude Code: copia o pedido (jeito antigo)
    monkeypatch.setattr(claude_pc, "achar_claude_code", lambda: None)
    st.mostrar("shorts")
    st.aba_shorts.tree.selection_set("teste das telas")
    st.aba_shorts.pedir_cortes()
    assert "copia texto" in registro
    assert not erros, erros


def test_revisao_do_video_longo_linha_do_tempo_outro_e_publicar(studio):
    """Fase 6: linha do tempo, botao direito (manter/remover), outro ligado/desligado e publicar o episodio."""
    from interface.janela_edicao import JanelaEdicao
    from interface.menus import todos_os_itens
    from videos_longos.pedido_edicao import para_interno

    st, registro, erros = studio
    pasta = PASTA_TRABALHO / "shorts" / "teste das telas"
    info = st.projetos["teste das telas"]
    jan = JanelaEdicao(st, info)
    st.raiz.update()
    assert jan.dados is not None
    assert str(jan.btn_publicar.cget("state")) == "disabled"  # ainda nao tem episodio
    jan.tree.selection_set("1")
    for _rotulo, k, menu in todos_os_itens(montar(jan, jan.itens_do_trecho(1))):  # inclui "Manter este trecho"
        jan.tree.selection_set("1")
        menu.invoke(k)
        st.raiz.update()
    assert "roda" in " ".join(registro)  # "Ouvir a emenda"

    def corte():
        return para_interno(json.loads((pasta / "edicao.json").read_text(encoding="utf-8")))["cortes"][0]

    assert corte()["ativo"] is False  # o trecho vai ficar no episodio
    jan.tree.selection_set("1")
    jan.alternar()  # "Remover" de novo
    assert "ativo" not in corte()
    jan.incluir_outro.set(False)
    jan.mudou_outro()
    assert json.loads((pasta / "edicao.json").read_text(encoding="utf-8"))["incluir_outro"] is False
    assert "Sem outro" in jan.lbl_outro.cget("text")
    jan.linha.event_generate("<Configure>")
    jan.desenhar_linha()
    jan.jan.destroy()
    # com o episodio gerado: Publicar abre a revisao com o titulo e a sugestao de horario
    (pasta / "episodio").mkdir(exist_ok=True)
    (pasta / "episodio" / "Teste.mp4").write_bytes(b"x")
    (pasta / "episodio" / "episodio.json").write_text(json.dumps({"arquivo": "Teste.mp4", "capitulos": []}))
    st.atualizar()
    info = st.projetos["teste das telas"]
    assert info["proximo_longo"] == "publicar"
    pub = st.publicar_longo(info)
    assert pub.itens[0]["tipo"] == "longo" and pub.itens[0]["titulo"] == "Teste"
    pub.jan.destroy()
    assert not erros, erros


def test_publicar_episodio_com_os_shorts_serie_e_link(studio, monkeypatch):
    """Publicar o episodio junto com os Shorts: os Shorts levam a marca do link do longo (o Claude troca); a linha
    SERIE poe o "#3" no titulo e agenda no dia fixo; o Studio lembra a serie e troca a marca quando o link chega."""
    from tkinter import messagebox

    from nucleo.comum import LINK_DO_LONGO, ler_ajustes, salvar_ajustes
    from publicacao import fila, series
    from publicacao.horario import em_brasilia

    st, registro, erros = studio
    monkeypatch.setattr(messagebox, "askyesno", lambda t, m="", **k: (registro.append(f"pergunta: {t}"), True)[1])
    pasta = PASTA_TRABALHO / "shorts" / "teste das telas"
    (pasta / "episodio").mkdir(exist_ok=True)
    (pasta / "episodio" / "Teste.mp4").write_bytes(b"x")
    (pasta / "episodio" / "episodio.json").write_text(json.dumps({"arquivo": "Teste.mp4", "capitulos": []}))
    st.atualizar()
    jan = st.publicar_longo(st.projetos["teste das telas"])
    try:
        assert "pergunta: Publicar os Shorts junto?" in registro
        assert [i["tipo"] for i in jan.itens] == ["longo", "short", "short"]
        assert all(LINK_DO_LONGO in i["descricao"] for i in jan.itens[1:])
        assert jan.atual["tipo"] == "longo" and jan.linha_serie.winfo_manager()
        jan.jan.update_idletasks()
        assert jan.jan.winfo_reqheight() <= 768 - 50  # com a linha SERIE ainda cabe num notebook
        jan.serie_nome.set("Hytale")
        jan.serie_numero.set(3)
        jan.serie_dia.set("sexta")
        jan.aplicar_serie()
        longo = jan.itens[0]
        assert longo["titulo"] == "Teste | Hytale #3" and jan.titulo.get() == "Teste | Hytale #3"
        assert em_brasilia(longo["horario"]).weekday() == 4
        jan.lista.selection_clear(0, "end")
        jan.lista.selection_set(1)
        jan.escolher()  # o Short: sem a linha SERIE e com o aviso do link
        assert not jan.linha_serie.winfo_manager() and "entra sozinho" in jan.lbl_aviso.cget("text")
        jan.confirmar()
        for _ in range(100):  # espera montar os pacotes (em segundo plano)
            st.raiz.update()
            if not jan.enviando:
                break
            st.raiz.after(50)
        itens = {i["tipo"] + str(i.get("n", "")): i for i in fila.itens()}
        assert itens["short1"]["link_do_longo"] == itens["longo"]["id"]
        assert series.da_serie("Hytale")["episodio"] == 3 and ler_ajustes()["ultima_serie"] == "Hytale"
        # o "Claude" agendou o longo: a marca vira o link dele nos Shorts
        (Path(itens["longo"]["pacote"]) / "resultado.json").write_text(
            json.dumps({"status": "agendado", "link": "https://youtu.be/longo"})
        )
        st.pagina_publicacao.conferir()
        assert "https://youtu.be/longo" in fila.pegar(itens["short1"]["id"])["descricao"]
        assert not erros, erros
    finally:
        salvar_ajustes({"series": {}, "ultima_serie": ""})  # a serie do teste nao passa para os outros testes


def test_publicar_live_separada_em_episodios(studio, monkeypatch):
    """Live separada em 2 episodios, os dois gerados: "Publicar" abre a revisao com um rascunho por episodio ("Ep 1 de
    2", "Ep 2 de 2", um por dia) e os Shorts depois do episodio de cada um; a tela Publicacao mostra o "Ep 2 de 2"."""
    from tkinter import messagebox

    from publicacao import fila

    st, registro, erros = studio
    monkeypatch.setattr(messagebox, "askyesno", lambda t, m="", **k: (registro.append(f"pergunta: {t}"), True)[1])
    pasta = PASTA_TRABALHO / "shorts" / "teste das telas"
    edicao = json.loads((pasta / "edicao.json").read_text(encoding="utf-8"))
    edicao["episodios"] = [{"inicio": 0, "id": "aaaa", "titulo": "Parte boa"}, {"inicio": 15, "id": "bbbb"}]
    (pasta / "edicao.json").write_text(json.dumps(edicao), encoding="utf-8")
    for k, (eid, a, b) in enumerate((("aaaa", 0, 15), ("bbbb", 15, 600)), 1):
        ep = pasta / "episodio" / f"ep{k}"
        ep.mkdir(parents=True)
        (ep / f"E{k}.mp4").write_bytes(b"x")
        (ep / "episodio.json").write_text(json.dumps({"arquivo": f"E{k}.mp4", "id": eid, "inicio": a, "fim": b,
                                                      "capitulos": []}))  # fmt: skip
    st.atualizar()
    assert st.projetos["teste das telas"]["proximo_longo"] == "publicar"
    jan = st.publicar_longo(st.projetos["teste das telas"])
    assert [(i["tipo"], fila.rotulo_episodio(i)) for i in jan.itens] == [
        ("longo", "Ep 1 de 2"), ("longo", "Ep 2 de 2"), ("short", ""), ("short", "")]  # fmt: skip
    assert jan.itens[0]["titulo"] == "Parte boa" and jan.itens[1]["titulo"] == "Teste (parte 2)"
    assert jan.lista.get(1).endswith("Ep 2 de 2 · Teste (parte 2)")
    # o Short 2 (aos 20 s) e do episodio 2: sai depois dele e leva o link dele
    assert jan.itens[3]["episodio_do_longo"] == "bbbb" and jan.itens[3]["horario"] > jan.itens[1]["horario"]
    jan.confirmar()
    for _ in range(100):  # espera montar os pacotes (em segundo plano)
        st.raiz.update()
        if not jan.enviando:
            break
        st.raiz.after(50)
    st.mostrar("publicacao")
    st.raiz.update()
    titulos = [st.pagina_publicacao.tree.item(i, "values")[2] for i in st.pagina_publicacao.tree.get_children()]
    assert "Ep 2 de 2 · Teste (parte 2)" in titulos
    assert not erros, erros


@pytest.fixture
def sem_sobras(studio):
    """Apaga, no fim do teste, os projetos que ele criou: os testes seguintes contam os projetos da lista."""
    pasta = PASTA_TRABALHO / "shorts"
    antes = {p.name for p in pasta.iterdir()} if pasta.is_dir() else set()
    yield
    for p in pasta.iterdir():
        if p.name not in antes:
            shutil.rmtree(p, ignore_errors=True)
    studio[0].atualizar()


def _live_da_serie(nome: str, serie: str, ep: int) -> Path:
    """Live falsa de uma serie, com os melhores momentos ja escolhidos (fonte de retrospectiva)."""
    p = PASTA_TRABALHO / "shorts" / nome
    shutil.rmtree(p, ignore_errors=True)
    (p / "analise").mkdir(parents=True)
    video = p / "live.mp4"
    video.write_bytes(b"x")
    (p / "projeto.json").write_text(json.dumps({"video": str(video), "duracao": 3600, "serie": {"nome": serie,
                                                "episodio": ep}}), encoding="utf-8")  # fmt: skip
    (p / "analise" / "melhores.json").write_text(json.dumps({"momentos": [
        {"inicio": 60, "fim": 120, "nota": 9, "titulo": f"momento {ep}"},
        {"inicio": 300, "fim": 330, "nota": 6, "titulo": f"outro {ep}"}]}), encoding="utf-8")  # fmt: skip
    return p


def test_nova_retrospectiva_de_uma_serie_e_de_videos_baixados(studio, sem_sobras, monkeypatch, tmp_path):
    """Fase 6: "Nova retrospectiva" acha as lives da serie (em ordem de episodio), cria o projeto da retrospectiva e
    roda a montagem escondida; com videos baixados, o numero vem do nome do arquivo e da para trocar."""
    from tkinter import filedialog

    from videos_longos import compilacao

    st, registro, erros = studio
    _live_da_serie("Serie retro ep2", "Serie Retro", 2)
    _live_da_serie("Serie retro ep1", "Serie Retro", 1)
    st.atualizar()
    st.mostrar("longos")
    jan = st.aba_longos.nova_retrospectiva()
    assert _esperar(st, lambda: "Serie Retro" in jan.series())
    jan.serie.set("Serie Retro")
    jan.atualizar_lista()
    assert [f["nome"] for f in jan.fontes] == ["Serie retro ep1", "Serie retro ep2"]
    assert "2 pronta(s)" in jan.lbl_resumo.cget("text")
    jan.duracao.set("20")
    jan.nome.insert(0, "Retro da serie")
    jan.montar()
    pasta = PASTA_TRABALHO / "shorts" / "Retro da serie"
    assert compilacao.e_compilacao(pasta) and compilacao.alvo_do_projeto(pasta) == 1200
    assert [f["nome"] for f in compilacao.fontes_do_projeto(pasta)] == ["Serie retro ep1", "Serie retro ep2"]
    assert any(r.startswith("roda") for r in registro)

    baixados = [tmp_path / "Velha #12.mp4", tmp_path / "Velha #3.mp4", tmp_path / "Velha sem numero.mp4"]
    for v in baixados:
        v.write_bytes(b"x")
    monkeypatch.setattr(filedialog, "askopenfilenames", lambda *a, **k: tuple(map(str, baixados)))
    jan = st.aba_longos.nova_retrospectiva()
    jan.modo.set("baixados")
    jan.trocou_modo()
    jan.serie_baixados.insert(0, "Velha")
    jan.escolher_videos()
    assert [e["ep"] for e in jan.baixados] == [3, 12, None]
    jan.lista.selection_set("2")
    jan.numero.insert(0, "20")
    jan.trocar_numero()
    assert [e["ep"] for e in jan.baixados] == [3, 12, 20]
    jan.montar()
    pasta = PASTA_TRABALHO / "shorts" / "Retrospectiva Velha"
    assert compilacao.e_compilacao(pasta)
    entradas = json.loads((pasta / "fontes_baixadas.json").read_text(encoding="utf-8"))
    assert [(e["ep"], e["serie"]) for e in entradas] == [(3, "Velha"), (12, "Velha"), (20, "Velha")]
    assert not erros, erros


def test_revisar_gerar_e_publicar_retrospectiva(studio, sem_sobras):
    """Fase 6: a revisao da lista (mover, mexer no comeco, tirar, trocar por sobra, capitulo), o Gerar e o Publicar
    (os textos vem do compilacao.json, sem pedir ao Claude). A retrospectiva nao aparece na aba Shorts."""
    from interface.janela_retrospectiva import JanelaRetrospectiva
    from videos_longos import compilacao

    st, registro, erros = studio
    a = _live_da_serie("Revisao ep1", "Revisao", 1)
    b = _live_da_serie("Revisao ep2", "Revisao", 2)
    shutil.rmtree(PASTA_TRABALHO / "shorts" / "Retro revisao", ignore_errors=True)
    pasta = compilacao.criar("Retro revisao", [a, b], 10)
    compilacao.escolher(pasta, usar_claude=False)
    dados = compilacao.ler(pasta)
    assert len(dados["clipes"]) == 4 and not dados["sobras"]
    dados["sobras"] = [dict(dados["clipes"][-1], inicio=900.0, fim=960.0, titulo="reserva", capitulo="")]
    dados["titulo"] = "As melhores da Revisao"
    dados["tags"] = ["revisao", "melhores"]
    compilacao.gravar(pasta, dados)
    st.atualizar()
    info = st.projetos["Retro revisao"]
    assert info["proximo_longo"] == "retro_revisar" and info["etapas_longo"][0][2]
    st.mostrar("longos")
    aba = st.aba_longos
    aba.tree.selection_set("Retro revisao")
    st.raiz.update()
    assert aba.btn_principal.cget("text") == "Revisar e gerar a retrospectiva"
    assert "4 clipes" in aba.lbl_passo.cget("text")
    assert "Retro revisao" not in st.aba_shorts.tree.get_children()
    aba.acao_principal()
    jan = JanelaRetrospectiva.abrir(st, pasta)
    assert len(jan.linhas) == 4 and "4 clipes de 2 live(s)" in jan.lbl_total.cget("text")
    primeiro = jan.dados["clipes"][0]
    jan.ajustar(0, -2.0, 0)
    assert jan.dados["clipes"][0]["inicio"] == primeiro["inicio"] - 2.0
    jan.mover(0, 3)
    assert jan.dados["clipes"][3]["titulo"] == primeiro["titulo"]
    jan.capitulo(1, "Meio da série")
    itens = [i for i in jan.itens_do_menu(0) if i and i[0].endswith("reserva")]
    itens[0][1]()  # troca o clipe 1 pela sobra
    assert jan.dados["clipes"][0]["titulo"] == "reserva"
    jan.tirar(2)
    salvo = compilacao.ler(pasta)
    assert len(salvo["clipes"]) == 3 and salvo["clipes"][1]["capitulo"] == "Meio da série"
    assert len(jan.linhas) == 3
    jan.gerar()
    assert any("roda" in r for r in registro)
    # finge que gerou: o video da lista de agora
    ep = pasta / "episodio"
    ep.mkdir(exist_ok=True)
    (ep / "Retro.mp4").write_bytes(b"x")
    (ep / "episodio.json").write_text(json.dumps({"arquivo": "Retro.mp4", "compilacao": True, "capitulos": [],
                                                  "assinatura": compilacao.assinatura(salvo)}), encoding="utf-8")  # fmt: skip
    st.atualizar()
    assert st.projetos["Retro revisao"]["proximo_longo"] == "publicar"
    antes = len(registro)
    janela = st.publicar_longo(st.projetos["Retro revisao"])
    assert janela.itens[0]["titulo"] == "As melhores da Revisao"
    assert janela.itens[0]["tags"] == ["revisao", "melhores"]
    assert not any("Claude" in r for r in registro[antes:])  # nao pediu os textos ao Claude
    assert not erros, erros


def test_cabe_numa_tela_de_1366x768(studio, sem_sobras):
    """Cada tela e cada janela cabem num notebook de 1366x768 (descontando ~50 px da barra de tarefas)."""
    from interface.editor_legendas import EditorLegendas
    from interface.janela_edicao import JanelaEdicao

    st, registro, erros = studio
    limite_altura, limite_largura = 768 - 50, 1366
    for codigo, tela in st.telas.items():
        st.mostrar(codigo)
        st.raiz.update_idletasks()
        lateral = 220
        assert tela.winfo_reqheight() <= limite_altura, (codigo, tela.winfo_reqheight())
        assert tela.winfo_reqwidth() + lateral <= limite_largura, (codigo, tela.winfo_reqwidth())
    st.mostrar("shorts")
    st.aba_shorts.tree.selection_set("teste das telas")
    info = st.aba_shorts.selecionado()
    janelas = [EditorLegendas(st, info).jan, JanelaEdicao(st, info).jan, st.publicar_shorts(info).jan]
    from interface.janela_nova_retrospectiva import JanelaNovaRetrospectiva  # retrospectivas (Fase 6)
    from interface.janela_retrospectiva import JanelaRetrospectiva
    from videos_longos import compilacao

    fontes = [_live_da_serie(f"Tamanho ep{k}", "Tamanho", k) for k in (1, 2)]
    shutil.rmtree(PASTA_TRABALHO / "shorts" / "Retro tamanho", ignore_errors=True)
    retro = compilacao.criar("Retro tamanho", fontes, 10)
    compilacao.escolher(retro, usar_claude=False)
    janelas += [JanelaNovaRetrospectiva(st).jan, JanelaRetrospectiva(st, retro).jan]
    for jan in janelas:
        jan.update_idletasks()
        assert jan.winfo_reqheight() <= limite_altura, (jan.title(), jan.winfo_reqheight())
        assert jan.winfo_reqwidth() <= limite_largura, (jan.title(), jan.winfo_reqwidth())
        jan.destroy()
    assert not erros, erros


def test_selecionar_varios_com_caixinha_ctrl_shift_e_todos(studio):
    """1.6.0: caixinha, Ctrl + clique, Shift + clique, Selecionar todos, Limpar e o botao laranja do lote."""
    import shutil

    st, registro, erros = studio
    origem = PASTA_TRABALHO / "shorts" / "teste das telas"
    copias = [PASTA_TRABALHO / "shorts" / n for n in ("segundo projeto", "terceiro projeto")]
    for c in copias:
        shutil.rmtree(c, ignore_errors=True)
        shutil.copytree(origem, c)
    st.atualizar()
    st.mostrar("shorts")
    aba = st.aba_shorts
    st.raiz.update()
    itens = list(aba.tree.get_children())
    assert len(itens) == 3

    def clicar(item, coluna="#0", **tecla):
        x0, y0, w, h = aba.tree.bbox(item, coluna)
        evento = type("E", (), {"x": x0 + w // 2, "y": y0 + h // 2})()
        aba.clique(evento, tecla.get("ctrl", False), tecla.get("shift", False))
        st.raiz.update()

    clicar(itens[0])
    assert list(aba.tree.selection()) == [itens[0]]
    assert aba.btn_principal.cget("text") != "" and "selecionados" not in aba.btn_principal.cget("text")
    clicar(itens[2], ctrl=True)
    assert list(aba.tree.selection()) == [itens[0], itens[2]]
    assert aba.btn_principal.cget("text") == "Gerar Shorts dos selecionados (2)"
    assert aba.lbl_contador.cget("text") == "2 vídeos selecionados"
    assert aba.tree.set(itens[0], "marcar") == "☑" and aba.tree.set(itens[1], "marcar") == "☐"
    clicar(itens[0])
    clicar(itens[2], shift=True)
    assert list(aba.tree.selection()) == itens
    clicar(itens[1], coluna="marcar")  # a caixinha desmarca so ele
    assert list(aba.tree.selection()) == [itens[0], itens[2]]
    aba.limpar_selecao()
    st.raiz.update()
    assert aba.selecionados() == [] and aba.lbl_contador.cget("text") == "Nenhum vídeo selecionado"
    aba.selecionar_todos()
    st.raiz.update()
    assert len(aba.selecionados()) == 3 and aba.tree.heading("marcar")["text"] == "☑"
    aba.alternar_todos()
    st.raiz.update()
    assert aba.selecionados() == []
    st.atualizar()  # a lista se atualiza sozinha e nao volta a selecionar o primeiro depois do "Limpar"
    assert aba.selecionados() == []
    for c in copias:
        shutil.rmtree(c, ignore_errors=True)
    assert not erros, erros


def test_lote_preparar_rodar_resumo_e_tentar_de_novo(studio, monkeypatch):
    """1.6.0: Preparar lote (ordem, Pular / Gerar de novo, avisos), tela do lote, resumo, Revisar, erro e
    "Tentar de novo so este". As etapas sao falsas (sem Whisper, Claude ou ffmpeg)."""
    import shutil
    import time

    from interface.janela_lote import JanelaLote
    from nucleo import limpeza
    from shorts import lote as motor

    st, registro, erros = studio
    origem = PASTA_TRABALHO / "shorts" / "teste das telas"
    novos = [PASTA_TRABALHO / "shorts" / n for n in ("video sem cortes", "video novo")]
    for c in novos:
        shutil.rmtree(c, ignore_errors=True)
        shutil.copytree(origem, c)
        shutil.rmtree(c / "prontos")
        (c / "cortes.json").unlink()
        (c / "transcricao_para_claude.txt").write_text("x", encoding="utf-8")
    (novos[1] / "transcricao.json").unlink()  # "video novo" nem foi transcrito
    lixeira = []
    monkeypatch.setattr(limpeza, "mandar_para_lixeira",
                        lambda c: (lixeira.extend(c), [Path(f).unlink() for f in c], True)[2])  # fmt: skip
    falhar = {"video sem cortes"}
    import threading

    segura = threading.Event()  # o lote falso espera o teste conferir a tela "durante" o lote

    class Falsas:
        def transcrever(self, v, cancelar, progresso):
            registro.append(f"lote: transcreve {v['nome']}")
            p = Path(v["pasta"])
            (p / "transcricao.json").write_text('{"segmentos": []}', encoding="utf-8")
            (p / "transcricao_para_claude.txt").write_text("x", encoding="utf-8")

        def pedir_cortes(self, v, cancelar, progresso):
            registro.append(f"lote: cortes {v['nome']}")
            if v["nome"] in falhar:
                raise motor.ErroLote("O Claude não conseguiu escolher os cortes: sem internet")
            (Path(v["pasta"]) / "cortes.json").write_text(
                json.dumps({"cortes": [{"inicio": 1, "fim": 9, "titulo": "A"}]}), encoding="utf-8"
            )

        def renderizar(self, v, cancelar, progresso):
            segura.wait(5)
            registro.append(f"lote: renderiza {v['nome']}")
            (Path(v["pasta"]) / "prontos").mkdir(exist_ok=True)
            (Path(v["pasta"]) / "prontos" / "01 - A.mp4").write_bytes(b"x")
            return 0

    monkeypatch.setattr(motor, "Etapas", Falsas)
    st.atualizar()
    st.mostrar("shorts")
    aba = st.aba_shorts
    aba.selecionar_todos()
    st.raiz.update()
    assert aba.btn_principal.cget("text") == "Gerar Shorts dos selecionados (3)"
    aba.btn_principal.invoke()
    st.raiz.update()
    assert any(_eh_janela(w) and w.title() == "Preparar lote" for w in _janelas(st))
    # a janela: o projeto com Shorts comeca como "Pular"; os outros mostram o que vai ser feito
    instancia = _instancias_preparar(st)[0]
    assert instancia.escolha == {"teste das telas": "Pular"}
    assert instancia.tree.item("video novo")["values"][1] == "transcrever → cortes com o Claude → gerar Shorts"
    assert instancia.tree.item("video sem cortes")["values"][1] == "cortes com o Claude → gerar Shorts"
    assert instancia.tree.item("teste das telas")["values"][1] == "(pulado)"
    assert "2 vídeo(s) no lote, 1 pulado(s)" == instancia.lbl_resumo.cget("text")
    textos = " ".join(str(w.cget("text")) for w in _todos(instancia.avisos) if isinstance(w, tk.Label))
    assert "NVIDIA" in textos or "câmera" in textos
    # Gerar de novo (por clique na coluna) e ordem (Subir)
    instancia.tree.selection_set("teste das telas")
    instancia.escolher("Gerar de novo")
    assert instancia.escolha["teste das telas"] == "Gerar de novo"
    ordem = instancia.ordem()
    instancia.tree.selection_set(ordem[-1])
    instancia.mover(-1)
    assert instancia.ordem() == ordem[:-2] + [ordem[-1], ordem[-2]]
    assert [str(instancia.tree.item(n)["values"][0]) for n in instancia.ordem()] == ["1", "2", "3"]
    instancia.jan.update_idletasks()
    assert instancia.jan.winfo_reqheight() <= 768 - 50 and instancia.jan.winfo_reqwidth() <= 1366
    instancia.comecar()
    st.raiz.update()
    rodar = st.lote_atual
    assert rodar is not None and isinstance(st.janela_lote, JanelaLote)
    assert aba.btn_principal.cget("text") == "Ver o lote em andamento"
    segura.set()
    for _ in range(100):
        st.raiz.update()
        if rodar.terminou.is_set():
            break
        time.sleep(0.05)
    st.raiz.update()
    st._vigiar_lote()
    lote = rodar.retrato()
    assert {v["nome"]: v["etapa"] for v in lote["videos"]} == {
        "teste das telas": "pronto", "video novo": "pronto", "video sem cortes": "erro"}  # fmt: skip
    assert [f.name for f in lixeira] == ["01 - Um.mp4", "02 - Dois.mp4"]  # "gerar de novo" foi para a Lixeira
    jl = st.janela_lote
    jl.conferir()
    st.raiz.update()
    assert "Lote pronto: 2 Shorts de 2 vídeo(s)" == jl.lbl_titulo.cget("text")
    assert jl.tree.selection() == ("video sem cortes",)
    assert "sem internet" in jl.lbl_erro.cget("text")
    assert str(jl.btn_tentar.cget("state")) == "normal"
    jl.jan.update_idletasks()
    assert jl.jan.winfo_reqheight() <= 768 - 50 and jl.jan.winfo_reqwidth() <= 1366
    # Revisar abre o editor de Shorts do projeto
    jl.tree.selection_set("video novo")
    st.raiz.update()
    antes = {str(w) for w in _janelas(st)}
    jl.revisar()
    st.raiz.update()
    assert any(_eh_janela(w) and str(w) not in antes for w in _janelas(st))
    # Tentar de novo so este: so o video com erro roda
    falhar.clear()
    jl.tree.selection_set("video sem cortes")
    st.raiz.update()
    registro.clear()
    jl.tentar_de_novo()
    for _ in range(100):
        st.raiz.update()
        if st.lote_atual.terminou.is_set():
            break
        time.sleep(0.05)
    st.raiz.update()
    assert [r for r in registro if r.startswith("lote:")] == ["lote: cortes video sem cortes",
                                                               "lote: renderiza video sem cortes"]  # fmt: skip
    assert all(v["etapa"] == "pronto" for v in st.lote_atual.retrato()["videos"])
    import gc

    st._vigiar_lote()  # o lote terminou: a limpeza automatica da memoria volta a ficar ligada
    assert gc.isenabled()
    for w in _janelas(st):
        if _eh_janela(w):
            w.destroy()
    for c in novos:
        shutil.rmtree(c, ignore_errors=True)
    motor.arquivo().unlink(missing_ok=True)
    assert not erros, erros


def _instancias_preparar(_st):
    """A janela Preparar lote aberta (achada pelo coletor de lixo: o Studio nao guarda referencia)."""
    import gc

    from interface.janela_preparar_lote import JanelaPrepararLote

    return [o for o in gc.get_objects() if isinstance(o, JanelaPrepararLote) and o.jan.winfo_exists()]


def test_lote_parado_pergunta_se_continua_ao_abrir(studio, monkeypatch):
    """1.6.0: ao abrir, um lote que parou no meio pergunta "Continuar o lote de onde parou?"."""
    from tkinter import messagebox

    from shorts import lote as motor

    st, registro, erros = studio
    info = st.projetos["teste das telas"]
    salvo = motor.montar_lote([info], refazer={"teste das telas": True})
    salvo["situacao"] = "rodando"
    motor.salvar(salvo)
    comecados = []
    monkeypatch.setattr(st, "comecar_lote", lambda lote, janela=None: comecados.append(lote))
    perguntas = []
    monkeypatch.setattr(messagebox, "askyesno", lambda t, m="", **k: (perguntas.append(m), True)[1])
    st.perguntar_retomar_lote()
    assert "Continuar o lote de onde parou?" in perguntas[0] and len(comecados) == 1
    # respondendo "nao": o lote fica como cancelado e nao pergunta mais
    monkeypatch.setattr(messagebox, "askyesno", lambda t, m="", **k: (perguntas.append(m), False)[1])
    st.perguntar_retomar_lote()
    assert motor.carregar()["situacao"] == "cancelado"
    st.perguntar_retomar_lote()
    assert len(perguntas) == 2
    motor.arquivo().unlink(missing_ok=True)
    assert not erros, erros


def test_editor_de_legendas_abre_uma_janela_so(studio):
    """Clicar varias vezes em Revisar legendas nao abre varias janelas: so traz a que ja esta aberta."""
    from interface.editor_legendas import EditorLegendas

    st, registro, erros = studio
    st.mostrar("shorts")
    st.aba_shorts.tree.selection_set("teste das telas")
    st.raiz.update()
    st.aba_shorts.revisar_legendas()
    st.aba_shorts.revisar_legendas()
    st.aba_shorts.revisar_legendas()
    st.raiz.update()
    editores = [j for j in _janelas(st)
                if _eh_janela(j) and j.title().startswith("Revisar legendas")]  # fmt: skip
    assert len(editores) == 1
    ed = next(iter(EditorLegendas.abertos.values()))
    ed.fechar()
    st.raiz.update()
    assert not EditorLegendas.abertos
    st.aba_shorts.revisar_legendas()  # depois de fechar, abre de novo
    st.raiz.update()
    assert len(EditorLegendas.abertos) == 1
    next(iter(EditorLegendas.abertos.values())).fechar()


def test_tecla_delete_exclui_mesmo_sem_foco_na_lista(studio, monkeypatch):
    """Delete na janela principal abre o Excluir do projeto selecionado, mesmo com o foco fora da lista.
    Numa caixa de texto, o Delete so apaga a letra."""
    from types import SimpleNamespace

    st, registro, erros = studio
    st.mostrar("shorts")
    st.aba_shorts.tree.selection_set("teste das telas")
    st.raiz.update()
    chamadas = []
    monkeypatch.setattr(st.aba_shorts, "excluir", lambda: chamadas.append("excluir"))
    assert st.tecla_delete(SimpleNamespace(widget=st.raiz)) == "break"
    assert chamadas == ["excluir"]
    caixa = tk.Entry(st.raiz)
    assert st.tecla_delete(SimpleNamespace(widget=caixa)) is None
    caixa.destroy()
    assert chamadas == ["excluir"]
    st.mostrar("inicio")
    st.tecla_delete(SimpleNamespace(widget=st.raiz))
    assert chamadas == ["excluir"]  # fora das telas de projetos, nao faz nada


def test_publicar_com_varios_selecionados_junta_todos(studio):
    """Com 2 videos selecionados, Publicar mostra os Shorts prontos dos DOIS (antes so vinha o primeiro)."""
    st, registro, erros = studio
    copia = PASTA_TRABALHO / "shorts" / "teste das telas 2"
    shutil.rmtree(copia, ignore_errors=True)
    shutil.copytree(PASTA_TRABALHO / "shorts" / "teste das telas", copia)
    try:
        st.atualizar()
        st.mostrar("shorts")
        st.aba_shorts.tree.selection_set(["teste das telas", "teste das telas 2"])
        st.raiz.update()
        jan = st.aba_shorts.publicar()
        assert jan is not None
        assert sorted(i["projeto"] for i in jan.itens) == ["teste das telas"] * 2 + ["teste das telas 2"] * 2
        assert len({i["horario"] for i in jan.itens}) == 4  # um dia para cada Short
        jan.jan.destroy()
        rotulos = [r[0] for r in st.aba_shorts.itens_do_menu_varios(st.aba_shorts.selecionados())]
        assert rotulos == ["📅  Publicar os Shorts dos 2 selecionados"]
    finally:
        shutil.rmtree(copia, ignore_errors=True)


def test_reportar_bug_em_qualquer_menu_e_janela(studio, monkeypatch):
    """Todo menu de botao direito termina com "Reportar bug"; a janela junta o contexto e abre a issue."""
    import webbrowser

    from interface import reportar_bug
    from interface.menus import todos_os_itens
    from nucleo import relato_bug

    st, registro, erros = studio
    monkeypatch.setattr(relato_bug, "PASTA_BUGS", PASTA_TRABALHO / "bugs_teste")
    st.mostrar("shorts")
    st.aba_shorts.tree.selection_set("teste das telas")
    st.raiz.update()
    abertos = []
    monkeypatch.setattr(webbrowser, "open", lambda url: abertos.append(url))
    monkeypatch.setattr(tk.Menu, "tk_popup", lambda self, x, y: None)  # nao mostra o menu de verdade
    menus = []
    monkeypatch.setattr("interface.menus.abrir_menu", lambda evento, menu: menus.append(menu))
    aba = st.aba_shorts
    evento = SimpleNamespace(x=5, y=aba.tree.bbox("teste das telas")[1] + 5, x_root=0, y_root=0, widget=aba.tree)
    aba.tree.event_generate("<Button-3>", x=evento.x, y=evento.y)
    st.raiz.update()
    assert menus, "o botao direito nao abriu menu"
    rotulos = [r for r, *_ in todos_os_itens(menus[-1])]
    assert rotulos[-1] == reportar_bug.ITEM_DO_MENU and "📅  Publicar" in rotulos
    jan = reportar_bug.abrir(aba.tree)
    assert reportar_bug.abrir(aba.tree) is jan  # so uma janela de cada vez
    assert jan.contexto["Tela aberta"] == "Shorts"
    assert jan.contexto["Vídeos selecionados"][0].startswith("teste das telas")
    jan.texto.insert("1.0", "O botão X não funciona\nCliquei e nada")
    url = jan.enviar()
    assert abertos == [url] and "bug-do-app" in url and not jan.jan.winfo_exists()
    assert list((PASTA_TRABALHO / "bugs_teste").glob("*.md"))
    shutil.rmtree(PASTA_TRABALHO / "bugs_teste", ignore_errors=True)


def test_publicar_abre_uma_revisao_so_e_nao_agenda_duas_vezes(studio):
    """Duas revisoes de publicacao abertas podiam agendar o mesmo Short duas vezes (subia 2x no YouTube)."""
    from publicacao import fila

    st, registro, erros = studio
    info = st.projetos["teste das telas"]
    j1 = st.publicar_shorts(info)
    j2 = st.publicar_shorts(info)
    assert j1 is not None and j2 is j1  # a segunda so traz a primeira para a frente
    assert st.publicar_todos_os_shorts() is j1
    fila.adicionar([dict(j1.itens[0], id="outro")])  # outra revisao (ou o lote) ja mandou para a fila
    assert any("já está na fila" in e for e in j1.problemas())
    j1.jan.destroy()
    st.raiz.update()
    j3 = st.publicar_shorts(info)
    assert j3 is not None and j3 is not j1 and len(j3.itens) == 1  # so o que ainda nao esta na fila
    j3.jan.destroy()


def test_janelas_que_abrem_uma_vez_so(studio):
    """Revisao do video longo e Excluir: clicar de novo traz a janela aberta (antes abria outra igual)."""
    from interface.utilidades import janela_ja_aberta, lembrar_janela

    st, registro, erros = studio
    info = st.projetos["teste das telas"]
    r1 = st.aba_longos.abrir_revisao(info)
    assert st.aba_longos.abrir_revisao(info) is r1
    r1.jan.destroy()
    st.raiz.update()
    assert st.aba_longos.abrir_revisao(info) is not r1
    st.mostrar("shorts")
    st.aba_shorts.tree.selection_set("teste das telas")
    st.raiz.update()
    e1 = st.aba_shorts.excluir()
    assert st.aba_shorts.excluir() is e1
    e1.jan.destroy()
    # janela que ja fechou sozinha (ex.: o Claude respondeu um erro na hora) nao fica anotada
    obj = SimpleNamespace(jan=tk.Toplevel(st.raiz))
    obj.jan.destroy()
    assert lembrar_janela("teste", obj) is obj and janela_ja_aberta("teste") is None


def test_excluir_e_abrir_o_studio_limpam_os_pacotes_ja_publicados(studio, monkeypatch):
    """O Excluir leva os pacotes de publicacao dos videos que ja estao no ar; ao abrir, o Studio limpa sozinho
    os pacotes de videos no ar ha mais de 7 dias."""
    from datetime import timedelta

    from nucleo import limpeza
    from nucleo.comum import PASTA_PUBLICAR
    from publicacao import fila
    from publicacao.horario import agora

    st, registro, erros = studio
    pasta = PASTA_TRABALHO / "shorts" / "teste das telas"
    itens = []
    for nome, dias in (("01 - Um.mp4", 9), ("02 - Dois.mp4", 1)):
        pac = PASTA_PUBLICAR / f"pacote {nome}"
        pac.mkdir(parents=True, exist_ok=True)
        (pac / "dados.txt").write_text("x", encoding="utf-8")
        item = fila.novo_item("short", pasta.name, pasta / "prontos" / nome, nome, agora() - timedelta(days=dias))
        item.update(status="publicado", pacote=str(pac))
        itens.append(item)
    fila.adicionar(itens)
    lixeira = []
    monkeypatch.setattr(limpeza, "mandar_para_lixeira", lambda c: (lixeira.extend(c), True)[1])
    st.limpar_pacotes_antigos()  # ao abrir: so o do video no ar ha 9 dias
    assert _esperar(st, lambda: fila.pegar(itens[0]["id"])["pacote"] == "")
    assert [p.name for p in lixeira] == ["pacote 01 - Um.mp4"] and fila.pegar(itens[1]["id"])["pacote"]
    lixeira.clear()
    st.mostrar("shorts")
    st.aba_shorts.tree.selection_set("teste das telas")
    st.raiz.update()
    jan = st.aba_shorts.excluir()
    jan.modo.set("shorts")
    jan.mudou()
    assert "1 pacote(s) de publicação" in jan.lbl_total.cget("text")
    jan.confirmar()
    assert "pacote 02 - Dois.mp4" in [p.name for p in lixeira] and fila.pegar(itens[1]["id"])["pacote"] == ""
    shutil.rmtree(PASTA_PUBLICAR, ignore_errors=True)


def test_publicacao_seleciona_varios_de_uma_vez(studio, monkeypatch):
    """Issue #4: a tela Publicacao so deixava escolher um video por vez. Agora: Ctrl+A / varios e o botao
    direito vale para todos os selecionados."""
    from tkinter import messagebox

    from interface.menus import todos_os_itens
    from publicacao import fila
    from publicacao.horario import agora

    st, registro, erros = studio
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    itens = [fila.novo_item("short", "p", PASTA_TRABALHO / f"v{k}.mp4", f"Video {k}", agora()) for k in range(3)]
    for it in itens:
        it["status"] = "erro"
    fila.adicionar(itens)
    st.mostrar("publicacao")
    pag = st.pagina_publicacao
    pag.atualizar_lista()
    assert pag.tree.bind("<Control-a>")  # o atalho Ctrl+A existe
    assert str(pag.tree.cget("selectmode")) == "extended"  # Ctrl/Shift + clique escolhem varios
    pag.tree.selection_set(pag.tree.get_children())
    assert len(pag.selecionados()) == 3
    st.raiz.update()  # (sem desenhar a lista, a linha ainda nao tem posicao)
    evento = SimpleNamespace(y=pag.tree.bbox(itens[0]["id"])[1] + 5)
    rotulos = [r for r, *_ in todos_os_itens(pag.menu_do_item(evento))]
    assert "📤  Mandar para o Claude de novo (3)" in rotulos and "🗑  Tirar da fila (3)" in rotulos
    pag.tree.selection_set([itens[0]["id"], itens[1]["id"]])
    pag.marcar_publicado()
    assert [fila.pegar(i["id"])["status"] for i in itens] == ["publicado", "publicado", "erro"]
    pag.tree.selection_set([i["id"] for i in itens])
    pag.tirar_da_fila()
    assert fila.itens() == []


def test_tarefa_roda_escondida_dentro_do_studio(studio):
    """1.9.2: sem janela preta. A saida aparece na tela Tarefa, a % vai para o titulo, a pergunta (input) ganha a
    caixa de resposta e, no fim, a tela diz que terminou."""
    import sys

    from interface.tela_tarefa import TelaTarefa

    st, registro, erros = studio
    programa = ("import time\nfor p in (10, 50):\n    print(f'\\r andando {p}%', end='', flush=True)\n"
                "    time.sleep(0.2)\nprint()\nr = input('Continuar? (s/N): ')\nprint('resposta', r)\n")  # fmt: skip
    t = TelaTarefa(st, [sys.executable, "-c", programa], "Teste", {}, ".")
    assert t.jan in st.navegacao.abertas and st.navegacao.visivel is None  # abre por tras (a pagina continua)
    assert _esperar(st, lambda: t.caixa_resposta.winfo_ismapped(), 10)  # perguntou: a tela veio para a frente
    assert st.navegacao.visivel is t.jan and "50%" in t.jan.title()
    texto = t.texto.get("1.0", "end")
    assert "andando 50%" in texto and "andando 10%" not in texto  # o "\r" escreve por cima
    t.resposta.insert(0, "s")
    t.responder()
    assert _esperar(st, lambda: t.fim is not None and "pronto" in t.lbl.cget("text"), 10)
    assert "resposta s" in t.texto.get("1.0", "end")
    t.jan.pedir_fechar()  # Voltar
    st.raiz.update()
    assert t.jan not in st.navegacao.abertas and st.navegacao.visivel is None
    assert not erros, erros


def test_abertas_agora_nao_pisca_com_a_porcentagem(studio):
    """Gerar o episodio: a cada linha da tarefa o titulo muda (a %). Antes, "Abertas agora" apagava e criava todos
    os botoes de novo a cada linha, e a lista e o mouse piscavam sem parar. Agora so troca o texto do botao."""
    from interface.telas import nova_janela

    st, registro, erros = studio
    nav = st.navegacao
    tela = nova_janela(st.raiz)
    tela.title("Gerar o episódio")
    outra = nova_janela(st.raiz)
    outra.title("Editar: live")
    st.raiz.update()
    botoes = [w for w in nav.lista.winfo_children()]
    for pct in range(0, 100, 7):  # muitas linhas de andamento
        tela.title(f"⏳ Gerar o episódio {pct}%")
        tela.title(f"⏳ Gerar o episódio {pct}%")  # o mesmo titulo de novo: nada muda
    st.raiz.update()
    assert [w for w in nav.lista.winfo_children()] == botoes  # os mesmos botoes (nao foram recriados)
    assert nav._botoes[tela].cget("text").strip() == "⏳ Gerar o episódio 98%"
    outra.pedir_fechar()  # fechar uma tela refaz a lista (e ela continua certa)
    st.raiz.update()
    assert list(nav._botoes) == [tela] and nav._botoes[tela].winfo_exists()
    tela.pedir_fechar()
    st.raiz.update()
    assert not erros, erros


def test_episodio_pela_metade_pergunta_ao_abrir_e_ao_fechar(studio, monkeypatch):
    """O app fechou no meio do "Gerar o episodio": ao abrir de novo, pergunta se quer continuar ("sim" roda o
    gerador, que continua dos pedacos prontos; "agora nao" nao pergunta de novo para essa mesma vez). E fechar o
    Studio com uma tarefa rodando pergunta antes e para a tarefa."""
    import json as _json
    import sys
    from tkinter import messagebox

    from interface import janela_principal, tela_tarefa
    from interface.tela_tarefa import TelaTarefa

    st, registro, erros = studio
    i = st.projetos["teste das telas"]
    temp = i["pasta"] / "episodio" / "_temp" / "episodio"
    temp.mkdir(parents=True)
    (temp / "plano.json").write_text(_json.dumps({"partes": [[0, 1], [1, 1], [2, 1]]}), encoding="utf-8")
    (temp / "feitas.json").write_text("[1, 2]", encoding="utf-8")
    for k in (1, 2):
        (temp / f"parte_{k:04d}.mp4").write_bytes(b"x")

    respostas = []
    monkeypatch.setattr(messagebox, "askyesno", lambda t, m="", **k: (registro.append(f"pergunta: {t}: {m}"),
                                                                      respostas.pop(0))[1])  # fmt: skip
    respostas.append(True)
    st.perguntar_retomar_episodio()
    assert any("2 de 3 pedaço(s)" in r for r in registro)
    assert registro[-1].startswith("roda videos_longos.editar_episodio")
    respostas.append(False)  # agora nao: ...
    st.perguntar_retomar_episodio()
    n = len(registro)
    st.perguntar_retomar_episodio()  # ... e nao pergunta de novo
    assert len(registro) == n

    # fechar com tarefa rodando: pergunta; "nao" deixa aberto; "sim" para a tarefa
    t = TelaTarefa(st, [sys.executable, "-c", "import time; time.sleep(60)"], "Gerar o episódio", {}, ".")
    assert tela_tarefa.rodando() == [t]
    destruiu = []
    monkeypatch.setattr(st.raiz, "destroy", lambda: destruiu.append(1))
    monkeypatch.setattr(janela_principal, "salvar_ajustes", lambda *a, **k: None)
    respostas.append(False)
    st.fechar()
    assert not destruiu and "Ainda tem tarefa rodando" in registro[-1] and t.proc.poll() is None
    respostas.append(True)
    st.fechar()
    assert destruiu and _esperar(st, lambda: t.proc.poll() is not None, 10)
    # espera a tela da tarefa ver o fim (senao o aviso "deu erro" cai no meio do teste seguinte)
    assert _esperar(st, lambda: "parado" in t.lbl.cget("text"), 10)  # (1.16.0: parar nao e erro)
    assert not erros, erros


def test_procura_atualizacao_de_hora_em_hora_com_o_studio_aberto(studio, monkeypatch):
    """1.11.5: com o Studio aberto o dia todo, a versao nova tambem aparece (antes so procurava ao abrir).
    De hora em hora: aviso no canto (uma vez so) + botao "Atualizar" na barra da esquerda, sem abrir tela nenhuma."""
    from types import SimpleNamespace

    import interface.aviso_atualizacao
    import interface.janela_principal as jp
    from interface import tela_tarefa

    st, registro, erros = studio
    avisos = []
    monkeypatch.setattr(jp, "notificar", lambda jan, texto, tipo="ok", segundos=4.5: avisos.append(texto))
    assert not st.btn_atualizacao.winfo_manager()  # sem versao nova, o botao nem aparece

    # a procura de hora em hora respeita o "Procurar atualizacoes" das Configuracoes
    jp.salvar_ajustes({"verificar_atualizacoes": True})  # (o teste "cada botao" desmarca a caixinha)
    st.procurar_atualizacao_de_hora_em_hora()
    assert registro[-1] == "procura atualização (de hora em hora)"
    jp.salvar_ajustes({"verificar_atualizacoes": False})
    antes = len(registro)
    st.procurar_atualizacao_de_hora_em_hora()
    assert len(registro) == antes
    jp.salvar_ajustes({"verificar_atualizacoes": True})

    # modo desenvolvedor: so codigo novo no GitHub conta (mudancas daqui nao incomodam de hora em hora)
    st._resultado_git({"atras": 0, "a_frente": 1, "mudancas": 3, "ramo": "main"}, False, sozinho=True)
    assert not st.btn_atualizacao.winfo_manager() and not avisos
    st._resultado_git({"atras": 2, "a_frente": 0, "mudancas": 0, "ramo": "main"}, False, sozinho=True)
    assert "Código novo no GitHub (2)" in st.btn_atualizacao.cget("text") and len(avisos) == 1

    # app instalado: versao nova
    release = {"versao": "99.0.0", "notas": "## Novidades\n- tudo", "pagina": "https://x",
               "url_instalador": "https://x/setup.exe", "nome_instalador": "setup.exe"}  # fmt: skip
    st._resultado_release({**release, "versao": "1.0.0"}, False, sozinho=True)  # versao velha: nada muda
    assert "Código novo" in st.btn_atualizacao.cget("text")
    antes_janelas = len(_janelas(st))
    st._resultado_release(release, False, sozinho=True)
    st._resultado_release(release, False, sozinho=True)  # a proxima hora: nao repete o aviso
    st.raiz.update()
    assert st.btn_atualizacao.winfo_manager() == "pack" and "99.0.0" in st.btn_atualizacao.cget("text")
    assert len(avisos) == 2 and "99.0.0" in avisos[-1]
    assert len(_janelas(st)) == antes_janelas  # nenhuma tela abriu no meio do que voce estava fazendo

    # clicar no botao abre as novidades (uma tela so, mesmo clicando duas vezes)
    st.btn_atualizacao.invoke()
    st.btn_atualizacao.invoke()
    st.raiz.update()
    abertas = [w for w in _janelas(st) if _eh_janela(w) and w.title() == "Atualização disponível"]
    assert len(abertas) == 1

    # "Atualizar agora" com tarefa rodando: pergunta antes; NAO = nao baixa nada e o botao continua
    baixou = []
    monkeypatch.setattr(interface.aviso_atualizacao, "baixar_instalador", lambda *a, **k: baixou.append(1))
    monkeypatch.setattr(tela_tarefa, "rodando", lambda: [SimpleNamespace(nome="Gerar Shorts")])
    atualizar = next(b for b in _botoes(abertas[0]) if str(b.cget("text")) == "Atualizar agora")
    atualizar.invoke()
    st.raiz.update()
    assert registro[-1] == "pergunta: Atualizar" and not baixou
    assert st.btn_atualizacao.winfo_manager() == "pack"
    monkeypatch.setattr(tela_tarefa, "rodando", lambda: [])
    assert st._pode_atualizar_agora()  # sem tarefa: atualiza sem perguntar
    assert not erros


# ---------------------------------------------------------------- redes sociais (1.12.0): aba "Reels e TikTok"
def test_aba_reels_e_tiktok_postar_contas_e_botao_direito(studio):
    """O Short que ja saiu no YouTube aparece, o botao mira nele sozinho, o clique manda o robo (so registra), e a tela
    Contas tem todos os botoes funcionando. Nenhum navegador abre."""
    from datetime import datetime, timedelta

    from interface import menus
    from publicacao import fila
    from publicacao.horario import BRASILIA
    from redes_sociais import estado

    st, registro, erros = studio
    import interface.pagina_redes_sociais as prs

    # "Salvar os ajustes" so anota (nao grava no config.json de verdade, que no modo desenvolvedor vai para o GitHub)
    prs_salvar = prs.salvar_config
    prs.salvar_config = lambda mudancas: registro.append("salva ajustes do robô")
    estado.arquivo().unlink(missing_ok=True)
    video = Path(st.projetos["teste das telas"]["pasta"]) / "prontos" / "saiu.mp4"
    video.write_bytes(b"x")
    quando = (datetime.now(BRASILIA) - timedelta(hours=1)).isoformat(timespec="minutes")
    fila.adicionar([{"id": "rs1", "tipo": "short", "projeto": "teste das telas", "video": str(video),
                     "titulo": "Short que saiu", "descricao": "Desc #a", "tags": [], "horario": quando,
                     "status": "publicado", "link": "https://youtu.be/x", "pacote": ""}])  # fmt: skip
    st.mostrar("redes")
    pag = st.pagina_redes
    st.raiz.update()
    assert pag.tree.exists("rs1")
    # sem conta conectada: pergunta se quer conectar (o teste responde nao) e nao roda nada
    assert "Short que saiu" in str(pag.btn_postar.cget("text"))
    pag.btn_postar.invoke()
    assert "pergunta: Reels e TikTok" in registro and not any("redes_sociais.postar" in r for r in registro)
    for r in ("tiktok", "instagram"):
        estado.marcar_conta(r, True)
    pag.atualizar_lista()
    pag.btn_postar.invoke()
    assert any(r == "roda redes_sociais.postar" for r in registro), registro
    # botao direito: todos os itens abrem sem erro
    pag.tree.selection_set("rs1")
    evento = type("E", (), {"y": pag.tree.bbox("rs1")[1] + 2})()
    for rotulo, k, menu in menus.todos_os_itens(pag.menu_do_item(evento)):
        if "Postar de novo" in rotulo or "Mudar a legenda" in rotulo:
            continue
        menu.invoke(k)
        st.raiz.update()
    # tela Contas: cada botao
    pag.abrir_contas()
    st.raiz.update()
    contas = [w for w in _janelas(st) if w.title() == "Contas do robô"][0]
    for b in _botoes(contas):
        if b.winfo_exists() and str(b.cget("text")) not in ("Fechar",):
            b.invoke()
            st.raiz.update()
    prs.salvar_config = prs_salvar
    assert any(r == "roda redes_sociais.conectar" for r in registro)
    # as caixinhas das redes foram clicadas (desmarcadas) antes do Salvar: ele avisa em vez de salvar sem rede nenhuma
    assert "salva ajustes do robô" in registro or "aviso: Ajustes" in registro
    assert not erros, erros
    assert not [r for r in registro if r.startswith("ERRO")], registro


def test_studio_abre_sem_a_aba_se_ela_der_erro(studio, monkeypatch):
    """Se a pagina nova der erro ao abrir, o Studio abre sem ela (e grava no log)."""
    import interface.janela_principal as jp

    def quebrada(*a, **k):
        raise RuntimeError("pagina quebrada de proposito")

    monkeypatch.setattr(jp, "PaginaRedesSociais", quebrada)
    st2 = jp.Studio()
    try:
        assert "redes" not in st2.telas and "redes" not in st2.itens_lateral
        assert "Ctrl+1..5" in str(st2.lbl_atalhos.cget("text"))
    finally:
        st2.raiz.destroy()
