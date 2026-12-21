# MEDIR o "Melhores momentos" de uma playlist do jeito que o Studio faz HOJE (Fase 0 da 1.20.0), de ponta a ponta
# e com o ffmpeg de verdade: gera a playlist de amostra (testes/amostra_playlist.py) -> "Juntar partes" -> analisa a
# live juntada -> escolhe a versao "Melhores momentos" (a mesma acao da ponte) -> gera o episodio (com o outro do
# canal no fim) -> olha o video FINAL a cada 0,5 s e diz de qual parte veio cada pedaco (pela cor do quadrado).
# O teste lento (testes/test_1_20_0.py) usa isto; tambem roda sozinho e escreve o relatorio:
#   python testes/medir_playlist.py [duracao de cada episodio em s] [sinais|claude_falso]
import json
import os
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _claude_falso(serie: dict):
    """Um "Claude" que faz SO o que o pedido de hoje manda e acerta tudo: marca cada pico de cada episodio,
    "comecando um pouco antes (quando a situacao comeca) e terminando depois da reacao". E o melhor caso."""
    ja = []

    def pedir(pedido, validar):
        if ja:  # a transcricao pode vir em partes: os momentos vao so na 1a resposta
            return {"momentos": []}
        ja.append(1)
        momentos, notas = [], [9, 8, 7]
        for tipo, a, b, ep in serie["partes"]:
            if tipo == "pico":
                k = len([m for m in momentos if m["ep"] == ep])
                momentos.append({"inicio": a - 10.3, "fim": b + 4.7, "nota": notas[k % 3], "titulo": f"pico {ep}.{k + 1}",
                                 "ep": ep})  # fmt: skip
        resp = {"momentos": [{**m, "inicio": _hms(m["inicio"]), "fim": _hms(m["fim"])} for m in momentos]}
        assert not validar(resp)
        return resp

    return pedir


