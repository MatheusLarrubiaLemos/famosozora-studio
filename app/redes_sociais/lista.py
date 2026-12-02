# Quais Shorts aparecem na aba "Reels e TikTok" e quando ficam liberados. Funcao pura (testavel sem tela): recebe os
# itens da fila do YouTube, o estado das redes sociais e a hora.
#   - aparece: Short da fila (mesmo os escondidos pelo "Limpar a lista") cujo dia do horario e hoje ou antes, com o
#     status agendado/publicado (normal) ou enviando/erro (com o aviso "o YouTube nao confirmou"). "na fila" nao aparece.
#   - libera: quando o horario do YouTube passou (o Short ja esta no ar). "redes_sociais_liberar_antes" libera de manha.
#   - janela: os ultimos N dias ("redes_sociais_dias_na_lista", 7) e os mais antigos que ainda tenham rede em
#     erro/conferir/postando. "Mostrar mais antigos" mostra todos.
# "Tirar da fila" (tela Publicacao) apaga o item da fila: ele some daqui tambem.
from datetime import datetime, timedelta
from pathlib import Path

from publicacao.horario import em_brasilia
from redes_sociais.estado import REDES, item_vazio

APARECE = ("agendado", "publicado", "enviando", "erro")
NAO_CONFIRMADO = ("enviando", "erro")
ABERTOS = ("erro", "conferir", "postando")


def video_do_item(fila_item: dict):
    """O video do Short: o de prontos\\ ou, se sumiu, a copia do pacote. None se nenhum existir."""
    for chave in ("video", "video_pacote"):
        caminho = fila_item.get(chave)
        if caminho and Path(caminho).is_file():
            return Path(caminho)
    return None


def linhas(fila_itens: list, dados: dict, ref: datetime, cfg: dict, mais_antigos: bool = False,
           mostrar_escondidos: bool = False) -> list:  # fmt: skip
    """As linhas da aba, ja na ordem. Cada linha: {id, fila, estado, horario, liberado, nao_confirmado, video,
    concluido}."""
    ref = em_brasilia(ref)
    dias = max(1, int(cfg.get("redes_sociais_dias_na_lista") or 7))
    liberar_antes = bool(cfg.get("redes_sociais_liberar_antes"))
    ativas = [r for r in (cfg.get("redes_sociais_redes") or list(REDES)) if r in REDES] or list(REDES)
    saida = []
    for f in fila_itens:
        if f.get("tipo") != "short" or f.get("status") not in APARECE:
            continue
        try:
            quando = em_brasilia(f["horario"])
        except (KeyError, TypeError, ValueError):
            continue
        if quando.date() > ref.date():
            continue
        est = dados.get("itens", {}).get(f["id"]) or item_vazio(f["id"])
        if est.get("escondido") and not mostrar_escondidos:
            continue
        aberto = any(est[r].get("status") in ABERTOS for r in REDES)
        recente = ref.date() - quando.date() < timedelta(days=dias)
        if not (mais_antigos or recente or aberto):
            continue
        concluido = all(est[r].get("status") in ("postado", "pulado") for r in ativas)
        saida.append({"id": f["id"], "fila": f, "estado": est, "horario": quando,
                      "liberado": liberar_antes or ref >= quando, "nao_confirmado": f.get("status") in NAO_CONFIRMADO,
                      "video": video_do_item(f), "concluido": concluido})  # fmt: skip

    def ordem(linha):
        if linha["concluido"]:
            grupo = 2
        elif linha["liberado"]:
            grupo = 0
        else:
            grupo = 1
        return (grupo, -linha["horario"].timestamp())

    return sorted(saida, key=ordem)


def redes_para_postar(linha: dict, ativas: list, so: list | None = None) -> list:
    """As redes que o botao Postar ainda pode postar nesta linha (pendente, erro ou precisa_login)."""
    alvo = [r for r in (so or ativas) if r in REDES]
    return [r for r in alvo if linha["estado"][r].get("status") in ("pendente", "erro", "precisa_login")]


def motivo_desligado(linha: dict, ativas: list) -> str:
    """Por que o Postar nao vale para esta linha ("" = pode postar)."""
    if not linha["liberado"]:
        return f"ainda não liberou (libera às {linha['horario'].strftime('%H:%M')})"
    if linha["video"] is None:
        return "vídeo não encontrado"
    if any(linha["estado"][r].get("status") == "postando" for r in REDES):
        return "o robô está postando este agora"
    if not redes_para_postar(linha, ativas):
        return "já postado (ou pulado / a conferir) nas redes escolhidas"
    return ""
