# Testes da versao 1.18.0: o destaque laranja-fogo (e o aviso que deixou de ser amarelo para nao confundir), o
# "Rodando agora" que o Studio grava para a interface nova e a tela Inicio nova (proximo passo, ordem, /api/inicio).
import json
import urllib.request
from pathlib import Path

import pytest


def _matiz(cor: str) -> float:
    import colorsys

    r, g, b = (int(cor[k : k + 2], 16) / 255 for k in (1, 3, 5))
    return colorsys.rgb_to_hsv(r, g, b)[0] * 360


def test_destaque_laranja_fogo_e_aviso_diferente():
    tema = pytest.importorskip("interface.tema")
    assert tema.DESTAQUE == "#FF9F1C"
    assert 25 <= _matiz(tema.DESTAQUE) <= 45  # laranja puxado para o amarelo
    assert tema.contraste(tema.TEXTO_ESCURO, tema.DESTAQUE) >= 4.5  # letra escura no botao laranja
    assert abs(_matiz(tema.AMARELO) - _matiz(tema.DESTAQUE)) > 20  # aviso nao parece botao
    assert tema.AMARELO != tema.VERMELHO  # aviso nao e erro
    css = (Path(__file__).resolve().parent.parent / "app/interface_web/web/estilo.css").read_text(encoding="utf-8")
    assert "--destaque: #ff9f1c;" in css  # a interface nova usa a mesma cor


def test_rodando_agora_grava_le_e_expira(tmp_path):
    from nucleo import rodando_agora

    arq = tmp_path / "rodando.json"
    rodando_agora.gravar([{"nome": "Lote de Shorts", "frase": "vídeo 1 de 2", "pct": 41.26, "falta": "falta 3 min",
                           "abrir": print}], arq, agora=1000.0)  # fmt: skip
    lido = rodando_agora.ler(arq, agora=1005.0)
    assert lido == [{"nome": "Lote de Shorts", "frase": "vídeo 1 de 2", "pct": 41.3, "falta": "falta 3 min"}]
    assert rodando_agora.ler(arq, agora=1000.0 + rodando_agora.VALIDO_POR + 1) == []  # Studio fechado: ignora
    assert rodando_agora.ler(tmp_path / "nao_existe.json") == []


def _info(nome, proximo, proximo_longo="pronto", **extra):
    base = {"nome": nome, "pasta": Path("/nao/existe") / nome, "proximo": proximo, "proximo_longo": proximo_longo,
            "n_shorts": 8, "postados": 0, "n_cortes": 8, "etapas": [("transcrito", "Transcrito", True),
            ("cortes", "Cortes", True), ("revisados", "Revisados", False), ("agendados", "Agendados", False)],
            "etapas_longo": []}  # fmt: skip
    return {**base, **extra}


def test_proximo_passo_vem_do_mais_perto_de_ir_ao_ar():
    from interface_web.inicio import proximos_passos

    projetos = [_info("Nova", "cortes"), _info("Velha", "revisar", n_shorts=3, postados=1),
                _info("Retro", "revisar", "publicar", tipo="compilacao")]  # fmt: skip
    passos = proximos_passos(projetos, [Path("Live solta.mp4")])
    titulos = [p["titulo"] for p in passos]
    assert titulos[0] == "Revisar os 2 Shorts de “Velha”"
    assert titulos[1] == "Publicar a retrospectiva “Retro”"  # retrospectiva nao entra nos Shorts
    assert titulos[2] == "Escolher os cortes de “Nova”"
    assert titulos[-1] == "Transcrever “Live solta.mp4”"
    vez = [e for e in passos[0]["etapas"] if e["vez"]]
    assert [e["nome"] for e in vez] == ["Revisados"]  # so a primeira que falta e "a da vez"


def test_api_inicio_e_tela_nova():
    from interface_web import servidor
    from nucleo import rodando_agora

    rodando_agora.gravar([{"nome": "Transcrever", "frase": "Transcrevendo", "pct": 64, "falta": "falta ~1 min"}])
    s = servidor.iniciar()
    try:
        url = f"http://127.0.0.1:{s.server_address[1]}"
        with urllib.request.urlopen(url + "/api/inicio", timeout=10) as r:
            dados = json.loads(r.read())
    finally:
        s.shutdown()
    assert set(dados) >= {"proximo", "total", "depois", "rodando", "semana", "dias_sem_short", "disco"}
    assert dados["rodando"][0]["pct"] == 64
    assert len(dados["semana"]) == 7
    web = Path(__file__).resolve().parent.parent / "app" / "interface_web" / "web"
    html = (web / "index.html").read_text(encoding="utf-8")
    for id_ in ("passo-titulo", "passo-fazer", "depois", "rodando", "semana", "busca-campo", "disco"):
        assert f'id="{id_}"' in html, id_


def test_a_semana_continua_no_inicio_de_antes():
    pytest.importorskip("tkinter")
    from interface import pagina_inicio
    from publicacao import semana

    assert pagina_inicio.dias_da_semana is semana.dias_da_semana
