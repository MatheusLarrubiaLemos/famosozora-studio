# Testes da 1.12.0 (aba "Reels e TikTok"): o estado (redes_sociais.json), quais Shorts aparecem, a legenda, as regras
# para nunca postar duas vezes, o limite do dia e o robo inteiro com um ROBO FALSO (nada de navegador de verdade).
import json
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from publicacao import fila
from publicacao.horario import BRASILIA
from redes_sociais import estado, instagram, legenda, lista, navegador, postar, tiktok
from redes_sociais.seletores import INSTAGRAM, TIKTOK

CFG = {"redes_sociais_redes": ["tiktok", "instagram"], "redes_sociais_dias_na_lista": 7,
       "redes_sociais_liberar_antes": False, "redes_sociais_tentativas": 2, "redes_sociais_maximo_por_dia": 3,
       "redes_sociais_modo": "automatico", "redes_sociais_ativo": True, "redes_sociais_navegador": "auto",
       "redes_sociais_janela": "normal"}  # fmt: skip


@pytest.fixture(autouse=True)
def limpo(tmp_path, monkeypatch):
    """Cada teste comeca sem fila e sem estado, e a pasta do robo fica numa pasta temporaria."""
    fila.arquivo().unlink(missing_ok=True)
    estado.arquivo().unlink(missing_ok=True)
    for sufixo in (".bak.json", ".estragado.json"):
        estado.arquivo().with_suffix(sufixo).unlink(missing_ok=True)
    monkeypatch.setattr(estado, "PASTA_ROBO", tmp_path / "robo")
    monkeypatch.setattr(navegador, "PASTA_PROVAS", tmp_path / "robo" / "provas")
    monkeypatch.setattr(navegador, "PASTA_ERROS", tmp_path / "robo" / "erros")
    yield


def item_fila(tmp_path, id_="a1", horas=-2, status="publicado", video=True, **extra):
    """Um Short da fila do YouTube (horas = quanto tempo atras saiu; negativo = ja saiu)."""
    arq = tmp_path / f"{id_}.mp4"
    if video:
        arq.write_bytes(b"video")
    quando = datetime.now(BRASILIA) + timedelta(hours=horas)
    item = {"id": id_, "tipo": "short", "projeto": "p", "video": str(arq), "titulo": f"Título {id_} 🎮",
            "descricao": "Descrição com ação\n▶ Vídeo completo no canal: https://www.youtube.com/@famosozora\n\n#a #b",
            "tags": ["x"], "horario": quando.isoformat(timespec="minutes"), "status": status, "link": "", "pacote": ""}  # fmt: skip
    item.update(extra)
    return item


# ------------------------------------------------------------------ estado
def test_estado_cria_migra_e_arquivo_estragado():
    dados = estado.ler()
    assert dados["versao"] == 1 and dados["itens"] == {} and set(dados["contas"]) == {"tiktok", "instagram"}
    # versao antiga/incompleta: completa e guarda copia
    estado.arquivo().parent.mkdir(parents=True, exist_ok=True)
    estado.arquivo().write_text(json.dumps({"versao": 0, "itens": {"x": {"tiktok": {"status": "postado"}}}}), "utf-8")
    dados = estado.ler()
    assert dados["itens"]["x"]["tiktok"]["status"] == "postado" and dados["itens"]["x"]["instagram"]["status"] == "pendente"
    assert estado.arquivo().with_suffix(".bak.json").exists()
    # estragado: guarda e comeca de novo
    estado.arquivo().write_text("{ nao e json", "utf-8")
    assert estado.ler()["itens"] == {}
    assert estado.arquivo().with_suffix(".estragado.json").exists()


def test_dois_escritores_ao_mesmo_tempo_nao_perdem_nada():
    def escrever(prefixo):
        for k in range(15):
            estado.marcar_item(f"{prefixo}{k}", titulo=prefixo)

    linhas = [threading.Thread(target=escrever, args=(p,)) for p in ("aba", "robo")]
    for t in linhas:
        t.start()
    for t in linhas:
        t.join()
    assert len(estado.ler()["itens"]) == 30


