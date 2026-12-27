# OS PASSOS do modo automatico: para cada um, "ja foi feito?" (olha o DISCO, por isso continua depois de uma queda sem
# repetir) e "rodar" (o mesmo comando do botao da tela, num processo separado e com prioridade baixa). A ordem, as pistas e as
# tentativas ficam no motor (automatico/motor.py); as contas, em automatico/decisoes.py.
# Regra dura: nada aqui posta, agenda ou manda video para lugar nenhum (testes/test_automatico_regras.py confere).
import hashlib
import json
import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from automatico import decisoes, diario, vigia
from interface_web import acoes
from nucleo import claude_local
from nucleo.comum import PASTA_SHORTS, PASTA_VIDEOS, carregar_config, gravar_json, ler_json, nome_seguro, tempo_txt

ANOTACAO = "automatico.json"  # na pasta do projeto: o que o automatico ja decidiu nele
COPIA = "edicao.antes_do_automatico.json"  # a edicao como a analise deixou, para desfazer
POUCA_FALA = 200  # palavras na live inteira
PESADO, CLAUDE = "pesado", "claude"


class Precisa(Exception):
    """So o dono resolve: a frase aparece em "Precisa de você"."""


def pasta(item: dict) -> Path:
    return PASTA_SHORTS / item["projeto"]


def trava_da_pista(pista: str) -> Path:
    return diario.pasta() / f"passo_{pista}.lock"


def rodar_modulo(modulo: str, *args, projeto: str = "", pista: str = PESADO):
    return acoes.rodar_script(modulo, *args, projeto=projeto,
                              embrulho=("automatico.passo", trava_da_pista(pista), os.getpid()))  # fmt: skip


def marca(arq: Path) -> str:
    try:
        return hashlib.md5(Path(arq).read_bytes()).hexdigest()  # noqa: S324 - so para saber se o arquivo mudou
    except OSError:
        return ""


def anotado(p: Path) -> dict:
    d = ler_json(p / ANOTACAO, {})
    return d if isinstance(d, dict) else {}


def anotar(p: Path, **novo):
    gravar_json(p / ANOTACAO, {**anotado(p), **novo})


# ------------------------------------------------------------------ juntar, transcrever, analisar
def juntou(item: dict) -> bool:
    if len(item["arquivos"]) < 2:
        return True
    return Path(item["video"]).is_file() and _partes_de(item) == [Path(a).name for a in item["arquivos"]]


def _partes_de(item: dict) -> list | None:
    """Os arquivos que estao no video juntado (o .partes.json so e gravado no fim). None = ainda nao acabou de juntar."""
    from videos_longos.juntar import arq_partes

    dados = ler_json(arq_partes(Path(item["video"])), None)
    return (
        [Path(x["arquivo"]).name for x in dados["partes"]] if isinstance(dados, dict) and dados.get("partes") else None
    )


def juntar(item: dict):
    from nucleo.limpeza import mandar_para_lixeira

    saida = Path(item["video"])
    saida.parent.mkdir(parents=True, exist_ok=True)
    if saida.exists() and _partes_de(item) is not None:
        raise Precisa(
            f"Já existe um vídeo juntado de outra live chamado {saida.name}. Mude o nome dele e tente de novo."
        )
    if saida.exists() and not mandar_para_lixeira([saida]):  # ficou pela metade quando o Studio fechou
        raise Precisa(
            "O vídeo juntado ficou pela metade e o Windows está segurando ele. Feche o vídeo e tente de novo."
        )
    return rodar_modulo("videos_longos.juntar", saida, *item["arquivos"], projeto=item["projeto"])


def transcreveu(item: dict) -> bool:
    p = pasta(item)
    video = (ler_json(p / "projeto.json", {}) or {}).get("video")
    return (p / "transcricao.json").exists() and bool(video) and Path(video) == Path(item["video"]).resolve()


def transcrever(item: dict):
    return rodar_modulo("nucleo.transcrever", "--sem-perguntas", "--projeto", item["projeto"], item["video"],
                        projeto=item["projeto"])  # fmt: skip


