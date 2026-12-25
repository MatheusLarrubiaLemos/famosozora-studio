# Testes da 1.20.0 (motor de melhores momentos de SERIE).
# FASE 0: estes testes PROVAM os defeitos do jeito de hoje ("Juntar partes" + versao "Melhores momentos" numa
# playlist de episodios ja publicados), com a playlist de amostra (testes/amostra_playlist.py). Eles passam
# porque o defeito EXISTE: quando cada fase consertar um defeito, o teste dele muda para conferir o jeito certo
# (ex.: Fase 2 -> "a intro NUNCA entra nos melhores momentos"). Os consertados se chamam test_consertado_*.
import json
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


def _zonas_da_serie(serie: dict) -> list:
    """As zonas como o Studio calcula: a regra (palavras de intro/despedida) em cada episodio + o outro achado no fim
    de cada um (no de ponta a ponta ele e achado pelo audio) + as frases inventadas."""
    from autoedit import alucinacao
    from autoedit import zonas as zn

    segs = ap.segmentos(serie["palavras"])
    out = []
    for e in serie["eps"]:
        out += zn.pela_regra(segs, e["inicio"], e["fim"])
    out += [zn._zona(a, b, "outro", "sinais") for t, a, b, _ in serie["partes"] if t == "outro"]
    out += [zn._zona(x["inicio"], x["fim"], "alucinacao", "preparo") for x in alucinacao.marcar(segs)]
    return zn.juntar(out)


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


def test_consertado_a_intro_nunca_entra_nos_melhores_momentos():
    """Fase 2: nos melhores momentos a intro nao e mais 'protegida' (antes abria o video e nao podia ser cortada)."""
    from autoedit import melhores_momentos as mm
    from autoedit import trechos as tr
    from videos_longos.pedido_edicao import protegidos_da_edicao

    s = ap.serie(3, DUR_EP)
    intro = next((a, b) for t, a, b, _ in s["partes"] if t == "intro")
    ficam = mm.escolher(
        _momentos_dos_picos(s), mm.alvo_automatico(s["duracao"]), s["duracao"], zonas=_zonas_da_serie(s)
    )
    assert _entra(ficam, *intro) == 0
    dados = {"introducao": {"inicio": intro[0], "fim": intro[1]}, "versao_edicao": "melhores"}
    assert protegidos_da_edicao(dados) == [] and tr.protegidos_da_versao("melhores", [intro]) == []
    assert protegidos_da_edicao({**dados, "versao_edicao": "padrao"}) == [intro]  # episodio normal: continua


def test_consertado_sem_o_claude_nao_entra_intro_despedida_nem_outro():
    """Fase 2: as zonas proibidas recortam os 'momentos' (sem o Claude: minutos com mais fala) e eles nunca colam
    dois episodios."""
    from autoedit import melhores_momentos as mm
    from autoedit import zonas as zn

    s = ap.serie(3, DUR_EP)
    palavras = [(w["i"], w["f"]) for w in s["palavras"]]
    zonas = _zonas_da_serie(s)
    ficam = mm.escolher(mm.pelos_sinais(palavras, s["duracao"]), mm.alvo_automatico(s["duracao"]), s["duracao"],
                        zonas=zonas)  # fmt: skip
    for t, a, b, ep in _zonas(s):
        assert _entra(ficam, a, b) == 0, f"{t} do ep {ep} entrou"
    assert zn.segundos_em_zona(ficam, zonas) == 0
    assert all(any(e["inicio"] <= a and b <= e["fim"] for e in s["eps"]) for a, b in ficam)  # nenhum cruza episodio


def test_defeito_o_pedido_nao_proibe_intro_despedida_nem_outro():
    from autoedit import melhores_momentos as mm

    texto = mm.pedido("[00:00:01-00:00:12] fala galera bom dia").lower()
    for palavra in ("introdu", "despedida", "outro", "inscreve", "episódio"):
        assert palavra not in texto, palavra
    assert "comece um pouco antes" in texto and "termine depois do desfecho" in texto
    # um momento inteiro em cima do outro (onde o Whisper inventou "Obrigado por assistir") e aceito
    assert not mm.validar({"momentos": [{"inicio": "00:02:52", "fim": "00:03:00", "nota": 8}]})


def test_consertado_juntar_se_perto_nao_cola_dois_episodios():
    """Fase 2: dois momentos a menos de 8 s viram um so, MENOS quando ha uma zona no meio (o outro do ep 1 e a
    intro do ep 2): ai continuam separados, e o pedaco dentro da zona sai."""
    from autoedit import melhores_momentos as mm

    s = ap.serie(3, 180.0)
    fim1 = s["eps"][0]["fim"]
    momentos = [{"inicio": fim1 - 20, "fim": fim1 - 4, "nota": 9}, {"inicio": fim1 + 2, "fim": fim1 + 30, "nota": 9}]
    assert len(mm.escolher(momentos, 600, s["duracao"])) == 1  # sem zonas (live comum): junta, como antes
    zonas = _zonas_da_serie(s)
    ficam = mm.escolher(momentos, 600, s["duracao"], zonas=zonas)
    assert all(b <= fim1 - ap.OUTRO or a >= fim1 for a, b in ficam), ficam
    from autoedit import zonas as zn

    assert zn.segundos_em_zona(ficam, zonas) == 0


def test_defeito_ordem_sempre_cronologica_e_sem_capitulos():
    from autoedit import melhores_momentos as mm

    momentos = [{"inicio": 900, "fim": 940, "nota": 10, "titulo": "o melhor"},
                {"inicio": 100, "fim": 140, "nota": 6, "titulo": "o primeiro"}]  # fmt: skip
    assert mm.escolher(momentos, 600, 1800) == sorted(mm.escolher(momentos, 600, 1800))
    assert mm.escolher(momentos, 600, 1800)[0][0] < 140  # o de nota 6 abre o video
    assert not any("titulo" in c or "capitulo" in str(c) for c in mm.cortes_fora([(98, 141.5)], 1800))


def test_consertado_borda_dos_melhores_nao_corta_palavra():
    """Fase 5: as bordas 'fora_melhores' vao para a fronteira de palavra ou silencio (antes o video comecava e
    terminava no meio da palavra). Vale tambem para um edicao.json ja gravado do jeito antigo."""
    from autoedit import bordas as bd
    from autoedit import melhores_momentos as mm
    from videos_longos.pedido_edicao import montar_plano

    s = ap.serie(1, 180.0)
    palavras = [(w["i"], w["f"]) for w in s["palavras"]]
    ficam = mm.escolher(_momentos_dos_picos(s), 600, s["duracao"])
    assert any(bd.corta_palavra(t, palavras) for a, b in ficam for t in (a, b))  # do jeito antigo, cortaria
    dados = {"cortes": [], "trechos": mm.cortes_fora(ficam, s["duracao"])}
    fps = Fraction(30)
    plano = montar_plano(dados, s["duracao"], fps, palavras, {"episodio_ajuste_silencio": 2.0})
    bordas = [float(Fraction(q) / fps) for q, n in plano["trechos"]]
    bordas += [float(Fraction(q + n) / fps) for q, n in plano["trechos"]]
    assert not [t for t in bordas if bd.corta_palavra(t, palavras)], "borda no meio de palavra"


def test_defeito_duracao_alvo_fixa_em_8_por_cento():
    from autoedit import melhores_momentos as mm

    assert mm.alvo_automatico(540) == 600  # 9 min de serie -> "10 min de melhores": entra tudo
    assert mm.alvo_automatico(20 * 3600) == 45 * 60  # 20 h de serie -> no maximo 45 min, tenha o material que tiver


# ------------------------------------------------------------------ de ponta a ponta (ffmpeg de verdade)
@pytest.mark.lento
def test_ponta_a_ponta_hoje_sem_o_claude(tmp_path):
    """Fluxo antigo inteiro (Juntar + versao Melhores), com o video final conferido pela cor. Antes da Fase 2
    entravam intro, despedida e outro de TODOS os episodios; agora so gameplay, e o outro do canal uma vez, no fim."""
    import medir_playlist

    res = medir_playlist.medir(tmp_path, 3, 180.0, "sinais")
    tipos = [t for _, _, t in res["video_trechos"]]
    assert tipos == ["jogo", "outro"], res["video_trechos"]
    assert res["video_por_tipo"]["intro"] == 0 and res["video_por_tipo"]["despedida"] == 0
    assert res["video_por_tipo"]["outro"] <= ap.OUTRO  # so o do canal, no fim
    # CONSERTADO na Fase 1C: o juntar agora guarda onde cada episodio comeca (o Transcrever marca na transcricao;
    # aqui a transcricao e falsa). Mas a versao "Melhores momentos" ainda nao usa isso: o defeito continua.
    from videos_longos.juntar import ler_partes

    serie = next((tmp_path / "Área de Trabalho").iterdir())
    completa = next(f for f in serie.glob("*.mp4") if "(completa)" in f.stem)
    assert [(p["ep"], p["inicio"]) for p in ler_partes(completa)] == [(1, 0.0), (2, 180.0), (3, 360.0)]
    print("\n" + medir_playlist.relatorio(res))


@pytest.mark.lento
def test_ponta_a_ponta_hoje_com_um_claude_perfeito(tmp_path):
    """Com um 'Claude' que so marca os picos de verdade: a intro do ep. 1 abria o video (consertado na Fase 2) e as
    bordas cortavam palavras ao meio (consertado na Fase 5)."""
    import medir_playlist

    res = medir_playlist.medir(tmp_path, 3, 180.0, "claude_falso")
    assert res["video_trechos"][0][2] == "jogo"  # CONSERTADO na Fase 2: a intro do ep. 1 nao abre mais o video
    assert res["palavras_cortadas"] == 0  # CONSERTADO na Fase 5
    print("\n" + medir_playlist.relatorio(res))


# ================================================================== FASE 1: serie de fontes e perfil por serie
def test_perfil_da_serie_copia_o_padrao_edita_e_reaproveita(tmp_path, monkeypatch):
    from videos_longos import perfil_serie as ps

    monkeypatch.setattr(ps, "PASTA", tmp_path / "perfis_series")
    novo = ps.criar("Crash Bandicoot")
    assert novo["nome"] == "Crash Bandicoot" and novo["top10"] is True and "legenda_queimada" not in novo
    assert novo["musica_modo"] == "pontual" and ps.listar() == ["Crash Bandicoot"]
    ps.salvar("Crash Bandicoot", {**novo, "jogo": "Crash", "genero": "plataforma", "palavras_intro": "oi, olá",
                                  "duracao_alvo_min": "60", "musica_modo": "qualquer"})  # fmt: skip
    editado = ps.carregar("Crash Bandicoot")
    assert editado["palavras_intro"] == ["oi", "olá"] and editado["duracao_alvo_min"] == 60.0
    assert editado["musica_modo"] == "pontual"  # valor errado volta para o padrao
    assert ps.criar("Crash Bandicoot")["jogo"] == "Crash"  # ja existe: nunca escreve por cima
    # o padrao do canal (perfis_series\_padrao.json) vale para as series novas
    ps.salvar("_padrao", {"genero": "terror", "top10": False})
    assert ps.criar("Outlast")["genero"] == "terror" and ps.carregar("Outlast")["top10"] is False
    assert ps.listar() == ["Crash Bandicoot", "Outlast"]
    assert ps.titulo(editado, "Crash Bandicoot") == "CRASH: OS MOMENTOS MAIS INSANOS DA SÉRIE"


def test_numero_e_titulo_do_episodio_pelo_nome_do_arquivo():
    from videos_longos.juntar import episodio_do_nome, titulos_limpos

    assert episodio_do_nome("01 - ESSE JOGO É BOM #1 - Crash Bandicoot") == (1, "ESSE JOGO É BOM #1 - Crash Bandicoot")
    assert episodio_do_nome("Live de sábado") == (None, "Live de sábado")
    titulos = ["ESSE JOGO É BOM #1 - Crash Bandicoot", "QUE FASE DIFÍCIL #2 - Crash Bandicoot"]
    assert titulos_limpos(titulos) == ["ESSE JOGO É BOM", "QUE FASE DIFÍCIL"]
    assert titulos_limpos(["Sozinho #3"]) == ["Sozinho"]


def test_episodios_da_pasta_da_playlist(tmp_path):
    from videos_longos import serie_melhores as sm

    pasta = tmp_path / "Crash"
    pasta.mkdir()
    for nome in ("02 - QUE FASE #2 - Crash.mp4", "10 - O FIM #10 - Crash.mp4", "01 - COMEÇOU #1 - Crash.mp4",
                 "Crash (completa).mp4", "notas.txt"):  # fmt: skip
        (pasta / nome).write_bytes(b"x")
    eps = sm.episodios_da_pasta(pasta)
    assert [(e["ep"], e["titulo"]) for e in eps] == [(1, "COMEÇOU"), (2, "QUE FASE"), (10, "O FIM")]


