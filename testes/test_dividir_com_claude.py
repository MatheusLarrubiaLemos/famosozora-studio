# Testes do separador de episodios, Fase 2: o Claude sugere onde dividir a live (e, sem o Claude, os sinais).
#   - a transcricao que vai no pedido tem SO o que fica (tempos da live), marcas do tempo editado e os cortes grandes;
#   - partes de uma live grande: "continua" junta com o episodio anterior, e no fim um pedido so dos textos;
#   - as divisas do Claude grudam num corte que ja sai; nada vem aprovado;
#   - sem o Claude: sugestoes nos cortes e pausas maiores, sem deixar episodio curto;
#   - aviso de episodio curto ("episodios_duracao_min_min") e gravar a divisao sem mexer no resto.
# O Claude e trocado por uma funcao que devolve uma resposta pronta (nada roda de verdade).
import json
from fractions import Fraction

import pytest

FPS = Fraction(30)
DUR = 3600.0  # live de 1 h


def _segmentos():
    """Uma fala a cada 10 s, a live inteira (menos 2500-2560 s: um silencio de 1 min no que fica)."""
    return [{"inicio": t, "fim": t + 4, "texto": f"fala {int(t)}"} for t in range(0, int(DUR), 10)
            if not 2500 <= t < 2560]  # fmt: skip


def _palavras():
    return [(float(s["inicio"]), float(s["fim"])) for s in _segmentos()]


def _plano(cortes=((1200, 1400),)):
    from videos_longos.pedido_edicao import fmt_tempo, montar_plano

    dados = {"cortes": [{"inicio": fmt_tempo(a), "fim": fmt_tempo(b), "motivo": "parado"} for a, b in cortes]}
    return montar_plano(dados, DUR, FPS, palavras=None, cfg={"episodio_ajuste_silencio": 0})


@pytest.fixture
def projeto(tmp_path, monkeypatch):
    """Projeto falso: transcricao, melhores momentos e o plano com um corte de 1200 a 1400 s."""
    from videos_longos import dividir_com_claude as dc

    (tmp_path / "transcricao.json").write_text(json.dumps({"segmentos": _segmentos()}), encoding="utf-8")
    (tmp_path / "analise").mkdir()
    momentos = [{"inicio": 300, "fim": 360, "nota": 9, "titulo": "o susto"},
                {"inicio": 1250, "fim": 1300, "nota": 10, "titulo": "cortado"},  # caiu no corte: nao vai
                {"inicio": 2500, "fim": 2600, "nota": 7, "titulo": "a fuga"}]  # fmt: skip
    (tmp_path / "analise" / "melhores.json").write_text(json.dumps({"momentos": momentos}), encoding="utf-8")
    base = {"dados": {}, "plano": _plano(), "palavras": _palavras(), "duracao": DUR, "aproximado": False}
    monkeypatch.setattr(dc, "plano_da_live", lambda pasta, cfg=None: base)
    return tmp_path


# ================================================================== o que vai no pedido
def test_transcricao_so_do_que_fica():
    from nucleo import claude_local
    from videos_longos.dividir_com_claude import transcricao_do_que_fica

    texto = transcricao_do_que_fica(_segmentos(), _plano())
    assert "fala 1190" in texto and "fala 1400" in texto and "fala 1250" not in texto  # o corte nao vai
    assert "[... saiu 00:03:20 da live aqui: de 00:20:00 até 00:23:20 ...]" in texto
    assert "[=== 00:00:00 do vídeo editado ===]" in texto and "[=== 00:15:00 do vídeo editado ===]" in texto
    # a marca de 0:30:00 editado cai 200 s depois na live (por causa do corte)
    linhas = texto.splitlines()
    k = linhas.index("[=== 00:30:00 do vídeo editado ===]")
    assert linhas[k + 1].startswith("[00:33:20-")
    assert all(linha.startswith("[") for linha in linhas)  # nada vira "cabecalho" repetido nas partes
    partes = claude_local.dividir_transcricao(texto, 5_000)
    assert len(partes) > 1 and not partes[1].startswith("[===")
    assert claude_local.intervalo_da_parte(partes[0])[0] == "00:00:00"


def test_momentos_que_ficam(projeto):
    from videos_longos.dividir_com_claude import momentos_que_ficam

    assert [m[3] for m in momentos_que_ficam(projeto, _plano())] == ["o susto", "a fuga"]


