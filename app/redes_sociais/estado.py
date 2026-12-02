# O que ja foi postado onde, no TikTok e no Instagram: <pasta de trabalho>\configuracoes\redes_sociais.json, ao lado
# da fila do YouTube (fila_publicacao.json), com os mesmos "id". Dois programas mexem nele ao mesmo tempo (a aba e o
# processo do robo): toda mudanca passa por alterar(), que pega uma trava curta, le, muda e grava de uma vez.
#
# Situacao (status) de cada rede de cada Short:
#   pendente      -> ainda nao tentou
#   postando      -> o robo esta nele agora
#   postado       -> deu certo
#   erro          -> deu errado ANTES de clicar em Publicar/Compartilhar: nada foi publicado (pode tentar de novo)
#   conferir      -> clicou em Publicar mas nao viu a confirmacao: PODE ESTAR NO AR (voce decide pelo botao direito)
#   precisa_login -> o login venceu
#   pulado        -> voce escolheu nao postar nessa rede
import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

from nucleo.comum import DADOS_APP, PASTA_FILA, gravar_json, ler_json

VERSAO = 1
REDES = ("tiktok", "instagram")
NOME_REDE = {"tiktok": "TikTok", "instagram": "Reels"}
STATUS = ("pendente", "postando", "postado", "erro", "conferir", "precisa_login", "pulado")
# os passos do robo, na ordem. "publicar_clicado" e gravado ANTES do clique em Publicar/Compartilhar.
PASSOS = ("abrir", "enviar_arquivo", "esperar_envio", "legenda", "opcoes", "publicar_clicado", "confirmar")
DEPOIS_DO_CLIQUE = ("publicar_clicado", "confirmar")
BATIDA_MORTA_MIN = 3  # "postando" sem noticia do robo ha mais que isso (e sem robo rodando) = o robo morreu
TRAVA_VALIDADE_S = 10

PASTA_ROBO = DADOS_APP / "redes_sociais"  # perfil do navegador, prints e a trava do robo (so neste PC)


def arquivo() -> Path:
    return PASTA_FILA / "redes_sociais.json"


def agora_txt() -> str:
    return datetime.now().isoformat(timespec="seconds")


def rede_vazia() -> dict:
    return {"status": "pendente", "passo": "", "tentativas": 0, "erro": "", "link": "", "postado_em": "", "print": "",
            "batida": ""}  # fmt: skip


def vazio() -> dict:
    return {"versao": VERSAO, "itens": {},
            "contas": {r: {"conectado": False, "conferido_em": ""} for r in REDES}, "postados_por_dia": {}}  # fmt: skip


def item_vazio(id_: str) -> dict:
    item = {"id": id_, "projeto": "", "video": "", "titulo": "", "horario_youtube": "", "link_youtube": "",
            "legenda_editada": None, "avisado": False, "escondido": False}  # fmt: skip
    for r in REDES:
        item[r] = rede_vazia()
    return item


def migrar(dados) -> tuple:
    """Leva o arquivo para a versao atual (completa o que faltar). Devolve (dados, mudou?)."""
    if not isinstance(dados, dict):
        return vazio(), True
    novo = json.loads(json.dumps(dados))
    mudou = novo.get("versao") != VERSAO
    novo["versao"] = VERSAO
    base = vazio()
    for chave in ("itens", "contas", "postados_por_dia"):
        if not isinstance(novo.get(chave), dict):
            novo[chave] = base[chave]
            mudou = True
    for r in REDES:
        if not isinstance(novo["contas"].get(r), dict):
            novo["contas"][r] = base["contas"][r]
            mudou = True
    for id_, item in list(novo["itens"].items()):
        if not isinstance(item, dict):
            del novo["itens"][id_]
            mudou = True
            continue
        completo = item_vazio(id_)
        for k, v in completo.items():
            if k not in item:
                item[k] = v
                mudou = True
        for r in REDES:
            if not isinstance(item.get(r), dict):
                item[r] = rede_vazia()
                mudou = True
            for k, v in rede_vazia().items():
                if k not in item[r]:
                    item[r][k] = v
                    mudou = True
    return novo, mudou


def _ler_sem_trava() -> dict:
    arq = arquivo()
    dados = ler_json(arq, None)
    if dados is None:
        if arq.exists():  # arquivo estragado: guarda uma copia e comeca um novo (igual a fila)
            try:
                arq.replace(arq.with_suffix(".estragado.json"))
            except OSError:
                pass
        return vazio()
    novo, mudou = migrar(dados)
    if mudou and isinstance(dados, dict) and dados.get("versao") not in (None, VERSAO):  # versao antiga: guarda copia
        bak = arq.with_suffix(".bak.json")
        if not bak.exists():
            try:
                bak.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError:
                pass
    return novo


def ler() -> dict:
    """So le (sem trava): para mostrar na tela."""
    return _ler_sem_trava()


