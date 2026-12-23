# O ENVIO DIRETO (1.24.0): o proprio Studio manda o video para o YouTube, sem ninguem arrastar arquivo no navegador.
# O que nunca muda:
#   - o video SEMPRE sobe como "privado" (sem dizer nada, a API publica na hora);
#   - a data so e marcada no FIM, depois da thumb e da playlist, e so se ainda estiver no futuro (data que ja passou o
#     YouTube nao recusa: ele publica na hora);
#   - nunca sobe duas vezes: o envio que parou continua de onde estava e, antes de comecar um, o Studio confere se o mesmo
#     arquivo ja nao esta no canal.
# Quem confirma e o dono, na tela de revisao: aqui so vai o que a tela marcou na fila ("enviando", modo "direto"). O que cada
# video ja fez fica no pacote dele (envio.json) e, no fim, sai o resultado.json, igual ao que o Claude grava: a fila le de la.
# O endereco de um envio pela metade vale como senha: fica no cofre.
# Uso: python -m canal.envio            manda o que esta marcado
#      python -m canal.envio --teste    manda um video de 5 segundos, privado, para provar que funciona
import contextlib
import hashlib
import json
import os
import sys
import time
import unicodedata
import urllib.parse
from datetime import UTC, datetime, timedelta
from pathlib import Path

from canal import api, cofre, login, videos
from canal.api import ErroCanal
from canal.login import PrecisaEntrar
from nucleo.comum import CANAL_URL, LINK_DO_LONGO, com_ingles, gravar_json, ler_json, rodar
from nucleo.trava import presa, trava
from publicacao import fila, ligacoes
from publicacao.horario import agora, em_brasilia, texto_horario

# no pacote de cada video: {"id" (na fila), "codigo", "tamanho", "feito": [passos], "marcado": horario, "avisos": {passo: motivo}}
ESTADO = "envio.json"
TESTE = "teste_do_envio.json"  # em <pasta de trabalho>\canal: {"em", "codigo", "link", "avisos"}
TRAVA = "envio.trava"  # em <pasta de trabalho>\canal: presa enquanto um processo envia
SESSOES = "envios"  # no cofre: {chave: {"endereco", "marca", "em"}}
SESSAO_DIAS = 6  # o YouTube guarda um envio pela metade por alguns dias; depois disso, comeca de novo
PEDACO = 8 * 1024 * 1024  # o YouTube quer multiplos de 256 KB, todos iguais menos o ultimo
PEDACO_LIMITADO = 1024 * 1024  # com limite de velocidade: pedacos pequenos, para nao engasgar a live
TEMPO_PEDACO = 600  # segundos para um pedaco subir (da para internet de 0,1 Mb/s)
QUEDAS = 12  # quedas seguidas, sem andar nada, antes de desistir (uns 8 minutos)
FOLGA_MIN = 3  # faltando menos que isto para o horario, a data ja nao e "no futuro"
ESPERA_THUMB_S, OLHAR_THUMB_S = (
    900,
    20,
)  # a thumb de Short: quanto esperar o YouTube processar, e de quanto em quanto tempo olhar
CATEGORIA, LINGUA = "20", "pt-BR"  # Jogos
LIMITE_TAGS = 500
PRIVADO, PUBLICADO_SEM_PEDIR = "private", "publicadoSemPedir"
# erros que vao se repetir em todos os videos: para tudo e deixa os outros para depois
PARA_TUDO = ("quotaExceeded", "dailyLimitExceeded", "uploadLimitExceeded", "youtubeSignupRequired", "accessNotConfigured",
             "SERVICE_DISABLED", PUBLICADO_SEM_PEDIR)  # fmt: skip
RECUSOU = {"duplicate": "é igual a um vídeo que já está no canal", "length": "é comprido demais para este canal",
           "invalidFile": "o arquivo não abre", "emptyFile": "o arquivo está vazio", "codec": "o formato não é aceito",
           "conversion": "o YouTube não conseguiu converter o arquivo", "copyright": "foi barrado por direito autoral",
           "claim": "foi barrado por direito autoral", "termsOfUse": "vai contra as regras do YouTube",
           "inappropriate": "vai contra as regras do YouTube", "uploadAborted": "o envio foi interrompido"}  # fmt: skip
_dormir = time.sleep  # os testes trocam
_envios = {}  # {"playlist": a dos envios do canal, "playlists": {titulo: id}}: lidos uma vez por execucao


def para_tudo(e: Exception) -> bool:
    return isinstance(e, PrecisaEntrar) or getattr(e, "codigo", None) == 0 or getattr(e, "motivo", "") in PARA_TUDO


# --------------------------------------------------------------------------- o que vai em cada video
def tags_que_cabem(tags: list) -> list:
    """As tags na ordem, ate as 500 letras do YouTube (tag com espaco conta 2 a mais, e a separacao conta 1)."""
    saida, vistas, usou = [], set(), 0
    for t in tags:
        t = " ".join("".join(c for c in str(t) if c not in '<>"').split())
        custo = len(t) + (2 if " " in t else 0) + (1 if saida else 0)
        if t and len(t) <= 100 and t.casefold() not in vistas and usou + custo <= LIMITE_TAGS:
            saida.append(t)
            vistas.add(t.casefold())
            usou += custo
    return saida


