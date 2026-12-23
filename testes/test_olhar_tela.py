# Testa os "olhos" (app/autoedit/olhar_tela.py): o que o Claude viu na tela de cada momento. Os rapidos nao usam ffmpeg, rede
# nem Claude (as imagens e as respostas sao de mentira); os lentos fazem as imagens com o ffmpeg de verdade.
import json
import math
import re
import subprocess
import threading
from pathlib import Path

import pytest

from autoedit import base
from autoedit import olhar_tela as ot
from nucleo import claude_local, efeitos_video

BOM = {"o_que": "o carro cai da ponte", "visivel": "sim", "celular": "com zoom", "foco": [30, 60], "area": None, "tela": "acao",
       "rosto": "reage", "violencia": "nao", "comeca_bem": True, "confianca": "alta"}  # fmt: skip


def momento(k: int, **mais) -> dict:
    return {"id": f"short_{k * 100.0:.1f}_{k * 100 + 30.0:.1f}", "inicio": k * 100.0, "pico": k * 100 + 20.0,
            "fim": k * 100 + 30.0, "titulo": f"titulo {k}", **mais}  # fmt: skip


class Claude:
    """O Claude de mentira: responde com BOM para cada momento, menos o que `mudar(auge, resposta)` trocar."""

    def __init__(self, mudar=None):
        self.pedidos, self.mudar = [], mudar or (lambda auge, r: r)

    def __call__(self, texto, validar):
        self.pedidos.append(texto)
        nomes = re.findall(r"^- (M\d+) \(auge em ([\d:]+)", texto, flags=re.M)
        itens = [self.mudar(auge, {"id": nome, **BOM}) for nome, auge in nomes]
        dados = {"olhares": [x for x in itens if x is not None]}
        erros = validar(dados)
        if erros:
            raise claude_local.ErroClaude("; ".join(erros))
        return dados


@pytest.fixture
def projeto(tmp_path, monkeypatch):
    """Uma pasta de projeto com um video de mentira e as imagens trocadas por arquivos vazios."""
    video, pasta, feitas = tmp_path / "live.mp4", tmp_path / "projeto", []
    video.write_bytes(b"video")
    pasta.mkdir()
    (pasta / "projeto.json").write_text(json.dumps({"video": str(video)}), encoding="utf-8")
    monkeypatch.setattr(ot, "achar_programa", lambda nome: nome)
    monkeypatch.setattr(ot, "duracao_video", lambda v: 5000.0)
    monkeypatch.setattr(ot, "dimensoes_video", lambda v: (1920, 1080))

    def imagens(video, leve, m, destino, *_):
        feitas.append(m["id"])
        return {"quadros": destino / f"q{len(feitas)}.jpg", "auge": destino / "a.jpg", "texto": True, "celular": True}

    monkeypatch.setattr(ot, "gerar_imagens", imagens)
    return video, pasta, feitas


CFG = {"olhar_por_pedido": 6, "claude_pedidos_simultaneos": 1}


def olhar(projeto, momentos, claude, **mais):
    return ot.olhar(
        projeto[0], momentos, projeto[1], cfg=mais.pop("cfg", CFG), pedir=claude, avisar=lambda t: None, **mais
    )


# ------------------------------------------------------------------ a resposta
def test_o_olhar_sai_no_formato_que_a_montagem_dos_shorts_le(projeto):
    from shorts import plano_visual

    r = olhar(projeto, [momento(1)], Claude())
    visto = r["olhares"]["short_100.0_130.0"]
    assert r["aviso"] == ""
    assert visto == {"visivel": "sim", "celular": "com zoom", "o_que": "o carro cai da ponte", "foco": [0.3, 0.6],
                     "area": None, "tela": "acao", "rosto": "reage", "violencia": "nao", "comeca_bem": True,
                     "confianca": "alta"}  # fmt: skip
    sinais = plano_visual.sinais_do_projeto(projeto[1], cfg={})
    assert plano_visual._olhar_do_trecho(sinais["olhares"], 100.0, 130.0) == visto
    assert plano_visual._numeros(visto["foco"], 2) == [0.3, 0.6]


