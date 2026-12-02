# O processo do botao "Postar no TikTok e Reels" (roda separado da tela, pelo rodar_script: a tela Tarefa mostra o
# andamento, o "Parar" funciona e o Studio pergunta antes de fechar com ele rodando).
#   python -m redes_sociais.postar <id> [<id> ...] [--redes tiktok,instagram] [--ensaio]
#   python -m redes_sociais.postar --teste tiktok|instagram     ("Testar sem postar" da tela Contas: sempre ensaio)
# Para cada Short, na ordem: confere o video e o limite do dia, e posta em cada rede (TikTok primeiro) com UM navegador
# so. Pula a rede que ja esta postado, pulado ou conferir (essa espera a sua decisao). "erro" antes do clique tenta de
# novo ate "redes_sociais_tentativas". Grava o estado depois de cada rede. Nunca usa input().
# Codigo de saida: 0 = tudo certo; 1 = alguma rede deu erro, conferir ou precisa_login.
import random
import subprocess
import sys
import threading
import time
from datetime import datetime

from nucleo.comum import carregar_config, rodar
from nucleo.registro import registrar
from redes_sociais import estado, legenda, lista, navegador
from redes_sociais.estado import NOME_REDE, REDES

BATIDA_S = 10
LEGENDA_TESTE = ("Teste do robô do FamosoZora Studio 🎮 (nada é publicado)\n\nAção, emoção e acentuação: ç ã é ô ü\n"
                 "▶ Vídeo completo no canal: https://www.youtube.com/@famosozora\n\n#famosozora #gameplay #teste")  # fmt: skip


def dizer(texto: str):
    # (nenhuma linha pode terminar em ": " ou "? ": a tela Tarefa acharia que e uma pergunta)
    print(texto.rstrip(), flush=True)


def modulo_da_rede(nome: str):
    from redes_sociais import instagram, tiktok

    return tiktok if nome == "tiktok" else instagram


class Batida:
    """De ~10 em 10 s grava "o robo esta vivo" (batida) no estado, enquanto uma rede esta sendo postada."""

    def __init__(self, id_: str, nome: str):
        self.id_, self.nome = id_, nome
        self.parar = threading.Event()
        self.linha = threading.Thread(target=self._rodar, daemon=True)

    def _rodar(self):
        while not self.parar.wait(BATIDA_S):
            try:
                estado.marcar(self.id_, self.nome, batida=estado.agora_txt())
            except Exception:
                pass

    def __enter__(self):
        self.linha.start()
        return self

    def __exit__(self, *_):
        self.parar.set()


def postar_rede(robo, fila_item: dict, video, nome: str, modo: str, cfg: dict, prefixo: str):
    """Posta UMA rede de UM Short, com as novas tentativas (so para erro antes do clique). Devolve o Resultado."""
    id_ = fila_item["id"]
    texto, avisos = legenda.para_item(fila_item, estado.ler()["itens"].get(id_), nome)
    for aviso in avisos:
        dizer(f"{prefixo} {NOME_REDE[nome]}: {aviso}")
    maximo = max(1, int(cfg.get("redes_sociais_tentativas") or 2))
    resultado = None
    for tentativa in range(1, maximo + 1):
        def mudar(dados, tentativa=tentativa):
            info = estado.rede(dados, id_, nome)
            info.update(status="postando", passo="", erro="", batida=estado.agora_txt(),
                        tentativas=int(info.get("tentativas") or 0) + 1)  # fmt: skip

        estado.alterar(mudar)

        def marcar_passo(passo, prefixo=prefixo):
            estado.marcar(id_, nome, passo=passo, batida=estado.agora_txt())
            registrar(f"redes sociais: {nome}: passo {passo}")
            dizer(f"{prefixo} {NOME_REDE[nome]}: {TEXTO_PASSO.get(passo, passo)}")

        with Batida(id_, nome):
            resultado = modulo_da_rede(nome).postar(robo, video, texto, modo, marcar_passo,
                                                    lambda t, p=prefixo: dizer(f"{p} {t}"))  # fmt: skip
        if resultado.status == "erro" and resultado.passo not in estado.DEPOIS_DO_CLIQUE and tentativa < maximo:
            dizer(f"{prefixo} {NOME_REDE[nome]}: deu erro ({resultado.erro}). Tento de novo em instantes.")
            time.sleep(random.uniform(20, 40))
            continue
        break
    gravar_resultado(id_, nome, resultado)
    return resultado


