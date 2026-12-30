# "Analisar a live" (Auto-Edit, Fase 1): roda as etapas em ordem, guardando cada uma em <projeto>\analise\
# (se o app fechar, as etapas prontas nao sao refeitas) e grava as SUGESTOES no edicao.json (versao 3).
#   Longo: 1 versao leve (proxy) -> 2 som -> 3 imagem -> 4 miniaturas -> 5 Claude olha as cenas
#          -> 6 Claude le a conversa -> 7 Claude escolhe os melhores momentos -> 8 decide os cortes (versoes.py)
#   Short (so a janela do Short, sem proxy nem Claude): som -> imagem -> decide
#   1.19.3: 2, 3 e 4 rodam AO MESMO TEMPO (so leem a versao leve, nenhuma precisa da outra), e 5, 6 e 7 tambem
#   (cada uma faz os seus pedidos ao Claude). A tela ve uma linha so por grupo (base.em_grupo).
#   Junto com 2, 3 e 4 roda o detector de risadas, gritos e sustos (eventos.py; desliga com detector_sons no config).
#   Series no automatico (docs/PLANO SERIES.md, Fase 3): com "olhar_live" ligado e o pedido do episodio confirmado, a etapa 5 vira "olhar a live
#   inteira" (olhar_live.py) e "tem alguem na camera?" (presenca.py). Desligado, tudo como sempre foi.
# Mudar a predefinicao depois e instantaneo: sugerir() so refaz a conta com os sinais guardados.
#
# Uso (a tela roda escondido e le o progresso):
#   python -m autoedit.analisar <pasta do projeto> [--sem-claude]
import os
import sys
import threading
import time
from pathlib import Path

from autoedit import (
    banco_momentos,
    classificar_cenas,
    classificar_fala,
    decidir_cortes,
    eventos,
    melhores_momentos,
    olhar_live,
    papeis,
    predefinicoes,
    presenca,
    proxy,
    sinais_audio,
    sinais_video,
    trechos,
)
from autoedit.base import Cancelado, areas_do_projeto, em_grupo, pasta_analise, progresso, usar_pesos
from nucleo.comum import carregar_config, gravar_json, ler_json, rodar
from videos_longos import categorias

ETAPAS_LONGO = 8
# quanto cada etapa pesa no tempo total (medido por alto numa live longa): versao leve, som, imagem, miniaturas,
# cenas, fala, melhores momentos, fim. So serve para a % do total e o "falta ..." da tela Tarefa.
PESOS_LONGO = (40, 12, 18, 4, 10, 6, 6, 4)


def info_projeto(pasta: Path) -> tuple:
    """(video original, duracao)."""
    from videos_longos.pedido_edicao import info_video

    return info_video(pasta)


def palavras_do_projeto(pasta: Path) -> list:
    from videos_longos.pedido_edicao import carregar_palavras

    return carregar_palavras(pasta)


def fonte_dos_sinais(pasta: Path, video: Path) -> Path:
    """O proxy (rapido de ler) se estiver pronto; senao o original."""
    pa = pasta_analise(pasta)
    return proxy.arq_proxy(pa) if proxy.proxy_pronto(pa, video) else video


def carregar_sinais(pasta: Path, inicio: float = 0.0, fim: float | None = None) -> dict:
    """Os sinais ja guardados (sem medir nada). Faltando algum, vem None."""
    from nucleo.comum import ler_json as ler

    pa = Path(pasta) / "analise"
    som = ler(pa / sinais_audio.nome_arquivo(inicio, fim))
    img = ler(pa / sinais_video.nome_arquivo(inicio, fim))
    if (som is None or img is None) and (inicio or fim is not None):  # janela de Short: usa a analise da live toda
        som = som or ler(pa / "som.json")
        img = img or ler(pa / "imagem.json")
    return {"som": som, "imagem": img, "cenas": ler(pa / "cenas.json"), "fala": papeis.ler(pasta)}


