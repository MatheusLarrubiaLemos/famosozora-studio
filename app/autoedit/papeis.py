# O PAPEL DE CADA TRECHO (1.23.0): as contas em cima da leitura do Claude (analise\fala.json, classificar_fala.py).
#   - regra dura: um desfecho que fica no episodio leva junto a preparacao dele (com_preparacao desfaz ou apara o corte);
#   - conversa nao e silencio: dentro dela so sai pausa comprida, e o que sair de conversa aparece numa lista com o total
#     de minutos antes de gerar (conversas_que_saem);
#   - silencio protegido: cutscene, chefe chegando, terror, furtividade, puzzle e os segundos antes de um estouro;
#   - tentativas repetidas: ficam a primeira, a que chegou mais perto e a que deu certo (e as que tiveram reacao); das
#     outras fica so o final, com um contador na tela (videos_longos/costura.py poe o texto).
# Tudo aqui e conta, sem Claude e sem ffmpeg. Live de 9 h: busca binaria e somas prontas, nada de "cada um contra todos".
from bisect import bisect_left, bisect_right
from itertools import accumulate
from pathlib import Path

from autoedit.classificar_fala import INTERESSE_BAIXO, TENTATIVAS_MIN, VAZIO
from nucleo.comum import ler_json

PREPARACAO_FICA = 20.0  # de cada preparacao tem que sobrar pelo menos isso (ou metade dela, se for curta)
PREPARACAO_GUARDA = 30.0  # quando nao sobra: o corte devolve o fim da preparacao, com este tanto
DESFECHO_FICA = 0.5  # o desfecho "fica" se sobrar pelo menos metade dele
ANTES_DO_ESTOURO = 8.0  # segundos antes de um susto ou de um silencio que estoura: a tensao nao e tempo morto
SILENCIO_MAX = 180.0  # nenhum silencio protegido passa disso
CONVERSA_PAUSA = 5.0  # dentro de uma conversa, so sai pausa a partir disso ("episodio_conversa_pausa")
MONTAGEM_SEG = 1.2  # o que fica de cada tentativa do meio (a borda ainda vai para a pausa da fala)
ENTRE_TENTATIVAS = 180.0  # segundos: ate aqui, o caminho de volta entre uma tentativa e outra pode sair
RESPIRO = 0.8  # o que fica depois do fim de uma tentativa inteira, para a reacao respirar
REACAO_FORTE = 0.5  # forca minima de uma risada ou grito para a tentativa ficar inteira
FALA_MINIMA = 3.0  # menos fala que isso num corte nao e "conversa"
FOLGA_DA_FALA = 0.3  # antes da primeira palavra e depois da ultima de uma conversa que sai
CORTE_QUE_SOBRA = 2.0  # pedaco de corte menor que isso, depois de aparado, nao vale a pena
CONVERSA_NO_CORTE = 10.0  # um corte do Claude com menos conversa que isso dentro sai inteiro
PONTA_ANDA = 2.0  # a ponta de um corte anda ate isso para cair numa pausa (episodio_ajuste_silencio)
INTRO_FICOU = 0.5  # a introducao "ficou" no episodio se sobrou pelo menos esta parte dela


def ler(pasta: Path) -> dict:
    """A leitura do Claude, sempre com todos os campos (vazios se a live nao foi analisada ou foi antes da 1.23.0)."""
    dados = ler_json(Path(pasta) / "analise" / "fala.json", {})
    if not isinstance(dados, dict) or not all(isinstance(dados.get(k) or v, type(v)) for k, v in VAZIO.items() if v is not None):
        return dict(VAZIO)  # arquivo estragado: vale como uma live ainda nao lida
    return {**VAZIO, **{k: v for k, v in dados.items() if v is not None or k in ("introducao", "objetivo_em")}}


