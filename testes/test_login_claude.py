# Testes do login vencido do Claude Code: para na hora, explica em portugues e a analise da live nao segue sem ele.
import json
import threading
from pathlib import Path

import pytest

from autoedit import analisar, classificar_fala, melhores_momentos
from nucleo import claude_local
from publicacao import claude_pc

VENCIDO = ("Failed to authenticate: this login reached its time limit and cannot be renewed. Run `claude auth login` "
           "to sign in again, or use `claude setup-token` and set CLAUDE_CODE_OAUTH_TOKEN for unattended jobs")  # fmt: skip


def _resposta(texto):
    return json.dumps({"is_error": True, "result": texto})


def test_login_vencido_explica_com_o_caminho_e_sem_o_nome_do_usuario(monkeypatch):
    casa = str(Path.home())
    monkeypatch.setattr(claude_pc, "achar_claude_code", lambda: casa + "/.local/bin/claude.exe")
    with pytest.raises(claude_local.ErroLogin) as e:
        claude_local.ler_resposta(_resposta(VENCIDO), "", 1)
    texto = str(e.value)
    assert '& "$HOME/.local/bin/claude.exe" auth login' in texto
    assert casa not in texto and "\n" not in texto
    with pytest.raises(claude_local.ErroLogin):  # sem JSON: o mesmo aviso
        claude_local.ler_resposta("", "Please run /login", 1)


def test_outro_erro_nao_vira_login():
    with pytest.raises(claude_local.ErroClaude) as e:
        claude_local.ler_resposta(_resposta("API Error: 529 overloaded"), "", 1)
    assert not isinstance(e.value, claude_local.ErroLogin)


def test_login_vencido_nao_tenta_de_novo(monkeypatch):
    chamadas = []

    def falha(*a, **k):
        chamadas.append(1)
        raise claude_local.sem_login()

    monkeypatch.setattr(claude_local, "rodar_claude", falha)
    with pytest.raises(claude_local.ErroLogin):
        claude_local.com_tentativas("x", threading.Event())
    assert len(chamadas) == 1


@pytest.mark.parametrize("modulo", [classificar_fala, melhores_momentos])
def test_analise_para_quando_falta_o_login(monkeypatch, tmp_path, modulo):
    video = tmp_path / "live.mp4"
    video.write_bytes(b"x")
    monkeypatch.setattr(analisar, "info_projeto", lambda _p: (video, 60.0))  # o GitHub nao tem o ffprobe
    (tmp_path / "transcricao_para_claude.txt").write_text("[00:00:01] oi gente\n", encoding="utf-8")
    pa = tmp_path / "analise"
    pa.mkdir()

    def sem_login(*a, **k):
        raise claude_local.sem_login()

    with pytest.raises(claude_local.ErroLogin):
        modulo.classificar(video, tmp_path, pa, None, print, (6, 8), sem_login)


def test_botoes_de_login_das_configuracoes(monkeypatch):
    from interface_web import paginas

    abertos = []
    monkeypatch.setattr(claude_pc, "achar_claude_code", lambda: "claude.exe")
    monkeypatch.setattr(claude_pc.subprocess, "Popen", lambda cmd, **k: abertos.append(cmd))
    assert paginas.executar("config_login_claude", {}) == {}
    assert abertos == [["claude.exe", "auth", "login"]]

    monkeypatch.setattr(claude_local, "rodar_claude", lambda *a, **k: "ok")
    assert paginas.executar("config_conferir_login", {})["logado"] is True

    def falha(*a, **k):
        raise claude_local.sem_login()

    monkeypatch.setattr(claude_local, "rodar_claude", falha)
    r = paginas.executar("config_conferir_login", {})
    assert r["logado"] is False and "NÃO está logado" in r["texto"]
