# Testes da tela "Revisar o episodio" (1.23.0): as contas (videos_longos/revisao_episodio.py) e as acoes da interface nova
# (interface_web/episodio.py). O que se confere: tudo o que sai aparece, "Manter" e "Tirar" nunca cortam palavra nem mudam o
# que o dono nao pediu, o numero da tela e o mesmo da geracao, desfazer so desfaz o que a tela gravou e a live separada em
# varios episodios mostra cada um. Live inventada, sem ffmpeg.
import json
import os
import random
import shutil
from fractions import Fraction
from pathlib import Path

import pytest
from amostra_escolha import falado

from nucleo.comum import PASTA_SHORTS

DUR = 1200
NOME = "Live da revisão"
FALAS = [
    (5, "vocês tão me ouvindo aí ou o som tá baixo ainda gente"),
    (12, "deixa eu arrumar o microfone aqui rapidinho que ele caiu da mesa"),
    (40, "fala galera hoje a gente vai atravessar o pântano e pegar a chave"),
    (100, "primeiro a gente precisa de madeira e tem que ser muita madeira mesmo"),
    (160, "gente deixa eu contar uma coisa que aconteceu ontem no mercado"),
    (166, "o moleque comeu o meu pão inteiro na fila do caixa olhando pra mim"),
    (172, "e a mãe dele ainda pediu desculpa pra ele e não pra mim"),
    (260, "a jangada precisa de vinte madeiras e de uma corda bem comprida"),
    (330, "a jangada afundou mano ela afundou em dez segundos com tudo dentro"),
    (420, "você pagou a conta de luz esse mês ou deixou pra depois"),
    (427, "paguei veio cento e oitenta reais um absurdo por causa do ar"),
    (500, "carregando de novo espera o joão entrar que ele tá baixando ainda"),
    (900, "a chave abriu o portão do castelo e o rei tava lá esperando"),
    (1100, "então é isso galera o rei fica pro próximo até a próxima"),
]


def bloco(eid, inicio, fim, papel, resumo, interesse=5, depende=()):
    return {"id": eid, "inicio": inicio, "fim": fim, "papel": papel, "resumo": resumo, "lugar": "", "cartao": "",
            "depende_de": list(depende), "interesse": interesse}  # fmt: skip


LEITURA = {
    "objetivo": "pegar a chave", "objetivo_em": 40.0, "introducao": {"inicio": 40.0, "fim": 46.0},
    "depende_do_anterior": "", "silencios": [], "tentativas": [], "papo_fora": [],
    "blocos": [
        bloco("b1", 5, 20, "tempo_morto", "arruma o microfone", 0), bloco("b2", 40, 46, "contexto", "diz o objetivo"),
        bloco("b3", 100, 110, "preparacao", "junta madeira"), bloco("b4", 160, 180, "conversa", "o moleque comeu o pão", 9),
        bloco("b5", 260, 270, "preparacao", "explica a jangada"),
        bloco("b6", 330, 340, "desfecho", "a jangada afunda", 9, ["b5"]),
        bloco("b7", 420, 435, "conversa", "conta de luz", 2), bloco("b8", 500, 510, "tempo_morto", "espera o João", 0),
        bloco("b9", 900, 910, "desfecho", "abre o portão", 9, ["b5"]), bloco("b10", 1100, 1110, "conversa", "se despede")],
    "efeitos": [{"tempo": 331.0, "tipo": "falha", "prova": "a jangada afundou"}]}  # fmt: skip


def trecho(a, b, acao="cortar", motivo="silencio", origem="auto", **mais):
    return {"inicio": a, "fim": b, "acao": acao, "motivo": motivo, "origem": origem, "confianca": "alta",
            "revisado": origem == "manual", **mais}  # fmt: skip


def corte(a, b, motivo="do Claude", **mais):
    from nucleo.comum import tempo_txt

    return {"inicio": tempo_txt(a), "fim": tempo_txt(b), "motivo": motivo, **mais}


@pytest.fixture
def live(monkeypatch, sem_ffprobe):
    """Uma live de 20 min ja lida pelo Claude, sem edicao: cada teste escreve a dela com editar()."""
    from autoedit.classificar_fala import VERSAO
    from interface_web import episodio as tela
    from videos_longos import pedido_edicao

    monkeypatch.setattr(pedido_edicao, "fps_fracao", lambda video: Fraction(30))
    pasta = PASTA_SHORTS / NOME
    shutil.rmtree(pasta, ignore_errors=True)
    video = PASTA_SHORTS / f"{NOME}.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"video de mentira")
    falado(pasta, FALAS, DUR, video=video)
    projeto = json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))
    (pasta / "projeto.json").write_text(json.dumps({**projeto, "duracao": DUR}), encoding="utf-8")
    (pasta / "analise").mkdir(exist_ok=True)
    (pasta / "analise" / "fala.json").write_text(json.dumps({**LEITURA, "versao": VERSAO}), encoding="utf-8")
    tela._desfazer.clear()
    yield pasta
    shutil.rmtree(pasta, ignore_errors=True)
    video.unlink(missing_ok=True)


def editar(pasta, **dados):
    base = {
        "versao": 3,
        "titulo": "A CHAVE DO CASTELO",
        "introducao": {"inicio": 40, "fim": 46},
        "remover": [],
        "trechos": [],
    }
    (pasta / "edicao.json").write_text(json.dumps({**base, **dados}, ensure_ascii=False), encoding="utf-8")


def ler(pasta):
    return json.loads((pasta / "edicao.json").read_text(encoding="utf-8"))


def ver(pasta, k=None, cfg=None):
    from videos_longos import revisao_episodio as rev

    return rev.mostrar(rev.contexto(pasta, k, cfg))


