# O ENVIO DIRETO (canal/envio.py e interface_web/envio.py) contra o Google de mentira: sempre privado, a data so no fim e no
# futuro, continua de onde parou, nunca duas vezes, e o que falhou no meio nao impede o resto.
import json
import time
from datetime import timedelta
from pathlib import Path

import pytest
from google_de_mentira import SEGREDO, GoogleDeMentira, video

from canal import api, cofre, envio, login
from interface_web import acoes, automacao, paginas
from interface_web import envio as tela
from nucleo.comum import CANAL_URL, LINK_DO_LONGO
from publicacao import fila, rascunhos  # noqa: F401 (guarda a pasta dos projetos ao abrir)
from publicacao.horario import agora, para_caixa

PNG = b"\x89PNG imagem"


@pytest.fixture
def g(monkeypatch, tmp_path):
    from nucleo import comum

    monkeypatch.setattr(cofre, "DADOS_APP", tmp_path / "app")
    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path / "trabalho")
    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "configuracoes")
    monkeypatch.setattr(envio, "_dormir", lambda _s: None)
    monkeypatch.setattr(envio, "_envios", {})
    monkeypatch.setattr(envio, "PEDACO", 1000)
    monkeypatch.setattr(acoes, "_tarefas", {})
    monkeypatch.setattr(tela, "_recomecou", {})
    ajustes = {}
    monkeypatch.setattr(tela, "ler_ajustes", lambda: ajustes)
    monkeypatch.setattr(tela, "salvar_ajustes", ajustes.update)
    s = GoogleDeMentira()
    s.ligar(monkeypatch)
    s.ajustes = ajustes
    arq = tmp_path / "client.json"
    arq.write_text(json.dumps({"installed": {"client_id": "1.apps.googleusercontent.com", "client_secret": SEGREDO}}))
    login.guardar_credencial(arq)
    login.entrar(publicar=True, abrir=s.navegador())
    s.pedidos.clear()
    yield s
    s.fechar()


@pytest.fixture
def por(g, tmp_path):
    """Poe um video na fila, ja marcado para o envio direto."""

    def fazer(nome="Um episódio", tipo="longo", tamanho=3500, dias=2, pacote=True, **extra):
        arq = tmp_path / f"{nome}.mp4"
        arq.write_bytes((nome.encode() * tamanho)[:tamanho])
        pasta = tmp_path / "pacotes" / nome
        pasta.mkdir(parents=True)
        if tipo == "longo":
            (pasta / "thumb.png").write_bytes(PNG)
        campos = {"pacote": str(pasta), "status": "enviando", "modo": "direto", "tags": ["jogo"], **extra}
        item = fila.novo_item(tipo, "", arq, nome, agora() + timedelta(days=dias), **campos)
        return fila.adicionar([item])[0]

    return fazer


def _status(g):
    return next(iter(g.videos.values()))["status"]


def _partes(g):
    """Os pedidos que mudam alguma coisa, em ordem."""
    return [
        (m, c.split("/v3/")[-1]) for m, c, *_ in g.pedidos if m != "GET" and "/sessao/" not in c and "/trocar" not in c
    ]


def _pegar(item):
    fila.conferir()
    return fila.pegar(item["id"])


# ------------------------------------------------------------------ o caminho certo
def test_sobe_privado_e_marca_a_data_so_no_fim(g, por, tmp_path):
    srt = tmp_path / "ep.pt.srt"
    srt.write_bytes("1\n00:00:01,000 --> 00:00:02,000\nOlá\n".encode())
    item = por(playlist="Série nova", legendas=[str(srt)])
    assert envio.enviar_marcados(lambda _t: None) == {"foram": 1, "erros": []}
    e = g.envios["s0"]
    assert e["bytes"] == Path(item["video"]).read_bytes()
    assert e["dados"]["status"]["privacyStatus"] == "private" and "publishAt" not in e["dados"]["status"]
    assert _partes(g) == [("POST", "videos"), ("POST", "thumbnails/set"), ("POST", "playlists"), ("POST", "playlistItems"),
                          ("POST", "captions"), ("PUT", "videos")]  # fmt: skip
    st = _status(g)
    assert st["privacyStatus"] == "private" and st["publishAt"].endswith("Z") and st["embeddable"] is True
    assert g.playlists_novas == {"Série nova": "public"} and list(g.thumbs.values()) == [PNG]
    assert g.legendas[0][1:] == ("pt-BR", srt.read_bytes())
    pronto = _pegar(item)
    assert (
        pronto["status"] == "agendado"
        and pronto["link"].startswith("https://youtu.be/envio")
        and not pronto.get("avisos")
    )
    assert cofre.ler("envios") is None


