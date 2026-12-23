# O EPISODIO COSTURADO, DE VERDADE (Fase 4, 1.23.0): gera um episodio com o ffmpeg a partir de duas lives inventadas (a de
# hoje e a do episodio anterior) em que cada palavra e um tom diferente e a imagem mostra a hora. Depois mede o video:
# nenhuma palavra cortada, som e imagem na hora que o plano diz (cartao, som que atravessa a emenda, recapitulacao, efeito,
# contador e outro no meio), duracao, capitulos, volume, e que gerar de novo so refaz o pedaco que mudou.
import contextlib
import io
import json
import random
import subprocess
import sys

import numpy as np
import pytest
from testes.test_papeis import bloco, resposta

pytestmark = pytest.mark.lento
TAXA, FPS, DURACAO = 48000, 30, 240
JANELA, PASSO = 1920, 240  # 40 ms de som por medida, a cada 5 ms


def _palavras(duracao: float, sorte: random.Random) -> list:
    out, t = [], 1.0
    while t < duracao - 4:
        for _ in range(sorte.randint(4, 9)):
            d = sorte.uniform(0.2, 0.42)
            out.append((round(t, 3), round(t + d, 3)))
            t += d + sorte.uniform(0.03, 0.08)
        t += sorte.uniform(0.6, 1.6)
    return out


def _tom(k: int) -> int:
    return 300 + 40 * (k % 60)


def _gravar_live(arq, palavras: list, duracao: int, volume: float):
    """A imagem do testsrc2 (com a hora no canto) e, em cada palavra, o tom dela por cima de um chiado de jogo."""
    som = np.random.default_rng(1).normal(0, 0.012, duracao * TAXA)
    borda = int(0.01 * TAXA)
    sobe = 0.5 - 0.5 * np.cos(np.pi * np.arange(borda) / borda)
    for k, (i, f) in enumerate(palavras):
        a, b = int(i * TAXA), int(f * TAXA)
        env = np.ones(b - a)
        env[:borda], env[-borda:] = sobe, sobe[::-1]
        som[a:b] += volume * env * np.sin(2 * np.pi * _tom(k) * np.arange(a, b) / TAXA)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=320x180:r={FPS}:d={duracao}",
                    "-f", "f32le", "-ar", str(TAXA), "-ac", "1", "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-g",
                    "60", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", str(arq)],
                   input=som.astype(np.float32).tobytes(), check=True)  # fmt: skip


def _gravar(arq, dados):
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def _projeto(pasta, video, palavras: list, duracao: int, palavra: str, numero: int):
    falas, atual = [], []
    for k, (i, f) in enumerate(palavras):
        if atual and i - atual[-1]["f"] > 0.45:
            falas.append(atual)
            atual = []
        atual.append({"i": i, "f": f, "p": f" {palavra}{k}"})
    falas.append(atual)
    _gravar(
        pasta / "projeto.json",
        {"video": str(video), "duracao": duracao, "serie": {"nome": "Teste", "episodio": numero}},
    )
    _gravar(pasta / "transcricao.json", {"segmentos": [
        {"inicio": s[0]["i"], "fim": s[-1]["f"], "texto": "".join(w["p"] for w in s), "palavras": s} for s in falas]})  # fmt: skip
    return falas


def _tempo(t: float) -> str:
    return f"00:{int(t) // 60:02d}:{int(t) % 60:02d}"


