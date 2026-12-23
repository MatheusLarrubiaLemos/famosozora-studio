# Testes da recapitulacao do episodio anterior (videos_longos/recapitulacao.py): qual e o anterior, quando ela entra, as
# falas escolhidas pelo Claude (de mentira aqui) virando clipes de frase inteira so do que ficou no video, o volume, a
# copia guardada e tudo o que pode faltar sem parar o episodio.
import json
from fractions import Fraction

import pytest
from amostra_escolha import falado

from nucleo.comum import PASTA_SHORTS

ONTEM = [
    (10, "fala galera beleza"),
    (100, "a gente precisa juntar madeira para a ponte antes de anoitecer"),
    (200, "essa parte ficou de fora do video porque nao tinha nada"),
    (300, "caiu a ponte inteira e a gente perdeu a base com tudo dentro"),
    (305, "eu nao acredito nisso"),
    (400, "amanha a gente comeca de novo do outro lado do rio"),
]
HOJE = [(5, "fala galera hoje a gente vai construir do outro lado"), (60, "olha quanta madeira")]


def _edicao(pasta, **dados):
    (pasta / "edicao.json").write_text(
        json.dumps({"versao": 3, "remover": [], **dados}, ensure_ascii=False), encoding="utf-8"
    )


def _leitura(pasta, **dados):
    (pasta / "analise").mkdir(exist_ok=True)
    (pasta / "analise" / "fala.json").write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def _serie(pasta, nome, numero):
    projeto = json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))
    projeto["serie"] = {"nome": nome, "episodio": numero}
    (pasta / "projeto.json").write_text(json.dumps(projeto), encoding="utf-8")


@pytest.fixture
def lives(tmp_path, monkeypatch):
    """O episodio 3 (ontem) e o 4 (hoje) da mesma serie; o de ontem cortou de 180 a 250 s."""
    from nucleo import video as nucleo_video
    from videos_longos import mixagem_longo, pedido_edicao, recapitulacao

    feitas = []
    for nome, frases, numero in (("Ponte ep 3", ONTEM, 3), ("Ponte ep 4", HOJE, 4)):
        video = tmp_path / f"{nome}.mp4"
        video.write_bytes(b"video de mentira")
        pasta = falado(PASTA_SHORTS / nome, frases, 500, video=video)
        _serie(pasta, "Ponte", numero)
        feitas.append(pasta)
    ontem, hoje = feitas
    _edicao(
        ontem, titulo="A PONTE CAIU | Ponte #3", remover=[{"inicio": "00:03:00", "fim": "00:04:10", "motivo": "nada"}]
    )
    _edicao(hoje, titulo="DO OUTRO LADO | Ponte #4")
    _leitura(hoje, objetivo="construir do outro lado", introducao={"inicio": 5.0, "fim": 9.0},
             depende_do_anterior="A ponte caiu com a base dentro.")  # fmt: skip
    monkeypatch.setattr(pedido_edicao, "duracao_video", lambda v: 500.0)
    monkeypatch.setattr(pedido_edicao, "fps_video", lambda v: "30")
    monkeypatch.setattr(nucleo_video, "achar_programa", lambda nome: nome)
    monkeypatch.setattr(recapitulacao, "_medir", lambda video: (500.0, True))
    # o de ontem foi gravado 5 dB mais baixo que o de hoje
    monkeypatch.setattr(mixagem_longo, "ganho_do_clipe", lambda ff, video, a, b: 6.0 if "ep 3" in str(video) else 1.0)
    yield ontem, hoje
    import shutil

    for p in feitas:
        shutil.rmtree(p, ignore_errors=True)


CERTO = [{"inicio": "00:01:40", "fim": "00:01:45", "frase": "a gente precisa juntar madeira para a ponte antes de anoitecer"},
         {"inicio": "00:05:00", "fim": "00:05:05", "frase": "Caiu a ponte inteira, e a gente perdeu a base"},
         {"inicio": "00:06:40", "fim": "00:06:44", "frase": "amanhã a gente começa de novo do outro lado do rio"}]  # fmt: skip


