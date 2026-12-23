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
    # dois minutos do editor e mais um do corte do Claude: o episodio pronto sai com os dois (antes ele nao era contado)
    assert "Duração: 00:10:00  →  00:07:00 (prevista)" in texto, texto
    assert "Sugestões de corte revisadas: 1 de 2" in texto
    assert "Outro no final:" in texto
    assert "O Auto-Edit sugere" not in str(aba.lbl_extra.cget("text"))
    assert not erros, erros


# ------------------------------------------------------------------ Fase 4: Inicio
def test_inicio_continuar_no_lugar_das_perguntas_ao_abrir(studio, monkeypatch):  # noqa: F811
    """Lote parado e episodio pela metade viram itens do "Continuar" (nada pergunta sozinho ao abrir)."""
    from shorts import lote as motor

    st, registro, erros = studio
    info = st.projetos["teste das telas"]
    salvo = motor.montar_lote([info], refazer={"teste das telas": True})
    salvo["situacao"] = "rodando"
    motor.salvar(salvo)
    temp = PROJETO / "episodio" / "_temp" / "episodio"
    temp.mkdir(parents=True, exist_ok=True)
    (temp / "plano.json").write_text(json.dumps({"partes": [[0, 1], [1, 1], [2, 1]]}), encoding="utf-8")
    (temp / "feitas.json").write_text("[1]", encoding="utf-8")
    (temp / "parte_0001.mp4").write_bytes(b"x")
    comecados = []
    monkeypatch.setattr(st, "comecar_lote", lambda lote, janela=None: comecados.append(lote))
    st.mostrar("inicio")
    inicio = st.pagina_inicio
    textos = [i["texto"] for i in inicio.itens_continuar]
    assert any("Lote de Shorts parado: 1 vídeo(s) faltando" in t for t in textos), textos
    assert any("Episódio pela metade" in t and "1 de 3" in t for t in textos), textos
    assert inicio.area_continuar.winfo_children()  # a faixa aparece
    lote = next(i for i in inicio.itens_continuar if i["chave"] == "lote")
    dict(lote["botoes"])["Continuar"]()
    assert len(comecados) == 1
    ep = next(i for i in inicio.itens_continuar if i["chave"].startswith("episodio"))
    dict(ep["botoes"])["Descartar"]()  # nao aparece mais
    inicio.atualizar_continuar()
    assert not [i for i in inicio.itens_continuar if i["chave"].startswith("episodio")]
    # versao nova: item do "Continuar" (e o botao da barra), sem abrir tela sozinha
    release = {"versao": "99.0.0", "notas": "x", "url_instalador": "", "pagina": ""}
    st._resultado_release(release, False)
    assert any("Versão nova do Studio: 99.0.0" in i["texto"] for i in inicio.itens_continuar)
    assert not [j for j in st.navegacao.abertas if "versão" in str(j.title()).lower()]
    motor.arquivo().unlink(missing_ok=True)
    assert not erros, erros


def test_inicio_faixa_dos_7_dias_e_dica(studio):  # noqa: F811
    from interface.pagina_inicio import dias_da_semana
    from publicacao import fila
    from publicacao.horario import agora

    st, registro, erros = studio
    amanha = agora().replace(hour=12, minute=0, second=0, microsecond=0)
    from datetime import timedelta

    item = fila.novo_item("short", "teste das telas", PROJETO / "prontos" / "01 - Um.mp4", "Um Short",
                          amanha + timedelta(days=1))  # fmt: skip
    fila.adicionar([item])
    dias = dias_da_semana()
    assert len(dias) == 7 and dias[0]["rotulo"] == "hoje" and dias[1]["rotulo"] == "amanhã"
    assert [len(d["shorts"]) for d in dias] == [0, 1, 0, 0, 0, 0, 0]
    st.mostrar("inicio")
    st.atualizar(forcar=True)
    st.raiz.update()
    assert "6 dia(s) sem Short" in str(st.pagina_inicio.lbl_semana.cget("text"))
    # com projeto, a dica de arrastar nao aparece
    assert st.pagina_inicio.dica.winfo_manager() == ""
    assert not erros, erros


