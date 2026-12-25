# Testes da Fase 0 do Plano Qualidade (app/qualidade/): medir e julgar um video, comparar a versao anterior com a nova
# sem mexer em nada do dono, o teste cego e o kit ouro. Os rapidos nao usam ffmpeg nem internet; os lentos (-m lento)
# plantam defeitos num video de verdade, comparam a 1.20.0 com esta copia e apertam os botoes da tela no navegador.
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from base64 import b64decode
from pathlib import Path

import pytest
from conftest import RAIZ

from qualidade import comparar, kit_ouro, medidas

LADO = RAIZ / "app" / "qualidade" / "lado.py"


def _gravar(arq: Path, dados):
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def _retrato(pasta: Path) -> dict:
    """{caminho: (conteudo, data)} de tudo o que tem na pasta: se algo mudar, aparece."""
    return {str(a.relative_to(pasta)): (hashlib.md5(a.read_bytes()).hexdigest(), a.stat().st_mtime_ns)
            for a in sorted(pasta.rglob("*")) if a.is_file()}  # fmt: skip


# ------------------------------------------------------------------ medir e julgar (sem ffmpeg)
def _medida(**mudou) -> dict:
    return {"tem_imagem": True, "tem_som": True, "volume": -14.0, "pico": -1.5, "comeco_som_ms": 0.0, "fim_som_ms": 0.0,
            "pretos": [], "congelados": [], "silencios": [], "claroes": {"por_segundo": 1, "total": 3, "trechos": []},
            "fps_constante": True, "quadros_irregulares": 0, "duracao": 50.0, **mudou}  # fmt: skip


def _ids(medida, tipo="short", esperados=()):
    return [(p["id"], p["gravidade"]) for p in medidas.julgar(medida, tipo, esperados, medidas.limites_de(tipo, {}))]


def test_video_no_padrao_nao_tem_problema():
    assert _ids(_medida()) == []
    assert _ids(_medida(volume=-15.0, pico=-1.0, comeco_som_ms=40.0, duracao=60.4)) == []  # bem no limite


@pytest.mark.parametrize("mudou, esperado", [
    ({"volume": -15.2}, ("volume", "bloqueia")),
    ({"volume": -12.8}, ("volume", "bloqueia")),
    ({"pico": -0.5}, ("pico", "bloqueia")),
    ({"comeco_som_ms": 78.0}, ("sincronia", "bloqueia")),
    ({"comeco_som_ms": -60.0}, ("sincronia", "bloqueia")),
    ({"fim_som_ms": -400.0}, ("fim_som", "avisa")),
    ({"pretos": [{"inicio": 5, "fim": 5.5}]}, ("preto", "bloqueia")),
    ({"congelados": [{"inicio": 5, "fim": 7.5}]}, ("congelado", "bloqueia")),
    ({"claroes": {"por_segundo": 2, "total": 2, "trechos": []}}, ("clarao", "bloqueia")),
    ({"silencios": [{"inicio": 5, "fim": 9}]}, ("silencio", "avisa")),
    ({"duracao": 61.0}, ("duracao", "avisa")),
    ({"tem_som": False}, ("sem_som", "bloqueia")),
])  # fmt: skip
def test_julgar_acha_cada_defeito(mudou, esperado):
    assert _ids(_medida(**mudou)) == [esperado]


def test_som_que_acaba_um_pouco_antes_nao_e_alarme():
    """Medido na 1.20.0: o Short com musica acaba o som 0,12 s antes e esta em sincronia. Nao pode bloquear."""
    assert _ids(_medida(fim_som_ms=-139.0)) == []


def test_parado_de_proposito_nao_vira_alarme():
    cartela = {"congelados": [{"inicio": 10.0, "fim": 12.0}], "pretos": [{"inicio": 20.0, "fim": 20.4}]}
    esperados = [{"inicio": 10.0, "fim": 12.0, "motivo": "cartela"},
                 {"inicio": 19.9, "fim": 20.5, "tipo": "preto", "motivo": "emenda"}]  # fmt: skip
    assert _ids(_medida(**cartela), esperados=esperados) == []
    assert _ids(_medida(**cartela)) == [("preto", "bloqueia"), ("congelado", "bloqueia")]
    assert (
        _ids(_medida(congelados=[{"inicio": 19.9, "fim": 22.0}]), esperados=esperados[1:]) != []
    )  # so vale para preto


def test_limites_mudam_no_config():
    cfg = {"qualidade": {"lufs_alvo": -16, "short": {"duracao_max_s": 90}, "gravidade": {"volume": "avisa"}}}
    achados = medidas.julgar(_medida(duracao=80.0), "short", limites=medidas.limites_de("short", cfg))
    assert [(p["id"], p["gravidade"]) for p in achados] == [("volume", "avisa")]