class Tirados:
    """Os pedacos que saem [(inicio, fim)], juntos e em ordem, prontos para perguntar "quanto de [a, b) sai?"."""

    def __init__(self, pedacos):
        juntos = []
        for a, b in sorted((float(a), float(b)) for a, b in pedacos if b > a):
            if juntos and a <= juntos[-1][1]:
                juntos[-1][1] = max(juntos[-1][1], b)
            else:
                juntos.append([a, b])
        self.lista = [(a, b) for a, b in juntos]
        self._inicios = [a for a, _ in self.lista]
        self._soma = [0.0, *accumulate(b - a for a, b in self.lista)]

    def _ate(self, t: float) -> float:
        k = bisect_right(self._inicios, t)
        if not k:
            return 0.0
        a, b = self.lista[k - 1]
        return self._soma[k - 1] + min(t, b) - a

    def segundos(self, a: float, b: float) -> float:
        """Quantos segundos de [a, b) saem."""
        return max(0.0, self._ate(b) - self._ate(a)) if b > a else 0.0

    def ficam(self, a: float, b: float) -> float:
        return (b - a) - self.segundos(a, b)


def _dentro(faixas: list, inicios: list, t: float) -> bool:
    """t cai dentro de alguma faixa? (faixas em ordem de inicio, sem sobrepor)"""
    k = bisect_right(inicios, t) - 1
    return k >= 0 and t < faixas[k][1]


class Regras:
    """O que a leitura do Claude muda na decisao dos cortes automaticos (autoedit/decidir_cortes.py)."""

    def __init__(self, conversas=(), mortos=(), protegidos=(), montagem=(), pausa=CONVERSA_PAUSA, leitura=None):
        self.leitura = leitura or VAZIO
        self.conversas, self.mortos = Tirados(conversas).lista, Tirados(mortos).lista
        self.protegidos = Tirados(protegidos).lista
        self.montagem, self.pausa = list(montagem), float(pausa)
        self._ini = {n: [a for a, _ in getattr(self, n)] for n in ("conversas", "mortos", "protegidos")}

    def em_conversa(self, t: float) -> bool:
        return _dentro(self.conversas, self._ini["conversas"], t)

    def em_tempo_morto(self, t: float) -> bool:
        return _dentro(self.mortos, self._ini["mortos"], t)

    def fora_dos_protegidos(self, a: float, b: float) -> list:
        """[a, b) sem os pedacos protegidos: [(inicio, fim)]."""
        out, pos = [], a
        k = max(0, bisect_right(self._ini["protegidos"], a) - 1)
        for x, y in self.protegidos[k:]:
            if x >= b:
                break
            if y <= pos:
                continue
            if x > pos:
                out.append((pos, x))
            pos = max(pos, y)
        if b > pos:
            out.append((pos, b))
        return out


# --------------------------------------------------------------------------- o que protege, o que junta


def regras(leitura: dict, eventos=None, palavras=(), cfg: dict | None = None) -> Regras:
    """As Regras da live: conversas boas, tempo morto, silencios protegidos e a montagem das tentativas."""
    cfg, blocos = cfg or {}, leitura.get("blocos") or []
    conversas = [(b["inicio"], b["fim"]) for b in blocos
                 if b["papel"] == "conversa" and b["interesse"] > INTERESSE_BAIXO]  # fmt: skip
    mortos = [(b["inicio"], b["fim"]) for b in blocos if b["papel"] == "tempo_morto"]
    protegidos = [(s["inicio"], min(s["fim"], s["inicio"] + SILENCIO_MAX)) for s in leitura.get("silencios") or []]
    lista = (eventos.get("eventos") or []) if isinstance(eventos, dict) else (eventos or [])
    protegidos += [(max(0.0, e["inicio"] - ANTES_DO_ESTOURO), e["inicio"]) for e in lista
                   if e["tipo"] in ("susto", "silencio_explosao")]  # fmt: skip
    usa_montagem = cfg.get("episodio_montagem", True)
    return Regras(conversas, mortos, protegidos, montagem(leitura, lista, palavras) if usa_montagem else (),
                  float(cfg.get("episodio_conversa_pausa", CONVERSA_PAUSA) or 0), leitura)  # fmt: skip


