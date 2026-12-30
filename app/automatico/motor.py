# O MOTOR do modo automatico: uma fila em disco (automatico\fila.json) que leva cada gravacao de "caiu na pasta" ate "pronta
# para postar". Fechou no meio ou faltou luz: continua do passo em que estava (cada passo confere no disco o que ja foi feito).
#   - duas pistas: um passo PESADO por vez (Whisper, ffmpeg) e um pedido ao CLAUDE por vez; a analise e o episodio usam as duas;
#   - a gravacao mais nova passa na frente, mas nao interrompe o que esta rodando;
#   - cada passo tem 2 tentativas; falhou nas duas, o item vira "precisa de voce" e a fila segue para o proximo;
#   - o clique do dono sempre vence: passo do mesmo projeto para na hora, e tarefa pesada dele segura as novas;
#   - limite do Claude, login vencido, disco cheio e HD desligado NAO contam como falha: a fila espera e tenta de novo.
# O motor roda numa linha separada dentro do Studio (janela.py liga e desliga). tick() faz uma volta so, sem esperar: e o que
# os testes chamam. O que cada passo faz fica em automatico/passos.py.
import threading
import time
import uuid
from datetime import datetime
from functools import partial
from pathlib import Path

from aprendizado.na_fila import Estudo
from automatico import corretor, decisoes, diario, momento, partes, passos, vigia
from automatico.passos import CLAUDE, PESADO, Precisa
from interface_web import acoes
from nucleo import claude_local, pedido
from nucleo.comum import PASTA_SHORTS, carregar_config, gravar_json, ler_json, salvar_config, tempo_txt
from nucleo.registro import registrar
from nucleo.trava import presa, trava

VERSAO = 1
VOLTA = 2.0  # segundos entre uma volta e outra
TENTATIVAS = 2
ESPERAR_CLAUDE = 30 * 60.0
ESPERAR_DISCO = 10 * 60.0
ESPERAR_FECHAR = 60.0  # o Windows estava fechando tudo: espera isto e tenta de novo
FECHOU_MAX = 5  # vezes seguidas; mais que isso nao e o Windows fechando, e um defeito de verdade
# tarefa do dono que nao atrapalha a edicao: nao faz o automatico ceder a vez
LEVES = ("publicacao.", "canal.", "redes_sociais.", "nucleo.amostra_efeito")
NOMES_LEVES = ("Publicar no YouTube", "Ligar o canal", "Aprender com os números", "Liberar espaço")

NOMES_PESADOS = ("Analisar várias lives",)  # rodam dentro do Studio, mas pesam no PC

FEITO, FALHOU = "feito", "falhou"


class Passo:
    """nome, a frase para a tela, a cadeia (a falha numa nao segura a outra), as pistas e o que ele precisa do Claude."""

    def __init__(self, nome, frase, cadeia, pistas, feito, rodar, falta=None, depois=None, claude=False,
                 desistir=None):  # fmt: skip
        self.nome, self.frase, self.cadeia, self.pistas = nome, frase, cadeia, pistas
        self.feito, self.rodar, self.depois = feito, rodar, depois
        self.falta = falta or (lambda item: 0)  # quanto falta: diminuiu = andou, e nao conta como tentativa
        self.claude = claude or CLAUDE in pistas
        self.desistir = desistir  # passo do corretor: se ele falhar, o video segue como estava, sem chamar o dono


def _conferir(nome, frase, cadeia, rascunhos):
    return Passo(nome, frase, cadeia, (PESADO,), lambda i: not passos.por_conferir(i, rascunhos(i)),
                 lambda i: passos.medir(i, passos.por_conferir(i, rascunhos(i))),
                 falta=lambda i: len(passos.por_conferir(i, rascunhos(i))),
                 depois=lambda i: passos.conferir(i, rascunhos(i)))  # fmt: skip


def _embalar(cadeia):
    return Passo("embalar", "Escolhendo o título e a thumb", cadeia, (CLAUDE,), lambda i: not passos.sem_embalagem(i),
                 passos.embalar, falta=lambda i: len(passos.sem_embalagem(i)), depois=passos.escolher_embalagem)  # fmt: skip


def _corrigir(tipo, cadeia, rascunhos, pistas):
    """O corretor (automatico/corretor.py): olhar, consertar uma vez, medir o que mudou e ficar com a melhor versao."""
    nome = "shorts" if tipo == corretor.SHORT else "episodio"
    oque = "os Shorts" if tipo == corretor.SHORT else "o episódio"
    desistir = partial(corretor.desistir, tipo=tipo)
    medir = _conferir(f"medir_{nome}", "Conferindo o que foi consertado", cadeia, rascunhos)
    medir.desistir = desistir

    def a_decidir(item):
        return len(corretor.por_comparar(item, tipo)) + len(corretor.a_consertar(item, tipo))

    def outra_rodada(item):
        """Os episodios sao consertados um por vez: decidiu este, volta para o proximo."""
        if corretor.a_consertar(item, tipo):
            for p in (f"consertar_{nome}", f"medir_{nome}"):
                item["passos"].pop(p, None)

    return [
        Passo(f"olhar_{nome}", f"Olhando {oque} como um editor", cadeia, (CLAUDE,), lambda i: not corretor.por_olhar(i, tipo),
              lambda i: corretor.olhar(i, tipo), falta=lambda i: len(corretor.por_olhar(i, tipo)), desistir=desistir),
        Passo(f"consertar_{nome}", f"Consertando {oque}", cadeia, pistas, lambda i: not corretor.por_consertar(i, tipo),
              lambda i: corretor.consertar(i, tipo), falta=lambda i: corretor.quanto_falta(i, tipo), desistir=desistir),
        medir,
        Passo(f"comparar_{nome}", "Vendo se o conserto ficou melhor", cadeia, (CLAUDE,), lambda i: not a_decidir(i),
              lambda i: corretor.comparar(i, tipo), falta=a_decidir, depois=outra_rodada, desistir=desistir),
        Passo(f"remedir_{nome}", "Conferindo o que voltou", cadeia, (PESADO,), medir.feito, medir.rodar, medir.falta, medir.depois,
              desistir=desistir),
    ]  # fmt: skip


AS_DUAS = (PESADO, CLAUDE)
DA_GRAVACAO = [
    Passo("juntar", "Juntando as partes", "base", (PESADO,), passos.juntou, passos.juntar),
    Passo("transcrever", "Transcrevendo", "base", (PESADO,), passos.transcreveu, passos.transcrever),
    Passo("analisar", "Analisando", "analise", AS_DUAS, passos.analisou, passos.analisar, depois=passos.analisou_de_novo),
    Passo("escolher", "Escolhendo os Shorts", "shorts", (CLAUDE,), passos.escolheu, passos.escolher),
    Passo("gerar_shorts", "Gerando os Shorts", "shorts", (PESADO,), passos.gerou_shorts, passos.gerar_shorts,
          falta=lambda i: len(passos.shorts_que_faltam(i))),
    _conferir("conferir_shorts", "Conferindo os Shorts", "shorts", passos.rascunhos_shorts),
    *_corrigir(corretor.SHORT, "shorts", passos.rascunhos_shorts, (PESADO,)),
    Passo("decidir", "Decidindo o episódio", "episodio", (CLAUDE,), passos.decidiu, passos.decidir),
    Passo("gerar_episodio", "Gerando o episódio", "episodio", AS_DUAS, lambda i: not passos.episodios_que_faltam(i),
          passos.gerar_episodio, falta=passos.episodios_que_faltam),
    _conferir("conferir_episodio", "Conferindo o episódio", "episodio", passos.rascunhos_longos),
    *_corrigir(corretor.LONGO, "episodio", passos.rascunhos_longos, AS_DUAS),
    Passo("textos", "Escrevendo o título e a descrição", "episodio", (CLAUDE,), passos.tem_textos, passos.escrever_textos,
          depois=passos.textos_escritos),
    _embalar("episodio"),
    Passo("escolher_titulo", "Escolhendo o título", "episodio", (CLAUDE,), lambda i: not corretor.sem_titulo_escolhido(i),
          corretor.escolher_titulo, falta=lambda i: len(corretor.sem_titulo_escolhido(i)), desistir=lambda i: None),
]  # fmt: skip
DA_SERIE = [
    Passo("analisar_serie", "Analisando a série", "serie", AS_DUAS, passos.analisou_serie, passos.analisar_serie,
          depois=passos.analisou_de_novo),
    Passo("gerar_serie", "Gerando os vídeos da série", "serie", AS_DUAS, passos.gerou_serie, passos.gerar_serie),
    _conferir("conferir_serie", "Conferindo os vídeos da série", "serie", passos.rascunhos_longos),
    _embalar("serie"),
]  # fmt: skip


