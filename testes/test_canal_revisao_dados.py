# O QUE A REVISAO DO CANAL ACHOU (1.24.0), parte 2: descricoes, numeros, chat e desligar o canal. O Google e de mentira.
# ruff: noqa: F811  (as fixtures vem de outro teste)
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from google_de_mentira import video  # noqa: F401
from test_canal_corrigir import RUIM, A, B, _episodio, g  # noqa: F401 (g e fixture)

from canal import alcance, api, chat, corrigir, guarda, numeros, partes, videos
from interface_web import canal as tela
from nucleo import comum
from publicacao import fila


def Q(_t):
    """Ninguem ouve os avisos."""


def _desc(g, c):
    return g.videos[c]["snippet"]["description"]


def test_idioma_do_audio_nao_vira_ingles(g):
    corrigir.aplicar([A], Q)
    s = json.loads(next(p for p in g.pedidos if p[0] == "PUT")[3])["snippet"]
    assert s.get("defaultAudioLanguage")


def test_so_entra_o_que_o_dono_viu(g):
    g.videos[A]["snippet"]["description"] = RUIM + "\n\nWatch the full video: my best historia"
    corrigir.aplicar([A], Q)
    assert _desc(g, A).endswith("Watch the full video: my best historia")


def test_desfazer_depois_de_502(g):
    real = g.responder

    def r502(m, c, q, corpo, cab):
        r = real(m, c, q, corpo, cab)
        return (502, {}, {}) if m == "PUT" else r  # mudou, mas a resposta foi erro

    g.responder = r502
    corrigir.aplicar([A], Q)
    g.responder = real
    assert _desc(g, A) != RUIM
    corrigir.desfazer(A)
    assert _desc(g, A) == RUIM


def test_segunda_correcao_recusada_nao_apaga_o_desfazer_da_primeira(g):
    corrigir.aplicar([A], Q)
    fila.adicionar([_episodio(1, A), _episodio(2, B)])
    g.falhas.append(("/nada", 0, {}))
    real = g.responder
    g.responder = lambda m, c, q, co, ca: (
        (400, {}, g._erro(400, "invalidDescription")) if m == "PUT" else real(m, c, q, co, ca)
    )
    corrigir.aplicar([A], Q)
    g.responder = real
    corrigir.desfazer(A)


def test_segunda_correcao_guarda_o_texto_original(g):
    corrigir.aplicar([A], Q)
    fila.adicionar([_episodio(1, A), _episodio(2, B)])
    corrigir.aplicar([A], Q)
    corrigir.desfazer(A)
    assert _desc(g, A) == RUIM


def test_autorizacao_vence_no_meio(g):
    real = g.responder
    g.responder = lambda m, c, q, co, ca: (
        (403, {}, g._erro(403, "insufficientPermissions")) if m == "PUT" else real(m, c, q, co, ca)
    )
    try:
        corrigir.aplicar([A], Q)
    except Exception as e:
        print(type(e).__name__)
    assert A not in corrigir.ler()["feitas"], "aparece como feita sem ter mudado"


def test_desligar_durante_a_coleta(g, monkeypatch):
    hoje = datetime.now(UTC).date()
    velho = "2026-01-01T15:00:00Z"
    for v in g.videos.values():
        v["publicado"] = velho
    real = numeros.buscar
    n = []

    def buscar(*a):
        r = real(*a)
        n.append(1)
        if len(n) == 3:
            tela.desligar()  # o dono clica em Desligar com a coleta rodando
        return r

    monkeypatch.setattr(numeros, "buscar", buscar)
    g.numeros = {c: {"": [[100] * 9]} for c in g.videos}
    from canal import coletar

    try:
        coletar.coletar(hoje, Q)
    except Exception as e:
        print(type(e).__name__, e)
    assert not (api.pasta_dados() / numeros.ARQUIVO).exists()


def test_pedidos_com_descricao_somem_ao_desligar(g, monkeypatch, tmp_path):
    monkeypatch.setattr("publicacao.pacote.PASTA_PUBLICAR", tmp_path / "publicar")
    from publicacao import claude_pc

    monkeypatch.setattr(claude_pc, "abrir_pedido", lambda *a: "")
    p = Path(corrigir.mandar([A])["pedido"])
    tela.desligar()
    assert not p.exists(), p.read_text()[400:700]


def test_30_dias_sem_numeros(g):
    d = api.pasta_dados()
    velho = (datetime.now(UTC) - timedelta(days=200)).isoformat()
    comum.gravar_json(d / alcance.ARQUIVO, {"lidos": {"2026-05-01": velho}, "dias": {A: {"2026-05-01": [10, 0.1]}}})
    comum.gravar_json(d / numeros.ARQUIVO, {"conferido_em": velho, "videos": {}})
    guarda.limpar_vencidos()
    assert not (d / alcance.ARQUIVO).exists()


