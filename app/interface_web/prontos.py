# PRONTOS PARA POSTAR nas telas novas (1.31.0): o botao "Editar sozinho" do Inicio, a lista do que o modo automatico terminou,
# o que ele esta fazendo, Pausar e Continuar, o diario e o que so o dono pode fazer. O motor fica em app/automatico/; a tela,
# em web/prontos.js. "Postar" so ABRE a revisao antes de publicar de sempre, ja preenchida: quem confirma e o dono.
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from interface_web import acoes
from interface_web.acoes import Aviso, escolher_pasta
from nucleo.comum import carregar_config, salvar_config
from nucleo.registro import registrar

DIAS_PARADA = 14  # serie sem episodio novo ha tantos dias: oferece os melhores momentos
SERIE_MINIMO = 3  # episodios
GUARDAR_LISTA = 3.0  # segundos: a tela pergunta sem parar, e montar a lista le varios arquivos
_lista = {"quando": 0.0, "itens": []}
_trava = threading.Lock()


def _motor():
    from automatico import motor

    return motor.motor()


SO_LER = ("automatico_estado", "automatico_diario", "automatico_antigas", "automatico_series", "automatico_musicas", "prontos_postar",
          "automatico_segurar", "automatico_descartados", "automatico_tirados", "prontos_postar_todos")  # fmt: skip


def _na_segunda_janela(acao: str):
    """Outra janela do Studio cuida da fila: esta so mostra o que esta gravado. Mexer daqui escreveria por cima da outra."""
    from automatico import motor

    if not motor.outro_studio():
        return
    if acao not in SO_LER:
        raise Aviso(
            "Tem outra janela do Studio aberta cuidando da edição automática. Faça isso nela, ou feche ela primeiro."
        )
    m = motor.motor()
    with m.trava:
        m.dados = m._ler()


# ------------------------------------------------------------------ a lista de prontos
def _aprovados(item: dict, itens: list) -> list:
    """So o que foi conferido e nao tem nada que impeca."""
    from automatico import passos

    conferidos = item.get("conferidos") or {}
    out = []
    for it in itens:
        c = conferidos.get(passos.chave_do_video(it["video"]))
        if c is not None and not c.get("motivos"):
            out.append(it)
    return out


def _do_item(item: dict) -> list:
    from automatico import passos
    from interface_web import prontos_serie
    from publicacao import embalagem

    fora = set(item.get("descartados") or [])
    titulos = item.get("titulos") or {}
    marcas = prontos_serie.resumo(item["projeto"]) if item["tipo"] != "serie" else None
    out = []
    for tipo, itens in (("short", [] if item["tipo"] == "serie" else passos.rascunhos_shorts(item)),
                        ("longo", passos.rascunhos_longos(item))):  # fmt: skip
        for it in _aprovados(item, itens):
            nome = f"short:{it['n']}" if tipo == "short" else f"longo:{passos.ident(it)}"
            if nome in fora or _motor().corrigindo(item, nome):
                continue
            titulo, thumb, opcoes = it["titulo"], str(it.get("thumb") or ""), {"titulos": [], "thumbs": []}
            if tipo == "longo":
                g = embalagem.guardada(it["projeto"], passos.ident(it))
                qual = (item.get("escolhas") or {}).get(passos.ident(it)) or {}
                opcoes = {"titulos": [t["titulo"] for t in g.get("titulos") or []],
                          "thumbs": [t["arquivo"] for t in g.get("thumbs") or []]}  # fmt: skip
                titulo = _na_lista(opcoes["titulos"], qual.get("titulo")) or titulo
                thumb = _na_lista(opcoes["thumbs"], qual.get("thumb")) or thumb
            out.append({"item": item["id"], "video": nome, "tipo": tipo, "projeto": item["projeto"], "live": item["nome"],
                        "serie": item["tipo"] == "serie", "arquivo": it["video"], "titulo": titulos.get(nome) or titulo,
                        "thumb": thumb, **opcoes, "marcas": marcas if tipo == "longo" else None, "gravado_em": float(item.get("gravado_em") or 0)})  # fmt: skip
            if tipo == "longo":
                marcas = None  # a lista e da live inteira: aparece so no primeiro episodio dela
    return out


