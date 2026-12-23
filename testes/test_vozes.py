# Testa quem fala ao mesmo tempo (app/autoedit/vozes.py). Os rapidos usam um ouvido de mentira (sem ffmpeg, rede ou modelo);
# o lento le faixas de som de verdade com o ffmpeg.
import math
import subprocess
import threading

import pytest

from autoedit import base, eventos, vozes

np = pytest.importorskip("numpy")
DQ = 0.02


class Ouvido:
    """O som de mentira diz tudo: cada amostra vale quantas vozes ha naquele instante (0, 1 ou 2)."""

    def __init__(self):
        self.ouviu = []

    def chances(self, som):
        quadros = som[:: int(DQ * vozes.TAXA)]
        return (quadros >= 1) * 0.9, (quadros >= 2) * 0.8, DQ

    def quem(self, som):
        self.ouviu.append(len(som) / vozes.TAXA)
        out = []
        for n, voz in ((1, 7), (2, 3)):  # numeros quaisquer: quem usa quer 1, 2, 3 em ordem de aparecer
            for a, b in eventos._corridas(som >= n):
                out.append((a / vozes.TAXA, b / vozes.TAXA, voz))
        return sorted(out)


@pytest.fixture
def live(tmp_path, monkeypatch):
    """Live de 600 s: fala de 0 a 300, duas vozes juntas de 10 a 14, de 16 a 17 e de 200 a 200,05 (um estalo)."""
    video, pasta, pedidos = tmp_path / "live.mp4", tmp_path / "projeto", []
    video.write_bytes(b"video")
    pasta.mkdir()
    t = np.arange(0, 600, 1 / vozes.TAXA)
    mistura = (t < 300).astype(np.float32)
    for a, b in ((10, 14), (16, 17), (200, 200.05)):
        mistura[(t >= a) & (t < b)] = 2
    faixas = {0: mistura}

    def som(video, faixa, inicio, dura):
        pedidos.append((faixa, inicio, dura))
        return faixas[faixa][int(inicio * vozes.TAXA) : int((inicio + dura) * vozes.TAXA)]

    monkeypatch.setattr(vozes, "_som", som)
    monkeypatch.setattr(eventos, "_faixas_de_som", lambda v: (len(faixas), 600.0))
    return video, pasta, pedidos, faixas


def ouvir(live, janelas, **mais):
    mais.setdefault("ouvido", Ouvido())
    return vozes.ao_mesmo_tempo(
        live[0], janelas, live[1], cfg=mais.pop("cfg", {}), avisar=mais.pop("avisar", print), **mais
    )


def sons_da_live(live, lista, microfone=None):
    dados = {"duracao": 600.0, "microfone": microfone, "eventos": lista}
    base.gravar_cache(base.pasta_analise(live[1]) / eventos.ARQ_EVENTOS, live[0], eventos.VERSAO, dados)


def test_uma_resposta_por_janela_na_mesma_ordem(live):
    fim, comeco, silencio, fora = ouvir(live, [(100, 130), (5, 25), (400, 420), (700, 710)])
    assert (comeco["inicio"], comeco["fim"], comeco["vozes"], comeco["juntas_s"]) == (5, 25, 2, 5.0)
    assert comeco["juntas"] == [[10, 14], [16, 17]]
    assert [x[2] for x in comeco["trechos"]] == [1, 2, 2] and comeco["trechos"][1] == [10, 14, 2]
    assert (fim["inicio"], fim["vozes"], fim["juntas_s"], fim["trocas_min"]) == (100, 1, 0, 0)
    for vazia in (silencio, fora):  # sem fala, ou depois do fim do video
        assert (vazia["vozes"], vazia["juntas_s"], vazia["forca"], vazia["trechos"]) == (0, 0, 0, [])


def test_estalo_nao_conta_como_duas_vozes(live):
    assert ouvir(live, [(190, 210)])[0]["juntas"] == []


def test_janela_comprida_vai_em_pedacos_e_os_tempos_continuam_os_da_live(live):
    ouvido, andou = Ouvido(), []
    v = ouvir(live, [(0, 290)], ouvido=ouvido, progresso=andou.append)[0]
    assert [p[1:] for p in live[2]] == [(0, 120), (120, 120), (240, 50)] and max(ouvido.ouviu) <= vozes.PEDACO_S
    assert v["juntas_s"] == 5.0 and v["trechos"][-1][:2] == [240, 290] and andou == [1.0]


