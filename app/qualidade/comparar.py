# ANTES E DEPOIS: gera o MESMO material com a versao anterior do Studio e com a nova, mede os videos dos dois lados e
# monta a pagina resultado.html (teste cego, lado a lado, numeros e folhas de quadros).
# Nada do dono muda: cada versao roda separada (lado.py), numa pasta so da comparacao, com copia dos .json do projeto;
# o video original e so LIDO, no lugar onde esta. Fechou no meio? O mesmo pedido continua de onde parou.
#
# Uso (dentro da pasta app):
#   python -m qualidade.comparar                    -> mostra os projetos e pergunta
#   python -m qualidade.comparar --projeto "nome"   -> os Shorts e a previa do episodio (o que o projeto tiver)
#   python -m qualidade.comparar --serie "nome"     -> os melhores momentos da serie
#   python -m qualidade.comparar --amostra          -> videos de mentira (so prova que a ferramenta funciona)
#   python -m qualidade.comparar --conhecimento --projeto "nome"  -> o MESMO Studio, sem e com o que ele aprendeu
#   python -m qualidade.comparar --cortes --serie "nome"           -> o MESMO roteiro, com o corte antigo e o novo
#   Opcoes: --antes v1.20.0    --so shorts,episodio,serie    --shorts 6 (0 = todos)    --minutos 10
#           --escolha (o Claude escolhe os cortes de novo, uma vez por versao: gasta uso)    --do-zero    --nao-abrir
#
# Saida: <pasta de trabalho>\qualidade\<data>\ com resultado.html, numeros.json, antes\ e depois\ (videos e folhas),
#   cego\ (os mesmos videos com nome sorteado) e estado.json (o que ja foi feito e a ordem sorteada).
#   antes\_t e depois\_t sao as copias de trabalho: no fim, se deu tudo certo, vao para a Lixeira.
# MATERIAL NOVO (fases futuras): uma linha em MATERIAIS e uma funcao contar_... no lado.py.
import argparse
import filecmp
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import zipfile
from base64 import b64encode
from bisect import bisect_right
from datetime import datetime
from itertools import zip_longest
from pathlib import Path

from nucleo import comum
from nucleo.atualizacao import numero_versao
from nucleo.comum import gravar_json, ler_json, rodar
from nucleo.progresso import Andamento
from nucleo.video import SEM_JANELA
from qualidade import medidas
from versao import VERSAO

LADO = Path(__file__).with_name("lado.py")
MODELO = Path(__file__).with_name("resultado.html")
NOME_DADOS = comum.DADOS_APP.name
LADOS = {"antes": "Versão anterior", "depois": "Versão nova"}
CONHECIMENTO = {"antes": "sem o que aprendeu", "depois": "com o que aprendeu"}  # --conhecimento: o codigo e o mesmo
CORTES = {"antes": "corte antigo", "depois": "corte novo"}  # --cortes: o codigo e o roteiro sao os mesmos
# cada material: o arquivo que o projeto precisa ter, o passo que gera (o mesmo do Studio) e o tipo (medidas.julgar)
MATERIAIS = {
    "shorts": {"nome": "Shorts", "precisa": "cortes.json", "tipo": "short",
               "gerar": ["shorts.gerar_shorts", "{pasta}"]},
    "episodio": {"nome": "Prévia do episódio", "precisa": "edicao.json", "tipo": "previa",
                 "gerar": ["videos_longos.editar_episodio", "{pasta}", "--previa", "{segundos}"]},
    "serie": {"nome": "Melhores da série", "precisa": "roteiro.json", "tipo": "serie",
              "gerar": ["videos_longos.render_melhores", "{pasta}"]},
}  # fmt: skip
NAO_COPIAR = {"prontos", "episodio", "antigos", "_temp", "publicar"}  # pastas do projeto que so tem o que ja saiu
PASTAS_DO_CODIGO = ("app", "musicas", "efeitos", "docs")  # docs: as diretrizes que o Claude daquela versao segue
QUADROS_FOLHA = 16
LIVRE_MINIMO = 5_000_000_000


# ------------------------------------------------------------------ o codigo da versao anterior
def _git(*args):
    """Roda o git nesta pasta do programa (so no modo desenvolvedor). None = sem git."""
    git = shutil.which("git")
    if comum.APP_INSTALADO or not git or not (comum.PASTA_APP / ".git").exists():
        return None
    return subprocess.run([git, "-C", str(comum.PASTA_APP), *args], capture_output=True, creationflags=SEM_JANELA)


def _tem_tag(tag: str) -> bool:
    r = _git("rev-parse", "-q", "--verify", f"refs/tags/{tag}")
    return r is not None and r.returncode == 0


