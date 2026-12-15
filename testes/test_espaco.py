# Testes rapidos do espaco em disco (nucleo/espaco.py): tamanho de cada categoria (hard link contado uma vez so),
# ordem pelo ultimo uso, situacao da publicacao e a sugestao do que mandar para a Lixeira (nunca o que esta na fila
# nem projeto com tarefa rodando; para assim que fica abaixo do limite; limite 0 = nada).
import json
import os
import time
from datetime import timedelta

import pytest

MB = 1_000_000


def _escrever(arq, n_bytes):
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_bytes(b"x" * n_bytes)
    return arq


def _projeto(base, nome, *, shorts=0, episodio=0, copia=0, original=0, original_dentro=False, quando=None):
    """Projeto falso com arquivos do tamanho pedido (em MB)."""
    p = base / nome
    p.mkdir(parents=True)
    (p / "transcricao.json").write_text("{}", encoding="utf-8")
    if shorts:
        _escrever(p / "prontos" / "01 - Um.mp4", shorts * MB)
    if episodio:
        _escrever(p / "episodio" / "Episodio.mp4", episodio * MB)
    if copia:
        _escrever(p / "analise" / "proxy.mp4", copia * MB)
        _escrever(p / "analise" / "miniaturas" / "folha_001.png", 1000)
        (p / "analise" / "som.json").write_text("{}", encoding="utf-8")
    video = None
    if original:
        video = _escrever((p if original_dentro else base / "lives") / f"{nome}.mp4", original * MB)
    (p / "projeto.json").write_text(json.dumps({"video": str(video) if video else ""}), encoding="utf-8")
    if quando is not None:
        for f in [p / "projeto.json", p / "prontos", p / "episodio"]:
            if f.exists():
                os.utime(f, (quando, quando))
    return p


@pytest.fixture(autouse=True)
def _sem_cache():
    from nucleo import espaco

    espaco.limpar_cache()
    yield
    espaco.limpar_cache()


def test_categorias_e_tamanhos(tmp_path):
    from nucleo import espaco

    p = _projeto(tmp_path, "live", shorts=3, episodio=5, copia=2, original=10)
    _escrever(p / "episodio" / "_temp" / "pedaco.mp4", 1 * MB)
    _escrever(p / "prontos" / "antigos" / "velho.mp4", 1 * MB)
    uso = espaco.uso_do_projeto(p)
    assert uso["shorts"] == 4 * MB
    assert uso["episodio"] == 6 * MB
    assert uso["copia_leve"] == 2 * MB + 1000
    assert uso["original"] == 10 * MB and not uso["original_dentro"]
    assert uso["resto"] == uso["projeto"] - (4 + 6 + 2) * MB - 1000
    assert uso["total"] == uso["projeto"] + 10 * MB
    # a copia leve nunca leva os .json da analise
    nomes = {f.name for f in espaco.itens_da_categoria(p, "copia_leve")}
    assert nomes == {"proxy.mp4", "miniaturas"}


def test_hard_link_conta_uma_vez(tmp_path):
    """O Short e o pacote de publicacao sao o mesmo arquivo (hard link): o disco guarda uma vez so."""
    from nucleo import espaco, limpeza

    p = _projeto(tmp_path, "live", shorts=4)
    pacote = tmp_path / "publicar" / "pacote" / "video.mp4"
    pacote.parent.mkdir(parents=True)
    os.link(p / "prontos" / "01 - Um.mp4", pacote)
    assert espaco.uso_do_projeto(p)["shorts"] == 4 * MB
    assert limpeza.tamanho_dos_itens([p / "prontos", pacote.parent]) == 4 * MB


def test_original_dentro_do_projeto(tmp_path):
    from nucleo import espaco

    p = _projeto(tmp_path, "live", original=7, original_dentro=True)
    uso = espaco.uso_do_projeto(p)
    assert uso["original_dentro"] and uso["original"] == 7 * MB
    assert uso["total"] == uso["projeto"]  # a live ja esta dentro da pasta: nao conta duas vezes
    assert uso["resto"] < MB


def test_cache_so_mede_de_novo_quando_a_pasta_muda(tmp_path, monkeypatch):
    from nucleo import espaco, limpeza

    p = _projeto(tmp_path, "live", shorts=2)
    espaco.uso_do_projeto(p)
    chamadas = []
    original = limpeza.tamanho_dos_itens
    monkeypatch.setattr(limpeza, "tamanho_dos_itens", lambda itens: (chamadas.append(1), original(itens))[1])
    espaco.uso_do_projeto(p)
    assert not chamadas  # nada mudou: veio do cache
    time.sleep(0.01)
    _escrever(p / "prontos" / "02 - Dois.mp4", MB)
    assert espaco.uso_do_projeto(p)["shorts"] == 3 * MB
    assert chamadas