def guardar_pedido(item: dict, so_se_faltar: bool = False):
    """O pedido que o dono conferiu vai para a pasta do projeto, e a serie e o jogo para o projeto.json (o titulo sai com o numero
    certo). Quem confere e o motor: pedido sem confirmacao nunca e gravado aqui."""
    from nucleo import pedido

    p, d = pasta(item), item.get("pedido") or {}
    if not d.get("confirmado_em") or (so_se_faltar and (p / pedido.ARQUIVO).exists()):
        return
    pedido.gravar(p, d)
    projeto = ler_json(p / "projeto.json", None)
    if d["tipo"] == "episodio" and isinstance(projeto, dict):
        novo = {k: v for k, v in projeto.items() if k != "serie"}
        if d["serie"]:  # video solto, sem serie: nada de serie vazia no projeto (a publicacao poria a ultima serie usada nele)
            novo["serie"] = {"nome": d["serie"], "episodio": d["episodio"]}
        if d["jogo"] or d["serie"]:
            novo["jogo"] = d["jogo"] or d["serie"]
        if novo != projeto:
            gravar_json(p / "projeto.json", novo)


def da_para_refazer(p: Path) -> bool:
    """O video ja tem projeto. False = ainda nao foi analisado (so aproveita a transcricao); True = analisar de novo com as regras do
    pedido. Aviso = o dono ja mexeu ou ja tem episodio pronto: nada e feito por cima."""
    from nucleo import limpeza

    if not (p / "edicao.json").exists():
        return False
    if mexida_pelo_dono(p) or limpeza.gerados(p / "episodio"):
        raise acoes.Aviso(f"Esse vídeo já tem um projeto editado ({p.name}), e o Studio não mexe por cima do que é seu. Continue por "
                          "ele em Vídeos longos, ou exclua o projeto (o vídeo original fica) para começar de novo.")  # fmt: skip
    return True


def analisou_de_novo(item: dict):
    """Acabou a analise pedida com as regras novas: as decisoes de antes nao valem mais."""
    if not item.pop("reanalisar", None) or item.get("tipo") == "serie":
        return
    p = pasta(item)
    (p / COPIA).unlink(missing_ok=True)
    anotar(p, decidido_em="", minha_marca="", refez=False)


def analisou(item: dict) -> bool:
    p = pasta(item)
    if item.get("reanalisar"):
        return False
    return (p / "analise" / "analise.json").exists() and (p / "edicao.json").exists()


def analisar(item: dict):
    p = pasta(item)
    dele = (p / "edicao.json").exists() and mexida_pelo_dono(p)
    if dele and item.get("reanalisar"):  # ele mexeu depois de pedir (a vez na fila demora): vale o que ele deixou
        item.pop("reanalisar")
        diario.anotar("Você mexeu na edição desta live antes de chegar a vez dela: não analisei de novo.", item["projeto"])
        if analisou(item):
            item["edicao_do_dono"] = True
            return None
    item["edicao_do_dono"], item["revisados"] = dele, do_dono(p)
    return rodar_modulo("autoedit.analisar", pasta(item), projeto=item["projeto"])


# ------------------------------------------------------------------ os Shorts
def _cortes(item: dict):
    from shorts.cortes import ler_cortes

    return ler_cortes(pasta(item), gravar_migracao=False)


def escolheu(item: dict) -> bool:
    from shorts.cortes import ja_escolheu

    return (pasta(item) / "cortes.json").exists() and ja_escolheu(_cortes(item))


def escolher(item: dict):
    return acoes.pedir_cortes(item["projeto"], automatico=True)


def shorts_que_faltam(item: dict) -> list:
    """Os cortes escolhidos que ainda nao viraram video."""
    from shorts.cortes import escolhidos, maximo_de_shorts
    from shorts.plano_visual import ja_gerado

    dados = _cortes(item) or {}
    cortes = dados.get("cortes") if isinstance(dados.get("cortes"), list) else []
    return [n for n in sorted(escolhidos(cortes, maximo_de_shorts(carregar_config()))) if not ja_gerado(pasta(item), n)]


def gerou_shorts(item: dict) -> bool:
    return not shorts_que_faltam(item)


def gerar_shorts(item: dict):
    from shorts.lote import limpar_temporarios

    limpar_temporarios(pasta(item))
    return rodar_modulo("shorts.gerar_shorts", pasta(item), projeto=item["projeto"])


