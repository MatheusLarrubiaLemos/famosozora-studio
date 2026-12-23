# Testes das pistas de fora da transcricao (autoedit/pistas.py): o que o dono marcou durante a live e os picos do chat, e
# como elas chegam em quem escolhe os momentos (momentos_v2, melhores_momentos, triagem) e no roteiro. Tambem confere que
# o render da serie acha o volume que a analise ja mediu. Tudo com dados inventados: sem ffmpeg, modelo nem Claude.
import json
import random

import pytest

from autoedit import eventos
from autoedit import melhores_momentos as mm
from autoedit import momentos_v2 as mv
from autoedit import pistas
from autoedit.base import gravar_cache, pasta_analise
from nucleo.comum import carregar_config, gravar_json

DUR = 1800.0


@pytest.fixture
def live(tmp_path, sem_ffprobe, monkeypatch):
    """Uma live de 30 min com fala em todo minuto, sem projeto do Studio em volta."""
    from nucleo import claude_local

    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    monkeypatch.setattr(mv, "volumes", lambda *_a: [0.2] * int(DUR * 10))
    video = tmp_path / "live.mp4"
    video.write_bytes(b"video de mentira")
    pasta = tmp_path / "projeto"
    pasta.mkdir()
    segs = []
    for t in range(5, int(DUR) - 5, 4):  # cada fala e diferente: frase repetida seria tratada como inventada pelo Whisper
        ditas = [f"vai{t}", f"pula{t % 37}", f"agora{t % 11}"]
        palavras = [{"i": t + 0.6 * k, "f": t + 0.6 * k + 0.4, "p": p} for k, p in enumerate(ditas)]
        segs.append({"inicio": float(t), "fim": t + 1.8, "texto": " ".join(ditas), "palavras": palavras})
    gravar_json(pasta / "transcricao.json", {"segmentos": segs})
    linhas = [f"[{mv.tempo_txt(s['inicio'])}-{mv.tempo_txt(s['fim'])}] {s['texto']}" for s in segs]
    (pasta / "transcricao_para_claude.txt").write_text("Transcricao\n\n" + "\n".join(linhas), encoding="utf-8")
    gravar_json(pasta / "projeto.json", {"video": str(video), "duracao": DUR})
    return pasta, video


def _marcar_na_live(video, texto):
    video.with_name("live.marcas.txt").write_text(texto, encoding="utf-8")


def _arco(t, nota=7, dur=20.0):
    return {"inicio_setup": t - dur / 2, "pico": t, "fim_reacao": t + dur / 2, "nota": nota, "tipo": "fail",
            "clima": "engracado", "titulo": f"lance {t:.0f}", "por_que": "caiu", "reacao_forte": True,
            "progresso": True}  # fmt: skip


def test_ponto_marcado_que_o_claude_ignorou_vira_momento(live):
    pasta, video = live
    _marcar_na_live(video, "10:00;risada;caiu da ponte\n20:00\n")
    pedidos = []

    def claude(pedido, validar):
        pedidos.append(pedido)
        r = {"momentos": [_arco(300), _arco(1190, nota=6)], "trechos_nao_usar": []}
        assert validar(r) == []
        return r

    r = mv.marcar(pasta, video, DUR, {"ep": 1}, {}, pedir=claude)
    assert '- 00:09:15 a 00:10:10: risada, "caiu da ponte"' in pedidos[0] and "- 00:19:15 a 00:20:10\n" in pedidos[0]
    solto, novo, coberto = r["momentos"]
    assert solto["nota"] == 7 and "marcado" not in solto  # nenhuma marca perto: fica como o Claude disse
    assert novo["marcado"] and novo["fonte"] == "marca" and novo["nota"] == 8 and novo["titulo"] == "caiu da ponte"
    assert novo["inicio"] == pytest.approx(555, abs=3) and novo["fim"] == pytest.approx(610, abs=3)
    assert novo["inicio"] < novo["pico"] < novo["fim"] and novo["tipo"] == "risada"
    assert coberto["marcado"] and coberto["nota"] == 8 and coberto["fonte"] == "claude"  # a nota do dono e o minimo
    assert [m["id"] for m in r["momentos"]] == ["ep01_01", "ep01_02", "ep01_03"]


def test_marca_nova_refaz_a_escolha_e_sem_marca_nada_muda(live):
    pasta, video = live
    vezes = []

    def claude(_pedido, _validar):
        vezes.append(1)
        return {"momentos": [_arco(300)], "trechos_nao_usar": []}

    r = mv.marcar(pasta, video, DUR, {"ep": 1}, {}, pedir=claude)
    assert "pistas" not in r["ajustes"]  # o que foi guardado antes de existirem as pistas continua valendo
    mv.marcar(pasta, video, DUR, {"ep": 1}, {}, pedir=claude)
    assert len(vezes) == 1
    _marcar_na_live(video, "15:00;susto\n")
    r = mv.marcar(pasta, video, DUR, {"ep": 1}, {}, pedir=claude)
    assert len(vezes) == 2 and [m.get("marcado") for m in r["momentos"]] == [None, True]


