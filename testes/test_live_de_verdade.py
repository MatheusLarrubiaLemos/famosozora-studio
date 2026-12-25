# Defeitos que so apareceram no teste com uma live de verdade, no Windows (edicao automatica, 1.31.0).


def test_os_botoes_que_abrem_pasta_abrem_a_pasta(monkeypatch, tmp_path):
    from aprendizado import estudo
    from interface_web import acoes, prontos
    from nucleo import comum

    abertas = []
    monkeypatch.setattr(acoes, "abrir", lambda pasta: abertas.append(pasta) or True)
    monkeypatch.setattr(estudo, "PASTA_CANAL", tmp_path)
    monkeypatch.setattr(comum, "PASTA_MUSICAS", tmp_path / "musicas")
    monkeypatch.setattr(prontos, "salvar_config", lambda mudancas: None)
    assert prontos.executar("aprender_pasta", {}) == {"abriu": True}
    assert prontos.executar("aprender_ligar", {"sim": True}) == {"abriu": True}
    assert prontos.executar("automatico_musicas", {}) == {"abriu": True}
    assert abertas == [tmp_path / "aprender", tmp_path / "aprender", tmp_path / "musicas"]


def test_no_modo_desenvolvedor_a_pasta_das_gravacoes_nao_vai_para_o_github(monkeypatch, tmp_path):
    from nucleo import comum

    monkeypatch.setattr(comum, "APP_INSTALADO", False)
    monkeypatch.setattr(comum, "PASTA_CONFIG", tmp_path / "padrao")
    monkeypatch.setattr(comum, "PASTA_PADRAO", tmp_path / "padrao")
    monkeypatch.setattr(comum, "ARQ_DESTE_PC", tmp_path / "deste_pc.json")
    comum.salvar_config({"automatico_ligado": True, "automatico_pasta": "X:/lives", "idioma": "en"})
    assert comum.ler_json(tmp_path / "padrao" / "config.json") == {"idioma": "en"}
    cfg = comum.carregar_config()
    assert cfg["automatico_ligado"] is True and cfg["automatico_pasta"] == "X:/lives" and cfg["idioma"] == "en"


def test_no_app_instalado_tudo_continua_no_config_deste_pc(monkeypatch, tmp_path):
    from nucleo import comum

    monkeypatch.setattr(comum, "APP_INSTALADO", True)
    monkeypatch.setattr(comum, "PASTA_CONFIG", tmp_path)
    monkeypatch.setattr(comum, "ARQ_DESTE_PC", tmp_path / "deste_pc.json")
    comum.salvar_config({"automatico_ligado": True})
    assert comum.ler_json(tmp_path / "config.json") == {"automatico_ligado": True}
    assert not (tmp_path / "deste_pc.json").exists()


def test_a_montagem_nao_corta_a_hora_que_passou_entre_duas_tentativas():
    """Na live, a 1a tentativa foi aos 5 min e a 2a so aos 65: a hora de jogo do meio (com um chefe) saia do episodio."""
    from autoedit import papeis

    longe = [[318, 334], [3940, 3954], [3975, 3988], [4050, 4063], [4075, 4090], [4095, 4129]]
    cortes = papeis.montagem({"tentativas": [{"o_que": "a jaula", "vezes": longe, "quase": 5, "deu_certo": 6}]})
    assert cortes and all(c["inicio"] >= 3940 for c in cortes)
    assert sum(c["fim"] - c["inicio"] for c in cortes) < 189


def test_a_montagem_ainda_tira_o_caminho_de_volta_entre_tentativas_seguidas():
    from autoedit import papeis

    perto = [[100, 130], [200, 230], [300, 330], [400, 430]]
    cortes = papeis.montagem({"tentativas": [{"o_que": "o chefe", "vezes": perto, "quase": 3, "deu_certo": 4}]})
    assert any(130 <= c["inicio"] < 200 for c in cortes)


def test_a_tela_mostra_a_porcentagem_do_episodio_inteiro(capsys, monkeypatch):
    """Pedaco 9 de 49 com 14% do episodio pronto: a tela mostrava 16,6% andando 49 vezes mais devagar."""
    from nucleo.progresso import ler_linha
    from videos_longos import editar_episodio

    monkeypatch.setattr(editar_episodio, "PREFIXO", "")
    p = editar_episodio.Progresso(1000.0, "[9/49]")
    p.mostrar(400.0, forcar=True)
    lido = ler_linha(capsys.readouterr().out)
    assert lido["pct"] == 40.0 and lido["parte"] == 9

    monkeypatch.setattr(editar_episodio, "PREFIXO", "[2/2]")  # o segundo de dois episodios, na metade
    p.mostrar(500.0, forcar=True)
    assert ler_linha(capsys.readouterr().out)["pct"] == 75.0


def test_corte_com_a_camera_girando_nao_barra_o_episodio_mas_o_perigoso_barra():
    from qualidade import medidas

    def gravidade(n, tipo, limites=None):
        m = {"tem_som": True, "volume": -14.0, "pico": -2.0, "claroes": {"por_segundo": n, "trechos": []}}
        return [p["gravidade"] for p in medidas.julgar(m, tipo, limites=limites)]

    assert gravidade(2, "episodio") == gravidade(3, "serie") == ["avisa"]
    assert gravidade(4, "episodio") == ["bloqueia"]  # perigoso para quem tem epilepsia
    assert gravidade(2, "short") == ["bloqueia"]
    do_dono = medidas.limites_de("episodio", {"qualidade": {"gravidade": {"clarao": "bloqueia"}}})
    assert gravidade(2, "episodio", do_dono) == ["bloqueia"]  # o que o dono escolheu no config.json manda


def test_juntar_mostra_o_andamento_e_avisa_a_ultima_passada(capsys, monkeypatch, tmp_path):
    """A tela ficou meia hora em "100%, falta menos de 1 min": a etapa de juntar nao dizia quanto faltava."""
    import sys

    from nucleo.progresso import ler_linha
    from videos_longos import editar_episodio

    monkeypatch.setattr(editar_episodio, "PREFIXO", "")
    saida = tmp_path / "saida.mp4"
    programa = f"""
import time
with open({str(saida)!r}, "wb") as f:
    for _ in range(2):
        f.write(b"x" * 500); f.flush(); time.sleep(0.6)
raise SystemExit(3)
"""
    assert editar_episodio._com_andamento([sys.executable, "-c", programa], saida, 1000, a_cada=0.1) == 3
    linhas = [x for x in capsys.readouterr().out.splitlines() if x.strip()]
    assert any(ler_linha(x)["pct"] == 50 and ler_linha(x)["etapa"] == "Juntando as partes" for x in linhas)
    assert linhas[-1].strip().startswith("Última passada") and sum("Última" in x for x in linhas) == 1
