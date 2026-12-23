# Testes da janela "A escolha dos Shorts" (interface_web/escolha.py): os trechos avaliados em portugues, a troca de um Short
# por outro trecho (ou so mais um), as recusas na hora, a nota das sugestoes da serie e o que a lista de projetos mostra.
# O Claude e a geracao do video sao de mentira.
import json
import time
from pathlib import Path

import pytest

from interface_web import acoes, escolha
from shorts import cortes as ct


def _gravar(arq: Path, dados):
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def _candidato(k, a, b, nota, situacao, porque="", corte=True, **mais):
    c = {"id": f"C{k:02d}", "inicio": a, "fim": b, "virada": b - 5, "titulo": f"Lance {k}", "nota100": nota,
         "pontos_nota": {"virada": 20.0, "entende": 16.0, "prende": 14.0, "reacao": 14.0, "celular": 9.0},
         "prova": f"frase {k}", "motivo": f"motivo {k}", "vetos": [], "situacao": situacao, "por_que_nao": porque,
         "juiz": {"mandaria": "sim", "por_que": "ri"}, "fontes": ["claude", "som"], **mais}  # fmt: skip
    if corte:
        c["corte"] = {"inicio": a, "fim": b, "titulo": c["titulo"], "nota": nota / 10, "nota100": nota}
    return c


@pytest.fixture
def live(monkeypatch):
    """Uma live escolhida: dois Shorts, um de reserva (com textos) e um reprovado (sem textos)."""
    from nucleo import claude_local, limpeza
    from nucleo.comum import PASTA_SHORTS
    from publicacao import fila

    p = PASTA_SHORTS / "Live da escolha"
    lista = [_candidato(1, 10, 40, 90, "aprovado"), _candidato(2, 100, 130, 80, "aprovado"),
             _candidato(3, 3700, 3741, 70, "reserva", "passou na nota, mas só cabem 2 Shorts por vídeo"),
             _candidato(4, 300, 330, 50, "reprovado", "nota 50 (o mínimo é 65)", corte=False)]  # fmt: skip
    _gravar(p / "projeto.json", {"video": str(p / "v.mp4"), "duracao": 6000})
    _gravar(p / "transcricao.json", {"segmentos": []})
    (p / "transcricao_para_claude.txt").write_text("[00:00:01-00:00:05] oi\n", encoding="utf-8")
    _gravar(p / "analise" / "shorts_candidatos.json", {"versao": 1, "linha": 65, "candidatos": lista, "sinais": []})
    _gravar(
        p / "cortes.json", {"versao": 4, "escolhido": True, "correcoes": {}, "cortes": [c["corte"] for c in lista[:2]]}
    )
    (p / "prontos").mkdir(exist_ok=True)
    (p / "prontos" / "01 - Lance 1.mp4").write_bytes(b"x")
    monkeypatch.setattr(fila, "itens", lambda: [])
    monkeypatch.setattr(claude_local, "disponivel", lambda: True)
    monkeypatch.setattr(limpeza, "mandar_para_lixeira", lambda quais: [Path(f).unlink() for f in quais] or True)
    gerados = []
    monkeypatch.setattr(escolha, "gerar_shorts", lambda nome, so=None: gerados.append((nome, so)))
    yield p, gerados
    import shutil

    shutil.rmtree(p, ignore_errors=True)


def _fazer(acao, **dados):
    r = acoes.executar(acao, dados)
    if r.get("tarefa"):
        fim = time.time() + 10
        while acoes.tarefa(r["tarefa"]).fim is None and time.time() < fim:
            time.sleep(0.01)
        r["fim"] = acoes.detalhes(r["tarefa"])
    return r


def _cortes(p):
    return json.loads((p / "cortes.json").read_text(encoding="utf-8"))["cortes"]


