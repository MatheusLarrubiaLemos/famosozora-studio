# Testes da triagem do ano (videos_longos/triagem.py) e das pecas dela: transcrever so alguns pedacos do video, momentos
# so desses pedacos (momentos_v2.marcar_janelas) e o volume que a analise ja mediu. Os rapidos nao usam ffmpeg, modelo,
# Whisper nem internet: o som de cada live e inventado (o que o detector ouviria), e o Whisper e o Claude sao de mentira.
# O lento (-m lento) faz a triagem de tres lives pequenas com o ffmpeg de verdade.
import itertools
import json
import re
import shutil
import subprocess
import threading
import types
from collections import Counter

import numpy as np
import pytest

from autoedit import eventos, melhores_momentos, proxy, sinais_audio
from autoedit import momentos_v2 as mv
from autoedit import zonas as zn
from autoedit.base import Cancelado, cache_valido, gravar_cache, pasta_analise
from nucleo import claude_local, comum, transcrever
from nucleo.comum import carregar_config, gravar_json, ler_json, ler_tempo
from videos_longos import outro, preparar_fontes, serie_melhores, triagem

CONF = triagem.config_triagem({})
H = 3600


# --------------------------------------------------------------------------- um ano de mentira


def leitura(segundos: int, volume=-45.0, **sons) -> dict:
    """O que o detector guardaria desta live. sons = {tipo: [segundos em que ele soa]}; volume em dB, a cada 0,1 s."""
    janelas = segundos - 1
    notas = np.zeros((janelas, len(eventos.GRUPOS)))
    for tipo, quando in sons.items():
        for t in quando:
            notas[max(0, t - 1) : t + 2, eventos.COLUNA[tipo]] = 0.9
    db = np.clip((np.broadcast_to(volume, segundos * 10) + 60) / 60, 0, 1)
    return {"duracao": float(segundos), "janela": 2.0, "passo": 1.0, "notas": eventos._texto(np.round(notas * 255)),
            "classes": eventos._texto(np.zeros_like(notas)), "volume": eventos._texto(np.round(db * 255)),
            "volume_voz": None}  # fmt: skip