def test_o_short_leva_o_link_do_longo_que_vai_antes(g, por):
    longo = por(dias=3)
    por("Um Short", "short", 900, dias=1, descricao=f"Completo: {LINK_DO_LONGO}", link_do_longo=longo["id"])
    por("Outro Short", "short", 800, dias=2, descricao=f"Completo: {LINK_DO_LONGO}", link_do_longo="sumiu")
    assert envio.enviar_marcados(lambda _t: None)["foram"] == 3
    textos = [e["dados"]["snippet"]["description"] for e in g.envios.values()]
    assert textos == ["", f"Completo: {_pegar(longo)['link']}", f"Completo: {CANAL_URL}"]


def test_trava_que_impede_video_publico(g, por):
    partes, corpo = envio.corpo_do_video(por())
    corpo["status"]["privacyStatus"] = "public"
    with pytest.raises(RuntimeError):
        envio._comecar(Path(fila.itens()[0]["video"]), partes, corpo, True)
    assert not g.envios


def test_youtube_deixou_visivel_volta_para_privado_e_para_tudo(g, por):
    g.sobe_como = "public"
    um, dois = por("Um"), por("Dois", dias=3)
    r = envio.enviar_marcados(lambda _t: None)
    assert r["foram"] == 0 and len(g.envios) == 1 and _status(g)["privacyStatus"] == "private"
    assert "visível" in _pegar(um)["erro"] and "nem tentado" in _pegar(dois)["erro"]


# ------------------------------------------------------------------ a data
def test_data_que_ja_passou_nunca_vai_para_o_youtube(g, por, monkeypatch):
    item = por(dias=-1)
    envio.enviar_marcados(lambda _t: None)
    assert not g.envios and "já passou" in _pegar(item)["erro"]


def test_o_horario_passou_durante_o_envio(g, por, monkeypatch):
    item, comeco = por(), envio.agora()
    completar = envio.Envio.completar

    def demorado(self):
        completar(self)
        monkeypatch.setattr(envio, "agora", lambda: comeco + timedelta(days=3))

    monkeypatch.setattr(envio.Envio, "completar", demorado)
    envio.enviar_marcados(lambda _t: None)
    assert _status(g)["privacyStatus"] == "private" and "publishAt" not in _status(g)
    r = _pegar(item)
    assert r["status"] == "erro" and "já passou" in r["erro"] and r["link"]


def test_tirou_da_fila_no_meio_fica_privado_sem_data(g, por, monkeypatch):
    item = por()
    monkeypatch.setattr(envio.Envio, "completar", lambda self: fila.remover(item["id"]))
    assert "tirou" in envio.enviar_marcados(lambda _t: None)["erros"][0]
    assert "publishAt" not in _status(g)


def test_mudado_no_youtube_pelo_dono_o_studio_nao_mexe(g, por, monkeypatch):
    item = por()

    def dono(self):
        g.videos[self.codigo]["status"]["privacyStatus"] = "public"

    monkeypatch.setattr(envio.Envio, "completar", dono)
    envio.enviar_marcados(lambda _t: None)
    assert _status(g)["privacyStatus"] == "public" and "alguém mudou" in _pegar(item)["erro"]


# ------------------------------------------------------------------ continuar e nao repetir
def test_a_internet_cai_e_continua_do_mesmo_byte(g, por):
    por()
    g.parar_envio_em = 1700
    assert envio.enviar_marcados(lambda _t: None)["foram"] == 1
    assert len(g.envios) == 1 and len(g.envios["s0"]["bytes"]) == 3500