def ficam_inteiras(t: dict, eventos: list, conversas: list) -> set:
    """Quais tentativas (0 = a primeira) ficam inteiras: a primeira, a que chegou mais perto, a que deu certo (ou a
    ultima) e as que tiveram uma reacao forte ou uma conversa boa no meio."""
    from autoedit.eventos import REACOES, na_janela

    vezes = t["vezes"]
    ficam = {0, (t.get("deu_certo") or len(vezes)) - 1, (t.get("quase") or 1) - 1}
    ficam |= set(range(t["deu_certo"], len(vezes))) if t.get("deu_certo") else set()  # depois de conseguir: outra coisa
    boas = Tirados(conversas)
    for k, (a, b) in enumerate(vezes):
        reagiu = any(e.get("forca", 0) >= REACAO_FORTE for e in na_janela(eventos, a, b, REACOES))
        if reagiu or boas.segundos(a, b) >= 0.3 * (b - a):
            ficam.add(k)
    return ficam


def montagem(leitura: dict, eventos=(), palavras=()) -> list:
    """Os cortes da montagem das tentativas repetidas: [{"inicio", "fim", "vez", "nota"}]. De cada tentativa do meio fica
    so o final (MONTAGEM_SEG, com a borda na pausa da fala); a primeira, a que chegou mais perto, a que deu certo e as que
    tiveram reacao ficam inteiras, com um respiro no fim. Intervalo maior que ENTRE_TENTATIVAS nunca e cortado."""
    from autoedit import bordas

    conversas = [(b["inicio"], b["fim"]) for b in leitura.get("blocos") or []
                 if b["papel"] == "conversa" and b["interesse"] > INTERESSE_BAIXO]  # fmt: skip
    pausas = bordas.Pausas([w[:2] for w in palavras])
    out = []
    for t in leitura.get("tentativas") or []:
        vezes = t["vezes"]
        if len(vezes) < TENTATIVAS_MIN:
            continue
        inteiras = ficam_inteiras(t, list(eventos), conversas)
        pos = None  # de onde o proximo corte comeca: o fim do ultimo pedaco que ficou (None = nada a cortar ainda)
        for k, (a, b) in enumerate(vezes):
            if k and a - vezes[k - 1][1] > ENTRE_TENTATIVAS:
                pos = None  # foi fazer outra coisa e so depois voltou a tentar: o que aconteceu no meio nao e repeticao
            a, b = bordas.inicio(a, pausas), bordas.fim(b, pausas)
            if k in inteiras:
                if pos is not None and a - pos >= CORTE_QUE_SOBRA:
                    out.append(_corte_da_montagem(pos, a, t, k))
                pos = None if k + 1 == len(vezes) or k + 1 in inteiras else min(b + RESPIRO, vezes[k + 1][0])
                continue
            fica = max(a, bordas.inicio(max(a, b - MONTAGEM_SEG), pausas))
            if pos is not None and fica - pos >= CORTE_QUE_SOBRA:
                out.append(_corte_da_montagem(pos, fica, t, k))
            pos = max(b, fica + 0.5)
    return out


def _corte_da_montagem(a: float, b: float, t: dict, k: int) -> dict:
    return {"inicio": round(a, 3), "fim": round(b, 3), "vez": k + 1,
            "nota": f"montagem das tentativas ({k + 1} de {len(t['vezes'])}): {t['o_que']}"}  # fmt: skip


# --------------------------------------------------------------------------- a regra dura: desfecho com a preparacao


def desfechos_sem_preparacao(saem, leitura: dict) -> list:
    """Os desfechos que ficam e perderam uma preparacao: [{"desfecho", "preparacao"}] (os blocos). saem = [(inicio,
    fim)] do que sai do episodio."""
    blocos = leitura.get("blocos") or []
    por_id, tirados, out = {b["id"]: b for b in blocos}, saem if isinstance(saem, Tirados) else Tirados(saem), []
    for d in blocos:
        if d["papel"] != "desfecho" or tirados.ficam(d["inicio"], d["fim"]) < DESFECHO_FICA * (d["fim"] - d["inicio"]):
            continue
        for p in (por_id.get(i) for i in d["depende_de"]):
            if p is None:
                continue
            dur = p["fim"] - p["inicio"]
            if tirados.ficam(p["inicio"], p["fim"]) < min(PREPARACAO_FICA, 0.5 * dur) - 0.05:
                out.append({"desfecho": d, "preparacao": p})
    return out