def mudar(pasta, o_que, k=None, **pedido):
    from videos_longos import revisao_episodio as rev

    rev.mudar(pasta, k, o_que, pedido)
    return ver(pasta, k)


def horas(itens):
    return [round(x["inicio"]) for x in itens]


def partidas(pasta):
    """Palavras que comecam dentro do episodio e terminam fora (ou o contrario): tem que ser nenhuma."""
    from videos_longos import revisao_episodio as rev

    ctx = rev.contexto(pasta)
    fora = rev.o_que_sai(ctx)
    return [
        w for w in ctx["palavras"] for a, b in fora if w[0] + 0.04 < a < w[1] - 0.04 or w[0] + 0.04 < b < w[1] - 0.04
    ]


# --------------------------------------------------------------------------- o que a tela mostra


def test_mostra_o_que_sai_o_que_pode_sair_e_a_espera(live):
    editar(live, remover=[corte(0, 38, "arruma o som"), corte(155, 200, "história do pão")],
           trechos=[trecho(470, 890, motivo="sem_acao"),
                    trecho(420, 435, "manter", "papo_fora", nota="papo sem interesse: conta de luz")])  # fmt: skip
    d = ver(live)
    assert horas(d["saem"]) == [160] and d["saem"][0]["resumo"] == "o moleque comeu o pão"
    assert d["saem_s"] == pytest.approx(sum(x["segundos"] for x in d["saem"])) and d["saem"][0]["interesse"] == 9
    assert horas(d["espera"]) == [5, 500] and [x["tipo"] for x in d["espera"]] == ["Espera", "Espera"]
    assert horas(d["podem"]) == [420] and d["podem"][0]["resumo"] == "conta de luz"
    assert d["duracao"] == pytest.approx(DUR - 38 - 45 - 420, abs=6) and d["original"] == DUR and d["lida"]
    assert [a["botao"]["texto"] for a in d["avisos"] if a["botao"]] == ["Manter a conversa"]  # conversa 9 saindo


def test_todos_os_cortes_do_claude_aparecem_com_chave(live):
    """No Studio de antes havia uma janela so para isso; na interface nova estes cortes nao apareciam em lugar nenhum."""
    editar(live, remover=[corte(600, 640, "anda pelo mapa"), corte(700, 720, "menu parado", ativo=False),
                          corte(155, 200, "história")])  # fmt: skip
    d = ver(live)
    assert [(x["motivo"], x["ligado"]) for x in d["cortes"]] == [
        ("história", True), ("anda pelo mapa", True), ("menu parado", False)]  # fmt: skip
    d = mudar(live, "corte", inicio=600, fim=640, ligado=False)
    assert [x["ligado"] for x in d["cortes"]] == [True, False, False]
    d = mudar(live, "corte", inicio=700, fim=720, ligado=True)
    assert [x["ligado"] for x in d["cortes"]] == [True, False, True]
    cortes = ler(live)["remover"][1:]  # (em ordem de tempo: a historia vem antes)
    assert cortes[0] == corte(600, 640, "anda pelo mapa", ativo=False) and cortes[1] == corte(700, 720, "menu parado")
    with pytest.raises(RuntimeError, match="Não achei mais este corte"):
        mudar(live, "corte", inicio=1000, fim=1010, ligado=True)


def test_sem_nada_saindo_avisa_e_sem_conversa_saindo_fica_vazio(live):
    editar(live, cortar_pausas=False)
    d = ver(live)
    assert d["saem"] == d["espera"] == d["podem"] == d["cortes"] == [] and d["saem_s"] == 0
    assert any("Quase nada vai sair" in a["texto"] for a in d["avisos"])


def test_desfecho_sem_a_explicacao_avisa_e_o_botao_devolve(live):
    editar(live, remover=[corte(250, 300, "repetido")])
    d = ver(live)
    aviso = next(a for a in d["avisos"] if "o que explica isso saiu" in a["texto"])
    assert "a jangada afunda" in aviso["texto"] and "explica a jangada" in aviso["texto"]
    b = aviso["botao"]
    d = mudar(live, "manter", inicio=b["inicio"], fim=b["fim"])
    assert not any("o que explica isso" in a["texto"] for a in d["avisos"]) and not partidas(live)


def test_introducao_que_saiu_avisa_e_o_botao_devolve(live):
    """O Claude cortou o comeco inteiro: a introducao saia sem ninguem avisar, e a recapitulacao prometida nao entrava."""
    from autoedit.classificar_fala import VERSAO

    (live / "analise" / "fala.json").write_text(
        json.dumps({**LEITURA, "versao": VERSAO, "depende_do_anterior": "o barco afundou"}), encoding="utf-8"
    )
    editar(live, remover=[corte(0, 90, "começo parado")])
    d = ver(live)
    (aviso,) = [a for a in d["avisos"] if "introdução saiu" in a["texto"]]
    assert aviso["botao"]["texto"] == "Devolver a introdução"
    r = d["recapitulacao"]
    assert not r["entra"] and "introdução não ficou" in r["fora"]
    d = mudar(live, "manter", inicio=aviso["botao"]["inicio"], fim=aviso["botao"]["fim"])
    assert not any("introdução saiu" in a["texto"] for a in d["avisos"]) and d["recapitulacao"]["entra"]
    assert not partidas(live) and [c["ligado"] for c in d["cortes"]] == [True, False, True]


