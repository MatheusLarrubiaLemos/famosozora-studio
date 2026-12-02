# Reels e TikTok (passo a passo)

Desde a **1.12.0**, o Studio posta o Short do dia no **TikTok** e no **Instagram (Reels)** com **um clique**, com o
**mesmo título e a mesma descrição** do YouTube. Quem posta é o **robô do Studio**: um navegador (Chrome ou Edge) com
um perfil só dele, onde você entra nas duas contas uma vez. Não usa o seu Chrome do dia a dia nem o Claude.

> **Primeira versão.** Os botões dos sites foram montados sem um teste com as contas do canal. Se algum passo não
> funcionar, o Studio para **antes de publicar**, guarda um print do erro e avisa. Use o **🐞 Reportar bug** (botão
> direito) e o conserto normalmente é só no arquivo `app/redes_sociais/seletores.py`.

---

## 1. Conectar as contas (uma vez por PC)

1. Barra lateral → **Reels e TikTok** (`Ctrl+5`) → **⚙ Contas**.
2. No bloco do **TikTok**, clique em **Conectar / Entrar de novo**. Abre a janela do robô na página de login.
3. Entre na conta (pode usar o **QR code do celular**). Nos avisos de cookies, pode escolher **Recusar cookies
   opcionais**. Quando o login der certo, a janela fecha sozinha e aparece **✓ conectado**.
4. Faça o mesmo no bloco do **Instagram**.
5. (Opcional) **Testar sem postar**: o robô faz o caminho inteiro com um vídeo de teste e **para antes de
   publicar**. Bom para ver se está tudo certo antes do primeiro post de verdade.

O login é **por PC** (mesa e notebook: conecte nos dois). Ele vence depois de umas semanas: o Studio avisa
"Entre de novo no TikTok" e é só clicar em **Conectar / Entrar de novo**.

O Studio **nunca vê nem guarda a sua senha**. Ele só confere se o login existe (pelo nome do cookie de sessão).

## 2. Postar

- No dia em que um Short sai no YouTube (12:00, pela fila da tela Publicação), ele aparece na aba **Reels e TikTok**
  e um aviso aparece no canto: **"🎬 Liberado para TikTok e Reels"**.
- Clique em **▶ Postar "…" no TikTok e Reels**. Com um Short só liberado, o botão já mira nele: **um clique**.
- Com vários: selecione os que quer (Ctrl/Shift + clique). O robô posta um depois do outro, com 1 a 3 minutos de
  intervalo.
- O andamento aparece em **Abertas agora** (à esquerda), como as outras tarefas. No fim, um aviso no canto diz se deu
  certo.
- Antes do horário do YouTube o Short aparece como **"libera às 12:00"** (para não sair no TikTok antes do YouTube).

## 3. O que cada situação quer dizer

| Na coluna TikTok / Reels | Quer dizer | O que fazer |
|---|---|---|
| `—` | ainda não postou | Postar |
| `⏳ postando...` | o robô está nele agora | esperar |
| `✓ postado` | deu certo (tem o print do post) | nada |
| `⚠ erro` | deu errado **antes** de publicar: **nada foi publicado** | ver o erro embaixo da lista e postar de novo |
| `? conferir` | o robô clicou em Publicar mas **não viu a confirmação**: **pode estar no ar** | olhar no celular e escolher no botão direito: **"Já está no …"** ou **"Não está no …: postar de novo"** |
| `entrar de novo` | o login venceu | ⚙ Contas → Conectar / Entrar de novo |
| `pulado` | você escolheu não postar nessa rede | botão direito → Voltar a postar |

**Nunca posta duas vezes:** o robô anota que vai clicar em Publicar **antes** de clicar. Se algo der errado depois
desse clique (internet caiu, você apertou "Parar", o PC desligou), o Studio marca **? conferir** e espera a sua
decisão. Ele só tenta de novo sozinho quando o erro foi **antes** do clique.

## 4. Botão direito num Short

▶ Postar no TikTok e Reels · Postar só no TikTok · Postar só no Reels · 👁 Ver a legenda que vai (com a contagem) ·
✎ Mudar a legenda (só TikTok e Reels; o YouTube não muda) · ↺ Voltar para a legenda do YouTube · 🔗 Abrir no YouTube ·
▶ Assistir o vídeo · 📁 Mostrar o vídeo na pasta · 🖼 Ver o print do post / do erro · ✓ Já está no TikTok / no Reels ·
↻ Não está lá: postar de novo · ⤫ Não postar no TikTok / no Reels · ⤫ Esconder este Short · Mostrar os escondidos.

## 5. A legenda

- É o **título + a descrição** aprovados na revisão do YouTube (com o link já trocado). As **tags** do YouTube não
  entram (elas não são hashtags). As hashtags que estão na descrição continuam.
- Limite: **2200 caracteres** (emoji conta 2). O Instagram aceita até **30 hashtags**. Se passar, o Studio tira linhas
  da descrição de baixo para cima (a linha das hashtags fica) e avisa.