class Claude:
    """Confere a resposta com o validador de verdade, como o claude_local faz."""

    def __init__(self, *respostas):
        self.respostas, self.pedidos, self.erros = list(respostas), [], []

    def __call__(self, pedido, validar):
        from nucleo.claude_local import ErroClaude

        self.pedidos.append(pedido)
        resposta = {"clipes": self.respostas.pop(0)}
        self.erros = validar(resposta)
        if self.erros:
            raise ErroClaude("; ".join(self.erros))
        return resposta


def _obter(pasta, pedir=None, k=None, **mais):
    from videos_longos import episodios, recapitulacao
    from videos_longos.pedido_edicao import ler_edicao

    dados, erros, _ = ler_edicao(pasta, 500.0)
    assert not erros
    dados.update(mais.pop("dados", {}))
    lista = episodios.da_edicao(dados, 500.0)
    um = episodios.dados_do_episodio(dados, lista, (k or 1) - 1)
    avisos = []
    r = recapitulacao.obter(pasta, um, {}, k, lista if k else None, pedir, avisar=avisos.append, **mais)
    return r, " ".join(avisos)


def test_falas_inteiras_do_que_ficou_no_volume_de_hoje(lives):
    ontem, hoje = lives
    claude = Claude(CERTO)
    r, avisos = _obter(hoje, claude)
    a, b, c = r["clipes"]
    assert "[AVISO]" not in avisos and a["video"] == b["video"] and "ep 3" in a["video"] and a["arquivo"]["tamanho"] > 0
    # comecam antes da 1a palavra e acabam depois da ultima, sem encostar em outra fala
    assert 99.5 <= a["a"] < 100 and 103.8 < a["b"] < 200 and a["frase"].startswith("a gente precisa juntar madeira")
    assert 299.5 <= b["a"] < 300 and 304.5 < b["b"] < 305 and b["frase"].endswith("perdeu a base com tudo dentro")
    assert all(4 <= x["b"] - x["a"] <= 12 and x["ganho"] == 5.0 for x in r["clipes"])
    texto = claude.pedidos[0]
    assert "caiu a ponte inteira" in texto and "ficou de fora do video" not in texto  # so o que ficou no video de ontem
    assert (
        "A ponte caiu com a base dentro." in texto
        and "DO OUTRO LADO" in texto
        and "hoje a gente vai construir" in texto
    )
    # guardada: a segunda vez nao pergunta (o pedir quebraria)
    assert _obter(hoje, Claude())[0] == r
    # titulo, cartao e capitulo de ontem nao mudam as falas; mudou o que ficou no video de ontem: pergunta de novo
    cortes = [{"inicio": "00:03:00", "fim": "00:04:10", "motivo": "nada"}]
    _edicao(ontem, titulo="OUTRO TITULO", remover=cortes, costura={"cartoes": [{"tempo": 250, "texto": "oi"}]})
    assert _obter(hoje, Claude())[0] == r
    _edicao(ontem, remover=[*cortes, {"inicio": "00:07:00", "fim": "00:07:30", "motivo": "mais um"}])
    assert _obter(hoje, Claude(), so_guardada=True)[0] is None  # a tela e a previa de uma emenda nunca perguntam
    assert _obter(hoje, Claude(CERTO[:1]))[0]["clipes"][0]["a"] == a["a"]


