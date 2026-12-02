# Diagnóstico para a versão 1.12.0 (aba "Reels e TikTok")

Este documento é a **Fase 0** do plano da 1.12.0 (postar o Short do dia no TikTok e no Instagram com um clique).

> **Atualização (02/12/2026):** o dono decidiu **não fazer a parte 2 no PC** e testar no uso. A 1.12.0 foi terminada
> com os seletores candidatos (seção 6), conferidos só em páginas falsas (o código do robô de verdade passou nelas, num
> navegador real). O robô para antes de publicar quando algo não bate, e guarda print + HTML do erro para consertar.
>
> **Situação original: parte 1 pronta, parte 2 faltando.**
> - **Parte 1 (feita):** ler o código da 1.11.5, medir a biblioteca do robô, gerar o vídeo de teste e escrever o
>   script de prova. O script foi testado em **páginas falsas** que imitam o caminho do TikTok e do Instagram.
> - **Parte 2 (falta):** a prova de verdade, **no seu PC e com as suas contas** (login, ensaio, um post de teste).
>   Ela não dá para fazer da máquina na nuvem onde a parte 1 rodou: lá o TikTok e o Instagram são bloqueados, e
>   entrar nas suas contas de um computador do outro lado do mundo poderia até travar as contas.
> - **Nada do Studio mudou nesta fase.** Só este relatório e uma linha no `CHANGELOG.md`.

## 1. Resumo

- **Versão confirmada:** `app/versao.py` = **1.11.5** (commit `3bc7801`). O plano vale.
- **O código confirma o plano.** Achei 9 detalhes que mudam pouca coisa (seção 2.3): o principal é ter **uma pasta
  de perfil para cada navegador** (`navegador\chrome` e `navegador\msedge`), porque o Chrome e o Edge não conseguem
  usar o login um do outro.
- **Biblioteca do robô:** `patchright` **1.64.4** (a mais nova hoje), licença **Apache-2.0**. Deixa o instalador
  **~25 MB maior** e o app instalado **~108 MB maior** (quase tudo é um `node.exe` que vem dentro dela).
  Não baixa navegador: usa o Chrome (ou o Edge) que já está no PC.
- **Script de prova pronto** (`prova_redes.py`, **fora do repositório**). Ele nunca publica sem
  `--de-verdade` **e** sem você digitar `POSTAR`. Nas páginas falsas, tudo funcionou (seção 3.4).
- **O que falta saber** (só a parte 2 responde): se o TikTok e o Instagram aceitam o robô, quais são os seletores
  de verdade, se o login continua depois de fechar, se funciona com a janela minimizada e quanto tempo leva.

## 2. Fase 0A: como o código está na 1.11.5

### 2.1 Arquivos lidos
`CLAUDE.md`, `README.md`, `docs/PUBLICAR.md`, `CHANGELOG.md`, `app/publicacao/*` (`fila.py`, `horario.py`,
`rascunhos.py`, `pacote.py`, `claude_pc.py`), `app/interface/janela_principal.py`, `pagina_publicacao.py`, `telas.py`,
`tela_tarefa.py`, `utilidades.py`, `menus.py`, `notificacao.py`, `tema.py`, `app/nucleo/comum.py`, `projetos.py`,
`relato_bug.py`, `registro.py`, `app/shorts/textos.py`, `build/montar_app.ps1`, `build/notas_da_versao.py`,
`.github/workflows/build.yml`, `app/requirements.txt`, `.gitignore`, `testes/conftest.py` e `testes/test_telas.py`.

### 2.2 Como a fila guarda cada Short (o que a aba nova vai ler)
Arquivo: `<pasta de trabalho>\configuracoes\fila_publicacao.json` (`PASTA_FILA`), `{"versao": 1, "itens": [...]}`.

