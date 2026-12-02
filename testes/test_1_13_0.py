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


# ------------------------------------------------------------------ Fase 2: trilha de etapas (sem tela)
def _info(**k):
    base = {"pasta": Path("/nao/existe"), "nome": "x", "transcrito": False, "tem_cortes": False, "n_cortes": 0,
            "n_shorts": 0, "postados": 0, "n_pub": 0, "limpo": False, "projeto": {}, "episodio": "-"}  # fmt: skip
    base.update(k)
    return base


@pytest.mark.parametrize(
    "info, numeros, atual",
    [
        (_info(), {}, "transcrito"),
        (_info(transcrito=True), {}, "cortes"),
        (_info(transcrito=True, tem_cortes=True, n_cortes=0), {}, "cortes"),  # o Claude nao achou corte bom
        (_info(transcrito=True, tem_cortes=True, n_cortes=3, n_shorts=1), {}, "gerados"),
        (_info(transcrito=True, tem_cortes=True, n_cortes=2, n_shorts=2), {"revisados": 1}, "revisados"),
        (_info(transcrito=True, tem_cortes=True, n_cortes=2, n_shorts=2), {"revisados": 2, "agendados": 1}, "agendados"),
        (_info(transcrito=True, tem_cortes=True, n_cortes=2, n_shorts=2), {"revisados": 2, "agendados": 2}, None),
    ],
)
def test_etapas_dos_shorts(info, numeros, atual):
    from nucleo import etapas

    assert etapas.etapa_atual(etapas.etapas_shorts(info, numeros)) == atual


@pytest.mark.parametrize(
    "info, numeros, atual",
    [
        (_info(), {}, "transcrito"),
        (_info(transcrito=True), {"analisado": False}, "analisado"),
        (_info(transcrito=True), {"analisado": True, "sugestoes": 10, "revisadas": 4}, "revisados"),
        (_info(transcrito=True), {"analisado": True, "sugestoes": 10, "revisadas": 10}, "episodio"),
        (_info(transcrito=True, episodio="ok"), {"analisado": True}, "agendado"),
        (_info(transcrito=True, episodio="ok", projeto={"episodio_publicado": {"horario": "x"}}), {}, None),
    ],
)
def test_etapas_do_video_longo(info, numeros, atual):
    from nucleo import etapas

    assert etapas.etapa_atual(etapas.etapas_longo(info, numeros)) == atual


def test_situacoes_da_trilha():
    trilha = pytest.importorskip("interface.trilha")
    etapas = [("a", "A", True), ("b", "B", False), ("c", "C", False), ("d", "D", True)]
    assert [s for *_, s in trilha.situacoes(etapas)] == ["feito", "agora", "falta", "feito"]


def test_numeros_dos_shorts_le_publicacao_e_fila(tmp_path):
    """Revisado = mexido no editor ou ja mandado agendar; agendado = postado no YouTube ou na fila (sem erro)."""
    import json

    from nucleo import etapas

    (tmp_path / "prontos").mkdir()
    (tmp_path / "legendas").mkdir()
    (tmp_path / "legendas" / "01_editada.json").write_text("{}")
    shorts = [{"n": 1, "arquivo": "01 - a.mp4"}, {"n": 2, "arquivo": "02 - b.mp4", "postado": {"youtube": True},
              "agendado_para": "2099-01-02T12:00:00-03:00"}, {"n": 3, "arquivo": "03 - c.mp4"}]  # fmt: skip
    (tmp_path / "prontos" / "publicacao.json").write_text(json.dumps({"shorts": shorts}))
    fila = [{"tipo": "short", "projeto": "proj", "video": str(tmp_path / "prontos" / "03 - c.mp4"), "status": "erro"}]
    num = etapas.numeros_shorts({"pasta": tmp_path, "nome": "proj", "n_shorts": 3}, fila)
    assert (num["revisados"], num["agendados"]) == (2, 1)  # o 3 deu erro na fila: nao conta
    assert num["proximo_dia"].year == 2099
    fila[0]["status"] = "na fila"
    etapas.limpar_cache()
    num = etapas.numeros_shorts({"pasta": tmp_path, "nome": "proj", "n_shorts": 3}, fila)
    assert (num["revisados"], num["agendados"]) == (3, 2)