def versao_anterior() -> str:
    """Com quem comparar: a ultima versao lancada antes desta (pelo CHANGELOG)."""
    if _tem_tag(f"v{VERSAO}") and _git("diff", "--quiet", f"v{VERSAO}", "--", "app").returncode:
        return f"v{VERSAO}"  # em desenvolvimento: o codigo ja mudou, mas o numero da versao ainda nao subiu
    novidades = comum.PASTA_APP / "CHANGELOG.md"
    texto = novidades.read_text(encoding="utf-8") if novidades.exists() else ""
    antigas = [
        v for v in re.findall(r"^## \[(\d+\.\d+\.\d+)\]", texto, re.M) if numero_versao(v) < numero_versao(VERSAO)
    ]
    if not antigas:
        raise RuntimeError("Não sei qual é a versão anterior. Diga qual, assim: --antes v1.20.0")
    return "v" + max(antigas, key=numero_versao)


def codigo_da_versao(tag: str) -> Path:
    """A pasta app\\ de uma versao ja lancada, guardada em <dados do app>\\versoes\\<tag> (baixa uma vez so)."""
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise RuntimeError(f"Não entendi a versão “{tag}”. O certo é assim: v1.20.0")
    destino = comum.DADOS_APP / "versoes" / tag
    if (destino / "app").is_dir():
        return destino / "app"
    novo = destino.with_name(tag + ".baixando")
    shutil.rmtree(novo, ignore_errors=True)  # sobra de uma tentativa que parou no meio (so tem codigo)
    novo.mkdir(parents=True)
    pacote = novo / "codigo.zip"
    if _tem_tag(tag):
        r = _git("archive", "--format=zip", f"--output={pacote}", tag, *PASTAS_DO_CODIGO)
        if r.returncode:
            raise RuntimeError(f"O git não conseguiu separar a {tag}: {r.stderr.decode('utf-8', 'replace')[-200:]}")
    else:
        print(f"Baixando o código da {tag} do GitHub (só na primeira vez)...", flush=True)
        endereco = comum.REPO_URL.replace("//github.com/", "//codeload.github.com/") + f"/zip/refs/tags/{tag}"
        try:
            with comum.abrir_url(endereco, 60) as resposta, open(pacote, "wb") as f:
                shutil.copyfileobj(resposta, f)
        except OSError as e:
            raise RuntimeError(
                f"Não consegui baixar a {tag} do GitHub ({e}). Confira a internet e tente de novo."
            ) from e
    extrair_codigo(pacote, novo)
    pacote.unlink()
    for tentativa in range(5):  # o antivirus pode segurar a pasta por um instante
        try:
            novo.rename(destino)
            break
        except PermissionError:
            if tentativa == 4:
                raise
            time.sleep(1)
    return destino / "app"


def extrair_codigo(pacote: Path, destino: Path):
    """Tira do zip so as PASTAS_DO_CODIGO (o zip do GitHub tem uma pasta a mais por cima)."""
    with zipfile.ZipFile(pacote) as z:
        for item in z.infolist():
            partes = item.filename.split("/")
            k = next((i for i in (0, 1) if i < len(partes) and partes[i] in PASTAS_DO_CODIGO), None)
            if k is None or item.is_dir() or ".." in partes:
                continue
            item.filename = "/".join(partes[k:])
            z.extract(item, destino)
    if not (destino / "app" / "nucleo" / "comum.py").exists():
        raise RuntimeError("O código baixado não parece ser o do Studio. Tente de novo mais tarde.")


def assinatura_do_codigo() -> str:
    """Muda quando o codigo da versao nova muda: ai a comparacao que parou no meio nao e continuada."""
    h = hashlib.sha1()
    for arq in sorted([*comum.FERRAMENTAS.rglob("*.py"), *comum.PASTA_PADRAO.glob("*")]):
        if arq.is_file():
            h.update(arq.read_bytes())
    return h.hexdigest()[:12]


# ------------------------------------------------------------------ as pastas separadas de cada lado
def materiais_do_projeto(pasta: Path) -> list:
    """O que da para comparar neste projeto. Projeto de serie so tem o material "serie"."""
    serie = (ler_json(pasta / "projeto.json", {}) or {}).get("tipo") == "melhores_serie"
    return [m for m, x in MATERIAIS.items() if (m == "serie") == serie and (pasta / x["precisa"]).exists()]


def copiar_textos(origem: Path, destino: Path):
    """Copia so os .json e .txt do projeto. Video nenhum e copiado: o projeto.json diz onde ele esta."""
    for raiz, pastas, arquivos in os.walk(origem):
        pastas[:] = [p for p in pastas if p not in NAO_COPIAR]
        for nome in arquivos:
            if nome.lower().endswith((".json", ".txt")) and nome != "melhores.json":
                alvo = destino / Path(raiz).relative_to(origem) / nome
                alvo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(Path(raiz) / nome, alvo)


