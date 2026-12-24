# O Short bem montado: area segura, texto na tela, abertura, enquadramento, efeitos, final e volume. Os testes rapidos
# conferem as contas e o .ass; os lentos renderizam com o ffmpeg de verdade e medem o arquivo pronto.
import re
import struct
import subprocess

import pytest
from conftest import RAIZ

np = pytest.importorskip("numpy")
import medir_short as ms  # noqa: E402  (precisa do numpy)


# ------------------------------------------------------------------ parte A: area segura, fonte e texto na tela
@pytest.fixture
def lg(monkeypatch):
    """O modulo das legendas com o config de fabrica e uma "fonte" de medida conhecida (cada letra = metade do tamanho)."""
    from shorts import legendas

    cfg = {**legendas.CFG, "layout": "camera", "camera_area": [0.75, 0.0, 0.25, 0.2469], "altura_camera": 600,
           "posicao_legenda": 520, "tamanho_legenda": 96, "borda_legenda": 4, "palavras_por_legenda": 3,
           "shorts_area_segura": [110, 290, 930, 1300], "legenda_maiuscula": True, "legenda_palavra_maior": False}  # fmt: skip
    monkeypatch.setattr(legendas, "CFG", cfg)
    monkeypatch.setattr(legendas, "_medidas", lambda nome: lambda letra: 0.5)
    return legendas


def _fala(texto, passo=0.4):
    return [{"i": passo * k, "f": passo * (k + 1), "p": p} for k, p in enumerate(texto.split())]


def _estilo(ass, nome):
    campos = next(x for x in ass.splitlines() if x.startswith(f"Style: {nome},")).split(",")
    return {"tamanho": int(campos[2]), "lados": (int(campos[19]), int(campos[20])), "pe": int(campos[21])}


def _fonte_de_mentira(larguras: dict, por_em=1000, sobe=900, desce=300) -> bytes:
    """Um arquivo .ttf minimo, so com o que o Studio le: head, hhea, hmtx, OS/2 e cmap (formato 4)."""
    letras = sorted(larguras)
    segmentos = [(ord(c), k + 1) for k, c in enumerate(letras)] + [(0xFFFF, 0)]
    n = len(segmentos)
    formato4 = struct.pack(">HHHHHHH", 4, 16 + 8 * n, 0, 2 * n, 0, 0, 0)
    formato4 += b"".join(struct.pack(">H", c) for c, _ in segmentos) + b"\0\0"
    formato4 += b"".join(struct.pack(">H", c) for c, _ in segmentos)
    formato4 += b"".join(struct.pack(">H", (g - c) & 0xFFFF) for c, g in segmentos) + b"\0\0" * n
    tabelas = {
        b"OS/2": b"\0" * 74 + struct.pack(">HH", sobe, desce),
        b"cmap": struct.pack(">HHHHI", 0, 1, 3, 1, 12) + formato4,
        b"head": b"\0" * 18 + struct.pack(">H", por_em) + b"\0" * 34,
        b"hhea": b"\0" * 4 + struct.pack(">hh", 700, -200) + b"\0" * 26 + struct.pack(">H", len(letras) + 1),
        b"hmtx": struct.pack(">Hh", 333, 0) + b"".join(struct.pack(">Hh", larguras[c], 0) for c in letras),
    }
    topo, corpo, onde = struct.pack(">IHHHH", 0x00010000, len(tabelas), 0, 0, 0), b"", 12 + 16 * len(tabelas)
    for nome, dados in tabelas.items():
        dados += b"\0" * (-len(dados) % 4)
        topo += struct.pack(">4sIII", nome, 0, onde + len(corpo), len(dados))
        corpo += dados
    return topo + corpo


def test_a_largura_do_texto_vem_do_arquivo_da_fonte(tmp_path, monkeypatch):
    from shorts import legendas

    arq = tmp_path / "f.ttf"
    arq.write_bytes(_fonte_de_mentira({"A": 800, "I": 300, "Ç": 700}))
    monkeypatch.setattr(legendas, "_arquivo_da_fonte", lambda nome: arq)
    legendas._medidas.cache_clear()
    try:
        # o tamanho do .ass vale a altura inteira da fonte (900 + 300), e nao os 1000 do "em"
        assert legendas.largura_do_texto("AIÇ", 120) == pytest.approx(120 * (800 + 300 + 700) / 1200)
        assert legendas.largura_do_texto("?", 120) == pytest.approx(120 * 333 / 1200)  # letra que a fonte nao tem
        monkeypatch.setattr(legendas, "_arquivo_da_fonte", lambda nome: None)
        legendas._medidas.cache_clear()
        assert legendas.largura_do_texto("AAA", 100) == pytest.approx(3 * 100 * legendas.LETRA_SEM_FONTE)
    finally:
        legendas._medidas.cache_clear()


def test_o_texto_cabe_e_a_letra_so_diminui_quando_precisa(lg):
    um, palavras = 1.0, ["OLHA", "ISSO", "AQUI"]  # 48 px por letra: 4 letras = 192, com 48 de espaco
    assert lg.encaixar([(p, um) for p in palavras], 96, 780) == (96, [(0, 3)])
    assert lg.encaixar([(p, um) for p in palavras], 96, 500) == (96, [(0, 2), (2, 3)])  # duas linhas, letra igual
    tamanho, linhas = lg.encaixar([("INACREDITAVELMENTE", um)], 96, 780)  # 18 letras = 864: nao ha onde quebrar
    assert linhas == [(0, 1)] and lg.largura_do_texto("INACREDITAVELMENTE", tamanho) <= 780 and tamanho > 80
    assert lg.encaixar([("ABCDEFGHIJKLMNO", 1.18)], 96, 780)[0] < 96  # a palavra que cresce conta ja crescida


def test_todo_texto_fica_na_area_segura(lg):
    ass = lg.montar_ass([(0.0, _fala("caraca INACREDITAVELMENTE isso"), 3.0)], "", "t", 6.0, 3.0)
    legenda = _estilo(ass, "Legenda")
    # antes: margem 60 e o pe da legenda em y 1400
    assert legenda["lados"] == (150, 150) and 1920 - legenda["pe"] <= 1300
    for nome in ("Titulo", "Tela", "Gancho", "FinalTopo", "FinalCTA", "FinalURL"):
        assert _estilo(ass, nome)["lados"] == (150, 150), nome
    assert "\\fs" in next(x for x in ass.splitlines() if "INACREDITAVELMENTE" in x)  # a palavra comprida encolheu


def test_legenda_para_acima_do_meio_do_jogo_quando_a_camera_esta_em_cima(lg):
    blocos = [(0.0, _fala("oi gente"), 2.0)]
    com_camera = 1920 - _estilo(lg.montar_ass(blocos, "", "", 2.0, None), "Legenda")["pe"]
    so_jogo = 1920 - _estilo(lg.montar_ass(blocos, "", "", 2.0, None, camera=[]), "Legenda")["pe"]
    assert com_camera <= 1260 - 60  # o meio do jogo fica em 600 + 1320 / 2
    assert 1290 <= so_jogo <= 1300


def test_quem_mudou_a_posicao_da_legenda_continua_com_a_dele(lg, monkeypatch):
    assert lg.aviso_da_posicao() == ""  # 520 = o que vinha com o Studio: ninguem escolheu nada
    monkeypatch.setitem(lg.CFG, "posicao_legenda", 400)
    ass = lg.montar_ass([(0.0, _fala("oi"), 1.0)], "", "", 1.0, None)
    assert _estilo(ass, "Legenda")["pe"] == 400
    assert "400" in lg.aviso_da_posicao()
    monkeypatch.setitem(lg.CFG, "posicao_legenda", 700)  # mais alta que o limite: nada a avisar
    assert lg.aviso_da_posicao() == ""


def _tela(ass):
    linhas = [x for x in ass.splitlines() if x.startswith("Dialogue:") and ",Tela," in x]
    return linhas[0] if linhas else None


def test_texto_na_tela_ja_no_quadro_zero_e_longe_do_rosto(lg):
    texto = {"texto": "o chefe que ninguém passa", "dura": 2.6}
    blocos = [(0.0, _fala("oi gente"), 9.0)]
    linha = _tela(lg.montar_ass(blocos, "", "", 9.0, None, texto_tela=texto))
    assert linha.startswith("Dialogue: 3,0:00:00.00,0:00:02.60,Tela,")
    assert "\\fad(0," in linha  # aparece inteiro no quadro 0: e a capa do Short no feed
    assert "NINGUÉM" in linha
    y = int(re.search(r"\\pos\(540,(\d+)\)", linha).group(1))
    assert y >= 600  # embaixo da camera
    y_jogo = int(re.search(r"\\pos\(540,(\d+)\)", _tela(
        lg.montar_ass(blocos, "", "", 9.0, None, texto_tela=texto, camera=[(5.0, 9.0)]))).group(1))  # fmt: skip
    assert 290 <= y_jogo < 330  # jogo em tela cheia no comeco: o texto fica no alto
    assert _tela(lg.montar_ass(blocos, "", "", 9.0, None)) is None  # sem o texto no corte, nao inventa


def test_texto_na_tela_nao_encosta_na_legenda(lg):
    texto = {"texto": "sete palavras bem compridas aparecendo aqui embaixo", "dura": 2.6}
    ass = lg.montar_ass([(0.0, _fala("oi"), 9.0)], "", "", 9.0, None, texto_tela=texto, mostrar_nome=True)
    linha = _tela(ass)
    y, letra = int(re.search(r"\\pos\(540,(\d+)\)", linha).group(1)), int(re.search(r"\\fs(\d+)", linha).group(1))
    pe = 1920 - _estilo(ass, "Legenda")["pe"]
    alto_da_legenda = pe - 2 * 96 - 48  # duas linhas mais o nome de quem fala
    assert y + letra * (linha.count("\\N") + 1) < alto_da_legenda


def test_titulo_espera_o_texto_da_tela_sair(lg, monkeypatch):
    monkeypatch.setitem(lg.CFG, "layout", "desfocado")
    blocos = [(0.0, _fala("oi"), 9.0)]
    titulo = lambda ass: next(x for x in ass.splitlines() if ",Titulo," in x)  # noqa: E731
    assert titulo(lg.montar_ass(blocos, "", "Meu título", 9.0, None)).startswith("Dialogue: 0,0:00:00.00")
    com_texto = lg.montar_ass(blocos, "", "Meu título", 9.0, None, texto_tela={"texto": "olha o que deu", "dura": 2.5})
    assert titulo(com_texto).startswith("Dialogue: 0,0:00:02.50")


