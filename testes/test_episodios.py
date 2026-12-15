# Testes do separador de episodios (Fase 1: o nucleo, sem tela): uma live editada uma vez so vira varios episodios.
#   - a lista "episodios" do edicao.json e consertada sozinha (sem buraco, sem sobreposicao, em ordem);
#   - dividir / juntar / mover a divisa (com os capitulos indo junto);
#   - a divisa "gruda" num corte que ja sai ou numa pausa entre palavras;
#   - o plano de cada episodio (montar_plano com intervalo) soma exatamente o plano da live inteira;
#   - capitulos e textos de cada episodio; argumentos do editar_episodio; continuar de onde parou (epK);
#   - de ponta a ponta (lento, ffmpeg de verdade): live de 40 s em 2 episodios, cada um com o outro no fim.
import json
import os
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest
from conftest import RAIZ, TEMP

FPS = Fraction(30)


# ================================================================== formato
def test_normalizar_conserta_a_lista():
    from videos_longos.episodios import normalizar

    brutos = [
        {"inicio": 600, "fim": 900, "titulo": "B", "id": "x"},  # fora de ordem
        {"inicio": "00:00:30", "fim": 500, "titulo": "A", "id": "x"},  # 1o vira 0; id repetido ganha outro
        {"inicio": 600.4, "titulo": "repetido"},  # divisa a menos de 1 s da anterior: some
        {"inicio": 2000, "titulo": "depois do fim"},  # fora da live
        {"titulo": "sem inicio"},
        "lixo",
    ]
    lista = normalizar(brutos, 1000.0)
    assert [(e["inicio"], e["fim"], e["titulo"]) for e in lista] == [(0.0, 600, "A"), (600, 1000.0, "B")]
    assert len({e["id"] for e in lista}) == 2
    assert all(e["origem"] == "manual" and e["aprovado"] is False for e in lista)
    assert normalizar(None, 100) == [] and normalizar([], 100) == [] and normalizar([{"x": 1}], 100) == []


def test_sem_o_campo_a_live_e_um_episodio_so():
    from videos_longos import episodios

    assert episodios.intervalos({}, 300.0) == [(0.0, 300.0)]
    assert not episodios.varios({}, 300) and not episodios.varios({"episodios": [{"inicio": 0}]}, 300)
    assert episodios.varios({"episodios": [{"inicio": 0}, {"inicio": 100}]}, 300)


def test_capitulos_e_campos_do_episodio():
    from videos_longos.episodios import normalizar

    lista = normalizar([{"inicio": 0, "tags": "a, b", "origem": "claude", "aprovado": 1,
                         "capitulos": [{"tempo": "00:01:40", "titulo": "Fora"}, {"tempo": 5, "titulo": "Dentro"},
                                       {"tempo": 7}]},
                        {"inicio": 60}], 120)  # fmt: skip
    ep = lista[0]
    assert ep["tags"] == ["a", "b"] and ep["origem"] == "claude" and ep["aprovado"] is True
    assert ep["capitulos"] == [{"tempo": 5, "titulo": "Dentro"}]  # o de 1:40 e do outro episodio; sem titulo sai


def test_pedido_edicao_guarda_os_episodios():
    from videos_longos.pedido_edicao import normalizar, para_disco

    dados, erros, _ = normalizar({"remover": [], "episodios": [{"inicio": 50}, {"inicio": 0}]}, 100.0)
    assert not erros and [e["inicio"] for e in dados["episodios"]] == [0.0, 50]
    assert para_disco(dados)["episodios"] == dados["episodios"]
    sem, _, _ = normalizar({"remover": []}, 100.0)
    assert "episodios" not in sem  # arquivo antigo continua igual