@pytest.mark.parametrize("origem", ["auto", "manual"])
def test_a_ponta_da_introducao_nao_parte_palavra(live, origem):
    """O Claude marca a introducao em segundos cheios: o corte automatico aparado ali comecava no meio de uma palavra."""
    editar(live, introducao={"inicio": 40, "fim": 44}, trechos=[trecho(42, 95, motivo="sem_jogo", origem=origem)])
    ponta = [w for w in _palavras(live) if w[0] + 0.04 < 44 < w[1] - 0.04]
    assert ponta and not partidas(live)  # 44 s cai no meio de uma palavra
    # o editor de video mostra a mesma ponta que a geracao usa (e so le a transcricao outra vez se ela mudar)
    from interface_web import servidor

    faixas = servidor.protegidos(ler(live), live)
    assert faixas[0][1] != 44 and servidor.protegidos(ler(live), live) is faixas
    sai = [t for t in servidor.dados_editor(live)["resultado"] if t["acao"] == "cortar"]
    assert sai[0]["inicio"] == pytest.approx(faixas[0][1], abs=0.05)


def _palavras(pasta):
    from videos_longos.pedido_edicao import carregar_palavras

    return carregar_palavras(pasta)


def test_ligar_e_desligar_o_outro(live):
    from nucleo.comum import ler_json

    editar(live, trechos=[])
    assert ver(live)["com_outro"]
    assert mudar(live, "outro", ligado=False)["com_outro"] is False
    assert ler_json(live / "edicao.json")["incluir_outro"] is False
    assert mudar(live, "outro", ligado=True)["com_outro"]


def test_com_outro_a_tela_mostra_a_duracao_que_vai_sair(live, monkeypatch):
    """O outro entra no fim em velocidade normal: com o ultimo trecho acelerado a tela mostrava o episodio mais curto."""
    from videos_longos import outro

    editar(live, trechos=[trecho(880, 1200, "acelerar", "sem_acao", velocidade=2.0)])
    monkeypatch.setattr(outro, "situacao", lambda incluir=True: (None, None, "Sem outro neste vídeo (desligado).", True))
    sem = ver(live)
    info = {"duracao": 5.0, "largura": 1920, "altura": 1080, "fps": Fraction(30), "tem_audio": True}
    monkeypatch.setattr(outro, "situacao", lambda incluir=True: (PASTA_SHORTS / "outro.mp4", info, "Outro: outro.mp4", True))
    com = ver(live)
    assert com["duracao"] - sem["duracao"] == pytest.approx(160, abs=0.2) and sem["avisos"] == []
    vazia = "⚠ A pasta outro está vazia: o episódio vai sem outro. Coloque o seu outro.mp4 lá."
    monkeypatch.setattr(outro, "situacao", lambda incluir=True: (None, None, vazia, False))
    assert any(a["texto"].startswith("A pasta outro está vazia") for a in ver(live)["avisos"])


@pytest.mark.parametrize("arquivo", ["edicao.json", "analise/fala.json", "analise/recapitulacao.json", "analise/eventos.json",
                                     "analise/analise.json", "transcricao.json", "projeto.json"])  # fmt: skip
@pytest.mark.parametrize("texto", ["", "{", "\0\0\0\0", "null", "[]", '{"versao": 3}'])
def test_arquivo_estragado_vira_frase_ou_e_ignorado(live, arquivo, texto):
    """O PC desligou no meio de uma gravacao: a tela diz o que houve (ou segue sem aquele arquivo), nunca um erro cru."""
    from videos_longos import revisao_episodio as rev

    editar(live, remover=[corte(155, 200, "história")])
    (live / arquivo).write_text(texto, encoding="utf-8")
    try:
        assert ver(live)["duracao"] > 0
    except rev.NaoDa as e:
        assert str(e)


def test_versao_so_com_os_melhores_nao_lista_conversa(live):
    editar(
        live,
        versao_edicao="melhores",
        trechos=[trecho(0, 320, motivo="fora_melhores"), trecho(345, 1200, motivo="fora_melhores")],
    )
    d = ver(live)
    assert d["so_momentos"] and d["saem"] == d["podem"] == d["espera"] == d["cortes"] == [] and d["saem_s"] > 10
    assert d["recapitulacao"] is None and not any("explica isso" in a["texto"] for a in d["avisos"])


def test_live_analisada_antes_da_leitura_ainda_mostra_o_que_sai(live):
    (live / "analise" / "fala.json").unlink()
    editar(live, remover=[corte(155, 200, "história do pão")])
    d = ver(live)
    assert not d["lida"] and horas(d["saem"]) == [160] and d["saem"][0]["resumo"] == "história do pão"


@pytest.mark.parametrize("estraga, frase", [
    (lambda p: (p / "edicao.json").unlink(missing_ok=True), "ainda não tem edição"),
    (lambda p: (PASTA_SHORTS / f"{NOME}.mp4").unlink(), "Não achei o vídeo original"),
    (lambda p: editar(p, remover=[corte(0, DUR)]), "ficou vazio|problemas"),
])  # fmt: skip
def test_o_que_impede_a_revisao_vira_frase(live, estraga, frase):
    from interface_web.acoes import Aviso
    from interface_web.episodio import ver as abrir

    editar(live)
    estraga(live)
    with pytest.raises(Aviso, match=frase):
        abrir(NOME)


# --------------------------------------------------------------------------- manter e tirar