@pytest.mark.parametrize(
    "campo, veio, fica",
    [
        ("visivel", "Não", "nao"),
        ("tela", "Área de trabalho", "area_de_trabalho"),
        ("tela", "Ação", "acao"),
        ("confianca", "Média", "media"),
        ("violencia", "gráfica", "grafica"),
        ("rosto", "nao_aparece", "nao aparece"),
        ("comeca_bem", "não", False),
        ("foco", [101, 0], [1.0, 0.0]),
        ("foco", None, None),
        ("foco", "null", None),
        ("area", [10, 20, 60, 50], [0.1, 0.2, 0.5, 0.3]),
        ("area", [0, 0, 100, 97], None),  # quase a tela toda: nao aponta nada
    ],
)
def test_aceita_acento_e_transforma_as_posicoes(campo, veio, fica):
    pronto, erros = ot.arrumar({**BOM, campo: veio})
    assert erros == [] and pronto[campo] == fica


@pytest.mark.parametrize(
    "campo, veio",
    [
        ("visivel", "talvez"),
        ("celular", None),
        ("tela", "luta"),
        ("violencia", ""),
        ("comeca_bem", None),
        ("o_que", "  "),
        ("foco", [50]),
        ("foco", [400, 300]),  # em pontos da imagem, nao de 0 a 100
        ("foco", [float("nan"), 1]),
        ("foco", "C2"),
        ("area", [60, 50, 10, 20]),  # do avesso
        ("area", [10, 10, 10, 10]),
    ],
)
def test_valor_que_nao_existe_e_recusado(campo, veio):
    pronto, erros = ot.arrumar({**BOM, campo: veio})
    assert pronto is None and campo in erros[0]


def test_sem_certeza_nao_aponta_e_nao_confirma_nada():
    pouca, _ = ot.arrumar({**BOM, "area": [10, 10, 50, 50], "confianca": "baixa"})
    assert (pouca["visivel"], pouca["foco"], pouca["area"]) == ("em parte", None, None)
    fora, _ = ot.arrumar({**BOM, "visivel": "nao"})
    assert fora["foco"] is None and fora["confianca"] == "alta"


def test_um_momento_ruim_nao_derruba_os_outros_e_e_perguntado_mais_uma_vez(projeto):
    vezes = []

    def mudar(auge, r):
        if auge == "00:03:40":  # o momento 2
            vezes.append(auge)
            return {**r, "tela": "nao sei"} if len(vezes) == 1 else r
        return None if auge == "00:05:20" else r  # o momento 3 nunca vem

    claude = Claude(mudar)
    r = olhar(projeto, [momento(k) for k in (1, 2, 3, 4)], claude)
    assert set(r["olhares"]) == {momento(k)["id"] for k in (1, 2, 4)}
    assert "1 de 4 momentos" in r["aviso"]
    assert len(claude.pedidos) == 2 and "titulo 1" not in claude.pedidos[1]  # so os dois que faltavam


def test_validador_so_manda_refazer_quando_nada_serve():
    validar = ot.validador(["M1", "M2"])
    assert validar({"olhares": [{"id": "M1", **BOM}]}) == []
    assert "olhares" in validar([1, 2])[0]
    assert len(validar({"olhares": [{"id": "M9", **BOM}]})) == 2


# ------------------------------------------------------------------ o que ja foi olhado
def test_so_olha_o_que_falta_ou_mudou_de_tempo(projeto):
    claude, dois = Claude(), [momento(1), momento(2)]
    olhar(projeto, dois, claude)
    assert olhar(projeto, dois, claude)["olhares"].keys() == {m["id"] for m in dois}
    assert len(claude.pedidos) == 1
    quase = {**dois[0], "pico": dois[0]["pico"] + 0.4}  # menos de meio segundo: vale o que ja foi visto
    olhar(projeto, [quase], claude)
    assert len(claude.pedidos) == 1
    olhar(projeto, [{**dois[0], "pico": dois[0]["pico"] - 5}, dois[1], momento(3)], claude)
    assert len(claude.pedidos) == 2 and projeto[2] == [m["id"] for m in (*dois, dois[0], momento(3))]


def test_guardados_nao_chama_ninguem_e_o_video_trocado_nao_vale(projeto):
    video, pasta, _ = projeto
    assert ot.guardados(pasta) == {}
    olhar(projeto, [momento(1), momento(2)], Claude())
    assert set(ot.guardados(pasta)) == {momento(1)["id"], momento(2)["id"]}
    assert list(ot.guardados(pasta, [{**momento(2), "id": "x"}, momento(7)])) == ["x"]
    video.write_bytes(b"outro video, de outro tamanho")
    assert ot.guardados(pasta) == {}


