# O MODO AUTOMATICO (1.31.0), sem ffmpeg e sem Claude: o vigia, as partes da live, as decisoes e a fila. Os passos pesados sao
# de mentira (so gravam no disco o que o de verdade gravaria), entao da para derrubar o Studio em cada um deles.
import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from automatico import decisoes, diario, momento, motor, partes, passos, vigia
from interface_web import acoes
from nucleo.comum import gravar_json, ler_json

FICHA = {"duracao": 3600.0, "largura": 1920, "altura": 1080, "fps": 60.0, "faixas_de_som": 2}


class Relogio:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


# ------------------------------------------------------------------ o vigia
@pytest.fixture
def pasta(tmp_path):
    p = tmp_path / "gravacoes"
    p.mkdir()
    return p


def _gravar(arq: Path, tamanho=100, quando=1_799_990_000.0):
    arq.write_bytes(b"x" * tamanho)
    os.utime(arq, (quando, quando))
    return arq


def test_arquivo_crescendo_nunca_entra(pasta, monkeypatch):
    monkeypatch.setattr(vigia, "ficha_do_video", lambda _a: dict(FICHA))
    relogio, arq = Relogio(), pasta / "live.mp4"
    v = vigia.Vigia(relogio)
    for k in range(10):  # cresce a cada 2 minutos: nunca fica 3 minutos parado
        _gravar(arq, 100 + k)
        assert v.olhar(pasta, set())["prontas"] == []
        relogio.t += 120
        assert v.olhar(pasta, set())["gravando"] == [arq]
    relogio.t += 61
    pronta = v.olhar(pasta, set())["prontas"]
    assert [p[0] for p in pronta] == [arq]
    assert v.olhar(pasta, {pronta[0][1]})["prontas"] == []  # ja foi: nao volta


def test_arquivo_preso_por_outro_programa_espera(pasta, monkeypatch):
    monkeypatch.setattr(vigia, "ficha_do_video", lambda _a: dict(FICHA))
    monkeypatch.setattr(momento, "livre_para_ler", lambda _a: False)
    relogio, arq = Relogio(), _gravar(pasta / "live.mkv")
    v = vigia.Vigia(relogio)
    v.olhar(pasta, set())
    relogio.t += 1000
    assert v.olhar(pasta, set()) == {"prontas": [], "gravando": [arq]}


def test_vigia_ignora_o_que_nao_e_gravacao(pasta):
    for nome in ("_meio.mp4", ".oculto.mp4", "notas.txt", "live (completa).mp4", "boa.mp4"):
        _gravar(pasta / nome)
    (pasta / "live (completa).mp4.partes.json").write_text("{}")
    (pasta / "de dentro").mkdir()
    _gravar(pasta / "de dentro" / "outra.mp4")
    assert [a.name for a in vigia.candidatos(pasta)] == ["boa.mp4"]


def test_pasta_do_proprio_studio_nao_serve(pasta):
    from nucleo.comum import PASTA_CANAL, PASTA_SHORTS, PASTA_VIDEOS

    for p in (PASTA_SHORTS, PASTA_VIDEOS):
        p.mkdir(parents=True, exist_ok=True)
    assert vigia.pasta_serve(PASTA_SHORTS) and vigia.pasta_serve(PASTA_CANAL)
    assert vigia.pasta_serve(PASTA_VIDEOS) == "" and vigia.pasta_serve(pasta) == ""
    assert vigia.pasta_serve(pasta / "nada")


# ------------------------------------------------------------------ as partes
def _parte(nome, acabou, duracao=3600.0, **mais):
    return {**FICHA, "arquivo": nome, "acabou": acabou, "duracao": duracao, **mais}


def test_partes_so_juntam_com_todos_os_sinais():
    a = _parte("2026-12-24 20-00-00.mkv", 0)
    b = _parte("2026-12-24 21-05-00.mkv", 0)
    assert [len(g) for g in partes.agrupar([b, a])] == [2]
    assert partes.agrupar([b, a])[0][0] is a
    longe = _parte("2026-12-24 21-16-00.mkv", 0)
    assert len(partes.agrupar([a, longe])) == 2
    for mudou in ({"altura": 720}, {"fps": 30.0}, {"faixas_de_som": 1}):
        assert len(partes.agrupar([a, {**b, **mudou}])) == 2, mudou
    # numerados: a data do arquivo diz quando acabou
    um, dois = _parte("live parte 1.mp4", 10_000), _parte("live parte 2.mp4", 13_900)
    assert [len(g) for g in partes.agrupar([um, dois])] == [2]
    assert len(partes.agrupar([um, {**dois, "arquivo": "outra parte 2.mp4"}])) == 2
    assert len(partes.agrupar([um, {**dois, "arquivo": "live parte 3.mp4"}])) == 2


def test_espera_a_proxima_parte_e_depois_segue():
    a = _parte("2026-12-24 20-00-00.mkv", acabou=1000.0)
    assert partes.pode_vir_outra(a, [], 1200, agora=1300, vista_ha=0)
    assert not partes.pode_vir_outra(a, [], 1200, agora=2300, vista_ha=0)
    assert partes.pode_vir_outra(a, [Path("2026-12-24 21-03-00.mkv")], 1200, agora=99_999, vista_ha=9999)  # ainda grava
    assert not partes.pode_vir_outra({**a, "arquivo": "Boss final.mp4"}, [], 1200, agora=1001, vista_ha=0)


# ------------------------------------------------------------------ as decisoes
def test_o_que_fazer_pela_duracao():
    def faz(dur, larg=1920, a=1080):
        r = decisoes.o_que_fazer({"duracao": dur, "largura": larg, "altura": a})
        return r["shorts"], r["episodio"]

    assert faz(90) == (False, False) and faz(120) == (True, False) and faz(1199) == (True, False)
    assert (
        faz(1200) == (True, True) and faz(170, 1080, 1920) == (False, False) and faz(4000, 1080, 1920) == (True, True)
    )


