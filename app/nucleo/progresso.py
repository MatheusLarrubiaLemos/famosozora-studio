# Andamento de uma tarefa (1.13.0): le as linhas que os scripts ja escrevem e diz, em portugues simples,
# o que esta fazendo, a % do total e quanto tempo falta. Usado pela tela Tarefa e pelo "Rodando agora" do Inicio.
# Linhas que ele entende (as que os scripts escrevem desde sempre):
#   "[2/3] Mosaicos da imagem  45.0%"            -> parte 2 de 3, 45% dessa parte (= 48% do total)
#   "[00:10:00 / 01:00:00] 16.7%  (falta ~00:50:00)  texto"  -> 16,7% e o tempo que falta que o script calculou
#   "[3/5] 00:10:00 -> 00:10:40 ..."             -> Short 3 de 5 (40% do total)
#   " Gerando o episódio  37.5%  |  ..."          -> 37,5%
#   "[1/8] Versão leve  3.6%  |  total 1.4%"      -> 1,4% (a analise diz o total, porque as etapas pesam diferente)
# Sem tempo escrito pelo script, o tempo que falta e calculado pela velocidade em que a % anda.
import re
import time

RE_PCT = re.compile(r"(\d{1,3}(?:[.,]\d+)?)\s?%")
RE_FRACAO = re.compile(r"\[(\d+)\s*/\s*(\d+)\]")
RE_FALTA = re.compile(r"falta\s*~?\s*(\d+):(\d{2}):(\d{2})")
RE_TEMPO_FRACAO = re.compile(r"\[\s*\d+:\d{2}(?::\d{2})?\s*/\s*\d+:\d{2}(?::\d{2})?\s*\]")
RE_TOTAL = re.compile(r"\|\s*total\s+(\d{1,3}(?:[.,]\d+)?)\s?%")
RE_TEMPO = re.compile(r"\d+:\d{2}(?::\d{2})?(?:\.\d+)?")
JANELA_S = 90  # o tempo que falta usa a velocidade dos ultimos 90 s


def texto_tempo(segundos) -> str:
    """'3 min', '1 h 05 min', 'menos de 1 min' (para quem nao quer ler 00:03:12)."""
    if segundos is None:
        return ""
    s = max(0, int(segundos))
    if s < 60:
        return "menos de 1 min"
    h, m = divmod(s // 60, 60)
    return f"{h} h {m:02d} min" if h else f"{m} min"


def ler_linha(linha: str) -> dict | None:
    """{pct (do total), parte, total, etapa, falta_s} de uma linha de andamento, ou None se nao for uma."""
    pcts = RE_PCT.findall(linha)
    fracao = RE_FRACAO.search(linha)
    falta = RE_FALTA.search(linha)
    if not pcts and not fracao:
        return None
    pct_linha = float(pcts[-1].replace(",", ".")) if pcts else None
    if pct_linha is not None and not 0 <= pct_linha <= 100:
        pct_linha = None
    parte = total = None
    if fracao:
        parte, total = int(fracao.group(1)), int(fracao.group(2))
        if not total or parte > total:
            parte = total = None
    total_escrito = RE_TOTAL.search(linha)
    if total_escrito and 0 <= float(total_escrito.group(1).replace(",", ".")) <= 100:
        pct = float(total_escrito.group(1).replace(",", "."))  # o script ja disse quanto do total esta feito
    elif parte and total:
        pct = 100 * ((parte - 1) + (pct_linha or 0) / 100) / total
    else:
        pct = pct_linha
    # a etapa: o texto da linha sem [k/n], sem a %, sem os tempos, sem o que vem depois de "|" e sem parenteses.
    # Linha com "[tempo / tempo]" (a transcricao) traz a fala depois: nao e o nome da etapa.
    if RE_TEMPO_FRACAO.search(linha):
        linha_etapa = ""
    else:
        linha_etapa = re.sub(r"\([^)]*\)", "", linha.split("|")[0])
    etapa = RE_FRACAO.sub("", linha_etapa)
    etapa = RE_FALTA.sub("", etapa)
    etapa = RE_PCT.sub("", etapa)
    etapa = re.sub(r"\[[^\]]*\]", "", etapa)
    etapa = RE_TEMPO.sub("", etapa)
    etapa = re.sub(r"[|█▌░▒▓#=>()\-–→~]+", " ", etapa)
    etapa = " ".join(etapa.split()).strip(" .:·")
    if len(etapa) > 60:
        etapa = etapa[:57].rstrip() + "..."
    seg = None
    if falta:
        seg = int(falta.group(1)) * 3600 + int(falta.group(2)) * 60 + int(falta.group(3))
    return {"pct": pct, "parte": parte, "total": total, "etapa": etapa, "falta_s": seg}


class Andamento:
    """Junta as linhas de uma tarefa e diz {etapa, parte, total, pct, falta_s, texto}."""

    def __init__(self, nome: str = "", relogio=time.monotonic):
        self.nome = nome
        self.relogio = relogio
        self.pct = None
        self.parte = self.total = None
        self.etapa = ""
        self._falta_script = None
        self._amostras = []  # [(quando, pct)] para calcular a velocidade

    def ler(self, texto: str):
        """Recebe as ultimas linhas que a tarefa escreveu (pode ser um pedaco grande)."""
        for linha in re.split(r"[\r\n]+", texto):
            lido = ler_linha(linha)
            if lido:
                self._usar(lido)

    def ler_ultima(self, texto: str):
        """Usa so a ULTIMA linha de andamento do texto (a tela Tarefa manda as ultimas linhas a cada pedaco)."""
        for linha in reversed(re.split(r"[\r\n]+", texto)):
            lido = ler_linha(linha)
            if lido:
                self._usar(lido)
                return

    def _usar(self, lido: dict):
        agora = self.relogio()
        if lido["etapa"]:
            self.etapa = lido["etapa"]
        if lido["parte"]:
            self.parte, self.total = lido["parte"], lido["total"]
        self._falta_script = lido["falta_s"]
        if lido["pct"] is None:
            return
        if self.pct is not None and lido["pct"] + 0.5 < self.pct:
            self._amostras = []  # a % voltou (etapa nova que conta do zero): recomeca a conta da velocidade
        self.pct = lido["pct"]
        self._amostras.append((agora, self.pct))
        self._amostras = [(t, p) for t, p in self._amostras if agora - t <= JANELA_S] or [(agora, self.pct)]

    def falta_s(self):
        """Segundos que faltam (o que o script escreveu, ou pela velocidade da %), ou None se nao da para saber."""
        if self._falta_script is not None and not self.total:
            return self._falta_script
        if self.pct is None or len(self._amostras) < 2:
            return self._falta_script
        (t0, p0), (t1, p1) = self._amostras[0], self._amostras[-1]
        if p1 <= p0 or t1 - t0 < 3:
            return None
        return (100 - p1) / ((p1 - p0) / (t1 - t0))

    def retrato(self) -> dict:
        falta = self.falta_s()
        partes = f"parte {self.parte} de {self.total}" if self.parte and self.total and self.total > 1 else ""
        frase = " — ".join(x for x in (self.etapa, partes) if x)
        return {"nome": self.nome, "etapa": self.etapa, "parte": self.parte, "total": self.total, "pct": self.pct,
                "falta_s": falta, "frase": frase or "Trabalhando...",
                "texto_falta": f"falta {texto_tempo(falta)}" if falta is not None else ""}  # fmt: skip
