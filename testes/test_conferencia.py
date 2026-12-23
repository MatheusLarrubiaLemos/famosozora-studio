# PRONTO PARA PUBLICAR? (publicacao/conferencia.py e medir_video.py): o que para, o que avisa e o que so o dono pode dizer.
import os
import shutil
import subprocess

import pytest

from autoedit import banco_momentos
from interface_web import acoes, automacao, paginas
from nucleo import comum
from nucleo.comum import gravar_json, ler_json
from publicacao import conferencia, fila, medir_video

BOA = {"versao": 1, "rapido": False, "duracao": 40.0, "tem_imagem": True, "tem_som": True, "volume": -14.1, "pico": -1.6,
       "comeco_som_ms": 0.0, "fim_som_ms": 5.0, "pretos": [], "congelados": [], "silencios": [], "claroes": {"por_segundo": 0},
       "fps_constante": True}  # fmt: skip
CORTE = {"inicio": 99.8, "fim": 110.0, "tirados": []}  # o que o gerar_shorts anota
LIMPO = {"sangue": "nao", "crianca": "nao", "carregando": "nao", "por_que": ""}


def _fala(texto, t=0.0, passo=0.5):
    return [
        {"p": p, "i": round(t + k * passo, 2), "f": round(t + k * passo + 0.4, 2)} for k, p in enumerate(texto.split())
    ]


@pytest.fixture
def live(tmp_path, monkeypatch):
    monkeypatch.setattr(comum, "PASTA_SHORTS", tmp_path / "shorts")
    monkeypatch.setattr(comum, "PASTA_CANAL", tmp_path)
    monkeypatch.setattr(fila, "PASTA_FILA", tmp_path / "configuracoes")
    monkeypatch.setattr(banco_momentos, "publicados", lambda projetos: {p: [] for p in projetos})
    monkeypatch.setattr(acoes, "_tarefas", {})
    monkeypatch.setattr(paginas, "_perguntados", {})
    p = tmp_path / "shorts" / "Live do dragao"
    (p / "prontos").mkdir(parents=True)
    (p / "episodio").mkdir()
    gravar_json(p / "projeto.json", {"video": str(tmp_path / "live.mp4"), "duracao": 600, "jogo": "Mina Azul"})
    palavras = _fala("o dragao roubou meu cavalo agora", 100) + _fala("cavei reto pra baixo e perdi tudo", 300)
    gravar_json(p / "transcricao.json", {"segmentos": [{"inicio": 100, "fim": 305, "palavras": palavras}]})
    corte = {"inicio": "1:39.8", "fim": "1:50", "titulo": "O dragao", "virada": "1:41", "nota100": 80, "nota": 8}
    gravar_json(p / "cortes.json", {"versao": 4, "cortes": [corte]})
    gravar_json(p / "edicao_shorts" / "01_conferido.json", {"versao": 1, "avisos": [], "corte": CORTE}) if (
        p / "edicao_shorts").mkdir() is None else None  # fmt: skip
    (p / "prontos" / "01 - O dragao.mp4").write_bytes(b"x")
    (p / "episodio" / "ep.mp4").write_bytes(b"x")
    gravar_json(p / "episodio" / "episodio.json", {"arquivo": "ep.mp4", "duracao": 210, "duracao_original": 600,
                                                   "mapa": [[0, 100, 50, 1.0], [103, 100, 290, 1.0]]})  # fmt: skip
    return p


def _short(p, titulo="O dragão roubou meu cavalo"):
    item = fila.novo_item("short", p.name, p / "prontos" / "01 - O dragao.mp4", titulo, "2099-01-05T12:00:00-03:00")
    item["n"] = 1
    return item


def _longo(p, titulo="Cavei reto e perdi tudo"):
    item = fila.novo_item("longo", p.name, p / "episodio" / "ep.mp4", titulo, "2099-01-05T18:00:00-03:00")
    item["episodio"] = {"id": "ep1", "numero": 1, "total": 1}
    return item


def _medido(item, olhar=LIMPO, **muda):
    medir_video._guardar(item["video"], medida={**BOA, **muda}, olhar=olhar, thumb=medir_video._marca_da_thumb(item))


def _por_texto(item):
    return {x["texto"]: x for x in conferencia.conferir(item, {})["itens"]}