@pytest.fixture(scope="module")
def gerado(tmp_path_factory):
    from autoedit import eventos
    from autoedit.base import assinatura
    from autoedit.classificar_fala import juntar_respostas
    from nucleo import claude_local
    from nucleo.comum import PASTA_OUTRO, PASTA_SHORTS
    from videos_longos import editar_episodio as ed
    from videos_longos import retomar

    raiz, sorte = tmp_path_factory.mktemp("episodio"), random.Random(4)
    ontem, hoje = _palavras(60, sorte), _palavras(DURACAO, sorte)
    _gravar_live(raiz / "ontem.mp4", ontem, 60, 0.12)  # gravada mais baixo que a de hoje
    _gravar_live(raiz / "hoje.mp4", hoje, DURACAO, 0.25)
    antes, pasta = PASTA_SHORTS / "Costura ep 3", PASTA_SHORTS / "Costura ep 4"
    falas = _projeto(antes, raiz / "ontem.mp4", ontem, 60, "ontem", 3)
    _projeto(pasta, raiz / "hoje.mp4", hoje, DURACAO, "hoje", 4)
    perto = " ".join(f"hoje{k}" for k, (i, _) in enumerate(hoje) if 133.5 < i < 135.5)
    leitura = resposta(
        bloco("b1", 0, 50, "preparacao", lugar="Vila"), bloco("b2", 50, 110, "tempo_morto", lugar="Vila"),
        bloco("b3", 110, 146, lugar="Castelo"), bloco("b4", 146, 210, lugar="Castelo"),
        bloco("b5", 210, 240, "desfecho", ["b1"], lugar="Castelo"),
        introducao={"inicio": 1, "fim": 20}, depende_do_anterior="Ele perdeu a espada.",
        tentativas=[{"o_que": "pular", "quase": 4, "deu_certo": 6,
                     "vezes": [[146, 154], [156, 164], [166, 174], [176, 184], [186, 194], [196, 208]]}],
        efeitos=[{"tempo": 135.0, "tipo": "risada", "prova": perto}])  # fmt: skip
    _gravar(pasta / "analise" / "fala.json", {**juntar_respostas([leitura]), "versao": 2})
    cortes = [(50, 110, "tempo morto"), (120, 128, "repetição"), (155, 162.8, "tentativas"), (165, 172.8, "tentativas"),
              (185, 192.8, "tentativas")]  # fmt: skip
    _gravar(pasta / "edicao.json", {
        "titulo": "O CASTELO | Teste #4", "cortes": [{"inicio": a, "fim": b, "motivo": m} for a, b, m in cortes],
        "capitulos": [{"inicio": 0, "titulo": "A vila"}, {"inicio": 111, "titulo": "O castelo"},
                      {"inicio": 211, "titulo": "O fim"}]})  # fmt: skip
    marcas = [{"tipo": t, "inicio": a, "fim": b, "confianca": 0.9, "forca": 0.9}
              for t, a, b in (("grito", 134.4, 135.2), ("risada", 135.0, 137.5))]  # fmt: skip
    _gravar(pasta / "analise" / eventos.ARQ_EVENTOS,
            {"versao": eventos.VERSAO, "assinatura": assinatura(raiz / "hoje.mp4"), "eventos": marcas})  # fmt: skip
    PASTA_OUTRO.mkdir(parents=True, exist_ok=True)
    outro = PASTA_OUTRO / "outro do episodio costurado.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x4040c0:s=320x180:r={FPS}:d=3", "-f",
                    "lavfi", "-i", "sine=frequency=150:d=3", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt",
                    "yuv420p", "-c:a", "aac", str(outro)], check=True)  # fmt: skip

    pedidos = []

    def claude(pedido, validar, *a, **k):  # duas falas inteiras de ontem, com as palavras exatas
        pedidos.append(pedido)
        longas = [next(s for s in falas if s[0]["i"] > t and s[-1]["f"] - s[0]["i"] > 1.8) for t in (12, 34)]
        r = {"clipes": [{"inicio": _tempo(s[0]["i"]), "fim": _tempo(s[-1]["f"]), "frase": "".join(w["p"] for w in s)}
                        for s in longas]}  # fmt: skip
        assert not validar(r), validar(r)
        return r

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(claude_local, "disponivel", lambda: True)
        mp.setattr(claude_local, "pedir_json", claude)
        mp.setattr(retomar, "_pouco_disco", lambda *a: False)
        mp.setattr(ed, "CFG", {**ed.CFG, "episodio_preset": "ultrafast", "episodio_cartao_cada_min": 0})

        def gerar() -> str:
            mp.setattr(sys, "argv", ["editar_episodio.py", str(pasta)])
            with contextlib.redirect_stdout(io.StringIO()) as saida:
                ed.main()
            return saida.getvalue()

        texto = gerar()
        with contextlib.redirect_stdout(io.StringIO()):
            ctx = ed.com_costura(ed.preparar(pasta, "episodio"))
            partes = ed.partes_do_episodio(ctx)
        yield {"pasta": pasta, "ctx": ctx, "partes": partes, "texto": texto, "gerar": gerar, "pedidos": pedidos,
               "palavras": {"hoje": hoje, "ontem": ontem}, "live": raiz / "hoje.mp4",
               "video": next((pasta / "episodio").glob("*.mp4"))}  # fmt: skip
    import shutil

    outro.unlink()
    for p in (antes, pasta):
        shutil.rmtree(p, ignore_errors=True)