def test_projeto_do_episodio_aproveita_o_mesmo_episodio(tmp_path, monkeypatch):

    from videos_longos import serie_melhores as sm

    monkeypatch.setattr(sm, "PASTA_SHORTS", tmp_path / "shorts")
    a, b, c = tmp_path / "a" / "01 - X.mp4", tmp_path / "b" / "01 - X.mp4", tmp_path / "c" / "01 - X.mp4"
    for arq, conteudo in ((a, b"123"), (b, b"123"), (c, b"outro video")):
        arq.parent.mkdir()
        arq.write_bytes(conteudo)
    pasta = sm.projeto_do_episodio(a)
    pasta.mkdir(parents=True)
    (pasta / "projeto.json").write_text(json.dumps({"video": str(a)}), encoding="utf-8")
    assert sm.projeto_do_episodio(a) == pasta
    assert sm.projeto_do_episodio(b) == pasta  # a mesma copia em outra pasta: aproveita
    assert sm.projeto_do_episodio(c).name == "01 - X (2)"  # outro video com o mesmo nome: nao mistura


def test_alucinacao_do_whisper():
    from autoedit import alucinacao

    segs = [{"inicio": 0, "fim": 5, "texto": "fala galera bom dia"},
            {"inicio": 5.2, "fim": 7, "texto": "muito obrigado por assistir se inscreve"},  # despedida de verdade
            {"inicio": 12, "fim": 14, "texto": "Obrigado por assistir!"},  # sozinha, em cima da musica do outro
            {"inicio": 20, "fim": 22, "texto": "Legendas pela comunidade Amara.org", "nsp": 0.8},
            {"inicio": 30, "fim": 31, "texto": "obrigado", "nsp": 0.1, "lp": -0.3},  # agradecendo o chat
            {"inicio": 31.5, "fim": 33, "texto": "valeu demais pessoal"},
            {"inicio": 40, "fim": 41, "texto": "Thank you."}, {"inicio": 41, "fim": 42, "texto": "Thank you."},
            {"inicio": 42, "fim": 43, "texto": "Thank you."}]  # fmt: skip
    achou = alucinacao.marcar(segs)
    assert [a["inicio"] for a in achou] == [12, 20, 40, 41, 42], achou
    assert "repetida" in achou[-1]["motivo"] and "não ouviu voz" in achou[1]["motivo"]


def test_juntar_grava_as_divisas_e_a_transcricao_marca_cada_episodio(tmp_path):

    from videos_longos import juntar

    partes = [tmp_path / "01 - Começo #1 - Série.mp4", tmp_path / "02 - A ponte #2 - Série.mp4"]
    divisas = juntar.partes_do_juntado(partes, [{"duracao": 180.0}, {"duracao": 175.5}])
    assert divisas == [{"arquivo": partes[0].name, "ep": 1, "titulo": "Começo", "inicio": 0.0, "fim": 180.0},
                       {"arquivo": partes[1].name, "ep": 2, "titulo": "A ponte", "inicio": 180.0, "fim": 355.5}]  # fmt: skip
    video = tmp_path / "Série (completa).mp4"
    assert juntar.ler_partes(video) == []
    juntar.arq_partes(video).write_text(json.dumps({"partes": divisas}), encoding="utf-8")
    assert juntar.ler_partes(video) == divisas
    from nucleo import transcrever  # so a parte que grava os arquivos (o Whisper nao roda)

    segs = [{"inicio": 1.0, "fim": 3.0, "texto": "fala galera", "palavras": []},
            {"inicio": 181.0, "fim": 183.0, "texto": "fala galera de novo", "palavras": []}]  # fmt: skip
    pasta = tmp_path / "projeto"
    pasta.mkdir()
    transcrever.gravar_arquivos(pasta, video, 355.5, segs)
    texto = (pasta / "transcricao_para_claude.txt").read_text(encoding="utf-8").splitlines()
    i1, i2 = texto.index("[=== EPISÓDIO 1: Começo ===]"), texto.index("[=== EPISÓDIO 2: A ponte ===]")
    assert texto[i1 + 1].endswith("fala galera") and texto[i2 + 1].endswith("fala galera de novo")
    assert json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))["partes"] == divisas
    from nucleo.claude_local import intervalo_da_parte

    assert intervalo_da_parte("\n".join(texto[4:]))[0] == "00:00:01"  # a marca nao e confundida com fala


def test_outro_pela_envoltoria_do_audio():
    import numpy as np

    from videos_longos import outro

    rng = np.random.default_rng(1)
    env_outro = rng.normal(-20, 6, 160).astype(np.float32)  # 8 s com o "desenho" do volume da musica
    fim = np.concatenate([rng.normal(-30, 6, 500), env_outro + 1.5, rng.normal(-60, 1, 40)]).astype(np.float32)
    k, parecido = outro.onde_comeca(fim, env_outro)
    assert k == 500 and parecido > 0.99
    k, parecido = outro.onde_comeca(rng.normal(-30, 6, 700).astype(np.float32), env_outro)
    assert parecido < outro.PARECIDO_MINIMO  # sem o outro: nao "acha" nada
    assert outro.onde_comeca(env_outro[:50], env_outro) == (None, 0.0)  # o fim e menor que o outro


@pytest.mark.lento
def test_ponta_a_ponta_projeto_de_serie_prepara_cada_episodio(tmp_path, monkeypatch):
    """A pasta da playlist vira o projeto da serie: numero e titulo de cada episodio, o outro achado no fim de cada
    um (pelo audio), a frase inventada pelo Whisper marcada, o resultado para a ponte e o cache por episodio."""
    import subprocess

    from nucleo import claude_local
    from nucleo.comum import PASTA_OUTRO, PASTA_SHORTS
    from videos_longos import serie_melhores as sm

    monkeypatch.setattr(claude_local, "disponivel", lambda: False)  # Fase 3: momentos pelos sinais (sem o Claude)
    pl = ap.gerar_playlist(tmp_path, 3, 120.0)
    PASTA_OUTRO.mkdir(parents=True, exist_ok=True)
    outro = PASTA_OUTRO / "outro.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{120 - ap.OUTRO}", "-i", str(pl["arquivos"][0]), "-t",
                    f"{ap.OUTRO}", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(outro)],
                   check=True)  # fmt: skip
    pasta = sm.criar(pl["pasta"], "Série de Teste")
    for f in sm.fontes(pasta):  # a transcricao (falsa) de cada episodio: o Whisper nao roda aqui
        sm.anotar_episodio(f, "Série de Teste")
        ap.gravar_transcricao(f["pasta"], f["video"], ap.palavras_do_episodio(120.0), 120.0)
    r = sm.analisar(pasta)
    projeto = json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))
    assert projeto["tipo"] == "melhores_serie" and projeto["perfil"] == "Série de Teste"
    assert [(f["ep"], f["titulo_ep"]) for f in projeto["fontes"]] == list(enumerate(ap.TITULOS, 1))
    for e in r["episodios"]:
        assert e["outro_achado"] and abs(e["fim_util"] - (120 - ap.OUTRO)) < 0.6, e
        assert e["alucinacoes"] == 1  # o "Obrigado por assistir" em cima da musica do outro
        assert set(e["zonas"]) == {"intro", "despedida", "outro", "alucinacao"}, e["zonas"]  # Fase 2
        assert e["zonas"]["outro"] == pytest.approx(ap.OUTRO, abs=0.6) and e["zonas"]["intro"] >= ap.INTRO
        assert e["momentos"] >= 1 and e["fonte_momentos"] == "sinais"  # Fase 3 (o som.json medido de verdade)
    assert all(abs(f["fim_util"] - (120 - ap.OUTRO)) < 0.6 for f in projeto["fontes"])
    resultado = json.loads((sm.PASTA_RESULTADOS / f"{pasta.name}.json").read_text(encoding="utf-8"))
    assert resultado["pct"] == 100 and len(resultado["episodios"]) == 3
    assert all("Sem o Claude Code" in a for a in resultado["avisos"]), resultado["avisos"]
    assert resultado["roteiro"]["fonte"] == "studio" and resultado["roteiro"]["momentos"] >= 1  # Fase 4
    assert resultado["duracao_calculada"] > 0 and (pasta / "roteiro.json").exists()
    ep1 = json.loads((PASTA_SHORTS / projeto["fontes"][0]["projeto"] / "projeto.json").read_text(encoding="utf-8"))
    assert ep1["serie"] == {"nome": "Série de Teste", "episodio": 1} and ep1["fonte_baixada"]
    # outra serie com os mesmos episodios: aproveita o que ja foi feito (nao mede o audio de novo)
    pasta2 = sm.criar(pl["pasta"], "Outra Série", perfil="Série de Teste")
    assert [f["projeto"] for f in sm.fontes(pasta2)] == [f["projeto"] for f in projeto["fontes"]]
    from videos_longos import outro as outro_mod

    original, outro_mod.achar_no_fim = outro_mod.achar_no_fim, None  # se chamar, quebra
    try:
        r2 = sm.analisar(pasta2)
    finally:
        outro_mod.achar_no_fim = original
    assert [e["fim_util"] for e in r2["episodios"]] == [e["fim_util"] for e in r["episodios"]]
    # sem o outro na pasta nao da para saber o tamanho dele: nao corta nada e avisa
    outro.unlink()
    achado = outro_mod.achar_no_fim(sm.fontes(pasta)[0]["video"], 120.0)
    assert not achado["achou"] and achado["fim_util"] == 120.0 and "outro está vazia" in achado["aviso"]


def test_ponte_melhores_momentos_serie(tmp_path, monkeypatch):
    from interface_web import acoes, automacao, serie

    chamadas = []

    class Falsa:
        id = "t1"

    for modulo in (acoes, serie):
        monkeypatch.setattr(modulo, "rodar_script", lambda m, *args, **k: chamadas.append((m, args, k)) or Falsa)
    pasta = tmp_path / "Crash"
    pasta.mkdir()
    (pasta / "01 - COMEÇOU #1 - Crash.mp4").write_bytes(b"x")
    (pasta / "02 - QUE FASE #2 - Crash.mp4").write_bytes(b"x")
    r = automacao.executar("melhores_momentos_serie", {"pasta": str(pasta), "serie": "Crash", "top10": False})
    assert r["ok"] and r["tarefa"] == "t1" and r["projeto"] == "Crash - melhores momentos"
    assert [e["titulo"] for e in r["episodios"]] == ["COMEÇOU", "QUE FASE"]
    modulo, args, k = chamadas[0]
    assert modulo == "videos_longos.serie_melhores" and "--sem-top10" in args and "Crash" in args
    assert r["resultado_em"].endswith("automacao/resultados/Crash - melhores momentos.json")
    gerar = {"pasta": str(pasta), "fazer": "gerar"}
    assert "Ainda não tem roteiro" in automacao.executar("melhores_momentos_serie", gerar)["aviso"]
    from nucleo.comum import gravar_json
    from videos_longos import roteiro_melhores, serie_melhores

    projeto = serie_melhores.pasta_da_serie("Crash")
    projeto.mkdir(parents=True, exist_ok=True)
    gravar_json(projeto / "projeto.json", {"tipo": "melhores_serie", "serie": "Crash", "fontes": []})
    cand = {"id": "ep01_01", "ep": 1, "inicio": 10.0, "fim": 40.0, "nota": 9, "titulo": "x", "clima": "epico"}
    gravar_json(projeto / roteiro_melhores.ARQUIVO,
                {"versao": roteiro_melhores.VERSAO, "ordem": ["ep01_01"], "candidatos": [cand]})  # fmt: skip
    r = automacao.executar("melhores_momentos_serie", {**gerar, "mesmo_assim": True})
    assert r["ok"] and chamadas[-1][0] == "videos_longos.render_melhores" and chamadas[-1][1] == (projeto,)
    assert not automacao.executar("melhores_momentos_serie", {"pasta": str(tmp_path / "nada")})["ok"]
    manual = (ap.Path(__file__).resolve().parent.parent / "docs" / "AUTOMACAO.md").read_text(encoding="utf-8")
    assert "`melhores_momentos_serie`" in manual and "Nunca use `juntar` + `escolher_versao`" in manual


# ================================================================== FASE 2: zonas proibidas
def test_zonas_pela_regra_so_no_comeco_e_no_fim_do_episodio():
    from autoedit import zonas as zn

    segs = [{"inicio": 2, "fim": 6, "texto": "Fala galera, bom dia!"},
            {"inicio": 20, "fim": 25, "texto": "hoje a gente vai jogar a fase da ponte"},  # emenda com a 1a
            {"inicio": 900, "fim": 903, "texto": "fala galera do chat"},  # no meio do episodio: nao e intro
            {"inicio": 1500, "fim": 1504, "texto": "What's up guys"},  # no meio: nao
            {"inicio": 1770, "fim": 1775, "texto": "é isso galera, se inscreve no canal"},
            {"inicio": 1780, "fim": 1784, "texto": "see you next time"},
            {"inicio": 1786, "fim": 1788, "texto": "bora zerar"}]  # fmt: skip
    zonas = zn.pela_regra(segs, 0.0, 1800.0)
    assert [(z["tipo"], z["inicio"], z["fim"]) for z in zonas] == [("intro", 0.0, 28.0), ("despedida", 1767.0, 1800.0)]
    # palavra propria do jogo (perfil): "bora zerar" no fim vira despedida tambem
    assert zn.pela_regra(segs[-1:], 0.0, 1800.0, {"palavras_despedida": ["bora zerar"]})[0]["tipo"] == "despedida"
    # um episodio dentro de um video juntado (comeca em 1800): a regra olha o comeco DELE
    assert zn.pela_regra([{"inicio": 1802, "fim": 1805, "texto": "fala galera"}], 1800.0, 3600.0)[0]["inicio"] == 1800