def test_frase_inventada_ou_cortada_nao_entra(lives):
    _, hoje = lives
    inventada = [{**CERTO[1], "frase": "a ponte desabou completamente"}]
    claude = Claude(inventada)
    r, avisos = _obter(hoje, claude)
    assert r is None and "não foi dita" in claude.erros[0] and "sai sem ela" in avisos
    cortada = [{"inicio": "00:03:20", "fim": "00:03:24", "frase": "essa parte ficou de fora do video"}]
    claude = Claude(cortada)
    r, _ = _obter(hoje, claude)
    assert r is None and "Escolha outra fala" in claude.erros[0]
    r, avisos = _obter(hoje, Claude([]))  # nada ajuda: sem recapitulacao, e nao pergunta outra vez
    assert r is None and "não achou nenhuma fala" in avisos
    r, avisos = _obter(hoje, Claude())
    assert r is None and "não achou nenhuma fala" in avisos


def test_quando_a_recapitulacao_entra(lives):
    from videos_longos.recapitulacao import precisa

    leitura = {"introducao": {"inicio": 0, "fim": 30}, "depende_do_anterior": "a base caiu", "blocos": []}
    assert precisa({}, leitura, {}) == (True, "a base caiu")
    assert not precisa({}, {**leitura, "depende_do_anterior": ""}, {})[0]  # da para entender sozinho
    assert not precisa({}, {**leitura, "introducao": None}, {})[0]  # na abertura viraria um trailer
    assert not precisa({}, leitura, {"episodio_recapitulacao": False})[0]
    assert not precisa({"versao_edicao": "melhores"}, leitura, {})[0]
    assert not precisa({"costura": {"recapitulacao": {"": False}}}, leitura, {})[0]
    quer = {"costura": {"recapitulacao": {"": True}}}
    assert precisa(quer, {**leitura, "depende_do_anterior": "", "introducao": None}, {})[0]  # o dono manda


def test_live_separada_em_episodios_lembra_o_de_antes(lives):
    """O episodio 2 da mesma live depende de um bloco que ficou no 1: so entra se o dono pedir (nao tem introducao)."""
    from videos_longos import costura
    from videos_longos.recapitulacao import depende, guardadas

    ontem, _ = lives
    blocos = [{"id": "b1", "inicio": 90, "fim": 150, "papel": "preparacao", "resumo": "junta madeira", "depende_de": []},
              {"id": "b2", "inicio": 290, "fim": 330, "papel": "desfecho", "resumo": "a ponte cai", "depende_de": ["b1"]}]  # fmt: skip
    leitura = {"blocos": blocos, "depende_do_anterior": "outra coisa"}
    assert "“a ponte cai” começou antes, em “junta madeira”" in depende(leitura, 260, 500, 2)
    assert depende(leitura, 260, 500, 1) == "outra coisa" and depende({"blocos": blocos[1:]}, 260, 500, 2) == ""
    _leitura(ontem, **leitura)
    partes = {"episodios": [{"id": "e1", "inicio": 0, "titulo": "Um"}, {"id": "e2", "inicio": 260, "titulo": "Dois"}]}
    _edicao(ontem, **partes, remover=[{"inicio": "00:03:00", "fim": "00:04:10", "motivo": "nada"}])
    assert _obter(ontem, Claude(), k=2)[0] is None
    escolha = costura.com_recapitulacao({"episodio_id": "e2"}, True)
    r, _ = _obter(ontem, Claude(CERTO[:1]), k=2, dados=escolha)
    assert len(r["clipes"]) == 1 and 99 < r["clipes"][0]["a"] < 100 and r["clipes"][0]["ganho"] == 0  # a mesma live
    assert list(guardadas(ontem)) == ["e2"] and _obter(ontem, Claude(), k=1, dados=escolha)[0] is None
    claude = Claude(CERTO[1:2])  # essa fala e do proprio episodio 2: nao e lembranca
    assert (
        _obter(ontem, claude, k=2, dados=escolha, de_novo=True)[0] is None and "Escolha outra fala" in claude.erros[0]
    )