def _conversa(nota, inicio=100):
    return {"inicio": inicio, "fim": inicio + 60, "interesse": nota, "resumo": "papo"}


def test_papo_so_sai_com_o_sim_do_dono_e_os_tres_sinais():
    visao = {
        "saem": [_conversa(7), _conversa(6, 300)],
        "podem": [_conversa(3, 500), _conversa(4, 700), _conversa(None, 900)],
    }

    def sem_reacao(a, b):
        return False

    nao = decisoes.conversas(visao, sem_reacao, tirar_papo=False)
    assert [(m["o_que"], m["inicio"]) for m in nao] == [("manter", 100)]
    sim = decisoes.conversas(visao, sem_reacao, tirar_papo=True)
    assert [(m["o_que"], m["inicio"]) for m in sim] == [("manter", 100), ("tirar", 500)]
    riu = decisoes.conversas(visao, lambda a, b: a == 500, tirar_papo=True)
    assert [m["o_que"] for m in riu] == ["manter"]


def test_tamanho_do_episodio():
    assert decisoes.tamanho(1000, 390, "enxuto", False) == "padrao"
    assert decisoes.tamanho(1000, 390, "", False) == "anotar"
    assert decisoes.tamanho(1000, 400, "enxuto", False) == "ok"
    assert decisoes.tamanho(1000, 995, "", False) == "refazer" and decisoes.tamanho(1000, 995, "", True) == "precisa"


def test_mudou_de_jogo():
    def r(*jogos, certeza="alta"):
        return {"certeza": certeza, "jogos": [{"jogo": j, "inicio": t} for j, t in jogos]}

    dois = r(("Minecraft", "00:00:00"), ("Terraria", "01:30:00"))
    assert decisoes.erros_dos_jogos(dois, 10_000) == []
    assert decisoes.divisas_dos_jogos(dois, 10_000) == [(5400.0, "Terraria")]
    assert decisoes.divisas_dos_jogos({**dois, "certeza": "baixa"}, 10_000) == []
    assert decisoes.divisas_dos_jogos(r(("A", "00:00:00"), ("a", "01:30:00")), 10_000) == []  # o mesmo jogo
    assert decisoes.divisas_dos_jogos(r(("A", "00:00:00"), ("B", "02:45:00")), 10_000) == []  # menos de 10 min dele
    assert decisoes.erros_dos_jogos(r(("A", "01:00:00"), ("B", "00:10:00")), 10_000)
    assert decisoes.erros_dos_jogos({"jogos": []}, 10) and decisoes.erros_dos_jogos([], 10)


def test_melhor_thumb_e_titulo():
    assert decisoes.melhor_titulo([]) == -1 and decisoes.melhor_titulo([1, 2]) == 0
    assert decisoes.melhor_thumb([{"parecida": True}, {"sem_camera": True}, {}]) == 2
    assert decisoes.melhor_thumb([{"parecida": True}]) == 0 and decisoes.melhor_thumb([]) == -1


def test_os_erros_do_claude_sao_reconhecidos_pelo_texto_de_verdade():
    from nucleo import claude_local

    assert decisoes.tipo_do_erro(str(claude_local.sem_login())) == "login"
    limite = claude_local._erro_de_parar("Claude AI usage limit reached|1700000000")
    assert limite and decisoes.tipo_do_erro(str(limite)) == "limite"
    assert decisoes.tipo_do_erro("[Errno 28] No space left on device") == "disco"
    assert decisoes.tipo_do_erro("o ffmpeg parou") == ""


# ------------------------------------------------------------------ a fila, com passos de mentira
class Tarefa(SimpleNamespace):
    def retrato(self):
        return {"frase": "", "pct": 50, "falta": ""}


class Mundo:
    """Um PC de mentira: cada passo, quando termina, grava <projeto>\\<passo>.feito."""

    def __init__(self, base: Path, pasta: Path):
        self.base, self.pasta, self.relogio = base, pasta, Relogio()
        self.fez, self.erros, self.abertas = [], {}, []
        self.cfg = {"automatico_ligado": True, "automatico_pasta": str(pasta), "automatico_esperar_parte_min": 0,
                    "espaco_livre_minimo_gb": 0, "pedido_ligado": False}  # fmt: skip (com o pedido: test_novo_video.py)
        self.motor = self.novo_motor()

    def novo_motor(self):
        return motor.Motor(self.relogio, self.relogio)

    def arquivo(self, item, nome):
        return self.base / item["projeto"] / f"{nome}.feito"

    def rodar(self, item, nome):
        self.fez.append((item["nome"], nome))
        t = Tarefa(id=f"{len(self.fez)}", fim=None, erro="", parado=False, linhas=[], modulo="", nome=nome, item=item, passo=nome,
                   do_automatico=True, projeto=item["projeto"])  # fmt: skip
        self.abertas.append(t)
        return t

    def terminar(self):
        for t in self.abertas:
            if t.fim is None:
                erro = self.erros.get((t.item["nome"], t.passo)) or self.erros.get(t.passo)
                if erro:
                    t.fim, t.erro = 1, erro
                else:
                    arq = self.arquivo(t.item, t.passo)
                    arq.parent.mkdir(parents=True, exist_ok=True)
                    arq.write_text("ok")
                    if t.passo == "juntar":
                        Path(t.item["video"]).parent.mkdir(parents=True, exist_ok=True)
                        Path(t.item["video"]).write_bytes(b"junto")
                    t.fim = 0
        self.abertas.clear()

    def andar(self, voltas=60):
        for _ in range(voltas):
            self.motor.tick(self.cfg)
            self.terminar()
            self.relogio.t += 61

    def situacoes(self):
        return {i["nome"]: i["situacao"] for i in self.motor.dados["itens"]}