| Campo | O que tem | Observação para a 1.12.0 |
|---|---|---|
| `id` | 10 letras/números (`uuid4().hex[:10]`) | Serve de chave no `redes_sociais.json`. |
| `tipo` | `"short"` ou `"longo"` | A aba só usa `short`. |
| `projeto`, `n` | pasta do projeto e número do Short | |
| `horario` | texto ISO com fuso, ex. `2026-12-02T12:00-03:00` | `publicacao.horario.em_brasilia()` lê; `agora()` existe. |
| `status` | `na fila`, `enviando`, `agendado`, `publicado`, `erro` | Veja o item 2 da seção 2.3. |
| `titulo`, `descricao` | exatamente o que você aprovou na revisão | O `{link}` **já vem trocado** pelo link de verdade (`rascunhos._preencher`, na hora de pôr na fila). |
| `tags` | lista | Não entram na legenda (como o plano diz). |
| `video` | o Short em `prontos\` | |
| `video_pacote` | a cópia ligada em `publicar\pacotes\...` | **Fica vazio** 7 dias depois de o vídeo entrar no ar (o Studio manda o pacote para a Lixeira: `pacote.marcar_pacotes_limpos`). |
| `link` | link do YouTube (quando o Claude devolve) | Pode estar vazio. |
| `oculto` | `true` depois do "Limpar a lista" | A aba nova mostra mesmo assim (como o plano pede). |
| outros | `titulo_en`, `descricao_en`, `playlist`, `pacote`, `enviado_em`, `modo`, `nome_envio`, `pacote_limpo_em`, `erro`, `criado_em`, `atualizado_em` | Não importam para a aba. |

### 2.3 Detalhes do código que mudam o plano (pouco)

1. **Uma pasta de perfil por navegador.** O plano fala em uma pasta `navegador\`. O Chrome e o Edge guardam o login
   cifrado cada um do seu jeito: o login feito num não vale no outro, e abrir o perfil de um no outro pode
   estragar o perfil. **Sugestão:** `redes_sociais\navegador\chrome` e `redes_sociais\navegador\msedge` (o script de
   prova já usa assim). O "Apagar o login do robô" manda a pasta `navegador\` inteira para a Lixeira.
2. **"Publicado" só muda com o Studio aberto.** Quem troca `agendado` por `publicado` é o `fila.conferir()`, que roda
   a cada 4 s com o Studio aberto. Por isso a regra do plano (1B) está certa: liberar pelo **horário**
   (`agora() >= horario`) com o `status` `agendado` **ou** `publicado`, sem esperar o `publicado`.
3. **A tela Tarefa "acha" perguntas.** Se a última linha que o robô escreve termina em `": "` ou `"? "` e nada chega
   por quase 1 segundo, a tela Tarefa acha que é um `input()`, vem para a frente e mostra a caixa de resposta
   (`tela_tarefa._parece_pergunta`). **Regra para a Fase 2:** nenhuma linha do robô pode terminar assim.
   O andamento no formato `[1/2] TikTok: enviando o vídeo... 40%` funciona (a tela lê o `%` e o `[n/total]`).
4. **O nome da tarefa.** `rodar_script("redes_sociais.postar", ...)` aparece como **"Postar"** em "Abertas agora"
   (`tela_tarefa.nome_da_tarefa`). Para aparecer "Postar no TikTok e Reels" e "Conectar conta", é preciso mais um
   gancho pequeno em `interface/tela_tarefa.py` (o dicionário `NOMES`), marcado `# redes sociais (1.12.0)`.
   **Decisão sua:** aceitar "Postar"/"Conectar" (nenhum gancho a mais) ou acrescentar esse gancho.
5. **O "Parar" mata o Chrome do robô na hora** (`taskkill /T /F` em `TelaTarefa.parar`). Isso é bom (nada fica
   rodando escondido), mas: (a) o passo `publicar_clicado` gravado ANTES do clique é o que salva a regra de "nunca
   postar duas vezes" (o plano já prevê); (b) o Chrome grava os cookies no disco de tempos em tempos: depois do
   login, o `conectar` deve **fechar o navegador do jeito normal** (o plano já diz "espera 3 s e fecha"), nunca matar.