def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _ninguem_mexeu(item: dict) -> bool:
    """O automatico rodou a analise, nada era do dono antes e ele nao aceitou nem recusou nada enquanto ela rodava (nem numa tentativa que caiu)."""
    dele, antes = item.pop("edicao_do_dono", None), item.pop("revisados", None)
    return dele is False and not passos.mudou_o_do_dono(passos.pasta(item), antes)


class Motor:
    def __init__(self, relogio=time.time, monotonico=time.monotonic):
        self.relogio, self.monotonico = relogio, monotonico
        self.trava = threading.RLock()
        self.vigia = vigia.Vigia(monotonico)
        self.primeira_vez = {}  # chave -> quando esta gravacao foi vista pronta pela primeira vez
        self.ultima_olhada = None
        self.rodando = {}  # (id do item, nome do passo) -> {"tarefa", "pistas", "faltava", "cedeu"}
        self.avisos = []  # o que a janela mostra no Windows: uma frase por gravacao que terminou
        self.segurar = False  # vai atualizar o Studio: nao comeca passo novo
        self.reservados = {}  # projeto -> ate quando o dono tem a vez, depois de um clique
        self.espera = {}  # id do item -> por que ele esta esperando agora
        cfg = carregar_config()
        self.corretor, self.ligado = corretor.ligado(cfg), bool(cfg.get("automatico_ligado"))  # relidos a cada volta
        self.ultima_largada = float("-inf")
        self.dados = self._ler()
        self.estudo = Estudo(self)

    # ------------------------------------------------------------------ o arquivo
    @staticmethod
    def arquivo() -> Path:
        return diario.pasta() / "fila.json"

    def _ler(self) -> dict:
        d = ler_json(self.arquivo(), None)
        if d is None and self.arquivo().exists():  # estragado: guarda uma copia e recomeca sem reeditar tudo
            copia = self.arquivo().with_suffix(".estragado.json")
            try:
                self.arquivo().replace(copia)
            except OSError as e:
                registrar("modo automático: a fila estava estragada", e)
            d = {"refazer_lista": True}
        d = d if isinstance(d, dict) else {}
        d.setdefault("versao", VERSAO)
        d.setdefault("pausado", False)
        d.setdefault("claude", {})  # {"tipo", "ate", "frase"} enquanto o Claude nao pode ser usado
        d["vistos"] = (
            d["vistos"] if isinstance(d.get("vistos"), dict) else {}
        )  # chave da gravacao -> o que foi feito dela
        d["itens"] = [i for i in d.get("itens") or [] if isinstance(i, dict) and i.get("id") and i.get("projeto")]
        for i in d["itens"]:
            if "pedido" in i and not isinstance(i["pedido"], dict):  # mexido a mao: volta a esperar o dono conferir
                i["pedido"] = pedido.normalizar({}) if i["pedido"] is not None else None
        return d

    def salvar(self):
        self.arquivo().parent.mkdir(parents=True, exist_ok=True)
        gravar_json(self.arquivo(), self.dados)

    # ------------------------------------------------------------------ os botoes
    def ligar(self, pasta: Path):
        """Liga e anota o que ja estava na pasta: isso NAO entra na fila (senao ele editaria as lives antigas todas)."""
        cfg = carregar_config()
        a_mesma = cfg.get("automatico_ligado") and str(cfg.get("automatico_pasta") or "") == str(pasta)
        with self.trava:
            if not a_mesma:  # religar na mesma pasta nao pode deixar de fora a gravacao que acabou de chegar
                self._ja_estavam(pasta)
            self.dados["pausado"], self.dados["ligado_em"] = False, agora()
            self.ultima_olhada = None
            self.salvar()
        salvar_config({"automatico_ligado": True, "automatico_pasta": str(pasta)})
        diario.anotar(f"Modo automático ligado. Olhando a pasta {Path(pasta).name}.")

    def _ja_estavam(self, pasta: Path):
        for arq in vigia.candidatos(pasta):
            try:
                self.dados["vistos"].setdefault(vigia.chave(arq), "ja_estava")
            except OSError:
                continue
        self.salvar()

    def desligar(self):
        salvar_config({"automatico_ligado": False})
        self.parar_tudo()
        with self.trava:  # o que o dono pediu na tela "Novo video" fica parado, com o botao Continuar
            for item in self.dados["itens"]:
                if item.get("do_dono") and item["situacao"] == "andando":
                    item["situacao"] = "parado"
            self.salvar()
        diario.anotar("Modo automático desligado.")

    def pausar(self):
        with self.trava:
            self.dados["pausado"] = True
            self.salvar()

    def vai_fechar(self):
        """O Studio vai fechar ou atualizar: nada novo comeca, e o que parar agora continua sozinho na proxima vez."""
        with self.trava:
            self.segurar = True
            for r in [*self.rodando.values(), *([self.estudo.rodando] if self.estudo.rodando else [])]:
                r["cedeu"] = True

    def continuar(self):
        with self.trava:
            self.segurar = False
            self.dados["pausado"], self.dados["claude"] = False, {}
            for item in self.dados["itens"]:
                item.pop("esperar_ate", None)
            self.salvar()

    def tentar_de_novo(self, id_: str) -> bool:
        with self.trava:
            item = self.item(id_)
            if not item:
                return False
            if (item["passos"].get("abrir") or {}).get(
                "situacao"
            ) == FALHOU:  # le o arquivo de novo e decide do zero o que fazer
                self.dados["itens"].remove(item)
                nome = Path(item["video"]).name
                self.dados["vistos"] = {k: v for k, v in self.dados["vistos"].items() if k.split("|")[0] != nome}
                self.ultima_olhada = None
                self.salvar()
                return True
            for p in list(item["passos"]):
                if item["passos"][p].get("situacao") != FEITO:
                    del item["passos"][p]
            item["conferidos"] = {k: v for k, v in (item.get("conferidos") or {}).items() if not v.get("motivos")}
            for p in ("conferir_shorts", "conferir_episodio", "conferir_serie"):
                item["passos"].pop(p, None)
            item.update(situacao="andando", avisado=False)
            item.pop("esperar_ate", None)
            if not carregar_config().get("automatico_ligado"):
                self.dados["pausado"] = False  # com o modo desligado, a tela nem mostra o botao de tirar a pausa
            self.salvar()
            return True

    def tirar_da_fila(self, id_: str) -> bool:
        with self.trava:
            item = self.item(id_)
            if not item:
                return False
            self._parar_item(item)
            item["antes_de_tirar"] = item["situacao"]
            item["situacao"] = "tirado"
            self.salvar()
        diario.anotar("Você tirou esta gravação da fila.", item["projeto"])
        return True

    def tirados(self) -> list:
        """As gravacoes que sairam da fila e ainda da para trazer de volta, da mais nova para a mais velha (issue #59)."""
        with self.trava:
            vivos = {i["projeto"].casefold() for i in self.dados["itens"] if i["situacao"] != "tirado"}
            out = {}
            for i in reversed(self.dados["itens"]):
                nome = i["projeto"].casefold()
                if i["situacao"] != "tirado" or nome in vivos or nome in out:
                    continue
                ja_tinha = (i["passos"].get("transcrever") or {}).get("situacao") == FEITO
                if passos.pasta(i).exists() if ja_tinha or i["tipo"] == "serie" else all(Path(a).is_file() for a in i["arquivos"]):
                    out[nome] = i
            return list(out.values())

    def voltar_para_a_fila(self, id_: str) -> bool:
        """Desfaz o "Tirar da fila": a gravacao continua de onde parou."""
        with self.trava:
            item = next((i for i in self.tirados() if i["id"] == id_), None)
            if not item:
                return False
            antes = item.pop("antes_de_tirar", "andando")
            item["situacao"] = antes if antes in ("andando", "parado", "precisa", "pronto") else "andando"
            item["avisado"] = False
            self.salvar()
        diario.anotar("Você trouxe esta gravação de volta.", item["projeto"])
        return True

    # ------------------------------------------------------------------ o que o dono pediu na tela "Novo video"
    @staticmethod
    def falta_conferir(item: dict) -> bool:
        """Tem um pedido que o dono ainda nao conferiu. Item sem pedido (de antes dele existir) termina do jeito antigo."""
        return item.get("pedido") is not None and not (item["pedido"] or {}).get("confirmado_em")

    def anda(self, item: dict) -> bool:
        """Este item pode andar agora? O que o dono mandou fazer anda mesmo com a edicao automatica desligada."""
        return self.ligado or bool(item.get("do_dono"))

    def com_corretor(self, item: dict) -> bool:
        """Conferir e consertar este video? Quem responde e o pedido dele; sem pedido, a opcao de sempre."""
        if item.get("pedido") is None:
            return self.corretor
        return not self.falta_conferir(item) and bool(item["pedido"].get("corretor"))

    def confirmar(self, item: dict, d: dict) -> dict:
        """O dono clicou em Fazer tudo. E o UNICO lugar que grava "confirmado_em"."""
        with self.trava:
            novo = {**pedido.normalizar(d), "confirmado_em": agora()}
            if faltam := pedido.faltam(novo):
                raise acoes.Aviso("Falta responder: " + ", ".join(pedido.NOMES[c] for c in faltam) + ".")
            item.update(pedido=novo, do_dono=True, avisado=False)
            if item["situacao"] != "andando":
                item["situacao"] = "andando"
            item["episodio"] = novo["tipo"] == "episodio"
            if passos.pasta(item).exists():
                passos.guardar_pedido(item)
            if not carregar_config().get("automatico_ligado"):
                self.dados["pausado"] = False  # com o modo desligado, a tela nem mostra o botao de continuar
            self.salvar()
        diario.anotar(f"Você conferiu e mandou fazer: {item['nome']}.", item["projeto"])
        return item

    def novo_do_dono(self, arquivos: list, d: dict, da_ponte: bool = False) -> dict:
        """Os videos que o dono escolheu (um, ou as partes em ordem) entram na fila com o pedido, ainda sem confirmar.
        da_ponte = quem pediu foi o Claude, pela automacao: nunca tira da lista um video que o dono ja mandou fazer."""
        arqs = [Path(a) for a in arquivos]
        alvo = {str(a.resolve()).casefold() for a in arqs}
        with self.trava:
            trocar = []
            for i in self.dados["itens"]:
                if i["situacao"] == "tirado" or not alvo & {str(Path(a).resolve()).casefold() for a in i["arquivos"]}:
                    continue
                if self.falta_conferir(i) and [Path(a) for a in i["arquivos"]] == arqs:
                    i["pedido"] = pedido.normalizar({**d, "confirmado_em": ""})
                    if da_ponte:
                        i["da_ponte"] = True
                    self.salvar()
                    return i
                if i["situacao"] in ("andando", "parado") and not self.falta_conferir(i):
                    raise acoes.Aviso(f"{i['nome']} já está na fila. Veja em Automático.")
                if da_ponte and not self.falta_conferir(i):
                    raise acoes.Aviso(f"O dono já mandou fazer {i['nome']}. Só ele pode começar de novo, na tela.")
                if passos.pasta(i).exists():  # o que ele ja editou, ou ja ficou pronto, nao sai da lista calado
                    passos.da_para_refazer(passos.pasta(i))
                    if [Path(a) for a in i["arquivos"]] != arqs and passos.rascunhos_shorts(i):
                        raise acoes.Aviso(f"{i['nome']} tem Shorts prontos esperando você em Automático. Publique ou descarte eles antes de "
                                          "começar de novo com outras partes.")  # fmt: skip
                trocar.append(i)
        grupo = []
        for a in arqs:  # (o ffprobe roda fora da trava: a tela nao espera)
            if not momento.livre_para_ler(a):
                raise acoes.Aviso(f"{a.name} ainda está sendo gravado ou copiado. Espere terminar.")
            ficha = vigia.ficha_do_video(a)
            if not ficha:
                raise acoes.Aviso(f"Não consegui ler {a.name}: o arquivo pode ter ficado pela metade.")
            grupo.append({**ficha, "arquivo": str(a), "chave": vigia.chave(a), "acabou": a.stat().st_mtime})
        with self.trava:
            livres = {i["projeto"].casefold() for i in trocar}  # e o projeto de quando ele tirou este mesmo video da fila
            livres |= {i["projeto"].casefold() for i in self.dados["itens"] if i["situacao"] == "tirado"
                       and alvo == {str(Path(a).resolve()).casefold() for a in i["arquivos"]}}  # fmt: skip
            projeto = passos.projeto_livre(arqs[0].stem, arqs[0], self._nomes() - livres) if len(arqs) == 1 else ""
            refazer = passos.da_para_refazer(PASTA_SHORTS / projeto) if projeto else False
            for i in trocar:
                self._parar_item(i)
                i["situacao"] = "tirado"
            item = self._novo_da_pasta(grupo, {**d, "confirmado_em": ""}, projeto)
            if refazer:
                item["reanalisar"] = True
            if da_ponte:
                item["da_ponte"] = True
            self.salvar()
            return item

    def nova_serie(self, projeto: str, nome: str, d: dict, **mais) -> dict:
        """Melhores momentos ou retrospectiva pedidos na tela "Novo video"."""
        with self.trava:
            for i in self.dados["itens"]:
                if i["projeto"] == projeto and i["situacao"] != "tirado":
                    if i["situacao"] == "andando" and not self.falta_conferir(i):
                        raise acoes.Aviso(f"{i['nome']} já está na fila. Veja em Automático.")
                    i["situacao"] = "tirado"
            item = self._novo(projeto, nome, tipo="serie", serie=nome, pedido=pedido.normalizar({**d, "confirmado_em": ""}), **mais)
            self.salvar()
            return item

    def incluir(self, chave: str) -> bool:
        """Uma gravacao que ja estava na pasta quando o modo foi ligado: o dono pediu para editar tambem."""
        with self.trava:
            if self.dados["vistos"].get(chave) != "ja_estava":
                return False
            arq = vigia.pasta_das_gravacoes(carregar_config()) / chave.split("|")[0]
            if porque := self._do_dono_ja(arq):
                raise acoes.Aviso(f"Não vou editar esta: {porque}. Abra o projeto dela em Projetos.")
            del self.dados["vistos"][chave]
            self.ultima_olhada = None
            self.salvar()
            return True

    def editar_escolhidos(self, arquivos: list) -> dict:
        """Os videos que o dono escolheu na tela, de qualquer pasta. {"entraram": [nomes], "fora": [por que nao entrou]}.
        Partes da mesma live viram uma gravacao so, como as da pasta. Os escolhidos passam na frente da fila."""
        fora, fichas = [], []
        for arq in dict.fromkeys(Path(a).resolve() for a in arquivos):  # (o ffprobe roda fora da trava: a tela nao espera)
            if PASTA_SHORTS.resolve() in arq.parents:
                fora.append(f"{arq.name}: este vídeo já foi feito pelo Studio. Escolha a gravação original.")
            elif not momento.livre_para_ler(arq):
                fora.append(f"{arq.name}: ainda está sendo gravado ou copiado. Espere terminar e escolha de novo.")
            elif (ficha := vigia.ficha_do_video(arq)) is None:
                fora.append(f"{arq.name}: não consegui ler. Salve em outro formato e tente de novo.")
            else:
                fichas.append((arq, ficha))
        entraram, soltas, com_pedido = [], [], carregar_config().get("pedido_ligado", True)
        with self.trava:
            for arq, ficha in fichas:
                item, porque = self._item_do_video(arq), ""
                if item and item["situacao"] == "tirado":
                    item["gravado_em"] = self.relogio()
                    self.tentar_de_novo(item["id"])
                    entraram.append(item["nome"])
                    continue
                if item:
                    porque = {"pronto": "o Studio já editou este vídeo", "precisa": "já está em “Precisa de você”"}.get(
                        item["situacao"], "já está na fila"
                    )
                faz = decisoes.o_que_fazer(ficha)
                if not faz["shorts"] and not faz["episodio"]:
                    porque = porque or faz["por_que"]
                if not porque and (porque := self._do_dono_ja(arq)):
                    porque += ". Abra em Shorts ou em Vídeos longos"
                if porque:
                    fora.append(f"{arq.name}: {porque}.")
                    continue
                chave = vigia.chave(arq)
                soltas.append({**ficha, "arquivo": str(arq), "chave": chave, "acabou": float(chave.rsplit("|", 1)[-1])})
            for grupo in partes.agrupar(soltas):
                # com os pedidos ligados, o escolhido tambem espera o dono conferir (janela Novo video)
                d = pedido.da_gravacao(Path(grupo[0]["arquivo"]).stem) if com_pedido else None
                item = self._novo_da_pasta(grupo, d)
                item["gravado_em"] = self.relogio()
                entraram.append(item["nome"])
            self.salvar()
        return {"entraram": entraram, "fora": fora}

    def _item_do_video(self, arq: Path) -> dict | None:
        """O item da fila que ja cuida deste arquivo. O que nao abriu antes e o de projeto excluido saem, para comecar do zero."""
        for i in list(self.dados["itens"]):
            if any(Path(a).resolve() == arq for a in i["arquivos"]):
                nao_abriu = (i["passos"].get("abrir") or {}).get("situacao") == FALHOU
                excluido = (i["passos"].get("transcrever") or {}).get("situacao") == FEITO and not passos.pasta(i).exists()
                if not nao_abriu and not excluido:
                    return i
                self.dados["itens"].remove(i)
        return None

    def fazer_serie(self, serie: str) -> dict:
        from videos_longos.serie_melhores import pasta_da_serie

        with self.trava:
            projeto = pasta_da_serie(serie).name
            desta = [i for i in self.dados["itens"] if i["projeto"] == projeto]
            item = next((i for i in desta if i["situacao"] in ("andando", "parado")), None)
            if not item:
                for velho in desta:  # ja tinha feito uma vez: o item novo toma o lugar
                    velho["situacao"] = "tirado"
                item = self._novo(projeto, serie, tipo="serie", serie=serie)
                self.salvar()
            return item

    def item(self, id_: str) -> dict | None:
        return next((i for i in self.dados["itens"] if i["id"] == id_), None)

    def _novo(self, projeto: str, nome: str, **mais) -> dict:
        item = {"id": uuid.uuid4().hex[:10], "projeto": projeto, "nome": nome, "tipo": "gravacao", "arquivos": [], "video": "",
                "entrou_em": agora(), "gravado_em": self.relogio(), "situacao": "andando", "passos": {}, "conferidos": {},
                "escolhas": {}, **mais}  # fmt: skip
        self.dados["itens"].append(item)
        return item

    # ------------------------------------------------------------------ gravacoes novas
    def olhar_pasta(self, cfg: dict):
        pasta = vigia.pasta_das_gravacoes(cfg)
        if self.dados.pop("refazer_lista", None):  # a fila estragou: o que esta na pasta conta como antigo
            self._ja_estavam(pasta)
            diario.anotar("A lista do modo automático estava estragada e recomeçou do zero. As gravações que já estavam na "
                          "pasta ficaram de fora: escolha na tela Automático as que faltam editar.", tipo="problema")  # fmt: skip
        conhecidos = set(self.dados["vistos"])
        r = self.vigia.olhar(pasta, conhecidos)  # (o ffprobe roda fora da trava: a tela nao espera)
        with self.trava:
            self._entrar(r["prontas"], r["gravando"], cfg)

    def _marcar(self, chave: str, o_que: str):
        self.dados["vistos"][chave] = o_que

    def _ja_tem(self, arq: Path, chave: str, ficha: dict, soltas: list) -> str:
        """Por que esta gravacao nao entra: o mesmo video com outro nome, em outro formato, ou ja num projeto do dono."""
        resto = chave.split("|", 1)[-1]
        if any(k.split("|", 1)[-1] == resto for k in self.dados["vistos"]):
            return "é o mesmo arquivo de outra gravação, com outro nome"
        for i in [*self.dados["itens"], *({**s, "arquivos": [s["arquivo"]]} for s in soltas)]:
            for a in i["arquivos"]:
                if Path(a).stem == arq.stem and Path(a) != arq and abs(i.get("duracao", -9) - ficha["duracao"]) < 2:
                    return "é uma cópia de outra gravação em outro formato"
        return self._do_dono_ja(arq)

    def _do_dono_ja(self, arq: Path) -> str:
        projetos = PASTA_SHORTS.iterdir() if PASTA_SHORTS.exists() else ()
        meus = {i["projeto"] for i in self.dados["itens"]}
        alvo = str(arq.resolve())
        for p in projetos:
            if p.name not in meus and str((ler_json(p / "projeto.json", {}) or {}).get("video") or "") == alvo:
                return "você já começou um projeto com ela"
        return ""

    def _entrar(self, prontas: list, gravando: list, cfg: dict):
        soltas, mudou = [], False
        for arq, chave, ficha in prontas:
            if chave in self.dados["vistos"]:  # o dono escolheu este na tela enquanto a pasta era lida
                continue
            if ficha is None:
                mudou = True
                self._marcar(chave, "não abriu")
                item = self._novo(
                    passos.projeto_livre(arq.stem, arq, self._nomes()), arq.name, arquivos=[str(arq)], video=str(arq)
                )
                self._falhou(item, "abrir", "Não consegui ler esta gravação: ela pode ter ficado pela metade (o programa de "
                             "gravar fechou no meio?). Se ela abre em algum player, salve de novo em outro formato e ponha na "
                             "pasta.")  # fmt: skip
                self._terminar(item)
                continue
            faz = decisoes.o_que_fazer(ficha)
            porque = self._ja_tem(arq, chave, ficha, soltas) or (
                "" if faz["shorts"] or faz["episodio"] else faz["por_que"]
            )
            if porque:
                mudou = True
                self._marcar(chave, "ignorada")
                diario.anotar(f"Não editei {arq.name}: {porque}.")
                continue
            self.primeira_vez.setdefault(chave, self.monotonico())
            soltas.append({**ficha, "arquivo": str(arq), "chave": chave, "acabou": float(chave.rsplit("|", 1)[-1])})
        espera = 60.0 * float(cfg.get("automatico_esperar_parte_min") or 0)
        for grupo in partes.agrupar(soltas):
            ultima = grupo[-1]
            vista_ha = self.monotonico() - self.primeira_vez[ultima["chave"]]
            if partes.pode_vir_outra(ultima, gravando, espera, self.relogio(), vista_ha):
                continue
            d = pedido.da_gravacao(Path(grupo[0]["arquivo"]).stem) if cfg.get("pedido_ligado", True) else None
            self._novo_da_pasta(grupo, d, chegou_sozinha=True)
            mudou = True
        if mudou:
            self.salvar()

    def _nomes(self) -> set:
        return {i["projeto"].casefold() for i in self.dados["itens"]}

    def _novo_da_pasta(self, grupo: list, d: dict | None = None, projeto: str = "", chegou_sozinha: bool = False) -> dict:
        """d = o pedido, que espera a conferencia do dono (None = os pedidos estao desligados: edita como sempre)."""
        from videos_longos.juntar import nome_das_partes, nome_livre

        arquivos = [Path(g["arquivo"]) for g in grupo]
        duracao = sum(g["duracao"] for g in grupo)
        video = arquivos[0]
        if len(arquivos) > 1:
            nome, k = nome_das_partes(arquivos), 1  # outra live na fila pode ganhar o mesmo nome ("Bully (completa)")
            reservados = {str(i["video"]).casefold() for i in self.dados["itens"]}
            video = nome_livre(passos.pasta_das_juntadas(), nome)
            while str(video).casefold() in reservados:
                k += 1
                video = nome_livre(passos.pasta_das_juntadas(), f"{nome} {k}")
        projeto = projeto or passos.projeto_livre(video.stem, video, self._nomes())
        faz = decisoes.o_que_fazer({**grupo[0], "duracao": duracao})
        item = self._novo(projeto, video.stem, arquivos=[str(a) for a in arquivos], video=str(video), duracao=duracao,
                          episodio=faz["episodio"], gravado_em=max(g["acabou"] for g in grupo),
                          **({} if d is None else {"pedido": pedido.normalizar(d)}))  # fmt: skip
        for g in grupo:
            self._marcar(g["chave"], "na fila")
        juntas = f" Juntei {len(grupo)} partes: " + ", ".join(a.name for a in arquivos) + "." if len(grupo) > 1 else ""
        vou = f"Vou fazer: {faz['por_que']}." if d is None else "Vou transcrever e esperar você conferir o que fazer."
        if chegou_sozinha or d is None:
            diario.anotar(f"Gravação nova: {video.stem} ({tempo_txt(duracao)}). {vou}{juntas}", projeto)
            if d is not None:
                self.avisos.append(f"{video.stem}: falta você conferir este vídeo.")
        return item

    # ------------------------------------------------------------------ uma volta
    def tick(self, cfg: dict | None = None):
        cfg = cfg if cfg is not None else carregar_config()
        self._recolher(cfg)
        self.corretor, self.ligado = corretor.ligado(cfg), bool(cfg.get("automatico_ligado"))
        if self.monotonico() - self.ultima_largada >= vigia.A_CADA:
            self.ultima_largada = self.monotonico()
            with self.trava:
                self._largar_consertos()
        if not self.ligado:
            if any(i.get("do_dono") and i["situacao"] == "andando" for i in self.dados["itens"]):
                if not self.dados["pausado"] and not self.segurar:
                    self._comecar(cfg)
            with self.trava:
                self.estudo.olhar(cfg, False, False)
                self.estudo.parar()
            return
        if self.ultima_olhada is None or self.monotonico() - self.ultima_olhada >= vigia.A_CADA:
            self.ultima_olhada = self.monotonico()
            self.olhar_pasta(cfg)
            self._gerados_de_novo()
        pode = not self.dados["pausado"] and not self.segurar
        if pode:
            self._comecar(cfg)
        with self.trava:
            self.estudo.olhar(cfg, pode, self._o_que_o_dono_roda()[0])

    def _gerados_de_novo(self):
        """O dono gerou um video de novo depois que o automatico terminou: confere de novo, senao ele some de Prontos."""
        with self.trava:
            for item in self.dados["itens"]:
                if item["situacao"] == "tirado" or not passos.pasta(item).exists():
                    continue
                corretor.terminar_voltas(item)
                if item["situacao"] not in ("pronto", "precisa"):
                    continue
                for p in self._passos(item):
                    if p.nome.startswith("conferir_") and (item["passos"].get(p.nome) or {}).get("situacao") == FEITO:
                        try:
                            falta = p.falta(item)
                        except Exception as e:  # noqa: BLE001 - projeto estragado: os outros seguem
                            registrar(f"modo automático: não consegui olhar {item['projeto']}", e)
                            continue
                        if falta:
                            if self.com_corretor(item):  # foi o dono que gerou: confere os numeros, mas nao refaz
                                corretor.ja_aprovados(item)
                            del item["passos"][p.nome]
                            item["situacao"] = "andando"

    def _passo(self, nome: str) -> Passo:
        return next(p for p in [*DA_GRAVACAO, *DA_SERIE] if p.nome == nome)

    def _passos(self, item: dict) -> list:
        if item.get("tipo") == "serie":
            return DA_SERIE
        fora = set() if item.get("episodio") else {"episodio"}
        if (item.get("pedido") or {}).get("shorts") is False:
            fora.add("shorts")
        corrige = self.com_corretor(item)
        return [p for p in DA_GRAVACAO if p.cadeia not in fora and (corrige or not p.desistir)]

    def corrigindo(self, item: dict, chave: str) -> bool:
        """O corretor ainda pode trocar este video ("short:3", "longo:ep")? Entao ele nao aparece em Prontos. Com a fila parada (pausa,
        limite do Claude, modo desligado), o video que ja estava bom aparece: ninguem fica esperando sem saber por que.
        """
        fase = (corretor.estado(passos.pasta(item)).get(chave) or {}).get("fase")
        if fase in ("comparar", "voltando"):
            return True
        if item["situacao"] != "andando" or not self.com_corretor(item) or not self.anda(item):
            return False
        tipo = chave.split(":")[0]
        cadeia, nome = ("shorts", "olhar_shorts") if tipo == corretor.SHORT else ("episodio", "olhar_episodio")
        if self.dados["pausado"] or self._claude_parado() or self._quebrou(item, cadeia):
            return False
        olhou = (item["passos"].get(nome) or {}).get("situacao") == FEITO
        return fase in ("consertar", "gerando") or (fase is None and not olhou)

    def ligar_corretor(self, sim: bool):
        """Ligar vale para o que vier daqui para a frente; desligar larga o que estava no meio e fica a versao de antes."""
        salvar_config({"automatico_corretor": sim})
        with self.trava:
            self.corretor = sim
            for item in self.dados["itens"]:
                if sim and item.get("pedido") is None and item["situacao"] in ("pronto", "precisa"):
                    corretor.ja_aprovados(item)
            if not sim:
                self._largar_consertos()
            self.salvar()

    def _largar_consertos(self):
        """Sem o corretor (ou com o modo desligado), nenhum video fica com a edicao pela metade."""
        for item in self.dados["itens"]:
            if self.com_corretor(item) and self.anda(item):
                continue
            if item["situacao"] == "tirado" or not corretor.em_andamento(item):
                continue
            if any(id_ == item["id"] and self._passo(n).desistir for id_, n in self.rodando):
                self._parar_item(item)
            for tipo in (corretor.SHORT, corretor.LONGO):
                corretor.desistir(item, tipo)

    def vai_publicar(self, projeto: str, chave: str) -> str:
        """O dono confirmou a publicacao: "" = pode. Para o conserto deste video antes, para o arquivo da fila nao mudar depois."""
        if outro_studio() and (corretor.estado(PASTA_SHORTS / projeto).get(chave) or {}).get("fase") == "gerando":
            return "o Studio está consertando este vídeo em outra janela. Publique por lá"
        with self.trava:
            return corretor.antes_de_publicar(PASTA_SHORTS / projeto, chave, lambda: self.ceder(projeto))

    def _falta(self, item: dict, cadeia: str) -> Passo | None:
        """O proximo passo desta cadeia (None = ela acabou ou parou numa falha)."""
        for p in self._passos(item):
            if p.cadeia == cadeia:
                situacao = (item["passos"].get(p.nome) or {}).get("situacao")
                if situacao == FALHOU:
                    return None
                if situacao != FEITO:
                    return p
        return None

    def _quebrou(self, item: dict, cadeia: str) -> bool:
        return any((item["passos"].get(p.nome) or {}).get("situacao") == FALHOU for p in self._passos(item)
                   if p.cadeia == cadeia)  # fmt: skip

    def _proximos(self, item: dict) -> list:
        """Os passos que este item pode comecar agora, na ordem de preferencia (os Shorts antes do episodio)."""
        if (item["passos"].get("abrir") or {}).get("situacao") == FALHOU:  # nem abriu: nao ha o que transcrever
            return []
        if item.get("tipo") == "serie":
            p = None if self.falta_conferir(item) else self._falta(item, "serie")
            return [p] if p else []
        if p := self._falta(item, "base"):
            return [p]
        if self._quebrou(item, "base") or self.falta_conferir(item):  # ate aqui nada depende da resposta do dono
            return []
        if p := self._falta(item, "analise"):
            return [p]
        curto = self._falta(item, "shorts")
        longo = None if self._quebrou(item, "analise") else self._falta(item, "episodio")
        if longo and curto and longo.nome == "gerar_episodio" and not (curto.claude and self._claude_parado()):
            longo = None  # os Shorts ficam prontos primeiro: o episodio espera por eles
        return [p for p in (curto, longo) if p]

    def _ocupadas(self) -> set:
        return {pista for r in self.rodando.values() for pista in r["pistas"]}

    def _claude_parado(self) -> bool:
        c = self.dados["claude"]
        return bool(c) and self.relogio() < float(c.get("ate") or 0)

    @staticmethod
    def _do_dono(t) -> bool:
        """Uma tarefa que o dono comecou e que mexe na edicao ou pesa no PC."""
        leve = t.modulo.startswith(LEVES) if t.modulo else t.nome in NOMES_LEVES
        return t.fim is None and not t.do_automatico and not leve

    def _o_que_o_dono_roda(self) -> tuple:
        """(tem trabalho pesado do dono rodando?, os projetos em que ele esta mexendo), contando o lote de Shorts."""
        from interface_web import lote

        do_dono = [t for t in list(acoes._tarefas.values()) if self._do_dono(t)]
        pesada = lote.rodando() or any(t.modulo or t.nome in NOMES_PESADOS for t in do_dono)
        varios = [getattr(t, "projetos", None) or {t.projeto} for t in do_dono]
        return pesada, set().union(*varios) | lote.projetos()

    def _comecar(self, cfg: dict):
        with self.trava:
            self.espera = {}
            pesada, projetos_do_dono = self._o_que_o_dono_roda()
            for item in sorted(self.dados["itens"], key=lambda i: -float(i.get("gravado_em") or 0)):
                if item["situacao"] != "andando" or not self.anda(item):
                    continue
                if self._sumiu(item):
                    continue
                if item["projeto"] in projetos_do_dono or self.monotonico() < self.reservados.get(item["projeto"], 0):
                    self.espera[item["id"]] = "Esperando você terminar o que começou neste projeto."
                    continue
                if self.relogio() < float(item.get("esperar_ate") or 0):
                    self.espera[item["id"]] = item.get("esperar_por") or "Esperando para tentar de novo."
                    continue
                for passo in self._proximos(item):
                    if (item["id"], passo.nome) not in self.rodando:
                        self._tentar(item, passo, cfg, pesada)
                self._terminar(item)

    def _sumiu(self, item: dict) -> bool:
        """O dono excluiu o projeto: sai da fila (e nao transcreve tudo de novo)."""
        ja_tinha = (item["passos"].get("transcrever") or {}).get("situacao") == FEITO
        if ja_tinha and not passos.pasta(item).exists():
            item["situacao"] = "tirado"
            diario.anotar("O projeto foi excluído, então tirei da fila.", item["projeto"])
            self.salvar()
            return True
        return False

    def _tentar(self, item: dict, passo: Passo, cfg: dict, pesada: bool):
        """Comeca o passo, ou anota por que ele espera. Passo ja feito no disco so e marcado."""
        try:
            if item.get("pedido") and passo.cadeia != "base":
                passos.guardar_pedido(item, so_se_faltar=True)
            if passo.nome != "decidir" and passo.feito(item) or passo.nome == "decidir" and passos.decidiu(item):
                if passo.nome == "analisar":  # ja estava pronta sem o automatico terminar: pode ser do dono, entao nao assina
                    item.pop("edicao_do_dono", None)
                self._feito(item, passo)
                return self._seguir(item, cfg, pesada)
            if any(p in self._ocupadas() for p in passo.pistas):
                return None
            if passo.claude and (self._claude_parado() or not self._tem_claude()):
                self.espera[item["id"]] = self.dados["claude"].get("frase") or ""
                return None
            if PESADO in passo.pistas:
                if pesada:
                    self.espera[item["id"]] = "Esperando a sua tarefa terminar."
                    return None
                fontes = item["arquivos"] if passo.nome == "juntar" else [item["video"]] if item["video"] else []
                a_mais = (
                    sum(Path(a).stat().st_size for a in fontes if Path(a).is_file()) if passo.nome == "juntar" else 0
                )
                porque = momento.sumiu(fontes) or momento.falta_espaco(cfg, a_mais=a_mais)
                if porque:
                    self.espera[item["id"]] = porque
                    return None
            if any(presa(passos.trava_da_pista(p)) for p in passo.pistas):
                return None  # um passo que ficou de antes (o Studio fechou no tranco) ainda esta acabando
            faltava = passo.falta(item)
            t = passo.rodar(item)
            if t is None:  # nao precisou rodar nada (o conserto nao pedia video novo): segue na proxima volta
                return None
        except Precisa as e:
            self._falhou(item, passo.nome, str(e))
            return None
        except acoes.Aviso as e:
            if tipo := decisoes.tipo_do_erro(str(e)):
                self._claude_parou(tipo)
            elif "Espere terminar" not in str(e) and "já está" not in str(e):
                self._erro(item, passo, str(e))
            return None
        except Exception as e:  # noqa: BLE001 - um item com problema nunca para a fila
            registrar(f"modo automático: o passo {passo.nome} de {item['projeto']} não começou", e)
            self._erro(item, passo, str(e) or e.__class__.__name__)
            return None
        self.rodando[(item["id"], passo.nome)] = {
            "tarefa": t,
            "pistas": passo.pistas,
            "faltava": faltava,
            "cedeu": False,
        }
        item["passos"].setdefault(passo.nome, {})["comecou_em"] = agora()
        self.salvar()
        return None

    def _seguir(self, item: dict, cfg: dict, pesada: bool):
        for passo in self._proximos(item):
            if (item["id"], passo.nome) not in self.rodando:
                self._tentar(item, passo, cfg, pesada)

    def _tem_claude(self) -> bool:
        if claude_local.disponivel():
            return True
        self._claude_parou("sem_claude")
        return False

    # ------------------------------------------------------------------ quando um passo termina
    def _recolher(self, cfg: dict):
        with self.trava:
            for (id_, nome), r in list(self.rodando.items()):
                t = r["tarefa"]
                if t.fim is None:
                    continue
                del self.rodando[(id_, nome)]
                item = self.item(id_)
                if not item or item["situacao"] == "tirado":
                    continue
                passo = self._passo(nome)
                try:
                    self._terminou(item, passo, t, r)
                except Precisa as e:
                    self._falhou(item, nome, str(e))
                except Exception as e:  # noqa: BLE001
                    registrar(f"modo automático: erro ao recolher o passo {nome} de {item['projeto']}", e)
                    self._erro(item, passo, str(e) or e.__class__.__name__)
                self._terminar(item)
                self.salvar()

    def _terminou(self, item: dict, passo: Passo, t, r: dict):
        if t.fim != 0:
            if r["cedeu"]:
                return  # o dono precisou da vez: tenta de novo depois, sem contar
            if t.parado:
                item["situacao"] = "parado"
                diario.anotar(f"Você parou o passo “{passo.frase}”. Clique em Continuar para seguir.", item["projeto"])
                return
            return self._erro(item, passo, t.erro)
        if passo.depois:
            passo.depois(item)
        if passo.feito(item):
            if passo.claude and passo.nome not in ("decidir", "gerar_episodio"):
                self.dados["claude"] = {}  # ele respondeu: o limite voltou
            return self._feito(item, passo)
        if passo.nome == "decidir" and not passos.analisou(item):  # quase nada saiu: analisa mais uma vez
            item["passos"].pop("analisar", None)
            item["passos"].pop("decidir", None)
            return None
        if passo.falta(item) < r["faltava"]:
            (item["passos"].get(passo.nome) or {}).pop("tentativas", None)
            return None  # andou (fez um dos episodios): continua sem contar como tentativa
        linhas = "\n".join(getattr(t, "linhas", [])[-60:])
        return self._erro(
            item, passo, linhas if decisoes.tipo_do_erro(linhas) else "o passo terminou, mas o resultado não apareceu."
        )

    def _feito(self, item: dict, passo: Passo):
        if passo.nome == "analisar" and _ninguem_mexeu(item):  # foi o automatico que analisou
            passos.edicao_e_minha(passos.pasta(item))
        if passo.nome == "embalar":
            passos.escolher_embalagem(item)
        item["passos"][passo.nome] = {"situacao": FEITO, "em": agora()}
        self.salvar()

    def _erro(self, item: dict, passo: Passo, texto: str):
        """Uma tentativa que nao deu certo. Limite, login e disco cheio esperam sem contar."""
        tipo = decisoes.tipo_do_erro(texto)
        if tipo in ("limite", "login", "sem_claude"):
            return self._claude_parou(tipo)
        if tipo == "disco":
            item["esperar_ate"] = self.relogio() + ESPERAR_DISCO
            item["esperar_por"] = "O disco encheu no meio do trabalho. Libere espaço que o Studio continua sozinho."
            return None
        if item["video"] and passo.nome not in ("juntar",) and momento.sumiu([item["video"]]):
            return None  # o HD foi desligado no meio: espera ele voltar
        estado = item["passos"].setdefault(passo.nome, {})
        if tipo == "fechando" and int(estado.get("fechou") or 0) < FECHOU_MAX:
            estado["fechou"] = int(estado.get("fechou") or 0) + 1
            estado.pop("tentativas", None)  # o passo que caiu um segundo antes tambem foi por causa disso
            item["esperar_ate"] = self.relogio() + ESPERAR_FECHAR
            item["esperar_por"] = "O Windows fechou o programa no meio do trabalho. O Studio continua sozinho."
            return None
        estado["tentativas"] = int(estado.get("tentativas") or 0) + 1
        estado["erro"] = " ".join(str(texto).split())[:400]
        if estado["tentativas"] >= TENTATIVAS:
            if passo.desistir:
                try:
                    passo.desistir(item)
                except Exception as e:  # noqa: BLE001 - nem a desistencia pode parar a fila
                    registrar(f"modo automático: não consegui desistir de {passo.nome} em {item['projeto']}", e)
                diario.anotar(f"“{passo.frase}” não deu certo, então os vídeos ficam como estavam.", item["projeto"])
                registrar(f"modo automático: {passo.nome} de {item['projeto']}: {estado['erro']}")
                return self._feito(item, passo)
            self._falhou(item, passo.nome, f"{passo.frase} não deu certo nas {TENTATIVAS} tentativas: {estado['erro']}")
        return None

    def _falhou(self, item: dict, nome: str, texto: str):
        item["passos"][nome] = {**(item["passos"].get(nome) or {}), "situacao": FALHOU, "erro": texto, "em": agora()}
        diario.anotar(texto, item["projeto"], "problema")
        self.salvar()

    def _claude_parou(self, tipo: str):
        """O Claude nao pode ser usado agora: os passos dele esperam meia hora, os outros continuam."""
        frase = {"limite": "O limite do seu plano do Claude acabou por enquanto. O Studio tenta de novo a cada 30 minutos.",
                 "login": "O login do Claude venceu. Entre de novo na sua conta que o Studio continua sozinho.",
                 "sem_claude": "Não achei o Claude Code neste computador. Sem ele o Studio não escolhe os cortes."}[tipo]  # fmt: skip
        if self.dados["claude"].get("tipo") != tipo:  # um aviso so, e nao um a cada meia hora
            diario.anotar(frase, tipo="problema")
            if tipo == "login":
                self.avisos.append(frase)
        self.dados["claude"] = {"tipo": tipo, "ate": self.relogio() + ESPERAR_CLAUDE, "frase": frase}
        self.salvar()

    def _terminar(self, item: dict):
        """Todas as cadeias acabaram (ou pararam numa falha)? Entao o item terminou: um aviso so por gravacao."""
        if self.falta_conferir(item) and not self._quebrou(item, "base"):
            return
        if item["situacao"] != "andando" or self._proximos(item) or any(i == item["id"] for i, _ in self.rodando):
            return
        problemas = self.problemas(item)
        item["situacao"], item["terminou_em"] = ("precisa" if problemas else "pronto"), agora()
        if not item.get("avisado"):
            item["avisado"] = True
            frase = self._frase_do_fim(item, problemas)
            self.avisos.append(frase)
            diario.anotar(frase, item["projeto"], "problema" if problemas else "pronto")
        self.salvar()

    def problemas(self, item: dict) -> list:
        """[{"passo", "texto"}] do que so o dono resolve."""
        out = [{"passo": n, "texto": p["erro"]} for n, p in item["passos"].items() if p.get("situacao") == FALHOU]
        for c in (item.get("conferidos") or {}).values():
            if c.get("motivos"):
                out.append({"passo": "conferir", "texto": f"{c['arquivo']}: {' '.join(c['motivos'])}"})
        return out

    def _frase_do_fim(self, item: dict, problemas: list) -> str:
        por_nome = {
            c.get("arquivo"): c for c in (item.get("conferidos") or {}).values()
        }  # gerado de novo: conta uma vez so
        n, bons = len(por_nome), sum(1 for c in por_nome.values() if not c.get("motivos"))
        if bons:
            quantos = "1 vídeo pronto" if bons == 1 else f"{bons} vídeos prontos"
            return f"{item['nome']}: {quantos} para postar." + (" Uma parte precisa de você." if problemas else "")
        if problemas:
            return f"{item['nome']}: precisa de você."
        return f"{item['nome']}: nenhum trecho passou na régua desta vez." if not n else f"{item['nome']}: pronto."

    # ------------------------------------------------------------------ ceder a vez
    def ceder(self, projeto: str, modulo: str = "", nome: str = ""):
        """O dono clicou em algo deste projeto: o passo do automatico nele para AGORA (e volta depois)."""
        if not projeto or (modulo.startswith(LEVES) if modulo else nome in NOMES_LEVES):
            return
        with self.trava:
            if nome == "Excluiu":  # acabou de mandar para a Lixeira
                self.reservados.pop(projeto, None)
                for item in self.dados["itens"]:
                    if item["projeto"] == projeto and item["situacao"] != "tirado" and not passos.pasta(item).exists():
                        item["situacao"] = "tirado"
                        diario.anotar("Você excluiu o projeto, então tirei da fila.", projeto)
                return self.salvar()
            # enquanto a tarefa do dono nao aparece na lista (ou a exclusao nao acaba), nada comeca neste projeto
            self.reservados[projeto] = self.monotonico() + (600 if nome == "Excluir" else 10)
            for item in self.dados["itens"]:
                if item["projeto"] == projeto:
                    self._parar_item(item)

    def _parar_item(self, item: dict):
        meus = [r for (id_, _), r in self.rodando.items() if id_ == item["id"]]
        for r in meus:
            if r["tarefa"].fim is None:
                r["cedeu"] = True
                acoes.parar(r["tarefa"].id)
        limite = time.monotonic() + 5
        while any(r["tarefa"].fim is None for r in meus) and time.monotonic() < limite:
            time.sleep(0.05)

    def parar_tudo(self):
        with self.trava:
            for item in self.dados["itens"]:
                self._parar_item(item)
            self.estudo.parar()

    # ------------------------------------------------------------------ para a tela e para a ponte
    def trabalhando(self) -> bool:
        """Tem passo rodando ou coisa na fila que anda sozinha (fechar o Studio agora para o trabalho)?"""
        if self.segurar:  # ja vai fechar ou atualizar: so conta o que ninguem mandou parar
            return any(not r["cedeu"] for r in self.rodando.values())
        if self.rodando:
            return True
        ligado = bool(carregar_config().get("automatico_ligado"))
        return not self.dados["pausado"] and any(
            i["situacao"] == "andando" and (ligado or i.get("do_dono")) and not self.falta_conferir(i)
            for i in self.dados["itens"])  # fmt: skip

    def estado(self) -> dict:
        cfg = carregar_config()
        with self.trava:
            agora_ = []
            for (id_, nome), r in self.rodando.items():
                item, t = self.item(id_), r["tarefa"].retrato()
                passo = self._passo(nome)
                agora_.append({"id": id_, "nome": item["nome"], "projeto": item["projeto"], "passo": passo.frase,
                               "frase": t["frase"], "pct": t["pct"], "falta": t["falta"]})  # fmt: skip
            meio = {a["id"] for a in agora_}
            itens = sorted(self.dados["itens"], key=lambda i: -float(i.get("gravado_em") or 0))
            fila = [{"id": i["id"], "nome": i["nome"], "projeto": i["projeto"], "espera": self.espera.get(i["id"], ""),
                     "situacao": i["situacao"]} for i in itens
                    if i["situacao"] in ("andando", "parado") and i["id"] not in meio and not self.falta_conferir(i)]  # fmt: skip
            conferir = [{"id": i["id"], "nome": i["nome"], "projeto": i["projeto"], "serie": i["pedido"].get("serie") or "",
                         "episodio": i["pedido"].get("episodio"), "arquivos": i["arquivos"]}
                        for i in itens if self.falta_conferir(i) and i["situacao"] in ("andando", "parado")]  # fmt: skip
            precisa = [{"id": i["id"], "nome": i["nome"], "projeto": i["projeto"], "problemas": self.problemas(i)}
                       for i in itens if i["situacao"] == "precisa"]  # fmt: skip
            antigas = [k for k, v in self.dados["vistos"].items() if v == "ja_estava"]
            return {"ligado": bool(cfg.get("automatico_ligado")), "pausado": bool(self.dados["pausado"]),
                    "pasta": str(vigia.pasta_das_gravacoes(cfg)), "agora": agora_, "conferir": conferir, "fila": fila, "precisa": precisa,
                    "claude": self.dados["claude"] if self._claude_parado() else {}, "ja_estavam": len(antigas),
                    "tirados": len(self.tirados()), "segurando": self.segurar, "livre": not self.rodando,
                    "aprender": self.estudo.estado(cfg)}  # fmt: skip