# ================================================================== dividir / juntar / mover
def test_dividir_juntar_e_mover_a_divisa():
    from videos_longos import episodios as e

    lista = e.dividir([], 0, 400.0, 1000.0)  # lista vazia = a live inteira e o episodio 0
    assert [(x["inicio"], x["fim"]) for x in lista] == [(0.0, 400.0), (400.0, 1000.0)]
    lista[0].update(titulo="Começo", aprovado=True, capitulos=[{"tempo": 10, "titulo": "c1"},
                                                                {"tempo": 300, "titulo": "c2"}])  # fmt: skip
    lista = e.dividir(lista, 0, 200.0, 1000.0)
    assert [(x["inicio"], x["fim"]) for x in lista] == [(0.0, 200.0), (200.0, 400.0), (400.0, 1000.0)]
    assert lista[0]["titulo"] == "Começo" and lista[1]["titulo"] == "" and not lista[0]["aprovado"]
    assert [c["titulo"] for c in lista[0]["capitulos"]] == ["c1"] and [c["titulo"] for c in lista[1]["capitulos"]] == [
        "c2"
    ]
    # mover a divisa leva o capitulo junto
    movida = e.mover_divisa(lista, 0, 350.0, 1000.0)
    assert movida[0]["fim"] == 350.0 and movida[1]["inicio"] == 350.0
    assert [c["titulo"] for c in movida[0]["capitulos"]] == ["c1", "c2"]
    # mover para fora do vizinho fica no limite (cada um com pelo menos 1 s)
    assert e.mover_divisa(lista, 0, 5000, 1000.0)[1]["inicio"] == 399.0
    # juntar: fica um so, com o titulo do primeiro e os capitulos dos dois
    junto = e.juntar(lista, 0, 1000.0)
    assert [(x["inicio"], x["fim"]) for x in junto] == [(0.0, 400.0), (400.0, 1000.0)]
    assert junto[0]["titulo"] == "Começo" and len(junto[0]["capitulos"]) == 2
    with pytest.raises(ValueError):
        e.juntar(lista, 2, 1000.0)  # o ultimo nao tem proximo
    with pytest.raises(ValueError):
        e.dividir(lista, 0, 0.5, 1000.0)  # colado na ponta


def test_grudar_a_divisa():
    from videos_longos.episodios import grudar

    sai = [(100.0, 140.0), (500.0, 520.0)]
    assert grudar(120.0, sai) == 120.0  # ja dentro de um corte: a emenda some ali
    assert grudar(160.0, sai) == 120.0  # corte a 20 s: vai para o meio dele
    assert grudar(470.0, sai) == 510.0
    palavras = [(t, t + 0.3) for t in (300.0, 300.4, 300.8, 302.0, 302.4)]  # pausa entre 301.1 e 302.0
    assert 301.1 < grudar(301.3, sai, palavras) < 302.0
    assert grudar(1000.0, sai, palavras) == 1000.0  # nada perto: fica onde esta


# ================================================================== plano de cada episodio
def _dados():
    return {"cortes": [{"inicio": "00:00:10", "fim": "00:00:20", "motivo": "a"},
                       {"inicio": "00:01:00", "fim": "00:01:30", "motivo": "b"}],
            "trechos": [{"inicio": 40, "fim": 50, "acao": "acelerar", "velocidade": 2.0, "origem": "manual"}],
            "capitulos": [{"inicio": "00:00:00", "titulo": "Um"}, {"inicio": "00:00:30", "titulo": "Dois"},
                          {"inicio": "00:01:40", "titulo": "Tres"}, {"inicio": "00:02:20", "titulo": "Quatro"}],
            "titulo": "Live"}  # fmt: skip


def test_plano_de_cada_episodio_soma_a_live_inteira():
    from videos_longos import episodios
    from videos_longos.pedido_edicao import montar_plano

    dados, dur = _dados(), 180.0
    inteiro = montar_plano(dados, dur, FPS, palavras=[], cfg={"episodio_ajuste_silencio": 0})
    for divisas in ([75.0], [45.0, 120.0], [15.0]):  # dentro de um corte, dentro da aceleracao, dentro de um corte
        lista = episodios.normalizar([{"inicio": 0}] + [{"inicio": d} for d in divisas], dur)
        planos = [montar_plano(dados, dur, FPS, palavras=[], cfg={"episodio_ajuste_silencio": 0},
                               intervalo=(ep["inicio"], ep["fim"])) for ep in lista]  # fmt: skip
        # nenhum quadro some nem se repete: os trechos dos episodios, em ordem, sao os da live
        quadros = [q for p in planos for q0, n in p["trechos"] for q in (q0, q0 + n)]
        assert quadros == sorted(quadros)
        assert sum(n for p in planos for _, n in p["trechos"]) == sum(n for _, n in inteiro["trechos"])
        assert abs(sum(p["dur_final"] for p in planos) - inteiro["dur_final"]) < 0.01, divisas
        assert [round(d, 2) for d in episodios.duracoes_finais(inteiro, lista)] == [
            round(p["dur_final"], 2) for p in planos
        ]
        assert all(p["intervalo"] == (ep["inicio"], ep["fim"]) for p, ep in zip(planos, lista))
    # a aceleracao continua no episodio (com o indice novo)
    lista = episodios.normalizar([{"inicio": 0}, {"inicio": 30}], dur)
    p2 = montar_plano(dados, dur, FPS, palavras=[], cfg={}, intervalo=(30, dur))
    assert list(p2["velocidades"].values()) == [2.0] and p2["trechos"][0][0] == 30 * 30