def test_zona_e_dura_o_momento_recua_ou_sai():
    from autoedit import zonas as zn

    zonas = [{"inicio": 0, "fim": 28, "tipo": "intro"}, {"inicio": 100, "fim": 104, "tipo": "alucinacao"}]
    assert zn.encaixar(20, 60, zonas) == (28.5, 60)  # borda recuada com 0,5 s de folga
    assert zn.encaixar(10, 38, zonas) is None  # sobrou 9,5 s (< 12 s): sai
    assert zn.encaixar(90, 130, zonas) == (104.5, 130)  # zona no meio: fica o maior pedaco
    assert zn.encaixar(40, 60, zonas) == (40, 60)
    assert zn.entre(95, 110, zonas) and not zn.entre(40, 90, zonas)
    assert zn.do_claude([{"inicio": 5, "fim": 9, "tipo": "loading"}, {"inicio": 9, "fim": 3}]) == [
        {"inicio": 5.0, "fim": 9.0, "tipo": "loading", "fonte": "claude", "confianca": "media"}]  # fmt: skip
    cenas = [{"tempo": 50, "tipo": "menu", "confianca": "alta"}, {"tempo": 60, "tipo": "menu", "confianca": "alta"},
             {"tempo": 70, "tipo": "gameplay", "confianca": "alta"}]  # fmt: skip
    assert [(z["inicio"], z["fim"], z["tipo"]) for z in zn.pelos_sinais(cenas)] == [(50, 70, "menu")]


def test_zonas_do_projeto_juntado_e_a_versao_melhores(tmp_path):
    """Projeto de video juntado (com as "partes" do Juntar): zonas por episodio, gravadas em analise\\zonas.json;
    a versao Melhores momentos usa elas e a intro protegida nao entra mais."""

    from autoedit import versoes
    from autoedit import zonas as zn

    s = ap.serie(3, 180.0)
    partes = [{"ep": e["ep"], "titulo": e["titulo"], "inicio": e["inicio"], "fim": e["fim"]} for e in s["eps"]]
    ap.gravar_transcricao(tmp_path, tmp_path / "v.mp4", s["palavras"], s["duracao"], partes)
    dados = zn.calcular(tmp_path, s["duracao"])
    assert len(dados["episodios"]) == 3 and zn.guardadas(tmp_path) == dados["zonas"]
    tipos = [(z["tipo"], round(z["inicio"])) for z in dados["zonas"] if z["tipo"] != "alucinacao"]
    assert tipos == [("intro", 0), ("despedida", 152), ("intro", 180), ("despedida", 332), ("intro", 360),
                     ("despedida", 512)], tipos  # fmt: skip
    assert len([z for z in dados["zonas"] if z["tipo"] == "alucinacao"]) == 3  # o "Obrigado por assistir"
    # versao Melhores momentos com um "momento" em cima da intro do ep 2 e a intro do ep 1 "protegida"
    momentos = [{"inicio": 178, "fim": 230, "nota": 10}, {"inicio": 40, "fim": 70, "nota": 9}]
    (tmp_path / "analise" / "melhores.json").write_text(json.dumps({"momentos": momentos}), encoding="utf-8")
    sug = versoes.sugestoes(tmp_path, "melhores", s["duracao"], protegidos=[(0, 20)], base=[])
    fica = [(a, b) for a, b in zip([0.0] + [x["fim"] for x in sug], [x["inicio"] for x in sug] + [s["duracao"]])
            if b - a > 0.5]  # fmt: skip
    assert _entra(fica, 0, 20) == 0 and _entra(fica, 180, 200) == 0 and _entra(fica, 172, 180) == 0
    assert _entra(fica, 205, 228) > 20 and _entra(fica, 40, 70) > 25


def test_editor_nao_protege_a_intro_nos_melhores_momentos():
    from autoedit import predefinicoes
    from editor.estado import EstadoEditor

    e = EstadoEditor("longo", 100.0, predefinicoes.da("longo"), introducao={"inicio": 0, "fim": 10})
    assert e.protegidos() == [(0, 10)]
    e.versao = "melhores"
    assert e.protegidos() == []


# ------------------------------------------------------------------ Fase 3: pedido novo de momentos (momentos_v2)

def _episodio_de_amostra(pasta, dur=600.0, picos_altos=True):
    """Um projeto leve de episodio (1 episodio da amostra): transcricao e um som.json falso (sem ffmpeg), com o
    volume alto nos picos e na intro (a intro e barulhenta, mas e zona proibida)."""
    from autoedit import sinais_audio
    from autoedit.base import PASSO, gravar_cache, pasta_analise

    s = ap.serie(1, dur)
    video = pasta / "ep.mp4"
    ap.gravar_transcricao(pasta, video, s["palavras"], dur)
    vol = [0.30] * int(dur / PASSO)
    for t, a, b, _ in s["partes"]:
        if (t == "pico" and picos_altos) or t == "intro":
            for k in range(int(a / PASSO), int(b / PASSO)):
                vol[k] = 0.95
    gravar_cache(pasta_analise(pasta) / "som.json", video, sinais_audio.VERSAO, {"volume": vol, "passo": PASSO})
    return s, video


def _resposta_boa(s):
    momentos = []
    for k, (_t, a, b, _) in enumerate([p for p in s["partes"] if p[0] == "pico"], 1):
        momentos.append({"inicio_setup": a - 8, "pico": a + 6, "fim_reacao": b + 4, "nota": 10 - k, "tipo": "fail",
                         "clima": "engracado", "titulo": f"pico {k}", "contexto_tela": "", "tentativas": [],
                         "reacao_forte": True, "progresso": k == 3, "por_que": "explode de raiva"})  # fmt: skip
    return {"trechos_nao_usar": [{"inicio": 200, "fim": 230, "tipo": "papo"}], "momentos": momentos}


def test_pedido_v2_leva_o_manual_as_zonas_os_picos_e_o_perfil():
    from autoedit import momentos_v2 as mv

    zonas = [{"inicio": 0, "fim": 23, "tipo": "intro"}, {"inicio": 572, "fim": 600, "tipo": "despedida"}]
    perfil = {"nome": "Série X", "jogo": "Crash Bandicoot", "genero": "plataforma"}
    texto = mv.pedido("[00:00:01-00:00:12] fala galera", {"ep": 3, "titulo": "A ponte"}, perfil, zonas,
                      [(160.0, 0.9), (320.5, 0.5)], 3600.0)  # fmt: skip
    for pedaco in ("### B3.", "### B4.", "Setup", "Crash Bandicoot", "plataforma",
                   "Episódio 3: A ponte", "00:00:00 a 00:00:23: intro", "00:09:32 a 00:10:00: despedida",
                   "00:02:40 (100%)", "00:05:20 (56%)", "de 14 a 20 candidatos", "inicio_setup", "trechos_nao_usar",
                   "por_que_longo", "fala galera"):  # fmt: skip
        assert pedaco in texto, pedaco
    assert "B5" not in texto and "### B6" not in texto  # so as secoes B3 e B4


def test_validador_v2_confere_o_arco_a_duracao_as_zonas_e_as_listas():
    from autoedit import momentos_v2 as mv

    zonas = [{"inicio": 0, "fim": 20, "tipo": "intro"}]
    validar = mv.validador(600.0, zonas, cfg={})

    def m(**x):
        base = {"inicio_setup": 100, "pico": 110, "fim_reacao": 130, "nota": 8, "tipo": "clutch", "clima": "epico",
                "titulo": "t", "por_que": "p"}  # fmt: skip
        return {**base, **x}

    assert validar({"momentos": [m()], "trechos_nao_usar": []}) == []
    assert validar({"momentos": [m(inicio_setup="00:01:40", pico="00:01:50", fim_reacao="00:02:10")]}) == []
    erros = lambda *ms, t=(): " | ".join(validar({"momentos": list(ms), "trechos_nao_usar": list(t)}))  # noqa: E731
    assert "inicio_setup < pico < fim_reacao" in erros(m(pico=140))
    assert "o mínimo é 12" in erros(m(fim_reacao=105, pico=103))
    assert erros(m(fim_reacao=200)) == ""  # 100 s: ate 120 pode (1.21.0; eram 90)
    assert "explique" in erros(m(fim_reacao=230))
    assert erros(m(fim_reacao=230, por_que_longo="o chefe inteiro")) == ""
    assert "zona proibida intro" in erros(m(inicio_setup=10, pico=25, fim_reacao=40))
    assert erros(m(inicio_setup=18.5, pico=25, fim_reacao=40)) == ""  # encostar 1,5 s pode: a borda recua
    assert "zona proibida papo" in erros(m(), t=[{"inicio": 105, "fim": 125, "tipo": "papo"}])
    assert "se sobrepõem" in erros(m(), m(inicio_setup=120, pico=130, fim_reacao=150))
    assert "tipo precisa" in erros(m(tipo="legal")) and "clima precisa" in erros(m(clima="feliz"))
    assert "nota" in erros(m(nota=11)) and "titulo" in erros(m(titulo=" "))
    assert "30 letras" in erros(m(contexto_tela="x" * 31))
    assert "dentro do momento" in erros(m(tentativas=[{"inicio": 50, "fim": 60}]))
    assert "trecho_nao_usar 1: tipo" in erros(m(), t=[{"inicio": 300, "fim": 310, "tipo": "chato"}])
    assert "fora do episódio" in erros(m(inicio_setup=590, pico=600, fim_reacao=620))


def test_momentos_v2_com_o_claude(tmp_path, monkeypatch):
    """Um pedido por episodio, com o validador; a resposta vira momentos com id, as bordas recuam para fora das
    zonas (as do Claude tambem), fica guardado e nao pergunta de novo."""
    from autoedit import momentos_v2 as mv
    from autoedit import zonas as zn

    s, video = _episodio_de_amostra(tmp_path)
    pedidos = []

    def claude(pedido, validar):
        pedidos.append(pedido)
        ruim = {"momentos": [{"inicio_setup": 5, "pico": 10, "fim_reacao": 30, "nota": 9, "tipo": "fail",
                              "clima": "engracado", "titulo": "intro", "por_que": "x"}]}  # fmt: skip
        assert any("zona proibida intro" in e for e in validar(ruim))  # o pedir_json pediria de novo
        r = _resposta_boa(s)
        assert validar(r) == []
        return r

    r = mv.marcar(tmp_path, video, 600.0, {"ep": 2, "titulo": "A fase da ponte"}, {"jogo": "Jogo"}, pedir=claude)
    assert len(pedidos) == 1 and "Episódio 2: A fase da ponte" in pedidos[0]
    assert r["fonte"] == "claude" and not r["aviso"]
    assert [m["id"] for m in r["momentos"]] == ["ep02_01", "ep02_02", "ep02_03"]
    assert [m["nota"] for m in r["momentos"]] == [9, 8, 7] and r["momentos"][2]["progresso"]
    tipos = {z["tipo"] for z in zn.guardadas(tmp_path)}
    assert {"intro", "despedida", "papo"} <= tipos  # o trecho_nao_usar do Claude virou zona
    assert zn.segundos_em_zona([(m["inicio"], m["fim"]) for m in r["momentos"]], zn.guardadas(tmp_path)) == 0
    assert mv.guardados(tmp_path) == r["momentos"]
    r2 = mv.marcar(tmp_path, video, 600.0, {"ep": 2}, {"jogo": "Jogo"}, pedir=lambda *a: 1 / 0)  # do cache
    assert r2["momentos"] == r["momentos"]


def test_momentos_v2_claude_falhou_fica_pelos_sinais(tmp_path):
    from autoedit import momentos_v2 as mv

    _s, video = _episodio_de_amostra(tmp_path)

    def claude(pedido, validar):
        raise RuntimeError("O Claude mandou a resposta com problemas duas vezes")

    r = mv.marcar(tmp_path, video, 600.0, {"ep": 1}, {}, pedir=claude)
    assert r["fonte"] == "sinais" and "picos de volume" in r["aviso"] and r["momentos"]


