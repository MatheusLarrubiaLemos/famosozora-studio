# Nenhuma palavra cortada, nenhuma cena repetida e nada de zona proibida nos melhores momentos (serie e retrospectiva).
# Vem da revisao adversaria da 1.21.0: cada teste aqui e um defeito que aparecia de verdade no video pronto.
# Os rapidos fazem a conta das bordas e das emendas com fala inventada. Os lentos montam um video em que cada PALAVRA e um
# tom com frequencia propria e medem, no arquivo final, quais tocaram e por quanto tempo.
import json
import random
import re
import shutil
import subprocess
from bisect import bisect_left
from fractions import Fraction
from pathlib import Path

import pytest

FPS = Fraction(30)


def fala(ini, fim, passo=0.4, dur=0.3) -> list:
    """Palavras de 'dur' s a cada 'passo' s, sem pausa que sirva de borda."""
    out, t = [], ini
    while t + dur <= fim + 1e-9:
        out.append((round(t, 3), round(t + dur, 3)))
        t += passo
    return out


def conversa(sorte, dur, pausa) -> list:
    """Frases de 3 a 9 palavras com pausas em volta de 'pausa' segundos."""
    out, t = [], 1.0
    while t < dur - 5:
        for _ in range(sorte.randint(3, 9)):
            d = sorte.uniform(0.15, 0.5)
            out.append((round(t, 3), round(t + d, 3)))
            t += d + sorte.uniform(0.01, 0.1)
        t += sorte.expovariate(1 / pausa) + 0.15
    return out


def no_meio(t, palavras) -> bool:
    k = bisect_left(palavras, (t, 0.0))
    return any(i + 0.02 < t < f - 0.02 for i, f in palavras[max(0, k - 3) : k + 1])


# ------------------------------------------------------------------ as bordas dos momentos
def test_vizinhos_nunca_repetem_a_mesma_cena():
    """Fala corrida, com uma pausa de verdade a cada 14 s: cada borda andava ate 8 s e uma cruzava com a outra."""
    from autoedit import momentos_v2 as mv

    palavras = [w for a in (1.0, 15.1, 29.2, 43.3) for w in fala(a, a + 13.2)]
    ms = [{"inicio": 4.0, "pico": 12.0, "fim": 21.0}, {"inicio": 21.3, "pico": 30.0, "fim": 37.0}]
    a, b = mv.nas_fronteiras(ms, palavras, 60.0)
    assert a["fim"] <= b["inicio"] and abs(a["fim"] - 21.15) < 1.2  # perto de onde eles se encontravam
    assert not no_meio(a["fim"], palavras) and not no_meio(b["inicio"], palavras)
    sorte = random.Random(3)
    for _ in range(60):
        palavras, t, ms = conversa(sorte, 900, 0.8), 5.0, []
        while t < 850:
            fim = t + sorte.uniform(13, 60)
            ms.append({"inicio": t, "pico": t + 5, "fim": fim})
            t = fim + sorte.uniform(0, 3)
        novos = mv.nas_fronteiras(ms, palavras, 900.0)
        assert all(x["fim"] <= y["inicio"] for x, y in zip(novos, novos[1:]))
        assert not [m for m in novos if no_meio(m["inicio"], palavras) or no_meio(m["fim"], palavras)]
        assert all(m["inicio"] <= m["pico"] <= m["fim"] for m in novos)


def test_borda_que_recua_da_zona_nao_corta_palavra():
    from autoedit import momentos_v2 as mv

    palavras = fala(2, 40) + fala(40.2, 58)
    ms = [{"inicio": 22.0, "pico": 30.0, "fim": 42.0}]
    m = mv.fora_das_zonas(ms, [{"inicio": 40.2, "fim": 60, "tipo": "despedida"}], {}, palavras)[0]
    assert 38.5 < m["fim"] <= 39.7 and not no_meio(m["fim"], palavras) and m["inicio"] == 22.0
    ms = [{"inicio": 26.0, "pico": 40.0, "fim": 55.0}]
    m = mv.fora_das_zonas(ms, [{"inicio": 20, "fim": 27.6, "tipo": "papo"}], {}, palavras)[0]
    assert 28.1 <= m["inicio"] < 29 and not no_meio(m["inicio"], palavras) and m["fim"] == 55.0