def test_sem_riso_nem_grito_perto_vale_menos(live):
    assert ouvir(live, [(5, 25)])[0]["forca"] == 0.5  # 5 s em 20 = cheia; ninguem ouviu a live: metade
    sons_da_live(live, [{"tipo": "risada", "inicio": 27.0, "fim": 29.0, "forca": 0.8}])
    assert (
        vozes.guardadas(live[1], live[0])[0]["forca"] == 1.0
    )  # a escuta veio depois e o que estava guardado aproveita
    sons_da_live(live, [{"tipo": "silencio", "inicio": 20.0, "fim": 24.0, "forca": 1}])
    assert ouvir(live, [(5, 25)], cfg={"vozes_sem_reacao": 0.2})[0]["forca"] == 0.2


def test_guarda_e_so_ouve_o_que_falta(live):
    assert vozes.guardadas(live[1], live[0]) == []
    primeira = ouvir(live, [(5, 25)])
    del live[2][:]
    assert ouvir(live, [(100, 110), (5, 25), (5.02, 25)])[1] == primeira[0]
    assert [p[1] for p in live[2]] == [100]
    assert [v["inicio"] for v in vozes.guardadas(live[1], live[0])] == [5, 100]
    ouvir(live, [(5, 25)], cfg={"vozes_limiar_junto": 0.9})  # mudou o ajuste: ouve de novo
    assert live[2][-1][1] == 5
    live[0].write_bytes(b"outro video qualquer")
    assert vozes.guardadas(live[1], live[0]) == []


def test_marcas_juntam_o_que_esta_perto_e_nao_repetem(live):
    lista = ouvir(live, [(5, 25), (0, 15), (190, 210)])  # a primeira e a segunda se cruzam
    assert vozes.marcas(lista) == [(10, 17, "[2 VOZES]")]
    solto = {"vozes": 3, "juntas": [[50.0, 50.5]]}
    assert vozes.marcas([solto]) == []  # meio segundo sozinho nao ganha marca
    assert vozes.marcas([{"vozes": 3, "juntas": [[50.0, 51.0], [70.0, 71.0]]}]) == [
        (50.0, 51.0, "[3 VOZES]"),
        (70.0, 71.0, "[3 VOZES]"),
    ]
    assert vozes.juntas_em(lista, 12, 16.5) == 2.5 and vozes.juntas_em(lista, 0, 600) == 5.0


def test_as_marcas_entram_na_escolha_dos_shorts(live):
    """shorts/material.py ja procura o vozes.json: confere que o formato serve."""
    from types import SimpleNamespace

    from shorts import material

    ouvir(live, [(5, 25)])
    assert material._vozes(SimpleNamespace(video=live[0], pasta=live[1], eventos=[], fim=60.0, cfg={})) == [
        (10.0, 17.0, "[2 VOZES]")
    ]


def test_microfone_separado_e_voz_na_outra_faixa(live):
    t = np.arange(0, 600, 1 / vozes.TAXA)
    live[3][1] = ((t >= 50) & (t < 60)).astype(np.float32)  # o microfone
    live[3][2] = ((t >= 55) & (t < 65)).astype(np.float32)  # jogo + Discord
    assert ouvir(live, [(45, 70)])[0]["juntas_s"] == 0  # sem saber qual e o microfone: so a mistura
    sons_da_live(live, [], microfone=1)
    v = ouvir(live, [(45, 70)])[0]
    assert v["juntas"] == [[55, 60]] and v["vozes"] == 2
    del live[3][2]  # so mistura e microfone: volta a usar so a mistura
    assert ouvir(live, [(45, 70)])[0]["juntas_s"] == 0


def test_erro_vira_lista_vazia_e_aviso(live, monkeypatch):
    avisos = []

    def quebrado(*a):
        raise OSError("sem internet")

    monkeypatch.setattr(vozes, "Ouvido", quebrado)
    assert ouvir(live, [(0, 10)], ouvido=None, avisar=avisos.append) == [] and "sem internet" in avisos[0]
    monkeypatch.setattr(vozes, "Ouvido", lambda *a: (_ for _ in ()).throw(SystemExit(1)))
    assert ouvir(live, [(0, 10)], ouvido=None, avisar=avisos.append) == []
    monkeypatch.setattr(eventos, "_faixas_de_som", lambda v: (0, 600.0))
    assert ouvir(live, [(0, 10)], avisar=avisos.append) == [] and "não tem som" in avisos[-1]


