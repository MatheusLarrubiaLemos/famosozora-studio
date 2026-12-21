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
    # CONSERTADO na Fase 1C: o juntar agora guarda onde cada episodio comeca (o Transcrever marca na transcricao;
    # aqui a transcricao e falsa). Mas a versao "Melhores momentos" ainda nao usa isso: o defeito continua.
    from videos_longos.juntar import ler_partes

    serie = next((tmp_path / "Área de Trabalho").iterdir())
    completa = next(f for f in serie.glob("*.mp4") if "(completa)" in f.stem)
    assert [(p["ep"], p["inicio"]) for p in ler_partes(completa)] == [(1, 0.0), (2, 180.0), (3, 360.0)]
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


# ================================================================== FASE 1: serie de fontes e perfil por serie
def test_perfil_da_serie_copia_o_padrao_edita_e_reaproveita(tmp_path, monkeypatch):
    from videos_longos import perfil_serie as ps

    monkeypatch.setattr(ps, "PASTA", tmp_path / "perfis_series")
    novo = ps.criar("Crash Bandicoot")
    assert novo["nome"] == "Crash Bandicoot" and novo["top10"] is True and novo["legenda_queimada"] is False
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
    import json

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
    import json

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
def test_ponta_a_ponta_projeto_de_serie_prepara_cada_episodio(tmp_path):
    """A pasta da playlist vira o projeto da serie: numero e titulo de cada episodio, o outro achado no fim de cada
    um (pelo audio), a frase inventada pelo Whisper marcada, o resultado para a ponte e o cache por episodio."""
    import json
    import subprocess

    from nucleo.comum import PASTA_OUTRO, PASTA_SHORTS
    from videos_longos import serie_melhores as sm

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
    assert all(abs(f["fim_util"] - (120 - ap.OUTRO)) < 0.6 for f in projeto["fontes"])
    resultado = json.loads((sm.PASTA_RESULTADOS / f"{pasta.name}.json").read_text(encoding="utf-8"))
    assert resultado["pct"] == 100 and len(resultado["episodios"]) == 3 and not resultado["avisos"]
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
    from interface_web import acoes, automacao

    chamadas = []

    class Falsa:
        id = "t1"

    monkeypatch.setattr(acoes, "rodar_script", lambda modulo, *args, **k: chamadas.append((modulo, args, k)) or Falsa)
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
    assert "ainda não existe" in automacao.executar("melhores_momentos_serie", {"pasta": str(pasta),
                                                                                  "fazer": "gerar"})["aviso"]  # fmt: skip
    assert not automacao.executar("melhores_momentos_serie", {"pasta": str(tmp_path / "nada")})["ok"]
    manual = (ap.Path(__file__).resolve().parent.parent / "docs" / "AUTOMACAO.md").read_text(encoding="utf-8")
    assert "`melhores_momentos_serie`" in manual and "Nunca use `juntar` + `escolher_versao`" in manual