def test_mexer_no_episodio_de_hoje_nao_joga_fora_as_falas_aprovadas(lives):
    """Live separada em dois: o anterior e o de hoje estao no mesmo edicao.json, e ligar um cartao ou tirar uma conversa do
    episodio 2 fazia o Claude escolher outras falas (o dono tinha ouvido e aprovado as primeiras)."""
    from videos_longos import costura

    ontem, _ = lives
    partes = {"episodios": [{"id": "e1", "inicio": 0, "titulo": "Um"}, {"id": "e2", "inicio": 260, "titulo": "Dois"}]}
    fora = [{"inicio": "00:03:00", "fim": "00:04:10.33", "motivo": "nada"}]
    _edicao(ontem, **partes, remover=fora)
    escolha = costura.com_recapitulacao({"episodio_id": "e2"}, True)
    r, _ = _obter(ontem, Claude(CERTO[:1]), k=2, dados=escolha)
    cartao = {"cartoes": [{"tempo": 310, "texto": "Voltei", "ativo": True}], "recapitulacao": {"e2": True}}
    hoje = [{"inicio": "00:05:20", "fim": "00:05:40", "motivo": "do episodio 2"}]
    _edicao(ontem, **partes, remover=fora + hoje, costura=cartao)
    assert _obter(ontem, Claude(), k=2, dados=escolha)[0] == r
    # um corte que passa da divisa: o que ele faz do lado de hoje nao conta
    _edicao(ontem, **partes, remover=[*fora, {"inicio": "00:04:15", "fim": "00:04:50", "motivo": "na divisa"}])
    assert _obter(ontem, Claude(), k=2, dados=escolha, so_guardada=True)[0] is None  # tirou 5 s do episodio 1
    r, _ = _obter(ontem, Claude(CERTO[:1]), k=2, dados=escolha)
    _edicao(ontem, **partes, remover=[*fora, {"inicio": "00:04:15", "fim": "00:05:30", "motivo": "na divisa"}])
    assert _obter(ontem, Claude(), k=2, dados=escolha)[0] == r


@pytest.mark.parametrize("medida, frase", [
    ((3.0, True), "não é mais o que foi transcrito"), ((500.0, False), "está sem som"), ((0.0, False), "não abre"),
])  # fmt: skip
def test_video_do_anterior_trocado_nao_mostra_a_cena_errada(lives, monkeypatch, medida, frase):
    """Trocado por outro com o mesmo nome, sem som ou estragado: antes a recapitulacao mostrava outra cena, ou o episodio
    nem saia. Agora ela fica de fora, com o motivo, e nem gasta um pedido ao Claude."""
    from videos_longos import recapitulacao

    _, hoje = lives
    pronta, _ = _obter(hoje, Claude(CERTO))
    monkeypatch.setattr(recapitulacao, "_medir", lambda video: medida)
    r, avisos = _obter(hoje, Claude())
    assert r is None and frase in avisos and "sai sem recapitulação" in avisos
    for quase in ((502.0, True), None):  # recodificado (uns quadros a mais) ou Studio sem o ffprobe: vale
        monkeypatch.setattr(recapitulacao, "_medir", lambda video, quase=quase: quase)
        assert _obter(hoje, Claude())[0] == pronta


def test_outro_arquivo_no_lugar_do_anterior_pergunta_de_novo(lives):
    from pathlib import Path

    ontem, hoje = lives
    assert _obter(hoje, Claude(CERTO))[0]
    Path(json.loads((ontem / "projeto.json").read_text(encoding="utf-8"))["video"]).write_bytes(b"outra gravacao inteira")
    assert _obter(hoje, Claude(), so_guardada=True)[0] is None


