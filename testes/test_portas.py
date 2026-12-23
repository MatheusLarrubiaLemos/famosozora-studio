# As "portas" do Studio (revisao adversaria da 1.21.0): por onde alguem de fora poderia mandar nele ou levar algo dele.
# - o motor das telas (interface_web/servidor.py) so atende as telas do Studio, e nao um site aberto no navegador;
# - a ponte do Claude (interface_web/automacao.py) so faz o que esta no manual;
# - nome de projeto nunca aponta para outra pasta do PC;
# - o "Reportar bug" (que vai para um repositorio publico) nao leva o nome da pessoa nem chave nenhuma.
import http.client
import json

import pytest


@pytest.fixture
def porta():
    from interface_web import servidor

    s = servidor.iniciar()
    yield s.server_address[1]
    s.shutdown()


def _pedir(porta: int, caminho: str, cabecalhos: dict | None = None, corpo: dict | None = None) -> int:
    con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    try:
        con.request("POST" if corpo is not None else "GET", caminho, json.dumps(corpo) if corpo is not None else None,
                    cabecalhos or {})  # fmt: skip
        r = con.getresponse()
        r.read()
        return r.status
    finally:
        con.close()


# ------------------------------------------------------------------ o motor das telas
def test_site_aberto_no_navegador_nao_manda_no_studio(porta, monkeypatch):
    from interface_web import acoes

    feitas = []
    monkeypatch.setattr(acoes, "executar", lambda acao, dados: feitas.append(acao) or {"ok": True})
    acao = {"acao": "parar_todas"}
    tela = f"http://127.0.0.1:{porta}"
    # as telas do Studio: o navegador diz que o pedido e da propria pagina
    assert _pedir(porta, "/api/acao", {"Origin": tela, "Sec-Fetch-Site": "same-origin"}, acao) == 200
    assert (
        _pedir(porta, "/api/acao", {"Host": f"localhost:{porta}", "Origin": f"http://localhost:{porta}"}, acao) == 200
    )
    assert _pedir(porta, "/api/acao", None, acao) == 200  # outro programa do proprio Studio (nao e navegador)
    assert _pedir(porta, "/api/ping", {"Sec-Fetch-Site": "none"}) == 200  # endereco digitado pela pessoa
    assert len(feitas) == 3
    # site qualquer, arquivo HTML baixado ("null"), outro programa do PC com pagina propria, site que aponta para ca
    for de_fora in ({"Origin": "https://exemplo.com"}, {"Origin": "null"}, {"Origin": "http://127.0.0.1:1"},
                    {"Origin": f"https://127.0.0.1:{porta}"}, {"Sec-Fetch-Site": "cross-site"},
                    {"Sec-Fetch-Site": "same-site"}, {"Host": f"exemplo.com:{porta}"},
                    {"Host": f"exemplo.com:{porta}", "Origin": f"http://exemplo.com:{porta}"}):  # fmt: skip
        assert _pedir(porta, "/api/acao", de_fora, acao) == 403, de_fora
        assert _pedir(porta, "/api/projetos", de_fora) == 403, de_fora
        assert _pedir(porta, "/midia/arq?c=x", de_fora) == 403, de_fora
    assert len(feitas) == 3  # nenhum deles chegou no botao


def test_as_telas_continuam_abrindo(porta):
    assert _pedir(porta, "/") == 200 and _pedir(porta, "/telas.js") == 200
    # a janela do Studio pode chegar "de outro lugar" na primeira vez: a tela abre, e so ela conversa com o motor
    assert _pedir(porta, "/", {"Sec-Fetch-Site": "cross-site"}) == 200
    assert _pedir(porta, "/", {"Host": "exemplo.com"}) == 403


# ------------------------------------------------------------------ a ponte
def test_ponte_nao_posta_nas_redes_nem_apaga_o_login(monkeypatch):
    from interface_web import acoes, automacao

    feitas = []
    monkeypatch.setattr(acoes, "executar", lambda acao, dados: feitas.append(acao) or {"ok": True})
    for acao in ("redes_postar", "redes_apagar_login", "redes_ajustes", "redes_conectar", "config_salvar", "excluir",
                 "espaco_mandar", "acao_que_ainda_nem_existe", ""):  # fmt: skip
        r = automacao.executar(acao, {"ids": ["x"]})
        assert not r["ok"] and "não funciona pela automação" in r["aviso"], acao
    assert not feitas
    assert automacao.executar("gerar", {"p": "Live"})["ok"] and feitas == ["gerar"]