def test_desligado_ou_sem_janelas_nao_ouve(live):
    assert ouvir(live, []) == [] and ouvir(live, [(0, 10)], cfg={"vozes_contar": False}) == [] and live[2] == []


def test_cancelar_no_meio_guarda_as_janelas_prontas(live):
    evento = threading.Event()
    with pytest.raises(base.Cancelado):
        ouvir(live, [(5, 25), (100, 120)], cancelar=evento, progresso=lambda f: evento.set())
    assert [v["inicio"] for v in vozes.guardadas(live[1], live[0])] == [5]


def test_as_chances_de_cada_quadro_ficam_no_segundo_certo():
    """O modelo ouve 10 s por vez, de 5 em 5: as partes que se cruzam precisam cair no mesmo lugar."""

    class Sessao:
        def run(self, _, entrada):
            som = entrada["x"][0, 0]
            nivel = som[(np.arange(589) * len(som) / 589).astype(int)]
            p = np.full((589, 7), 1e-6)
            p[np.arange(589), np.where(nivel >= 2, 5, np.where(nivel >= 1, 2, 0))] = 1
            return [np.log(p)[None]]

    ouvido = vozes.Ouvido.__new__(vozes.Ouvido)
    ouvido.sessao, ouvido.entrada = Sessao(), "x"
    for dura in (3.0, 10.0, 27.3):
        som = np.ones(int(dura * vozes.TAXA), np.float32)
        som[int(1.5 * vozes.TAXA) : int(2.5 * vozes.TAXA)] = 2
        som[int((dura - 0.4) * vozes.TAXA) :] = 0
        fala, duas, dq = ouvido.chances(som)
        assert len(fala) == math.ceil(dura / dq)
        ((a, b),) = vozes._corridas(duas > 0.5, dq)
        assert abs(a - 1.5) < 0.05 and abs(b - 2.5) < 0.05
        assert abs(vozes._corridas(fala > 0.5, dq)[-1][1] - (dura - 0.4)) < 0.05


@pytest.mark.lento
def test_le_a_faixa_certa_no_segundo_certo(tmp_path):
    video = tmp_path / "com espaço.mkv"
    tons = [f"aevalsrc='0.5*sin(2*PI*{hz}*t)*gt(t,{a})':s=48000:d=4" for hz, a in ((400, 0), (900, 2))]
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for tom in tons:
        cmd += ["-f", "lavfi", "-i", tom]
    subprocess.run([*cmd, "-map", "0:a", "-map", "1:a", "-c:a", "pcm_s16le", str(video)], check=True)

    def tom_de(som):
        return np.abs(np.fft.rfft(som)).argmax() * vozes.TAXA / len(som)

    assert abs(tom_de(vozes._som(video, 0, 1, 1)) - 400) < 5
    segunda = vozes._som(video, 1, 1, 2)  # do segundo 1 ao 3: o som desta faixa comeca no 2
    assert len(segunda) == 2 * vozes.TAXA and np.abs(segunda[: vozes.TAXA - 200]).max() < 0.01
    assert abs(tom_de(segunda[vozes.TAXA :]) - 900) < 5
    assert len(vozes._som(video, 0, 50, 1)) == 0  # depois do fim


def test_so_ouve_em_volta_das_reacoes_mais_fortes_e_ate_o_teto():
    from shorts.material import janelas_das_vozes

    def e(t, forca, tipo="risada"):
        return {"tipo": tipo, "inicio": t, "fim": t + 6.0, "forca": forca}

    reacoes = [e(5, 0.9), e(20, 0.8), e(500, 0.5), e(900, 0.95), e(1500, 0.99, "silencio")]
    assert janelas_das_vozes(reacoes, 910.0, 20) == [
        (0.0, 38.0),
        (488.0, 518.0),
        (888.0, 910.0),
    ]  # as vizinhas viram uma
    assert janelas_das_vozes(reacoes, 0, 0.5) == [(888.0, 918.0)]  # meio minuto: so a mais forte
    assert janelas_das_vozes(reacoes, 0, 0) == [] and janelas_das_vozes([], 100, 20) == []