def test_olho_acha_preto_congelado_e_clarao():
    np = pytest.importorskip("numpy")
    olho, sorte = medidas.Olho(30.0, 0.0), np.random.default_rng(1)
    quadros = sorte.integers(40, 200, (150, 36, 64), dtype=np.uint8)  # 5 s de imagem que se mexe
    quadros[30:45] = 16  # preto em 1,0 a 1,5 s
    quadros[60:105] = quadros[60]  # congelado em 2,0 a 3,5 s
    for k in range(0, 150, 50):  # em pedacos, como vem do ffmpeg
        olho.ver(quadros[k : k + 50])
    r = olho.resultado()
    assert [(t["inicio"], t["fim"]) for t in r["pretos"]] == [(1.0, 1.5)]
    assert (2.0, 3.5) in [(round(t["inicio"], 1), round(t["fim"], 1)) for t in r["congelados"]]
    olho = medidas.Olho(30.0, 0.0)
    pisca = np.full((90, 36, 64), 30, dtype=np.uint8)
    for k in (30, 38, 46):  # 3 relampagos de 2 quadros no segundo 1
        pisca[k : k + 2] = 235
    olho.ver(pisca)
    assert olho.resultado()["claroes"]["por_segundo"] == 3


# ------------------------------------------------------------------ comparar: isolamento
@pytest.fixture
def dono(tmp_path, monkeypatch):
    """Um PC de mentira com um projeto pronto, a config do dono e uma serie. Devolve {"trabalho", "dados"}."""
    from nucleo import comum

    trabalho, dados = tmp_path / "trabalho", tmp_path / "dados"
    live = trabalho / "shorts" / "Minha live"
    video = tmp_path / "fora" / "Minha live.mp4"
    video.parent.mkdir()
    video.write_bytes(b"video original")
    _gravar(live / "projeto.json", {"video": str(video), "duracao": 600})
    _gravar(live / "cortes.json", {"versao": 4, "correcoes": {}, "cortes": [
        {"inicio": 60 * k, "fim": 60 * k + 30, "titulo": f"Corte {k}", "nota": nota}
        for k, nota in ((1, 5), (2, 9), (3, 7))]})  # fmt: skip
    _gravar(live / "edicao.json", {"versao": 3, "remover": []})
    _gravar(live / "analise" / "sinais.json", {"x": 1})
    (live / "transcricao_para_claude.txt").write_text("fala", encoding="utf-8")
    (live / "prontos").mkdir()
    (live / "prontos" / "01 - Corte 1.mp4").write_bytes(b"short pronto")
    serie = trabalho / "shorts" / "Bully - melhores momentos"
    _gravar(serie / "projeto.json", {"tipo": "melhores_serie", "pasta_playlist": str(video.parent),
                                     "fontes": [{"arquivo": video.name, "projeto": "Ep 1"}]})  # fmt: skip
    _gravar(serie / "roteiro.json", {})
    _gravar(serie / "melhores.json", {"videos": []})
    _gravar(trabalho / "shorts" / "Ep 1" / "transcricao.json", {"segmentos": []})
    _gravar(dados / "configuracoes" / "config.json", {"volume_musica": 0.1})
    for nome, valor in (("DADOS_APP", dados), ("PASTA_CANAL", trabalho), ("PASTA_SHORTS", trabalho / "shorts")):
        monkeypatch.setattr(comum, nome, valor)
    return {"trabalho": trabalho, "dados": dados, "live": live, "serie": serie, "video": video}


def test_o_que_da_para_comparar(dono):
    assert comparar.materiais_do_projeto(dono["live"]) == ["shorts", "episodio"]
    assert comparar.materiais_do_projeto(dono["serie"]) == ["serie"]
    pedido = comparar.montar_pedido("Minha live", so=["shorts"], antes="v1.20.0")
    assert pedido["trabalhos"] == {"shorts": "Minha live"}
    assert comparar.montar_pedido(serie="Bully", antes="v1.20.0")["trabalhos"] == {"serie": "Bully - melhores momentos"}
    dono["video"].unlink()
    with pytest.raises(RuntimeError, match="não está mais no PC"):
        comparar.montar_pedido("Minha live", antes="v1.20.0")
    for ruim in ("../fora", "nao existe"):
        with pytest.raises(RuntimeError, match="Não achei"):
            comparar.montar_pedido(ruim, antes="v1.20.0")


def test_cada_lado_tem_a_sua_copia_e_o_original_nao_muda(dono, tmp_path):
    antes = _retrato(dono["trabalho"])
    raiz = tmp_path / "resultado" / "antes"
    comparar.preparar_lado(raiz, dono["dados"], dono["trabalho"], ["Bully - melhores momentos", "Minha live"], 2)
    copia = raiz / "_t" / "shorts"
    assert {str(a.relative_to(copia)).replace("\\", "/") for a in copia.rglob("*") if a.is_file()} == {
        "Minha live/projeto.json", "Minha live/cortes.json", "Minha live/edicao.json", "Minha live/analise/sinais.json",
        "Minha live/transcricao_para_claude.txt", "Bully - melhores momentos/projeto.json",
        "Bully - melhores momentos/roteiro.json", "Ep 1/transcricao.json"}  # fmt: skip
    # so os 2 de maior nota, sem mudar os numeros dos Shorts; e so na copia
    cortes = json.loads((copia / "Minha live" / "cortes.json").read_text(encoding="utf-8"))["cortes"]
    assert [bool(c.get("descartado")) for c in cortes] == [True, False, False]
    ajustes = json.loads((raiz / "_pc" / comparar.NOME_DADOS / "ajustes.json").read_text(encoding="utf-8"))
    assert Path(ajustes["pasta_trabalho"]) == raiz / "_t"
    assert (raiz / "_pc" / comparar.NOME_DADOS / "configuracoes" / "config.json").exists()
    assert _retrato(dono["trabalho"]) == antes


