# UM LADO DA COMPARACAO: roda um passo com o codigo de UMA das versoes do Studio (a anterior ou a nova), isolado.
# Quem chama e o comparar.py, que ja trocou o %LOCALAPPDATA% deste processo por uma pasta so da comparacao. Por isso a
# pasta de trabalho, os ajustes e as configuracoes daqui sao COPIAS: os projetos do dono nao mudam.
# Este arquivo e o mesmo para os dois lados e e chamado pelo caminho (o codigo antigo nao tem a pasta qualidade\).
#
# Uso: python lado.py <pasta app da versao> <modulo> [argumentos]   -> roda o modulo daquela versao
#      python lado.py <pasta app da versao> --contar <material> <pasta do projeto> <saida.json> <segundos>
#      python lado.py <pasta app da versao> --escolher <pasta do projeto>   (gasta uso do Claude)
#      python lado.py <pasta app da versao> --amostra <pasta testes>
#
# MATERIAL NOVO: acrescente uma funcao contar_... aqui (o que saiu e onde estao as emendas e os efeitos) e uma linha em
# MATERIAIS, no comparar.py.
import os
import sys
from bisect import bisect_right
from pathlib import Path

PROJETO_AMOSTRA, SERIE_AMOSTRA = "live de amostra", "Série de amostra"