def test_momentos_v2_sem_o_claude_pelos_picos_e_nunca_na_intro(tmp_path, monkeypatch):
    """Sem o Claude: os picos de volume e de voz viram momentos (a intro, mesmo barulhenta, nunca entra), e falar
    muito sem gritar nao da nota alta. Quando o Claude aparece, pede de novo."""
    from autoedit import momentos_v2 as mv
    from autoedit import zonas as zn
    from nucleo import claude_local

    s, video = _episodio_de_amostra(tmp_path)
    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    r = mv.marcar(tmp_path, video, 600.0, {"ep": 1}, {})
    assert r["fonte"] == "sinais" and "Sem o Claude Code" in r["aviso"]
    melhores = sorted(r["momentos"], key=lambda m: -m["nota"])[:3]
    picos = [(a, b) for t, a, b, _ in s["partes"] if t == "pico"]
    assert all(any(a - 1 <= m["pico"] <= b + 1 for a, b in picos) for m in melhores), melhores
    assert all(m["nota"] >= 9 for m in melhores)
    assert zn.segundos_em_zona([(m["inicio"], m["fim"]) for m in r["momentos"]], zn.guardadas(tmp_path)) == 0
    assert all(m["fim"] - m["inicio"] >= 12 for m in r["momentos"])
    chamou = []
    monkeypatch.setattr(claude_local, "disponivel", lambda: True)
    r2 = mv.marcar(tmp_path, video, 600.0, {"ep": 1}, {}, pedir=lambda p, v: chamou.append(1) or _resposta_boa(s))
    assert chamou and r2["fonte"] == "claude"


def test_momentos_pelos_sinais_quantidade_de_fala_nao_e_nota():
    """Muita fala baixinha (sem pico) perde para um grito curto."""
    from autoedit import momentos_v2 as mv
    from autoedit.base import PASSO

    vol = [0.3] * int(600 / PASSO)
    for k in range(int(300 / PASSO), int(304 / PASSO)):
        vol[k] = 0.95  # um grito de 4 s
    falas = [(t, t + 0.4) for t in [x * 0.5 for x in range(200, 560)]]  # fala sem parar de 100 a 280 s, baixa
    falas += [(300.0, 304.0)]
    r = mv.pelos_sinais(vol, falas, 600.0, cfg={})
    melhor = max(r, key=lambda m: m["nota"])
    assert 299 <= melhor["pico"] <= 305 and melhor["nota"] == 10
    assert all(m["nota"] < 5 for m in r if not 290 <= m["pico"] <= 310)


# ------------------------------------------------------------------ Fase 4: duracao, pre-selecao e roteiro

def _momentos_serie(n_eps=6, por_ep=6, dur=40.0, fraco=None):
    """Momentos falsos de uma serie: em cada episodio, notas 9, 8, 7, 6, 5, 4 espalhadas no tempo."""
    out = []
    for ep in range(1, n_eps + 1):
        for k in range(por_ep):
            nota = 3.0 if ep == fraco else float(9 - (k * 5) % por_ep)
            a = 60.0 + k * 200
            out.append({"id": f"ep{ep:02d}_{k + 1:02d}", "ep": ep, "inicio": a, "pico": a + 25, "fim": a + dur,
                        "nota": nota, "tipo": "fail", "clima": "engracado" if k % 2 else "epico",
                        "titulo": f"m{ep}.{k}", "progresso": k != 1, "reacao_forte": nota >= 8,
                        "por_que": "porque sim"})  # fmt: skip
    return out


def test_roteiro_duracao_o_material_manda():
    from videos_longos import roteiro_melhores as rm

    conf = rm.config_roteiro({}, {})
    bom = [{"inicio": 0, "fim": 1800, "nota": 8}] * 4  # 2 h de material bom
    assert rm.duracao_alvo(bom, 15, conf)["alvo"] == 90 * 60  # 15 h x 6 min (1.21.0; eram 2 min por hora)
    assert rm.duracao_alvo(bom, 3, conf)["alvo"] == 60 * 60  # 18 min sobe para o piso de 60 (tem material)
    pouco = [{"inicio": 0, "fim": 600, "nota": 8}, {"inicio": 0, "fim": 900, "nota": 5}]  # 10 min bons
    assert rm.duracao_alvo(pouco, 3, conf)["alvo"] == 10 * 60  # menos que o piso: usa tudo o que e bom
    assert rm.duracao_alvo([], 3, conf)["alvo"] == 0
    assert rm.duracao_alvo(bom, 3, rm.config_roteiro({}, {"duracao_alvo_min": 10}))["alvo"] == 10 * 60  # o pedido vale
    assert rm.duracao_alvo(pouco, 30, conf)["alvo"] == 10 * 60  # nunca passa do material bom
    muito = [{"inicio": 0, "fim": 3600, "nota": 9}] * 4
    d = rm.duracao_alvo(muito, 30, conf)
    assert d["alvo"] == 180 * 60 and d["partes_sugeridas"] == 2
    assert d["texto"] == "material bom: 4h00 · alvo: 3h00 · 2 partes"
    assert rm.duracao_alvo(muito, 70, rm.config_roteiro({}, {"duracao_alvo_min": 45}))["alvo"] == 45 * 60
    assert rm.config_roteiro({"mm_min_por_hora": 9}, {})["min_por_hora"] == 9  # a trava dos 3 min saiu
    assert rm.config_roteiro({"mm_min_por_hora": 99}, {})["min_por_hora"] == 15
    eps = [{"duracao": 3600, "fim_util": 3590, "zonas": [{"inicio": 0, "fim": 30, "tipo": "intro"},
                                                         {"inicio": 3560, "fim": 3600, "tipo": "despedida"}]}]
    assert rm.horas_de_gameplay(eps) == pytest.approx((3590 - 30 - 30) / 3600)


def test_roteiro_pre_selecao_cota_por_episodio_e_episodio_fraco():
    from collections import Counter

    from videos_longos import roteiro_melhores as rm

    conf = rm.config_roteiro({}, {})
    momentos = _momentos_serie(n_eps=8, por_ep=8, fraco=4)
    cand, avisos = rm.pre_selecionar(momentos, 12 * 60.0, conf)
    por_ep = Counter(m["ep"] for m in cand)
    assert 4 not in por_ep and any("Episódio 4" in a for a in avisos)
    assert all(1 <= por_ep[ep] <= 5 for ep in (1, 2, 3, 5, 6, 7, 8))
    total = sum(m["fim"] - m["inicio"] for m in cand)
    assert 1.5 * 12 * 60 <= total <= 2 * 12 * 60 + 40
    assert all(sum(m["fim"] - m["inicio"] for m in cand if m["ep"] == ep) <= 0.25 * 2 * 12 * 60 for ep in por_ep)
    assert cand == sorted(cand, key=lambda m: (m["ep"], m["inicio"]))
    partes = rm.dividir_em_partes(cand, 400 * 60.0, conf)  # 400 min > 150: 3 partes por arco
    assert len(partes) == 3 and partes[0]["de_ep"] == 1 and partes[-1]["ate_ep"] == 8
    assert all(a["ate_ep"] < b["de_ep"] for a, b in zip(partes, partes[1:]))


def test_roteiro_validador_e_o_roteiro_do_studio():
    from videos_longos import roteiro_melhores as rm

    conf = rm.config_roteiro({"mm_video_inteiro": False}, {"jogo": "Jogo"})
    cand, _ = rm.pre_selecionar(_momentos_serie(), 8 * 60.0, conf)
    titulos = {ep: f"título {ep}" for ep in range(1, 7)}
    r = rm.pelo_studio(cand, 8 * 60.0, titulos, {"jogo": "Jogo"}, "Série", conf)
    validar = rm.validador(cand, 8 * 60.0, conf)
    assert validar(r) == [], validar(r)
    por_id = {m["id"]: m for m in cand}
    assert por_id[r["ordem"][0]]["nota"] >= 8 and por_id[r["ordem"][-1]]["nota"] >= 8
    assert r["blocos"][0]["cartela"] == "EP 1 · título 1" and r["titulo"] == "JOGO: OS MOMENTOS MAIS INSANOS DA SÉRIE"
    assert [t["posicao"] for t in r["top10"]] == list(range(1, 11))

    def erros(**troca):
        return " | ".join(validar({**r, **troca}))

    o = r["ordem"]
    fraco = next(m["id"] for m in cand if m["ep"] == 1 and m["nota"] < 8)
    assert "abra com um de nota 8" in erros(ordem=[fraco] + [i for i in o if i != fraco])
    blocos = rm.blocos_da_ordem(o, por_id)
    trocado = [i for _, ids in [blocos[1], blocos[0]] + blocos[2:] for i in ids]
    assert "episódios precisam vir em ordem" in erros(ordem=trocado)
    assert "não estão nos candidatos" in erros(ordem=o + ["ep99_01"])
    assert "repete" in erros(ordem=o + o[-1:])
    assert "flash passa do teto" in erros(efeitos=[{"id": o[0], "tipo": "flash", "tempo": 1}] * 2)
    assert "texto passa do teto" in erros(efeitos=[{"id": o[0], "tipo": "texto", "tempo": 1}])
    terror = rm.config_roteiro({"mm_video_inteiro": False}, {"genero": "terror"})
    assert not [e for e in rm.validador(cand, 8 * 60.0, terror)({**r, "efeitos": [{"id": o[0], "tipo": "flash",
                                                                                  "tempo": 1}] * 5}) if "flash" in e]
    assert "top10" in erros(top10=r["top10"][:9])
    assert "capitulos" in erros(capitulos=[])
    assert "abre_com" in erros(blocos=[{**r["blocos"][0], "abre_com": "x"}] + r["blocos"][1:])
    assert "somam" in erros(ordem=o[:2])
    musica_ruim = [{"id_ou_cartela": "cartela:42", "inicio_rel": 0, "fim_rel": 5, "clima": "epico", "motivo": "x"}]
    assert "musica 1" in erros(musica=musica_ruim)


def _serie_com_momentos(tmp_path, n_eps=4):
    from autoedit import momentos_v2 as mv
    from nucleo.comum import gravar_json

    eps, todos = [], _momentos_serie(n_eps=n_eps)
    for ep in range(1, n_eps + 1):
        pasta = tmp_path / f"ep{ep}"
        (pasta / "analise").mkdir(parents=True)
        gravar_json(pasta / "analise" / mv.ARQUIVO, {"momentos": [m for m in todos if m["ep"] == ep]})
        gravar_json(pasta / "analise" / "zonas.json", {"zonas": [{"inicio": 0, "fim": 20, "tipo": "intro"}]})
        eps.append({"ep": ep, "titulo": f"título {ep}", "pasta": pasta, "duracao": 3600.0, "fim_util": 3590.0})
    return eps


def test_roteiro_montar_com_o_claude_a_ordem_dele_vale(tmp_path):

    from videos_longos import roteiro_melhores as rm

    eps = _serie_com_momentos(tmp_path)
    pedidos = []

    def claude(pedido, validar):
        pedidos.append(pedido)
        conf = rm.config_roteiro({"mm_video_inteiro": False}, {})
        cand = [ln.split(" | ")[0] for ln in pedido.split("Candidatos")[1].splitlines()[1:] if " | EP " in ln]
        assert cand and validar({"ordem": ["nao_existe"]})
        por_id = {m["id"]: m for e in eps for m in json.loads((e["pasta"] / "analise" / "momentos_v2.json")
                                                               .read_text(encoding="utf-8"))["momentos"]}  # fmt: skip
        r = rm.pelo_studio([por_id[i] for i in cand], 8 * 60.0, {}, {}, "S", conf)
        # o Claude poe o 2o momento antes do 1o no ultimo bloco (o climax no fim): vale do jeito que ele mandou
        assert validar(r) == [], validar(r)
        r["titulo"] = "TÍTULO DO CLAUDE"
        return r

    r = rm.montar(tmp_path, eps, {"jogo": "Jogo"}, "Série", pedir=claude, cfg={"mm_video_inteiro": False})
    assert len(pedidos) == 1 and "### B1." in pedidos[0] and "### B9." in pedidos[0] and "### B3." not in pedidos[0]
    assert r["fonte"] == "claude" and r["titulo"] == "TÍTULO DO CLAUDE"
    guardado = rm.guardado(tmp_path)
    assert guardado["ordem"] == r["ordem"] and [x["id"] for x in r["linha_do_tempo"]] == r["ordem"]
    assert r["capitulos"][0]["tempo"] == 0 and len(r["capitulos"]) == len(r["blocos"])
    assert all(b["tempo"] - a["tempo"] >= 10 for a, b in zip(r["capitulos"], r["capitulos"][1:]))
    linha = r["linha_do_tempo"]
    assert linha[0]["cartela"] and linha[0]["inicio_video"] == pytest.approx(1.2)
    assert r["duracao_video"] == linha[-1]["fim_video"] and r["duracao"]["horas"] == pytest.approx(4 * 3570 / 3600, abs=0.01)


def test_roteiro_montar_sem_o_claude(tmp_path, monkeypatch):
    from nucleo import claude_local
    from videos_longos import roteiro_melhores as rm

    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    r = rm.montar(tmp_path, _serie_com_momentos(tmp_path), {}, "Série", cfg={"mm_abertura": "trailer"})
    assert r["fonte"] == "studio" and r["ordem"] and any("Sem o Claude Code" in a for a in r["avisos"])
    assert any("trailer" in a for a in r["avisos"])


# ------------------------------------------------------------------ Fase 5: bordas e cortes finos

