# DECIDIR A SERIE DE PONTA A PONTA (lento; docs/PLANO SERIES.md, Fase 4), com ffmpeg de verdade e um Claude de mentira que olha as cores das
# fotos: uma live com uma saida, um pedaco jogado calado, uma sala de espera e um farm. No modo "marcar" so sai o que a analise de sempre ja
# tirava; no modo "cortar" saem os tres, o jogo calado fica inteiro e o farm ganha o cartao dele.
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_olhar_live import CORES, _claude_que_ve_cores

from autoedit import analisar, decidir_serie, trechos, versoes
from nucleo import comum, pedido
from nucleo.comum import carregar_config, gravar_json, ler_json
from videos_longos import categorias

pytestmark = pytest.mark.lento
APP = Path(__file__).resolve().parent.parent / "app"
# (o que a tela mostra, ate quando, ela mexe?, ele fala?)
PARTES = [("jogando", 40, True, True), ("pausado", 100, False, False), ("jogando", 160, True, False), ("espera", 230, True, False),
          ("jogando", 260, True, True), ("farm", 500, True, False), ("jogando", 600, True, True)]  # fmt: skip
DUR = PARTES[-1][1]


COR = {**CORES, "pausado": (210, 200, 40)}


def _olha(texto, validar):
    """O Claude de mentira das cores; a cor de "pausado" ele chama de espera, com o jogo pausado."""
    r = _claude_que_ve_cores([], COR)(texto, lambda x: [])
    for x in r["acontecimentos"]:
        if x["tipo"] == "pausado":
            x.update(tipo="espera", o_que="jogo pausado")
    assert validar(r) == []
    return r


def _pedacos():
    antes = 0
    for parte in PARTES:
        yield (parte[0], antes, *parte[1:])
        antes = parte[1]


def _video(arq: Path):
    entradas = [x for tipo, a, b, *_ in _pedacos() for x in ("-f", "lavfi", "-i", "color=c=0x%02x%02x%02x:s=320x180:r=5:d=%d" % (*COR[tipo], b - a))]  # fmt: skip
    n = len(PARTES)
    mexe = "+".join(f"between(t,{a},{b})" for _, a, b, m, _ in _pedacos() if m)
    fala = "+".join(f"between(t,{a},{b})" for _, a, b, _, f in _pedacos() if f)
    entradas += ["-f", "lavfi", "-i", f"testsrc2=s=64x48:r=5:d={DUR}", "-f", "lavfi", "-i", f"anoisesrc=color=pink:amplitude=0.004:r=48000:d={DUR}",
                 "-f", "lavfi", "-i", f"sine=frequency=220:sample_rate=48000:duration={DUR},volume='0.6*({fala})':eval=frame"]  # fmt: skip
    filtro = (
        "".join(f"[{k}]" for k in range(n))
        + f"concat=n={n}[fundo];[fundo][{n}]overlay=x='mod(t*90,250)':y='60+40*sin(t*2)':enable='{mexe}'[v];"
    )
    subprocess.run(["ffmpeg", "-v", "error", "-y", *entradas, "-filter_complex", filtro + f"[{n + 1}][{n + 2}]amix=2:normalize=0[a]", "-map", "[v]",
                    "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast", "-g", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(arq)], check=True)  # fmt: skip


def _falas() -> list:
    ditas = [(t / 2, "oi") for _, a, b, _, f in _pedacos() if f for t in range(a * 2, b * 2 - 1)]
    ditas = [x for x in ditas if not 37 <= x[0] < 40] + [(37.0, "gente,"), (37.6, "já"), (38.0, "volto")]
    return [
        {"inicio": t, "fim": t + 0.3, "texto": p, "palavras": [{"i": t, "f": t + 0.3, "p": " " + p}]}
        for t, p in sorted(ditas)
    ]


