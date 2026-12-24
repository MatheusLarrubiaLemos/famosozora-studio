# Testes do gasto do Claude na analise da live: a transcricao vai uma vez so e compacta, as miniaturas repetidas nao vao,
# o limite do plano para a analise sem perder o que ja foi respondido.
import json
import subprocess
import threading

import pytest

from autoedit import analisar, classificar_cenas, classificar_fala, melhores_momentos
from nucleo import claude_local
from publicacao import claude_pc

LIMITE = "You've hit your session limit · resets 3pm (America/Sao_Paulo)"


def _resposta(k: int) -> dict:
    h = f"{k:02d}"
    return {
        "blocos": [{"id": "b1", "inicio": f"{h}:00:01", "fim": f"{h}:02:00", "papel": "conversa", "resumo": "papo"}],
        "momentos": [{"inicio": f"{h}:00:10", "fim": f"{h}:01:00", "nota": 8, "titulo": f"m{k}"}],
    }


@pytest.fixture
def projeto(tmp_path, monkeypatch):
    video = tmp_path / "live.mp4"
    video.write_bytes(b"x")
    (tmp_path / "projeto.json").write_text(json.dumps({"video": str(video), "duracao": 4 * 3600}), encoding="utf-8")
    linhas = [f"[{h:02d}:{m:02d}:00-{h:02d}:{m:02d}:04] fala {h} {m}" for h in range(4) for m in range(60)]
    (tmp_path / "transcricao_para_claude.txt").write_text(
        "VIDEO: live.mp4\nFormato: [inicio-fim] fala\n\n" + "\n".join(linhas) + "\n", encoding="utf-8"
    )
    (tmp_path / "analise").mkdir()
    monkeypatch.setattr(analisar, "info_projeto", lambda _p: (video, 4 * 3600.0))  # o GitHub nao tem o ffprobe
    monkeypatch.setattr(claude_local, "disponivel", lambda: True)
    monkeypatch.setattr(claude_local, "dividir_transcricao", lambda t: [f"PARTE {k}\n{t}" for k in range(3)])
    return tmp_path, video


def test_compactar_junta_as_falas_e_guarda_todas_as_palavras():
    texto = (
        "VIDEO: a\nFormato: [inicio-fim] fala\n\n[00:00:01-00:00:04] oi\n[00:00:04-00:00:08] tudo bem\n"
        "[00:00:08-00:00:10] tudo bem\n[00:00:10-00:00:20] vamos la\n[00:01:00-00:01:03] voltei\n[...]\n"
        "[00:02:00-00:02:03] [RISADA 3s]\n[=== EPISÓDIO 2 ===]\n[00:02:03-00:02:05] fim"
    )
    assert claude_local.compactar(texto).splitlines() == [
        "VIDEO: a", "Formato: [inicio] fala", "", "[00:00:01] oi tudo bem", "[00:00:10] vamos la", "[00:01:00] voltei",
        "[...]", "[00:02:00] [RISADA 3s]", "[=== EPISÓDIO 2 ===]", "[00:02:03] fim",
    ]  # fmt: skip


def test_uma_leitura_so_da_os_papeis_e_os_momentos(projeto, monkeypatch):
    pasta, video = projeto
    pedidos = []

    def pedir_json(pedido, validar, *a, **k):
        n = next(k for k in range(3) if f"PARTE {k}\n" in pedido)
        pedidos.append((n, a[2]))
        assert validar(_resposta(n)) == []
        assert '"momentos"' in pedido
        return _resposta(n)

    monkeypatch.setattr(claude_local, "pedir_json", pedir_json)
    r = classificar_fala.classificar(video, pasta, pasta / "analise", com_momentos=True)
    assert len(r["blocos"]) == 3 and sorted(pedidos) == [(k, "sonnet:medium") for k in range(3)]
    m = melhores_momentos.classificar(video, pasta, pasta / "analise")
    assert [x["titulo"] for x in m["momentos"]] == ["m0", "m1", "m2"] and len(pedidos) == 3  # nenhum pedido a mais


