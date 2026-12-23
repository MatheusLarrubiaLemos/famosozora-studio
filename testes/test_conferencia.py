# PRONTO PARA PUBLICAR? (publicacao/conferencia.py e medir_video.py): o que para, o que avisa e o que so o dono pode dizer.
import shutil
import subprocess

import pytest

from autoedit import banco_momentos
from interface_web import acoes, automacao, paginas
from nucleo import comum
from nucleo.comum import gravar_json
from publicacao import conferencia, fila, medir_video

BOA = {"versao": 1, "rapido": False, "duracao": 40.0, "tem_imagem": True, "tem_som": True, "volume": -14.1, "pico": -1.6,
       "comeco_som_ms": 0.0, "fim_som_ms": 5.0, "pretos": [], "congelados": [], "silencios": [], "claroes": {"por_segundo": 0},
       "fps_constante": True}  # fmt: skip
LIMPO = {"sangue": "nao", "crianca": "nao", "carregando": "nao", "por_que": ""}


def _fala(texto, t=0.0, passo=0.5):
    return [
        {"p": p, "i": round(t + k * passo, 2), "f": round(t + k * passo + 0.4, 2)} for k, p in enumerate(texto.split())
    ]


@pytest.fixture
def live(tmp_path, monkeypatch):
    monkeypatch.setattr(comum, "PASTA_SHORTS", tmp_path / "shorts")
    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path)
    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "configuracoes")
    monkeypatch.setattr(banco_momentos, "publicados", lambda projetos: {})
    monkeypatch.setattr(acoes, "_tarefas", {})
    p = tmp_path / "shorts" / "Live do dragao"
    (p / "prontos").mkdir(parents=True)
    (p / "episodio").mkdir()
    gravar_json(p / "projeto.json", {"video": str(tmp_path / "live.mp4"), "duracao": 600, "jogo": "Mina Azul"})
    palavras = _fala("o dragao roubou meu cavalo agora", 100) + _fala("cavei reto pra baixo e perdi tudo", 300)
    gravar_json(p / "transcricao.json", {"segmentos": [{"inicio": 100, "fim": 305, "palavras": palavras}]})
    corte = {"inicio": "1:39.8", "fim": "1:50", "titulo": "O dragao", "virada": "1:41", "nota100": 80, "nota": 8}
    gravar_json(p / "cortes.json", {"versao": 4, "cortes": [corte]})
    gravar_json(p / "edicao_shorts" / "01_conferido.json", {"versao": 1, "avisos": []}) if (
        p / "edicao_shorts").mkdir() is None else None  # fmt: skip
    (p / "prontos" / "01 - O dragao.mp4").write_bytes(b"x")
    (p / "episodio" / "ep.mp4").write_bytes(b"x")
    gravar_json(p / "episodio" / "episodio.json", {"arquivo": "ep.mp4", "duracao": 210, "duracao_original": 600,
                                                   "mapa": [[0, 100, 50, 1.0], [103, 100, 290, 1.0]]})  # fmt: skip
    return p


def _short(p, titulo="O dragão roubou meu cavalo"):
    item = fila.novo_item("short", p.name, p / "prontos" / "01 - O dragao.mp4", titulo, "2099-01-05T12:00:00-03:00")
    item["n"] = 1
    return item


def _longo(p, titulo="Cavei reto e perdi tudo"):
    item = fila.novo_item("longo", p.name, p / "episodio" / "ep.mp4", titulo, "2099-01-05T18:00:00-03:00")
    item["episodio"] = {"id": "ep1", "numero": 1, "total": 1}
    return item


def _medido(item, olhar=LIMPO, **muda):
    medir_video._guardar(item["video"], medida={**BOA, **muda}, olhar=olhar, thumb=medir_video._marca_da_thumb(item))


def _por_texto(item):
    return {x["texto"]: x for x in conferencia.conferir(item, {})["itens"]}


def test_short_certo_nao_para_e_o_dono_ainda_confere_o_que_so_ele_sabe(live):
    item = _short(live)
    _medido(item)
    r = conferencia.conferir(item, {})
    assert r["medido"] and not [x for x in r["itens"] if x["ok"] is False]
    assert {x["texto"] for x in r["itens"] if x["ok"] is None} == {
        "Sem criança ou adolescente",
        "Música que o canal pode usar",
    }
    assert conferencia.que_param([item], {}) == []