def _hms(t: float) -> str:
    t = int(round(t))
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def _cores_do_video(video: Path, passo: float = 0.5) -> list:
    """[(tempo, tipo)] do video final: a cor do quadrado de baixo a direita a cada 'passo' segundos."""
    import amostra_playlist as ap

    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf",
                        f"fps=1/{passo},crop=iw/4:ih/4:iw*5/8:ih*5/8,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24",
                        "-"], capture_output=True, check=True)  # fmt: skip
    px = r.stdout
    return [(round(k * passo, 2), ap.cor_mais_perto(px[3 * k : 3 * k + 3])) for k in range(len(px) // 3)]


def medir(base: Path, n_eps: int = 3, dur_ep: float = 180.0, claude: str = "sinais", gerar_video: bool = True) -> dict:
    """Roda o fluxo de hoje. claude = "sinais" (sem o Claude Code: o Studio escolhe pela quantidade de fala) ou
    "claude_falso" (o melhor caso: um "Claude" que so marca os picos de verdade). Precisa da pasta de trabalho
    temporaria (LOCALAPPDATA trocado) ANTES de importar o Studio."""
    import amostra_playlist as ap

    from autoedit import analisar
    from interface_web import automacao
    from nucleo import claude_local
    from nucleo.comum import PASTA_OUTRO, PASTA_SHORTS, carregar_config
    from videos_longos import juntar
    from videos_longos import pedido_edicao as pe

    base = Path(base)
    tempos = {}
    t = time.monotonic()
    pl = ap.gerar_playlist(base / "Área de Trabalho", n_eps, dur_ep)
    tempos["gerar_amostra"] = round(time.monotonic() - t, 1)

    t = time.monotonic()
    saida = juntar.nome_livre(pl["pasta"], juntar.nome_das_partes(pl["arquivos"]))
    juntar.juntar(saida, sorted(pl["arquivos"], key=juntar.ordem_natural))
    tempos["juntar"] = round(time.monotonic() - t, 1)

    PASTA_OUTRO.mkdir(parents=True, exist_ok=True)
    outro = PASTA_OUTRO / "outro.mp4"
    if not outro.exists():  # o outro do canal = o do fim de cada episodio; fica na pasta outro\\ antes de analisar
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur_ep - ap.OUTRO}", "-i", str(pl["arquivos"][0]),
                        "-t", f"{ap.OUTRO}", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(outro)],
                       check=True)  # fmt: skip
    nome = f"serie_{int(dur_ep)}s_{claude}"
    proj = PASTA_SHORTS / nome
    # como o Transcrever: com as divisas que o Juntar gravou (1.20.0)
    ap.gravar_transcricao(proj, saida, pl["palavras"], pl["duracao"], juntar.ler_partes(saida))
    intro1 = next((a, b) for tipo, a, b, _ in pl["partes"] if tipo == "intro")

    def fala(pedido, validar):  # o Claude acha "o trecho em que o streamer apresenta o episodio": o do ep. 1
        return {"papo_fora": [], "introducao": {"inicio": _hms(intro1[0]), "fim": _hms(intro1[1])}}

    def cenas(pedido, validar):  # tudo e gameplay (nao ha menu na amostra)
        return {"cenas": []}

    t = time.monotonic()
    disponivel = claude_local.disponivel
    claude_local.disponivel = lambda: False  # nunca chama o Claude de verdade (nem no PC que tem ele)
    try:
        r = analisar.analisar_longo(proj, pedir_cenas=cenas, pedir_fala=fala,
                                    pedir_melhores=_claude_falso(pl) if claude == "claude_falso" else None)  # fmt: skip
    finally:
        claude_local.disponivel = disponivel
    tempos["analisar"] = round(time.monotonic() - t, 1)
    versao = automacao.escolher_versao(nome, "melhores")  # a acao da ponte "escolher_versao"

    dados, erros, _ = pe.ler_edicao(proj, pl["duracao"])
    assert not erros, erros
    fps = Fraction(30)
    plano = pe.montar_plano(dados, pl["duracao"], fps, pe.carregar_palavras(proj), carregar_config())
    ficam = [(float(Fraction(q) / fps), float(Fraction(q + n) / fps)) for q, n in plano["trechos"]]
    palavras_cortadas = [w for w in pl["palavras"] for a, b in ficam
                         if (w["i"] < a < w["f"]) or (w["i"] < b < w["f"])]  # fmt: skip

    res = {"n_eps": n_eps, "dur_ep": dur_ep, "claude": claude, "partes": pl["partes"], "eps": pl["eps"],
           "momentos": json.loads((proj / "analise" / "melhores.json").read_text(encoding="utf-8"))["momentos"],
           "introducao": dados.get("introducao"), "versao": versao, "avisos": r["avisos"],
           "dur_original": pl["duracao"], "dur_plano": plano["dur_final"], "ficam": ficam,
           "por_tipo": {f"{k[0]}|{k[1]}": v for k, v in ap.segundos_por_tipo(pl["partes"], ficam).items()},
           "palavras_cortadas": len(palavras_cortadas), "projeto": str(proj), "tempos": tempos,
           "pedido_melhores": _pedido_de_hoje()}  # fmt: skip
    if not gerar_video:
        return res
    t = time.monotonic()
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    g = subprocess.run([sys.executable, "-m", "videos_longos.editar_episodio", str(proj)], cwd=RAIZ / "app", env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)  # fmt: skip
    tempos["gerar_episodio"] = round(time.monotonic() - t, 1)
    assert g.returncode == 0 and "[ERRO]" not in g.stdout, (g.stdout + g.stderr)[-3000:]
    video = next(f for f in (proj / "episodio").glob("*.mp4") if not f.name.startswith("_"))
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                       capture_output=True, text=True)  # fmt: skip
    res["dur_video"] = float(r.stdout.strip())
    cores = _cores_do_video(video)
    res["video_por_tipo"] = {tipo: round(0.5 * sum(1 for _, c in cores if c == tipo), 1) for tipo in
                             ("intro", "jogo", "despedida", "outro")}  # fmt: skip
    res["video_trechos"] = _trechos_seguidos(cores)
    res["video"] = str(video)
    return res