def test_short_certo_nao_para_e_o_dono_ainda_confere_o_que_so_ele_sabe(live):
    item = _short(live)
    _medido(item)
    r = conferencia.conferir(item, {})
    assert r["medido"] and not [x for x in r["itens"] if x["ok"] is False]
    assert {x["texto"] for x in r["itens"] if x["ok"] is None} == {
        "Sem criança ou adolescente",
        "Música que o canal pode usar",
    }
    assert conferencia.que_param([item], {}) == []


def test_o_que_para_e_o_que_so_avisa(live):
    item = _short(live, "Achei um navio pirata")
    _medido(item, {**LIMPO, "sangue": "sim", "por_que": "ferimento aberto"}, volume=-20.0, comeco_som_ms=90.0,
            pretos=[{"inicio": 5.0, "fim": 9.0}], claroes={"por_segundo": 4, "trechos": [{"inicio": 8, "fim": 9}]})  # fmt: skip
    t = _por_texto(item)
    for nome in (
        "Volume no padrão do YouTube",
        "Som e imagem começam juntos",
        "Sem tela preta nem imagem congelada",
        "Sem clarões demais",
    ):
        assert t[nome]["para"], nome
    assert (
        t["O vídeo fala do assunto do título"]["ok"] is False
        and not t["O vídeo fala do assunto do título"]["para"]
    )
    assert "ferimento" in t["Sem sangue na thumb e nos 7 primeiros segundos"]["detalhe"]
    assert len(conferencia.que_param([item], {})) == 4
    assert conferencia.que_param([item], {"conferir_antes": False}) == []


def test_palavra_cortada_no_short_e_na_emenda_do_episodio(live):
    dados = comum.ler_json(live / "cortes.json")
    dados["cortes"][0]["fim"] = "1:42.2"  # no meio de "cavalo"
    gravar_json(live / "cortes.json", dados)
    t = _por_texto(_short(live))["Nenhuma palavra cortada nas emendas"]
    assert t["para"] and "no fim" in t["detalhe"]
    assert _por_texto(_longo(live))["Nenhuma palavra cortada nas emendas"]["ok"]
    ep = comum.ler_json(live / "episodio" / "episodio.json")
    ep["mapa"] = [
        [0, 50.7, 50, 1.0],
        [50.7, 1.0, 100.7, 2.0],
        [52, 100, 300.7, 1.0],
    ]  # a 1a emenda so muda a velocidade
    gravar_json(live / "episodio" / "episodio.json", ep)
    t = _por_texto(_longo(live))["Nenhuma palavra cortada nas emendas"]
    assert t["para"] and t["detalhe"].count(",") == 1 and "0:52.0" in t["detalhe"]


def test_cartao_e_outro_do_episodio_nao_sao_defeito(live):
    item = _longo(live)
    _medido(item, congelados=[{"inicio": 100.0, "fim": 103.0}, {"inicio": 204.0, "fim": 210.0}])
    assert _por_texto(item)["Sem tela preta nem imagem congelada"]["ok"]
    _medido(item, congelados=[{"inicio": 30.0, "fim": 41.0}])
    assert _por_texto(item)["Sem tela preta nem imagem congelada"]["para"]


def test_parado_so_quando_ninguem_fala(live):
    (live / "analise").mkdir()
    mov = [0.05] * 1200
    mov[120:200] = [0.0] * 80  # 60 a 100 s da live, 10 s depois do comeco do episodio
    mov[590:680] = [0.0] * 90  # 295 a 340 s: alguem fala
    gravar_json(live / "analise" / "imagem.json", {"inicio": 0.0, "passo": 0.5, "movimento": mov})
    t = _por_texto(_longo(live))["Nada parado por mais de 30 s"]
    assert t["ok"] is False and not t["para"] and t["detalhe"].count(":") == 1


def test_repetido_no_mesmo_formato_pede_motivo(live, monkeypatch):
    usos = [{"inicio": 99, "fim": 106, "tipo": "short", "video": "Live do dragao/02.mp4", "titulo": "O roubo"},
            {"inicio": 0, "fim": 600, "tipo": "episodio", "video": "Live do dragao/episodio 1", "titulo": "Episódio"}]  # fmt: skip
    monkeypatch.setattr(banco_momentos, "publicados", lambda projetos: {live.name: usos})
    item = _short(live)
    _medido(item)
    r = conferencia.conferir(item, {})
    assert r["repetido"]["mesmo"] == 61 and r["repetido"]["outro"] == 100 and r["pede_motivo"]
    assert "Falta dizer por que" in conferencia.que_param([item], {})[0]
    item["motivo_repetido"] = "Este mostra a reação da câmera"
    assert conferencia.que_param([item], {}) == []
    assert not conferencia.conferir(item, {"conferir_repetido_maximo": 70})["pede_motivo"]
    ep = _longo(live)  # o proprio episodio nao conta contra ele
    assert conferencia.conferir(ep, {})["repetido"] == {"mesmo": 0, "outro": 4, "onde": ["O roubo"]}


