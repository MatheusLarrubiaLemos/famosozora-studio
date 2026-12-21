# Testes da 1.20.0 (motor de melhores momentos de SERIE).
# FASE 0: estes testes PROVAM os defeitos do jeito de hoje ("Juntar partes" + versao "Melhores momentos" numa
# playlist de episodios ja publicados), com a playlist de amostra (testes/amostra_playlist.py). Eles passam
# porque o defeito EXISTE: quando cada fase consertar um defeito, o teste dele muda para conferir o jeito certo
# (ex.: Fase 2 -> "a intro NUNCA entra nos melhores momentos").
from fractions import Fraction

import amostra_playlist as ap
import pytest

DUR_EP = 1800.0  # 30 min por episodio: a regra dos "8% da live, no minimo 10 min" ja escolhe alguma coisa


def _zonas(serie: dict, tipos=("intro", "despedida", "outro")) -> list:
    return [(t, a, b, ep) for t, a, b, ep in serie["partes"] if t in tipos]


def _entra(ficam: list, a: float, b: float) -> float:
    """Quantos segundos de [a, b) ficam no video."""
    return sum(max(0.0, min(b, y) - max(a, x)) for x, y in ficam)


def _momentos_dos_picos(serie: dict) -> list:
    """O que um Claude que acerta tudo marcaria hoje: cada pico, "comecando um pouco antes e terminando depois"."""
    out = []
    for t, a, b, ep in serie["partes"]:
        if t == "pico":
            out.append({"inicio": a - 10.3, "fim": b + 4.7, "nota": 9.0, "titulo": f"pico do ep {ep}"})
    return out


def test_amostra_da_playlist_tem_as_partes_certas():
    s = ap.serie(3, 180.0)
    assert s["duracao"] == 540 and [e["inicio"] for e in s["eps"]] == [0, 180, 360]
    tipos = [t for t, _, _, ep in s["partes"] if ep == 1]
    assert tipos[0] == "intro" and tipos[-2:] == ["despedida", "outro"] and tipos.count("pico") == 3
    assert sum(b - a for _, a, b, _ in s["partes"]) == pytest.approx(540)  # sem buraco nem sobra
    # o Whisper "inventa" um "Obrigado por assistir" em cima da musica do outro
    outro = next((a, b) for t, a, b, ep in s["partes"] if t == "outro")
    assert any(outro[0] <= w["i"] < outro[1] and w["p"] == "Obrigado" for w in s["palavras"])
    assert ap.cor_mais_perto((225, 40, 35)) == "intro" and ap.cor_mais_perto((120, 130, 125)) == "jogo"


def test_defeito_a_intro_do_ep1_e_protegida_e_vai_para_o_comeco():
    """A intro achada pela leitura da conversa vira 'protegido' e entra ANTES de tudo (mesmo com notas altas)."""
    from autoedit import melhores_momentos as mm
    from autoedit import trechos as tr

    s = ap.serie(3, DUR_EP)
    intro = next((a, b) for t, a, b, _ in s["partes"] if t == "intro")
    ficam = mm.escolher(_momentos_dos_picos(s), mm.alvo_automatico(s["duracao"]), s["duracao"], [intro])
    assert ficam[0] == intro
    # e o corte automatico "fora dos melhores" nao pode cortar ali
    cortes = tr.normalizar([{**c, "inicio": 0.0, "fim": 100.0} for c in mm.cortes_fora(ficam, s["duracao"])[:1]])
    assert tr.resolver(cortes, s["duracao"], [intro])[0][0] == intro[1]


def test_defeito_sem_o_claude_entram_as_intros_e_os_outros_de_cada_episodio():
    """Sem o Claude, a nota e pela quantidade de fala por minuto: a intro (muita fala) ganha dos picos."""
    from autoedit import melhores_momentos as mm

    s = ap.serie(3, DUR_EP)
    palavras = [(w["i"], w["f"]) for w in s["palavras"]]
    ficam = mm.escolher(mm.pelos_sinais(palavras, s["duracao"]), mm.alvo_automatico(s["duracao"]), s["duracao"])
    for _t, a, b, ep in _zonas(s, ("intro",)):
        assert _entra(ficam, a, b) == pytest.approx(b - a), f"a intro do ep {ep} inteira entrou"
    assert sum(_entra(ficam, a, b) for t, a, b, _ in _zonas(s, ("outro",))) > 0  # pedacos do outro no meio
    picos = _zonas(s, ("pico",))
    assert sum(_entra(ficam, a, b) for _, a, b, _ in picos) < sum(b - a for _, a, b, _ in picos)  # e sobra pico


def test_defeito_o_pedido_nao_proibe_intro_despedida_nem_outro():
    from autoedit import melhores_momentos as mm

    texto = mm.pedido("[00:00:01-00:00:12] fala galera bom dia").lower()
    for palavra in ("introdu", "despedida", "outro", "inscreve", "episódio"):
        assert palavra not in texto, palavra
    assert "comece um pouco antes" in texto and "termine depois do desfecho" in texto
    # um momento inteiro em cima do outro (onde o Whisper inventou "Obrigado por assistir") e aceito
    assert not mm.validar({"momentos": [{"inicio": "00:02:52", "fim": "00:03:00", "nota": 8}]})


