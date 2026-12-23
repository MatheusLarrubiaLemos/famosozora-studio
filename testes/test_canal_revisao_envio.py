# O QUE A REVISAO DO CANAL ACHOU (1.24.0), parte 1: envio direto. Dois envios ao mesmo tempo, data que nao mudava, resposta que
# se perde e troca de conta. O Google e de mentira.
# ruff: noqa: F811  (as fixtures vem de outro teste)
import http.client
import threading
import time
from datetime import timedelta

import pytest
from test_canal_envio import _esperar, _pegar, _status, direto, g, por  # noqa: F401 (g, por e direto sao fixtures)

from canal import api, cofre, envio, login, videos
from interface_web import acoes, automacao, paginas
from interface_web import envio as tela
from nucleo.trava import trava
from publicacao import fila
from publicacao.horario import agora, em_brasilia, para_caixa


def Q(_t):
    """Ninguem ouve os avisos."""


def _yt(g):
    return videos.quando(_status(g)["publishAt"])


def _agendado(direto, por, **k):
    item = por(**k)
    envio.enviar_marcados(Q)
    _pegar(item)
    return fila.pegar(item["id"])


def test_mudar_data_com_a_tela_aberta(direto, por, monkeypatch):
    monkeypatch.setattr("publicacao.rascunhos.marcar_no_projeto", lambda _i: None)
    item = _agendado(direto, por)
    tela.mudar_data(item["id"], para_caixa(agora() + timedelta(days=9)))
    paginas.conferir_fila()  # a tela chama "fila" logo depois do botao (telas.js: this.carregar())
    envio.enviar_marcados(Q)  # o processo, que demora ~1 s para abrir
    paginas.conferir_fila()
    it = fila.pegar(item["id"])
    assert em_brasilia(it["horario"]) == em_brasilia(_yt(direto))


def test_mudar_data_a_tela_confere_no_meio(direto, por, monkeypatch):
    monkeypatch.setattr("publicacao.rascunhos.marcar_no_projeto", lambda _i: None)
    item = _agendado(direto, por)
    tela.mudar_data(item["id"], para_caixa(agora() + timedelta(days=9)))
    real = envio.Envio.completar
    monkeypatch.setattr(envio.Envio, "completar", lambda self: (real(self), fila.conferir()))
    envio.enviar_marcados(Q)
    fila.conferir()
    it = fila.pegar(item["id"])
    assert em_brasilia(it["horario"]) == em_brasilia(_yt(direto))


def test_completar_com_a_tela_aberta(direto, por, monkeypatch):
    monkeypatch.setattr("publicacao.rascunhos.marcar_no_projeto", lambda _i: None)
    direto.falhas.append(("thumbnails/set", 400, {"error": {"code": 400, "errors": [{"reason": "x"}], "message": "x"}}))
    item = _agendado(direto, por)
    assert item["avisos"] and not direto.thumbs
    tela.completar([item["id"]])
    paginas.conferir_fila()
    envio.enviar_marcados(Q)
    assert direto.thumbs, "a thumb continua faltando"


def test_mudou_no_youtube_mas_a_resposta_se_perdeu(direto, por, monkeypatch):
    item = _agendado(direto, por)
    a = em_brasilia(item["horario"])
    tela.mudar_data(item["id"], para_caixa(agora() + timedelta(days=9)))
    real = direto.responder

    def cai(m, c, q, corpo, cab):
        r = real(m, c, q, corpo, cab)
        return (None, {}, b"") if m == "PUT" and c.endswith("/videos") else r

    direto.responder = cai
    envio.enviar_marcados(Q)
    direto.responder = real
    it = _pegar(item)
    tela.mudar_data(item["id"], para_caixa(a))
    fila.conferir()  # o dono desiste e volta para a data de antes
    envio.enviar_marcados(Q)
    it = _pegar(item)
    assert em_brasilia(it["horario"]) == em_brasilia(_yt(direto))


