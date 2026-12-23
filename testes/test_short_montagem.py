# O Short bem montado: area segura, texto na tela, abertura, enquadramento, efeitos, final e volume. Os testes rapidos
# conferem as contas e o .ass; os lentos renderizam com o ffmpeg de verdade e medem o arquivo pronto.
import re
import struct
import subprocess

import pytest

np = pytest.importorskip("numpy")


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