# ------------------------------------------------------------------ ligado junto com o Studio
_vivo = {"motor": None, "linha": None, "parar": None, "outro": False}


def motor() -> Motor:
    """O motor deste Studio (a tela le por aqui, mesmo com o modo desligado)."""
    if _vivo["motor"] is None:
        _vivo["motor"] = Motor()
    return _vivo["motor"]


def outro_studio() -> bool:
    """Tem outra janela do Studio cuidando da fila?"""
    return bool(_vivo["outro"])


def iniciar(ao_avisar=None):
    """Liga a linha do motor. So uma por PC: a segunda janela do Studio espera a primeira fechar.
    ao_avisar(frase) = mostrar um aviso do Windows."""
    if _vivo["linha"] is not None and _vivo["linha"].is_alive():
        return
    parar = threading.Event()

    def girar():
        while not parar.is_set():
            with trava(diario.pasta() / "motor.lock") as meu:
                _vivo["outro"] = not meu
                if meu:
                    _vivo["motor"] = m = Motor()
                    acoes.ANTES_DO_CLIQUE.append(m.ceder)
                    try:
                        _voltas(m, parar, ao_avisar)
                    finally:
                        acoes.ANTES_DO_CLIQUE.remove(m.ceder)
                        m.parar_tudo()
                        with m.trava:
                            m.salvar()
                    return
            parar.wait(15)

    _vivo["parar"], _vivo["linha"] = parar, threading.Thread(target=girar, daemon=True, name="automatico")
    _vivo["linha"].start()


def _voltas(m: Motor, parar: threading.Event, ao_avisar):
    while not parar.is_set():
        try:
            m.tick()
        except Exception as e:  # noqa: BLE001 - a proxima volta tenta de novo
            registrar("modo automático: erro na volta do motor", e)
        while m.avisos and ao_avisar:
            try:
                ao_avisar(m.avisos.pop(0))
            except Exception as e:  # noqa: BLE001
                registrar("modo automático: não consegui mostrar o aviso", e)
        del m.avisos[:-20]
        parar.wait(VOLTA)


def desligar():
    if _vivo["parar"] is not None:
        _vivo["parar"].set()
    if _vivo["linha"] is not None:
        _vivo["linha"].join(timeout=10)
    _vivo["linha"] = _vivo["parar"] = None