6. **Atalhos e rodapé.** `TELAS` (lista da barra lateral), `_ligar_atalhos` (Ctrl+número pela posição na lista) e o
   texto fixo `"F11 tela cheia  ·  Ctrl+1..5 telas"` estão em `janela_principal.py`, como o plano diz. A importação
   das páginas é feita no topo do arquivo: a da página nova precisa ir num `try/except` (importação protegida).
7. **A tecla Delete.** `Studio.tecla_delete` chama `excluir()` de qualquer página que tenha `excluir` **e**
   `selecionados`. O aviso do plano vale: a página nova não pode ter os dois.
8. **`salvar_config` no modo desenvolvedor grava em `app/padrao/config.json`, que vai para o GitHub.** Os ajustes da
   tela Contas (navegador, janela, modo, limite) não são pessoais, então tudo bem; só nunca gravar ali nada da conta.
9. **O link do canal tem um `@`.** Quando o vídeo longo ainda não saiu, a descrição do Short usa o `CANAL_URL`
   (`https://www.youtube.com/` + `@` + nome do canal). Ao escrever esse `@` na legenda, o TikTok e o Instagram podem
   abrir a lista de "marcar pessoa", e um Enter nessa hora **escolhe uma conta**. O script de prova testa isso.

Também confirmado, sem mudança: `comum.rodar`, `gravar_json` (arquivo `.gravando` + troca), `ler_json`,
`notificacao.notificar`, `menus.montar_menu`/`ligar_botao_direito` (o "🐞 Reportar bug" entra sozinho),
`telas.nova_janela`, `limpeza.mandar_para_lixeira`, o `*token*` do `.gitignore`, a linha de conferir módulos e a de
copiar documentos do `montar_app.ps1`, e que o `build.yml` **não precisa mudar** (o job de testes instala o
`requirements-dev.txt`, que já inclui o `app/requirements.txt`: o `patchright` entra lá também, sem abrir navegador).
`relato_bug.sem_dados_pessoais` esconde pasta do usuário, e-mails e chaves, **mas não esconde um `@` de conta**: por
isso a regra do plano de nunca escrever o `@` no `studio.log` é importante.

## 3. Fase 0B: o que foi preparado

### 3.1 A biblioteca `patchright`
| Item | Valor |
|---|---|
| Versão | **1.64.4** (a mais nova no PyPI em 01/12/2026), baseada no Playwright 1.64 |
| Licença | Apache-2.0. Vem com `greenlet` (MIT), `pyee` (MIT) e `typing_extensions` (PSF) |
| Download (Windows) | ~39 MB (o arquivo `.whl`) |
| Instalada | ~108 MB (o `node.exe` que ela usa por dentro tem 90 MB) |
| No instalador do Studio | **~25 MB a mais** (medido comprimindo do mesmo jeito que o instalador comprime, LZMA2) |
| Navegador | **Nenhum download**: `channel="chrome"` usa o Chrome instalado; `channel="msedge"`, o Edge |
| Configuração | a que os autores recomendam: `launch_persistent_context(perfil, channel=..., headless=False, no_viewport=True)`, **sem** `user_agent` e sem cabeçalhos próprios |
| Chrome 136+ | o controle remoto não funciona no perfil **padrão** do Chrome; num perfil separado funciona (é o nosso caso) |

