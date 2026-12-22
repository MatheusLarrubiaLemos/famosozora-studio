# MEDIR o detector de sons (app/autoedit/eventos.py): quanto ele acerta, quanto alarme falso da e quanto demora.
# Nenhum som fica no repositorio: baixe para uma pasta sua (veja a licenca de cada um) e passe a pasta aqui.
#
#   1) misturas: risadas de verdade em cima de sons de jogo, com a risada 10 e 5 dB acima, igual e 5 dB abaixo do jogo.
#      Compara janelas de 1/2/3 s, passo, limiar e "soma das classes" x "a maior classe". Roda aos poucos: cada vez que
#      voce chama ele faz mais uns blocos de 1 minuto (ate --segundos), guarda em --saida e mostra a tabela do que ja tem.
#        python testes/medir_eventos.py misturas --risadas PASTA --fundos PASTA [PASTA ...] [--fala PASTA] --saida PASTA
#      (usado para escolher os limiares: risadas do ESC-50; fundos do Freedoom, Minetest e Wesnoth; falas do CREMA-D)
#   2) real: uma live de verdade contra o que VOCE marcou ouvindo ela (e isto que decide se os limiares estao bons).
#      Gabarito = um texto com uma marca por linha, "tempo;tipo" (ex.: 01:12:30;risada). Linha com # e comentario.
#        python testes/medir_eventos.py real <pasta do projeto ou video> --gabarito marcas.txt [--de 0] [--ate 1:00:00]
#   3) tempo: escuta so os primeiros minutos e calcula quanto demoraria uma live inteira neste computador.
#        python testes/medir_eventos.py tempo <pasta do projeto ou video> [--minutos 10]
#
# O QUE AS MISTURAS NAO DIZEM: o som da sua live (seu microfone, seu compressor, sua risada, seus jogos). Elas servem para
# comparar um ajuste com outro. O acerto de verdade so sai do "real".
import argparse
import hashlib
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from autoedit import eventos as E  # noqa: E402
from autoedit.base import Cancelado  # noqa: E402
from nucleo.comum import carregar_config, ler_json, ler_tempo, tempo_txt  # noqa: E402
from nucleo.video import achar_programa  # noqa: E402

TAXA, BLOCO = E.TAXA, 60  # cada bloco tem 1 minuto
SONS = (".wav", ".ogg", ".mp3", ".flac", ".m4a")
DB_RISADA = (10, 5, 0, -5)  # a risada contra o jogo
JANELAS, SALTO = (1, 2, 3), 0.5
COLUNAS = ("risada", "maior", "grito", "susto", "comemoracao", "choro")  # "maior" = a maior classe de risada
RISADA_DO_JOGO = re.compile("laugh|giggl|chuckl|cackl|risada", re.IGNORECASE)


# --------------------------------------------------------------------------- 1. misturas


def _ler(arq: Path):
    cmd = [achar_programa("ffmpeg"), "-v", "error", "-i", str(arq), "-ac", "1", "-ar", str(TAXA), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, dtype=np.float32)


def _forca(som) -> float:
    return float(np.sqrt(np.mean(np.square(som, dtype=np.float64)))) + 1e-9


def _no_volume(som, db: float):
    return som * (10 ** (db / 20) / _forca(som))


class Sons:
    """Os sons de uma pasta, lidos conforme precisa. Compridos (20 s ou mais) = musica; curtos = efeitos."""

    def __init__(self, pasta: Path, sem_risada: bool = False):
        self.nome = Path(pasta).name
        self.arquivos = sorted(a for a in Path(pasta).rglob("*") if a.suffix.lower() in SONS)
        if sem_risada:  # jogo com personagem que ri: o detector ouve (e e risada mesmo), mas nao e a dele
            self.arquivos = [a for a in self.arquivos if not RISADA_DO_JOGO.search(a.stem)]
        if not self.arquivos:
            raise SystemExit(f"não achei nenhum som em {pasta}")
        self.lidos = {}

    def um(self, sorteio, comprido=None):
        for _ in range(30):
            arq = self.arquivos[int(sorteio.integers(len(self.arquivos)))]
            som = self.lidos.setdefault(arq, None)
            if som is None:
                som = self.lidos[arq] = _ler(arq)
            if len(som) > TAXA // 10 and (comprido is None or (len(som) >= 20 * TAXA) == comprido):
                return som
        return None