def test_cortes_do_plano_e_tempo_final():
    from videos_longos import episodios
    from videos_longos.pedido_edicao import montar_plano, original_para_editado

    plano = montar_plano(_dados(), 180.0, FPS, palavras=[], cfg={"episodio_ajuste_silencio": 0})
    assert episodios.cortes_do_plano(plano)[:2] == [(10.0, 20.0), (60.0, 90.0)]
    final = episodios.tempo_final(plano)
    for t in (0, 5, 15, 30, 45, 70, 100, 179):
        assert abs(final(t) - original_para_editado(t, plano)) < 0.001, t


def test_capitulos_e_textos_de_cada_episodio():
    from videos_longos import episodios
    from videos_longos.pedido_edicao import capitulos_editados, montar_plano

    dados, dur = _dados(), 180.0
    lista = episodios.normalizar([{"inicio": 0, "titulo": "Primeiro", "descricao": "d1"}, {"inicio": 90}], dur)
    d2 = episodios.dados_do_episodio(dados, lista, 1)
    assert d2["titulo"] == "Live (parte 2)" and [c["titulo"] for c in d2["capitulos"]] == ["Tres", "Quatro"]
    plano2 = montar_plano(dados, dur, FPS, palavras=[], cfg={}, intervalo=(90, dur))
    caps, _ = capitulos_editados(d2, plano2)
    assert caps[0][0] == 0.0 and abs(caps[1][0] - 50.0) < 0.01  # 2:20 da live = 50 s depois do comeco do ep 2
    d1 = episodios.dados_do_episodio(dados, lista, 0)
    assert d1["titulo"] == "Primeiro" and d1["descricao"] == "d1"
    # episodio com capitulos proprios usa os dele
    lista[1]["capitulos"] = [{"tempo": 100.0, "titulo": "Meu"}]
    assert [c["titulo"] for c in episodios.dados_do_episodio(dados, lista, 1)["capitulos"]] == ["Meu"]


def test_dividir_aceita_lista_lida_direto_do_arquivo():
    """Capitulos com "inicio" (como o Claude escreve) e sem normalizar: dividir/juntar/mover nao quebram."""
    from videos_longos import episodios as e

    crua = [{"inicio": 0, "fim": 100, "capitulos": [{"inicio": "00:00:10", "titulo": "x"}]}, {"inicio": 100}]
    lista = e.dividir(crua, 0, 50.0, 200.0)
    assert [x["inicio"] for x in lista] == [0.0, 50.0, 100] and lista[0]["capitulos"][0]["tempo"] == 10.0
    assert len(e.juntar(crua, 0, 200.0)) == 1 and e.mover_divisa(crua, 0, 80, 200.0)[1]["inicio"] == 80


def test_edicao_do_claude_de_novo_mantem_a_divisao(tmp_path):
    import json as js

    from videos_longos.edicao_com_claude import salvar_edicao

    eps = [{"inicio": 0, "id": "a"}, {"inicio": 50, "id": "b"}]
    (tmp_path / "edicao.json").write_text(js.dumps({"versao": 3, "remover": [], "episodios": eps}), encoding="utf-8")
    salvar_edicao(tmp_path, {"cortes": [], "titulo": "novo"})
    gravado = js.loads((tmp_path / "edicao.json").read_text(encoding="utf-8"))
    assert gravado["titulo"] == "novo" and [e["id"] for e in gravado["episodios"]] == ["a", "b"]