def test_crianca_para_e_manda_conferir_a_regra(live):
    item = _short(live)
    _medido(item, {**LIMPO, "crianca": "talvez"})
    assert _por_texto(item)["Sem criança ou adolescente"]["para"]
    _medido(item)
    gravar_json(
        live / "transcricao.json",
        {"segmentos": [{"inicio": 100, "fim": 105, "palavras": _fala("eu tenho 12 anos mano", 100)}]},
    )
    assert "12 anos" in _por_texto(item)["Sem criança ou adolescente"]["detalhe"]


def test_video_mudou_ou_thumb_nova_confere_de_novo(live, tmp_path):
    item = _short(live)
    assert medir_video.falta(item, {}) and "ainda não conferi" in conferencia.que_param([item], {})[0]
    _medido(item)
    assert not medir_video.falta(item, {})
    thumb = tmp_path / "t.png"
    thumb.write_bytes(b"png")
    assert medir_video.falta({**item, "thumb": str(thumb)}, {})
    (live / "prontos" / "01 - O dragao.mp4").write_bytes(b"outro video")
    assert medir_video.guardado(item["video"]) == {}


def test_a_ponte_mede_antes_e_a_tela_ve_o_quadro(live, monkeypatch):
    from interface_web import conferencia as tela

    rodou = []
    monkeypatch.setattr(
        tela, "rodar_script", lambda m, arq, projeto="": rodou.append((m, arq)) or type("T", (), {"id": "t5"})
    )
    item = _short(live)
    monkeypatch.setattr(paginas, "revisar_shorts", lambda *_a: paginas.abrir_revisao([item]))
    r = automacao.publicar({"p": live.name})
    assert r["tarefa"] == "t5" and not fila.itens() and rodou[0][0] == "publicacao.medir_video"
    id_ = r["revisao"]["id"]
    _medido(item)
    assert acoes.executar("conferir_medir", {"id": id_})["tarefa"] == ""
    v = acoes.executar("conferir_ver", {"id": id_, "item": item["id"]})
    assert v["medido"] and v["conferindo"] == "" and v["tipo"] == "short"
    assert "já foi fechada" in acoes.executar("conferir_ver", {"id": "x", "item": "y"})["aviso"]


def test_olhar_confere_a_resposta_e_sem_claude_segue(live, monkeypatch):
    from nucleo.claude_local import ErroClaude
    from qualidade import medidas

    monkeypatch.setattr(medidas, "folha_de_quadros", lambda v, t, destino, c: destino)
    item = _short(live)
    _medido(item, olhar=None)

    def pedir(texto, validar, pasta):
        assert (
            "V1_inicio.png" in texto and validar({"videos": []}) and validar({"videos": [{"id": "V1", "sangue": "x"}]})
        )
        r = {"videos": [{"id": "V1", **LIMPO, "carregando": "sim", "por_que": "tela de carregamento"}]}
        assert validar(r) == []
        return r

    medir_video.olhar([item], {}, pedir)
    assert "carregamento" in _por_texto(item)["O começo já mostra o jogo ou o rosto"]["detalhe"]

    def sem(*_a):
        raise ErroClaude("sem internet")

    _medido(item, olhar=None)
    avisos = []
    medir_video.olhar([item], {}, sem, avisos.append)
    assert "Olhe você" in avisos[0] and _por_texto(item)["Sem sangue na thumb e nos 7 primeiros segundos"]["ok"] is None


@pytest.mark.lento
def test_mede_um_video_de_verdade_com_defeito(live):
    if not shutil.which("ffmpeg"):
        pytest.skip("sem ffmpeg")
    item = _short(live)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=216x384:r=30:d=8", "-f", "lavfi",
                    "-i", "sine=f=440:d=8", "-vf", "drawbox=enable='between(t,3,4.5)':c=black:t=fill", "-af", "volume=-30dB",
                    "-shortest", item["video"]], check=True)  # fmt: skip
    medir_video.conferir([item], {"conferir_olhar": False})
    t = _por_texto(item)
    assert "Volume baixo" in t["Volume no padrão do YouTube"]["detalhe"] and t["Volume no padrão do YouTube"]["para"]
    assert "0:03" in t["Sem tela preta nem imagem congelada"]["detalhe"]
    assert t["Som e imagem começam juntos"]["ok"]