def test_limite_no_meio_guarda_o_que_ja_veio(projeto, monkeypatch):
    pasta, video = projeto
    pedidos, acabou = [], [True]

    def pedir_json(pedido, validar, *a, **k):
        n = next(k for k in range(3) if f"PARTE {k}\n" in pedido)
        if n == 2 and acabou[0]:
            claude_local.ler_resposta(json.dumps({"is_error": True, "result": LIMITE}), "", 1)
        pedidos.append(n)
        return _resposta(n)

    monkeypatch.setattr(claude_local, "pedir_json", pedir_json)
    monkeypatch.setattr(claude_local, "simultaneos", lambda cfg: 1)
    with pytest.raises(claude_local.ErroLimite, match="resets 3pm"):
        classificar_fala.classificar(video, pasta, pasta / "analise", com_momentos=True)
    acabou[0] = False
    r = classificar_fala.classificar(video, pasta, pasta / "analise", com_momentos=True)
    assert pedidos == [0, 1, 2] and len(r["blocos"]) == 3  # as partes 0 e 1 nao foram pedidas de novo


@pytest.mark.parametrize("texto", [LIMITE, "You've hit your Sonnet limit", "You've reached your Opus limit · resets 3pm",
                                   "Claude AI usage limit reached", "You're out of usage credits"])  # fmt: skip
def test_limite_do_plano(texto):
    with pytest.raises(claude_local.ErroLimite):
        claude_local.ler_resposta("", texto, 1)


def test_429_nao_e_o_limite_do_plano():
    with pytest.raises(claude_local.ErroClaude) as e:
        claude_local.ler_resposta(json.dumps({"is_error": True, "result": "API Error: 429 rate_limit_error"}), "", 1)
    assert not isinstance(e.value, claude_local.ErroParar)


def test_conserto_nao_manda_a_transcricao_de_novo(monkeypatch):
    pedidos, respostas = [], ['{"a": 1}', '{"a": 2}']
    monkeypatch.setattr(claude_local, "com_tentativas", lambda p, *a, **k: (pedidos.append(p), respostas.pop(0))[1])
    dados = claude_local.pedir_json(
        "TRANSCRICAO ENORME",
        lambda d: [] if d["a"] == 2 else ["a errado"],
        threading.Event(),
        conserto=lambda d, e: True,
    )
    assert dados == {"a": 2} and "TRANSCRICAO" not in pedidos[1] and '{"a":1}' in pedidos[1]


def test_claude_antigo_sem_as_opcoes_novas(monkeypatch):
    chamadas = []

    class Falso:
        def __init__(self, cmd, **k):
            chamadas.append(cmd)
            self.returncode = 1 if "--system-prompt" in cmd else 0

        def communicate(self, pedido):
            return ("", "error: unknown option '--x'") if self.returncode else ('{"result": "oi"}', "")

    monkeypatch.setattr(claude_pc, "achar_claude_code", lambda: "claude")
    monkeypatch.setattr(claude_local.subprocess, "Popen", Falso)
    assert claude_local.rodar_claude("x", threading.Event()) == "oi" and len(chamadas) == 2


def test_modelo_com_esforco():
    cmd = claude_local.comando("claude", "sonnet:medium")
    assert cmd[cmd.index("--model") + 1] == "sonnet" and cmd[cmd.index("--effort") + 1] == "medium"
    assert "--effort" not in claude_local.comando("claude", "opus")


def test_grupos_de_miniaturas():
    import numpy as np

    cinza = np.zeros((40, 4), dtype=np.uint8)
    cinza[10:] = 200
    assert classificar_cenas.grupos([1, 2, 3, 9, 10, 11, 20], cinza) == [[1, 2, 3], [9], [10, 11], [20]]
    muitos = classificar_cenas.grupos(list(range(0, 80, 2)) + [100, 101], np.zeros((120, 4), dtype=np.uint8), maximo=5)
    assert len(muitos) == 5 and [100, 101] in muitos


def test_frase_repetida_minutos_depois_fica():
    texto = "[00:05:00-00:05:02] meu deus\n[00:09:00-00:09:02] meu deus"
    assert claude_local.compactar(texto) == "[00:05:00] meu deus\n[00:09:00] meu deus"


def test_faltou_uma_lista_manda_a_transcricao_de_novo():
    validar = classificar_fala.validador(1, momentos=True)
    sem_momentos = {"blocos": _resposta(0)["blocos"]}
    assert validar(sem_momentos) and not classificar_fala.so_a_forma(sem_momentos, validar(sem_momentos))
    papel_errado = {**_resposta(0), "blocos": [{**_resposta(0)["blocos"][0], "papel": "x"}]}
    assert validar(papel_errado) and classificar_fala.so_a_forma(papel_errado, validar(papel_errado))