# ================================================================== editar_episodio
def test_argumentos_e_episodios_pedidos():
    from videos_longos.editar_episodio import episodios_pedidos, ler_argumentos

    assert ler_argumentos(["p", "--episodio", "2,3"])[1:] == ("episodio", [2, 3])
    assert ler_argumentos(["p"])[1:] == ("episodio", None)
    tres = {"episodios": [{"inicio": 0}, {"inicio": 1}, {"inicio": 2}]}
    assert episodios_pedidos(tres, None) == [1, 2, 3] and episodios_pedidos(tres, [3, 1, 3]) == [3, 1]
    assert episodios_pedidos({"episodios": [{"inicio": 0}]}, None) == []  # live nao dividida: como sempre
    with pytest.raises(SystemExit):
        episodios_pedidos(tres, [4])


def test_episodio_vazio_da_erro_claro(capsys):
    from videos_longos import editar_episodio as ed
    from videos_longos.episodios import normalizar
    from videos_longos.pedido_edicao import montar_plano

    dados = {"cortes": [{"inicio": "00:00:50", "fim": "00:02:00", "motivo": "x"}]}
    plano = montar_plano(dados, 300.0, FPS, palavras=[], cfg={"episodio_ajuste_silencio": 0})
    lista = normalizar([{"inicio": 0}, {"inicio": 60}, {"inicio": 100}], 300.0)  # o ep 2 (60-100 s) foi todo cortado
    ctx = {"plano": plano, "episodios": lista, "dados": dados, "dur_outro": 0.0, "outro": None,
           "pasta": Path("p")}  # fmt: skip
    assert ed.do_episodio(ctx, 1)["plano"]["trechos"]
    with pytest.raises(SystemExit):
        ed.do_episodio(ctx, 2)
    assert "episódio 2 ficou vazio" in capsys.readouterr().out


def test_andamento_de_varios_episodios(capsys, monkeypatch):
    """A tela Tarefa le o primeiro [k/n] da linha: com varios episodios, ele e o do episodio."""
    from nucleo.progresso import ler_linha
    from videos_longos import editar_episodio as ed

    monkeypatch.setattr(ed, "PREFIXO", "[2/4] Episódio 2")
    prog = ed.Progresso(100.0, "[3/10]")
    prog.mostrar(50.0, forcar=True)
    lido = ler_linha(capsys.readouterr().out)
    assert (lido["parte"], lido["total"]) == (2, 4) and 30 < lido["pct"] < 45 and lido["etapa"] == "Episódio 2"


def test_aproveita_os_pedacos_que_nao_mudaram(tmp_path):
    from videos_longos import editar_episodio as ed

    temp = tmp_path / "_temp" / "ep2"
    temp.mkdir(parents=True)
    video = tmp_path / "live.mp4"
    video.write_bytes(b"x")
    ctx = {"video": video, "cod": "x264", "plano": {"fade_audio": None}, "outro": None}
    velhas = [(0, 300, 0.0, 0.0, 1.0, False, True), (300, 300, 0.0, 0.0, 1.0, True, True),
              (600, 300, 0.0, 0.2, 1.0, True, False)]  # fmt: skip
    comum_json = ed._assinatura_plano(velhas, ctx)
    (temp / "plano.json").write_text(json.dumps(comum_json), encoding="utf-8")
    (temp / "feitas.json").write_text("[1, 2, 3]", encoding="utf-8")
    for k in (1, 2, 3):
        for ext in (".mp4", ".wav"):
            (temp / f"parte_{k:04d}{ext}").write_text(f"velha{k}", encoding="utf-8")
    # o plano mudou: um pedaco novo na frente; os 2 primeiros velhos continuam iguais (viram o 2 e o 3) e o ultimo
    # mudou de tamanho (a divisa do episodio andou): ele e refeito
    novas = [(900, 300, 0.0, 0.0, 1.0, False, True)] + velhas[:2] + [(600, 400, 0.0, 0.2, 1.0, True, False)]
    aproveitados = ed._aproveitar_pedacos(temp, novas, ctx)
    assert aproveitados == {2, 3}
    assert (temp / "parte_0002.mp4").read_text(encoding="utf-8") == "velha1"
    assert (temp / "parte_0003.wav").read_text(encoding="utf-8") == "velha2"
    assert not (temp / "parte_0001.mp4").exists() and not (temp / "parte_0004.mp4").exists()
    assert json.loads((temp / "feitas.json").read_text(encoding="utf-8")) == [2, 3]
    # outro video (ou outro codificador): nada e aproveitado
    (temp / "plano.json").write_text(json.dumps({**comum_json, "codificador": "nvenc"}), encoding="utf-8")
    assert ed._aproveitar_pedacos(temp, novas, ctx) == set()


