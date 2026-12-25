# O ESTUDO NA FILA do modo automatico (1.33.0): estuda um video da pasta aprender por vez, so quando a edicao nao tem nada para fazer, e
# para na hora se chegar gravacao nova ou se o dono comecar uma tarefa pesada. O motor (automatico/motor.py) chama olhar() a cada volta.
import time

from aprendizado import estudo
from automatico import decisoes, diario, momento, passos, vigia
from interface_web import acoes
from nucleo.comum import gravar_json, ler_json
from nucleo.registro import registrar
from nucleo.trava import presa

TENTATIVAS = 2  # por vez que o Studio abre
TOTAL = 4  # somando todas as vezes: depois disto, este arquivo nao e mais tentado
ESPERAR_DISCO = 10 * 60.0
FALHAS = "falhas.json"


def _ja_tem(video) -> bool:
    """Ha outra copia deste video em estudados? (Sem ela, o estudo so nao chegou a mudar o arquivo de pasta.)"""
    try:
        codigo, tamanho = estudo.digital(video), video.stat().st_size
        guardados = [a for a in (estudo.pasta_aprender() / "estudados").iterdir() if a.is_file()]
        return any(a.stat().st_size == tamanho and estudo.digital(a) == codigo for a in guardados)
    except OSError:
        return True


class Estudo:
    def __init__(self, motor):
        self.motor, self.rodando = motor, None  # {"video", "chave", "tarefa", "cedeu"}
        self.vistos, self.prontos, self.ultima = {}, [], None
        self.falhas = {}  # chave do arquivo -> quantas vezes deu erro (abrir o Studio de novo da outra chance)
        self.disco_ate, self.avisados, self.limpou = 0.0, set(), False
        self.faltou_mudar = set()  # estudados que o Windows ainda nao deixou mudar de pasta

    # ------------------------------------------------------------------ uma volta
    def olhar(self, cfg: dict, pode: bool, pesada: bool):
        """pode = a edicao automatica esta ligada, sem pausa e sem nada para fazer agora."""
        self._recolher()
        if self.rodando:
            if self._tem_edicao() or pesada or not estudo.ligado(cfg):
                self.parar()
            return
        if not estudo.ligado(cfg):
            if not self.limpou:  # desligou: a fala e os quadros saem do disco, e so depois de o processo ter parado
                self.limpou = True
                estudo.limpar_temp(tudo=True)
            return
        self.limpou = False
        agora = self.motor.monotonico()
        if self.ultima is None or agora - self.ultima >= vigia.A_CADA:
            self.ultima = agora
            self._ver_a_pasta()  # mesmo sem poder estudar agora: e ela que tira do disco o que sobrou
        if not pode or pesada:
            return
        if not self.prontos or self._tem_edicao() or self.motor.rodando or agora < self.disco_ate:
            return
        if self.motor._claude_parado() or not self.motor._tem_claude() or momento.falta_espaco(cfg):
            return
        if not presa(passos.trava_da_pista(passos.PESADO)):
            try:
                self._comecar(*self.prontos.pop(0))
            except (OSError, acoes.Aviso) as e:  # o arquivo sumiu ou esta preso: na proxima olhada
                registrar(f"aprender: não comecei o estudo ({type(e).__name__})")  # sem o nome do video

    def _tem_edicao(self) -> bool:
        """Alguma gravacao quer comecar um passo (as que esperam o Claude ou o disco nao contam)?"""
        m = self.motor
        return any(i["situacao"] == "andando" and i["id"] not in m.espera for i in m.dados["itens"])

    def _ver_a_pasta(self):
        """O arquivo so entra quando ficou igual entre duas olhadas (o dono pode estar copiando)."""
        antes, self.vistos, self.prontos, desistiu, total = self.vistos, {}, [], set(), self._no_disco()
        for video, formato in estudo.esperando():
            try:
                chave = vigia.chave(video)
                self.vistos[str(video)] = chave
                if self.falhas.get(chave, 0) >= TENTATIVAS or total.get(chave, 0) >= TOTAL:
                    desistiu.add(str(video))
                    continue
                if antes.get(str(video)) == chave and momento.livre_para_ler(video):
                    self.prontos.append((video, formato, chave))
            except OSError:
                continue
        try:
            estudo.limpar_temp(desistiu=desistiu)
        except OSError as e:
            registrar(f"aprender: não consegui limpar os temporários ({type(e).__name__})")

    @staticmethod
    def _no_disco() -> dict:
        d = ler_json(estudo.pasta_dados() / FALHAS, {})
        return d if isinstance(d, dict) else {}

    def _comecar(self, video, formato, chave):
        feito = estudo.registros().get(estudo.digital(video))
        if feito:  # outro nome do mesmo video, ou o Studio fechou antes de mudar de pasta
            return self._fechar(video, chave, repetido=chave not in self.faltou_mudar and not feito.get("nao_conta")
                                and _ja_tem(video))  # fmt: skip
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
            elif tipo == "disco" and not t.parado:
                self.disco_ate = self.motor.monotonico() + ESPERAR_DISCO
                self._contar(r["chave"])
            elif not r["cedeu"] and not t.parado:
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
            if chave not in self.avisados:  # uma vez por video, e nao uma por minuto
                self.avisados.add(chave)
                registrar(f"aprender: não consegui mudar o vídeo de pasta agora ({type(e).__name__})")
        except Exception as e:  # noqa: BLE001 - um estudo com problema nunca para a fila
            registrar("aprender: erro ao guardar o estudo", e)
            self._falhou({"video": video, "chave": chave}, str(e))

    def _falhou(self, r: dict, erro: str):
        n = self.falhas[r["chave"]] = self.falhas.get(r["chave"], 0) + 1
        self._contar(r["chave"])
        if n >= TENTATIVAS:
            diario.anotar(
                f"Não consegui estudar “{r['video'].name}”: {str(erro or 'erro').strip()[:200]}", tipo="problema"
            )

    def _contar(self, chave: str):
        try:
            total = self._no_disco()
            total[chave] = int(total.get(chave) or 0) + 1
            estudo.pasta_dados().mkdir(parents=True, exist_ok=True)
            gravar_json(estudo.pasta_dados() / FALHAS, dict(list(total.items())[-300:]))
        except OSError:
            pass

    def parar(self):
        """Para agora e volta depois: as contas da imagem e a fala que ja ficaram prontas continuam guardadas (estudo.medir)."""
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