def test_versao_melhores_do_episodio_tambem_respeita_as_zonas(tmp_path):
    """O mesmo no episodio: a borda andava ate 8 s atras de uma pausa DEPOIS de conferir as zonas."""
    from autoedit import versoes
    from nucleo.comum import gravar_json
    from videos_longos import pedido_edicao as pe

    palavras = fala(2, 58)  # sem nenhuma pausa: a borda iria longe
    gravar_json(tmp_path / "transcricao.json", {"segmentos": [
        {"inicio": 2, "fim": 58, "texto": "", "palavras": [{"i": i, "f": f, "p": "x"} for i, f in palavras]}]})  # fmt: skip
    zonas = [{"inicio": 0, "fim": 12.1, "tipo": "intro"}, {"inicio": 40.2, "fim": 60, "tipo": "despedida"}]
    ((a, b),) = versoes._nas_fronteiras(tmp_path, [(13.0, 39.9)], 60.0, zonas)
    assert a >= 12.1 and b <= 40.2 and b - a > 25 and not no_meio(a, palavras) and not no_meio(b, palavras)
    fora = [{"inicio": 0, "fim": a, "acao": "cortar", "motivo": "fora_melhores", "origem": "auto"},
            {"inicio": b, "fim": 60, "acao": "cortar", "motivo": "fora_melhores", "origem": "auto"}]  # fmt: skip
    saem = pe._melhores_nas_fronteiras({"trechos": fora}, palavras, 60.0)["trechos"]
    assert (saem[0]["fim"], saem[1]["inicio"]) == (a, b)  # o render nao anda com elas de novo
    fora[0]["fim"] = 20.1  # edicao antiga, com a borda no meio de uma palavra: ai sim ela anda
    assert not no_meio(pe._melhores_nas_fronteiras({"trechos": fora}, palavras, 60.0)["trechos"][0]["fim"], palavras)


def test_montagem_das_tentativas_corta_na_ponta_da_palavra():
    from videos_longos import imagem_melhores as im

    palavras = fala(2, 58, 0.45, 0.33)
    m = {"tipo": "tentativas", "tentativas": [[6, 12], [13, 20], [21, 28], [29, 36], [37, 44]]}
    pedacos = im.tentativas(m, 4.0, 50.0, palavras)
    assert [c for _a, _b, c in pedacos] == [None, 2, 3, 4, 5]
    assert not [t for a, b, _ in pedacos for t in (a, b) if t not in (4.0, 50.0) and no_meio(t, palavras)]
    assert all(x[1] <= y[0] for x, y in zip(pedacos, pedacos[1:])) and all(1.1 <= b - a <= 2 for a, b, _ in pedacos[1:-1])
    assert len(im.tentativas(m, 4.0, 50.0)) == 5  # sem transcricao, como antes


# ------------------------------------------------------------------ as emendas
def plano(ms, palavras, zonas=(), outro=None, fps=FPS, cfg=None, **mais):
    from videos_longos import render_melhores as r
    from videos_longos import transicoes as tr

    rot = {"candidatos": [{"id": f"m{k}", "ep": 1, **m} for k, m in enumerate(ms)], "ordem": [f"m{k}" for k in range(len(ms))],
           "efeitos": [], "blocos": [{"ep": 1, "cartela": "EP 1"}], **mais}  # fmt: skip
    fonte = {1: {"video": "a.mp4", "fim_util": 900.0, "zonas": list(zonas)}}
    sinais = {1: {"palavras": palavras, "volume": [1.0] * 9000, "passo": 0.1}}
    return r.planejar(rot, fonte, tr.identidade({}, {}), cfg or {}, sinais, outro=outro, fps=fps)