def _caixa_do_texto(tmp_path, ass, em):
    """(x1, y1, x2, y2) do que o .ass desenhou numa tela lisa, no instante `em`."""
    (tmp_path / "t.ass").write_text(ass, encoding="utf-8")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                        f"color=c=0x405060:s=1080x1920:r=10:d={em + 0.3}", "-vf", "subtitles=t.ass", "-ss", str(em),
                        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       cwd=tmp_path, capture_output=True, check=True)  # fmt: skip
    q = np.frombuffer(r.stdout, np.uint8).reshape(1920, 1080, 3).astype(int)
    ys, xs = np.where(np.abs(q - np.array([0x40, 0x50, 0x60])).max(axis=2) > 24)
    return (xs.min(), ys.min(), xs.max(), ys.max()) if len(xs) else None


@pytest.mark.lento
@pytest.mark.parametrize("camera", [None, []])
def test_nada_sai_da_area_segura_no_video_pronto(tmp_path, monkeypatch, camera):
    """Mede com a fonte de verdade: palavra comprida, duas linhas, nome de quem fala, texto na tela e o final."""
    from shorts import legendas
    from shorts.pessoas import QuemFala

    monkeypatch.setitem(legendas.CFG, "layout", "camera")
    monkeypatch.setitem(legendas.CFG, "camera_area", [0.75, 0.0, 0.25, 0.2469])
    palavras = _fala("caraca INACREDITAVELMENTE inconstitucionalissimamente ele WWWWWWWWWWWWWW não acredito", 0.5)
    texto = {"texto": "sete palavras bem compridas aparecendo aqui embaixo", "dura": 2.6}
    ass = legendas.montar_ass([(0.0, palavras, 5.0)], "", "t", 8.0, 5.0, quem=QuemFala({}), mostrar_nome=True,
                              texto_tela=texto, camera=camera)  # fmt: skip
    for em in (0.0, 0.7, 1.2, 2.2, 3.2, 6.5):
        x1, y1, x2, y2 = _caixa_do_texto(tmp_path, ass, em)
        assert 110 <= x1 and x2 <= 930 and 290 <= y1 and y2 <= 1300, (em, x1, y1, x2, y2)


# ------------------------------------------------------------------ parte B: abertura, final, quadro 0 e o plano guardado
@pytest.fixture
def pv(monkeypatch):
    from nucleo import comum
    from shorts import plano_visual

    monkeypatch.setattr(comum, "_CONFIG_COMPARTILHADA", None)
    return plano_visual


def _cfg(**mais):
    from nucleo.comum import carregar_config

    return {**carregar_config(), "camera_area": ms.CAMERA, "layout": "camera", **mais}


def _projeto(tmp_path, *cortes, nome="amostra"):
    return ms.projeto(tmp_path / nome, None, list(cortes) or [{**ms.CORTE, "titulo": "Um"}])


def _medir(pv, pasta, n=1, cfg=None, **quais):
    from shorts.cortes import ler_cortes

    return pv.medir(ler_cortes(pasta)["cortes"][n - 1], n, ms.DURACAO, pasta, cfg or _cfg(), **quais)


@pytest.mark.parametrize(
    "abertura, esperado",
    [
        ((17.0, 19.4), (17.0, 19.4)),  # as 7 palavras acabam em 19,40: cabe inteiro
        ((17.0, 21.0), (17.0, 19.5)),  # comprido demais: 2,5 s, com a ultima palavra inteira
        ((17.1, 18.5), (17.0, 18.7)),  # nem comeca nem acaba no meio de uma palavra
        ((18.2, 20.6), (18.05, 19.8)),  # para 0,2 s antes da virada (20,0)
        ((19.2, 21.0), None),  # sobraria menos de 1 s antes da virada: abre direto
        ((20.5, 22.5), None),  # comeca depois da virada: entregaria tudo
    ],
)
def test_gancho_curto_sem_cortar_palavra_e_sem_entregar_a_virada(pv, tmp_path, abertura, esperado):
    corte = {**ms.CORTE, "titulo": "Um", "abertura": {"inicio": abertura[0], "fim": abertura[1]}}
    m = _medir(pv, _projeto(tmp_path, corte))
    if esperado is None:
        assert m["abertura"] is None and "abre direto" in m["plano"]["por_que_abertura"]
        assert m["total"] == pytest.approx(18 + m["final"])
        return
    a, dura = m["abertura"]
    assert (a, a + dura) == pytest.approx(esperado)
    assert m["D"] == 0.2 and m["total"] == pytest.approx(dura - 0.2 + 18 + m["final"])
    assert not any(w["i"] + 0.02 < x < w["f"] - 0.02 for w in ms.palavras() for x in (a, a + dura))


def test_corte_de_antes_fica_com_o_gancho_que_tinha(pv, tmp_path):
    antigo = {"inicio": 8.0, "fim": 26.0, "titulo": "Antigo", "abertura": {"inicio": 16.9, "fim": 20.9}}
    m = _medir(pv, _projeto(tmp_path, antigo))
    assert m["abertura"] == (16.9, 4.0) and m["D"] == 0.45  # a fusao de sempre: num gancho de 4 s ela cabe


def test_fusao_do_gancho_nunca_passa_de_um_quinto_dele(pv):
    assert pv.fusao_do_gancho(2.4, _cfg()) == 0.2 and pv.fusao_do_gancho(1.0, _cfg(shorts_fusao_gancho=0.45)) == 0.2
    assert pv.fusao_do_gancho(2.0, _cfg(transicao="corte")) == 0.0  # quem desligou a transicao continua sem ela


def test_final_alterna_e_nao_muda_ao_gerar_de_novo(pv, tmp_path):
    from shorts import edicao

    cortes = [{**ms.CORTE, "titulo": f"C{k}"} for k in range(4)]
    pasta = _projeto(tmp_path, *cortes)
    jeitos = [_medir(pv, pasta, n)["plano"]["final"]["usado"] for n in (1, 2, 3, 4)]
    assert sorted(jeitos) == ["inscreva", "inscreva", "seco", "seco"] and jeitos[0] != jeitos[1]
    m = _medir(pv, pasta, 1)
    outro = {"inscreva": "seco", "seco": "inscreva"}[jeitos[0]]
    edicao.salvar_sugestao(pasta, 1, edicao.vazia(8.0, 26.0), {**m["plano_base"], "final": {
        "valor": "alternar", "usado": outro, "por_que": "x"}})  # fmt: skip
    de_novo = _medir(pv, pasta, 1, sinais=pv.sinais_do_projeto(pasta))  # do zero: fica o que ja tinha sido sorteado
    assert de_novo["plano"]["final"]["usado"] == outro
    assert de_novo["final"] == (3.5 if outro == "inscreva" else 0.0)
    for jeito, segundos in (("seco", 0.0), ("inscreva", 3.5)):  # escolhido nas configuracoes: vale para todos
        assert {_medir(pv, pasta, n, _cfg(shorts_final=jeito))["final"] for n in (1, 2, 3, 4)} == {segundos}


def test_final_seco_abaixa_o_som_so_no_fim(pv):
    from shorts import montagem

    cmd = montagem.montar_comando("ffmpeg", "v.mp4", 1280, 720, 8, 18, (17, 2.4), 0.0, None, 20.2, "s.mp4", fusao=0.2,
                                  fim_seco=0.12)  # fmt: skip
    grafo = cmd[cmd.index("-filter_complex") + 1]
    assert "xfade=transition=fade:duration=0.200:offset=2.200" in grafo
    assert "[a]afade=t=out:st=20.080:d=0.120[aseco]" in grafo and "[aseco]" in cmd and "boxblur" not in grafo