def test_ultimo_uso_e_ordem_do_mais_antigo(tmp_path):
    from nucleo import espaco

    agora = time.time()
    novo = _projeto(tmp_path, "novo", shorts=1, quando=agora - 86400)
    velho = _projeto(tmp_path, "velho", shorts=1, quando=agora - 90 * 86400)
    meio = _projeto(tmp_path, "meio", shorts=1, quando=agora - 20 * 86400)
    assert abs(espaco.ultimo_uso(velho) - (agora - 90 * 86400)) < 2
    lista = espaco.ler_projetos([novo, velho, meio], itens_da_fila=[])
    assert [p["nome"] for p in lista] == ["velho", "meio", "novo"]
    assert espaco.ha_quanto_tempo(agora - 90 * 86400, agora) == "há 3 meses"
    assert espaco.ha_quanto_tempo(agora - 3600, agora) == "hoje"
    assert espaco.ha_quanto_tempo(agora - 400 * 86400, agora) == "há 1 ano"


def _item(p, status, horario, tipo="short", arquivo="01 - Um.mp4", id_="a"):
    video = p / ("prontos" if tipo == "short" else "episodio") / arquivo
    return {"id": id_, "tipo": tipo, "projeto": p.name, "video": str(video), "status": status,
            "horario": horario.isoformat()}  # fmt: skip


def test_situacao_publicado_agendado_e_nao_publicado(tmp_path):
    from nucleo import espaco
    from publicacao.horario import agora

    sem_redes = {"redes_sociais_ativo": False}
    ontem, amanha = agora() - timedelta(days=1), agora() + timedelta(days=1)
    p = _projeto(tmp_path, "live", shorts=1, episodio=1)
    # nada na fila: nao publicado
    assert espaco.situacao(p, [], cfg=sem_redes)["codigo"] == "nao_publicado"
    # Short agendado para amanha: agendado (pendente)
    sit = espaco.situacao(p, [_item(p, "agendado", amanha)], cfg=sem_redes)
    assert sit["codigo"] == "agendado" and len(sit["pendentes"]) == 1
    # Short no ar, episodio ainda nao: nao publicado (mas os Shorts ja estao)
    sit = espaco.situacao(p, [_item(p, "publicado", ontem)], cfg=sem_redes)
    assert sit["codigo"] == "nao_publicado" and sit["shorts_publicados"] and not sit["episodio_publicado"]
    # tudo no ar
    fila = [_item(p, "publicado", ontem), _item(p, "publicado", ontem, "longo", "Episodio.mp4", "b")]
    sit = espaco.situacao(p, fila, cfg=sem_redes)
    assert sit["codigo"] == "publicado" and sit["tudo_publicado"]
    # com a aba Reels e TikTok ligada, o Short de ontem ainda espera o TikTok: Shorts nao contam como publicados
    com_redes = {"redes_sociais_ativo": True, "redes_sociais_redes": ["tiktok"]}
    sit = espaco.situacao(p, fila, redes={"itens": {}}, cfg=com_redes)
    assert not sit["shorts_publicados"]
    feito = {"itens": {"a": {"tiktok": {"status": "postado"}}}}
    assert espaco.situacao(p, fila, redes=feito, cfg=com_redes)["shorts_publicados"]


def _entrada(nome, uso, *, codigo="publicado", shorts=True, episodio=True, tudo=True, pendentes=(), rodando=False):
    from pathlib import Path

    base = {"copia_leve": 0, "episodio": 0, "shorts": 0, "original": 0, "resto": 0, "original_dentro": False}
    base.update(uso)
    base["projeto"] = base["copia_leve"] + base["episodio"] + base["shorts"] + base["resto"]
    sit = {"codigo": codigo, "pendentes": list(pendentes), "shorts_publicados": shorts, "episodio_publicado": episodio,
           "tudo_publicado": tudo}  # fmt: skip
    return {"pasta": Path("/projetos") / nome, "nome": nome, "uso": base, "situacao": sit, "rodando": rodando}


def test_sugerir_ordem_e_para_quando_basta():
    from nucleo import espaco

    velho = _entrada("velho", {"copia_leve": 5, "episodio": 7, "shorts": 1, "original": 30})
    novo = _entrada("novo", {"copia_leve": 5, "episodio": 7, "shorts": 1, "original": 30})
    projetos = [velho, novo]  # total = 2 * (13 + 30) = 86
    # precisa liberar 10: copia leve do velho (5) + episodio do velho (7) = 12, e para
    sug = espaco.sugerir(projetos, limite=76)
    assert [(p.name, c) for p, c, _ in sug] == [("velho", "copia_leve"), ("velho", "episodio")]
    # precisa liberar 30: tudo do velho e do novo (copia, episodio, Shorts) = 26, depois a live mais antiga
    sug = espaco.sugerir(projetos, limite=56)
    assert [(p.name, c) for p, c, _ in sug][-1] == ("velho", "original")
    assert ("novo", "original") not in [(p.name, c) for p, c, _ in sug]
    # limite 0 = nada (sem aviso de pouco espaco livre)
    assert espaco.sugerir(projetos, limite=0) == []
    # abaixo do limite = nada
    assert espaco.sugerir(projetos, limite=1000) == []
    # limite 0, mas o disco precisa de 4: so a copia leve do mais antigo
    sug = espaco.sugerir(projetos, limite=0, precisa_liberar=4)
    assert [(p.name, c) for p, c, _ in sug] == [("velho", "copia_leve")]