# ------------------------------------------------------------------ isolar
def vigiar_quem_chamou():
    """Se o comparar.py fechar (ou o dono apertar Parar), este processo e os ffmpeg dele param junto."""
    import threading

    cano = os.dup(0)
    nada = os.open(os.devnull, os.O_RDONLY)
    os.dup2(nada, 0)  # os programas que este processo abrir nao leem o cano
    os.close(nada)

    def olhar():
        try:
            while os.read(cano, 64):
                pass
        except OSError:
            pass
        if os.name == "nt":
            import subprocess

            subprocess.run(["taskkill", "/F", "/T", "/PID", str(os.getpid())], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # fmt: skip
        elif os.getpgid(0) == os.getpid():
            os.killpg(os.getpid(), 9)
        os._exit(1)

    threading.Thread(target=olhar, daemon=True).start()


def isolar(codigo: Path, com_claude: bool):
    """Liga o codigo desta versao com as pastas da comparacao."""
    aqui = Path(__file__).resolve().parent
    outros = [p for p in sys.path if p and Path(p).resolve() != aqui and not (Path(p) / "nucleo" / "comum.py").exists()]
    sys.path[:] = [str(codigo), *outros]  # so o codigo desta versao: nunca um pedaco da outra
    os.chdir(codigo)
    if hasattr(os, "startfile"):
        del os.startfile  # a previa abria o player sozinha
    from nucleo import comum

    copia = comum.DADOS_APP
    # as configuracoes copiadas do dono valem nos dois lados, como no app instalado
    comum.PASTA_CONFIG = copia / "configuracoes"
    if os.environ.get("QUALIDADE_DADOS"):  # musicas e modelos de voz: os do Studio, so para LER
        comum.DADOS_APP = Path(os.environ["QUALIDADE_DADOS"])
        comum.PASTA_MUSICAS, comum.PASTA_EFEITOS = comum.DADOS_APP / "musicas", comum.DADOS_APP / "efeitos"
        try:
            from nucleo import whisper  # noqa: F401
            from shorts import falantes  # noqa: F401
        except Exception as e:  # noqa: BLE001 - uma versao pode nao ter o arquivo: baixa de novo e segue
            print(f"[AVISO] não consegui aproveitar os modelos já baixados ({e})")
        comum.DADOS_APP = copia
    if not com_claude:  # so o --escolha gasta uso do Claude (o render da serie pediria a legenda em ingles)
        try:
            from publicacao import claude_pc

            claude_pc.achar_claude_code = lambda: None
        except Exception as e:  # noqa: BLE001
            print(f"[AVISO] {e}")


# ------------------------------------------------------------------ contar o que saiu
def _palavras_cortadas(palavras: list, pontos: list) -> int:
    """Quantos pontos de corte caem no meio de uma palavra (palavras = [(inicio, fim)] em ordem)."""
    inicios = [a for a, _ in palavras]
    n = 0
    for t in pontos:
        k = bisect_right(inicios, t) - 1
        n += bool(k >= 0 and palavras[k][0] + 0.05 < t < palavras[k][1] - 0.05)
    return n


def contar_shorts(pasta: Path, _segundos: float) -> list:
    from nucleo.comum import ler_json
    from shorts import gerar_shorts as g
    from shorts.cortes import ler_cortes
    from videos_longos.pedido_edicao import carregar_palavras

    palavras = carregar_palavras(pasta)
    dur_video = float((ler_json(pasta / "projeto.json", {}) or {}).get("duracao") or 0)
    out = []
    for n, c in enumerate((ler_cortes(pasta) or {}).get("cortes") or [], 1):
        try:
            m = g.medir_corte(c, n, dur_video, pasta)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        arquivo = pasta / "prontos" / m["nome"]
        if not arquivo.exists():
            continue
        vel, abertura, meio = m["velocidade"], m["abertura"], m["D"] / 2
        inicio = abertura[1] - m["D"] if abertura else 0.0  # onde o corte comeca dentro do Short
        paradas, cortes, saiu = m.get("congela") or [], ([inicio + meio] if abertura else []), 0.0  # (antes da 1.22.0 nao tem)
        for a, b in m["internos"]:
            cortes.append(inicio + a - saiu + sum(d for c, d in paradas if c < a))
            saiu += b - a
        # a imagem que para de proposito (efeito) nao e defeito
        parou = [inicio + c - sum(min(b, c) - a for a, b in m["internos"] if a < c) + sum(d for x, d in paradas if x < c)
                 for c, _ in paradas]  # fmt: skip
        parou = [{"inicio": t / vel, "fim": (t + d) / vel, "tipo": "congelado", "motivo": "efeito que para a imagem"}
                 for t, (_, d) in zip(parou, paradas)]  # fmt: skip
        ed = g.edicao_short.valendo(pasta, n, m["ini"], m["fim"]) or {}
        efeitos = [e["tempo"] for e in ed.get("efeitos") or []] if ed.get("efeitos_ligados", True) else []
        efeitos += [x["tempo"] for x in ed.get("trocas_musica") or []]
        final = [] if not m["final"] else [((m["total"] - m["final"]) / vel, "final")]
        out.append({"chave": f"{n:02d}", "titulo": m["titulo"], "arquivo": str(arquivo), "trecho": [m["ini"], m["fim"]],
                    "nota": c.get("nota"), "cortes": [t / vel for t in cortes], "efeitos": [t / vel for t in efeitos],
                    "marcas": final, "esperados": parou,
                    "extras": {"Palavras cortadas nas pontas": _palavras_cortadas(palavras, [m["ini"], m["fim"]])}})  # fmt: skip
    return out


def contar_episodio(pasta: Path, segundos: float) -> list:
    from videos_longos import editar_episodio as ed
    from videos_longos.pedido_edicao import carregar_palavras

    arquivo = pasta / "episodio" / "_temp" / "previa" / "previa_10min.mp4"
    if not arquivo.exists():
        return []
    ctx = ed.preparar(pasta, "previa")
    if hasattr(ed, "com_costura"):  # 1.23.0 em diante; este codigo tambem roda com as versoes de antes
        ctx = ed.com_costura(ctx, perguntar=False)
        partes = ed.partes_do_episodio(ctx, segundos)
    else:
        partes = ed.partes_do_plano(ctx["plano"], segundos)
    fps, t = float(ctx["fps"]), 0.0
    cortes, esperados, efeitos, ficam, textos, lembranca, seguinte = [], [], [], [], 0, 0.0, -1
    for parte in partes:
        quadro, n, fade_ini, fade_fim, vel, continua_ini, _ = ed._parte(parte)
        extra = parte[7] if len(parte) > 7 else {}
        dur = n / fps / vel
        dividido = continua_ini and quadro == seguinte  # o mesmo trecho, em pedacos: nao e emenda
        seguinte = quadro + n if not extra.get("tipo") else -1
        if t and not dividido:
            cortes.append(t)
        if fade_ini:  # a emenda escurece e clareia de proposito
            esperados.append({"inicio": t - fade_ini, "fim": t + fade_ini, "tipo": "preto", "motivo": "emenda"})
        if extra.get("tipo") == "cartao":  # um quadro parado, com o texto por cima
            esperados.append({"inicio": t, "fim": t + dur, "tipo": "congelado", "motivo": "cartão"})
        efeitos += [t] * (vel != 1.0) + [t + f["a"] for f in extra.get("fx") or []]
        textos += len(extra.get("textos") or []) + (extra.get("tipo") == "cartao")
        if extra.get("tipo") == "recap":
            lembranca += dur
        elif not extra.get("tipo"):
            if dividido:
                ficam[-1] = (ficam[-1][0], (quadro + n) / fps)
            else:
                ficam.append((quadro / fps, (quadro + n) / fps))
        t += dur
    palavras = carregar_palavras(pasta)
    fim = ficam[-1][1] if ficam else 0.0
    saiu, k = 0.0, 0
    for a, b in palavras:  # as duas listas estao em ordem: uma passada so
        while k < len(ficam) and ficam[k][1] <= a:
            k += 1
        if a < fim and not (k < len(ficam) and ficam[k][0] < b):
            saiu += b - a
    pontos = [x for k, (a, b) in enumerate(ficam) for x in ([a] if k else []) + ([b] if k < len(ficam) - 1 else [])]
    return [{"chave": "previa", "titulo": f"Os primeiros {segundos / 60:g} minutos do episódio", "arquivo": str(arquivo),
             "cortes": cortes, "efeitos": efeitos, "marcas": [], "esperados": esperados,
             "extras": {"Palavras cortadas nas emendas": _palavras_cortadas(palavras, pontos),
                        "Fala que ficou de fora (min)": round(saiu / 60, 1),
                        "Cartões e textos na tela": textos, "Recapitulação (s)": round(lembranca, 1)}}]  # fmt: skip


def contar_serie(pasta: Path, _segundos: float) -> list:
    from nucleo.comum import ler_json

    out = []
    for v in (ler_json(pasta / "melhores.json", {}) or {}).get("videos") or []:
        esperados, fim, cortes = [], 0.0, []
        for m in v.get("momentos") or []:
            if m["inicio_video"] - fim > 0.05:  # entre dois momentos: a cartela (uma imagem parada, de proposito)
                esperados.append({"inicio": fim, "fim": m["inicio_video"], "motivo": "cartela"})
            if m["inicio_video"] > 0.05:
                cortes.append(m["inicio_video"])
            fim = max(fim, m["fim_video"])
        if v["duracao"] - fim > 0.05:
            esperados.append({"inicio": fim, "fim": v["duracao"] + 1, "motivo": "outro"})
        efeitos = v.get("efeitos")
        n_efeitos = sum(x for x in efeitos.values() if isinstance(x, int)) if isinstance(efeitos, dict) else 0
        minutos = sum(m["fim_video"] - m["inicio_video"] for m in v.get("momentos") or []) / 60
        out.append({"chave": v["id"], "titulo": f"{v['rotulo']}: {v['titulo']}", "arquivo": v["arquivo"],
                    "cortes": cortes, "efeitos": [], "n_efeitos": n_efeitos, "marcas": [], "esperados": esperados,
                    "extras": {"Momentos": len(v.get("momentos") or []), "Minutos de jogo": round(minutos, 1)}})  # fmt: skip
    return out


def contar(material: str, pasta: str, saida: str, segundos: str):
    from nucleo.comum import gravar_json

    funcao = {"shorts": contar_shorts, "episodio": contar_episodio, "serie": contar_serie}[material]
    gravar_json(Path(saida), funcao(Path(pasta), float(segundos)))


# ------------------------------------------------------------------ escolher os cortes de novo (gasta uso do Claude)
def escolher(pasta: str):
    import threading

    from interface_web.acoes import diretrizes
    from nucleo.comum import carregar_config
    from shorts.biblioteca import categorias_com_arquivos
    from shorts.cortes_com_claude import gerar_cortes, salvar_cortes

    def andou(parte, total, texto=""):
        print(f"[{parte}/{total}] {texto}", flush=True)

    p = Path(pasta)
    dados = gerar_cortes(p, p.name, carregar_config(), categorias_com_arquivos("efeito"), diretrizes(),
                         threading.Event(), andou, lambda texto, *a: print(texto, flush=True))  # fmt: skip
    salvar_cortes(p, dados)
    print(f"O Claude escolheu {len(dados['cortes'])} corte(s).")


# ------------------------------------------------------------------ material de amostra (videos de mentira dos testes)
def amostra(testes: str):
    """Cria na pasta de trabalho (de mentira) um projeto com cortes e edicao e uma serie de 3 episodios, sem o Claude."""
    import subprocess

    sys.path.insert(1, testes)
    import amostra_autoedit
    import amostra_playlist as ap

    from nucleo import comum
    from videos_longos import perfil_serie, serie_melhores

    serie = SERIE_AMOSTRA
    print("[1/3] Criando a live de amostra...", flush=True)
    a = amostra_autoedit.gerar(comum.PASTA_VIDEOS / f"{PROJETO_AMOSTRA}.mp4", 0.5)
    comum.salvar_config({"camera_area": a["camera_area"], "cor_por_falante": False, "retranscrever_cortes": "false"})
    pasta = comum.PASTA_SHORTS / PROJETO_AMOSTRA
    ap.gravar_transcricao(pasta, a["video"], a["palavras"], a["duracao"])
    comum.gravar_json(pasta / "cortes.json", {"versao": 3, "correcoes": {}, "cortes": [
        {"inicio": 1, "fim": 11, "titulo": "Com gancho", "nota": 9, "clima": "calmo", "abertura": {"inicio": 8, "fim": 10}},
        {"inicio": 60, "fim": 70, "titulo": "Direto ao ponto", "nota": 7, "clima": "engracado"}]})  # fmt: skip
    comum.gravar_json(pasta / "edicao.json", {"versao": 3, "titulo": "Episódio de amostra", "capitulos": [], "remover": [
        {"inicio": 15, "fim": 45, "motivo": "tela parada"}]})  # fmt: skip
    print("[2/3] Criando a série de amostra...", flush=True)
    pl = ap.gerar_playlist(comum.PASTA_VIDEOS, 3, 120.0, serie)
    comum.PASTA_OUTRO.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{120 - ap.OUTRO}", "-i", str(pl["arquivos"][0]), "-t",
                    f"{ap.OUTRO}", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                    str(comum.PASTA_OUTRO / "outro.mp4")], check=True)  # fmt: skip
    print("[3/3] Analisando a série de amostra...", flush=True)
    da_serie = serie_melhores.criar(pl["pasta"], serie)
    perfil_serie.salvar(serie, {**perfil_serie.carregar(serie), "duracao_alvo_min": 2})
    for f in serie_melhores.fontes(da_serie):
        serie_melhores.anotar_episodio(f, serie)
        ap.gravar_transcricao(f["pasta"], f["video"], ap.palavras_do_episodio(120.0), 120.0)
    serie_melhores.analisar(da_serie)


if __name__ == "__main__":
    vigiar_quem_chamou()
    pedido, resto = sys.argv[2], sys.argv[3:]
    isolar(Path(sys.argv[1]).resolve(), com_claude=pedido == "--escolher")
    if pedido.startswith("--"):
        from nucleo.comum import rodar

        funcao = {"--contar": contar, "--escolher": escolher, "--amostra": amostra}[pedido]
        rodar(lambda: funcao(*resto))
    else:
        import importlib.util
        import runpy

        if importlib.util.find_spec(pedido.split(".")[0]) is None or importlib.util.find_spec(pedido) is None:
            print("[ERRO] Esta versão do Studio ainda não tem essa função.")  # ex.: a serie so existe desde a 1.20.0
            sys.exit(1)
        sys.argv = [pedido, *resto]
        runpy.run_module(pedido, run_name="__main__", alter_sys=True)
