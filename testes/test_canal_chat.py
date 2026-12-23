# O CHAT DA LIVE (canal/chat.py) contra o Google de mentira: so a hora e as risadas ficam guardadas, continua sem repetir, para
# antes de acabar a cota e vira pico no video certo.
import json
import os
import time
from datetime import UTC, datetime, timedelta

import pytest
from google_de_mentira import SEGREDO, GoogleDeMentira

from autoedit import chat_da_live
from canal import api, chat, cofre, guarda, login
from interface_web import acoes
from interface_web import canal as tela
from nucleo import comum

COMECO = datetime(2026, 12, 22, 20, 0, 0).astimezone(UTC)  # a hora deste PC, como no nome que o OBS da


def _msg(seg, quem="UCfulano", texto="boa", tipo="textMessageEvent"):
    q = (COMECO + timedelta(seconds=seg)).isoformat().replace("+00:00", "Z")
    return {
        "id": f"m{seg}{quem}",
        "snippet": {"type": tipo, "publishedAt": q, "authorChannelId": quem, "displayMessage": texto},
    }


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(cofre, "DADOS_APP", tmp_path / "app")
    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path / "trabalho")
    monkeypatch.setattr(acoes, "_tarefas", {})
    s = GoogleDeMentira()
    s.ligar(monkeypatch)
    s.esperas = []
    monkeypatch.setattr(chat, "_dormir", s.esperas.append)
    monkeypatch.setattr(chat, "carregar_config", lambda: {"canal_chat": True, "canal_contas": True})
    arq = tmp_path / "client.json"
    arq.write_text(json.dumps({"installed": {"client_id": "1.apps.googleusercontent.com", "client_secret": SEGREDO}}))
    login.guardar_credencial(arq)
    login.entrar(abrir=s.navegador())
    s.live = {"id": "liveAAAAAAA", "snippet": {"liveChatId": "chat1", "actualStartTime": COMECO.isoformat()}}
    s.pedidos.clear()
    yield s
    s.fechar()


def test_guarda_so_a_hora_e_a_risada(g):
    g.chat = [
        [_msg(5, texto="oi FamosoZora"), _msg(8, "UCoutro", "KKKKKK")],
        [],
        [_msg(70, tipo="tombstone"), _msg(71, texto="morri kkkk")],
    ]
    assert chat.acompanhar(lambda t: None) == 3
    texto = (chat.pasta() / "liveAAAAAAA.jsonl").read_text(encoding="utf-8")
    linhas = [json.loads(x) for x in texto.splitlines()]
    assert not any(x in texto for x in ("UCfulano", "UCoutro", "oi Famoso", "KKK", "morri"))
    assert [x.get("r", 0) for x in linhas if "q" in x] == [0, 1, 1] and "fim" in linhas[-1]
    assert linhas[1]["a"] == linhas[3]["a"] != linhas[2]["a"]
    assert g.esperas == [30, 30, 30]  # nunca mais depressa do que precisa
    partes = {p[2]["part"] for p in g.pedidos if "liveChat" in p[1]}
    assert partes == {"id,snippet"}  # nem pede os dados de quem escreveu


def test_continua_depois_de_fechar_sem_repetir(g):
    g.chat = [[_msg(5), _msg(8)]]
    chat.acompanhar(lambda t: None)
    g.chat = [[_msg(5), _msg(8), _msg(12)], [_msg(20)]]
    assert chat.acompanhar(lambda t: None) == 2
    assert len([x for x in chat._linhas(chat.pasta() / "liveAAAAAAA.jsonl") if "q" in x]) == 4


def test_sem_live_e_cota_no_fim(g, monkeypatch):
    live, g.live = g.live, None
    assert chat.acompanhar(lambda t: None) == 0 and not chat.pasta().exists()
    g.live, g.chat = live, [[_msg(5)], [_msg(9)], [_msg(12)]]
    monkeypatch.setattr(api, "cota", lambda: {"usou": 8500, "envios": 0, "dia": "x"})
    assert chat._espera({"pollingIntervalMillis": 1000}) == 0
    assert chat.acompanhar(lambda t: None) == 1  # leu uma vez e parou: a reserva e para publicar
    monkeypatch.setattr(api, "cota", lambda: {"usou": 5500, "envios": 0, "dia": "x"})
    assert chat._espera({}) == chat.DEVAGAR_S


def _projeto(tmp_path, nome="2026-12-22 20-00-00.mp4", dura=1800):
    p = tmp_path / "projeto"
    p.mkdir(exist_ok=True)
    comum.gravar_json(p / "projeto.json", {"video": str(tmp_path / nome), "duracao": dura})
    return p


def test_vira_pico_no_video_da_mesma_hora(g, tmp_path):
    calmo = [_msg(30 * k, f"UC{k % 9}") for k in range(60)]
    g.chat = [calmo, [_msg(920 + k, f"UCx{k}", "kkkkk") for k in range(30)]]
    chat.acompanhar(lambda t: None)
    p = _projeto(tmp_path)
    r = chat_da_live.picos(p, {"chat_atraso_seg": 20, "chat_minimo_mensagens": 40})
    assert len(r) == 1 and abs(r[0]["t"] - 915) <= 45 and r[0]["risos"] == 30
    assert not chat_da_live.picos(_projeto(tmp_path, "2026-12-23 20-00-00.mp4"), {})  # outra live
    assert not chat_da_live.picos(_projeto(tmp_path, "Minha live.mp4"), {})  # sem a hora certa, nao chuta


def test_some_em_30_dias_e_com_o_canal(g):
    g.chat = [[_msg(5)]]
    chat.acompanhar(lambda t: None)
    arq = chat.pasta() / "liveAAAAAAA.jsonl"
    guarda.limpar_vencidos()
    assert arq.exists()
    velho = time.time() - 31 * 86400
    os.utime(arq, (velho, velho))
    chat.limpar_vencidos()
    assert not arq.exists()
    arq.write_text("{}")
    guarda.apagar_tudo()
    assert not arq.exists()


def test_so_liga_com_as_contas_e_comeca_sozinho(g, monkeypatch):
    cfg = {"canal_contas": None}
    monkeypatch.setattr(comum, "carregar_config", lambda: cfg)
    monkeypatch.setattr(comum, "salvar_config", cfg.update)
    monkeypatch.setattr(tela, "vigiar_chat", lambda: None)
    chamou = []
    monkeypatch.setattr(tela, "rodar_script", lambda m, *a: chamou.append(m) or type("T", (), {"id": "t1"}))
    assert "passo 3" in acoes.executar("canal_chat", {"sim": True})["aviso"]
    assert tela.olhar_live() is None and not g.pedidos  # desligado: nem pergunta ao YouTube
    cfg["canal_contas"] = True
    acoes.executar("canal_chat", {"sim": True})
    assert cfg["canal_chat"] and tela.olhar_live() == "t1" and chamou == ["canal.chat"]
    g.live = None
    assert tela.olhar_live() is None