def o_que_devolver(saem, leitura: dict, palavras=()) -> tuple:
    """A regra dura: o fim de cada preparacao que faltou a um desfecho que ficou. ([(inicio, fim)], [frases])."""
    from autoedit import bordas

    faltam = desfechos_sem_preparacao(saem, leitura)
    pausas = bordas.Pausas([w[:2] for w in palavras]) if palavras else None
    guardar, frases = [], []
    for f in faltam:
        d, p = f["desfecho"], f["preparacao"]
        a = max(p["inicio"], p["fim"] - PREPARACAO_GUARDA)
        if pausas and a > p["inicio"]:
            a = max(p["inicio"], bordas.inicio(a, pausas))
        guardar.append((a, p["fim"]))
        frase = f"\"{p['resumo']}\" fica: sem isso ninguém entende \"{d['resumo']}\"."
        if frase not in frases:
            frases.append(frase)
    return guardar, frases


def na_pausa(introducao: dict | None, palavras) -> dict | None:
    """A introducao com as pontas numa pausa da fala: o Claude responde em segundos cheios, e a ponta caia no meio de uma
    palavra."""
    from autoedit import bordas

    if not introducao:
        return None
    a, b = bordas.ajustar(
        float(introducao["inicio"]), float(introducao["fim"]), bordas.Pausas([w[:2] for w in palavras])
    )
    return {**introducao, "inicio": round(a, 3), "fim": round(b, 3)}


def aparar(cortes: list, guardar: list) -> list:
    """Os cortes ([{"inicio", "fim", ...}], em segundos) sem os pedacos a guardar: o corte e encurtado ou dividido, e o
    resto dele continua saindo."""
    if not guardar:
        return cortes
    volta, out = Regras(protegidos=guardar), []
    for c in cortes:
        pedacos = volta.fora_dos_protegidos(c["inicio"], c["fim"])
        if pedacos == [(c["inicio"], c["fim"])]:
            out.append(c)
            continue
        out += [{**c, "inicio": round(a, 3), "fim": round(b, 3)} for a, b in pedacos if b - a >= CORTE_QUE_SOBRA]
    return out


def com_preparacao(cortes: list, leitura: dict, palavras=()) -> tuple:
    """Os cortes ja com a regra dura: (cortes, [frases do que voltou])."""
    guardar, frases = o_que_devolver([(c["inicio"], c["fim"]) for c in cortes], leitura, palavras)
    return aparar(cortes, guardar), frases


def _em_segundos(cortes) -> list:
    from nucleo.comum import ler_tempo

    return [{**c, "inicio": ler_tempo(c["inicio"]), "fim": ler_tempo(c["fim"])} for c in cortes or []]


def _em_texto(cortes: list) -> list:
    from videos_longos.pedido_edicao import fmt_tempo

    return [{**c, "inicio": fmt_tempo(c["inicio"]), "fim": fmt_tempo(c["fim"])}
            for c in sorted(cortes, key=lambda c: c["inicio"])
            if round(c["fim"], 2) > round(c["inicio"], 2)]  # corte de tamanho zero deixava a edicao invalida  # fmt: skip