def _fundo(sorteio, pasta: Sons, fala: Sons | None):
    """1 minuto de "jogo": musica baixa, uns 2 efeitos por segundo e, em metade dos blocos, alguem falando por cima."""
    n = BLOCO * TAXA
    x = np.zeros(n, np.float32)
    musica = pasta.um(sorteio, comprido=True)
    if musica is not None:
        i = int(sorteio.integers(0, max(1, len(musica) - n)))
        pedaco = musica[i : i + n]
        x[: len(pedaco)] += _no_volume(pedaco, -31)
    for _ in range(2 * BLOCO):
        som = pasta.um(sorteio, comprido=False)
        if som is not None:
            som = _no_volume(som[: 4 * TAXA], -26 + sorteio.uniform(-6, 6))
            i = int(sorteio.integers(0, n - len(som)))
            x[i : i + len(som)] += som
    if fala is not None and sorteio.random() < 0.5:
        x, t = x * 0.5, int(sorteio.uniform(0, 2) * TAXA)
        while t < n:
            som = _no_volume(fala.um(sorteio)[: n - t], -20 + sorteio.uniform(-3, 3))
            x[t : t + len(som)] += som
            t += len(som) + int(sorteio.uniform(0.2, 2) * TAXA)
    return x


def _sem_silencio(som):
    forte = np.flatnonzero(np.abs(som) > 0.03 * np.abs(som).max())
    return som[forte[0] : forte[-1] + 1]


def _bloco(sorteio, pasta: Sons, fala, risadas: Sons, db: int | None):
    """(som, [(inicio, fim)] das 4 risadas). db None = sem risada nenhuma (para contar alarme falso)."""
    x, onde = _fundo(sorteio, pasta, fala), []
    for k in range(4 if db is not None else 0):
        riso = _sem_silencio(risadas.um(sorteio))[: 8 * TAXA]
        i = int((k * 15 + sorteio.uniform(1.5, 13.5 - len(riso) / TAXA)) * TAXA)
        riso = _no_volume(riso, 20 * np.log10(max(_forca(x[i : i + len(riso)]), 0.01)) + db)
        x[i : i + len(riso)] += riso
        onde.append((i / TAXA, (i + len(riso)) / TAXA))
    return x / max(1.0, float(np.abs(x).max()) / 0.98), onde


def _ouvir(modelo, som) -> dict:
    """{janela: [passos de 0,5 s x COLUNAS]}"""
    grupos = [[modelo.nomes.index(c) for c in E.GRUPOS[t]] for t in COLUNAS if t != "maior"]
    out = {}
    for janela in JANELAS:
        linhas = []
        for i in range(0, len(som) - janela * TAXA + 1, int(SALTO * TAXA)):
            notas = modelo.ouvir(som[i : i + janela * TAXA].copy())
            somas = [float(notas[g].sum()) for g in grupos]
            linhas.append([somas[0], float(notas[grupos[0]].max()), *somas[1:]])
        out[str(janela)] = np.minimum(1, np.array(linhas, dtype=np.float32))
    return out


def misturas(a):
    saida = Path(a.saida)
    saida.mkdir(parents=True, exist_ok=True)
    risadas, fundos = Sons(a.risadas), [Sons(p, sem_risada=True) for p in a.fundos]
    fala = Sons(a.fala) if a.fala else None
    fila = [(f, db, n) for n in range(a.blocos) for f in fundos for db in (*DB_RISADA, None, None)]
    falta = []
    for k, (f, db, n) in enumerate(fila):
        arq = saida / f"{f.nome}_{'sem' if db is None else db}_{n}_{k}.npz"
        if not arq.exists():
            falta.append((arq, f, db))
    modelo, t0, feitos = E._carregar_modelo() if falta else None, time.monotonic(), 0
    for arq, f, db in falta:
        if time.monotonic() - t0 > a.segundos:
            break
        if arq.exists():  # outra janela rodando junto ja fez
            continue
        semente = int(hashlib.sha1(arq.stem.encode()).hexdigest()[:8], 16)  # o mesmo bloco sai igual em outra vez
        som, onde = _bloco(np.random.default_rng(semente), f, fala, risadas, db)
        np.savez_compressed(arq, onde=np.array(onde).reshape(-1, 2), **_ouvir(modelo, som.astype(np.float32)))
        feitos += 1
    print(
        f"{feitos} blocos de 1 min agora ({time.monotonic() - t0:.0f} s); faltam {len(falta) - feitos} de {len(fila)}\n"
    )
    com, sem = {db: [] for db in DB_RISADA}, []
    for arq in sorted(saida.glob("*.npz")):
        with np.load(arq) as z:
            bloco = {j: z[str(j)] for j in JANELAS}
            db = arq.stem.rsplit("_", 3)[1]
            sem.append(bloco) if db == "sem" else com[int(db)].append((bloco, z["onde"]))
    if not sem or not all(com.values()):
        print("ainda não tem blocos de todos os tipos: chame de novo")
        return
    tabela(com, sem)


