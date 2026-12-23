# ARRUMAR AS DESCRICOES dos videos antigos (canal/corrigir.py) e os links entre os episodios (publicacao/ligacoes.py), contra o
# Google de mentira: so a descricao muda, so nos marcados, com o texto de antes guardado para desfazer.
import json
from datetime import UTC, datetime, timedelta

import pytest
from google_de_mentira import SEGREDO, GoogleDeMentira, video

from canal import api, cofre, corrigir, guarda, hoje, login, videos
from interface_web import acoes
from interface_web import canal as tela
from nucleo import comum
from publicacao import fila, ligacoes, series

RUIM = "Mais um episodio da série!\n\nIncrevam-se no canal.\nMe sigão: https://exemplo.com/voce\n\n0:00 Começo"
A, B, C = "aaaaaaaaaa1", "bbbbbbbbbb2", "cccccccccc3"


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(cofre, "DADOS_APP", tmp_path / "app")
    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path / "trabalho")
    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "configuracoes")
    monkeypatch.setattr(acoes, "_tarefas", {})
    ajustes = {}
    monkeypatch.setattr(ligacoes, "ler_ajustes", lambda: ajustes)
    monkeypatch.setattr(ligacoes, "salvar_ajustes", ajustes.update)
    s = GoogleDeMentira()
    s.ligar(monkeypatch)
    arq = tmp_path / "client.json"
    arq.write_text(json.dumps({"installed": {"client_id": "1.apps.googleusercontent.com", "client_secret": SEGREDO}}))
    login.guardar_credencial(arq)
    login.entrar(publicar=True, abrir=s.navegador())
    s.videos = {A: video(A, "Episódio 1", snippet={"description": RUIM, "defaultLanguage": "pt-BR"}),
                B: video(B, "Episódio 2", snippet={"description": "Tudo certo aqui.\n\nInscrevam-se!"}),
                C: video(C, "Live", snippet={"description": "Assistir essa live deve ser uma tortura."})}  # fmt: skip
    lidos = [{"codigo": c, "titulo": v["snippet"]["title"], "descricao": v["snippet"]["description"], "formato": "longo"}
             for c, v in s.videos.items()]  # fmt: skip
    api.pasta_dados().mkdir(parents=True, exist_ok=True)
    comum.gravar_json(
        api.pasta_dados() / videos.ARQUIVO, {"videos": lidos, "atualizado_em": datetime.now(UTC).isoformat()}
    )
    monkeypatch.setattr(videos, "guardados", lambda: comum.ler_json(api.pasta_dados() / videos.ARQUIVO, {"videos": []}))
    s.pedidos.clear()
    yield s
    s.fechar()


def _episodio(n, codigo, status="publicado", serie="Mina Azul"):
    i = fila.novo_item("longo", "p", "x.mp4", f"Ep {n}", "2026-12-01T18:00:00-03:00", serie={"nome": serie, "episodio": n},
                       link=f"https://youtu.be/{codigo}")  # fmt: skip
    i["status"] = status
    return i


def test_lista_so_o_que_tem_o_que_arrumar(g):
    fila.adicionar([_episodio(1, A), _episodio(2, B)])
    r = {p["codigo"]: p for p in corrigir.propostas()}
    assert set(r) == {A, C}
    assert {"de": "Increvam-se", "para": "Inscrevam-se"} in r[A]["trocas"] and r[A]["proximo"].endswith(B)
    assert not any("voce" in t["de"] for t in r[A]["trocas"])  # endereco nao e texto
    assert "tortura" in r[C]["aviso"] and not r[C]["trocas"]
    assert any(i["codigo"] == "descricoes" for i in hoje._descricoes())
    corrigir.dispensar([A, C])
    assert not corrigir.propostas() and not hoje._descricoes()


def test_proximo_so_entra_depois_de_ir_ao_ar(g):
    fila.adicionar([_episodio(1, A), _episodio(2, B, "agendado")])
    assert {p["codigo"]: p["proximo"] for p in corrigir.propostas()}[A] == ""


def test_muda_so_a_descricao_e_desfaz(g):
    fila.adicionar([_episodio(1, A), _episodio(2, B)])
    antes = json.loads(json.dumps(g.videos[A]))
    r = corrigir.aplicar([A], avisar=lambda t: None)
    assert r == {"feitos": [A], "iguais": 0, "erros": []}
    depois = g.videos[A]
    novo = depois["snippet"]["description"]
    assert (
        "Inscrevam-se" in novo and "Me sigam: https://exemplo.com/voce" in novo and f"{ligacoes.PROXIMO} (#2)" in novo
    )
    assert novo.index("Próximo") < novo.index("Inscrevam-se") and "0:00 Começo" in novo
    for campo in ("title", "tags", "categoryId", "defaultLanguage"):
        assert depois["snippet"][campo] == antes["snippet"][campo]
    assert depois["status"] == antes["status"]
    mudou = [p for p in g.pedidos if p[0] == "PUT"]
    assert len(mudou) == 1 and mudou[0][2]["part"] == "snippet"
    assert A not in {p["codigo"] for p in corrigir.propostas()}
    assert corrigir.aplicar([A], avisar=lambda t: None)["iguais"] == 1  # nao manda de novo
    corrigir.desfazer(A)
    assert g.videos[A]["snippet"]["description"] == RUIM
    assert A not in {p["codigo"] for p in corrigir.propostas()}  # quem desfez nao quer ver de novo
    with pytest.raises(ValueError, match="texto de antes"):
        corrigir.desfazer(A)