def test_marcada_antes_de_o_studio_escutar_nao_e_pedida_de_novo_so_por_isso(live):
    """Serie analisada na 1.20.0 (sem o detector de sons): escutar os episodios agora nao pode fazer o Studio pedir
    todos ao Claude outra vez. Quem ja foi marcado COM os sons e pedido de novo se eles mudarem."""
    pasta, video = live
    pedidos = []

    def claude(pedido, _validar):
        pedidos.append(pedido)
        return {"momentos": [_arco(300)], "trechos_nao_usar": []}

    def ouvir(*sons):
        lista = [{"tipo": x, "inicio": t, "fim": t + 3.0, "pico": t + 1, "forca": 0.9, "confianca": 0.9} for x, t in sons]
        gravar_json(pasta / "analise" / "eventos.json", {"versao": eventos.VERSAO, "eventos": lista, "vozes": []})

    mv.marcar(pasta, video, DUR, {"ep": 1}, {}, pedir=claude)
    ouvir(("risada", 300.0))
    assert "[RISADA" in mv.com_marcas(pasta)[0]
    mv.marcar(pasta, video, DUR, {"ep": 1}, {}, pedir=claude)
    assert len(pedidos) == 1
    (pasta / "analise" / mv.ARQUIVO).unlink()  # agora com os sons desde o comeco
    r = mv.marcar(pasta, video, DUR, {"ep": 1}, {}, pedir=claude)
    assert len(pedidos) == 2 and "[RISADA" in pedidos[1] and r["ajustes"]["marcas"]
    ouvir(("risada", 300.0), ("grito", 700.0))
    mv.marcar(pasta, video, DUR, {"ep": 1}, {}, pedir=claude)
    assert len(pedidos) == 3 and "[GRITO" in pedidos[2]


def test_marca_na_despedida_nao_abre_a_zona_proibida(live):
    """O dono apertou o botao na despedida: a zona proibida continua fora do video."""
    pasta, video = live
    dados = json.loads((pasta / "transcricao.json").read_text(encoding="utf-8"))
    for s in dados["segmentos"]:
        if s["inicio"] > DUR - 60:
            s["texto"] = "valeu galera até o próximo vídeo tchau"
            s["palavras"] = [{"i": s["inicio"] + 0.2 * k, "f": s["inicio"] + 0.2 * k + 0.15, "p": p}
                             for k, p in enumerate(s["texto"].split())]  # fmt: skip
    gravar_json(pasta / "transcricao.json", dados)
    _marcar_na_live(video, "29:55;risada\n")
    mv.marcar(pasta, video, DUR, {"ep": 1}, {}, pedir=lambda p, v: {"momentos": [_arco(300)], "trechos_nao_usar": []})
    from autoedit import zonas as zn

    proibido = [z for z in zn.guardadas(pasta) if z["tipo"] == "despedida"]
    assert proibido
    for m in mv.guardados(pasta):
        assert all(m["fim"] <= z["inicio"] + 0.01 or m["inicio"] >= z["fim"] - 0.01 for z in proibido)


def test_sem_o_claude_a_marca_tambem_entra(live):
    pasta, video = live
    _marcar_na_live(video, "10:00;raiva;quebrou o controle\n")
    r = mv.marcar(pasta, video, DUR, {"ep": 1}, {})
    assert r["fonte"] == "sinais" and any(m.get("marcado") and 560 < m["pico"] < 600 for m in r["momentos"])
    velho = mm.classificar(video, pasta, pasta_analise(pasta))
    assert any(m.get("marcado") and m["nota"] >= 8 and m["inicio"] <= 592 <= m["fim"] for m in velho["momentos"])


def test_versao_melhores_momentos_tambem_le_as_marcas(live):
    pasta, video = live
    _marcar_na_live(video, "10:00;risada;caiu da ponte\n")
    pedidos = []

    def claude(pedido, _validar):
        pedidos.append(pedido)
        return {"momentos": [{"inicio": "00:05:00", "fim": "00:05:40", "nota": 9, "titulo": "outro"}]}

    r = mm.classificar(video, pasta, pasta_analise(pasta), pedir=claude)
    assert "caiu da ponte" in pedidos[0]
    assert [m["titulo"] for m in r["momentos"]] == ["outro", "caiu da ponte"]