- Antes de publicar, o robô **lê a legenda de volta** e compara. Se não ficou igual, **não publica** (vira `⚠ erro`).
- O link na legenda **não é clicável** no TikTok nem no Instagram (é assim nos dois apps).

## 6. Ajustes (⚙ Contas ou `config.json`)

| Ajuste | O que faz | Padrão |
|---|---|---|
| `redes_sociais_ativo` | `false` = a aba some e nada do robô roda | `true` |
| `redes_sociais_redes` | onde o botão posta | `["tiktok", "instagram"]` |
| `redes_sociais_navegador` | `auto` (Chrome se tiver, senão Edge), `chrome` ou `msedge` | `auto` |
| `redes_sociais_janela` | `minimizada` = a janela do robô fica minimizada (para não aparecer na live) | `normal` |
| `redes_sociais_modo` | `assistido` = o robô preenche tudo e **você** clica em Publicar | `automatico` |
| `redes_sociais_maximo_por_dia` | máximo de posts por dia em cada rede (mais que isso parece spam) | `3` |
| `redes_sociais_tentativas` | quantas vezes tenta de novo quando o erro foi antes de publicar | `2` |
| `redes_sociais_dias_na_lista` | quantos dias para trás a lista mostra (o botão "Mostrar mais antigos" mostra todos) | `7` |
| `redes_sociais_liberar_antes` | `true` = pode postar antes do horário do YouTube | `false` |

**Modo assistido:** se o robô estiver errando no último passo, ou se você quiser conferir cada post, escolha
**Assistido** em ⚙ Contas. O robô faz tudo e para na tela final; você clica em Publicar/Compartilhar e fecha a
janela. O Short fica `? conferir` para você confirmar no botão direito.

**Durante a live:** a janela do robô pode aparecer na tela (e na transmissão, se o OBS captura a tela inteira).
Escolha **Janela do robô: Minimizada** em ⚙ Contas, ou poste depois da live.

## 7. Erros comuns

| Problema | O que fazer |
|---|---|
| "O login do TikTok venceu" / `entrar de novo` | ⚙ Contas → Conectar / Entrar de novo. |
| "Resolva a verificação na janela do robô" | Apareceu um captcha ou "confirme que é você". Resolva na janela do robô: ele espera 3 minutos. O robô **nunca** tenta resolver sozinho. |
| "não achei o botão …" / "o site pode ter mudado" | O TikTok ou o Instagram mudou o site. Botão direito → **🐞 Reportar bug**. Enquanto isso, use o modo **assistido** ou poste à mão. O print do erro fica em `%LOCALAPPDATA%\FamosoZora Studio\redes_sociais\erros` (só no seu PC: **não mande**, pode mostrar a sua conta). |
| "A janela do robô já está aberta" | Feche a janela do robô (a do Conectar, por exemplo) e tente de novo. |
| "Hoje já foram 3" | É o limite do dia (para não parecer spam). Poste amanhã ou mude o limite em ⚙ Contas. |
| "Falta a parte do robô" | O app está sem a biblioteca do robô. Atualize o Studio (instalador novo). |

## 8. Riscos (leia uma vez)

O robô usa os sites do TikTok e do Instagram como você usaria. **Isso pode ir contra as regras deles sobre
automação.** Com 1 post por dia, você sempre clicando e o login sempre seu, o risco é baixo, **mas não é zero**
(o pior caso é a rede limitar a conta). O Studio nunca dribla verificação, nunca posta sozinho sem o seu clique e
respeita o limite do dia.

## 9. Como desligar e como remover

**Desligar (fácil, volta quando quiser):** em *Configurações → Configurações avançadas (config.json)*, ponha
`"redes_sociais_ativo": false` e abra o Studio de novo. A aba some e nada do robô roda.

**Remover de vez (no código):**
1. Apague a pasta `app/redes_sociais/` e o arquivo `app/interface/pagina_redes_sociais.py`.
2. Procure `redes sociais (1.12.0)` no código e desfaça cada linha marcada:
   `app/interface/janela_principal.py` (importação, `TELA_REDES`, `telas_da_barra`, `_montar_aba_redes`, rodapé dos
   atalhos), `app/interface/tela_tarefa.py` (nomes das tarefas), `app/nucleo/comum.py` (os ajustes `redes_sociais_*`),
   `app/requirements.txt` (`patchright`), `build/montar_app.ps1` (a pasta, o teste dos módulos e este documento) e
   `testes/test_telas.py` (a aba no teste botão por botão e os 2 testes do fim). Apague também `testes/test_1_12_0.py`.
3. Tire este arquivo e as seções "Reels e TikTok" do `COMO USAR.md`, do `PUBLICAR.md`, do `README.md` e do
   `CLAUDE.md`.
4. No PC: apague a pasta `%LOCALAPPDATA%\FamosoZora Studio\redes_sociais` (login do robô, prints) e, se quiser, o
   arquivo `redes_sociais.json` em `<pasta de trabalho>\configuracoes`.

**Bom saber:** "Tirar da fila" na tela Publicação apaga o Short da fila do YouTube, e ele some desta aba também.