def test_o_pc_desligou_e_continua_no_outro_dia(g, por, monkeypatch):
    item = por()
    g.parar_envio_em = 1700
    monkeypatch.setattr(envio, "_dormir", lambda _s: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        envio.enviar_marcados(lambda _t: None)
    assert "/sessao/s0" in cofre.ler("envios")[item["id"]]["endereco"]
    monkeypatch.setattr(envio, "_dormir", lambda _s: None)
    assert envio.enviar_marcados(lambda _t: None)["foram"] == 1 and len(g.envios) == 1


def test_o_endereco_do_envio_so_fica_no_cofre(g, por, tmp_path, monkeypatch):
    por()
    g.falhas = [("/sessao/", 400, g._erro(400, "badRequest"))]
    ditos = []
    envio.enviar_marcados(ditos.append)
    textos = "".join(ditos) + "".join(p.read_text(errors="ignore") for p in tmp_path.rglob("*.json"))
    assert "/sessao/" not in textos and "Bearer" not in textos


def test_sessao_vencida_comeca_outra(g, por):
    por()
    g.falhas = [("/sessao/", 404, {})]
    assert envio.enviar_marcados(lambda _t: None)["foram"] == 1
    assert len(g.envios) == 2 and len(g.videos) == 1


@pytest.mark.parametrize("medido", [True, False])
def test_subiu_mas_a_resposta_se_perdeu_nao_sobe_de_novo(g, por, medido):
    por()
    g.perder_a_resposta = True
    responder = g.responder

    def esqueceu(metodo, caminho, q, corpo, cab):  # terminado, o endereco do envio deixa de existir
        if caminho.startswith("/sessao/") and g.videos:
            if not medido:
                next(iter(g.videos.values()))["fileDetails"].pop("fileSize", None)
            return 404, {}, {}
        return responder(metodo, caminho, q, corpo, cab)

    g.responder = esqueceu
    assert envio.enviar_marcados(lambda _t: None)["foram"] == 1
    assert len(g.videos) == 1 and len(g.envios) == 1


def test_o_mesmo_arquivo_ja_esta_no_canal(g, por):
    item = por()
    g.videos["antigo"] = video("antigo", "Mandado à mão", fileDetails={"fileSize": "3500"})
    envio.enviar_marcados(lambda _t: None)
    r = _pegar(item)
    assert not g.envios and "já está no canal" in r["erro"] and "youtu.be/antigo" in r["erro"]


def test_mandar_de_novo_faz_so_o_que_falta(g, por):
    item = por(playlist="Shorts")
    g.falhas = [("thumbnails", 400, g._erro(400, "invalidImage"))]
    envio.enviar_marcados(lambda _t: None)
    r = _pegar(item)
    assert r["status"] == "agendado" and "a thumb não entrou" in r["avisos"][0]
    fila.atualizar(item["id"], status="enviando")
    Path(r["pacote"], "resultado.json").unlink()
    g.pedidos.clear()
    envio.enviar_marcados(lambda _t: None)
    assert _partes(g) == [("POST", "thumbnails/set")] and _pegar(item)["avisos"] == []


def test_video_refeito_depois_de_enviado(g, por):
    item = por()
    envio.enviar_marcados(lambda _t: None)
    Path(item["video"]).write_bytes(b"outro video")
    fila.atualizar(item["id"], status="enviando")
    envio.enviar_marcados(lambda _t: None)
    assert "refeito" in " ".join(_pegar(item).get("avisos") or []) and len(g.envios) == 1


def test_pacote_de_outro_item_nao_vale(g, por):
    item = por()
    Path(item["pacote"], "envio.json").write_text(json.dumps({"id": "outro", "codigo": "antigo"}))
    assert envio.enviar_marcados(lambda _t: None)["foram"] == 1 and len(g.envios) == 1


def test_cota_acabou_para_e_explica_nos_outros(g, por):
    um, dois = por("Um"), por("Dois", dias=3)
    g.falhas = [("upload/youtube/v3/videos", 403, g._erro(403, "quotaExceeded"))]
    assert len(envio.enviar_marcados(lambda _t: None)["erros"]) == 2
    assert "cota" in _pegar(um)["erro"] and "cota" in _pegar(dois)["erro"] and not g.envios


def test_thumb_de_short_espera_o_youtube_processar(g, por, tmp_path):
    imagem = tmp_path / "t.png"
    imagem.write_bytes(PNG)
    por("Um Short", "short", thumb=str(imagem))
    vezes, detalhes = [], envio._do_canal

    def processando(codigo, partes="status"):
        if partes == "processingDetails" and len(vezes) < 2:
            vezes.append(1)
            assert not g.thumbs
            return {"processingDetails": {"processingStatus": "processing"}}
        return detalhes(codigo, partes)

    envio._do_canal, antes = processando, envio._do_canal
    try:
        envio.enviar_marcados(lambda _t: None)
    finally:
        envio._do_canal = antes
    assert len(vezes) == 2 and list(g.thumbs.values()) == [PNG]


def test_tags_cabem_em_500():
    tags = envio.tags_que_cabem(["Jogo", "jogo", "a<b>c", "x" * 101, *(f"tag com espaço {k}" for k in range(60))])
    assert tags[:2] == ["Jogo", "abc"] and len(set(tags)) == len(tags)
    assert sum(len(t) + 2 * (" " in t) for t in tags) + len(tags) - 1 <= 500


def test_limite_de_velocidade_espera(g, por, monkeypatch):
    por()
    esperas = []
    monkeypatch.setattr(envio, "_dormir", esperas.append)
    monkeypatch.setattr(envio, "PEDACO_LIMITADO", 1000)
    monkeypatch.setattr(envio, "limite_de_velocidade", lambda: 0.001)
    envio.enviar_marcados(lambda _t: None)
    assert len(esperas) == 3 and all(6 < s <= 8 for s in esperas)


# ------------------------------------------------------------------ o teste e as telas
def _teste(g, tmp_path):
    arq = tmp_path / "teste.mp4"
    arq.write_bytes(b"v" * 900)
    return envio.testar(lambda _t: None, arq)


def test_envio_de_teste_e_a_escolha(g, tmp_path, monkeypatch):
    monkeypatch.setattr("nucleo.miniatura.tirar_quadro", lambda *_a: False)
    assert tela.modo() == "claude"
    with pytest.raises(acoes.Aviso, match="envio de teste"):
        tela.escolher("direto")
    r = _teste(g, tmp_path)
    assert (
        _status(g)["privacyStatus"] == "private" and g.envios["s0"]["q"]["notifySubscribers"] == "false" and r["link"]
    )
    assert tela.escolher("direto")["modo"] == "direto"
    login.sair()
    assert tela.modo() == "claude" and "sem permissão" in tela.frase_do_modo()


@pytest.fixture
def direto(g, tmp_path, monkeypatch):
    monkeypatch.setattr("nucleo.miniatura.tirar_quadro", lambda *_a: False)
    _teste(g, tmp_path)
    g.videos.clear()
    g.envios.clear()
    tela.escolher("direto")
    g.rodou = []

    def rodar(modulo, *args, projeto="", depois=None):
        g.rodou.append((modulo, *args))
        t = acoes.Tarefa(acoes.nome_da_tarefa(modulo, args), projeto, modulo, args)
        acoes._tarefas[t.id] = t
        return t

    monkeypatch.setattr(tela, "rodar_script", rodar)
    return g


def _esperar(id_):
    fim = time.time() + 10
    while acoes.tarefa(id_).fim is None and time.time() < fim:
        time.sleep(0.02)


def test_da_revisao_ao_envio_sem_passar_pelo_claude(direto, por, monkeypatch, tmp_path):
    monkeypatch.setattr("publicacao.conferencia.que_param", lambda itens: [])  # a conferencia do video tem teste proprio
    monkeypatch.setattr("publicacao.pacote.PASTA_PUBLICAR", tmp_path / "publicar")
    monkeypatch.setattr(paginas, "enviar_ao_claude", lambda *_a: pytest.fail("foi para o Claude"))
    monkeypatch.setattr("publicacao.rascunhos.marcar_no_projeto", lambda _i: None)
    item = por(status="na fila", modo="", pacote="")
    fila.remover(item["id"])
    r = paginas.abrir_revisao([item])
    assert r["direto"] and r["modo"].startswith("direto pelo Studio") and r["itens"][0]["pode_thumb"]
    campos = {k: r["itens"][0][k] for k in ("titulo", "horario", "descricao", "tags", "playlist", "thumb")}
    _esperar(paginas.confirmar_revisao(r["id"], {item["id"]: campos})["tarefa"])
    assert direto.rodou == [("canal.envio",)]
    assert envio.enviar_marcados(lambda _t: None)["foram"] == 1
    linha = paginas.fila_da_tela()["itens"][0]
    assert linha["situacao"] == "enviando..." and linha["enviado"]
    assert paginas.conferir_fila()[0]["texto"].startswith("Agendado")


def test_continua_sozinho_o_que_parou_mas_nao_para_sempre(direto, por):
    item = por()
    assert "Continuando" in tela.ao_abrir()[0]["texto"]
    assert tela.vigiar(False) == []  # ja esta rodando
    for _ in range(2):
        for t in acoes._tarefas.values():
            t.fim = t.fim or 1
        tela.vigiar(False)
    assert len(direto.rodou) == 2 and fila.pegar(item["id"])["status"] == "erro"


def test_o_que_o_dono_parou_espera_por_ele(direto, por):
    item = por()
    tela.ao_abrir()
    t = next(iter(acoes._tarefas.values()))
    t.parado, t.fim = True, 1
    assert tela.vigiar(False) == [] and "Você parou" in fila.pegar(item["id"])["erro"] and len(direto.rodou) == 1


def test_enviando_agora_ninguem_mexe(direto, por):
    item = por()
    tela.ao_abrir()
    for acao in ("fila_tirar", "fila_apagar_tudo", "fila_agendado", "fila_mandar_de_novo"):
        with pytest.raises(acoes.Aviso):
            paginas.acao_fila(acao, [item["id"]], {})
    assert fila.pegar(item["id"])["status"] == "enviando"


def test_ja_enviado_nunca_vai_para_o_claude(direto, por, monkeypatch):
    item = por()
    envio.enviar_marcados(lambda _t: None)
    fila.atualizar(item["id"], status="erro")
    monkeypatch.setattr(paginas, "enviar_ao_claude", lambda *_a: pytest.fail("foi para o Claude"))
    tela.escolher("claude")
    with pytest.raises(acoes.Aviso, match="enviar de novo"):
        paginas.acao_fila("fila_copiar_pedido", [item["id"]], {})
    _esperar(paginas.acao_fila("fila_mandar_de_novo", [item["id"]], {})["tarefa"])
    assert direto.rodou == [("canal.envio",)]
    login.sair()
    direto.rodou.clear()
    acoes._tarefas.clear()
    fila.atualizar(item["id"], status="erro")
    with pytest.raises(acoes.Aviso, match="permissão"):
        paginas.acao_fila("fila_mandar_de_novo", [item["id"]], {})


def test_mudar_a_data_muda_no_youtube(direto, por):
    item = por()
    envio.enviar_marcados(lambda _t: None)
    _pegar(item)
    antes = _status(direto)["publishAt"]
    with pytest.raises(acoes.Aviso, match="10 minutos"):
        tela.mudar_data(item["id"], para_caixa(agora()))
    tela.mudar_data(item["id"], para_caixa(agora() + timedelta(days=9)))
    fila.conferir()  # a tela rele a fila logo depois do botao
    envio.enviar_marcados(lambda _t: None)
    assert _status(direto)["publishAt"] > antes and len(direto.envios) == 1 and _pegar(item)["status"] == "agendado"


def test_a_ponte_so_envia_com_o_sim_da_pessoa(direto, por, monkeypatch):
    monkeypatch.setattr("publicacao.conferencia.que_param", lambda itens: [])  # a conferencia do video tem teste proprio
    monkeypatch.setattr("interface_web.conferencia.medir", lambda itens, de_novo=False: "")
    item = por(status="na fila", modo="")
    fila.remover(item["id"])
    monkeypatch.setattr(paginas, "revisar_shorts", lambda *_a: paginas.abrir_revisao([item]))
    r = automacao.publicar({"p": "x"})
    assert "sim" in r["texto"] and not fila.itens()
    with pytest.raises(acoes.Aviso, match="confirmado_pela_pessoa"):
        automacao.publicar_confirmar(r["revisao"]["id"], {})
    assert not fila.itens() and not direto.rodou


def test_fila_presa_por_um_instante_nao_se_perde(g, por, monkeypatch):
    por()
    ler, vezes = Path.read_text, []

    def presa(self, *a, **k):
        if self.name == "fila_publicacao.json" and len(vezes) < 2:
            vezes.append(1)
            raise PermissionError("preso")
        return ler(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", presa)
    assert len(fila.itens()) == 1 and len(vezes) == 2


def test_o_custo_do_envio_tem_conta_propria(g, por):
    por()
    antes = api.cota()
    envio.enviar_marcados(lambda _t: None)
    c = api.cota()
    assert c["envios"] == antes["envios"] + 1 and c["usou"] >= 100


@pytest.mark.lento
def test_envio_de_teste_com_ffmpeg_de_verdade(g, monkeypatch):
    monkeypatch.setattr(envio, "PEDACO", 256 * 1024)
    r = envio.testar(lambda _t: None)
    enviado = g.envios["s0"]["bytes"]
    assert enviado[4:8] == b"ftyp" and 5_000 < len(enviado) < 8_000_000
    assert not r["avisos"] and next(iter(g.thumbs.values())).startswith(b"\x89PNG")
    assert _status(g)["privacyStatus"] == "private" and "publishAt" not in _status(g)