def test_bordas_na_fronteira_de_palavra_ou_estende():
    from autoedit import bordas as bd

    # frase continua de 10 a 14 s (palavras emendadas), pausa de 14 a 16 s, outra frase de 16 a 30 s sem pausa
    palavras = [(10 + k * 0.5, 10.45 + k * 0.5) for k in range(8)] + [(16 + k * 0.5, 16.48 + k * 0.5)
                                                                       for k in range(28)]  # fmt: skip
    p = bd.Pausas(palavras)
    assert bd.inicio(15.0, p) == pytest.approx(15.0)  # ja numa pausa: fica (setup sem fala tambem e jogo)
    assert bd.inicio(15.99, p) == pytest.approx(15.95)  # ...so longe da palavra
    assert bd.fim(15.0, p) == pytest.approx(15.0) and bd.fim(16.0, p) == pytest.approx(15.95)
    assert bd.inicio(16.6, p) == pytest.approx(15.7)  # no meio da fala: a pausa a ate 1 s (antes)
    assert bd.fim(13.2, p) == pytest.approx(14.25)  # no meio da fala: a pausa a ate 1 s (depois)
    assert bd.inicio(22.1, p) == pytest.approx(15.7)  # sem pausa a 1 s: estende (comeca antes)
    assert bd.fim(23.0, p) == pytest.approx(30.28)  # sem pausa a 1 s: estende (termina depois)
    for t in (11.2, 13.3, 16.6, 22.1, 25.3):
        assert not bd.corta_palavra(bd.inicio(t, p), palavras) and not bd.corta_palavra(bd.fim(t, p), palavras)
    # no meio de uma palavra com uma pausa LONGA do lado: anda ate 1 s, nunca atravessa a pausa
    longa = bd.Pausas([(20.0, 25.7), (33.75, 40.0)])
    assert bd.inicio(25.4, longa) == pytest.approx(25.75) and bd.fim(34.0, longa) == pytest.approx(33.7)
    longe = bd.Pausas([(k * 0.5, k * 0.5 + 0.48) for k in range(100)])  # 50 s de fala sem pausa: nao estende
    assert bd.inicio(30.1, longe) == 30.0 and bd.fim(30.1, longe) == pytest.approx(30.48)  # so a palavra
    assert bd.ajustar(0.0, 30.1, longe, 30.1) == (0.0, 30.1)  # comeco e fim do video ficam


def test_juntar_se_perto_nao_junta_episodios_diferentes():
    from autoedit import melhores_momentos as mm

    momentos = [{"inicio": 150, "fim": 176, "nota": 9}, {"inicio": 181, "fim": 200, "nota": 9}]
    assert len(mm.escolher(momentos, 600, 600)) == 1
    assert mm.escolher(momentos, 600, 600, divisas=[180.0]) == [(148.0, 177.5), (179.0, 201.5)]


def test_zonas_divisas_do_video_juntado(tmp_path):
    from autoedit import zonas as zn

    s = ap.serie(3, 180.0)
    partes = [{"ep": e["ep"], "titulo": e["titulo"], "inicio": e["inicio"], "fim": e["fim"]} for e in s["eps"]]
    ap.gravar_transcricao(tmp_path, tmp_path / "v.mp4", s["palavras"], s["duracao"], partes)
    zn.calcular(tmp_path, s["duracao"])
    assert zn.divisas(tmp_path) == [180.0, 360.0] and zn.divisas(tmp_path / "nada") == []


def test_predefinicao_melhores_tv_so_tira_espera_de_verdade():
    from autoedit import predefinicoes

    r = predefinicoes.da("melhores")
    assert r["nome"] == "Melhores (TV)" and r["silencio_min"] == 3.0 and r["silencio_so_sem_acao"]
    assert r["sem_acao_min"] == 3.0 and r["nao_cortar_palavra"] and "melhores" in predefinicoes.TIPOS


def test_momentos_v2_bordas_na_fronteira(tmp_path, monkeypatch):
    from autoedit import bordas as bd
    from autoedit import momentos_v2 as mv
    from nucleo import claude_local

    s, video = _episodio_de_amostra(tmp_path)
    monkeypatch.setattr(claude_local, "disponivel", lambda: True)
    r = mv.marcar(tmp_path, video, 600.0, {"ep": 1}, {}, pedir=lambda p, v: _resposta_boa(s))
    palavras = [(w["i"], w["f"]) for w in s["palavras"]]
    assert r["momentos"] and not [m for m in r["momentos"] if bd.corta_palavra(m["inicio"], palavras)
                                  or bd.corta_palavra(m["fim"], palavras)]  # fmt: skip


# ------------------------------------------------------------------ Fase 6: transicoes, identidade e render

def _roteiro_pequeno():
    cand = [{"id": "ep01_01", "ep": 1, "inicio": 30.0, "fim": 60.0}, {"id": "ep01_02", "ep": 1, "inicio": 10.0,
             "fim": 16.0}, {"id": "ep02_01", "ep": 2, "inicio": 40.0, "fim": 70.0}]  # fmt: skip
    return {"candidatos": cand, "ordem": ["ep01_01", "ep01_02", "ep02_01"], "efeitos": [],
            "blocos": [{"ep": 1, "cartela": "EP 1 · começo"}, {"ep": 2, "cartela": "EP 2 · ponte"}],
            "capitulos": [{"titulo": "EP 1 · começo"}, {"titulo": "EP 2 · ponte"}]}  # fmt: skip


def test_render_plano_das_pecas_na_ordem_do_roteiro():
    from videos_longos import render_melhores as r
    from videos_longos import transicoes as tr

    ident = tr.identidade({}, {})
    fontes = {1: {"video": "a.mp4", "fim_util": 100, "zonas": [{"inicio": 60.4, "fim": 70}]},
              2: {"video": "b.mp4", "fim_util": 100, "zonas": []}}  # fmt: skip
    pecas = r.planejar(_roteiro_pequeno(), fontes, ident, {"mm_respiro": 0.7, "mm_video_inteiro": False})
    assert [p["tipo"] for p in pecas] == ["cartela", "trecho", "emenda", "trecho", "cartela", "trecho"]
    emenda = pecas[2]
    assert emenda["trans"] == "lcut" and emenda["j"] == 1.5 and emenda["lcut"] == 0.3
    # nem o respiro nem o som que passa por cima do proximo entram na zona proibida
    assert emenda["a"] + emenda["j"] + emenda["lcut"] == pytest.approx(60.35)
    assert pecas[1]["b"] == emenda["a"] and not pecas[1]["fade_out"]  # emenda direto, sem repetir nem pular
    assert pecas[3]["a"] == 11.5 and not pecas[3]["fade_in"] and pecas[3]["b"] == 16.0
    assert pecas[4]["texto"] == "EP 2 · ponte" and pecas[5]["video"] == "b.mp4"
    flash = {**_roteiro_pequeno(), "efeitos": [{"id": "ep01_02", "tipo": "flash"}]}
    assert r.planejar(flash, fontes, ident, {"mm_video_inteiro": False})[2]["trans"] == "flash"
    inicios = r.tempos_das_pecas(pecas, Fraction(30))
    caps = r.capitulos_finais(pecas, inicios, _roteiro_pequeno())
    assert [c["titulo"] for c in caps] == ["EP 1 · começo", "EP 2 · ponte"]
    assert caps[0]["tempo"] == 0 and caps[1]["tempo"] == pytest.approx(inicios[4], abs=0.01)
    assert r.chave(pecas[1], {}) == r.chave(dict(pecas[1]), {}) != r.chave(pecas[3], {})


def test_render_so_tira_espera_de_verdade():
    from videos_longos import render_melhores as r

    palavras = [(1.0, 5.0), (12.0, 14.0), (20.0, 29.5)]  # buracos de 5 a 12 s e de 14 a 20 s
    volume = [0.6] * 50 + [0.1] * 70 + [0.6] * 180  # so o 1o buraco e silencioso; no 2o tem acao (som alto)
    regras = {"silencio_min": 3.0, "volume_baixo": 0.25}
    assert r.esperas(0, 30, palavras, volume, 0.1, regras) == [(5.3, 11.7)]
    assert r.esperas(0, 30, palavras, [], 0.1, regras) == []  # sem a medida do som, nao tira nada


def test_identidade_do_canal_num_arquivo_so():

    from nucleo.comum import PASTA_PADRAO
    from videos_longos import transicoes as tr

    assert json.loads((PASTA_PADRAO / tr.ARQUIVO).read_text(encoding="utf-8")) == tr.PADRAO
    assert tr.identidade({}, {"fonte": "Impact"})["fonte"] == "Impact"
    assert tr.identidade({"cor_destaque": "#FF0000"}, {})["cor_destaque"] == "#FF0000"
    assert tr.identidade({"cor_destaque": "vermelho"}, {})["cor_destaque"] == tr.PADRAO["cor_destaque"]
    assert tr.cor_ass("#FFC400") == "&H0000C4FF"
    assert tr.lado_do_selo([0, 0, 0.25, 0.3]) == "direita" and tr.lado_do_selo([0.7, 0, 0.3, 0.3]) == "esquerda"
    ass = tr.ass_cartela("EP 3 · a {ponte}", 1.2, 1920, 1080, tr.identidade({}, {}))
    assert "EP 3" in ass and "a (ponte)" in ass and "&H00C4FF&" in ass


@pytest.mark.lento
@pytest.mark.parametrize("trans", ["seco", "lcut", "whip", "flash"])
def test_render_cada_emenda_tem_o_tamanho_certo(tmp_path, trans):
    """Cada tipo de emenda gera imagem e som com a mesma duracao (senao o video dessincroniza no concat)."""
    from nucleo.video import duracao_video
    from videos_longos import editar_episodio as ee
    from videos_longos import render_melhores as r
    from videos_longos import transicoes as tr

    pl = ap.gerar_playlist(tmp_path, 1, 120.0)
    video, ident = str(pl["arquivos"][0]), tr.identidade({}, {})
    meio = {"whip": ident["whip"] / 2, "flash": ident["flash"] / 2}.get(trans, 0)
    peca = {"tipo": "emenda", "trans": trans, "ep": 1, "video_a": video, "a": 40.0, "video_b": video, "b": 60.0,
            "j": 1.5, "meio": meio, "lcut": 0.3 if trans == "lcut" else 0.0, "dur": 3.0}  # fmt: skip
    (tmp_path / "selo_ep001.ass").write_text(tr.ass_selo(1, 60, 426, 240, ident), encoding="utf-8")
    ctx = {"largura": 426, "altura": 240, "fps": Fraction(30), "ident": ident, "som": None,
           "cod_args": ee.args_video("x264")}  # fmt: skip
    base = tmp_path / "peca"
    assert r._rodar(r.comando(peca, "ffmpeg", base, ctx), tmp_path) == 0
    assert duracao_video(base.with_suffix(".mp4")) == pytest.approx(3.0, abs=0.04)
    assert duracao_video(base.with_suffix(".wav")) == pytest.approx(3.0, abs=0.01)