@pytest.fixture
def mundo(tmp_path, pasta, monkeypatch):
    base = tmp_path / "shorts"
    base.mkdir()
    monkeypatch.setattr(diario, "pasta", lambda: tmp_path / "automatico")
    monkeypatch.setattr(passos, "PASTA_SHORTS", base)
    monkeypatch.setattr(motor, "PASTA_SHORTS", base)
    monkeypatch.setattr(passos, "PASTA_VIDEOS", tmp_path / "videos")
    monkeypatch.setattr(vigia, "ficha_do_video", lambda a: None if "corrompida" in a.name else dict(FICHA))
    monkeypatch.setattr(motor.claude_local, "disponivel", lambda: True)
    monkeypatch.setattr(acoes, "_tarefas", {})
    m = Mundo(base, pasta)
    config = motor.carregar_config
    monkeypatch.setattr(motor, "carregar_config", lambda: {**config(), "pedido_ligado": m.cfg["pedido_ligado"]})

    def troca(p):
        def feito(item):
            return m.arquivo(item, p.nome).exists() or (p.nome == "juntar" and len(item["arquivos"]) < 2)

        return motor.Passo(p.nome, p.frase, p.cadeia, p.pistas, feito, lambda i: m.rodar(i, p.nome))

    monkeypatch.setattr(motor, "DA_GRAVACAO", [troca(p) for p in motor.DA_GRAVACAO])
    monkeypatch.setattr(passos, "decidiu", lambda i: m.arquivo(i, "decidir").exists())
    monkeypatch.setattr(passos, "analisou", lambda i: m.arquivo(i, "analisar").exists())
    monkeypatch.setattr(passos, "escolher_embalagem", lambda i: None)
    monkeypatch.setattr(passos, "edicao_e_minha", lambda p: None)
    monkeypatch.setattr(acoes, "parar", lambda id_: [setattr(t, "parado", True) or setattr(t, "fim", 1)
                                                    for t in m.abertas if t.id == id_])  # fmt: skip
    return m


TODOS = [p.nome for p in motor.DA_GRAVACAO]


def test_uma_gravacao_fica_pronta_sem_nenhum_clique(mundo):
    _gravar(mundo.pasta / "live.mp4")
    mundo.andar()
    assert mundo.situacoes() == {"live": "pronto"}
    feitos = [p for _, p in mundo.fez]
    assert sorted(feitos) == sorted(set(TODOS) - {"juntar"}) and len(set(feitos)) == len(
        feitos
    )  # cada passo uma vez so
    assert feitos.index("gerar_shorts") < feitos.index("gerar_episodio")
    assert len(mundo.motor.avisos) == 1  # um aviso por gravacao


@pytest.mark.parametrize("passo", TODOS)
def test_cair_a_luz_em_cada_passo_continua_sem_repetir(mundo, passo):
    _gravar(mundo.pasta / "live parte 1.mp4", 100, 1_799_990_000.0)
    _gravar(mundo.pasta / "live parte 2.mp4", 100, 1_799_993_700.0)
    for _ in range(80):
        mundo.motor.tick(mundo.cfg)
        if any(t.passo == passo for t in mundo.abertas):
            break
        mundo.terminar()
        mundo.relogio.t += 61
    antes = [p for _, p in mundo.fez]
    assert passo in antes
    mundo.abertas.clear()  # o Studio morreu: nada do que estava aberto terminou
    mundo.motor = mundo.novo_motor()
    mundo.andar()
    assert list(mundo.situacoes().values()) == ["pronto"]
    feitos = [p for _, p in mundo.fez]
    repetidos = {p for p in feitos if feitos.count(p) > 1}
    assert passo in repetidos and all(feitos.count(p) == 2 for p in repetidos)
    assert len(repetidos) <= 2  # so o que estava rodando na hora (duas pistas)
    assert set(feitos) == set(TODOS)


def test_a_do_meio_corrompida_nao_para_as_outras(mundo):
    for n, nome in enumerate(("Boss um.mp4", "corrompida.mp4", "Boss dois.mp4")):
        _gravar(mundo.pasta / nome, 100 + n)
    mundo.andar(120)
    s = mundo.situacoes()
    assert s["Boss um"] == s["Boss dois"] == "pronto" and s["corrompida.mp4"] == "precisa"
    texto = mundo.motor.estado()["precisa"][0]["problemas"][0]["texto"]
    assert "Não consegui ler" in texto
    assert not any(nome == "corrompida.mp4" for nome, _ in mundo.fez)


def test_duas_tentativas_e_segue_para_o_proximo(mundo):
    _gravar(mundo.pasta / "Ruim.mp4", 100, 1_799_990_500.0)
    _gravar(mundo.pasta / "Boa.mp4", 101)
    mundo.erros["Ruim", "transcrever"] = "deu ruim"
    mundo.andar(120)
    assert mundo.fez.count(("Ruim", "transcrever")) == 2 and mundo.situacoes() == {"Ruim": "precisa", "Boa": "pronto"}
    assert "deu ruim" in mundo.motor.estado()["precisa"][0]["problemas"][0]["texto"]
    mundo.erros.clear()
    assert mundo.motor.tentar_de_novo(next(i["id"] for i in mundo.motor.dados["itens"] if i["nome"] == "Ruim"))
    mundo.andar(120)
    assert mundo.situacoes()["Ruim"] == "pronto"


def test_analise_com_problema_nao_segura_os_shorts(mundo):
    _gravar(mundo.pasta / "live.mp4")
    mundo.erros["analisar"] = "a analise parou"
    mundo.andar()
    feitos = {p for _, p in mundo.fez}
    assert "gerar_shorts" in feitos and "gerar_episodio" not in feitos and mundo.situacoes() == {"live": "precisa"}


