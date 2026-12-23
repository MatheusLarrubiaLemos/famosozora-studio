# EFEITOS E SONS nas telas novas (Configuracoes > Efeitos de video, e Musicas e efeitos sonoros): ligar, desligar e
# ajustar cada efeito do catalogo (nucleo/efeitos_video.py), ver um num video do dono (nucleo/amostra_efeito.py) e ouvir e
# aprovar, um por um, os sons que o Studio cria (nucleo/pacote_sons.py). A tela fica em web/efeitos.js.
# As acoes que MUDAM alguma coisa comecam com "config_": a ponte de automacao nao faz essas (so o dono, na tela).
from interface_web.acoes import Aviso, rodar_script, tarefas

MODULO = "nucleo.amostra_efeito"


def efeitos() -> dict:
    """O catalogo e as amostras que ja existem ({tipo: {"arquivo", "video", "som", "falta_som"...}})."""
    from nucleo import comum, efeitos_video
    from nucleo.amostra_efeito import ajustes, pasta_das_amostras

    amostras, cat = {}, efeitos_video.catalogo()["efeitos"]
    for arq in pasta_das_amostras().glob("*.json"):
        dados, video = comum.ler_json(arq, {}) or {}, arq.with_suffix(".mp4")
        if video.exists() and dados.get("tipo") == arq.stem and arq.stem in cat:
            dados["em_dia"] = dados.pop("ajustes", None) == ajustes(cat[arq.stem])
            amostras[arq.stem] = {**dados, "arquivo": str(video), "versao": int(video.stat().st_mtime)}
    return {**efeitos_video.para_tela(), "amostras": amostras}


def ver(tipo: str) -> dict:
    from nucleo import efeitos_video

    if tipo not in efeitos_video.catalogo()["efeitos"]:
        raise Aviso("Esse efeito não existe.")
    if any(t["situacao"] == "rodando" and t["modulo"] == MODULO for t in tarefas()):
        raise Aviso("Já estou montando uma amostra. Espere ela terminar.")
    return {"tarefa": rodar_script(MODULO, tipo).id}


def sons() -> dict:
    from nucleo import pacote_sons

    pacote_sons.criar()
    return pacote_sons.lista()


def quantos_para_ouvir() -> int:
    from nucleo import pacote_sons

    return pacote_sons.lista()["faltam"]


def executar(acao: str, dados: dict) -> dict | None:
    """As acoes desta tela (chamado pelo acoes.executar). None = nao e daqui."""
    if acao not in ("efeitos", "efeito_ver", "sons", "config_efeito_mudar", "config_efeito_voltar", "config_som_aprovar",
                    "config_som_recusar", "config_som_origem"):  # fmt: skip
        return None
    from nucleo import efeitos_video, pacote_sons

    try:
        if acao == "efeitos":
            return efeitos()
        if acao == "efeito_ver":
            return ver(str(dados.get("tipo") or ""))
        if acao == "sons":
            return sons()
        if acao == "config_efeito_mudar":
            efeitos_video.mudar(str(dados.get("tipo") or ""), str(dados.get("campo") or ""), dados.get("valor"))
            return efeitos()
        if acao == "config_efeito_voltar":
            efeitos_video.voltar_ao_padrao(str(dados.get("tipo") or ""))
            return efeitos()
        if acao == "config_som_aprovar":
            pacote_sons.aprovar(str(dados.get("id") or ""))
        elif acao == "config_som_recusar":
            pacote_sons.recusar(str(dados.get("id") or ""))
        else:
            pacote_sons.anotar_origem(
                str(dados.get("rel") or ""), str(dados.get("tipo") or ""), str(dados.get("onde") or "")
            )
        return pacote_sons.lista()
    except RuntimeError as e:
        raise Aviso(str(e)) from None
