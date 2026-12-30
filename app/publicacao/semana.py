# Os proximos 7 dias da fila de publicacao (o que sai em cada dia), sem nada de tela: usado pelo Inicio do Studio
# (interface_web/inicio.py).


def dias_da_semana(referencia=None) -> list:
    """Os proximos 7 dias (hoje + 6): [{data, rotulo, hoje, shorts: [itens da fila], longos: [itens]}].
    Conta tudo o que tem horario nesse dia e nao deu erro (na fila, enviando, agendado ou ja no ar), e o que o canal
    ligado mostra que saiu ou vai sair por fora da fila."""
    from datetime import timedelta

    try:
        from publicacao import fila
        from publicacao.horario import DIAS_DA_SEMANA, agora, em_brasilia
    except Exception:
        return []
    hoje = (referencia or agora()).date()
    try:
        itens = [i for i in fila.com_os_do_canal() if i.get("status") != "erro" and i.get("horario")]
    except Exception:
        itens = []
    por_dia = {}
    for i in itens:
        try:
            por_dia.setdefault(em_brasilia(i["horario"]).date(), []).append(i)
        except Exception:
            continue
    dias = []
    for k in range(7):
        d = hoje + timedelta(days=k)
        do_dia = sorted(por_dia.get(d, []), key=lambda i: i.get("horario") or "")
        rotulo = "hoje" if k == 0 else "amanhã" if k == 1 else f"{DIAS_DA_SEMANA[d.weekday()]} {d:%d/%m}"
        dias.append({"data": d, "rotulo": rotulo, "hoje": k == 0,
                     "shorts": [i for i in do_dia if i.get("tipo") == "short"],
                     "longos": [i for i in do_dia if i.get("tipo") != "short"]})  # fmt: skip
    return dias