def test_limite_do_claude_espera_e_termina_depois(mundo):
    from nucleo import claude_local

    _gravar(mundo.pasta / "live.mp4")
    mundo.erros["escolher"] = str(claude_local._erro_de_parar("Claude AI usage limit reached|1700000000"))
    mundo.andar(200)
    vezes = mundo.fez.count(("live", "escolher"))
    assert 4 <= vezes <= 10  # de meia em meia hora
    assert mundo.situacoes() == {"live": "andando"} and mundo.motor.estado()["claude"]["tipo"] == "limite"
    assert sum("limite" in d["texto"] for d in diario.ler()) == 1  # um aviso so
    mundo.erros.clear()
    mundo.andar(100)
    assert mundo.situacoes() == {"live": "pronto"}


def test_sem_claude_o_resto_continua(mundo, monkeypatch):
    _gravar(mundo.pasta / "live.mp4")
    monkeypatch.setattr(motor.claude_local, "disponivel", lambda: False)
    mundo.andar()
    assert ("live", "transcrever") in mundo.fez and mundo.situacoes() == {"live": "andando"}
    monkeypatch.setattr(motor.claude_local, "disponivel", lambda: True)
    mundo.andar(100)
    assert mundo.situacoes() == {"live": "pronto"}


def test_pausar_segura_o_proximo_e_continuar_retoma(mundo):
    _gravar(mundo.pasta / "live.mp4")
    while ("live", "transcrever") not in mundo.fez:
        mundo.motor.tick(mundo.cfg)
        if ("live", "transcrever") not in mundo.fez:
            mundo.terminar()
        mundo.relogio.t += 61
    mundo.motor.pausar()
    antes = list(mundo.fez)
    mundo.andar(20)
    assert mundo.fez == antes and mundo.motor.dados["itens"][0]["passos"]["transcrever"]["situacao"] == "feito"
    mundo.motor = mundo.novo_motor()  # fechou e abriu: continua pausado
    mundo.andar(5)
    assert mundo.fez == antes
    mundo.motor.continuar()
    mundo.andar()
    assert mundo.fez[len(antes)] == ("live", "analisar") and mundo.situacoes() == {"live": "pronto"}


def test_a_mais_nova_passa_na_frente_sem_interromper(mundo):
    _gravar(mundo.pasta / "Velha.mp4", 100, 1_799_990_000.0)
    while not mundo.abertas:
        mundo.motor.tick(mundo.cfg)
        mundo.relogio.t += 61
    _gravar(mundo.pasta / "Nova.mp4", 101, 1_799_995_000.0)
    for _ in range(5):
        mundo.motor.tick(mundo.cfg)
        mundo.relogio.t += 61
    assert mundo.fez == [("Velha", "transcrever")]  # o que roda nao para
    mundo.andar(120)
    assert mundo.fez[1] == ("Nova", "transcrever")
    assert mundo.situacoes() == {"Velha": "pronto", "Nova": "pronto"}


def test_o_que_ja_estava_na_pasta_fica_de_fora_ate_o_dono_pedir(mundo, monkeypatch):
    monkeypatch.setattr(motor, "salvar_config", lambda m: None)
    _gravar(mundo.pasta / "Antiga.mp4")
    mundo.motor.ligar(mundo.pasta)
    mundo.andar()
    assert mundo.fez == [] and mundo.motor.dados["itens"] == []
    chave = next(iter(mundo.motor.dados["vistos"]))
    assert mundo.motor.incluir(chave) and not mundo.motor.incluir(chave)
    mundo.andar()
    assert mundo.situacoes() == {"Antiga": "pronto"}


def test_projeto_que_o_dono_ja_comecou_nao_entra(mundo):
    arq = _gravar(mundo.pasta / "live.mp4")
    (mundo.base / "live").mkdir()
    gravar_json(mundo.base / "live" / "projeto.json", {"video": str(arq.resolve())})
    mundo.andar(20)
    assert mundo.motor.dados["itens"] == [] and "já começou" in diario.ler()[0]["texto"]


def test_nome_repetido_ganha_outro_projeto(mundo):
    _gravar(mundo.pasta / "live.mp4")
    (mundo.base / "live").mkdir()
    gravar_json(mundo.base / "live" / "projeto.json", {"video": str(mundo.base / "outra.mp4")})
    mundo.andar(10)
    assert mundo.motor.dados["itens"][0]["projeto"] == "live (2)"


def test_partes_viram_uma_gravacao_so(mundo):
    mundo.cfg["automatico_esperar_parte_min"] = 20
    base = time.mktime((2027, 1, 15, 20, 0, 0, 0, 0, -1))
    mundo.relogio.t = base + 7300
    _gravar(mundo.pasta / "2027-01-15 20-00-00.mkv", 100, base + 3600)
    _gravar(mundo.pasta / "2027-01-15 21-01-00.mkv", 101, base + 7260)
    mundo.andar(10)
    assert mundo.motor.dados["itens"] == []  # pode vir outra parte
    mundo.andar(100)
    item = mundo.motor.dados["itens"][0]
    assert (
        len(mundo.motor.dados["itens"]) == 1
        and len(item["arquivos"]) == 2
        and Path(item["video"]).parent.name == "juntadas"
    )
    assert mundo.fez[0][1] == "juntar" and item["situacao"] == "pronto"


def test_o_clique_do_dono_vence_e_nao_conta_como_falha(mundo):
    _gravar(mundo.pasta / "live.mp4")
    while not mundo.abertas:
        mundo.motor.tick(mundo.cfg)
        mundo.relogio.t += 61
    aberta = mundo.abertas[0]
    mundo.motor.ceder("outro projeto", "shorts.gerar_shorts")
    mundo.motor.ceder("live", "publicacao.medir_video")  # leve: nao atrapalha
    assert aberta.fim is None
    mundo.motor.ceder("live", "shorts.gerar_shorts")
    assert aberta.fim == 1
    dele = Tarefa(id="d", fim=None, modulo="shorts.gerar_shorts", nome="Gerar", projeto="live", do_automatico=False)
    acoes._tarefas["d"] = dele
    mundo.andar(10)
    assert len(mundo.fez) == 1 and "terminar o que começou" in mundo.motor.estado()["fila"][0]["espera"]
    dele.fim = 0
    mundo.andar()
    assert mundo.situacoes() == {"live": "pronto"}


