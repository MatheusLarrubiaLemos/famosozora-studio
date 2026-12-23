# Testes do "Video relacionado" dos Shorts (publicacao/relacionado.py): o pedido de publicacao manda escolher o video
# longo so quando ele ja esta no ar, os outros Shorts viram pendencia (inclusive os antigos), o pedido curto leva so os
# que voce marcou e o que o Claude anota (feito, falta) volta para a lista. Nada aqui abre o Claude nem o navegador.
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from nucleo.comum import CANAL_URL, gravar_json
from publicacao import claude_pc, fila, pacote, rascunhos, relacionado
from publicacao.horario import BRASILIA, iso
from videos_longos import serie_melhores  # noqa: F401 (guarda a pasta dos projetos ao abrir: tem que ser antes da troca)

HOJE = datetime(2026, 12, 22, 15, 0, tzinfo=BRASILIA)
LONGO = "https://youtu.be/longo000001"


def _dia(d, hora=12):
    return iso(HOJE.replace(hour=hora) + timedelta(days=d))


@pytest.fixture
def canal(tmp_path, monkeypatch):
    """Uma pasta de trabalho so deste teste, com o relogio parado em 22/12/2026 as 15:00."""
    from nucleo import comum

    monkeypatch.setattr(comum, "PASTA_SHORTS", tmp_path / "shorts")
    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "configuracoes")
    monkeypatch.setattr(pacote, "PASTA_PUBLICAR", tmp_path / "publicar")
    monkeypatch.setattr(fila, "agora", lambda: HOJE)
    monkeypatch.setattr(relacionado, "agora", lambda: HOJE)
    (tmp_path / "shorts").mkdir()
    return tmp_path


def _projeto(canal, nome, projeto=None, shorts=(), cortes=None):
    """shorts: [(titulo, link no YouTube, horario)]; link None = ainda nao foi publicado."""
    pasta = canal / "shorts" / nome
    (pasta / "prontos").mkdir(parents=True)
    gravar_json(pasta / "projeto.json", {"duracao": 3600, **(projeto or {})})
    if cortes:
        gravar_json(pasta / "cortes.json", {"cortes": cortes})
    lista = []
    for n, (titulo, link, horario) in enumerate(shorts, 1):
        (pasta / "prontos" / f"{n:02d}.mp4").write_bytes(b"x")
        lista.append({"n": n, "arquivo": f"{n:02d}.mp4", "postado": {"youtube": link is not None},
                      "link_youtube": link or "", "agendado_para": horario,
                      "textos": {"youtube": {"titulo": titulo, "descricao": "▶ Vídeo completo: {link}", "tags": []}}})  # fmt: skip
    gravar_json(pasta / "prontos" / "publicacao.json", {"shorts": lista})
    return pasta


def _short(projeto, n, titulo, horario, **extra):
    return fila.novo_item("short", projeto, Path(f"{n:02d}.mp4"), titulo, horario, n=n, **extra)


def _longo(projeto, titulo, horario, **extra):
    return fila.novo_item("longo", projeto, Path("ep.mp4"), titulo, horario, **extra)


def _chaves(lista, estado=None):
    return [p["chave"] for p in lista if estado is None or p["estado"] == estado]


# ------------------------------------------------------------------ o codigo do video
@pytest.mark.parametrize("link", ["https://youtu.be/abc_DEF-123", "https://www.youtube.com/watch?v=abc_DEF-123&t=5s",
                                  "https://youtube.com/shorts/abc_DEF-123?feature=share",
                                  "https://www.youtube.com/live/abc_DEF-123",
                                  "https://studio.youtube.com/video/abc_DEF-123/edit"])  # fmt: skip
def test_codigo_do_video(link):
    assert relacionado.codigo_do_video(link) == "abc_DEF-123"


@pytest.mark.parametrize("link", ["", None, CANAL_URL, "https://youtu.be/CODIGO", "https://youtu.be/abc_DEF-1234"])
def test_link_que_nao_e_de_video(link):
    assert relacionado.codigo_do_video(link) == ""