### 3.2 O vídeo de teste
`ffmpeg -f lavfi -i testsrc2=size=1080x1920:rate=30:duration=6 -f lavfi -i sine=frequency=440:duration=6
-c:v libx264 -pix_fmt yuv420p -c:a aac -b:a 128k -shortest -movflags +faststart teste.mp4`
→ 6 s, em pé (1080x1920), H.264 + AAC, ~5 MB. Conferido. No seu PC o script acha sozinho o `ffmpeg.exe` da pasta
`bin\` do modo desenvolvedor.

### 3.3 O script de prova (`prova_redes.py`, fora do repositório)
Um arquivo só, com um passo por comando. Roda com o Python do `.venv` do modo desenvolvedor.

| Comando | O que faz |
|---|---|
| `video` | gera o `teste.mp4` |
| `abrir` | abre o navegador do robô nas páginas de login do TikTok e do Instagram; avisa quando vê cada login; espera você fechar |
| `conferir` | abre de novo e diz se continua logado (pelo **nome** do cookie de sessão; o valor nunca é lido) e se a página de envio abre |
| `normal` | (só se o login não continuar) abre o mesmo perfil num Chrome **normal**, sem robô, para entrar por ali |
| `ensaio tiktok` / `ensaio instagram` | faz o caminho inteiro e **para antes** de Publicar / Compartilhar; deixa a janela aberta para você conferir |
| `... --minimizada` | o mesmo com a janela do robô minimizada (e anota se a página "acha" que está escondida) |
| `escondido <comando>` | roda o comando num processo escondido, igual ao Studio roda as tarefas (`CREATE_NO_WINDOW`) |
| `postar tiktok --de-verdade` | publica o vídeo de teste como **"Só eu"** (se não conseguir pôr "Só eu", não publica) |
| `postar instagram --de-verdade` | publica o vídeo de teste como Reel |
| `resumo` | mostra o resultado para você mandar (sem senha, cookie, `@` ou caminhos com o seu nome) |

O que ele anota em cada passo: qual alternativa de seletor funcionou, quanto tempo levou, os avisos que apareceram
no caminho e como foram fechados, quando apareceu cada sinal de "enviado", se a legenda ficou **igual** (com
acentos, emoji, quebras de linha, o `@` do link e as hashtags) em cada um dos 3 jeitos de escrever (**colar**,
**inserir** e **digitar**), o contador de letras da página (mostra o limite de verdade: 2200? 4000?), as opções de
"Quem pode ver" e, com `--mapear`, um mapa dos botões de cada tela (sem textos de perfil, conta ou `@`).
Segurança: o ensaio tem uma trava no código que impede clicar em Publicar/Compartilhar. Privacidade: prints e
HTML ficam só em `%TEMP%\famosozora_prova\` (podem mostrar a sua conta: não mande); o `resumo` é limpo.

### 3.4 Teste do script em páginas falsas (o que prova e o que NÃO prova)
Para não gastar o seu tempo com erro bobo do script, ele foi rodado (no Linux, com o Chromium 158 e o patchright
1.64.4) contra duas páginas falsas que imitam o caminho: aviso de cookies escondido dentro de um componente (como o
do TikTok), aviso de "verificação automática", aviso de "novos recursos" por cima da legenda, lista de sugestões que
**rouba o Enter** (troca o `@`/`#` por uma sugestão), "Quem pode ver", "Publicar agora?", menu Criar > Publicação,
aviso de "agora os vídeos são reels", recorte, Avançar duas vezes e Compartilhar.

| Teste | Resultado |
|---|---|
| `abrir` + `conferir` (o login continua depois de fechar) | ✓ |
| `ensaio tiktok` (os 3 jeitos de escrever a legenda) | ✓ legenda igual nos 3; ~34 s |
| `ensaio instagram` | ✓ ~42 s |
| `postar tiktok --de-verdade` (falso), com "Só eu" e "Publicar agora?" | ✓ ~18 s |
| `postar instagram --de-verdade` (falso) | ✓ ~31 s |
| `postar` sem digitar POSTAR | ✓ cancelou, nada publicado |
| `escondido ensaio tiktok` | ✓ igual ao normal |
| `--minimizada` | **sem resposta**: a máquina na nuvem não tem gerenciador de janelas (só o Windows responde) |
| privacidade do `resumo` e do `resultado_prova.json` | ✓ sem o `@` falso, sem o valor do cookie, sem caminhos |