def test_efeito_vai_para_a_hora_da_frase():
    palavras = [
        (540.0 + k, 540.5 + k, p) for k, p in enumerate("vou subir na ponte agora ai meu Deus, a ponte".split())
    ]
    efeitos = [
        {"tempo": 540.0, "tipo": "susto", "prova": "ai meu deus"},
        {"tempo": 540.0, "tipo": "x", "prova": "nada"},
    ]
    classificar_fala.acertar_efeitos(efeitos, palavras)
    assert [e["tempo"] for e in efeitos] == [545.0, 540.0]


def test_resposta_das_cenas_fora_do_formato():
    base = {"tipo": "menu", "confianca": "alta"}
    for ruim in (
        {"mosaico": 1, "miniaturas": 3},
        {"mosaico": 1, "miniatura": [3]},
        {"mosaico": "x", "miniaturas": [1]},
    ):
        assert classificar_cenas.validar({"cenas": [{**base, **ruim}]})
    boa = {"cenas": [{**base, "mosaico": "mosaico_001.jpg", "miniaturas": [2]}]}
    assert classificar_cenas.validar(boa) == []
    assert classificar_cenas._cenas_da_resposta(boa, [("mosaico_001.jpg", [[0.0], [10.0, 20.0]])])[1]["tempo"] == 20.0


def test_retomada_das_cenas_nao_usa_resposta_de_outras_miniaturas(projeto, monkeypatch):
    pasta, video = projeto
    lotes = [[(f"mosaico_{k:03d}.jpg", [[inicio + k]]) for k in range(1, 12)] for inicio in (0.0, 500.0)]
    monkeypatch.setattr(classificar_cenas, "gerar_mosaicos", lambda *a, **k: lotes[0])
    pedidos = []

    def pedir_json(pedido, *a, **k):
        pedidos.append(pedido)
        if len(pedidos) == 2:
            raise claude_local.ErroLimite("acabou")
        return {"cenas": []}

    monkeypatch.setattr(claude_local, "pedir_json", pedir_json)
    args = (video, video, pasta / "analise", 600.0, None)
    with pytest.raises(claude_local.ErroLimite):
        classificar_cenas.classificar(*args)
    lotes.pop(0)  # agora as duvidas sao outras, com os mesmos nomes de arquivo
    classificar_cenas.classificar(*args)
    assert len(pedidos) == 4


def test_imagem_que_falha_nao_derruba_a_analise(projeto, monkeypatch):
    pasta, video = projeto

    def preso(*a, **k):
        raise PermissionError("arquivo em uso")

    monkeypatch.setattr(classificar_cenas, "gerar_mosaicos", preso)
    r = classificar_cenas.classificar(video, video, pasta / "analise", 600.0, None)
    assert "arquivo em uso" in r["aviso"] and not (pasta / "analise" / "cenas.json").exists()


@pytest.mark.lento
def test_mosaicos_de_verdade_so_com_o_que_esta_em_duvida(tmp_path):
    tmp_path = tmp_path / "Zerei 100% do jogo"  # o "%" nao pode virar numeracao do ffmpeg
    tmp_path.mkdir()
    video = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=640x360:r=5:d=200", "-f", "lavfi", "-i",
                    "testsrc=s=640x360:r=5:d=200", "-filter_complex", "[0][1]concat=n=2", str(video)], check=True)  # fmt: skip
    pedidos = []

    def pedir(pedido, validar):
        pedidos.append(pedido)
        r = {"cenas": [{"mosaico": 1, "miniaturas": [1, 99], "tipo": "menu", "confianca": "alta"}]}
        assert validar(r) == []
        return r

    r = classificar_cenas.classificar(video, video, tmp_path, 400.0, lambda a, b: a >= 100, pedir=pedir)
    tempos = [c["tempo"] for c in r["cenas"]]
    assert len(pedidos) == 1 and tempos[0] == 100 and 180 in tempos and max(tempos) <= 200  # a tela azul parada: uma so
    assert sorted(p.name for p in (tmp_path / "mosaicos").iterdir())[0] == "mosaico_001.jpg"
    assert not (tmp_path / "mosaicos" / "miniaturas").exists()