def _na_lista(lista: list, n):
    return lista[n] if isinstance(n, int) and 0 <= n < len(lista) else ""


def lista(de_novo: bool = False) -> list:
    """Os videos prontos, da gravacao mais nova para a mais velha."""
    with _trava:
        if not de_novo and time.monotonic() - _lista["quando"] < GUARDAR_LISTA:
            return _lista["itens"]
        out = []
        for item in list(_motor().dados["itens"]):
            if item["situacao"] == "tirado":
                continue
            try:
                out += _do_item(item)
            except Exception as e:  # noqa: BLE001 - um projeto estragado nao esconde os outros
                registrar(f"prontos: não consegui ler {item['projeto']}", e)
        _lista.update(quando=time.monotonic(), itens=sorted(out, key=lambda v: -v["gravado_em"]))
        return _lista["itens"]


def _achar(dados: dict) -> tuple:
    """(item da fila, o video) que a tela apertou."""
    id_, video = str(dados.get("item") or ""), str(dados.get("video") or "")
    v = next((x for x in lista(de_novo=True) if x["item"] == id_ and x["video"] == video), None)
    item = _motor().item(id_)
    if not v or not item:
        raise Aviso("Esse vídeo não está mais na lista: ele já foi para a publicação ou mudou.")
    return item, v


# ------------------------------------------------------------------ os botoes de cada video
def postar(dados: dict) -> dict:
    """Abre a revisao antes de publicar deste video, com o titulo e a thumb escolhidos. Nada vai para o YouTube aqui."""
    from interface_web import paginas

    return {"revisao": paginas._retrato_revisao(_abrir_revisao(*_achar(dados)))}


def postar_todos() -> dict:
    """Todos os prontos numa revisao so (issue #59): os videos longos em dias seguidos, o episodio mais velho primeiro, e os Shorts
    depois, um por dia. Junto com o longo, o Short ja leva o link dele. Quem confirma e o dono, e la da para tirar um."""
    from interface_web import paginas
    from publicacao import fila
    from publicacao.horario import dias_para_o_estoque, em_brasilia, iso, proximo_dia_livre
    from publicacao.ordem_shorts import hora_dos_shorts

    itens, fora = [], []
    for v in sorted(lista(de_novo=True), key=lambda v: (v["tipo"] == "short", v["gravado_em"])):
        item = _motor().item(v["item"])
        try:
            itens += paginas._revisoes.pop(_abrir_revisao(item, v))
        except Aviso as e:  # um que nao da para postar agora nao segura os outros
            fora.append(f"{v['titulo'][:60]}: {e}")
    if not itens:
        raise Aviso("\n".join(["Nenhum vídeo para postar agora.", *fora]))
    longos, shorts = ([i for i in itens if i["tipo"] == t] for t in ("longo", "short"))
    _em_dias_seguidos(longos)
    do_longo = {i["projeto"]: i["horario"] for i in reversed(longos)}  # o Short sai depois do video longo dele
    hora, ocupados = hora_dos_shorts(), fila.horarios_de_shorts()
    for i in sorted(shorts, key=lambda i: str(do_longo.get(i["projeto"]) or "")):
        ref = do_longo.get(i["projeto"])
        quando = proximo_dia_livre(ocupados, hora, em_brasilia(ref)) if ref else dias_para_o_estoque(ocupados, 1, hora)[0]
        ocupados.append(quando)
        i["horario"] = iso(quando)
    return {"revisao": paginas.abrir_revisao(itens), "fora": fora}


def _em_dias_seguidos(longos: list):
    """Dois videos longos nunca no mesmo dia, nem dois episodios com o mesmo numero na mesma serie."""
    from publicacao import ligacoes, series
    from publicacao.horario import em_brasilia, iso

    dias, numeros = set(), set()
    for it in longos:
        serie = it.get("serie") or {}
        if serie.get("nome"):
            numero, nome = int(serie.get("episodio") or 1), serie["nome"].casefold()
            while (nome, numero) in numeros:
                numero += 1
            numeros.add((nome, numero))
            if numero != serie.get("episodio"):
                serie["episodio"] = numero
                it["titulo"] = series.titulo_com_numero(it["titulo"], serie["nome"], numero)
                ligacoes.aplicar(it)
        quando = em_brasilia(it["horario"])
        while quando.date() in dias:
            quando += timedelta(days=7 if isinstance(serie.get("dia"), int) else 1)
        dias.add(quando.date())
        it["horario"] = iso(quando)