# ------------------------------------------------------------------ o pedido de publicacao
def test_pedido_manda_ligar_so_quando_o_longo_ja_esta_no_ar(canal, monkeypatch):
    _projeto(canal, "live no ar", {"link_video_completo": LONGO})
    _projeto(canal, "live que vai sair", {"link_video_completo": "https://youtu.be/longo000002"})
    fila.adicionar([_longo("live no ar", "A base gigante", _dia(-3), status="publicado", link=LONGO),
                    _longo("live que vai sair", "O castelo", _dia(2), status="agendado",
                           link="https://youtu.be/longo000002")])  # fmt: skip
    itens = [_short("live no ar", 1, "Caí da base", _dia(1)), _short("live que vai sair", 1, "Caí do castelo", _dia(3))]
    for i in itens:
        i["pacote"] = f"pacote {i['projeto']}"
    pedido = pacote.texto_pedido(itens)
    assert f"Vídeo relacionado: A base gigante · {LONGO}" in pedido
    assert "O castelo" not in pedido  # ainda nao esta no ar: vira pendencia
    assert '"relacionado": "feito"' in pedido and "NÃO escolha outro no lugar" in pedido
    assert "8. Em Visibilidade, escolha AGENDAR" in pedido and "9. Quando terminar o vídeo" in pedido


def test_pedido_sem_nada_para_ligar_nao_fala_do_campo(canal):
    _projeto(canal, "live sem longo")
    item = {**_short("live sem longo", 1, "Um", _dia(1)), "pacote": "p"}
    pedido = pacote.texto_pedido([item])
    assert "relacionado" not in pedido.lower() and "7. Em Visibilidade, escolha AGENDAR" in pedido


def test_short_que_sai_junto_com_o_longo_fica_para_depois(canal):
    pasta = _projeto(canal, "tudo junto")
    (pasta / "episodio").mkdir()
    (pasta / "episodio" / "Ep.mp4").write_bytes(b"x")
    gravar_json(pasta / "episodio" / "episodio.json", {"arquivo": "Ep.mp4"})
    longo = _longo("tudo junto", "O episódio", _dia(1, 18))
    short = _short("tudo junto", 1, "Um", _dia(2), descricao="Veja: {link}".replace("{link}", rascunhos.LINK_DO_LONGO))
    frase = relacionado.frase_da_revisao(short, relacionado.Contexto([longo, short]))
    assert "tela Publicação lembra" in frase
    rascunhos.ligar_links_dos_shorts([longo, short])
    for i in (longo, short):
        i["pacote"] = "p"
    assert "Vídeo relacionado" not in pacote.texto_pedido([longo, short])


def test_dados_do_pacote_levam_o_video_relacionado(canal, monkeypatch):
    from nucleo import miniatura

    monkeypatch.setattr(miniatura, "tirar_quadro", lambda *a, **k: None)
    pasta = _projeto(canal, "live", {"link_video_completo": LONGO}, [("Um", None, "")])
    item = fila.novo_item("short", "live", pasta / "prontos" / "01.mp4", "Um", _dia(1), n=1)
    destino = pacote.montar_pacote(item)
    assert f"VÍDEO RELACIONADO:\n{LONGO}" in (destino / "dados.txt").read_text(encoding="utf-8")
    assert json.loads((destino / "dados.json").read_text(encoding="utf-8"))["video_relacionado"] == LONGO


# ------------------------------------------------------------------ as pendencias
def test_pendencias_da_fila_e_dos_antigos(canal):
    _projeto(canal, "antiga", {"link_video_completo": LONGO},
             [("Antigo um", "https://youtu.be/short000001", _dia(-60)), ("Não publicado", None, "")])  # fmt: skip
    _projeto(canal, "nova", {"link_video_completo": "https://youtu.be/longo000002"},
             [("Novo", "https://youtu.be/short000002", _dia(3))])  # fmt: skip
    _projeto(canal, "sem longo", {}, [("Sozinho", "https://youtu.be/short000003", _dia(-5))])
    fila.adicionar([_longo("nova", "Longo novo", _dia(1, 18), status="agendado", link="https://youtu.be/longo000002"),
                    _short("nova", 1, "Novo", _dia(3), status="agendado", link="https://youtu.be/short000002"),
                    _short("nova", 2, "Ainda na fila", _dia(4))])  # fmt: skip
    lista = relacionado.pendencias()
    assert _chaves(lista) == ["short000001", "short000002", "short000003"]  # sem repetir o que esta nos dois lugares
    assert [p["estado"] for p in lista] == [relacionado.NO_AR, relacionado.VAI_SAIR, relacionado.SEM_LONGO]
    assert (
        lista[1]["espera"] == "o vídeo longo entra no ar qua 23/12 às 18:00" and lista[1]["alvo_titulo"] == "Longo novo"
    )
    depois = relacionado.pendencias(HOJE + timedelta(days=2))  # o longo entrou no ar: agora da
    assert _chaves(depois, relacionado.NO_AR) == ["short000002", "short000001"]  # o mais novo primeiro