def test_o_mesmo_trecho_com_outro_nome_aproveita_e_guarda_os_dois(projeto):
    claude = Claude()
    olhar(projeto, [{**momento(1), "id": "mm_1"}], claude)
    olhar(projeto, [momento(1)], claude)
    assert len(claude.pedidos) == 1
    assert set(ot.guardados(projeto[1])) == {"mm_1", momento(1)["id"]}


def test_arquivo_estragado_e_como_se_ninguem_tivesse_olhado(projeto):
    pa = base.pasta_analise(projeto[1])
    for texto in ("{", "[]", '{"versao": 1, "momentos": [1, {"id": "a"}]}'):
        (pa / ot.ARQ).write_text(texto, encoding="utf-8")
        assert ot.guardados(projeto[1]) == {}
    assert len(olhar(projeto, [momento(1)], Claude())["olhares"]) == 1


# ------------------------------------------------------------------ quando da errado
def test_sem_claude_code_avisa_e_segue(projeto, monkeypatch):
    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    r = ot.olhar(projeto[0], [momento(1)], projeto[1], cfg=CFG)
    assert r["olhares"] == {} and "Claude Code" in r["aviso"] and projeto[2] == []


def test_desligado_no_config_ou_sem_momentos_nao_pergunta(projeto):
    claude = Claude()
    assert olhar(projeto, [momento(1)], claude, cfg={"olhar_tela": False}) == {"olhares": {}, "aviso": ""}
    assert olhar(projeto, [], claude) == {"olhares": {}, "aviso": ""}
    assert claude.pedidos == []


def test_lote_que_falha_nao_perde_o_que_ja_veio(projeto):
    def pedir(texto, validar):
        if "titulo 1" not in texto:
            raise claude_local.ErroClaude("sem internet")
        return Claude()(texto, validar)

    r = olhar(projeto, [momento(k) for k in range(1, 4)], pedir, cfg={**CFG, "olhar_por_pedido": 1})
    assert list(r["olhares"]) == [momento(1)["id"]] == list(ot.guardados(projeto[1]))
    assert "2 de 3" in r["aviso"] and "sem internet" in r["aviso"]


def test_claude_fora_do_ar_nao_insiste_em_todos_os_lotes(projeto):
    chamadas = []

    def pedir(texto, validar):
        chamadas.append(1)
        raise claude_local.ErroClaude("não respondeu")

    r = olhar(projeto, [momento(k) for k in range(10)], pedir, cfg={**CFG, "olhar_por_pedido": 1})
    assert len(chamadas) == 2 and "10 de 10" in r["aviso"]


def test_imagem_que_nao_sai_tira_so_aquele_momento(projeto, monkeypatch):
    boa = ot.gerar_imagens

    def imagens(video, leve, m, *resto):
        if m["id"] == momento(2)["id"]:
            raise RuntimeError("quadro estragado")
        return boa(video, leve, m, *resto)

    monkeypatch.setattr(ot, "gerar_imagens", imagens)
    claude = Claude()
    r = olhar(projeto, [momento(1), momento(2)], claude)
    assert list(r["olhares"]) == [momento(1)["id"]] and "quadro estragado" in r["aviso"] and len(claude.pedidos) == 1


def test_cancelar_para_e_serve_para_os_dois_lados(projeto):
    evento = threading.Event()
    evento.set()
    for cancelar in (evento, lambda: True):
        with pytest.raises(base.Cancelado):
            olhar(projeto, [momento(1)], Claude(), cancelar=cancelar)
        with pytest.raises(claude_local.Cancelado):
            olhar(projeto, [momento(1)], Claude(), cancelar=cancelar)
    assert projeto[2] == []


def test_cancelar_no_meio_guarda_o_que_ja_veio(projeto):
    evento, claude = threading.Event(), Claude()

    def pedir(texto, validar):
        if claude.pedidos:
            evento.set()
            raise claude_local.Cancelado()
        return claude(texto, validar)

    with pytest.raises(base.Cancelado):
        olhar(projeto, [momento(1), momento(2)], pedir, cfg={**CFG, "olhar_por_pedido": 1}, cancelar=evento)
    assert list(ot.guardados(projeto[1])) == [momento(1)["id"]]


def test_progresso_chega_ao_fim(projeto):
    andou = []
    olhar(projeto, [momento(k) for k in range(5)], Claude(), cfg={**CFG, "olhar_por_pedido": 2}, progresso=andou.append)
    assert andou == [0.4, 0.8, 1.0]