# ================================================================== provas de quem tentou quebrar (cada uma ja foi um defeito)
PALAVRA, SANGUE = "Nenhuma palavra cortada nas emendas", "Sem sangue na thumb e nos 7 primeiros segundos"


def _aceito(item):
    """True = o Studio publicaria sem perguntar nada."""
    return conferencia.que_param([item], {}) == []


def _transcricao(live, *partes):
    palavras = [w for texto, t in partes for w in _fala(texto, t)]
    gravar_json(live / "transcricao.json", {"segmentos": [{"inicio": 0, "fim": 600, "palavras": palavras}]})


# ------------------------------------------------------------------ dado velho
def test_thumb_trocada_nao_pode_continuar_sem_sangue(live, tmp_path):
    item = _short(live)
    _medido(item)
    nova = tmp_path / "nova.png"
    nova.write_bytes(b"png com sangue")
    assert _por_texto({**item, "thumb": str(nova)})[SANGUE]["ok"] is not True


def test_thumb_trocada_nao_publica_sem_perguntar(live, tmp_path):
    item = _short(live)
    _medido(item)
    nova = tmp_path / "nova.png"
    nova.write_bytes(b"png")
    assert not _aceito({**item, "thumb": str(nova)})


def test_video_trocado_durante_a_medida(live, monkeypatch):
    from qualidade import medidas

    item = _short(live)
    arq = live / "prontos" / "01 - O dragao.mp4"

    def medir(video, *a, **k):
        arq.write_bytes(b"outro video, gerado de novo enquanto media")
        return dict(BOA)

    monkeypatch.setattr(medidas, "medir", medir)
    medir_video.medir(item)
    assert not medir_video.guardado(item["video"]).get("medida")


def test_corte_ajustado_depois_de_gerar_o_short(live):
    """O arquivo pronto e o velho (acaba no meio de "cavalo"); o corte foi arrumado e o Short nao foi gerado de novo."""
    item = _short(live)
    _medido(item)
    d = ler_json(live / "cortes.json")
    d["cortes"][0]["fim"] = "1:42.2"
    gravar_json(live / "cortes.json", d)
    assert _por_texto(item)[PALAVRA]["para"]  # com o corte do arquivo, para
    os.utime(item["video"], (1_700_000_000, 1_700_000_000))  # o Short e mais velho que o corte
    gravar_json(live / "edicao_shorts" / "01_conferido.json", {"versao": 1, "avisos": [], "corte": {**CORTE, "fim": 102.2}})
    d["cortes"][0]["fim"] = "1:50"
    gravar_json(live / "cortes.json", d)
    _medido(item)
    assert not _aceito(item) and any("gere de novo" in (x["detalhe"] or "").lower() for x in _por_texto(item).values())


# ------------------------------------------------------------------ passa calado
def test_arquivo_que_nao_abre_nao_publica_calado(live):
    item = _short(live)
    medir_video._guardar(item["video"], medida=None, erro="não consegui abrir o vídeo", olhar=LIMPO)
    assert not _aceito(item)


def test_arquivo_estragado_de_verdade(live):
    """O mesmo, com o ffprobe: o arquivo da fixture tem 1 letra."""
    item = _short(live)
    medir_video.medir(item)
    assert medir_video.guardado(item["video"])["erro"]
    assert not _aceito(item)


def test_sem_transcricao_nao_e_certo(live):
    (live / "transcricao.json").unlink()
    assert _por_texto(_short(live))[PALAVRA]["ok"] is not True


def test_episodio_sem_transcricao_nao_e_certo(live):
    (live / "transcricao.json").unlink()
    assert _por_texto(_longo(live))[PALAVRA]["ok"] is not True


def test_cortes_estragado_para(live):
    """Sem o cortes.json a palavra cortada e o repetido nao sao conferidos: nao pode sair sem perguntar."""
    item = _short(live)
    _medido(item)
    (live / "cortes.json").write_text("{quebrado", encoding="utf-8")
    assert not _aceito(item)


def test_repetido_sem_saber_a_origem_nao_e_zero(live):
    ep = ler_json(live / "episodio" / "episodio.json")
    ep.pop("mapa")
    gravar_json(live / "episodio" / "episodio.json", ep)
    r = conferencia.conferir(_longo(live), {})
    assert not [x for x in r["itens"] if "0% já saiu" in x["texto"] and x["ok"]]


