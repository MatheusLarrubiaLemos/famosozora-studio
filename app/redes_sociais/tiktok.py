# Postar um Short no TikTok pelo site (TikTok Studio), com o navegador do robo.
# Passos (o nome de cada um e gravado no estado ANTES de comecar): abrir -> enviar_arquivo -> esperar_envio -> legenda
# -> opcoes -> publicar_clicado (gravado ANTES do clique) -> confirmar.
# Regra de ouro: qualquer erro ANTES do clique em Publicar = "erro" (nada foi publicado, pode tentar de novo);
# DEPOIS do clique = "conferir" (pode estar no ar: o Studio nunca tenta de novo sozinho).
# modo: "automatico" (publica), "assistido" (preenche tudo e voce clica em Publicar), "ensaio" (para antes, so testa).
import time

from redes_sociais.navegador import Falha, Resultado
from redes_sociais.seletores import TIKTOK, URLS


def postar(robo, video, legenda: str, modo: str = "automatico", marcar_passo=lambda p: None,
           avisar=lambda t: None) -> Resultado:  # fmt: skip
    pagina = robo.nova_pagina()
    passo = "abrir"
    try:
        marcar_passo(passo)
        robo.ir(pagina, URLS["tiktok"]["envio"])
        if "login" in robo.url(pagina).lower() or not robo.logado("tiktok"):
            raise Falha(passo, "o login do TikTok venceu: entre de novo em ⚙ Contas", "precisa_login")
        if not robo.esperar_verificacao(pagina, "TikTok"):
            raise Falha(passo, "a verificação do TikTok não foi resolvida")
        robo.fechar_avisos(pagina, "tiktok")

        passo = "enviar_arquivo"
        marcar_passo(passo)
        campo = robo.achar(pagina, TIKTOK["arquivo"], 60, visivel=False, nome="TikTok arquivo")
        if campo is None:
            raise Falha(passo, "não achei o campo de enviar o vídeo (o site pode ter mudado)")
        robo.enviar_arquivo(campo, video)

        passo = "esperar_envio"
        marcar_passo(passo)
        _esperar_envio(robo, pagina, avisar)
        robo.fechar_avisos(pagina, "tiktok")

        passo = "legenda"
        marcar_passo(passo)
        editor = robo.achar(pagina, TIKTOK["legenda"], 60, nome="TikTok legenda")
        if editor is None:
            raise Falha(passo, "não achei a caixa da legenda (o site pode ter mudado)")
        robo.pausa()
        if not robo.escrever_legenda(pagina, editor, "tiktok", legenda):
            raise Falha(passo, "a legenda não ficou igual ao texto do YouTube (não publiquei)")
        robo.fechar_avisos(pagina, "tiktok")

        passo = "opcoes"
        marcar_passo(passo)
        if robo.visibilidade_todos(pagina) is False:
            raise Falha(passo, "não consegui deixar 'Quem pode ver' em Todos (não publiquei)")
        botao = robo.achar(pagina, TIKTOK["publicar"], 30, nome="TikTok publicar")
        if botao is None:
            raise Falha(passo, "não achei o botão Publicar (o site pode ter mudado)")
        fim = time.monotonic() + 120
        while not robo.habilitado(botao) and time.monotonic() < fim:  # a verificacao do video pode demorar
            time.sleep(2)
        if not robo.habilitado(botao):
            raise Falha(passo, "o botão Publicar não liberou em 2 minutos")
        if not robo.esperar_verificacao(pagina, "TikTok"):
            raise Falha(passo, "a verificação do TikTok não foi resolvida")

        if modo == "ensaio":
            return Resultado("ensaio_ok", passo, print_=robo.guardar_print(pagina, "tiktok", "ensaio"))
        if modo == "assistido":
            avisar("TikTok: confira e clique em Publicar você mesmo; depois feche a janela do robô.")
            robo.esperar_fechar()
            return Resultado("conferir", "publicar_clicado", "modo assistido: confira se você publicou")

        passo = "publicar_clicado"
        marcar_passo(passo)  # ANTES do clique: se o robo morrer daqui em diante, vira "conferir"
        robo.clicar(botao)

        passo = "confirmar"
        marcar_passo(passo)
        return _confirmar(robo, pagina)
    except Falha as f:
        situacao = "conferir" if f.passo in ("publicar_clicado", "confirmar") else f.situacao
        return Resultado(situacao, f.passo, str(f), print_=robo.guardar_erro(pagina, "tiktok", f.passo))
    except Exception as e:  # erro inesperado (a pagina fechou, o site travou...)
        situacao = "conferir" if passo in ("publicar_clicado", "confirmar") else "erro"
        msg = f"erro inesperado no passo {passo} ({type(e).__name__})"
        return Resultado(situacao, passo, msg, print_=robo.guardar_erro(pagina, "tiktok", passo))


def _esperar_envio(robo, pagina, avisar, tempo: float = 300):
    inicio = time.monotonic()
    ultimo = ""
    while time.monotonic() - inicio < tempo:
        if robo.tem(pagina, TIKTOK["enviado"]):
            return
        pct = robo.achar(pagina, TIKTOK["percentual"], 0)
        if pct is not None:
            texto = robo.texto_de(pct)[:20]
            if texto and texto != ultimo:
                ultimo = texto
                avisar(f"TikTok: enviando o vídeo... {texto}")
            if texto.startswith("100") and time.monotonic() - inicio > 10:
                botao = robo.achar(pagina, TIKTOK["publicar"], 0)
                if botao is not None and robo.habilitado(botao):
                    return
        time.sleep(1)
    raise Falha("esperar_envio", "o vídeo não terminou de subir em 5 minutos")


def _confirmar(robo, pagina, tempo: float = 180) -> Resultado:
    fim = time.monotonic() + tempo
    while time.monotonic() < fim:
        if robo.tem(pagina, TIKTOK["sucesso"]) or TIKTOK["sucesso_url"] in robo.url(pagina):
            prova = robo.guardar_print(pagina, "tiktok", "postado")
            return Resultado("postado", "confirmar", link=robo.pegar_link(pagina, TIKTOK["link"]), print_=prova)
        agora = robo.achar(pagina, TIKTOK["publicar_agora"], 0)
        if agora is not None:  # "Publicar agora?" (a verificacao ainda nao acabou): faz parte do mesmo pedido
            robo.clicar(agora)
        time.sleep(1.5)
    raise Falha("confirmar", "cliquei em Publicar mas não vi a confirmação: confira no TikTok", "conferir")