def test_sugerir_nunca_pega_fila_nem_tarefa_rodando_nem_nao_publicado():
    from nucleo import espaco

    na_fila = _entrada("na fila", {"copia_leve": 5, "episodio": 7, "original": 30}, codigo="agendado",
                       pendentes=[{"status": "agendado"}])  # fmt: skip
    rodando = _entrada("rodando", {"copia_leve": 5, "episodio": 7, "original": 30}, rodando=True)
    nao_pub = _entrada("nao publicado", {"copia_leve": 5, "episodio": 7, "shorts": 2, "original": 30},
                       codigo="nao_publicado", shorts=False, episodio=False, tudo=False)  # fmt: skip
    sug = espaco.sugerir([na_fila, rodando, nao_pub], limite=1)
    escolhidos = [(p.name, c) for p, c, _ in sug]
    assert escolhidos == [("nao publicado", "copia_leve")]  # do nao publicado, so a copia leve (o editor refaz)


def test_liberado_pela_escolha_nao_conta_duas_vezes():
    from nucleo import espaco

    p = _entrada("a", {"copia_leve": 5, "episodio": 7, "shorts": 1, "resto": 2, "original": 30})
    ch = str(p["pasta"])
    assert espaco.liberado_pela_escolha([p], {(ch, "copia_leve"), (ch, "episodio")}) == 12
    # projeto inteiro ja inclui copia, episodio e Shorts; a live de fora conta a parte
    assert espaco.liberado_pela_escolha([p], {(ch, "projeto"), (ch, "episodio")}) == 15
    assert espaco.liberado_pela_escolha([p], {(ch, "projeto"), (ch, "original")}) == 45


def test_retrato_e_aviso(tmp_path, monkeypatch):
    from nucleo import espaco

    p = _projeto(tmp_path, "live", shorts=3, copia=2)
    monkeypatch.setattr(espaco, "limites", lambda cfg=None: (4 * MB, 10 * MB))
    r = espaco.retrato([p], itens_da_fila=[], livre=50 * MB)
    assert r["passou"] and not r["pouco_livre"] and r["alerta"]
    assert [c for _, c, _ in r["sugestao"]] == ["copia_leve"]
    assert "limite" in espaco.texto_do_aviso(r) and "livres" in espaco.texto_do_aviso(r)
    r = espaco.retrato([p], itens_da_fila=[], livre=1 * MB)
    assert r["pouco_livre"]


def test_depois_esconde_ate_crescer_10_por_cento():
    from nucleo import espaco

    r = {"passou": True, "pouco_livre": False, "total": 160, "livre": 100}
    assert not espaco.dispensado(r, None)
    assert espaco.dispensado(r, {"uso": 160, "livre": 100})
    assert espaco.dispensado(dict(r, total=175), {"uso": 160, "livre": 100})
    assert not espaco.dispensado(dict(r, total=177), {"uso": 160, "livre": 100})


def test_gb_txt():
    from nucleo import espaco

    assert espaco.gb_txt(162 * espaco.GB) == "162 GB"
    assert espaco.gb_txt(4_300_000_000) == "4,3 GB"
    assert espaco.gb_txt(0) == "0 GB"


def test_excluir_episodio_leva_a_copia_leve(tmp_path):
    from nucleo import limpeza

    p = _projeto(tmp_path, "live", episodio=1, copia=1)
    nomes = sorted(f.name for f in limpeza.itens_para_excluir(p, "episodio"))
    assert nomes == ["Episodio.mp4", "miniaturas", "proxy.mp4"]


def test_editor_sabe_quando_falta_a_copia_leve(tmp_path):
    """A copia leve foi para a Lixeira: o editor refaz (autoedit.proxy). Sem analise, quem faz e o Analisar."""
    from autoedit import proxy

    p = _projeto(tmp_path, "live", original=1)
    video = tmp_path / "lives" / "live.mp4"
    assert not proxy.falta_copia_leve(p, video)  # ainda sem analise
    (p / "analise").mkdir()
    (p / "analise" / "som.json").write_text("{}", encoding="utf-8")
    assert proxy.falta_copia_leve(p, video)
