# Testes da versao 1.13.0 (design): tema unico (fontes, cores e contraste), trilha de etapas, cartoes com numeros,
# Inicio, tela Tarefa, avisos guardados, revisao antes de agendar e Juntar videos dentro do Studio.
import re
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"
# a aba Reels e TikTok (1.12.0) fica de fora: regra de "facil de remover", o codigo dela nao e mexido
FORA = {"pagina_redes_sociais.py", "tema.py"}


def _arquivos_da_tela():
    for pasta in ("interface", "editor"):
        for arq in sorted((APP / pasta).glob("*.py")):
            if arq.name not in FORA:
                yield arq


# ------------------------------------------------------------------ Fase 1: a base do tema
def test_contraste_de_todos_os_pares_de_texto():
    """Todo texto em cima de um fundo tem contraste de pelo menos 4,5:1 (regra de acessibilidade)."""
    tema = pytest.importorskip("interface.tema")
    baixos = [(a, b, round(tema.contraste(a, b), 2)) for a, b in tema.PARES_DE_CONTRASTE if tema.contraste(a, b) < 4.5]
    assert not baixos, f"pares de cor com pouco contraste: {baixos}"


def test_conta_do_contraste():
    tema = pytest.importorskip("interface.tema")
    assert tema.contraste("#000000", "#FFFFFF") == pytest.approx(21, abs=0.01)
    assert tema.contraste("#777777", "#777777") == pytest.approx(1)


def test_borda_nunca_e_cor_de_texto():
    tema = pytest.importorskip("interface.tema")
    assert tema.BORDA not in tema.CORES_DE_LETRA
    assert all(letra != tema.BORDA for letra, _ in tema.PARES_DE_CONTRASTE)
    padrao = re.compile(r"\b(fg|foreground|disabledforeground|cor)=(tema\.)?BORDA\b")
    achados = [f"{a.name}:{n}" for a in _arquivos_da_tela()
               for n, linha in enumerate(a.read_text(encoding="utf-8").splitlines(), 1) if padrao.search(linha)]  # fmt: skip
    assert not achados, f"BORDA usada como cor de texto: {achados}"


def test_nenhuma_cor_nem_fonte_solta_fora_do_tema():
    """Cores ("#RRGGBB", "white") e fontes (("Segoe UI", n)) so no interface/tema.py."""
    cor = re.compile(r"[\"']#[0-9A-Fa-f]{6}[\"']|(fg|bg|fill|outline)=[\"'](white|black)[\"']")
    fonte = re.compile(r"font=\(|[\"']Segoe UI[\"']|[\"']Consolas[\"']")
    achados = []
    for arq in _arquivos_da_tela():
        for n, linha in enumerate(arq.read_text(encoding="utf-8").splitlines(), 1):
            if cor.search(linha) or fonte.search(linha):
                achados.append(f"{arq.name}:{n}: {linha.strip()[:80]}")
    assert not achados, "\n".join(achados)


def test_letra_minima_9():
    tema = pytest.importorskip("interface.tema")
    tamanhos = [v[1] for k, v in vars(tema).items() if k.startswith("F_") and isinstance(v, tuple)]
    assert tamanhos and min(tamanhos) >= tema.TAMANHO_MINIMO == 9


def test_emoji_so_nos_menus_e_sempre_o_mesmo():
    """Os itens de menu usam a tabela ICONES (com_icone): a mesma acao tem sempre o mesmo emoji."""
    tema = pytest.importorskip("interface.tema")
    assert tema.com_icone("pasta", "Abrir pasta") == "📁  Abrir pasta"
    assert len(set(tema.ICONES)) == len(tema.ICONES)
    # emoji colorido escrito direto no codigo (fora da tabela) so pode aparecer em aviso, nunca em botao
    emoji = re.compile(r"text=f?[\"'][\U0001F300-\U0001FAFF]")
    achados = [f"{a.name}:{n}" for a in _arquivos_da_tela()
               for n, linha in enumerate(a.read_text(encoding="utf-8").splitlines(), 1) if emoji.search(linha)]  # fmt: skip
    assert not achados, f"botao ou texto com emoji fora do menu: {achados}"


def test_espacos_do_tema():
    tema = pytest.importorskip("interface.tema")
    assert (tema.ESP_P, tema.ESP_M, tema.ESP_G, tema.ESP_XG) == (4, 8, 16, 24)