def test_o_lote_e_varias_analises_do_dono_passam_na_frente(mundo, monkeypatch):
    """O lote de Shorts nao e uma tarefa comum, e "Analisar varias lives" mexe em varios projetos: os dois contam como do dono."""
    from interface_web import lote

    _comecar_um(mundo)
    feitos = len(mundo.fez)
    monkeypatch.setattr(lote, "rodando", lambda: True)
    monkeypatch.setattr(lote, "projetos", lambda: {"live"})
    mundo.motor.ceder("live", "shorts.lote")
    mundo.andar(10)
    assert len(mundo.fez) == feitos and mundo.motor._o_que_o_dono_roda() == (True, {"live"})
    monkeypatch.undo()
    t = Tarefa(id="v", fim=None, modulo="", nome="Analisar várias lives", projeto="", do_automatico=False)
    t.projetos = {"live", "outra"}
    monkeypatch.setattr(acoes, "_tarefas", {"v": t})
    assert mundo.motor._o_que_o_dono_roda() == (True, {"live", "outra"})


def test_parar_no_rodando_agora_espera_o_dono(mundo):
    _gravar(mundo.pasta / "live.mp4")
    while not mundo.abertas:
        mundo.motor.tick(mundo.cfg)
        mundo.relogio.t += 61
    mundo.abertas[0].parado, mundo.abertas[0].fim = True, 1
    mundo.andar(20)
    assert mundo.situacoes() == {"live": "parado"} and len(mundo.fez) == 1
    mundo.motor.tentar_de_novo(mundo.motor.dados["itens"][0]["id"])
    mundo.andar()
    assert mundo.situacoes() == {"live": "pronto"}


def test_disco_cheio_e_hd_desligado_esperam_sem_contar_falha(mundo, monkeypatch):
    arq = _gravar(mundo.pasta / "live.mp4")
    mundo.cfg["espaco_livre_minimo_gb"] = 50
    livre = [10 * 1024**3]
    monkeypatch.setattr(momento.espaco, "livre_no_disco", lambda *a: livre[0])
    mundo.andar(20)
    assert mundo.fez == [] and "espaço" in mundo.motor.estado()["fila"][0]["espera"]
    livre[0] = 500 * 1024**3
    guardado = arq.read_bytes()
    arq.unlink()
    mundo.andar(10)
    assert mundo.fez == [] and "HD externo" in mundo.motor.estado()["fila"][0]["espera"]
    _gravar(arq, len(guardado))
    mundo.andar()
    assert mundo.situacoes() == {"live": "pronto"}


def test_desligado_nao_faz_nada(mundo):
    _gravar(mundo.pasta / "live.mp4")
    mundo.cfg["automatico_ligado"] = False
    mundo.andar(20)
    assert mundo.fez == [] and mundo.motor.dados["itens"] == [] and not motor.Motor.arquivo().exists()


def test_projeto_excluido_sai_da_fila(mundo):
    import shutil

    _gravar(mundo.pasta / "live.mp4")
    mundo.andar(7)
    assert mundo.arquivo({"projeto": "live"}, "transcrever").exists()
    shutil.rmtree(mundo.base / "live")
    n = mundo.fez.count(("live", "transcrever"))
    mundo.andar(20)
    assert mundo.situacoes() == {"live": "tirado"} and mundo.fez.count(("live", "transcrever")) == n


def test_fila_estragada_nao_reedita_a_pasta_toda(mundo):
    _gravar(mundo.pasta / "live.mp4")
    mundo.andar()
    n = len(mundo.fez)
    motor.Motor.arquivo().write_text("{quebrado", encoding="utf-8")
    mundo.motor = mundo.novo_motor()
    mundo.andar(20)
    assert len(mundo.fez) == n and mundo.motor.arquivo().with_suffix(".estragado.json").exists()


# ------------------------------------------------------------------ a edicao do dono
def test_edicao_do_dono_nunca_e_mexida(tmp_path, monkeypatch):
    monkeypatch.setattr(passos, "PASTA_SHORTS", tmp_path)
    monkeypatch.setattr(diario, "pasta", lambda: tmp_path / "automatico")
    p = tmp_path / "live"
    p.mkdir()
    edicao = {"versao": 3, "trechos": [{"inicio": 1, "fim": 2, "origem": "auto"}]}
    gravar_json(p / "edicao.json", edicao)
    passos.edicao_e_minha(p)
    assert not passos.mexida_pelo_dono(p)
    gravar_json(p / "edicao.json", {**edicao, "titulo": "do dono"})
    assert passos.mexida_pelo_dono(p)
    antes = (p / "edicao.json").read_bytes()
    passos.decidir_agora({"projeto": "live", "id": "a"})
    assert (p / "edicao.json").read_bytes() == antes and ler_json(p / passos.ANOTACAO, {})["do_dono"]
    assert not (p / passos.COPIA).exists()


def test_corte_feito_a_mao_antes_do_automatico(tmp_path):
    gravar_json(tmp_path / "edicao.json", {"trechos": [{"inicio": 1, "fim": 2, "origem": "manual"}]})
    passos.edicao_e_minha(tmp_path)
    assert passos.mexida_pelo_dono(tmp_path)


# ------------------------------------------------------------------ o processo de um passo
def test_passo_nao_fica_esperando_resposta_e_a_trava_segura_o_segundo(tmp_path):
    """ "Gerar assim mesmo? (s/N)" no meio da noite: sem isto, a fila pararia ali para sempre."""
    import subprocess
    import sys

    (tmp_path / "pergunta.py").write_text(
        "try:\n    input('Gerar assim mesmo? ')\nexcept EOFError:\n    print('segui sozinho')\n", encoding="utf-8"
    )
    app = Path(motor.__file__).resolve().parent.parent
    env = {**os.environ, "PYTHONPATH": f"{app}{os.pathsep}{tmp_path}"}
    cmd = [sys.executable, "-m", "automatico.passo", str(tmp_path / "t.lock"), str(os.getpid()), "pergunta"]
    p = subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, text=True
    )  # a entrada fica aberta
    assert p.wait(20) == 0 and "segui sozinho" in p.stdout.read()
    p.stdin.close()
    p.stdout.close()