def test_comando_dos_dois_lados(tmp_path):
    comandos = {}
    for lado, codigo in (("antes", tmp_path / "versoes" / "v1.20.0" / "app"), ("depois", RAIZ / "app")):
        cmd, env = comparar.comando_do_lado(tmp_path / lado, codigo, ["shorts.gerar_shorts", tmp_path / lado / "p"])
        assert cmd[:3] == [sys.executable, str(LADO), str(codigo)]  # o mesmo Python, cada um com o seu codigo
        assert Path(env["LOCALAPPDATA"]) == tmp_path / lado / "_pc"
        comandos[lado] = cmd
    assert comandos["antes"][3] == comandos["depois"][3] == "shorts.gerar_shorts"


def test_lado_roda_de_verdade_so_com_as_pastas_dele(tmp_path):
    """Roda o codigo desta copia como um lado: ele so enxerga a pasta de trabalho e os dados da comparacao."""
    _gravar(tmp_path / "_pc" / comparar.NOME_DADOS / "ajustes.json", {"pasta_trabalho": str(tmp_path / "_t")})
    _gravar(
        tmp_path / "_t" / "configuracoes" / "kit_ouro.json",
        {"itens": [{"id": str(k), "valor": "bom"} for k in range(3)]},
    )
    r = comparar.rodar_lado(tmp_path, RAIZ / "app", ["qualidade.kit_ouro"])
    assert r["erro"] == ""
    assert "3 bons e 0 ruins" in (tmp_path / "registro.txt").read_text(encoding="utf-8")
    for falta in ("modulo.que.nao.existe", "qualidade.fase_futura"):  # a versao antiga nao tem o que a nova tem
        r = comparar.rodar_lado(tmp_path, RAIZ / "app", [falta])
        assert r["erro"] == "Esta versão do Studio ainda não tem essa função."