class Trava:
    """Trava curta do arquivo (redes_sociais.json.trava): so um programa grava de cada vez.
    Criada com O_CREAT | O_EXCL (se ja existe, outro esta gravando). Trava com mais de 10 s = esquecida: apaga."""

    def __init__(self, arq: Path, espera_s: float = 15.0):
        self.arq = arq
        self.espera_s = espera_s

    def __enter__(self):
        self.arq.parent.mkdir(parents=True, exist_ok=True)
        fim = time.monotonic() + self.espera_s
        while True:
            try:
                fd = os.open(str(self.arq), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    if time.time() - self.arq.stat().st_mtime > TRAVA_VALIDADE_S:
                        self.arq.unlink(missing_ok=True)
                        continue
                except OSError:
                    pass
                if time.monotonic() > fim:
                    raise TimeoutError("o arquivo das redes sociais ficou travado") from None
                time.sleep(0.05)

    def __exit__(self, *_):
        try:
            self.arq.unlink(missing_ok=True)
        except OSError:
            pass


def alterar(funcao):
    """Pega a trava, le o arquivo, chama funcao(dados) (que muda os dados) e grava. Devolve o que funcao devolver."""
    arq = arquivo()
    with Trava(arq.with_name(arq.name + ".trava")):
        dados = _ler_sem_trava()
        resultado = funcao(dados)
        arq.parent.mkdir(parents=True, exist_ok=True)
        gravar_json(arq, dados)
    return resultado


def garantir_item(dados: dict, fila_item: dict) -> dict:
    """O item deste Short no estado (cria se faltar) com os dados atuais da fila do YouTube."""
    id_ = fila_item["id"]
    item = dados["itens"].get(id_)
    if item is None:
        item = dados["itens"][id_] = item_vazio(id_)
    item.update(projeto=fila_item.get("projeto", ""), video=fila_item.get("video", ""),
                titulo=fila_item.get("titulo", ""), horario_youtube=fila_item.get("horario", ""),
                link_youtube=fila_item.get("link", ""))  # fmt: skip
    return item


def rede(dados: dict, id_: str, nome: str) -> dict:
    item = dados["itens"].get(id_) or dados["itens"].setdefault(id_, item_vazio(id_))
    return item[nome]


def marcar(id_: str, nome: str, **campos):
    """Muda campos de uma rede de um Short (com a trava)."""

    def mudar(dados):
        rede(dados, id_, nome).update(campos)

    alterar(mudar)


def marcar_item(id_: str, **campos):
    def mudar(dados):
        item = dados["itens"].get(id_) or dados["itens"].setdefault(id_, item_vazio(id_))
        item.update(campos)

    alterar(mudar)


def marcar_conta(nome: str, conectado: bool):
    def mudar(dados):
        dados["contas"][nome] = {"conectado": bool(conectado), "conferido_em": agora_txt()}

    alterar(mudar)


def contar_postado(dados: dict, nome: str, dia: str | None = None):
    dia = dia or datetime.now().strftime("%Y-%m-%d")
    contagem = dados["postados_por_dia"].setdefault(dia, {})
    contagem[nome] = int(contagem.get(nome, 0)) + 1
    # guarda so os ultimos 30 dias
    for velho in sorted(dados["postados_por_dia"])[:-30]:
        del dados["postados_por_dia"][velho]


def postados_hoje(dados: dict, nome: str, dia: str | None = None) -> int:
    dia = dia or datetime.now().strftime("%Y-%m-%d")
    return int((dados.get("postados_por_dia", {}).get(dia) or {}).get(nome, 0))


# ------------------------------------------------------------------ robo que morreu no meio
def situacao_de_robo_morto(passo: str) -> tuple:
    """Se o robo parou no meio deste passo: (status, erro)."""
    if passo in DEPOIS_DO_CLIQUE:
        return "conferir", "o robô parou depois de clicar em publicar: confira se está no ar"
    return "erro", "o robô parou no meio; nada foi publicado"


def consertar_robos_mortos(robo_rodando: bool, referencia: datetime | None = None) -> list:
    """'postando' sem noticia do robo ha mais de 3 min e nenhum robo rodando: antes do clique vira erro, depois do
    clique vira conferir. Devolve [(id, rede, novo status)]."""
    if robo_rodando:
        return []
    ref = referencia or datetime.now()
    mudados = []

    def mudar(dados):
        for id_, item in dados["itens"].items():
            for r in REDES:
                info = item[r]
                if info.get("status") != "postando":
                    continue
                try:
                    batida = datetime.fromisoformat(info.get("batida") or "")
                except ValueError:
                    batida = datetime.min
                if ref - batida < timedelta(minutes=BATIDA_MORTA_MIN):
                    continue
                status, erro = situacao_de_robo_morto(info.get("passo", ""))
                info.update(status=status, erro=erro)
                mudados.append((id_, r, status))

    atual = ler()
    if not any(i[r].get("status") == "postando" for i in atual["itens"].values() for r in REDES):
        return []
    alterar(mudar)
    return mudados


# ------------------------------------------------------------------ a trava do robo (so um robo por vez)
def arquivo_trava_robo() -> Path:
    return PASTA_ROBO / "robo.trava"


def pid_vivo(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        kernel = ctypes.windll.kernel32
        h = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        codigo = ctypes.c_ulong()
        ok = kernel.GetExitCodeProcess(h, ctypes.byref(codigo))
        kernel.CloseHandle(h)
        return bool(ok) and codigo.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def robo_rodando() -> bool:
    """Tem um robo vivo agora? (a trava existe e o processo dela esta vivo)"""
    arq = arquivo_trava_robo()
    try:
        pid = int(arq.read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        return False
    return pid == os.getpid() or pid_vivo(pid)


def pegar_trava_robo() -> bool:
    """Pega a trava do robo para este processo. False = outro robo vivo esta rodando."""
    arq = arquivo_trava_robo()
    arq.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(str(arq), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return True
        except FileExistsError:
            try:
                pid = int(arq.read_text(encoding="utf-8").strip() or 0)
            except (OSError, ValueError):
                pid = 0
            if pid == os.getpid():
                return True
            if pid_vivo(pid):
                return False
            arq.unlink(missing_ok=True)  # trava de um robo que ja morreu
    return False


def soltar_trava_robo():
    arq = arquivo_trava_robo()
    try:
        if int(arq.read_text(encoding="utf-8").strip() or 0) == os.getpid():
            arq.unlink(missing_ok=True)
    except (OSError, ValueError):
        pass