def test_sem_lugar_no_episodio_nem_pergunta_ao_claude(lives):
    """A introducao saiu do episodio: a recapitulacao nao entraria, e mesmo assim gastava um pedido."""
    from testes.test_costura import plano_de

    from videos_longos.recapitulacao import por_que_fora

    _, hoje = lives
    leitura = {"introducao": {"inicio": 5.0, "fim": 9.0}, "depende_do_anterior": "a ponte caiu"}
    assert _obter(hoje, Claude(), plano=plano_de((60, 400)))[0] is None
    assert "introdução não ficou" in por_que_fora({}, leitura, {}, plano=plano_de((60, 400)))
    assert _obter(hoje, Claude(), plano=plano_de((0, 9.5)))[0] is None  # nao sobrou jogo depois dela
    assert "não sobrou jogo" in por_que_fora({}, leitura, {}, plano=plano_de((0, 9.5)))
    assert _obter(hoje, Claude(CERTO), plano=plano_de((0, 400)))[0]


@pytest.mark.parametrize("texto", ["", "[]", "null", "{", '{"versao": 1}', '{"versao": 1, "episodios": {"": [1]}}',
                                   '{"versao": 1, "episodios": {"": {"chave": []}}}'])  # fmt: skip
def test_recapitulacao_guardada_estragada_e_como_nao_ter(lives, texto):
    from videos_longos.recapitulacao import guardadas

    _, hoje = lives
    (hoje / "analise" / "recapitulacao.json").write_text(texto, encoding="utf-8")
    assert guardadas(hoje) == {} and _obter(hoje, Claude(CERTO))[0]


@pytest.mark.parametrize("arquivo", ["edicao.json", "projeto.json", "transcricao.json", "analise/fala.json"])
@pytest.mark.parametrize("texto", ["", "{", "[]", "null", "[1]", '{"cortes": 3}', '{"episodios": 3}'])
def test_arquivo_estragado_do_anterior_nao_impede_o_episodio(lives, arquivo, texto):
    ontem, hoje = lives
    (ontem / "analise").mkdir(exist_ok=True)
    (ontem / arquivo).write_text(texto, encoding="utf-8")
    r, avisos = _obter(hoje, Claude(CERTO))
    assert r or "[AVISO]" in avisos


def test_qual_e_o_anterior(lives, tmp_path):
    from videos_longos.recapitulacao import anterior

    ontem, hoje = lives
    assert anterior(hoje, {})["pasta"] == ontem and anterior(hoje, {})["titulo"].startswith("A PONTE CAIU")
    assert anterior(ontem, {}) is None  # nao tem o 1 nem o 2 no PC
    outro = falado(PASTA_SHORTS / "Outra live", ONTEM, 500)
    try:
        assert anterior(hoje, {"costura": {"anterior": "Outra live"}})["pasta"] == outro
        assert anterior(outro, {}) is None  # sem serie: o Studio nao adivinha
        for ruim in ("nao existe", "../fora", "..", "C:\\fora"):  # nome de pasta, nunca um caminho
            assert anterior(hoje, {"costura": {"anterior": ruim}}) is None
    finally:
        import shutil

        shutil.rmtree(outro, ignore_errors=True)


def test_o_que_falta_vira_aviso_e_o_episodio_sai(lives, monkeypatch):
    from nucleo import claude_local

    ontem, hoje = lives
    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    assert "Não achei o Claude Code" in _obter(hoje)[1]
    r, _ = _obter(hoje, Claude(CERTO))
    projeto = json.loads((ontem / "projeto.json").read_text(encoding="utf-8"))
    from pathlib import Path

    Path(projeto["video"]).unlink()  # apagaram a live de ontem depois
    r, avisos = _obter(hoje, Claude())
    assert r is None and "não está mais no computador" in avisos
    _serie(hoje, "Outra serie", 1)
    r, avisos = _obter(hoje, Claude())
    assert r is None and "Não sei qual é o episódio anterior" in avisos