def rascunhos_shorts(item: dict) -> list:
    from nucleo.projetos import info_projeto
    from publicacao.rascunhos import rascunhos_de_shorts, shorts_prontos

    if not (pasta(item) / "prontos" / "publicacao.json").exists():
        return []
    info = info_projeto(pasta(item))
    return rascunhos_de_shorts(info, shorts_prontos(info))


def rascunhos_longos(item: dict) -> list:
    """Os episodios prontos (ou os videos da serie), como a revisao antes de publicar abre."""
    from nucleo.projetos import info_projeto
    from publicacao import fila, rascunhos

    p = pasta(item)
    info = info_projeto(p)
    if item.get("tipo") == "serie":
        return rascunhos.rascunhos_da_serie(info)
    lista = rascunhos.episodios_da_live(p)
    if len(lista) > 1:
        return rascunhos.rascunhos_de_longos(info)[0]
    um = rascunhos.rascunho_longo(info)
    if not um or fila.na_fila(um["video"]) or rascunhos.publicados(info["projeto"], lista):
        return []
    return [um]


# ------------------------------------------------------------------ conferir (sem o Claude: so numeros)
def chave_do_video(arq) -> str:
    try:
        return vigia.chave(Path(arq))
    except OSError:
        return ""


def por_conferir(item: dict, itens: list) -> list:
    feitos = item.get("conferidos") or {}
    return [i for i in itens if chave_do_video(i["video"]) not in feitos]


def medir(item: dict, itens: list):
    """Mede num processo separado; depois o motor chama conferir()."""
    arq = diario.pasta() / f"medir_{uuid.uuid4().hex[:8]}.json"
    arq.parent.mkdir(parents=True, exist_ok=True)
    gravar_json(arq, {"itens": itens, "so_medir": True})
    return rodar_modulo("publicacao.medir_video", arq, projeto=item["projeto"])


def conferir(item: dict, itens: list):
    """Le as medidas e guarda, por video, o que impede de aparecer em Prontos."""
    from publicacao import conferencia, medir_video

    cfg, conferidos = carregar_config(), item.setdefault("conferidos", {})
    for it in por_conferir(item, itens):
        if not medir_video.guardado(it["video"]):
            continue  # nao deu para medir: conta como passo que falhou
        r = conferencia.conferir(it, cfg)
        motivos = [x["detalhe"] or x["texto"] for x in r["itens"] if x["para"] and not x["espera"]]
        if r["pede_motivo"]:
            motivos.append(f"{r['repetido']['mesmo']}% dele já saiu em outro vídeo do canal.")
        conferidos[chave_do_video(it["video"])] = {"arquivo": Path(it["video"]).name, "motivos": motivos, "caminho": str(it["video"]),
                                                   "em": datetime.now().isoformat(timespec="seconds")}  # fmt: skip
        if motivos:
            diario.anotar(f"Separei “{it['titulo']}”: {' '.join(motivos)}", item["projeto"], "problema")
    for k, c in list(conferidos.items()):  # o video foi gerado de novo: o que se sabia da versao velha nao vale mais
        if c.get("caminho") and chave_do_video(c["caminho"]) != k:
            del conferidos[k]


# ------------------------------------------------------------------ decidir o episodio
def decidiu(item: dict) -> bool:
    return bool(anotado(pasta(item)).get("decidido_em"))


def mexida_pelo_dono(p: Path) -> bool:
    """O dono ja editou esta live? Um corte feito a mao, ou o arquivo nao e mais o que a analise (ou o proprio automatico)
    deixou. Sem saber como ele estava, algo revisado tambem conta: na duvida, e do dono."""
    dados = ler_json(p / "edicao.json", {}) or {}
    trechos = [t for t in dados.get("trechos") or [] if isinstance(t, dict)]
    if any(t.get("origem") == "manual" for t in trechos):
        return True
    minha = anotado(p).get("minha_marca")
    if minha:
        return minha != marca(p / "edicao.json")
    from autoedit import versoes

    escolheu = dados.get("versao_edicao") not in (None, "", versoes.PADRAO, carregar_config().get("autoedit_versao_padrao"))
    return escolheu or any(t.get("revisado") for t in trechos) or bool(dados.get("costura"))