def test_robo_que_morreu_vira_erro_antes_do_clique_e_conferir_depois():
    velho = (datetime.now() - timedelta(minutes=10)).isoformat(timespec="seconds")
    estado.marcar("a", "tiktok", status="postando", passo="legenda", batida=velho)
    estado.marcar("a", "instagram", status="postando", passo="publicar_clicado", batida=velho)
    estado.marcar("b", "tiktok", status="postando", passo="legenda", batida=estado.agora_txt())  # ainda vivo
    assert estado.consertar_robos_mortos(robo_rodando=True) == []  # com robo rodando, nao mexe
    mudou = estado.consertar_robos_mortos(robo_rodando=False)
    assert ("a", "tiktok", "erro") in mudou and ("a", "instagram", "conferir") in mudou
    dados = estado.ler()
    assert dados["itens"]["b"]["tiktok"]["status"] == "postando"
    assert "nada foi publicado" in dados["itens"]["a"]["tiktok"]["erro"]


def test_trava_do_robo_impede_dois_robos(monkeypatch):
    assert estado.pegar_trava_robo()
    estado.soltar_trava_robo()
    estado.arquivo_trava_robo().write_text("999999", "utf-8")  # robo que ja morreu: a trava vale de novo
    monkeypatch.setattr(estado, "pid_vivo", lambda pid: pid != 999999)
    assert estado.pegar_trava_robo()
    estado.soltar_trava_robo()
    estado.arquivo_trava_robo().write_text("4242", "utf-8")  # outro robo vivo
    assert not estado.pegar_trava_robo() and estado.robo_rodando()


# ------------------------------------------------------------------ lista
def test_quais_shorts_aparecem_e_quando_liberam(tmp_path):
    agora = datetime.now(BRASILIA).replace(hour=15, minute=0)
    def em(dias, hora):
        return (agora + timedelta(days=dias)).replace(hour=hora, minute=0).isoformat(timespec="minutes")

    itens = [item_fila(tmp_path, "hoje_cedo", horario=em(0, 12)), item_fila(tmp_path, "hoje_tarde", horario=em(0, 18),
             status="agendado"), item_fila(tmp_path, "amanha", horario=em(1, 12), status="agendado"),
             item_fila(tmp_path, "ontem", horario=em(-1, 12), oculto=True),
             item_fila(tmp_path, "na_fila", horario=em(-1, 12), status="na fila"),
             item_fila(tmp_path, "sem_conf", horario=em(-1, 12), status="enviando"),
             item_fila(tmp_path, "velho", horario=em(-20, 12)), {"id": "longo", "tipo": "longo", "horario": em(-1, 12),
             "status": "publicado"}]  # fmt: skip
    linhas = lista.linhas(itens, estado.vazio(), agora, CFG)
    ids = [linha["id"] for linha in linhas]
    assert "amanha" not in ids and "na_fila" not in ids and "longo" not in ids and "velho" not in ids
    assert "ontem" in ids  # escondido pelo "Limpar a lista" continua aparecendo
    por_id = {linha["id"]: linha for linha in linhas}
    assert por_id["hoje_cedo"]["liberado"] and not por_id["hoje_tarde"]["liberado"]
    assert por_id["sem_conf"]["nao_confirmado"]
    assert ids.index("hoje_tarde") > ids.index("hoje_cedo")  # liberados primeiro
    assert "libera" in lista.motivo_desligado(por_id["hoje_tarde"], ["tiktok"])
    assert lista.linhas(itens, estado.vazio(), agora, dict(CFG, redes_sociais_liberar_antes=True))[0]["liberado"]
    assert "velho" in [linha["id"] for linha in lista.linhas(itens, estado.vazio(), agora, CFG, mais_antigos=True)]
    # o mais antigo com rede em erro continua aparecendo
    dados = estado.vazio()
    dados["itens"]["velho"] = estado.item_vazio("velho")
    dados["itens"]["velho"]["tiktok"]["status"] = "erro"
    assert "velho" in [linha["id"] for linha in lista.linhas(itens, dados, agora, CFG)]


def test_video_sumido_usa_o_do_pacote(tmp_path):
    pacote = tmp_path / "pacote.mp4"
    pacote.write_bytes(b"v")
    f = item_fila(tmp_path, "s", video=False, video_pacote=str(pacote))
    assert lista.video_do_item(f) == pacote
    f["video_pacote"] = ""
    assert lista.video_do_item(f) is None
    linha = lista.linhas([f], estado.vazio(), datetime.now(BRASILIA), CFG)[0]
    assert lista.motivo_desligado(linha, ["tiktok"]) == "vídeo não encontrado"


# ------------------------------------------------------------------ legenda
def test_legenda_igual_ao_youtube_e_a_editada_vence(tmp_path):
    f = item_fila(tmp_path)
    texto, avisos = legenda.para_item(f, None, "tiktok")
    assert texto == f"{f['titulo']}\n\n{f['descricao']}" and not avisos
    assert "x" not in texto.split()  # as tags do YouTube nao entram
    assert legenda.para_item(f, {"legenda_editada": "Minha"}, "instagram")[0] == "Minha"