def _achou(bloco: dict, coluna: int, janela: int, passo: float, limiar: float) -> list:
    return E.agrupar(bloco[janela][:: int(passo / SALTO), coluna], janela, passo, limiar)


def tabela(com: dict, sem: list):
    """com = {dB: [(bloco, risadas)]}, sem = [bloco]: acerto por volume e alarmes falsos por hora de cada alternativa."""
    horas = len(sem) * BLOCO / 3600
    total = sum(len(onde) for blocos in com.values() for _, onde in blocos)
    print(f"RISADA: {total} risadas em {sum(map(len, com.values()))} min de mistura; {horas:.1f} h de fundo sem risada")
    print("nota    janela passo limiar | acerto com a risada a " + " ".join(f"{d:+d} dB" for d in com)
          + " | todas | alarmes por hora")  # fmt: skip
    for conta, janela, passo in (
        ("risada", 2, 1),
        ("risada", 2, 0.5),
        ("risada", 1, 1),
        ("risada", 3, 1),
        ("maior", 2, 1),
    ):
        for limiar in (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5):
            qual = (COLUNAS.index(conta), janela, passo, limiar)
            acertos = []
            for blocos in com.values():
                pares = [(onde, _achou(b, *qual)) for b, onde in blocos]
                acertos.append(
                    np.mean([any(f > i0 and i < f0 for i, f, *_ in ev) for onde, ev in pares for i0, f0 in onde])
                )
            falsos = sum(len(_achou(b, *qual)) for b in sem)
            marca = " <- padrão" if (conta, janela, passo, limiar) == PADRAO else ""
            print(f"{'soma' if conta == 'risada' else conta:7s} {janela} s    {passo:<5} {limiar:<6} |"
                  + "".join(f" {x:7.2f}" for x in acertos) + f"     | {np.mean(acertos):5.2f} | {falsos / horas:5.1f}"
                  + marca)  # fmt: skip
    print("\nOS OUTROS TIPOS no fundo (sem gabarito: só dá para contar o que dispara à toa), janela 2 s, passo 1 s")
    for col, tipo in enumerate(COLUNAS):
        if tipo not in ("risada", "maior"):
            falsos = {
                lim: sum(len(E.agrupar(b[2][::2, col], 2, 1, lim)) for b in sem) for lim in (0.1, 0.2, 0.3, 0.4, 0.5)
            }
            print(f"{tipo:12s} alarmes por hora: " + "  ".join(f"{k}: {v / horas:.1f}" for k, v in falsos.items()))


_cfg = carregar_config()
PADRAO = ("risada", _cfg["sons_janela"], _cfg["sons_passo"], _cfg["sons_limiar_risada"])


# --------------------------------------------------------------------------- 2. live de verdade contra o gabarito


def ler_gabarito(arq: Path) -> list:
    """[(segundo, tipo)] em ordem. Linha errada para tudo: gabarito pela metade engana."""
    out = []
    for n, linha in enumerate(Path(arq).read_text(encoding="utf-8-sig").splitlines(), 1):
        linha = linha.split("#")[0].strip()
        if not linha:
            continue
        tempo, _, tipo = linha.partition(";")
        if tipo.strip() not in E.TIPOS:
            raise SystemExit(
                f'linha {n} do gabarito: "{linha}" (o certo é tempo;tipo, com um destes: {", ".join(E.TIPOS)})'
            )
        out.append((ler_tempo(tempo), tipo.strip()))
    return sorted(out)


def comparar(eventos, gabarito: list, folga: float, de: float, ate: float) -> dict:
    """{tipo: {"marcas", "achou", "perdeu": [segundos], "falsos": [segundos]}} no pedaco [de, ate]. A marca e o COMECO
    do som: uma risada comprida pode sair em dois eventos, e o que comeca ate 5 s depois da marca nao e falso."""
    out = {}
    for tipo in E.TIPOS:
        marcas = [t for t, qual in gabarito if qual == tipo and de <= t <= ate]
        perdeu = [t for t in marcas if not E.perto(eventos, t, folga, folga, tipo)]
        falsos = [e["inicio"] for e in E.na_janela(eventos, de, ate, tipo) if e["inicio"] >= de
                  and not any(e["inicio"] - max(folga, 5) <= t <= e["fim"] + folga for t in marcas)]  # fmt: skip
        out[tipo] = {"marcas": len(marcas), "achou": len(marcas) - len(perdeu), "perdeu": perdeu, "falsos": falsos}
    return out


def _projeto(caminho: Path, temp: str) -> tuple:
    """(video, pasta do projeto). Um video solto usa uma pasta temporaria (sem a transcricao, o grito so tem o modelo)."""
    caminho = Path(caminho)
    if caminho.is_dir():
        return Path((ler_json(caminho / "projeto.json", {}) or {}).get("video", "")), caminho
    return caminho, Path(temp)


