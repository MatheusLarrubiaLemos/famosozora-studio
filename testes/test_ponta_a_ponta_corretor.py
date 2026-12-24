# O CORRETOR DE PONTA A PONTA (lento, uns 2 minutos): o modo automatico com "automatico_corretor" ligado e o ffmpeg de verdade. Um
# Short fica melhor com o conserto, o outro nao melhora e volta igual ao que era, e o episodio perde um trecho e volta. Tambem
# estraga videos de proposito para ver se os numeros acham. O Whisper e o Claude sao de mentira (testes/amostra_automatico.py).
import json
import os
import shutil
import subprocess
import sys

import amostra_autoedit
import amostra_automatico as amostra
import pytest
from conftest import TEMP

pytestmark = [
    pytest.mark.lento,
    pytest.mark.skipif(os.name == "nt" or not shutil.which("ffmpeg"), reason='o "claude" de mentira so roda no Linux'),
]
EPISODIO = r"""
import json, sys, time
from automatico import corretor, motor, passos
from nucleo.comum import ler_json
from publicacao import conferencia

m = motor.Motor()
item = m.dados["itens"][0]
p = passos.pasta(item)
it = passos.rascunhos_longos(item)[0]
mapa = conferencia._mapa(it)
maior = max(mapa, key=lambda x: x[1])
a = maior[2] + 3
def foto():
    ep = ler_json(p / "episodio" / "episodio.json", {})
    return {"dur": ep["duracao"], "edicao": passos.marca(p / "edicao.json"), "video": passos.chave_do_video(corretor._video_de(p, "longo:ep1"))}
def espera(t):
    while t.fim is None:
        time.sleep(0.1)
    assert t.fim == 0, t.erro
ruim = {"tempo": 5, "tipo": "trecho_parado", "certeza": "alta", "por_que": "parado", "de": "conta", "na_live": [a, a + 8]}
fotos = [foto()]
corretor._guardar(p, "longo:ep1", {"fase": "consertar", "titulo": "x", "problemas": [ruim]})
espera(corretor.consertar(item, "longo"))
assert corretor.por_consertar(item, "longo") == []
fotos.append(foto())
espera(passos.medir(item, passos.rascunhos_longos(item)))
corretor._decidir(item, p, "longo:ep1", [ruim, ruim])  # nao melhorou: volta
fotos.append(foto())
corretor._guardar(p, "longo:ep1", {"fase": "consertar", "titulo": "x", "problemas": [{**ruim, "tipo": "preto", "tempo": 4.0, "de": "medida"}]})
t = corretor.consertar(item, "longo")
espera(t)
fotos.append(foto())
print("FIM=" + json.dumps({"fotos": fotos, "aproveitou": [x for x in t.linhas if "Aproveitando" in x or "Continuando" in x or "já estavam" in x]}))
"""


@pytest.fixture(scope="module")
def rodou():
    amb = amostra.montar(TEMP / "corretor", {"automatico_corretor": True})
    amostra_autoedit.gerar(amb["gravacoes"] / "Live.mp4", largura=640, altura=360)
    olho = {"fala24": [["rosto_ou_acao_cortados"], []], "fala56": [["fim_cedo"], ["fim_cedo", "comeco_lento"]]}
    (amb["base"] / "olho.json").write_text(json.dumps(olho), encoding="utf-8")
    r = amostra.terminar(amostra.studio(amb))
    p = amb["trabalho"] / "shorts" / "Live"
    return {
        "amb": amb,
        "r": r,
        "p": p,
        "estado": json.loads((p / "corretor" / "estado.json").read_text(encoding="utf-8")),
    }


def test_conserta_um_short_e_volta_o_outro(rodou):
    r, e, p = rodou["r"], rodou["estado"], rodou["p"]
    assert [i["situacao"] for i in r["itens"]] == ["pronto"], r["diario"]
    assert e["short:1"]["resultado"] == "consertado", r["diario"]
    assert e["short:2"]["resultado"] == "ficou a versão anterior", r["diario"]
    cortes = json.loads((p / "cortes.json").read_text(encoding="utf-8"))["cortes"]
    assert cortes[0]["enquadramento"] == e["short:1"]["depois"]["enquadramento"]
    assert cortes[1] == e["short:2"]["antes"]["corte"]
    assert {v["video"] for v in r["prontos"]} == {"short:1", "short:2", "longo:ep1"}
    assert (
        not (p / "corretor" / "01").exists()
        and not (p / "corretor" / "02").exists()
        and not (p / "corretor" / "folhas").exists()
    )


def test_o_titulo_e_escolhido_e_o_gasto_e_pequeno(rodou):
    longo = next(v for v in rodou["r"]["prontos"] if v["tipo"] == "longo")
    assert longo["titulo"] == longo["titulos"][2]
    pedidos = amostra.pedidos(rodou["amb"])  # 1 para os Shorts, 1 para comparar, 1 para o episodio
    assert pedidos.count("conferir") == 3 and pedidos.count("titulo") == 1


def test_episodio_tira_o_trecho_volta_e_refaz_so_um_pedaco(rodou):
    amb = rodou["amb"]
    r = subprocess.run(
        [sys.executable, "-c", EPISODIO], cwd=amb["codigo"], env=amb["env"], capture_output=True, text=True, timeout=300
    )
    linha = next((x for x in r.stdout.splitlines() if x.startswith("FIM=")), None)
    assert linha, r.stdout[-1500:] + r.stderr[-3000:]
    antes, menor, voltou, refeito = json.loads(linha[4:])["fotos"]
    assert menor["dur"] < antes["dur"] - 4 and menor["edicao"] != antes["edicao"]
    assert voltou == antes
    assert refeito["dur"] == pytest.approx(antes["dur"], abs=0.1) and refeito["video"] != antes["video"]


# ------------------------------------------------------------------ videos estragados de proposito, medidos de verdade
SOM = "sine=frequency=300:sample_rate=48000:duration=20,tremolo=f=4:d=0.6,volume=2.2"
ESTRAGOS = {
    "bom": ("null", "anull", ""),
    "volume": ("null", "volume=0.15", "volume"),
    "preto": ("drawbox=c=black:t=fill:enable='between(t,8,13)'", "anull", "preto"),
    "parado": ("loop=loop=400:size=1:start=200,setpts=N/30/TB,trim=duration=20", "anull", "preto"),
    "som fora": ("null", "asetpts=PTS+0.4/TB", "som_fora"),
}


@pytest.mark.parametrize("nome", ESTRAGOS)
def test_os_numeros_acham_o_estrago(nome, tmp_path):
    from automatico import problemas
    from qualidade import medidas

    imagem, som, esperado = ESTRAGOS[nome]
    arq = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=360x640:rate=30:duration=20", "-f", "lavfi",
                    "-i", SOM, "-vf", imagem, "-af", f"loudnorm=I=-14:TP=-2,aresample=48000,{som}", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-t", "20", str(arq)], check=True)  # fmt: skip
    achados = medidas.julgar(medidas.medir(arq), "short", [], medidas.limites_de("short", {}))
    tipos = {p["tipo"] for p in problemas.das_medidas(achados)}
    assert tipos == ({esperado} if esperado else set()), achados
