# Seletores do robo: como ele acha cada botao e cada campo no site do TikTok e do Instagram.
# SE O TIKTOK OU O INSTAGRAM MUDAR O SITE, NORMALMENTE SO ESTE ARQUIVO PRECISA MUDAR.
# Cada passo tem varias alternativas, tentadas na ordem (o log anota so "passo X: alternativa 2"):
#   ("css", "seletor css")              -> pagina.locator("seletor css")
#   ("papel", "button", "regex")        -> pagina.get_by_role("button", name=regex)  (nome do botao, PT e EN)
#   ("texto", "regex")                  -> pagina.get_by_text(regex)
# As regex ignoram maiusculas/minusculas. Os textos estao em portugues E ingles (a conta pode estar em qualquer um).
# Versao inicial (1.12.0): montados a partir de robos de codigo aberto e do que esses sites costumam ter; a primeira
# postagem de verdade confirma. Quando um passo falhar, o Studio guarda print + HTML em
# %LOCALAPPDATA%\FamosoZora Studio\redes_sociais\erros\ (so no seu PC) para consertar aqui.

EXATO = r"^\s*({})\s*$"

URLS = {
    "tiktok": {"inicio": "https://www.tiktok.com/", "login": "https://www.tiktok.com/login",
               "envio": "https://www.tiktok.com/tiktokstudio/upload?from=webapp", "dominio": "https://www.tiktok.com"},
    "instagram": {"inicio": "https://www.instagram.com/", "login": "https://www.instagram.com/accounts/login/",
                  "envio": "https://www.instagram.com/", "dominio": "https://www.instagram.com"},
}  # fmt: skip

# cookies que so existem com o login feito (o robo olha so o NOME, nunca o valor)
COOKIE_SESSAO = {"tiktok": ("sessionid", "sessionid_ss", "sid_tt"), "instagram": ("sessionid",)}

COMUM = {
    "recusar_cookies": [("papel", "button", r"Recusar cookies opcionais|Decline optional cookies|Recusar tudo|"
                                            r"Reject all|Rejeitar cookies opcionais|Only allow essential cookies")],
    # botoes que fecham um aviso sem fazer nada perigoso. Nunca: Publicar, Descartar, Excluir.
    "fechar_aviso": EXATO.format("Agora n[aã]o|Not now|Entendi|Got it|Cancelar|Cancel|Fechar|Close|OK|Ok|Ignorar|"
                                 "Skip|Pular"),
    "verificacao": [("texto", r"captcha|Verifique (que|se) (voc[eê]|é)|Verify (you are|to continue)|"
                              r"Arraste o controle|Drag the slider|Select all images|Confirme que (é|e) voc[eê]|"
                              r"Confirm it'?s you|security check|verifica[cç][aã]o de seguran[cç]a")],
}  # fmt: skip

TIKTOK = {
    "arquivo": [("css", 'input[type="file"][accept*="video"]'), ("css", 'input[type="file"]')],
    "enviado": [("texto", r"^\s*(Enviado|Carregado|Uploaded)\b"),
                ("texto", r"(Upload|Envio|Carregamento) conclu[ií]do|Upload complete|Uploaded successfully")],
    "percentual": [("texto", r"\b\d{1,3}(?:[.,]\d+)?\s?%")],
    "legenda": [("css", '[data-e2e="caption_container"] [contenteditable="true"]'),
                ("css", '.public-DraftEditor-content[contenteditable="true"]'),
                ("css", 'div[contenteditable="true"][role="combobox"]'), ("css", 'div[contenteditable="true"]')],
    "sugestoes": [("css", ".mention-list-popover"), ("css", '[class*="mention-list"]'),
                  ("css", '[class*="hashtag-suggestion"]'), ("css", '[data-e2e*="suggest"]'), ("css", '[role="listbox"]')],
    "quem_pode_ver": [("texto", r"Quem pode (ver|assistir)|Who can (watch|view)")],
    "caixa_quem_pode_ver": '[role="combobox"], [aria-haspopup="listbox"], [aria-haspopup="true"], '
                           'button[class*="elect"], div[class*="elect"][tabindex]',
    "opcoes": '[role="option"], [role="menuitem"], li[class*="ption"], div[class*="ption"]',
    "todos": EXATO.format("Todos|Todo mundo|Everyone|P[uú]blico|Public"),
    "publicar": [("css", 'button[data-e2e="post_video_button"]'), ("papel", "button", EXATO.format("Publicar|Post"))],
    "publicar_agora": [("papel", "button", r"Publicar agora|Post now")],
    "sucesso": [("texto", r"Seu v[ií]deo foi (publicado|enviado|carregado)|Your video (has been|was) (uploaded|posted|"
                          r"published)|V[ií]deo publicado|Video published|Post published|Publica[cç][aã]o conclu[ií]da")],
    "sucesso_url": "/tiktokstudio/content",
    "link": 'a[href*="/video/"]',
}  # fmt: skip

