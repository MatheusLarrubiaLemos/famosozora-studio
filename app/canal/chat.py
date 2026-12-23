# O CHAT DA LIVE (1.24.0): enquanto a live esta no ar, anota QUANDO chegou cada mensagem, se era risada e um codigo sorteado no
# lugar de quem escreveu. Nome, codigo do YouTube e texto NAO sao guardados: a conta dos picos (autoedit/chat_da_live.py) so
# precisa disto. Vem desligado (config "canal_chat") e faz parte das contas do Studio (canal_contas).
#
# <pasta de trabalho>\canal\chats\<codigo da live>.jsonl: a 1a linha e {"live", "inicio", "fim"}; as outras, {"q": hora, "a":
# autor sorteado, "r": 1 se riu}. Some em 30 dias (regra do YouTube para o que vem da API) e quando o canal e desligado.
# O chat e achado pela HORA: o video precisa ter o nome que o OBS da ("2026-12-22 20-00-03.mp4").
#
# Uso: python -m canal.chat     (acompanha a live que estiver no ar ate ela acabar)
import hashlib
import json
import re
import secrets
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from canal import api, comparar, login, videos
from nucleo.comum import carregar_config, rodar

PASTA = "chats"
VALE_DIAS = 30
A_CADA_S = 30  # o YouTube entrega de uma vez o que chegou desde a leitura anterior: ler mais depressa so gasta cota
DEVAGAR_S = 180
CUSTO = 5
RESERVA = 3000  # da cota do dia, para publicar e ler os numeros depois da live
FALHAS = 10  # leituras seguidas sem conseguir, antes de desistir
MENSAGEM = ("textMessageEvent", "superChatEvent")
ACABOU = ("liveChatEnded", "liveChatNotFound", "liveChatDisabled")
_dormir = time.sleep  # os testes trocam


def pasta() -> Path:
    return api.pasta_dados() / PASTA


def ligado(cfg: dict | None = None) -> bool:
    cfg = cfg if cfg is not None else carregar_config()
    return bool(cfg.get("canal_chat")) and comparar.ligadas(cfg)


def live_agora() -> dict | None:
    """{"live", "chat", "inicio"} da live que esta no ar com chat, ou None. Gasta 1 da cota."""
    r = api.chamar(
        "GET",
        api.YOUTUBE + "liveBroadcasts",
        {"part": "id,snippet", "broadcastStatus": "active", "broadcastType": "all"},
    )
    for i in r.get("items") or []:
        s = i.get("snippet") or {}
        if s.get("liveChatId") and s.get("actualStartTime") and re.fullmatch(r"[\w-]{6,20}", str(i.get("id"))):
            return {"live": i["id"], "chat": s["liveChatId"], "inicio": s["actualStartTime"]}
    return None


# ------------------------------------------------------------------ guardar
def _linhas(arq: Path) -> list:
    """Linha pela metade (o PC desligou) e ignorada."""
    out = []
    try:
        texto = arq.read_text(encoding="utf-8")
    except OSError:
        return out
    for linha in texto.splitlines():
        try:
            d = json.loads(linha)
        except ValueError:
            continue
        if isinstance(d, dict):
            out.append(d)
    return out