# ------------------------------------------------------------------ nome de projeto
def test_nome_de_projeto_nunca_sai_da_pasta_de_trabalho():
    from interface_web import acoes, automacao, extras, serie, servidor
    from nucleo.comum import PASTA_SHORTS, gravar_json, nome_de_pasta

    PASTA_SHORTS.mkdir(parents=True, exist_ok=True)
    for ruim in ("", " ", ".", "..", "...", ".. ", "../x", "a/b", "a\\b", "C:", "C:x", "x:y", "a\0b", None):
        assert not nome_de_pasta(ruim), repr(ruim)
        assert servidor.pasta_de(ruim or "") is None
        for modulo, funcao in ((acoes, "_pasta"), (serie, "_pasta"), (extras, "_pasta_retro"), (automacao, "_projeto")):
            with pytest.raises(acoes.Aviso):
                getattr(modulo, funcao)(ruim or "")
    pasta = PASTA_SHORTS / ".hackG.U. Last Recode"  # jogo que comeca com ponto: o editor nao abria
    pasta.mkdir(exist_ok=True)
    gravar_json(pasta / "projeto.json", {})
    assert servidor.pasta_de(pasta.name) == acoes._pasta(pasta.name) == automacao._projeto(pasta.name) == pasta


def test_nome_que_o_windows_guarda_para_ele():
    from nucleo.comum import nome_seguro

    assert nome_seguro("CON") == "CON -" and nome_seguro("nul.mp4") == "nul.mp4 -" and nome_seguro("Com1") == "Com1 -"
    assert nome_seguro("Control") == "Control" and nome_seguro("Aux Armes") == "Aux Armes"
    assert (
        nome_seguro("a" * 79 + ". final") == "a" * 79
    )  # o Windows some com o ponto do fim: o nome nao batia com a pasta
    assert nome_seguro("...") == nome_seguro("🎮") == "sem_nome"


# ------------------------------------------------------------------ gravar sem perder
def test_arquivo_segurado_pelo_windows_e_gravado_logo_depois(tmp_path, monkeypatch):
    import os

    from nucleo import comum

    arq, faltam, de_verdade = tmp_path / "edicao.json", {"n": 3}, os.replace
    comum.gravar_json(arq, {"v": 1})

    def ocupado(a, b):  # o antivirus esta lendo o arquivo
        if faltam["n"]:
            faltam["n"] -= 1
            raise PermissionError(13, "em uso")
        return de_verdade(a, b)

    monkeypatch.setattr(comum.os, "replace", ocupado)
    monkeypatch.setattr(comum.time, "sleep", lambda s: None)
    comum.gravar_json(arq, {"v": 2})
    assert comum.ler_json(arq) == {"v": 2} and not faltam["n"]
    faltam["n"] = 99  # ninguem soltou: avisa, e o que ja estava gravado continua inteiro
    with pytest.raises(PermissionError):
        comum.gravar_json(arq, {"v": 3})
    assert comum.ler_json(arq) == {"v": 2} and [a.name for a in tmp_path.iterdir()] == ["edicao.json"]


# ------------------------------------------------------------------ o relato de bug vai para um lugar publico
@pytest.mark.parametrize("texto", [
    r"FileNotFoundError: 'C:\\Users\\fulano.silva\\Videos\\x.mp4'",
    r"erro em c:\users\Fulano da Silva\videos\x.mp4",
    r"C:\Users\FULANO~1.SIL\AppData\Local\Temp\tmpabc",
    "file:///C:/Users/fulano%2Esilva/x.mp4",
    r"D:\Usuários\fulano\x",
    r"C:\Users\[x]\OneDrive - Fulano Silva\x",
    '{"refresh_token": "fulano1//0abc", "client_secret": "fulanoGOCSPX"}',
    "rtmp://a.rtmp.youtube.com/live2/fulano",
    "chave da live fula-no12-abcd-efgh-ijkl",
    "https://studio.youtube.com/channel/UCfulano567890abcdefghij/videos",
    "Cookie: sessionid=fulano123",
])  # fmt: skip
def test_relato_de_bug_nao_leva_nome_nem_chave(texto, monkeypatch):
    from nucleo import relato_bug

    monkeypatch.setenv("USERNAME", "outra")  # o nome nao e o da conta deste PC: tem que sair pelo jeito do texto
    limpo = relato_bug.sem_dados_pessoais(texto)
    assert "fula" not in limpo.lower(), limpo


def test_relato_de_bug_continua_util():
    from nucleo import relato_bug

    texto = r"C:\Users\Public\x e erro na linha 12 de gerar.py: frame=20-30 em 2026-12-23 10:00 (UC123)"
    assert relato_bug.sem_dados_pessoais(texto) == texto