def test_cache_so_le_de_novo_quando_o_arquivo_muda(tmp_path):
    import os

    from nucleo import etapas

    arq = tmp_path / "a.txt"
    arq.write_text("1")
    lidas = []

    def ler(p):
        lidas.append(1)
        return p.read_text()

    assert etapas.lido(arq, ler) == "1" and etapas.lido(arq, ler) == "1"
    assert len(lidas) == 1
    arq.write_text("22")
    os.utime(arq, ns=(arq.stat().st_atime_ns, arq.stat().st_mtime_ns + 10**9))
    assert etapas.lido(arq, ler) == "22" and len(lidas) == 2
    assert etapas.lido(tmp_path / "nao_existe", ler, "padrao") == "padrao"


# ------------------------------------------------------------------ Fase 5: tela Tarefa
def test_frase_do_erro_pega_a_linha_erro_e_traduz():
    from interface.tela_tarefa import frase_do_erro, frase_principal

    texto = "andando 10%\nTraceback (most recent call last):\n  File x\n\n[ERRO] [Errno 28] No space left on device\n" \
            "Tire um print desta janela e mande pro Claude.\n(detalhes em log)\n"  # fmt: skip
    frase = frase_do_erro(texto, 1)
    assert frase.startswith("O disco está cheio")
    assert frase_do_erro("linha qualquer\nfalhou feio\n", 1) == "falhou feio"
    assert "código 3" in frase_do_erro("", 3)
    assert frase_principal("Transcrever") == "Transcrevendo"
    assert frase_principal("Renderizar o Short 4") == "Renderizando o Short 4"


# ------------------------------------------------------------------ Fase 9: juntar videos (sem tela)
def test_juntar_nome_livre_e_comando(tmp_path):
    from videos_longos import juntar

    (tmp_path / "live.mp4").write_bytes(b"x")
    assert juntar.nome_livre(tmp_path, "live.mp4").name == "live_2.mp4"  # nunca sobrescreve
    assert juntar.nome_livre(tmp_path, 'a:b?"c').name == "a_b__c.mp4"
    assert juntar.nome_livre(tmp_path, "  ").name == "video_juntado.mp4"
    igual = {"duracao": 10.0, "largura": 1920, "altura": 1080, "fps": 60.0, "tem_audio": True, "assinatura": "x"}
    partes = [tmp_path / "p1.mp4", tmp_path / "it's p2.mp4"]
    args = juntar.comando(partes, [igual, igual], tmp_path / "s.mp4", tmp_path / "lista.txt")
    assert "-c" in args and args[args.index("-c") + 1] == "copy"  # modo rapido
    assert "it'\\''s p2.mp4" in (tmp_path / "lista.txt").read_text(encoding="utf-8")
    outra = {**igual, "assinatura": "y", "tem_audio": False}
    args = juntar.comando(partes, [igual, outra], tmp_path / "s.mp4", tmp_path / "lista2.txt")
    filtro = args[args.index("-filter_complex") + 1]
    assert "libx264" in args and "scale=1920:1080" in filtro and "anullsrc" in filtro and "concat=n=2" in filtro


@pytest.mark.lento
def test_juntar_de_verdade_com_ffmpeg(tmp_path, monkeypatch):
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        pytest.skip("sem ffmpeg")
    from nucleo import comum
    from videos_longos import juntar

    monkeypatch.setattr(juntar, "ARQ_ULTIMO_JUNTADO", tmp_path / "ultimo.txt")
    partes = []
    for k, tamanho in enumerate(("320x240", "320x240", "160x120")):
        p = tmp_path / f"parte {k + 1}.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=size={tamanho}:rate=25",
                        "-f", "lavfi", "-i", "sine=frequency=440", "-t", "1", "-pix_fmt", "yuv420p", "-shortest",
                        str(p)], check=True)  # fmt: skip
        partes.append(p)
    saida = juntar.juntar(tmp_path / "rapido.mp4", partes[:2])  # iguais: so emenda
    assert 1.8 < juntar.info_video(saida)["duracao"] < 2.3
    assert (tmp_path / "ultimo.txt").read_text(encoding="utf-8") == str(saida)
    saida = juntar.juntar(tmp_path / "recodificado.mp4", partes)  # a 3a e diferente: recodifica
    info = juntar.info_video(saida)
    assert 2.7 < info["duracao"] < 3.4 and (info["largura"], info["altura"]) == (320, 240)
    with pytest.raises(FileExistsError):
        juntar.juntar(saida, partes[:2])
    assert comum  # (importado so para garantir que o modulo carrega sem o Studio)