def test_mais_de_30_segundos_perde_os_primeiros(lives):
    from shorts.material import Material
    from videos_longos.recapitulacao import _clipes, conferir

    pasta = falado(
        PASTA_SHORTS / "Comprida", [(100 * k, " ".join(f"palavra{k}x{i}" for i in range(24))) for k in range(1, 6)]
    )
    try:
        mat = Material(pasta, {})
        pedidos = [{"inicio": f"00:0{100 * k // 60}:{100 * k % 60:02d}", "fim": f"00:0{100 * k // 60}:{100 * k % 60 + 9:02d}",
                    "frase": " ".join(f"palavra{k}x{i}" for i in range(24))} for k in range(1, 6)]  # fmt: skip
        clipes = _clipes(conferir({"clipes": pedidos}, mat, [(0.0, 600.0)])[0], mat)
        assert sum(c["b"] - c["a"] for c in clipes) <= 30 and len(clipes) == 3 and clipes[-1]["a"] > 499
    finally:
        import shutil

        shutil.rmtree(pasta, ignore_errors=True)


def test_transcricao_enorme_cabe_no_pedido(lives):
    """Os resultados e o fim da live ficam; do resto vai so o resumo."""
    from shorts.material import Material
    from videos_longos import recapitulacao

    frases = [(20 * k, " ".join([f"coisa{k}"] * 40)) for k in range(1, 700)]
    pasta = falado(PASTA_SHORTS / "Enorme", frases)
    try:
        papeis = ("conversa", "progresso", "desfecho", "tempo_morto")
        blocos = [{"id": f"b{k}", "inicio": 200 * k, "fim": 200 * k + 200, "papel": papeis[k % 4], "resumo": f"bloco {k}",
                   "depende_de": []} for k in range(70)]  # fmt: skip
        texto = recapitulacao._texto_do_anterior(Material(pasta, {}), {"blocos": blocos}, [(0.0, 14000.0)])
        assert len(texto) <= recapitulacao.LETRAS + 5000 and all(f"bloco {k}" in texto for k in range(1, 69))
        assert "coisa665" in texto and "tempo_morto: bloco 67 (falas deixadas de fora)" in texto
        sem_leitura = recapitulacao._texto_do_anterior(Material(pasta, {}), {"blocos": []}, [(0.0, 14000.0)])
        assert (
            "coisa699" in sem_leitura
            and "coisa1 " not in sem_leitura
            and len(sem_leitura) <= recapitulacao.LETRAS + 5000
        )
    finally:
        import shutil

        shutil.rmtree(pasta, ignore_errors=True)


def test_a_costura_recebe_os_clipes(lives):
    """Do pedido ate o plano: a recapitulacao fica logo depois da introducao, com os clipes medidos em quadros."""
    from testes.test_costura import material, plano_de

    from videos_longos import costura

    r, _ = _obter(lives[1], Claude(CERTO))
    m = material(palavras=[(6, 8.5)], recap=r)
    m["leitura"]["introducao"] = {"inicio": 5.0, "fim": 9.0}
    plano = costura.costurar(plano_de((0, 300)), m)
    segundos = sum(c["b"] - c["a"] for c in r["clipes"])
    assert plano["recap"]["antes_de"] == 1 and abs(plano["recap"]["quadros"] / Fraction(30) - segundos) < 0.1
    assert abs(plano["dur_final"] - 300 - segundos) < 0.1 and not plano["avisos"]


def _clipe(frases, frase, trechos=None):
    """O clipe de uma frase, numa live inventada so com estas falas: (inicio, fim, o que toca nele)."""
    import shutil

    from shorts.material import Material
    from videos_longos.recapitulacao import clipe

    pasta = falado(PASTA_SHORTS / "Clipe", frases, 300)
    try:
        mat = Material(pasta, {})
        faixa = clipe(mat.achar_fala(frase, 0, 300), mat, trechos or [(0.0, 300.0)])
        return (*faixa, mat.fala(*faixa)) if faixa else None
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