@pytest.mark.lento
def test_ponta_a_ponta_render_da_serie(tmp_path, monkeypatch):
    """Playlist -> analise -> video: sem intro/despedida/outro, capitulos dentro do mp4, som e imagem do mesmo
    tamanho, e rodar de novo aproveita as pecas prontas."""
    import subprocess

    from nucleo import claude_local
    from nucleo.comum import PASTA_OUTRO
    from nucleo.video import duracao_video
    from videos_longos import perfil_serie
    from videos_longos import render_melhores as r
    from videos_longos import serie_melhores as sm

    monkeypatch.setattr(claude_local, "disponivel", lambda: False)
    pl = ap.gerar_playlist(tmp_path, 3, 120.0)
    PASTA_OUTRO.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{120 - ap.OUTRO}", "-i", str(pl["arquivos"][0]), "-t",
                    f"{ap.OUTRO}", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                    str(PASTA_OUTRO / "outro.mp4")], check=True)  # fmt: skip
    pasta = sm.criar(pl["pasta"], "Série do Render")
    # 6 min de jogo dariam 12 s de video: o perfil pede 2 min, para ter emendas e troca de episodio
    perfil_serie.salvar("Série do Render", {**perfil_serie.carregar("Série do Render"), "duracao_alvo_min": 2})
    for f in sm.fontes(pasta):
        sm.anotar_episodio(f, "Série do Render")
        ap.gravar_transcricao(f["pasta"], f["video"], ap.palavras_do_episodio(120.0), 120.0)
    sm.analisar(pasta)
    kit = r.gerar(pasta, cod="x264")
    assert [v["id"] for v in kit["videos"]] == ["completo", "top10"], kit["avisos"]
    res, top = kit["videos"]
    ordem = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))["ordem"]
    assert len({i[:4] for i in ordem}) == 3 and len(ordem) > 3  # os 3 episodios, com emenda dentro de bloco
    assert [m["id"] for m in res["momentos"]] == ordem and len(res["capitulos"]) == 3
    from videos_longos import mixagem_longo as mix

    for v in kit["videos"]:
        arq = ap.Path(v["arquivo"])
        assert arq.exists() and duracao_video(arq) == pytest.approx(v["duracao"], abs=0.2)
        sonda = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_chapters", "-of", "json",
                                           str(arq)], capture_output=True, text=True, check=True).stdout)  # fmt: skip
        duracoes = [float(s["duration"]) for s in sonda["streams"] if s["codec_type"] in ("video", "audio")]
        assert len(duracoes) == 2 and abs(duracoes[0] - duracoes[1]) < 0.1
        assert [c["tags"]["title"] for c in sonda["chapters"]] == [c["titulo"] for c in v["capitulos"]]
        assert v["capitulos"][0]["tempo"] == 0
        quadros = subprocess.run(["ffmpeg", "-v", "error", "-i", str(arq), "-vf",
                                  "fps=2,crop=60:60:iw-80:ih-80,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                 capture_output=True, check=True).stdout  # fmt: skip
        tipos = [ap.cor_mais_perto(tuple(quadros[k : k + 3])) for k in range(0, len(quadros), 3)]
        # nada de intro, despedida nem outro no meio; o outro uma vez so, no fim
        corte = len(tipos) - int(2 * ap.OUTRO) - 1
        assert not {"intro", "despedida", "outro"} & set(tipos[:corte]), tipos
        assert tipos.count("outro") >= 2 * ap.OUTRO - 4 and tipos[-2] == "outro"
        volume = mix.medir("ffmpeg", ["-i", str(arq)])
        assert volume["i"] == pytest.approx(-14, abs=1) and volume["tp"] <= -1.0, volume
        assert v["legendas"][0].endswith(".pt.srt")
    assert res["musica"] and res["musica"][0]["motivo"] == "ritmo" and mix.ARQ_USADAS.exists()
    n = len(top["momentos"])
    assert top["capitulos"][0]["titulo"].startswith(f"#{n} ") and top["capitulos"][-1]["titulo"].startswith("#1 ")
    assert len(top["capitulos"]) == n and len(kit["thumbs"]) == 3
    selo = (pasta / "_temp" / "pecas" / "selo_ep001.ass").read_text(encoding="utf-8")
    assert ",9," in selo.split("Style: Selo")[1].splitlines()[0]  # camera na esquerda em cima: selo na direita
    antes = {p: p.stat().st_mtime_ns for p in (pasta / "_temp" / "pecas").glob("*.mp4")}
    r.gerar(pasta, cod="x264")
    assert antes == {p: p.stat().st_mtime_ns for p in (pasta / "_temp" / "pecas").glob("*.mp4")}
    # as duas duracoes para o dono comparar (1.21.0): o que e igual nas duas nao e renderizado de novo
    from nucleo import projetos
    from videos_longos import duas_duracoes

    monkeypatch.setattr(duas_duracoes, "alvo_da_curta", lambda _roteiro: 0.5 * res["duracao"])
    duas = r.gerar(pasta, cod="x264", comparar=True)["videos"]
    assert [v["id"] for v in duas] == ["completo", "curta", "top10"]
    curta = duas[1]
    assert 0.3 * res["duracao"] < curta["duracao"] < 0.8 * res["duracao"]
    assert {m["id"] for m in curta["momentos"]} < set(ordem) and curta["arquivo"] != duas[0]["arquivo"]
    assert duracao_video(ap.Path(curta["arquivo"])) == pytest.approx(curta["duracao"], abs=0.2)
    assert mix.medir("ffmpeg", ["-i", curta["arquivo"]])["i"] == pytest.approx(-14, abs=1)
    assert antes == {p: p.stat().st_mtime_ns for p in antes}
    novas = [p for p in (pasta / "_temp" / "pecas").glob("*.mp4") if p not in antes]
    assert len(novas) < curta["pecas"], (len(novas), curta["pecas"])
    assert projetos.info_projeto(pasta)["proximo_longo"] == "serie_escolher"
    duas_duracoes.escolher(pasta, "curta")
    final = json.loads((pasta / "melhores.json").read_text(encoding="utf-8"))["videos"]
    assert [v["id"] for v in final] == ["completo", "top10"] and final[0]["arquivo"] == curta["arquivo"]
    # 1.21.0: o banco de momentos do ano ja sabe em que video cada momento entrou
    from autoedit import banco_momentos

    usados = [m for m in banco_momentos.consultar() if any(u["tipo"] == "serie" for u in m["usos"])]
    assert len(usados) >= len(curta["momentos"])
    assert projetos.info_projeto(pasta)["proximo_longo"] == "publicar"


# ------------------------------------------------------------------ Fase 7: trilha e mixagem
def _video_montado(n=8, dur=40.0):
    """Roteiro com 2 blocos e as pecas (sem emenda) de um video de n momentos; palavras so na 1a metade de cada um."""
    cands, ordem, pecas, inicios, t = [], [], [], [], 0.0
    for k in range(n):
        ep, i = 1 + k // (n // 2), f"m{k}"
        cands.append({"id": i, "ep": ep, "inicio": 100.0 * k, "fim": 100.0 * k + dur, "pico": 100.0 * k + 15,
                      "nota": 9, "clima": "epico", "tipo": "risada" if k == 0 else "clutch"})  # fmt: skip
        ordem.append(i)
        if k % (n // 2) == 0:
            pecas.append({"tipo": "cartela", "ep": ep, "dur": 1.2})
            inicios.append(t)
            t += 1.2
        pecas.append({"tipo": "trecho", "ep": ep, "id": i, "a": 100.0 * k, "b": 100.0 * k + dur, "dur": dur})
        inicios.append(t)
        t += dur
    palavras = {ep: [(100.0 * k + 0.5 * x, 100.0 * k + 0.5 * x + 0.4) for k in range(n) if 1 + k // (n // 2) == ep
                     for x in range(40)] for ep in (1, 2)}  # fmt: skip
    rot = {"candidatos": cands, "ordem": ordem, "climax": ["m5"], "musica": [],
           "blocos": [{"ep": 1, "clima_musica": "engracado"}, {"ep": 2, "clima_musica": "tenso"}]}  # fmt: skip
    return rot, pecas, [*inicios, t], palavras


def test_trilha_pontual_fica_no_teto_e_nunca_comeca_no_meio_da_frase():
    from videos_longos import mixagem_longo as mix

    rot, pecas, inicios, palavras = _video_montado()
    conf = mix.config_mix({}, {})
    assert conf["modo"] == "pontual"
    linhas = mix.mapa(pecas, inicios)
    ws = mix.palavras_no_video(linhas, palavras)
    assert mix.no_video(linhas, "m5", 515.0) == pytest.approx(1.2 * 2 + 40 * 5 + 15)
    janelas, _ = mix.janelas_pontuais(rot, pecas, inicios, linhas, ws, conf)
    total = sum(x["fim"] - x["inicio"] for x in janelas)
    assert 0.10 * inicios[-1] <= total <= 0.25 * inicios[-1] + 0.01
    motivos = [x["motivo"] for x in janelas]
    assert motivos.count("cartela") == 2 and "climax" in motivos
    assert all(b["inicio"] >= a["fim"] for a, b in zip(janelas, janelas[1:]))
    frases = mix.falas(ws, 0.35)
    for x in janelas:
        assert x["motivo"] == "cartela" or not any(a < x["inicio"] < b for a, b in frases)


def test_trilha_abaixa_na_fala_e_some_na_piada():
    from videos_longos import mixagem_longo as mix

    conf = mix.config_mix({}, {})
    pontos = mix.pontos_do_volume(10.0, 40.0, [(15.0, 20.0)], [30.0], conf)
    c = mix.curva(pontos, 10.0, 3000, 100)

    def db(t):
        import math

        v = float(c[int((t - 10) * 100)])
        return 20 * math.log10(v) if v > 1e-6 else -200

    assert db(13) == pytest.approx(-12, abs=0.1) and db(17) == pytest.approx(-22, abs=0.1)
    assert db(20.9) == pytest.approx(-12, abs=0.1)  # voltou em 0,8 s
    assert db(29.75) < -100 and db(31.4) < -100 and db(33) == pytest.approx(-12, abs=0.1)
    assert db(10) < -100 and db(39.98) < -30  # entra e sai com fade


def test_trilha_cama_so_troca_quando_o_clima_muda():
    from videos_longos import mixagem_longo as mix

    rot, pecas, inicios, _ = _video_montado()
    j = mix.janelas_da_cama(rot, mix.mapa(pecas, inicios), mix.config_mix({}, {"musica_modo": "cama"}))
    assert [x["clima"] for x in j] == ["engracado", "tenso"] and j[0]["inicio"] == 0 and j[-1]["fim"] == inicios[-1]


def test_trilha_escolhe_faixa_sem_repetir_e_avisa_pasta_vazia(monkeypatch):
    from shorts import biblioteca
    from videos_longos import mixagem_longo as mix

    monkeypatch.setattr(biblioteca, "listar", lambda tipo: {
        "epico": {f"epico/{n}.mp3": n for n in "abc"}, "geral": {"geral/g.mp3": "g"}})  # fmt: skip
    js = [{"inicio": 100.0 * k, "fim": 100.0 * k + 10, "clima": c, "motivo": "climax"}
          for k, c in enumerate(["epico", "epico", "tenso"])]  # fmt: skip
    out, avisos = mix.escolher_faixas(js, mix.config_mix({}, {}), "S", [{"serie": "outra", "faixas": ["epico/a.mp3"]}])
    assert {x["faixa"] for x in out[:2]} == {"epico/b.mp3", "epico/c.mp3"}  # a da outra serie fica de fora
    assert out[2]["faixa"] == "geral/g.mp3" and "tenso" in avisos[0]


@pytest.mark.lento
def test_volume_final_sem_achatar_a_dinamica(tmp_path):
    """Trecho baixo + grito: o final fica em -14 LUFS, o pico abaixo de -1 dBTP e a diferenca entre os dois fica."""
    import re
    import subprocess

    from videos_longos import mixagem_longo as mix

    wav = tmp_path / "a.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "aevalsrc='sin(2*PI*300*t)*if(lt(mod(t,10),7),0.02,0.35)':s=48000:d=60", str(wav)], check=True)  # fmt: skip
    m = mix.finalizar("ffmpeg", ["-i", str(wav)], None, tmp_path / "f.m4a")
    assert m["ok"] and m["i"] == pytest.approx(-14, abs=1) and m["tp"] <= -1

    def rms(arq, a, d):
        t = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(a), "-t", str(d), "-i", str(arq), "-af", "volumedetect",
                            "-f", "null", "-"], capture_output=True, text=True).stderr  # fmt: skip
        return float(re.search(r"mean_volume: (-?[\d.]+)", t).group(1))

    antes = rms(wav, 17.5, 2) - rms(wav, 12, 3)
    assert rms(tmp_path / "f.m4a", 17.5, 2) - rms(tmp_path / "f.m4a", 12, 3) == pytest.approx(antes, abs=3)


# ------------------------------------------------------------------ Fase 8: imagem e legendas
def test_imagem_tetos_e_desliga_tudo():
    from videos_longos import imagem_melhores as im
    from videos_longos import roteiro_melhores as rm

    rot, pecas, inicios, _ = _video_montado()
    rot["efeitos"] = [{"id": f"m{k}", "tipo": t, "tempo": 15} for k in range(8) for t in ("camera", "texto")]
    rot["candidatos"][0]["contexto_tela"] = "5ª tentativa"
    conf = rm.config_roteiro({}, {})
    cam = {1: [0, 0, 0.25, 0.25], 2: [0, 0, 0.25, 0.25]}
    conta = im.enfeitar(pecas, inicios, rot, {"mm_video_inteiro": False}, conf, cam)
    assert conta == {"camera": 2, "zoom": 0, "texto": 0, "contexto": 1}  # 1 camera a cada 3 min; impacto desligado
    assert [p["id"] for p in pecas if p.get("fx")] == ["m0", "m5"]
    rot, pecas, inicios, _ = _video_montado()
    rot["efeitos"] = [{"id": "m1", "tipo": "zoom", "tempo": 5}]
    im.enfeitar(pecas, inicios, rot, {"mm_zoom": False, "mm_texto_contexto": False}, conf, cam)
    assert not any(p.get("fx") or p.get("textos") for p in pecas)


def test_a_fala_nunca_vira_legenda_no_video_longo(tmp_path, monkeypatch):
    """Legenda na imagem e so dos Shorts: nem o perfil nem o config antigos (com a opcao ligada) poem de volta."""
    from nucleo.comum import gravar_json
    from videos_longos import imagem_melhores as im
    from videos_longos import perfil_serie as ps
    from videos_longos import roteiro_melhores as rm

    monkeypatch.setattr(ps, "PASTA", tmp_path / "perfis_series")
    ps.PASTA.mkdir()
    gravar_json(ps.arquivo("Crash"), {"nome": "Crash", "legenda_queimada": True})
    perfil = ps.carregar("Crash")
    assert "legenda_queimada" not in perfil
    rot, pecas, inicios, _ = _video_montado()
    cfg = {"mm_legenda_queimada": True, "mm_texto_contexto": False}
    im.enfeitar(pecas, inicios, rot, cfg, rm.config_roteiro({}, perfil), {})
    assert not any(p.get("textos") for p in pecas)


def test_imagem_montagem_de_tentativas_e_camera_lenta_sem_cortar_fala():
    from videos_longos import imagem_melhores as im

    m = {"tipo": "tentativas", "tentativas": [[10, 20], [22, 30], [32, 40], [42, 50], [52, 65]]}
    assert im.tentativas(m, 8.0, 70.0) == [(8.0, 20.0, None), (28.8, 30.0, 2), (38.8, 40.0, 3), (48.8, 50.0, 4),
                                           (52.0, 70.0, 5)]  # fmt: skip
    assert im.tentativas({**m, "tentativas": m["tentativas"][:3]}, 8.0, 70.0) is None
    assert im.janela_lenta(20.0, 0.0, 40.0, [(10.0, 18.7), (20.5, 21.0)]) == (19.2, 20.0)
    assert im.janela_lenta(20.0, 0.0, 40.0, [(t / 2, t / 2 + 0.45) for t in range(80)]) is None


def test_legendas_srt_em_portugues_e_ingles(tmp_path):
    from videos_longos import imagem_melhores as im

    ws = [(0.4 * k, 0.4 * k + 0.35, f"palavra{k}") for k in range(20)] + [(3700.0, 3701.5, "fim")]
    pedidos = []

    def pedir(pedido, validar):
        pedidos.append(pedido)
        n = int(pedido.split("São ")[1].split(" linhas")[0])
        assert validar({"linhas": ["x"] * (n + 1)}) and not validar({"linhas": ["word"] * n})
        return {"linhas": ["word"] * n}

    arquivos, avisos = im.gravar_legendas(tmp_path / "V.mp4", ws, "Jogo", {}, pedir)
    pt, en = (a.read_text(encoding="utf-8") for a in arquivos)
    assert [a.name for a in arquivos] == ["V.pt.srt", "V.en.srt"] and not avisos
    assert "01:01:40,000 --> 01:01:41,500\nfim" in pt and en.count("-->") == pt.count("-->") and "word" in en
    assert all(len(x) <= 60 for x in pt.splitlines())
    im.gravar_legendas(tmp_path / "V.mp4", ws, "Jogo", {}, pedir)
    assert len(pedidos) == 1  # nada mudou: nao pede de novo


@pytest.mark.lento
@pytest.mark.parametrize("canto", ["esquerda", "direita"])
def test_imagem_cada_efeito_sai_com_o_tamanho_certo(tmp_path, canto):
    import subprocess
    from fractions import Fraction

    from nucleo import efeitos_video
    from nucleo.video import duracao_video
    from videos_longos import editar_episodio as ee
    from videos_longos import imagem_melhores as im
    from videos_longos import render_melhores as r
    from videos_longos import transicoes

    video = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=426x240:r=30:d=12", "-f", "lavfi",
                    "-i", "sine=d=12", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(video)], check=True)  # fmt: skip
    ident = transicoes.identidade({}, {})
    (tmp_path / "selo_ep001.ass").write_text(transicoes.ass_selo(1, 60, 426, 240, ident), encoding="utf-8")
    area = [0, 0, 0.25, 0.25] if canto == "esquerda" else [0.75, 0.7, 0.25, 0.3]
    p = {"tipo": "trecho", "ep": 1, "id": "x", "video": str(video), "a": 0.0, "b": 10.0, "dur": 10.0, "fade_in": True,
         "fade_out": True, "fx": [{"tipo": "camera", "a": 1.0, "b": 4.0, "area": area},
                                  efeitos_video.montar("zoom", 5.0, efeitos_video.catalogo(), 10.0, area, None, True)],
         "textos": [[0.2, 2.7, "contexto", "5ª tentativa"], [4, 6, "impacto", "NOCAUTE!"], [7, 9, "legenda", "oi"]]}  # fmt: skip
    base = tmp_path / "peca"
    (tmp_path / "peca_t.ass").write_text(im.ass_textos(p["textos"], 426, 240, ident, "direita"), encoding="utf-8")
    ctx = {"largura": 426, "altura": 240, "fps": Fraction(30), "ident": ident, "som": None,
           "cod_args": ee.args_video("x264")}  # fmt: skip
    assert r._rodar(r.comando(p, "ffmpeg", base, ctx), tmp_path) == 0
    assert duracao_video(base.with_suffix(".mp4")) == pytest.approx(10, abs=0.05)
    lento = {**p, "a": 2.0, "b": 2.8, "dur": 1.6, "vel": 0.5, "fx": None, "textos": None}
    assert r._rodar(r.comando(lento, "ffmpeg", tmp_path / "lento", ctx), tmp_path) == 0
    assert duracao_video(tmp_path / "lento.mp4") == pytest.approx(1.6, abs=0.05)
    assert duracao_video(tmp_path / "lento.wav") == pytest.approx(1.6, abs=0.05)