def test_legenda_limites_utf16_hashtags_e_nunca_vazia():
    assert legenda.tamanho("🎮") == 2 and legenda.tamanho("ação") == 4
    linhas = ["Título"] + [f"linha {k} " + "texto " * 30 for k in range(20)] + ["#um #dois #tres"]
    texto, avisos = legenda.para_rede("\n".join(linhas), "tiktok")
    assert legenda.tamanho(texto) <= legenda.LIMITE and texto.startswith("Título") and texto.endswith("#um #dois #tres")
    assert avisos and "cortei" in avisos[0]
    gigante = "🎮" * 1500
    texto, _ = legenda.para_rede(gigante, "tiktok")
    assert legenda.tamanho(texto) <= legenda.LIMITE and texto.endswith("…")
    muitas = " ".join(f"#h{k}" for k in range(40))
    texto, avisos = legenda.para_rede(muitas, "instagram")
    assert len(legenda.RE_HASHTAG.findall(texto)) == 30 and any("hashtag" in a for a in avisos)
    assert legenda.para_rede(muitas, "tiktok")[0] == muitas  # o limite de 30 e so do Instagram
    assert legenda.para_rede("   ", "tiktok")[0].strip()


# ------------------------------------------------------------------ robo falso
class RoboFalso:
    """Faz o papel do navegador. cenario: o que falta na pagina e o que acontece depois do clique."""

    def __init__(self, faltando=(), sucesso_depois_do_clique=True, logado=True, verificacao_ok=True,
                 legenda_ok=True, falhas_antes=0):  # fmt: skip
        self.faltando = set(faltando)
        self.sucesso_depois = sucesso_depois_do_clique
        self.logado_ = logado
        self.verificacao_ok = verificacao_ok
        self.legenda_ok = legenda_ok
        self.falhas_antes = falhas_antes  # quantas vezes o campo de arquivo "some" antes de aparecer
        self.cliques_publicar = 0
        self.legendas = []
        self.nomes = {id(v): f"tiktok.{k}" for k, v in TIKTOK.items() if isinstance(v, list)}
        self.nomes.update({id(v): f"instagram.{k}" for k, v in INSTAGRAM.items() if isinstance(v, list)})

    def nova_pagina(self):
        return SimpleNamespace(url="https://site/")

    def ir(self, pagina, url):
        pagina.url = url

    def url(self, pagina):
        return pagina.url

    def logado(self, rede):
        return self.logado_

    def esperar_verificacao(self, pagina, rede, tempo=180):
        return self.verificacao_ok

    def fechar_avisos(self, pagina, rede):
        pass

    def pausa(self, *a):
        pass

    def aberto(self):
        return True

    def achar(self, pagina, alternativas, tempo=20.0, visivel=True, nome=""):
        chave = self.nomes.get(id(alternativas), "?")
        if chave.endswith(".arquivo") and self.falhas_antes > 0:
            self.falhas_antes -= 1
            return None
        if chave in self.faltando or chave.endswith((".publicar_agora", ".aviso_reels")):
            return None
        if chave.endswith(".sucesso"):
            return SimpleNamespace(nome=chave) if (self.cliques_publicar and self.sucesso_depois) else None
        return SimpleNamespace(nome=chave)

    def tem(self, pagina, alternativas):
        return self.achar(pagina, alternativas, 0) is not None

    def clicar(self, el, tempo=10):
        if el.nome in ("tiktok.publicar", "instagram.compartilhar"):
            self.cliques_publicar += 1

    def enviar_arquivo(self, campo, caminho):
        pass

    def texto_de(self, el):
        return "100%"

    def habilitado(self, el):
        return True

    def escrever_legenda(self, pagina, editor, rede, texto):
        self.legendas.append(texto)
        return self.legenda_ok

    def visibilidade_todos(self, pagina):
        return True

    def guardar_print(self, pagina, rede, titulo):
        return f"print_{rede}_{titulo}.png"

    def guardar_erro(self, pagina, rede, passo):
        return f"erro_{rede}_{passo}.png"

    def pegar_link(self, pagina, seletor):
        return "https://www.tiktok.com/video/1"

    def esperar_fechar(self):
        pass