O que o teste falso ensinou (já corrigido no script e vale para a Fase 2):
- **Instagram:** só usar o campo de arquivo **depois** que a janela "Criar nova publicação" aparece (o campo
  escondido pode existir antes, e aí o vídeo "some").
- **Aviso por cima da legenda** segura o clique: fechar os avisos e tentar de novo.
- **Fechar avisos** só em janelinhas pequenas (texto curto) e só com botões seguros (Agora não, Entendi,
  Cancelar, Fechar, OK). Nunca Publicar, Descartar ou Excluir.
- **Lista de sugestões aberta + Enter = conta errada marcada.** No jeito "digitar", um espaço antes do Enter fecha
  a lista sem escolher nada. Na página falsa, os jeitos "colar" e "inserir" só abriram a lista no fim do texto (e o
  script fecha com um espaço). Nos sites de verdade, a prova mostra.
- Um cookie **sem validade** some ao fechar o navegador. Os de sessão do TikTok e do Instagram têm validade (semanas),
  então devem ficar; o `conferir` prova isso de verdade.

**Isso NÃO prova nada sobre os sites de verdade.** Os seletores e o comportamento do TikTok e do Instagram só a
parte 2 mostra.

## 4. Fase 0C: a prova no seu PC (falta)

### 4.1 Três jeitos de fazer
1. **Ligar o seu PC a esta conversa (Remote Control).** No app do Claude para computador: Configurações → Claude
   Code → Remote Control, e escolha a pasta do projeto (essa tela pode não ter um jeito de acrescentar pastas; se
   não tiver, use o jeito 2). Depois me avise: eu peço para usar a pasta (aparece um pedido para você aprovar),
   instalo o `patchright` no `.venv`, rodo cada passo daqui e você só faz o login e autoriza os posts.
2. **Uma sessão do Claude Code no próprio PC**, na pasta do projeto (depois de baixar esta branch), pedindo para
   continuar a Fase 0 a partir deste relatório. Salve o `prova_redes.py` fora da pasta do projeto (ex.: Downloads)
   e diga onde está.
3. **Você mesmo**, no PowerShell, seguindo o roteiro abaixo, e me manda o `resumo`.

### 4.2 O roteiro (passo do plano → comando)
Antes, uma vez: `$py = "<pasta do projeto>\.venv\Scripts\python.exe"` e `& $py -m pip install patchright==1.64.4`
(**não** rode `patchright install`). Rode os comandos na pasta onde salvou o `prova_redes.py`.

| Passo do plano | Comando | O que olhar |
|---|---|---|
| 0B vídeo | `& $py prova_redes.py video` | "Vídeo de teste pronto" |
| 1 abrir com o seu Chrome aberto | deixe o seu Chrome normal aberto e rode `& $py prova_redes.py abrir` | a janela do robô abre separada; o seu Chrome continua normal |
| 2 login | na janela do robô: entre no TikTok e no Instagram (QR code do celular, se der); nos avisos de cookies, "Recusar cookies opcionais"; feche a janela | o script escreve "✓ logado" para cada um |
| 3 o login continua? | `& $py prova_redes.py conferir` | "TikTok logado? ok" e "Instagram logado? ok". Se não: `normal`, entrar de novo, fechar, `conferir` |
| 4 e 5 TikTok | `& $py prova_redes.py ensaio tiktok --mapear` | a janela para antes de Publicar: confira o vídeo e a legenda (acentos, emoji, linhas, `#`, o link) e feche |
| 6 Instagram | `& $py prova_redes.py ensaio instagram --mapear` | o mesmo, parando antes de Compartilhar |
| 8 minimizada | `& $py prova_redes.py ensaio tiktok --minimizada` | funcionou? demorou mais? (o resumo mostra) |
| 8 escondido | `& $py prova_redes.py escondido ensaio tiktok` | igual ao normal? (o Studio roda assim) |
| Edge (reserva) | `& $py prova_redes.py abrir --navegador msedge`, depois `ensaio tiktok --navegador msedge` | só se quiser testar o Edge (tem login separado) |
| 7 post de verdade | **só com a sua ordem na hora:** `& $py prova_redes.py postar tiktok --de-verdade` e `... postar instagram --de-verdade` (digite POSTAR) | no celular: o vídeo está lá? a legenda igual? as hashtags viraram link? no TikTok está como "Só eu"? Depois **apague os dois** |
| 9 tempo | (anotado sozinho) | |
| no fim | `& $py prova_redes.py resumo --esconder "seu_arroba"` | copie tudo e me mande |