# ------------------------------------------------------------------ Fase 9: kit (partes, Top 10, Shorts, publicacao)
def _roteiro_do_kit(n_eps=4, por_ep=3):
    cands = [{"id": f"ep{e:02d}_{k:02d}", "ep": e, "inicio": 100.0 * k, "fim": 100.0 * k + 40, "pico": 100.0 * k + 30,
              "nota": 7 + (e * k) % 4, "titulo": f"momento {e}.{k}", "clima": "epico", "tipo": "fail"}
             for e in range(1, n_eps + 1) for k in range(1, por_ep + 1)]  # fmt: skip
    ordem = [m["id"] for m in cands]
    return {"candidatos": cands, "ordem": ordem, "blocos": [{"ep": e, "cartela": f"EP {e} · x"} for e in range(1, n_eps + 1)],
            "titulo": "T", "titulo_en": "TE", "descricao": "d", "descricao_en": "de",
            "top10": [{"posicao": k, "id": i} for k, i in enumerate(ordem[:10], 1)],
            "shorts": [{"id": ordem[0]}, {"id": ordem[-1]}]}  # fmt: skip


def test_kit_partes_e_top_em_contagem_regressiva():
    from videos_longos import kit_serie as ks

    rot = _roteiro_do_kit()
    v = ks.videos(rot, {"top10": True}, "Jogo X", {})
    assert [x["id"] for x in v] == ["completo", "top10"]
    top = v[1]
    assert top["roteiro"]["ordem"] == list(reversed(rot["ordem"][:10])) and top["titulo"].startswith("TOP 10 JOGO X")
    textos = [top["cartelas"][i] for i in top["roteiro"]["ordem"]]
    assert textos[0].startswith("#10 · ") and textos[-1].startswith("#1 · ")
    rot["partes"] = [{"de_ep": 1, "ate_ep": 2}, {"de_ep": 3, "ate_ep": 4}]
    v = ks.videos(rot, {"top10": False}, "Jogo X", {})
    assert [(x["id"], x["titulo"], len(x["roteiro"]["ordem"])) for x in v] == [
        ("completo_1", "T (Parte 1)", 6), ("completo_2", "T (Parte 2)", 6)]  # fmt: skip
    # tirou o 1o lugar na revisao: a vaga e preenchida e nao sobra buraco
    menos = {**rot, "ordem": rot["ordem"][1:]}
    top = ks.lista_do_top(menos)
    assert len(top) == 10 and rot["ordem"][0] not in top and top[0] == rot["ordem"][1]
    assert not [x for x in ks.videos({**rot, "ordem": rot["ordem"][:4]}, {"top10": True}, "J", {}) if x["id"] == "top10"]


def test_kit_shorts_viram_sugestao_sem_repetir(tmp_path):
    """Desde a escolha com nota: a serie sugere (analise\\shorts_sugeridos.json) e o cortes.json do dono nao muda."""
    from shorts import cortes as ct
    from videos_longos import kit_serie as ks

    rot = _roteiro_do_kit(2, 2)
    rot["candidatos"][0]["fim"] = 190.0  # 90 s: nao cabe num Short
    fontes = {}
    for ep in (1, 2):
        p = tmp_path / f"ep{ep}"
        p.mkdir()
        fontes[ep] = {"pasta": p}
    meu = {"inicio": "00:10:00", "fim": "00:10:30", "titulo": "meu"}
    (tmp_path / "ep1" / "cortes.json").write_text(json.dumps({"versao": 4, "correcoes": {}, "cortes": [meu]}),
                                                  encoding="utf-8")  # fmt: skip
    n, projetos = ks.sugerir_shorts(tmp_path / "Série X", rot, fontes, {})
    assert n == 2 and projetos == ["ep1", "ep2"]
    assert json.loads((tmp_path / "ep1" / "cortes.json").read_text(encoding="utf-8"))["cortes"] == [meu]
    assert not (tmp_path / "ep2" / "cortes.json").exists()  # sugestao nao conta como "ja escolheu os cortes"
    (s,) = ct.ler_sugeridos(tmp_path / "ep1")
    m = rot["candidatos"][0]
    assert s["video_relacionado"] == "Série X" and s["origem"] == ct.DA_SERIE and s["situacao"] == ""
    assert (s["id"], s["pico"], s["nota"], s["clima"]) == (m["id"], m["pico"], m["nota"], m["clima"])
    assert s["fim"] - s["inicio"] <= 60 and s["inicio"] <= 130 <= s["fim"]
    assert ks.sugerir_shorts(tmp_path / "Série X", rot, fontes, {})[0] == 0
    assert len(ct.ler_sugeridos(tmp_path / "ep1")) == 1


def test_kit_rascunhos_e_link_dos_shorts(tmp_path, monkeypatch):
    from nucleo import comum, etapas, projetos
    from publicacao import fila, rascunhos
    from videos_longos import kit_serie as ks
    from videos_longos import render_melhores as r

    pasta = comum.PASTA_SHORTS / "Kit - melhores momentos"
    (pasta / "episodio").mkdir(parents=True)
    rot = {**_roteiro_do_kit(), "versao": 1, "duracao_video": 480}
    comum.gravar_json(pasta / "roteiro.json", rot)
    comum.gravar_json(pasta / "projeto.json", {"tipo": "melhores_serie", "serie": "Kit", "fontes": [{}, {}]})
    info = projetos.info_projeto(pasta)
    assert info["proximo_longo"] == "serie_revisar" and projetos.so_video_longo(info)
    videos = []
    for i, rotulo in (("completo", "Completo"), ("top10", "Top 10")):
        arq = pasta / "episodio" / f"{i}.mp4"
        arq.write_bytes(b"x")
        videos.append({"id": i, "rotulo": rotulo, "arquivo": str(arq), "titulo": f"T {i}", "descricao": "d",
                       "eps": [1, 2], "capitulos": [{"tempo": 60.0 * k, "titulo": f"EP {k}"} for k in range(3)]})  # fmt: skip
    comum.gravar_json(pasta / "melhores.json", {"videos": videos, "assinatura": r.assinatura_do_roteiro(rot)})
    info = projetos.info_projeto(pasta)
    assert info["proximo_longo"] == "publicar" and [e[2] for e in info["etapas_longo"]] == [True, True, True, False]
    itens = rascunhos.rascunhos_da_serie(info)
    assert [fila.rotulo_episodio(i) for i in itens] == ["Completo", "Top 10"]
    assert "0:00 EP 0" in itens[0]["descricao"] and itens[0]["horario"] < itens[1]["horario"]
    itens[0]["link"] = "https://youtu.be/COMPLETO"
    rascunhos.marcar_no_projeto(itens[0])
    assert ks.link_do_completo(pasta.name, 1) == "https://youtu.be/COMPLETO"
    assert [i["rotulo"] for i in rascunhos.rascunhos_da_serie(info)] == ["Top 10"]
    ep = comum.PASTA_SHORTS / "ep do kit"
    ep.mkdir(parents=True)
    comum.gravar_json(ep / "projeto.json", {"serie": {"nome": "Kit", "episodio": 1}, "fonte_baixada": True})
    comum.gravar_json(ep / "cortes.json", {"versao": 3, "correcoes": {}, "cortes": [
        {"inicio": 1, "fim": 30, "titulo": "a", "video_relacionado": pasta.name}]})  # fmt: skip
    assert rascunhos.link_dos_shorts(ep, 1) == "https://youtu.be/COMPLETO"
    assert not projetos.so_video_longo(projetos.info_projeto(ep))  # recebeu Short: aparece na aba Shorts
    assert etapas.numeros_serie(projetos.info_projeto(pasta))["agendados"] == 1


# ------------------------------------------------------------------ Fases 10 e 11: revisao, checklist, fila e aprender
def _roteiro_de(pasta):
    return json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))


def test_revisao_abre_com_o_tempo_do_efeito_escrito_pelo_claude(serie_na_tela):
    """O Claude escreve "00:00:04" (o formato do pedido): a tela parava com "could not convert string to float"."""
    from interface_web import acoes
    from nucleo.comum import gravar_json, ler_json
    from videos_longos import roteiro_melhores as rm

    arq = serie_na_tela / rm.ARQUIVO
    rot = ler_json(arq, {})
    ident = rot["ordem"][0]
    m = next(x for x in rot["candidatos"] if x["id"] == ident)
    rot["efeitos"] = [{"id": ident, "tipo": "camera", "tempo": "00:00:04"}, {"id": ident, "tipo": "zoom", "tempo": "sei la"}]
    gravar_json(arq, rot)
    r = acoes.executar("serie_abrir", {"p": serie_na_tela.name})
    camera, zoom = r["dados"]["momentos"][0]["quando_efeito"]
    assert camera == {"tipo": "camera", "tempo": 4.0}
    assert zoom["tempo"] == pytest.approx(m.get("pico", m["inicio"]) - m["inicio"], abs=0.01)  # sem tempo: o pico, como no render