def test_serie_no_automatico_nunca_faz_a_segunda_duracao(tmp_path, monkeypatch):
    """A segunda duracao travaria a publicacao ate o dono assistir as duas (P9); roteiro com problema vira aviso."""
    from videos_longos import revisao_serie

    chamou, lista = [], [{"ok": True, "texto": "a", "detalhe": ""}]
    monkeypatch.setattr(passos, "PASTA_SHORTS", tmp_path)
    monkeypatch.setattr(passos, "rodar_modulo", lambda m, *a, **k: chamou.append((m, a)))
    monkeypatch.setattr(revisao_serie, "contexto", lambda p: {})
    monkeypatch.setattr(revisao_serie, "checklist", lambda rot, c: lista)
    passos.gerar_serie({"projeto": "Zelda - melhores momentos"})
    assert chamou == [("videos_longos.render_melhores", (tmp_path / "Zelda - melhores momentos",))]
    lista.append({"ok": False, "texto": "Nenhuma palavra cortada", "detalhe": "momento 3"})
    with pytest.raises(passos.Precisa, match="momento 3"):
        passos.gerar_serie({"projeto": "Zelda - melhores momentos"})


def test_duas_janelas_do_studio_so_uma_cuida_da_fila(mundo, monkeypatch):
    from nucleo.trava import trava

    monkeypatch.setattr(motor, "carregar_config", lambda: {"automatico_ligado": False})
    monkeypatch.setitem(motor._vivo, "outro", False)  # (no fim do teste, volta a ser o que era)
    monkeypatch.setitem(motor._vivo, "motor", None)
    with trava(diario.pasta() / "motor.lock") as minha:
        assert minha
        motor.iniciar()
        for _ in range(100):
            if motor.outro_studio():
                break
            time.sleep(0.02)
        assert motor.outro_studio() and acoes.ANTES_DO_CLIQUE == []
        motor.desligar()


def test_atualizando_nao_comeca_passo_novo(mundo):
    _gravar(mundo.pasta / "live.mp4")
    while not mundo.abertas:
        mundo.motor.tick(mundo.cfg)
        mundo.relogio.t += 61
    mundo.motor.segurar = True
    mundo.andar(10)
    assert len(mundo.fez) == 1 and mundo.motor.estado()["livre"]


def test_disco_cheio_no_meio_do_render_espera(mundo):
    _gravar(mundo.pasta / "live.mp4")
    mundo.erros["gerar_shorts"] = "[Errno 28] No space left on device"
    mundo.andar(100)
    assert mundo.situacoes() == {"live": "andando"}
    mundo.erros.clear()
    mundo.andar(100)
    assert mundo.situacoes() == {"live": "pronto"}


def test_conta_dos_jogos_aguenta_live_de_9_horas():
    blocos = [{"inicio": k * 30.0, "resumo": "andando na vila", "lugar": "vila"} for k in range(1080)]
    inicio = time.perf_counter()
    assert len(decisoes.pedido_dos_jogos(blocos)) < 80_000 and time.perf_counter() - inicio < 0.5


# ------------------------------------------------------------------ o que o revisor de fora achou na 1.31.0
def _grupo(pasta, nomes, quando):
    return [{**FICHA, "arquivo": str(a), "chave": vigia.chave(a), "acabou": quando + k}
            for k, a in enumerate(_gravar(pasta / n, 10 + k) for k, n in enumerate(nomes))]  # fmt: skip


def _comecar_um(mundo):
    _gravar(mundo.pasta / "live.mp4")
    while not mundo.abertas:
        mundo.motor.tick(mundo.cfg)
        mundo.relogio.t += 61


def test_duas_lives_em_partes_nunca_dividem_o_mesmo_arquivo(mundo):
    from videos_longos.juntar import arq_partes

    m = mundo.motor
    m._novo_da_pasta(_grupo(mundo.pasta, ["Bully 1.mp4", "Bully 2.mp4"], 1))
    m._novo_da_pasta(_grupo(mundo.pasta, ["Bully 3.mp4", "Bully 4.mp4"], 9))
    a, b = m.dados["itens"]
    assert a["video"] != b["video"] and a["projeto"] != b["projeto"]
    video = Path(a["video"])
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"1")
    gravar_json(arq_partes(video), {"partes": [{"arquivo": "Bully 3.mp4"}, {"arquivo": "Bully 4.mp4"}]})
    assert not passos.juntou(a)
    with pytest.raises(passos.Precisa):  # e nunca joga fora o video da outra
        passos.juntar(a)
    gravar_json(arq_partes(video), {"partes": [{"arquivo": "Bully 1.mp4"}, {"arquivo": "Bully 2.mp4"}]})
    assert passos.juntou(a)


def test_fechar_com_passo_rodando_continua_na_proxima_vez(mundo):
    _comecar_um(mundo)
    assert mundo.motor.trabalhando()
    mundo.motor.vai_fechar()
    assert not mundo.motor.trabalhando()  # a janela nao pergunta de novo no meio da atualizacao
    for t in list(mundo.abertas):
        acoes.parar(t.id)
    mundo.motor.tick(mundo.cfg)
    assert mundo.situacoes() == {"live": "andando"} and len(mundo.fez) == 1
    mundo.motor.continuar()  # desistiu de atualizar
    assert not mundo.motor.segurar


