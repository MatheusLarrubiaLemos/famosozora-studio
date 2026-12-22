# Testes do detector de sons (autoedit/eventos.py): risada, grito, susto, silencio e silencio que estoura.
# Os rapidos nao usam modelo, ffmpeg nem internet: um "modelo de mentira" le o valor do som, e as contas recebem notas e
# volumes inventados. O lento (-m lento) baixa o modelo de verdade (28 MB) e ouve os sons de amostra que vem com ele.
import io
import os
import random
import tarfile
import urllib.error
import wave
from pathlib import Path

import numpy as np
import pytest

from autoedit import eventos as E
from autoedit.base import Cancelado
from nucleo.comum import carregar_config, gravar_json, ler_json

ESCUTA, CONTA = E._ajustes(carregar_config(), None)
AJ = {**ESCUTA, **CONTA}


# --------------------------------------------------------------------------- pecas de mentira


def leitura(segundos, volume=-30.0, voz=None, **notas):
    """A leitura que o modelo teria feito. notas = {tipo: {janela: nota}}; volume em dB (numero ou lista por 0,1 s)."""
    janelas = int((segundos - 2) / 1) + 1
    tabela = np.zeros((janelas, len(E.GRUPOS)))
    for tipo, quais in notas.items():
        for k, nota in quais.items():
            tabela[k, E.COLUNA[tipo]] = nota
    quadros = int(segundos * 10)

    def texto(db):
        return E._texto(np.round(np.clip((np.broadcast_to(db, quadros) + 60) / 60, 0, 1) * 255))

    return {"duracao": segundos, "janela": 2.0, "passo": 1.0, "notas": E._texto(np.round(tabela * 255)),
            "classes": E._texto(np.zeros_like(tabela)), "volume": texto(volume),
            "volume_voz": None if voz is None else texto(voz)}  # fmt: skip


def conversa(segundos, frase=3.0, pausa=1.0):
    """Palavras de 0,3 s seguidas em frases de 3 s com 1 s de pausa: [(inicio, fim)]."""
    out, t = [], 0.5
    while t + frase < segundos:
        out += [(t + k * 0.3, t + (k + 1) * 0.3) for k in range(int(frase / 0.3))]
        t += frase + pausa
    return out


def som_da_conversa(segundos, palavras, fala=-22.0, fundo=-45.0, semente=1):
    """Volume (dB, a cada 0,1 s): a fala sobe e desce como numa conversa de verdade, e as pausas tem so o fundo."""
    rng = np.random.default_rng(semente)
    v = np.full(int(segundos * 10), fundo)
    for i, f in palavras:
        v[int(i * 10) : int(f * 10)] = fala + rng.uniform(-6, 2, int(f * 10) - int(i * 10))
        v[int(f * 10) - 1] = fundo + 6  # entre uma palavra e outra o som cai
    return v


def so_tipo(eventos, *tipos):
    return [e for e in eventos if e["tipo"] in tipos]


def ouvindo_fala(segundos, sem=()):
    return {k: 0.9 for k in range(int(segundos) - 1) if k not in sem}


class ModeloFalso:
    """Le o "tipo" do som pelo valor das amostras: 0,3 = risada, 0,4 = grito... A nota e a parte da janela com ele."""

    CODIGOS = {0.3: "Laughter", 0.35: "Giggle", 0.4: "Screaming", 0.5: "Speech", 0.6: "Explosion"}

    def __init__(self, embaralhar=0):
        self.nomes = ["Animal", *(c for classes in E.GRUPOS.values() for c in classes)]
        random.Random(embaralhar).shuffle(self.nomes)
        self.vezes = 0

    def ouvir(self, audio):
        self.vezes += 1
        notas = np.zeros(len(self.nomes), np.float32)
        for valor, nome in self.CODIGOS.items():
            notas[self.nomes.index(nome)] = float((np.abs(audio - valor) < 0.01).mean())
        return notas


def cru(som, canais=1):
    som = np.asarray(som, dtype=np.float32)
    return (np.repeat(som[:, None], canais, 1) if som.ndim == 1 else som).__mul__(32767).astype("<i2").tobytes()


def som_com(segundos, *trechos, fundo=0.02):
    x = np.full(int(segundos * E.TAXA), fundo, np.float32)
    for ini, fim, valor in trechos:
        x[int(ini * E.TAXA) : int(fim * E.TAXA)] = valor
    return x


@pytest.fixture
def projeto(tmp_path, monkeypatch):
    """Um projeto com um "video" de mentira. projeto.som = o som dele; projeto.modelo = o modelo falso."""

    class P:
        pasta = tmp_path / "proj"
        video = tmp_path / "live.mp4"
        som = som_com(30, (10, 13, 0.3))
        modelo = ModeloFalso()
        lido = 0

    P.pasta.mkdir()
    P.video.write_bytes(b"video de mentira")
    gravar_json(P.pasta / "projeto.json", {"video": str(P.video), "duracao": 30.0})

    def ler(fonte, faixa, ao_ler, cancelar=None):
        P.lido += 1
        dados = cru(P.som, 1 if faixa is None else 2)
        bloco = E.POR_QUADRO * 2 * (1 if faixa is None else 2) * 16
        for k in range(0, len(dados), bloco):
            if cancelar and cancelar():
                raise Cancelado()
            ao_ler(dados[k : k + bloco])

    monkeypatch.setattr(E, "_faixas_de_som", lambda video: (1, len(P.som) / E.TAXA))
    monkeypatch.setattr(E, "_ler_som", ler)
    monkeypatch.setattr(E, "_carregar_modelo", lambda: P.modelo)
    return P


# --------------------------------------------------------------------------- juntar janelas