def test_o_que_para_e_o_que_so_avisa(live):
    item = _short(live, "Achei um navio pirata")
    _medido(item, {**LIMPO, "sangue": "sim", "por_que": "ferimento aberto"}, volume=-20.0, comeco_som_ms=90.0,
            pretos=[{"inicio": 5.0, "fim": 6.0}], claroes={"por_segundo": 4, "trechos": [{"inicio": 8, "fim": 9}]})  # fmt: skip
    t = _por_texto(item)
    for nome in (
        "Volume no padrão do YouTube",
        "Som e imagem juntos",
        "Sem tela preta nem imagem congelada",
        "Sem clarões demais",
    ):
        assert t[nome]["para"], nome
    assert (
        t["O que o título promete está no vídeo"]["ok"] is False
        and not t["O que o título promete está no vídeo"]["para"]
    )
    assert "ferimento" in t["Sem sangue na thumb e nos 7 primeiros segundos"]["detalhe"]
    assert len(conferencia.que_param([item], {})) == 4
    assert conferencia.que_param([item], {"conferir_antes": False}) == []


def test_palavra_cortada_no_short_e_na_emenda_do_episodio(live):
    dados = comum.ler_json(live / "cortes.json")
    dados["cortes"][0]["fim"] = "1:42.2"  # no meio de "cavalo"
    gravar_json(live / "cortes.json", dados)
    t = _por_texto(_short(live))["Nenhuma palavra cortada nas emendas"]
    assert t["para"] and "no fim" in t["detalhe"]
    assert _por_texto(_longo(live))["Nenhuma palavra cortada nas emendas"]["ok"]
    ep = comum.ler_json(live / "episodio" / "episodio.json")
    ep["mapa"] = [
        [0, 50.7, 50, 1.0],
        [50.7, 1.0, 100.7, 2.0],
        [52, 100, 300.7, 1.0],
    ]  # a 1a emenda so muda a velocidade
    gravar_json(live / "episodio" / "episodio.json", ep)
    t = _por_texto(_longo(live))["Nenhuma palavra cortada nas emendas"]
    assert t["para"] and t["detalhe"].count(",") == 1 and "0:52.0" in t["detalhe"]


def test_cartao_e_outro_do_episodio_nao_sao_defeito(live):
    item = _longo(live)
    _medido(item, congelados=[{"inicio": 100.0, "fim": 103.0}, {"inicio": 204.0, "fim": 210.0}])
    assert _por_texto(item)["Sem tela preta nem imagem congelada"]["ok"]
    _medido(item, congelados=[{"inicio": 30.0, "fim": 36.0}])
    assert _por_texto(item)["Sem tela preta nem imagem congelada"]["para"]


def test_parado_so_quando_ninguem_fala(live):
    (live / "analise").mkdir()
    mov = [0.05] * 1200
    mov[120:200] = [0.0] * 80  # 60 a 100 s da live, 10 s depois do comeco do episodio
    mov[590:680] = [0.0] * 90  # 295 a 340 s: alguem fala
    gravar_json(live / "analise" / "imagem.json", {"inicio": 0.0, "passo": 0.5, "movimento": mov})
    t = _por_texto(_longo(live))["Nada parado por mais de 30 s"]
    assert t["ok"] is False and not t["para"] and t["detalhe"].count(":") == 1


def test_repetido_no_mesmo_formato_pede_motivo(live, monkeypatch):
    usos = [{"inicio": 99, "fim": 106, "tipo": "short", "video": "Live do dragao/02.mp4", "titulo": "O roubo"},
            {"inicio": 0, "fim": 600, "tipo": "episodio", "video": "Live do dragao/episodio 1", "titulo": "Episódio"}]  # fmt: skip
    monkeypatch.setattr(banco_momentos, "publicados", lambda projetos: {live.name: usos})
    item = _short(live)
    _medido(item)
    r = conferencia.conferir(item, {})
    assert r["repetido"]["mesmo"] == 61 and r["repetido"]["outro"] == 100 and r["pede_motivo"]
    assert "Falta dizer por que" in conferencia.que_param([item], {})[0]
    item["motivo_repetido"] = "Este mostra a reação da câmera"
    assert conferencia.que_param([item], {}) == []
    assert not conferencia.conferir(item, {"conferir_repetido_maximo": 70})["pede_motivo"]
    ep = _longo(live)  # o proprio episodio nao conta contra ele
    assert conferencia.conferir(ep, {})["repetido"] == {"mesmo": 0, "outro": 4, "onde": ["O roubo"]}