def test_pedido_fala_do_contexto_e_do_minimo():
    from videos_longos.dividir_com_claude import pedido

    p = pedido("Live", DUR, 3000, 600, "[00:00:00-00:00:04] oi", "[00:05:00-00:06:00] nota 9: o susto")
    assert "CONTEXTO" in p and "menos de 10 min" in p and "o susto" in p and '"continua"' in p
    assert "PARTE" not in p
    assert "menos de" not in pedido("Live", DUR, 3000, 0, "", "")  # aviso desligado: nada de "menos de 0 min"
    assert "PARTE 2 de 3" in pedido("Live", DUR, 3000, 600, "", "", 2, 3, ("00:20:00", "00:40:00"))


# ================================================================== respostas
def test_validador():
    from videos_longos.dividir_com_claude import validador

    validar = validador(DUR, com_textos=True)
    assert validar({"episodios": [{"inicio": "00:00:00", "titulo": "a"}]}) == []
    assert validar({"episodios": []}) and validar({"x": 1})
    erros = validar({"episodios": [{"inicio": "02:00:00", "titulo": "a"}, {"inicio": "xx"}, {"inicio": 5}]})
    assert len(erros) == 3  # fora da live, tempo invalido, sem titulo
    assert validador(DUR, com_textos=False)({"episodios": [{"inicio": 5}]}) == []  # parte: titulo depois


def test_juntar_partes_com_continua():
    from videos_longos.dividir_com_claude import juntar_partes

    p1 = {
        "episodios": [
            {"inicio": "00:00:05", "titulo": "A", "capitulos": [{"tempo": 0, "titulo": "c1"}]},
            {"inicio": "00:20:00", "titulo": "B", "capitulos": [{"tempo": 1200, "titulo": "c2"}]},
        ]
    }
    p2 = {"episodios": [{"inicio": "00:30:00", "continua": True, "capitulos": [{"tempo": 1800, "titulo": "c3"}]},
                        {"inicio": "00:45:00", "titulo": "C"}]}  # fmt: skip
    lista = juntar_partes([p1, p2])
    assert [(e["inicio"], e.get("titulo")) for e in lista] == [(0.0, "A"), (1200.0, "B"), (2700.0, "C")]
    assert [c["titulo"] for c in lista[1]["capitulos"]] == ["c2", "c3"]
    # sem "continua", o primeiro da parte 2 e uma divisa de verdade
    p2["episodios"][0]["continua"] = False
    assert len(juntar_partes([p1, p2])) == 4


def test_finalizar_gruda_a_divisa_no_corte():
    from videos_longos.dividir_com_claude import finalizar

    brutos = [{"inicio": 0.0, "titulo": "A", "capitulos": [{"tempo": "00:00:00", "titulo": "x"}]},
              {"inicio": 1420.0, "titulo": "B", "capitulos": [{"tempo": "00:23:45", "titulo": "y"}]}]  # fmt: skip
    lista = finalizar(brutos, _plano(), _palavras(), DUR)
    assert lista[1]["inicio"] == 1300.0  # foi para o meio do corte (1200-1400): a emenda some ali
    assert lista[1]["capitulos"][0]["tempo"] == 1425.0  # o capitulo fica onde o Claude pos
    assert all(e["origem"] == "claude" and e["aprovado"] is False for e in lista)
    assert (lista[0]["fim"], lista[1]["fim"]) == (1300.0, DUR)
    # duas divisas que grudariam no mesmo corte: a segunda fica onde o Claude pos (nenhum episodio some)
    brutos.insert(1, {"inicio": 1190.0, "titulo": "A2"})
    lista = finalizar(brutos, _plano(), _palavras(), DUR)
    assert [e["titulo"] for e in lista] == ["A", "A2", "B"] and [e["inicio"] for e in lista] == [0.0, 1300.0, 1420.0]


# ================================================================== com o Claude (falso)
def test_sugerir_com_claude_num_pedido_so(projeto, monkeypatch):
    import threading

    from nucleo import claude_local
    from videos_longos import dividir_com_claude as dc

    pedidos = []

    def falso(pedido, validar, *a, **k):
        pedidos.append(pedido)
        resposta = {"episodios": [
            {"inicio": "00:00:00", "titulo": "O susto", "descricao": "d1", "tags": ["a"], "motivo": "começo",
             "capitulos": [{"tempo": "00:00:00", "titulo": "Início"}, {"tempo": "00:10:00", "titulo": "Meio"}]},
            {"inicio": "00:22:00", "titulo": "A fuga", "motivo": "volta da pausa"}]}  # fmt: skip
        assert validar(resposta) == []
        return resposta

    monkeypatch.setattr(claude_local, "pedir_json", falso)
    lista, avisos = dc.sugerir_com_claude(projeto, "Live", {"episodios_duracao_min_min": 10}, threading.Event())
    assert len(pedidos) == 1 and "fala 1250" not in pedidos[0] and "o susto" in pedidos[0]
    assert [e["titulo"] for e in lista] == ["O susto", "A fuga"] and lista[1]["inicio"] == 1320.0  # ja no corte
    assert lista[0]["motivo"] == "começo" and not avisos  # 21:40 e 36:40 editados: nenhum curto