def test_sem_contas_nao_mostra_porcentagem_calculada(g, monkeypatch):
    monkeypatch.setattr(tela, "_config", lambda: {})
    lidos = comum.ler_json(api.pasta_dados() / videos.ARQUIVO, {})
    lidos["videos"][0].update(duracao=600, views=1, no_ar="2026-01-01T15:00:00Z", vai_ao_ar="", situacao="public")
    comum.gravar_json(api.pasta_dados() / videos.ARQUIVO, lidos)
    pontos = [[k / 100, 1 - k / 200, 0.5] for k in range(1, 101)]
    comum.gravar_json(
        api.pasta_dados() / numeros.ARQUIVO,
        {
            "conferido_em": datetime.now(UTC).isoformat(),
            "videos": {
                A: {
                    "no_ar": "2026-01-01",
                    "janelas": {"7": {"views": 300}},
                    "origem": {"dias": 7, "fontes": {"SHORTS": 200, "YT_SEARCH": 100}},
                    "curva": {"dias": 7, "pontos": pontos},
                }
            },
        },
    )
    r = tela.video(A)
    assert not any("pct" in o for o in r["origem"])


def _grava(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d), encoding="utf-8")


def test_short_refeito_com_outro_corte(tmp_path, monkeypatch):
    """O gráfico do vídeo publicado continua no corte com que ele saiu."""
    monkeypatch.setattr(comum, "PASTA_SHORTS", tmp_path)

    def faz(ini):
        corte = {"inicio": ini, "fim": ini + 30, "virada": ini + 22, "titulo": "x"}
        _grava(tmp_path / "L/cortes.json", {"versao": 4, "cortes": [corte]})
        sugestao = {"inicio": ini, "fim": ini + 30, "inicio_no_short": 2.0, "total": 35.5}
        _grava(tmp_path / "L/edicao_shorts/01_sugestao.json", {"corte": sugestao})

    faz(100)
    era = partes.ao_publicar({"projeto": "L", "n": 1, "video": str(tmp_path / "x.mp4")})
    faz(900)
    onde = {"tipo": "short", "projeto": "L", "id": "", "n": 1, "partes": era}
    assert partes.do_video({"duracao": 35}, onde)[1]["trecho"] == [100, 122]
    assert partes.do_video({"duracao": 35}, {**onde, "partes": None})[1]["trecho"] == [900, 922]
    assert partes.ao_publicar({"projeto": "nada", "n": 1, "video": "x"}) == []


def test_assistir_abre_o_episodio_certo(tmp_path, monkeypatch):
    monkeypatch.setattr(comum, "PASTA_SHORTS", tmp_path)
    for n in (1, 2):
        _grava(
            tmp_path / f"L/episodio/ep{n}/episodio.json",
            {"id": f"ep{n}", "duracao": 1800 + n * 0.5, "arquivo": f"v{n}.mp4"},
        )
        (tmp_path / f"L/episodio/ep{n}/v{n}.mp4").write_bytes(b"x")
    r = partes.no_pc({"duracao": 1801}, {"tipo": "longo", "projeto": "L", "id": "ep2", "n": None})
    assert r.endswith("v2.mp4")


def test_desligar_o_chat_para_a_leitura(g, monkeypatch):
    from test_canal_chat import COMECO, _msg

    g.live = {"id": "liveAAAAAAA", "snippet": {"liveChatId": "chat1", "actualStartTime": COMECO.isoformat()}}
    g.chat = [[_msg(k)] for k in range(1, 7)]
    cfg = {"canal_chat": True, "canal_contas": True}
    monkeypatch.setattr(chat, "carregar_config", lambda: cfg)
    monkeypatch.setattr(chat, "_dormir", lambda _s: cfg.update(canal_chat=False, canal_contas=False))  # o dono desligou
    n = chat.acompanhar(Q)
    assert n <= 1


def test_desligar_o_canal_no_meio_do_chat(g, monkeypatch):
    monkeypatch.setattr(chat, "_dormir", lambda _s: None)
    monkeypatch.setattr(chat, "carregar_config", lambda: {"canal_chat": True, "canal_contas": True})
    from test_canal_chat import COMECO, _msg

    g.live = {"id": "liveAAAAAAA", "snippet": {"liveChatId": "chat1", "actualStartTime": COMECO.isoformat()}}
    g.chat = [[_msg(1)], [_msg(2)]]
    real = g.responder

    def r(m, c, q, co, ca):
        x = real(m, c, q, co, ca)
        if "liveChat" in c and q.get("pageToken"):
            tela.desligar()  # clica com um pedido no ar
        return x

    g.responder = r
    try:
        chat.acompanhar(Q)
    except Exception as e:
        print(type(e).__name__)
    assert not list(chat.pasta().glob("*.jsonl"))