def test_lista_dos_trechos_fala_portugues(live):
    p, _ = live
    r = _fazer("escolha_ver", p=p.name)
    assert r["ok"] and r["linha"] == 65 and r["sugestoes"] == 0 and r["rodando"] == "" and r["video"] == ""
    um, dois, tres, quatro = r["candidatos"]
    assert (um["short"], dois["short"], tres["short"], quatro["short"]) == (1, 2, None, None)
    assert um["pontos"][0] == {"nome": "Virada ou piada", "valor": 20.0, "maximo": 25.0} and len(um["pontos"]) == 5
    assert um["juiz"] == "Mandaria para um amigo" and um["fontes"] == [
        "leitura do Claude",
        "som (risada, grito ou susto)",
    ]
    assert um["tempo"] == "00:10 a 00:40" and tres["tempo"] == "01:01:40 a 01:02:21"  # a hora so quando precisa
    assert "só cabem 2" in tres["por_que_nao"] and not quatro["tem_textos"]


def test_troca_tira_o_antigo_poe_o_novo_no_fim_e_gera_so_ele(live):
    p, gerados = live
    r = _fazer("escolha_trocar", p=p.name, n=1, id="C03")
    assert r["fim"]["situacao"] == "ok", r["fim"]["erro"]
    cortes = _cortes(p)
    assert cortes[0]["descartado"] and cortes[2]["titulo"] == "Lance 3" and cortes[2]["do_dono"]
    assert not (p / "prontos" / "01 - Lance 1.mp4").exists() and gerados == [(p.name, 3)]
    # de novo o mesmo trecho: avisa na hora, sem comecar tarefa
    r = _fazer("escolha_trocar", p=p.name, n=2, id="C03")
    assert not r["ok"] and "já é o Short 3" in r["aviso"] and "tarefa" not in r


def test_fazer_mais_um_nao_tira_ninguem_e_o_teto_nao_corta_a_escolha_do_dono(live, monkeypatch):
    from shorts import escolha as motor

    p, gerados = live

    class RodadaFalsa:  # o reprovado nao tem textos: so eles sao pedidos ao Claude
        def __init__(self, *a, **k):
            pass

        def escrever(self, quais):
            for c in quais:
                c["corte"] = {
                    "inicio": c["inicio"],
                    "fim": c["fim"],
                    "titulo": "Escrito agora",
                    "nota100": c["nota100"],
                }
            return {"errada": "certa"}

    monkeypatch.setattr(motor, "Rodada", RodadaFalsa)
    r = _fazer("escolha_trocar", p=p.name, n=0, id="C04")
    assert r["fim"]["situacao"] == "ok", r["fim"]["erro"]
    cortes = _cortes(p)
    assert [bool(c.get("descartado")) for c in cortes] == [False] * 3 and gerados == [(p.name, 3)]
    assert (p / "prontos" / "01 - Lance 1.mp4").exists() and cortes[2]["titulo"] == "Escrito agora"
    assert ct.escolhidos(cortes, 2) == {1, 3}  # teto de 2: o que o dono pos entra, mesmo com nota menor
    assert json.loads((p / "cortes.json").read_text(encoding="utf-8"))["correcoes"] == {"errada": "certa"}


def test_recusas_aparecem_na_hora(live, monkeypatch):
    from nucleo import claude_local

    p, gerados = live
    monkeypatch.setattr(ct, "em_uso", lambda pasta, fila_itens=None: {1: "publicado"})
    for n, id_, frase in ((1, "C03", "já foi publicado"), (9, "C03", "não está mais"), (2, "C99", "não existe mais")):
        r = _fazer("escolha_trocar", p=p.name, n=n, id=id_)
        assert not r["ok"] and frase in r["aviso"]
    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    assert "não achei o Claude Code" in _fazer("escolha_trocar", p=p.name, n=0, id="C04")["aviso"]
    # outra tarefa mexendo nos cortes deste projeto: espera ela
    t = acoes.Tarefa("Escolher os cortes", p.name)
    acoes._tarefas[t.id] = t
    try:
        assert _fazer("escolha_ver", p=p.name)["rodando"] == "Escolher os cortes"
        assert "já está rodando" in _fazer("escolha_trocar", p=p.name, n=0, id="C03")["aviso"]
        assert "já está rodando" in _fazer("escolha_sugestoes", p=p.name)["aviso"]
    finally:
        acoes._tarefas.pop(t.id)
    # cortes.json estragado nunca e trocado por um novo
    (p / "cortes.json").write_text("{estragado", encoding="utf-8")
    assert "erro de formatação" in _fazer("escolha_trocar", p=p.name, n=0, id="C03")["aviso"]
    assert (p / "cortes.json").read_text(encoding="utf-8") == "{estragado" and not gerados