def test_lado_para_junto_com_quem_chamou(tmp_path):
    """Fechou o Studio ou apertou Parar: o passo que estava rodando nao fica solto no PC."""
    codigo = tmp_path / "app"
    (codigo / "nucleo").mkdir(parents=True)
    (codigo / "nucleo" / "comum.py").write_text("from pathlib import Path\nDADOS_APP = Path('.')\n", encoding="utf-8")
    (codigo / "dorme.py").write_text("import time\nprint('comecou', flush=True)\ntime.sleep(60)\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "QUALIDADE_DADOS"}
    p = subprocess.Popen([sys.executable, str(LADO), str(codigo), "dorme"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         env=env, start_new_session=os.name != "nt")  # fmt: skip
    while b"comecou" not in p.stdout.readline():
        pass
    assert p.poll() is None
    p.stdin.close()
    p.wait(20)
    p.stdout.close()


def test_codigo_da_versao_anterior(tmp_path, monkeypatch):
    zipado = tmp_path / "v.zip"
    with zipfile.ZipFile(zipado, "w") as z:
        for nome in ("app/nucleo/comum.py", "musicas/geral/a.mp3", "build/instalador.ps1", "app/../../fora.txt"):
            z.writestr(f"famosozora-studio-1.20.0/{nome}", "x")
    comparar.extrair_codigo(zipado, tmp_path / "fora" / "destino")
    achados = {
        str(a.relative_to(tmp_path / "fora")).replace("\\", "/") for a in (tmp_path / "fora").rglob("*") if a.is_file()
    }
    assert achados == {"destino/app/nucleo/comum.py", "destino/musicas/geral/a.mp3"}
    with pytest.raises(RuntimeError, match="Não entendi a versão"):
        comparar.codigo_da_versao("../v1")
    monkeypatch.setattr(comparar, "_tem_tag", lambda tag: False)
    monkeypatch.setattr(comparar, "VERSAO", "1.20.0")
    assert comparar.versao_anterior() == "v1.19.4"  # a maior do CHANGELOG abaixo da atual


# ------------------------------------------------------------------ comparar: retomada, erros, pagina e teste cego
def _item(chave, conteudo_do_lado, trecho=(0, 30), nota=5):
    return {"chave": chave, "titulo": f"Corte {chave}", "arquivo": f"shorts-{chave}.mp4", "folha": f"shorts-{chave}.jpg",
            "trecho": list(trecho), "nota": nota, "cortes": [1.0], "efeitos": [], "marcas": [], "esperados": [],
            "extras": {}, "medida": _medida(), "problemas": [], "conteudo": conteudo_do_lado}  # fmt: skip


@pytest.fixture
def sem_ffmpeg(dono, monkeypatch):
    """Troca o que e pesado: "gerar" so anota, "medir" inventa os videos (o par 02 sai igual dos dois lados)."""
    feitos = []

    def rodar_lado(raiz, codigo, args, avancar=None):
        feitos.append((raiz.name, args[0]))
        if args[0] == "--contar":
            _gravar(args[3], ["01", "02"])
        return {"erro": "", "segundos": 12.0}

    def medir_lado(raiz, material, itens, avancar=None):
        out = [_item(c, raiz.name if c == "01" else "igual") for c in itens]
        for i in out:
            (raiz / i["arquivo"]).write_bytes(i["conteudo"].encode())
        return out

    monkeypatch.setattr(comparar, "codigo_da_versao", lambda tag: Path("codigo") / tag)
    monkeypatch.setattr(comparar, "rodar_lado", rodar_lado)
    monkeypatch.setattr(comparar, "medir_lado", medir_lado)
    monkeypatch.setattr("nucleo.limpeza.mandar_para_lixeira", lambda caminhos: True)
    return feitos


def _dados_da_pagina(pagina: Path) -> dict:
    return json.loads(re.search(r'type="application/json">(.*?)</script>', pagina.read_text(encoding="utf-8"), re.S)[1])


def test_para_no_meio_e_continua_de_onde_parou(sem_ffmpeg, dono, monkeypatch):
    antes = _retrato(dono["trabalho"] / "shorts")
    pedido = comparar.montar_pedido("Minha live", so=["shorts"], antes="v1.20.0")
    certo, falhou = comparar.rodar_lado, []

    def fecha_no_meio(raiz, codigo, args, avancar=None):
        if raiz.name == "depois" and not falhou:
            falhou.append(1)
            raise KeyboardInterrupt
        return certo(raiz, codigo, args, avancar)

    monkeypatch.setattr(comparar, "rodar_lado", fecha_no_meio)
    with pytest.raises(KeyboardInterrupt):
        comparar.comparar(pedido)
    pagina = comparar.comparar(pedido)
    assert [x for x in sem_ffmpeg if x[1] == "shorts.gerar_shorts"] == [("antes", "shorts.gerar_shorts"),
                                                                        ("depois", "shorts.gerar_shorts")]  # fmt: skip
    assert len(list((dono["trabalho"] / "qualidade").iterdir())) == 1  # continuou na mesma pasta
    numeros = json.loads((pagina.parent / "numeros.json").read_text(encoding="utf-8"))
    # o lado que parou no meio nao tem tempo para comparar: melhor dizer isso do que mostrar um tempo menor
    assert numeros["materiais"][0]["tempo"] == {"antes": "12 s", "depois": "não medido"}
    assert _retrato(dono["trabalho"] / "shorts") == antes
    time.sleep(1.1)  # o nome da pasta tem os segundos
    assert comparar.comparar(pedido).parent != pagina.parent  # a que terminou nao e continuada: comeca outra


def test_erro_de_um_lado_aparece_e_o_resto_segue(sem_ffmpeg, dono, monkeypatch):
    certo = comparar.rodar_lado

    def falha(raiz, codigo, args, avancar=None):
        if raiz.name == "antes" and args[0] in ("shorts.gerar_shorts", "--contar"):
            return {"erro": "o ffmpeg falhou", "segundos": 1.0}
        return certo(raiz, codigo, args, avancar)

    monkeypatch.setattr(comparar, "rodar_lado", falha)
    pagina = comparar.comparar(comparar.montar_pedido("Minha live", so=["shorts"], antes="v1.20.0"))
    aberto = json.loads(b64decode(_dados_da_pagina(pagina)["resto"]))["materiais"][0]
    assert "o ffmpeg falhou" in aberto["erros"]["antes"] and aberto["erros"]["depois"] == ""
    assert [bool(p["antes"]) for p in aberto["pares"]] == [False, False] and all(p["depois"] for p in aberto["pares"])
    assert aberto["tempo"] == {"antes": "deu erro", "depois": "12 s"}
    assert _dados_da_pagina(pagina)["cego"] == [] and _dados_da_pagina(pagina)["iguais"] is False


def test_so_diz_que_saiu_igual_quando_saiu_mesmo(sem_ffmpeg, dono, monkeypatch):
    certo = comparar.medir_lado
    monkeypatch.setattr(comparar, "medir_lado", lambda raiz, m, itens, *a: certo(raiz, m, ["02"]))
    pagina = comparar.comparar(comparar.montar_pedido("Minha live", so=["shorts"], antes="v1.20.0"))
    assert _dados_da_pagina(pagina)["cego"] == [] and _dados_da_pagina(pagina)["iguais"] is True


def test_teste_cego_nao_entrega_quem_e_quem(sem_ffmpeg, dono):
    pagina = comparar.comparar(comparar.montar_pedido("Minha live", so=["shorts"], antes="v1.20.0"))
    dados = _dados_da_pagina(pagina)
    assert len(dados["cego"]) == 1  # o par que saiu igual nao entra: nao tem o que escolher
    par = dados["cego"][0]
    assert re.fullmatch(r"[0-9a-f]{12}\.mp4", par["a"]) and re.fullmatch(r"[0-9a-f]{12}\.mp4", par["b"])
    assert set(par) == {"id", "material", "titulo", "a", "b"}  # sem duracao, sem titulo do corte, sem quem e o novo
    visivel = json.dumps({k: v for k, v in dados.items() if k != "resto"}, ensure_ascii=False).lower()
    assert not re.search(r"antes|depois|novo|anterior|1\.20|corte", visivel.replace(dados["id"], ""))
    # a pagina sabe quem e quem (para o resultado), e os arquivos do teste cego sao mesmo os dois videos
    aberto = json.loads(b64decode(dados["resto"]))["materiais"][0]["pares"]
    novo = next(p["novo"] for p in aberto if p.get("novo"))
    assert (pagina.parent / "cego" / par[novo]).read_bytes() == b"depois"
    assert (pagina.parent / "cego" / par["b" if novo == "a" else "a"]).read_bytes() == b"antes"
    # montar a pagina de novo nao sorteia outra vez
    comparar.montar_pagina(pagina.parent, json.loads((pagina.parent / "estado.json").read_text(encoding="utf-8")))
    assert _dados_da_pagina(pagina) == dados


def test_o_sorteio_nao_poe_o_novo_sempre_no_mesmo_lugar(sem_ffmpeg, dono, monkeypatch):
    sorteados = iter("abba")
    monkeypatch.setattr(comparar.secrets, "choice", lambda letras: next(sorteados))
    monkeypatch.setattr(comparar, "medir_lado", lambda raiz, *a: [
        (raiz / f"shorts-{c}.mp4").write_bytes((raiz.name + c).encode()) and _item(c, "") for c in ("01", "02", "03", "04")])  # fmt: skip
    pagina = comparar.comparar(comparar.montar_pedido("Minha live", so=["shorts"], antes="v1.20.0"))
    pares = json.loads(b64decode(_dados_da_pagina(pagina)["resto"]))["materiais"][0]["pares"]
    assert [p["novo"] for p in pares] == ["a", "b", "b", "a"]


def test_pares_quando_o_claude_escolhe_de_novo():
    antes = [_item("01", "", (100, 130), 9), _item("02", "", (500, 540), 6), _item("03", "", (900, 930), 8)]
    depois = [_item("01", "", (505, 535), 9), _item("02", "", (2000, 2030), 7), _item("03", "", (3000, 3020), 10)]
    pares = comparar.formar_pares(antes, depois, por_trecho=True)
    assert [(a and a["trecho"][0], d and d["trecho"][0]) for a, d in pares] == [(500, 505), (100, 3000), (900, 2000)]
    pares = comparar.formar_pares(antes[:1], depois[:2], por_trecho=False)
    assert [(bool(a), bool(d)) for a, d in pares] == [(True, True), (False, True)]


def test_folha_nunca_passa_do_limite():
    item = {"cortes": [float(k) for k in range(1, 400)], "efeitos": [10.5], "marcas": [(399.0, "final")]}
    quadros = comparar.tempos_da_folha(item, 400.0)
    assert len(quadros) <= comparar.QUADROS_FOLHA + 1
    assert quadros[-1][0] > 300  # do comeco ao fim, nao so os primeiros
    assert len(comparar.tempos_da_folha({"cortes": [], "efeitos": [], "marcas": []}, 40.0)) == 9


# ------------------------------------------------------------------ kit ouro
@pytest.fixture
def kit(tmp_path, monkeypatch):
    """Dois projetos com Shorts prontos (videos de mentira) e um kit vazio."""
    shorts = tmp_path / "shorts"
    monkeypatch.setattr(kit_ouro, "PASTA_SHORTS", shorts)
    monkeypatch.setattr(kit_ouro, "ARQUIVO", tmp_path / "configuracoes" / "kit_ouro.json")
    for projeto, quantos, nota in (("Live A", 3, 9), ("Live B", 2, 4)):
        p = shorts / projeto
        _gravar(p / "projeto.json", {"video": f"{projeto}.mp4"})
        _gravar(p / "cortes.json", {"versao": 3, "correcoes": {}, "cortes": [
            {"inicio": 100 * n, "fim": 100 * n + 30, "titulo": f"Corte {n}", "nota": nota} for n in range(1, quantos + 1)]})  # fmt: skip
        _gravar(p / "prontos" / "publicacao.json", {"shorts": [
            {"n": n, "arquivo": f"{n:02d} - Corte {n}.mp4", "duracao": 33.5} for n in range(1, quantos + 1)]})  # fmt: skip
        for n in range(1, quantos + 1):
            (p / "prontos" / f"{n:02d} - Corte {n}.mp4").write_bytes(b"x")
            _gravar(p / "legendas" / f"{n:02d}_original.json", {
                "n": n, "inicio": 100 * n, "fim": 100 * n + 30, "palavras": [{"p": "que", "i": 0, "f": 1}, {"p": "susto"}]})  # fmt: skip
    return shorts


def test_kit_marca_desfaz_e_guarda_de_onde_veio(kit):
    fila = kit_ouro.candidatos()
    assert len(fila) == 5
    assert len({s["projeto"] for s in fila[:2]}) == 2  # um de cada live por vez
    assert not any("nota" in s for s in fila)  # quem marca nao ve a nota do Claude
    a = next(s for s in fila if s["projeto"] == "Live A" and s["numero"] == 2)
    kit_ouro.marcar(a["id"], "bom", "  o susto prende  ")
    guardado = json.loads(kit_ouro.ARQUIVO.read_text(encoding="utf-8"))["itens"][0]
    assert {k: guardado[k] for k in ("projeto", "numero", "inicio", "fim", "texto", "porque", "valor")} == {
        "projeto": "Live A", "numero": 2, "inicio": 200, "fim": 230, "texto": "que susto", "porque": "o susto prende",
        "valor": "bom"}  # fmt: skip
    assert guardado["corte"]["nota"] == 9 and guardado["video_original"] == "Live A.mp4"
    b = kit_ouro.candidatos()[0]
    kit_ouro.marcar(b["id"], "pulado")
    assert kit_ouro.candidatos()[-1]["id"] == b["id"]  # o pulado volta no fim da fila
    assert kit_ouro.resumo() == {"bons": 1, "ruins": 0, "meta": 20, "completo": False}
    assert kit_ouro.desfazer()["id"] == b["id"] and kit_ouro.desfazer()["id"] == a["id"]
    assert kit_ouro.desfazer() is None and kit_ouro.marcados() == []


def test_kit_vale_mesmo_com_o_video_apagado_e_nao_grava_por_cima_de_arquivo_com_erro(kit):
    s = kit_ouro.candidatos()[0]
    kit_ouro.marcar(s["id"], "ruim", "demora")
    Path(s["video"]).unlink()
    assert kit_ouro.marcados()[0]["corte"] and len(kit_ouro.candidatos()) == 4
    kit_ouro.ARQUIVO.write_text("{pela metade", encoding="utf-8")
    with pytest.raises(RuntimeError, match="está com erro"):
        kit_ouro.marcar(kit_ouro.candidatos()[0]["id"], "bom")
    assert kit_ouro.ARQUIVO.read_text(encoding="utf-8") == "{pela metade"


def test_kit_nao_usa_o_corte_de_outro_short(kit):
    """O Claude escolheu cortes novos depois de gerar: o cortes.json ja nao e o do video que o dono esta vendo."""
    _gravar(kit / "Live A" / "cortes.json", {"versao": 3, "correcoes": {}, "cortes": [
        {"inicio": 900, "fim": 930, "titulo": "Outro", "nota": 1}] * 3})  # fmt: skip
    s = next(s for s in kit_ouro.candidatos() if s["projeto"] == "Live A")
    item = kit_ouro.marcar(s["id"], "bom")
    assert item["corte"] == {} and item["inicio"] == s["inicio"] < 900


def test_auc_e_linha_de_corte():
    assert kit_ouro.auc([80, 90], [10, 20]) == 1 and kit_ouro.auc([10, 20], [80, 90]) == 0
    assert kit_ouro.auc([50, 50], [50, 50, 50]) == 0.5
    assert kit_ouro.auc([90, 60, 40], [50, 40]) == pytest.approx(4.5 / 6)  # contado a mao: 4 vitorias e 1 empate em 6
    assert kit_ouro.melhor_linha([80, 90, 70], [10, 20, 75]) == (70, pytest.approx(5 / 6))
    assert 0.1 < kit_ouro.margem_da_auc(0.75, 20, 20) < 0.2  # com 20 e 20 a conta ainda balanca uns 0,15
    assert kit_ouro.margem_da_auc(0.75, 200, 200) < 0.06


def test_conferir_a_nota_antiga_e_uma_nota_nova(kit):
    for s in kit_ouro.candidatos():
        kit_ouro.marcar(s["id"], "bom" if s["projeto"] == "Live A" else "ruim", "porque sim")
    r = kit_ouro.conferir()
    assert (r["bons"], r["ruins"], r["auc"], r["linha"], r["errados"]) == (3, 2, 1.0, 90, [])
    r = kit_ouro.conferir(lambda corte: 100 - corte["nota"] * 10)  # nota ao contrario
    assert r["auc"] == 0 and len(r["errados"]) >= 2
    texto = kit_ouro.texto_da_conferencia(kit_ouro.conferir(lambda c: None if c["projeto"] == "Live B" else 50))
    assert "2 sem nota ficaram de fora" in texto and "Falta marcar" in texto
    assert kit_ouro._contagem(1, 0) == "1 bom e 0 ruins" and kit_ouro._contagem(12, 1) == "12 bons e 1 ruim"


# ------------------------------------------------------------------ as acoes da tela
def test_acoes_da_tela(kit, dono, monkeypatch):
    from interface_web import acoes, qualidade

    r = acoes.executar("kit_abrir", {})
    assert r["ok"] and len(r["fila"]) == 5
    r = acoes.executar("kit_marcar", {"id": r["fila"][0]["id"], "valor": "bom", "porque": "bom demais"})
    assert r["resumo"]["bons"] == 1
    assert "aviso" in acoes.executar("kit_marcar", {"id": "nao existe", "valor": "bom"})
    assert acoes.executar("kit_desfazer", {})["item"]["porque"] == "bom demais"

    chamado = []
    monkeypatch.setattr(qualidade, "PASTA_SHORTS", dono["trabalho"] / "shorts")
    monkeypatch.setattr(qualidade, "rodar_script", lambda *a: chamado.append(a) or type("T", (), {"id": "t1"}))
    nomes = {p["nome"]: p["materiais"] for p in acoes.executar("qualidade_opcoes", {})["projetos"]}
    assert nomes == {"Minha live": ["shorts", "episodio"], "Bully - melhores momentos": ["serie"]}
    r = acoes.executar("qualidade_comparar", {"projeto": "Minha live", "materiais": ["shorts"], "shorts": 6})
    assert r["tarefa"] == "t1"
    assert chamado == [("qualidade.comparar", "--projeto", "Minha live", "--so", "shorts", "--shorts", 6)]
    assert "aviso" in acoes.executar("qualidade_comparar", {"projeto": "Minha live", "materiais": []})


def test_sem_a_pasta_qualidade_os_outros_botoes_seguem_funcionando(monkeypatch):
    """O instalador copia pasta por pasta: se a qualidade\\ ficar de fora, so os botoes dela podem falhar."""
    import interface_web
    from interface_web import acoes

    for nome in [n for n in sys.modules if n.split(".")[0] == "qualidade"]:
        monkeypatch.setitem(sys.modules, nome, None)  # None = o import falha, como se a pasta nao existisse
    monkeypatch.delitem(sys.modules, "interface_web.qualidade", raising=False)
    monkeypatch.delattr(interface_web, "qualidade", raising=False)
    monkeypatch.setattr(acoes, "copiar", lambda texto: texto == "oi")
    assert acoes.executar("copiar", {"texto": "oi"}) == {"ok": True}
    with pytest.raises(ImportError):
        acoes.executar("kit_abrir", {})


# ------------------------------------------------------------------ lentos (ffmpeg de verdade)
def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


@pytest.fixture(scope="module")
def videos(tmp_path_factory):
    """Um video limpo de 20 s e o mesmo com defeitos plantados em lugares conhecidos."""
    pasta = tmp_path_factory.mktemp("medidas")
    limpo, ruim = pasta / "limpo.mp4", pasta / "ruim.mp4"
    comum = ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-b:a", "192k"]
    _ffmpeg("-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=20", "-f", "lavfi", "-i",
            "anoisesrc=c=pink:r=48000:d=20:seed=1", "-af", "loudnorm=I=-14:TP=-1.5", "-ar", "48000", *comum, limpo)  # fmt: skip
    # preto em 5 a 5,5 s; congelado em 8 a 10 s; 6 relampagos por segundo em 13 a 15 s
    defeitos = ("[0:v]drawbox=c=black:t=fill:enable='gte(t,5)*lt(t,5.5)',split=3[x][y][z];[x]trim=0:8[a];"
                "[y]trim=8:8.034,loop=59:1,setpts=N/30/TB[b];[z]trim=10,setpts=PTS-STARTPTS[c];"
                "[a][b][c]concat=n=3:v=1:a=0,fps=30,drawbox=c=white:t=fill:enable='gte(t,13)*lt(t,15)*lt(mod(t,1/6),0.05)'[v]")  # fmt: skip
    _ffmpeg("-i", limpo, "-itsoffset", "0.1", "-i", limpo, "-filter_complex", defeitos, "-map", "[v]", "-map", "1:a",
            "-af", "volume=-8dB", *comum, ruim)  # fmt: skip
    return limpo, ruim


@pytest.mark.lento
def test_medir_acha_os_defeitos_plantados_e_nao_inventa(videos):
    limpo, ruim = videos
    m = medidas.medir(limpo)
    assert medidas.julgar(m, "short") == []
    assert m["duracao"] == pytest.approx(20, abs=0.1) and m["fps"] == 30 and m["fps_constante"]
    for rapido in (False, True):  # no modo rapido, olhando em volta das emendas
        m = medidas.medir(ruim, rapido=rapido, emendas=(5.2, 9.0, 14.0))
        assert {p["id"] for p in medidas.julgar(m, "short")} == {"volume", "sincronia", "preto", "congelado", "clarao"}
        assert m["comeco_som_ms"] == pytest.approx(100, abs=30)
        assert m["pretos"][0]["inicio"] == pytest.approx(5, abs=0.1)
        assert any(t["inicio"] == pytest.approx(8, abs=0.1) and t["fim"] >= 9.9 for t in m["congelados"])
        assert m["claroes"]["por_segundo"] >= 5


@pytest.mark.lento
def test_amostra_de_ponta_a_ponta(tmp_path):
    """O comando do dono, com os videos de mentira: a 1.20.0 e esta copia, isoladas; a pasta dele nao muda."""
    trabalho = tmp_path / "trabalho"
    _gravar(tmp_path / "pc" / comparar.NOME_DADOS / "ajustes.json", {"pasta_trabalho": str(trabalho)})
    _gravar(trabalho / "shorts" / "Projeto do dono" / "projeto.json", {"video": "x.mp4"})
    antes = _retrato(trabalho)
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path / "pc"), PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-m", "qualidade.comparar", "--amostra", "--antes", "v1.20.0", "--so",
                        "shorts,episodio", "--nao-abrir"], cwd=RAIZ / "app", env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=900)  # fmt: skip
    assert r.returncode == 0 and "PRONTO!" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]
    resultado = next((trabalho / "qualidade").iterdir())
    numeros = json.loads((resultado / "numeros.json").read_text(encoding="utf-8"))
    assert [m["erros"] for m in numeros["materiais"]] == [{"antes": "", "depois": ""}] * 2
    pares = [p for m in numeros["materiais"] for p in m["pares"]]
    assert len(pares) == 3
    for p in pares:
        for lado in ("antes", "depois"):
            assert (resultado / lado / p[lado]["arquivo"]).stat().st_size > 50_000
            assert (resultado / lado / p[lado]["folha"]).stat().st_size > 5_000
    assert {k: v for k, v in _retrato(trabalho).items() if not k.startswith("qualidade")} == antes