def test_excluir_segura_e_tira_da_fila(mundo):
    _comecar_um(mundo)
    feitos = len(mundo.fez)
    mundo.motor.ceder("live", nome="Excluir")
    for _ in range(3):
        mundo.motor.tick(mundo.cfg)
    assert len(mundo.fez) == feitos  # a Lixeira pode demorar: nada recomeca no meio
    mundo.motor.ceder("live", nome="Excluiu")
    assert mundo.situacoes() == {"live": "tirado"}


def test_clique_do_dono_reserva_o_projeto(mundo):
    _comecar_um(mundo)
    feitos = len(mundo.fez)
    mundo.motor.ceder("live", "shorts.gerar_shorts")
    mundo.motor.tick(mundo.cfg)
    assert len(mundo.fez) == feitos
    mundo.relogio.t += 11
    mundo.motor.tick(mundo.cfg)
    mundo.motor.tick(mundo.cfg)
    assert len(mundo.fez) == feitos + 1


def test_gravacao_que_nao_abriu_e_lida_de_novo(mundo):
    arq = _gravar(mundo.pasta / "corrompida.mkv")
    mundo.andar(8)
    item = mundo.motor.dados["itens"][0]
    assert item["passos"]["abrir"]["situacao"] == "falhou"
    assert mundo.motor.tentar_de_novo(item["id"])
    assert mundo.motor.dados["itens"] == [] and vigia.chave(arq) not in mundo.motor.dados["vistos"]
    mundo.andar(8)
    assert len(mundo.motor.dados["itens"]) == 1


def test_religar_na_mesma_pasta_nao_perde_a_que_acabou_de_chegar(mundo, monkeypatch):
    arq = _gravar(mundo.pasta / "nova.mp4")
    monkeypatch.setattr(
        motor, "carregar_config", lambda: {"automatico_ligado": True, "automatico_pasta": str(mundo.pasta)}
    )
    monkeypatch.setattr(motor, "salvar_config", lambda d: None)
    mundo.motor.ligar(mundo.pasta)
    assert vigia.chave(arq) not in mundo.motor.dados["vistos"]
    monkeypatch.setattr(
        motor, "carregar_config", lambda: {"automatico_ligado": False, "automatico_pasta": str(mundo.pasta)}
    )
    mundo.motor.ligar(mundo.pasta)
    assert mundo.motor.dados["vistos"][vigia.chave(arq)] == "ja_estava"


def test_serie_pode_ser_refeita(mundo):
    m = mundo.motor
    velho = m.fazer_serie("Bully")
    assert m.fazer_serie("Bully") is velho
    velho["situacao"] = "pronto"
    novo = m.fazer_serie("Bully")
    assert novo is not velho and velho["situacao"] == "tirado" and novo["situacao"] == "andando"


def test_titulo_que_chega_depois_do_limite_e_usado(monkeypatch):
    from publicacao import embalagem

    g = {"titulos": [], "thumbs": [{"arquivo": "a"}], "aviso": "O limite de uso do seu plano do Claude acabou"}
    monkeypatch.setattr(passos, "rascunhos_longos", lambda i: [{"projeto": "p", "video": "v"}])
    monkeypatch.setattr(embalagem, "guardada", lambda p, i: g)
    item = {}
    passos.escolher_embalagem(item)
    g.update(titulos=[{"titulo": "Bom"}], aviso="")
    passos.escolher_embalagem(item)
    assert item["escolhas"]["ep"] == {"titulo": 0, "thumb": 0}
    item["escolhas"]["ep"]["titulo"] = 3  # o dono trocou: fica
    passos.escolher_embalagem(item)
    assert item["escolhas"]["ep"]["titulo"] == 3


def test_nome_comprido_repetido_nao_perde_o_numero(tmp_path, monkeypatch):
    from nucleo.comum import nome_seguro

    monkeypatch.setattr(passos, "PASTA_SHORTS", tmp_path)
    primeiro = passos.projeto_livre("a" * 90, tmp_path / "x.mp4", set())
    segundo = passos.projeto_livre("a" * 90, tmp_path / "y.mp4", {primeiro.casefold()})
    assert segundo != primeiro and segundo.endswith("(2)") and nome_seguro(segundo) == segundo


def test_analise_refeita_continua_sendo_do_automatico(tmp_path, monkeypatch):
    monkeypatch.setattr(passos, "PASTA_SHORTS", tmp_path)
    p = tmp_path / "live"
    (p / "analise").mkdir(parents=True)
    gravar_json(p / "edicao.json", {"trechos": [{"inicio": 1, "fim": 2, "origem": "auto"}]})
    passos.edicao_e_minha(p)
    (p / passos.COPIA).write_text("{}")
    (p / "analise" / "analise.json").write_text("{}")
    monkeypatch.setattr("videos_longos.dividir_com_claude.plano_da_live",
                        lambda *a: {"duracao": 100.0, "plano": {"dur_final": 100.0}, "dados": {}})  # fmt: skip
    assert passos._conferir_tamanho({"projeto": "live"}, p, {}) == "refazer" and not (p / passos.COPIA).exists()
    gravar_json(p / "edicao.json", {"trechos": [{"inicio": 1, "fim": 3, "origem": "auto"}]})
    m = motor.Motor()
    m._feito(m._novo("live", "live"), m._passo("analisar"))
    assert not passos.mexida_pelo_dono(p)


def test_video_gerado_de_novo_volta_a_ser_conferido(mundo, monkeypatch):
    m, faltam = mundo.motor, [0]
    item = m._novo("live", "live", episodio=False)
    passos.pasta(item).mkdir(parents=True)
    for p in m._passos(item):
        item["passos"][p.nome] = {"situacao": "feito"}
    item["situacao"] = "pronto"
    monkeypatch.setattr(m._passo("conferir_shorts"), "falta", lambda i: faltam[0])
    m._gerados_de_novo()
    assert item["situacao"] == "pronto"
    faltam[0] = 1
    m._gerados_de_novo()
    assert item["situacao"] == "andando" and "conferir_shorts" not in item["passos"]