def test_emenda_nunca_comeca_uma_palavra_que_nao_termina():
    """O respiro depois do momento (0,7 s) e o som que passa por cima do proximo (0,3 s) entravam na frase seguinte."""
    from autoedit import momentos_v2 as mv

    sorte, emendas, folgadas = random.Random(7), 0, 0
    for pausa in (0.4, 0.8, 1.8):
        for _ in range(40):
            palavras, t, ms = conversa(sorte, 900, pausa), 5.0, []
            while t < 800:
                ms.append({"inicio": t, "pico": t + 5, "fim": t + sorte.uniform(13, 40)})
                t = ms[-1]["fim"] + sorte.uniform(0, 60)
            ms = mv.nas_fronteiras(ms, palavras, 900.0)
            for p in plano(ms, palavras):
                if p["tipo"] != "emenda":
                    continue
                emendas += 1
                acaba = ms[int(p["id_a"][1:])]["fim"]
                proxima = next((i for i, _f in palavras[bisect_left(palavras, (acaba, 0.0)) :]), 1e9)
                fim_do_som = p["a"] + p["j"] + p["meio"] + p["lcut"]
                # longe da proxima palavra (ou, com as palavras coladas, onde o momento ja acabava; meio quadro de folga)
                assert proxima - fim_do_som >= min(0.05, proxima - acaba) - 0.0171
                folgadas += p["lcut"] == 0.3
    assert emendas > 1500 and folgadas > emendas / 3  # onde ha espaco, o som continua passando por cima


def test_som_da_zona_proibida_nao_passa_na_emenda():
    ms = [{"inicio": 5, "pico": 10, "fim": 20.0}, {"inicio": 30, "pico": 35, "fim": 45}]
    e = next(p for p in plano(ms, [], [{"inicio": 20.5, "fim": 29, "tipo": "papo"}]) if p["tipo"] == "emenda")
    assert e["a"] + e["j"] + e["meio"] + e["lcut"] <= 20.45 + 0.02 and e["lcut"] == 0.3
    e = next(p for p in plano(ms, [], [{"inicio": 20.06, "fim": 29, "tipo": "papo"}]) if p["tipo"] == "emenda")
    assert e["lcut"] == 0.0  # sem espaco: corte seco


def test_momentos_colados_continuam_sem_repetir_nem_pular():
    ms = [{"inicio": 5, "pico": 10, "fim": 20.0}, {"inicio": 20.0, "pico": 35, "fim": 45}]
    pecas = plano(ms, [])
    e = next(p for p in pecas if p["tipo"] == "emenda")
    assert abs(e["a"] + e["j"] - 20.0) < 0.02 and e["b"] == 20.0 and e["lcut"] == 0.0
    # roteiro antigo, com os dois se cruzando: o primeiro para onde o segundo comeca
    ms = [{"inicio": 5, "pico": 10, "fim": 28.0}, {"inicio": 20.0, "pico": 35, "fim": 45}]
    e = next(p for p in plano(ms, []) if p["tipo"] == "emenda")
    assert abs(e["a"] + e["j"] - 20.0) < 0.02 and e["b"] == 20.0


@pytest.mark.parametrize("fps", [Fraction(30), Fraction(60), Fraction(30000, 1001)])
def test_cada_peca_comeca_onde_a_outra_parou(fps):
    """O trecho e cortado em quadros inteiros: sem levar isso em conta, faltavam ate 16 ms de som em cada juncao."""
    ms = [{"inicio": 5.0137, "pico": 10, "fim": 20.111}, {"inicio": 30.017, "pico": 35, "fim": 45.123},
          {"inicio": 60.5, "pico": 65, "fim": 80.777}]  # fmt: skip
    pecas = plano(ms, [], fps=fps, outro={"video": "o.mp4", "duracao": 5.0, "tem_audio": True})
    for x, y in zip(pecas, pecas[1:]):
        if x["tipo"] == "trecho" and y["tipo"] in ("emenda", "final"):
            assert abs((x["b"] - x["a"]) * fps - round((x["b"] - x["a"]) * fps)) < 1e-3
            assert abs(x["b"] - y["a"]) < 2e-6 and not x["fade_out"]
        if x["tipo"] == "emenda":
            assert abs(x["b"] + x["j"] - y["a"]) < 2e-6 and abs(x["j"] * fps - round(x["j"] * fps)) < 1e-3


