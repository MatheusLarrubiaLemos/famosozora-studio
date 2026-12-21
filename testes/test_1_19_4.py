# Testes da 1.19.4: o modelo do Whisper no processador passou de "small" para "large-v3-turbo" (o small pulava trechos
# da fala), com a troca automatica uma vez so para quem tinha o padrao antigo e a escolha em Configuracoes > Transcricao.
import json

import pytest


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A pasta de configuracoes e os ajustes deste "PC" em lugar temporario."""
    from nucleo import comum

    pasta = tmp_path / "configuracoes"
    pasta.mkdir()
    ajustes = {}
    monkeypatch.setattr(comum, "PASTA_CONFIG", pasta)
    monkeypatch.setattr(comum, "ler_ajustes", lambda: dict(ajustes))
    monkeypatch.setattr(comum, "salvar_ajustes", lambda m: ajustes.update(m))
    return pasta, ajustes


def _config(pasta, **valores):
    (pasta / "config.json").write_text(json.dumps(valores), encoding="utf-8")


def _ler(pasta):
    return json.loads((pasta / "config.json").read_text(encoding="utf-8"))


def test_padrao_e_o_turbo():
    from nucleo.comum import MODELOS_CPU, PASTA_PADRAO

    assert json.loads((PASTA_PADRAO / "config.json").read_text(encoding="utf-8"))["modelo_cpu"] == "large-v3-turbo"
    assert set(MODELOS_CPU) == {"large-v3-turbo", "small"}


def test_troca_o_small_antigo_uma_vez_so(pc):
    from nucleo import comum

    pasta, ajustes = pc
    _config(pasta, modelo_cpu="small", idioma="pt")
    comum.migrar_modelo_cpu()
    assert _ler(pasta) == {"modelo_cpu": "large-v3-turbo", "idioma": "pt"}  # o resto fica igual
    assert ajustes["migracao_modelo_cpu"] == "1.19.4"
    _config(pasta, modelo_cpu="small")  # depois a pessoa voltou para o small no config.json: nao troca de novo
    comum.migrar_modelo_cpu()
    assert _ler(pasta)["modelo_cpu"] == "small"


def test_nao_troca_o_que_a_pessoa_escolheu(pc):
    from nucleo import comum

    pasta, _ = pc
    _config(pasta, modelo_cpu="small", modelo_cpu_escolhido=True)
    comum.migrar_modelo_cpu()
    assert _ler(pasta)["modelo_cpu"] == "small"
    _config(pasta, modelo_cpu="medium")  # outro modelo de proposito: fica
    pc[1].clear()
    comum.migrar_modelo_cpu()
    assert _ler(pasta)["modelo_cpu"] == "medium"


def test_config_com_erro_ou_sem_config(pc):
    from nucleo import comum

    pasta, ajustes = pc
    comum.migrar_modelo_cpu()  # sem config.json: nada a trocar
    assert ajustes["migracao_modelo_cpu"] == "1.19.4"
    ajustes.clear()
    (pasta / "config.json").write_text("{quebrado", encoding="utf-8")
    comum.migrar_modelo_cpu()  # nao levanta erro e nao mexe no arquivo
    assert (pasta / "config.json").read_text(encoding="utf-8") == "{quebrado"


def test_escolher_o_modelo_na_tela(config_temporaria):
    from interface_web import paginas
    from interface_web.acoes import Aviso
    from nucleo.comum import carregar_config

    c = paginas.config_da_tela()
    assert c["modelo_cpu"] == "large-v3-turbo" and "small" in c["modelos_cpu"]
    paginas.acao_config("config_salvar", {"chave": "modelo_cpu", "valor": "small"})
    cfg = carregar_config()
    assert cfg["modelo_cpu"] == "small" and cfg["modelo_cpu_escolhido"] is True  # a troca automatica nao mexe mais
    with pytest.raises(Aviso):
        paginas.acao_config("config_salvar", {"chave": "modelo_cpu", "valor": "large-v9"})


def test_tela_mostra_a_escolha():
    from pathlib import Path

    js = (Path(__file__).resolve().parent.parent / "app" / "interface_web" / "web" / "telas.js").read_text(
        encoding="utf-8"
    )
    assert 'data-chave="modelo_cpu"' in js and "c.modelos_cpu" in js