@pytest.fixture
def relogio(monkeypatch):
    """Tempo falso: as esperas de minutos dos passos acontecem na hora."""
    agora = {"t": 1000.0}

    def dormir(s):
        agora["t"] += s

    falso = SimpleNamespace(monotonic=lambda: agora["t"], sleep=dormir, time=lambda: agora["t"])
    for modulo in (tiktok, instagram, postar):
        monkeypatch.setattr(modulo, "time", falso)
    monkeypatch.setattr(postar.random, "uniform", lambda a, b: a)
    return agora


@pytest.mark.parametrize("rede", [tiktok, instagram])
def test_robo_falso_cada_situacao(rede, relogio, tmp_path):
    video = tmp_path / "v.mp4"
    passos = []
    r = rede.postar(RoboFalso(), video, "legenda", "automatico", passos.append)
    assert r.status == "postado" and passos.index("publicar_clicado") < passos.index("confirmar")
    # falha antes do clique (campo de arquivo sumiu): erro, nada publicado
    robo = RoboFalso(faltando={f"{rede.__name__.split('.')[-1]}.arquivo"})
    r = rede.postar(robo, video, "legenda")
    assert r.status == "erro" and r.passo == "enviar_arquivo" and robo.cliques_publicar == 0 and r.print
    # depois do clique nao veio a confirmacao: conferir (nunca erro)
    robo = RoboFalso(sucesso_depois_do_clique=False)
    r = rede.postar(robo, video, "legenda")
    assert r.status == "conferir" and robo.cliques_publicar == 1
    # login vencido
    assert rede.postar(RoboFalso(logado=False), video, "legenda").status == "precisa_login"
    # verificacao que nao some: erro antes de publicar; que some: segue
    robo = RoboFalso(verificacao_ok=False)
    assert rede.postar(robo, video, "legenda").status == "erro" and robo.cliques_publicar == 0
    # legenda que nao fica igual: nao publica
    robo = RoboFalso(legenda_ok=False)
    r = rede.postar(robo, video, "legenda")
    assert r.status == "erro" and r.passo == "legenda" and robo.cliques_publicar == 0
    # ensaio e assistido nunca clicam em publicar
    for modo, esperado in (("ensaio", "ensaio_ok"), ("assistido", "conferir")):
        robo = RoboFalso()
        assert rede.postar(robo, video, "legenda", modo).status == esperado and robo.cliques_publicar == 0


def test_verificacao_espera_e_nunca_resolve_sozinho(monkeypatch):
    robo = navegador.Robo(SimpleNamespace(), "chrome", avisar=lambda t: None)
    vezes = iter([True, True, False])  # a verificacao some na 3a olhada
    monkeypatch.setattr(robo, "tem", lambda pagina, alts: next(vezes, False))
    monkeypatch.setattr(navegador.time, "sleep", lambda s: None)
    assert robo.esperar_verificacao(None, "TikTok")
    monkeypatch.setattr(robo, "tem", lambda pagina, alts: True)
    relogio = iter(range(0, 10000, 60))
    monkeypatch.setattr(navegador.time, "monotonic", lambda: next(relogio))
    assert not robo.esperar_verificacao(None, "TikTok")


# ------------------------------------------------------------------ o processo do clique (postar.py) com o robo falso
@pytest.fixture
def com_robo(monkeypatch, tmp_path):
    caixa = {"robo": RoboFalso()}

    @contextmanager
    def abrir_falso(*a, **k):
        yield caixa["robo"]

    monkeypatch.setattr(navegador, "abrir", abrir_falso)
    monkeypatch.setattr(postar, "carregar_config", lambda: dict(CFG))
    return caixa


def test_postar_inteiro_e_nunca_duas_vezes(com_robo, relogio, tmp_path, capsys):
    fila.adicionar([item_fila(tmp_path, "s1"), item_fila(tmp_path, "s2", horas=-30)])
    assert postar.rodar_postagem(["s1", "s2"], None, False) == 0
    dados = estado.ler()
    for id_ in ("s1", "s2"):
        for r in ("tiktok", "instagram"):
            assert dados["itens"][id_][r]["status"] == "postado" and dados["itens"][id_][r]["postado_em"]
    assert estado.postados_hoje(dados, "tiktok") == 2
    saida = capsys.readouterr().out
    assert "[1/2]" in saida and "[2/2]" in saida
    assert not [linha for linha in saida.splitlines() if linha.endswith((": ", "? "))]  # a tela Tarefa nao acha pergunta
    # de novo: ja postado, nao posta outra vez
    com_robo["robo"] = RoboFalso()
    postar.rodar_postagem(["s1"], None, False)
    assert com_robo["robo"].cliques_publicar == 0