def do_dono(p: Path) -> dict:
    """Marcas do que so o dono muda (o que ele aceitou ou recusou, e os cartoes): se mudarem enquanto um passo roda, ele mexeu.
    "corte" = tudo o que decide o que sai, para os passos que nao cortam nada."""
    existe, dados = (p / "edicao.json").exists(), ler_json(p / "edicao.json", {}) or {}

    def conta(x) -> str:
        return hashlib.md5(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()  # noqa: S324

    trechos = [t for t in dados.get("trechos") or [] if isinstance(t, dict)]
    return {"revisados": conta([(t.get("inicio"), t.get("fim"), t.get("acao")) for t in trechos if t.get("revisado")]),
            "costura": conta(dados.get("costura")) if existe else None,  # edicao nova: a analise pode por os cartoes dela
            "corte": conta([trechos, dados.get("cortes"), dados.get("versao_edicao")])}  # fmt: skip


def mudou_o_do_dono(p: Path, antes) -> bool:
    agora = do_dono(p)
    return not isinstance(antes, dict) or agora["revisados"] != antes["revisados"] or antes["costura"] not in (None, agora["costura"])


def edicao_e_minha(p: Path):
    """Anota como o edicao.json ficou depois da analise ou de uma decisao do automatico."""
    from aprendizado import sinais_longo

    anotar(p, minha_marca=marca(p / "edicao.json"))
    sinais_longo.fotografar(p, (ler_json(p / "edicao.json", {}) or {}).get("trechos") or [])


def decidir(item: dict):
    nome = item["projeto"]

    def trabalho(t):
        cancelar = t.cancelar
        t.escrever("Decidindo o que fica e o que sai do episódio...\n")
        decidir_agora(item, cancelar, lambda texto, *a: t.escrever(f"{texto}\n"))

    return acoes.rodar_funcao("Decidir o episódio", trabalho, nome, automatico=True)


def decidir_agora(item: dict, cancelar=None, avisar=print):
    p, nome = pasta(item), item["projeto"]
    if mexida_pelo_dono(p):
        diario.anotar("Você já mexeu na edição desta live: não mudei nada, vou gerar do jeito que você deixou.", nome)
        anotar(p, decidido_em=_agora(), do_dono=True)
        return
    if not (p / COPIA).exists():
        shutil.copy2(p / "edicao.json", p / COPIA)
    cfg = carregar_config()
    if _conferir_tamanho(item, p, cfg) == "refazer":
        return  # o motor ve que a analise saiu e comeca ela de novo
    _aviso_da_serie(p, nome, cfg)
    _conversas(p, nome, cfg)
    _dividir(p, nome, cfg, cancelar, avisar)
    anotar(p, decidido_em=_agora())


def _aviso_da_serie(p: Path, nome: str, cfg: dict):
    """Achou coisa demais para tirar e recuou (as travas de decidir_serie): o dono le no diario."""
    from autoedit import analisar, decidir_serie

    d = decidir_serie.ligado(p, cfg)
    if d and (aviso := decidir_serie.decidir(decidir_serie.material(p, analisar.info_projeto(p)[1], d, cfg))["aviso"]):
        diario.anotar(aviso, nome)


def _agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _visao(p: Path, cfg: dict) -> dict:
    from videos_longos import revisao_episodio as rev

    return rev.mostrar(rev.contexto(p, None, cfg))


def _da_categoria(p: Path) -> tuple:
    """(categoria do pedido, a analise falhou?). ("", False) sem pedido."""
    from autoedit import papeis
    from videos_longos import categorias

    d = categorias.pedido_do_episodio(p)
    if not d:
        return "", False
    from videos_longos.pedido_edicao import carregar_palavras

    # sem nenhuma conversa marcada e com bastante fala, a leitura do Claude falhou. Live jogada calada nao tem conversa mesmo
    falhou = (not papeis.ler(p)["blocos"] and len(carregar_palavras(p)) > POUCA_FALA) or not (p / "analise" / "imagem.json").exists()
    return categorias.regras(d["categoria"])["categoria"], falhou


def _conferir_tamanho(item: dict, p: Path, cfg: dict) -> str:
    from videos_longos.dividir_com_claude import plano_da_live

    base, nome = plano_da_live(p, cfg), item["projeto"]
    original, ficou = float(base["duracao"]), float(base["plano"]["dur_final"])
    r = decisoes.tamanho(original, ficou, str(base["dados"].get("versao_edicao") or ""), bool(anotado(p).get("refez")),
                         *_da_categoria(p))  # fmt: skip
    if r == "padrao":
        from interface_web.automacao import escolher_versao

        escolher_versao(nome, "padrao")
        edicao_e_minha(p)
        diario.anotar(f"Os cortes tiravam {100 * (1 - ficou / original):.0f}% da live. Achei demais e voltei para a versão "
                      "Padrão, que corta menos.", nome)  # fmt: skip
    elif r == "anotar":
        diario.anotar(f"Os cortes tiram {100 * (1 - ficou / original):.0f}% da live, já na versão Padrão. Dê uma olhada nesse "
                      "episódio.", nome, "problema")  # fmt: skip
    elif r == "refazer":
        anotar(p, refez=_agora(), minha_marca="")  # a analise nova grava outra edicao: ela tambem e do automatico
        (p / COPIA).unlink(missing_ok=True)  # e a copia para desfazer passa a ser a dela
        (p / "analise" / "analise.json").replace(p / "analise" / "analise.anterior.json")
        diario.anotar("A análise quase não achou o que cortar. Vou analisar de novo uma vez.", nome)
    elif r == "precisa":
        raise Precisa("Analisei duas vezes e quase nada sairia do vídeo: o episódio ficaria do tamanho da live. Abra no "
                      "editor, corte o que quiser e gere por lá.")  # fmt: skip
    return r


def _conversas(p: Path, nome: str, cfg: dict):
    from autoedit import eventos
    from videos_longos import revisao_episodio as rev

    sons = eventos.guardados(p)
    if sons is None:  # sem os sons nao da para dizer "sem reacao": na duvida, o papo fica

        def tem_reacao(a, b):
            return True

    else:

        def tem_reacao(a, b):
            return bool(eventos.na_janela(sons, a, b, eventos.REACOES))

    from autoedit import decidir_serie, olhar_live
    from videos_longos import categorias

    d = categorias.pedido_do_episodio(p)
    tirar, segura = bool(cfg.get("automatico_tirar_papo")), tem_reacao
    if d:  # com pedido, quem manda e ele. So sai o papo de quando ninguem jogava: sem ter olhado a live, continua so sugestao
        tirar = d["papo_chato"] == "tirar" and cfg.get("serie_modo") == "cortar" and bool(decidir_serie.ligado(p, cfg))
        menu = ("menu",) if categorias.da(d["categoria"])["menu_e_jogo"] else ()
        jogo = [x for x in olhar_live.acontecimentos(p) if x["tipo"] in (*decidir_serie.JOGO, *menu) and x["tipo"] != "farm"] if tirar else []

        def segura(a, b):
            return tem_reacao(a, b) or any(x["inicio"] < b and x["fim"] > a for x in jogo)

    for m in decisoes.conversas(_visao(p, cfg), segura, tirar):
        rev.mudar(p, None, m["o_que"], {"inicio": m["inicio"], "fim": m["fim"], "motivo": m["motivo"]})
        edicao_e_minha(p)
        diario.anotar(m["texto"], nome)


def _dono_mexeu_agora(p: Path, nome: str) -> bool:
    """O Claude levou minutos para responder: se o dono salvou a edicao enquanto isso, vale a dele."""
    if not mexida_pelo_dono(p):
        return False
    diario.anotar("Você mexeu na edição enquanto eu decidia: parei por aqui e vou gerar do seu jeito.", nome)
    anotar(p, do_dono=True)
    return True


def _dividir(p: Path, nome: str, cfg: dict, cancelar, avisar):
    """Um episodio so, a nao ser que o jogo mude no meio ou que ele passe de 3 horas depois de editado."""
    from autoedit import papeis
    from videos_longos import dividir_com_claude as dv
    from videos_longos import episodios as eps

    base = dv.plano_da_live(p, cfg)
    if len(eps.da_edicao(base["dados"], base["duracao"])) > 1:
        return
    blocos = papeis.ler(p)["blocos"]
    divisas = []
    if len(blocos) > 1 and claude_local.disponivel():
        dur = float(base["duracao"])
        r = claude_local.pedir_json(decisoes.pedido_dos_jogos(blocos), lambda d: decisoes.erros_dos_jogos(d, dur),
                                    cancelar, avisar, str(cfg.get("modelo_analise") or ""))  # fmt: skip
        divisas = decisoes.divisas_dos_jogos(r, dur)
    if divisas and not _dono_mexeu_agora(p, nome):
        lista, sai = [], eps.cortes_do_plano(base["plano"])
        for k, (t, _) in enumerate(divisas):
            lista = eps.dividir(lista, k, eps.grudar(t, sai, base["palavras"]), base["duracao"])
        dv.salvar_divisao(p, lista)
        edicao_e_minha(p)
        diario.anotar("A live mudou de jogo no meio, então virou um episódio para cada: "
                      + ", ".join(f"{j} a partir de {tempo_txt(t)}" for t, j in divisas) + ".", nome)  # fmt: skip
    elif not divisas and base["plano"]["dur_final"] > decisoes.MAIOR_EPISODIO and claude_local.disponivel():
        lista, _ = dv.sugerir_com_claude(p, nome, cfg, cancelar, None, avisar)
        if _dono_mexeu_agora(p, nome):
            return
        dv.salvar_divisao(p, _divisas_melhores(p, lista, base))
        edicao_e_minha(p)
        if len(lista) > 1:
            diario.anotar(f"Editado, o vídeo passava de 3 horas. Separei em {len(lista)} episódios.", nome)


def _divisas_melhores(p: Path, lista: list, base: dict) -> list:
    """Num episodio de serie com a live olhada: cada divisa vai para logo depois de uma conquista ou de um desfecho que esteja perto, e
    nunca fica no meio de uma tentativa ou de uma cena."""
    from autoedit import decidir_serie, papeis
    from videos_longos import episodios as eps

    m = decidir_serie.material(p, base["duracao"], d, carregar_config()) if (d := decidir_serie.ligado(p)) else None
    if not m or len(lista) < 2:
        return lista
    novas, sai = [dict(e) for e in lista], eps.cortes_do_plano(base["plano"])
    for k in range(1, len(novas)):
        t = eps.grudar(decidir_serie.divisa(float(novas[k]["inicio"]), m["acontecimentos"], papeis.ler(p)["blocos"]), sai, base["palavras"])
        proxima = float(novas[k + 1]["inicio"]) if k + 1 < len(novas) else float(base["duracao"])
        if t - novas[k - 1]["inicio"] >= eps.EPISODIO_MIN and proxima - t >= eps.EPISODIO_MIN:
            novas[k]["inicio"] = novas[k - 1]["fim"] = round(t, 3)
    return eps.normalizar(novas, base["duracao"])


# ------------------------------------------------------------------ gerar o episodio
def episodios_que_faltam(item: dict) -> int:
    from publicacao.rascunhos import episodios_da_live
    from videos_longos import episodios as eps

    lista = episodios_da_live(pasta(item))
    return sum(1 for s in eps.situacao_gerados(pasta(item), lista) if s != eps.GERADO)


def gerar_episodio(item: dict):
    return rodar_modulo("videos_longos.editar_episodio", pasta(item), projeto=item["projeto"])


# ------------------------------------------------------------------ titulo, descricao e thumb
def tem_textos(item: dict) -> bool:
    from interface_web import paginas

    return not paginas.precisa_textos_do_episodio(item["projeto"])


def escrever_textos(item: dict):
    from interface_web import paginas

    item["edicao_era_minha"] = None if mexida_pelo_dono(pasta(item)) else do_dono(pasta(item))
    return paginas.pedir_textos_do_episodio(item["projeto"], automatico=True)


def textos_escritos(item: dict):
    """Os textos entram no edicao.json: sem assinar de novo, o "Desfazer" acharia que foi o dono que mexeu."""
    antes, p = item.pop("edicao_era_minha", None), pasta(item)
    if isinstance(antes, dict) and not mudou_o_do_dono(p, antes) and antes["corte"] == do_dono(p)["corte"]:  # nem mexeu no meio
        edicao_e_minha(pasta(item))


def ident(it: dict) -> str:
    return str((it.get("episodio") or {}).get("id") or "ep")


def sem_embalagem(item: dict) -> list:
    """Os episodios ainda sem as sugestoes de titulo e thumb."""
    from publicacao import embalagem

    faltam = []
    for it in rascunhos_longos(item):
        g = embalagem.guardada(it["projeto"], ident(it))
        if not g or (not g.get("titulos") and decisoes.tipo_do_erro(g.get("aviso"))):
            faltam.append(it)
    return faltam


def embalar(item: dict):
    from publicacao import embalagem

    it = sem_embalagem(item)[0]
    destino = embalagem.pasta_de(it["projeto"], ident(it))
    destino.mkdir(parents=True, exist_ok=True)
    pedido = destino / f"pedido_{uuid.uuid4().hex[:6]}.json"
    gravar_json(pedido, it)
    return rodar_modulo("publicacao.embalagem", it["projeto"], pedido, projeto=it["projeto"], pista=CLAUDE)


def escolher_embalagem(item: dict):
    """Fica com um titulo e uma thumb de cada episodio (as outras opcoes continuam guardadas)."""
    from publicacao import embalagem

    escolhas = item.setdefault("escolhas", {})
    for it in rascunhos_longos(item):
        g = embalagem.guardada(it["projeto"], ident(it))
        qual = escolhas.setdefault(ident(it), {}) if g else {}
        for chave, lista, melhor in (
            ("titulo", "titulos", decisoes.melhor_titulo),
            ("thumb", "thumbs", decisoes.melhor_thumb),
        ):
            if (
                g and int(qual.get(chave, -1)) < 0
            ):  # -1 = da outra vez ainda nao tinha opcao (o limite do Claude acabou)
                qual[chave] = melhor(g.get(lista) or [])


# ------------------------------------------------------------------ melhores momentos de uma serie (um clique na tela)
def _passo_da_serie(item: dict) -> str:
    from nucleo.projetos import info_projeto

    p = pasta(item)
    return info_projeto(p)["proximo_longo"] if (p / "projeto.json").exists() else "serie_analisar"


def analisou_serie(item: dict) -> bool:
    return not item.get("reanalisar") and _passo_da_serie(item) != "serie_analisar"


def analisar_serie(item: dict):
    arq = diario.pasta() / f"serie_{uuid.uuid4().hex[:8]}.json"
    arq.parent.mkdir(parents=True, exist_ok=True)
    d = item.get("pedido") or {}
    um = {"pasta": item.get("pasta_playlist") or "", "serie": item["serie"], "perfil": "", "top10": d.get("top10"),
          "episodios": d.get("episodios"), "do_pedido": bool(d)}  # fmt: skip
    gravar_json(arq, [{"projeto": str(pasta(item)), "serie": item["serie"], "do_pedido": True} if d.get("tipo") == "retrospectiva" else um])
    return rodar_modulo("videos_longos.serie_melhores", "--fila", arq, projeto=item["projeto"])


def gerou_serie(item: dict) -> bool:
    return _passo_da_serie(item) in ("publicar", "pronto")


def gerar_serie(item: dict):
    """Sem a segunda duracao (P9): ela pediria para o dono assistir as duas e escolher."""
    from videos_longos import revisao_serie
    from videos_longos import roteiro_melhores as rm

    p = pasta(item)
    erradas = [x for x in revisao_serie.checklist(rm.guardado(p) or {}, revisao_serie.contexto(p)) if not x["ok"]]
    if erradas:
        raise Precisa("O roteiro da série precisa de uma olhada antes de gerar: "
                      + "; ".join(x["detalhe"] or x["texto"] for x in erradas[:3]))  # fmt: skip
    return rodar_modulo("videos_longos.render_melhores", p, projeto=item["projeto"])


def projeto_livre(nome: str, video: Path, ocupados) -> str:
    """O nome do projeto desta gravacao. Outro video ja usa: ganha " (2)", " (3)"... (nunca escreve por cima)."""
    base, k = nome_seguro(nome), 1
    while True:
        tenta = base if k == 1 else f"{nome_seguro(nome, 70)} ({k})"  # (o transcrever corta o nome em 80 letras)
        de_quem = (ler_json(PASTA_SHORTS / tenta / "projeto.json", {}) or {}).get("video")
        livre = not (PASTA_SHORTS / tenta).exists() or (de_quem and Path(de_quem) == Path(video).resolve())
        if livre and tenta.casefold() not in ocupados:
            return tenta
        k += 1


def pasta_das_juntadas() -> Path:
    """Numa pasta de dentro: o vigia so olha a raiz, entao nunca pega o video que ele mesmo juntou."""
    return PASTA_VIDEOS / "juntadas"