def test_pc_dormiu_entre_conferir_e_marcar(g, por, monkeypatch):
    por()
    real, relogio = envio.conferir_privado, envio.agora

    def dormiu(codigo, *a, **k):
        r = real(codigo, *a, **k)
        if not k.get("acabou_de_subir"):
            monkeypatch.setattr(envio, "agora", lambda: relogio() + timedelta(days=3))  # tampa fechada 3 dias
        return r

    monkeypatch.setattr(envio, "conferir_privado", dormiu)
    envio.enviar_marcados(Q)
    st = _status(g)
    assert not st.get("publishAt") or videos.quando(st["publishAt"]) > envio.agora()


def test_resposta_cortada_no_meio(g, por, monkeypatch):
    por()
    por("Dois", dias=3, tamanho=3600)
    real, n = api.comum.abrir_url, []

    class R:
        status, headers = 200, {}

        def __enter__(s):
            return s

        def __exit__(s, *a):
            pass

        def read(s):
            raise http.client.IncompleteRead(b"x", 10)

    def abrir(url, *a):
        if "thumbnails" in url and not n:
            n.append(1)
            return R()
        return real(url, *a)

    monkeypatch.setattr(api.comum, "abrir_url", abrir)
    assert envio.enviar_marcados(Q)["foram"] == 2


def test_desligar_apaga_enderecos_de_envio(g):
    from interface_web import canal as tc

    envio._guardar_sessao("x", {"endereco": "https://x/sessao", "marca": [], "em": time.time()})
    tc.desligar()
    assert cofre.ler("envios") is None


def test_desligar_e_ligar_outra_conta_exige_teste(direto):
    from interface_web import canal as tc

    tc.desligar()
    login.entrar(publicar=True, abrir=direto.navegador())
    assert tela.modo() == "claude", "vai direto sem teste neste canal"


def test_pedido_recusado_gasta_cota(g):
    for _ in range(3):
        g.falhas.append(("/videos", 404, g._erro(404, "videoNotFound")))
        with pytest.raises(api.ErroCanal):
            videos.detalhes(["x"])
    assert api.cota()["usou"] >= 3


def _gasta(n):
    for _ in range(n):
        api._gastar("GET", api.YOUTUBE + "videos")


def test_cota_com_dois_processos(g):
    api._gastar("GET", api.YOUTUBE + "videos")
    ini = api.cota()["usou"]
    ps = [threading.Thread(target=_gasta, args=(200,)) for _ in range(2)]
    [p.start() for p in ps]
    [p.join(30) for p in ps]
    assert api.cota()["usou"] - ini == 400


@pytest.mark.parametrize("atraso", [0.05, 0.3])
def test_dois_processos_com_internet_de_verdade(g, por, atraso):
    """cada resposta demora 0,2 s; o segundo processo abre 'atraso' s depois do primeiro"""
    por()
    real = g.responder

    def lento(*a):
        time.sleep(0.2)
        return real(*a)

    g.responder = lento
    ps = [threading.Thread(target=envio.enviar_marcados, args=(Q,)) for _ in range(2)]
    ps[0].start()
    time.sleep(atraso)
    ps[1].start()
    [p.join(40) for p in ps]
    assert len(g.videos) == 1


def test_a_tela_confere_enquanto_o_processo_abre(direto, por, monkeypatch, tmp_path):
    """abrir um processo leva uns 50 ms: a tela relida nesse instante nao pode abrir outro"""
    monkeypatch.setattr("publicacao.pacote.PASTA_PUBLICAR", tmp_path / "publicar")
    monkeypatch.setattr("publicacao.rascunhos.marcar_no_projeto", lambda _i: None)
    item = por(status="erro")
    rapido = tela.rodar_script
    abrindo = threading.Event()

    def rodar(*a, **k):
        abrindo.set()
        time.sleep(0.05)
        return rapido(*a, **k)

    monkeypatch.setattr(tela, "rodar_script", rodar)
    t = tela.mandar([item])
    abrindo.wait(5)
    paginas.conferir_fila()
    _esperar(t.id)
    assert len(direto.rodou) == 1