def test_erro_antes_do_clique_tenta_de_novo_e_conferir_nao(com_robo, relogio, tmp_path):
    fila.adicionar([item_fila(tmp_path, "s1")])
    com_robo["robo"] = RoboFalso(falhas_antes=1)  # 1a tentativa falha no arquivo, a 2a da certo
    postar.rodar_postagem(["s1"], ["tiktok"], False)
    info = estado.ler()["itens"]["s1"]["tiktok"]
    assert info["status"] == "postado" and info["tentativas"] == 2
    # depois do clique sem confirmacao: conferir, 1 clique so, e o proximo clique pula essa rede
    fila.adicionar([item_fila(tmp_path, "s2")])
    com_robo["robo"] = robo = RoboFalso(sucesso_depois_do_clique=False)
    assert postar.rodar_postagem(["s2"], ["instagram"], False) == 1
    assert estado.ler()["itens"]["s2"]["instagram"]["status"] == "conferir" and robo.cliques_publicar == 1
    com_robo["robo"] = robo = RoboFalso()
    postar.rodar_postagem(["s2"], ["instagram"], False)
    assert robo.cliques_publicar == 0


def test_limite_por_dia_e_login_vencido(com_robo, relogio, tmp_path, capsys):
    fila.adicionar([item_fila(tmp_path, "s1")])
    estado.alterar(lambda d: [estado.contar_postado(d, "tiktok") for _ in range(3)])
    postar.rodar_postagem(["s1"], ["tiktok"], False)
    assert "limite do dia" in capsys.readouterr().out and com_robo["robo"].cliques_publicar == 0
    com_robo["robo"] = RoboFalso(logado=False)
    postar.rodar_postagem(["s1"], ["instagram"], False)
    dados = estado.ler()
    assert dados["itens"]["s1"]["instagram"]["status"] == "precisa_login"
    assert dados["contas"]["instagram"]["conectado"] is False


def test_ensaio_nao_muda_para_postado(com_robo, relogio, tmp_path):
    fila.adicionar([item_fila(tmp_path, "s1")])
    postar.rodar_postagem(["s1"], None, True)
    assert com_robo["robo"].cliques_publicar == 0
    assert estado.ler()["itens"]["s1"]["tiktok"]["status"] == "pendente"  # o ensaio nao conta como postado


# ------------------------------------------------------------------ desligar, biblioteca faltando, nada pessoal
def test_desligar_a_aba_e_biblioteca_faltando(monkeypatch):
    import builtins

    pytest.importorskip("tkinter")
    from interface import janela_principal

    monkeypatch.setattr(janela_principal, "carregar_config", lambda: {"redes_sociais_ativo": False})
    assert "redes" not in [t[0] for t in janela_principal.telas_da_barra()]
    monkeypatch.setattr(janela_principal, "carregar_config", lambda: {"redes_sociais_ativo": True})
    codigos = [t[0] for t in janela_principal.telas_da_barra()]
    assert codigos.index("redes") == 4 and codigos[-1] == "configuracoes"  # Ctrl+5 e Ctrl+6
    monkeypatch.setattr(janela_principal, "PaginaRedesSociais", None)  # a pagina nao carregou
    assert "redes" not in [t[0] for t in janela_principal.telas_da_barra()]

    original = builtins.__import__

    def sem_patchright(nome, *a, **k):
        if nome.startswith("patchright"):
            raise ImportError("sem patchright")
        return original(nome, *a, **k)

    monkeypatch.setattr(builtins, "__import__", sem_patchright)
    assert not navegador.tem_biblioteca()
    with pytest.raises(RuntimeError, match="Atualize o Studio"):
        with navegador.abrir():
            pass


def test_nada_pessoal_no_log():
    from nucleo.registro import ARQ_LOG

    ctx = SimpleNamespace(cookies=lambda urls: [{"name": "sessionid", "value": "valor-secreto-123"},
                                                {"name": "ds_user", "value": "@contafalsa"}])  # fmt: skip
    robo = navegador.Robo(ctx, "chrome")
    assert robo.logado("tiktok") and robo.logado("instagram")
    texto = Path(ARQ_LOG).read_text(encoding="utf-8") if Path(ARQ_LOG).exists() else ""
    assert "valor-secreto-123" not in texto and "@contafalsa" not in texto


def test_normalizar_compara_sem_espacos_e_acentos_iguais():
    assert navegador.normalizar("Ação 🎮\n\n#a  #b") == navegador.normalizar("Ação 🎮 #a #b")
    assert navegador.canais("chrome") == ["chrome"] and set(navegador.canais("auto")) == {"chrome", "msedge"}