def test_continuar_episodio_de_live_dividida(tmp_path):
    from videos_longos import retomar

    projeto = tmp_path / "live"
    assert retomar.pela_metade(projeto) is None and retomar.argumentos(projeto) == []
    temp = projeto / "episodio" / "_temp" / "ep3"
    temp.mkdir(parents=True)
    (temp / "plano.json").write_text(json.dumps({"partes": [[0, 1], [1, 1]]}), encoding="utf-8")
    (temp / "feitas.json").write_text("[1]", encoding="utf-8")
    (temp / "parte_0001.mp4").write_bytes(b"x")
    assert retomar.pela_metade(projeto) == (1, 2)
    assert retomar.argumentos(projeto) == ["--episodio", "3"]
    assert "|ep3|" in retomar.marca(projeto)


def test_assistir_o_episodio_gerado_pela_tarefa(tmp_path):
    from publicacao.rascunhos import episodio_do_projeto

    ep2 = tmp_path / "episodio" / "ep2"
    ep2.mkdir(parents=True)
    (ep2 / "Ep dois.mp4").write_bytes(b"x")
    (ep2 / "episodio.json").write_text(json.dumps({"arquivo": "Ep dois.mp4"}), encoding="utf-8")
    assert episodio_do_projeto(ep2, direto=True) == ep2 / "Ep dois.mp4"
    assert episodio_do_projeto(tmp_path) is None


# ================================================================== ponta a ponta (lento)
DUR_VIDEO, DUR_OUTRO = 40.0, 3.0


def _ffmpeg():
    for candidato in (RAIZ / "bin" / "ffmpeg.exe", shutil.which("ffmpeg")):
        if candidato and Path(candidato).exists():
            return str(candidato)
    pytest.skip("ffmpeg nao encontrado")


def _duracao(arq) -> float:
    ffprobe = str(Path(_ffmpeg()).with_name("ffprobe" + (".exe" if _ffmpeg().endswith(".exe") else "")))
    r = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1",
                        str(arq)], capture_output=True, text=True)  # fmt: skip
    return float(r.stdout.strip())


def _capitulos(arq) -> list:
    ffprobe = str(Path(_ffmpeg()).with_name("ffprobe" + (".exe" if _ffmpeg().endswith(".exe") else "")))
    r = subprocess.run([ffprobe, "-v", "error", "-show_chapters", "-of", "json", str(arq)], capture_output=True,
                       text=True, encoding="utf-8")  # fmt: skip
    return [(round(float(c["start_time"]), 1), c["tags"]["title"]) for c in json.loads(r.stdout)["chapters"]]