def test_histerese_nao_picota_o_evento():
    notas = np.array([0, 0.1, 0.5, 0.15, 0.6, 0.1, 0, 0, 0, 0, 0.2, 0], dtype=float)
    [(ini, fim, pico, k)] = E.agrupar(notas, 2.0, 1.0, entra=0.25)
    # a nota caiu para 0,15 no meio (acima da metade do limiar): continua sendo o mesmo evento
    assert (ini, fim, pico, k) == (2.5, 5.5, 0.6, 4)
    assert E.agrupar(notas, 2.0, 1.0, entra=0.7) == []  # nada passou do limiar


def test_eventos_colados_viram_um_e_separados_nao():
    notas = np.zeros(20)
    notas[[3, 5, 12]] = 0.9  # 3 e 5 tem 1 s entre eles; o 12 esta longe
    assert [(i, f) for i, f, _, _ in E.agrupar(notas, 2.0, 1.0, 0.25)] == [(3.5, 6.5), (12.5, 13.5)]


def test_limiar_de_cada_tipo_e_zero_desliga():
    leu = leitura(30, risada={5: 0.24, 15: 0.26}, choro={8: 1.0}, comemoracao={20: 1.0})
    assert [(e["tipo"], e["inicio"]) for e in so_tipo(E.calcular(leu, [], AJ), "risada", "choro", "comemoracao")] == [
        ("risada", 15.5)
    ]  # choro e comemoracao vem desligados
    ligado = {**AJ, "limiar_choro": 0.5, "limiar_comemoracao": 0.5, "limiar_risada": 0}
    tipos = {e["tipo"] for e in E.calcular(leu, [], ligado)}
    assert {"choro", "comemoracao"} <= tipos and "risada" not in tipos


def test_formato_do_evento():
    [e] = so_tipo(E.calcular(leitura(30, risada={5: 0.8, 6: 0.5}), [], AJ), "risada")
    assert e == {"tipo": "risada", "inicio": 5.5, "fim": 7.5, "forca": 0.8, "classe": "Laughter", "sinais": ["modelo"]}


# --------------------------------------------------------------------------- escutar aos pedacos


def test_escuta_aos_pedacos_da_o_mesmo_resultado_e_nao_guarda_o_som():
    som = som_com(40, (10, 13, 0.3), (20, 22, 0.4))
    uma = E._Escuta(ModeloFalso(), 2.0, 1.0)
    uma.receber(cru(som))
    uma.terminar()
    pedacos = E._Escuta(ModeloFalso(), 2.0, 1.0)
    dados, maior = cru(som), 0
    for k in range(0, len(dados), E.POR_QUADRO * 2 * 7):
        pedacos.receber(dados[k : k + E.POR_QUADRO * 2 * 7])
        maior = max(maior, len(pedacos.voz))
    pedacos.terminar()
    assert pedacos.resultado() == uma.resultado()
    assert maior < 3 * E.TAXA  # so uns segundos na memoria, nao a live inteira


def test_classes_lidas_pelo_nome_e_somadas():
    som = som_com(20, (5, 6, 0.3), (6, 7, 0.35))  # meia janela de "Laughter" e meia de "Giggle"
    lidas = []
    for ordem in (1, 2, 3):  # a ordem das classes no arquivo do modelo nao importa
        e = E._Escuta(ModeloFalso(ordem), 2.0, 1.0)
        e.receber(cru(som))
        e.terminar()
        lidas.append(e.resultado()["notas"])
    assert len(set(lidas)) == 1
    notas = E._numeros(lidas[0]).reshape(-1, len(E.GRUPOS))
    assert notas[5, E.COLUNA["risada"]] == 255  # 0,5 + 0,5


def test_silencio_total_nem_vai_para_o_modelo():
    m = ModeloFalso()
    e = E._Escuta(m, 2.0, 1.0)
    e.receber(cru(np.zeros(20 * E.TAXA)))
    e.terminar()
    assert m.vezes == 0 and E._numeros(e.resultado()["notas"]).max() == 0


def test_o_restinho_do_fim_tambem_e_ouvido():
    e = E._Escuta(ModeloFalso(), 2.0, 1.0)
    e.receber(cru(som_com(10.5, (9.6, 10.5, 0.3))))
    e.terminar()
    notas = E._numeros(e.resultado()["notas"]).reshape(-1, len(E.GRUPOS))
    assert len(notas) == 10 and notas[-1, E.COLUNA["risada"]] > 100


# --------------------------------------------------------------------------- a voz dele contra ela mesma


def caso_de_grito(alto=0.0, fundo=-45.0, base=-22.0, estouro=None, grito=None, segundos=240):
    """Conversa de 4 min; a frase que comeca em 120,5 s sai `alto` dB mais forte."""
    pal = conversa(segundos)
    v = som_da_conversa(segundos, pal, fala=base, fundo=fundo)
    v[1205:1235] = np.minimum(0, v[1205:1235] + alto)
    return E.calcular(
        leitura(segundos, v, fala=ouvindo_fala(segundos), estouro=estouro or {}, grito=grito or {}), pal, AJ
    )


def test_grito_e_a_voz_dele_acima_da_media_dela():
    assert so_tipo(caso_de_grito(), "grito") == []
    [g] = so_tipo(caso_de_grito(alto=14), "grito")
    assert 119.5 < g["inicio"] < 122 and 121.5 < g["fim"] < 124.5
    assert g["sinais"] == ["voz"] and g["classe"] is None


def test_quem_sempre_fala_alto_nao_esta_gritando():
    assert so_tipo(caso_de_grito(base=-8), "grito") == []  # volume absoluto alto o tempo todo
    assert (
        len(so_tipo(caso_de_grito(base=-34, fundo=-57, alto=14), "grito")) == 1
    )  # microfone baixo: o grito dele aparece igual