def test_projeto_excluido_usa_o_link_da_descricao(canal):
    fila.adicionar([_short("projeto que sumiu", 1, "Um", _dia(-9), status="publicado", link="https://youtu.be/short000001",
                           descricao=f"Olha\n▶ Vídeo completo: {LONGO}")])  # fmt: skip
    assert [(p["estado"], p["alvo"]) for p in relacionado.pendencias()] == [(relacionado.NO_AR, LONGO)]


def test_short_da_serie_leva_para_o_video_completo_dela(canal):
    serie = canal / "shorts" / "Melhores momentos - Hytale"
    serie.mkdir()
    gravar_json(serie / "projeto.json",
                {"episodios_publicados": {"completo": {"link": LONGO, "horario": _dia(-1)}}})  # fmt: skip
    gravar_json(serie / "melhores.json", {"videos": [{"id": "completo", "eps": [4]}]})
    corte = {"inicio": 1, "fim": 9, "titulo": "Da série", "video_relacionado": serie.name}
    _projeto(canal, "hytale 04", {"serie": {"nome": "Hytale", "episodio": 4},
                                  "link_video_completo": "https://youtu.be/longo000009"},
             [("Da série", "https://youtu.be/short000001", _dia(0))], [corte])  # fmt: skip
    assert [p["alvo"] for p in relacionado.pendencias()] == [LONGO]


def test_claude_ligou_na_hora_de_agendar(canal):
    _projeto(canal, "live", {"link_video_completo": LONGO})
    pacotes = {}
    for n, resposta in enumerate(("feito", "falta", None), 1):
        pacotes[n] = canal / f"pacote {n}"
        pacotes[n].mkdir()
        dados = {"status": "agendado", "link": f"https://youtu.be/short00000{n}"}
        gravar_json(pacotes[n] / "resultado.json", {**dados, "relacionado": resposta} if resposta else dados)
    fila.adicionar(
        [_short("live", n, f"Short {n}", _dia(n), status="enviando", pacote=str(p)) for n, p in pacotes.items()]
    )
    assert len(fila.conferir()) == 3
    assert _chaves(relacionado.pendencias()) == ["short000003", "short000002"]  # o 1 ja esta ligado
    fila.apagar_tudo()
    assert relacionado.ler()["shorts"]["short000001"]["situacao"] == "feito"  # nao depende da fila


# ------------------------------------------------------------------ o pedido curto
@pytest.fixture
def tres_antigos(canal, monkeypatch):
    """Tres Shorts antigos com o longo no ar. O Claude Code e "achado", mas abrir so anota."""
    abertos = []
    monkeypatch.setattr(claude_pc, "modo_efetivo", lambda: "claude_code")
    monkeypatch.setattr(claude_pc, "achar_claude_code", lambda: "claude")
    monkeypatch.setattr(claude_pc, "abrir_claude_code", lambda claude, pedido: abertos.append(pedido))
    _projeto(canal, "antiga", {"link_video_completo": LONGO},
             [(f"Antigo {n}", f"https://youtu.be/short00000{n}", _dia(-n)) for n in (1, 2, 3)])  # fmt: skip
    return abertos


def test_pedido_leva_so_os_marcados(canal, tres_antigos):
    r = relacionado.mandar(["short000001", "short000003", "nao existe"])
    assert r["quantos"] == 2 and tres_antigos == [r["pedido"]]
    texto = r["pedido"].read_text(encoding="utf-8")
    assert "Antigo 1" in texto and "Antigo 3" in texto and "Antigo 2" not in texto
    assert "https://studio.youtube.com/video/short000003/edit" in texto and "MUDE SÓ ESSE CAMPO" in texto
    assert [bool(p["pedido_em"]) for p in relacionado.pendencias()] == [True, False, True]


def test_ler_o_que_o_claude_anotou(canal, tres_antigos):
    relacionado.mandar(["short000001", "short000002", "short000003"])
    resultado = Path(relacionado.ler()["pedidos"][0]["resultado"])
    assert relacionado.ler_resultados() == {"feitos": 0, "faltas": 0}  # ainda nao gravou nada
    gravar_json(resultado, {"shorts": [{"id": "short000001", "situacao": "feito"}]})
    assert relacionado.ler_resultados() == {"feitos": 1, "faltas": 0}
    gravar_json(resultado, {"shorts": [{"id": "short000001", "situacao": "feito"},
                                       {"id": "short000002", "situacao": "falta", "motivo": "o campo não apareceu"}]})  # fmt: skip
    assert relacionado.ler_resultados() == {"feitos": 0, "faltas": 1}
    pend = {p["chave"]: p for p in relacionado.pendencias()}
    assert set(pend) == {"short000002", "short000003"}
    assert pend["short000002"]["motivo"] == "o campo não apareceu" and not pend["short000002"]["pedido_em"]
    assert pend["short000003"]["pedido_em"]  # ainda com o Claude
    relacionado.ler_resultados(HOJE + timedelta(days=4))  # ninguem respondeu: volta para a lista
    assert not relacionado.ler()["pedidos"] and not relacionado.pendencias()[0]["pedido_em"]


