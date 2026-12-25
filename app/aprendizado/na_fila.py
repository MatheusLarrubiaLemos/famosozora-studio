# O ESTUDO NA FILA do modo automatico (1.31.0): estuda um video da pasta aprender por vez, so quando a edicao nao tem nada para fazer, e
# para na hora se chegar gravacao nova ou se o dono comecar uma tarefa pesada. O motor (automatico/motor.py) chama olhar() a cada volta.
import time

from aprendizado import estudo
from automatico import decisoes, diario, momento, passos, vigia
from interface_web import acoes
from nucleo.registro import registrar
from nucleo.trava import presa

TENTATIVAS = 2


class Estudo:
    def __init__(self, motor):
        self.motor, self.rodando = motor, None  # {"video", "chave", "tarefa", "cedeu"}
        self.vistos, self.prontos, self.ultima = {}, [], None
        self.falhas = {}  # chave do arquivo -> quantas vezes deu erro (abrir o Studio de novo da outra chance)
        self.faltou_mudar = set()  # estudados que o Windows ainda nao deixou mudar de pasta

    # ------------------------------------------------------------------ uma volta
    def olhar(self, cfg: dict, pode: bool, pesada: bool):
        """pode = a edicao automatica esta ligada, sem pausa e sem nada para fazer agora."""
        self._recolher()
        if self.rodando:
            if self._tem_edicao() or pesada or not estudo.ligado(cfg):
                self.parar()
            return
        if not pode or pesada or not estudo.ligado(cfg):
            return
        agora = self.motor.monotonico()
        if self.ultima is None or agora - self.ultima >= vigia.A_CADA:
            self.ultima = agora
            self._ver_a_pasta()
        if not self.prontos or self._tem_edicao() or self.motor.rodando:
            return
        if self.motor._claude_parado() or not self.motor._tem_claude() or momento.falta_espaco(cfg):
            return
        if not presa(passos.trava_da_pista(passos.PESADO)):
            try:
                self._comecar(*self.prontos.pop(0))
            except (OSError, acoes.Aviso) as e:  # o arquivo sumiu ou esta preso: na proxima olhada
                registrar("aprender: não comecei o estudo", e)

    def _tem_edicao(self) -> bool:
        """Alguma gravacao quer comecar um passo (as que esperam o Claude ou o disco nao contam)?"""
        m = self.motor
        return any(i["situacao"] == "andando" and i["id"] not in m.espera for i in m.dados["itens"])

    def _ver_a_pasta(self):
        """O arquivo so entra quando ficou igual entre duas olhadas (o dono pode estar copiando)."""
        antes, self.vistos, self.prontos = self.vistos, {}, []
        for video, formato in estudo.esperando():
            try:
                chave = vigia.chave(video)
                self.vistos[str(video)] = chave
                if self.falhas.get(chave, 0) >= TENTATIVAS:
                    continue
                if antes.get(str(video)) == chave and momento.livre_para_ler(video):
                    self.prontos.append((video, formato, chave))
            except OSError:
                continue

    def _comecar(self, video, formato, chave):
        estudo.limpar_temp()
        if (
            estudo.digital(video) in estudo.registros()
        ):  # ja estudado: outro nome do mesmo video, ou faltou mudar de pasta
            return self._fechar(video, chave, repetido=chave not in self.faltou_mudar)
        t = passos.rodar_modulo("aprendizado.estudo", video, *([formato] if formato else []))
        self.rodando = {"video": video, "chave": chave, "tarefa": t, "cedeu": False}
        return None

    # ------------------------------------------------------------------ quando o estudo acaba
    def _recolher(self):
        r = self.rodando
        if not r or r["tarefa"].fim is None:
            return
        self.rodando = None
        t = r["tarefa"]
        if t.fim != 0:
            tipo = decisoes.tipo_do_erro(t.erro)
            if tipo in ("limite", "login", "sem_claude"):
                self.motor._claude_parou(tipo)
            elif not r["cedeu"] and not t.parado and tipo != "disco":
                self._falhou(r, t.erro)
            elif t.parado and not r["cedeu"]:  # o dono clicou em Parar: hoje este video fica quieto
                self.falhas[r["chave"]] = TENTATIVAS
            return
        self._fechar(r["video"], r["chave"])

    def _fechar(self, video, chave: str, repetido: bool = False):
        try:
            frase = estudo.fechar(video)
            if repetido:
                frase = f"“{video.name}” já tinha sido estudado, então conta uma vez só."
            if frase:
                diario.anotar(frase, tipo="estudo")
        except OSError as e:  # aberto num player: o estudo ja esta guardado, e so falta mudar de pasta
            self.faltou_mudar.add(chave)
            registrar("aprender: não consegui mudar o vídeo de pasta agora", e)
        except Exception as e:  # noqa: BLE001 - um estudo com problema nunca para a fila
            registrar("aprender: erro ao guardar o estudo", e)
            self._falhou({"video": video, "chave": chave}, str(e))

    def _falhou(self, r: dict, erro: str):
        n = self.falhas[r["chave"]] = self.falhas.get(r["chave"], 0) + 1
        if n >= TENTATIVAS:
            diario.anotar(
                f"Não consegui estudar “{r['video'].name}”: {str(erro or 'erro').strip()[:200]}", tipo="problema"
            )

    def parar(self):
        """Para agora e volta depois: o que ja foi medido continua guardado."""
        r = self.rodando
        if not r:
            return
        r["cedeu"] = True
        if r["tarefa"].fim is None:
            acoes.parar(r["tarefa"].id)
        limite = time.monotonic() + 5
        while r["tarefa"].fim is None and time.monotonic() < limite:
            time.sleep(0.05)

    def estado(self, cfg: dict) -> dict:
        if not estudo.ligado(cfg):
            return {"ligado": False}
        t = self.rodando["tarefa"].retrato() if self.rodando else None
        return {
            "ligado": True,
            **estudo.estado(),
            "agora": {"frase": t["frase"], "pct": t["pct"], "falta": t["falta"]} if t else None,
        }