@pytest.fixture
def navegador():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        chromium = Path("/opt/pw-browsers/chromium")
        opcoes = {"executable_path": str(chromium)} if chromium.exists() else {"channel": "msedge"}
        b = p.chromium.launch(**opcoes)
        yield b
        b.close()


@pytest.mark.lento
def test_tela_do_kit_ouro_no_navegador(kit, navegador):
    from interface_web import servidor

    s = servidor.iniciar()
    try:
        pagina = navegador.new_page(viewport={"width": 1366, "height": 768})
        erros = []
        pagina.on("pageerror", lambda e: erros.append(str(e)))
        pagina.goto("http://127.0.0.1:%d/" % s.server_address[1])
        pagina.click('[data-tela="config"]')
        pagina.click('[data-c="kit"]')
        pagina.fill("#kit-porque", "a risada no começo prende")  # as letras B e R da frase nao podem marcar nada
        assert kit_ouro.marcados() == []
        pagina.keyboard.press("Enter")
        pagina.keyboard.press("b")
        pagina.wait_for_function("document.querySelector('.kit-conta b').textContent === '1'")
        assert kit_ouro.marcados()[0]["porque"] == "a risada no começo prende"
        pagina.click('[data-b="ruim"]')
        pagina.wait_for_function("document.querySelectorAll('.kit-conta b')[1].textContent === '1'")
        pagina.keyboard.press("z")  # desfaz o ruim
        pagina.wait_for_function("document.querySelectorAll('.kit-conta b')[1].textContent === '0'")
        assert [i["valor"] for i in kit_ouro.marcados()] == ["bom"] and erros == []
    finally:
        s.shutdown()