def test_sugestoes_da_serie_ganham_nota_por_aqui(live, monkeypatch):
    from shorts import cortes_com_claude

    p, _ = live
    assert "Nenhuma sugestão" in _fazer("escolha_sugestoes", p=p.name)["aviso"]
    _gravar(p / "analise" / ct.ARQ_SUGERIDOS, {"versao": 1, "sugestoes": [{"id": "a", "inicio": 500, "fim": 530}]})
    assert _fazer("escolha_ver", p=p.name)["sugestoes"] == 1
    pedidos = []

    def falso(pasta, nome, cfg, categorias, regras, cancelar, progresso=None, avisar=None):
        pedidos.append(nome)
        progresso(3, 6, "Dando a nota de 1 trechos")
        return {"avaliadas": 1, "aprovadas": 1, "cortes": []}

    monkeypatch.setattr(cortes_com_claude, "avaliar_sugestoes", falso)
    r = _fazer("escolha_sugestoes", p=p.name)
    assert r["fim"]["situacao"] == "ok" and pedidos == [p.name]
    assert any("1 de 1 sugestões passaram" in str(x) for x in r["fim"]["linhas"])


def test_projeto_em_que_nada_passou_nao_fica_cobrando(live, monkeypatch):
    """Zero cortes depois da nota e um resultado: a lista mostra o motivo e o Inicio nao pede para escolher de novo."""
    from interface_web import dados, inicio
    from nucleo.projetos import info_projeto

    p, _ = live
    (p / "prontos" / "01 - Lance 1.mp4").unlink()
    _gravar(p / "cortes.json", {"versao": 4, "escolhido": True, "correcoes": {}, "cortes": []})
    info = info_projeto(p)
    item = dados.item_shorts(info)
    assert item["codigo"] == "sem_corte" and item["situacao"] == "Nenhum trecho passou na nota"
    assert item["botao"]["acao"] == "escolha" and item["tem_escolha"] and "régua não baixa" in item["linhas"][0]
    assert not [x for x in inicio.proximos_passos([info], []) if x["tipo"] == "shorts"]
    # live que ninguem leu ainda continua pedindo
    (p / "cortes.json").unlink()
    (p / "analise" / "shorts_candidatos.json").unlink()
    info = info_projeto(p)
    assert dados.item_shorts(info)["codigo"] == "cortes"
    assert [x["codigo"] for x in inicio.proximos_passos([info], []) if x["tipo"] == "shorts"] == ["cortes"]


def test_revisao_mostra_a_nota_de_0_a_100(live):
    p, _ = live
    _gravar(p / "prontos" / "publicacao.json", {"shorts": [{"n": 2, "arquivo": "b.mp4"}, {"n": 1, "arquivo": "a.mp4"}]})
    r = acoes.executar("shorts_do_projeto", {"p": p.name})
    assert r["tem_escolha"] and [(s["n"], s["nota"], s["nota_de"]) for s in r["shorts"]] == [(1, 90, 100), (2, 80, 100)]
    _gravar(p / "cortes.json", {"versao": 4, "correcoes": {}, "cortes": [{"inicio": 1, "fim": 20, "nota": 7},
                                                                         {"inicio": 30, "fim": 50}]})  # fmt: skip
    r = acoes.executar("shorts_do_projeto", {"p": p.name})
    assert [(s["n"], s["nota"], s["nota_de"]) for s in r["shorts"]] == [(1, 7, 10), (2, None, 10)]