def aplicar_na_edicao(dados: dict, leitura: dict, palavras, duracao: float) -> list:
    """A regra dura no edicao.json inteiro (formato de dentro do programa): os cortes do Claude e os automaticos devolvem a
    preparacao que faltou a um desfecho. O que o dono cortou a mao nao muda (a revisao so avisa). Devolve as frases."""
    from autoedit import trechos as tr
    from videos_longos.pedido_edicao import protegidos_da_edicao

    if not leitura.get("blocos"):
        return []
    lista, cortes = tr.normalizar(dados.get("trechos"), duracao), _em_segundos(dados.get("cortes"))
    saem = [(c["inicio"], c["fim"]) for c in cortes if c.get("ativo", True)]
    protegidos = protegidos_da_edicao(dados, palavras)
    saem += [(a, b) for a, b, acao, _ in tr.resolver(lista, duracao, protegidos) if acao == "cortar"]
    guardar, frases = o_que_devolver(saem, leitura, palavras)
    if not guardar:
        return []
    dados["cortes"] = _em_texto([y for c in cortes for y in (aparar([c], guardar) if c.get("ativo", True) else [c])])
    dados["trechos"] = [y for t in lista for y in (aparar([t], guardar) if _automatico(t) else [t])]
    return frases


def _automatico(t: dict) -> bool:
    return t["origem"] == "auto" and not t["revisado"] and t["acao"] == "cortar"


def introducao_fica(cortes: list, introducao: dict | None) -> tuple:
    """Os cortes do Claude nao tiram a introducao (regra do canal: o video longo mantem a introducao). Aparar um pedaco dela
    pode: um problema de som, uma espera. Quem tira ela inteira e so o dono, na revisao. (cortes, [frases])."""
    if not introducao:
        return cortes, []
    a, b = float(introducao["inicio"]), float(introducao["fim"])
    ligados = [c for c in cortes if c.get("ativo", True) and c["inicio"] < b and c["fim"] > a]
    # as pontas do corte ainda vao para uma pausa, ate PONTA_ANDA segundos mais longe: conta com o pior caso
    piores = [(c["inicio"] - PONTA_ANDA, c["fim"] + PONTA_ANDA) for c in ligados]
    if Tirados(piores).ficam(a, b) >= INTRO_FICOU * (b - a):
        return cortes, []
    novos = [y for c in cortes for y in (aparar([c], [(a, b)]) if c in ligados else [c])]
    return novos, ["A introdução fica no episódio: um corte passava por cima dela."]


def conversa_vira_sugestao(cortes: list, leitura: dict) -> tuple:
    """Os cortes do Claude (em segundos) em que a leitura da live achou CONVERSA: aquele pedaco nao sai sozinho, vira
    sugestao desligada ("ativo": False). E um silencio protegido na ponta de um corte volta para o video.
    (cortes, [frases])."""
    conversas = [b for b in leitura.get("blocos") or [] if b["papel"] == "conversa"]
    silencios = [(s["inicio"], min(s["fim"], s["inicio"] + SILENCIO_MAX)) for s in leitura.get("silencios") or []]
    out, frases = [], []
    for c in cortes:
        if not c.get("ativo", True):
            out.append(c)
            continue
        dela = [b for b in conversas if min(b["fim"], c["fim"]) - max(b["inicio"], c["inicio"]) >= CONVERSA_NO_CORTE]
        nas_pontas = [s for s in silencios if s[0] < c["fim"] and s[1] > c["inicio"]
                      and not (c["inicio"] < s[0] and s[1] < c["fim"])]  # fmt: skip
        sobram = aparar([c], [(b["inicio"], b["fim"]) for b in dela] + nas_pontas)
        out += sobram
        for b in dela:
            a, f = max(b["inicio"], c["inicio"]), min(b["fim"], c["fim"])
            out.append({**c, "inicio": a, "fim": f, "ativo": False, "motivo": f"conversa: {b['resumo']}"})
            frases.append(f"A conversa \"{b['resumo']}\" não sai sozinha: virou sugestão para você decidir.")
    return out, frases