def test_banco_com_defeito_nao_vira_zero_por_cento(live, monkeypatch):
    monkeypatch.undo()
    from nucleo import comum

    monkeypatch.setattr(comum, "PASTA_SHORTS", live.parent)
    monkeypatch.setattr(comum, "PASTA_CANAL", live.parent.parent)

    def quebra(*a, **k):
        raise OSError("disco com defeito")

    monkeypatch.setattr(banco_momentos, "_aberto", quebra)
    r = conferencia.conferir(_short(live), {})
    assert not [x for x in r["itens"] if "0% já saiu" in x["texto"] and x["ok"]]


def test_palavra_cortada_no_pedaco_tirado_de_dentro_do_short(live, monkeypatch):
    """"Ajustar corte": o dono tirou 1:41.2 a 1:44; "roubou" (101.0 a 101.4) foi partida ao meio."""
    from editor import arquivos

    item = _short(live)
    _medido(item)
    monkeypatch.setattr(arquivos, "cortes_internos", lambda *a: [(101.2, 104.0)])
    assert not _aceito(item)


def test_episodio_que_comeca_no_meio_da_palavra(live):
    ep = ler_json(live / "episodio" / "episodio.json")
    ep["mapa"] = [[0, 50, 101.2, 1.0], [50, 100, 290, 1.0]]
    gravar_json(live / "episodio" / "episodio.json", ep)
    assert _por_texto(_longo(live))[PALAVRA]["ok"] is False


def test_problema_alem_do_12o_aparece(live, monkeypatch):
    """14 Shorts com defeito: a pergunta tem que contar que ha mais do que ela mostra."""
    itens = []
    for n in range(14):
        arq = live / "prontos" / f"{n + 1:02d} - s.mp4"
        arq.write_bytes(b"x")
        it = {**_short(live, f"Titulo numero {n}"), "id": f"i{n}", "video": str(arq), "n": 1,
              "horario": f"2099-01-{n + 1:02d}T12:00:00-03:00"}  # fmt: skip
        _medido(it, volume=-20.0)
        itens.append(it)
    paginas._revisoes["r"] = itens
    monkeypatch.setattr("interface_web.embalagem.que_param", lambda itens: [])
    r = paginas.confirmar_revisao("r", {})
    texto = " ".join(r["perguntar"])
    assert "Titulo numero 13" in texto or "mais 2" in texto


def test_defeito_novo_entre_a_pergunta_e_o_sim(live, monkeypatch):
    """O dono disse "assim mesmo" para o VOLUME. O video e trocado e agora tem tela preta: tem que perguntar de novo."""
    item = _short(live)
    _medido(item, volume=-20.0)
    paginas._revisoes["r"] = [item]
    monkeypatch.setattr("interface_web.embalagem.que_param", lambda itens: [])
    foi = []
    monkeypatch.setattr("publicacao.fila.adicionar", foi.append)
    monkeypatch.setattr(paginas, "publicar", lambda *a: type("T", (), {"id": "t"})())
    monkeypatch.setattr("canal.partes.ao_publicar", lambda it: None)
    assert paginas.confirmar_revisao("r", {})["perguntar"]
    _medido(item, pretos=[{"inicio": 1, "fim": 30}])
    paginas.confirmar_revisao("r", {}, assim_mesmo=True)
    assert not foi


# ------------------------------------------------------------------ falso alarme
@pytest.mark.parametrize("frase", ["eu tenho 10 anos de canal", "vou fazer 10 anos de casado",
                                   "tenho 5 anos de experiencia", "quando eu tenho 15 anos jogados fora"])  # fmt: skip
def test_anos_que_nao_sao_idade(live, frase):
    item = _short(live)
    _medido(item)
    _transcricao(live, (frase, 100))
    assert not _por_texto(item)["Sem criança ou adolescente"]["para"]


@pytest.mark.parametrize("frase", ["eu tenho quinze anos", "ele tem 12 anos", "tenho 15 aninhos", "to com 13 anos", "fiz 14 anos ontem"])
def test_idade_que_escapa(live, frase):
    item = _short(live)
    _medido(item)
    _transcricao(live, (frase, 100))
    assert _por_texto(item)["Sem criança ou adolescente"]["para"]


def test_episodio_antigo_sem_a_duracao_da_live(live):
    ep = ler_json(live / "episodio" / "episodio.json")
    ep.pop("duracao_original")
    gravar_json(live / "episodio" / "episodio.json", ep)
    t = _por_texto(_longo(live))["Tem edição própria (não é a live de novo)"]
    assert t["ok"] is None