class WhisperFalso:
    """Uma fala de 3 s a cada 5 s, com o tempo do pedaco que recebeu (como o de verdade). Nenhuma repete: frase repetida
    e tratada como invencao do Whisper (autoedit/alucinacao.py)."""

    def transcribe(self, audio, **_opcoes):
        def falas():
            for k in range(int((len(audio) / 16000 - 4) // 5) + 1):
                t, ditas = 1.0 + 5 * k, [f"agora{k}", "vai", f"lance{k}"]
                palavras = [
                    types.SimpleNamespace(start=t + n, end=t + n + 0.8, word=f" {p}") for n, p in enumerate(ditas)
                ]
                yield types.SimpleNamespace(start=t, end=t + 2.8, text=" " + " ".join(ditas), words=palavras)

        return falas(), None


class Ano:
    """As lives, o que soa em cada uma, e tudo o que a triagem fez: ouvidas, transcritos [(video, inicio, segundos)] e
    pedidos ao Claude."""

    def __init__(self, tmp_path):
        self.videos, self.raiz = tmp_path / "videos", comum.PASTA_SHORTS / "Retrospectiva 2026"
        self.videos.mkdir()
        self.raiz.mkdir()
        self.sons, self.fontes, self.ouvidas, self.transcritos, self.pedidos = {}, [], [], [], []

    def live(self, nome, minutos=60, jogo="Jogo A", projeto=False, falas=False, **sons):
        """Uma live. projeto = ja tem projeto em shorts\\; falas = ja foi transcrita inteira."""
        video = self.videos / f"{nome}.mp4"
        video.write_bytes(nome.encode())
        self.sons[video.name] = leitura(int(minutos * 60), **sons)
        pasta = comum.PASTA_SHORTS / nome if projeto or falas else self.raiz / "_fontes" / nome
        if projeto or falas:
            pasta.mkdir()
            gravar_json(pasta / "projeto.json", {"video": str(video), "duracao": minutos * 60.0})
        if falas:
            dados = transcrever._segmentos(WhisperFalso(), np.zeros(int(minutos * 60) * 16000, np.int8), 0.0, {})
            transcrever.gravar_arquivos(pasta, video, minutos * 60.0, list(dados))
        fonte = {"ep": len(self.fontes) + 1, "video": video, "pasta": pasta, "titulo_ep": nome, "jogo": jogo, "serie": "",
                 "data": "2026-03-10", "duracao": minutos * 60.0}  # fmt: skip
        self.fontes.append(fonte)
        return fonte

    def pedir(self, pedido, validar):
        """O Claude: um momento de 20 s no meio de cada pedaco que recebeu."""
        self.pedidos.append(pedido)
        texto = pedido.split("=== TRANSCRIÇÃO ===")[1]
        partes = re.findall(r"\[=== PEDAÇO \d+: ([\d:]+) a ([\d:]+) ===\]", texto) or [("00:00:00", "00:01:00")]
        momentos = [arco((ler_tempo(a) + ler_tempo(b)) / 2) for a, b in partes]
        assert validar({"momentos": momentos}) == []
        return {"momentos": momentos}

    def triar(self, com_claude=True, **mais):
        cfg = {**carregar_config(), **mais.pop("cfg", {})}
        return triagem.triar(
            self.fontes, self.raiz, cfg, self.pedir if com_claude else None, avisar=lambda _x: None, **mais
        )


def arco(t, nota=8):
    return {"inicio_setup": t - 10, "pico": t, "fim_reacao": t + 10, "nota": nota, "tipo": "fail", "clima": "engracado",
            "titulo": f"lance {t:.0f}", "por_que": "caiu", "reacao_forte": True, "progresso": True}  # fmt: skip


@pytest.fixture
def ano(tmp_path, monkeypatch, sem_ffprobe):
    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path)
    monkeypatch.setattr(comum, "PASTA_SHORTS", tmp_path / "shorts")
    monkeypatch.setattr(serie_melhores, "PASTA_SHORTS", tmp_path / "shorts")
    monkeypatch.setattr(comum, "DADOS_APP", tmp_path / "dados")
    for pasta in ("shorts", "dados"):
        (tmp_path / pasta).mkdir()
    a = Ano(tmp_path)

    def escutar(_modelo, video, _pa, _faixa, _escuta, _duracao, _cancelar, progresso):
        a.ouvidas.append(video.stem)
        if progresso:
            progresso(1.0)
        return a.sons[video.name]

    def som(video, inicio, segundos):
        a.transcritos.append((video.stem, inicio, segundos))
        return np.zeros(int(segundos * 16000), np.float32)

    monkeypatch.setattr(eventos, "_faixas_de_som", lambda video: (1, a.sons[video.name]["duracao"]))
    monkeypatch.setattr(eventos, "_carregar_modelo", lambda: object())
    monkeypatch.setattr(eventos, "_escutar", escutar)
    monkeypatch.setattr(transcrever, "modelo_whisper", WhisperFalso)
    monkeypatch.setattr(transcrever, "extrair_audio", som)
    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    monkeypatch.setattr(outro, "achar_outro", lambda: None)
    return a


def dentro(t, janelas):
    return any(a <= t <= b for a, b in janelas)


def por_nome(r, ano):
    return dict(zip([f["titulo_ep"] for f in ano.fontes], r["fontes"]))


# --------------------------------------------------------------------------- transcrever so os pedacos


def test_transcreve_so_os_pedacos_com_o_tempo_do_video_inteiro(ano):
    video, andou = ano.live("a")["video"], []
    pedacos = list(transcrever.transcrever_janelas(video, [(100.0, 130.0), (900.0, 960.0)], ao_andar=andou.append))
    assert [(a, b) for a, b, _ in pedacos] == [(100, 130), (900, 960)]
    assert ano.transcritos == [("a", 100, 30), ("a", 900, 60)]
    falas = pedacos[1][2]
    assert falas[0]["inicio"] == 901 and falas[0]["palavras"][2] == {"i": 903.0, "f": 903.8, "p": "lance0"}
    assert all(100 <= s["inicio"] < s["fim"] <= 130 for s in pedacos[0][2])
    assert andou == sorted(andou) and andou[-1] == 90


def test_pedaco_comprido_sai_em_blocos_sem_buraco(ano, monkeypatch):
    """O PC desligou no meio de um video inteiro: so o bloco que estava pela metade se perde."""
    monkeypatch.setattr(transcrever, "BLOCO_S", 100)
    monkeypatch.setattr(transcrever, "MARGEM_S", 10)
    blocos = [(a, b) for a, b, _ in transcrever.transcrever_janelas(ano.live("a")["video"], [(50.0, 300.0)])]
    assert len(blocos) == 3 and blocos[0][0] == 50 and blocos[-1][1] == 300
    assert all(x[1] == y[0] for x, y in itertools.pairwise(blocos))
    assert all(b - a <= 110 for a, b in blocos)


def test_cancelar_no_meio_de_um_pedaco_nao_entrega_ele_pela_metade(ano):
    vezes = iter([False] * 8 + [True] * 100)
    pedacos = transcrever.transcrever_janelas(
        ano.live("a")["video"], [(0.0, 30.0), (100.0, 160.0)], lambda: next(vezes)
    )
    assert [(a, b) for a, b, _ in pedacos] == [(0, 30)]
    ano.transcritos.clear()  # cancelado antes de comecar: nem tira o som do video
    assert list(transcrever.transcrever_janelas(ano.fontes[0]["video"], [(0.0, 30.0)], lambda: True)) == []
    assert ano.transcritos == []


def test_transcricao_dos_pedacos_marca_onde_pula(ano):
    f = ano.live("a", projeto=True)
    projeto = {**ler_json(f["pasta"] / "projeto.json"), "camera_area": [0, 0, 0.3, 0.3], "jogo": "Jogo A"}
    gravar_json(f["pasta"] / "projeto.json", projeto)
    pedacos = [[10.0, 30.0], [600.0, 620.0]]
    falas = [s for *_, dela in transcrever.transcrever_janelas(f["video"], pedacos) for s in dela]
    transcrever.gravar_arquivos(f["pasta"], f["video"], 3600.0, falas, pedacos)
    texto = (f["pasta"] / "transcricao_para_claude.txt").read_text(encoding="utf-8")
    assert texto.count("[...]") == 1 and "[...]\n[00:10:01-00:10:03] agora0 vai lance0" in texto
    assert ler_json(f["pasta"] / "transcricao.json")["janelas"] == pedacos
    agora = ler_json(f["pasta"] / "projeto.json")
    assert agora["camera_area"] == [0, 0, 0.3, 0.3] and agora["jogo"] == "Jogo A"
    transcrever.gravar_arquivos(f["pasta"], f["video"], 3600.0, falas)  # a transcricao inteira continua como era
    assert "janelas" not in ler_json(f["pasta"] / "transcricao.json")
    assert "[...]" not in (f["pasta"] / "transcricao_para_claude.txt").read_text(encoding="utf-8")


# --------------------------------------------------------------------------- volume ja medido e zonas


@pytest.mark.parametrize("com_a_leve", [True, False])
def test_volume_medido_na_versao_leve_nao_e_medido_de_novo(ano, monkeypatch, com_a_leve):
    """A analise da live mede o som na versao leve dela. Antes o pedido de momentos nao reconhecia e media tudo de novo
    (e trocava o som.json, que tinha a deteccao de voz, por um sem ela)."""
    f = ano.live("a", projeto=True)
    pa = pasta_analise(f["pasta"])
    leve = proxy.arq_proxy(pa)
    leve.write_bytes(b"versao leve")
    gravar_cache(pa / "proxy.json", f["video"], proxy.VERSAO, {})
    gravar_cache(pa / "som.json", leve, sinais_audio.VERSAO, {"volume": [0.25, 0.5]})
    if not com_a_leve:  # foi para a Lixeira pela tela Liberar espaco: a medida continua valendo
        leve.unlink()
    monkeypatch.setattr(sinais_audio, "medir", lambda *_a, **_k: pytest.fail("mediu de novo"))
    assert mv.volumes(f["pasta"], f["video"], 60) == [0.25, 0.5]
    if com_a_leve:
        leve.write_bytes(b"versao leve feita de novo")  # a medida era da antiga
        assert mv.volumes_guardados(f["pasta"], f["video"]) == []
        gravar_cache(pa / "som.json", leve, sinais_audio.VERSAO, {"volume": [0.25, 0.5]})
    f["video"].write_bytes(b"outra gravacao")  # agora sim: e outro video
    assert mv.volumes_guardados(f["pasta"], f["video"]) == []


def test_volume_do_detector_tambem_serve(ano, monkeypatch):
    f = ano.live("a", minutos=2, volume=-30.0)
    monkeypatch.setattr(sinais_audio, "medir", lambda *_a, **_k: pytest.fail("mediu de novo"))
    eventos.detectar(f["video"], f["pasta"])
    volume = mv.volumes(f["pasta"], f["video"], 120)
    assert len(volume) == 1200 and volume[0] == pytest.approx(0.5, abs=0.01)


def test_achar_as_zonas_nao_grava_e_calcular_grava(ano):
    f = ano.live("a", falas=True)
    preparo = {"duracao": 3600.0, "fim_util": 3500.0}
    achadas = zn.achar(f["pasta"], 3600.0, preparo=preparo)["zonas"]
    assert any(z["inicio"] == 3500 and z["fim"] == 3600 for z in achadas)
    assert not (f["pasta"] / "analise" / zn.ARQUIVO).exists()
    assert zn.calcular(f["pasta"], 3600.0, preparo=preparo)["zonas"] == achadas == zn.guardadas(f["pasta"])


# --------------------------------------------------------------------------- momentos so dos pedacos


def marcar(ano, f, janelas, **mais):
    return mv.marcar_janelas(f["pasta"], f["video"], f["duracao"], {"ep": 4, "titulo": "live", "do_ano": True},
                             [{"inicio": a, "fim": b} for a, b in janelas], avisar=lambda _x: None, **mais)  # fmt: skip


def test_o_pedido_so_leva_os_pedacos(ano):
    f = ano.live("a", falas=True)

    def pedir(pedido, validar):
        assert "não cabe inteiro em nenhum dos pedaços" in validar({"momentos": [arco(1500)]})[0]
        return ano.pedir(pedido, validar)

    r = mv.marcar_janelas(f["pasta"], f["video"], 3600.0, {"ep": 4, "titulo": "live", "do_ano": True, "data": "2026-03-10"},
                          [{"inicio": 600, "fim": 700, "pista": "já virou corte de Short"}, {"inicio": 2000, "fim": 2100}],
                          {"jogo": "Jogo A"}, pedir=pedir)  # fmt: skip
    [pedido] = ano.pedidos
    texto = pedido.split("=== TRANSCRIÇÃO ===")[1]
    assert re.findall(r"\n\[=== PEDAÇO (\d)", texto) == ["1", "2"]
    assert "(já virou corte de Short)" in texto and "NÃO é a live inteira" in pedido
    horas = [ler_tempo(x) for x in re.findall(r"\[(\d\d:\d\d:\d\d)-", texto)]
    assert horas and all(599 <= t <= 701 or 1999 <= t <= 2101 for t in horas)
    assert (
        "RETROSPECTIVA DO ANO" in pedido and "ano inteiro" in pedido and "2026-03-10" in pedido and "Jogo A" in pedido
    )
    assert [m["id"] for m in r["momentos"]] == ["ep04_01", "ep04_02"] and r["fonte"] == "claude" and r["pedidos"] == 1


def test_os_picos_de_volume_do_pedido_sao_so_dos_pedacos(ano):
    f = ano.live("a", falas=True, volume=volume_db(3600, (650, 652), (3000, 3002)))
    eventos.detectar(f["video"], f["pasta"])
    marcar(ano, f, [(600, 700)], pedir=ano.pedir)
    picos = ano.pedidos[0].split("Os maiores picos de volume")[1].split("\n\n")[0]
    assert "00:10:5" in picos and "00:50:0" not in picos


def test_momento_que_quase_nao_cabe_no_pedaco_sai():
    pedacos = [{"inicio": 600.0, "fim": 700.0}]
    m = {"inicio": 690.0, "pico": 695.0, "fim": 720.0}
    assert mv._dentro_do_pedaco([m, {**m, "pico": 760.0}], pedacos, 12) == []  # so 10 s dele; e um de fora
    assert mv._dentro_do_pedaco([{**m, "inicio": 680.0}], pedacos, 12) == [{"inicio": 680, "pico": 695, "fim": 700}]


def test_momento_nao_passa_de_um_pedaco_para_o_outro(ano):
    validar = mv.validador(3600.0, [], {}, [(600.0, 700.0), (720.0, 800.0)])
    assert validar({"momentos": [arco(650)]}) == []
    [erro] = validar({"momentos": [arco(705)]})
    assert "não cabe inteiro em nenhum dos pedaços" in erro


def test_fala_cortada_pela_beirada_do_pedaco_nao_vira_momento(ano):
    """O pedaco comeca no meio de uma palavra e termina no meio de outra: o momento que encosta nas beiradas recua."""
    f = ano.live("a", projeto=True)
    palavras = [{"i": 100.0 + 0.5 * k, "f": 100.45 + 0.5 * k, "p": "oi"} for k in range(8)]  # fala colada no comeco
    palavras += [{"i": t, "f": t + 0.4, "p": "oi"} for t in (120.0, 150.0)]
    palavras += [{"i": 196.0 + 0.5 * k, "f": 196.45 + 0.5 * k, "p": "oi"} for k in range(8)]  # e no fim
    falas = [{"inicio": p["i"], "fim": p["f"], "texto": f"fala {k}", "palavras": [p]} for k, p in enumerate(palavras)]
    transcrever.gravar_arquivos(f["pasta"], f["video"], 3600.0, falas, [[100.0, 200.0]])

    def pedir(_pedido, _validar):
        return {"momentos": [{**arco(130), "inicio_setup": 100, "fim_reacao": 140}, {**arco(170), "fim_reacao": 200}]}

    a, b = marcar(ano, f, [(100, 200)], pedir=pedir)["momentos"]
    assert 103.95 < a["inicio"] < 110 and 180 < b["fim"] < 196


def test_o_claude_so_le_o_que_ainda_nao_leu(ano):
    f = ano.live("a", falas=True)
    marcar(ano, f, [(600, 700), (2000, 2100)], pedir=ano.pedir)
    r = marcar(ano, f, [(600, 700), (2000, 2100)], pedir=ano.pedir)
    assert len(ano.pedidos) == 1 and r["pedidos"] == 0 and len(r["momentos"]) == 2 and r["fonte"] == "claude"
    r = marcar(ano, f, [(600, 700), (3000, 3100)], pedir=ano.pedir)
    texto = ano.pedidos[1].split("=== TRANSCRIÇÃO ===")[1]
    assert len(ano.pedidos) == 2 and "PEDAÇO 1: 00:50:00" in texto and "PEDAÇO 2" not in texto
    assert [round(m["pico"]) for m in r["momentos"]] == [650, 3050]  # o que nao foi pedido desta vez nao aparece
    r = marcar(ano, f, [(600, 700), (2000, 2100), (3000, 3100)], pedir=ano.pedir)
    assert len(ano.pedidos) == 2 and [round(m["pico"]) for m in r["momentos"]] == [
        650,
        2050,
        3050,
    ]  # mas ficou guardado
    marcar(ano, f, [(600, 700)], perfil={"jogo": "Outro"}, pedir=ano.pedir)
    assert len(ano.pedidos) == 3  # mudou o jogo: o que foi lido antes nao vale


def test_sem_o_claude_usa_a_reserva_e_com_ele_refaz(ano, monkeypatch):
    f = ano.live("a", falas=True)
    reserva = [{"inicio": t, "pico": t + 10, "fim": t + 20, "nota": 7, "fonte": "sinais"} for t in (640, 1500)]
    r = marcar(ano, f, [(600, 700)], reserva=reserva)
    assert [m["inicio"] for m in r["momentos"]] == [pytest.approx(640, abs=3)]  # so o que esta no pedaco
    assert r["fonte"] == "sinais" and "Sem o Claude Code" in r["aviso"]
    r = marcar(ano, f, [(600, 700)], reserva=reserva, pedir=ano.pedir)
    assert r["fonte"] == "claude" and len(ano.pedidos) == 1 and r["aviso"] == ""

    # um momento dos sinais dentro do outro do canal nao entra
    no_outro = [{**reserva[0], "inicio": 3560, "pico": 3570, "fim": 3580}]
    preparo = {"duracao": 3600.0, "fim_util": 3500.0}
    assert marcar(ano, f, [(3450, 3600)], reserva=no_outro, preparo=preparo)["momentos"] == []

    def quebrado(_pedido, _validar):
        raise RuntimeError("sem internet")

    r = marcar(ano, f, [(600, 700), (1450, 1550)], reserva=reserva, pedir=quebrado)
    assert r["fonte"] == "sinais" and "sem internet" in r["aviso"]
    assert [m["fonte"] for m in r["momentos"]] == ["claude", "sinais"]  # o que o Claude ja leu continua dele


# --------------------------------------------------------------------------- as marcas do detector nos pedidos


AJUSTES_DE_ANTES = {
    "melhores": {"transcricao"},
    "serie": {"transcricao", "zonas", "modelo", "jogo", "genero", "limites", "por_hora"},
}


@pytest.mark.parametrize("pedido_de", ["melhores", "serie"])
def test_marca_nova_entra_no_pedido_e_a_analise_antiga_continua_valendo(ano, monkeypatch, pedido_de):
    monkeypatch.setattr(mv, "volumes", lambda *_a: [0.1] * 36000)
    pedidos, arquivo = [], {"melhores": melhores_momentos.ARQUIVO, "serie": mv.ARQUIVO}[pedido_de]

    def pedir(pedido, _validar):
        pedidos.append(pedido)
        return {"momentos": [{**arco(600), "inicio": 590, "fim": 610}]}

    def escolher(f):
        if pedido_de == "serie":
            mv.marcar(f["pasta"], f["video"], 3600.0, {"ep": 1}, pedir=pedir, avisar=lambda _x: None)
        else:
            melhores_momentos.classificar(f["video"], f["pasta"], pasta_analise(f["pasta"]), pedir=pedir)
        return ler_json(pasta_analise(f["pasta"]) / arquivo)["ajustes"]

    f = ano.live("a", falas=True, risada=[603, 604, 605])
    texto = (f["pasta"] / "transcricao_para_claude.txt").read_text(encoding="utf-8")
    # sem o detector: tudo como era (o pedido e o que vale para o guardado continuar servindo)
    assert set(escolher(f)) == AJUSTES_DE_ANTES[pedido_de]
    if pedido_de == "melhores":  # a transcricao vai compacta, para gastar menos
        texto = claude_local.compactar(texto)
    assert pedidos[0].endswith(texto.strip()) and "marcas" not in pedidos[0].split("=== TRANSCRIÇÃO ===")[0]
    # o detector escutou: pede de novo, uma vez so, com as marcas e a explicacao
    eventos.detectar(f["video"], f["pasta"])
    if pedido_de == "serie":  # numa serie inteira isso sairia caro: o que ja foi marcado sem os sons continua valendo
        assert set(escolher(f)) == AJUSTES_DE_ANTES["serie"] and len(pedidos) == 1
        (pasta_analise(f["pasta"]) / arquivo).unlink()
    assert set(escolher(f)) == AJUSTES_DE_ANTES[pedido_de] | {"marcas"}
    assert escolher(f) and len(pedidos) == 2
    antes, depois = pedidos[1].split("=== TRANSCRIÇÃO ===")
    assert "[RISADA" in depois and mv.SOBRE_AS_MARCAS in antes
    # e quando ele nao acha nada, nao pede de novo
    quieta = ano.live("b", falas=True)
    escolher(quieta)
    assert eventos.detectar(quieta["video"], quieta["pasta"])["eventos"] == []
    escolher(quieta)
    assert len(pedidos) == 3


def test_pedaco_com_marca_leva_a_explicacao(ano):
    f = ano.live("a", falas=True, risada=[650, 651, 652])
    eventos.detectar(f["video"], f["pasta"])
    marcar(ano, f, [(600, 700)], pedir=ano.pedir)
    marcar(ano, f, [(2000, 2100)], pedir=ano.pedir)
    assert [mv.SOBRE_AS_MARCAS in p for p in ano.pedidos] == ["[RISADA" in p.split("===")[-1] for p in ano.pedidos]
    assert [mv.SOBRE_AS_MARCAS in p for p in ano.pedidos] == [True, False]


def test_a_explicacao_conhece_todas_as_marcas_do_detector():
    for marca in [*(m.format(3) for m in eventos.MARCAS.values()), "[2 VOZES]"]:
        nome = re.search("[A-ZÇÃÊ]{3,}", marca).group()
        assert mv.sobre_as_marcas(f"[00:00:01-00:00:05] boa {marca} demais") and nome in mv.SOBRE_AS_MARCAS
    assert mv.sobre_as_marcas("[00:00:01-00:00:05] [Música] [risos] GRITO [...]") == ""


def test_preparar_a_fonte_escuta_antes_de_escolher(ano, monkeypatch, capsys):
    pedidos = []

    def pedir_json(pedido, *_a, **_k):
        pedidos.append(pedido)
        return {"momentos": [{"inicio": 590, "fim": 620, "nota": 8, "titulo": "lance"}]}

    monkeypatch.setattr(claude_local, "disponivel", lambda: True)
    monkeypatch.setattr(claude_local, "pedir_json", pedir_json)
    f = ano.live("a", falas=True, risada=[603, 604, 605])
    assert preparar_fontes.preparar_uma(f["pasta"], f["video"]) == []
    assert ano.ouvidas == ["a"] and len(pedidos) == 1 and "[RISADA" in pedidos[0]
    # os momentos ja foram escolhidos antes de o detector existir: nem escuta nem pede de novo
    antiga = ano.live("antiga", falas=True, risada=[603, 604, 605])
    melhores_momentos.classificar(antiga["video"], antiga["pasta"], pasta_analise(antiga["pasta"]))
    preparar_fontes.preparar_uma(antiga["pasta"], antiga["video"])
    assert ano.ouvidas == ["a"] and len(pedidos) == 2

    def sem_modelo():
        raise RuntimeError("sem internet")

    # o detector falhou: o aviso fica no registro, e nao na lista de avisos da retrospectiva
    monkeypatch.setattr(eventos, "_carregar_modelo", sem_modelo)
    b = ano.live("b", falas=True)
    capsys.readouterr()
    assert preparar_fontes.preparar_uma(b["pasta"], b["video"]) == [] and len(pedidos) == 3
    assert "[AVISO] Não consegui procurar risadas e gritos" in capsys.readouterr().out


# --------------------------------------------------------------------------- a nota de cada ponto


def uma_live(ano, minutos=60, surda=False, **sons):
    f = ano.live(f"live {len(ano.fontes)}", minutos, **sons)
    live = triagem._Live(f, f["video"], f["pasta"], True, duracao=minutos * 60.0, fim_util=minutos * 60.0)
    live.surda = surda
    leu = ano.sons[f["video"].name]
    cfg = carregar_config()
    achados = eventos.calcular(leu, [], {k: v for d in eventos._ajustes(cfg, None) for k, v in d.items()})
    return live, achados, (eventos._numeros(leu["volume"]) / 255).tolist()


def candidatas(live, achados, volume, escolhidos=(), **mais):
    caixas = triagem.notas(live, achados, volume, list(escolhidos), **mais)
    return triagem.pontos(live, caixas, achados, list(escolhidos), CONF)


def volume_db(segundos, *altos, normal=-45.0, db=-10.0):
    v = np.full(segundos * 10, normal)
    for a, b in altos:
        v[a * 10 : b * 10] = db
    return v


def test_volume_alto_sozinho_nao_abre_janela(ano):
    """Musica e tiro: 35 dB acima do normal por um minuto inteiro, sem nenhuma reacao. So conta quando o detector de sons
    nao funcionou (ai e o unico sinal)."""
    db = volume_db(H, (1000, 1060), (2000, 2005), (3000, 3300))
    live, achados, volume = uma_live(ano, volume=db)
    bons = [p for p in candidatas(live, achados, volume) if p["nota"] >= triagem.NOTA_MINIMA]
    assert bons == []
    live.surda = True
    assert [p["t"] for p in candidatas(live, [], volume) if p["nota"] >= triagem.NOTA_MINIMA]


def test_dois_sinais_no_mesmo_lugar_valem_mais(ano):
    db = volume_db(H, (2000, 2004))
    live, achados, volume = uma_live(ano, risada=[1000, 2000, 3000, 3012], volume=db)
    ponto = {round(p["t"], -1): p["nota"] for p in candidatas(live, achados, volume)}
    assert ponto[2000] > ponto[1000]  # a risada com o volume subindo junto
    assert ponto[3000] > ponto[1000]  # duas risadas seguidas
    corte = {"t": 1000.0, "inicio": 990.0, "fim": 1010.0, "valor": 0.8, "pista": "corte", "momento": None}
    ponto2 = {round(p["t"], -1): p["nota"] for p in candidatas(live, achados, volume, [corte])}
    assert ponto2[1000] > ponto[1000]


def test_comeco_e_fim_da_live_so_com_sinal_forte(ano):
    """Os primeiros e os ultimos minutos sao espera, intro e despedida: a mesma risada vale no meio e nao vale la."""
    live, achados, volume = uma_live(ano, risada=[60, 1800, 3540])
    fraca = [{**e, "forca": 0.1} for e in achados]
    assert [round(p["t"], -1) for p in candidatas(live, fraca, volume)] == [1800]
    assert [round(p["t"], -1) for p in candidatas(live, achados, volume)] == [60, 1800, 3540]  # risada forte: entra
    marca = {"t": 90.0, "inicio": 80.0, "fim": 100.0, "valor": 1.0, "pista": "o dono marcou", "momento": None}
    assert candidatas(live, fraca, volume, [marca])[0]["pista"] == "o dono marcou"


def test_ponto_que_saiu_do_episodio_de_proposito_vale_menos(ano):
    live, achados, volume = uma_live(ano, risada=[1000, 2000])
    antes = {round(p["t"], -1): p["nota"] for p in candidatas(live, achados, volume)}
    depois = {round(p["t"], -1): p["nota"] for p in candidatas(live, achados, volume, edicao=([], [(1900, 2100)]))}
    assert depois[1000] == antes[1000] and depois[2000] == pytest.approx(antes[2000] / 2, abs=0.01)
    ficou = candidatas(live, [], [], edicao=([(2990, 3010)], []))
    assert [round(p["t"]) for p in ficou if p["nota"] >= triagem.NOTA_MINIMA] == [3005]


def test_o_que_o_dono_marcou_vale_mesmo_onde_ele_cortou(ano):
    live, achados, volume = uma_live(ano)
    marcado = {"t": 2000.0, "inicio": 1990.0, "fim": 2010.0, "valor": 1.0, "pista": "", "momento": None}
    [nota] = [p["nota"] for p in candidatas(live, [], [], [marcado], edicao=([], [(1900, 2100)])) if p["t"] == 2000]
    assert nota == 1


def test_do_episodio_so_conta_o_que_alguem_decidiu(ano):
    f = ano.live("a", projeto=True)
    trecho = {"acao": "cortar", "motivo": "silencio", "confianca": "alta"}
    gravar_json(f["pasta"] / "edicao.json", {
        "trechos": [{**trecho, "inicio": 100, "fim": 200, "origem": "auto"},  # o corte de silencio, ninguem conferiu
                    {**trecho, "inicio": 300, "fim": 400, "origem": "manual"},
                    {**trecho, "inicio": 500, "fim": 600, "origem": "auto", "revisado": True},
                    {**trecho, "inicio": 700, "fim": 760, "acao": "manter", "origem": "manual"}],
        "remover": [{"inicio": "00:15:00", "fim": "00:16:00"}, {"inicio": "00:18:00", "fim": "00:19:00", "ativo": False}],
        "manter": [{"inicio": "00:20:00", "fim": "00:20:30"}, {"inicio": "00:30:00", "fim": "00:55:00"}]})  # fmt: skip
    live = triagem._Live(f, f["video"], f["pasta"], True, f["pasta"], 3600.0, 3600.0)
    fica, sai = triagem._do_episodio(live)
    assert sorted(fica) == [(700, 760), (1200, 1230)]  # manter 25 minutos seguidos nao aponta para momento nenhum
    assert sorted(sai) == [(300, 400), (500, 600), (900, 960)]


def test_nada_entra_em_zona_proibida_nem_depois_do_fim(ano):
    live, achados, volume = uma_live(ano, risada=[1000, 2000, 3300])
    live.fim_util = 3200.0
    caixas = triagem.notas(live, achados, volume, [])
    zonas = [{"inicio": 950.0, "fim": 1050.0, "tipo": "papo"}]
    bons = [p for p in triagem.pontos(live, caixas, achados, [], CONF, zonas) if p["nota"] >= triagem.NOTA_MINIMA]
    assert [round(p["t"], -1) for p in bons] == [2000]


def test_no_maximo_dez_pontos_por_hora_e_separados(ano):
    live, achados, volume = uma_live(ano, risada=list(range(400, 3200, 15)))
    bons = candidatas(live, achados, volume)
    assert len(bons) == 10
    assert all(y["t"] - x["t"] >= 40 for x, y in itertools.pairwise(bons))


def test_live_de_9_horas_e_rapida(ano):
    import time

    live, achados, volume = uma_live(ano, minutos=540, risada=list(range(400, 9 * H - 400, 40)))
    inicio = time.monotonic()
    bons = candidatas(live, achados, volume)
    feitas = triagem.janelas(bons, volume, live.fim_util, CONF)
    assert len(achados) > 700 and len(bons) == 90 and feitas
    assert time.monotonic() - inicio < 3


# --------------------------------------------------------------------------- janelas


def ponto(t, nota=0.8, inicio=None, fim=None):
    return {"t": float(t), "inicio": float(t if inicio is None else inicio), "fim": float(t + 2 if fim is None else fim),
            "nota": nota, "tipo": "risada", "pista": "", "momento": None}  # fmt: skip


def limites(pontos, volume=(), fim=3600.0):
    return [(j["inicio"], j["fim"]) for j in triagem.janelas(pontos, list(volume), fim, CONF)]


def test_folga_antes_e_depois_e_juntar_as_que_se_encostam():
    assert limites([ponto(1000)]) == [(910, 1060)]
    assert limites([ponto(1000), ponto(1100)]) == [(910, 1160)]
    assert limites([ponto(1000), ponto(1300)]) == [(910, 1060), (1210, 1360)]
    assert limites([ponto(30), ponto(3590)]) == [(0, 90), (3500, 3600)]  # nao passa do comeco nem do fim
    assert limites([ponto(1000, inicio=700, fim=1200)]) == [(690, 1210)]  # o que ja foi escolhido entra inteiro


def test_janela_comprida_demais_e_dividida_entre_dois_pontos():
    feitas = triagem.janelas([ponto(t) for t in range(1000, 2500, 60)], [], 3600.0, CONF)
    assert len(feitas) > 1 and all(j["fim"] - j["inicio"] <= triagem.JANELA_MAX for j in feitas)
    for x, y in itertools.pairwise(feitas):
        assert x["fim"] == y["inicio"]  # sem buraco, e o corte longe dos dois pontos
        assert min(abs(x["fim"] - p["t"]) for p in x["pontos"] + y["pontos"]) >= 25
    assert sum(len(j["pontos"]) for j in feitas) == 25


def test_borda_da_janela_cai_no_ponto_mais_quieto():
    volume = np.full(36000, 0.6)
    volume[9120:9130] = 0.1  # 912,0 a 913,0 s
    volume[10560:10570] = 0.1
    [(a, b)] = limites([ponto(1000)], volume)
    assert 912 <= a <= 913 and 1056 <= b <= 1057


# --------------------------------------------------------------------------- a escolha do ano


def cand(live, jogo, inicio, nota=0.8, dur=150, nova=True):
    return {"live": live, "jogo": jogo, "nova": nova, "inicio": inicio, "fim": inicio + dur, "nota": nota}


def horas(escolhidas, lista, chave):
    out = Counter()
    for k in escolhidas:
        out[lista[k][chave]] += (lista[k]["fim"] - lista[k]["inicio"]) / H
    return out


def test_todo_jogo_entra_e_nenhum_fica_com_tudo():
    lista = [cand(n, "minecraft", 300 * k, 0.95) for n in range(20) for k in range(20)]  # 17 h de Minecraft, tudo otimo
    lista += [cand(100 + n, f"jogo {n}", 300 * k, 0.3) for n in range(5) for k in range(6)]
    lista += [cand(200, "fraquinho", 300 * k, 0.05) for k in range(5)]
    dentro = triagem.escolher(lista, CONF)
    por_jogo = horas(dentro, lista, "jogo")
    assert sum(por_jogo.values()) <= 6.001
    assert por_jogo["minecraft"] <= 0.35 * 6 and por_jogo["minecraft"] > 1.9
    assert all(por_jogo[f"jogo {n}"] == pytest.approx(6 * 150 / H) for n in range(5))
    assert por_jogo["fraquinho"] == pytest.approx(3 * 150 / H)  # sinal fraco: so o minimo do jogo


def test_teto_e_as_melhores_primeiro():
    lista = [cand(n, "a", 300 * k, 0.3 + 0.01 * k + 0.001 * n) for n in range(4) for k in range(60)]
    dentro = triagem.escolher(lista, CONF)
    assert sum(horas(dentro, lista, "live").values()) == pytest.approx(6)
    fora = [c["nota"] for k, c in enumerate(lista) if k not in dentro]
    assert np.mean([lista[k]["nota"] for k in dentro]) > np.mean(fora) + 0.1
    assert triagem.escolher(lista, CONF) == dentro and triagem.escolher([], CONF) == set()


def test_uma_live_nao_fica_com_o_ano_todo():
    lista = [cand(0, "a", 300 * k, 0.99) for k in range(200)] + [
        cand(n, "a", 300 * k, 0.6) for n in range(1, 40) for k in range(9)
    ]
    por_live = horas(triagem.escolher(lista, CONF), lista, "live")
    assert por_live[0] <= 3 * 6 / 40 + 150 / H + 0.01  # 3 vezes a parte dela, com no maximo um pedaco a mais
    so_ela = lista[:200]  # sozinha: nao ha com quem dividir
    assert sum(horas(triagem.escolher(so_ela, CONF), so_ela, "live").values()) > 5.9


def test_limite_de_cada_live_e_o_que_sobra_do_teto():
    lista = [cand(0, "a", 300 * k, 0.97) for k in range(30)] + [cand(n, "a", 0, 0.55) for n in range(1, 30)]
    por_live = horas(triagem.escolher(lista, {**CONF, "teto": H}), lista, "live")
    assert por_live[0] == pytest.approx(4 * 150 / H) and len(por_live) == 21  # 8 min dela; o resto, uma de cada
    # sobrou tempo depois de todas entrarem: ai a live boa leva o que falta
    assert triagem.escolher(lista, {**CONF, "teto": 10 * H}) == set(range(len(lista)))


def test_live_ja_transcrita_nao_gasta_o_teto_da_transcricao():
    lista = [cand(n, "a", 300 * k, 0.9, nova=False) for n in range(5) for k in range(60)]
    lista += [cand(9, "a", 300 * k, 0.5) for k in range(60)]
    conf = {**CONF, "teto": 1 * H, "ler": 3 * H}
    por_live = horas(triagem.escolher(lista, conf), lista, "live")
    assert por_live[9] <= 1 and 2.9 < sum(por_live.values()) <= 3


def test_lives_sem_jogo_nao_dividem_uma_cota_so():
    """ "Outras lives" nao e um jogo: com a cota, o limite sobraria sem uso."""
    lista = [cand(n, "", 300 * k) for n in range(20) for k in range(20)]
    lista += [cand(100 + n, f"jogo {n}", 300 * k) for n in range(3) for k in range(2)]
    por_jogo = horas(triagem.escolher(lista, CONF), lista, "jogo")
    assert por_jogo[""] > 5 and len(por_jogo) == 4


# --------------------------------------------------------------------------- a triagem inteira


def um_ano(ano):
    """Uma de cada tipo: ja marcada, ja transcrita, crua com projeto, crua sem projeto e curtinha."""
    pronta = ano.live("pronta", falas=True, jogo="Jogo B")
    gravar_cache(pasta_analise(pronta["pasta"]) / mv.ARQUIVO, pronta["video"], mv.VERSAO,
                 {"ep": 1, "fonte": "claude", "momentos": [
                     {"id": "ep01_01", "ep": 1, "inicio": 100.0, "pico": 110.0, "fim": 120.0, "nota": 9.0}]}, {})  # fmt: skip
    ano.live("transcrita", falas=True, risada=[1200, 2400])
    crua = ano.live("crua", projeto=True, jogo="Jogo C", grito=[900], risada=[901, 2700])
    gravar_json(crua["pasta"] / "projeto.json", {**ler_json(crua["pasta"] / "projeto.json"),
                                                 "camera_area": [0.7, 0.7, 0.3, 0.3], "gameplay_area": [0, 0, 1, 1]})  # fmt: skip
    ano.live("sem projeto", minutos=120, jogo="Outras lives", risada=[4000])
    ano.live("curtinha", minutos=5, jogo="Jogo C", risada=[60, 140, 230])


def test_cada_live_do_seu_jeito_na_ordem(ano):
    um_ano(ano)
    r = ano.triar()
    x = por_nome(r, ano)
    assert [f["ep"] for f in r["fontes"]] == [1, 2, 3, 4, 5]
    assert [f["modo"] for f in r["fontes"]] == ["pronto", "janelas", "janelas", "janelas", "inteiro"]
    assert {k for f in r["fontes"] for k in f} == {"ep", "pasta", "duracao", "fim_util", "modo", "janelas", "momentos",
                                                   "fonte", "aviso"}  # fmt: skip
    # a que ja tinha os momentos: sai com o numero dela na retrospectiva, sem escutar nem pedir nada
    assert x["pronta"]["momentos"][0]["id"] == "ep01_01" and x["pronta"]["pasta"] == ano.fontes[0]["pasta"]
    assert "pronta" not in ano.ouvidas and len(ano.pedidos) == 4 == len(ano.ouvidas)
    # a que e lida inteira vai como uma live normal; as outras avisam que sao so pedacos
    assert ["NÃO é a live inteira" in p for p in ano.pedidos].count(False) == 1
    assert all("[...]" not in p for p in ano.pedidos)
    # so as janelas das lives novas foram transcritas
    assert {nome for nome, *_ in ano.transcritos} == {"crua", "sem projeto", "curtinha"}
    assert (
        dentro(901, x["crua"]["janelas"])
        and dentro(2700, x["crua"]["janelas"])
        and not dentro(1800, x["crua"]["janelas"])
    )
    assert dentro(4000, x["sem projeto"]["janelas"]) and dentro(1200, x["transcrita"]["janelas"])
    for f in r["fontes"][1:]:
        assert f["momentos"] and f["fonte"] == "claude" and f["aviso"] == ""
        assert all(dentro(m["inicio"], f["janelas"]) and dentro(m["fim"], f["janelas"]) for m in f["momentos"])
        assert [m["id"] for m in f["momentos"]] == [
            f"ep{f['ep']:02d}_{k:02d}" for k in range(1, len(f["momentos"]) + 1)
        ]
    transcrito = sum(s for _n, _i, s in ano.transcritos) / H
    assert r["horas"] == {
        "escutadas": pytest.approx(4.08, abs=0.01),
        "transcritas": pytest.approx(transcrito, abs=0.01),
    }
    assert transcrito < 0.35 and r["avisos"] == []


def test_a_pasta_leve_tem_o_que_o_render_precisa_e_a_da_live_fica_como_estava(ano):
    um_ano(ano)
    da_live = {f["titulo_ep"]: sorted(p.relative_to(f["pasta"]).as_posix() for p in f["pasta"].rglob("*") if p.is_file())
               for f in ano.fontes[:3]}  # fmt: skip
    x = por_nome(ano.triar(), ano)
    leve = x["crua"]["pasta"]
    assert leve == ano.raiz / "_fontes" / "crua"
    projeto = ler_json(leve / "projeto.json")
    assert projeto["camera_area"] == [0.7, 0.7, 0.3, 0.3] and projeto["projeto_original"] == "crua"
    assert projeto["video"].endswith("crua.mp4") and projeto["duracao"] == 3600 and projeto["jogo"] == "Jogo C"
    assert ler_json(x["sem projeto"]["pasta"] / "projeto.json")["jogo"] == ""  # "Outras lives" nao e nome de jogo
    transcricao = ler_json(leve / "transcricao.json")
    assert [[round(a), round(b)] for a, b in transcricao["janelas"]] == [
        [round(a), round(b)] for a, b in x["crua"]["janelas"]
    ]
    assert all(dentro(s["inicio"], x["crua"]["janelas"]) for s in transcricao["segmentos"])
    assert (leve / "transcricao_para_claude.txt").exists() and zn.guardadas(leve) is not None
    # nada que o app confunda na pasta da propria live: so os caches da triagem e do detector
    for nome, antes in da_live.items():
        agora = sorted(
            p.relative_to(comum.PASTA_SHORTS / nome).as_posix()
            for p in (comum.PASTA_SHORTS / nome).rglob("*")
            if p.is_file()
        )
        novos = set(agora) - set(antes)
        assert novos <= {"analise/eventos.json", "analise/eventos_leitura.json", "analise/momentos_janelas.json",
                         "analise/triagem.json", "analise/marcas.json",
                         "analise/zonas_janelas.json"} and set(antes) <= set(agora)  # fmt: skip


def test_projeto_com_o_mesmo_nome_de_outra_live_nao_serve(ano):
    ano.live("a", risada=[2000])
    projeto = comum.PASTA_SHORTS / "a"
    projeto.mkdir()
    corte = {"inicio": "00:10:00", "fim": "00:10:40", "titulo": "de outra live", "nota": 9}
    gravar_json(projeto / "cortes.json", {"cortes": [corte]})
    # o video daquele projeto ja foi apagado do PC: so a duracao mostra que nao e a mesma live
    gravar_json(projeto / "projeto.json", {"video": str(ano.videos / "velho" / "a.mp4"), "duracao": 500.0})
    [x] = ano.triar()["fontes"]
    assert dentro(2000, x["janelas"]) and not dentro(620, x["janelas"])
    assert ler_json(x["pasta"] / "projeto.json")["projeto_original"] == ""


def test_projeto_sem_nenhuma_fala_conta_como_nao_transcrito(ano):
    f = ano.live("a", projeto=True, risada=[2000])
    gravar_json(f["pasta"] / "transcricao.json", {"segmentos": []})
    [x] = ano.triar()["fontes"]
    assert x["pasta"] == ano.raiz / "_fontes" / "a" and len(ano.transcritos) == 1


def test_o_que_saiu_so_dos_sinais_e_refeito_quando_ha_o_claude(ano):
    f = ano.live("a", falas=True, risada=[2000])
    fraco = {"id": "ep01_01", "inicio": 990.0, "pico": 1000.0, "fim": 1010.0, "nota": 9.0}
    gravar_cache(
        pasta_analise(f["pasta"]) / mv.ARQUIVO, f["video"], mv.VERSAO, {"fonte": "sinais", "momentos": [fraco]}, {}
    )
    assert ano.triar(com_claude=False)["fontes"][0]["modo"] == "pronto"
    [x] = ano.triar()["fontes"]
    assert x["modo"] == "janelas" and dentro(2000, x["janelas"])
    assert not dentro(1000, x["janelas"])  # e nao conta como algo que alguem escolheu


def test_as_palavras_das_janelas_nao_mudam_a_escolha(ano, monkeypatch):
    """Com as palavras o detector entende melhor as janelas transcritas, mas a escolha e sempre feita sem elas: senao
    cada vez que o Studio rodasse escolheria outras janelas (e transcreveria e pediria de novo)."""
    calcular = eventos.calcular
    monkeypatch.setattr(eventos, "calcular", lambda leu, falas, aj: [] if falas else calcular(leu, [], aj))
    ano.live("a", risada=[1000, 2000])
    antes = ano.triar()["fontes"][0]
    ano.fontes[0]["pasta"] = antes["pasta"]
    assert len(antes["janelas"]) == 2 and ano.triar()["fontes"][0]["janelas"] == antes["janelas"]


def test_live_ja_transcrita_pula_as_zonas_proibidas_e_usa_o_fim_que_a_serie_achou(ano, monkeypatch):
    f = ano.live("a", falas=True, risada=[1000, 2000])
    zona = {"inicio": 900.0, "fim": 1100.0, "tipo": "papo"}
    monkeypatch.setattr(zn, "achar", lambda *_a, **_k: {"zonas": [zona]})
    monkeypatch.setattr(outro, "achar_no_fim", lambda *_a: 1 / 0)  # ja foi procurado quando a live entrou numa serie
    gravar_cache(pasta_analise(f["pasta"]) / serie_melhores.ARQ_PREPARO, f["video"], serie_melhores.VERSAO_PREPARO,
                 {"duracao": 3600.0, "fim_util": 3400.0}, {"outro": None})  # fmt: skip
    [x] = ano.triar()["fontes"]
    assert dentro(2000, x["janelas"]) and not dentro(1000, x["janelas"]) and x["fim_util"] == 3400


def test_a_janela_comeca_no_ponto_quieto_da_live(ano):
    ano.live("a", risada=[1000], volume=volume_db(3600, (911, 913), db=-60.0))
    [[inicio, _fim]] = ano.triar()["fontes"][0]["janelas"]
    assert 911 <= inicio <= 913


def test_cada_pedaco_transcrito_fica_guardado_na_hora(ano, monkeypatch):
    """O Whisper quebrou no segundo pedaco: o primeiro ja esta no arquivo, e a proxima vez so faz o que falta."""
    ano.live("a", risada=[1000, 2500])
    som, vez = transcrever.extrair_audio, itertools.count(1)

    def quebra_no_segundo(*quais):
        if next(vez) == 2:
            raise RuntimeError("acabou a memória")
        return som(*quais)

    monkeypatch.setattr(transcrever, "extrair_audio", quebra_no_segundo)
    [x] = ano.triar()["fontes"]
    assert x["modo"] == "erro" and "acabou a memória" in x["aviso"]
    assert len(ler_json(ano.raiz / "_fontes" / "a" / "transcricao.json")["janelas"]) == 1
    [x] = ano.triar()["fontes"]
    assert x["modo"] == "janelas" and [round(inicio, -2) for _n, inicio, _s in ano.transcritos] == [900, 2400]


def test_de_novo_nao_escuta_nao_transcreve_e_nao_pede(ano, monkeypatch):
    um_ano(ano)
    antes = ano.triar()
    feito = (list(ano.ouvidas), list(ano.transcritos), len(ano.pedidos))
    # na segunda vez a retrospectiva ja aponta para a pasta que a triagem devolveu
    for f, x in zip(ano.fontes, antes["fontes"]):
        f["pasta"] = x["pasta"]
    assert ano.triar() == antes
    assert (ano.ouvidas, ano.transcritos, len(ano.pedidos)) == feito
    monkeypatch.setattr(claude_local, "disponivel", lambda: True)
    previsao = triagem.estimar(ano.fontes)
    assert (previsao["escutar_h"], previsao["transcrever_h"], previsao["pedidos"]) == (0, 0, 0)


@pytest.mark.parametrize("quando", ["escutando", "transcrevendo", "no Claude"])
def test_cancelar_guarda_o_que_ja_fez(ano, monkeypatch, quando):
    um_ano(ano)
    parar = threading.Event()

    def parando(original, vezes):
        """A funcao de sempre, mas o Cancelar e apertado na chamada numero 'vezes'."""
        conta = itertools.count(1)

        def nova(*args):
            if next(conta) == vezes:
                parar.set()
            triagem._Parar(parar).conferir() if quando == "escutando" else None  # o ffmpeg para no meio da leitura
            return original(*args)

        return nova

    alvo = {"escutando": (eventos, "_escutar", 3), "transcrevendo": (transcrever, "extrair_audio", 3),
            "no Claude": (ano, "pedir", 1)}[quando]  # fmt: skip
    with monkeypatch.context() as m:
        m.setattr(alvo[0], alvo[1], parando(getattr(alvo[0], alvo[1]), alvo[2]))
        with pytest.raises(Cancelado):
            ano.triar(cancelar=parar)
    transcritos = list(ano.transcritos)
    r = ano.triar()
    assert all(f["momentos"] for f in r["fontes"]) and r["avisos"] == []
    assert sorted(ano.ouvidas) == ["crua", "curtinha", "sem projeto", "transcrita"]  # cada uma foi escutada uma vez so
    de_novo = set(transcritos) & set(ano.transcritos[len(transcritos) :])
    assert len(de_novo) <= 1  # no maximo o pedaco que estava pela metade e transcrito de novo
    assert bool(transcritos) == (quando != "escutando")


def test_erro_numa_live_nao_para_as_outras(ano, monkeypatch):
    um_ano(ano)
    ano.fontes[1]["video"].unlink()  # sumiu do PC
    som = transcrever.extrair_audio

    def extrair(video, *resto):
        if video.stem == "crua":
            raise RuntimeError("o arquivo está estragado")
        return som(video, *resto)

    monkeypatch.setattr(transcrever, "extrair_audio", extrair)
    r = ano.triar()
    assert [f["modo"] for f in r["fontes"]] == ["pronto", "erro", "erro", "janelas", "inteiro"]
    assert (
        "não achei o vídeo transcrita.mp4" in r["fontes"][1]["aviso"]
        and r["fontes"][1]["pasta"] == ano.fontes[1]["pasta"]
    )
    assert "o arquivo está estragado" in r["fontes"][2]["aviso"] and r["fontes"][2]["momentos"] == []
    assert r["fontes"][3]["momentos"] and r["fontes"][4]["momentos"]


def test_whisper_que_nao_abre_e_tentado_uma_vez_so(ano, monkeypatch):
    um_ano(ano)
    tentou = []

    def abrir():
        tentou.append(1)
        raise RuntimeError("sem memória")

    monkeypatch.setattr(transcrever, "modelo_whisper", abrir)
    r = ano.triar()
    assert [f["modo"] for f in r["fontes"]] == ["pronto", "janelas", "erro", "erro", "erro"] and len(tentou) == 1
    assert r["fontes"][1]["momentos"] and "sem memória" in r["fontes"][2]["aviso"]


def test_sem_o_claude_sai_pelos_sinais_com_um_aviso_so(ano):
    um_ano(ano)
    gravar_json(ano.fontes[1]["pasta"] / "cortes.json", {"cortes": [
        {"inicio": "00:20:00", "fim": "00:20:30", "titulo": "caiu da ponte", "nota": 9, "clima": "Engraçado"}]})  # fmt: skip
    r = ano.triar(com_claude=False)
    x = por_nome(r, ano)
    assert len(r["avisos"]) == 1 and "Sem o Claude Code" in r["avisos"][0]
    assert all(f["aviso"] == "" for f in r["fontes"]) and ano.pedidos == []
    assert x["pronta"]["fonte"] == "claude" and x["crua"]["fonte"] == "sinais"
    corte = next(m for m in x["transcrita"]["momentos"] if m["titulo"])
    assert (corte["titulo"], corte["nota"], corte["clima"]) == ("caiu da ponte", 9, "engracado")
    assert corte["inicio"] == pytest.approx(1200, abs=3) and "Short" in corte["por_que"]
    risada = next(m for m in x["crua"]["momentos"] if m["inicio"] < 2700 < m["fim"])
    assert (
        risada["por_que"] == "o Studio ouviu: risada"
        and 5 <= risada["nota"] <= 10
        and risada["fim"] - risada["inicio"] < 40
    )
    formato = {"id", "ep", "inicio", "pico", "fim", "nota", "tipo", "clima", "titulo", "por_que", "fonte", "tentativas",
               "contexto_tela", "reacao_forte", "progresso"}  # fmt: skip
    assert formato <= set(risada)
    depois = ano.triar()  # agora com o Claude: so os pedidos sao feitos
    assert len(ano.pedidos) == 4 and len(ano.ouvidas) == 4 and depois["fontes"][2]["fonte"] == "claude"


def test_claude_que_para_de_responder_nao_e_tentado_em_todas(ano, monkeypatch):
    """Acabou o limite de uso no meio: as lives que faltam ficam pelos sinais, com um aviso so."""
    monkeypatch.setattr(claude_local, "simultaneos", lambda _cfg: 1)
    for k in range(8):
        ano.live(f"live {k}", risada=[1000 + k, 2000])
    tentou = []

    def acaba_o_limite(pedido, validar):
        tentou.append(pedido)
        if len(tentou) <= 2:
            return ano.pedir(pedido, validar)
        raise claude_local.ErroClaude("o limite de uso acabou")

    r = triagem.triar(ano.fontes, ano.raiz, carregar_config(), acaba_o_limite, avisar=lambda _x: None)
    assert len(tentou) == 2 + triagem.CLAUDE_PAROU
    assert [f["fonte"] for f in r["fontes"]] == ["claude"] * 2 + ["sinais"] * 6
    assert all(f["momentos"] and f["aviso"] == "" for f in r["fontes"])
    [aviso] = r["avisos"]
    assert "6 live(s)" in aviso and "analise de novo" in aviso and "o limite de uso acabou" in aviso
    # ele voltou: so faltava pedir aquelas 6
    ano.pedidos.clear()
    r = ano.triar()
    assert len(ano.pedidos) == 6 and {f["fonte"] for f in r["fontes"]} == {"claude"} and r["avisos"] == []


def test_falha_de_vez_em_quando_nao_faz_parar_de_pedir(ano, monkeypatch):
    monkeypatch.setattr(claude_local, "simultaneos", lambda _cfg: 1)
    for k in range(8):
        ano.live(f"live {k}", risada=[1000])
    tentou = []

    def falha_em_duas_de_cada_tres(pedido, validar):
        tentou.append(pedido)
        if len(tentou) % 3:
            raise claude_local.ErroClaude("a internet piscou")
        return ano.pedir(pedido, validar)

    r = triagem.triar(ano.fontes, ano.raiz, carregar_config(), falha_em_duas_de_cada_tres, avisar=lambda _x: None)
    assert len(tentou) == 8 and r["avisos"] == []
    assert ["a internet piscou" in f["aviso"] for f in r["fontes"]] == [True, True, False] * 2 + [True, True]


def test_pedido_de_verdade_usa_o_modelo_dos_momentos(ano, monkeypatch):
    chamadas = []

    def pedir_json(pedido, validar, cancelar, avisar, modelo):
        chamadas.append((cancelar.is_set(), modelo))
        return ano.pedir(pedido, validar)

    monkeypatch.setattr(claude_local, "disponivel", lambda: True)
    monkeypatch.setattr(claude_local, "pedir_json", pedir_json)
    ano.live("a", risada=[1000])
    [x] = ano.triar(com_claude=False, cfg={"mm_modelo_momentos": "opus"})["fontes"]
    assert chamadas == [(False, "opus")] and x["fonte"] == "claude"
    assert ler_json(comum.DADOS_APP / triagem.ARQ_VELOCIDADE, {}).get("claude") is not None


def test_sem_o_claude_nenhum_momento_passa_do_tamanho_nem_cruza_com_outro(ano):
    f = ano.live("a", projeto=True, risada=[1112])  # logo depois do primeiro corte: os dois se cruzariam
    gravar_json(f["pasta"] / "cortes.json", {"cortes": [
        {"inicio": "00:16:40", "fim": "00:18:20", "titulo": "o tombo", "nota": 9},
        {"inicio": "00:33:20", "fim": "00:36:40", "titulo": "comprido demais", "nota": 8}]})  # fmt: skip
    [x] = ano.triar(com_claude=False)["fontes"]
    momentos = x["momentos"]
    assert {"o tombo", "comprido demais"} <= {m["titulo"] for m in momentos}
    assert all(m["fim"] - m["inicio"] <= 121 for m in momentos)
    assert all(a["fim"] <= b["inicio"] for a, b in zip(momentos, momentos[1:]))


def test_detector_que_nao_funciona_usa_o_volume_e_avisa(ano, monkeypatch):
    ano.live("a", falas=True)
    db = volume_db(H, (2000, 2010))
    monkeypatch.setattr(eventos, "detectar", lambda *_a, **_k: None)
    monkeypatch.setattr(sinais_audio, "medir", lambda *_a, **_k: {"volume": ((db + 60) / 60).tolist()})
    r = ano.triar()
    assert dentro(2005, r["fontes"][0]["janelas"]) and "1 live(s)" in r["avisos"][0] and "detector" in r["avisos"][0]


def test_o_que_ja_foi_escolhido_guia_a_triagem_e_vai_no_pedido(ano):
    """Sem nenhum som: um corte de Short, uma marca feita durante a live e um minuto agitado do chat."""
    f = ano.live("a", projeto=True)
    gravar_json(f["pasta"] / "cortes.json", {"cortes": [
        {"inicio": "00:10:00", "fim": "00:10:40", "titulo": "o tombo", "nota": 9},
        {"inicio": "00:15:00", "fim": "00:15:40", "titulo": "excluído", "nota": 9, "descartado": True}]})  # fmt: skip
    f["video"].with_name("a.marcas.txt").write_text("33:20;risada;o susto do gato\n", encoding="utf-8")
    # o chat responde uns 20 s depois: uma mensagem por minuto, e 60 pessoas no minuto 50
    chat = [{"t": 60.0 * k, "autor": f"p{k}", "texto": "oi"} for k in range(60)]
    chat += [{"t": 3000.0 + 20 + k / 2 - 15, "autor": f"q{k}", "texto": "kkkkk"} for k in range(60)]
    (f["pasta"] / "chat.jsonl").write_text("\n".join(map(json.dumps, chat)), encoding="utf-8")
    [x] = ano.triar()["fontes"]
    assert dentro(620, x["janelas"]) and dentro(1992, x["janelas"]) and dentro(3000, x["janelas"])
    assert not dentro(920, x["janelas"])
    assert '(já virou corte de Short: "o tombo")' in ano.pedidos[0]
    assert '(o dono marcou este ponto durante a live: "o susto do gato")' in ano.pedidos[0]
    # uma live com 3 pontos aceita sinal fraco (o do chat); a marca vale mais que o corte, e o corte mais que o chat
    velha = triagem._Live(f, f["video"], x["pasta"], True, f["pasta"], 3600.0, 3600.0)
    minuto = [{**p, "t": 3000.0} for p in triagem._do_chat(velha)]
    assert len(minuto) == 1 and minuto[0]["risos"] > 40
    escolhidos = [e for e in triagem._ja_escolhidos(velha) if e["momento"]["lista"] in ("cortes", "marcas")]
    notas = {round(p["t"], -1): p["nota"] for p in candidatas(velha, [], [], escolhidos, chat=minuto)}
    assert notas[1990] > notas[620] > notas[3000]


def test_o_que_a_triagem_marcou_antes_nao_conta_como_sinal(ano):
    um_ano(ano)
    primeira = ano.triar()
    crua = primeira["fontes"][2]
    live = triagem._Live(
        ano.fontes[2], ano.fontes[2]["video"], crua["pasta"], True, ano.fontes[2]["pasta"], 3600.0, 3600.0
    )
    assert crua["momentos"] and triagem._ja_escolhidos(live) == []


def test_limite_de_horas_deixa_live_de_fora_e_avisa(ano):
    for k in range(6):
        ano.live(f"live {k}", minutos=30, risada=[600, 900, 1200])
    r = ano.triar(cfg={"triagem_teto_horas": 0.1})
    usados = [f for f in r["fontes"] if f["janelas"]]
    assert 0 < len(usados) < 6 and r["horas"]["transcritas"] <= 0.1
    assert (
        len(r["avisos"]) == 1
        and f"{6 - len(usados)} live(s)" in r["avisos"][0]
        and "triagem_teto_horas" in r["avisos"][0]
    )
    assert all(f["modo"] == "janelas" and f["momentos"] == [] for f in r["fontes"] if not f["janelas"])
    antes = list(ano.transcritos)
    r = ano.triar(cfg={"triagem_teto_horas": 6})  # aumentou o limite: so o que faltava
    assert all(f["momentos"] for f in r["fontes"]) and r["avisos"] == [] and len(ano.ouvidas) == 6
    assert ano.transcritos[: len(antes)] == antes and not set(ano.transcritos[len(antes) :]) & set(antes)


def test_outra_retrospectiva_aproveita_a_analise(ano):
    um_ano(ano)
    ano.triar()
    feito = (len(ano.ouvidas), len(ano.transcritos), len(ano.pedidos))
    ano.raiz = comum.PASTA_SHORTS / "Retrospectiva 2026 (2)"
    ano.raiz.mkdir()
    for f in ano.fontes[3:]:  # as duas sem projeto: a pasta delas agora e a da retrospectiva nova
        f["pasta"] = ano.raiz / "_fontes" / f["titulo_ep"]
    ano.fontes.reverse()
    for ep, f in enumerate(ano.fontes, 1):
        f["ep"] = ep
    e = triagem.estimar(ano.fontes)
    assert (e["escutar_h"], e["transcrever_h"]) == (0, 0)
    r = ano.triar()
    assert (len(ano.ouvidas), len(ano.transcritos), len(ano.pedidos)) == feito
    assert por_nome(r, ano)["sem projeto"]["pasta"] == ano.raiz / "_fontes" / "sem projeto"
    assert all(
        m["ep"] == f["ep"] and m["id"].startswith(f"ep{f['ep']:02d}_") for f in r["fontes"] for m in f["momentos"]
    )


def test_duas_lives_com_o_mesmo_nome_nao_se_misturam(ano):
    a = ano.live("live", risada=[1000])
    outra = ano.videos / "outra pasta"
    outra.mkdir()
    b = {**a, "ep": 2, "video": outra / "live.mp4"}
    b["video"].write_bytes(b"outro video")
    ano.fontes.append(b)
    r = ano.triar()
    assert [f["pasta"].name for f in r["fontes"]] == ["live", "live (2)"]
    assert ler_json(r["fontes"][1]["pasta"] / "projeto.json")["video"].endswith("live.mp4")
    # o arquivo foi trocado por outra gravacao: a pasta velha nao serve
    a["video"].write_bytes(b"gravei de novo por cima")
    assert ano.triar()["fontes"][0]["pasta"].name == "live (3)"


def test_andamento_so_sobe_e_diz_o_que_esta_fazendo(ano, monkeypatch):
    um_ano(ano)
    relogio = itertools.count()
    monkeypatch.setattr(triagem.time, "monotonic", lambda: float(next(relogio)))
    vistos = []
    ano.triar(progresso=lambda pct, texto: vistos.append((pct, texto)))
    assert [p for p, _ in vistos] == sorted(p for p, _ in vistos) and vistos[-1][0] == 100
    textos = " | ".join(dict.fromkeys(t for _, t in vistos))
    assert "Escutando as lives: 1 de 4 (transcrita)" in textos and "Transcrevendo só o que promete: 1 de 3" in textos


def test_andamento_nao_volta_quando_a_conta_muda():
    vistos = []
    a = triagem._Andamento(lambda pct, _texto: vistos.append(pct), escutar=100, transcrever=1)
    a.andar("escutar", 1.0, "Escutando")
    a.segundos["transcrever"] = 900  # so depois de escutar se sabe quanto falta transcrever
    a.andar("transcrever", 0.01, "Transcrevendo")
    assert len(vistos) == 2 and vistos[1] >= vistos[0] > 90


def test_andamento_nao_grava_mais_de_uma_vez_por_segundo(monkeypatch):
    hora = [0.0]
    monkeypatch.setattr(triagem.time, "monotonic", lambda: hora[0])
    vistos = []
    a = triagem._Andamento(lambda pct, texto: vistos.append(pct), escutar=100, claude=100)
    a.andar("escutar", 0.0, "Escutando")
    for k in range(500):
        hora[0] = 1 + k / 100
        a.andar("escutar", k / 500)
    assert 4 <= len(vistos) <= 7 and vistos[-1] <= 50


# --------------------------------------------------------------------------- antes de comecar


def test_estimar_nao_cria_nada_e_conta_o_que_falta(ano, monkeypatch):
    um_ano(ano)
    antes = sorted(comum.PASTA_CANAL.rglob("*"))
    e = triagem.estimar(ano.fontes)
    assert sorted(comum.PASTA_CANAL.rglob("*")) == antes
    assert (e["lives"], e["horas"], e["prontas"], e["escutar_h"]) == (5, 5.1, 1, 4.1)
    assert 0.5 < e["transcrever_h"] < 1.5 and e["pedidos"] == 0 and e["minutos"] is None  # sem o Claude neste teste
    assert (
        "5 lives, 5,1 h" in e["texto"] and "1 já com os momentos" in e["texto"] and "a primeira vez mede" in e["texto"]
    )
    monkeypatch.setattr(claude_local, "disponivel", lambda: True)
    gravar_json(comum.DADOS_APP / triagem.ARQ_VELOCIDADE, {"whisper": 2.0, "escuta": 60, "claude": 60})
    e = triagem.estimar(ano.fontes)
    assert e["pedidos"] == 4 and e["minutos"] == pytest.approx(4 + e["transcrever_h"] * 60 / 2 + 2, abs=2)
    assert "Previsão: uns" in e["texto"]
    assert triagem.estimar(ano.fontes[:1])["texto"].endswith("Não falta analisar nada.")


def test_estimar_nunca_passa_do_limite(ano):
    for k in range(3):
        ano.live(f"live {k}", minutos=20 * 60)
    e = triagem.estimar(ano.fontes)
    assert e["transcrever_h"] == 6 and e["horas"] == 60


def test_velocidade_medida_fica_para_a_proxima_previsao(ano, monkeypatch):
    um_ano(ano)
    relogio = itertools.count()
    monkeypatch.setattr(triagem.time, "monotonic", lambda: float(next(relogio)))
    ano.triar()
    medido = ler_json(comum.DADOS_APP / triagem.ARQ_VELOCIDADE)
    assert medido["escuta"] > 0 and medido["whisper"] > 1 and "claude" not in medido  # o Claude era de mentira
    assert triagem.estimar(ano.fontes)["minutos"] is not None


def test_valor_errado_no_config_vira_o_padrao():
    assert triagem.config_triagem({"triagem_teto_horas": "muitas", "triagem_cota_jogo": None}) == CONF
    assert triagem.config_triagem({"triagem_teto_horas": 20})["ler"] == 20 * H  # ler nunca e menos que transcrever
    padrao = triagem.config_triagem(carregar_config())
    assert padrao == CONF and (padrao["teto"], padrao["antes"], padrao["depois"]) == (6 * H, 90, 60)


# --------------------------------------------------------------------------- com o ffmpeg de verdade


@pytest.mark.lento
def test_tres_lives_de_verdade(tmp_path, monkeypatch):
    """Uma ja transcrita, uma com os momentos marcados e uma crua (videos de 4 min com um barulhao no meio). O Whisper e o
    Claude sao de mentira; o resto (som, volume, janelas, pedacos de audio) e de verdade. Sem o modelo do detector aqui, a
    escolha vai so pelo volume."""
    if not shutil.which("ffmpeg"):
        pytest.skip("precisa do ffmpeg")
    monkeypatch.setattr(comum, "PASTA_SHORTS", tmp_path / "shorts")
    monkeypatch.setattr(serie_melhores, "PASTA_SHORTS", tmp_path / "shorts")
    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path)
    monkeypatch.setattr(comum, "PASTA_OUTRO", tmp_path / "outro")
    monkeypatch.setattr(eventos, "_carregar_modelo", lambda: (_ for _ in ()).throw(RuntimeError("sem o modelo")))
    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    recebidos = []

    class Whisper(WhisperFalso):
        def transcribe(self, audio, **opcoes):
            recebidos.append(audio)
            return super().transcribe(audio, **opcoes)

    monkeypatch.setattr(transcrever, "modelo_whisper", Whisper)
    monkeypatch.setattr(transcrever, "CFG", carregar_config())
    ano, pedidos = [], []
    (tmp_path / "shorts").mkdir()
    for ep, (nome, barulho) in enumerate((("transcrita", 120), ("marcada", 60), ("crua", 150)), 1):
        video = tmp_path / f"{nome}.mp4"
        som = f"aevalsrc=0.01*sin(2*PI*220*t)+0.7*sin(2*PI*330*t)*between(t\\,{barulho}\\,{barulho + 6}):d=240:s=48000"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x90:r=5:d=240", "-f", "lavfi", "-i",
                        som, "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(video)], check=True)  # fmt: skip
        pasta = tmp_path / "shorts" / nome if nome != "crua" else tmp_path / "shorts" / "Retro" / "_fontes" / nome
        if nome != "crua":
            pasta.mkdir()
            gravar_json(pasta / "projeto.json", {"video": str(video), "duracao": 240.0})
            falas = [s for *_, dela in transcrever.transcrever_janelas(video, [(0.0, 240.0)]) for s in dela]
            transcrever.gravar_arquivos(pasta, video, 240.0, falas)
        if nome == "marcada":
            gravar_cache(pasta_analise(pasta) / mv.ARQUIVO, video, mv.VERSAO, {"fonte": "claude", "momentos": [
                {"inicio": 50.0, "pico": 62.0, "fim": 70.0, "nota": 9.0, "titulo": "barulho"}]}, {})  # fmt: skip
        ano.append({"ep": ep, "video": video, "pasta": pasta, "titulo_ep": nome, "jogo": "Jogo", "serie": "",
                    "data": "2026-01-01", "duracao": 240.0})  # fmt: skip

    def pedir(pedido, validar):
        pedidos.append(pedido)
        a, b = re.search(r"PEDAÇO 1: ([\d:]+) a ([\d:]+)", pedido).groups()
        resposta = {"momentos": [arco((ler_tempo(a) + ler_tempo(b)) / 2)]}
        assert validar(resposta) == []
        return resposta

    recebidos.clear()
    conf = {**carregar_config(), "triagem_folga_antes_s": 30, "triagem_folga_depois_s": 20}
    r = triagem.triar(ano, tmp_path / "shorts" / "Retro", conf, pedir)
    transcrita, marcada, crua = r["fontes"]
    assert [f["modo"] for f in r["fontes"]] == ["janelas", "pronto", "janelas"]
    assert [(f["fonte"], f["aviso"]) for f in r["fontes"]] == [("claude", "")] * 3
    assert dentro(123, transcrita["janelas"]) and dentro(153, crua["janelas"]) and len(pedidos) == 2
    assert marcada["momentos"][0]["titulo"] == "barulho" and marcada["momentos"][0]["id"] == "ep02_01"
    assert crua["pasta"] == tmp_path / "shorts" / "Retro" / "_fontes" / "crua" and crua["momentos"]
    # o som que o Whisper recebeu e mesmo o daquele pedaco: tem o barulhao na hora certa
    transcrito = ler_json(crua["pasta"] / "transcricao.json")["janelas"]
    k, (a, b) = next((k, j) for k, j in enumerate(transcrito) if j[0] <= 153 <= j[1])
    assert len(recebidos[k]) == pytest.approx((b - a) * 16000, rel=0.01)
    alto = np.flatnonzero(np.abs(recebidos[k]) > 0.3) / 16000 + a
    assert alto[0] == pytest.approx(150, abs=0.3) and alto[-1] == pytest.approx(156, abs=0.3)
    assert sum(b - a for a, b in transcrito) < 200 and "detector" in r["avisos"][0]
    assert cache_valido(crua["pasta"] / "analise" / mv.ARQUIVO_JANELAS, ano[2]["video"], mv.VERSAO_JANELAS)
    vezes = len(recebidos)
    assert triagem.triar(ano, tmp_path / "shorts" / "Retro", conf, pedir)["fontes"] == r["fontes"]
    assert len(recebidos) == vezes and len(pedidos) == 2
