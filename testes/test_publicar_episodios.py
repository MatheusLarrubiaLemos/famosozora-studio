# Testes da Fase 4 do separador de episodios: publicar uma live separada em varios episodios. Um rascunho por
# episodio gerado e nao publicado (um por dia, numeros de serie seguidos), o projeto.json com
# "episodios_publicados" (e o "episodio_publicado" antigo lido como o do episodio unico), o link de cada Short
# apontando para o episodio que tem o trecho dele, e o "Ep 2 de 4" nas listas.
import json

import pytest
from conftest import PASTA_TRABALHO

from nucleo import comum
from nucleo.comum import CANAL_URL, LINK_DO_LONGO
from publicacao import fila, pacote, rascunhos, series
from publicacao.horario import em_brasilia


@pytest.fixture
def ajustes(monkeypatch):
    dados = {}
    monkeypatch.setattr(series, "ler_ajustes", lambda: json.loads(json.dumps(dados)))
    monkeypatch.setattr(series, "salvar_ajustes", lambda mudancas: dados.update(mudancas))
    monkeypatch.setattr(fila, "horarios_de_shorts", lambda: [])
    monkeypatch.setattr(comum, "PASTA_SHORTS", PASTA_TRABALHO / "shorts")
    return dados


EPISODIOS = [{"inicio": 0, "id": "aaaa", "titulo": "A chegada", "descricao": "Primeiro dia", "tags": ["um"],
              "titulo_en": "Arrival"},
             {"inicio": 300, "id": "bbbb", "titulo": "O chefe"},
             {"inicio": 600, "id": "cccc"}]  # fmt: skip


def _live(nome: str, gerados=(1, 2, 3), serie=False, projeto=None):
    """Live de 900 s separada em 3 episodios (0-300, 300-600, 600-900), com 2 Shorts (um no ep 1, um no ep 3)."""
    p = PASTA_TRABALHO / "shorts" / nome
    (p / "prontos").mkdir(parents=True, exist_ok=True)
    (p / "projeto.json").write_text(json.dumps({"duracao": 900, **(projeto or {})}), encoding="utf-8")
    edicao = {"versao": 3, "titulo": "A live", "titulo_en": "The whole live", "episodios": EPISODIOS,
              "serie": serie}  # fmt: skip
    (p / "edicao.json").write_text(json.dumps(edicao), encoding="utf-8")
    cortes = {"versao": 3, "cortes": [{"inicio": "00:01:00", "fim": "00:01:40"}, {"inicio": "00:11:00",
                                                                                  "fim": "00:11:40"}]}  # fmt: skip
    (p / "cortes.json").write_text(json.dumps(cortes), encoding="utf-8")
    shorts = []
    for n in (1, 2):
        (p / "prontos" / f"0{n} - S{n}.mp4").write_bytes(b"x")
        textos = {"youtube": {"titulo": f"S{n}", "descricao": "Veja: {link}", "tags": []}}
        shorts.append({"n": n, "arquivo": f"0{n} - S{n}.mp4", "textos": textos, "postado": {}})
    (p / "prontos" / "publicacao.json").write_text(json.dumps({"shorts": shorts}), encoding="utf-8")
    for k, ep in enumerate(EPISODIOS, 1):
        if k not in gerados:
            continue
        pasta = p / "episodio" / f"ep{k}"
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / f"Ep{k}.mp4").write_bytes(b"x")
        fim = EPISODIOS[k]["inicio"] if k < 3 else 900
        caps = [{"inicio": t, "titulo": f"cap {t}"} for t in (0, 60, 120)]
        (pasta / "episodio.json").write_text(json.dumps({"arquivo": f"Ep{k}.mp4", "id": ep["id"], "inicio": ep["inicio"],
                                                         "fim": fim, "capitulos": caps}), encoding="utf-8")  # fmt: skip
    return {"pasta": p, "nome": nome}


def test_um_rascunho_por_episodio_um_por_dia(ajustes):
    info = _live("tres eps", gerados=(1, 3))
    itens, avisos = rascunhos.rascunhos_de_longos(info)
    assert [i["episodio"] for i in itens] == [{"id": "aaaa", "numero": 1, "total": 3},
                                              {"id": "cccc", "numero": 3, "total": 3}]  # fmt: skip
    assert avisos == []
    assert itens[0]["titulo"] == "A chegada" and itens[0]["tags"] == ["um"] and itens[0]["titulo_en"] == "Arrival"
    assert itens[0]["descricao"].startswith("Primeiro dia") and "1:00 cap 60" in itens[0]["descricao"]
    assert itens[1]["titulo"] == "A live (parte 3)" and itens[1]["titulo_en"] == ""  # o ingles da live inteira nao
    assert itens[1]["video"].endswith("Ep3.mp4")
    d0, d1 = em_brasilia(itens[0]["horario"]), em_brasilia(itens[1]["horario"])
    assert (d1 - d0).days == 1  # um por dia
    assert fila.titulo_na_lista(itens[1]) == "Ep 3 de 3 · A live (parte 3)"
    # um ja na fila: nao vem de novo, e o proximo sai depois dele
    fila.adicionar([itens[0]])
    de_novo, _ = rascunhos.rascunhos_de_longos(info)
    assert [i["episodio"]["numero"] for i in de_novo] == [3]
    assert em_brasilia(de_novo[0]["horario"]) > d0