def test_sugerir_com_claude_em_partes(projeto, monkeypatch):
    import threading

    from nucleo import claude_local
    from videos_longos import dividir_com_claude as dc

    pedidos = []

    def falso(pedido, validar, *a, **k):
        pedidos.append(pedido)
        if "Escreva o título, a descrição e as tags de CADA episódio" in pedido:
            resposta = {"episodios": [{"titulo": "Um", "tags": ["x"]}, {"titulo": "Dois"}]}
        elif "PARTE 1 de" in pedido:
            resposta = {"episodios": [{"inicio": "00:00:00", "capitulos": [{"tempo": 0, "titulo": "c1"}]}]}
        elif "PARTE 2 de" in pedido:  # a parte do meio (de ~30 min a ~59 min): continua o ep 1 e divide em 45 min
            resposta = {"episodios": [{"inicio": "00:00:00", "continua": True},
                                      {"inicio": "00:45:00", "motivo": "trocou de jogo"}]}  # fmt: skip
        else:
            resposta = {"episodios": [{"inicio": "00:00:00", "continua": True}]}
        assert validar(resposta) == []
        return resposta

    monkeypatch.setattr(claude_local, "pedir_json", falso)
    cfg = {"claude_limite_caracteres": 5_000, "claude_pedidos_simultaneos": 1, "episodios_duracao_min_min": 30}
    lista, avisos = dc.sugerir_com_claude(projeto, "Live", cfg, threading.Event())
    assert len(pedidos) >= 3 and "EPISÓDIO 2" in pedidos[-1]
    assert [e["titulo"] for e in lista] == ["Um", "Dois"] and lista[0]["tags"] == ["x"]
    assert lista[1]["motivo"] == "trocou de jogo"
    assert len(avisos) == 1 and "episódio 2" in avisos[0]  # 19 min editados < 30 min do config


def test_sem_melhores_momentos_avisa(projeto, monkeypatch):
    import threading

    from nucleo import claude_local
    from videos_longos import dividir_com_claude as dc

    (projeto / "analise" / "melhores.json").unlink()
    monkeypatch.setattr(claude_local, "pedir_json", lambda *a, **k: {"episodios": [{"inicio": 0, "titulo": "t"}]})
    lista, avisos = dc.sugerir_com_claude(projeto, "Live", {}, threading.Event())
    assert len(lista) == 1 and any("melhores momentos" in a for a in avisos)
    assert not any("aproximadas" in a for a in avisos)


def test_live_sem_transcricao(tmp_path):
    import threading

    from nucleo import claude_local
    from videos_longos import dividir_com_claude as dc

    with pytest.raises(claude_local.ErroClaude):
        dc.sugerir_com_claude(tmp_path, "Live", {}, threading.Event())


# ================================================================== sem o Claude
def test_sugestoes_pelos_sinais(projeto):
    from videos_longos import dividir_com_claude as dc

    base = {"plano": _plano(), "palavras": _palavras(), "duracao": DUR}
    sugestoes = dc.sugestoes_pelos_sinais(projeto, {"episodios_duracao_min_min": 10}, base)
    assert [s["tempo"] for s in sugestoes] == [1300.0, 2527.0]  # o corte grande e o silencio de 1 min
    assert "saiu 00:03:20" in sugestoes[0]["motivo"] and "sem fala" in sugestoes[1]["motivo"]
    assert sugestoes[0]["antes"] == 1200.0  # 20 min de video editado antes da divisa
    # com o minimo de 20 min, as duas ficam perto demais uma da outra (~19 min editados): fica a mais forte
    sugestoes = dc.sugestoes_pelos_sinais(projeto, {"episodios_duracao_min_min": 20}, base)
    assert [s["tempo"] for s in sugestoes] == [1300.0]
    # troca de cena perto do silencio vira o ponto exato
    (projeto / "analise" / "imagem.json").write_text(json.dumps({"trocas": [2531.5]}), encoding="utf-8")
    assert dc.sugestoes_pelos_sinais(projeto, {"episodios_duracao_min_min": 10}, base)[1]["tempo"] == 2531.5


def test_aviso_de_episodio_curto():
    from videos_longos import episodios

    lista = episodios.normalizar([{"inicio": 0}, {"inicio": 100}], 1000)
    assert episodios.curtos([100, 900], 600) == [0] and episodios.curtos([100], 600) == []
    assert "juntar com o próximo" in episodios.avisos(lista, [100, 900], {"episodios_duracao_min_min": 10})[0]
    assert episodios.avisos(lista, [100, 900], {"episodios_duracao_min_min": 0}) == []  # 0 desliga
    assert episodios.duracao_minima({}) == 600