def _abrir_revisao(item: dict, v: dict) -> str:
    """O codigo da revisao com o rascunho deste video, ja com o titulo e a thumb que o dono escolheu no cartao."""
    from interface_web import embalagem, paginas

    if v["tipo"] == "short":
        rev = paginas.revisar_shorts(v["projeto"], [int(v["video"].split(":")[1])])
    else:
        rev = paginas.revisar_longo(v["projeto"], com_shorts=False)
        itens = paginas._revisoes[rev["id"]]
        certo = [i for i in itens if embalagem._ident(i) == v["video"].split(":", 1)[1]]
        itens[:] = certo or itens[:1]  # so o episodio deste cartao
    it = paginas._revisoes[rev["id"]][0]
    if v["tipo"] == "longo":
        qual = (item.get("escolhas") or {}).get(embalagem._ident(it)) or {}
        for o_que in ("titulo", "thumb", "resumo"):
            n = qual.get(o_que, 0)
            if n < 0 or (o_que != "resumo" and not v[f"{o_que}s"]):
                continue
            try:
                embalagem.usar({"id": rev["id"], "item": it["id"], "qual": o_que, "n": n})
            except Aviso as e:  # a sugestao sumiu: a revisao abre do mesmo jeito, com o que tem
                registrar(f"prontos: não usei a sugestão de {o_que} em {v['projeto']}", e)
    if escrito := (item.get("titulos") or {}).get(v["video"]):
        it["titulo"] = escrito
    return rev["id"]


def tirados() -> dict:
    """As gravacoes que o dono tirou da fila e ainda da para trazer de volta."""
    return {"gravacoes": [{"item": i["id"], "nome": i["nome"]} for i in _motor().tirados()]}


def trocar(dados: dict) -> dict:
    """Outro titulo (texto escrito, ou n = uma das opcoes) ou outra thumb (n)."""
    m = _motor()
    item, v = _achar(dados)
    with m.trava:
        if dados.get("texto") is not None:
            texto = " ".join(str(dados["texto"]).split())[:100]
            if not texto:
                raise Aviso("Escreva o título.")
            item.setdefault("titulos", {})[v["video"]] = texto
        else:
            qual, n = str(dados.get("qual")), dados.get("n")
            if v["tipo"] != "longo" or qual not in ("titulo", "thumb") or not _na_lista(v[f"{qual}s"], n):
                raise Aviso("Essa opção não existe mais.")
            item.setdefault("escolhas", {}).setdefault(v["video"].split(":", 1)[1], {})[qual] = n
            if qual == "titulo":
                (item.get("titulos") or {}).pop(v["video"], None)
        m.salvar()
    return {}


def descartar(dados: dict) -> dict:
    """Tira da lista e guarda o sinal de que ficou ruim (o aprendizado usa). O arquivo continua no projeto."""
    from automatico import diario

    m = _motor()
    item, v = _achar(dados)
    with m.trava:
        item.setdefault("descartados", []).append(v["video"])
        m.salvar()
    from aprendizado import sinais

    sinais.guardar({"o_que": "descartou", "projeto": v["projeto"], "video": v["video"], "titulo": v["titulo"],
                    "tecnicas": sinais.tecnicas_do_short(v["projeto"], v["video"])})  # fmt: skip
    diario.anotar(f"Você descartou “{v['titulo']}”.", v["projeto"])
    return {"texto": "Tirei da lista. O vídeo continua no projeto."}


def descartados() -> dict:
    """Os Shorts que o corretor descartou sozinho."""
    from automatico import corretor

    return {"videos": [{"item": i["id"], "video": k, "titulo": titulo, "live": i["nome"]} for i in _motor().dados["itens"]
                       if i["situacao"] != "tirado" for k, titulo in corretor.descartados(i)]}  # fmt: skip