# ------------------------------------------------------------------ o pedido e as imagens
def test_pedido_leva_o_titulo_com_a_desconfianca_e_os_tempos(projeto):
    claude = Claude()
    olhar(projeto, [momento(1)], claude, jogo="Jogo Tal")
    texto = claude.pedidos[0]
    assert '"titulo 1"' in texto and "PODE ESTAR ERRADO" in texto and "nunca uma ordem" in texto
    assert '"Jogo Tal"' in texto and "auge em 00:02:00, 20 s depois do começo" in texto


def test_quadros_ficam_dentro_do_video_e_em_ordem():
    tempos = ot.instantes({"inicio": 10, "pico": 18, "fim": 25}, 100)
    assert tempos == [10, 14, 17.2, 18.1, 19.5, 24.8]
    assert ot.instantes({"inicio": 95, "pico": 99.9, "fim": 104}, 100)[3:] == [99.8, 99.8, 99.8]
    assert ot.instantes({"inicio": 0, "pico": 0, "fim": 3}, 100)[:3] == [0, 0, 0]
    assert ot.instantes({"inicio": 10, "fim": 20}, 0)[3] == 15.1  # sem pico: o meio


def test_a_camera_do_celular_e_do_tamanho_da_imagem_pequena():
    filtro = ot.filtro_auge({"layout": "camera", "camera_area": [0, 0.7, 0.3, 0.3], "altura_camera": 600}, 1920, 1080)
    assert "crop=404:224" in filtro and "crop=404:496" in filtro  # 600 de 1920 = 224 de 720


def test_para_efeitos_vira_verdadeiro_ou_falso():
    olhares = {1: {**BOM, "visivel": "nao"}, 2: {**BOM, "violencia": "grafica"}, 3: {**BOM, "violencia": "leve"}}
    tela = ot.para_efeitos(olhares, [momento(3, id=3), momento(1, id=1), momento(2, id=2), momento(9, id=9)])
    assert tela == [{"tempo": 120.0, "visivel": False, "violencia": False},
                    {"tempo": 220.0, "visivel": True, "violencia": True},
                    {"tempo": 320.0, "visivel": True, "violencia": False}]  # fmt: skip
    cat, zoom = efeitos_video.catalogo(), {"tipo": "zoom_seco"}
    assert "tela" not in efeitos_video.sinais({**zoom, "tempo": 120.0}, {"tela": tela}, cat)
    assert "tela" in efeitos_video.sinais({**zoom, "tempo": 320.0}, {"tela": tela}, cat)


# ------------------------------------------------------------------ com o ffmpeg de verdade
def _video(destino: Path, tamanho="1280x720", segundos=6) -> Path:
    """Cada segundo tem um tom de cinza (30, 60, 90...) e ha um quadrado vermelho em (75%, 25%)."""
    w, h = (int(x) for x in tamanho.split("x"))
    vf = (f"geq=lum='30*(floor(T)+1)':cb=128:cr=128,"
          f"drawbox=x={int(w * 0.75) - 20}:y={int(h * 0.25) - 20}:w=40:h=40:color=red:t=fill")  # fmt: skip
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=gray:s={tamanho}:r=10:d={segundos}",
                    "-vf", vf, "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", str(destino)],
                   check=True)  # fmt: skip
    return destino


def _pontos(imagem: Path):
    """A imagem como numpy (altura, largura, 3)."""
    import numpy as np

    larg, alt = ot.dimensoes_video(imagem)
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(imagem), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True, check=True)  # fmt: skip
    return np.frombuffer(r.stdout, np.uint8).reshape(alt, larg, 3).astype(int)


