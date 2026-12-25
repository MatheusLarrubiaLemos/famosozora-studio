# DOIS SINAIS (1.23.0): nos melhores momentos de serie e na retrospectiva, a camera em destaque, o zoom, o flash e a camera lenta so
# entram onde o SOM confirma o que o Claude leu: risada, grito, susto, comemoracao ou o barulho depois do silencio (autoedit/eventos.py),
# ou o volume que pula bem acima do normal daqueles minutos. Momento que o dono marcou na live passa direto.
# Antes bastava o Claude achar que ali tinha uma reacao. Na duvida, nenhum efeito.
# O que o dono liga na revisao nao passa por aqui: o roteiro gravado e o que vai para o video.
from pathlib import Path

from autoedit import eventos, momentos_v2
from autoedit.base import PASSO
from nucleo.comum import ler_json

TIPOS = ("camera", "zoom", "flash", "lento")  # o texto de contexto explica, nao reage: nao precisa de som
CONFIRMAM = (*eventos.REACOES, "silencio_explosao")
ANTES, DEPOIS = 1.5, 2.5  # o som pode vir um pouco antes ou depois do instante que o Claude deu
EM_VOLTA = 60.0  # o "normal" e o que toca no minuto antes e no minuto depois
ACIMA = 0.05  # 3 dB acima dos sons mais altos dali (o volume vai de 0 a 1 em 60 dB)
NOMES = {"risada": "risada", "grito": "grito", "susto": "susto", "comemoracao": "comemoração", "choro": "choro",
         "silencio_explosao": "barulho depois do silêncio"}  # fmt: skip


class Sons:
    """O que o som de cada episodio (ou live) diz. episodios = [{"ep", "pasta", "video"?}]. Cada um e lido uma vez so."""

    def __init__(self, episodios: list):
        self.fontes, self.lidos = {e["ep"]: e for e in episodios}, {}

    def _ler(self, ep) -> tuple:
        if ep not in self.lidos:
            e, achados, volume = self.fontes.get(ep) or {}, [], []
            if e.get("pasta"):
                pasta = Path(e["pasta"])
                video = Path(str(e.get("video") or (ler_json(pasta / "projeto.json", {}) or {}).get("video") or ""))
                if video.is_file():
                    achados = (eventos.guardados(pasta, video) or {}).get("eventos") or []
                    volume = momentos_v2.volumes_guardados(pasta, video)
            self.lidos[ep] = (achados, volume)
        return self.lidos[ep]

    def confirma(self, m: dict, t: float) -> bool:
        """O som (ou a marca do dono) confirma uma reacao do momento m neste instante do episodio?"""
        achados, volume = self._ler(m["ep"])
        return bool(
            m.get("marcado") or eventos.na_janela(achados, t - ANTES, t + DEPOIS, CONFIRMAM) or _pulou(volume, t)
        )

    def do_momento(self, m: dict, quantos: int = 3) -> str:
        """O que o detector ouviu no momento, com o segundo de cada um: "risada aos 12 s, grito aos 15 s"."""
        achados = eventos.na_janela(self._ler(m["ep"])[0], m["inicio"], m["fim"], CONFIRMAM)
        fortes = sorted(achados, key=lambda e: -float(e.get("forca") or 0))[:quantos]
        return ", ".join(f"{NOMES[e['tipo']]} aos {max(0.0, e['inicio'] - m['inicio']):.0f} s"
                         for e in sorted(fortes, key=lambda e: e["inicio"]))  # fmt: skip


def _pulou(volume: list, t: float) -> bool:
    """O volume perto de t passa de ACIMA os sons mais altos do minuto antes e do minuto depois?"""
    import numpy as np

    perto = np.asarray(volume[max(0, int((t - ANTES) / PASSO)) : max(0, int((t + DEPOIS) / PASSO))], dtype=float)
    em_volta = np.asarray(
        volume[max(0, int((t - EM_VOLTA) / PASSO)) : max(0, int((t + EM_VOLTA) / PASSO))], dtype=float
    )
    if len(perto) < 5 or len(em_volta) < 100:
        return False
    alto = float(np.percentile(em_volta, 95)) + ACIMA
    return int((perto >= alto).sum()) >= 4  # quase meio segundo no total: um estalo sozinho nao conta


def conferir(efeitos: list, por_id: dict, sons: Sons) -> tuple:
    """(os efeitos que ficam, quantos sairam). So os TIPOS precisam dos dois sinais."""
    from videos_longos.imagem_melhores import tempo_do_efeito

    ficam = []
    for e in efeitos or []:
        m = por_id.get(e.get("id")) if isinstance(e, dict) else None
        if m and e.get("tipo") in TIPOS and not sons.confirma(m, tempo_do_efeito(e, m)):
            continue
        ficam.append(e)
    return ficam, len(efeitos or []) - len(ficam)


def aviso(quantos: int) -> list:
    if not quantos:
        return []
    um = quantos == 1
    return [f"{quantos} {'efeito de reação ficou' if um else 'efeitos de reação ficaram'} de fora: o som não "
            f"confirma uma reação ali. Se quiser, ligue de volta na revisão."]  # fmt: skip


REGRA = ("- camera e zoom: só no instante de uma reação que aparece em \"som\" no candidato (ou em momento MARCADO PELO DONO). "
         "Sem isso o Studio tira o efeito. Na dúvida, nenhum.\n")  # fmt: skip