@pytest.mark.lento
def test_teste_cego_no_navegador(sem_ffmpeg, dono, navegador):
    pagina_html = comparar.comparar(comparar.montar_pedido("Minha live", so=["shorts"], antes="v1.20.0"))
    pagina = navegador.new_page()
    pagina.goto(pagina_html.as_uri())
    pagina.click("#comecar")
    texto = pagina.inner_text("main").lower() + pagina.inner_html("main").lower()
    assert not re.search(r"antes/|depois/|anterior|1\.20|versão|corte 01|controls=|title=", texto)
    assert pagina.is_disabled("#seguir")
    novo = next(p["novo"] for p in json.loads(b64decode(_dados_da_pagina(pagina_html)["resto"]))["materiais"][0]["pares"]
                if p.get("novo"))  # fmt: skip
    pagina.click(f'[data-escolha="{novo}"]')
    pagina.fill("#porque", "mais limpo")
    pagina.reload()  # fechou sem querer: a escolha continua guardada
    pagina.click("#comecar")
    assert pagina.input_value("#porque") == "mais limpo"
    pagina.click("#seguir")
    assert "O novo ganhou 1 de 1" in pagina.inner_text("main") and "sorte" in pagina.inner_text("main")
    with pagina.expect_download() as baixado:
        pagina.click("#baixar")
    assert json.loads(Path(baixado.value.path()).read_text(encoding="utf-8"))["linhas"][0]["escolheu"] == "novo"
    pagina.click("#ver")
    assert "exatamente iguais" in pagina.inner_text("main") and "1.20.0" in pagina.inner_text("main")