def test_inicio_rodando_agora(studio):  # noqa: F811
    import sys

    from interface.tela_tarefa import TelaTarefa

    st, registro, erros = studio
    st.mostrar("inicio")
    codigo = "import time,sys; print('[1/2] Mosaicos da imagem  50.0%', flush=True); time.sleep(30)"
    t = TelaTarefa(st, [sys.executable, "-c", codigo], "Analisar a live", {}, ".")
    assert _esperar(st, lambda: st.pagina_inicio.tarefas_rodando()
                    and st.pagina_inicio.tarefas_rodando()[0]["pct"] == 25.0, 8)  # fmt: skip
    tarefa = st.pagina_inicio.tarefas_rodando()[0]
    assert tarefa["nome"] == "Analisar a live" and "Mosaicos da imagem" in tarefa["frase"]
    assert "parte 1 de 2" in tarefa["frase"]
    st.pagina_inicio.atualizar_rodando()
    assert st.pagina_inicio.area_rodando.winfo_children()  # o cartao "Rodando agora" aparece
    tarefa["abrir"]()
    assert st.navegacao.visivel is t.jan
    t.parar()
    assert _esperar(st, lambda: not st.pagina_inicio.tarefas_rodando(), 8)
    st.mostrar("inicio")
    st.pagina_inicio.atualizar_rodando()
    assert not st.pagina_inicio.area_rodando.winfo_children()  # vazio = some
    assert not erros, erros


def test_tarefa_amigavel_certo_e_com_erro(studio):  # noqa: F811
    """Fase 5: em cima a frase + % + barra; detalhes recolhidos; no fim ✓ e botoes, ou ✗, frase do erro e
    "Reportar bug" com os detalhes abertos."""
    import sys

    from interface.tela_tarefa import TelaTarefa

    st, registro, erros = studio
    codigo = "import time; print('[2/4] Mosaicos da imagem  50.0%', flush=True); time.sleep(1)"
    pasta = st.projetos["teste das telas"]["pasta"]
    t = TelaTarefa(st, [sys.executable, "-c", codigo, "-m", "shorts.gerar_shorts", str(pasta)], "Gerar Shorts", {},
                   ".")  # fmt: skip
    assert _esperar(st, lambda: "parte 2 de 4" in t.lbl.cget("text"), 8)
    assert t.lbl_pct.cget("text") == "38%" and not t.detalhes_abertos
    assert _esperar(st, lambda: "pronto" in t.lbl.cget("text"), 8)
    rotulos = [b.cget("text") for b in t.botoes_fim.winfo_children()]
    assert rotulos == ["Revisar os Shorts", "Abrir a pasta"]
    t.jan.pedir_fechar()

    t2 = TelaTarefa(st, [sys.executable, "-c", "print('[ERRO] Permission denied: x.mp4'); raise SystemExit(1)"],
                    "Transcrever", {}, ".")  # fmt: skip
    assert _esperar(st, lambda: "deu erro" in t2.lbl.cget("text"), 8)
    assert t2.detalhes_abertos
    assert t2.lbl_erro.cget("text").startswith("O windows não deixou")
    assert [b.cget("text") for b in t2.botoes_fim.winfo_children()] == ["Reportar bug"]
    t2.jan.pedir_fechar()
    assert not erros, erros


def test_sino_guarda_os_avisos(studio):  # noqa: F811
    """Fase 6: os ultimos 30 avisos ficam no sino; o numero e os nao lidos; erro deixa o sino vermelho ate abrir."""
    from interface import notificacao, tema

    st, registro, erros = studio
    notificacao.limpar_historico()
    st.raiz.update()
    assert st.sino.cget("text") == f"{tema.SINO}  Avisos"
    for k in range(35):
        st.notificar(f"aviso {k}", "ok", 0.1)
    st.notificar("Transcrever: deu erro.", "erro", 0.1)
    st.raiz.update()
    assert len(notificacao.HISTORICO) == 30 and notificacao.HISTORICO[0]["texto"] == "aviso 6"
    assert "(30 novos)" in st.sino.cget("text") and st.sino.cget("fg") == tema.VERMELHO
    tela = st.abrir_avisos()
    st.raiz.update()
    assert tela.linhas[0] == ("erro", "Transcrever: deu erro.") and len(tela.linhas) == 30
    assert st.sino.cget("text") == f"{tema.SINO}  Avisos" and st.sino.cget("fg") == tema.TEXTO_2
    assert st.abrir_avisos() is tela  # abre uma vez so
    st.notificar("mais um", "info", 0.1)  # com a lista aberta, ela se atualiza
    st.raiz.update()
    assert tela.linhas[0] == ("info", "mais um")
    tela.limpar()
    st.raiz.update()
    assert tela.linhas == [] and not notificacao.HISTORICO
    tela.jan.pedir_fechar()
    assert not erros, erros