def conferir_edicao(pasta: Path, dados: dict) -> list:
    """Antes de gravar a edicao que veio do Claude (salvar_edicao): conversa vira sugestao, silencio protegido volta e
    todo desfecho leva a preparacao. Muda 'dados' e devolve as frases do que mudou. Live sem analise: nada muda."""
    from videos_longos.pedido_edicao import carregar_palavras, info_video

    leitura = ler(pasta)
    if not leitura["blocos"]:
        return []
    palavras = carregar_palavras(pasta)
    intro = na_pausa(dados.get("introducao") or leitura.get("introducao"), palavras)
    cortes, voltou = introducao_fica(_em_segundos(dados.get("cortes")), intro)
    cortes, frases = conversa_vira_sugestao(cortes, leitura)
    dados["cortes"] = _em_texto(cortes)
    try:
        duracao = info_video(pasta)[1]
    except Exception:  # sem o video original no lugar: os cortes ja dizem ate onde a live vai
        duracao = max([b["fim"] for b in leitura["blocos"]] + [c["fim"] for c in cortes])
    return voltou + frases + aplicar_na_edicao(dados, leitura, palavras, duracao)


# --------------------------------------------------------------------------- conversas que vao sair


def _texto(palavras: list, k0: int, k1: int, maximo: int = 140) -> str:
    frase = " ".join(str(w[2]) for w in palavras[k0:k1] if len(w) > 2).strip()
    return frase if len(frase) <= maximo else frase[:maximo].rsplit(" ", 1)[0] + "..."


def conversas_que_saem(saem, palavras: list, leitura: dict) -> dict:
    """O que sai do episodio COM fala dentro. saem = [(inicio, fim)]; palavras = [(inicio, fim, texto)] em ordem.
    {"conversas": [...], "outras": [...], "segundos": fala + pausas das conversas, "segundos_outras"}: "outras" e fala
    de tempo morto (esperar alguem, som, menu). Cada item: {"inicio", "fim", "segundos", "fala", "papel", "resumo",
    "texto", "interesse"}. Sem a leitura do Claude, tudo e conversa (na duvida, mostra)."""
    tirados = saem if isinstance(saem, Tirados) else Tirados(saem)
    blocos = leitura.get("blocos") or []
    inicios_b, inicios = [b["inicio"] for b in blocos], [w[0] for w in palavras]
    fala = [0.0, *accumulate(max(0.0, min(2.0, w[1] - w[0])) for w in palavras)]
    out = {"conversas": [], "outras": [], "segundos": 0.0, "segundos_outras": 0.0}
    for a, b in tirados.lista:
        partes, pos = [], a
        k = max(0, bisect_right(inicios_b, a) - 1)
        while (
            k < len(blocos) and blocos[k]["inicio"] < b
        ):  # o corte grande vira um item por bloco (devolve so a conversa)
            x, y = max(pos, blocos[k]["inicio"]), min(b, blocos[k]["fim"])
            if y > x:
                if x - pos > 0.5:
                    partes.append((pos, x, None))
                partes.append((x, y, blocos[k]))
                pos = y
            k += 1
        if b - pos > 0.5 or not partes:
            partes.append((pos, b, None))
        for x, y, bloco in partes:
            k0, k1 = bisect_left(inicios, x - 0.05), bisect_left(inicios, y - 0.05)
            dita = fala[k1] - fala[k0]
            if dita < FALA_MINIMA:
                continue
            # so do comeco da primeira palavra ao fim da ultima: o silencio em volta nao e conversa (nem o que se quer ouvir)
            x, y = max(x, palavras[k0][0] - FOLGA_DA_FALA), min(y, max(w[1] for w in palavras[k0:k1]) + FOLGA_DA_FALA)
            papel = bloco["papel"] if bloco else ""
            item = {"inicio": round(x, 3), "fim": round(y, 3), "segundos": round(y - x, 1), "fala": round(dita, 1),
                    "papel": papel, "resumo": bloco["resumo"] if bloco else "", "texto": _texto(palavras, k0, k1),
                    "interesse": bloco["interesse"] if bloco else None}  # fmt: skip
            morta = papel == "tempo_morto"
            out["outras" if morta else "conversas"].append(item)
            out["segundos_outras" if morta else "segundos"] += y - x
    out["segundos"], out["segundos_outras"] = round(out["segundos"], 1), round(out["segundos_outras"], 1)
    return out