def test_live_dividida_sem_nenhum_corte(live):
    """2 episodios de uma live de 600 s, cada um com a metade inteira: nada foi editado."""
    ep = ler_json(live / "episodio" / "episodio.json")
    ep.update(mapa=[[0, 300, 0, 1.0]], inicio=0, fim=300)
    gravar_json(live / "episodio" / "episodio.json", ep)
    assert _por_texto(_longo(live))["Tem edição própria (não é a live de novo)"]["ok"] is False


# ------------------------------------------------------------------ promete demais
def test_uma_palavra_solta_nao_e_a_promessa_cumprida(live):
    item = _short(live, "Dragão destrói minha base inteira e explode o servidor")
    _medido(item)
    t = _por_texto(item)
    assert not (t.get("O que o título promete está no vídeo") or {}).get("ok")


def test_a_legenda_nao_foi_conferida(live):
    """O NN_conferido.json so fala do comeco e do volume . Nada nele mediu onde a legenda ficou."""
    gravar_json(live / "edicao_shorts" / "01_conferido.json", {"versao": 1, "avisos": [], "final": "seco", "lufs": -14, "pico": -1.5})
    item = _short(live)
    _medido(item)
    assert "Legenda e texto dentro do que o celular mostra" not in _por_texto(item)


def test_claroes_que_nao_foram_medidos(live):
    item = _longo(live)
    _medido(item, rapido=True, claroes=None)
    achado = [x for x in conferencia.conferir(item, {})["itens"] if x["texto"].startswith("Sem clarões")]
    assert achado[0]["ok"] is not True


def test_sem_som_nao_e_som_junto(live):
    item = _short(live)
    _medido(item, tem_som=False, volume=None, pico=None, comeco_som_ms=None, fim_som_ms=None)
    assert _por_texto(item)["Som e imagem começam juntos"]["ok"] is not True


# ------------------------------------------------------------------ laco
def test_sem_o_claude_a_ponte_consegue_seguir(live, monkeypatch):
    """O Claude nao respondeu: pedir "publicar" de novo recomeca a tarefa para sempre?"""
    from interface_web import conferencia as tela

    item, pediu = _short(live), []
    medir_video._guardar(item["video"], medida=dict(BOA))
    monkeypatch.setattr(tela, "rodar_script", lambda *a, **k: pediu.append(1) or type("T", (), {"id": "t"})())
    from nucleo import claude_local

    def falha(*a, **k):
        raise claude_local.ErroClaude("sem o Claude")

    monkeypatch.setattr("qualidade.medidas.folha_de_quadros", lambda v, q, d, c: d)
    for _ in range(3):
        if tela.medir([item]):
            medir_video.conferir([item], {}, falha)
    assert len(pediu) == 1


def test_ponte_nao_alcanca_a_confirmacao_da_tela():
    assert "revisao_confirmar" not in automacao.PERMITIDAS


def test_medir_outra_revisao_do_mesmo_projeto(live, monkeypatch):
    """Um Short esta sendo conferido; abro a revisao do episodio da mesma live: o episodio tambem tem que ser medido."""
    from interface_web import conferencia as tela

    monkeypatch.setattr(tela, "tarefas", lambda: [{"id": "t1", "situacao": "rodando", "modulo": tela.MODULO, "projeto": live.name}])
    pediu = []
    monkeypatch.setattr(tela, "rodar_script", lambda *a, **k: pediu.append(1) or type("T", (), {"id": "t2"})())
    assert tela.medir([_longo(live)]) != "t1" or pediu


# ------------------------------------------------------------------ com o ffmpeg de verdade
def _video(destino, *filtros, som="sine=f=440:d=6", imagem="testsrc2=s=320x180:r=30:d=6"):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", imagem, "-f", "lavfi", "-i", som, *filtros,
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(destino)], check=True)  # fmt: skip


@pytest.mark.lento
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sem ffmpeg")
def test_som_atrasado_dentro_da_faixa(live):
    """O som esta 1 s atrasado, mas as duas faixas comecam no zero: nao pode dizer "juntos"."""
    item = _short(live)
    _video(item["video"], "-af", "adelay=1000:all=1,volume=0.9", "-t", "6")
    medir_video.medir(item)
    assert "Som e imagem juntos" not in _por_texto(item)  # so da para dizer que comecam juntos