def preparar_lado(raiz: Path, dados: Path, trabalho: Path, projetos: list, maximo_shorts: int):
    """Monta a pasta de dados (_pc) e a de trabalho (_t) de um lado, com copias do que o dono tem."""
    copia_dados, copia = raiz / "_pc" / NOME_DADOS, raiz / "_t"
    if (copia_dados / "ajustes.json").exists():
        return  # ja estava pronto (continuando uma comparacao que parou)
    for nome in comum.ARQUIVOS_CONFIG:
        if (dados / "configuracoes" / nome).exists():
            (copia_dados / "configuracoes").mkdir(parents=True, exist_ok=True)
            shutil.copy2(dados / "configuracoes" / nome, copia_dados / "configuracoes" / nome)
    for nome in projetos:
        origem = trabalho / "shorts" / nome
        fontes = [f.get("projeto") for f in (ler_json(origem / "projeto.json", {}) or {}).get("fontes") or []]
        for p in [nome, *filter(None, fontes)]:  # a serie usa tambem os projetos dos episodios
            copiar_textos(trabalho / "shorts" / p, copia / "shorts" / p)
        if maximo_shorts and (copia / "shorts" / nome / "cortes.json").exists():
            limitar_cortes(copia / "shorts" / nome, maximo_shorts)
    for nome in ("perfis_series", "outro"):
        if (trabalho / nome).is_dir():
            shutil.copytree(trabalho / nome, copia / nome, dirs_exist_ok=True)
    if (trabalho / "memes").is_dir():  # so lidos: o mesmo arquivo, sem ocupar espaco de novo
        shutil.copytree(trabalho / "memes", copia / "memes", dirs_exist_ok=True,
                        copy_function=lambda a, b: ligar(Path(a), Path(b)))  # fmt: skip
    for nome in ("musicas_usadas.json", "memes_usados.json", "aprendizado_melhores.json"):
        if (trabalho / nome).exists():
            copia.mkdir(parents=True, exist_ok=True)
            shutil.copy2(trabalho / nome, copia / nome)
    copia_dados.mkdir(parents=True, exist_ok=True)
    gravar_json(copia_dados / "ajustes.json", {"pasta_trabalho": str(copia)})  # por ultimo: diz que ficou pronto


def por_o_conhecimento(raiz: Path, dados: Path, trabalho: Path, com: bool):
    """Na copia de um lado: o que o Studio aprendeu, e a chave de usar ligada so no lado "com"."""
    if (trabalho / "aprendizado").is_dir():
        for nome in ("conhecimento.json", "do_dono.json", "testes.json"):
            if (trabalho / "aprendizado" / nome).exists():
                (raiz / "_t" / "aprendizado").mkdir(parents=True, exist_ok=True)
                shutil.copy2(trabalho / "aprendizado" / nome, raiz / "_t" / "aprendizado" / nome)
    if (dados / "canal" / "tecnicas_do_canal.json").exists():
        (raiz / "_pc" / NOME_DADOS / "canal").mkdir(parents=True, exist_ok=True)
        shutil.copy2(dados / "canal" / "tecnicas_do_canal.json", raiz / "_pc" / NOME_DADOS / "canal" / "tecnicas_do_canal.json")
    arq = raiz / "_pc" / NOME_DADOS / "configuracoes" / "config.json"
    arq.parent.mkdir(parents=True, exist_ok=True)
    gravar_json(arq, {**(ler_json(arq, {}) or {}), "aprender_aplicar": com, "aprender_testar": False})


def limitar_cortes(pasta: Path, maximo: int):
    """Deixa so os cortes de maior nota (os outros ficam marcados como excluidos, na COPIA): os numeros nao mudam."""
    from shorts.cortes import descartado, esperando, ler_cortes, nota100_do

    dados = ler_cortes(pasta)
    if not dados or not isinstance(dados.get("cortes"), list):
        return
    vivos = [c for c in dados["cortes"] if isinstance(c, dict) and not descartado(c) and not esperando(c)]
    for c in sorted(vivos, key=nota100_do, reverse=True)[maximo:]:
        c["descartado"] = True
    gravar_json(pasta / "cortes.json", dados)