def test_revisao_de_agendar_miniatura_assistir_e_titulo_grande(studio):  # noqa: F811
    """Fase 7: miniatura + "Assistir" ao lado do titulo, o dia de cada Short na lista e o aviso do titulo > 100."""
    from interface import janela_publicar

    st, registro, erros = studio
    jan = st.publicar_shorts(st.projetos["teste das telas"])
    st.raiz.update()
    assert jan.mini.winfo_ismapped() and str(jan.btn_assistir.cget("state")) == "normal"
    jan.assistir()
    assert any(r.startswith("abre") and "01 - " in r for r in registro), registro[-3:]
    linha = jan.lista.get(0)
    assert " às " in linha and "·" in linha  # dia e hora de cada Short
    jan.titulo.delete(0, "end")
    jan.titulo.insert(0, "x" * 105)
    jan.contar()
    st.raiz.update()
    assert jan.lbl_grande_demais.winfo_ismapped() and "passou 5 letra(s)" in jan.lbl_grande_demais.cget("text")
    assert jan.lbl_conta.cget("fg") == janela_publicar.tema.VERMELHO
    jan.guardar()
    assert jan.lista.itemcget(0, "fg") == janela_publicar.tema.VERMELHO  # vermelho na lista tambem
    jan.titulo.delete(0, "end")
    jan.titulo.insert(0, "Curto")
    jan.contar()
    st.raiz.update()
    assert not jan.lbl_grande_demais.winfo_ismapped()
    jan.cancelar()
    assert not erros, erros


def test_editor_de_shorts_mostra_a_situacao_de_cada_short(studio):  # noqa: F811
    """Fase 8: na lista da esquerda, ✎ editado, ⟳ mudou depois de gerar e 📅 o dia agendado."""
    import json
    import os
    import time

    from interface import tema
    from interface.editor_legendas import EditorLegendas

    st, registro, erros = studio
    info = st.projetos["teste das telas"]
    pasta = info["pasta"]
    (pasta / "legendas" / "01_editada.json").write_text(json.dumps({"palavras": [], "inicio": 10, "fim": 14}))
    antigo = time.time() - 600
    os.utime(pasta / "prontos" / "01 - Um.mp4", (antigo, antigo))  # o Short foi gerado ANTES de editar
    pub = json.loads((pasta / "prontos" / "publicacao.json").read_text(encoding="utf-8"))
    pub["shorts"][1]["agendado_para"] = "2099-03-06T12:00:00-03:00"
    (pasta / "prontos" / "publicacao.json").write_text(json.dumps(pub), encoding="utf-8")
    st.mostrar("shorts")
    ed = EditorLegendas(st, info)
    st.raiz.update()
    si = tema.SITUACAO_SHORT
    um, dois = ed.lista.get(0), ed.lista.get(1)
    assert um.startswith(f"{si['editado']} {si['mudou']}") and si["agendado"] not in um
    assert dois.endswith(f"{si['agendado']} 06/03") and si["editado"] not in dois
    os.utime(pasta / "prontos" / "01 - Um.mp4", None)  # gerou de novo: o ⟳ some
    assert si["mudou"] not in ed.rotulo_na_lista(ed.shorts[0])
    ed.jan.destroy()
    assert not erros, erros


def test_juntar_videos_dentro_do_studio(studio, tmp_path, monkeypatch):  # noqa: F811
    """Fase 9: a tela Juntar (lista, ordem, nome, total, Juntar -> rodar_script) e a pergunta ao soltar 2 videos."""
    from interface import janela_juntar, utilidades

    st, registro, erros = studio
    infos = {"duracao": 3600.0, "largura": 1920, "altura": 1080, "fps": 60.0, "tem_audio": True, "assinatura": "x"}
    monkeypatch.setattr("videos_longos.juntar.info_video", lambda p: dict(infos))
    partes = []
    for nome in ("live parte 2.mp4", "live parte 1.mp4"):
        (tmp_path / nome).write_bytes(b"x")
        partes.append(tmp_path / nome)
    st.mostrar("longos")
    tela = st.aba_longos.juntar()  # o botao "Juntar videos" abre a tela dentro do Studio (nada de PowerShell)
    assert not any("powershell" in r for r in registro)
    tela.adicionar(partes)
    assert _esperar(st, lambda: "duração total 2 h 00 min" in tela.lbl_total.cget("text"), 5)
    assert [p.name for p in tela.partes] == ["live parte 1.mp4", "live parte 2.mp4"]  # em ordem de nome
    assert tela.nome.get() == "live (completa)" and "Modo rápido" in tela.lbl_modo.cget("text")
    tela.mover(1, 0)
    assert [p.name for p in tela.partes] == ["live parte 2.mp4", "live parte 1.mp4"]
    tela.mover(1, 0)
    assert janela_juntar.JanelaJuntar.abrir(st) is tela  # abre uma vez so
    tela.transcrever.set(True)
    chamadas = []
    monkeypatch.setattr(janela_juntar, "rodar_script", lambda *a: chamadas.append(a))
    tela.juntar()
    modulo, saida, *resto = chamadas[0]
    assert modulo == "videos_longos.juntar" and saida == tmp_path / "live (completa).mp4"
    assert resto == [*partes[::-1], "--transcrever"]
    # soltar 2 videos na aba Videos longos: pergunta
    st.raiz.update()
    st.mostrar("longos")
    pergunta = st.criar_projetos(partes)
    assert pergunta.title() == "Vários vídeos"
    pergunta.btn_separados.invoke()
    assert chamadas[-1][:2] == ("nucleo.transcrever", "--analisar")
    pergunta = st.criar_projetos(partes)
    pergunta.btn_juntar.invoke()
    tela = utilidades.janela_ja_aberta("juntar")
    assert tela is not None and tela.transcrever.get() and len(tela.partes) == 2
    tela.jan.destroy()
    assert not erros, erros