@pytest.mark.lento
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sem ffmpeg")
def test_modo_rapido_diz_que_so_olhou_parte(live, monkeypatch):
    """Video longo (limite baixado para o teste): tela preta de 1,5 s entre dois quadros-chave, longe das emendas."""
    from qualidade import medidas

    monkeypatch.setattr(medidas, "RAPIDO_ACIMA_MIN", 0.1)
    item = _longo(live)
    _video(item["video"], "-vf", "drawbox=c=black:t=fill:enable='between(t,11,12.5)'", "-g", "300", "-keyint_min", "300",
           "-sc_threshold", "0", imagem="testsrc2=s=320x180:r=30:d=30", som="sine=f=440:d=30")  # fmt: skip
    medir_video.medir(item)
    g = medir_video.guardado(item["video"])["medida"]
    assert g["rapido"]
    achado = [x for x in conferencia.conferir(item, {})["itens"] if x["texto"].startswith("Sem tela preta")]
    print(g["pretos"], achado)
    assert achado[0]["ok"] is not True


# ------------------------------------------------------------------ serie e retrospectiva
def _serie(live, modo="", com_roteiro=True):
    from publicacao import fila

    p = live.parent / "Serie"
    p.mkdir()
    gravar_json(p / "projeto.json", {"tipo": "melhores_serie", "modo": modo, "duracao": 100,
                                     "fontes": [{"ep": 1, "projeto": live.name}]})  # fmt: skip
    (p / "v.mp4").write_bytes(b"x")
    gravar_json(p / "melhores.json", {"videos": [{"id": "m1", "titulo": "M", "rotulo": "M", "duracao": 60, "arquivo": "v.mp4",
        "momentos": [{"id": "a", "ep": 1, "titulo": "Cavalo", "inicio_video": 0, "fim_video": 55, "trecho": [99.8, 110]}]}]})  # fmt: skip
    item = fila.novo_item("longo", p.name, p / "v.mp4", "Melhores do cavalo", "2099-01-05T18:00:00-03:00")
    item["episodio"] = {"id": "m1", "numero": 1, "total": 1}
    return item


@pytest.mark.parametrize("modo", ["", "retrospectiva"])
def test_serie_sem_roteiro_nao_passa_calada(live, modo):
    """roteiro.json sumiu ou estragou: palavra cortada (que bloqueia) deixa de ser conferida."""
    item = _serie(live, modo)
    _medido(item)
    assert not _aceito(item)


def test_retrospectiva_do_jeito_antigo_nao_vira_zero_por_cento(live, monkeypatch):
    """Projeto "compilacao": os pedacos estao no compilacao.json e todos ja sairam num video longo. O quadro diz 0%, certo."""
    from publicacao import fila

    p = live.parent / "Retro"
    (p / "episodio").mkdir(parents=True)
    gravar_json(p / "projeto.json", {"tipo": "compilacao", "duracao": 100})
    gravar_json(p / "compilacao.json", {"titulo": "R", "clipes": [{"projeto": live.name, "inicio": 100, "fim": 110}]})
    (p / "episodio" / "r.mp4").write_bytes(b"x")
    usos = [{"inicio": 0, "fim": 600, "tipo": "episodio", "video": "outro", "titulo": "Ep"}]
    monkeypatch.setattr(banco_momentos, "publicados", lambda projetos: {live.name: usos})
    item = fila.novo_item("longo", p.name, p / "episodio" / "r.mp4", "Retro", "2099-01-05T18:00:00-03:00")
    r = conferencia.conferir(item, {})
    assert not [x for x in r["itens"] if "0% já saiu" in x["texto"] and x["ok"]]


def test_olhar_do_video_velho_vale_para_o_novo(live, monkeypatch):
    """O arquivo e trocado enquanto o Claude olha; depois a medida do novo entra e tudo parece conferido."""
    item = _short(live)
    _medido(item, olhar=None)

    def responde(texto, validar, pasta):
        (live / "prontos" / "01 - O dragao.mp4").write_bytes(b"video novo, com sangue no comeco")
        return {"videos": [{"id": "V1", **LIMPO}]}

    monkeypatch.setattr("qualidade.medidas.folha_de_quadros", lambda v, q, d, c: d)
    medir_video.olhar([item], {}, responde)
    monkeypatch.setattr("qualidade.medidas.medir", lambda *a, **k: dict(BOA))
    medir_video.medir(item)
    assert medir_video.falta(item, {})