def test_o_outro_so_entra_depois_da_ultima_palavra():
    palavras = fala(5, 40, 0.45, 0.33)  # a ultima acaba em 39.98
    ultimo = palavras[-1][1]
    outro = {"video": "o.mp4", "duracao": 5.0, "tem_audio": True}
    f = plano([{"inicio": 10, "pico": 20, "fim": round(ultimo + 0.06, 3)}], palavras, outro=outro)[-1]
    assert f["tipo"] == "final" and ultimo <= f["a"] <= ultimo + 0.08 and f["livre"] == f["j"] == 0.6
    # logo depois comeca a despedida: a imagem dela nao aparece, o ultimo quadro fica parado
    zona = [{"inicio": round(ultimo + 0.2, 3), "fim": 60, "tipo": "despedida"}]
    f = plano([{"inicio": 10, "pico": 20, "fim": round(ultimo + 0.06, 3)}], palavras, zona, outro)[-1]
    assert f["a"] + f["livre"] <= ultimo + 0.2 and f["j"] == 0.6
    # sobra silencio no fim do momento: a transicao cabe dentro dele, como sempre
    f = plano([{"inicio": 10, "pico": 20, "fim": round(ultimo + 3, 3)}], palavras, outro=outro)[-1]
    assert abs(f["a"] - (ultimo + 3 - 0.6)) < 0.02


def test_zonas_da_triagem_valem_no_render_e_na_revisao(tmp_path):
    """Live que ja estava transcrita: o que o Claude mandou nao usar na triagem do ano se perdia."""
    from autoedit import zonas as zn
    from nucleo.comum import gravar_json

    (tmp_path / "analise").mkdir()
    gravar_json(tmp_path / "transcricao.json", {"segmentos": []})
    assert zn.da_fonte(tmp_path) == []
    zn.calcular(tmp_path, 600.0, {}, [{"inicio": 500, "fim": 600, "tipo": "despedida"}], arquivo=zn.ARQUIVO_JANELAS)
    assert zn.guardadas(tmp_path) == []  # as da analise da propria live ficam como estavam
    zn.calcular(tmp_path, 600.0, {}, [{"inicio": 0, "fim": 20, "tipo": "intro"}])
    assert [(z["inicio"], z["tipo"]) for z in zn.da_fonte(tmp_path)] == [(0.0, "intro"), (500.0, "despedida")]


def test_toda_mistura_de_som_passa_pela_funcao_que_nao_perde_o_fim():
    """O amix solto perdia 0,1 s do fim. So a mixagem do video longo usa ele direto: la nao tem imagem no comando."""
    app = Path(__file__).resolve().parent.parent / "app"
    soltos = [a.relative_to(app).as_posix() for a in app.rglob("*.py") if "amix=" in a.read_text(encoding="utf-8")]
    assert sorted(soltos) == ["nucleo/video.py", "videos_longos/mixagem_longo.py"]


# ================================================================== lentos: medindo no video pronto
TAXA = 48000


def _ffmpeg(*args, entrada=None) -> bytes:
    prog = shutil.which("ffmpeg")
    if not prog:
        pytest.skip("ffmpeg nao encontrado")
    r = subprocess.run([prog, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *map(str, args)], capture_output=True)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-1500:]
    return r.stdout


def _tom(k: int) -> int:
    return 600 + 75 * k


def _video(arq: Path, dur: float, palavras: list, vermelho=(), atraso=0.0) -> Path:
    """Um video de verdade: verde, vermelho nos pedacos pedidos; a palavra k toca o tom k no tempo exato dela."""
    import numpy as np

    arq.parent.mkdir(parents=True, exist_ok=True)
    som = np.zeros(int(dur * TAXA))
    borda = int(0.01 * TAXA)
    subida = 0.5 - 0.5 * np.cos(np.pi * np.arange(borda) / borda)
    for k, (i, f) in enumerate(palavras):
        a, b = int(round(i * TAXA)), int(round(f * TAXA))
        env = np.ones(b - a)
        env[:borda], env[-borda:] = subida, subida[::-1]
        som[a:b] += 0.25 * env * np.sin(2 * np.pi * _tom(k) * np.arange(a, b) / TAXA)
    cru = arq.with_suffix(".f32")
    som[int(atraso * TAXA) :].astype(np.float32).tofile(cru)
    pinta = "".join(f",drawbox=c=red:t=fill:enable='between(t,{a},{b})'" for a, b in vermelho)
    _ffmpeg("-f", "lavfi", "-i", f"color=c=0x205020:s=320x180:r=30:d={dur}", "-itsoffset", atraso, "-f", "f32le", "-ar", TAXA,
            "-ac", 1, "-i", cru, "-vf", f"null{pinta}", "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset",
            "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", arq)  # fmt: skip
    cru.unlink()
    return arq