def gravar_resultado(id_: str, nome: str, r):
    def mudar(dados):
        info = estado.rede(dados, id_, nome)
        if r.status == "ensaio_ok":  # o ensaio nao publica: o Short continua pendente
            info.update(status="pendente", passo="", erro="", batida=estado.agora_txt())
            return
        info.update(status=r.status, passo=r.passo, erro=r.erro, batida=estado.agora_txt())
        if r.print:
            info["print"] = r.print
        if r.status == "postado":
            info.update(postado_em=estado.agora_txt(), link=r.link or "", erro="")
            estado.contar_postado(dados, nome)
        if r.status == "precisa_login":
            dados["contas"][nome] = {"conectado": False, "conferido_em": estado.agora_txt()}

    estado.alterar(mudar)
    registrar(f"redes sociais: {nome}: terminou com {r.status} (passo {r.passo})")


TEXTO_PASSO = {"abrir": "abrindo o site...", "enviar_arquivo": "enviando o vídeo...", "esperar_envio": "esperando o vídeo subir...",
               "legenda": "escrevendo a legenda...", "opcoes": "conferindo as opções...",
               "publicar_clicado": "publicando...", "confirmar": "esperando a confirmação..."}  # fmt: skip


def rodar_postagem(ids: list, redes_pedidas: list | None, ensaio: bool) -> int:
    from publicacao import fila

    cfg = carregar_config()
    if not cfg.get("redes_sociais_ativo", True):
        dizer("A aba Reels e TikTok está desligada (redes_sociais_ativo no config.json).")
        return 1
    ativas = [r for r in (redes_pedidas or cfg.get("redes_sociais_redes") or list(REDES)) if r in REDES]
    modo = "ensaio" if ensaio else ("assistido" if cfg.get("redes_sociais_modo") == "assistido" else "automatico")
    maximo_dia = max(1, int(cfg.get("redes_sociais_maximo_por_dia") or 3))
    trabalho = []
    for id_ in ids:
        f = fila.pegar(id_)
        if not f:
            dizer(f"O Short {id_} não está mais na fila do YouTube: pulei.")
            continue
        estado.alterar(lambda dados, f=f: estado.garantir_item(dados, f))
        trabalho.append(f)
    if not trabalho:
        dizer("Nada para postar.")
        return 1
    erros = 0
    total = len(trabalho)
    sem_login = set()
    try:
        with navegador.abrir(cfg.get("redes_sociais_navegador") or "auto",
                             minimizada=cfg.get("redes_sociais_janela") == "minimizada", avisar=dizer) as robo:  # fmt: skip
            for k, f in enumerate(trabalho, 1):
                prefixo = f"[{k}/{total}]"
                dizer(f"{prefixo} {f['titulo'][:60]}")
                video = lista.video_do_item(f)
                if video is None:
                    dizer(f"{prefixo} vídeo não encontrado (nem em prontos nem no pacote): pulei.")
                    for nome in ativas:
                        estado.marcar(f["id"], nome, status="erro", erro="vídeo não encontrado", passo="")
                    erros += 1
                    continue
                atual = estado.ler()["itens"].get(f["id"]) or estado.item_vazio(f["id"])
                postou_algo = False
                for nome in ativas:
                    st = atual[nome].get("status")
                    if st not in ("pendente", "erro", "precisa_login"):
                        dizer(f"{prefixo} {NOME_REDE[nome]}: {st} — pulei.")
                        continue
                    if nome in sem_login:
                        continue
                    if not ensaio and estado.postados_hoje(estado.ler(), nome) >= maximo_dia:
                        dizer(f"{prefixo} {NOME_REDE[nome]}: hoje já foram {maximo_dia} (o limite do dia). Pulei.")
                        continue
                    if not robo.aberto():
                        dizer("A janela do robô foi fechada. Parei.")
                        return 1
                    r = postar_rede(robo, f, video, nome, modo, cfg, prefixo)
                    postou_algo = True
                    dizer(f"{prefixo} {NOME_REDE[nome]}: {TEXTO_FIM.get(r.status, r.status)}"
                          + (f" — {r.erro}" if r.erro else ""))  # fmt: skip
                    if r.status == "precisa_login":
                        sem_login.add(nome)
                    if r.status not in ("postado", "ensaio_ok"):
                        erros += 1
                if postou_algo and k < total:
                    espera = random.uniform(60, 180)
                    dizer(f"{prefixo} Pausa de {espera / 60:.1f} min antes do próximo (para não parecer robô).")
                    time.sleep(espera)
    except navegador.RoboOcupado as e:
        dizer(str(e))
        return 1
    except RuntimeError as e:
        dizer(str(e))
        registrar(f"redes sociais: nao abriu o navegador: {e}")
        return 1
    dizer("Pronto." if not erros else "Terminou, mas algo precisa da sua atenção (veja a aba Reels e TikTok).")
    return 1 if erros else 0