def test_serie_com_numeros_seguidos(ajustes):
    ajustes["series"] = {"Hytale": {"episodio": 6, "dia": None, "hora": "18:00", "playlist": "Hytale"}}
    ajustes["ultima_serie"] = "Hytale"
    info = _live("serie", serie=True)
    itens, _ = rascunhos.rascunhos_de_longos(info)
    assert [i["titulo"] for i in itens] == ["A chegada - Hytale - Ep. 7", "O chefe - Hytale - Ep. 8",
                                            "A live (parte 3) - Hytale - Ep. 9"]  # fmt: skip
    assert all(i["playlist"] == "Hytale" for i in itens)


def test_publicado_e_migracao(ajustes):
    info = _live("publicado")
    pasta = info["pasta"]
    itens, _ = rascunhos.rascunhos_de_longos(info)
    rascunhos.marcar_no_projeto({**itens[1], "link": "https://youtu.be/EP2"})
    projeto = json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))
    assert projeto["episodios_publicados"]["bbbb"]["link"] == "https://youtu.be/EP2"
    assert "episodio_publicado" not in projeto and not projeto.get("link_video_completo")  # so o ep 1 vira o link
    restantes, _ = rascunhos.rascunhos_de_longos(info)
    assert [i["episodio"]["numero"] for i in restantes] == [1, 3]
    # formato antigo (um episodio so): vira o do primeiro episodio
    antigo = {"episodio_publicado": {"horario": "2026-12-17T18:00-03:00", "link": "https://youtu.be/X"}}
    assert rascunhos.publicados(antigo, [{"id": "ep1"}]) == {"ep1": antigo["episodio_publicado"]}
    assert rascunhos.publicados(antigo, [{"id": "a"}, {"id": "b"}]) == {}  # dividida depois: nao conta
    assert rascunhos.publicados({"episodios_publicados": {"z": {"link": "y"}}, **antigo}, [{"id": "ep1"}]) == {
        "z": {"link": "y"}}  # fmt: skip


def test_link_de_cada_short_e_o_do_episodio_dele(ajustes):
    info = _live("links", projeto={"episodios_publicados": {"aaaa": {"horario": "x", "link": "https://youtu.be/EP1"}}})
    pasta = info["pasta"]
    assert rascunhos.episodio_do_short(pasta, 1)["id"] == "aaaa"
    assert rascunhos.episodio_do_short(pasta, 2)["id"] == "cccc"
    assert rascunhos.link_dos_shorts(pasta, 1) == "https://youtu.be/EP1"  # o ep 1 ja esta no ar
    assert rascunhos.link_dos_shorts(pasta, 2) == LINK_DO_LONGO  # o ep 3 foi gerado e ainda vai sair
    longos, _ = rascunhos.rascunhos_de_longos(info)
    assert [i["episodio"]["numero"] for i in longos] == [2, 3]
    depois_de = {i["episodio"]["id"]: i["horario"] for i in longos}
    shorts = rascunhos.rascunhos_de_shorts(info, [1, 2], referencia=longos[0]["horario"], depois_de=depois_de)
    s1, s2 = shorts
    assert "https://youtu.be/EP1" in s1["descricao"] and s1["episodio_do_longo"] == "aaaa"
    assert LINK_DO_LONGO in s2["descricao"] and s2["episodio_do_longo"] == "cccc"
    assert em_brasilia(s2["horario"]) > em_brasilia(longos[1]["horario"])  # depois do episodio dele
    # no Confirmar: o Short do ep 3 fica ligado ao item do ep 3 (nao ao do ep 2, que e da mesma live)
    todos = longos + shorts
    assert rascunhos.ligar_links_dos_shorts(todos) == [s2] and s2["link_do_longo"] == longos[1]["id"]
    texto = pacote.texto_pedido([{**i, "pacote": "p"} for i in todos])
    assert "(Ep 3 de 3 da mesma live)" in texto and "pelo link do VÍDEO 2" in texto
    # sem o episodio junto: o link dele, se ja tiver; senao o do canal
    sozinho = rascunhos.rascunhos_de_shorts(info, [2])[0]
    rascunhos.ligar_links_dos_shorts([sozinho])
    assert CANAL_URL in sozinho["descricao"] and LINK_DO_LONGO not in sozinho["descricao"]


def test_mudou_depois_de_gerar_avisa(ajustes):
    info = _live("mudou")
    edicao = json.loads((info["pasta"] / "edicao.json").read_text(encoding="utf-8"))
    edicao["episodios"][1]["inicio"] = 320  # a divisa entre o 1 e o 2 andou depois de gerar
    (info["pasta"] / "edicao.json").write_text(json.dumps(edicao), encoding="utf-8")
    itens, avisos = rascunhos.rascunhos_de_longos(info)
    assert [i["episodio"]["numero"] for i in itens] == [3]
    assert len(avisos) == 2 and "gere de novo" in avisos[0]


def test_passo_da_live_com_varios_episodios(ajustes):
    from nucleo import etapas
    from nucleo.projetos import info_projeto

    info = _live("passo", projeto={"episodios_publicados": {"aaaa": {"horario": "x"}}})
    (info["pasta"] / "transcricao.json").write_text("{}", encoding="utf-8")
    etapas.limpar_cache()
    i = info_projeto(info["pasta"])
    assert i["proximo_longo"] == "publicar" and "3 de 3 episódios gerados, 1 agendados" in i["passo_longo"]