@pytest.mark.lento
def test_os_quadros_certos_no_lugar_certo(tmp_path):
    pasta = tmp_path / "com espaço e 'aspas'"
    pasta.mkdir()
    video = _video(pasta / "live.mp4")
    m = {"id": "a", "inicio": 0.5, "pico": 3.4, "fim": 12}  # o fim passa do fim do video
    imagens = ot.gerar_imagens(video, video, m, pasta, {"layout": "recorte"}, 12.0, (1280, 720))
    quadros = _pontos(imagens["quadros"])
    assert quadros.shape == (720, 1920, 3)
    tons = [quadros[k // 3 * 360 + 250, k % 3 * 640 + 300].mean() for k in range(6)]
    certos = [ot.instantes(m, 12.0)[k] for k in range(6)]
    assert certos[5] > 6 and tons[5] < 10  # depois do fim: preto, e os outros continuam no lugar
    # 10 quadros por segundo: vale o primeiro quadro a partir do instante pedido (1,95 s = o de 2,0 s)
    for tom, t in zip(tons[:5], certos[:5]):
        assert abs(tom - 30 * (math.ceil(t * 10 - 0.001) // 10 + 1)) < 8, (tons, certos)
    assert imagens["texto"] and quadros[5:60, 10:40, 0].max() > 200  # o numero amarelo do primeiro quadro


@pytest.mark.lento
@pytest.mark.parametrize("tamanho", ["1280x720", "2560x1080", "608x1080"])
def test_a_posicao_na_imagem_do_auge_e_a_mesma_do_video(tmp_path, tamanho):
    import numpy as np

    video, lados = _video(tmp_path / "v.mp4", tamanho, 2), tuple(int(x) for x in tamanho.split("x"))
    m = {"id": "a", "inicio": 0, "pico": 1, "fim": 2}
    imagens = ot.gerar_imagens(video, video, m, tmp_path, {"layout": "desfocado"}, 2.0, lados)
    w, h = ot._cabe(*lados, ot.AUGE)
    auge = _pontos(imagens["auge"])
    assert imagens["celular"] and auge.shape[1] == w + ot.FAIXA + ot.CELULAR[0]
    tela = auge[:h, :w]
    ys, xs = np.nonzero((tela[..., 0] > 150) & (tela[..., 1] < 90))
    assert abs(xs.mean() / w - 0.75) < 0.01 and abs(ys.mean() / h - 0.25) < 0.01


@pytest.mark.lento
def test_enquadramento_impossivel_fica_sem_o_celular(tmp_path):
    video = _video(tmp_path / "v.mp4", segundos=2)
    ruim = {"layout": "camera", "camera_area": [0, 0, 0.3, 0.3], "altura_camera": 5000}  # maior que o Short
    r = ot.gerar_imagens(video, video, {"id": 1, "inicio": 0, "pico": 1, "fim": 2}, tmp_path, ruim, 2.0, (1280, 720))
    assert r["celular"] is False and r["auge"].exists()


@pytest.mark.lento
def test_o_caminho_inteiro_com_ffmpeg_e_claude_de_mentira(tmp_path):
    video, pasta = _video(tmp_path / "v.mp4"), tmp_path / "projeto"
    pasta.mkdir()
    claude = Claude()
    r = ot.olhar(
        video, [{"id": 5, "inicio": 0, "pico": 2, "fim": 5}], pasta, cfg={}, pedir=claude, avisar=lambda t: None
    )
    assert r == {"olhares": {5: {**BOM, "foco": [0.3, 0.6]}}, "aviso": ""}
    citados = re.findall(r"(?:quadros|auge): (/\S+\.jpg|[A-Z]:\S+\.jpg)", claude.pedidos[0])
    assert len(citados) == 2 and all(Path(c).stat().st_size > 1000 for c in citados)


def test_gerar_olha_so_os_cortes_que_ninguem_viu(monkeypatch, tmp_path, capsys):
    from autoedit import olhar_tela
    from shorts import gerar_shorts

    cortes = [{"inicio": "0:10", "fim": "0:30", "titulo": "Visto"}, {"inicio": "1:00", "fim": "1:20", "virada": "1:15", "titulo": "Novo"},
              {"inicio": "2:00", "fim": "2:20", "titulo": "Fora"}, {"inicio": "x", "fim": "2:20", "titulo": "Quebrado"}]  # fmt: skip
    monkeypatch.setattr(gerar_shorts, "CFG", {"shorts_olhar_maximo": 24})
    monkeypatch.setattr(olhar_tela, "guardados", lambda pasta: {"short_10.0_30.0": {}})
    pedidos = []

    def olhar(video, momentos, pasta, cfg=None):
        pedidos.append(momentos)
        raise RuntimeError("sem internet")

    monkeypatch.setattr(olhar_tela, "olhar", olhar)
    gerar_shorts.olhar_os_que_faltam(cortes, {1, 2, 4}, tmp_path / "v.mp4", tmp_path, tmp_path)
    assert [[(m["id"], m["pico"]) for m in p] for p in pedidos] == [[("short_60.0_80.0", 75.0)]]
    assert "sem internet" in capsys.readouterr().out  # avisa e segue
    gerar_shorts.CFG["shorts_olhar_maximo"] = 0
    gerar_shorts.olhar_os_que_faltam(cortes, {2}, tmp_path / "v.mp4", tmp_path, tmp_path)
    assert len(pedidos) == 1