**Atenção no passo 7, Instagram:** o Instagram **não tem "Só eu" para Reel** numa conta pública: o teste fica
público até você apagar. Dá para escolher na hora: fazer e apagar logo depois, ou fazer só o ensaio no Instagram
(aí a confirmação de "compartilhado" só é vista no primeiro post de verdade, na Fase 5).

**Se aparecer captcha que não acaba, aviso de automação ou conta travada: pare e me conte.** O script não tenta
resolver verificação nenhuma.

## 5. Respostas da Fase 0D até agora

| O plano pergunta | Hoje | Depois da parte 2 |
|---|---|---|
| O que funcionou e o que não funcionou | o script, nas páginas falsas: tudo | nos sites de verdade |
| Chrome ou Edge | Chrome primeiro, Edge de reserva (o plano já diz); cada um com o seu perfil | confirmar se os dois abrem e postam |
| Qual jeito de login mantém a sessão | — | `conferir` (robô) ou `normal` |
| Seletores, janelas no caminho e como fechar | candidatos na seção 6 | os de verdade, com o mapa do `--mapear` |
| Janela minimizada funciona | — | `--minimizada` no Windows |
| Quanto o `patchright` aumenta o instalador | **~25 MB** (instalado: ~108 MB) | — |
| Tempo de cada post | nas páginas falsas: 18 a 42 s (não vale para os sites) | o `resumo` mostra |
| Riscos e ordem sugerida | seções 7 e 8 | revisar |

## 6. Seletores candidatos (ponto de partida para o `seletores.py`)
Tirados de robôs de código aberto (por exemplo o `tiktok-uploader`, licença MIT) e do que costuma ter nesses sites.
**Nenhum foi conferido nos sites de verdade ainda.** O script tenta na ordem e anota qual funcionou.

| Rede | Passo | Alternativas (na ordem) |
|---|---|---|
| TikTok | página de envio | `https://www.tiktok.com/tiktokstudio/upload` |
| TikTok | logado | cookie `sessionid` / `sessionid_ss` / `sid_tt` (só o nome); a página de envio não manda para `/login` |
| TikTok | arquivo | `input[type="file"][accept*="video"]`, `input[type="file"]` (com `set_input_files`, nunca clicar) |
| TikTok | enviado | texto "Enviado"/"Carregado"/"Uploaded"; botão "Substituir"/"Replace"; botão Publicar habilitado; `%` chegou a 100 |
| TikTok | legenda | `[data-e2e="caption_container"] [contenteditable="true"]`, `.public-DraftEditor-content`, `div[contenteditable="true"]` |
| TikTok | sugestões de `#`/`@` | `.mention-list-popover`, `[class*="mention-list"]`, `[role="listbox"]` |
| TikTok | quem pode ver | texto "Quem pode ver/assistir" / "Who can watch" + a caixa de escolher mais perto; opções "Todos"/"Everyone", "Só eu"/"Only you" |
| TikTok | publicar | `button[data-e2e="post_video_button"]`, botão "Publicar"/"Post" |
| TikTok | depois do clique | janela "Publicar agora?"/"Post now" (quando a verificação do vídeo ainda não acabou) |
| TikTok | publicado | texto "Seu vídeo foi publicado"/"Your video has been uploaded"; a página vai para `/tiktokstudio/content` |
| Instagram | logado | cookie `sessionid` (só o nome) |
| Instagram | criar | `svg[aria-label="Nova publicação"]`/`"New post"`, link/botão "Criar"/"Create"; às vezes um menu "Publicação"/"Post" |
| Instagram | janela de criar | texto "Criar nova publicação"/"Create new post"/"Selecionar do computador" |
| Instagram | arquivo | `[role="dialog"]:visible input[type="file"]`, depois `input[type="file"]` |
| Instagram | aviso de reels | texto "...agora são compartilhados como reels" + botão "OK" |
| Instagram | recorte | `svg[aria-label="Selecionar corte"]`/`"Select crop"` → "Original" |
| Instagram | avançar | botão "Avançar"/"Next" (duas vezes) |
| Instagram | legenda | `div[aria-label="Escreva uma legenda..."]`/`"Write a caption..."`, `[role="dialog"] div[contenteditable="true"]` |
| Instagram | compartilhar | botão "Compartilhar"/"Share" |
| Instagram | publicado | texto "Seu reel foi compartilhado"/"Your reel has been shared"; fechar com `svg[aria-label="Fechar"]` |
| As duas | avisos | cookies: "Recusar cookies opcionais"/"Decline optional cookies"; Instagram: "Agora não"/"Not now" (notificações, salvar login) |

