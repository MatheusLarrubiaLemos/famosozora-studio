# A PROVA DA FASE 5 (testes/prova_do_link.py) contra um "Gemini" de mentira aqui no PC: so prova que a conta e o pedido estao certos. Se o
# Gemini de verdade ve a edicao, so a prova com a chave do dono responde.
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import prova_do_link as prova
import pytest


@pytest.fixture
def gemini(monkeypatch):
    pedidos, estado = [], {"aceita": 5, "fala": lambda a, b: []}

    class Ele(BaseHTTPRequestHandler):
        def do_POST(self):
            corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            pedidos.append((self.path, dict(self.headers), corpo))
            v = corpo["contents"][0]["parts"][0]["videoMetadata"]
            a, b = float(v["startOffset"][:-1]), float(v["endOffset"][:-1])
            certo = v["fps"] <= estado["aceita"]
            r = ({"candidates": [{"content": {"parts": [{"text": json.dumps(estado["fala"](a, b))}]}}]} if certo
                 else {"error": {"message": f"fps not supported, key {self.headers['x-goog-api-key']}"}})  # fmt: skip
            self.send_response(200 if certo else 400)
            self.end_headers()
            self.wfile.write(json.dumps(r).encode())

        def log_message(self, *a):
            pass

    s = HTTPServer(("127.0.0.1", 0), Ele)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(prova, "API", f"http://127.0.0.1:{s.server_port}")
    yield pedidos, estado
    s.shutdown()


def test_pergunta_em_pedacos_e_desce_ate_a_velocidade_que_a_api_aceita(gemini):
    pedidos, estado = gemini
    estado["fala"] = lambda a, b: [
        {"t": 3.0, "tipo": "corte"},
        {"t": 9.5, "tipo": "zoom"},
        {"t": 1, "tipo": "inventado"},
    ]
    visto, quadros = prova.perguntar("CHAVE-SECRETA", "modelo", "abc", 40.0)
    assert quadros == 5 and [p[2]["contents"][0]["parts"][0]["videoMetadata"]["fps"] for p in pedidos] == [
        24,
        12,
        8,
        5,
        5,
        5,
    ]
    # ela contou do comeco do pedaco: a hora volta para a do video
    assert visto == [(3.0, "corte"), (9.5, "zoom"), (18.0, "corte"), (24.5, "zoom"), (33.0, "corte"), (39.5, "zoom")]
    assert all("CHAVE" not in p[0] and "CHAVE" not in json.dumps(p[2]) for p in pedidos)
    with pytest.raises(prova.Recusou) as e:
        prova.chamar("CHAVE-SECRETA", "x", prova.pedido("abc", 0, 5, 24))
    assert "CHAVE" not in str(e.value)


def test_a_conta_e_o_veredito():
    certo = [(k * 2.0, "corte") for k in range(10)] + [(k * 2.0 + 1, "zoom") for k in range(10)]
    visto = [(t + 0.2, x) for t, x in certo if x == "corte"][:8] + [(t - 0.3, x) for t, x in certo if x == "zoom"][:7]
    c = prova.comparar(certo, sorted(visto) + [(100.0, "zoom")])
    assert c["corte"] == {"tem": 10, "achou": 8, "disse": 8, "inventou": 0}
    assert c["zoom"] == {"tem": 10, "achou": 7, "disse": 8, "inventou": 1}
    assert prova.veredito([c])["passou"] is True and "PASSOU" in prova.frase(prova.veredito([c]))
    assert prova.veredito([prova.comparar(certo, visto[1:])])["passou"] is False
    pouco = prova.veredito([prova.comparar(certo[:5], certo[:5])])
    assert pouco["passou"] is None and "NÃO DÁ PARA DIZER" in prova.frase(pouco)
    # dois avisos do mesmo corte: um vale, o outro e invencao
    assert prova.comparar([(5.0, "corte")], [(4.9, "corte"), (5.1, "corte")])["corte"]["inventou"] == 1


def test_so_video_publico_do_canal_e_com_arquivo():
    def v(c, **k):
        return {"codigo": c, "situacao": "public", "vai_ao_ar": "", "formato": "short", **k}

    lista = [v("a"), v("privado", situacao="private"), v("agendado", vai_ao_ar="2027-01-01"), v("sem"), v("l1", formato="longo"),
             v("l2", formato="longo"), v("live", formato="live"), *[v(f"s{k}") for k in range(5)]]  # fmt: skip
    achou = prova.escolher(lista, {}, lambda x, onde: "" if x["codigo"] == "sem" else x["codigo"] + ".mp4")
    assert [c for c, _ in achou] == ["a", "s0", "s1", "l1", "l2"]


def test_o_txt_do_dono_vai_e_volta(tmp_path):
    arq = tmp_path / "x.txt"
    prova.escrever(arq, "x", [(1.25, "corte"), (3.0, "zoom")])
    assert prova.ler_conferido(arq) == (False, [(1.25, "corte"), (3.0, "zoom")])
    arq.write_text(
        arq.read_text(encoding="utf-8").replace("conferido: nao", "conferido: sim") + "2,5 texto\n9 nada\n",
        encoding="utf-8",
    )
    assert prova.ler_conferido(arq) == (True, [(1.25, "corte"), (2.5, "texto"), (3.0, "zoom")])


@pytest.mark.lento
def test_as_medidas_viram_pontos(tmp_path):
    """Com um video de verdade: o formato que o medidor devolve e o que a prova le."""
    import amostra_referencia as am

    from aprendizado import medir_referencia as mr

    r = am.roteiro(5, 30.0)
    video = tmp_path / "v.mp4"
    am.gerar(r, video)
    visto = mr.ver(video)
    p = prova.pontos(mr.juntar(visto["olho"], visto["duracao"], mr.ouvir(video), [], []))
    assert {"corte", "zoom"} <= {x for _, x in p} and p == sorted(p)