def test_manter_parte_o_corte_do_claude_e_o_resto_continua_saindo(live):
    editar(live, remover=[corte(120, 250, "tudo parado")])
    antes = ver(live)
    d = mudar(live, "manter", inicio=antes["saem"][0]["inicio"], fim=antes["saem"][0]["fim"])
    assert d["saem"] == [] and horas(d["podem"]) == [160] and not partidas(live)
    cortes = [(c["inicio"], c["fim"], c.get("ativo", True)) for c in ler(live)["remover"]]
    assert [c[2] for c in cortes] == [True, False, True] and cortes[0][0] == "00:02:00" and cortes[2][1] == "00:04:10"
    assert antes["duracao"] < d["duracao"] < antes["duracao"] + 40  # so a conversa voltou, nao os 130 segundos
    # e tirar de novo volta ao que era
    x = d["podem"][0]
    d = mudar(live, "tirar", inicio=x["inicio"], fim=x["fim"])
    assert horas(d["saem"]) == [160] and d["podem"] == [] and d["duracao"] == pytest.approx(antes["duracao"], abs=2)


def test_manter_trecho_automatico_so_mexe_onde_tem_fala(live):
    """Pausa sem fala dentro da conversa continua saindo; a sugestao com fala vira "manter" como na tecla M do editor."""
    editar(live, trechos=[trecho(158, 182, motivo="sem_acao"), trecho(110, 150), trecho(200, 250)])
    d = mudar(live, "manter", inicio=160, fim=178)
    ts = ler(live)["trechos"]
    mantido = next(t for t in ts if t["acao"] == "manter")
    assert mantido["revisado"] and mantido["inicio"] <= 160 and mantido["fim"] >= 176 and d["saem"] == []
    assert [(t["inicio"], t["fim"]) for t in ts if t["acao"] == "cortar" and t["fim"] - t["inicio"] > 30] == [
        (110, 150),
        (200, 250),
    ]


def test_tirar_num_projeto_sem_trechos_nao_desliga_o_corte_de_pausas(live):
    """Um trecho do editor num projeto que nao tem nenhum desligaria o corte de pausas: o episodio sairia do tamanho da live."""
    editar(live)
    antes = ver(live)
    assert antes["pausas"]["valem"] and antes["pausas"]["n"] > 5
    d = mudar(live, "tirar", inicio=420, fim=434, motivo="conta de luz")
    e = ler(live)
    assert not e.get("trechos") and [c["motivo"] for c in e["remover"]] == ["conta de luz"]
    assert d["pausas"]["valem"] and d["duracao"] < antes["duracao"] and horas(d["saem"]) == [420] and not partidas(live)


def test_tirar_liga_a_sugestao_que_ja_existe(live):
    editar(live, trechos=[trecho(110, 150), trecho(418, 436, "manter", "papo_fora", nota="conta de luz")],
           remover=[corte(900, 911, "repetido", ativo=False)])  # fmt: skip
    d = mudar(live, "tirar", inicio=420, fim=434)
    assert horas(d["saem"]) == [420] and len(ler(live)["remover"]) == 1  # nao inventou corte novo
    d = mudar(live, "tirar", inicio=900, fim=910)
    assert horas(d["saem"]) == [420, 900] and [c.get("ativo", True) for c in ler(live)["remover"]].count(True) == 1


def test_tirar_a_introducao_funciona_mesmo_protegida(live):
    """Sugestao automatica nao mexe na introducao, mas o dono manda."""
    editar(live, trechos=[trecho(110, 150)])
    d = mudar(live, "tirar", inicio=40, fim=46)
    assert 40 in horas(d["saem"]) and not partidas(live)


@pytest.mark.parametrize("semente", range(12))
def test_nenhuma_palavra_sai_pela_metade(live, semente):
    """Manter e tirar em qualquer lugar, com cortes do Claude e do editor misturados, nunca partem palavra."""
    sorte = random.Random(semente)
    pos, remover, trechos = 0.0, [], []
    while pos < DUR - 60:  # cortes em horas quaisquer, mas em pausas (como o Claude e a analise entregam)
        a, b = pos + sorte.uniform(5, 60), pos + sorte.uniform(65, 130)
        (remover if sorte.random() < 0.5 else trechos).append((a, min(b, DUR)))
        pos = b
    livre = lambda t: min((w for w in _bordas()), key=lambda x: abs(x - t))  # noqa: E731
    trechos = [
        trecho(livre(a), livre(b), sorte.choice(["cortar", "manter"]), "sem_acao")
        for a, b in trechos
        if livre(b) > livre(a)
    ]
    editar(live, remover=[corte(livre(a), livre(b)) for a, b in remover if livre(b) > livre(a)], trechos=trechos)
    if partidas(live):  # a edicao sorteada ja partia (nao e o que se testa aqui)
        pytest.skip("edição sorteada já parte palavra")
    for _ in range(6):
        a = sorte.uniform(0, DUR - 40)
        try:
            mudar(live, sorte.choice(["manter", "tirar"]), inicio=a, fim=a + sorte.uniform(3, 40))
        except RuntimeError as e:  # tirou tudo
            assert "vazio" in str(e)
            return
        assert not partidas(live)


def _bordas():
    """Horas no meio das pausas entre as falas da live inventada."""
    return [0.0] + [(a + b) / 2 + 2 for (a, _), (b, _) in zip(FALAS, FALAS[1:]) if b - a > 12] + [DUR - 20.0]


# --------------------------------------------------------------------------- cartoes, efeitos, recapitulacao e pausas


def test_cartao_do_dono_vale_mais_e_da_para_desligar(live):
    editar(live, remover=[corte(480, 880, "espera o João")])
    c = ver(live)["cartoes"][0]
    assert c["ativo"] and "minutos" in c["texto"] and c["tirado"] > 380
    d = mudar(live, "cartao", tempo=c["tempo"], texto="  Uma   eternidade depois...  ", ativo=True)
    assert d["cartoes"][0]["texto"] == "Uma eternidade depois..." and d["cartoes"][0]["ativo"]
    d = mudar(live, "cartao", tempo=c["tempo"], texto="Uma eternidade depois...", ativo=False)
    assert not d["cartoes"][0]["ativo"] and len(ler(live)["costura"]["cartoes"]) == 1  # troca, nao acumula
    with pytest.raises(RuntimeError, match="Escreva o texto"):
        mudar(live, "cartao", tempo=c["tempo"], texto=" ", ativo=True)