def test_confirmar_duas_vezes(direto, por, monkeypatch, tmp_path):
    monkeypatch.setattr("publicacao.pacote.PASTA_PUBLICAR", tmp_path / "publicar")
    item = por(status="na fila", modo="", pacote="")
    fila.remover(item["id"])
    r = paginas.abrir_revisao([item])
    campos = {k: r["itens"][0][k] for k in ("titulo", "horario", "descricao", "tags", "playlist", "thumb")}
    from interface_web import embalagem

    real = embalagem.que_param
    monkeypatch.setattr("publicacao.conferencia.que_param", lambda itens: [])
    b = threading.Barrier(2)
    monkeypatch.setattr(embalagem, "que_param", lambda i: (b.wait(5), real(i))[1])
    out = []

    def clicar():
        try:
            out.append(paginas.confirmar_revisao(r["id"], {item["id"]: dict(campos)}))
        except Exception as e:
            out.append(repr(e))

    ts = [threading.Thread(target=clicar) for _ in range(2)]
    [t.start() for t in ts]
    [t.join(10) for t in ts]
    assert len(fila.itens()) == 1


@pytest.mark.parametrize(
    "acao",
    [
        "envio_data",
        "envio_testar",
        "envio_escolher",
        "envio_completar",
        "canal_corrigir",
        "canal_desligar",
        "canal_ligar",
        "canal_contas",
        "canal_chat",
        "canal_peso",
        "canal_final",
        "fila_mandar_de_novo",
        "revisao_confirmar",
        "acabamento_fazer",
    ],
)
def test_ponte_barra(direto, por, acao):
    r = automacao.executar(acao, {"ids": ["x"], "fazer": "aplicar", "codigos": ["x"]})
    assert r["ok"] is False and "não funciona" in r["aviso"]


def test_segunda_janela_do_studio_nao_comeca_outro_envio(direto, por):
    item = por()
    with trava(api.pasta_dados() / envio.TRAVA) as minha:  # a outra janela esta enviando
        assert minha and tela.ao_abrir() == [] and direto.rodou == []
        with pytest.raises(acoes.Aviso, match="sendo enviado"):
            tela.barrar_enviando([item])
        from interface_web import canal as tc

        with pytest.raises(acoes.Aviso, match="Pare o envio"):
            tc.desligar()
    tela.ao_abrir()
    assert len(direto.rodou) == 1


def test_outro_canal_nao_recebe_nada(g, por):
    from nucleo.comum import gravar_json

    por()
    api.pasta_dados().mkdir(parents=True, exist_ok=True)
    gravar_json(api.pasta_dados() / envio.TESTE, {"codigo": "x", "canal": "outro"})
    r = envio.enviar_marcados(Q)
    assert r["foram"] == 0 and "outro canal" in r["erros"][0] and not g.videos


def test_segredo_nao_vaza(g, por, tmp_path, capsys):
    from google_de_mentira import RENOVAR, SEGREDO

    from nucleo import relato_bug

    por()
    g.parar_envio_em = 1500
    envio.QUEDAS, q = 0, envio.QUEDAS
    try:
        print(envio.enviar_marcados())
    finally:
        envio.QUEDAS = q
    login.sair()
    texto = (
        capsys.readouterr().out
        + relato_bug.montar_texto("x", {})
        + "".join(
            f.read_text(errors="replace")
            for f in tmp_path.rglob("*")
            if f.is_file() and f.suffix not in (".cofre", ".mp4") and f.name != "client.json"
        )
    )
    assert not [s for s in (SEGREDO, RENOVAR, "Bearer", "/sessao/", "acesso-") if s in texto]