def test_chat_so_da_uma_dica(live):
    pasta, video = live
    chat = [{"t": 30.0 * k, "autor": f"p{k}", "texto": "oi"} for k in range(60)]
    chat += [{"t": 900.0 + k / 2, "autor": f"q{k}", "texto": "kkkkk"} for k in range(50)]
    (pasta / "chat.jsonl").write_text("\n".join(map(json.dumps, chat)), encoding="utf-8")
    da_live = pistas.ler(pasta, video, DUR)
    assert da_live["marcas"] == [] and len(da_live["chat"]) == 1
    texto = pistas.para_o_pedido(da_live)
    assert "pessoas rindo" in texto and "pista fraca" in texto and "marcou" not in texto
    assert pistas.completar([], da_live["marcas"]) == []  # o chat sozinho nao cria momento


def test_pista_com_erro_nao_para_a_analise(live, monkeypatch):
    pasta, video = live
    from autoedit import chat_da_live, marcador

    monkeypatch.setattr(marcador, "obter", lambda *_a, **_k: 1 / 0)
    monkeypatch.setattr(chat_da_live, "picos", lambda *_a, **_k: (_ for _ in ()).throw(SystemExit(1)))
    assert pistas.ler(pasta, video, DUR) == {"marcas": [], "chat": []}


def test_completar_nunca_cruza_momentos_nem_perde_marca():
    """Sorteio: momentos e marcas em qualquer lugar. Toda marca fica coberta por um momento marcado, os momentos continuam
    em ordem e sem se cruzar, e nenhum momento do Claude some ou muda de lugar."""
    sorteio = random.Random(7)
    cfg = carregar_config()
    from autoedit import marcador

    for _ in range(300):
        momentos, t = [], 0.0
        while t < DUR - 80:
            t += sorteio.choice([0.0, 0.3, 5, 14, 60, 200])
            dura = sorteio.choice([8, 20, 60, 110])
            if t + dura < DUR:
                momentos.append(
                    {"inicio": t, "pico": t + dura / 2, "fim": t + dura, "nota": sorteio.choice([4.0, 7.0, 9.5])}
                )
            t += dura
        marcas = []
        for s in sorted(sorteio.uniform(0, DUR) for _ in range(sorteio.randrange(6))):
            a, pico, b = marcador.janela(s, cfg)
            marcas.append({"t": s, "inicio": a, "pico": pico, "fim": min(b, DUR), "tipo": "risada", "texto": ""})
        out = pistas.completar(momentos, marcas)
        assert out == sorted(out, key=lambda m: m["inicio"])
        assert all(x["fim"] <= y["inicio"] + 1e-6 for x, y in zip(out, out[1:]))
        lugares = {(m["inicio"], m["fim"]) for m in out}
        assert {(m["inicio"], m["fim"]) for m in momentos} <= lugares
        for x in marcas:
            perto = [m for m in out if m.get("marcado") and m["fim"] > x["inicio"] and m["inicio"] < x["fim"]]
            assert perto and max(m["nota"] for m in perto) >= 8
        assert all(not n.get("marcado") for n in momentos)  # a lista de quem chamou nao muda


def test_o_roteiro_fica_sabendo_o_que_o_dono_marcou():
    from videos_longos import roteiro_melhores as rm
    from videos_longos import roteiro_retrospectiva as rr

    m = {"id": "ep01_01", "ep": 1, "inicio": 0.0, "fim": 20.0, "nota": 8.0, "tipo": "fail", "titulo": "x"}
    assert rm.sobre_os_marcados([m]) == "" and "MARCADO" not in rm._linha_candidato(m)
    marcado = {**m, "marcado": True}
    assert "apertou o botão" in rm.sobre_os_marcados([m, marcado])
    assert rm._linha_candidato(marcado).endswith("MARCADO PELO DONO")
    assert rr._linha_candidato(marcado, "2026").endswith("MARCADO PELO DONO")


def test_o_render_acha_o_volume_medido_na_versao_leve(live):
    """A analise mede o som na versao leve da live; o render procurava so pelo video original e ficava sem volume."""
    from autoedit import proxy, sinais_audio
    from videos_longos import render_melhores

    pasta, video = live
    pa = pasta_analise(pasta)
    leve = proxy.arq_proxy(pa)
    leve.write_bytes(b"versao leve")
    gravar_cache(pa / "proxy.json", video, proxy.VERSAO, {})
    gravar_cache(pa / "som.json", leve, sinais_audio.VERSAO, {"volume": [0.25, 0.5]})
    sinais = render_melhores._sinais({"pasta": pasta, "video": video})
    assert sinais["volume"] == [0.25, 0.5] and sinais["passo"] == 0.1 and sinais["palavras"]