def test_efeito_desligado_continua_na_lista_para_ligar_de_novo(live):
    from autoedit import eventos
    from autoedit.base import assinatura

    video = PASTA_SHORTS / f"{NOME}.mp4"
    (live / "analise" / eventos.ARQ_EVENTOS).write_text(json.dumps({"versao": eventos.VERSAO, "assinatura": assinatura(video),
        "eventos": [{"tipo": "grito", "inicio": 330.5, "fim": 332, "confianca": 0.9, "forca": 0.9}]}), encoding="utf-8")  # fmt: skip
    editar(live, remover=[corte(480, 880, "espera")])
    e = ver(live)["efeitos"]
    assert len(e) == 1 and e[0]["ligado"] and e[0]["prova"] == "a jangada afundou" and e[0]["nome"] != "falha"
    assert [x["ligado"] for x in mudar(live, "efeito", tempo=e[0]["tempo"], ligado=False)["efeitos"]] == [False]
    assert [x["ligado"] for x in mudar(live, "efeito", tempo=e[0]["tempo"], ligado=True)["efeitos"]] == [True]
    assert ler(live)["costura"]["efeitos_fora"] == []


def test_ligar_e_desligar_as_pausas(live):
    editar(live)
    cheio = ver(live)
    d = mudar(live, "pausas", ligado=False)
    assert (
        not d["pausas"]["ligadas"] and d["duracao"] == pytest.approx(DUR, abs=1) and ler(live)["cortar_pausas"] is False
    )
    d = mudar(live, "pausas", ligado=True)
    assert d["pausas"]["ligadas"] and d["duracao"] == cheio["duracao"]
    from nucleo.comum import carregar_config

    assert ver(live, cfg={**carregar_config(), "episodio_cortar_pausas": False})["pausas"]["ligadas"]  # vale por cima


def test_recapitulacao_diz_por_que_nao_entra(live):
    from autoedit.classificar_fala import VERSAO

    arq = live / "analise" / "fala.json"
    editar(live)
    assert (
        not ver(live)["recapitulacao"]["entra"] and ver(live)["recapitulacao"]["fora"] == ""
    )  # da para entender sozinho
    arq.write_text(
        json.dumps({**LEITURA, "versao": VERSAO, "depende_do_anterior": "o barco afundou"}), encoding="utf-8"
    )
    r = ver(live)["recapitulacao"]
    assert r["entra"] and r["por_que"] == "o barco afundou" and r["anterior"] is None  # quer entrar, mas de qual?
    r = mudar(live, "recapitulacao", quer=False)["recapitulacao"]
    assert not r["entra"] and r["escolha"] is False and "Você desligou" in r["fora"]
    r = mudar(live, "recapitulacao", quer=None)["recapitulacao"]
    assert r["entra"] and r["escolha"] is None


def test_escolher_o_episodio_anterior(live, tmp_path):
    outra = falado(PASTA_SHORTS / "Outra live", [(5, "o barco afundou")], 60)
    try:
        editar(live)
        r = mudar(live, "anterior", nome="Outra live")["recapitulacao"]
        assert r["anterior"]["nome"] == r["escolhido"] == "Outra live"
        for ruim in ("../fora", NOME, "não existe"):
            with pytest.raises(RuntimeError, match="Não dá para usar"):
                mudar(live, "anterior", nome=ruim)
        assert mudar(live, "anterior", nome="")["recapitulacao"]["escolhido"] == ""
    finally:
        shutil.rmtree(outra, ignore_errors=True)


# --------------------------------------------------------------------------- live separada em varios episodios


DOIS = [{"id": "e1", "inicio": 0, "fim": 700, "titulo": "A JANGADA", "origem": "manual"},
        {"id": "e2", "inicio": 700, "fim": DUR, "titulo": "O PORTÃO", "origem": "manual"}]  # fmt: skip


def test_cada_episodio_mostra_so_o_dele(live):
    from autoedit.classificar_fala import VERSAO

    (live / "analise" / "fala.json").write_text(
        json.dumps({**LEITURA, "versao": VERSAO, "depende_do_anterior": "o barco"})
    )
    editar(
        live,
        episodios=DOIS,
        remover=[corte(155, 200, "história"), corte(895, 915, "portão"), corte(1000, 1050, "anda")],
    )
    um, dois = ver(live, 1), ver(live, 2)
    assert [e["titulo"] for e in um["episodios"]] == ["A JANGADA", "O PORTÃO"] and (
        um["episodio"],
        dois["episodio"],
    ) == (1, 2)
    assert (
        horas(um["saem"]) == [160]
        and horas(dois["saem"]) == [900]
        and [x["motivo"] for x in dois["cortes"]] == ["portão", "anda"]
    )
    assert um["original"] == 700 and dois["original"] == 500 and um["duracao"] < 700
    # so o primeiro comeca com a live: "precisa saber do anterior" nao vale para o segundo (o anterior dele e o primeiro)
    assert any("o barco" in a["texto"] for a in um["avisos"]) and not any(
        "o barco" in a["texto"] for a in dois["avisos"]
    )
    r = dois["recapitulacao"]
    assert r["da_mesma_live"] and not r["entra"] and "abre o portão" in r["por_que"] and "mesma live" in r["fora"]
    assert mudar(live, "recapitulacao", 2, quer=True)["recapitulacao"]["entra"]
    assert ver(live, 1)["recapitulacao"]["escolha"] is None  # a escolha do 2 nao mudou o 1
    assert ver(live, 9)["episodio"] == 2  # episodio que nao existe: o ultimo