## 7. Riscos
| Risco | Tamanho | O que diminui |
|---|---|---|
| Ir contra as regras do TikTok/Instagram sobre automação (conta limitada) | médio | 1 post por dia, limite por dia, você sempre clica, login sempre seu, nunca driblar verificação, o aviso fixo na tela Contas |
| O site muda e um seletor quebra | alto (vai acontecer um dia) | `seletores.py` com alternativas PT/EN, print + HTML de cada erro, "Reportar bug", o modo assistido como reserva |
| O login vence (~30 dias) | certo | "Entrar de novo" e o aviso no canto |
| Envio falha depois de muitos posts seguidos | baixo com 1 por dia | `redes_sociais_maximo_por_dia` |
| A janela do robô aparecer na live | depende do OBS | testar `--minimizada`; se não der, avisar para não postar durante a live (ou capturar só a janela do jogo) |
| O `@` do link do canal marcar uma conta | médio | escolher na prova o jeito de escrever que não abre a lista; ler a legenda de volta antes de publicar |
| Link na legenda: no TikTok e no Instagram ele **não é clicável** | certo | fica como o plano pede (o mesmo texto do YouTube); se quiser, dá para trocar depois por "link no perfil" |
| O `patchright` ou o Chrome atualizar e quebrar o robô | baixo/médio | versão travada no `requirements.txt`; Edge de reserva; os testes da Fase 5 |
| Post de teste do Instagram fica público até apagar | certo, curto | apagar logo, ou só ensaio no Instagram (seção 4.2) |
| O TikTok ou o Instagram pedir verificação no meio | médio | o robô espera até 3 min e você resolve na janela; nunca tenta resolver sozinho |

## 8. Ordem sugerida
1. **Parte 2 desta fase** (seção 4) e você aprovar o relatório completo.
2. Fase 1 (base sem navegador) e Fase 5 rápida junto (estado, lista, legenda e as regras de nunca postar duas
   vezes são as partes mais importantes e dá para testar tudo sem navegador).
3. Fase 2 (robô) com os seletores da prova.
4. Fase 3 (aba) e Fase 4 (ganchos, build, documentos).
5. Fase 5 completa (inclusive a manual com você) e Fase 6.

## 9. Onde está o trabalho
Esta parte foi feita numa máquina **na nuvem** (não no seu PC). Lá o trabalho fica numa branch com nome automático
(`ccr-...`), que faz o papel da `v1.12.0` do plano: separada da `main`, então nada é lançado. Para trazer para o PC:
no GitHub Desktop, "Fetch origin" e escolha essa branch em "Current branch".