def test_quadro_zero_ruim_vira_aviso():
    from shorts.montagem import julgar_comeco

    y, x = np.mgrid[0:96, 0:54]
    cena = 40.0 + 1.2 * y + 0.8 * x + 25 * ((x // 6 + y // 6) % 2)
    assert julgar_comeco(np.stack([cena] * 15)) == []
    assert "preta" in julgar_comeco(np.stack([np.full_like(cena, 16)] + [cena] * 14))[0]
    com_texto = np.full_like(cena, 235.0)
    com_texto[30:36, 8:46] = 20.0
    assert "lisa" in julgar_comeco(np.stack([com_texto] + [cena] * 14))[0]
    aparecendo = np.stack([16 + (cena - 16) * k for k in np.linspace(0.3, 1.0, 15)])
    assert "aos poucos" in julgar_comeco(aparecendo)[0]
    assert julgar_comeco([])[0].startswith("Não consegui")


def test_o_que_o_dono_mudou_vale_por_cima_e_sobrevive(pv, tmp_path):
    from shorts import edicao

    pasta = _projeto(tmp_path)
    cfg = _cfg(shorts_final="inscreva")
    antes = pv.ler(pasta, 1, cfg)
    assert antes["abertura"] == {"tem": True, "ligada": True, "segundos": 2.4,
                                 "por_que": "mostra a tensão e para antes da virada"}  # fmt: skip
    assert antes["texto_tela"] == {"texto": "OLHA O QUE TEM ALI", "ligado": True} and antes["mudou"] is False
    depois = pv.mudar(pasta, 1, {"texto_tela": "corre que ele vem", "abertura": False, "final": "seco"}, cfg)
    assert depois["texto_tela"]["texto"] == "corre que ele vem" and depois["abertura"]["ligada"] is False
    assert depois["final"] == {"valor": "seco", "usado": "seco"} and depois["mudou"] is True
    assert antes["duracao"] - depois["duracao"] == pytest.approx(2.2 + 3.5, abs=0.11)
    # escolher de novo pode mexer um pouco nas pontas do corte: a mudanca do dono continua
    ms.projeto(pasta, None, [{**ms.CORTE, "titulo": "Outro", "inicio": 8.4, "fim": 25.8}])
    assert pv.ler(pasta, 1, cfg)["texto_tela"]["texto"] == "corre que ele vem"
    # outro momento da live com o mesmo numero: nao e mais este Short
    ms.projeto(
        pasta, None, [{**ms.CORTE, "titulo": "Outro", "inicio": 0.0, "fim": 7.0, "virada": 5.0, "abertura": None}]
    )
    assert pv.ler(pasta, 1, cfg)["mudou"] is False
    ms.projeto(pasta, None, [{**ms.CORTE, "titulo": "Um"}])
    # o editor de audio grava e restaura a parte dele sem perder a montagem, e o contrario tambem
    audio = {**edicao.vazia(8.0, 26.0), "mostrar_nome_falante": True}
    assert edicao.ler_edicao(pasta, 1) is None  # so a montagem mudou: para o editor de audio nao ha edicao
    edicao.salvar_edicao(pasta, 1, audio)
    assert pv.ler(pasta, 1, cfg)["mudou"] and edicao.ler_edicao(pasta, 1)["mostrar_nome_falante"] is True
    edicao.restaurar_sugestao(pasta, 1)
    assert edicao.ler_edicao(pasta, 1) is None and pv.ler(pasta, 1, cfg)["texto_tela"]["texto"] == "corre que ele vem"
    # voltar tudo ao que o Studio decidiu apaga o arquivo
    pv.mudar(pasta, 1, {"texto_tela": "OLHA O QUE TEM ALI", "abertura": True, "final": "alternar"}, cfg)
    assert not edicao.arq_edicao(pasta, 1).exists() and pv.ler(pasta, 1, cfg) == antes


def test_ler_e_mudar_nao_rodam_nada_e_mostram_o_que_foi_visto_no_video_pronto(pv, tmp_path, monkeypatch):
    from shorts import edicao

    def nada_de_programa(*a, **k):
        raise AssertionError("a tela nao pode esperar o ffmpeg")

    monkeypatch.setattr(subprocess, "run", nada_de_programa)
    monkeypatch.setattr(subprocess, "Popen", nada_de_programa)
    pasta, cfg = _projeto(tmp_path), _cfg()
    edicao.salvar_sugestao(pasta, 1, edicao.vazia(8.0, 26.0), _medir(pv, pasta, cfg=cfg)["plano_base"])
    sugestao = edicao.arq_sugestao(pasta, 1).read_bytes()
    edicao.anotar_conferencia(pasta, 1, {"avisos": ["O Short começa com a tela escura."], "lufs": -14.0, "pico": -1.6})
    assert pv.ler(pasta, 1, cfg)["avisos"] == []  # o arquivo pronto nao existe (foi excluido): o aviso era dele
    (pasta / "prontos" / "01 - Um.mp4").write_bytes(b"x")
    lido = pv.mudar(pasta, 1, {"final": "seco"}, cfg)
    assert lido["avisos"] == ["O Short começa com a tela escura."] and lido["final"]["usado"] == "seco"
    assert edicao.arq_sugestao(pasta, 1).read_bytes() == sugestao  # o que o Studio sugeriu nao muda


def test_mudanca_que_nao_da_explica_o_porque(pv, tmp_path):
    pasta = _projeto(tmp_path, {**ms.CORTE, "titulo": "Um", "abertura": None})
    for mudanca, frase in (({"texto_tela": "duas palavras"}, "3 a 7 palavras"), ({"abertura": False}, "não tem gancho"),
                           ({"texto_tela": "uma duas tres quatro cinco seis sete oito"}, "3 a 7 palavras"),
                           ({"final": "explosao"}, "INSCREVA-SE"), ({"efeito": {"id": "x", "ligado": True}}, "não existe"),
                           ({"cor": "azul"}, "cor"), ({}, "Não entendi")):  # fmt: skip
        with pytest.raises(ValueError, match=frase):
            pv.mudar(pasta, 1, mudanca, _cfg())
    with pytest.raises(ValueError, match="Marque a câmera"):
        pv.mudar(pasta, 1, {"enquadramento": "reacao"}, _cfg(camera_area=None))
    with pytest.raises(ValueError, match="Não achei"):
        pv.mudar(pasta, 9, {"final": "seco"}, _cfg())
    assert not (pasta / "edicao_shorts").exists()  # nada foi gravado


def test_short_de_antes_nao_ganha_montagem_nova(pv, tmp_path):
    """Short ja gerado sem plano: refeito pelo editor, sai como era (gancho, fusao e final), e a tela nao mostra plano."""
    pasta = _projeto(tmp_path, {**ms.CORTE, "titulo": "Um", "abertura": {"inicio": 17.0, "fim": 21.0}})
    (pasta / "prontos" / "01 - Um.mp4").write_bytes(b"x")
    m = _medir(pv, pasta)
    assert m["plano"] is None and m["abertura"] == (17.0, 4.0) and m["D"] == 0.45 and m["final"] == 3.5
    assert pv.ler(pasta, 1, _cfg()) is None
    with pytest.raises(ValueError, match="versão anterior"):
        pv.mudar(pasta, 1, {"final": "seco"}, _cfg())
    assert _medir(pv, pasta, sinais=pv.sinais_do_projeto(pasta))["plano"]  # excluido e gerado de novo: ganha


def test_som_que_o_dono_pos_fica_no_mesmo_momento_do_video(pv, tmp_path):
    """O dono pos um som em 14,2 s do Short (a virada) e depois desligou o gancho: o som anda junto."""
    from shorts import audio_short, edicao, gerar_shorts

    pasta, cfg = _projeto(tmp_path), _cfg(shorts_final="seco")
    m = _medir(pv, pasta, cfg=cfg)
    proj = {"pasta": pasta, "plano_musicas": {}}
    ed = gerar_shorts.edicao_do_corte(proj, {**ms.CORTE}, m, True)
    ed["efeitos"] = [{"tempo": 14.2, "categoria": "impacto", "arquivo": "impacto/a.wav", "volume": None, "motivo": ""}]
    edicao.salvar_edicao(pasta, 1, ed)
    assert audio_short.video_do_short(ed["corte"], 14.2) == pytest.approx(20.0)
    pv.mudar(pasta, 1, {"abertura": False}, cfg)
    ed = gerar_shorts.edicao_do_corte(proj, {**ms.CORTE}, _medir(pv, pasta, cfg=cfg), False)
    assert ed["efeitos"][0]["tempo"] == pytest.approx(12.0)
    assert edicao.ler_edicao(pasta, 1)["efeitos"][0]["tempo"] == pytest.approx(12.0)
    pv.mudar(pasta, 1, {"abertura": True}, cfg)
    ed = gerar_shorts.edicao_do_corte(proj, {**ms.CORTE}, _medir(pv, pasta, cfg=cfg), False)
    assert ed["efeitos"][0]["tempo"] == pytest.approx(14.2)


def test_som_do_dono_volta_ao_lugar_quando_a_imagem_parada_e_desligada_e_ligada(pv, tmp_path, monkeypatch):
    """O arquivo guardava a parada mesmo depois de desligada: ao ligar de novo, o som ficava 0,9 s adiantado."""
    from shorts import audio_short, edicao, gerar_shorts

    _biblioteca(monkeypatch, tmp_path, "impacto")
    corte = {**ms.CORTE, "titulo": "Um", "abertura": None, "efeitos_video": [_efeito("falha", 20.6)]}
    pasta, cfg = _projeto(tmp_path, corte), _cfg(shorts_final="seco")
    m = _medir(pv, pasta, cfg=cfg)
    proj = {"pasta": pasta, "video": None, "plano_musicas": {}}
    ed = gerar_shorts.edicao_do_corte(proj, corte, m, True)
    (pasta / "prontos" / "01 - Um.mp4").write_bytes(b"x")
    ed["efeitos"] = [{"tempo": 14.9, "categoria": "impacto", "arquivo": "impacto/a.wav", "volume": 0.5}]  # 22,0 da live
    edicao.salvar_edicao(pasta, 1, ed)
    (falha,) = m["plano"]["efeitos"]
    for ligado, certo in ((False, 14.0), (True, 14.9), (False, 14.0)):
        pv.mudar(pasta, 1, {"efeito": {"id": falha["id"], "ligado": ligado}}, cfg)
        m = _medir(pv, pasta, cfg=cfg)
        agora = gerar_shorts.edicao_do_corte(proj, corte, m, False)
        assert agora["efeitos"][0]["tempo"] == pytest.approx(certo) and bool(agora["corte"]["congela"]) is ligado
        assert audio_short.video_do_short(agora["corte"], certo) == pytest.approx(22.0)  # a agulha do editor tambem


def test_som_posto_no_gancho_e_do_gancho_e_nunca_se_perde(pv, tmp_path, monkeypatch, capsys):
    """O gancho repete um momento do corte: o som posto nele ia parar no meio do corte quando algo mudava na montagem."""
    from shorts import edicao, gerar_shorts

    _biblioteca(monkeypatch, tmp_path, "impacto")
    corte = {**ms.CORTE, "titulo": "Um", "efeitos_video": [_efeito("falha", 20.6)]}
    pasta, cfg = _projeto(tmp_path, corte), _cfg(shorts_final="seco")
    proj, m = {"pasta": pasta, "video": None, "plano_musicas": {}}, _medir(pv, pasta, cfg=cfg)
    ed = gerar_shorts.edicao_do_corte(proj, corte, m, True)
    (pasta / "prontos" / "01 - Um.mp4").write_bytes(b"x")
    meu = {"tempo": 1.0, "categoria": "impacto", "arquivo": "impacto/a.wav", "volume": 0.5, "motivo": "meu"}
    edicao.salvar_edicao(pasta, 1, {**ed, "efeitos": [meu]})
    parada = {"id": m["plano"]["efeitos"][0]["id"]}

    def refazer(**mudanca):
        pv.mudar(pasta, 1, mudanca, cfg)
        return gerar_shorts.edicao_do_corte(proj, corte, _medir(pv, pasta, cfg=cfg), False)["efeitos"]

    assert refazer(efeito={**parada, "ligado": False}) == [meu]  # a parada e la na frente: o gancho nem mudou
    assert refazer(abertura=False) == []  # sem gancho, o som dele nao toca (nem vai para o meio do corte)...
    assert "guardado" in capsys.readouterr().out
    assert refazer(efeito={**parada, "ligado": True}) == []
    assert edicao.ler_edicao(pasta, 1)["fora_do_short"][0]["arquivo"] == "impacto/a.wav"  # ...mas continua no arquivo
    assert refazer(abertura=True) == [meu]  # e volta com o gancho
    assert "fora_do_short" not in edicao.ler_edicao(pasta, 1)
    torto = [{"arquivo": "impacto/a.wav"}, "x", {**meu, "lista": "efeitos", "no_video": 12.0}]  # mexido a mao
    edicao.salvar_edicao(pasta, 1, {**edicao.ler_edicao(pasta, 1), "fora_do_short": torto})
    assert [x["tempo"] for x in refazer(abertura=False)] == [4.0]


def test_som_na_imagem_parada_e_no_final_andam_junto_com_o_corte(pv, tmp_path, monkeypatch):
    """Desligar o gancho adianta tudo por igual: o som posto no INSCREVA-SE sumia, e o da imagem parada ia para o comeco dela."""
    from shorts import edicao, gerar_shorts

    _biblioteca(monkeypatch, tmp_path, "impacto")
    corte = {**ms.CORTE, "titulo": "Um", "efeitos_video": [_efeito("falha", 20.6)]}
    pasta, cfg = _projeto(tmp_path, corte), _cfg(shorts_final="inscreva")
    proj, m = {"pasta": pasta, "video": None, "plano_musicas": {}}, _medir(pv, pasta, cfg=cfg)
    ed = gerar_shorts.edicao_do_corte(proj, corte, m, True)
    (pasta / "prontos" / "01 - Um.mp4").write_bytes(b"x")
    gancho = m["abertura"][1] - m["D"]
    na_parada, no_final = round(gancho + m["congela"][0][0] + 0.4, 3), round(m["total"] - 2, 3)
    meus = [
        {"tempo": t, "categoria": "impacto", "arquivo": "impacto/a.wav", "volume": 0.5} for t in (na_parada, no_final)
    ]
    edicao.salvar_edicao(pasta, 1, {**ed, "efeitos": meus})
    for ligada, anda in ((False, gancho), (True, 0.0)):
        pv.mudar(pasta, 1, {"abertura": ligada}, cfg)
        agora = gerar_shorts.edicao_do_corte(proj, corte, _medir(pv, pasta, cfg=cfg), False)
        assert [x["tempo"] for x in agora["efeitos"]] == [
            pytest.approx(na_parada - anda),
            pytest.approx(no_final - anda),
        ]


def test_sons_acompanham_o_que_o_editor_corta_de_dentro_do_short(pv, tmp_path, monkeypatch):
    from shorts import edicao, gerar_shorts

    _biblioteca(monkeypatch, tmp_path, "impacto")
    tirados = []
    monkeypatch.setattr("editor.arquivos.cortes_internos", lambda *a: list(tirados))
    corte = {
        **ms.CORTE,
        "titulo": "Um",
        "abertura": None,
        "sons": [{"tempo": 16.0, "categoria": "impacto", "motivo": ""}],
    }
    pasta, cfg = _projeto(tmp_path, corte), _cfg(shorts_final="seco", shorts_efeitos=False)
    proj = {"pasta": pasta, "video": None, "plano_musicas": {}}
    ed = gerar_shorts.edicao_do_corte(proj, corte, _medir(pv, pasta, cfg=cfg), True)
    (pasta / "prontos" / "01 - Um.mp4").write_bytes(b"x")
    assert ed["corte"]["internos"] == [] and ed["corte"]["congela"] == [] and ed["efeitos"][0]["tempo"] == 8.0
    meus = [{"tempo": t, "categoria": "impacto", "arquivo": "impacto/a.wav", "volume": 0.5} for t in (3.5, 14.0)]
    edicao.salvar_edicao(pasta, 1, {**ed, "efeitos": meus})  # 11,5 e 22,0 da live

    def tempos():
        ed = gerar_shorts.edicao_do_corte(proj, corte, _medir(pv, pasta, cfg=cfg), False)
        return [x["tempo"] for x in ed["efeitos"]], [x["tempo"] for x in edicao.ler_sugestao(pasta, 1)["efeitos"]]

    tirados.append((10.0, 13.0))  # "Ajustar corte" no editor: 3 s a menos, com o primeiro som dentro
    assert tempos() == ([11.0], [5.0])
    tirados.clear()
    assert tempos() == ([3.5, 14.0], [8.0])  # desfez: os dois de volta, cada um no seu momento


def test_efeito_ligado_depois_de_mexer_no_audio_traz_o_som_dele(pv, tmp_path, monkeypatch):
    """A imagem parava muda: a lista de sons do dono era de quando o efeito estava desligado."""
    from shorts import edicao, gerar_shorts

    _biblioteca(monkeypatch, tmp_path, "falha", "impacto")
    monkeypatch.setattr(gerar_shorts.audio_short, "pico_da_fala", lambda video, a, b: -12.0)
    corte = {**ms.CORTE, "titulo": "Um", "abertura": None, "efeitos_video": [_efeito("falha", 20.6)]}
    pasta, cfg = _projeto(tmp_path, corte), _cfg(shorts_final="seco")
    proj, m = {"pasta": pasta, "video": None, "plano_musicas": {}}, _medir(pv, pasta, cfg=cfg)
    gerar_shorts.edicao_do_corte(proj, corte, m, True)
    (pasta / "prontos" / "01 - Um.mp4").write_bytes(b"x")
    falha = m["plano"]["efeitos"][0]["id"]

    def refazer(**mudanca):
        if mudanca:
            pv.mudar(pasta, 1, mudanca, cfg)
        ed = gerar_shorts.edicao_do_corte(proj, corte, _medir(pv, pasta, cfg=cfg), False)
        return ed, [x["categoria"] for x in ed["efeitos"]]

    ed, sons = refazer(efeito={"id": falha, "ligado": False})
    assert sons == []
    ed["musica"]["volume"] = 0.3
    meu = {"tempo": 16.0, "categoria": "impacto", "arquivo": "impacto/a.wav", "volume": 0.5}
    edicao.salvar_edicao(pasta, 1, {**ed, "efeitos": [meu]})
    ed, sons = refazer(efeito={"id": falha, "ligado": True})
    assert sons == ["falha", "impacto"] and ed["musica"]["volume"] == 0.3
    assert refazer()[0] == ed  # refazer de novo nao poe outro
    edicao.salvar_edicao(pasta, 1, {**ed, "efeitos": [x for x in ed["efeitos"] if x["categoria"] != "falha"]})
    assert refazer()[1] == ["impacto"]  # o som que o dono tirou, sabendo dele, continua fora
    assert refazer(texto_tela="corre que ele vem")[1] == ["impacto"]


def test_sons_da_sugestao_vem_na_ordem_do_tempo(pv, tmp_path, monkeypatch):
    """Gerar e refazer devolvem a mesma edicao (o arquivo guardado e lido em ordem)."""
    from shorts import edicao, gerar_shorts

    _biblioteca(monkeypatch, tmp_path, "falha", "impacto")
    monkeypatch.setattr(gerar_shorts.audio_short, "pico_da_fala", lambda video, a, b: -12.0)
    corte = {**ms.CORTE, "titulo": "Um", "abertura": None, "efeitos_video": [_efeito("falha", 20.6)],
             "sons": [{"tempo": 11.0, "categoria": "impacto", "motivo": ""}]}  # fmt: skip
    pasta = _projeto(tmp_path, corte)
    proj, m = {"pasta": pasta, "video": None, "plano_musicas": {}}, _medir(pv, pasta)
    ed = gerar_shorts.edicao_do_corte(proj, corte, m, True)
    assert [x["categoria"] for x in ed["efeitos"]] == ["impacto", "falha"] and ed == edicao.ler_sugestao(pasta, 1)


def test_short_sai_mesmo_com_o_windows_segurando_o_arquivo(pv, tmp_path, monkeypatch):
    """O antivirus abre o video que o ffmpeg acabou de gravar: a troca falhava na hora e parava a geracao inteira."""
    import os
    from types import SimpleNamespace

    from shorts import edicao, gerar_shorts

    corte = {**ms.CORTE, "titulo": "Um"}
    pasta = _projeto(tmp_path, corte)
    (pasta / "prontos").mkdir(exist_ok=True)
    m = _medir(pv, pasta)
    destino, trocar, presas = pasta / "prontos" / m["nome"], os.replace, {}

    def segurando(de, para):  # cada video novo fica preso nas duas primeiras tentativas
        presas[str(de)] = presas.get(str(de), 0) + 1
        if str(de).endswith(".mp4") and presas[str(de)] <= 2:
            raise PermissionError(13, "o arquivo está sendo usado por outro processo")
        return trocar(de, para)

    def ffmpeg(cmd, **_):
        (destino.parent / "_gerando_01.mp4").write_bytes(b"so a imagem")
        return SimpleNamespace(returncode=0)

    def juntar(ffmpeg, imagem, som, saida):
        saida.write_bytes(b"imagem e som")
        return {"i": -14.0, "tp": -2.0, "ok": True}

    monkeypatch.setattr(os, "replace", segurando)
    monkeypatch.setattr(gerar_shorts, "subprocess", SimpleNamespace(run=ffmpeg))
    monkeypatch.setattr(gerar_shorts, "juntar_som", juntar)
    monkeypatch.setattr(gerar_shorts, "quadros_do_comeco", lambda *a: [])
    ferr = {"ffmpeg": "ffmpeg", "src_w": 1280, "src_h": 720, "cod": "x264", "fps": 30}
    blocos = [(0.0, [{"i": 0.1, "f": 0.5, "p": "oi"}], 1.0)]
    assert gerar_shorts.renderizar_corte({"pasta": pasta, "video": "live.mp4"}, ferr, corte, m, blocos, None, destino)
    assert destino.read_bytes() == b"imagem e som" and not list(destino.parent.glob("_gerando*"))
    assert edicao.ler_conferencia(pasta, 1)["lufs"] == -14.0


def test_tempo_do_video_vira_tempo_do_short_e_volta():
    from shorts import audio_short

    m = {"ini": 10.0, "fim": 40.0, "abertura": (20.0, 2.0), "D": 0.2, "internos": [(5.0, 7.0), (12.0, 13.0)],
         "congela": [(8.0, 0.6)], "total": 30.0}  # fmt: skip
    corte = {"inicio": 10.0, "fim": 40.0, **audio_short._linha_do_tempo(m)}
    # 14 -> 4 s do corte; 19 -> 9 s, menos 2 cortados, mais 0,6 parado; 25 -> 15 s, menos 3, mais 0,6; tudo + 1,8 do gancho
    for video, short in ((14.0, 5.8), (19.0, 9.4), (25.0, 14.4)):
        assert audio_short.tempo_no_short(video, m) == pytest.approx(short)
        assert audio_short.short_do_video(corte, video) == pytest.approx(short)
        assert audio_short.video_do_short(corte, short) == pytest.approx(video)
    assert audio_short.tempo_no_short(16.0, m) is None  # dentro de um pedaco que saiu
    assert audio_short.video_do_short(corte, 1.0) == pytest.approx(21.0)  # no gancho


@pytest.mark.lento
def test_short_novo_comeca_cheio_e_fica_com_som_e_imagem_do_mesmo_tamanho(tmp_path):
    """Com o ffmpeg de verdade: o quadro 0 ja e a cena (nem preto nem meio transparente), o bipe da virada cai no clarao e as
    duas trilhas acabam juntas. O corte antigo, junto, continua com o gancho de 4 s."""
    amb = ms.instalar(tmp_path, RAIZ / "app", {"shorts_final": "seco"})
    video = ms.video_de_amostra(tmp_path / "amostra.mp4")
    cortes = ms.cortes_de_amostra()
    pasta = ms.projeto(tmp_path / "trabalho" / "shorts" / "amostra", video, [cortes[0], cortes[3]])
    saida, _ = ms.gerar(amb, pasta)
    assert "2 criado(s)" in saida and "[AVISO] O " not in saida, saida
    novo, antigo = sorted((pasta / "prontos").glob("*.mp4"))
    for short, dura in ((novo, 2.4 - 0.2 + 18), (antigo, 4 - 0.45 + 18)):
        m = ms.medir(short)
        assert m["video"] == pytest.approx(dura, abs=0.04) and abs(m["video"] - m["som"]) < 0.035, m
        assert m["sincronia"] and max(abs(x) for x in m["sincronia"][:1]) <= 34, m
    zero, meio = ms.quadro(novo, 0.0, 270, 480), ms.quadro(novo, 0.5, 270, 480)
    assert np.abs(zero[:140] - meio[:140]).mean() < 6  # a camera esta inteira desde o quadro 0
    assert ms.camera_aparece(zero, 0, 140) > 0.4


# ------------------------------------------------------------------ parte C: enquadramento por corte, foco e area
CHEIA = [0.0, 0.0, 1.0, 1.0]
PROP_REACAO, PROP_JOGO = 1080 / 1320 * 9 / 16, 9 / 16 * 9 / 16


def _enquadrar(pv, m, cfg=None, camera=tuple(ms.CAMERA), jogo=None):
    return pv.enquadrar(m, 1280, 720, cfg or _cfg(), list(camera) if camera else None, jogo)


def _confere_a_linha(m, quadros):
    lista = quadros["corte"]
    assert lista[0]["a"] == 0 and lista[-1]["b"] == pytest.approx(m["fim"] - m["ini"] + m["final"])
    assert all(x["b"] == y["a"] for x, y in zip(lista, lista[1:])) and len(lista) <= 4
    assert len(lista) == 1 or all(q["b"] - q["a"] >= 1.5 for q in lista)
    for q in lista[1:]:  # nenhuma troca no meio de uma palavra
        assert not any(w["i"] + 0.01 < m["ini"] + q["a"] < w["f"] - 0.01 for w in ms.palavras()), q


def test_recorte_anda_so_o_necessario_e_foge_da_camera(pv):
    def centro(j):
        return j[0] + j[2] / 2

    parada = pv._janela(None, CHEIA, PROP_REACAO, ms.CAMERA)
    assert centro(parada) == pytest.approx(0.5) and parada[3] == 1.0
    assert pv._janela([0.55, 0.5], CHEIA, PROP_REACAO, ms.CAMERA) == parada  # ja esta a vista: nem mexe
    perto = pv._janela([0.65, 0.5], CHEIA, PROP_REACAO, None)
    assert perto[0] + 0.75 * perto[2] == pytest.approx(0.65)
    longe = pv._janela([0.98, 0.9], CHEIA, PROP_REACAO, None)
    assert longe[0] + longe[2] == pytest.approx(1.0)  # nao passa da beirada da tela
    # o foco embaixo da camera: aproxima um pouco e desce, para a camera nao aparecer de novo no meio do jogo
    baixo = pv._janela([0.8, 0.62], CHEIA, PROP_REACAO, ms.CAMERA)
    assert baixo[1] >= ms.CAMERA[3] - 0.001 and baixo[0] < 0.8 < baixo[0] + baixo[2] and 1.2 < 1 / baixo[3] < 1.8
    # do lado da camera: nao da para fugir sem perder o que importa; mostrar vale mais
    assert pv._janela([0.8, 0.27], CHEIA, PROP_REACAO, [0.72, 0.1, 0.28, 0.6])[3] == 1.0


def test_nao_sobra_uma_risca_da_camera_na_beirada_do_jogo(pv):
    """A camera e marcada a mao: nem ela, nem 2 pixels em volta dela, podem aparecer na beirada do recorte. (Quando nao da
    para fugir sem perder o que importa, ela aparece de verdade, e nao so um pedacinho.)"""
    from nucleo.video import _crop_area

    fugiu = 0
    for larg, alt in ((1280, 720), (1920, 1080)):
        for x, y in ((0.0, 0.0), (0.75, 0.0), (0.0, 0.7531), (0.75, 0.7531)):
            de_fora = (x * larg - 2, y * alt - 2, (x + 0.25) * larg + 2, (y + 0.2469) * alt + 2)
            for prop in (PROP_REACAO, PROP_JOGO):
                for foco in [None] + [[a / 20, b / 20] for a in range(1, 20) for b in range(1, 20)]:
                    janela = pv._janela(foco, CHEIA, prop, [x, y, 0.25, 0.2469])
                    w, h, jx, jy = (int(v) for v in re.findall(r"\d+", _crop_area(janela, larg, alt)))
                    risca = min(
                        min(jx + w, de_fora[2]) - max(jx, de_fora[0]), min(jy + h, de_fora[3]) - max(jy, de_fora[1])
                    )
                    assert risca <= 0 or risca > 0.05 * alt, (larg, x, y, foco, janela, risca)
                    fugiu += risca <= 0 and h < alt - 2
    assert fugiu > 500  # (houve bastante caso em que o recorte se aproximou para fugir dela)


def test_area_pequena_fica_perto_e_larga_aparece_inteira(pv):
    janela, inteira = pv._janela_da_area(ms.MAPA, CHEIA, PROP_REACAO)
    x, y, w, h = janela
    assert not inteira and x <= ms.MAPA[0] and x + w >= ms.MAPA[0] + ms.MAPA[2] and y <= ms.MAPA[1]
    assert w / h == pytest.approx(PROP_REACAO) and ms.MAPA[2] / w > 0.8  # o mapa ocupa quase a largura toda
    pequena = pv._janela_da_area([0.45, 0.45, 0.05, 0.05], CHEIA, PROP_REACAO)[0]
    assert pequena[3] == pytest.approx(1 / 2.5)  # nao aproxima ate virar borrao
    placar, inteira = pv._janela_da_area([0.2, 0.05, 0.6, 0.15], CHEIA, PROP_REACAO)
    assert inteira and placar[0] <= 0.2 and placar[0] + placar[2] >= 0.8
    assert pv._janela_da_area([0.02, 0.02, 0.95, 0.95], CHEIA, PROP_REACAO) is None  # a tela toda: vale o foco
    # uma faixa fina (uma linha de texto comprida) nao vira um risco no meio do fundo desfocado
    (x, y, w, h), inteira = pv._janela_da_area([0.2, 0.42, 0.5, 0.02], CHEIA, PROP_REACAO)
    assert inteira and h == pytest.approx(w / 2) and y < 0.42 and y + h > 0.44


def test_reacao_mostra_o_meio_e_vai_para_o_foco_antes_da_virada(pv, tmp_path):
    m = _medir(pv, _projeto(tmp_path, {**ms.CORTE, "titulo": "Um", "enquadramento": "reacao"}))
    quadros = _enquadrar(pv, m)
    _confere_a_linha(m, quadros)
    antes, depois = quadros["corte"]
    assert antes["jeito"] == depois["jeito"] == "reacao" and antes["janela"][3] == 1.0
    assert 15.5 <= 8 + depois["a"] <= 17.05 and depois["janela"][0] < 0.8 < depois["janela"][0] + depois["janela"][2]
    assert quadros["abertura"]["janela"] == depois["janela"]  # o gancho (17 a 19,4) ja mostra o que importa
    # foco que se ve junto com o meio da tela: um recorte so, sem troca nenhuma
    m["plano"]["foco"] = [0.62, 0.5]
    assert len(_enquadrar(pv, m)["corte"]) == 1


def test_jogo_em_tela_cheia_corta_para_o_rosto_na_reacao(pv, tmp_path):
    from shorts import legendas

    m = _medir(pv, _projeto(tmp_path, {**ms.CORTE, "titulo": "Um", "enquadramento": "jogo"}))
    quadros = _enquadrar(pv, m)
    _confere_a_linha(m, quadros)
    assert [q["jeito"] for q in quadros["corte"]] == ["jogo", "jogo", "reacao"]
    assert 20.0 <= 8 + quadros["corte"][-1]["a"] <= 21.6  # a virada aparece antes, e o rosto fica ate o fim
    assert quadros["corte"][0]["janela"][2] == pytest.approx(PROP_JOGO, abs=0.001)
    # a legenda sabe quando a camera esta em cima (tempo do Short: depois do gancho de 2,4 s, com 0,2 s de fusao)
    ((ini, fim),) = pv.camera_em_cima(m, quadros)
    assert ini == pytest.approx(2.2 + quadros["corte"][-1]["a"]) and fim > m["total"]
    # uma altura so no Short inteiro (legenda que pula de lugar cansa): a que serve quando a camera aparece
    pe = {str(c): _estilo(legendas.montar_ass([(0.0, _fala("um dois"), 1.0)], "", "t", m["total"], None, camera=c),
                          "Legenda")["pe"] for c in ([(ini, fim)], [(0.0, fim)], [])}  # fmt: skip
    assert pe[str([(ini, fim)])] == pe[str([(0.0, fim)])] > pe["[]"]


def test_mapa_fica_perto_so_quando_importa(pv, tmp_path):
    corte = {**ms.CORTE, "titulo": "Um", "enquadramento": "reacao", "foco": None, "area": ms.MAPA, "abertura": None}
    m = _medir(pv, _projeto(tmp_path, corte))
    quadros = _enquadrar(pv, m)
    _confere_a_linha(m, quadros)
    antes, perto, depois = quadros["corte"]
    assert antes["janela"] == depois["janela"] and perto["janela"][3] < 0.6
    assert 8 + perto["a"] <= 17 and 20.5 <= 8 + perto["b"] <= 22


def test_sem_camera_e_com_o_layout_do_dono(pv, tmp_path):
    corte = {**ms.CORTE, "titulo": "Um", "enquadramento": "reacao"}
    pasta = _projeto(tmp_path, corte, {**corte, "foco": None})
    sem = _cfg(camera_area=None)
    m = _medir(pv, pasta, cfg=sem)  # sem camera marcada, mas com foco: o jogo em tela cheia, sem cortar para o rosto
    quadros = _enquadrar(pv, m, sem, camera=None)
    assert m["plano"]["enquadramento"]["usado"] == "jogo" and {q["jeito"] for q in quadros["corte"]} == {"jogo"}
    m = _medir(pv, pasta, 2, sem)  # sem camera e sem foco: como sempre foi
    assert [q["jeito"] for q in _enquadrar(pv, m, sem, camera=None)["corte"]] == ["desfocado"]
    assert "marcada" in pv.ler(pasta, 2, sem)["avisos"][-1]
    # quem escolheu outro layout nas configuracoes continua com ele, ate mudar este Short
    m = _medir(pv, pasta, cfg=_cfg(layout="desfocado"))
    assert m["plano"]["enquadramento"]["jeito"] == "desfocado"
    lido = pv.mudar(pasta, 1, {"enquadramento": "reacao"}, _cfg(layout="desfocado"))
    assert lido["enquadramento"] == {"valor": "reacao", "usado": "reacao", "por_que": "você escolheu"}
    assert pv.mudar(pasta, 1, {"enquadramento": ""}, _cfg(layout="desfocado"))["mudou"] is False


def test_o_layout_escolhido_vale_mesmo_sem_a_camera_marcada(pv, tmp_path, monkeypatch):
    """Na tela e no render: quem escolheu "recorte" ou "desfocado" nao precisa marcar a camera, nem ser cobrado por isso."""
    from shorts import gerar_shorts as gs

    corte = {**ms.CORTE, "titulo": "Um", "enquadramento": "reacao"}  # (com foco)
    pasta = _projeto(tmp_path, corte, {**corte, "foco": None})
    de_mentira = {"achar_programa": "ffmpeg", "dimensoes_video": (1920, 1080), "duracao_video": 60.0, "Retranscritor": None,
                  "Falantes": None, "fps_video": "30", "tem_audio": True, "escolher_codificador": "x264"}  # fmt: skip
    for nome, valor in de_mentira.items():
        monkeypatch.setattr(gs, nome, lambda *a, valor=valor: valor)
    for layout, com_foco, sem_foco in (("recorte",) * 3, ("desfocado",) * 3, ("camera", "jogo", "desfocado")):
        cfg = _cfg(layout=layout, camera_area=None)
        for chave, valor in cfg.items():
            monkeypatch.setitem(gs.CFG, chave, valor)
        gs.preparar_ferramentas({"video": pasta / "v.mp4", "pasta": pasta})
        for n, jeito in ((1, com_foco), (2, sem_foco)):
            este = {**corte, **({} if n == 1 else {"foco": None})}
            no_render = gs.medir_corte(este, n, 60.0, pasta)["plano"]["enquadramento"]
            lido = pv.ler(pasta, n, cfg)
            assert (layout, n, no_render["jeito"]) == (layout, n, jeito)
            assert lido["enquadramento"]["por_que"] == no_render["por_que"]
            assert any("câmera" in a for a in lido["avisos"]) == (layout == "camera")


@pytest.mark.parametrize("errado", [None, "abc", []])
def test_ajuste_escrito_errado_no_config_vale_o_padrao(pv, tmp_path, monkeypatch, errado):
    """O config.json e escrito a mao: um ajuste errado nao pode parar a geracao de todos os Shorts."""
    from shorts import duracao, legendas

    pasta = _projeto(tmp_path, {**ms.CORTE, "titulo": "Um"})

    def como_sai(cfg):
        for chave, valor in cfg.items():
            monkeypatch.setitem(legendas.CFG, chave, valor)
        m = _medir(pv, pasta, cfg=cfg)
        ass = legendas.montar_ass(
            [], "", "", m["total"], None, texto_tela=m["plano"]["texto_tela"], camera=[(0.0, 99.0)]
        )
        return m, ass, duracao.fade_seco(cfg)

    certo = como_sai(_cfg())
    assert ",Tela," in certo[1].split("[Events]")[1] and certo[2] == 0.12
    for chave in ("shorts_area_segura", "shorts_texto_tela_s", "tamanho_texto_tela", "shorts_gancho", "shorts_fusao_gancho",
                  "shorts_final", "shorts_fade_seco"):  # fmt: skip
        assert como_sai(_cfg(**{chave: errado})) == certo, chave


def test_camera_marcada_depois_vale_no_short_refeito(pv, tmp_path):
    """O Short saiu sem a camera; o dono marcou e mandou refazer so ele: o plano guardado nao prende o layout antigo."""
    from shorts import edicao

    pasta = _projeto(tmp_path, {**ms.CORTE, "titulo": "Um", "enquadramento": "reacao"})
    m = _medir(pv, pasta, cfg=_cfg(camera_area=None))
    edicao.salvar_sugestao(pasta, 1, edicao.vazia(8.0, 26.0), m["plano_base"])
    (pasta / "prontos" / "01 - Um.mp4").write_bytes(b"x")
    assert _medir(pv, pasta, cfg=_cfg(camera_area=None))["plano"]["enquadramento"]["usado"] == "jogo"
    assert _medir(pv, pasta)["plano"]["enquadramento"]["usado"] == "reacao"


def test_layout_antigo_sai_igual_e_a_troca_e_contada_em_quadros():
    from nucleo.video import filtro_layout
    from shorts import montagem

    cfg = {"layout": "camera", "camera_area": [0.75, 0, 0.25, 0.25], "altura_camera": 600, "gameplay_area": None}
    assert filtro_layout(cfg, 1920, 1080, entrada="0:v", sufixo="M") == (
        "[0:v]split=2[cM][gM];[cM]crop=480:270:1440:0,scale=1080:600:force_original_aspect_ratio=increase,"
        "crop=1080:600,setsar=1[camM];[gM]scale=1080:1320:force_original_aspect_ratio=increase,crop=1080:1320,"
        "setsar=1[jogoM];[camM][jogoM]vstack=inputs=2"
    )
    trechos = [{"a": 0.0, "b": 9.02, "jeito": "jogo", "janela": [0.3, 0, 0.316, 1], "inteira": False},
               {"a": 9.02, "b": 21.5, "jeito": "reacao", "janela": [0.5, 0.2, 0.3, 0.7], "inteira": True}]  # fmt: skip
    cmd = montagem.montar_comando("ffmpeg", "v.mp4", 1280, 720, 8, 18, None, 3.5, None, 21.5, "s.mp4", fps="30000/1001",
                                  quadros={"corte": trechos, "abertura": None}, camera=ms.CAMERA)  # fmt: skip
    grafo = cmd[cmd.index("-filter_complex") + 1]
    assert "trim=start_frame=0:end_frame=270," in grafo and "trim=start_frame=270,setpts" in grafo
    assert "concat=n=2:v=1:a=0" in grafo and "setpts=N*1001/30000/TB" in grafo
    assert "atrim=0:21.500" in grafo and grafo.count("boxblur=20:2") == 1  # o som nao passa pela troca


@pytest.fixture(scope="module")
def shorts_prontos(tmp_path_factory):
    """Os quatro Shorts da amostra renderizados uma vez so (sem efeitos: um zoom mudaria o pedaco que aparece)."""
    base = tmp_path_factory.mktemp("prontos")
    amb = ms.instalar(base, RAIZ / "app", {"shorts_final": "seco", "shorts_efeitos": False})
    video = ms.video_de_amostra(base / "amostra.mp4")
    pasta = ms.projeto(base / "trabalho" / "shorts" / "amostra", video, ms.cortes_de_amostra())
    saida, _ = ms.gerar(amb, pasta)
    prontos = sorted((pasta / "prontos").glob("*.mp4"))
    assert len(prontos) == 4, saida
    return {"pasta": pasta, "amb": amb, "saida": saida, "prontos": prontos}


@pytest.mark.lento
@pytest.mark.parametrize("n", [1, 2, 3])
def test_o_pedaco_certo_da_tela_aparece_no_video_pronto(pv, shorts_prontos, n):
    """Le nas cores do Short de onde veio cada pedaco e compara com o plano: antes e depois de cada troca."""
    cfg = _cfg(shorts_final="seco", shorts_efeitos=False)
    m = _medir(pv, shorts_prontos["pasta"], n, cfg)
    quadros, short = _enquadrar(pv, m, cfg), shorts_prontos["prontos"][n - 1]
    antes = m["abertura"][1] - m["D"] if m["abertura"] else 0.0
    for q in quadros["corte"]:
        for t in (q["a"] + 0.1, q["b"] - 0.3):  # logo depois da troca e logo antes da seguinte
            if not (m["D"] < t < 18) or abs(8 + t - ms.VIRADA) < 0.1:
                continue
            imagem = ms.quadro(short, antes + t)
            topo = 600 if q["jeito"] == "reacao" else 0
            x0, y0, x1, y1 = ms.janela_do_jogo(imagem, topo, 1920)
            x, y, w, h = q["janela"]
            assert (x0, y0, x1, y1) == pytest.approx((x, y, x + w, y + h), abs=0.02), (n, t)
            assert (ms.camera_aparece(imagem, 0, 600) > 0.4) == (q["jeito"] == "reacao")
            assert ms.camera_aparece(imagem, topo, 1920) < 0.01  # a camera nunca aparece duas vezes
    if n < 3:  # o estouro (vermelho) esta inteiro na tela logo depois da virada
        depois = ms.quadro(short, antes + 12.4)
        vermelho = (depois[:, :, 0] > 200) & (depois[:, :, 1] < 60) & (depois[:, :, 2] < 60)
        assert vermelho.sum() > 40000 and not vermelho[:, :20].any() and not vermelho[:, -20:].any()
    else:  # o mapa ocupa quase a largura toda, com as linhas finas separadas
        mapa = ms.quadro(short, 11.0)[1100:1400]
        claro = (mapa.min(axis=2) > 200).any(axis=0)
        assert np.ptp(np.nonzero(claro)[0]) > 850
    assert abs(ms.medir(short)["sincronia"][0]) <= 34


# ------------------------------------------------------------------ parte D: efeitos e destaque do grito
def _efeito(tipo, tempo, *sinais, prova="olha o que tem ali"):
    return {"tipo": tipo, "tempo": tempo, "motivo": f"pedi {tipo}", "prova": prova, "sinais": list(sinais)}


def _com_efeitos(pv, tmp_path, *efeitos, cfg=None, **mais):
    """(medidas, quadros, efeitos prontos) de um corte com estes efeitos pedidos."""
    cfg = cfg or _cfg(shorts_final="seco")
    corte = {
        **ms.CORTE,
        "titulo": "Um",
        "enquadramento": "reacao",
        "abertura": None,
        "efeitos_video": list(efeitos),
        **mais,
    }
    m = _medir(pv, _projeto(tmp_path, corte), cfg=cfg)
    quadros = _enquadrar(pv, m, cfg, camera=cfg["camera_area"])
    return m, quadros, pv.efeitos_no_short(m, quadros, cfg)


def test_efeito_so_entra_com_dois_sinais_e_os_outros_dizem_por_que(pv, tmp_path):
    m, _, prontos = _com_efeitos(
        pv, tmp_path,
        _efeito("raiva", 20.35),  # grito + a frase dita perto
        _efeito("vitoria", 13.0, prova="ganhei de todo mundo"),  # nada disso aconteceu
        _efeito("nao_existe", 12.0),
    )  # fmt: skip
    ligados = {e["tipo"]: e["ligado"] for e in m["plano"]["efeitos"]}
    assert ligados == {"vitoria": False, "raiva": True} and [p["tipo"] for p in prontos] == ["raiva"]
    raiva = m["plano"]["efeitos"][-1]
    assert "confirmado pelo som e pela fala" in raiva["por_que"]
    assert "ficou de fora: nada confirma este momento" in m["plano"]["efeitos"][0]["por_que"]
    assert raiva["som"] is None  # tem gente falando (gritando) em cima: o efeito vai sem som


def test_mesmo_efeito_pedido_duas_vezes_vira_um_so(pv, tmp_path):
    """Os dois ficavam com o mesmo nome no plano, e o botao de desligar nao fazia nada."""
    corte = {**ms.CORTE, "titulo": "Um", "efeitos_video": [_efeito("zoom", 20.6), _efeito("zoom", 20.602)]}
    pasta = _projeto(tmp_path, corte)
    (efeito,) = _medir(pv, pasta)["plano"]["efeitos"]
    assert efeito["ligado"]
    assert not pv.mudar(pasta, 1, {"efeito": {"id": efeito["id"], "ligado": False}}, _cfg())["efeitos"][0]["ligado"]


def test_sem_efeito_pedido_so_um_zoom_leve_na_reacao_confirmada(pv, tmp_path):
    m, _, prontos = _com_efeitos(pv, tmp_path)
    assert [(e["tipo"], e["tempo"], e["ligado"]) for e in m["plano"]["efeitos"]] == [("zoom", 20.3, True)]
    assert prontos[0]["zoom"] < 1.1 and prontos[0]["foco"] == [0.5, 0.1562]  # no rosto
    calado, _, nada = _com_efeitos(
        pv, tmp_path / "b", prova="uma frase que ninguem disse"
    )  # um sinal so: na duvida, nenhum
    assert nada == [] and not any(e["ligado"] for e in calado["plano"]["efeitos"])
    desligado = _com_efeitos(pv, tmp_path / "c", cfg=_cfg(shorts_efeitos=False))[0]
    assert desligado["plano"]["efeitos"] == []


def test_zoom_no_jogo_mira_o_foco_e_nao_puxa_a_camera(pv, tmp_path):
    m, quadros, (zoom,) = _com_efeitos(pv, tmp_path, _efeito("contexto", 20.05, "tela", "fala"))
    q = quadros["corte"][-1]
    x, y, w, h = q["janela"]
    assert zoom["fixa"] == [0.0, 0.0, 1.0, 0.3125] and zoom["zoom"] == 1.5
    assert zoom["foco"][0] == pytest.approx((0.8 - x) / w, abs=0.001)
    alvo = 0.3125 + 0.6875 * (0.62 - y) / h  # onde o alvo esta no Short, de 0 a 1 na altura
    topo_da_janela = zoom["foco"][1] - 0.5 / 1.5
    assert (alvo - topo_da_janela) * 1.5 == pytest.approx(0.3125 + 0.6875 / 2, abs=0.002)  # vai para o meio do jogo
    assert topo_da_janela + 0.3125 / 1.5 >= 0.3125  # o que aparece embaixo da camera e jogo
    # mapa que ja esta de perto: nao aproxima de novo
    assert (
        _com_efeitos(pv, tmp_path / "b", _efeito("contexto", 20.05, "tela", "fala"), area=ms.MAPA, foco=None)[2] == []
    )


def test_zoom_no_rosto_adianta_a_troca_do_jogo(pv, tmp_path):
    m, quadros, (susto,) = _com_efeitos(pv, tmp_path, _efeito("susto", 20.05), enquadramento="jogo")
    troca = quadros["corte"][-1]
    assert troca["jeito"] == "reacao" and 8 + troca["a"] == pytest.approx(20.05) and susto["a"] == pytest.approx(12.05)
    # longe da virada o rosto nao esta na tela: o efeito nao entra (e nao aparece um zoom no meio do jogo)
    assert _com_efeitos(pv, tmp_path / "b", _efeito("raiva", 18.5), enquadramento="jogo")[2] == []
    # sem camera marcada tambem nao, e o dono fica sabendo o motivo
    sem = _com_efeitos(pv, tmp_path / "c", _efeito("raiva", 20.35), cfg=_cfg(camera_area=None, shorts_final="seco"))
    assert sem[2] == [] and "a câmera não foi marcada" in sem[0]["plano"]["efeitos"][0]["por_que"]


def test_efeito_acaba_na_troca_de_enquadramento_e_no_fim_do_corte(pv, tmp_path):
    m, quadros, (foco,) = _com_efeitos(pv, tmp_path, _efeito("contexto", 16.0, "tela", "fala"))
    assert foco["b"] == pytest.approx(quadros["corte"][1]["a"])  # o recorte muda ali
    _, _, (fim,) = _com_efeitos(pv, tmp_path / "b", _efeito("contexto", 20.6, "tela", "fala"), fim=21.6)
    assert fim["b"] == pytest.approx(13.6) and "sai" not in fim  # acabou junto com o Short


def test_imagem_parada_da_o_mesmo_tempo_para_a_imagem_e_o_som(pv, tmp_path):
    from shorts import audio_short, montagem

    m, _, prontos = _com_efeitos(pv, tmp_path, _efeito("falha", 20.6))
    ((quando, dura),) = m["congela"]
    assert prontos == [] and dura == 0.9 and m["total"] == pytest.approx(18.9)
    assert not any(w["i"] < 8 + quando < w["f"] for w in ms.palavras())  # entre duas palavras
    assert audio_short.tempo_no_short(19.0, m) == 11.0 and audio_short.tempo_no_short(22.0, m) == pytest.approx(14.9)
    f, v, a = montagem._filtros_dos_efeitos([(12.22, 0.9)], [], "30000/1001")
    grafo = ";".join(f)
    q, n = round(12.22 * 30000 / 1001), 27
    amostra = lambda k: round(k * 48000 * 1001 / 30000)  # noqa: E731
    assert f"atrim=end_sample={amostra(q)}," in grafo and f"atrim=end_sample={amostra(q + n)}[" in grafo
    assert f"atrim=start_sample={amostra(q)}," in grafo and (v, a) == ("[vc0]", "[ac0]")


def test_imagem_parada_na_ponta_do_corte_fica_de_fora(pv, tmp_path):
    """A pausa entre as palavras mais perto podia cair depois do fim do corte: o Short nem era gerado."""
    from shorts import edicao

    prova = "meu deus do céu"
    m, _, _ = _com_efeitos(pv, tmp_path, _efeito("falha", 25.55, prova=prova), fim=25.6)
    (falha,) = m["plano"]["efeitos"]
    assert falha["tempo"] > 25.6 and not falha["ligado"] and "ponta do corte" in falha["por_que"]
    pasta, cfg = tmp_path / "amostra", _cfg()
    with pytest.raises(ValueError, match="ponta do corte"):
        pv.mudar(pasta, 1, {"efeito": {"id": falha["id"], "ligado": True}}, cfg)
    # ja estava ligado quando o corte encolheu: o Short continua saindo, sem a parada e sem o som dela
    edicao.salvar_meu_plano(pasta, 1, 8.0, 25.6, {"efeitos": {falha["id"]: True}})
    m = _medir(pv, pasta, cfg=cfg)
    assert m["congela"] == [] and not m["plano"]["efeitos"][0]["ligado"]
    assert m["abertura"] is None and m["total"] == pytest.approx(17.6 + m["final"])


def test_legenda_espera_a_imagem_parada(pv, tmp_path, monkeypatch):
    from shorts import gerar_shorts

    m = _com_efeitos(pv, tmp_path, _efeito("falha", 20.6))[0]
    falas = [{"i": 19.0, "f": 19.3, "p": "antes"}, {"i": 24.3, "f": 24.6, "p": "depois"}]
    monkeypatch.setattr(gerar_shorts, "palavras_do_trecho", lambda *a, **k: [dict(w) for w in falas])
    calado = type("F", (), {"trechos": lambda *a: []})()
    proj = {"pasta": tmp_path / "amostra", "video": None, "segmentos": [], "correcoes": {}}
    blocos, _ = gerar_shorts.legendas_do_corte(proj, {"retrans": None, "falantes": calado}, {}, m)
    assert [(w["p"], round(w["i"], 2)) for w in blocos[0][1]] == [("antes", 11.0), ("depois", 17.2)]


def test_so_a_palavra_gritada_cresce(lg):
    palavras = _fala("eu nao acredito")
    normal = lg.montar_ass([(0.0, [dict(w) for w in palavras], 1.2)], "", "", 1.2, None)
    palavras[1]["grito"] = True
    linhas = [
        x for x in lg.montar_ass([(0.0, palavras, 1.2)], "", "", 1.2, None).splitlines() if x.startswith("Dialogue: 1")
    ]
    assert "fscx" not in normal
    assert [x.count("\\fscx118") for x in linhas] == [0, 1, 0]  # so enquanto ela e falada
    assert "\\fscx118\\fscy118}NAO{" in linhas[1]


def test_palavras_do_grito_vem_do_som(pv, tmp_path):
    m = _medir(pv, _projeto(tmp_path, {**ms.CORTE, "titulo": "Um"}))
    assert m["plano"]["gritos"] == [[20.3, 21.4]]  # a risada (22 a 24) nao conta


def _biblioteca(monkeypatch, tmp_path, *categorias):
    from shorts import biblioteca

    arquivos = {c: {f"{c}/a.wav": tmp_path / "a.wav"} for c in categorias}
    monkeypatch.setattr(biblioteca, "listar", lambda tipo: arquivos if tipo == "efeito" else {})


def test_som_do_efeito_fica_abaixo_da_fala_e_sai_junto_com_ele(pv, tmp_path, monkeypatch):
    from shorts import audio_short, edicao, gerar_shorts

    _biblioteca(monkeypatch, tmp_path, "falha", "impacto")
    monkeypatch.setattr(audio_short, "pico_da_fala", lambda video, a, b: -12.0)
    cfg = _cfg(shorts_final="seco")
    sons = [{"tempo": t, "categoria": "impacto", "motivo": ""} for t in (10.0, 11.0, 13.9, 16.5)]
    corte = {**ms.CORTE, "titulo": "Um", "efeitos_video": [_efeito("falha", 20.6)], "sons": sons, "abertura": None}
    pasta = _projeto(tmp_path, corte)
    proj = {"pasta": pasta, "video": None, "plano_musicas": {}}
    m = _medir(pv, pasta, cfg=cfg)
    ed = gerar_shorts.edicao_do_corte(proj, corte, m, True)
    assert len(ed["efeitos"]) == 3  # somando os do Claude
    falha = next(e for e in ed["efeitos"] if e.get("do_efeito"))
    assert falha["volume"] == pytest.approx(10 ** ((-12 - 8 + 1) / 20), abs=0.001)  # 8 dB abaixo do pico da fala
    assert falha["tempo"] == pytest.approx(audio_short.tempo_no_short(m["plano"]["efeitos"][0]["tempo"], m))
    sugestao = edicao.arq_sugestao(pasta, 1).read_bytes()
    gerar_shorts.edicao_do_corte(proj, corte, _medir(pv, pasta, cfg=cfg), False)
    assert edicao.arq_sugestao(pasta, 1).read_bytes() == sugestao  # refazer so este Short nao mexe na sugestao
    # o dono mexeu no audio e depois desligou o efeito: o som do efeito sai, os outros ficam
    edicao.salvar_edicao(pasta, 1, ed)
    pv.mudar(pasta, 1, {"efeito": {"id": falha["do_efeito"], "ligado": False}}, cfg)
    sem = gerar_shorts.edicao_do_corte(proj, corte, _medir(pv, pasta, cfg=cfg), False)
    assert [e.get("do_efeito") for e in sem["efeitos"]] == [None, None]


def test_efeito_sem_arquivo_de_som_sai_so_com_a_imagem(pv, tmp_path, monkeypatch, capsys):
    from shorts import audio_short

    _biblioteca(monkeypatch, tmp_path)
    m = _com_efeitos(pv, tmp_path, _efeito("falha", 20.6))[0]
    assert audio_short.sugestao({}, m, "")["efeitos"] == [] and "AVISO" not in capsys.readouterr().out


@pytest.mark.lento
def test_efeitos_no_video_pronto(tmp_path):
    """Com o ffmpeg: o rosto cresce no pico e volta; no zoom do jogo a camera nao se mexe; na imagem parada tudo para junto
    e, depois dela, a boca que abre e o grito continuam no mesmo instante."""
    amb = ms.instalar(tmp_path, RAIZ / "app", {"shorts_final": "seco", "musica": "aleatoria"})
    (amb["dados"] / "musicas" / "tenso").mkdir(parents=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000", "-t", "30",
                    "-af", "volume=6", str(amb["dados"] / "musicas" / "tenso" / "tom.wav")], check=True)  # fmt: skip
    video = ms.video_de_amostra(tmp_path / "amostra.mp4")
    base = {**ms.CORTE, "enquadramento": "reacao", "abertura": None, "texto_tela": "", "inicio": 16.0}
    pasta = ms.projeto(tmp_path / "trabalho" / "shorts" / "amostra", video, [
        {**base, "titulo": "Raiva", "efeitos_video": [_efeito("raiva", 20.35)]},
        {**base, "titulo": "Detalhe", "efeitos_video": [_efeito("contexto", 20.05, "tela", "fala")]},
        {**base, "titulo": "Falha", "efeitos_video": [_efeito("falha", 20.6)]}])  # fmt: skip
    ms.gerar(amb, pasta)
    raiva, detalhe, falha = sorted((pasta / "prontos").glob("*.mp4"))

    def rosto(q):  # largura do rosto na faixa da camera, em pixels
        pele = (q[:, :, 0] > 190) & (abs(q[:, :, 1] - 165) < 40) & (q[:, :, 2] < 170) & (q[:, :, 2] > 60)
        return int(pele[100:500].sum(axis=1).max())

    antes, pico, depois = (rosto(ms.quadro(raiva, t)) for t in (4.2, 5.1, 5.6))
    assert pico / antes == pytest.approx(1.25, abs=0.03) and depois == pytest.approx(antes, abs=4)
    perto, longe = ms.quadro(detalhe, 5.8), ms.quadro(detalhe, 6.5)  # o zoom vai de 4,05 a 6,05
    assert np.abs(longe[:596] - perto[:596]).mean() < 2 and ms.camera_aparece(perto, 604, 1920) < 0.01
    vermelho = lambda q: ((q[:, :, 0] > 200) & (q[:, :, 1] < 60) & (q[:, :, 2] < 60)).sum()  # noqa: E731
    assert vermelho(perto) / vermelho(longe) == pytest.approx(1.5**2, abs=0.12)
    m = ms.medir(falha)
    assert m["video"] == pytest.approx(10.9, abs=0.02) and abs(m["video"] - m["som"]) < 0.035
    a, b = ms.quadro(falha, 4.4, 270, 480), ms.quadro(falha, 5.0, 270, 480)
    assert np.abs(a - b).mean() < 1.5 and np.ptp(a, axis=2).mean() < 6  # parada e sem cor
    musica = lambda t, dura: ms.volume(falha, t, dura, "bandpass=f=880:width_type=q:w=12")  # noqa: E731
    assert ms.volume(falha, 4.5, 0.55) < -55 < -30 < ms.volume(falha, 5.4, 0.5)  # o som do video parou junto
    assert musica(3.55, 0.4) > -45 and musica(4.5, 0.55) < -60 and musica(7.0, 0.5) > -45  # e a musica: para e volta
    assert abs(ms.quando_abre_a_boca(falha, 4.5) - ms.quando_grita(falha, 4.5)) < 0.05


# ------------------------------------------------------------------ parte E: volume final e a musica que para
def test_musica_para_quando_o_efeito_manda(pv, tmp_path):
    from shorts import audio_short, montagem

    def pausas(nome, *efeitos, **mais):
        return audio_short.pausas_da_musica(_com_efeitos(pv, tmp_path / nome, *efeitos, **mais)[0])

    ((a, b, fica, _, _),) = pausas("a", _efeito("raiva", 20.35))
    assert (a, b, fica) == pytest.approx((12.35, 13.75, 0.0))  # corta no efeito e volta logo depois
    ((a, b, fica, _, _),) = pausas("b", _efeito("falha", 20.6))
    assert a == pytest.approx(12.22) and b - a == pytest.approx(1.2) and fica == 0  # a imagem parada e um tico depois
    ((a, b, fica, _, _),) = pausas("c", _efeito("risada", 22.2, prova="meu deus do céu"), fim=28.0)
    assert (a, b, fica) == pytest.approx((14.2, 16.2, 0.35))  # na risada ela so abaixa
    assert pausas("d", _efeito("contexto", 20.05, "tela", "fala")) == []
    ((_, b, _, _, _),) = pausas("e", _efeito("raiva", 20.35), fim=22.6)
    assert b > 14.6  # faltando menos de 2 s para acabar, ela nem volta
    # a conta do ffmpeg, feita aqui: cheia antes, muda no meio, voltando depois
    conta = "1" + montagem._volume_nas_pausas([(12.35, 13.75, 0.0, 0.04, 0.6)])
    volume = lambda t: eval(conta, {"min": min, "clip": lambda x, i, s: max(i, min(s, x)), "t": t})  # noqa: E731, S307
    assert [round(volume(t), 2) for t in (12.0, 12.4, 13.0, 13.7, 14.05, 14.5)] == [1.0, 0.0, 0.0, 0.0, 0.5, 1.0]


def test_som_sai_inteiro_para_acertar_o_volume_e_a_imagem_e_so_copiada(tmp_path, monkeypatch):
    from shorts import montagem
    from videos_longos import mixagem_longo

    musica = {"faixas": [{"arquivo": "m.mp3", "inicio": 0.0, "dur": 60}], "volume": None}
    comum = dict(audio=musica, fps="30000/1001", velocidade=1.1)
    cmd = montagem.montar_comando(
        "ffmpeg", "v.mp4", 1280, 720, 8, 18, None, 0.0, None, 18, "i.mp4", som="s.wav", **comum
    )
    grafo = cmd[cmd.index("-filter_complex") + 1]
    assert "alimiter" not in grafo and cmd[-1] == "s.wav" and cmd[cmd.index("i.mp4") + 1] == "-map"
    tempos = [cmd[k + 1] for k, x in enumerate(cmd) if x == "-t"][-2:]
    assert tempos[0] == tempos[1] == f"{round(18 / 1.1 * 30000 / 1001) * 1001 / 30000:.6f}"  # quadros inteiros
    assert "alimiter" in montagem.montar_comando("ffmpeg", "v.mp4", 1280, 720, 8, 18, None, 0.0, None, 18, "i.mp4", **comum)[
        cmd.index("-filter_complex") + 1]  # fmt: skip

    rodou = []
    monkeypatch.setattr(
        montagem.subprocess, "run", lambda c, **k: rodou.append(c) or type("R", (), {"returncode": 0})()
    )
    monkeypatch.setattr(mixagem_longo, "finalizar", lambda *a: {"i": -14.0, "tp": -1.6, "ok": True, "pedido": a[4:]})
    medida = montagem.juntar_som("ffmpeg", tmp_path / "i.mp4", tmp_path / "s.wav", tmp_path / "p.mp4")
    assert medida["pedido"] == (-14.0, -1.5)
    assert rodou[0][rodou[0].index("-c:v") + 1] == "copy" and rodou[0][rodou[0].index("-c:a") + 1] == "copy"

    def quebra(*a):
        raise RuntimeError("a mixagem falhou")

    monkeypatch.setattr(mixagem_longo, "finalizar", quebra)  # o Short sai mesmo assim, com o som de antes
    assert montagem.juntar_som("ffmpeg", tmp_path / "i.mp4", tmp_path / "s.wav", tmp_path / "p.mp4") == {}
    assert str(tmp_path / "s.wav") in rodou[1] and rodou[1][rodou[1].index("-c:a") + 1] == "aac"


@pytest.mark.lento
def test_volume_do_youtube_sem_achatar_o_grito(shorts_prontos):
    original = shorts_prontos["pasta"].parents[2] / "amostra.mp4"
    grito, fala = ms.volume(original, 20.5, 0.8), ms.volume(original, 14.5, 1.6)
    for n, short in enumerate(shorts_prontos["prontos"], 1):
        m = ms.medir(short)
        assert m["lufs"] == pytest.approx(-14, abs=1.0) and m["pico"] <= -1.0, (short.name, m)
        assert abs(m["video"] - m["som"]) < 0.035
        antes = {1: 2.2, 2: 2.2, 3: 0.0, 4: 3.55}[n]
        no_short = ms.volume(short, antes + 12.5, 0.8) - ms.volume(short, antes + 6.5, 1.6)
        assert no_short == pytest.approx(grito - fala, abs=1.5)  # a distancia entre os dois e a mesma da live
    from shorts import edicao

    conferido = edicao.ler_conferencia(shorts_prontos["pasta"], 1)
    assert conferido["lufs"] == pytest.approx(-14, abs=1.0) and conferido["avisos"] == []


# ------------------------------------------------------------------ a aba Montagem (Revisar os Shorts) e a ponte
def test_aba_montagem_le_muda_e_recusa(monkeypatch, tmp_path):
    from interface_web import acoes, automacao, legendas

    pasta = _projeto(tmp_path, {**ms.CORTE, "titulo": "O castelo caiu"})
    monkeypatch.setattr(legendas, "_pasta", lambda nome: pasta)
    r = legendas.executar("montagem_abrir", {"p": "x", "n": 1})
    assert r["plano"]["texto_tela"]["texto"] and r["motivo"] == ""
    r = legendas.executar("montagem_mudar", {"p": "x", "n": 1, "mudancas": {"final": "seco"}})
    assert r["plano"]["final"] == {"valor": "seco", "usado": "seco"} and r["plano"]["mudou"]
    with pytest.raises(acoes.Aviso, match="3 a 7 palavras"):
        legendas.executar("montagem_mudar", {"p": "x", "n": 1, "mudancas": {"texto_tela": "curto"}})
    assert {"montagem_abrir", "montagem_mudar"} <= automacao.PERMITIDAS


def test_aba_montagem_explica_o_short_antigo(monkeypatch, tmp_path):
    from interface_web import legendas

    pasta = _projeto(tmp_path, {**ms.CORTE, "titulo": "O castelo caiu"})
    (pasta / "prontos").mkdir(exist_ok=True)
    (pasta / "prontos" / "01 - O castelo caiu.mp4").write_bytes(b"x")  # gerado antes da 1.22.0: sem plano guardado
    monkeypatch.setattr(legendas, "_pasta", lambda nome: pasta)
    r = legendas.executar("montagem_abrir", {"p": "x", "n": 1})
    assert r["plano"] is None and r["refazer"] and "refaça" in r["motivo"]