def test_modelo_e_voz_concordando_aumentam_a_forca():
    so_voz = so_tipo(caso_de_grito(alto=14), "grito")[0]
    so_modelo = so_tipo(caso_de_grito(grito={120: 0.7}), "grito")[0]
    os_dois = so_tipo(caso_de_grito(alto=14, grito={120: 0.7}), "grito")
    assert len(os_dois) == 1 and os_dois[0]["sinais"] == ["modelo", "voz"] and os_dois[0]["classe"] == "Shout"
    assert so_modelo["sinais"] == ["modelo"]
    assert os_dois[0]["forca"] > max(so_voz["forca"], so_modelo["forca"])


def test_jogo_alto_nao_vira_grito():
    pal = conversa(240)
    normal = som_da_conversa(240, pal)
    # 1) o jogo fica alto por 20 s, sem respiros: o som sobe, mas a voz nao se destaca do fundo
    alto = normal.copy()
    alto[1200:1400] = np.maximum(alto[1200:1400], -9 + np.random.default_rng(3).uniform(-2, 2, 200))
    assert so_tipo(E.calcular(leitura(240, alto, fala=ouvindo_fala(240)), pal, AJ), "grito") == []
    # 2) uma explosao em cima da fala: o modelo ouve o estouro, e ali a voz nao serve de prova
    com_estouro = caso_de_grito(alto=14, estouro={k: 0.6 for k in range(116, 126)})
    assert so_tipo(com_estouro, "grito") == []
    # 3) o modelo nao ouve voz nenhuma ali (so o jogo)
    leu = leitura(
        240, np.where(np.arange(2400) // 30 == 40, normal + 14, normal), fala=ouvindo_fala(240, range(116, 126))
    )
    assert so_tipo(E.calcular(leu, pal, AJ), "grito") == []


def test_media_e_movel_microfone_que_ficou_mais_alto_nao_e_grito():
    segundos = 1800
    pal = conversa(segundos)
    v = som_da_conversa(segundos, pal)
    v[9000:] += 12  # aos 15 min ele aumentou o microfone
    gritos = so_tipo(E.calcular(leitura(segundos, v, fala=ouvindo_fala(segundos)), pal, AJ), "grito")
    assert all(860 < g["inicio"] < 1040 for g in gritos)  # so perto da mudanca; depois a media acompanha


def test_sem_transcricao_o_grito_fica_so_com_o_modelo():
    pal = conversa(240)
    v = som_da_conversa(240, pal)
    v[1205:1235] += 14
    leu = leitura(240, v, fala=ouvindo_fala(240), grito={50: 0.8})
    assert [(g["inicio"], g["sinais"]) for g in so_tipo(E.calcular(leu, [], AJ), "grito")] == [(50.5, ["modelo"])]


# --------------------------------------------------------------------------- silencio, estouro e susto


def jogo_com_silencio(ini, fim, estouro=None, segundos=120, normal=-24.0):
    v = np.full(segundos * 10, normal)
    v[int(ini * 10) : int(fim * 10)] = -52
    if estouro is not None:
        v[int(fim * 10) : int(fim * 10) + 10] = normal + estouro
    return v


def test_silencio_so_com_som_baixo_sem_fala_e_por_2_segundos():
    [s] = so_tipo(E.calcular(leitura(120, jogo_com_silencio(60, 63.5)), [], AJ), "silencio")
    assert (s["inicio"], s["fim"]) == (60.0, 63.5)
    assert so_tipo(E.calcular(leitura(120, jogo_com_silencio(60, 61.5)), [], AJ), "silencio") == []
    falando = [(59 + k * 0.5, 59.5 + k * 0.5) for k in range(12)]  # ele fala baixinho em cima
    assert so_tipo(E.calcular(leitura(120, jogo_com_silencio(60, 63.5)), falando, AJ), "silencio") == []


def test_silencio_comprido_vira_pedacos_seguidos():
    partes = so_tipo(E.calcular(leitura(600, jogo_com_silencio(100, 250, segundos=600)), [], AJ), "silencio")
    assert [(p["inicio"], p["fim"]) for p in partes] == [(100.0, 160.0), (160.0, 220.0), (220.0, 250.0)]


def test_silencio_que_estoura():
    [x] = so_tipo(E.calcular(leitura(120, jogo_com_silencio(60, 62, estouro=14)), [], AJ), "silencio_explosao")
    assert x["inicio"] == 62.0 and x["silencio"] == 2.0 and x["forca"] > 0.5  # a hora e a do estouro
    # o som so voltou ao normal, ou o silencio foi curto demais: nao e estouro
    assert so_tipo(E.calcular(leitura(120, jogo_com_silencio(60, 62)), [], AJ), "silencio_explosao") == []
    curto = leitura(120, jogo_com_silencio(60, 61, estouro=14))
    assert so_tipo(E.calcular(curto, [], AJ), "silencio_explosao") == []


def test_voltar_a_falar_depois_da_pausa_nao_e_estouro():
    pal = [p for p in conversa(240) if not 100 < p[0] < 110]  # pausa de 10 s com o jogo quase mudo
    v = som_da_conversa(240, pal, fala=-24, fundo=-42)
    for i, f in pal[::4]:  # como todo mundo, ele fala umas palavras bem mais fortes que as outras
        v[int(i * 10) : int(f * 10)] += 9
    volta = min(int(i * 10) for i, _ in pal if i > 109)
    forte = int(max(pal[::4], key=lambda p: v[int(p[0] * 10) : int(p[1] * 10)].mean())[0] * 10)
    v[volta : volta + 6] = v[forte : forte + 6]  # e volta da pausa com a mais forte delas
    assert so_tipo(E.calcular(leitura(240, v, fala=ouvindo_fala(240)), pal, AJ), "silencio_explosao") == []
    v[volta : volta + 6] = -4  # ja isto passa ate das palavras mais fortes dele
    assert len(so_tipo(E.calcular(leitura(240, v, fala=ouvindo_fala(240)), pal, AJ), "silencio_explosao")) == 1


def test_susto_precisa_do_estouro_e_da_reacao():
    v = jogo_com_silencio(60, 64, estouro=14)
    [s] = so_tipo(E.calcular(leitura(120, v, grito={64: 0.8}), [], AJ), "susto")
    assert s["inicio"] == 64.0 and s["sinais"] == ["silencio_explosao", "grito"]
    [s] = so_tipo(E.calcular(leitura(120, v, susto={64: 0.5}), [], AJ), "susto")  # puxou o ar
    assert s["sinais"] == ["silencio_explosao", "ar"]
    for sem in ({}, {"grito": {80: 0.8}}, {"susto": {30: 0.9}}):  # sem reacao, reacao longe, ar sem estouro
        assert so_tipo(E.calcular(leitura(120, v, **sem), [], AJ), "susto") == []


def test_lista_em_ordem_e_nada_passa_do_fim_do_video():
    leu = leitura(60, jogo_com_silencio(20, 24, estouro=14, segundos=60), risada={5: 0.9, 58: 0.9}, grito={24: 0.9})
    todos = E.calcular(leu, [], AJ)
    assert [e["inicio"] for e in todos] == sorted(e["inicio"] for e in todos)
    assert max(e["fim"] for e in todos) <= 60 and {e["tipo"] for e in todos} <= set(E.TIPOS)
    assert all(0 < e["forca"] <= 1 and e["fim"] > e["inicio"] for e in todos)


# --------------------------------------------------------------------------- busca


class Contada(list):
    olhadas = 0

    def __getitem__(self, k):
        Contada.olhadas += 1
        return super().__getitem__(k)


def test_busca_na_live_de_9_horas_e_binaria_e_nao_perde_nada():
    sorteio = random.Random(9)
    eventos = Contada()
    for _ in range(30_000):
        ini = round(sorteio.uniform(0, 9 * 3600), 2)
        eventos.append({"tipo": sorteio.choice(E.TIPOS), "inicio": ini, "fim": ini + sorteio.choice((0.5, 3, 20, 60)),
                        "forca": 0.5})  # fmt: skip
    eventos.sort(key=lambda e: e["inicio"])
    for _ in range(200):
        a = sorteio.uniform(0, 9 * 3600)
        b = a + sorteio.choice((0, 5, 90))
        Contada.olhadas = 0
        achou = E.na_janela(eventos, a, b, ("risada", "grito"))
        assert Contada.olhadas < 60  # umas 2 x 15 comparacoes, e nao 30 mil
        certo = [e for e in list(eventos) if e["inicio"] <= b and e["fim"] >= a and e["tipo"] in ("risada", "grito")]
        assert achou == certo


def test_perto_e_na_janela_aceitam_o_que_detectar_devolve():
    lista = [{"tipo": "risada", "inicio": 10.0, "fim": 12.0, "forca": 1}, {"tipo": "grito", "inicio": 20.0, "fim": 21.0,
                                                                            "forca": 1}]  # fmt: skip
    assert E.perto({"eventos": lista}, 13.5, antes=2, depois=1) == lista[:1]
    assert E.perto(lista, 13.5, antes=1, depois=1) == []
    assert E.na_janela(lista, 0, 60, "grito") == lista[1:]
    assert E.na_janela(None, 0, 60) == [] and E.perto(None, 5) == []


def test_densidade_compara_trechos_de_tamanhos_diferentes():
    lista = [
        {"tipo": "risada", "inicio": 10.0, "fim": 14.0, "forca": 0.5},
        {"tipo": "silencio", "inicio": 20.0, "fim": 25.0, "forca": 1.0},
        {"tipo": "grito", "inicio": 58.0, "fim": 62.0, "forca": 1.0},
    ]
    assert E.densidade(lista, 0, 60) == 1.0  # 0,5 da risada + metade do grito; silencio nao conta
    assert E.densidade(lista, 0, 30) == 1.0  # 0,5 em meio minuto = 1 por minuto
    assert E.densidade(lista, 30, 50) == 0 and E.densidade(lista, 5, 5) == 0


# --------------------------------------------------------------------------- as marcas na transcricao


@pytest.fixture
def transcrito(tmp_path):
    """Projeto com 3 falas (a do meio com o tempo de cada palavra) e a funcao que grava os eventos."""
    falas = [(10.0, 13.0, "oi gente"), (20.0, 26.0, "olha isso aqui que coisa"), (3605.0, 3608.0, "acabou")]
    segmentos = []
    for ini, fim, texto in falas:
        ditas = texto.split()
        tam = (fim - ini) / len(ditas)
        segmentos.append({"inicio": ini, "fim": fim, "texto": texto, "palavras": [
            {"i": ini + k * tam, "f": ini + (k + 1) * tam, "p": p} for k, p in enumerate(ditas)]})  # fmt: skip
    gravar_json(tmp_path / "transcricao.json", {"segmentos": segmentos})
    linhas = ["VIDEO: live.mp4", "DURACAO: 01:00:10", "Formato: [inicio-fim] fala", ""]
    linhas += ["[00:00:10-00:00:13] oi gente", "[=== EPISÓDIO 2: a volta ===]"]
    linhas += ["[00:00:20-00:00:26] olha isso aqui que coisa", "[01:00:05-01:00:08] acabou"]
    (tmp_path / "transcricao_para_claude.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")

    def com(*eventos, vozes=None):
        lista = [{"tipo": t, "inicio": a, "fim": b, "forca": 0.8} for t, a, b in sorted(eventos, key=lambda e: e[1])]
        (tmp_path / "analise").mkdir(exist_ok=True)
        gravar_json(tmp_path / "analise" / "eventos.json", {"versao": E.VERSAO, "eventos": lista, "vozes": vozes})
        return tmp_path

    return tmp_path, com


def test_marcas_no_lugar_certo(transcrito):
    _, com = transcrito
    pasta = com(("risada", 14.0, 17.2), ("grito", 22.0, 23.0), ("silencio", 30.0, 90.0), ("silencio", 90.0, 95.0))
    assert E.transcricao_com_marcas(pasta).splitlines()[4:] == [
        "[00:00:10-00:00:13] oi gente",
        "[00:00:14-00:00:17] [RISADA 3s]",  # fora das falas: linha propria, com a hora
        "[=== EPISÓDIO 2: a volta ===]",
        "[00:00:20-00:00:26] olha isso [GRITO] aqui que coisa",  # dentro: antes da palavra seguinte
        "[00:00:30-00:01:35] [SILÊNCIO 65s]",  # guardado em 2 pedacos: uma marca so
        "[01:00:05-01:00:08] acabou",
    ]


def test_marcas_o_claude_le_igual(transcrito):
    from nucleo import claude_local

    _, com = transcrito
    texto = E.transcricao_com_marcas(com(("risada", 5.0, 6.0), ("susto", 3607.9, 3609.0), ("risada", 3700.0, 3702.0)))
    [parte] = claude_local.dividir_transcricao(texto)
    assert parte.startswith("VIDEO: live.mp4\n") and "Formato: [inicio-fim] fala\n\n[00:00:05" in parte
    assert claude_local.intervalo_da_parte(parte) == ("00:00:05", "01:01:42")
    assert "[01:00:05-01:00:08] acabou [SUSTO]" in parte


def test_sem_eventos_a_transcricao_sai_como_hoje(transcrito):
    pasta, com = transcrito
    como_hoje = (pasta / "transcricao_para_claude.txt").read_text(encoding="utf-8")
    assert E.transcricao_com_marcas(pasta) == como_hoje  # nunca escutou
    assert E.transcricao_com_marcas(com()) == como_hoje  # escutou e nao achou nada
    assert E.transcricao_com_marcas(pasta / "outra") == ""  # nao transcreveu


def test_marcas_so_de_um_pedaco(transcrito):
    _, com = transcrito
    pasta = com(("risada", 14.0, 17.0), ("grito", 22.0, 23.0), ("risada", 3700.0, 3702.0))
    assert E.transcricao_com_marcas(pasta, 19, 60).splitlines() == [
        "[=== EPISÓDIO 2: a volta ===]",
        "[00:00:20-00:00:26] olha isso [GRITO] aqui que coisa",
    ]
    assert E.transcricao_com_marcas(pasta, 3000).splitlines() == ["[01:00:05-01:00:08] acabou",
                                                                  "[01:01:40-01:01:42] [RISADA 2s]"]  # fmt: skip


def test_susto_nao_repete_o_grito_e_vozes_juntas(transcrito):
    _, com = transcrito
    pasta = com(("susto", 14.0, 16.0), ("grito", 14.5, 16.0),
                vozes=[{"inicio": 19.7, "fim": 22, "quantas": 3}, {"inicio": 40, "fim": 41, "quantas": 1}])  # fmt: skip
    texto = E.transcricao_com_marcas(pasta)
    assert "[00:00:14-00:00:16] [SUSTO]" in texto and "GRITO" not in texto
    assert (
        "[00:00:20-00:00:26] [3 VOZES] olha isso" in texto and "1 VOZES" not in texto
    )  # 0,3 s antes da fala: na linha dela


def test_marcas_sem_o_tempo_das_palavras(transcrito):
    pasta, com = transcrito
    com(("risada", 20.1, 21.0), ("grito", 25.8, 26.0))
    (pasta / "transcricao.json").unlink()  # projeto antigo: vale a hora escrita em cada linha
    assert "[RISADA 1s] olha isso aqui que [GRITO] coisa" in E.transcricao_com_marcas(pasta)


# --------------------------------------------------------------------------- microfone em faixa separada
VOZ, JOGO, NADA = 0.5, 0.6, 0.001  # os valores que o ModeloFalso entende (NADA = abaixo de -45 dB)


@pytest.mark.parametrize(
    "faixas, certa",
    [
        ([(VOZ, JOGO), (VOZ, NADA), (JOGO, JOGO)], 1),  # mistura, microfone, jogo
        ([(JOGO, JOGO), (VOZ, NADA)], 1),
        ([(VOZ, JOGO), (VOZ, JOGO)], None),  # duas copias da mistura
        ([(VOZ, JOGO), (VOZ, NADA), (NADA, VOZ)], None),  # microfone e amigos: qual e ele?
        ([(VOZ, NADA), (VOZ, NADA)], None),  # so conversa, sem jogo nenhum: tanto faz
        ([(VOZ, VOZ), (NADA, NADA)], None),
        ([(JOGO, JOGO), (NADA, NADA)], None),  # faixa muda
    ],
)
def test_faixa_do_microfone(monkeypatch, tmp_path, faixas, certa):
    def amostras(video, quantas, duracao):
        for _ in range(12):  # em cada pedaco: 2 s do primeiro som de cada faixa e 2 s do segundo
            yield np.concatenate([np.tile(np.array([f[parte] for f in faixas], np.float32), (2 * E.TAXA, 1))
                                  for parte in (0, 1)])  # fmt: skip

    monkeypatch.setattr(E, "_faixas_de_som", lambda video: (len(faixas), 3600.0))
    monkeypatch.setattr(E, "_amostras", amostras)
    assert E.faixa_do_microfone(tmp_path / "live.mkv", ModeloFalso()) == certa


def test_uma_faixa_so_nem_carrega_o_modelo(monkeypatch, tmp_path):
    monkeypatch.setattr(E, "_faixas_de_som", lambda video: (1, 3600.0))
    monkeypatch.setattr(E, "_carregar_modelo", lambda: pytest.fail("nao precisava"))
    assert E.faixa_do_microfone(tmp_path / "live.mp4") is None


def test_com_microfone_separado_a_risada_do_jogo_nao_conta(projeto, monkeypatch):
    mistura = som_com(30, (5, 8, 0.3), (20, 23, 0.3))  # um personagem ri aos 5 s; ele ri aos 20 s
    microfone = som_com(30, (20, 23, 0.3))
    projeto.som = np.stack([mistura, microfone], axis=1)
    monkeypatch.setattr(E, "_faixas_de_som", lambda video: (3, 30.0))
    procurou = []
    monkeypatch.setattr(E, "faixa_do_microfone", lambda video, modelo: procurou.append(1) or 1)
    r = E.detectar(projeto.video, projeto.pasta)
    assert r["microfone"] == 1
    assert [round(e["inicio"]) for e in E.na_janela(r, 0, 30, "risada")] == [20]
    monkeypatch.setattr(E, "carregar_config", lambda: {**carregar_config(), "sons_limiar_risada": 0.5})
    assert E.detectar(projeto.video, projeto.pasta)["microfone"] == 1
    assert len(procurou) == 1 and projeto.lido == 1  # a faixa ja estava guardada


# --------------------------------------------------------------------------- o que fica guardado


def test_detectar_guarda_e_nao_escuta_de_novo(projeto, monkeypatch):
    andou = []
    r = E.detectar(projeto.video, projeto.pasta, progresso=andou.append)
    assert [e["tipo"] for e in r["eventos"]].count("risada") == 1
    [riso] = E.na_janela(r, 0, 30, "risada")
    assert abs(riso["inicio"] - 10) <= 1 and abs(riso["fim"] - 13) <= 1
    assert andou == sorted(andou) and andou[-1] == 1.0
    assert projeto.lido == 1
    assert E.detectar(projeto.video, projeto.pasta)["eventos"] == r["eventos"] and projeto.lido == 1
    assert E.guardados(projeto.pasta)["eventos"] == E.guardados(projeto.pasta, projeto.video)["eventos"] == r["eventos"]

    def com(**mudou):
        monkeypatch.setattr(E, "carregar_config", lambda: {**carregar_config(), **mudou})
        return E.detectar(projeto.video, projeto.pasta)

    assert E.na_janela(com(sons_limiar_risada=0), 0, 30, "risada") == [] and projeto.lido == 1  # so refez a conta
    com(sons_janela=1.0)
    assert projeto.lido == 2  # mudou o que o modelo ouve: escuta de novo


def test_so_com_os_eventos_guardados_nao_escuta_de_novo(projeto):
    r = E.detectar(projeto.video, projeto.pasta)
    (projeto.pasta / "analise" / "eventos_leitura.json").unlink()  # a limpeza de disco levou o arquivo grande
    assert E.detectar(projeto.video, projeto.pasta)["eventos"] == r["eventos"] and projeto.lido == 1


def test_ajuste_absurdo_no_config_nao_trava(projeto, monkeypatch):
    monkeypatch.setattr(E, "carregar_config", lambda: {**carregar_config(), "sons_passo": 0, "sons_media_min": 0})
    assert E.na_janela(E.detectar(projeto.video, projeto.pasta), 0, 30, "risada")
    avisos = []
    monkeypatch.setattr(E, "carregar_config", lambda: {**carregar_config(), "sons_limiar_risada": "alto"})
    assert E.detectar(projeto.video, projeto.pasta, avisar=avisos.append) is None and len(avisos) == 1


def test_outro_video_ou_transcricao_nova_refaz(projeto):
    E.detectar(projeto.video, projeto.pasta)
    antes = ler_json(projeto.pasta / "analise" / "eventos.json")["ajustes"]
    gravar_json(projeto.pasta / "transcricao.json", {"segmentos": [{"palavras": [{"i": 1.0, "f": 1.5}]}]})
    E.detectar(projeto.video, projeto.pasta)
    assert ler_json(projeto.pasta / "analise" / "eventos.json")["ajustes"] != antes
    assert projeto.lido == 1  # as palavras mudaram: refaz a conta, sem escutar
    projeto.video.write_bytes(b"outro video, de outro tamanho")
    assert E.guardados(projeto.pasta, projeto.video) is None
    E.detectar(projeto.video, projeto.pasta)
    assert projeto.lido == 2


def test_refazer_nao_perde_quem_fala_junto(projeto, monkeypatch):
    E.detectar(projeto.video, projeto.pasta)
    arq = projeto.pasta / "analise" / "eventos.json"
    gravar_json(arq, {**ler_json(arq), "vozes": [{"inicio": 3, "fim": 5, "quantas": 2}]})  # outro modulo preencheu
    monkeypatch.setattr(E, "carregar_config", lambda: {**carregar_config(), "sons_limiar_risada": 0.5})
    assert E.detectar(projeto.video, projeto.pasta)["vozes"] == [{"inicio": 3, "fim": 5, "quantas": 2}]


# --------------------------------------------------------------------------- quando algo falta


def test_sem_modelo_avisa_e_o_studio_segue(projeto, monkeypatch):
    def sem_internet():
        raise urllib.error.URLError("sem internet")

    monkeypatch.setattr(E, "_carregar_modelo", sem_internet)
    avisos = []
    assert E.detectar(projeto.video, projeto.pasta, avisar=avisos.append) is None
    assert len(avisos) == 1 and "risadas e gritos" in avisos[0]
    assert E.guardados(projeto.pasta) is None  # nao guarda "nenhum evento" por engano


def test_desligado_sem_som_ou_sem_ffmpeg(projeto, monkeypatch):
    def nao_podia():
        raise AssertionError("nao era para carregar o modelo")

    def sem_ffmpeg(video):
        raise SystemExit(1)  # o que achar_programa faz quando nao acha o ffprobe

    monkeypatch.setattr(E, "_carregar_modelo", nao_podia)
    avisos = []
    monkeypatch.setattr(E, "_faixas_de_som", lambda video: (0, 0.0))
    assert E.detectar(projeto.video, projeto.pasta, avisar=avisos.append) is None
    monkeypatch.setattr(E, "_faixas_de_som", sem_ffmpeg)
    assert E.detectar(projeto.video, projeto.pasta, avisar=avisos.append) is None
    monkeypatch.setattr(E, "carregar_config", lambda: {**carregar_config(), "detector_sons": False})
    assert E.detectar(projeto.video, projeto.pasta, avisar=avisos.append) is None
    assert len(avisos) == 3 and "não tem som" in avisos[0] and "desligado" in avisos[2]


def test_cancelar_para_e_nao_guarda_pela_metade(projeto):
    with pytest.raises(Cancelado):
        E.detectar(projeto.video, projeto.pasta, cancelar=lambda: True)
    assert not (projeto.pasta / "analise" / "eventos_leitura.json").exists()


def test_modelo_baixado_e_conferido_antes_de_usar(tmp_path, monkeypatch):
    conteudo = {E.ARQ_MODELO: b"o modelo", E.ARQ_CLASSES: b"index,mid,display_name\n"}
    pacote = tmp_path / "pacote.tar.bz2"
    with tarfile.open(pacote, "w:bz2") as t:
        for nome, dados in {**conteudo, "nao_precisa.bin": b"123"}.items():
            info = tarfile.TarInfo(f"{E.NOME_MODELO}/{nome}")
            info.size = len(dados)
            t.addfile(info, io.BytesIO(dados))
    from shorts import falantes

    baixou = []
    monkeypatch.setattr(falantes, "abrir_url", lambda url, tempo: baixou.append(url) or open(pacote, "rb"))
    pasta = tmp_path / "modelos" / "sons"
    monkeypatch.setattr(E, "PASTA_MODELO", pasta)
    with pytest.raises(RuntimeError, match="diferente do esperado"):  # o sha256 nao bate: nao instala
        E._garantir_modelo()
    assert list(pasta.iterdir()) == []
    monkeypatch.setattr(E, "SHA_PACOTE", E._sha256(pacote))
    for nome, dados in conteudo.items():
        (tmp_path / nome).write_bytes(dados)
    monkeypatch.setattr(E, "SHA_ARQUIVOS", {n: E._sha256(tmp_path / n) for n in conteudo})
    assert E._garantir_modelo() == pasta and sorted(p.name for p in pasta.iterdir()) == sorted(conteudo)
    E._garantir_modelo()
    assert len(baixou) == 2 and baixou[0] == E.URL_MODELO  # ja estava la: nao baixou de novo
    (pasta / E.ARQ_MODELO).write_bytes(b"estragou")  # antivirus, disco cheio...: baixa de novo sozinho
    E._garantir_modelo()
    assert len(baixou) == 3 and (pasta / E.ARQ_MODELO).read_bytes() == b"o modelo"


# --------------------------------------------------------------------------- o medidor (testes/medir_eventos.py)


def test_gabarito_do_dono_contra_o_que_o_detector_achou(tmp_path):
    import medir_eventos as M

    arq = tmp_path / "marcas.txt"
    arq.write_text("# marquei ouvindo\n01:00;risada\n00:02:00;risada  # aquela alta\n30.5;grito\n\n", encoding="utf-8")
    gabarito = M.ler_gabarito(arq)
    assert gabarito == [(30.5, "grito"), (60.0, "risada"), (120.0, "risada")]
    # 58 e 64 s: a mesma risada comprida, em dois pedacos (a marca do dono e so o comeco dela)
    eventos = [{"tipo": "risada", "inicio": a, "fim": a + 2, "forca": 1} for a in (58.0, 64.0, 200.0, 500.0)]
    r = M.comparar(eventos, gabarito, folga=2, de=0, ate=300)
    assert r["risada"] == {"marcas": 2, "achou": 1, "perdeu": [120.0], "falsos": [200.0]}  # 500 s fica fora do pedaco
    assert r["grito"]["perdeu"] == [30.5]
    arq.write_text("01:00;rizada\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="linha 1"):
        M.ler_gabarito(arq)


# --------------------------------------------------------------------------- dentro da analise da live


def test_analise_chama_o_detector_e_mostra_o_andamento(monkeypatch, tmp_path, capsys):
    from test_1_19_3 import _analise_falsa

    analisar, rodou = _analise_falsa(monkeypatch, tmp_path)
    chamou = []

    def detectar(video, pasta, cancelar, avisar, progresso):
        chamou.append((video.name, pasta))
        progresso(0.5)
        return {"eventos": []}

    monkeypatch.setattr(E, "detectar", detectar)
    r = analisar.analisar_longo(tmp_path)
    assert chamou == [("live.mp4", tmp_path)] and "sons" in r["tempos"] and r["avisos"] == r["avisos"][:1]
    linhas = [x for x in capsys.readouterr().out.splitlines() if x.startswith("[2/8] Som, imagem e miniaturas")]
    assert linhas and "total" in linhas[0]  # a mesma linha do grupo, com a % do total
    monkeypatch.setattr(analisar, "carregar_config", lambda: {**carregar_config(), "detector_sons": False})
    assert "sons" not in analisar.analisar_longo(tmp_path)["tempos"] and len(chamou) == 1


@pytest.mark.parametrize("erro", [RuntimeError("quebrou"), SystemExit(1), MemoryError()])
def test_detector_com_erro_nao_derruba_a_analise(monkeypatch, tmp_path, erro):
    from test_1_19_3 import _analise_falsa

    analisar, rodou = _analise_falsa(monkeypatch, tmp_path)

    def quebra(*a):
        raise erro

    monkeypatch.setattr(E, "detectar", quebra)
    r = analisar.analisar_longo(tmp_path)
    assert "sugestoes" in r and any("risadas e gritos" in a for a in r["avisos"])
    assert {"cenas", "fala", "melhores"} <= {nome for nome, _ in rodou}  # as etapas seguintes rodaram


def test_cancelar_no_detector_cancela_a_analise(monkeypatch, tmp_path):
    from test_1_19_3 import _analise_falsa

    analisar, _ = _analise_falsa(monkeypatch, tmp_path)

    def cancelado(*a):
        raise Cancelado()

    monkeypatch.setattr(E, "detectar", cancelado)
    with pytest.raises(Cancelado):
        analisar.analisar_longo(tmp_path)


# --------------------------------------------------------------------------- com o modelo de verdade


@pytest.mark.lento
def test_faixas_separadas_com_o_ffmpeg_de_verdade(tmp_path):
    """Um .mkv com 3 faixas (mistura, microfone, jogo): o ffmpeg entrega as faixas certas, sem trocar a ordem."""
    import subprocess

    from nucleo.video import achar_programa

    voz = som_com(40, *[(t, t + 2, VOZ) for t in range(0, 40, 4)], fundo=0.0)
    jogo = som_com(40, fundo=JOGO)
    partes = {"mistura": np.where(voz > 0, voz, jogo), "microfone": voz, "jogo": jogo}
    for nome, som in partes.items():
        with wave.open(str(tmp_path / f"{nome}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(E.TAXA)
            w.writeframes(cru(som))
    video = tmp_path / "live.mkv"
    entradas = [x for nome in partes for x in ("-i", str(tmp_path / f"{nome}.wav"))]
    subprocess.run([achar_programa("ffmpeg"), "-v", "error", *entradas, "-map", "0", "-map", "1", "-map", "2", "-c:a",
                    "pcm_s16le", str(video)], check=True)  # fmt: skip
    assert E._faixas_de_som(video) == (3, 40.0)

    class Atento(ModeloFalso):  # como o de verdade: ouve a voz mesmo que ela so ocupe um pedaco da janela
        def ouvir(self, audio):
            return np.minimum(1, super().ouvir(audio) * 20)

    assert E.faixa_do_microfone(video, Atento()) == 1
    lido = []
    E._ler_som(video, 1, lido.append)
    som = np.frombuffer(b"".join(lido), "<i2").reshape(-1, 2) / 32768
    assert abs(len(som) / E.TAXA - 40) < 0.2
    assert np.allclose(som[5000:300_000, 0], partes["mistura"][5000:300_000], atol=0.01)
    assert np.allclose(som[5000:300_000, 1], partes["microfone"][5000:300_000], atol=0.01)
    lido.clear()
    E._ler_som(video, None, lido.append)
    assert abs(len(b"".join(lido)) / 2 / E.TAXA - 40) < 0.2


@pytest.mark.lento
def test_modelo_de_verdade_acha_a_risada_da_amostra(tmp_path, monkeypatch):
    """O pacote do modelo traz 13 sons de amostra: o 4 tem gente rindo e falando; os outros nao tem risada.
    Sem internet o teste e pulado. SONS_PACOTE=<pacote .tar.bz2 ja baixado> usa ele em vez de baixar."""
    from shorts import falantes

    pacote = Path(os.environ.get("SONS_PACOTE") or tmp_path / "pacote.tar.bz2")
    if not pacote.exists():
        try:
            falantes._baixar(E.URL_MODELO, pacote)
        except OSError as e:  # URLError, tempo esgotado e conexao caida sao OSError
            pytest.skip(f"sem internet para baixar o modelo de sons: {e}")
    monkeypatch.setattr(falantes, "_baixar", lambda url, destino: destino.write_bytes(pacote.read_bytes()))
    monkeypatch.setattr(E, "PASTA_MODELO", tmp_path / "sons")
    with tarfile.open(pacote) as t:
        amostras = [m for m in t.getmembers() if "/test_wavs/" in m.name and m.name.endswith(".wav")]
        t.extractall(tmp_path, amostras, filter="data")
    # uma "live": os 13 sons em fila, com 3 s de silencio entre eles
    fila, onde, t0 = [], {}, 0.0
    for k in range(1, 14):
        with wave.open(str(tmp_path / E.NOME_MODELO / "test_wavs" / f"{k}.wav")) as w:
            assert w.getframerate() == E.TAXA and w.getsampwidth() == 2
            som = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, w.getnchannels())[:, 0]
        fila += [som, np.zeros(3 * E.TAXA, "<i2")]
        onde[k] = (t0, t0 + len(som) / E.TAXA)
        t0 += len(som) / E.TAXA + 3
    video = tmp_path / "live.wav"
    with wave.open(str(video), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(E.TAXA)
        w.writeframes(np.concatenate(fila).astype("<i2").tobytes())
    pasta = tmp_path / "proj"
    pasta.mkdir()
    r = E.detectar(video, pasta)
    assert r is not None, "o detector falhou (veja o aviso acima)"
    risadas = E.na_janela(r, 0, t0, "risada")
    assert risadas and all(onde[4][0] - 1 <= e["inicio"] and e["fim"] <= onde[4][1] + 1 for e in risadas)
    assert max(e["forca"] for e in risadas) >= 0.8
    assert len(E.na_janela(r, 0, t0, "silencio")) >= 10  # os 3 s entre um som e outro
