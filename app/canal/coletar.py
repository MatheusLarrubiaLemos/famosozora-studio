# ATUALIZAR OS NUMEROS DO CANAL (processo separado): a lista de videos, os cliques na thumb e, de cada video, o que ainda
# falta em 3, 7 e 28 dias. Grava a cada video: se a internet cair no meio, a proxima vez continua de onde parou.
# Uso: python -m canal.coletar
import sys
from datetime import UTC, date, datetime

from nucleo.comum import rodar

GRAVAR_A_CADA = 10


def coletar(hoje: date | None = None, avisar=print) -> dict:
    """Devolve {"videos", "novos" (quantos ganharam numero), "erros"}. Desligaram o canal no meio: nada fica gravado."""
    from canal import guarda, login

    try:
        r = _coletar(hoje, avisar)
    finally:
        desligado = not login.situacao()["ligado"]
        if desligado:
            guarda.apagar_tudo()
    if desligado:
        raise login.PrecisaEntrar("O canal foi desligado no meio da leitura. Nada ficou guardado.")
    return r


def _coletar(hoje: date | None, avisar) -> dict:
    from canal import alcance, api, numeros, videos

    hoje = hoje or date.today()
    avisar("[1/3] Lendo a lista de vídeos do canal")
    lista = videos.atualizar(avisar, hoje)["videos"]
    dados = numeros.ler()
    dados["conferido_em"] = datetime.now(UTC).isoformat(timespec="seconds")  # o YouTube acabou de aceitar a autorizacao
    dados["videos"] = {
        k: v for k, v in dados["videos"].items() if k in {x["codigo"] for x in lista}
    }  # apagado no canal, sai
    numeros.gravar(dados)
    avisar("[2/3] Lendo os cliques nas thumbs")
    erros = 0
    try:
        alcance.atualizar(avisar)
    except api.ErroCanal as e:
        avisar(f"[AVISO] Cliques na thumb: {e}")
        erros += 1
    fazer = [v for v in lista if numeros.falta(v, dados["videos"].get(v["codigo"]) or {}, hoje)]
    novos = 0
    for k, v in enumerate(fazer, 1):
        avisar(f"[3/3] Números de {k} de {len(fazer)}: {v['titulo'][:60]}  {100 * k / len(fazer):.0f}%")
        try:
            dados["videos"][v["codigo"]] = numeros.buscar(v, dados["videos"].get(v["codigo"]) or {}, hoje)
            novos += 1
        except api.ErroCanal as e:
            if e.codigo == 0 or e.codigo == 429 or e.motivo in ("quotaExceeded", "dailyLimitExceeded"):
                numeros.gravar(dados)
                raise  # sem internet ou sem cota: os outros tambem nao vao; continua daqui na proxima
            avisar(f"[AVISO] {v['titulo'][:60]}: {e}")
            erros += 1
        if k % GRAVAR_A_CADA == 0:
            numeros.gravar(dados, no_disco=False)
    numeros.gravar(dados)
    return {"videos": len(lista), "novos": novos, "erros": erros}


def main():
    from canal.api import ErroCanal
    from canal.aprender import depois_da_coleta
    from canal.login import PrecisaEntrar

    try:
        r = coletar()
    except (ErroCanal, PrecisaEntrar) as e:
        print(f"[ERRO] {e}")
        sys.exit(1)
    try:
        depois_da_coleta()
    except Exception as e:  # noqa: BLE001 (os numeros ja estao guardados: aprender com eles fica para a proxima)
        print(f"[AVISO] Não consegui aprender com os números desta vez: {e}")
    print(
        f"\nPronto. {r['videos']} vídeos no canal; {r['novos']} com números novos."
        + (f" {r['erros']} avisos acima." if r["erros"] else "")
    )


if __name__ == "__main__":
    rodar(main)