def test_tela_preta_do_proprio_jogo(live):
    """Aos 40 s do episodio (longe de qualquer emenda) o JOGO escurece 0,4 s para carregar. Nao foi a edicao que pos."""
    item = _longo(live)
    _medido(item, duracao=210.0, pretos=[{"inicio": 40.0, "fim": 40.4}])
    assert _aceito(item)


def test_menu_parado_enquanto_o_dono_fala(live):
    """O jogo (tela cheia) fica num menu parado 1,2 s, e ele esta falando na live naquela hora."""
    _transcricao(live, ("o dragao roubou meu cavalo agora mesmo aqui na frente de todo mundo", 88))
    item = _longo(live)
    _medido(item, duracao=210.0, congelados=[{"inicio": 40.0, "fim": 41.2}])  # 40 s do video = 90 s da live
    assert _aceito(item)


def test_ponte_passa_por_cima_sem_mostrar(live, monkeypatch):
    """"publicar" ja com "assim_mesmo": true na primeira chamada: os defeitos nunca foram ditos a ninguem."""
    item = _short(live)
    _medido(item, volume=-30.0)
    paginas._revisoes["r"] = [item]
    foi = []
    monkeypatch.setattr(paginas, "revisar_shorts", lambda p, n: {"id": "r"})
    monkeypatch.setattr("interface_web.envio.modo", lambda: "claude")
    monkeypatch.setattr("publicacao.fila.adicionar", foi.append)
    monkeypatch.setattr(paginas, "publicar", lambda *a: type("T", (), {"id": "t"})())
    monkeypatch.setattr("canal.partes.ao_publicar", lambda it: None)
    try:
        r = automacao.publicar({"p": live.name, "assim_mesmo": True})
    except acoes.Aviso as e:
        r = {"aviso": str(e)}
    assert not foi or "Volume" in str(r)


def test_silencio_e_preto_dentro_da_emenda(live):
    """Entre os dois trechos ha um "cartao" de 3 s. Ali a tela ficou PRETA e muda: o cartao nao saiu."""
    item = _longo(live)
    _medido(item, duracao=210.0, pretos=[{"inicio": 100.0, "fim": 103.0}], silencios=[{"inicio": 100.0, "fim": 103.0}])
    assert not _aceito(item)


# ------------------------------------------------------------------ depois dos consertos
def test_assim_mesmo_so_vale_para_o_que_foi_mostrado_e_a_ponte_diz_o_que_passou(live, monkeypatch):
    item = _short(live)
    _medido(item, volume=-30.0)
    paginas._revisoes["r"] = [item]
    monkeypatch.setattr("interface_web.embalagem.que_param", lambda itens: [])
    monkeypatch.setattr("publicacao.fila.adicionar", lambda itens: None)
    monkeypatch.setattr(paginas, "publicar", lambda *a: type("T", (), {"id": "t"})())
    monkeypatch.setattr("canal.partes.ao_publicar", lambda it: None)
    assert paginas.confirmar_revisao("r", {}, assim_mesmo=True)["perguntar"]  # ninguem tinha visto
    r = paginas.confirmar_revisao("r", {}, assim_mesmo=True)
    assert r["tarefa"] == "t" and "Volume" in r["assim_mesmo"][0]


def test_idades_e_o_que_so_parece_idade():
    ditas = conferencia.idades_ditas
    assert ditas("Tenho 15 anos de idade") == [15] and ditas("meu primo tem doze anos") == [12] and ditas("tô com 13 anos") == [13]
    for frase in ("esse jogo tem 15 anos", "o canal fez 10 anos", "ele tem 40 anos", "tenho 10 anos jogando isso", "tem 5 anos que eu jogo"):
        assert ditas(frase) == [], frase


def test_tela_preta_comprida_ou_perto_da_emenda_continua_parando(live):
    item = _longo(live)
    for preto in ({"inicio": 40.0, "fim": 44.0}, {"inicio": 104.0, "fim": 104.4}, {"inicio": 0.0, "fim": 0.5}):
        _medido(item, duracao=210.0, pretos=[preto])
        assert not _aceito(item), preto


def test_o_motivo_de_antes_e_so_uma_dica(live, monkeypatch):
    item = _short(live)
    _medido(item)
    monkeypatch.setattr(conferencia, "motivo_de_antes", lambda it: "a frase da semana passada")
    paginas._revisoes["r"] = [item]
    v = acoes.executar("conferir_ver", {"id": "r", "item": item["id"]})
    assert v["motivo"] == "" and v["motivo_de_antes"] == "a frase da semana passada"