def regras_dos_papeis(pasta: Path, sinais: dict, palavras: list | None = None) -> papeis.Regras:
    """O que a leitura do Claude (o papel de cada trecho) e os sons ouvidos mudam nos cortes automaticos.
    palavras = None: le da transcricao, e so se precisar (a montagem das tentativas acerta as bordas nelas)."""
    leitura = sinais.get("fala") or {}
    if palavras is None and leitura.get("tentativas"):
        palavras = palavras_do_projeto(pasta)
    return papeis.regras(leitura, eventos.guardados(pasta), palavras or [], carregar_config())


def linha_do_tempo(pasta: Path, inicio: float, fim: float, sinais: dict | None = None,
                   palavras=None) -> decidir_cortes.Linha:  # fmt: skip
    """sinais / palavras ja lidos (o editor ja tem): nao le os arquivos grandes de novo."""
    sinais = sinais or carregar_sinais(pasta)
    cenas = (sinais.get("cenas") or {}).get("cenas") or []
    palavras = palavras if palavras is not None else palavras_do_projeto(pasta)
    return decidir_cortes.Linha(inicio, fim, palavras, sinais.get("som"), sinais.get("imagem"),
                                classificar_cenas.sem_jogo(cenas))  # fmt: skip


def sugerir(pasta: Path, tipo: str, regras: dict | None = None, inicio: float = 0.0, fim: float | None = None,
            duracao: float | None = None) -> list:  # fmt: skip
    """Sugestoes de corte com os sinais guardados e a predefinicao (instantaneo, nao mede nada de novo)."""
    if regras is None:
        regras = categorias.regras_do_projeto(pasta) if tipo == "longo" else predefinicoes.da(tipo)
    if fim is None:
        fim = duracao if duracao else info_projeto(pasta)[1]
    sinais = carregar_sinais(pasta, inicio, None if tipo == "longo" else fim)
    linha = linha_do_tempo(pasta, inicio, fim, sinais)
    if tipo != "longo":
        return decidir_cortes.decidir(linha, regras)
    base = decidir_cortes.decidir(linha, regras, (sinais.get("fala") or {}).get("papo_fora") or [],
                                  regras_dos_papeis(pasta, sinais, linha.palavras))  # fmt: skip
    return da_serie(pasta, regras, base, fim)


def da_serie(pasta: Path, regras: dict, base: list, duracao: float) -> list:
    """Num episodio com pedido e a live olhada, junta as saidas, esperas e farm (decidir_serie.py). Senao, nada muda."""
    if not regras.get("categoria"):  # sem pedido, ou Enxuto e "Cortar mais", que sao outro pedido do dono
        return base
    from autoedit import decidir_serie

    return decidir_serie.com_serie(pasta, base, duracao)


def gravar_no_edicao(pasta: Path, sugestoes: list, regras: dict, introducao, video: Path, duracao: float,
                     versao: str | None = None):  # fmt: skip
    """Junta as sugestoes no edicao.json (cria se nao existir), sem perder os seus cortes manuais."""
    from videos_longos.pedido_edicao import VERSAO_EDICAO, campos_novos, gravar_edicao, migrar_arquivo, para_interno

    arq = Path(pasta) / "edicao.json"
    if arq.exists():
        migrar_arquivo(pasta)
        dados = para_interno(ler_json(arq, {}) or {})
    else:
        dados = {"versao": VERSAO_EDICAO, "cortes": [], "capitulos": []}
    dados.update({k: v for k, v in campos_novos(dados).items() if k not in dados})
    antigos = trechos.normalizar(dados.get("trechos"), duracao)
    dados["trechos"] = trechos.mesclar_reanalise(antigos, sugestoes)
    dados["predefinicao"] = {"nome": regras["nome"], "versao": regras["versao"], "tipo": regras["tipo"]}
    dados["tipo"] = "longo"
    dados["video_original"] = str(video)
    if versao:
        dados["versao_edicao"] = versao  # qual versao (Padrao, Enxuto, Melhores momentos...) esta no editor
    if introducao and not dados.get("introducao"):
        dados["introducao"] = introducao
    papeis.aplicar_na_edicao(dados, papeis.ler(pasta), palavras_do_projeto(pasta), duracao)  # a regra do desfecho
    if not arq.exists():  # edicao nova: leva o que o Studio aprendeu ate hoje (aprendizado/aplicar.py; desligado = nada)
        from aprendizado import aplicar

        aplicar.no_episodio(pasta, dados)
    gravar_edicao(arq, dados)
    from aprendizado import sinais_longo

    sinais_longo.fotografar(pasta, dados["trechos"], sugestoes)  # o que o Studio decidiu, para comparar com o que o dono postar
    return dados