def test_o_dono_mudou_no_youtube_nada_se_perde(g):
    g.videos[A]["snippet"]["description"] = "Texto novo do dono. Increvam-se!"  # depois da leitura
    corrigir.aplicar([A], avisar=lambda t: None)
    assert g.videos[A]["snippet"]["description"] == "Texto novo do dono. Inscrevam-se!"
    g.videos[A]["snippet"]["description"] = "Outro texto"
    with pytest.raises(ValueError, match="mudou no canal"):
        corrigir.desfazer(A)
    assert g.videos[A]["snippet"]["description"] == "Outro texto"


def test_video_que_sumiu_e_cota_no_fim(g):
    r = corrigir.aplicar(["zzzzzzzzzz9", A], avisar=lambda t: None)
    assert r["feitos"] == [A] and len(r["erros"]) == 1
    g.videos[A]["snippet"]["description"] = RUIM
    g.falhas.append(("videos", 403, g._erro(403, "quotaExceeded")))
    r = corrigir.aplicar([A, B], avisar=lambda t: None)
    assert not r["feitos"] and len(r["erros"]) == 1  # parou no primeiro


def test_texto_de_antes_vence_e_sai_com_o_canal(g):
    corrigir.aplicar([A], avisar=lambda t: None)
    corrigir.limpar_vencidos(datetime.now(UTC) + timedelta(days=29))
    assert corrigir.ler()["feitas"]
    corrigir.limpar_vencidos(datetime.now(UTC) + timedelta(days=31))
    assert not corrigir.ler()["feitas"]
    guarda.apagar_tudo()
    assert not (api.pasta_dados() / corrigir.ARQUIVO).exists()


def test_pelas_telas_e_pelo_claude(g, monkeypatch):
    r = acoes.executar("canal_correcoes", {})
    assert r["pode"] and len(r["itens"]) == 2 and not r["rodando"]
    chamou = []
    monkeypatch.setattr(tela, "rodar_script", lambda m, *a: chamou.append((m, a)) or type("T", (), {"id": "t1"}))
    assert acoes.executar("canal_corrigir", {"fazer": "aplicar", "codigos": [A]})["tarefa"] == "t1"
    assert chamou[0][0] == "canal.corrigir" and json.loads(open(chamou[0][1][0], encoding="utf-8").read()) == [A]
    assert "Marque" in acoes.executar("canal_corrigir", {"fazer": "aplicar"})["aviso"]
    r = acoes.executar("canal_corrigir", {"fazer": "pedir", "codigos": [A, C], "so_arquivo": True})
    texto = open(r["pedido"], encoding="utf-8").read()
    assert r["quantos"] == 1 and "Troque “Increvam-se” por “Inscrevam-se”" in texto and C not in texto
    assert not [p for p in g.pedidos if p[0] == "PUT"]


# ------------------------------------------------------------------ os links no rascunho
def test_episodio_novo_ja_sai_com_o_anterior_e_a_playlist(g):
    fila.adicionar([_episodio(3, C)])
    ligacoes.lembrar_playlist("Mina Azul", "PLmina")
    item = fila.novo_item(
        "longo", "p", "x.mp4", "A volta", "2099-01-05T18:00:00-03:00", descricao="Resumo.\n\n0:00 Começo"
    )
    series.aplicar(item, {"nome": "Mina Azul", "episodio": 4, "dia": None, "playlist": "Mina Azul"})
    assert item["descricao"] == (f"Resumo.\n\n{ligacoes.ANTERIOR} (#3): https://youtu.be/{C}\n"
                                 f"{ligacoes.SERIE}: https://www.youtube.com/playlist?list=PLmina\n\n0:00 Começo")  # fmt: skip
    series.aplicar(item, {"nome": "Mina Azul", "episodio": 9, "dia": None, "playlist": "Mina Azul"})
    assert "anterior" not in item["descricao"] and item["descricao"].count("playlist?list") == 1
    series.aplicar(item, None)
    assert item["descricao"] == "Resumo.\n\n0:00 Começo"


def test_rascunho_sem_serie_fica_igual(g):
    item = fila.novo_item("longo", "p", "x.mp4", "A", "2099-01-05T18:00:00-03:00", descricao="Um.\n\nDois.\n")
    series.aplicar(item, None)
    assert item["descricao"] == "Um.\n\nDois.\n"