# ================================================================== gravar
def test_salvar_divisao_nao_mexe_no_resto(tmp_path):
    from videos_longos.dividir_com_claude import salvar_divisao

    edicao = {"versao": 3, "remover": [{"inicio": "00:00:05", "fim": "00:00:40", "motivo": "m"}], "titulo": "Live",
              "trechos": [{"inicio": 1, "fim": 2, "acao": "cortar", "origem": "manual"}]}  # fmt: skip
    (tmp_path / "edicao.json").write_text(json.dumps(edicao), encoding="utf-8")
    lista = [{"id": "a", "inicio": 0.0, "fim": 50.0}, {"id": "b", "inicio": 50.0, "fim": 100.0}]
    salvar_divisao(tmp_path, lista)
    gravado = json.loads((tmp_path / "edicao.json").read_text(encoding="utf-8"))
    assert gravado["episodios"] == lista and gravado["remover"] == edicao["remover"] and gravado["titulo"] == "Live"
    assert gravado["trechos"] and (tmp_path / "edicao.antes_de_dividir.json").exists()
    assert not (tmp_path / "edicao_anterior.json").exists()  # a copia da Edicao do Claude nao e mexida
    # live sem edicao: cria o edicao.json so com a divisao
    outra = tmp_path / "outra"
    outra.mkdir()
    salvar_divisao(outra, lista)
    assert json.loads((outra / "edicao.json").read_text(encoding="utf-8"))["episodios"] == lista


# ================================================================== ponta a ponta (lento: ffmpeg de verdade)
@pytest.mark.lento
def test_sugestoes_pelos_sinais_de_ponta_a_ponta():
    """Live de amostra de 6 min com um corte de 2 min no meio: o comando sozinho (--sinais) le o video de verdade
    (duracao e FPS), monta o plano e sugere dividir dentro do corte. Nada e gravado."""
    import os
    import shutil
    import subprocess
    import sys

    from conftest import RAIZ, TEMP

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg nao encontrado")
    base = TEMP / "dividir_sinais"
    shutil.rmtree(base, ignore_errors=True)
    codigo = base / "programa" / "ferramentas"
    shutil.copytree(RAIZ / "app", codigo, ignore=shutil.ignore_patterns("__pycache__"))
    (codigo / "APP_INSTALADO").write_text("teste", encoding="utf-8")
    dados_app = base / "localappdata" / "FamosoZora Studio"
    (dados_app / "configuracoes").mkdir(parents=True)
    (dados_app / "ajustes.json").write_text(json.dumps({"pasta_trabalho": str(base / "trabalho")}), encoding="utf-8")
    cfg = {"episodios_duracao_min_min": 1, "episodio_ajuste_silencio": 0}
    (dados_app / "configuracoes" / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    projeto = base / "trabalho" / "shorts" / "live"
    projeto.mkdir(parents=True)
    video = projeto / "live.mp4"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc2=size=320x180:rate=30:duration=360", "-c:v", "libx264", "-preset", "ultrafast",
                    str(video)], check=True)  # fmt: skip
    (projeto / "projeto.json").write_text(json.dumps({"video": str(video), "duracao": 360}), encoding="utf-8")
    segmentos = [{"inicio": t, "fim": t + 4, "texto": "oi", "palavras": [{"i": t, "f": t + 4, "p": "oi"}]}
                 for t in range(0, 360, 5)]  # fmt: skip
    (projeto / "transcricao.json").write_text(json.dumps({"segmentos": segmentos}), encoding="utf-8")
    edicao = {"versao": 3, "remover": [{"inicio": "00:02:00", "fim": "00:04:00", "motivo": "pausa"}]}
    (projeto / "edicao.json").write_text(json.dumps(edicao), encoding="utf-8")
    antes = (projeto / "edicao.json").read_text(encoding="utf-8")
    env = dict(os.environ, LOCALAPPDATA=str(base / "localappdata"), PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-m", "videos_longos.dividir_com_claude", str(projeto), "--sinais"],
                       cwd=codigo, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=300)  # fmt: skip
    saida = r.stdout + r.stderr
    assert r.returncode == 0 and "Traceback" not in saida, saida[-2000:]
    assert "- 00:03:00 da live (00:02:00 do editado): saiu 00:02:00 aqui" in saida, saida
    assert (projeto / "edicao.json").read_text(encoding="utf-8") == antes  # sem o Claude nada e dividido sozinho