# --------------------------------------------------------------------------- as acoes da tela


def test_desfazer_volta_uma_a_uma(live):
    from interface_web.episodio import COPIA, desfazer, executar

    editar(live, remover=[corte(155, 200, "história")])
    original = ler(live)
    assert executar("episodio_revisar", {"p": NOME})["desfazer"] == 0
    d = executar("episodio_mudar", {"p": NOME, "o_que": "manter", "inicio": 160, "fim": 176})
    assert d["desfazer"] == 1 and d["saem"] == []
    d = executar("episodio_mudar", {"p": NOME, "o_que": "tirar", "inicio": 420, "fim": 434})
    assert d["desfazer"] == 2 and horas(d["saem"]) == [420]
    assert json.loads((live / COPIA).read_text(encoding="utf-8")) == original
    d = executar("episodio_desfazer", {"p": NOME})
    assert d["desfazer"] == 1 and d["saem"] == [] and horas(d["podem"]) == [160]
    assert desfazer(NOME, None)["desfazer"] == 0 and horas(ver(live)["saem"]) == [160]
    assert executar("outra_acao", {}) is None


def test_nao_desfaz_por_cima_do_editor(live):
    from interface_web.acoes import Aviso
    from interface_web.episodio import desfazer
    from interface_web.episodio import mudar as mudar_na_tela

    editar(live, remover=[corte(155, 200, "história")])
    mudar_na_tela(NOME, None, "manter", {"inicio": 160, "fim": 176})
    editar(live, remover=[corte(155, 201, "história")], titulo="O editor gravou no meio")
    with pytest.raises(Aviso, match="mudou por outro caminho"):
        desfazer(NOME, None)
    assert ler(live)["titulo"] == "O editor gravou no meio"
    with pytest.raises(Aviso, match="Não tem nada para desfazer"):
        desfazer(NOME, None)


def test_pedidos_errados_viram_aviso(live):
    from interface_web.acoes import Aviso, executar

    editar(live)
    for pedido in ({"o_que": "manter", "inicio": 50, "fim": 40}, {"o_que": "manter"}, {"o_que": "voar"},
                   {"o_que": "manter", "inicio": "x", "fim": 3}):  # fmt: skip
        r = executar("episodio_mudar", {"p": NOME, **pedido})
        assert r["ok"] is False and r["aviso"]
    assert executar("episodio_revisar", {"p": NOME, "episodio": "dois"})["ok"] is False
    assert Aviso  # (o acoes.executar transforma em {ok: False, aviso})
    assert ler(live)["remover"] == [] and executar("episodio_revisar", {"p": NOME})["ok"] is not False


def test_gerar_e_previa_do_episodio_pedido(live, monkeypatch):
    from interface_web import acoes

    rodados = []
    monkeypatch.setattr(acoes, "rodar_script", lambda *a, **k: rodados.append(a[2:]) or type("T", (), {"id": 7})())
    for acao, k in (("gerar_episodio", None), ("gerar_episodio", 2), ("previa_episodio", None), ("previa_episodio", 2)):
        assert acoes.executar(acao, {"p": NOME, "episodio": k})["tarefa"] == 7
    assert rodados == [(), ("--episodio", 2), ("--previa", 600), ("--previa", 600, "--episodio", 2)]


def test_a_previa_de_uma_live_separada_e_de_um_episodio(monkeypatch):
    from videos_longos import editar_episodio as ee

    pedidos = []
    monkeypatch.setattr(ee, "do_episodio", lambda ctx, k: pedidos.append(k) or {**ctx, "episodio": k})
    monkeypatch.setattr(ee, "com_costura", lambda ctx: (_ for _ in ()).throw(KeyboardInterrupt))  # para aqui
    for args, lista in (
        (["p", "--previa", "600", "--episodio", "2"], DOIS),
        (["p", "--previa"], DOIS),
        (["p", "--previa"], DOIS[:1]),
    ):
        _, modo, valor = ee.ler_argumentos(args)
        assert modo == "previa" and valor == 600
        with pytest.raises(KeyboardInterrupt):
            ee.modo_previa({"episodios": lista}, valor, ee.episodio_da_previa(args))
    assert pedidos == [2, 1]  # separada sem numero = o primeiro; live de um episodio so = como sempre


def test_montar_a_recapitulacao(live, monkeypatch):
    from interface_web import episodio as tela
    from interface_web.acoes import Aviso
    from nucleo import claude_local

    rodados = []
    monkeypatch.setattr(tela, "rodar_script", lambda *a, **k: rodados.append(a[2:]) or type("T", (), {"id": 9})())
    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    with pytest.raises(Aviso, match="Claude Code"):
        tela.recapitular(NOME, None)
    monkeypatch.setattr(claude_local, "disponivel", lambda: True)
    assert tela.executar("episodio_recapitular", {"p": NOME, "episodio": 2}) == {"tarefa": 9} and rodados == [
        ("--episodio", 2)
    ]
    monkeypatch.setattr(tela, "tarefas", lambda: [{"nome": tela.RECAPITULAR, "projeto": NOME, "situacao": "rodando"}])
    with pytest.raises(Aviso, match="já está sendo montada"):
        tela.recapitular(NOME, None)


# --------------------------------------------------------------------------- o numero da tela e o da geracao