def trazer_de_volta(dados: dict) -> dict:
    from automatico import corretor, passos

    m = _motor()
    item = m.item(str(dados.get("item") or ""))
    video = str(dados.get("video") or "")
    if not item or video not in (item.get("descartados") or []):
        raise Aviso("Esse vídeo não está mais entre os descartados.")
    with m.trava:
        item["descartados"].remove(video)
        corretor.trazer_de_volta(passos.pasta(item), video)
        m.salvar()
    from aprendizado import sinais

    sinais.tirar(item["projeto"], video)
    return {}


def desfazer_decisoes(dados: dict) -> dict:
    """Volta a edicao do episodio para como a analise deixou, sem as decisoes do automatico."""
    import shutil

    from automatico import diario, passos

    m = _motor()
    item = m.item(str(dados.get("item") or ""))
    if not item:
        raise Aviso("Essa gravação não está mais na lista.")
    p = passos.pasta(item)
    if not (p / passos.COPIA).exists():
        raise Aviso("O automático não mudou nada na edição desta live.")
    if passos.mexida_pelo_dono(p) and not dados.get("mesmo_assim"):
        return {"pergunta": "Você já mexeu nesta edição depois do automático. Voltar para como a análise deixou também "
                            "apaga o que você mudou."}  # fmt: skip
    m.ceder(item["projeto"], nome="Desfazer")
    shutil.copy2(p / "edicao.json", p / "edicao.antes_de_desfazer.json")
    shutil.copy2(p / passos.COPIA, p / "edicao.json")
    with m.trava:
        passos.anotar(p, decidido_em=passos._agora(), do_dono=True)
        m.salvar()
    diario.anotar(
        "Você desfez as decisões do automático nesta live. Gere o episódio de novo para o vídeo mudar.", item["projeto"]
    )
    return {"texto": "Pronto: a edição voltou para como a análise deixou. Gere o episódio de novo para o vídeo mudar."}


# ------------------------------------------------------------------ o que so o dono faz (uma vez)
def so_voce(cfg: dict) -> list:
    """A lista curta de quando ele liga o modo. Nada aqui trava a edicao."""
    from interface_web import efeitos
    from nucleo.comum import PASTA_MUSICAS

    try:
        ouvir = efeitos.quantos_para_ouvir()
    except Exception as e:  # noqa: BLE001
        registrar("prontos: não consegui contar os sons", e)
        ouvir = 0
    try:
        musicas = sum(
            1 for a in Path(PASTA_MUSICAS).rglob("*") if a.suffix.lower() in (".mp3", ".m4a", ".wav", ".ogg", ".flac")
        )
    except OSError:
        musicas = 0
    canal = _canal_ligado()
    return [
        {"id": "sons", "feito": not ouvir, "texto": "Ouvir e aprovar os sons (uns 10 minutos)",
         "sem": "Sem isso, os vídeos saem sem efeito sonoro."},
        {"id": "musicas", "feito": musicas >= 5, "texto": "Colocar músicas da Biblioteca de áudio do YouTube na pasta musicas",
         "sem": "Sem isso, a trilha fica pobre."},
        {"id": "canal", "feito": canal and cfg.get("canal_contas") is not None,
         "texto": "Ligar o canal e deixar o Studio usar os números dele",
         "sem": "Sem isso, ele não aprende com o seu público."},
    ]  # fmt: skip


def _canal_ligado() -> bool:
    from canal import login

    try:
        return bool(login.situacao()["ligado"])
    except Exception:  # noqa: BLE001
        return False


def series_paradas(hoje: datetime | None = None) -> list:
    """As series sem episodio novo ha 14 dias e sem os melhores momentos: a tela oferece fazer."""
    from videos_longos import compilacao
    from videos_longos.serie_melhores import pasta_da_serie

    hoje = hoje or datetime.now()
    limite, por_serie = (hoje - timedelta(days=DIAS_PARADA)).strftime("%Y-%m-%d"), {}
    for f in compilacao.todas_as_lives():
        if f["serie"]:
            por_serie.setdefault(f["serie"], []).append(str(f["data"] or ""))
    return sorted(s for s, datas in por_serie.items() if len(datas) >= SERIE_MINIMO and max(datas) and max(datas) <= limite
                  and not pasta_da_serie(s).exists())  # fmt: skip