def _acrescentar(arq: Path, linhas: list):
    if linhas:
        with open(arq, "a", encoding="utf-8") as f:
            f.write("".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n" for x in linhas))


def _espera(resposta: dict) -> float:
    """Quanto esperar: o que o YouTube manda, e mais devagar quando a cota do dia esta acabando. 0 = parar."""
    sobra = api.COTA_DO_DIA - api.cota()["usou"] - RESERVA
    if sobra < CUSTO:
        return 0
    minimo = A_CADA_S if sobra > 2000 else DEVAGAR_S
    return max(minimo, float(resposta.get("pollingIntervalMillis") or 0) / 1000)


def acompanhar(avisar=print) -> int:
    """Le o chat da live que esta no ar ate ela acabar. Devolve quantas mensagens anotou (0 = nao ha live)."""
    from autoedit.chat_da_live import eh_riso

    live = live_agora()
    if not live:
        avisar("Nenhuma live com chat no ar agora.")
        return 0
    pasta().mkdir(parents=True, exist_ok=True)
    arq, sal = pasta() / f"{live['live']}.jsonl", secrets.token_hex(16)
    antigas = _linhas(arq)
    if not antigas:
        _acrescentar(arq, [{"live": live["live"], "inicio": live["inicio"]}])
    elif arq.read_bytes()[-1:] != b"\n":
        with open(arq, "a", encoding="utf-8") as f:
            f.write("\n")
    ultima = max(
        (videos.quando(x["q"]) for x in antigas if x.get("q")), default=None
    )  # o Studio fechou e abriu na mesma live
    pagina, quantas, falhas, retomando = None, 0, 0, bool(ultima)
    avisar("Acompanhando o chat da live. Só a hora e as risadas são anotadas.")
    while True:
        if not ligado():  # o dono desligou o chat (ou as contas) no meio da live
            avisar("O chat foi desligado: parei de ler.")
            break
        try:
            r = api.chamar("GET", api.YOUTUBE + "liveChat/messages", {"liveChatId": live["chat"], "part": "id,snippet", "maxResults": 2000,
                                                                     **({"pageToken": pagina} if pagina else {})})  # fmt: skip
            falhas = 0
        except api.ErroCanal as e:
            if e.motivo in ACABOU:
                break
            falhas += 1
            if e.motivo in ("quotaExceeded", "dailyLimitExceeded") or falhas >= FALHAS:
                avisar(f"Parei de ler o chat: {e}")
                break
            _dormir(A_CADA_S)
            continue
        if not login.situacao()["ligado"]:  # desligou o canal com este pedido no ar: nada do YouTube fica
            break
        novas = []
        for m in r.get("items") or []:
            s = m.get("snippet") or {}
            q = videos.quando(s.get("publishedAt"))
            if s.get("type") not in MENSAGEM or not q or (retomando and q <= ultima):
                continue
            autor = hashlib.sha256(f"{sal}{s.get('authorChannelId')}".encode()).hexdigest()[:10]
            novas.append(
                {"q": s["publishedAt"], "a": autor, **({"r": 1} if eh_riso(s.get("displayMessage") or "") else {})}
            )
        _acrescentar(arq, novas)
        quantas, retomando = quantas + len(novas), False
        pagina = r.get("nextPageToken") or pagina
        if r.get("offlineAt"):
            break
        espera = _espera(r)
        if not espera:
            avisar("Parei de ler o chat para sobrar cota do dia para publicar.")
            break
        _dormir(espera)
    if not login.situacao()["ligado"]:
        limpar_vencidos(tudo=True)
        return quantas
    _acrescentar(arq, [{"fim": datetime.now(UTC).isoformat(timespec="seconds")}])
    return quantas


# ------------------------------------------------------------------ usar e apagar
def _periodo(arq: Path) -> tuple:
    """(inicio, ultima mensagem) lendo so o comeco e o fim do arquivo."""
    with open(arq, "rb") as f:
        comeco = f.readline()
        f.seek(max(0, arq.stat().st_size - 600))
        fim = f.read().decode("utf-8", "replace").splitlines()
    datas = [videos.quando(json.loads(comeco).get("inicio"))]
    for linha in fim:
        try:
            d = json.loads(linha)
            datas.append(videos.quando(d.get("q")))
        except (ValueError, AttributeError):
            continue
    datas = [d for d in datas if d]
    return (datas[0], max(datas)) if datas else (None, None)


def do_projeto(pasta_projeto: Path) -> list:
    """[(segundo do video, autor, riu)] do chat que aconteceu durante a gravacao deste projeto, ou []."""
    from autoedit.marcador import inicio_pelo_nome
    from nucleo.comum import ler_json

    if not pasta().is_dir():
        return []
    projeto = ler_json(Path(pasta_projeto) / "projeto.json", {}) or {}
    comeco, dura = inicio_pelo_nome(Path(str(projeto.get("video") or ""))), float(projeto.get("duracao") or 0)
    if not comeco or dura <= 0:
        return []
    comeco = comeco.astimezone(UTC)  # o OBS escreve a hora deste PC
    fim, out = comeco + timedelta(seconds=dura), []
    for arq in sorted(pasta().glob("*.jsonl")):
        try:
            a, b = _periodo(arq)
        except (OSError, ValueError, AttributeError):
            continue
        if not a or a > fim or b < comeco:
            continue
        for x in _linhas(arq):
            q = videos.quando(x.get("q"))
            if q and comeco <= q <= fim + timedelta(minutes=2):
                out.append(((q - comeco).total_seconds(), str(x.get("a") or ""), bool(x.get("r"))))
    return sorted(out)


def limpar_vencidos(agora: datetime | None = None, tudo: bool = False) -> int:
    """Apaga os chats com mais de 30 dias (tudo=True: todos). Devolve quantos."""
    limite, quantos = (agora or datetime.now(UTC)) - timedelta(days=VALE_DIAS), 0
    for arq in pasta().glob("*.jsonl") if pasta().is_dir() else []:
        try:
            if tudo or datetime.fromtimestamp(arq.stat().st_mtime, UTC) < limite:
                arq.unlink()
                quantos += 1
        except OSError:
            continue
    return quantos


def main():
    print(f"Pronto: {acompanhar()} mensagens contadas.")


if __name__ == "__main__":
    rodar(main)