INSTAGRAM = {
    "criar": [("css", 'svg[aria-label="Nova publicação"]'), ("css", 'svg[aria-label="New post"]'),
              ("papel", "link", EXATO.format("Criar|Create")), ("papel", "button", EXATO.format("Criar|Create")),
              ("texto", EXATO.format("Criar|Create"))],
    "menu_publicacao": [("papel", "menuitem", EXATO.format("Publica[cç][aã]o|Post|Postar")),
                        ("papel", "link", EXATO.format("Publica[cç][aã]o|Post|Postar")),
                        ("papel", "button", EXATO.format("Publica[cç][aã]o|Post|Postar")),
                        ("texto", EXATO.format("Publica[cç][aã]o|Post|Postar"))],
    "janela_criar": [("texto", r"Criar nova publica[cç][aã]o|Create new post|Selecionar do computador|"
                               r"Select from computer|Arraste (as )?fotos e v[ií]deos|Drag photos and videos")],
    "arquivo": [("css", '[role="dialog"]:visible input[type="file"]'), ("css", 'form input[type="file"][accept*="video"]'),
                ("css", 'input[type="file"][accept*="video"]'), ("css", 'input[type="file"]')],
    "aviso_reels": [("texto", r"agora s[aã]o compartilhad\w+ como reels|now (be )?shared as reels")],
    "ok": [("papel", "button", EXATO.format("OK|Ok"))],
    "recorte": [("css", 'svg[aria-label="Selecionar corte"]'), ("css", 'svg[aria-label="Select crop"]'),
                ("papel", "button", r"Selecionar corte|Select crop")],
    "original": [("papel", "button", EXATO.format("Original")), ("texto", EXATO.format("Original"))],
    "avancar": [("papel", "button", EXATO.format("Avan[cç]ar|Next")), ("texto", EXATO.format("Avan[cç]ar|Next"))],
    "legenda": [("css", 'div[aria-label="Escreva uma legenda..."]'), ("css", 'div[aria-label="Write a caption..."]'),
                ("css", '[role="dialog"] div[contenteditable="true"]'), ("css", 'div[contenteditable="true"][role="textbox"]')],
    "sugestoes": [("css", '[role="dialog"] [role="listbox"]'), ("css", '[role="listbox"]')],
    "compartilhar": [("papel", "button", EXATO.format("Compartilhar|Share")),
                     ("texto", EXATO.format("Compartilhar|Share"))],
    "sucesso": [("texto", r"Seu reel foi compartilhado|Sua publica[cç][aã]o foi compartilhada|Your reel has been shared|"
                          r"Your post has been shared|Reel compartilhado|Publica[cç][aã]o compartilhada")],
    "compartilhando": [("texto", r"Compartilhando|Sharing")],
    "fechar": [("css", 'svg[aria-label="Fechar"]'), ("css", 'svg[aria-label="Close"]')],
    "agora_nao": [("papel", "button", EXATO.format("Agora n[aã]o|Not now"))],
}  # fmt: skip

TODOS = {"tiktok": TIKTOK, "instagram": INSTAGRAM}