def real(a):
    gabarito = ler_gabarito(a.gabarito)
    with tempfile.TemporaryDirectory() as temp:
        video, pasta = _projeto(a.onde, temp)
        r = E.detectar(video, pasta)
        if r is None:
            raise SystemExit(1)
        leitura = ler_json(pasta / "analise" / E.ARQ_LEITURA)
        from videos_longos.pedido_edicao import carregar_palavras

        palavras = carregar_palavras(pasta)
    de, ate = ler_tempo(a.de), ler_tempo(a.ate) if a.ate else r["duracao"]
    horas = max(1e-6, (ate - de) / 3600)
    print(f"{tempo_txt(de)} a {tempo_txt(ate)}, folga de {a.folga:.0f} s, microfone separado: {r['microfone']}")
    print(
        "" if palavras else "SEM TRANSCRIÇÃO: o grito pela voz dele não entra (passe a pasta do projeto transcrito)\n"
    )
    print("tipo               marcas  achou  perdeu  falsos  falsos/hora")
    for tipo, x in comparar(r, gabarito, a.folga, de, ate).items():
        print(f"{tipo:18s} {x['marcas']:6d} {x['achou']:6d} {len(x['perdeu']):7d} {len(x['falsos']):7d}"
              f" {len(x['falsos']) / horas:12.1f}")  # fmt: skip
        for nome in ("perdeu", "falsos"):
            if x["marcas"] and x[nome]:  # so os tipos que voce marcou: vale a pena ouvir estes pontos
                print(f"      {nome}: " + " ".join(tempo_txt(t) for t in x[nome][:20]))
    print("\nE se o limiar fosse outro? (achou / falsos por hora)")
    ajustes = r["ajustes"]
    for chave, tipo in (("limiar_risada", "risada"), ("limiar_grito", "grito"), ("grito_db", "grito")):
        partes = []
        for valor in (2, 3, 4, 5, 6, 8) if chave == "grito_db" else (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5):
            x = comparar(E.calcular(leitura, palavras, {**ajustes, chave: valor}), gabarito, a.folga, de, ate)[tipo]
            partes.append(f"{valor}: {x['achou']}/{len(x['falsos']) / horas:.1f}")
        print(f"sons_{chave:14s} {'  '.join(partes)}")


# --------------------------------------------------------------------------- 3. tempo


def tempo(a):
    video, _ = _projeto(a.onde, "")
    t0 = time.monotonic()
    modelo = E._carregar_modelo()
    carregar = time.monotonic() - t0
    ouvido = E._Escuta(modelo, _cfg["sons_janela"], _cfg["sons_passo"])
    t0 = time.monotonic()
    try:
        E._ler_som(video, None, ouvido.receber, lambda: ouvido.quadros * 0.1 >= a.minutos * 60)
    except Cancelado:
        pass  # ja ouviu os minutos pedidos
    gastou, ouviu = time.monotonic() - t0, ouvido.quadros * 0.1
    por_hora = gastou / ouviu * 3600
    print(f"abrir o modelo: {carregar:.1f} s")
    print(f"ouviu {ouviu / 60:.1f} min em {gastou:.1f} s = {por_hora:.0f} s por hora de live")
    print(f"projeção (regra de três, o trabalho é o mesmo em cada minuto): 3 h = {por_hora * 3 / 60:.1f} min, "
          f"9 h = {por_hora * 9 / 60:.1f} min")  # fmt: skip


def main():
    p = argparse.ArgumentParser(description="Mede o detector de sons (veja o comentário no começo deste arquivo).")
    partes = p.add_subparsers(required=True)
    m = partes.add_parser("misturas")
    m.add_argument("--risadas", required=True)
    m.add_argument("--fundos", required=True, nargs="+")
    m.add_argument("--fala")
    m.add_argument("--saida", required=True)
    m.add_argument("--blocos", type=int, default=10, help="repetições de cada fundo e volume")
    m.add_argument("--segundos", type=float, default=60, help="para de fazer blocos novos depois disso")
    m.set_defaults(fazer=misturas)
    r = partes.add_parser("real")
    r.add_argument("onde")
    r.add_argument("--gabarito", required=True)
    r.add_argument("--folga", type=float, default=2.0)
    r.add_argument("--de", default="0")
    r.add_argument("--ate")
    r.set_defaults(fazer=real)
    t = partes.add_parser("tempo")
    t.add_argument("onde")
    t.add_argument("--minutos", type=float, default=10)
    t.set_defaults(fazer=tempo)
    a = p.parse_args()
    a.fazer(a)


if __name__ == "__main__":
    main()