def corpo_do_video(item: dict) -> tuple:
    """(partes, dados) do video como a API pede. SEMPRE privado, e sem data: ela entra no fim (marcar)."""
    corpo = {
        "snippet": {
            "title": str(item["titulo"]).strip(),
            "description": str(item.get("descricao") or ""),
            "tags": tags_que_cabem(item.get("tags") or []),
            "categoryId": CATEGORIA,
            "defaultLanguage": LINGUA,
            "defaultAudioLanguage": LINGUA,
        },
        "status": {
            "privacyStatus": PRIVADO,
            "selfDeclaredMadeForKids": False,
            "embeddable": True,
            "publicStatsViewable": True,
            "license": "youtube",
        },
    }
    if com_ingles() and item.get("titulo_en"):
        corpo["localizations"] = {
            "en": {"title": str(item["titulo_en"])[:100], "description": str(item.get("descricao_en") or "")[:5000]}
        }
    return ",".join(corpo), corpo


def com_o_link(item: dict, da_fila: dict) -> dict:
    """O Short que saiu junto com o video longo leva o link dele (o longo vai sempre antes). Longo que deu erro: o link do
    canal, como a fila tambem faz (fila.trocar_links_dos_shorts)."""
    textos = {k: str(item.get(k) or "") for k in fila.TEXTOS}
    if not any(LINK_DO_LONGO in t for t in textos.values()):
        return item
    longo = da_fila.get(item.get("link_do_longo")) or {}
    link = longo.get("link") or (fila.ler_resultado(longo.get("pacote") or "") or {}).get("link") or CANAL_URL
    return {**item, **{k: t.replace(LINK_DO_LONGO, link) for k, t in textos.items()}}


# --------------------------------------------------------------------------- subir o arquivo, em pedacos
def _guardar_sessao(chave: str, sessao: dict | None):
    limite = time.time() - SESSAO_DIAS * 86400
    todas = {k: s for k, s in (cofre.ler(SESSOES) or {}).items() if k != chave and s.get("em", 0) > limite}
    if sessao:
        todas[chave] = sessao
    try:
        if todas:
            cofre.guardar(SESSOES, todas)
        else:
            cofre.apagar(SESSOES)
    except OSError:
        pass  # sem guardar, o envio vai do mesmo jeito: so nao da para continuar dele se o PC desligar


def esquecer(chave: str):
    """O video ja tem codigo (anotado): o endereco do envio nao serve mais."""
    if chave in (cofre.ler(SESSOES) or {}):
        _guardar_sessao(chave, None)


def _nome_simples(nome: str) -> str:
    """O nome do arquivo sem acento nem emoji (cabecalho de internet so aceita letra simples)."""
    texto = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode("ascii")
    return " ".join(texto.split()) or "video.mp4"


def _comecar(arquivo: Path, partes: str, corpo: dict, notificar: bool) -> str:
    """Avisa o YouTube do que vem e devolve o endereco deste envio."""
    if corpo["status"]["privacyStatus"] != PRIVADO or "status" not in partes.split(","):
        raise RuntimeError("O Studio só envia vídeo privado.")  # a trava: sem isto, o YouTube publicaria na hora
    endereco = api.chamar(
        "POST",
        api.ENVIO + "videos",
        {"uploadType": "resumable", "part": partes, "notifySubscribers": "true" if notificar else "false"},
        corpo=corpo,
        quero="Location",
        cabecalhos={
            "X-Upload-Content-Length": str(arquivo.stat().st_size),
            "X-Upload-Content-Type": "video/mp4",
            "Slug": _nome_simples(arquivo.name),
        },
    )
    casa = urllib.parse.urlsplit(endereco).hostname or ""
    if not (casa.endswith(".googleapis.com") or casa == urllib.parse.urlsplit(api.ENVIO).hostname):
        raise ErroCanal("O YouTube não abriu o envio. Tente de novo.", 502)
    return endereco


def _por(endereco: str, dados: bytes, faixa: str) -> tuple:
    """Manda um pedaco (ou, sem dados, pergunta quanto ja chegou): (codigo, cabecalhos, resposta). Sem internet = 0."""
    for renovar in (False, True):
        try:
            cab = {
                "Authorization": f"Bearer {login.acesso(renovar)}",
                "Content-Type": "video/mp4",
                "Content-Range": faixa,
            }
            r = api.abrir("PUT", endereco, dados, cab, TEMPO_PEDACO if dados else 60)
        except ErroCanal as e:
            if e.codigo:
                raise
            return 0, {}, b""
        if r[0] != 401:
            return r
    raise PrecisaEntrar("O Google não aceitou a autorização. Entre de novo em Canal > Conta.")


def _chegou(cabecalhos) -> int:
    """Quantos bytes o YouTube ja tem ("Range: bytes=0-524287" = 524288)."""
    try:
        return int(str(cabecalhos.get("Range") or "").rsplit("-", 1)[1]) + 1
    except (IndexError, ValueError):
        return 0