def juntas(tarefas: dict, evento: threading.Event) -> dict:
    """Roda as tarefas {nome: funcao} AO MESMO TEMPO e devolve {nome: resultado}. Se uma der erro, o evento avisa
    as outras para pararem (parar() olha ele) e o erro sobe; Cancelado so sobe se nenhuma outra deu erro de verdade."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    resultados, erro, cancelado = {}, None, None
    with ThreadPoolExecutor(max_workers=len(tarefas)) as linhas:
        futuros = {linhas.submit(f): nome for nome, f in tarefas.items()}
        for futuro in as_completed(futuros):
            try:
                resultados[futuros[futuro]] = futuro.result()
            except Cancelado as e:
                cancelado = cancelado or e
                evento.set()
            except BaseException as e:  # noqa: BLE001 (o erro sobe depois que as outras pararem)
                erro = erro or e
                evento.set()
    if erro is not None:
        raise erro
    if cancelado is not None:
        raise cancelado
    return resultados


def analisar_longo(pasta: Path, usar_claude: bool = True, cancelar=None, avisar=print, pedir_cenas=None,
                   pedir_fala=None, pedir_melhores=None, adiantada=None, pedir_olhar=None,
                   pedir_presenca=None) -> dict:  # fmt: skip
    """Todas as etapas da live. Devolve {"sugestoes", "introducao", "avisos", "tempos"}.
    adiantada = proxy.VersaoLeveAdiantada que a transcricao ja comecou (a etapa 1 espera ela)."""
    pasta = Path(pasta)
    presenca.limpar_sobras()  # fotos que uma analise fechada a forca deixou (de qualquer live): saem agora
    video, dur = info_projeto(pasta)
    if not video.exists():
        raise RuntimeError(f"Não achei o vídeo original: {video}. Ele foi movido ou renomeado?")
    pa = pasta_analise(pasta)
    cfg = carregar_config()
    camera, jogo = areas_do_projeto(pasta, cfg)
    evento = threading.Event()
    # parar: voce cancelou OU uma etapa que roda junto deu erro (o evento tambem para os pedidos ao Claude)
    def parar() -> bool:
        return bool(cancelar and cancelar()) or evento.is_set()

    avisos, tempos, n = [], {}, ETAPAS_LONGO
    if not camera and not jogo:
        avisos.append("A área da câmera não está marcada: o movimento é medido na imagem inteira "
                      "(a câmera pode esconder trechos sem ação). Marque em Configurações.")  # fmt: skip

    def etapa(nome, funcao):
        t = time.monotonic()
        r = funcao()
        tempos[nome] = round(time.monotonic() - t, 1)
        return r

    usar_pesos(PESOS_LONGO)
    try:
        if adiantada is not None:
            etapa("espera_versao_leve", lambda: adiantada.esperar((1, n), parar))
        return _etapas_longo(pasta, video, dur, pa, cfg, camera, jogo, evento, parar, avisos, tempos, n, etapa,
                             usar_claude, avisar, pedir_cenas, pedir_fala, pedir_melhores, pedir_olhar,
                             pedir_presenca)  # fmt: skip
    finally:
        usar_pesos(None)


def _escutar_sons(video: Path, pasta: Path, parar, avisos: list, etapa) -> dict | None:
    """Risadas, gritos, sustos e silencios da live (analise\\eventos.json). E um extra: se falhar, vira um aviso e a
    analise continua como se ele nao existisse. So o Cancelar sobe."""
    try:
        return eventos.detectar(video, pasta, parar, lambda t: avisos.append(t.replace("[AVISO] ", "")),
                                lambda f: progresso(*etapa, "Risadas e gritos", f))  # fmt: skip
    except Cancelado:
        raise
    except (Exception, SystemExit) as e:  # noqa: BLE001
        avisos.append(f"Não consegui procurar risadas e gritos: {e}")
        return None
    finally:
        progresso(*etapa, "Risadas e gritos", 1.0)  # ja estava guardado, ou falhou: a barra nao pode ficar parada


class _Parar:
    """O Cancelar da analise com a cara de um threading.Event (e o que os pedidos ao Claude olham)."""

    def __init__(self, parar):
        self.is_set = parar


def _pedido_para_olhar(pasta: Path, cfg: dict) -> dict | None:
    """O pedido do episodio, se e para olhar a live inteira: chave ligada e pedido confirmado pelo dono. None = como sempre."""
    if not cfg.get("olhar_live"):
        return None
    from nucleo import pedido

    d = categorias.pedido_do_episodio(pasta)
    return d if d and pedido.confirmado(d) else None


def _olhar_tudo(video, px, pasta, dur, camera, jogo, cfg, pedido_do_dono, sem_certeza, evento, avisar, n_etapa, etapa,
                pedir_olhar, pedir_presenca) -> dict:  # fmt: skip
    """A live inteira e, se ligado, quem esta na camera (um depois do outro: dividem a etapa 5 e o limite do Claude)."""
    com_presenca = bool(cfg.get("presenca_ligada", True))
    sobre = {"jogo": pedido_do_dono["jogo"], "categoria": categorias.da(pedido_do_dono["categoria"])["nome"]}
    visto = etapa("olhar", lambda: olhar_live.olhar(
        video, px, pasta, dur, camera, jogo, sobre, None, sem_certeza, evento, avisar, n_etapa, pedir_olhar, True,
        (0.0, 0.8 if com_presenca else 1.0)))  # fmt: skip
    avisos = [visto.get("aviso")]
    if com_presenca:
        avisos.append(etapa("presenca", lambda: presenca.procurar(
            video, px, pasta, dur, camera, evento, avisar, n_etapa, pedir_presenca, True, (0.8, 1.0))).get("aviso"))  # fmt: skip
    progresso(*n_etapa, olhar_live.NOME, 1.0)
    return {"cenas": visto["cenas"], "aviso": " ".join(a for a in avisos if a)}


def _etapas_longo(pasta, video, dur, pa, cfg, camera, jogo, evento, parar, avisos, tempos, n, etapa, usar_claude,
                  avisar, pedir_cenas, pedir_fala, pedir_melhores, pedir_olhar=None,
                  pedir_presenca=None) -> dict:  # fmt: skip
    px = etapa("proxy", lambda: proxy.gerar_proxy(video, pa, dur, parar, (1, n)))
    # os "ouvidos" (eventos.py) escutam junto com a etapa 2. Eles demoram mais que medir o som: a barra da etapa 2
    # passa a ser a deles, e a medida do som entra no grupo como uma etapa a mais, que quase nao pesa (n + 1)
    ouvir = bool(cfg.get("detector_sons", True))
    tarefas = {
        "som": lambda: etapa("som", lambda: sinais_audio.medir(
            px, pa, dur, cancelar=parar, etapa=(n + 1 if ouvir else 2, n))),
        "imagem": lambda: etapa("imagem", lambda: sinais_video.medir(
            px, pa, dur, camera, jogo, cancelar=parar, etapa=(3, n), so_quadros_chave=True)),
        "miniaturas": lambda: etapa("miniaturas", lambda: proxy.miniaturas_ou_nada(px, video, pa, dur, parar, (4, n))),
    }  # fmt: skip
    if ouvir:
        tarefas["sons"] = lambda: etapa("sons", lambda: _escutar_sons(video, pasta, parar, avisos, (2, n)))
    with em_grupo("Som, imagem e miniaturas", (2, 3, 4, n + 1) if ouvir else (2, 3, 4)):
        r = juntas(tarefas, evento)
    som, img = r["som"], r["imagem"]
    linha = decidir_cortes.Linha(0.0, dur, palavras_do_projeto(pasta), som, img)
    cenas = {"cenas": []}
    fala = dict(classificar_fala.VAZIO)
    if usar_claude:
        from nucleo import claude_local

        if parar():
            raise Cancelado()
        with em_grupo("O Claude olhando a live (cenas, conversa e melhores momentos)", (5, 6, 7)):
            def conversa() -> dict:
                """A live e lida UMA vez: os papeis de cada trecho e os melhores momentos vem no mesmo pedido."""
                uma_so = pedir_fala is None and pedir_melhores is None
                lida = etapa("fala", lambda: classificar_fala.classificar(
                    video, pasta, pa, evento, avisar, (6, n), pedir_fala, com_momentos=uma_so))
                if uma_so and lida.get("aviso") and claude_local.disponivel():  # falhou: nao gasta de novo com a mesma live
                    return {"fala": lida, "melhores": {}}
                return {"fala": lida, "melhores": etapa("melhores", lambda: melhores_momentos.classificar(
                    video, pasta, pa, evento, avisar, (7, n), pedir_melhores))}  # fmt: skip

            pedido_do_dono = _pedido_para_olhar(pasta, cfg)

            def olhar_cenas() -> dict:
                if pedido_do_dono is None:
                    return etapa("cenas", lambda: classificar_cenas.classificar(
                        video, px, pa, dur, linha.sem_certeza, camera, jogo, evento, avisar, (5, n), pedir_cenas))
                return _olhar_tudo(video, px, pasta, dur, camera, jogo, cfg, pedido_do_dono, linha.sem_certeza,
                                   _Parar(parar), avisar, (5, n), etapa, pedir_olhar, pedir_presenca)  # fmt: skip

            r = juntas({
                "cenas": olhar_cenas,
                "conversa": conversa,
            }, evento)  # fmt: skip
        cenas, fala, melhores = r["cenas"], r["conversa"]["fala"], r["conversa"]["melhores"]
        avisos += [a for a in (cenas.get("aviso"), fala.get("aviso"), melhores.get("aviso")) if a]
    else:
        avisos.append("Análise sem o Claude: menu/loading só pela tela preta, sem 'papo fora do jogo' e sem os "
                      "melhores momentos.")  # fmt: skip
    # as sugestoes que entram no edicao.json: as da versao padrao (Configuracoes; "padrao" se nao tiver escolhido).
    # O editor mostra as outras versoes com a duracao de cada uma, para trocar na hora.
    from autoedit import versoes, zonas

    try:  # 1.20.0: zonas proibidas dos melhores momentos (intro, despedida, outro, menu, frases inventadas)
        zonas.calcular(pasta, dur, video=video)
    except Exception as e:  # noqa: BLE001 - sem as zonas a analise continua (os melhores momentos ficam sem elas)
        from nucleo.registro import registrar

        registrar("análise: não consegui calcular as zonas proibidas", e)
        avisos.append(f"Não consegui marcar as zonas proibidas (intro, despedida...): {e}")
    versao = str(cfg.get("autoedit_versao_padrao") or versoes.PADRAO)
    if categorias.pedido_do_episodio(pasta):  # episodio de serie: vale a categoria do jogo, e nunca o Enxuto
        versao = versoes.PADRAO
    intro = papeis.na_pausa(fala.get("introducao"), linha.palavras)
    protegidos = [(intro["inicio"], intro["fim"])] if intro else []
    sugestoes = versoes.sugestoes(pasta, versao, dur, protegidos) if versao in versoes.NOMES else None
    if sugestoes is None:
        versao = versoes.PADRAO
        sugestoes = versoes.sugestoes(pasta, versao, dur, protegidos)
    regras = categorias.regras_do_projeto(pasta)
    gravar_no_edicao(pasta, sugestoes, regras, intro, video, dur, versao)
    gravar_json(pa / "analise.json", {"tempos": tempos, "avisos": avisos, "duracao": dur,
                                      "predefinicao": {"nome": regras["nome"], "versao": regras["versao"]}})  # fmt: skip
    banco_momentos.guardar_projeto(pasta)  # o banco de momentos do ano (nunca da erro)
    print(f"[{n}/{n}] Decidindo os cortes  100.0%", flush=True)
    return {"sugestoes": sugestoes, "introducao": intro, "avisos": avisos, "tempos": tempos}


def analisar_janela(pasta: Path, inicio: float, fim: float, cancelar=None) -> dict:
    """Janela de um Short (com folga): som e imagem so desse pedaco, do video original. Sem Claude."""
    pasta = Path(pasta)
    video, dur = info_projeto(pasta)
    if not video.exists():
        raise RuntimeError(f"Não achei o vídeo original: {video}.")
    inicio, fim = max(0.0, inicio), min(dur, fim) if dur else fim
    pa = pasta_analise(pasta)
    parar = cancelar or (lambda: False)
    camera, jogo = areas_do_projeto(pasta)
    if not (pa / "som.json").exists():
        sinais_audio.medir(video, pa, dur, inicio, fim, cancelar=parar, etapa=(1, 2))
    if not (pa / "imagem.json").exists():
        sinais_video.medir(video, pa, dur, camera, jogo, inicio, fim, cancelar=parar, etapa=(2, 2))
    return carregar_sinais(pasta, inicio, fim)


ARQ_ANDAMENTO = "analisando.json"  # em <projeto>\analise\: existe (e e atualizado) enquanto a analise roda
SEGUNDOS_VIVO = 30  # andamento mais velho que isso = a analise parou (app fechado, PC desligou)


def andamento(pasta: Path) -> dict | None:
    """A analise desta live esta rodando agora (em qualquer processo)? Devolve {"linha", "inicio", "atualizado"}
    com a ultima linha de progresso ("[k/n] etapa xx%"), ou None se nao estiver rodando."""
    dados = ler_json(Path(pasta) / "analise" / ARQ_ANDAMENTO, None)
    if not isinstance(dados, dict) or time.time() - float(dados.get("atualizado") or 0) > SEGUNDOS_VIVO:
        return None
    if dados.get("pid"):  # 1.16.0: clicou em Parar (o programa foi fechado a forca): nao esta mais rodando
        from redes_sociais.estado import pid_vivo

        try:
            if not pid_vivo(int(dados["pid"])):
                return None
        except (TypeError, ValueError, OSError):
            pass
    return dados


def _anotar_andamento(pasta: Path, parar: threading.Event):
    """Enquanto a analise roda, grava a ultima linha de progresso a cada 3 s (para o editor acompanhar)."""
    from autoedit.base import ultima_linha_de_progresso

    arq = pasta_analise(pasta) / ARQ_ANDAMENTO
    inicio = time.time()
    while True:
        try:
            gravar_json(arq, {"linha": ultima_linha_de_progresso(), "inicio": inicio, "atualizado": time.time(),
                              "pid": os.getpid()})  # fmt: skip
        except OSError:
            pass
        if parar.wait(3):
            break
    try:
        arq.unlink()
    except OSError:
        pass


def analisar_com_andamento(pasta: Path, usar_claude: bool = True, adiantada=None) -> dict:
    """analisar_longo + o arquivo de andamento (o editor ve que esta rodando e mostra onde esta)."""
    pasta = Path(pasta)
    parar = threading.Event()
    anotador = threading.Thread(target=_anotar_andamento, args=(pasta, parar), daemon=True)
    anotador.start()
    try:
        return analisar_longo(pasta, usar_claude=usar_claude, adiantada=adiantada)
    finally:
        parar.set()
        anotador.join(5)


def main():
    args = sys.argv[1:]
    if not args:
        print("Uso: python -m autoedit.analisar <pasta do projeto> [--sem-claude]")
        sys.exit(1)
    pasta = Path(args[0])
    r = analisar_com_andamento(pasta, usar_claude="--sem-claude" not in args)
    cortes = [s for s in r["sugestoes"] if s["acao"] == "cortar"]
    print(f"\nPronto: {len(r['sugestoes'])} sugestões ({len(cortes)} cortes, "
          f"{sum(s['fim'] - s['inicio'] for s in cortes) / 60:.1f} min a menos).")  # fmt: skip
    for a in r["avisos"]:
        print(f"[AVISO] {a}")
    from nucleo import claude_local

    if gasto := claude_local.gasto_txt():
        print(gasto)
    print("Tempo de cada etapa (s): " + ", ".join(f"{k} {v}" for k, v in r["tempos"].items()))


if __name__ == "__main__":
    rodar(main)