def _ouvidas(arq: Path, quantas: int) -> list:
    """[(palavra, segundos que ela tocou, volume dela perto do normal)] no video pronto, em ordem."""
    import numpy as np

    x = np.frombuffer(_ffmpeg("-i", arq, "-map", "0:a:0", "-ac", 1, "-ar", TAXA, "-f", "f32le", "-"), np.float32)
    janela, passo = 1920, 240  # 40 ms de cada vez (os tons sao multiplos de 25 Hz), a cada 5 ms
    x = np.concatenate([np.zeros(janela // 2), x, np.zeros(janela)])
    peso, bins = np.hanning(janela + 1)[:-1], [_tom(k) * janela // TAXA for k in range(quantas)]
    linhas = [np.abs(np.fft.rfft(np.stack([x[n : n + janela] for n in range(a, min(a + 2000 * passo, len(x) - janela), passo)])
              * peso, axis=1)[:, bins]) for a in range(0, len(x) - janela, 2000 * passo)]  # fmt: skip
    e = np.concatenate(linhas) * 2 / peso.sum()
    normal = np.median(e.max(axis=0)[e.max(axis=0) > 0.02])
    out = []
    for k in range(quantas):
        liga = np.diff(np.concatenate([[0], (e[:, k] > 0.06 * normal).astype(int), [0]]))
        for a, b in zip(np.where(liga == 1)[0], np.where(liga == -1)[0]):
            pico = e[a:b, k].max()
            if pico < 0.15 * normal or pico < 0.2 * e[a + int(np.argmax(e[a:b, k]))].max():
                continue  # respingo do comeco de outro tom
            perto = [v for v in (k - 1, k + 1) if 0 <= v < quantas]
            if (b - a) * passo / TAXA < 0.06 and any(e[max(0, a - 6) : b + 6, v].max() > 0.5 * normal for v in perto):
                continue  # um estalo de 5 ms do codificador AAC do ffmpeg num tom puro (com voz de verdade nao acontece)
            forte = np.where(e[a:b, k] > pico / 2)[0]
            out.append((a, k, (forte[-1] - forte[0] + 1) * passo / TAXA, float(pico / normal)))
    return [x[1:] for x in sorted(out)]


def _claude(por_ep: dict, nao_usar: dict):
    def pedir(pedido, validar):
        ep = int(re.search(r"Epis[óo]dio (\d+)", pedido).group(1))
        dados = {"momentos": [
            {"inicio_setup": a, "pico": a + (b - a) * 0.7, "fim_reacao": b, "nota": nota, "tipo": "fail", "clima": "engracado",
             "titulo": f"lance {a}", "por_que": "caiu", "reacao_forte": False, "progresso": True}
            for a, b, nota in por_ep[ep]], "trechos_nao_usar": nao_usar.get(ep, [])}  # fmt: skip
        assert not validar(dados)
        return dados

    return pedir


@pytest.fixture
def oficina(tmp_path, monkeypatch):
    """Uma pasta de trabalho so deste teste, sem o Claude, sem musica e sem o detector de sons."""
    from nucleo import claude_local, comum

    for nome in ("PASTA_SHORTS", "PASTA_VIDEOS", "PASTA_OUTRO", "PASTA_CONFIG"):
        monkeypatch.setattr(comum, nome, tmp_path / nome.lower())
        (tmp_path / nome.lower()).mkdir()
    from videos_longos import serie_melhores

    monkeypatch.setattr(serie_melhores, "PASTA_SHORTS", comum.PASTA_SHORTS)
    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    (comum.PASTA_CONFIG / "config.json").write_text(json.dumps({
        "episodio_preset": "ultrafast", "episodio_crf": 34, "detector_sons": False, "mm_musica_modo": "nenhuma",
        "camera_area": None, "codificar_na_gpu": False}), encoding="utf-8")  # fmt: skip
    return tmp_path


def _transcrever(fonte: dict, palavras: list, dur: float):
    from nucleo.comum import gravar_json, ler_json, tempo_txt

    segs = []
    for k, (i, f) in enumerate(palavras):  # uma frase por grupo de palavras, como o Whisper grava
        if not segs or i - segs[-1]["fim"] > 0.5 or len(segs[-1]["palavras"]) >= 12:
            segs.append({"inicio": i, "palavras": []})
        segs[-1]["palavras"].append({"i": i, "f": f, "p": f"palavra{k}"})
        segs[-1].update(fim=f, texto=" ".join(w["p"] for w in segs[-1]["palavras"]))
    pasta = Path(fonte["pasta"])
    pasta.mkdir(parents=True, exist_ok=True)
    gravar_json(pasta / "transcricao.json", {"segmentos": segs})
    (pasta / "transcricao_para_claude.txt").write_text(
        "\n".join(f"[{tempo_txt(s['inicio'])}-{tempo_txt(s['fim'])}] {s['texto']}" for s in segs), encoding="utf-8")
    gravar_json(pasta / "projeto.json", {**(ler_json(pasta / "projeto.json", {}) or {}), "video": str(fonte["video"]),
                                         "duracao": dur})  # fmt: skip


@pytest.mark.lento
def test_no_video_pronto_toda_palavra_toca_inteira_e_uma_vez_so(oficina):
    """Um episodio com fala corrida, dois momentos colados, um papo proibido no meio, a despedida logo depois do fim e o
    outro do canal: o que toca no arquivo final toca inteiro, em ordem, sem repetir e sem nada das zonas."""
    from nucleo import comum
    from videos_longos import render_melhores as r
    from videos_longos import serie_melhores as sm

    # frases de 6 palavras com 0,6 s de pausa; a do papo (33 a 35 s) e as da despedida (depois dos 52 s) nao podem tocar
    palavras, t = [], 2.0
    while t < 57:
        palavras += fala(t, t + 6 * 0.38, 0.38)
        t = palavras[-1][1] + 0.6
    zonas = [(32.7, 35.5), (52.3, 60.0)]
    video = _video(oficina / "Serie P" / "01 - um.mp4", 60, palavras, zonas)
    _video(comum.PASTA_OUTRO / "outro.mp4", 3, [])
    pasta = sm.criar(video.parent, "Serie P", top10=False)
    _transcrever(sm.fontes(pasta)[0], palavras, 60)
    nao = {1: [{"inicio": a, "fim": b, "tipo": "papo"} for a, b in zonas]}
    sm.analisar(pasta, pedir=_claude({1: [(4.9, 18.6, 9), (18.7, 33.5, 8), (35.7, 53, 8)]}, nao))
    feito = r.gerar(pasta, cod="x264")["videos"][0]
    ouvidas = _ouvidas(feito["arquivo"], len(palavras))
    assert len(ouvidas) > 40
    cortadas = [(k, round(s, 3), round(v, 2)) for k, s, v in ouvidas if s < 0.27 or v < 0.8]
    assert not cortadas, cortadas
    ordem = [k for k, *_ in ouvidas]
    assert ordem == sorted(set(ordem))  # em ordem e uma vez cada
    proibidas = {k for k, (i, f) in enumerate(palavras) if any(f > a and i < b for a, b in zonas)}
    assert proibidas and not proibidas & set(ordem)
    cru = _ffmpeg("-i", feito["arquivo"], "-vf", "scale=8:8,format=rgb24", "-f", "rawvideo", "-")
    cores = [cru[k : k + 3] for k in range(0, len(cru), 192)]
    assert not [c for c in cores if c[0] > 170 and c[1] < 80]  # nenhum quadro vermelho (papo ou despedida)


@pytest.mark.lento
def test_peca_estragada_pela_queda_de_energia_e_refeita(oficina, monkeypatch):
    """A luz acaba com a peca ja marcada como pronta, mas o arquivo ainda nao tinha ido para o disco: ele volta vazio, zerado ou
    pela metade. Antes o video saia com a imagem parada no fim e um "deu certo"."""
    from videos_longos import editar_episodio as ee
    from videos_longos import render_melhores as r
    from videos_longos import serie_melhores as sm

    palavras = fala(2, 38, 1.0, 0.3)
    video = _video(oficina / "Serie L" / "01 - um.mp4", 40, palavras)
    pasta = sm.criar(video.parent, "Serie L", top10=False)
    _transcrever(sm.fontes(pasta)[0], palavras, 40)
    sm.analisar(pasta, pedir=_claude({1: [(4.6, 17.6, 9), (20.6, 35.6, 8)]}, {}))
    feito = r.gerar(pasta, cod="x264")["videos"][0]
    certo = ee._duracoes(feito["arquivo"])
    prontas = sorted((pasta / "_temp" / "pecas").glob("*.ok"), key=lambda p: -p.with_suffix(".mp4").stat().st_size)
    alvo = prontas[0]
    bons = {e: alvo.with_suffix(e).read_bytes() for e in (".mp4", ".wav")}
    for ext, muda in ((".mp4", lambda b: b""), (".mp4", lambda b: bytes(len(b))), (".mp4", lambda b: b[: len(b) // 2]),
                      (".wav", lambda b: b""), (".wav", lambda b: b[: len(b) // 2])):  # fmt: skip
        alvo.with_suffix(ext).write_bytes(muda(bons[ext]))
        outra = prontas[1].with_suffix(".mp4").stat().st_mtime_ns
        novo = r.gerar(pasta, cod="x264")["videos"][0]
        assert ee._duracoes(novo["arquivo"]) == certo, (ext, novo["arquivo"])
        assert alvo.with_suffix(ext).stat().st_size > len(bons[ext]) * 0.9  # so a estragada foi refeita
        assert prontas[1].with_suffix(".mp4").stat().st_mtime_ns == outra
    # e se mesmo assim o video sair com o tamanho errado, ele avisa e nao conta com nenhuma das pecas guardadas
    monkeypatch.setattr(ee, "duracao_errada", lambda *a: "a imagem tem 00:00:10 e era para ter 00:00:30")
    with pytest.raises(RuntimeError, match="tamanho errado"):
        r.gerar(pasta, cod="x264")
    assert not list((pasta / "_temp" / "pecas").glob("*.ok"))


@pytest.mark.lento
def test_som_com_buraco_ou_atrasado_fica_no_tempo_do_video(tmp_path):
    """Live que perdeu 1 s de som no meio, ou em que o som comeca depois da imagem: a transcricao (e tudo o que vem dela)
    ficava adiantada dali em diante."""
    import numpy as np

    from nucleo.video import extrair_audio

    palavras = [(2.0, 2.3), (12.0, 12.3), (20.0, 20.3)]

    def onde(arq):
        som = np.abs(extrair_audio(arq))
        return [round(float(a) / 16000, 2) for a in _comecos(som > 0.05)]

    def _comecos(liga):
        juntos = np.convolve(liga, np.ones(1600), "full")[: len(liga)] > 0  # junta o que fica a menos de 0,1 s
        return np.where(np.diff(np.concatenate([[0], juntos.astype(int)])) == 1)[0]

    atrasado = _video(tmp_path / "atrasado.mkv", 24, palavras, atraso=0.8)
    assert onde(atrasado) == pytest.approx([2.0, 12.0, 20.0], abs=0.04)
    inteiro = _video(tmp_path / "inteiro.mkv", 24, palavras)
    buraco = tmp_path / "buraco.mkv"
    _ffmpeg("-i", inteiro, "-map", "0", "-c:v", "copy", "-af", "aselect='not(between(t,15,16))'", "-c:a", "pcm_s16le",
            buraco)  # fmt: skip
    assert onde(buraco) == pytest.approx([2.0, 12.0, 20.0], abs=0.04)
    pedaco = np.abs(extrair_audio(buraco, 10, 12))
    assert np.where(pedaco > 0.05)[0][0] / 16000 == pytest.approx(2.0, abs=0.04)


def _ate_onde_toca(arq, freq) -> tuple:
    """(segundos de som, ate que segundo o tom de 'freq' Hz ainda toca), em blocos de 10 ms."""
    import numpy as np

    cru = subprocess.run(["ffmpeg", "-v", "error", "-i", str(arq), "-map", "0:a:0", "-ac", "1", "-ar", "48000", "-f",
                          "f32le", "-"], capture_output=True, check=True).stdout  # fmt: skip
    x = np.frombuffer(cru, np.float32)
    blocos = x[: len(x) // 480 * 480].reshape(-1, 480)
    forca = np.abs((blocos * np.exp(-2j * np.pi * freq * np.arange(480) / 48000)).mean(axis=1))
    return len(x) / 48000, (np.flatnonzero(forca > 0.25 * np.median(forca))[-1] + 1) / 100


@pytest.fixture(scope="module")
def tom(tmp_path_factory):
    """Video de 40 s com um tom de 440 Hz do comeco ao fim, um "efeito sonoro" e uma "musica"."""
    pasta = tmp_path_factory.mktemp("tom")
    for args in (["-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=40", "-f", "lavfi", "-i",
                  "sine=frequency=440:r=48000:d=40", "-ac", "2", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                  "v.mp4"],
                 ["-f", "lavfi", "-i", "sine=frequency=2000:d=0.4", "som.wav"],
                 ["-f", "lavfi", "-i", "anoisesrc=a=0.05:r=48000:d=30", "musica.wav"]):  # fmt: skip
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], cwd=pasta, check=True)
    return pasta


@pytest.mark.lento
@pytest.mark.parametrize("com", ["musica", "efeito", "bip", "tudo", "corte interno"])
def test_short_com_final_seco_toca_a_fala_ate_o_fim(tom, tmp_path, com):
    from shorts.montagem import montar_comando

    (tmp_path / "leg.ass").write_text(
        "[Script Info]\nPlayResX: 1080\nPlayResY: 1920\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize\n"
        "Style: D,Arial,40\n[Events]\nFormat: Layer, Start, End, Style, Text\n", encoding="utf-8")  # fmt: skip
    musica = [{"arquivo": tom / "musica.wav", "inicio": 0.0, "dur": 30.0}] if com in ("musica", "tudo") else []
    efeito = [{"arquivo": tom / "som.wav", "tempo": 2.0, "volume": 0.5}] if com in ("efeito", "tudo") else []
    cmd = montar_comando(
        "ffmpeg", tom / "v.mp4", 640, 360, 10.0, 6.0, None, 0.0, None, 6.0, tmp_path / "s.mp4", legenda="leg.ass",
        audio={"faixas": musica, "volume": 0.05, "efeitos": efeito}, bip=True,
        calar=[(3.0, 3.4)] if com in ("bip", "tudo") else None,
        internos=[(2.0, 3.0)] if com == "corte interno" else None)  # fmt: skip
    r = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]
    segundos, ate = _ate_onde_toca(tmp_path / "s.mp4", 440)
    assert abs(segundos - 6.0) < 0.04 and ate >= 5.97, (segundos, ate)


@pytest.mark.lento
@pytest.mark.parametrize("trans", ["flash", "whip", "lcut", "seco"])
def test_emenda_com_efeito_sonoro_toca_a_fala_ate_o_fim(tom, tmp_path, trans):
    from videos_longos import editar_episodio as ee
    from videos_longos import render_melhores, transicoes

    ident = {**transicoes.identidade({}, {}), "entre_momentos": trans if trans != "flash" else "seco"}
    ms = [{"id": f"m{k}", "ep": 1, "inicio": 2.0 + 17 * k, "pico": 8.0 + 17 * k, "fim": 14.0 + 17 * k, "titulo": "x"}
          for k in range(2)]  # fmt: skip
    rot = {"candidatos": ms, "ordem": ["m0", "m1"], "blocos": [{"ep": 1, "cartela": ""}],
           "efeitos": [{"id": "m1", "tipo": "flash"}] if trans == "flash" else []}  # fmt: skip
    fontes = {1: {"video": str(tom / "v.mp4"), "fim_util": 38.0, "zonas": [], "duracao": 40.0}}
    sinais = {1: {"palavras": [], "volume": [1.0] * 400, "passo": 0.1}}
    pecas = render_melhores.planejar(rot, fontes, ident, {}, sinais, fps=FPS)
    peca = next(p for p in pecas if p["tipo"] == "emenda")
    assert peca["trans"] == trans
    ctx = {"largura": 640, "altura": 360, "fps": FPS, "ident": ident, "cod_args": ee.args_video("x264"),
           "som": (str(tom / "som.wav"), -8.0)}  # fmt: skip
    (tmp_path / "selo_ep001.ass").write_text(transicoes.ass_selo(1, 60, 640, 360, ident, "esq"), encoding="utf-8")
    r = subprocess.run(render_melhores.comando(peca, "ffmpeg", tmp_path / "p", ctx), cwd=tmp_path, capture_output=True,
                       text=True)  # fmt: skip
    assert r.returncode == 0, r.stderr[-400:]
    segundos, ate = _ate_onde_toca(tmp_path / "p.wav", 440)
    assert abs(segundos - peca["dur"]) < 0.001 and ate >= peca["dur"] - 0.011, (segundos, ate)