def test_juntar_muitas_partes_rola_e_reordena_rapido(studio, tmp_path, monkeypatch):  # noqa: F811
    """1.15.0: com 20 partes a lista rola (antes cortava depois da 13a e escondia o botao Juntar), subir/descer nao
    recria as linhas, arrastar move a parte ao vivo e as partes entram na ordem do numero do nome."""
    from interface import janela_juntar

    st, registro, erros = studio
    infos = {"duracao": 600.0, "largura": 1280, "altura": 720, "fps": 30.0, "tem_audio": True, "assinatura": "x"}
    monkeypatch.setattr("videos_longos.juntar.info_video", lambda p: dict(infos))
    partes = []
    for k in range(1, 21):
        nome = f"Aventura - {k:02d}.mp4" if k % 2 else f"Boss #{k}.mp4"  # nomes misturados, como no canal
        (tmp_path / nome).write_bytes(b"x")
        partes.append(tmp_path / nome)
    tela = janela_juntar.JanelaJuntar.abrir(st, partes[::-1])
    tela.jan.geometry("1000x700")
    assert _esperar(st, lambda: "20 partes" in tela.lbl_total.cget("text"), 5)
    assert [p.name for p in tela.partes] == [p.name for p in partes]  # pelo numero, nao pela primeira letra
    st.raiz.update()
    assert tela.lista.winfo_height() > tela.fundo.winfo_height()  # nao cabe: rola
    assert tela.btn_juntar.winfo_ismapped() and tela.btn_juntar.winfo_rooty() < tela.jan.winfo_rooty() + 700
    quadros = {str(p): q for p, q in tela.linhas}
    tela.mover(0, 19)
    assert tela.partes[-1] == partes[0] and {str(p): q for p, q in tela.linhas} == quadros  # nada recriado
    assert tela.fundo.yview()[1] == 1.0  # rolou ate a parte que desceu
    tela.mover(19, 0)
    tela.fundo.yview_moveto(0)
    st.raiz.update()
    # arrastar a parte 1 ate em cima da parte 3
    q1, q3 = tela.linhas[0][1], tela.linhas[2][1]
    tela._pegou(partes[0])
    tela._arrastou(type("E", (), {"y_root": q3.winfo_rooty() + 5})())
    tela._soltou()
    assert tela.partes.index(partes[0]) == 2 and tela.linhas[2][1] is q1
    tela.jan.destroy()
    assert not erros, erros


def test_tarefa_de_juntar_oferece_transcrever(studio, tmp_path):  # noqa: F811
    import sys

    from interface.tela_tarefa import TelaTarefa

    st, registro, erros = studio
    saida = tmp_path / "live.mp4"
    t = TelaTarefa(st, [sys.executable, "-c", "print('ok')", "-m", "videos_longos.juntar", str(saida), "a.mp4",
                        "b.mp4"], "Juntar vídeos", {}, ".")  # fmt: skip
    assert _esperar(st, lambda: "pronto" in t.lbl.cget("text"), 8)
    assert [b.cget("text") for b in t.botoes_fim.winfo_children()] == ["Transcrever e analisar agora", "Abrir a pasta"]
    t.jan.pedir_fechar()
    assert not erros, erros


def test_parar_a_tarefa_nao_vira_erro(studio):  # noqa: F811
    """1.16.0 (issue #29): clicar em Parar mostrava "deu erro" e o botao de reportar bug."""
    import sys

    from interface.tela_tarefa import TelaTarefa

    st, registro, erros = studio
    t = TelaTarefa(st, [sys.executable, "-c", "import time; print('[1/8] Versão leve  5.0%', flush=True); "
                        "time.sleep(60)"], "Transcrever", {}, ".")  # fmt: skip
    assert _esperar(st, lambda: "5.0%" in t.texto.get("1.0", "end"), 8)
    t.btn_parar.invoke()
    assert _esperar(st, lambda: "parado" in t.lbl.cget("text"), 8)
    assert "erro" not in t.lbl.cget("text")
    assert "Reportar bug" not in [b.cget("text") for b in t.botoes_fim.winfo_children()]
    t.jan.pedir_fechar()
    assert not erros, erros