def test_comparar_com_e_sem_o_que_aprendeu(sem_ffmpeg, dono, monkeypatch):
    with pytest.raises(RuntimeError, match="ainda não aprendeu"):
        comparar.montar_pedido("Minha live", so=["shorts"], conhecimento=True)
    _gravar(dono["trabalho"] / "aprendizado" / "conhecimento.json", {"short": []})
    antes = _retrato(dono["dados"])
    vistos = []
    certo = comparar.rodar_lado

    def olha(raiz, codigo, args, avancar=None):
        config = json.loads((raiz / "_pc" / comparar.NOME_DADOS / "configuracoes" / "config.json").read_text(encoding="utf-8"))
        vistos.append((raiz.name, args[0], config["aprender_aplicar"], codigo == comparar.comum.FERRAMENTAS))
        return certo(raiz, codigo, args, avancar)

    monkeypatch.setattr(comparar, "rodar_lado", olha)
    pagina = comparar.comparar(comparar.montar_pedido("Minha live", so=["shorts"], conhecimento=True))
    assert all(ligado == (lado == "depois") and mesmo for lado, _, ligado, mesmo in vistos)
    assert [x[0] for x in vistos if x[1] == "aprendizado.refazer"] == ["antes", "depois"]
    assert "com o que aprendeu" in (pagina.parent / "numeros.json").read_text(encoding="utf-8")
    assert _retrato(dono["dados"]) == antes  # o config.json do dono nao muda
