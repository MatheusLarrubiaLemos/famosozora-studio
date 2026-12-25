# Testes do "Transcrever a live" dos Videos longos: depois de transcrever, a live ja sai analisada.


def test_transcrever_da_aba_longos_ja_analisa_a_live(tmp_path, monkeypatch, capsys):
    """'Transcrever a live' (aba Videos longos) roda com --analisar: depois de transcrever, ja analisa a live, para o
    editor abrir com as sugestoes de corte. Se a analise der erro, a transcricao continua valendo."""
    from autoedit import analisar
    from nucleo import transcrever

    feitos = []
    monkeypatch.setattr(analisar, "analisar_com_andamento", lambda pasta, **k: (feitos.append(pasta), {
        "sugestoes": [{"acao": "cortar", "inicio": 0, "fim": 600}, {"acao": "manter", "inicio": 700, "fim": 800}],
        "avisos": []})[1])  # fmt: skip
    transcrever.analisar_depois(tmp_path)
    assert feitos == [tmp_path] and "1 cortes sugeridos (10 min a menos)" in capsys.readouterr().out

    def quebra(pasta, **k):
        raise RuntimeError("sem placa")

    class Adiantada:  # 1.19.3: a versao leve que comecou junto com a transcricao para se a analise der erro
        parou = False

        def parar(self):
            self.parou = True

    adiantada = Adiantada()
    monkeypatch.setattr(analisar, "analisar_com_andamento", quebra)
    transcrever.analisar_depois(tmp_path, adiantada)  # nao levanta erro
    assert "A análise não terminou (sem placa)" in capsys.readouterr().out and adiantada.parou


def test_andamento_da_analise(tmp_path):
    """O editor sabe se a analise esta rodando (em outro processo) pelo analisando.json atualizado ha pouco."""
    import time

    from autoedit import analisar
    from nucleo.comum import gravar_json

    (tmp_path / "analise").mkdir()
    arq = tmp_path / "analise" / analisar.ARQ_ANDAMENTO
    assert analisar.andamento(tmp_path) is None
    gravar_json(arq, {"linha": "[2/7] Som  10.0%", "inicio": time.time(), "atualizado": time.time()})
    assert analisar.andamento(tmp_path)["linha"] == "[2/7] Som  10.0%"
    gravar_json(arq, {"linha": "x", "inicio": 0, "atualizado": time.time() - 120})  # parou (app fechado)
    assert analisar.andamento(tmp_path) is None