# ------------------------------------------------------------------ ligar, estado e as acoes
def ligar(dados: dict) -> dict:
    from automatico import vigia

    cfg = carregar_config()
    pasta = str(dados.get("pasta") or "").strip()
    if not pasta and (dados.get("escolher") or not cfg.get("automatico_pasta")):
        escolhida = escolher_pasta()
        if escolhida is None:
            return {"cancelou": True}
        pasta = str(escolhida)
    pasta = Path(pasta or cfg["automatico_pasta"])
    if porque := vigia.pasta_serve(pasta):
        raise Aviso(porque)
    _motor().ligar(pasta)
    return {"estado": estado()}


def escolher_videos() -> dict:
    """O botao "Escolher video": a caixa do Windows, e os escolhidos entram na frente da fila."""
    m = _motor()
    if not carregar_config().get("automatico_ligado"):
        raise Aviso("Ligue a edição automática primeiro, no botão Editar sozinho.")
    escolhidos = acoes.escolher_arquivos("Escolha o vídeo para o Studio editar (ou vários)")
    if not escolhidos:
        return {"cancelou": True}
    r = m.editar_escolhidos(escolhidos)
    if not r["entraram"]:
        raise Aviso("\n".join(r["fora"]))
    n = len(r["entraram"])
    texto = f"{r['entraram'][0]} entrou na fila." if n == 1 else f"{n} vídeos entraram na fila."
    if m.dados["pausado"]:
        texto += " A edição está pausada: clique em Continuar."
    esperam = [i for i in m.dados["itens"] if i["nome"] in r["entraram"] and i["situacao"] != "tirado" and m.falta_conferir(i)]
    if esperam:
        texto += " Falta você conferir o que fazer."
    return {"texto": "\n".join([texto, *(f"Ficou de fora: {x}" for x in r["fora"])]),
            "conferir": esperam[0]["id"] if len(esperam) == n == 1 else ""}  # fmt: skip


def estado() -> dict:
    """Tudo o que a tela Automático e o quadro do Inicio mostram."""
    from automatico import motor

    cfg, e = carregar_config(), _motor().estado()
    if not e["ligado"] and not _motor().dados["itens"]:
        return {**e, "prontos": [], "so_voce": [], "outro_studio": False}
    return {**e, "prontos": lista(), "so_voce": so_voce(cfg), "outro_studio": motor.outro_studio(),
            "tirar_papo": bool(cfg.get("automatico_tirar_papo")), "corretor": bool(cfg.get("automatico_corretor"))}  # fmt: skip


def aprender(sim: bool) -> dict:
    from aprendizado import estudo

    salvar_config({"aprender_ligado": sim})
    return abrir_aprender() if sim else estudo.limpar_temp(tudo=True) or {}


def tecnicas() -> dict:
    """A janela "O que o Studio aprendeu": uma linha por tecnica."""
    from aprendizado import testes_no_canal

    return testes_no_canal.para_a_tela()


def usar_tecnicas(chave: str, sim: bool) -> dict:
    """Liga ou desliga "usar na edicao" e "testar nos Shorts". Testar precisa dos numeros do canal, e de usar."""
    from canal import comparar

    if chave == "aprender_testar" and sim:
        if not comparar.ligadas():
            raise Aviso("Para testar, ligue o canal na tela Canal e deixe o Studio usar as contas dele.")
        salvar_config({"aprender_aplicar": True, "aprender_testar": True})
    else:
        salvar_config({chave: sim, **({} if sim or chave == "aprender_testar" else {"aprender_testar": False})})
    return tecnicas()


