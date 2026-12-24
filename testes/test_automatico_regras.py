# AS REGRAS DURAS do modo automatico (docs/PLANO AUTOMATICO.md, secao 3), lidas do proprio codigo: ele nunca posta, nunca se faz
# passar pelo dono, nao mexe nos programas do PC, e com as chaves desligadas o Studio funciona como antes.
import ast
import re
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"
PASTAS = [p for p in (APP / "automatico", APP / "aprendizado") if p.is_dir()]
ARQUIVOS = sorted(a for p in PASTAS for a in p.rglob("*.py"))
# o que manda video para fora ou muda o canal
PROIBIDOS_MODULOS = ("canal.envio", "canal.corrigir", "canal.login", "canal.chat", "redes_sociais", "publicacao.claude_pc",
                     "publicacao.acabamento", "interface_web.envio")  # fmt: skip
PROIBIDOS_NOMES = {
    "revisao_confirmar", "publicar_confirmar", "redes_postar", "canal_corrigir", "acabamento_fazer",  # as acoes
    "confirmar_revisao", "abrir_pedido", "adicionar", "mandar", "enviar",  # as funcoes
    "confirmado_pela_pessoa", "assim_mesmo",  # o sim que so o dono da
}  # fmt: skip
PROGRAMAS = {"subprocess", "webbrowser", "psutil", "winreg", "pyautogui", "pywinauto"}


def _arvore(arq):
    return ast.parse(arq.read_text(encoding="utf-8"))


def _importa(arvore):
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            yield from (a.name for a in no.names)
        elif isinstance(no, ast.ImportFrom):
            yield no.module or ""
            yield from (f"{no.module}.{a.name}" for a in no.names)


@pytest.mark.parametrize("arq", ARQUIVOS, ids=lambda a: a.stem)
def test_nada_e_postado(arq):
    arvore = _arvore(arq)
    for m in _importa(arvore):
        assert not m.startswith(PROIBIDOS_MODULOS), f"{arq.name} importa {m}"
    for no in ast.walk(arvore):
        nome = (
            no.attr
            if isinstance(no, ast.Attribute)
            else (
                no.id
                if isinstance(no, ast.Name)
                else (
                    no.arg
                    if isinstance(no, ast.keyword)
                    else no.value if isinstance(no, ast.Constant) and isinstance(no.value, str) else ""
                )
            )
        )
        assert nome not in PROIBIDOS_NOMES, f"{arq.name}: {nome}"
        assert not re.match(r"(canal\.envio|redes_sociais\.\w|publicacao\.claude)", str(nome)), f"{arq.name}: {nome}"


@pytest.mark.parametrize("arq", ARQUIVOS, ids=lambda a: a.stem)
def test_nao_abre_nem_procura_programa(arq):
    arvore = _arvore(arq)
    assert not {m.split(".")[0] for m in _importa(arvore)} & PROGRAMAS
    for no in ast.walk(arvore):
        if isinstance(no, ast.Attribute):
            assert no.attr not in ("startfile", "system", "Popen", "EnumWindows", "TerminateProcess", "CreateToolhelp32Snapshot",
                                   "EnumProcesses", "FindWindowW", "spawnv", "execv"), f"{arq.name}: {no.attr}"  # fmt: skip


def test_os_nomes_proibidos_existem_mesmo():
    """Se alguem mudar o nome de uma delas, este teste avisa: a lista de cima precisa mudar junto."""
    tudo = "\n".join(a.read_text(encoding="utf-8") for a in APP.rglob("*.py") if a not in ARQUIVOS)
    for nome in PROIBIDOS_NOMES:
        assert re.search(rf"\b{nome}\b", tudo), nome
    for m in PROIBIDOS_MODULOS:
        caminho = APP / m.replace(".", "/")
        assert caminho.is_dir() or caminho.with_suffix(".py").is_file(), m


def test_o_automatico_so_roda_estes_modulos():
    """Todo programa que ele abre e um modulo do Studio, por um caminho so (passos.rodar_modulo)."""
    texto = (APP / "automatico" / "passos.py").read_text(encoding="utf-8")
    modulos = set(re.findall(r'rodar_modulo\(\s*"([\w.]+)"', texto))
    assert modulos == {
        "videos_longos.juntar", "nucleo.transcrever", "autoedit.analisar", "shorts.gerar_shorts", "publicacao.medir_video",
        "videos_longos.editar_episodio", "publicacao.embalagem", "videos_longos.serie_melhores", "videos_longos.render_melhores",
    }  # fmt: skip
    assert texto.count("acoes.rodar_script(") == 1


def test_a_tela_prontos_so_abre_a_revisao():
    texto = (APP / "interface_web" / "prontos.py").read_text(encoding="utf-8")
    assert "revisao_confirmar" not in texto and "publicar_confirmar" not in texto and "rodar_script" not in texto
    js = (APP / "interface_web" / "web" / "prontos.js").read_text(encoding="utf-8")
    assert 'confirmar"' not in js.replace("dialogo.confirmar", "") and "revisao_confirmar" not in js


def test_vem_tudo_desligado():
    from nucleo.comum import carregar_config

    cfg = carregar_config()
    assert cfg["automatico_ligado"] is False and cfg["automatico_tirar_papo"] is False


def test_a_ponte_nao_liga_nem_escolhe():
    from interface_web.automacao import PERMITIDAS

    delas = {a for a in PERMITIDAS if a.startswith(("automatico", "prontos"))}
    assert delas == {"automatico_estado", "automatico_pausar", "automatico_continuar", "automatico_diario"}
