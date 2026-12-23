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