TEXTO_FIM = {"postado": "✓ postado", "erro": "⚠ erro (nada foi publicado)", "conferir": "? confira se está no ar",
             "precisa_login": "entre de novo na conta (⚙ Contas)", "ensaio_ok": "ensaio ok (nada foi publicado)"}  # fmt: skip


def video_de_teste():
    """O teste.mp4 do "Testar sem postar": 6 s, em pe, barras coloridas + um tom."""
    from nucleo.video import SEM_JANELA

    destino = estado.PASTA_ROBO / "teste.mp4"
    if destino.is_file() and destino.stat().st_size > 10000:
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
           "testsrc2=size=1080x1920:rate=30:duration=6", "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags",
           "+faststart", str(destino)]  # fmt: skip
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=SEM_JANELA)
    if r.returncode != 0 or not destino.is_file():
        raise RuntimeError("não consegui gerar o vídeo de teste (ffmpeg)")
    return destino


def rodar_teste(nome: str) -> int:
    cfg = carregar_config()
    dizer(f"[1/1] Testar sem postar no {NOME_REDE[nome]}: o robô faz tudo e para antes de publicar.")
    try:
        video = video_de_teste()
        with navegador.abrir(cfg.get("redes_sociais_navegador") or "auto",
                             minimizada=cfg.get("redes_sociais_janela") == "minimizada", avisar=dizer) as robo:  # fmt: skip
            r = modulo_da_rede(nome).postar(robo, video, LEGENDA_TESTE, "ensaio",
                                            lambda p: dizer(f"[1/1] {NOME_REDE[nome]}: {TEXTO_PASSO.get(p, p)}"), dizer)  # fmt: skip
            if r.status == "precisa_login":
                estado.marcar_conta(nome, False)
            elif robo.logado(nome):
                estado.marcar_conta(nome, True)
    except (navegador.RoboOcupado, RuntimeError) as e:
        dizer(str(e))
        return 1
    dizer(f"[1/1] {NOME_REDE[nome]}: {TEXTO_FIM.get(r.status, r.status)}" + (f" — {r.erro}" if r.erro else ""))
    return 0 if r.status == "ensaio_ok" else 1


def main():
    args = sys.argv[1:]
    if "--teste" in args:
        k = args.index("--teste")
        nome = args[k + 1] if k + 1 < len(args) else ""
        if nome not in REDES:
            dizer("Use: --teste tiktok  ou  --teste instagram")
            sys.exit(1)
        sys.exit(rodar_teste(nome))
    redes_pedidas = None
    if "--redes" in args:
        k = args.index("--redes")
        redes_pedidas = [r.strip() for r in (args[k + 1] if k + 1 < len(args) else "").split(",") if r.strip()]
        del args[k : k + 2]
    ensaio = "--ensaio" in args
    ids = [a for a in args if not a.startswith("--")]
    dizer(f"Robô do Studio começou às {datetime.now():%H:%M}. A janela do robô vai abrir (não precisa mexer nela).")
    sys.exit(rodar_postagem(ids, redes_pedidas, ensaio))


if __name__ == "__main__":
    rodar(main)