def test_nao_pede_o_que_ainda_nao_pode(canal, tres_antigos):
    _projeto(canal, "sem longo", {}, [("Sozinho", "https://youtu.be/short000009", _dia(-1))])
    with pytest.raises(ValueError, match="precisa estar no ar"):
        relacionado.mandar(["short000009"])
    assert not tres_antigos and not relacionado.ler()["pedidos"]
    relacionado.anotar(["short000009"], alvo="https://youtu.be/longo000007")  # voce escolheu o video
    assert relacionado.mandar(["short000009"])["quantos"] == 1


def test_sem_o_claude_nada_fica_anotado(canal, tres_antigos, monkeypatch):
    monkeypatch.setattr(claude_pc, "achar_claude_code", lambda: None)
    with pytest.raises(RuntimeError, match="Não achei o Claude Code"):
        relacionado.mandar(["short000001"])
    assert not relacionado.ler()["pedidos"] and not relacionado.pendencias()[0]["pedido_em"]


def test_arquivo_estragado_guarda_uma_copia(canal):
    relacionado.anotar(["short000001"], situacao="feito")
    relacionado.arquivo().write_text("{ quebrado", encoding="utf-8")
    assert relacionado.ler()["shorts"] == {}
    assert (canal / "configuracoes" / "videos_relacionados.estragado.json").exists()


# ------------------------------------------------------------------ a tela e a ponte
def test_botoes_da_tela(canal, tres_antigos):
    from interface_web import acoes, paginas

    r = acoes.executar("relacionados", {})
    assert r["ok"] and (r["prontos"], r["esperando"], r["sem_longo"]) == (3, 0, 0)
    assert r["itens"][0]["situacao"] == "já dá para ligar" and r["itens"][0]["pode"]
    assert acoes.executar("relacionado_feito", {"chaves": ["short000001"]})["ok"]
    assert acoes.executar("relacionado_dispensar", {"chaves": ["short000002"]})["ok"]
    assert [i["chave"] for i in paginas.relacionados_da_tela()["itens"]] == ["short000003"]
    r = acoes.executar("relacionado_alvo", {"chaves": ["short000003"], "link": "https://exemplo.com"})
    assert not r["ok"] and "não é de um vídeo do YouTube" in r["aviso"]
    assert not acoes.executar("relacionado_pedir", {"chaves": []})["ok"]  # sem marcar nenhum, nao pede
    assert acoes.executar("relacionado_pedir", {"chaves": ["short000003"]})["quantos"] == 1 and len(tres_antigos) == 1
    assert paginas.relacionados_da_tela()["itens"][0]["situacao"].startswith("com o Claude desde ter 22/12")


def test_ponte_so_grava_o_pedido(canal, tres_antigos):
    from interface_web import automacao

    r = automacao.executar("relacionado_pedir", {"chaves": ["short000001"]})
    assert r["ok"] and r["quantos"] == 1 and "pedido_relacionado_" in r["pedido"] and not tres_antigos


def test_revisao_diz_para_onde_o_short_vai_levar(canal):
    from interface_web import paginas

    _projeto(canal, "live", {"link_video_completo": LONGO})
    fila.adicionar([_longo("live", "A base gigante", _dia(-3), status="publicado", link=LONGO)])
    tela = paginas.abrir_revisao([_short("live", 1, "Um", _dia(1))])
    assert (
        tela["itens"][0]["relacionado"] == "Vídeo relacionado: ao agendar, o Claude liga este Short a “A base gigante”."
    )
    paginas.fechar_revisao(tela["id"])


def test_a_tela_tem_a_janela_e_a_faixa():
    web = Path(__file__).resolve().parent.parent / "app" / "interface_web" / "web"
    assert "async relacionados(" in (web / "janelas.js").read_text(encoding="utf-8")
    telas = (web / "telas.js").read_text(encoding="utf-8")
    assert "app.janelas.relacionados(this)" in telas and 'api("relacionados"' in telas
