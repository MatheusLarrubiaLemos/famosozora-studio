# Cria uma LIVE DE DEMONSTRACAO para os prototipos da interface nova (Electron, Tauri e pywebview).
# Serve para ver o editor funcionando mesmo num PC sem nenhuma live analisada.
# O video e gerado pelo ffmpeg (o mesmo de testes/amostra_autoedit.py: fala, silencio, tela preta, menu, jogo) e
# depois passa pela analise DE VERDADE do Auto-Edit (sem o Claude): versao leve, onda do som, miniaturas e cortes.
# Tudo fica numa pasta separada (%LOCALAPPDATA%\FamosoZora Studio\prototipo_demo): nao mexe nos seus projetos.
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]  # pasta do GitHub
sys.path.insert(0, str(RAIZ / "app"))
sys.path.insert(0, str(RAIZ / "testes"))

from nucleo.comum import DADOS_APP, gravar_json  # noqa: E402

PASTA_DEMO = DADOS_APP / "prototipo_demo"
NOME_DEMO = "Live de demonstração"
ESCALA = 4  # 4 x ~3 min = ~12 min de video


def pasta_projeto_demo() -> Path:
    return PASTA_DEMO / "shorts" / NOME_DEMO


def demo_pronta() -> bool:
    pasta = pasta_projeto_demo()
    return (pasta / "edicao.json").exists() and (pasta / "analise" / "proxy.mp4").exists()


def criar_demo(avisar=print) -> Path:
    """Gera o video e analisa (so na primeira vez; depois so devolve a pasta)."""
    import subprocess
    import types

    import amostra_autoedit

    from autoedit import analisar
    from nucleo.video import SEM_JANELA

    # o gerador de amostra e dos testes: aqui ele roda sem abrir a janela preta do ffmpeg no Windows
    rodar = subprocess.run
    amostra_autoedit.subprocess = types.SimpleNamespace(
        run=lambda cmd, **kw: rodar(cmd, creationflags=SEM_JANELA, **kw)
    )

    pasta = pasta_projeto_demo()
    if demo_pronta():
        return pasta
    pasta.mkdir(parents=True, exist_ok=True)
    avisar("Criando o vídeo de demonstração (só na primeira vez, leva uns segundos)...")
    amostra = amostra_autoedit.gerar(PASTA_DEMO / "videos" / "live_demo.mp4", escala=ESCALA)
    gravar_json(pasta / "projeto.json", {"video": str(amostra["video"]), "duracao": amostra["duracao"],
                                         "camera_area": amostra["camera_area"]})  # fmt: skip
    segs = [{"inicio": w["i"], "fim": w["f"], "texto": w["p"], "palavras": [w]} for w in amostra["palavras"]]
    gravar_json(pasta / "transcricao.json", {"segmentos": segs})
    (pasta / "transcricao_para_claude.txt").write_text("[00:00:00-00:02:00] fala\n", encoding="utf-8")
    avisar("Analisando a live de demonstração (Auto-Edit, sem o Claude)...")
    analisar.analisar_longo(pasta, usar_claude=False, avisar=avisar)
    # um capitulo e um marcador, para a timeline mostrar a faixa de marcadores
    arq = pasta / "edicao.json"
    dados = json.loads(arq.read_text(encoding="utf-8"))
    dados.setdefault("marcadores", []).extend([
        {"tempo": 60.0, "tipo": "capitulo", "texto": "Começo da gameplay"},
        {"tempo": amostra["duracao"] - 90, "tipo": "short", "texto": "Momento bom para Short"},
    ])  # fmt: skip
    # um trecho acelerado (jogo sem fala), como se voce tivesse marcado a mao, para a faixa azul aparecer
    ini_jogo = [a for nome, a, _ in amostra_autoedit.partes(ESCALA) if nome == "jogo_sem_fala"][0]
    dados.setdefault("trechos", []).append({"inicio": ini_jogo + 30, "fim": ini_jogo + 100, "acao": "acelerar",
                                            "velocidade": 2.0, "motivo": "manual", "origem": "manual"})  # fmt: skip
    gravar_json(arq, dados)
    return pasta


if __name__ == "__main__":
    print(criar_demo())