# ------------------------------------------------------------------ rodar um passo de um lado
def comando_do_lado(raiz: Path, codigo: Path, args: list) -> tuple:
    """(comando, ambiente) para rodar um passo com o codigo de um lado e as pastas so dele."""
    ambiente = dict(os.environ, LOCALAPPDATA=str(raiz / "_pc"), QUALIDADE_DADOS=str(comum.DADOS_APP),
                    PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")  # fmt: skip
    return [sys.executable, str(LADO), str(codigo), *map(str, args)], ambiente


def rodar_lado(raiz: Path, codigo: Path, args: list, avancar=lambda pct: None) -> dict:
    """Roda o passo e devolve {"erro": frase em portugues ou "", "segundos"}. O que ele escreveu fica no registro.txt."""
    from interface_web.acoes import frase_do_erro

    comando, ambiente = comando_do_lado(raiz, codigo, args)
    andamento, fim, comeco = Andamento(), "", time.monotonic()
    with (
        open(raiz / "registro.txt", "a", encoding="utf-8") as registro,
        subprocess.Popen(comando, env=ambiente, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         creationflags=SEM_JANELA, start_new_session=os.name != "nt") as p,
    ):  # fmt: skip
        registro.write(f"\n===== {datetime.now():%d/%m/%Y %H:%M:%S}  {' '.join(map(str, args))}\n")
        while pedaco := p.stdout.read1(4096):
            texto = pedaco.decode("utf-8", "replace")
            registro.write(texto)
            fim = (fim + texto)[-6000:]
            andamento.ler_ultima(texto)
            avancar(andamento.pct or 0.0)
    erro = frase_do_erro(fim, p.returncode) if p.returncode else ""
    return {"erro": erro, "segundos": round(time.monotonic() - comeco, 1)}


# ------------------------------------------------------------------ medir o que saiu
def ligar(origem: Path, destino: Path):
    """O mesmo arquivo com outro nome, sem ocupar espaco de novo (se o disco nao deixar, copia)."""
    if destino.exists():
        return
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(origem, destino)
    except OSError:
        shutil.copy2(origem, destino)


def tempos_da_folha(item: dict, duracao: float) -> list:
    """Os quadros para olhar: antes e depois de cada corte, em cada efeito e no fim. Sem nada disso, espalhados."""
    pontos = [[(t - 0.15, "antes"), (t + 0.15, "depois")] for t in item["cortes"]]
    pontos += [[(t + 0.2, "efeito")] for t in item["efeitos"]] + [[(t + 0.5, nome)] for t, nome in item["marcas"]]
    pontos.sort()
    if len(pontos) > QUADROS_FOLHA // 2:  # muitos: um de cada tanto, do comeco ao fim
        pontos = [pontos[int(k * len(pontos) / (QUADROS_FOLHA // 2))] for k in range(QUADROS_FOLHA // 2)]
    quadros = [q for p in pontos for q in p] or [(duracao * (k + 0.5) / 8, "") for k in range(8)]
    return [(min(0.5, duracao / 2), "começo"), *((max(0.0, t), nome) for t, nome in quadros if t < duracao)]


def medir_lado(raiz: Path, material: str, itens: list, avancar=lambda pct: None) -> list:
    """Mede cada video que saiu, julga e faz a folha de quadros. Devolve os itens com tudo dentro."""
    for k, item in enumerate(itens):
        video = raiz / f"{material}-{comum.nome_seguro(str(item['chave']), 40)}.mp4"
        ligar(Path(item["arquivo"]), video)
        m = medidas.medir(video, lambda f, k=k: avancar(100 * (k + f) / len(itens)), emendas=item["cortes"])
        folha = video.with_suffix(".jpg")
        medidas.folha_de_quadros(video, tempos_da_folha(item, m["duracao"]), folha)
        item.update(arquivo=video.name, folha=folha.name, medida=m,
                    problemas=medidas.julgar(m, MATERIAIS[material]["tipo"], item["esperados"]))  # fmt: skip
    return itens


def _br(x, casas: int = 1) -> str:
    return "não medido" if x is None else f"{x:.{casas}f}".replace(".", ",")


def _tempo(segundos) -> str:
    """49 s, 3 min 10 s (None = parou no meio e continuou: nao serve para comparar)."""
    m, s = divmod(round(segundos or 0), 60)
    return "não medido" if not segundos else f"{m} min {s:02d} s" if m else f"{s} s"


def linhas_de_numeros(item: dict | None) -> dict:
    """{nome: texto} de um video, para a tabela da pagina."""
    if not item:
        return {}
    m = item["medida"]
    minutos = max(m["duracao"], 1.0) / 60
    return {
        "Duração": medidas.relogio(m["duracao"]),
        "Cortes por minuto": _br(len(item["cortes"]) / minutos),
        "Efeitos por minuto": _br(item.get("n_efeitos", len(item["efeitos"])) / minutos),
        "Volume (o certo é -14)": _br(m["volume"]) + " LUFS",
        "Pico (o máximo é -1)": _br(m["pico"]) + " dBTP",
        **{nome: _br(x) if isinstance(x, float) else str(x) for nome, x in item["extras"].items()},
        "Problemas achados": str(len(item["problemas"])),
    }


# ------------------------------------------------------------------ os pares, o sorteio e a pagina
def formar_pares(antes: list, depois: list, por_trecho: bool) -> list:
    """[(video de antes ou None, video de depois ou None)]: o mesmo Short com o mesmo Short."""
    if not por_trecho:
        a, d = {i["chave"]: i for i in antes}, {i["chave"]: i for i in depois}
        return [(a.get(c), d.get(c)) for c in sorted({*a, *d})]
    # o Claude escolheu de novo: junta quem pegou o mesmo momento; o que sobrar, o melhor com o melhor
    livres = sorted(antes, key=lambda i: i["trecho"][0])
    inicios, pares, sobra = [i["trecho"][0] for i in livres], [], []
    for d in depois:
        meio = sum(d["trecho"]) / 2
        k = bisect_right(inicios, meio) - 1
        if k >= 0 and livres[k] and meio < livres[k]["trecho"][1]:
            pares.append((livres[k], d))
            livres[k] = None
        else:
            sobra.append(d)
    melhores = [sorted(x, key=lambda i: -float(i.get("nota") or 0)) for x in (filter(None, livres), sobra)]
    return pares + list(zip_longest(*melhores))


def montar_pagina(pasta: Path, estado: dict) -> Path:
    """Sorteia A e B (uma vez so: fica no estado.json), grava os numeros e escreve o resultado.html."""
    pedido, feitos = estado["pedido"], estado["feitos"]
    cego, materiais = [], []
    for material in pedido["trabalhos"]:
        lados = {x: feitos.get(f"{material}/{x}/medir") or {} for x in LADOS}
        gerou = {x: feitos.get(f"{material}/{x}/gerar") or {} for x in LADOS}
        pares = []
        for k, (a, d) in enumerate(formar_pares(lados["antes"].get("itens") or [], lados["depois"].get("itens") or [],
                                                pedido["escolha"] and material == "shorts"), 1):  # fmt: skip
            titulo = (d or a)["titulo"]
            par = {"id": f"{material}-{k}", "titulo": titulo, "igual": False,
                   "antes": a and {k: a[k] for k in ("titulo", "arquivo", "folha", "problemas")},
                   "depois": d and {k: d[k] for k in ("titulo", "arquivo", "folha", "problemas")}}  # fmt: skip
            na, nd = linhas_de_numeros(a), linhas_de_numeros(d)
            par["numeros"] = [[nome, na.get(nome, "não saiu"), nd.get(nome, "não saiu")] for nome in {**na, **nd}]
            if a and d:
                videos = {"antes": pasta / "antes" / a["arquivo"], "depois": pasta / "depois" / d["arquivo"]}
                par["igual"] = filecmp.cmp(videos["antes"], videos["depois"], shallow=False)
                if not par["igual"]:
                    s = estado["cego"].setdefault(par["id"], {"a": secrets.token_hex(6) + ".mp4",
                                                  "b": secrets.token_hex(6) + ".mp4", "novo": secrets.choice("ab")})  # fmt: skip
                    par["novo"] = s["novo"]
                    for letra in "ab":
                        ligar(videos["depois" if letra == s["novo"] else "antes"], pasta / "cego" / s[letra])
                    cego.append({"id": par["id"], "material": MATERIAIS[material]["nome"], "titulo": f"Par {len(cego) + 1}",
                                 "a": s["a"], "b": s["b"]})  # fmt: skip
            pares.append(par)
        materiais.append({
            "nome": MATERIAIS[material]["nome"], "projeto": pedido["trabalhos"][material], "pares": pares,
            "tempo": {x: "deu erro" if g.get("erro") else _tempo(g.get("segundos")) for x, g in gerou.items()},
            "erros": {x: " ".join(filter(None, (gerou[x].get("erro"), lados[x].get("erro")))) for x in LADOS}})  # fmt: skip
    gravar_json(pasta / "estado.json", estado)
    versoes = {"antes": pedido["antes"].lstrip("v"), "depois": VERSAO}
    if pedido.get("conhecimento") or pedido.get("cortes"):
        versoes = dict(CONHECIMENTO if pedido.get("conhecimento") else CORTES)
    elif versoes["antes"] == versoes["depois"]:
        versoes["depois"] += " em desenvolvimento"
    aberto = {"versoes": versoes, "materiais": materiais}
    medido = {c: x["itens"] for c, x in feitos.items() if x.get("itens")}
    gravar_json(pasta / "numeros.json", {"versoes": versoes, "materiais": materiais, "medidas": medido})
    todos = [p for m in materiais for p in m["pares"]]
    # o que revela quem e quem vai embaralhado: abrir o codigo da pagina sem querer nao estraga o teste cego
    dados = {"id": pasta.name, "amostra": pedido["amostra"], "cego": cego,
             "iguais": bool(todos) and all(p["igual"] for p in todos),
             "resto": b64encode(json.dumps(aberto).encode("ascii")).decode("ascii")}  # fmt: skip
    pagina = pasta / "resultado.html"
    pagina.write_text(MODELO.read_text(encoding="utf-8").replace(
        "__DADOS__", json.dumps(dados, ensure_ascii=False).replace("<", "\\u003c")), encoding="utf-8")  # fmt: skip
    return pagina


# ------------------------------------------------------------------ a comparacao inteira
def abrir_resultado(pedido: dict, do_zero: bool) -> tuple:
    """(pasta, estado): continua a ultima comparacao igual que parou no meio, ou comeca uma nova."""
    base = comum.PASTA_CANAL / "qualidade"
    for arq in [] if do_zero else sorted(base.glob("*/estado.json"), reverse=True):
        estado = ler_json(arq, {}) or {}
        if estado.get("pedido") == pedido and not estado.get("terminado"):
            print(f"Continuando a comparação de {arq.parent.name}, que tinha parado no meio.", flush=True)
            return arq.parent, estado
    pasta = base / f"{datetime.now():%Y-%m-%d_%Hh%Mm%S}"
    pasta.mkdir(parents=True)
    if shutil.disk_usage(pasta).free < LIVRE_MINIMO:
        raise RuntimeError("O disco está quase cheio: libere uns 5 GB antes de comparar.")
    estado = {"pedido": pedido, "feitos": {}, "comecou": [], "cego": {}, "terminado": False}
    gravar_json(pasta / "estado.json", estado)
    return pasta, estado


def comparar(pedido: dict, do_zero: bool = False) -> Path:
    """Faz (ou continua) a comparacao e devolve a pagina. pedido = o que o montar_pedido devolve."""
    aprendeu, cortes, nomes = pedido.get("conhecimento"), pedido.get("cortes"), LADOS
    if aprendeu or cortes:
        nomes = {x: nome.capitalize() for x, nome in (CONHECIMENTO if aprendeu else CORTES).items()}
    codigos = {"antes": comum.FERRAMENTAS if aprendeu or cortes else codigo_da_versao(pedido["antes"]),
               "depois": comum.FERRAMENTAS}  # fmt: skip
    pasta, estado = abrir_resultado(pedido, do_zero)
    tarefas = ["escolher", "gerar", "medir"] if pedido["escolha"] else ["gerar", "medir"]
    passos = [
        (m, lado, t) for m in pedido["trabalhos"] for t in tarefas for lado in LADOS if t != "escolher" or m == "shorts"
    ]
    total, mostrado = len(passos) + pedido["amostra"], [""]

    def mostrar(n, texto, pct=None):  # o "Rodando agora" do Studio entende esta linha; na janela preta ela se reescreve
        linha = f"[{n}/{total}] {texto}" + (f"  {pct:.1f}%" if pct is not None else "")
        if linha != mostrado[0]:
            mostrado[0] = linha
            print("\r" + linha.ljust(78), end="", flush=True)

    def guardar(chave, resultado):
        estado["feitos"][chave] = resultado
        gravar_json(pasta / "estado.json", estado)

    dados, trabalho = comum.DADOS_APP, comum.PASTA_CANAL
    if pedido["amostra"]:
        base = pasta / "_amostra"
        dados, trabalho = base / "_pc" / NOME_DADOS, base / "_t"
        if "amostra" not in estado["feitos"]:
            dados.mkdir(parents=True, exist_ok=True)
            gravar_json(dados / "ajustes.json", {"pasta_trabalho": str(trabalho)})
            r = rodar_lado(base, comum.FERRAMENTAS, ["--amostra", comum.PASTA_APP / "testes"],
                           lambda pct: mostrar(1, "Criando os vídeos de amostra", pct))  # fmt: skip
            if r["erro"]:
                raise RuntimeError(f"Não consegui criar a amostra: {r['erro']}")
            guardar("amostra", r)
    for lado in LADOS:
        preparar_lado(pasta / lado, dados, trabalho, sorted(set(pedido["trabalhos"].values())), pedido["shorts"])
        if aprendeu and f"conhecimento/{lado}" not in estado["feitos"]:
            por_o_conhecimento(pasta / lado, dados, trabalho, lado == "depois")
            for projeto in sorted(set(pedido["trabalhos"].values())):
                r = rodar_lado(pasta / lado, comum.FERRAMENTAS, ["aprendizado.refazer", pasta / lado / "_t" / "shorts" / projeto,
                                                                 "com" if lado == "depois" else "sem"])  # fmt: skip
                if r["erro"]:
                    raise RuntimeError(f"Não consegui preparar a comparação: {r['erro']}")
            guardar(f"conhecimento/{lado}", {"erro": ""})
        if cortes and f"cortes/{lado}" not in estado["feitos"]:
            quais = "novos" if lado == "depois" else "antigos"
            r = rodar_lado(pasta / lado, comum.FERRAMENTAS, ["videos_longos.roteiro_melhores", "--cortes", quais,
                                                             pasta / lado / "_t" / "shorts" / pedido["trabalhos"]["serie"]])  # fmt: skip
            if r["erro"]:
                raise RuntimeError(f"Não consegui preparar a comparação: {r['erro']}")
            guardar(f"cortes/{lado}", {"erro": ""})

    for n, (material, lado, tarefa) in enumerate(passos, 1 + pedido["amostra"]):
        chave = f"{material}/{lado}/{tarefa}"
        if chave in estado["feitos"]:
            continue
        repetindo = chave in estado["comecou"]
        estado["comecou"].append(chave)
        gravar_json(pasta / "estado.json", estado)
        raiz, nome = pasta / lado, MATERIAIS[material]["nome"]
        projeto = raiz / "_t" / "shorts" / pedido["trabalhos"][material]
        segundos = pedido["minutos"] * 60
        fazendo = {"escolher": "o Claude escolhe os cortes", "gerar": f"gerando {nome}", "medir": f"medindo {nome}"}[
            tarefa
        ]

        def avancar(pct, n=n, texto=f"{nomes[lado]}, {fazendo}"):
            mostrar(n, texto, pct)

        avancar(0.0)
        if tarefa == "escolher":
            r = rodar_lado(raiz, codigos[lado], ["--escolher", projeto], avancar)
            if not r["erro"] and pedido["shorts"]:
                limitar_cortes(projeto, pedido["shorts"])
        elif tarefa == "gerar":
            args = [a.format(pasta=projeto, segundos=segundos) for a in MATERIAIS[material]["gerar"]]
            r = rodar_lado(raiz, codigos[lado], args, avancar)
            if repetindo:
                r["segundos"] = None  # parou no meio e continuou: o tempo nao serve para comparar
        else:
            lista = raiz / f"{material}.json"
            r = rodar_lado(raiz, codigos[lado], ["--contar", material, projeto, lista, segundos])
            if not r["erro"]:
                try:
                    r["itens"] = medir_lado(raiz, material, ler_json(lista, []) or [], avancar)
                except (OSError, RuntimeError, ValueError) as e:
                    r["erro"] = f"Não consegui medir os vídeos: {e}"
        if r["erro"]:
            print(f"\n[AVISO] {nomes[lado]}, {nome}: {r['erro']}", flush=True)
        guardar(chave, r)

    print("\nMontando a página...", flush=True)
    pagina = montar_pagina(pasta, estado)
    estado["terminado"] = True
    gravar_json(pasta / "estado.json", estado)
    if not any(x.get("erro") for x in estado["feitos"].values()):  # com erro, as copias ficam para investigar
        from nucleo.limpeza import mandar_para_lixeira

        mandar_para_lixeira([pasta / a / b for a in (*LADOS, "_amostra") for b in ("_t", "_pc")])
    return pagina


# ------------------------------------------------------------------ o que comparar
def montar_pedido(projeto="", serie="", antes="", so=(), shorts=6, minutos=10.0, escolha=False, amostra=False,
                  conhecimento=False, cortes=False) -> dict:  # fmt: skip
    """Confere e junta o que foi pedido. "trabalhos" = {material: nome do projeto}."""
    if amostra:
        if not (comum.PASTA_APP / "testes" / "amostra_playlist.py").exists():
            raise RuntimeError("A amostra só existe na pasta do GitHub (modo desenvolvedor). Escolha um projeto seu.")
        from qualidade.lado import PROJETO_AMOSTRA, SERIE_AMOSTRA

        trabalhos = {
            "shorts": PROJETO_AMOSTRA,
            "episodio": PROJETO_AMOSTRA,
            "serie": f"{SERIE_AMOSTRA} - melhores momentos",
        }
    else:
        trabalhos = {}
        for nome in filter(None, (projeto, serie)):
            pasta = comum.PASTA_SHORTS / nome
            if "/" in nome or "\\" in nome or nome in (".", "..") or not pasta.is_dir():
                pasta = comum.PASTA_SHORTS / f"{comum.nome_seguro(nome)} - melhores momentos"  # so o nome da serie
            if not pasta.is_dir():
                raise RuntimeError(f"Não achei o projeto “{nome}” na pasta de trabalho.")
            conferir_videos(pasta)
            trabalhos |= {m: pasta.name for m in materiais_do_projeto(pasta)}
    if cortes and conhecimento:
        raise RuntimeError("Compare uma coisa de cada vez: --cortes ou --conhecimento.")
    if cortes:
        trabalhos = {m: nome for m, nome in trabalhos.items() if m == "serie"}
        if not trabalhos:
            raise RuntimeError("O corte antigo e o novo só existem nos melhores momentos de série e na retrospectiva. Use --serie "
                               "com o nome dela.")  # fmt: skip
    if conhecimento:
        trabalhos.pop("serie", None)  # na serie o aprendizado so entra no pedido do roteiro, que aqui nao e refeito
        if not amostra and not any((comum.PASTA_CANAL / "aprendizado" / nome).exists()
                                   for nome in ("conhecimento.json", "do_dono.json")):  # fmt: skip
            raise RuntimeError("O Studio ainda não aprendeu nada. Ponha 5 vídeos do mesmo tipo na pasta aprender.")
    trabalhos = {m: trabalhos[m] for m in MATERIAIS if m in trabalhos and (not so or m in so)}
    if not trabalhos:
        raise RuntimeError("Esse projeto ainda não tem o que comparar: escolha os cortes, revise o episódio ou monte o "
                           "roteiro da série antes.")  # fmt: skip
    return {"trabalhos": trabalhos, "antes": f"v{VERSAO}" if conhecimento or cortes else antes or versao_anterior(), "depois": assinatura_do_codigo(),
            "shorts": int(shorts), "minutos": float(minutos), "escolha": bool(escolha and "shorts" in trabalhos),
            "amostra": bool(amostra), **({"conhecimento": True} if conhecimento else {}),
            **({"cortes": True} if cortes else {})}  # fmt: skip


def conferir_videos(pasta: Path):
    """Para antes de comecar se o video original sumiu (em vez de falhar no meio, dos dois lados)."""
    projeto = ler_json(pasta / "projeto.json", {}) or {}
    base = Path(str(projeto.get("pasta_playlist") or ""))
    videos = [base / f["arquivo"] for f in projeto.get("fontes") or [] if f.get("arquivo")]
    videos = videos or [Path(str(projeto.get("video") or "?"))]
    sumiu = [v.name for v in videos if not v.is_file()]
    if sumiu:
        raise RuntimeError("O vídeo original não está mais no PC: " + ", ".join(sumiu[:3]))


def perguntar() -> str:
    """Mostra os projetos que da para comparar e devolve o nome do escolhido ("" = desistiu)."""
    pastas = [p for p in comum.PASTA_SHORTS.glob("*") if p.is_dir() and materiais_do_projeto(p)]
    pastas.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    if not pastas:
        raise RuntimeError("Nenhum projeto com cortes, episódio revisado ou roteiro de série na pasta de trabalho.")
    print("Qual projeto você quer comparar?\n")
    for k, p in enumerate(pastas[:30], 1):
        print(f"  {k:2}  {p.name}  ({', '.join(MATERIAIS[m]['nome'] for m in materiais_do_projeto(p))})")
    while True:
        resposta = input("\nNúmero do projeto (ou ENTER para sair): ").strip()
        if not resposta:
            return ""
        if resposta.isdigit() and 1 <= int(resposta) <= len(pastas[:30]):
            return pastas[int(resposta) - 1].name
        print("Digite um dos números da lista.")


def main():
    try:
        ler_e_comparar()
    except RuntimeError as e:  # o que ja era previsto (video sumiu, sem internet...): so a frase, sem texto tecnico
        print(f"\n[ERRO] {e}")
        raise SystemExit(1) from None


def ler_e_comparar():
    p = argparse.ArgumentParser(
        prog="python -m qualidade.comparar", description="Compara a versão anterior com a nova."
    )
    p.add_argument("--projeto", default="", help="nome do projeto (Shorts e episódio)")
    p.add_argument("--serie", default="", help="nome da série (melhores momentos)")
    p.add_argument("--antes", default="", help="versão anterior, ex.: v1.20.0")
    p.add_argument("--so", default="", help="só estes materiais: shorts,episodio,serie")
    p.add_argument("--shorts", type=int, default=6, help="quantos Shorts, os de maior nota (0 = todos)")
    p.add_argument("--minutos", type=float, default=10, help="tamanho da prévia do episódio")
    p.add_argument("--escolha", action="store_true", help="o Claude escolhe os cortes de novo nas duas versões")
    p.add_argument("--conhecimento", action="store_true", help="o mesmo Studio, sem e com o que ele aprendeu")
    p.add_argument("--cortes", action="store_true", help="a mesma série, com o corte antigo e com o corte novo")
    p.add_argument("--amostra", action="store_true", help="usa vídeos de mentira")
    p.add_argument("--do-zero", action="store_true", help="não continua a comparação que parou")
    p.add_argument("--nao-abrir", action="store_true", help="não abre a página no fim")
    a = p.parse_args()
    if not (a.projeto or a.serie or a.amostra):
        a.projeto = perguntar()
        if not a.projeto:
            return
    so = [x.strip() for x in a.so.split(",") if x.strip()]
    if set(so) - set(MATERIAIS):
        raise RuntimeError("Em --so use: " + ", ".join(MATERIAIS))
    pedido = montar_pedido(a.projeto, a.serie, a.antes, so, a.shorts, a.minutos, a.escolha, a.amostra,
                           a.conhecimento, a.cortes)  # fmt: skip
    if pedido["escolha"]:
        print("O Claude vai escolher os cortes desse vídeo DUAS vezes (uma por versão). Isso gasta o uso do seu plano.")
        if input("Pode continuar? (s/n) ").strip().lower() not in ("s", "sim"):
            print("Cancelado: nada foi feito.")
            return
    nomes = ", ".join(MATERIAIS[m]["nome"] for m in pedido["trabalhos"])
    if pedido.get("conhecimento"):
        print(f"Comparando sem e com o que o Studio aprendeu: {nomes}.")
    elif pedido.get("cortes"):
        print(f"Comparando o corte antigo com o corte novo: {nomes}.")
    else:
        print(f"Comparando a {pedido['antes']} com a versão nova: {nomes}.")
    print("Cada vídeo é gerado duas vezes, então demora. Pode fechar: depois ele continua de onde parou.\n", flush=True)
    pagina = comparar(pedido, a.do_zero)
    print(f"PRONTO! A página com o resultado: {pagina}")
    if not a.nao_abrir:
        import webbrowser

        webbrowser.open(pagina.resolve().as_uri())


if __name__ == "__main__":
    rodar(main)