def test_fala_curta_vira_clipe_com_respiro():
    """Fala de live dura 1 ou 2 segundos: antes o Studio exigia 4 e a recapitulacao nao saia (medido com o Claude)."""
    sozinha = [(100, "a gente perdeu o barco"), (110, "e agora outra coisa"), (92, "nada a ver")]
    a, b, texto = _clipe(sorted(sozinha), "a gente perdeu o barco")
    assert texto == "a gente perdeu o barco" and a == 99.6 and b == pytest.approx(101.7 + 0.9, abs=0.01)
    # a frase seguinte vem junto se comecar logo; o respiro nunca encosta na fala de outra
    juntas = [(98.6, "xi olha"), (100, "perdi o barco"), (101.5, "ele afundou com tudo dentro"), (103.8, "bora embora")]
    a, b, texto = _clipe(juntas, "perdi o barco")  # curta: leva as seguintes ate passar de 4 segundos
    assert texto == "perdi o barco ele afundou com tudo dentro bora embora" and a == 99.6
    a, b, texto = _clipe([*juntas[:3], (104.6, "bora embora")], "perdi o barco")
    assert texto == "perdi o barco ele afundou com tudo dentro" and b == pytest.approx(103.2 + 0.9, abs=0.01)
    a, b, _ = _clipe(
        [(99.0, "xi olha"), (100, "perdi o barco de madeira de novo"), (102.9, "e")], "perdi o barco de madeira"
    )
    assert a == pytest.approx(99.65 + 0.05, abs=0.01)  # a palavra de antes esta colada: nao encosta nela
    # frase com uma pausa enorme no meio (o episodio passado cortou a pausa): fica o lado mais longo
    partida = [(100, "ele abriu"), (107, "a porta do castelo que estava trancada")]
    a, b, texto = _clipe(partida, "ele abriu a porta do castelo que estava trancada")
    assert texto == "a porta do castelo que estava trancada" and a > 106
    # o que saiu do episodio passado nao aparece nem no respiro; e fala cortada ao meio nao vira clipe
    _, b, _ = _clipe(sorted(sozinha), "a gente perdeu o barco", [(0.0, 102.0), (108.0, 300.0)])
    assert b == 102.0
    assert _clipe(sorted(sozinha), "a gente perdeu o barco", [(0.0, 101.0), (108.0, 300.0)]) is None


def test_pausa_que_o_studio_tirou_nao_pica_o_episodio_passado(lives):
    """Os cortes de silencio (do Studio ou do Auto-Edit) nao contam; o que alguem tirou de proposito conta."""
    from videos_longos.recapitulacao import anterior, o_que_ficou

    ontem, hoje = lives
    corte = {"acao": "cortar", "origem": "auto", "confianca": "alta", "revisado": False}
    _edicao(ontem, titulo="A PONTE CAIU | Ponte #3", trechos=[
        {**corte, "inicio": 20.0, "fim": 95.0, "motivo": "silencio"},
        {**corte, "inicio": 110.0, "fim": 150.0, "motivo": "sem_jogo"},
        {**corte, "inicio": 320.0, "fim": 390.0, "motivo": "silencio", "origem": "manual"}])  # fmt: skip
    ficou = o_que_ficou(anterior(hoje, json.loads((hoje / "edicao.json").read_text(encoding="utf-8"))), {})
    assert [(round(a), round(b)) for a, b in ficou] == [(0, 110), (150, 320), (390, 500)]


def test_um_pedaco_ruim_nao_derruba_os_certos(lives):
    """O Claude errou uma das falas duas vezes: a recapitulacao sai com as que estao certas (nunca com a inventada)."""
    _, hoje = lives
    r, avisos = _obter(hoje, Claude([CERTO[0], {**CERTO[1], "frase": "a ponte desabou completamente"}, CERTO[2]]))
    assert [c["frase"].split()[0] for c in r["clipes"]] == ["a", "amanha"] and "só com as falas certas" in avisos
    assert "[AVISO]" not in avisos and _obter(hoje, Claude())[0] == r  # guardada como qualquer outra