def _linha_do_tempo(g: dict) -> list:
    """[(inicio, fim, pedaco)] de cada pedaco no video final, em segundos."""
    out, quadros = [], 0
    for p in g["partes"]:
        n = round(p[1] / p[4])
        out.append((quadros / FPS, (quadros + n) / FPS, p))
        quadros += n
    return out


def _esperadas(g: dict) -> list:
    """Cada palavra que tem que tocar: (tempo no video, numero, segundos que tocam, de onde, parte dela que ficou)."""
    out = []

    def soma(quais, t_live, seg, t_video, de_onde):
        for k, (i, f) in enumerate(g["palavras"][quais]):
            a, b = max(i, t_live), min(f, t_live + seg)
            if b - a > 0.01:
                out.append((t_video + a - t_live, k, b - a, de_onde, (b - a) / (f - i)))

    cenas = []  # [quadro na live, quantos quadros, tempo no video]: pedacos do mesmo trecho, colados, viram um so
    for a, b, p in _linha_do_tempo(g):
        extra = p[7] if len(p) > 7 else {}
        if extra.get("tipo") == "recap":
            soma("ontem", extra["de"], b - a, a, "recapitulacao")
        elif extra.get("tipo") != "cartao" and cenas and p[5] and sum(cenas[-1][:2]) == p[0]:
            cenas[-1][1] += p[1]
        elif extra.get("tipo") != "cartao":
            cenas.append([p[0], p[1], a])
        if extra.get("antes"):
            soma("hoje", *extra["antes"], a, "som de antes")
        if extra.get("depois"):
            soma("hoje", *extra["depois"], b - extra["depois"][1], "som de depois")
    for q, n, a in cenas:
        soma("hoje", q / FPS, n / FPS, a, "cena")
    return sorted(out)


def test_o_plano_tem_de_tudo(gerado):
    """Sem isto, os outros testes podiam passar com um episodio que nao costurou nada."""
    plano = gerado["ctx"]["plano"]
    assert plano["recap"] and len(plano["recap"]["clipes"]) == 2 and plano["cartoes"] and plano["contadores"]
    assert {e["tipo"] for e in plano["emendas"].values()} & {"l", "j"} and plano["efeitos"] and gerado["ctx"]["outro"]
    assert "Ele perdeu a espada." in gerado["pedidos"][0] and "ontem" in gerado["pedidos"][0]


def test_a_revisao_mostra_o_plano_que_foi_gerado(gerado):
    """A tela "Revisar o episodio" e a geracao tem que dizer a mesma coisa: os mesmos trechos, cartoes, falas e efeitos."""
    from videos_longos import editar_episodio as ed
    from videos_longos import revisao_episodio as rev

    ctx, plano = rev.contexto(gerado["pasta"], cfg=ed.CFG), gerado["ctx"]["plano"]
    for campo in ("trechos", "velocidades", "cartoes", "contadores", "inseridos"):
        assert ctx["plano"][campo] == plano[campo], campo
    assert {k: e["tipo"] for k, e in ctx["plano"]["emendas"].items()} == {
        k: e["tipo"] for k, e in plano["emendas"].items()
    }
    assert [(c["a"], c["b"]) for c in ctx["plano"]["recap"]["clipes"]] == [
        (c["a"], c["b"]) for c in plano["recap"]["clipes"]
    ]
    d = rev.mostrar(ctx)
    assert d["duracao"] == pytest.approx(plano["dur_final"], abs=0.1) and not d["podem"]
    assert d["recapitulacao"]["montada"] and d["recapitulacao"]["no_video"] and len(d["recapitulacao"]["clipes"]) == 2
    assert [e["tempo"] for e in d["efeitos"] if e["ligado"]] == [e["tempo"] for e in plano["efeitos"]]
    # quem gera sem abrir a tela ve o mesmo total, antes de comecar
    antes, _, _ = gerado["texto"].partition("[1/")
    assert f"Conversas que saem deste episódio: {len(d['saem'])} (" in antes and d["saem_s"] > 5
    assert len(gerado["pedidos"]) == 1  # a segunda leitura do plano usou a recapitulacao guardada
    assert "[ERRO]" not in gerado["texto"]