def test_o_editor_e_o_cartao_contam_os_cortes_do_claude(live):
    """Antes, com trechos do editor E cortes do Claude, o editor e o cartao do projeto diziam uma duracao maior que a do video."""
    from interface_web import servidor
    from nucleo.etapas import _resumo_edicao
    from videos_longos.pedido_edicao import ler_edicao, montar_plano

    editar(
        live,
        remover=[corte(600, 700, "anda"), corte(800, 820, "desligado", ativo=False)],
        trechos=[trecho(200, 250), trecho(650, 720)],
    )
    plano = montar_plano(ler_edicao(live, DUR)[0], DUR, Fraction(30))
    certo = plano["dur_final"]
    assert certo == pytest.approx(DUR - 50 - 120, abs=0.1)
    assert servidor.dados_editor(live)["duracao_final"] == pytest.approx(certo, abs=0.1)
    assert _resumo_edicao(live / "edicao.json")["final"] == pytest.approx(certo, abs=0.1)
    assert ver(live)["duracao"] == pytest.approx(certo, abs=3)  # a costura guarda as palavras coladas nas emendas


def test_quem_gera_sem_a_tela_tambem_ve_as_conversas(live, capsys, monkeypatch):
    from videos_longos import editar_episodio as ee
    from videos_longos import revisao_episodio as rev

    editar(live, remover=[corte(155, 200, "história do pão"), corte(415, 440, "conta")])
    ctx = rev.contexto(live)
    geracao = {"pasta": live, "dados": ctx["dados"], "plano": ctx["plano"], "dur": DUR, "episodios": ctx["episodios"]}
    ee.conversas_que_saem(geracao)
    texto = capsys.readouterr().out
    assert "Conversas que saem deste episódio: 2 (" in texto
    assert texto.index("o moleque comeu o pão") < texto.index("conta de luz")  # a maior primeiro
    ee.conversas_que_saem({**geracao, "plano": {**ctx["plano"], "trechos_base": [(0, DUR * 30)]}})
    assert "Nenhuma conversa sai" in capsys.readouterr().out
    ee.conversas_que_saem({**geracao, "dados": {**ctx["dados"], "versao_edicao": "melhores"}})
    assert capsys.readouterr().out == ""  # nos melhores momentos quase tudo sai de proposito: dizer "nenhuma" seria mentira
    monkeypatch.setattr(rev, "conversas_na_geracao", lambda *a: 1 / 0)
    ee.conversas_que_saem(geracao)  # nunca impede o episodio de sair
    assert "Não consegui listar" in capsys.readouterr().out


def test_edicao_do_claude_conta_o_que_o_studio_ajustou(live):
    """Pela automacao: conversa que o Claude tirou vira sugestao, e ele fica sabendo."""
    from interface_web.automacao import salvar_edicao

    edicao = {"titulo": "A CHAVE DO CASTELO", "descricao": "x", "tags": ["a"], "capitulos": [{"tempo": "00:00:40", "titulo": "Começo"}],
              "remover": [corte(155, 200, "papo"), corte(600, 700, "anda pelo mapa")]}  # fmt: skip
    r = salvar_edicao(NOME, edicao)
    assert any("conversa" in a.lower() for a in r["avisos"]) and "episodio_revisar" in r["texto"]
    d = ver(live)
    assert (
        d["saem"] == []
        and horas(d["podem"]) == [160]
        and [c["ligado"] for c in d["cortes"]] == [True, False, True, True]
    )  # fmt: skip  (so a conversa voltou: o silencio em volta dela continua saindo)


# --------------------------------------------------------------------------- 2a revisao: cliques repetidos e pontas de corte


def fala_colada(a, b):
    """Palavras de 0,3 s com 50 ms entre elas: nenhuma pausa boa la dentro."""
    n = int((b - a) / 0.35)
    return [(round(a + k * 0.35, 3), round(a + k * 0.35 + 0.3, 3)) for k in range(n)]


def test_manter_tirar_manter_nao_estraga_a_edicao():
    """O 3o clique criava um corte de tamanho zero: a revisao nao abria mais e o episodio nao gerava."""
    from videos_longos import pedido_edicao as pe
    from videos_longos import revisao_episodio as rev

    palavras = [
        (*w, "x") for a, b in ((1, 38.5), (40.955, 54.9), (58.115, 118)) for w in fala_colada(a, b)
    ]  # fmt: skip
    dados = {"cortes": [{"inicio": "00:00:20", "fim": "00:01:30", "motivo": "papo"}], "trechos": []}
    rev.manter(dados, 40.655, 54.855, palavras, 120)
    rev.tirar(dados, 40.66, 54.85, palavras, 120)
    rev.manter(dados, 40.655, 54.855, palavras, 120)
    out, erros, _ = pe.normalizar({**dados, "titulo": "T"}, 120)
    assert not erros
    assert [c.get("ativo", True) for c in out["cortes"]] == [True, False, True]


def test_tirar_conversa_sem_pausa_dentro_tira_a_fala_toda():
    """A ponta do corte procurava uma pausa ate 4 s para dentro, e a geracao andava mais 2 s: a conversa curta ficava."""
    from videos_longos import pedido_edicao as pe
    from videos_longos import revisao_episodio as rev

    palavras = [(*w, "x") for a, b in ((1, 38.9), (39.1, 42.9), (43.9, 48.5), (49.5, 118)) for w in fala_colada(a, b)]
    dados = {"cortes": [{"inicio": 30, "fim": 46, "motivo": "papo", "ativo": False}], "cortar_pausas": False}
    rev.tirar(dados, 40, 46, palavras, 120)
    pronto, erros, _ = pe.normalizar({**dados, "titulo": "T"}, 120)  # a marca "justo" passa pela leitura do arquivo
    assert not erros
    plano = pe.montar_plano(pronto, 120, Fraction(30), [w[:2] for w in palavras], {"episodio_ajuste_silencio": 2.0})
    ficam = [(float(q / plano["fps"]), float((q + n) / plano["fps"])) for q, n in plano["trechos"]]
    dela = [w for w in palavras if w[0] >= 40 and w[1] <= 46]
    assert dela and not [w for w in dela if any(a <= w[0] + 0.03 and w[1] - 0.03 <= b for a, b in ficam)]