def mudar_tecnica(chave: str, desfazer: bool) -> dict:
    from aprendizado import sinais, sinais_longo, testes_no_canal

    try:
        if chave.startswith("serie:"):
            sinais_longo.desfazer(chave)
        elif not desfazer:
            testes_no_canal.usar_de_novo(chave)
        elif chave in sinais.do_dono():
            sinais.desfazer(chave)
        else:
            testes_no_canal.desfazer(chave)
    except ValueError as e:
        raise Aviso(str(e)) from None
    return tecnicas()


def abrir_aprender() -> dict:
    from aprendizado import estudo

    estudo.criar_pastas()
    return {"abriu": acoes.abrir(estudo.pasta_aprender())}


def executar(acao: str, dados: dict) -> dict | None:
    """As acoes desta tela (chamado pelo acoes.executar). None = nao e daqui."""
    from automatico import diario

    id_ = str(dados.get("item") or "")

    def fazer(ok) -> dict:
        if not ok:
            raise Aviso("Essa gravação não está mais na lista.")
        return {}

    def papo() -> dict:
        salvar_config({"automatico_tirar_papo": bool(dados.get("sim")), "automatico_papo_respondido": True})
        return {}

    def musicas() -> dict:
        from nucleo import comum

        comum.PASTA_MUSICAS.mkdir(parents=True, exist_ok=True)
        return {"abriu": acoes.abrir(comum.PASTA_MUSICAS)}

    def antigas() -> dict:
        vistos = _motor().dados["vistos"]
        return {
            "gravacoes": [{"chave": k, "nome": k.split("|")[0]} for k, v in vistos.items() if v == "ja_estava"][:300]
        }

    def segurar() -> dict:
        _motor().segurar = bool(dados.get("sim"))
        return {}

    botoes = {
        "automatico_ligar": lambda: ligar(dados),
        "automatico_desligar": lambda: _motor().desligar() or {},
        "automatico_estado": lambda: {"estado": estado()},
        "automatico_pausar": lambda: _motor().pausar() or {},
        "automatico_continuar": lambda: _motor().continuar() or {},
        "automatico_diario": lambda: {"diario": diario.ler(int(dados.get("quantas") or 200))},
        "automatico_tentar": lambda: fazer(_motor().tentar_de_novo(id_)),
        "automatico_tirar": lambda: fazer(_motor().tirar_da_fila(id_)),
        "automatico_tirados": tirados,
        "automatico_voltar": lambda: fazer(_motor().voltar_para_a_fila(id_)),
        "automatico_antigas": antigas,
        "automatico_escolher": escolher_videos,
        "automatico_incluir": lambda: fazer(_motor().incluir(str(dados.get("chave") or ""))),
        "automatico_papo": papo,
        "automatico_corretor": lambda: _motor().ligar_corretor(bool(dados.get("sim"))) or {},
        "automatico_descartados": descartados,
        "automatico_musicas": musicas,
        "aprender_ligar": lambda: aprender(bool(dados.get("sim"))),
        "aprender_pasta": abrir_aprender,
        "aprender_tecnicas": tecnicas,
        "aprender_usar": lambda: usar_tecnicas("aprender_aplicar", bool(dados.get("sim"))),
        "aprender_testar": lambda: usar_tecnicas("aprender_testar", bool(dados.get("sim"))),
        "aprender_desfazer": lambda: mudar_tecnica(str(dados.get("chave") or ""), True),
        "aprender_voltar": lambda: mudar_tecnica(str(dados.get("chave") or ""), False),
        "automatico_segurar": segurar,
        "automatico_series": lambda: {"series": series_paradas()},
        "automatico_serie": lambda: {"item": _motor().fazer_serie(str(dados.get("serie") or ""))["id"]},
        "automatico_desfazer": lambda: desfazer_decisoes(dados),
        "prontos_postar": lambda: postar(dados),
        "prontos_postar_todos": postar_todos,
        "prontos_trocar": lambda: trocar(dados),
        "prontos_descartar": lambda: descartar(dados),
        "prontos_voltar": lambda: trazer_de_volta(dados),
    }
    if acao not in botoes:
        return None
    _na_segunda_janela(acao)
    r = botoes[acao]()
    if acao not in ("automatico_estado", "automatico_diario"):
        with _trava:
            _lista["quando"] = 0.0
    return r
