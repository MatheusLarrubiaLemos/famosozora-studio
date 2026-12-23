# Testes da regra dos DOIS SINAIS nos melhores momentos e na retrospectiva (videos_longos/dois_sinais.py): a camera em
# destaque, o zoom, o flash e a camera lenta so entram onde o som (ou a marca do dono) confirma a reacao que o Claude leu.
import json

import pytest
from amostra_escolha import gravar_eventos
from test_1_20_0 import _momentos_serie, _serie_com_momentos

from autoedit.base import PASSO


def _live(pasta, eventos=(), volume=None):
    """Um episodio com o video, o que o detector ouviu e (se houver) o volume ja medido."""
    from autoedit import sinais_audio
    from autoedit.base import gravar_cache

    pasta.mkdir(parents=True, exist_ok=True)
    video = pasta / "ep.mp4"
    video.write_bytes(b"video de mentira")
    (pasta / "projeto.json").write_text(json.dumps({"video": str(video)}), encoding="utf-8")
    gravar_eventos(pasta, eventos, video)
    if volume is not None:
        gravar_cache(
            pasta / "analise" / sinais_audio.nome_arquivo(0.0, None), video, sinais_audio.VERSAO, {"volume": volume}
        )
    return {"ep": 1, "pasta": pasta}


def _momento(**mais):
    return {"id": "a", "ep": 1, "inicio": 100.0, "pico": 112.0, "fim": 130.0, **mais}


def test_o_som_confirma_a_reacao(tmp_path):
    from videos_longos.dois_sinais import Sons

    eventos = [{"tipo": "risada", "inicio": 111.0, "fim": 114.0}, {"tipo": "grito", "inicio": 126.4, "fim": 127.0},
               {"tipo": "silencio", "inicio": 200.0, "fim": 210.0}]  # fmt: skip
    sons = Sons([_live(tmp_path / "ep1", eventos)])
    assert sons.confirma(_momento(), 112.0) and not sons.confirma(_momento(), 105.0)
    assert not sons.confirma(_momento(), 205.0)  # silencio nao e reacao
    assert sons.confirma(_momento(marcado=True), 105.0)  # a marca do dono vale por dois sinais
    assert sons.do_momento(_momento()) == "risada aos 11 s, grito aos 26 s"
    assert not sons.confirma(_momento(ep=9), 112.0) and sons.do_momento(_momento(ep=9)) == ""  # episodio sem nada


def test_sem_o_detector_vale_o_volume_que_pula(tmp_path):
    """3 dB acima dos sons mais altos do minuto antes e do depois, por meio segundo. Fala normal nao basta."""
    from videos_longos.dois_sinais import Sons

    volume = [0.6 if k % 20 < 8 else 0.35 for k in range(int(300 / PASSO))]  # fala, pausa, fala, pausa...
    for k in range(int(112 / PASSO), int(113.5 / PASSO)):
        volume[k] = 0.75  # um grito de 1,5 s
    volume[int(150 / PASSO)] = 0.95  # um estalo de 0,1 s
    sons = Sons([_live(tmp_path / "ep1", (), volume)])
    assert sons.confirma(_momento(), 112.0) and not sons.confirma(_momento(), 80.0)
    assert not sons.confirma(_momento(), 150.0)
    assert sons.do_momento(_momento()) == ""


def test_o_studio_so_poe_efeito_onde_o_som_confirma(tmp_path):
    from videos_longos import roteiro_melhores as rm
    from videos_longos.dois_sinais import Sons

    momentos = [m for m in _momentos_serie(n_eps=1, por_ep=8) if m["ep"] == 1]
    ordem, conf = [m["id"] for m in momentos], rm.config_roteiro({"mm_zoom_min": 0, "mm_camera_min": 0}, {})
    por_id = {m["id"]: m for m in momentos}
    quem = momentos[3]
    sons = Sons([_live(tmp_path / "ep1", [{"tipo": "grito", "inicio": quem["pico"], "fim": quem["pico"] + 1}])])
    assert [e["id"] for e in rm._efeitos_do_studio(ordem, por_id, conf, sons)] == [quem["id"]]
    assert rm._efeitos_do_studio(ordem, por_id, conf) == []  # sem saber do som, nenhum