def test_revisao_muda_o_roteiro_e_desfaz(serie_na_tela):
    from interface_web import acoes

    p = serie_na_tela.name

    def mudar(op, ident="", valor=None):
        return acoes.executar("serie_mudar", {"p": p, "op": op, "id": ident, "valor": valor})

    d = acoes.executar("serie_abrir", {"p": p})["dados"]
    assert [m["id"] for m in d["momentos"]] == _roteiro_de(serie_na_tela)["ordem"] and len(d["reservas"]) == 3
    assert d["episodios"][0]["zonas"][0][:2] == [0, 20] and d["resumo"]["momentos"] == 9
    d = mudar("tirar", "ep01_03", "muito papo")["dados"]
    assert "ep01_03" in [m["id"] for m in d["reservas"]]
    d = mudar("por", "ep01_02")["dados"]  # entra no lugar certo do episodio dele
    assert [m["id"] for m in d["momentos"]][:3] == ["ep01_00", "ep01_01", "ep01_02"]
    d = mudar("trocar", "ep02_03", "ep02_02")["dados"]
    assert "ep02_02" in [m["id"] for m in d["momentos"]] and "ep02_03" not in [m["id"] for m in d["momentos"]]
    d = mudar("ajustar", "ep01_00", [-1, 0])["dados"]  # 60.0 cairia dentro de "oi" (60.0 a 60.6)
    assert d["momentos"][0]["inicio"] == pytest.approx(60.0, abs=0.05)
    d = mudar("ajustar", "ep01_00", [0, 2.3])["dados"]  # 100.3 e no meio de "oi" (100 a 100.6): vai para o fim dela
    assert d["momentos"][0]["fim"] == pytest.approx(100.63, abs=0.01)
    d = mudar("efeito", "ep01_00", "zoom")["dados"]
    assert d["momentos"][0]["efeitos"] == ["zoom"]
    d = mudar("mover", "ep01_01", 0)["dados"]
    assert d["momentos"][0]["id"] == "ep01_01" and _roteiro_de(serie_na_tela)["blocos"][0]["abre_com"] == "ep01_01"
    d = mudar("cartela", "2", "EP 2 · a virada")["dados"]
    assert _roteiro_de(serie_na_tela)["capitulos"][1]["titulo"] == "EP 2 · a virada"
    assert "aviso" in mudar("trocar", "ep01_01", "ep01_00") and "aviso" in mudar("tirar", "nao existe")
    for _ in range(d["desfazer"]):
        d = mudar("desfazer")["dados"]
    assert len(d["momentos"]) == 9 and d["momentos"][0]["inicio"] == 61.0 and "aviso" in mudar("desfazer")


def test_checklist_barra_e_deixa_gerar_mesmo_assim(serie_na_tela, monkeypatch):
    from interface_web import serie
    from nucleo.comum import gravar_json
    from videos_longos import revisao_serie as rev

    rodou = []
    monkeypatch.setattr(serie, "rodar_script", lambda *a, **k: rodou.append(a) or type("T", (), {"id": "t1"})())
    rot = _roteiro_de(serie_na_tela)
    bom = {x["texto"]: x["ok"] for x in rev.checklist(rot, rev.contexto(serie_na_tela))}
    for texto in ("Nenhum momento em intro, despedida, outro ou espera", "Nenhuma palavra cortada ao meio",
                  "A história anda na ordem em que aconteceu", "Capítulos começando em 0:00", "Efeitos dentro do limite"):  # fmt: skip
        assert bom[texto], texto
    ruim = {**rot, "candidatos": [{**m, "inicio": 10.3} if m["id"] == "ep01_00" else m for m in rot["candidatos"]],
            "ordem": ["ep01_03", *[i for i in rot["ordem"] if i != "ep01_03"]]}  # fmt: skip
    gravar_json(serie_na_tela / "roteiro.json", ruim)
    r = serie.executar("serie_gerar", {"p": serie_na_tela.name})
    erros = {x["texto"] for x in r["checklist"] if not x["ok"]}
    assert not r["gerando"] and not rodou and {"Nenhum momento em intro, despedida, outro ou espera",
        "Nenhuma palavra cortada ao meio", "A história anda na ordem em que aconteceu"} <= erros  # fmt: skip
    r = serie.executar("serie_gerar", {"p": serie_na_tela.name, "mesmo_assim": True})
    assert r["gerando"] and rodou[0][0] == "videos_longos.render_melhores"


def test_fila_de_series_segue_depois_de_um_erro(tmp_path, monkeypatch, sem_ffprobe):
    from interface_web import serie
    from videos_longos import serie_melhores as sm

    raiz = tmp_path / "playlists"
    for nome in ("A", "B", "vazia"):
        (raiz / nome).mkdir(parents=True)
        if nome != "vazia":
            (raiz / nome / "01 - x.mp4").write_bytes(b"x")
    rodou = []
    monkeypatch.setattr(serie, "rodar_script", lambda *a, **k: rodou.append((a, k)) or type("T", (), {"id": "t"})())
    achadas = serie.executar("serie_pasta", {"pasta": str(raiz)})["series"]
    assert [s["serie"] for s in achadas] == ["A", "B"]
    serie.executar("serie_nova", {"series": achadas, "top10": False})
    (modulo, opcao, arq), extra = rodou[0]
    assert modulo == "videos_longos.serie_melhores" and opcao == "--fila" and extra["projeto"] == ""

    def analisar(pasta):
        if pasta.name.startswith("A "):
            raise RuntimeError("deu ruim")
        assert json.loads((pasta / "projeto.json").read_text(encoding="utf-8"))["top10"] is False
        return {"episodios": [1], "roteiro": {"momentos": 3}, "avisos": []}

    monkeypatch.setattr(sm, "analisar", analisar)
    assert sm.fila(arq) == [("A", "deu ruim"), ("B", "")] and not arq.exists()
    assert "aviso" in __import__("interface_web.acoes", fromlist=["x"]).executar(
        "serie_nova", {"series": [{"pasta": str(raiz / "A"), "serie": "X"}, {"pasta": str(raiz / "B"), "serie": "x"}]})


def test_serie_feita_dos_projetos(tmp_path, sem_ffprobe):
    from nucleo.comum import PASTA_SHORTS, gravar_json
    from videos_longos import serie_melhores as sm

    for ep in (2, 1):
        v = tmp_path / f"live {ep}.mp4"
        v.write_bytes(b"x")
        p = PASTA_SHORTS / f"proj serie Z {ep}"
        p.mkdir(parents=True)
        gravar_json(p / "projeto.json", {"video": str(v), "serie": {"nome": "Serie Z", "episodio": ep}, "duracao": 9})
    fontes = sm.fontes(sm.criar(None, "Serie Z"))
    assert [(f["ep"], f["projeto"], f["video"].name) for f in fontes] == [
        (1, "proj serie Z 1", "live 1.mp4"), (2, "proj serie Z 2", "live 2.mp4")]  # fmt: skip
    sm.anotar_episodio(fontes[0], "Serie Z")  # live de verdade nao vira "fonte baixada"
    assert "fonte_baixada" not in json.loads((fontes[0]["pasta"] / "projeto.json").read_text(encoding="utf-8"))


def test_perfil_e_config_pela_tela(serie_na_tela, config_temporaria):
    from interface_web import acoes
    from nucleo.comum import carregar_config

    p = serie_na_tela.name
    r = acoes.executar("serie_perfil", {"p": p, "perfil": {"jogo": "Jogo Y", "clima_musica": "tenso, epico",
                                                          "duracao_alvo_min": "30", "top10": False}})  # fmt: skip
    assert r["perfil"]["clima_musica"] == ["tenso", "epico"] and r["perfil"]["duracao_alvo_min"] == 30
    assert json.loads((serie_na_tela / "projeto.json").read_text(encoding="utf-8"))["top10"] is False
    assert acoes.executar("config_salvar", {"chave": "mm_nota_minima", "valor": "8"})["ok"]
    assert carregar_config()["mm_nota_minima"] == 8
    assert "aviso" in acoes.executar("config_salvar", {"chave": "mm_nota_minima", "valor": "50"})
    assert "aviso" in acoes.executar("config_salvar", {"chave": "mm_modelo_roteiro", "valor": "inventado"})


def test_aprende_com_a_revisao_e_com_a_retencao(serie_na_tela, monkeypatch, tmp_path):
    from autoedit import momentos_v2
    from nucleo.comum import gravar_json
    from videos_longos import aprendizado_serie as ap
    from videos_longos import revisao_serie as rev

    monkeypatch.setattr(ap, "ARQUIVO", tmp_path / "aprendizado_melhores.json")
    assert ap.resumo() == ""
    c, rot = rev.contexto(serie_na_tela), _roteiro_de(serie_na_tela)
    ap.registrar(rot, "Jogo Y", c["perfil"])
    assert ap.resumo() == ""  # sem revisao nao ha preferencia
    for i in ("ep01_03", "ep02_03", "ep03_03"):
        rot = rev.mudar(rot, "tirar", c, i, "muito papo")
    rot = rev.mudar(rot, "por", c, "ep01_02")
    for _ in range(2):  # gerar duas vezes nao conta em dobro
        s = ap.registrar(rot, "Jogo Y", c["perfil"])
    assert len(s["tirou"]) == 3 and [x["id"] for x in s["pos"]] == ["ep01_02"] and s["ficou"] == {"fail": 6}
    texto = ap.resumo("Jogo Y")
    assert "TIRAR papo (3 de 3)" in texto and "MANTÉM: fail" in texto and "muito papo" in texto
    assert "TIRAR papo" in momentos_v2.pedido("t", {"ep": 1}, {**c["perfil"], "aprendizado": texto}, [], [], 600)
    # retencao: a queda cai no momento certo, e a revisao guardada continua
    linha = rot["linha_do_tempo"]
    gravar_json(serie_na_tela / "melhores.json", {"videos": [{"id": "completo", "titulo": "T", "duracao": 400,
        "momentos": [{"id": x["id"], "inicio_video": x["inicio_video"], "fim_video": x["fim_video"]} for x in linha]}]})  # fmt: skip
    with pytest.raises(RuntimeError):
        ap.pedido_retencao(serie_na_tela)
    projeto = json.loads((serie_na_tela / "projeto.json").read_text(encoding="utf-8"))
    gravar_json(serie_na_tela / "projeto.json", {**projeto, "episodios_publicados": {"completo": {"link": "https://y/1"}}})
    assert "https://y/1" in ap.pedido_retencao(serie_na_tela)
    t = linha[1]["inicio_video"] + 5
    gravar_json(serie_na_tela / "retencao.json", {"videos": [{"id": "completo", "quedas": [
        {"inicio": f"00:{int(t // 60):02d}:{int(t % 60):02d}", "queda_pct": 9}, {"inicio": "09:00:00", "queda_pct": 5}]}]})  # fmt: skip
    quedas = ap.aprender_retencao(serie_na_tela, "Jogo Y")
    assert [q["id"] for q in quedas] == [linha[1]["id"]] and "o público foi embora" in ap.resumo()
    # muita coisa aprendida: o resumo nunca passa do limite
    dados = ap.ler()
    for k in range(60):
        dados["series"][f"S{k}"] = {**s, "quando": f"2026-01-{k % 28 + 1:02d}",
                                    "tirou": [{**x, "motivo": "m" * 150} for x in s["tirou"]]}
    ap._gravar(dados)
    assert len(ap.resumo()) <= ap.LETRAS and len(ap.ler()["series"]) == ap.SERIES_GUARDADAS


def test_ponte_revisa_e_confere_antes_de_gerar(serie_na_tela, monkeypatch):
    from interface_web import automacao, serie
    from nucleo.comum import gravar_json

    rodou = []
    monkeypatch.setattr(serie, "rodar_script", lambda *a, **k: rodou.append(a) or type("T", (), {"id": "t"})())
    p = serie_na_tela.name
    assert automacao.executar("serie_mudar", {"p": p, "op": "tirar", "id": "ep01_03"})["ok"]
    rot = _roteiro_de(serie_na_tela)
    gravar_json(serie_na_tela / "roteiro.json", {**rot, "ordem": ["ep01_01", "ep01_00", *rot["ordem"][2:]],
        "candidatos": [{**m, "inicio": 5.0} if m["id"] == "ep01_00" else m for m in rot["candidatos"]]})  # fmt: skip
    pedido = {"pasta": json.loads((serie_na_tela / "projeto.json").read_text(encoding="utf-8"))["pasta_playlist"],
              "serie": "Jogo Y", "fazer": "gerar"}  # fmt: skip
    r = automacao.executar("melhores_momentos_serie", pedido)
    assert not r["ok"] and "Nenhum momento em intro" in r["aviso"] and not rodou
    assert automacao.executar("melhores_momentos_serie", {**pedido, "mesmo_assim": True})["ok"] and len(rodou) == 1
    assert not automacao.executar("serie_pasta", {})["ok"]
    manual = automacao.MANUAL.read_text(encoding="utf-8") if hasattr(automacao, "MANUAL") else ""
    assert not manual or "`serie_mudar`" in manual