def subir(arquivo: Path, partes: str, corpo: dict, chave: str, andamento=lambda feito, total: None,
          antes_de_comecar=lambda conhecido: None, notificar: bool = True, limite: float = 0) -> dict:  # fmt: skip
    """Manda o arquivo e devolve o video que o YouTube criou. A internet caiu, o PC desligou: a proxima chamada com a mesma
    chave continua de onde parou. antes_de_comecar(conhecido) roda antes de um envio novo e pode devolver o video, se ele ja
    estiver la (conhecido = ja tinha comecado a mandar este). limite: megabits por segundo (0 = o maximo que der).
    Quem chama anota o codigo do video e SO DEPOIS chama esquecer(chave): se o PC desligar no meio, a resposta vem de novo.
    """
    total = arquivo.stat().st_size
    resumo = hashlib.sha256(json.dumps(corpo, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    marca = [total, int(arquivo.stat().st_mtime), resumo]  # mudou o video ou os textos: e outro envio
    guardada = (cofre.ler(SESSOES) or {}).get(chave) or {}
    conhecido = guardada.get("marca") == marca
    endereco = guardada["endereco"] if conhecido and time.time() - guardada["em"] < SESSAO_DIAS * 86400 else ""
    feito, maior, quedas, vencidas = None, 0, 0, 0  # feito None = perguntar ao YouTube quanto ja chegou
    pedaco = PEDACO_LIMITADO if limite > 0 else PEDACO
    with open(arquivo, "rb") as f:
        while True:
            if not endereco:
                if pronto := antes_de_comecar(conhecido):
                    return pronto
                endereco, feito, maior = _comecar(arquivo, partes, corpo, notificar), 0, 0
                _guardar_sessao(chave, {"endereco": endereco, "marca": marca, "em": time.time()})
                conhecido = True
            comeco, dados, perguntou = time.monotonic(), b"", feito is None
            if not perguntou:
                f.seek(feito)
                dados = f.read(pedaco)
            faixa = f"bytes {feito}-{feito + len(dados) - 1}/{total}" if dados else f"bytes */{total}"
            codigo, cab, resposta = _por(endereco, dados, faixa)
            if codigo in (200, 201):
                andamento(total, total)
                try:
                    video = json.loads(resposta.decode("utf-8"))
                    video["id"]
                except (ValueError, KeyError, TypeError):
                    raise ErroCanal(
                        "O vídeo subiu, mas o YouTube não disse o código dele. Mande de novo: o Studio acha o vídeo no "
                        "canal e continua.",
                        502,
                    ) from None
                return video
            if codigo == 308:
                feito = _chegou(cab)
                andamento(feito, total)
                if feito > maior:
                    maior, quedas = feito, 0
                elif not perguntou:
                    quedas += 1  # recebeu o pedaco e nao guardou nada
                if quedas > QUEDAS:
                    raise ErroCanal("O YouTube parou de aceitar o envio. Tente de novo mais tarde.", 503)
                if limite > 0 and dados:
                    _dormir(max(0.0, len(dados) * 8 / (limite * 1e6) - (time.monotonic() - comeco)))
                continue
            if codigo in (404, 410):  # o YouTube esqueceu este envio: comeca outro
                vencidas += 1
                if vencidas > 2:
                    raise ErroCanal("O YouTube perdeu o envio no meio. Tente de novo mais tarde.", codigo)
                endereco = ""
                continue
            erro = api.erro_de(codigo, resposta) if codigo else ErroCanal(
                "A internet caiu no meio do envio. “Mandar de novo” continua de onde parou.")  # fmt: skip
            if not api.passageiro(erro):
                _guardar_sessao(chave, None)
                raise erro
            quedas += 1
            if quedas > QUEDAS:
                raise erro
            _dormir(min(60, 2**quedas))
            feito = None


# --------------------------------------------------------------------------- nunca duas vezes
def _playlist_de_envios() -> str:
    if "playlist" not in _envios:
        _envios["playlist"] = videos.canal_do_dono()["envios"]
    return _envios["playlist"]


def ja_no_canal(tamanho: int, titulo: str = "") -> dict | None:
    """O video do canal que e este mesmo arquivo, entre os 50 mais novos: o YouTube diz ao dono quantos bytes recebeu. titulo:
    vale para o que acabou de subir, enquanto o YouTube ainda nao mediu o arquivo."""
    r = api.chamar("GET", api.YOUTUBE + "playlistItems", {"part": "contentDetails", "playlistId": _playlist_de_envios(),
                                                          "maxResults": 50})  # fmt: skip
    codigos = [(i.get("contentDetails") or {}).get("videoId") for i in r.get("items") or []]
    for v in videos.detalhes([c for c in codigos if c], "snippet,status,fileDetails"):
        if (v.get("status") or {}).get("uploadStatus") in ("failed", "rejected", "deleted"):
            continue
        mediu = str((v.get("fileDetails") or {}).get("fileSize") or "")
        if mediu == str(tamanho) or (titulo and not mediu and (v.get("snippet") or {}).get("title") == titulo):
            return v
    return None


def _conferir_repetido(arquivo: Path, titulo: str, conhecido: bool) -> dict | None:
    v = ja_no_canal(arquivo.stat().st_size, titulo if conhecido else "")
    if not v:
        return None
    st = v.get("status") or {}
    if conhecido and st.get("privacyStatus") == PRIVADO and not st.get("publishAt"):
        return v  # o envio de antes terminou, e foi a resposta que se perdeu: e ele mesmo
    raise ErroCanal(
        f"Esse arquivo já está no canal: “{(v.get('snippet') or {}).get('title')}” (https://youtu.be/{v['id']}). Para não "
        "repetir, o Studio não mandou de novo. Se é ele mesmo, use “Marcar como agendado (já fiz)”.",
        motivo="jaEsta", codigo=409)  # fmt: skip


# --------------------------------------------------------------------------- thumb, playlist, legendas
def _tipo_da_imagem(dados: bytes) -> str:
    return "image/png" if dados[:4] == b"\x89PNG" else "image/jpeg" if dados[:3] == b"\xff\xd8\xff" else ""


def por_thumb(codigo: str, imagem: Path):
    dados = imagem.read_bytes()
    tipo = _tipo_da_imagem(dados)
    if not tipo:  # .webp, .bmp...: vira .png
        from nucleo.miniatura import tirar_quadro

        convertida = imagem.with_name(f"{imagem.stem}_convertida.png")
        if not tirar_quadro(imagem, convertida, 0):
            raise ErroCanal("O Studio não conseguiu ler a imagem da thumb. Use .jpg ou .png.", 400)
        dados, tipo = convertida.read_bytes(), "image/png"
    api.chamar("POST", api.ENVIO + "thumbnails/set", {"videoId": codigo}, corpo=dados, tempo=300,
               cabecalhos={"Content-Type": tipo})  # fmt: skip


def _chave_do_nome(nome) -> str:
    return " ".join(str(nome or "").split()).casefold()


def por_na_playlist(codigo: str, nome: str, avisar=print):
    """Poe o video na playlist com este nome. Nao existe: cria, publica (sem dizer nada, a API cria privada)."""
    if "playlists" not in _envios:
        achadas = api.paginas(api.YOUTUBE + "playlists", {"part": "snippet", "mine": "true", "maxResults": 50})
        _envios["playlists"] = {}
        for p in achadas:
            _envios["playlists"].setdefault(_chave_do_nome((p.get("snippet") or {}).get("title")), p["id"])
    conhecidas = _envios["playlists"]
    if _chave_do_nome(nome) not in conhecidas:
        nova = api.chamar("POST", api.YOUTUBE + "playlists", {"part": "snippet,status"}, tentativas=1,
                          corpo={"snippet": {"title": " ".join(nome.split())[:150], "defaultLanguage": LINGUA},
                                 "status": {"privacyStatus": "public"}})  # fmt: skip
        conhecidas[_chave_do_nome(nome)] = nova["id"]
        avisar(f"Criei a playlist “{nome}” no canal.")
    qual = conhecidas[_chave_do_nome(nome)]
    ligacoes.lembrar_playlist(nome, qual)  # o proximo episodio ja sai com o link dela
    dados = {"snippet": {"playlistId": qual, "resourceId": {"kind": "youtube#video", "videoId": codigo}}}
    for falta in (3, 2, 1, 0):  # cada volta confere antes de por: assim nunca entra duas vezes
        try:
            ja = api.chamar("GET", api.YOUTUBE + "playlistItems", {"part": "id", "playlistId": qual, "videoId": codigo,
                                                                   "maxResults": 1})  # fmt: skip
            if not ja.get("items"):
                api.chamar("POST", api.YOUTUBE + "playlistItems", {"part": "snippet"}, corpo=dados, tentativas=1)
            return
        except ErroCanal as e:
            if not falta or not (e.codigo == 404 or api.passageiro(e)):
                raise
            _dormir(4)  # playlist que acabou de nascer: o YouTube leva uns segundos para achar


def por_legenda(codigo: str, arquivo: Path):
    """Um .srt ("video.pt.srt" ou "video.en.srt") como legenda do video."""
    lingua = "en" if arquivo.name.lower().endswith(".en.srt") else LINGUA
    dados = {"snippet": {"videoId": codigo, "language": lingua, "name": ""}}
    divisa = "studio" + hashlib.sha256(arquivo.read_bytes()).hexdigest()[:24]
    corpo = (
        f"--{divisa}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(dados)}\r\n"
        f"--{divisa}\r\nContent-Type: application/octet-stream\r\n\r\n"
    ).encode() + arquivo.read_bytes() + f"\r\n--{divisa}--\r\n".encode("ascii")  # fmt: skip
    try:
        api.chamar("POST", api.ENVIO + "captions", {"uploadType": "multipart", "part": "snippet"}, corpo=corpo, tempo=120,
                   cabecalhos={"Content-Type": f"multipart/related; boundary={divisa}"})  # fmt: skip
    except ErroCanal as e:
        if e.motivo != "captionExists":
            raise


# --------------------------------------------------------------------------- a data
def _do_canal(codigo: str, partes: str = "status") -> dict:
    achado = videos.detalhes([codigo], partes)
    if not achado:
        raise ErroCanal(api.EXPLICA["videoNotFound"], 404, "videoNotFound")
    return achado[0]


def _mudar_situacao(codigo: str, situacao: dict, publicar_em: str = "", **como) -> dict:
    """Manda a situacao inteira de volta: no videos.update, o que nao for mandado o YouTube troca pelo padrao dele."""
    novo = {"privacyStatus": PRIVADO, "selfDeclaredMadeForKids": bool(situacao.get("selfDeclaredMadeForKids")),
            "embeddable": situacao.get("embeddable", True), "license": situacao.get("license") or "youtube",
            "publicStatsViewable": situacao.get("publicStatsViewable", True)}  # fmt: skip
    if publicar_em:
        novo["publishAt"] = publicar_em
    r = api.chamar("PUT", api.YOUTUBE + "videos", {"part": "status"}, corpo={"id": codigo, "status": novo}, **como)
    return r.get("status") or {}


def conferir_privado(codigo: str, situacao: dict | None = None, acabou_de_subir: bool = False) -> dict:
    """A situacao do video no canal; da erro se ele nao esta privado. Acabou de subir e ja esta visivel: ninguem pediu isso, e
    ele volta para privado NA HORA. Mais tarde pode ter sido o dono, pelo YouTube Studio: ai o Studio nao mexe."""
    st = situacao or _do_canal(codigo).get("status") or {}
    if st.get("uploadStatus") in ("failed", "rejected"):
        motivo = str(st.get("rejectionReason") or st.get("failureReason") or "")
        raise ErroCanal(
            f"O YouTube recusou o vídeo: {RECUSOU.get(motivo, motivo or 'sem dizer o motivo')}.", 400, "recusado"
        )
    if st.get("privacyStatus") == PRIVADO:
        return st
    if acabou_de_subir:
        _mudar_situacao(codigo, st)
        raise ErroCanal("O YouTube deixou este vídeo visível sem ninguém pedir. O Studio já o pôs de volta em privado e "
                        "parou os envios. Confira no YouTube Studio e avise pelo “Reportar bug”.", 500, PUBLICADO_SEM_PEDIR)  # fmt: skip
    raise ErroCanal("Esse vídeo não está mais privado no canal: alguém mudou por lá. O Studio não mexeu nele. Se está certo, "
                    "use “Marcar como publicado”.", 409, "naoEstaPrivado")  # fmt: skip


def marcar(codigo: str, horario, antes=lambda: None) -> str:
    """Marca a hora de entrar no ar (o ultimo passo). Devolve o horario marcado. ErroCanal se ele ja passou. antes: chamado
    logo antes do primeiro pedido que muda a data."""
    quando = em_brasilia(horario)

    def ainda_da():
        """Colado em cada pedido (o PC pode ter dormido no meio): com data passada, o YouTube publicaria na hora."""
        if quando - agora() < timedelta(minutes=FOLGA_MIN):
            raise ErroCanal(f"O horário ({texto_horario(quando)}) já passou. O vídeo está no YouTube, privado: escolha outra "
                            "data em “Mudar a data”.", 400, "horarioPassou")  # fmt: skip

    ainda_da()
    st = conferir_privado(codigo)
    pedido = quando.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    for vez in range(1, api.TENTATIVAS + 1):
        ainda_da()
        if vez == 1:
            antes()
        try:
            feito = _mudar_situacao(codigo, st, pedido, tentativas=1)
            break
        except ErroCanal as e:
            if not api.passageiro(e) or vez == api.TENTATIVAS:
                raise
            _dormir(2**vez)
    guardado = feito.get("publishAt") or (_do_canal(codigo).get("status") or {}).get(
        "publishAt"
    )
    guardado = videos.quando(guardado)
    if not guardado or abs(guardado - quando) > timedelta(minutes=1):
        raise ErroCanal("O YouTube não guardou a data. O vídeo está lá, privado. Mande de novo.", 500, "semData")
    return quando.isoformat(timespec="minutes")


# --------------------------------------------------------------------------- um video, do comeco ao fim
class Envio:
    """Um video da fila a caminho do YouTube. Cada passo pronto fica anotado: mandar de novo faz so o que falta."""

    def __init__(self, item: dict, andamento=lambda feito, total: None, avisar=print, limite: float = 0):
        self.item, self.andamento, self.avisar, self.limite = item, andamento, avisar, limite
        self.pasta, self.arquivo = Path(item["pacote"]), Path(item["video"])
        guardado = ler_json(self.pasta / ESTADO, None)
        if not isinstance(guardado, dict) or guardado.get("id") != item["id"]:  # sobrou de outro envio com o mesmo nome
            guardado = {}
        self.estado = {
            "id": item["id"],
            "codigo": "",
            "tamanho": 0,
            "feito": [],
            "marcado": "",
            "avisos": {},
            **guardado,
        }
        self.esperando = None  # quando comecou a esperar o YouTube processar o Short (para a thumb)

    @property
    def codigo(self) -> str:
        return str(self.estado["codigo"] or "")

    @property
    def link(self) -> str:
        return f"https://youtu.be/{self.codigo}" if self.codigo else ""

    def _gravar(self):
        self.pasta.mkdir(parents=True, exist_ok=True)
        gravar_json(self.pasta / ESTADO, self.estado)

    def thumb(self) -> Path | None:
        """A que o dono escolheu; no video longo, sem escolha, o quadro que o pacote ja tirou."""
        escolhida = Path(str(self.item.get("thumb") or ""))
        if self.item.get("thumb") and escolhida.is_file():
            return escolhida
        quadro = self.pasta / "thumb.png"
        return quadro if self.item["tipo"] != "short" and quadro.is_file() else None

    def passos(self) -> list:
        """[(nome, como aparece no aviso, o que fazer)] do que vem depois de o video subir."""
        lista, thumb = [], self.thumb()
        if thumb and self.item["tipo"] != "short":
            lista.append(("thumb", "a thumb não entrou", lambda: por_thumb(self.codigo, thumb)))
        if self.item.get("playlist"):
            nome = str(self.item["playlist"])
            lista.append(
                (
                    f"playlist:{nome}",
                    f"não entrou na playlist “{nome}”",
                    lambda: por_na_playlist(self.codigo, nome, self.avisar),
                )
            )
        for arq in [Path(a) for a in self.item.get("legendas") or [] if Path(a).is_file()]:
            lista.append(
                (f"legenda:{arq.name}", f"a legenda {arq.name} não entrou", lambda a=arq: por_legenda(self.codigo, a))
            )
        return lista

    def subir(self):
        """So sobe o que ainda nao subiu."""
        if self.codigo:
            if self.arquivo.is_file() and self.arquivo.stat().st_size != self.estado["tamanho"]:
                raise ErroCanal(f"O vídeo foi refeito depois de enviado, e o YouTube não troca o arquivo de um vídeo. Apague o "
                                f"antigo no YouTube Studio ({self.link}), tire este da fila e publique de novo.", 409, "refeito")  # fmt: skip
            return
        partes, corpo = corpo_do_video(self.item)
        titulo, tamanho = corpo["snippet"]["title"], self.arquivo.stat().st_size
        video = subir(self.arquivo, partes, corpo, str(self.item["id"]), self.andamento,
                      lambda conhecido: _conferir_repetido(self.arquivo, titulo, conhecido), limite=self.limite)  # fmt: skip
        self.estado.update(codigo=video["id"], tamanho=tamanho)
        self._gravar()
        esquecer(str(self.item["id"]))
        conferir_privado(self.codigo, video.get("status"), acabou_de_subir=True)

    def _fazer(self, nome: str, frase: str, passo):
        """Um passo que, se der errado, nao impede o video de sair: vira aviso."""
        if nome in self.estado["feito"]:
            return
        try:
            passo()
        except (ErroCanal, OSError) as e:
            if para_tudo(e):
                raise
            self.estado["avisos"][nome] = f"{frase}: {e}"
            self.avisar(f"[AVISO] {frase}: {e}")
        else:
            self.estado["feito"].append(nome)
            self.estado["avisos"].pop(nome, None)
        self._gravar()

    def completar(self):
        passos = self.passos()
        ficam = {n for n, _, _ in passos} | {"thumb_short"}
        self.estado["avisos"] = {k: v for k, v in self.estado["avisos"].items() if k in ficam}
        for nome, frase, passo in passos:
            self._fazer(nome, frase, passo)

    def marcar(self):
        """A data por ultimo: antes disto, ninguem ve o video."""
        if self.estado["marcado"] and em_brasilia(self.estado["marcado"]) == em_brasilia(self.item["horario"]):
            return
        agora_na_fila = fila.pegar(self.item["id"])
        if not agora_na_fila or agora_na_fila["status"] != "enviando":  # o dono desistiu enquanto subia
            raise ErroCanal("Você tirou este vídeo da fila (ou marcou como pronto) durante o envio, então o Studio não pôs a "
                            "data. Ele está no canal, privado.", 409, "saiuDaFila")  # fmt: skip
        velho = self.estado["marcado"]

        def antes():  # daqui ate a resposta, o Studio nao sabe qual data vale no YouTube
            self.estado.update(marcado="", duvida=True)
            self._gravar()

        try:
            self.estado["marcado"] = marcar(self.codigo, self.item["horario"], antes)
        except (ErroCanal, PrecisaEntrar) as e:
            if not isinstance(e, ErroCanal) or 400 <= e.codigo < 500 and not api.passageiro(e):  # recusado: nada mudou
                self.estado.update(marcado=velho, duvida=False)
                self._gravar()
            raise
        self.estado["duvida"] = False
        self._gravar()

    def falta_thumb_do_short(self) -> bool:
        return self.item["tipo"] == "short" and bool(self.thumb()) and "thumb_short" not in self.estado["feito"]

    def thumb_do_short(self) -> bool:
        """O YouTube so aceita thumb de Short depois de processar o video (alguns minutos). False = ainda nao da: olhar de novo."""
        self.esperando = self.esperando or time.monotonic()
        detalhes = _do_canal(self.codigo, "processingDetails").get("processingDetails") or {}
        if detalhes.get("processingStatus") == "processing":
            if time.monotonic() - self.esperando < ESPERA_THUMB_S:
                return False
            self.estado["avisos"][
                "thumb_short"
            ] = "a thumb do Short não entrou: o YouTube ainda está processando o vídeo. Use “Completar o que faltou” mais tarde"
            self._gravar()
            return True
        self._fazer("thumb_short", "a thumb do Short não entrou", lambda: por_thumb(self.codigo, self.thumb()))
        return True

    def resultado(self, erro: str = "") -> dict:
        """Grava o resultado.json do pacote (a fila le de la)."""
        marcado = str(self.estado["marcado"] or "")
        certo = marcado and em_brasilia(marcado) == em_brasilia(self.item["horario"])
        if erro and self.codigo and not certo:
            erro += (f" No YouTube ele continua marcado para {texto_horario(marcado)}." if marcado else
                     " Não sei se a data chegou a mudar no YouTube: “Mandar de novo” acerta." if self.estado.get("duvida") else
                     " O vídeo já subiu e está privado: “Mandar de novo” faz só o que falta.")  # fmt: skip
        r = {"status": "agendado" if certo else "erro", "link": self.link, "por": "studio",
             "avisos": [*self.estado["avisos"].values(), *([erro] if erro and certo else [])]}  # fmt: skip
        if not certo:
            r["motivo"] = erro or "o envio parou no meio"
        self.pasta.mkdir(parents=True, exist_ok=True)
        gravar_json(self.pasta / "resultado.json", r)
        return r


def antes_de_subir(item: dict) -> list:
    """O que impede de mandar este video (lista vazia = pode)."""
    from publicacao.pacote import problemas_do_item

    erros = problemas_do_item(item)
    arq = Path(item.get("video") or "")
    if arq.is_file() and not arq.stat().st_size:
        erros.append("o arquivo do vídeo está vazio")
    if em_brasilia(item["horario"]) - agora() < timedelta(minutes=FOLGA_MIN):
        erros.append(f"o horário ({texto_horario(item['horario'])}) já passou: escolha outra data em “Mudar a data”")
    return erros


def enviar(e: Envio) -> dict:
    """Um video inteiro. Devolve o resultado que foi gravado; da o erro para cima se os outros tambem nao vao."""
    try:
        if not e.codigo and (erros := antes_de_subir(e.item)):
            frase = "; ".join(erros)
            return e.resultado(f"{frase[:1].upper()}{frase[1:]}.")
        e.subir()
        e.completar()
        e.marcar()
    except OSError as erro:  # o disco: o video sumiu, a pasta esta presa...
        return e.resultado(f"Não consegui ler ou gravar um arquivo ({erro}).")
    except (ErroCanal, PrecisaEntrar) as erro:
        r = e.resultado(str(erro))
        if para_tudo(erro):
            raise
        return r
    return e.resultado()


# --------------------------------------------------------------------------- a fila inteira
def marcados() -> list:
    """O que a tela marcou para o envio direto: os longos antes (os Shorts levam o link deles), depois por data."""
    itens = [i for i in fila.itens() if i["status"] == "enviando" and i.get("modo") == "direto" and i.get("pacote")]
    return sorted(itens, key=lambda i: (i["tipo"] != "longo", str(i.get("horario") or "")))


def limite_de_velocidade() -> float:
    from nucleo.comum import carregar_config

    try:
        return max(0.0, float(carregar_config().get("publicar_limite_mbps") or 0))
    except (TypeError, ValueError):
        return 0.0


@contextlib.contextmanager
def pc_acordado():
    """O Windows nao dorme no meio de um envio (a tela pode apagar)."""
    if os.name != "nt":
        yield
        return
    import ctypes

    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # continuo + sistema acordado
    try:
        yield
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


def _mb(n: float) -> str:
    return f"{n / 1e9:.1f} GB".replace(".", ",") if n >= 1e9 else f"{n / 1e6:.0f} MB"


def enviando_agora() -> bool:
    """Algum processo, desta janela do Studio ou de outra, esta enviando?"""
    return presa(api.pasta_dados() / TRAVA)


def _conta_certa():
    """O envio de teste valeu para um canal: se entraram com a conta de outro, nada vai."""
    esperado = ler_teste().get("canal")
    if esperado and videos.canal_do_dono()["codigo"] != esperado:
        raise ErroCanal("O Studio está ligado em outro canal, diferente do que fez o envio de teste. Faça o teste de novo em "
                        "Canal > Conta.", 409, "outroCanal")  # fmt: skip


def enviar_marcados(avisar=print) -> dict:
    """Manda tudo o que esta marcado (e o que for marcado enquanto isto roda). Devolve {"foram", "erros": [frases]}. So um
    processo por vez: dois juntos poriam o mesmo video duas vezes no canal."""
    with trava(api.pasta_dados() / TRAVA, esperar=3) as minha:
        if not minha:
            avisar("O Studio já está enviando em outro processo: ele cuida destes também.")
            return {"foram": 0, "erros": []}
        return _enviar_marcados(avisar)


def _enviar_marcados(avisar) -> dict:
    vistos, foram, erros, com_thumb = set(), 0, [], []
    limite = limite_de_velocidade()
    while True:
        lote = [i for i in marcados() if i["id"] not in vistos]
        if not lote:
            if not com_thumb:
                break
            e = com_thumb.pop(0)  # nada para mandar: ve se ja da para por a thumb de algum Short
            avisar(
                f"[{len(vistos)}/{len(vistos)}] Esperando o YouTube processar “{e.item['titulo'][:40]}” para pôr a thumb  50.0%"
            )
            try:
                pronto = e.thumb_do_short()
            except (ErroCanal, PrecisaEntrar) as erro:
                e.estado["avisos"]["thumb_short"], pronto = f"a thumb do Short não entrou: {erro}", True
            if pronto:
                e.resultado()
            else:
                com_thumb.append(e)
                _dormir(OLHAR_THUMB_S)
            continue
        item, k, n = lote[0], len(vistos) + 1, len(vistos) + len(lote)
        vistos.add(item["id"])
        titulo = " ".join(str(item["titulo"]).split())[:50]

        def andamento(feito, total, k=k, n=n, titulo=titulo):
            pct = 100 * feito / total if total else 100
            avisar(f"[{k}/{n}] Enviando “{titulo}” ({_mb(feito)} de {_mb(total)})  {pct:.1f}%")

        e = Envio(com_o_link(item, {i["id"]: i for i in fila.itens()}), andamento, avisar, limite)
        avisar(f"[{k}/{n}] Enviando “{titulo}”  0.0%")
        try:
            if len(vistos) == 1:
                try:
                    _conta_certa()
                except (ErroCanal, PrecisaEntrar) as erro:
                    e.resultado(str(erro))
                    raise
            r = enviar(e)
        except (ErroCanal, PrecisaEntrar) as erro:  # os outros tambem nao vao: anota o motivo em cada um
            erros.append(f"“{titulo}”: {erro}")
            for outro in marcados():
                if outro["id"] not in vistos:
                    vistos.add(outro["id"])
                    Envio(outro).resultado(f"Não foi nem tentado: {erro}")
                    erros.append(f"“{outro['titulo']}”: não foi nem tentado")
            break
        if r["status"] == "agendado":
            foram += 1
            avisar(f"Pronto: “{titulo}” · {texto_horario(item['horario'])} · {e.link}")
            if e.falta_thumb_do_short():
                com_thumb.append(e)
        else:
            erros.append(f"“{titulo}”: {r['motivo']}")
            avisar(f"[AVISO] “{titulo}”: {r['motivo']}")
    return {"foram": foram, "erros": erros}


# --------------------------------------------------------------------------- o envio de teste
def ler_teste() -> dict:
    """{"em", "codigo", "link", "avisos"} do ultimo teste que deu certo, ou {}."""
    d = ler_json(api.pasta_dados() / TESTE, None)
    return d if isinstance(d, dict) and d.get("codigo") else {}


def _video_de_teste(pasta: Path) -> Path:
    """Cinco segundos de cor com um chiado sorteado (dois testes nunca sao o mesmo arquivo)."""
    import subprocess

    from nucleo.miniatura import ffmpeg_ou_nada
    from nucleo.video import SEM_JANELA

    pasta.mkdir(parents=True, exist_ok=True)
    arq, sorteio = pasta / "teste do studio.mp4", int(time.time()) % 100000
    ffmpeg = ffmpeg_ou_nada()
    comando = [str(ffmpeg), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
               f"color=c=0xFF9F1C:s=1280x720:r=30:d=5,noise=alls=6:allf=t:all_seed={sorteio}", "-f", "lavfi", "-i",
               "anullsrc=r=48000:cl=stereo", "-t", "5", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-movflags", "+faststart", str(arq)]  # fmt: skip
    if not ffmpeg or subprocess.run(comando, capture_output=True, timeout=120, creationflags=SEM_JANELA).returncode:
        raise ErroCanal("Não consegui montar o vídeo de teste (o ffmpeg falhou).", 500)
    return arq


def testar(avisar=print, video: Path | None = None) -> dict:
    """Manda um video de 5 segundos como privado, poe uma thumb e confere no canal que ninguem mais ve."""
    from nucleo.miniatura import tirar_quadro

    pasta = api.pasta_dados() / "teste"
    avisar("[1/4] Montando um vídeo de 5 segundos")
    arq = video or _video_de_teste(pasta)
    item = {"titulo": "Teste do FamosoZora Studio (pode apagar)", "descricao": "Vídeo privado que o Studio enviou para testar "
            "o envio direto. Pode apagar.", "tags": ["teste"]}  # fmt: skip
    partes, corpo = corpo_do_video(item)
    avisar("[2/4] Enviando como privado")
    novo = subir(arq, partes, corpo, "teste", notificar=False)
    codigo = novo["id"]
    esquecer("teste")
    conferir_privado(codigo, novo.get("status"), acabou_de_subir=True)
    avisar("[3/4] Pondo a thumb")
    avisos, thumb = [], arq.with_name("teste do studio.png")
    try:
        if tirar_quadro(arq, thumb, 1, 1280, 720):
            por_thumb(codigo, thumb)
    except ErroCanal as e:
        if para_tudo(e):
            raise
        avisos.append(f"A thumb não entrou: {e} Para pôr thumb própria, o canal precisa ser verificado por telefone: "
                      "youtube.com/verify")  # fmt: skip
    avisar("[4/4] Conferindo no canal")
    conferir_privado(codigo)
    dados = {"em": datetime.now(UTC).isoformat(timespec="seconds"), "codigo": codigo,
             "canal": videos.canal_do_dono()["codigo"], "link": f"https://youtu.be/{codigo}", "avisos": avisos}  # fmt: skip
    api.pasta_dados().mkdir(parents=True, exist_ok=True)
    gravar_json(api.pasta_dados() / TESTE, dados)
    return dados


def main():
    try:
        with pc_acordado():
            if "--teste" in sys.argv[1:]:
                r = testar()
                for aviso in r["avisos"]:
                    print(f"[AVISO] {aviso}")
                print(f"Pronto: o vídeo de teste está no canal, privado: {r['link']}")
                return
            r = enviar_marcados()
    except (ErroCanal, PrecisaEntrar) as e:
        print(f"[ERRO] {e}")
        sys.exit(1)
    if r["erros"]:
        print(f"[ERRO] {len(r['erros'])} não foi: {r['erros'][0]}" if len(r["erros"]) == 1 else
              f"[ERRO] {len(r['erros'])} vídeos não foram. O primeiro: {r['erros'][0]}")  # fmt: skip
        sys.exit(1)
    print(f"\nPronto: {r['foram']} vídeo(s) no YouTube, com data marcada.")


if __name__ == "__main__":
    rodar(main)