def test_corte_curto_do_claude_nao_parte_palavra():
    from videos_longos import pedido_edicao as pe

    for semente in range(150):
        sorte, t, palavras = random.Random(semente), 0.3, []
        while t < 58:
            fim = t + sorte.uniform(0.15, 0.7)
            palavras.append((round(t, 3), round(fim, 3)))
            t = fim + (sorte.uniform(0, 0.1) if sorte.random() < 0.8 else sorte.uniform(0.3, 1.5))
        a = sorte.randint(5, 40)
        dados = {"cortes": [{"inicio": a, "fim": a + sorte.randint(1, 3), "motivo": "x"}], "cortar_pausas": False}
        plano = pe.montar_plano(dados, 60, Fraction(30), palavras, {"episodio_ajuste_silencio": 2.0})
        ficam = [(float(q / plano["fps"]), float((q + n) / plano["fps"])) for q, n in plano["trechos"]]
        for i, f in palavras:
            dentro = sum(max(0, min(f, y) - max(i, x)) for x, y in ficam)
            assert dentro < 0.04 or dentro > f - i - 0.04, (semente, i, f, dentro)


def test_a_escolha_do_cartao_segue_o_corte_quando_a_ponta_anda():
    """O dono desliga (ou escreve) o cartao e depois mexe nas pausas: o fim do corte anda, e a escolha dele continua."""
    from videos_longos import costura
    from videos_longos import revisao_episodio as rev

    dados = {}
    rev.cartao(dados, 188.0, "Fui comer", True, de=41.0)
    emendas = [{"k": 1, "a": 41.0, "b": 180.0}, {"k": 2, "a": 260.0, "b": 400.0}]
    assert costura._cartoes_do_dono(emendas, dados["costura"]["cartoes"])[1]["texto"] == "Fui comer"
    rev.cartao(dados, 180.0, "Outro texto", True, de=41.0)  # mudou de novo: troca, nao junta dois
    assert [c["texto"] for c in dados["costura"]["cartoes"]] == ["Outro texto"]
    outro = [{"k": 1, "a": 10.0, "b": 45.0}, {"k": 2, "a": 260.0, "b": 400.0}]  # so encosta: nao e o mesmo corte
    assert not costura._cartoes_do_dono(outro, dados["costura"]["cartoes"])


@pytest.mark.parametrize("texto", ["", '{"versao": 3, "remover": [', "[]"])
def test_mudar_nao_grava_por_cima_de_edicao_estragada(live, texto):
    from videos_longos import revisao_episodio as rev

    (live / "edicao.json").write_text(texto, encoding="utf-8")
    with pytest.raises(rev.NaoDa):
        rev.mudar(live, None, "pausas", {"ligado": True})
    assert (live / "edicao.json").read_text(encoding="utf-8") == texto


@pytest.mark.lento
def test_assistir_a_conversa_antes_de_decidir(live, monkeypatch, tmp_path):
    """No navegador: o aviso mostra a hora e a duração, o "Assistir" toca o pedaço certo e não mexe em nada."""
    import subprocess

    sync = pytest.importorskip("playwright.sync_api")
    if not shutil.which("ffmpeg"):
        pytest.skip("precisa do ffmpeg")
    from interface_web import acoes, servidor
    from interface_web import episodio as tela

    filme = tmp_path / "live.webm"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=64x36:r=2", "-t", "1200", "-g", "4",
                    "-c:v", "libvpx", "-deadline", "realtime", str(filme)], check=True)  # fmt: skip
    monkeypatch.setattr(tela, "_video", lambda _p: str(filme))
    monkeypatch.setattr(acoes, "_arquivo_permitido", lambda c: filme)
    editar(live, remover=[corte(155, 200, "história do pão")])
    antes = (live / "edicao.json").read_bytes()
    motor = servidor.iniciar()
    with sync.sync_playwright() as p:
        chromium = Path("/opt/pw-browsers/chromium")
        nav = p.chromium.launch(**({"executable_path": str(chromium)} if chromium.exists() else {"channel": "msedge"}))
        pag = nav.new_page(viewport={"width": 1440, "height": 860})
        pag.goto(f"http://127.0.0.1:{motor.server_address[1]}/")
        pag.wait_for_function("window.app && app.janelas")
        pag.evaluate("(n) => { app.janelas.revisarEpisodioLista(n); }", live.name)
        aviso = pag.locator(".epi-aviso", has_text="Uma conversa que parece boa")
        assert "02:40 da live" in aviso.locator("small").inner_text() and "dura" in aviso.locator("small").inner_text()
        aviso.locator("[data-ver]").click()
        pag.wait_for_function("(t => t >= 159 && t < 175)(document.querySelector('[data-video]').currentTime)")
        assert "ativo" in aviso.get_attribute("class") and "02:40 da live" in pag.inner_text(".epi-detalhe")
        assert (live / "edicao.json").read_bytes() == antes, "assistir não muda nada"
        if os.environ.get("FOTO"):
            pag.wait_for_timeout(400)
            pag.screenshot(path=os.environ["FOTO"])
        aviso.locator("[data-aviso]").click()
        aviso.wait_for(state="detached")
        assert (live / "edicao.json").read_bytes() != antes
        nav.close()
    motor.shutdown()
