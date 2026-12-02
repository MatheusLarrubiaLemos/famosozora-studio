# Login do robo (uma vez por PC): abre o navegador do robo na pagina de login e espera voce entrar.
#   python -m redes_sociais.conectar tiktok|instagram   -> espera ate 10 min o login (confere a cada 3 s, so pelo NOME
#                                                          do cookie de sessao); entrou = grava "conectado" e fecha
#   python -m redes_sociais.conectar --abrir            -> abre o navegador do robo e espera voce fechar (para conferir
#                                                          algo a mao); no fim anota quem esta logado
# O robo nunca digita nem guarda senha. O navegador fecha do jeito normal (os cookies sao gravados no fechamento).
import sys
import time

from nucleo.comum import carregar_config, rodar
from redes_sociais import estado, navegador
from redes_sociais.estado import NOME_REDE, REDES
from redes_sociais.seletores import URLS

ESPERA_MAX_S = 600


def dizer(texto: str):
    print(texto.rstrip(), flush=True)


def conectar(nome: str) -> int:
    cfg = carregar_config()
    rotulo = "Instagram" if nome == "instagram" else NOME_REDE[nome]
    try:
        with navegador.abrir(cfg.get("redes_sociais_navegador") or "auto", avisar=dizer) as robo:
            pagina = robo.nova_pagina()
            robo.ir(pagina, URLS[nome]["login"])
            if robo.logado(nome):
                dizer(f"{rotulo}: já está conectado neste PC. ✓")
                estado.marcar_conta(nome, True)
                return 0
            dizer(f"Faça o login no {rotulo} na janela que abriu (pode usar o QR code do celular). "
                  "Eu espero até 10 minutos.")  # fmt: skip
            dizer("Nos avisos de cookies, pode escolher 'Recusar cookies opcionais'. O Studio nunca vê a sua senha.")
            fim = time.monotonic() + ESPERA_MAX_S
            while time.monotonic() < fim:
                time.sleep(3)
                if not robo.aberto():
                    dizer("A janela do robô foi fechada antes do login.")
                    return 1
                if robo.logado(nome):
                    estado.marcar_conta(nome, True)
                    dizer(f"{rotulo}: conectado! ✓ A janela fecha sozinha em instantes.")
                    time.sleep(3)  # deixa o site terminar de gravar o login
                    return 0
            dizer("Passaram 10 minutos sem login. Tente de novo em ⚙ Contas.")
            return 1
    except (navegador.RoboOcupado, RuntimeError) as e:
        dizer(str(e))
        return 1


def abrir_para_conferir() -> int:
    cfg = carregar_config()
    try:
        with navegador.abrir(cfg.get("redes_sociais_navegador") or "auto", avisar=dizer) as robo:
            pagina = robo.nova_pagina()
            robo.ir(pagina, URLS["tiktok"]["inicio"])
            robo.ir(robo.ctx.new_page(), URLS["instagram"]["inicio"])
            dizer("Navegador do robô aberto. Quando terminar, feche a janela no X.")
            visto = {}
            while robo.aberto():
                agora = {nome: robo.logado(nome) for nome in REDES}
                if robo.aberto():  # (janela fechada no meio da conta: nao vale)
                    for nome, logado in agora.items():
                        if visto.get(nome) != logado:
                            visto[nome] = logado
                            estado.marcar_conta(nome, logado)
                time.sleep(5)
    except (navegador.RoboOcupado, RuntimeError) as e:
        dizer(str(e))
        return 1
    dizer("Fechado.")
    return 0


def main():
    args = sys.argv[1:]
    if "--abrir" in args:
        sys.exit(abrir_para_conferir())
    nome = next((a for a in args if a in REDES), "")
    if not nome:
        dizer("Use: python -m redes_sociais.conectar tiktok|instagram  (ou --abrir)")
        sys.exit(1)
    sys.exit(conectar(nome))


if __name__ == "__main__":
    rodar(main)