@pytest.mark.lento
def test_live_em_dois_episodios_de_ponta_a_ponta():
    base = TEMP / "episodios_ponta_a_ponta"
    shutil.rmtree(base, ignore_errors=True)
    codigo = base / "programa" / "ferramentas"
    shutil.copytree(RAIZ / "app", codigo, ignore=shutil.ignore_patterns("__pycache__"))
    (codigo / "APP_INSTALADO").write_text("teste", encoding="utf-8")
    dados_app = base / "localappdata" / "FamosoZora Studio"
    trabalho = base / "trabalho"
    (dados_app / "configuracoes").mkdir(parents=True)
    (dados_app / "ajustes.json").write_text(json.dumps({"pasta_trabalho": str(trabalho)}), encoding="utf-8")
    config = {"codificar_na_gpu": False, "episodio_ajuste_silencio": 0, "episodio_crf": 30,
              "episodio_preset": "ultrafast", "episodio_pedaco_max_s": 4}  # fmt: skip
    (dados_app / "configuracoes" / "config.json").write_text(json.dumps(config), encoding="utf-8")
    video = trabalho / "videos" / "live.mp4"
    video.parent.mkdir(parents=True)
    ff = [_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y"]
    subprocess.run(ff + ["-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=30:duration={DUR_VIDEO}", "-f", "lavfi",
                         "-i", "sine=frequency=440:sample_rate=48000", "-t", str(DUR_VIDEO), "-c:v", "libx264",
                         "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(video)], check=True)  # fmt: skip
    (trabalho / "outro").mkdir(parents=True)
    subprocess.run(ff + ["-f", "lavfi", "-i", f"color=c=0xD97757:size=640x360:rate=30:duration={DUR_OUTRO}",
                         "-c:v", "libx264", "-preset", "ultrafast", str(trabalho / "outro" / "outro.mp4")],
                   check=True)  # fmt: skip
    projeto = trabalho / "shorts" / "live"
    projeto.mkdir(parents=True)
    (projeto / "projeto.json").write_text(json.dumps({"video": str(video), "duracao": DUR_VIDEO}), encoding="utf-8")
    (projeto / "transcricao.json").write_text(json.dumps({"segmentos": []}), encoding="utf-8")
    edicao = {
        "versao": 3, "remover": [{"inicio": "00:00:04", "fim": "00:00:06", "motivo": "parado"}],
        "capitulos": [{"tempo": "00:00:00", "titulo": "Abertura"}], "titulo": "Live toda", "descricao": "d",
        "cortar_pausas": False,
        "episodios": [
            {"inicio": 0, "titulo": "Ep um", "capitulos": [{"tempo": 0, "titulo": "A"}, {"tempo": 16, "titulo": "B"}]},
            {"inicio": 24, "titulo": "Ep dois", "capitulos": [{"tempo": 24, "titulo": "C"}]},
        ],
    }  # fmt: skip
    (projeto / "edicao.json").write_text(json.dumps(edicao, ensure_ascii=False), encoding="utf-8")
    env = dict(os.environ, LOCALAPPDATA=str(base / "localappdata"), PYTHONIOENCODING="utf-8")

    def gerar(*extra):
        r = subprocess.run([sys.executable, "-m", "videos_longos.editar_episodio", str(projeto), *extra],
                           cwd=codigo, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=900)  # fmt: skip
        saida = r.stdout + r.stderr
        assert r.returncode == 0 and "Traceback" not in saida and "[ERRO]" not in saida, saida[-3000:]
        return saida

    unico = projeto / "episodio"  # episodio unico gerado antes de a live ser dividida
    unico.mkdir()
    (unico / "Live toda.mp4").write_bytes(b"velho")
    (unico / "episodio.json").write_text(json.dumps({"arquivo": "Live toda.mp4"}), encoding="utf-8")
    saida = gerar()
    assert "EPISÓDIO 1 DE 2" in saida and "EPISÓDIO 2 DE 2" in saida
    assert not (unico / "episodio.json").exists() and list((unico / "antigos").glob("*/Live toda.mp4"))
    ep1, ep2 = projeto / "episodio" / "ep1", projeto / "episodio" / "ep2"
    arq1, arq2 = ep1 / "Ep um.mp4", ep2 / "Ep dois.mp4"
    # ep 1 = 0-24 s menos o corte de 2 s; ep 2 = 24-40 s; os dois com o outro no fim (0,6 s de transicao)
    assert abs(_duracao(arq1) - (22.0 + DUR_OUTRO - 0.6)) < 0.4
    assert abs(_duracao(arq2) - (16.0 + DUR_OUTRO - 0.6)) < 0.4
    assert _capitulos(arq1) == [(0.0, "A"), (14.0, "B")]  # 16 s da live = 14 s no episodio (saiu 4-6 s)
    assert _capitulos(arq2) == [(0.0, "C")]
    info2 = json.loads((ep2 / "episodio.json").read_text(encoding="utf-8"))
    assert info2["episodio"] == 2 and info2["total_episodios"] == 2 and info2["inicio"] == 24
    assert "Ep dois" in (ep2 / "textos_episodio.txt").read_text(encoding="utf-8")
    assert not (projeto / "episodio" / "_temp").exists()
    assert not list((projeto / "episodio").glob("*.mp4"))  # nada solto em episodio\ quando a live foi dividida

    # mudou o titulo do ep 2: gerar so ele; o ep 1 fica como estava e o ep 2 antigo vai para antigos\
    antes1 = arq1.stat().st_mtime_ns
    edicao["episodios"][1]["titulo"] = "Ep dois novo"
    (projeto / "edicao.json").write_text(json.dumps(edicao, ensure_ascii=False), encoding="utf-8")
    saida = gerar("--episodio", "2")
    assert "EPISÓDIO 2 DE 2" in saida and "EPISÓDIO 1 DE 2" not in saida
    assert arq1.stat().st_mtime_ns == antes1
    assert (ep2 / "Ep dois novo.mp4").exists() and not arq2.exists()
    assert list((ep2 / "antigos").glob("*/Ep dois.mp4"))