def test_defeito_juntar_se_perto_cola_dois_episodios():
    """Dois momentos a menos de 8 s um do outro viram um so, mesmo de episodios diferentes: o outro do ep 1 e o
    comeco do ep 2 entram no meio."""
    from autoedit import melhores_momentos as mm

    s = ap.serie(3, 180.0)
    fim1 = s["eps"][0]["fim"]
    momentos = [{"inicio": fim1 - 20, "fim": fim1 - 4, "nota": 9}, {"inicio": fim1 + 2, "fim": fim1 + 30, "nota": 9}]
    ficam = mm.escolher(momentos, 600, s["duracao"])
    assert len(ficam) == 1 and ficam[0][0] < fim1 - 8 < fim1 < ficam[0][1]


def test_defeito_ordem_sempre_cronologica_e_sem_capitulos():
    from autoedit import melhores_momentos as mm

    momentos = [{"inicio": 900, "fim": 940, "nota": 10, "titulo": "o melhor"},
                {"inicio": 100, "fim": 140, "nota": 6, "titulo": "o primeiro"}]  # fmt: skip
    assert mm.escolher(momentos, 600, 1800) == sorted(mm.escolher(momentos, 600, 1800))
    assert mm.escolher(momentos, 600, 1800)[0][0] < 140  # o de nota 6 abre o video
    assert not any("titulo" in c or "capitulo" in str(c) for c in mm.cortes_fora([(98, 141.5)], 1800))


def test_defeito_borda_dos_melhores_corta_palavra_ao_meio():
    """As bordas 'fora_melhores' viram quadro sem ir para o silencio: o video comeca/termina no meio da palavra."""
    from autoedit import melhores_momentos as mm
    from videos_longos.pedido_edicao import montar_plano

    s = ap.serie(1, 180.0)
    palavras = [(w["i"], w["f"]) for w in s["palavras"]]
    ficam = mm.escolher(_momentos_dos_picos(s), 600, s["duracao"])
    dados = {"cortes": [], "trechos": mm.cortes_fora(ficam, s["duracao"])}
    fps = Fraction(30)
    plano = montar_plano(dados, s["duracao"], fps, palavras, {"episodio_ajuste_silencio": 2.0})
    bordas = [float(Fraction(q) / fps) for q, n in plano["trechos"]]
    bordas += [float(Fraction(q + n) / fps) for q, n in plano["trechos"]]
    assert any(i < t < f for t in bordas for i, f in palavras), "nenhuma borda no meio de palavra"


def test_defeito_duracao_alvo_fixa_em_8_por_cento():
    from autoedit import melhores_momentos as mm

    assert mm.alvo_automatico(540) == 600  # 9 min de serie -> "10 min de melhores": entra tudo
    assert mm.alvo_automatico(20 * 3600) == 45 * 60  # 20 h de serie -> no maximo 45 min, tenha o material que tiver


# ------------------------------------------------------------------ de ponta a ponta (ffmpeg de verdade)
@pytest.mark.lento
def test_ponta_a_ponta_hoje_sem_o_claude(tmp_path):
    """Fluxo de hoje inteiro, com o video final conferido pela cor: intros, despedidas e outros de TODOS os
    episodios aparecem, e o outro do canal entra de novo no fim."""
    import medir_playlist

    res = medir_playlist.medir(tmp_path, 3, 180.0, "sinais")
    tipos = [t for _, _, t in res["video_trechos"]]
    assert tipos[0] == "intro" and tipos.count("intro") == 3, tipos
    assert tipos.count("despedida") == 3 and tipos.count("outro") == 3, tipos
    assert tipos.index("outro") < len(tipos) - 1  # um outro no MEIO do video
    assert res["video_por_tipo"]["outro"] > 3 * ap.OUTRO  # os do meio + o do canal no fim
    # o juntar nao guarda onde cada episodio comeca, e a transcricao juntada nao marca episodio
    from pathlib import Path

    texto = (Path(res["projeto"]) / "transcricao_para_claude.txt").read_text(encoding="utf-8")
    assert "EPISÓDIO" not in texto
    serie = next((tmp_path / "Área de Trabalho").iterdir())
    assert sorted(f.suffix for f in serie.iterdir()) == [".mp4"] * 4  # 3 episodios + o "(completa)", nada mais
    print("\n" + medir_playlist.relatorio(res))


@pytest.mark.lento
def test_ponta_a_ponta_hoje_com_um_claude_perfeito(tmp_path):
    """Mesmo com um 'Claude' que so marca os picos de verdade, a intro do ep. 1 abre o video e as bordas cortam
    palavras ao meio."""
    import medir_playlist

    res = medir_playlist.medir(tmp_path, 3, 180.0, "claude_falso")
    assert res["video_trechos"][0][2] == "intro" and res["video_trechos"][0][1] >= ap.INTRO - 0.5
    assert res["palavras_cortadas"] > 0
    print("\n" + medir_playlist.relatorio(res))