@pytest.mark.parametrize("quem", ["claude", "studio"])
def test_roteiro_da_serie_sai_so_com_efeito_confirmado(tmp_path, monkeypatch, quem):
    """O Claude pede quatro efeitos: ficam o que o detector confirma e o que o dono marcou. Ele fica sabendo do som."""
    from nucleo import claude_local
    from videos_longos import roteiro_melhores as rm

    eps = _serie_com_momentos(tmp_path, 2)
    for e in eps:
        e.update(
            _live(e["pasta"], [{"tipo": "risada", "inicio": 84.0, "fim": 88.0}] if e["ep"] == 1 else []), ep=e["ep"]
        )
    arq = eps[1]["pasta"] / "analise" / "momentos_v2.json"
    dele = json.loads(arq.read_text(encoding="utf-8"))
    dele["momentos"][0]["marcado"] = True
    arq.write_text(json.dumps(dele), encoding="utf-8")
    pedidos = []

    def claude(pedido, validar):
        pedidos.append(pedido)
        todos = {m["id"]: m for e in eps for m in json.loads((e["pasta"] / "analise" / "momentos_v2.json")
                                                              .read_text(encoding="utf-8"))["momentos"]}  # fmt: skip
        cand = [ln.split(" | ")[0] for ln in pedido.split("Candidatos (")[1].splitlines()[1:] if " | EP " in ln]
        r = rm.pelo_studio([todos[i] for i in cand], 8 * 60.0, {}, {}, "S", rm.config_roteiro({}, {}))
        fortes = [i for i in r["ordem"] if i.endswith("_01")]  # pico aos 85 s: risada no ep. 1, marca no ep. 2
        outro = next(i for i in r["ordem"] if not i.endswith("_01"))
        r["efeitos"] = [{"id": fortes[0], "tipo": "camera", "tempo": 25}, {"id": fortes[1], "tipo": "zoom", "tempo": 25},
                        {"id": outro, "tipo": "zoom", "tempo": 25}, {"id": outro, "tipo": "lento", "tempo": 25}]  # fmt: skip
        assert validar(r) == [], validar(r)
        return r

    if quem == "studio":
        monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    r = rm.montar(tmp_path, eps, {"jogo": "Jogo"}, "Série", pedir=claude if quem == "claude" else None, cfg={})
    cameras = [(e["id"], e["tipo"]) for e in rm.guardado(tmp_path)["efeitos"] if e["tipo"] in ("camera", "zoom")]
    assert {i for i, _ in cameras} <= {"ep01_01", "ep02_01"} and cameras
    if quem == "claude":
        assert len(cameras) == 2 and [e["tipo"] for e in r["efeitos"]] == ["camera", "zoom"]  # o lento sem som sai
        assert any("2 efeitos de reação ficaram de fora" in a for a in r["avisos"])
        assert "som: risada aos 24 s" in pedidos[0] and "só no instante de uma reação" in pedidos[0]
    else:
        assert not any("ficou de fora: o som" in a for a in r["avisos"])


def test_retrospectiva_segue_a_mesma_regra(tmp_path, monkeypatch):
    from test_retrospectiva import PROJETO, _ano, _resposta

    from nucleo import claude_local
    from videos_longos import roteiro_retrospectiva as rr

    fontes = _ano(7, jogos=6, lives=20, raiz=tmp_path)
    certa, cands, *_ = _resposta(fontes)
    quem = next(m for m in cands if m["id"] in json.dumps(certa["blocos"]))
    outro = next(m for m in cands if m["id"] in json.dumps(certa["blocos"]) and m["ep"] != quem["ep"])
    live = next(f for f in fontes if f["ep"] == quem["ep"])
    live.update(
        _live(live["pasta"], [{"tipo": "susto", "inicio": quem["pico"], "fim": quem["pico"] + 1}]), ep=quem["ep"]
    )
    certa["efeitos"] = [
        {"id": m["id"], "tipo": "zoom", "tempo": round(m["pico"] - m["inicio"], 1)} for m in (quem, outro)
    ]
    pedidos = []

    def pedir(pedido, validar):
        pedidos.append(pedido)
        assert not [e for e in validar(certa) if "efeito" in e]
        return certa

    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    (tmp_path / "ano").mkdir()
    rot = rr.montar(tmp_path / "ano", fontes, {}, PROJETO, pedir=pedir)
    assert [e["id"] for e in rot["efeitos"]] == [quem["id"]] and "som: susto aos" in pedidos[0]
    assert any("1 efeito de reação ficou de fora" in a for a in rot["avisos"])