def test_cada_palavra_toca_inteira_e_na_hora_certa(gerado):
    cru = subprocess.run(["ffmpeg", "-v", "error", "-i", str(gerado["video"]), "-map", "0:a:0", "-ac", "1", "-ar",
                          str(TAXA), "-f", "f32le", "-"], capture_output=True, check=True).stdout  # fmt: skip
    som = np.concatenate([np.zeros(JANELA // 2), np.frombuffer(cru, np.float32), np.zeros(JANELA)])
    peso = np.hanning(JANELA + 1)[:-1]
    tons = [_tom(k) * JANELA // TAXA for k in range(60)]
    volta = np.lib.stride_tricks.sliding_window_view(som, JANELA)[::PASSO]
    forca = np.concatenate([np.abs(np.fft.rfft(volta[a : a + 2000] * peso, axis=1)[:, tons])
                            for a in range(0, len(volta), 2000)])  # fmt: skip
    quando, esperadas = TAXA / PASSO, _esperadas(gerado)
    cenas = [e for e in esperadas if e[3] == "cena"]
    normal = float(np.median([forca[int((t + d / 2) * quando), k % 60] for t, k, d, _, _ in cenas]))
    ruins = []
    for n, (t, k, d, de_onde, ficou) in enumerate(esperadas):
        a = max(0, int((t - 0.1) * quando))
        faixa = forca[a : int((t + d + 0.1) * quando), k % 60]
        forte = np.where(faixa > 0.5 * faixa.max())[0]
        tocou = (forte[-1] - forte[0] + 1) / quando
        # o som que atravessa a emenda vai sumindo (ou aparecendo), entao pode ser mais fraco
        minimo = 0.25 if de_onde.startswith("som") else 0.4 if de_onde == "recapitulacao" else 0.5
        atraso = (a + forte[0]) / quando - t
        comeca_frase = n == 0 or t - esperadas[n - 1][0] - esperadas[n - 1][2] > 0.15
        if ficou < 0.97 or tocou < 0.85 * d or faixa.max() < minimo * normal or comeca_frase and abs(atraso) > 0.04:
            ruins.append((round(t, 2), de_onde, k, f"ficou {ficou:.0%}", f"tocou {tocou:.2f} de {d:.2f}",
                          f"volume {faixa.max() / normal:.2f}", f"atraso {atraso * 1000:.0f} ms"))  # fmt: skip
    assert len(cenas) > 250 and sum(e[3] == "recapitulacao" for e in esperadas) >= 10
    assert not ruins, f"{len(ruins)} de {len(esperadas)}: {ruins[:8]}"


def _canto(video):
    """O canto com a hora de cada quadro."""
    cru = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", "crop=100:32:0:0,format=gray", "-f",
                          "rawvideo", "-"], capture_output=True, check=True).stdout  # fmt: skip
    return np.frombuffer(cru, np.uint8).reshape(-1, 32, 100).astype(np.int16)


def test_trecho_acelerado_mostra_o_quadro_certo(gerado, tmp_path):
    """Acelerar com setpts deixava a imagem 2 quadros atrasada em relacao ao som ate o fim do trecho."""
    from videos_longos import editar_episodio as ed

    video, fps, base = gerado["ctx"]["video"], gerado["ctx"]["fps"], tmp_path / "parte"
    live, parte = _canto(gerado["live"]), (600, 300, 0.0, 0.0, 2.0, False, False, {"textos": [[0.0, 1.0, "contexto", "oi"]]})
    for com_texto in (False, True):
        if com_texto:
            assert ed.render_costurado("ffmpeg", video, parte, fps, base, "x264", None, gerado["ctx"]["cena"]) == 0
        else:
            assert ed.render_parte("ffmpeg", video, 600, 300, fps, base, "x264", vel=2.0) == 0
        saiu = _canto(base.with_suffix(".mp4"))
        longe = [int(np.argmin([np.abs(saiu[q] - live[600 + 2 * q + s]).mean() for s in range(-5, 6)])) - 5
                 for q in range(40, 140, 5)]  # fmt: skip
        assert len(saiu) == 150 and max(abs(x) for x in longe) <= 1, longe  # 1 quadro da live = meio quadro do video, em 2x


def test_a_imagem_de_cada_quadro_e_a_que_o_plano_diz(gerado):
    """Compara o canto com a hora: o quadro do video tem que ser mais parecido com o da live naquele instante do que com os
    vizinhos (1 ou 2 quadros antes ou depois)."""
    saiu, live, fora, vistos = _canto(gerado["video"]), _canto(gerado["live"]), [], 0
    for a, b, p in _linha_do_tempo(gerado):
        extra = p[7] if len(p) > 7 else {}
        if extra.get("tipo") or extra.get("fx") or extra.get("textos"):
            continue  # cartao, recapitulacao e texto por cima do canto: medidos pelo som
        for q in range(round(a * FPS) + 8, round(b * FPS) - 8, 5):
            if q >= len(saiu) - 45:  # a transicao para o outro
                break
            onde = p[0] + q - round(a * FPS)
            dif = [np.abs(saiu[q] - live[onde + s]).mean() for s in (-2, -1, 0, 1, 2)]
            vistos += 1
            if int(np.argmin(dif)) != 2:
                fora.append((round(q / FPS, 2), int(np.argmin(dif)) - 2))
    assert vistos > 400 and not fora, fora[:10]


def test_duracao_capitulos_e_volume(gerado):
    from videos_longos import mixagem_longo

    video, linha, plano = gerado["video"], _linha_do_tempo(gerado), gerado["ctx"]["plano"]
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration:chapter=start_time",
                        "-show_entries", "chapter_tags=title", "-of", "json", str(video)], capture_output=True, check=True)  # fmt: skip
    dados = json.loads(r.stdout)
    duracoes = {
        s["codec_type"]: float(s["duration"]) for s in dados["streams"] if s["codec_type"] in ("video", "audio")
    }
    total = plano["dur_final"] + gerado["ctx"]["dur_outro"]
    # a duracao que as telas e os capitulos usam e a que saiu (o ultimo quadro pode ficar parado para a palavra acabar)
    assert abs(linha[-1][1] - plano["dur_final"]) < 0.05 and total - 0.1 <= duracoes["video"] <= total + 1.0
    assert abs(duracoes["video"] - duracoes["audio"]) < 0.06
    capitulos = {c["tags"]["title"]: float(c["start_time"]) for c in dados["chapters"]}
    assert list(capitulos) == ["A vila", "O castelo", "O fim"] and capitulos["A vila"] == 0
    for nome, na_live in (("O castelo", 111), ("O fim", 211)):
        a, p = next(
            (a, p) for a, b, p in linha if len(p) < 8 or not p[7].get("tipo") if p[0] <= na_live * FPS < p[0] + p[1]
        )
        assert abs(capitulos[nome] - (a + na_live - p[0] / FPS)) < 0.1, nome
    medida = mixagem_longo.medir("ffmpeg", ["-i", str(video)])
    assert -15 <= medida["i"] <= -13 and medida["tp"] <= -1, medida