def _pedido_de_hoje() -> str:
    from autoedit import melhores_momentos

    return melhores_momentos.pedido("[00:00:00-00:00:05] fala galera")


def _trechos_seguidos(cores: list) -> list:
    """[(de, ate, tipo)] do video final, juntando as amostras seguidas do mesmo tipo."""
    out = []
    for t, tipo in cores:
        if out and out[-1][2] == tipo:
            out[-1] = (out[-1][0], t + 0.5, tipo)
        else:
            out.append((t, t + 0.5, tipo))
    return out


def _mmss(t: float) -> str:
    return f"{int(t) // 60:02d}:{t % 60:04.1f}"


def relatorio(res: dict) -> str:
    """O que entra no video, pedaco por pedaco (com o tipo de cada parte), e quanto tempo leva."""
    nomes = {"intro": "INTRO", "jogo": "gameplay", "pico": "PICO (momento bom)", "despedida": "DESPEDIDA",
             "outro": "OUTRO"}  # fmt: skip
    linhas = [f"### {res['n_eps']} episódios de {_mmss(res['dur_ep'])} · melhores momentos por: {res['claude']}", "",
              f"- Vídeo juntado: {_mmss(res['dur_original'])} · o que fica pelo plano: {_mmss(res['dur_plano'])}"
              + (f" · vídeo final (com o outro do canal): {_mmss(res['dur_video'])}" if "dur_video" in res else ""),
              f"- Tempo de cada passo (s): {res['tempos']}",
              f"- Introdução protegida pela análise: {res['introducao']}",
              f"- Palavras cortadas ao meio nas bordas: {res['palavras_cortadas']}", "",
              "| Trecho do vídeo juntado | Episódio | Parte |", "|---|---|---|"]  # fmt: skip
    for a, b in res["ficam"]:
        for tipo, pa, pb, ep in res["partes"]:
            x, y = max(a, pa), min(b, pb)
            if y - x > 0.05:
                linhas.append(f"| {_mmss(x)} – {_mmss(y)} | {ep} | {nomes[tipo]} |")
    soma = {}
    for chave, seg in res["por_tipo"].items():
        tipo = chave.split("|")[0]
        soma[tipo] = soma.get(tipo, 0) + seg
    total = {t: sum(b - a for tt, a, b, _ in res["partes"] if tt == t) for t in nomes}
    linhas += ["", "| Parte | Entrou | Existia | % |", "|---|---|---|---|"]
    for t in nomes:
        linhas.append(f"| {nomes[t]} | {soma.get(t, 0):.1f} s | {total[t]:.1f} s | "
                      f"{100 * soma.get(t, 0) / total[t] if total[t] else 0:.0f}% |")  # fmt: skip
    if "video_trechos" in res:
        linhas += ["", "Vídeo final, conferido pela cor de cada segundo (pedaços de 0,5 s):", ""]
        linhas.append(" → ".join(f"{_mmss(a)} {nomes[t]}" for a, b, t in res["video_trechos"]
                                 if t != "jogo" or b - a >= 1.0))  # fmt: skip
        linhas.append("")
        linhas.append(f"Segundos no vídeo final por parte: {res['video_por_tipo']}")
    return "\n".join(linhas)


def main():
    import tempfile

    args = sys.argv[1:]
    dur_ep = float(args[0]) if args else 180.0
    claude = args[1] if len(args) > 1 else "sinais"
    base = Path(tempfile.mkdtemp(prefix="medir_playlist_"))
    dados_app = base / "localappdata" / "FamosoZora Studio"
    dados_app.mkdir(parents=True)
    (dados_app / "ajustes.json").write_text(json.dumps({"pasta_trabalho": str(base / "trabalho")}), encoding="utf-8")
    os.environ["LOCALAPPDATA"] = str(base / "localappdata")
    sys.path.insert(0, str(RAIZ / "app"))
    sys.path.insert(0, str(RAIZ / "testes"))
    res = medir(base, 3, dur_ep, claude)
    (base / "resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(relatorio(res))
    print(f"\n(arquivos em {base})")


if __name__ == "__main__":
    main()