@pytest.fixture(scope="module")
def feitos(tmp_path_factory):
    """A mesma live analisada uma vez e gerada nos dois modos ao mesmo tempo."""
    raiz = tmp_path_factory.mktemp("decidir")
    video, base = raiz / "live.mp4", raiz / "marcar"
    _video(video)
    base.mkdir()
    gravar_json(base / "projeto.json", {"video": str(video), "duracao": DUR})
    falas = _falas()
    gravar_json(base / "transcricao.json", {"segmentos": [
        # "gente, ja volto" num segmento so, como o Whisper escreve
        {"inicio": 37.0, "fim": 38.3, "texto": "gente, já volto", "palavras": [p for s in falas if 37 <= s["inicio"] < 40 for p in s["palavras"]]},
        *(s for s in falas if not 37 <= s["inicio"] < 40)]})  # fmt: skip
    (base / "transcricao_para_claude.txt").write_text("[00:00:00] oi\n", encoding="utf-8")
    d = pedido.normalizar({"tipo": "episodio", "serie": "Jogo", "episodio": 1, "jogo": "Jogo", "categoria": "farm"})
    pedido.gravar(
        base,
        {
            **d,
            "tirar_saidas": True,
            "tirar_esperas": True,
            "resumir_farm": True,
            "shorts": False,
            "corretor": False,
            "papo_chato": "fica",
            "observacao_nenhuma": True,
            "confirmado_em": "2026-01-01T10:00:00",
        },
    )
    assert pedido.confirmado(pedido.ler(base))
    com = pytest.MonkeyPatch()
    cfg = {
        **carregar_config(),
        "olhar_live": True,
        "detector_sons": False,
        "presenca_ligada": False,
        "serie_modo": "marcar",
    }
    com.setattr(comum, "carregar_config", lambda: cfg)
    com.setattr(analisar, "carregar_config", lambda: cfg)
    blocos = [{"id": f"b{k}", "inicio": a, "fim": b, "papel": "progresso", "resumo": "x", "interesse": 5}
              for k, (_, a, b, _, f) in enumerate(_pedacos()) if f]  # fmt: skip
    try:
        analisar.analisar_longo(base, pedir_fala=lambda *_: {"blocos": blocos}, pedir_melhores=lambda *_: {"momentos": []},
                                pedir_olhar=_olha, pedir_presenca=lambda *_: pytest.fail("não tem câmera"))  # fmt: skip
        cortar = raiz / "cortar"
        shutil.copytree(base, cortar)
        (cortar / "edicao.json").unlink()
        cfg["serie_modo"] = "cortar"
        analisar.gravar_no_edicao(
            cortar,
            versoes.sugestoes(cortar, versoes.PADRAO, DUR),
            categorias.regras_do_projeto(cortar),
            None,
            video,
            DUR,
            versoes.PADRAO,
        )
    finally:
        com.undo()
    env = dict(
        os.environ,
        LOCALAPPDATA=str(raiz / "local"),
        STUDIO_SEM_CLAUDE="1",
        PYTHONPATH=str(APP),
        PYTHONIOENCODING="utf-8",
    )
    dados = raiz / "local" / "FamosoZora Studio"
    dados.mkdir(parents=True)
    gravar_json(dados / "ajustes.json", {"pasta_trabalho": str(raiz / "trabalho")})
    gravar_json(
        dados / "config_deste_pc.json",
        {"detector_sons": False, "codificar_na_gpu": False, "episodio_preset": "ultrafast", "olhar_live": True},
    )
    rodando = [subprocess.Popen([sys.executable, "-m", "videos_longos.editar_episodio", str(p)], cwd=APP, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for p in (base, cortar)]  # fmt: skip
    saidas = [r.communicate(timeout=300)[0] for r in rodando]
    assert all(r.returncode == 0 for r in rodando), "\n\n".join(s[-2000:] for s in saidas)
    return {"marcar": base, "cortar": cortar}


def _ep(p: Path) -> dict:
    ep = ler_json(p / "episodio" / "episodio.json")
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p / "episodio" / ep["arquivo"])],
                       capture_output=True, text=True)  # fmt: skip
    assert float(r.stdout) == pytest.approx(ep["duracao"], abs=0.7)
    return ep


def _trechos(p: Path, acao: str) -> list:
    return [t for t in ler_json(p / "edicao.json")["trechos"] if t["acao"] == acao]


def test_marcar_nao_tira_nada_da_serie(feitos):
    p = feitos["marcar"]
    print(
        [
            (t["motivo"], t["inicio"], t["fim"], t["acao"], t.get("teria"))
            for t in ler_json(p / "edicao.json")["trechos"]
        ]
    )
    assert not [t for t in _trechos(p, "cortar") if t["motivo"] in decidir_serie.MOTIVOS]
    assert {t["motivo"] for t in _trechos(p, "manter") if t["teria"]} == {"saida", "espera_amigo", "farm"}
    assert _ep(p)["duracao"] > DUR - 1


def test_cortar_tira_os_tres_e_deixa_o_jogo_calado(feitos):
    p = feitos["cortar"]
    corta = _trechos(p, "cortar")
    print([(t["motivo"], t["inicio"], t["fim"]) for t in corta])
    assert {"saida", "espera_amigo", "farm"} <= {t["motivo"] for t in corta}
    assert any(t["inicio"] <= 50 and t["fim"] >= 90 for t in corta)  # a saida
    assert not any(t["inicio"] < 159 and t["fim"] > 101 for t in corta)  # 60 s jogados sem falar
    farm = next(t for t in corta if t["motivo"] == "farm")
    assert farm["inicio"] >= 289 and farm["fim"] <= 486 and farm["cartao"] == "minerando ferro"
    fica = trechos.duracao_final(ler_json(p / "edicao.json")["trechos"], DUR)
    assert _ep(p)["duracao"] == pytest.approx(fica + 2.5, abs=1)  # + o cartao


def test_o_cartao_do_farm_aparece_no_video(feitos):
    from videos_longos import revisao_episodio

    plano = revisao_episodio.contexto(feitos["cortar"])["plano"]
    assert [c["texto"] for c in plano["cartoes"].values()] == ["3 minutos minerando ferro depois..."]