def test_gerar_de_novo_so_refaz_o_que_mudou(gerado):
    import re

    def aproveitados(texto):
        achou = re.search(r"(?:Aproveitando|onde parou:) (\d+)", texto)
        return int(achou.group(1)) if achou else 0

    total = len(gerado["partes"])
    assert aproveitados(gerado["texto"]) == 0 and aproveitados(gerado["gerar"]()) == total  # nada mudou
    edicao = json.loads((gerado["pasta"] / "edicao.json").read_text(encoding="utf-8"))
    cartao = next(iter(gerado["ctx"]["plano"]["cartoes"].values()))
    edicao["costura"] = {"cartoes": [{"tempo": cartao["tempo"], "texto": "Um pulo no tempo", "ativo": True}]}
    _gravar(gerado["pasta"] / "edicao.json", edicao)
    # refaz o cartao (o texto novo pode deixar ele mais curto), no maximo os dois vizinhos dele, e o pedaco do outro
    assert total - 4 <= aproveitados(gerado["gerar"]()) <= total - 2
    # outro arquivo com o mesmo nome no lugar do outro: so o fim e refeito (antes valia o pedaco guardado, com o outro velho)
    outro = gerado["ctx"]["outro"][0]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x40c040:s=320x180:r={FPS}:d=3", "-c:v",
                    "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(outro)], check=True)  # fmt: skip
    assert aproveitados(gerado["gerar"]()) == total - 1
    fim = subprocess.run(["ffmpeg", "-v", "error", "-sseof", "-1", "-i", str(gerado["video"]), "-frames:v", "1", "-vf",
                          "scale=1:1,format=rgb24", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout  # fmt: skip
    assert fim[1] > 150 > max(fim[0], fim[2]), list(fim)  # verde