def test_sem_limite_na_serie_espera_em_vez_de_fazer_pior(monkeypatch):
    from nucleo import claude_local

    erro = claude_local.ErroLimite("acabou")
    monkeypatch.delenv("STUDIO_AUTOMATICO", raising=False)
    assert not claude_local.esperar_o_claude(erro)  # no clique do dono, segue como sempre
    monkeypatch.setenv("STUDIO_AUTOMATICO", "1")
    assert claude_local.esperar_o_claude(erro) and not claude_local.esperar_o_claude(ValueError("x"))


def test_segunda_janela_so_mostra(monkeypatch):
    from interface_web import prontos

    monkeypatch.setitem(motor._vivo, "outro", True)
    for acao in ("automatico_pausar", "automatico_tirar", "prontos_descartar", "automatico_desligar"):
        with pytest.raises(acoes.Aviso, match="outra janela"):
            prontos.executar(acao, {})
    assert "estado" in prontos.executar("automatico_estado", {})


def test_o_windows_fechando_tudo_nao_conta_como_falha(mundo):
    """Teste real: o PC fechou no meio do episodio, e a fila parou em "precisa de voce" em vez de continuar."""
    _gravar(mundo.pasta / "live.mp4")
    mundo.erros["gerar_episodio"] = "O programa parou com erro (código 3221225794)."
    while sum(p == "gerar_episodio" for _, p in mundo.fez) < 3:
        mundo.andar(1)
    assert mundo.situacoes() == {"live": "andando"}
    mundo.erros.clear()
    mundo.motor = mundo.novo_motor()  # abriu o Studio de novo
    mundo.andar()
    assert mundo.situacoes() == {"live": "pronto"}


def test_o_mesmo_codigo_sem_parar_vira_precisa_de_voce(mundo):
    _gravar(mundo.pasta / "live.mp4")
    mundo.erros["gerar_episodio"] = "O programa parou com erro (código 3221225794)."
    mundo.andar(80)
    assert mundo.situacoes() == {"live": "precisa"}


# ------------------------------------------------------------------ o dono escolhe o video na tela
def test_escolher_video_de_qualquer_pasta_passa_na_frente(mundo, tmp_path):
    (tmp_path / "outra").mkdir()
    antiga = _gravar(tmp_path / "outra" / "Antiga.mp4", 77)
    _gravar(mundo.pasta / "Nova.mp4")
    mundo.andar(4)
    assert mundo.motor.editar_escolhidos([str(antiga)]) == {"entraram": ["Antiga"], "fora": []}
    assert mundo.motor.estado()["fila"][0]["nome"] == "Antiga"
    assert "já está na fila" in mundo.motor.editar_escolhidos([str(antiga)])["fora"][0]
    mundo.andar(80)
    assert mundo.situacoes() == {"Antiga": "pronto", "Nova": "pronto"} and antiga.exists()
    assert "já editou" in mundo.motor.editar_escolhidos([str(antiga)])["fora"][0]


def test_escolher_o_que_ja_estava_na_pasta_nao_edita_duas_vezes(mundo, monkeypatch):
    monkeypatch.setattr(motor, "salvar_config", lambda m: None)
    arq = _gravar(mundo.pasta / "Antiga.mp4")
    mundo.motor.ligar(mundo.pasta)
    assert mundo.motor.editar_escolhidos([str(arq)])["entraram"] == ["Antiga"]
    mundo.andar()
    assert mundo.situacoes() == {"Antiga": "pronto"} and mundo.motor.estado()["ja_estavam"] == 0


def test_escolher_diz_por_que_nao_entrou(mundo, monkeypatch):
    curta, ruim = _gravar(mundo.pasta / "curta.mp4"), _gravar(mundo.pasta / "corrompida.mp4")
    meu, pronto = _gravar(mundo.pasta / "minha.mp4", 55), _gravar(mundo.base / "01 - Um.mp4")
    (mundo.base / "minha").mkdir()
    gravar_json(mundo.base / "minha" / "projeto.json", {"video": str(meu.resolve())})
    ler = vigia.ficha_do_video
    monkeypatch.setattr(vigia, "ficha_do_video", lambda a: {**FICHA, "duracao": 30.0} if a.name == "curta.mp4" else ler(a))
    r = mundo.motor.editar_escolhidos([str(x) for x in (curta, ruim, meu, pronto)])
    juntos = "\n".join(r["fora"])
    assert r["entraram"] == [] and len(r["fora"]) == 4 and mundo.motor.dados["itens"] == []
    for pedaco in ("teste de gravação", "não consegui ler", "já começou um projeto", "já foi feito pelo Studio"):
        assert pedaco in juntos


def test_escolher_de_novo_o_que_saiu_da_fila_ou_foi_excluido(mundo):
    import shutil

    arq = _gravar(mundo.pasta / "live.mp4")
    mundo.andar(7)
    mundo.motor.tirar_da_fila(mundo.motor.dados["itens"][0]["id"])
    assert mundo.motor.editar_escolhidos([str(arq)])["entraram"] == ["live"]
    mundo.andar()
    assert mundo.situacoes() == {"live": "pronto"}
    shutil.rmtree(mundo.base / "live")
    assert mundo.motor.editar_escolhidos([str(arq)])["entraram"] == ["live"]
    mundo.andar()
    assert mundo.situacoes() == {"live": "pronto"} and mundo.fez.count(("live", "transcrever")) == 2


def test_partes_escolhidas_viram_uma_gravacao_so(mundo):
    base = time.mktime((2027, 1, 15, 20, 0, 0, 0, 0, -1))
    a = _gravar(mundo.pasta / "2027-01-15 20-00-00.mkv", 100, base + 3600)
    b = _gravar(mundo.pasta / "2027-01-15 21-01-00.mkv", 101, base + 7260)
    assert len(mundo.motor.editar_escolhidos([str(b), str(a)])["entraram"]) == 1
    assert len(mundo.motor.dados["itens"][0]["arquivos"]) == 2
