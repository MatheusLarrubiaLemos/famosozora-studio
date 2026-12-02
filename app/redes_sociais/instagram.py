# Postar um Short no Instagram (Reel) pelo site, com o navegador do robo.
# Caminho: Criar -> (menu Publicacao) -> janela "Criar nova publicacao" -> arquivo -> aviso "agora os videos sao reels"
# (OK) -> recorte Original -> Avancar -> Avancar -> legenda (lida de volta) -> Compartilhar -> "Seu reel foi
# compartilhado" -> fecha a janela.
# Mesmas regras do TikTok: erro ANTES do clique em Compartilhar = "erro"; DEPOIS = "conferir" (nunca tenta de novo).
import time

from redes_sociais.navegador import Falha, Resultado
from redes_sociais.seletores import INSTAGRAM, URLS


def postar(robo, video, legenda: str, modo: str = "automatico", marcar_passo=lambda p: None,
           avisar=lambda t: None) -> Resultado:  # fmt: skip
    pagina = robo.nova_pagina()
    passo = "abrir"
    try:
        marcar_passo(passo)
        robo.ir(pagina, URLS["instagram"]["envio"])
        if "login" in robo.url(pagina).lower() or not robo.logado("instagram"):
            raise Falha(passo, "o login do Instagram venceu: entre de novo em ⚙ Contas", "precisa_login")
        if not robo.esperar_verificacao(pagina, "Instagram"):
            raise Falha(passo, "a verificação do Instagram não foi resolvida")
        robo.fechar_avisos(pagina, "instagram")

        passo = "enviar_arquivo"
        marcar_passo(passo)
        criar = robo.achar(pagina, INSTAGRAM["criar"], 30, nome="Instagram criar")
        if criar is None:
            raise Falha(passo, "não achei o botão Criar (o site pode ter mudado)")
        robo.clicar(criar)
        robo.pausa()
        if robo.achar(pagina, INSTAGRAM["janela_criar"], 4) is None:  # algumas contas mostram um menu antes
            item = robo.achar(pagina, INSTAGRAM["menu_publicacao"], 10, nome="Instagram menu publicacao")
            if item is not None:
                robo.clicar(item)
                robo.pausa()
            if robo.achar(pagina, INSTAGRAM["janela_criar"], 20) is None:
                raise Falha(passo, "não abriu a janela 'Criar nova publicação'")
        campo = robo.achar(pagina, INSTAGRAM["arquivo"], 20, visivel=False, nome="Instagram arquivo")
        if campo is None:
            raise Falha(passo, "não achei o campo de enviar o vídeo (o site pode ter mudado)")
        robo.enviar_arquivo(campo, video)

        passo = "esperar_envio"
        marcar_passo(passo)
        if robo.achar(pagina, INSTAGRAM["aviso_reels"], 15) is not None:
            ok = robo.achar(pagina, INSTAGRAM["ok"], 5)
            if ok is not None:
                robo.clicar(ok)
                robo.pausa()
        recorte = robo.achar(pagina, INSTAGRAM["recorte"], 20, nome="Instagram recorte")
        if recorte is not None:
            robo.clicar(recorte)
            robo.pausa(0.6, 1.0)
            original = robo.achar(pagina, INSTAGRAM["original"], 5)
            if original is not None:
                robo.clicar(original)
            else:
                robo.clicar(recorte)  # fecha o menu do recorte sem mudar
            robo.pausa(0.6, 1.0)
        for vez in (1, 2):
            avancar = robo.achar(pagina, INSTAGRAM["avancar"], 60, nome=f"Instagram avancar {vez}")
            if avancar is None:
                raise Falha(passo, f"não achei o botão Avançar ({vez}ª vez)")
            robo.clicar(avancar)
            robo.pausa(1.5, 2.5)

        passo = "legenda"
        marcar_passo(passo)
        editor = robo.achar(pagina, INSTAGRAM["legenda"], 60, nome="Instagram legenda")
        if editor is None:
            raise Falha(passo, "não achei a caixa da legenda (o site pode ter mudado)")
        if not robo.escrever_legenda(pagina, editor, "instagram", legenda):
            raise Falha(passo, "a legenda não ficou igual ao texto do YouTube (não publiquei)")

        passo = "opcoes"
        marcar_passo(passo)
        botao = robo.achar(pagina, INSTAGRAM["compartilhar"], 30, nome="Instagram compartilhar")
        if botao is None:
            raise Falha(passo, "não achei o botão Compartilhar (o site pode ter mudado)")
        if not robo.esperar_verificacao(pagina, "Instagram"):
            raise Falha(passo, "a verificação do Instagram não foi resolvida")

        if modo == "ensaio":
            return Resultado("ensaio_ok", passo, print_=robo.guardar_print(pagina, "instagram", "ensaio"))
        if modo == "assistido":
            avisar("Instagram: confira e clique em Compartilhar você mesmo; depois feche a janela do robô.")
            robo.esperar_fechar()
            return Resultado("conferir", "publicar_clicado", "modo assistido: confira se você compartilhou")

        passo = "publicar_clicado"
        marcar_passo(passo)  # ANTES do clique
        robo.clicar(botao)

        passo = "confirmar"
        marcar_passo(passo)
        fim = time.monotonic() + 300  # o Instagram processa o video antes de confirmar
        while time.monotonic() < fim:
            if robo.tem(pagina, INSTAGRAM["sucesso"]):
                prova = robo.guardar_print(pagina, "instagram", "postado")
                x = robo.achar(pagina, INSTAGRAM["fechar"], 5)
                if x is not None:
                    try:
                        robo.clicar(x, 5)
                    except Exception:
                        pass
                return Resultado("postado", passo, print_=prova)
            time.sleep(2)
        raise Falha(passo, "cliquei em Compartilhar mas não vi a confirmação: confira no Instagram", "conferir")
    except Falha as f:
        situacao = "conferir" if f.passo in ("publicar_clicado", "confirmar") else f.situacao
        return Resultado(situacao, f.passo, str(f), print_=robo.guardar_erro(pagina, "instagram", f.passo))
    except Exception as e:
        situacao = "conferir" if passo in ("publicar_clicado", "confirmar") else "erro"
        msg = f"erro inesperado no passo {passo} ({type(e).__name__})"
        return Resultado(situacao, passo, msg, print_=robo.guardar_erro(pagina, "instagram", passo))