def test_crianca_para_e_manda_conferir_a_regra(live):
    item = _short(live)
    _medido(item, {**LIMPO, "crianca": "talvez"})
    assert _por_texto(item)["Sem criança ou adolescente"]["para"]
    _medido(item)
    gravar_json(
        live / "transcricao.json",
        {"segmentos": [{"inicio": 100, "fim": 105, "palavras": _fala("eu tenho 12 anos mano", 100)}]},
    )
    assert "12 anos" in _por_texto(item)["Sem criança ou adolescente"]["detalhe"]


def test_video_mudou_ou_thumb_nova_confere_de_novo(live, tmp_path):
    item = _short(live)
    assert medir_video.falta(item, {}) and "ainda não conferi" in conferencia.que_param([item], {})[0]
    _medido(item)
    assert not medir_video.falta(item, {})
    thumb = tmp_path / "t.png"
    thumb.write_bytes(b"png")
    assert medir_video.falta({**item, "thumb": str(thumb)}, {})
    (live / "prontos" / "01 - O dragao.mp4").write_bytes(b"outro video")
    assert medir_video.guardado(item["video"]) == {}


def test_a_ponte_mede_antes_e_a_tela_ve_o_quadro(live, monkeypatch):
    from interface_web import conferencia as tela

    rodou = []
    monkeypatch.setattr(
        tela, "rodar_script", lambda m, arq, projeto="": rodou.append((m, arq)) or type("T", (), {"id": "t5"})
    )
    item = _short(live)
    monkeypatch.setattr(paginas, "revisar_shorts", lambda *_a: paginas.abrir_revisao([item]))
    r = automacao.publicar({"p": live.name})
    assert r["tarefa"] == "t5" and not fila.itens() and rodou[0][0] == "publicacao.medir_video"
    id_ = r["revisao"]["id"]
    _medido(item)
    assert acoes.executar("conferir_medir", {"id": id_})["tarefa"] == ""
    v = acoes.executar("conferir_ver", {"id": id_, "item": item["id"]})
    assert v["medido"] and v["conferindo"] == "" and v["tipo"] == "short"
    assert "já foi fechada" in acoes.executar("conferir_ver", {"id": "x", "item": "y"})["aviso"]


def test_olhar_confere_a_resposta_e_sem_claude_segue(live, monkeypatch):
    from nucleo.claude_local import ErroClaude
    from qualidade import medidas

    monkeypatch.setattr(medidas, "folha_de_quadros", lambda v, t, destino, c: destino)
    item = _short(live)
    _medido(item, olhar=None)

    def pedir(texto, validar, pasta):
        assert (
            "V1_inicio.png" in texto and validar({"videos": []}) and validar({"videos": [{"id": "V1", "sangue": "x"}]})
        )
        r = {"videos": [{"id": "V1", **LIMPO, "carregando": "sim", "por_que": "tela de carregamento"}]}
        assert validar(r) == []
        return r

    medir_video.olhar([item], {}, pedir)
    assert "carregamento" in _por_texto(item)["O começo já mostra o jogo ou o rosto"]["detalhe"]

    def sem(*_a):
        raise ErroClaude("sem internet")

    _medido(item, olhar=None)
    avisos = []
    medir_video.olhar([item], {}, sem, avisos.append)
    assert "Olhe você" in avisos[0] and _por_texto(item)["Sem sangue na thumb e nos 7 primeiros segundos"]["ok"] is None


@pytest.mark.lento
def test_mede_um_video_de_verdade_com_defeito(live):
    if not shutil.which("ffmpeg"):
        pytest.skip("sem ffmpeg")
    item = _short(live)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=216x384:r=30:d=8", "-f", "lavfi",
                    "-i", "sine=f=440:d=8", "-vf", "drawbox=enable='between(t,3,4.5)':c=black:t=fill", "-af", "volume=-30dB",
                    "-shortest", item["video"]], check=True)  # fmt: skip
    medir_video.conferir([item], {"conferir_olhar": False})
    t = _por_texto(item)
    assert "Volume baixo" in t["Volume no padrão do YouTube"]["detalhe"] and t["Volume no padrão do YouTube"]["para"]
    assert "0:03" in t["Sem tela preta nem imagem congelada"]["detalhe"]
    assert t["Som e imagem juntos"]["ok"]
