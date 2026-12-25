# FamosoZora Studio — Como usar

Tudo para transformar a live em Shorts estilo **trailer**, editar o **vídeo longo** como um episódio de programa de TV e **publicar no YouTube**, num painel só.

```
Shorts:         1 Transcrever ─► 2 Gerar cortes com o Claude ─► 3 Gerar Shorts ─► 4 Revisar ─► 5 Publicar
Vários vídeos:  marque os vídeos ─► Gerar Shorts dos selecionados ─► Preparar lote ─► Começar ─► Revisar
Vídeos longos:  1 Juntar as partes ─► 2 Transcrever ─► 3 Editar (Analisar a live + revisar em até 4x) ─► Gerar episódio ─► 4 Publicar
```

Os vídeos originais **nunca são alterados**: o Studio só lê os vídeos e cria arquivos novos. E **nada é publicado** sem você revisar e clicar em **Confirmar**.

---

## 1. Primeira vez (instalação)

1. No GitHub, abra **Releases** e baixe o `FamosoZora-Studio-Setup-X.Y.Z.exe` mais novo.
2. Abra o arquivo. Se o Windows avisar que protegeu o computador, clique em **Mais informações → Executar assim mesmo**.
3. Abra o **FamosoZora Studio** pelo atalho da Área de Trabalho.
4. Na primeira vez, ele pergunta qual vai ser a **pasta de trabalho**, onde ficam os vídeos e os projetos em produção:
   - **SIM** = `Documentos\FamosoZora`;
   - **NÃO** = escolher outra pasta.
5. Se o PC tiver placa NVIDIA, ele oferece ativar a aceleração. Vale a pena: a transcrição fica muito mais rápida.
6. Para publicar e para pedir cortes com um clique, veja **`PUBLICAR.md`** (Configurações → Ajuda → Guia: PUBLICAR no YouTube): o Studio usa o **Claude Code** e o **Claude in Chrome** do seu PC (ou o Cowork).

> A pasta de trabalho é **descartável**: depois de publicar, dá para excluir o que pesa (seção 6). As suas configurações (vocabulário, correções, marcação da câmera, músicas) **não** ficam nela.

---

## 2. A janela do Studio

- Abre **sempre maximizada**, no monitor onde estava da última vez. **F11** = tela cheia sem bordas; **Esc** sai da tela cheia.
- **Barra lateral** (à esquerda): **Início · Canal · Shorts · Vídeos longos · Publicação · Reels e TikTok · Configurações** (a tela **Canal** é da 1.24.0: veja a seção 20). Atalhos: `Ctrl+1` a `Ctrl+6` (**Reels e TikTok = `Ctrl+5`**, Configurações = `Ctrl+6`; desde a 1.12.0). Sem a aba Reels e TikTok (desligada), Configurações volta a ser `Ctrl+5`.
- **Início (desde a 1.13.0):** em cima, o que dá para **continuar** (versão nova do Studio, lote de Shorts parado, episódio pela metade), cada um com o seu botão; depois **Rodando agora** (o que está trabalhando, com a % e quanto falta); a faixa dos **próximos 7 dias** com a miniatura e a hora de cada Short (dia sem Short aparece vazio, com borda tracejada; clicar abre a Publicação) e, embaixo, os cartões do que está pendente (vídeos para transcrever, Shorts para fazer e revisar, vídeos longos em andamento). Clique num item para ir direto para ele.
- **Tela da tarefa (desde a 1.13.0):** transcrever, gerar os Shorts, gerar o episódio, juntar vídeos... rodam escondidos e aparecem em **Abertas agora**. A tela mostra em letra grande o que está fazendo ("Transcrevendo — parte 2 de 3"), a %, a barra e quanto falta. O texto do programa fica recolhido em **Ver detalhes ▸** (abre sozinho quando dá erro). No fim: ✓ verde e os botões do que fazer depois (Revisar os Shorts, Assistir o episódio, Abrir a pasta...), ou ✗ vermelho com a frase do erro e **Reportar bug**. A tarefa que deu certo sai sozinha de "Abertas agora" depois de 10 minutos.
- **🔔 Avisos (desde a 1.13.0):** embaixo de "Abertas agora", com quantos avisos novos (vermelho se algum for erro). Clique para ver os últimos 30 avisos, com a hora. A lista some quando o Studio fecha.
- **Arrastar e soltar:** arraste um ou vários vídeos para a janela. Cada um vira um projeto e o Studio já começa a transcrever. Ou use **+ Adicionar vídeo** no Início.
- **Menu da esquerda:** o botão **☰** (ou `Ctrl+B`) fecha e abre a barra lateral. Fechada, fica só a coluna dos símbolos e a tela ganha o espaço; o Studio lembra como você deixou.
- **Telas Shorts e Vídeos longos:** à esquerda, a lista dos projetos (com a coluna **Situação**: o que falta fazer). À direita, o projeto selecionado: os números de verdade (Shorts: "2 gerados · 1 revisado · 1 agendado" e o próximo dia no ar; vídeo longo: a duração antes → depois, quantas sugestões de corte você já revisou, se o outro foi encontrado e quando o episódio foi gerado ou agendado), a **trilha de etapas** (✓ verde = feito, ● branco = a de agora, ○ cinza = falta; clicar numa feita faz ela de novo) e **um botão claro**: o próximo passo. Duplo clique no projeto faz o mesmo. O resto fica no botão direito.
- **Avisos discretos** aparecem no canto de baixo ("Agendado: ... qua 18/11 às 12:00") e somem sozinhos.
- **Configurações:** pasta de trabalho, legenda e Shorts (pessoas e cores, máximo de Shorts, vocabulário, correções, marcar câmera, `config.json`), músicas e efeitos, **Claude** (como publicar), atualizações e ajuda.

### Botão direito e atalhos (em todo o Studio)

| Onde | Botão direito | Atalhos |
|---|---|---|
| Projeto (Shorts / Vídeos longos) | os passos do projeto, abrir pasta, **Excluir...** | `Delete` exclui; `Enter` faz o próximo passo; `Ctrl`/`Shift` + clique seleciona vários |
| Linha da legenda (editor) | ▶ Ouvir · Assistir · ✏ Editar texto · Editar tempo › · 🗣 Trocar quem fala › · 🔇 Censurar palavra › · Sempre censurar › · ➕ Inserir linha · 🗑 Excluir linha · Desfazer | duplo clique edita; `F2`/`Enter` editar; `Espaço` tocar/parar; `Delete` excluir linha; `Ctrl+S` salvar; `Ctrl+Z` desfazer |
| Música / efeito (editor, aba Áudio) | Ouvir · Trocar · Volume · Tempo · Excluir | duplo clique no efeito toca; `Delete` exclui |
| Short da lista (editor) | Abrir · Renderizar de novo · Publicar · Abrir pasta · Voltar ao original · Excluir | duplo clique assiste |
| Trecho do vídeo longo (revisão) | Ouvir o trecho que sai · Ouvir a emenda · Manter · Remover | `Espaço` manter/remover; duplo clique ouve |
| Item da fila (Publicação) | Abrir no YouTube · Abrir o pacote · Copiar pedido · Mandar de novo · Marcar como agendado/publicado · Tirar da fila | duplo clique abre o link; `Delete` tira da fila |
| Short da lista (Reels e TikTok) | Postar no TikTok e Reels / só num · Ver / mudar a legenda · Abrir no YouTube · Ver o print · Já está lá · Postar de novo · Não postar numa rede · Esconder | duplo clique mostra a legenda |
| Janela principal | — | `F11` tela cheia · `Esc` sai · `Ctrl+1..6` telas |

---

## 3. Shorts

### Antes da live — gravar do jeito que ajuda o Studio (1.21.0)
- Com a **sua voz numa faixa separada** e um **atalho para marcar os momentos na hora**, o Studio acha muito melhor as risadas, os gritos e as partes boas. O passo a passo do OBS está em *Configurações → Guia: gravar no OBS* (arquivo `GRAVAR NO OBS.md`). Leva uns 10 minutos, uma vez só, e não é obrigatório.

### Passo 1 — Transcrever vídeo novo
- Arraste o vídeo para a janela, ou clique em **+ Adicionar live** (no alto das abas e do Início) e escolha o vídeo. Para escolher **vários**: segure `Ctrl` e clique em cada um, ou clique no primeiro, segure `Shift` e clique no último (ou `Ctrl` + `A` para todos da pasta). Eles são transcritos um depois do outro.
- Uma janela preta mostra o progresso. Com placa de vídeo, 3h de vídeo levam uns 10 a 20 minutos.
- Isso gera, na pasta do vídeo dentro de `shorts`:
  - `legenda_video_completo.srt`: legenda do vídeo longo. Dá pra importar no CapCut.
  - `transcricao_para_claude.txt`: o texto que o Claude lê pra escolher os cortes.

> Se o vídeo estiver em partes, junte antes, na tela **Vídeos longos** (passo 1).

### Passo 2 — Gerar cortes com o Claude
- Selecione o vídeo e clique no botão claro (ou na etapa **Cortes** da trilha, ou botão direito → Gerar cortes com o Claude).
- O Studio ouve a live (risadas, gritos), manda a transcrição e as diretrizes do canal para o **Claude Code** do seu PC e recebe os cortes **sozinho**, sem copiar e colar. O andamento aparece em **Rodando agora**, com **Parar**.
  - São passos separados: achar os trechos, dar a nota, um **juiz** que compara os melhores sem saber das notas e, só para os aprovados, o título e a legenda.
  - Parou no meio (internet, limite do Claude)? Peça de novo: ele continua de onde parou.
  - Live muito longa: o Studio divide em partes e junta as respostas.
  - Erro de rede: tenta de novo sozinho até 3 vezes. Resposta quebrada: pede de novo uma vez. Se não der, avisa e não muda nada.
  - **O login do Claude venceu:** o Studio para na hora e avisa. Clique em **Entrar na conta do Claude** (no aviso ou em **Configurações > Claude**), autorize no navegador e confira em **Ver se o Claude está logado**. Depois é só pedir outra vez; para a análise da live, use **Vídeos longos > Analisar de novo** (o que já estava pronto é reaproveitado).
  - Já tinha cortes? O Studio pergunta antes. Os Shorts que você já gerou, editou ou agendou ficam no número deles; os outros dão lugar aos novos, e a lista de antes vai para `cortes_anterior.json`.
  - **Sem o Claude Code instalado:** o botão copia o pedido (jeito antigo). Cole (**Ctrl+V**) na conversa com o Claude e envie; ele salva o `cortes.json` na pasta. Esse jeito também está no botão direito: **Copiar pedido de cortes**.
- O Claude escolhe **só os momentos que valem a pena** (chamativos e/ou engraçados). **Não tem número fixo:** pode vir 0, 3 ou 15 cortes. **A régua não baixa para preencher o dia:** se nada chegar a 65 de 100, a lista mostra "Nenhum trecho passou na nota" e o melhor é usar um Short que já está pronto.
- **Ver os trechos e as notas** (em *Mais ações*, desde a 1.22.0): todos os trechos avaliados, inclusive os que ficaram de fora. Você assiste cada um, vê a nota aberta nos cinco critérios, a frase que prova a graça, o motivo e a opinião do juiz.
  - **Trocar o Short por este** ou **Fazer um Short com este**: a escolha final é sua, mesmo que a nota seja baixa. O título e a legenda são escritos na hora, se faltarem, e o vídeo já é gerado. Short agendado ou publicado não dá para trocar.
  - **Dar nota às sugestões da série:** os Shorts que os *Melhores momentos* sugeriram passam pela mesma nota antes de virar Short.
- Para pôr um teto: *Configurações → Máximo de Shorts por vídeo...* (vazio = sem limite). É só um teto: se o Claude mandar mais, o Studio gera os de nota mais alta.
- Cada corte vem com:
  - **Clima** (engraçado, épico, tenso, emocionante, calmo ou caótico): escolhe a música (seção 10).
  - **Motivo** (por que o trecho prende) e **nota** de 0 a 100: aparecem na revisão, e a lista fica ordenada pela nota.
  - **Sons** (opcional): efeitos sonoros e troca de música sugeridos pelo Claude (seção 10).
  - **Abertura** (só quando ajuda): 1 a 2,5 segundos que mostram a tensão e param **antes** da virada, para não entregar a piada.
  - **Legenda corrigida:** nomes, gírias e palavras que o Whisper errou.
  - **Textos do YouTube:** título (até 100 caracteres), descrição e tags.

### Passo 3 — Gerar Shorts
- Clique no botão claro **Gerar os Shorts** (ou na etapa **Shorts gerados** da trilha).
- Se o vídeo já tiver Shorts, ele pergunta:
  - **SIM:** refaz todos. Os atuais vão para a **Lixeira** (dá para restaurar), nada é apagado de vez.
  - **NÃO:** gera só os que faltam.
- Os Shorts ficam em `shorts\<nome do vídeo>\prontos`.

### Gerar Shorts de vários vídeos de uma vez

Em vez de fazer os passos 1, 2 e 3 um vídeo por vez, dá para mandar o Studio fazer tudo sozinho para vários vídeos,
um depois do outro, enquanto você faz outra coisa.

**1. Marque os vídeos na lista da tela Shorts**
- Clique na **caixinha ☐** de cada vídeo que você quer (ela vira ☑). Clicar de novo desmarca.
- Ou segure **`Ctrl`** e clique nos vídeos, um por um.
- Ou clique no primeiro, segure **`Shift`** e clique no último: marca todos do meio.
- **Selecionar todos** e **Limpar seleção** ficam em cima da lista. O contador mostra quantos estão marcados.
- A coluna **Etapa** mostra onde cada vídeo está: *não transcrito · transcrito · com cortes · com Shorts*.

**2. Clique no botão claro "Gerar Shorts dos selecionados"**
Ele aparece quando 2 ou mais vídeos estão marcados. Abre a janela **Preparar lote**.

**3. Confira a janela Preparar lote**
- **O que vai ser feito** em cada vídeo: só o que falta (ex.: um vídeo novo vai *transcrever → cortes com o Claude →
  gerar Shorts*; um que já tem cortes vai só *gerar Shorts*).
- **Ordem:** arraste o vídeo para cima ou para baixo, ou use **▲ Subir** e **▼ Descer**.
- **Vídeo que já tem Shorts:** começa como **Pular**. Para refazer, selecione e clique em **Gerar este de novo** (ou
  clique na coluna "Já tem Shorts?"). Marque **aplicar a todos** para valer para todos de uma vez. Os Shorts antigos
  vão para a **Lixeira**.
- **Área da câmera:** todos usam a área padrão. Se ela ainda não foi marcada, clique em **Marcar agora**.
- No **notebook** (sem placa NVIDIA) aparece o aviso de que vai demorar mais. É normal.
- Se o **Claude Code** não for encontrado, o botão Começar fica desligado e a janela explica o que fazer.

**4. Clique em Começar**
Depois disso o lote **não pergunta mais nada**. Pode continuar usando o Studio ou fechar a tela do lote (ele continua;
para ver de novo, clique no botão claro **Ver o lote em andamento** da tela Shorts).

O lote trabalha em **duas linhas ao mesmo tempo**: enquanto um vídeo gera os Shorts, o próximo já está sendo
transcrito ou com o Claude escolhendo os cortes. Por isso pode aparecer um vídeo "renderizando" e outro "cortando"
juntos. É normal.

Na tela do lote:
- cada vídeo mostra a etapa: ⏳ na fila · 🎙 transcrevendo · ✂ cortando · 🎬 renderizando · ✅ pronto · ❌ erro;
- a barra mostra quanto falta e o tempo estimado;
- **Pausar:** termina a etapa que está rodando e espera. **Continuar** volta;
- **Cancelar:** pergunta antes, para na hora e não deixa arquivo quebrado. Os Shorts que já ficaram prontos continuam.

Se um vídeo der **erro**, o lote pula para o próximo. No fim, selecione o vídeo com ❌, leia o erro embaixo da lista e
clique em **Tentar de novo só este**.

Se você **fechar o Studio** (ou o PC desligar) no meio, ao abrir de novo ele pergunta **"Continuar o lote de onde
parou?"**. O que já estava pronto não é refeito.

**5. No fim: revise**
Aparece o resumo (quantos Shorts de cada vídeo, quanto tempo levou, quais deram erro) e uma notificação no canto.
**Nada é publicado sozinho.** Selecione um vídeo e clique em **✏ Revisar** para abrir o editor de Shorts dele, e
depois publique como sempre (passo 5).

### Passo 4 — Revisar os Shorts
Clique em **Revisar os Shorts** (botão claro ou etapa "Revisados" da trilha). À esquerda ficam os Shorts do projeto (os de nota mais alta em cima), cada um com a situação: **✎** editado, **⟳** mudou depois de gerar (renderize de novo), **📅** o dia em que está agendado. Ao escolher um, o topo mostra o nome e a duração (pare o mouse em cima, por uns 3 s, para ver a nota, o clima e por que o trecho prende — todo texto **sublinhado** do Studio tem um balão assim), e embaixo há **três abas**: **Legenda**, **Falantes** e **Áudio e edição**. Embaixo de tudo ficam só três botões: **Salvar** (`Ctrl+S`), **Renderizar** e **Publicar** (o botão claro). O resto está no **botão direito** e nos atalhos.

**Aba Legenda:** a legenda em linhas, com início, fim, quem fala e o texto.

- **Legenda ao vivo:** clique numa fala (na lista ou na faixa LEGENDA da timeline) e o vídeo vai até ela, já mostrando a legenda. Digite na caixa **Editar a fala** (ou na lista, com duplo clique) e a legenda muda **no vídeo na hora**, antes do Enter. Ex.: "senhora" → "sem hora". Enter confirma e passa para a próxima; trocar de fala também guarda o que você digitou (`Ctrl+Z` desfaz).
- **Corrigir o texto:** **duplo clique** na linha (ou `F2`), mude e aperte **Enter**. **Esc** cancela.
  - Com o mesmo número de palavras, cada palavra continua no seu tempo.
  - Com mais ou menos palavras, o tempo da linha é repartido entre elas.
- **Corrigir o tempo:** duplo clique no **Início** ou no **Fim** (ex.: `12:03.5`). O Studio não deixa invadir a linha de cima nem a de baixo.
- **Botão direito na linha:** ▶ Ouvir este trecho (toca o áudio dentro do Studio; `Espaço` toca e para) · Assistir este trecho (vídeo) · Editar texto · Editar tempo · **Trocar quem fala** (lista de pessoas ou "+ nova pessoa...") · **Censurar palavra** (as palavras da linha) · Sempre censurar (pôr na lista) · **Inserir linha abaixo** · **Excluir linha** (`Delete`) · Desfazer (`Ctrl+Z`).
- **Amarelo:** palavras que o Claude marcou como incertas. Confira essas primeiro.
- **Sublinhado / texto amarelo:** possível erro de português. Os nomes do vocabulário do canal não contam. O corretor só aponta: gíria como "véi" também aparece, e tudo bem.
- A caixa embaixo da lista mostra a linha selecionada na **cor da pessoa** (a cor da legenda no vídeo).
- **Renderizar:** refaz apenas esse Short com a sua revisão (salva antes). Não refaz a transcrição nem chama o Claude.
- Ao salvar, o Studio mostra as palavras que você trocou e pergunta se quer gravar no `correcoes.txt`, para o erro não se repetir nos próximos vídeos.

> A legenda original nunca se perde: ficam `legendas\NN_original.json` (como saiu) e `legendas\NN_editada.json` (a sua revisão) na pasta do vídeo. **Botão direito no Short → Voltar ao original** descarta a revisão.

**Botão direito no Short da lista:** Abrir (assistir) · Renderizar de novo · Publicar · Abrir pasta · Voltar ao original · **Excluir este Short** (vai para a Lixeira, sai da lista de publicação e o corte não é gerado de novo).

**Aba Falantes (nome e cor de quem fala).** Regra: fala sem dono = **FamosoZora, em branco**.
- Cada voz que o detector achou no Short aparece numa linha: **▶ ouvir** toca uma amostra da voz; ao lado, escolha a pessoa (ou "+ nova pessoa...") e clique em **cor** para mudar a cor dela.
- **"Mostrar nome de quem fala no vídeo"** (desligado por padrão): põe o nome pequeno, na cor da pessoa, acima da legenda, só quando quem fala não é o FamosoZora.
- Se aparecer "⚠ cor escura: difícil de ler", escolha uma cor mais clara (a legenda tem borda preta).
- As vozes são ligadas **Short por Short**: o detector analisa cada corte separado, então a "Voz 1" de um Short pode ser outra pessoa no seguinte.

**Cadastro de pessoas** (*Configurações → Pessoas e cores da legenda*, ou o botão **Pessoas e cores...** na aba Falantes): vale para todos os projetos. Dá para criar, renomear, mudar a cor, **Tornar padrão** (quem fica com as falas sem dono) e excluir. A pessoa padrão não pode ser excluída; as falas de quem você excluir voltam para ela. Renomear também troca o nome nos projetos.

**Aba Áudio e edição (música e efeitos deste Short).**
- **Música ligada / Efeitos ligados:** interruptores para comparar rápido com e sem.
- **Música tema:** botão direito no nome da música (ou **Opções da música ▾**): ▶ Ouvir · 🔄 Trocar... · 🎲 Sortear outra do clima · 🔊 Volume · 🗑 Excluir (Short sem música). O volume também tem a barra. Botão direito na linha da troca: "Tirar a troca de música".
- **Efeitos sonoros:** um por linha, com tempo, categoria, arquivo, volume e o motivo do Claude. Botão direito num efeito: ▶ Ouvir sozinho · ▶ Ouvir o trecho com o efeito (uns 5 s com a fala, a música e o efeito) · Trocar arquivo · Volume · Mudar o tempo · Excluir. **+ Adicionar efeito** põe um efeito no tempo da linha selecionada na aba Legenda.
- Efeito em **vermelho** = está em cima de uma fala e pode cobrir a voz.
- **Restaurar sugestão do Claude:** volta a música e os efeitos ao que o Claude sugeriu.

> O que você muda (sons e montagem) fica em `edicao_shorts\NN_edicao.json`, separado da sugestão do Claude (`NN_sugestao.json`), e as vozes ligadas ficam em `falantes.json`.

**Censura (por Short; desligada por padrão).** As diretrizes do canal permitem palavrão, então nada é censurado sozinho.
- **Botão direito na linha → Censurar palavra ›** e escolha a palavra (✓ = já censurada; clicar de novo tira). Ou botão direito em cima da palavra, na caixa da linha. Ela vira `p***` só neste Short.
- **"Censurar as palavras da lista (censura.txt) neste Short":** marque para censurar, neste Short, tudo o que está na lista.
- **Sempre censurar (pôr na lista):** grava a palavra no `censura.txt`.
- **No áudio:** por padrão só a legenda muda. Para calar a palavra ou pôr um bip, mude `censura_audio` no `config.json` (seção 11).

### Passo 5 — Publicar
- **Um Short:** botão **Publicar** no editor (ou botão direito no Short → Publicar).
- **Todos os prontos deste vídeo:** botão claro **Publicar os Shorts** (ou a etapa **Agendados** da trilha). **Todos de todos os vídeos:** tela **Publicação → Publicar todos os Shorts prontos**.
- O horário é automático: **12:00 (Brasília)**, **um por dia**, no dia depois do último Short já agendado.
- Abre a **revisão**: a miniatura do vídeo com **▶ Assistir**, título (até 100 caracteres: passou, o contador fica vermelho e aparece quantas letras sobram), data e hora, descrição, tags e playlist. Com vários vídeos, a lista da esquerda mostra o dia e a hora de cada um. Confira e clique em **Confirmar e publicar**.
- O Studio monta o **pacote** (`publicar\<data> <título>\`) e manda o pedido para o **Claude no seu PC**, que agenda pelo **YouTube Studio** no seu Chrome. Acompanhe na tela **Publicação**. Uma semana depois de o vídeo entrar no ar, o pacote vai sozinho para a Lixeira (ele não serve mais e segurava o espaço do vídeo). Detalhes, o que instalar e o que fazer quando dá erro: **`PUBLICAR.md`**.

> **Link do vídeo completo:** clique no texto 🔗 "Link do vídeo completo" no cartão do projeto (ou botão direito → Link do vídeo completo...). As descrições passam a apontar pra ele. Quando o vídeo longo é agendado pelo Studio, o link entra sozinho.
> **Publicando o episódio e os Shorts juntos** (o Studio pergunta ao publicar o episódio), cada Short sai com o link do vídeo longo: na revisão a descrição mostra `[link do vídeo longo]`, e o Claude troca pelo link de verdade assim que agenda o episódio. Publicando só os Shorts antes do episódio, eles vão com o link do canal.
> **Vídeo relacionado:** é o único link em que dá para clicar dentro do Short (o da descrição não abre). Se o vídeo longo já
> está no ar, o Claude preenche esse campo quando agenda o Short. Se ainda não está, a tela **Publicação** mostra quantos Shorts
> faltam assim que ele entrar no ar: clique em **Ver e ligar**, marque os que quer e em **Pedir ao Claude**. Os Shorts antigos
> sem o link aparecem na mesma lista.

---

## 4. Vídeos longos

Transforma a live bruta (umas 3 horas) num episódio editado, **estilo programa de TV**: sem as partes paradas, **sem gancho** (começa normal, com a intro) e com o seu **outro** no final.

### Passo 1 — Juntar vídeos (partes da live)
Se a live ficou em várias partes, junte numa só: botão **Juntar vídeos (partes da live)** no alto da aba (desde a 1.13.0 é uma tela dentro do Studio). A tela mostra as partes com miniatura e duração; arraste pela alça **≡** (ou use ↑ ↓) para acertar a ordem, confira o nome do arquivo final e a duração total e clique no botão claro **Juntar**. Os originais não são tocados e nada é sobrescrito. Partes gravadas do mesmo jeito só são emendadas (rápido, sem perder qualidade); partes diferentes são recodificadas (demora). No fim, **Transcrever e analisar agora** faz o próximo passo num clique (ou marque a caixinha antes para ele já seguir sozinho).

> **Atalho:** solte 2 ou mais vídeos na aba **Vídeos longos** e o Studio pergunta **"São partes da mesma live?"** → **Juntar e transcrever** (abre a tela de juntar já com eles) ou **Cada um é uma live**.

### Passo 2 — Transcrever a live
O mesmo passo 1 dos Shorts: uma transcrição serve para os Shorts e para o episódio.

### Passo 3 — Editar (editor de vídeo + Auto-Edit) — desde a 1.9.0
O jeito novo de editar a live, sem precisar do CapCut para cortar. O vídeo original **nunca é alterado**: o editor só guarda a lista do que sai (no `edicao.json`).

**1. Abrir.** Selecione a live e clique em **Editar** (botão claro, ou a etapa **Cortes revisados** da trilha, ou o botão direito). O editor abre ocupando a tela toda, no estilo CapCut: **lives à esquerda** (clique noutra para trocar; ● = já analisada; **«** esconde a lista para sobrar mais espaço, e o Studio lembra), **vídeo no meio**, **sugestões à direita** e **timeline embaixo**. Passe o mouse em cima de qualquer botão para ver o que ele faz.

**2. Analisar a live (automático).** Desde a 1.10.0 o **Transcrever a live** já analisa em seguida, e o editor começa a análise sozinho numa live que ainda não foi analisada (mostrando a etapa, a % e quanto falta). Ela fica guardada em `<projeto>\analise\` (se o app fechar, as etapas prontas não são refeitas):
1. uma **versão leve** do vídeo para o editor pular rápido (no PC com placa NVIDIA é bem mais rápido);
2. mede o **som** (fala e barulho do jogo);
3. mede a **imagem**, só na área do jogo (a câmera fica de fora): movimento, tela parada, tela preta, trocas de cena;
4. as **miniaturas** da timeline;
5. o **Claude olha** as telas em que o Studio ficou em dúvida (menu, loading, espera, área de trabalho);
6. o **Claude lê** a conversa: marca o papo fora do jogo (só sugestão) e acha a **introdução** do episódio;
7. o **Claude escolhe os melhores momentos** da live, com nota de 1 a 10 (para as versões "Melhores momentos" e "Resumão");
8. **decide** as sugestões de corte da versão escolhida.
   - Sem o Claude Code no PC, as etapas 5 a 7 são puladas (o Studio avisa).

**Versões da edição (desde a 1.11.0).** No alto da coluna de sugestões fica a lista **Versão da edição**, com quanto cada versão dura:
- **Padrão (TV)** — tira só o que é morto (silêncio sem ação, tela sem jogo, jogo parado). Fica quase tudo.
- **Enxuto** e **Bem enxuto** — regras mais rígidas (tempos menores e silêncio também durante o jogo).
- **Melhores momentos** — só os melhores trechos que o Claude escolheu, com o contexto de cada um (~8% da live, entre 10 e 45 min; 9 h → ~43 min). Dentro de cada momento ainda saem os silêncios mortos.
- **Resumão (~15 min)** — só os melhores dos melhores.

Trocar de versão é na hora (os cortes que você marcou à mão ficam; **Ctrl+Z** desfaz). A versão com que o editor abre fica em **Configurações → Cortes automáticos**. Live analisada antes da 1.11.0: ao escolher "Melhores momentos", o Studio pergunta se pode pedir ao Claude agora.
   - **Várias lives de uma vez:** selecione várias na lista → **Analisar as N lives**. Depois revise uma por uma.

**3. Revisar assistindo (até 4x).**
- **Em cima, o vídeo.** Botões **0,5x · 1x · 1,5x · 2x · 3x · 4x** (a voz continua normal).
- **Ver: Tudo · Editado · Só os cortes** (desde a 1.13.0, embaixo do vídeo):
  - **Tudo:** toca tudo, sem pular nada (a timeline mostra o vídeo original);
  - **Editado:** como vai ficar: a timeline sem o que sai e o vídeo pulando os cortes. É assim que você assiste a live inteira em 4x;
  - **Só os cortes:** toca só o que vai sair, para conferir que nada bom foi embora.
- **Embaixo, a timeline:** miniaturas, onda do som, **sugestões coloridas** (🟥 silêncio · ⬜ sem jogo · 🟪 sem ação · 🟨 dúvida/papo fora · 🟧 corte seu) e o **resultado** (verde fica, riscado sai, azul acelera). As sugestões com tracejado ainda não foram revisadas.
- **Do lado, a lista** das sugestões. Clique numa para ir até ela. Filtre por tipo e use **Aceitar todas deste tipo** quando confiar.
- **N** vai para a próxima sugestão, **Enter** aceita, **Backspace** recusa.
- Ao lado da predefinição aparece o relatório: "Saem 41 min: 18 de silêncio, 15 de sem jogo...". Se você recusar muitas de um tipo, o Studio sugere afrouxar a regra (você decide).

**Conferir como ficou e cortar mais (desde a 1.11.0).** Ao aceitar as sugestões, o **Ver** passa sozinho para **Editado**: a timeline mostra o vídeo **já cortado** (o que sai some, a régua mostra o tempo do vídeo final) e o vídeo toca pulando os cortes. Ainda está longo? **✂ Cortar mais** faz uma rodada nova de sugestões, mais rígida, **só no que ficou** (a lista mostra "(2ª)", "(3ª)"...). Repita até ficar bom.

**4. Cortar do seu jeito.** **I** marca o início, **O** o fim, **X** corta. **C** divide no ponto atual, **Delete** corta o trecho selecionado, **R** volta a manter. Arraste a borda de um trecho para ajustar (ela gruda nas palavras e trocas de cena; segurando **Alt**, não gruda). **Ctrl+Z** desfaz, sem limite.

**5. Introdução, capítulos e Shorts.**
- **Introdução** (episódio de série): aparece em azul no começo e é **protegida**. Cortar dentro dela pede confirmação. Para marcar a mão: **I** e **O** em volta dela → botão direito → *Marcar I–O como introdução*. Marque **Episódio de série** (em cima da lista de sugestões) para o Studio avisar se faltar.
- **Capítulos:** botão direito → **📑 Virar capítulo aqui**. Os tempos são recalculados para o vídeo final.
- **Short:** botão direito → **⭐ Mandar para Shorts**. O corte vai para o estúdio de Shorts, com começo e fim sugeridos.

**6. Revisar e gerar na trilha (desde a 1.28.0; a mesma tela para a live e para a série).** Em cima toca o vídeo já montado; embaixo ficam as trilhas **No vídeo** e **Fora do vídeo**. Clique num pedaço para tirar, pôr, mexer nas pontas, nos efeitos ou no cartão. Num pedaço de fora, a trilha mostra **onde ele entra**, e **Ver como fica** toca a emenda antes de você decidir. Tudo tem **Desfazer**. O que vem abaixo fica em **Mais opções**.

**A revisão em lista (desde a 1.23.0).** No cartão do projeto, **Revisar e gerar o episódio** mostra, antes de gastar horas gerando, o que vai sair e o que o Studio vai pôr no vídeo:
- **Conversas que vão sair**, com o total de minutos. Clique numa para ouvir. **Manter** devolve a conversa ao vídeo.
- **Papo que fica, mas pode sair:** só sugestão. Sai se você clicar em **Tirar**.
- **Cartões** (“20 minutos procurando a chave depois...”): mude o texto ou desligue.
- **No episódio anterior:** até 30 segundos do episódio passado, dentro da introdução. O Studio decide se entra, e você pode pôr, tirar ou dizer qual é o episódio anterior. **Montar agora para ouvir** pede ao Claude para escolher as falas.
- **Efeitos** e **todos os cortes do Claude**, cada um com a sua chave. **Desfazer** volta a última mudança.
- Embaixo: a duração do episódio pronto, **Prévia de 10 minutos** e **Gerar o episódio**. Numa live separada em vários episódios, cada um tem a sua aba.

> O que muda sozinho nos episódios: conversa boa fica mesmo com o jogo parado; desfecho só entra com a explicação dele; o som atravessa a emenda quando não tem fala no caminho; tentativas repetidas viram uma montagem com contador. Para voltar ao jeito antigo de ligar os trechos: `episodio_costura` = `false` no `config.json` (seção 11).

**Gerar direto do editor (no Studio de antes).** **Gerar o episódio** (botão claro, no topo do editor): gera a partir do vídeo **original**, com os cortes, o fade de áudio em cada emenda e o **outro** no final. Se o app fechar no meio, na próxima vez ele **continua de onde parou**.

> Tudo é salvo sozinho (no máximo 1 s depois de cada mudança). A primeira versão do `edicao.json` de cada vez que você abre o editor fica guardada em `edicao.anterior.json`.

> **Sem o player** (faltou o arquivo `libmpv-2.dll`): o editor abre do mesmo jeito, mostrando só as miniaturas, sem som. Dá para cortar normalmente. Reinstalar o Studio costuma resolver.

### Passo 3 (outro jeito) — Edição do Claude: título, capítulos e cortes grandes
1. **Editar com o Claude.** Selecione o vídeo e clique em **Edição do Claude** na lateral (ou no botão direito). O Studio manda a transcrição para o Claude Code e recebe o `edicao.json` sozinho (com progresso, Cancelar, novas tentativas e conferência, como nos cortes). O Claude marca só o que **realmente não tem nada acontecendo** (espera, menu, tela parada, papo sem nada), os capítulos, o título, a descrição e as tags.
   - **Sem o Claude Code:** o pedido sai copiado (jeito antigo). Se a conversa não tiver acesso ao PC, copie o JSON que o Claude mandar e use **Colar edicao.json** (botão direito no projeto ou *Mais opções* na revisão).
2. **Revisar.** Abre a janela de revisão:
   - no topo, a duração original → a duração do episódio;
   - a **linha do tempo** do vídeo inteiro: em **cinza claro** o que sai, em **cinza escuro** o que você mandou manter, e os **capítulos**. Clique num trecho para achar na lista;
   - a lista do que vai **SAIR**, com início, fim, duração e o motivo que o Claude deu; **caixinha** (ou `Espaço`) para manter/remover;
   - **botão direito** num trecho (na lista ou na linha do tempo): ▶ **Ouvir o trecho que sai** (abre o primeiro minuto dele) · ▶ **Ouvir a emenda** (5 s antes + 5 s depois, já emendados) · **Manter este trecho** · **Remover este trecho**;
   - ⚠ nos trechos com menos de 30 s;
   - **Incluir o outro no final** (ligado por padrão) e a situação da pasta `outro\` (seção 5);
   - **Gerar prévia (10 min):** gera só os primeiros 10 minutos e mostra quanto tempo o episódio inteiro vai levar;
   - **Mais opções ▾:** ouvir emenda, pedir de novo ao Claude, colar edicao.json, abrir a pasta do episódio.
   > O Claude só vê a transcrição, não a tela. Por isso a revisão é obrigatória: ouça os trechos duvidosos antes de gerar.
3. **Gerar.** Clique em **Gerar episódio** (botão claro). Uma janela preta mostra o progresso e o tempo que falta.
   - Um episódio de 1h30 leva uns 25 a 40 minutos, conforme o PC.
   - Se o vídeo já tiver episódio, o anterior vai para `episodio\antigos\<data>`. Nada é apagado.
   - Tudo fica em `shorts\<nome do vídeo>\episodio`: o `.mp4` e o `textos_episodio.txt` (título, descrição **com os capítulos**, inglês, 3 opções de título, ideia da miniatura e tags).

### Passo 4 — Publicar o episódio
Botão **Publicar** (na revisão, no botão claro ou no botão direito do projeto). Abre a mesma revisão dos Shorts, com a descrição **já com os capítulos**, as tags, a sugestão de horário (padrão: amanhã às 18:00, ajustável) e **Escolher thumb...** (senão vai um quadro do vídeo). Depois de agendado, o projeto mostra "✓ Publicado".

Se o projeto tem Shorts prontos, o Studio pergunta se quer **publicar junto**: os Shorts entram na mesma revisão, um por dia **depois** do episódio, e cada um sai com o link do vídeo longo na descrição.

**Episódio de série** (caixa "Episódio de série" no editor, ou um projeto que já tem série): a revisão tem a linha **SÉRIE** com o **nome**, o **episódio nº** e o **dia fixo** da semana. **Aplicar no título e na data** põe o número no fim do título ("A base gigante | Hytale #4", ou só "#4" se o título já fala o nome da série), agenda no próximo dia fixo (no horário que estiver na caixa) e usa a playlist da série. Ao confirmar, o Studio lembra a série: o próximo episódio já vem com o número seguinte, o dia fixo, o horário e a playlist. Para uma série nova, é só escrever o nome.

**Como o episódio é montado:**

| Parte | O que acontece |
|---|---|
| **Começo** | **Sem gancho:** começa do começo, com a intro. |
| **Episódio** | A live sem as partes que saíram. |
| **Emendas** | Cada borda vai sozinha para a pausa entre palavras mais próxima (até 2 s), e cada emenda tem uma **transição curta** (fade de 0,2 s). |
| **Outro** | O seu outro (pasta `outro\`) entra no final com uma transição de 0,6 s (xfade + acrossfade), já convertido para a resolução, o FPS e o áudio do episódio. |
| **Capítulos** | O Studio converte os tempos para o episódio editado e segue as regras do YouTube: o primeiro é 0:00, cada um tem 10 s ou mais e são no mínimo 3. Também vão gravados dentro do `.mp4`. |
| **Formato** | 16:9, na mesma resolução e fps da gravação. |

> **Quero mudar um trecho:** fale pro Claude (*"o trecho das 01:06:37 começa 5 s depois"*), ou mande manter na revisão. Depois gere de novo.

### Uma live, vários episódios
Uma live grande pode virar **vários episódios**. A live continua sendo editada uma vez só (os cortes valem para ela
inteira); a divisão é só "o episódio 1 vai do começo até 1:42:00, o 2 de 1:42:00 até o fim...". Mudar a divisão não
desfaz nenhum corte.
- Cada episódio sai em `episodio\ep1\`, `episodio\ep2\`..., com o vídeo, o `textos_episodio.txt` (título,
  descrição, tags e capítulos dele) e o outro no fim. O episódio começa direto no ponto da divisão (nada é colocado
  no começo).
- **Gerar** gera todos, um de cada vez. Dá para gerar de novo só um episódio: o vídeo antigo dele vai para
  `antigos\` e os outros ficam como estão. Se o Studio fechar no meio, ele continua o episódio que estava fazendo.
- Live que não foi dividida: tudo igual a antes, em `episodio\`.
- **Onde dividir:** o Claude lê a transcrição do que ficou depois dos cortes e os melhores momentos e divide pelo
  **contexto** (missão terminou, pausa e volta, trocou de jogo...), com título, descrição, tags, capítulos e o motivo
  de cada divisão. Não existe duração certa; só um aviso se um episódio ficar com menos de 10 min editados
  (`episodios_duracao_min_min`, seção 11). Sem o Claude, o Studio só sugere lugares (cortes e silêncios grandes)
  para você aceitar; ele nunca divide sozinho.
- **No editor** (Editar a live), coluna da direita, aba **Episódios**:
  - **Separar em episódios**: o Claude sugere a divisão (nada vem aprovado). Sem o Claude no PC, os lugares bons
    para dividir aparecem como triângulos amarelos na última faixa da linha do tempo.
  - A lista mostra cada episódio com a **duração final** (já sem o que sai), o título (clique no episódio e escreva
    em **Título**) e, embaixo, o motivo que o Claude deu para dividir ali.
  - **▶ Assistir este episódio** toca o episódio como vai ficar, só ele. **Aprovar** quando estiver bom.
  - **Juntar com o próximo** e **Dividir aqui** (no ponto onde o vídeo está). Também pelo botão direito na linha do
    tempo.
  - Na **última faixa da linha do tempo** ("Ep 1", "Ep 2"...), **arraste a divisa** para ajustar onde um acaba e o
    outro começa: ela gruda na borda dos cortes (segure Alt para não grudar). Mudar a divisa tira a aprovação dos
    dois lados.
  - Errou? **Ctrl+Z**, como nos cortes.
  - **Gerar os aprovados** gera os aprovados que faltam, um de cada vez. **Gerar só este** gera o escolhido. Se a
    divisa de um episódio já gerado mudar, ele fica como **"gerar de novo"**.
- **Na aba Vídeos longos**, a live dividida mostra quantos episódios estão aprovados, gerados e agendados, e o
  cartão lista cada um.
- **Publicar:** o botão claro (ou botão direito > Publicar o episódio) abre a revisão com **um rascunho para cada
  episódio gerado** e ainda não publicado, um por dia (episódio de série: números seguidos). Se publicar os Shorts
  junto, cada Short sai depois do episódio que tem o trecho dele e com o link desse episódio. Nas listas aparece
  "Ep 2 de 4" na frente do título.

### Retrospectiva do ano (desde a 1.21.0)
Um vídeo só com os melhores momentos de **todas as lives do ano**, montado pelo mesmo motor dos melhores momentos de
série: começa direto na ação, tem um bloco por jogo (na ordem do ano), a etiqueta "Jogo · mês" no canto, até 2 blocos
de tema no meio, o melhor momento no fim, uma frase de agradecimento e o seu outro.

1. **Vídeos longos > Retrospectiva.** O Studio procura as lives que estão no PC (projetos e pasta `videos`) e mostra uma
   por linha, com a data, o nome e o jogo.
   - **Lives em outro lugar** (HD externo, playlists baixadas): clique em **Procurar em outra pasta…**.
   - **Lives que já apagou:** o Studio avisa quais são. Só entram se você baixar de novo pelo YouTube Studio.
2. **Confira a data e o jogo de cada live**, porque é isso que aparece na tela. A data em destaque é só a data do arquivo
   no Windows (pode ser o dia em que ele foi copiado): arrume, ou deixe assim e ela aparece sem o mês. Para preencher o
   mesmo jogo em várias, use **Preencher o jogo de várias lives de uma vez**.
3. Se quiser, mude a duração (vazio = o Studio decide pelo material, de 30 a 60 minutos), a frase do fim e o nome. Clique
   em **Criar e analisar**.
4. **A análise demora** (o rodapé da janela diz quanto): o Studio escuta todas as lives procurando risadas, gritos,
   sustos e picos de volume, transcreve só os pedaços que prometem e o Claude escolhe os momentos e monta o roteiro. Pode
   deixar rodando e usar o PC. Se parar no meio, clique em **Analisar de novo**: ele continua de onde parou.
5. **Revisar** (a mesma tela da série, logo abaixo): troque, tire, mude de lugar. Um momento só muda para um bloco que
   combina com ele: o do jogo dele, um tema, a abertura ou o final. A **frase do fim** fica depois do último momento.
6. **Gerar os vídeos** e **Publicar**, como na série. Um jogo ocupa no máximo 30% do vídeo (mais, só se quase todo o
   material bom for dele: aí o Studio avisa), e a mesma cena nunca entra duas vezes, mesmo que a live e o episódio
   editado dela estejam os dois no PC.

**Antes de apagar lives antigas:** depois de apagada, a live só entra na retrospectiva se for baixada de novo.

### Retrospectiva antiga (só no Studio de antes)
As retrospectivas criadas até a 1.20.0 continuam abrindo na lista de Vídeos longos. Para criar uma do jeito antigo, abra
o **Studio de antes** (canto de baixo da tela). Ela junta os melhores momentos de **várias lives** (uma série inteira, as
lives que você escolher ou as de um período) num vídeo só, sem blocos nem etiquetas.
- Cada live precisa dos **melhores momentos** (o "Analisar a live" já faz; as notas de 1 a 10 do Claude). A
  retrospectiva não transcreve nem analisa de novo; se faltar, o Studio prepara sozinho antes.
- **Começar:** no Studio de antes, aba **Vídeos longos > Nova retrospectiva**. Dê um nome, escolha a duração (20, 40 ou 60 min, ou
  escreva outra) e de onde vêm os momentos:
  - **Uma série:** todas as lives da série, em ordem de episódio.
  - **Lives que eu marcar:** marque na lista (Ctrl + clique para várias).
  - **Um período:** de/até (AAAA-MM-DD) e clique em Procurar.
  - **Vídeos baixados do YouTube** (lives antigas que não estão mais no PC; o Studio não baixa nada): baixe pelo
    YouTube Studio > Baixar e clique em **Adicionar vídeos...** ou **Adicionar uma pasta...**. O número do episódio
    vem do nome do arquivo ("GTA SA #12" = 12); para trocar, selecione o vídeo, escreva o número e clique em
    **Trocar**. Cada vídeo só é transcrito e ganha os melhores momentos (bem mais rápido que analisar). Depois eles
    aparecem em Vídeos longos como **"Fonte de retrospectiva"** (não vão para a aba Shorts).
- **Montar:** o Studio prepara o que falta e o Claude escolhe os momentos, em ordem cronológica, com pelo menos um de
  cada live, e escreve título, descrição, tags e capítulos. Sem o Claude, vai pelas notas. Acompanhe em "Abertas
  agora"; no fim, clique em **Revisar a retrospectiva**.
- **Revisar** (botão claro da retrospectiva): a lista de clipes, com a miniatura, o episódio, a nota e a duração,
  e a **duração total** em cima.
  - **▶** assiste o clipe. **≡** (segure e arraste) ou **↑ ↓** mudam a ordem. **✕** tira o clipe (ele vira reserva).
  - **−2 / +2** do **começo** e do **fim** mexem 2 segundos por clique.
  - **Botão direito num clipe:** dar nome ao capítulo que começa nele (ou tirar), **trocar por** um momento de
    reserva, assistir, tirar.
  - Tudo é gravado na hora. **Montar de novo (Claude)** pede uma lista nova (a de agora é trocada).
- **Gerar a retrospectiva:** o vídeo sai em `episodio\` da retrospectiva: tudo no mesmo tamanho (barras pretas se
  uma live for menor), sem os silêncios de dentro dos clipes, transição curta entre eles, sem nada escrito na tela,
  com o outro no fim e os capítulos. Se fechar no meio, gerar de novo continua de onde parou. Se mexer na lista
  depois de gerar, a trilha pede para gerar de novo. Ajuste: `compilacao_transicao` (seção 11).
- **Publicar:** como um episódio (botão claro **Publicar**). O título, a descrição e as tags já vêm do Claude e dá
  para mudar na revisão de agendar.

---

### Melhores momentos de uma série (desde a 1.20.0)

Uma playlist de episódios **já publicados** vira um vídeo com os melhores momentos e um Top 10. Não use "Juntar partes"
para isso: cada episódio tem intro, despedida e outro, e ia tudo junto.

1. Ponha o vídeo do seu outro na pasta do outro (seção 5): é por ele que o Studio acha e tira o outro de cada episódio.
2. Em **Vídeos longos > Melhores de uma série**, escolha a pasta da playlist (`01 - título.mp4`, `02 - ...`). Pode
   escolher uma pasta com várias playlists: elas entram na fila.
3. Clique em **Analisar** e deixe rodando. Ele transcreve o que falta, marca os momentos e monta o roteiro.
4. Abra a série e clique em **Revisar a série**: ouça, arraste, troque por um de reserva, ajuste o começo e o fim, tire
   o que não gostar (se escrever o motivo, o Studio aprende para a próxima). O que está em vermelho no mapa é proibido.
5. **Gerar os vídeos**: ele confere a lista antes. Sai o completo (em duas partes se passar de 2 horas e meia), o Top 10,
   as legendas `.srt`, 3 ideias de thumb e sugestões de Shorts nos episódios. Se parar no meio, gere de novo: ele continua.
6. **Duas durações:** o Studio pergunta se você quer também uma versão curta do mesmo vídeo. Se quiser, assista às duas em
   **Assistir e escolher a duração** e clique em **Ficar com esta**. Marcando a caixa, as próximas séries já saem assim.
7. **Publicar**: um rascunho para cada vídeo, um por dia.
8. Alguns dias depois, **Pedir ao Claude para ler a retenção**: o Studio descobre em quais momentos o público saiu.

O **Perfil da série** guarda o jogo, o gênero (terror libera mais efeitos), a música e as frases da sua intro.

## 5. O outro (final padrão dos vídeos longos)

- Abra a pasta **`outro\`** da pasta de trabalho (*Configurações → Pasta do outro*, ou **Pasta do outro** na revisão) e coloque lá o seu outro, por exemplo `outro.mp4`. O `LEIA-ME.txt` explica tudo.
- Pode ter qualquer duração. A **tela final do YouTube** (vídeos e botão de inscrever) fica nos últimos segundos do vídeo (no máximo 20 s).
- Pode ser de qualquer resolução, FPS ou áudio (ou sem áudio): o Studio converte na hora.
- Mais de um vídeo na pasta: vale o primeiro em ordem alfabética.
- Pasta vazia: o episódio sai sem outro, com aviso. Para um vídeo não ter outro, desligue **Incluir o outro no final** na revisão.

---

## 6. Excluir projetos e vídeos

**Botão direito no projeto → Excluir...** (ou `Delete`, ou o botão **🗑 Excluir...**). Para vários de uma vez, selecione com `Ctrl` + clique ou `Shift` + clique.

| Opção | O que vai para a Lixeira |
|---|---|
| **Só os Shorts gerados** (tela Shorts) | os `.mp4` dos Shorts, as versões antigas e os temporários. Ficam a transcrição, os cortes e as edições (dá para gerar de novo). |
| **Só o episódio gerado (e a cópia leve do editor)** (tela Vídeos longos) | o `.mp4` do episódio, as versões antigas e a cópia leve do editor (`analise\proxy.mp4`, miniaturas e mosaicos; o editor refaz sozinho quando você abrir a live). Ficam a transcrição, a análise e a edição. |
| **Projeto inteiro** | a pasta do projeto toda. O vídeo original fica. |
| **Projeto + vídeo original** | a pasta e o vídeo original (aviso em **vermelho** e uma segunda confirmação). |

- A janela mostra **quanto espaço vai liberar**.
- Avisa se algum vídeo ainda está na **fila de publicação** e não saiu.
- **Sempre vai para a Lixeira do Windows**, nunca é apagado de vez. Para desfazer: abra a Lixeira, botão direito no arquivo → **Restaurar**.
- No **Início**, botão direito num vídeo da pasta `videos` que ainda não virou projeto: Transcrever · Mostrar na pasta · Excluir vídeo.

### Limite de espaço e "Liberar espaço"

Uma live de 9 h vira uns **12 GB de projeto** além da própria live (20–30 GB): cópia leve do editor (4–6 GB),
episódio (6–8 GB) e Shorts (~1 GB). Gerar o episódio ocupa mais 6–8 GB enquanto roda. Por isso o Studio tem um
**limite** (Configurações → **Espaço em disco**):

- **Limite do Studio** (padrão **150 GB**): projetos + lives originais dos projetos.
- **Avisar com menos de X GB livres** (padrão **50 GB**): o disco da pasta de trabalho.
- `0` desliga cada um. A tela mostra o uso de agora ("Usando 132 GB · disco com 41 GB livres").

Passou de um deles (o Studio confere ao abrir e quando termina de transcrever, gerar Shorts, gerar o episódio ou
analisar a live): aparece no **Início**, em **Continuar**, "Studio usando 162 GB (limite 150 GB) · disco com 38 GB
livres" com **Depois** (esconde até o uso crescer mais 10%) e **Liberar espaço**.

A tela **Liberar espaço** (também em Configurações → Espaço em disco e no botão direito da lista de projetos):

- Mostra os projetos do **mais antigo para o mais novo** (último uso), a situação (publicado / agendado / não
  publicado) e caixinhas com o tamanho de cada parte: **Cópia leve do editor · Episódio · Shorts · Vídeo original ·
  Projeto inteiro**.
- Já vem marcado o que o Studio sugere, até ficar abaixo do limite: primeiro a cópia leve do editor (ele refaz
  sozinho) e o episódio e os Shorts **já publicados**, do mais antigo para o mais novo; por último a live original,
  só de projeto todo publicado.
- **Nunca** vem marcado o que está na fila de publicação (agendado, enviando) e ainda não saiu, nem projeto com
  tarefa rodando (esse fica travado).
- Embaixo: "Vai liberar 48 GB → fica 114 GB de 150 GB" (muda ao marcar). **Mandar para a Lixeira** leva junto os
  pacotes de publicação (pasta `publicar`) dos vídeos que já estão no ar.
- **O espaço só volta quando você esvaziar a Lixeira do Windows.**

---

## 7. Atualizações

- Ao abrir, o Studio procura sozinho, em segundo plano, se tem versão nova no GitHub.
- Se tiver, aparece uma janela com o número da versão e as novidades:
  - **Atualizar agora:** baixa o instalador, abre e fecha o Studio para instalar. Seus vídeos, projetos e configurações não são apagados. Se tiver tarefa rodando (lote, Shorts, episódio), o Studio pergunta antes: dá para esperar terminar.
  - **Depois:** fecha o aviso. O botão claro **⬆ Atualizar para X** fica na barra da esquerda, embaixo, até você atualizar.
- **Com o Studio aberto o dia todo** ele procura de novo **de hora em hora**. Achou versão nova: aparece um aviso no canto da tela (uma vez só) e o botão claro na barra da esquerda. Nenhuma tela abre no meio do que você está fazendo.
- No modo desenvolvedor, o botão é **⬇ Código novo no GitHub**: clique para baixar.
- Sem internet, não aparece nada.
- Para não procurar sozinho: *Configurações → Procurar atualizações (ao abrir e de hora em hora)* (desmarque).
- Para procurar na hora: *Configurações → Procurar atualização*.

---

## 8. Como cada Short é montado

| Parte | O que acontece |
|---|---|
| **Abertura** | Um gancho curto (1 a 2,5 s) mostra a tensão e **para antes da virada**; depois entra o corte, com uma passagem rápida (0,2 s). Se o gancho entregasse o final ou tivesse que cortar uma palavra, o Short abre direto na ação. |
| **Texto do começo** | De 3 a 7 palavras, já no primeiro quadro, por 2,6 s: diz do que se trata para quem está passando o feed. |
| **Corte** | O trecho escolhido, com legenda palavra por palavra. A palavra falada fica cheia, a **gritada aparece maior**, e **cada pessoa tem a sua cor** (cadastro de pessoas). Fala sem dono = FamosoZora, branco. |
| **O que aparece na tela** | **Câmera e jogo** (câmera em cima, 1080x600; jogo embaixo, 1080x1320) quando a graça está na reação. **Só o jogo**, na tela toda, quando a graça está no que se vê: na hora da reação, ele corta para câmera e jogo. O recorte do jogo vai para onde a coisa acontece, e mapa, placar ou menu pequeno aparece de perto na hora em que importa. |
| **Efeitos de vídeo** | No máximo 2 por Short, os de *Configurações → Efeitos de vídeo*, e só quando dois sinais concordam (o som e a fala, por exemplo) ou na sua marca. Quando a imagem para, o som do vídeo para junto. |
| **Final** | Alterna entre dois jeitos, para os números do canal mostrarem qual é melhor: 3,5 s com o vídeo **borrando** aos poucos e o texto **VÍDEO COMPLETO NO CANAL / INSCREVA-SE / youtube.com/famosozora**, ou **seco**, logo depois da reação. Para usar um só: `shorts_final` (seção 11). |
| **Música** | Música do **clima do corte**, baixinha. Ela **abaixa sozinha quando alguém fala**, abaixa ou para quando o efeito de vídeo pede, e sobe no final. Se for menor que o Short, repete com crossfade. |
| **Efeitos sonoros** | Os dos efeitos de vídeo e os sugeridos pelo Claude (no máximo 3, somando tudo), cada um no seu tempo e com o seu volume. |
| **Volume** | O Short sai no volume do YouTube (−14 LUFS). No fim, o Studio confere o vídeo pronto e avisa se o começo saiu preto ou liso, ou se o volume ficou fora do padrão. |

**Todo texto fica na parte da tela que o celular não tapa** com os botões e o nome do canal.

**Câmera:** pra marcar onde ela fica, use *Configurações → Marcar câmera e gameplay*. Se mudar a câmera de lugar no OBS, é só marcar de novo. Sem ela marcada, os Shorts saem só com o jogo.

**Short que já estava pronto antes da 1.22.0** continua como era. Se você refizer só ele, mudam a altura da legenda e o volume. Para ter a montagem nova, refaça todos, ou abra *Revisar os Shorts → Montagem* e clique em **Refazer com a montagem nova**.

**Para mudar a montagem de um Short:** *Revisar os Shorts → Montagem*. Ali estão o texto do começo, o gancho, o que aparece na tela, cada efeito (com o motivo) e o final. Depois, *Renderizar de novo só este*.

---

## 9. Legendas mais precisas

Quatro coisas trabalham juntas:

1. **Vocabulário** (*Configurações → Vocabulário*): nomes e termos do canal (o seu, os dos amigos, os jogos, FamosoZora...), um por linha. O Whisper passa a escrever esses nomes certo, e o corretor deixa de marcá-los como erro. **Adicione nomes novos sempre que aparecerem**: jogos, amigos, apelidos.
2. **Retranscrição dos cortes:** com placa de vídeo, cada corte é transcrito de novo com o modelo mais preciso (`large-v3`) antes de gerar. Na primeira vez ele baixa o modelo, uns 3 GB.
3. **Legenda corrigida pelo Claude:** o Claude escreve o texto certo de cada corte, e o gerador encaixa esse texto no tempo de cada palavra. Partes entre `[[ ]]` são as que o Claude não teve certeza: nelas vale o que o áudio diz, e no editor elas aparecem em amarelo.
4. **A sua revisão** no passo 4 dos Shorts.

Correções que se repetem em todo vídeo vão em *Configurações → Correções automáticas*, no formato `palavra errada = palavra certa`. O editor de legendas também oferece gravar ali as palavras que você corrigiu.

---

## 10. Músicas e efeitos sonoros

O Studio **só usa o áudio que você colocar nas pastas**. Ele não baixa nada da internet. Use só música e efeito que você pode usar (sem direitos autorais ou licenciado, como a **Biblioteca de áudio do YouTube Studio**), para não tomar Content ID.

**Músicas por clima** (*Configurações → Músicas de fundo (por clima)*): uma subpasta por clima do corte.

```
musicas\
├─ engracado\    ├─ epico\    ├─ tenso\
├─ emocionante\  ├─ calmo\    ├─ caotico\
└─ geral\        ← serve para qualquer clima (as duas trilhas idle do canal já estão aqui)
```

- Cada Short usa uma música da pasta do clima dele. Pasta vazia → usa `geral\`. Nenhuma música → o Short sai sem música e o Studio avisa.
- Não repete a mesma música em Shorts seguidos e, se der, usa todas do clima antes de repetir.
- Músicas soltas de antes da 1.4.0 foram **copiadas** para `geral\` (nada foi apagado).
- Para desligar a música de todos os Shorts, troque `"musica"` para `"nenhuma"` no `config.json`. Para um Short só, use a aba **Áudio e edição**.

**Efeitos sonoros** (*Configurações → Efeitos sonoros*): uma subpasta por categoria. O nome da pasta é o que o Claude vê.

```
efeitos\
├─ risada\   ├─ impacto\   ├─ falha\
└─ suspense\ ├─ vitoria\   └─ transicao\     (pode criar outras, ex.: explosao\)
```

- Começa vazia. Prefira efeitos curtos (até uns 3 s), em `.wav`, `.mp3` ou `.m4a`.
- O pedido ao Claude só manda as categorias que **têm arquivo**. O Claude põe efeito só quando combina com o momento: no máximo ~3 por Short e nunca em cima de uma fala.
- O Claude também pode sugerir **trocar a música** num momento-chave (ex.: uma virada épica).

**Sons criados pelo Studio** (*Configurações → Sons criados pelo Studio*): 11 efeitos curtos feitos por conta matemática no seu
PC, sem arquivo de ninguém (não precisam de crédito). Ouça cada um e clique em **Aprovar** ou **Não quero**: só os aprovados vão
para a pasta `efeitos\` e podem entrar nos vídeos. Na mesma janela, em **Os seus sons**, anote de onde veio cada arquivo que você
colocou.

**Efeitos de vídeo** (*Configurações → Efeitos de vídeo*): o zoom da raiva, o congelado da falha, o suspense... Dá para desligar
cada um, mudar a força e a duração, e clicar em **Ver num vídeo meu** para assistir 5 segundos com ele. Um efeito só entra
quando dois sinais concordam (por exemplo: teve um grito **e** a fala confirma).

**Para valer em todos os seus PCs:** coloque as músicas e os efeitos nas pastas `musicas\` e `efeitos\` **da pasta do GitHub** e faça Commit + Push. O que você põe pelas *Configurações* no app instalado vale só naquele PC.

---

## 11. Ajustes (`config.json`)

Abra em *Configurações → Configurações avançadas (config.json)* (Bloco de Notas). Salve e gere de novo.

**Transcrição**

| Ajuste | O que faz | Padrão |
|---|---|---|
| `dispositivo` | `auto` = placa NVIDIA se tiver, senão o processador; `cpu` = sempre o processador; `cuda` = só a placa NVIDIA | `auto` |
| `modelo_gpu` / `modelo_cpu` | Modelo do Whisper na placa NVIDIA / no processador (`small` = mais rápido, mas erra mais e pode pular trechos da fala). O do processador também em *Configurações → Transcrição* | `large-v3-turbo` / `large-v3-turbo` (até a 1.19.3 era `small`) |
| `whisper_threads` | Threads do Whisper no processador (`0` = automático, um por núcleo físico). Também em *Configurações → Transcrição* | `0` |

**Shorts**

| Ajuste | O que faz | Padrão |
|---|---|---|
| `layout` | `camera` = o Studio decide em cada corte entre câmera e jogo ou só o jogo; `desfocado` (vídeo inteiro com fundo borrado) ou `recorte` = todos os Shorts assim | `camera` |
| `palavras_por_legenda` | Quantas palavras aparecem por vez | `3` |
| `legenda_palavra_maior` | A palavra que está sendo falada fica um pouco maior (além de mais forte) | `false` |
| `tamanho_legenda` / `borda_legenda` | Tamanho da letra / grossura da borda | `96` / `4` |
| `posicao_legenda` | Distância da legenda até o pé da tela. `520` = o Studio cuida, dentro da área que o celular não tapa. Outro número = vale o seu | `520` |
| `cor_por_falante` | `true` = o Studio separa as vozes de cada Short, para cada pessoa ter a sua cor (nome e cor vêm do cadastro de pessoas) | `true` |
| `sensibilidade_falantes` | Aumente se o app separar a mesma pessoa em duas vozes; diminua se juntar pessoas diferentes | `0.9` |
| `maximo_shorts` | Teto de Shorts por vídeo (`null` = sem limite). Também em *Configurações → Máximo de Shorts por vídeo...* | `null` |
| `shorts_duracao_maxima` | Tamanho máximo do Short **pronto** (gancho + corte + final), em segundos. O Claude escolhe cortes que cabem; se um passar, o Short é acelerado para caber (`0` = o limite do YouTube, 3 minutos) | `60` |
| `shorts_velocidade_maxima` | Até quanto o Short pode ser acelerado para caber no tamanho máximo (`1` = nunca acelera) | `1.25` |
| `usar_abertura` | Liga ou desliga o gancho do começo | `true` |
| `transicao` / `duracao_transicao` | Como o gancho passa para o corte: `fade`, `fadeblack`, `smoothleft`, `nenhuma` / duração em segundos, nos Shorts de antes da 1.22.0 (nos novos: `shorts_fusao_gancho`) | `fade` / `0.45` |
| `mostrar_texto_gancho` / `duracao_gancho` | Texto branco do gancho, só no Short sem o texto curto do começo / quanto tempo fica na tela | `false` / `3.5` |
| `duracao_final` | Segundos do final com INSCREVA-SE (`0` = todo Short acaba seco) | `3.5` |
| `shorts_gancho` | Tamanho mínimo e máximo do gancho, em segundos | `[1.0, 2.5]` |
| `shorts_fusao_gancho` | Passagem do gancho para o corte, em segundos (`0` = corte seco) | `0.2` |
| `shorts_texto_tela` / `shorts_texto_tela_s` / `tamanho_texto_tela` | Texto curto do começo: liga ou desliga / segundos na tela / tamanho da letra (diminui sozinha se não couber) | `true` / `2.6` / `88` |
| `shorts_area_segura` | Onde os textos podem ficar, na tela de 1080x1920: esquerda, topo, direita e fundo | `[110, 290, 930, 1300]` |
| `shorts_destaque_grito` | A palavra gritada aparece maior na legenda | `true` |
| `shorts_efeitos` | Efeitos de vídeo nos Shorts (os de *Configurações → Efeitos de vídeo*) | `true` |
| `shorts_final` | Como o Short acaba: `inscreva` (com o INSCREVA-SE), `seco` (logo depois da reação) ou `alternar` (um de cada jeito) | `alternar` |
| `shorts_fade_seco` | No final seco, em quantos segundos o som abaixa (só para não dar estalo) | `0.12` |
| `shorts_normalizar` | Volume do Short no padrão do YouTube (usa `alvo_lufs` e `teto_tp`, os mesmos dos vídeos longos) | `true` |
| `final_linha_1/2/3` | Textos do final | `VÍDEO COMPLETO NO CANAL` / `INSCREVA-SE` / `youtube.com/famosozora` |
| `musica` | `aleatoria`, o nome de uma música ou `nenhuma` | `aleatoria` |
| `musica_geral_serve_para` | Climas que usam a pasta `geral` quando a pasta do clima está vazia (`["todos"]` = qualquer clima). Clima sem música própria e fora dessa lista = Short sem música | `["calmo"]` |
| `volume_musica` / `volume_musica_final` | Volume da música durante o corte / no final (cada Short pode ter o seu volume no editor) | `0.18` / `0.55` |
| `ducking_forca` / `ducking_limiar` | Quanto a música abaixa quando alguém fala (maior = abaixa mais) / a partir de que volume de fala (menor = abaixa mais cedo) | `10` / `0.015` |
| `maximo_efeitos` / `volume_efeitos` | Máximo de efeitos sonoros por Short / volume padrão dos efeitos | `3` / `0.8` |
| `censura_audio` | O que acontece no áudio das palavras censuradas: `nenhum` (só a legenda muda), `silencio` ou `bip` | `nenhum` |
| `retranscrever_cortes` | `auto` (só com placa de vídeo), `true` ou `false` | `auto` |
| `qualidade_crf` | Menor = mais qualidade e arquivo maior (18 a 23) | `20` |
| `shorts_preparar_enquanto_renderiza` | `true` = enquanto um Short é montado, a legenda do próximo já vai sendo preparada (mais rápido); `false` = um de cada vez | `true` |

**Vídeo longo e geral**

| Ajuste | O que faz | Padrão |
|---|---|---|
| `automatico_ligado` / `automatico_pasta` | A edição automática e a pasta das gravações. Melhor mudar pela tela (seção 21) | `false` / vazio |
| `automatico_tirar_papo` | Na edição automática, papo com interesse até 3, sem risada e sem reação sai sozinho | `false` |
| `automatico_corretor` | Conferir cada vídeo pronto e consertar sozinho, uma vez | `false` |
| `aprender_ligado` | Estudar os vídeos da pasta `aprender` quando não tiver nada para editar | `false` |
| `aprender_aplicar` | Usar nos próximos vídeos o que o Studio aprendeu | `false` |
| `aprender_testar` | Sortear nos Shorts o que aprendeu e deixar os números do canal decidirem (precisa do canal ligado) | `false` |
| `aprender_quadros` | Quantos quadros de um vídeo longo de referência o Claude olha | `24` |
| `automatico_esperar_parte_min` | Quantos minutos a edição automática espera por outra parte da mesma live | `20` |
| `codificar_na_gpu` | `auto` usa a placa NVIDIA pra montar os vídeos (mais rápido); `false` usa só o processador | `auto` |
| `codificador_intel` | Placa da Intel: `medir` = só usa depois que você medir e ela for aprovada neste PC; `sempre` = usa se funcionar, sem medir; `nunca` = não usa | `medir` |
| `codificador_intel_folga_ssim` / `codificador_intel_folga_tamanho` | O quanto a imagem pode ser pior que a do processador (nota SSIM) / quantas vezes o arquivo pode ser maior, para a placa da Intel ser aprovada | `0.003` / `1.25` |
| `codificador_intel_look_ahead` | Placa da Intel: olha os quadros seguintes antes de decidir (nem toda placa aceita) | `false` |
| `episodio_preset` | Velocidade do episódio no processador: `superfast` (mais rápido, arquivo maior), `veryfast` ou `faster` (mais lento, arquivo menor) | `veryfast` |
| `episodio_crf` | Qualidade do episódio (menor = mais qualidade e arquivo maior) | `20` |
| `episodio_ajuste_silencio` | Até quantos segundos a borda do corte anda até a pausa mais próxima (`0` desliga) | `2.0` |
| `episodio_cortar_pausas` | Corta sozinho as pausas em que você fica calado (também dá para desligar só num vídeo, na revisão do vídeo longo) | `true` |
| `episodio_pausa_minima` | Pausa sem fala maior que isso (segundos) vira corte | `4` |
| `episodio_contexto_antes` / `episodio_contexto_depois` | Segundos que ficam antes de você voltar a falar / depois de parar | `3` / `1` |
| `episodio_acao_sensibilidade` | Quanto o som do jogo precisa subir (em dB) para contar como ação e não ser cortado (menor = guarda mais) | `8` |
| `episodio_fade_emenda` | Transição curta em cada emenda do episódio, em segundos (`0` = corte seco) | `0.2` |
| `episodio_costura` | Liga os trechos do episódio com cartões, som que atravessa a emenda, recapitulação, montagem e efeitos (`false` = só corta, como antes) | `true` |
| `episodio_cartoes` | Cartão curto onde o episódio pula tempo ou lugar | `true` |
| `episodio_cartao_salto_s` / `episodio_cartao_cada_min` | A partir de quantos segundos cortados a emenda ganha cartão / no máximo 1 cartão a cada tantos minutos | `120` / `3.5` |
| `episodio_jl_cut` | Quanto o som atravessa a emenda, em segundos (de `0.2` a `0.5`; `0` desliga) | `0.4` |
| `episodio_montagem` | Tentativas repetidas viram uma montagem com contador | `true` |
| `episodio_conversa_pausa` | Dentro de uma conversa, só sai pausa a partir de tantos segundos | `5` |
| `episodio_recapitulacao` | “No episódio anterior”, até 30 segundos, quando o episódio depende do que passou | `true` |
| `episodio_promessa_s` | Avisa se o que o título promete aparece depois de tantos segundos | `30` |
| `episodio_efeitos` | Efeitos nas grandes reações (poucos no episódio completo; mais nos melhores momentos) | `true` |
| `episodio_musica` | Música na recapitulação, na montagem das tentativas e, nos melhores momentos, na abertura e depois dos cartões | `true` |
| `episodio_melhores_editado` | “Melhores momentos” e “Resumão” saem com cartões nos pulos, efeitos nas reações e música (`false` = só os recortes, como antes) | `true` |
| `episodio_guardar_pedacos_dias` | Por quantos dias os pedaços prontos ficam guardados, para gerar de novo só o que mudou (`0` = não guarda) | `3` |
| `outro_transicao` | Transição entre o fim do episódio e o outro, em segundos | `0.6` |
| `redes` | Onde você publica (um Short conta como publicado quando saiu em todas) | `["youtube"]` |
| `publicar_shorts_hora` | Horário dos Shorts (Brasília), um por dia | `12:00` |
| `shorts_seguidos_do_jogo` | Ao publicar vários Shorts, no máximo quantos seguidos do mesmo jogo (0 = não intercala) | `2` |
| `shorts_nota_minima` | Nota mínima (0 a 100) para um trecho virar Short | `65` |
| `shorts_pesos_nota` | Quanto vale cada critério da nota (`virada`, `entende`, `prende`, `reacao`, `celular`). As sugestões da tela Canal mudam isto quando você aceita | `25, 20, 20, 20, 15` |
| `shorts_explicacao_maxima` | Segundos de explicação que o trecho pode precisar | `15` |
| `shorts_peso_juiz` | Pontos que o juiz pode somar ou tirar (muda a ordem, não quem passa) | `10` |
| `shorts_candidatos_hora` | Trechos por hora de live que recebem nota (mínimo de 12 por live) | `12` |
| `shorts_vaga_so_claude` | Parte das vagas para o que só o Claude viu, sem som forte | `0.34` |
| `shorts_olhar_maximo` | Em quantos trechos o Claude olha a tela (`0` = nenhum) | `24` |
| `olhar_tela` | `false` = o Claude não olha a tela de nenhum trecho | `true` |
| `vozes_contar` / `vozes_maximo_min` | Procurar gente falando ao mesmo tempo, e em quantos minutos de cada live | `true` / `20` |
| `shorts_pontos_hora` | Pontos de som e chat por hora que o Claude confere | `30` |
| `shorts_juntar_sinais_s` | Sinais a menos disso são do mesmo lance (segundos) | `12` |
| `shorts_pesos_sinais` | Quanto vale cada sinal: `marcador` 10, `momentos` 5, `serie` 5, `risada`, `grito` e `susto` 4, `chat` 2 | (os do lado) |
| `publicar_longo_hora` / `publicar_longo_daqui_a_dias` | Sugestão de horário para o vídeo longo | `18:00` / `1` |
| `traducao_ingles` | `true` = o Claude escreve também título e descrição em inglês e põe como tradução em **Idiomas** no YouTube (quem usa o YouTube em inglês vê o vídeo em inglês). Também em Configurações > Claude | `false` |
| `publicar_limpar_pacotes_dias` | Quantos dias depois de o vídeo entrar no ar o pacote de publicação (pasta `publicar`) vai sozinho para a Lixeira (`0` = nunca) | `7` |
| `limite_espaco_gb` | Limite de espaço do Studio (projetos + lives originais), em GB. Passou: aviso no Início e a tela **Liberar espaço** (seção 6). Também em Configurações → Espaço em disco (`0` = sem limite) | `150` |
| `espaco_livre_minimo_gb` | Disco da pasta de trabalho com menos que isso (GB livres) = aviso. Gerar o episódio de uma live de 9 h precisa de uns 50 GB livres (`0` = não avisar) | `50` |
| `redes_sociais_ativo` | Aba **Reels e TikTok** (1.12.0): `false` = a aba some e nada do robô roda | `true` |
| `redes_sociais_redes` | Onde o botão Postar posta | `["tiktok", "instagram"]` |
| `redes_sociais_navegador` | Navegador do robô: `auto` (Chrome se tiver, senão Edge), `chrome` ou `msedge` | `auto` |
| `redes_sociais_janela` | `minimizada` = a janela do robô não aparece (bom durante a live) | `normal` |
| `redes_sociais_modo` | `assistido` = o robô preenche tudo e você clica em Publicar | `automatico` |
| `redes_sociais_maximo_por_dia` / `redes_sociais_tentativas` | Posts por dia em cada rede / novas tentativas quando o erro foi antes de publicar | `3` / `2` |
| `redes_sociais_dias_na_lista` / `redes_sociais_liberar_antes` | Dias que a aba mostra / `true` = pode postar antes do horário do YouTube | `7` / `false` |
| `modelo_claude` | Modelo do Claude para cortes e edição (vazio = o padrão do Claude Code) | vazio |
| `claude_limite_caracteres` | Tamanho de cada parte da transcrição mandada ao Claude | `250000` |
| `modelo_analise` | Análise da live: o modelo do Claude que lê a conversa e quanto ele pensa (`modelo:esforço`) | `sonnet:medium` |
| `modelo_cenas` | Análise da live: o modelo do Claude que olha as miniaturas (menu, carregamento...) | `haiku:low` |
| `claude_pedidos_simultaneos` | Live longa (dividida em partes): quantas partes vão ao Claude ao mesmo tempo (`1` = uma de cada vez) | `2` |
| `episodio_partes_simultaneas` | Quantos trechos do episódio são montados ao mesmo tempo (`1` = um de cada vez; com placa de vídeo antiga ou PC fraco, use `1`) | `2` |
| `autoedit_versao_padrao` | Versão da edição com que o editor abre depois de analisar: `padrao`, `enxuto`, `bem_enxuto`, `melhores` ou `resumao` (dá para escolher em Configurações → Cortes automáticos) | `padrao` |
| `autoedit_versao_leve_junto` | No **Transcrever a live** (que já analisa depois): a versão leve do editor, a parte mais demorada da análise, começa **junto** com a transcrição. `auto` = só com placa NVIDIA (sem placa, o processador já está ocupado com o Whisper); `sempre` = também no processador; `nunca` = só depois de transcrever, como era antes | `auto` |
| `episodio_pedaco_max_s` | Trechos longos do episódio são montados em pedaços de até tantos segundos. Cada pedaço pronto fica guardado: se o Studio fechar no meio, ele continua do último pedaço (`0` = trechos inteiros) | `300` |
| `episodios_duracao_min_min` | Live separada em vários episódios: episódio com menos que tantos **minutos** (depois dos cortes) ganha um aviso e a sugestão de juntar com o vizinho. É só aviso, não regra; não existe máximo (`0` = sem aviso) | `10` |
| `detector_sons` | `true` = a análise escuta a live e marca risada, grito, susto e silêncio | `true` |
| `sons_limiar_risada` / `sons_limiar_grito` | Nota mínima (de 0 a 1) para contar: menor = acha mais e erra mais | `0.25` / `0.4` |
| `sons_grito_db` | Quantos dB a sua voz precisa passar da média dela para ser grito | `5` |
| `sons_passo` | De quantos em quantos segundos ele escuta (`0.5` acha um pouco mais e demora o dobro) | `1` |
| `triagem_teto_horas` / `triagem_ler_horas` | Retrospectiva: no máximo tantas horas novas transcritas / no máximo tantas horas lidas pelo Claude, contando as lives que já tinham transcrição (mais = acha mais e demora mais) | `6` / `12` |
| `triagem_folga_antes_s` / `triagem_folga_depois_s` | Retrospectiva: quantos segundos antes e depois de cada reação entram no pedaço transcrito | `90` / `60` |
| `triagem_pular_min` / `triagem_cota_jogo` | Retrospectiva: minutos do começo e do fim da live que só entram com sinal forte / no máximo esta parte das horas para um jogo só | `5` / `0.35` |
| `marcador_antes_s` / `marcador_depois_s` / `marcador_pico_s` | Marca feita na live (atalho do OBS): segundos antes e depois da marca que contam como o momento / quantos segundos antes da marca foi o auge (você sempre aperta depois) | `45` / `10` / `8` |
| `chat_atraso_seg` / `chat_minimo_mensagens` | Chat da live: quantos segundos a reação do chat demora / abaixo de tantas mensagens na live inteira, o chat não conta | `20` / `40` |
| `mm_modelo_momentos` / `mm_modelo_roteiro` | Melhores momentos de série: modelo do Claude que marca os momentos de cada episódio / que monta o roteiro da série | `sonnet` / `opus` |
| `mm_momento_min` / `mm_momento_max` | Melhores momentos de série: segundos mínimos e máximos de cada momento (passar do máximo só se o Claude explicar por quê) | `12` / `120` |
| `mm_min_por_hora` | Melhores momentos de série: minutos de vídeo por hora de gameplay (de 0,5 a 15). Também diz quantos momentos o Claude marca em cada episódio. O material bom limita: nunca passa da soma dos momentos de nota alta | `6` |
| `mm_comparar_duracao` | Antes de gerar uma série, o Studio oferece fazer também uma **versão curta** (a duração da 1.20.0: 2 min por hora), para você assistir às duas e escolher | `true` |
| `mm_nota_minima` / `mm_piso_min` / `mm_teto_parte` | Nota mínima do "material bom" / duração mínima em minutos (só se houver material) / acima de tantos minutos o vídeo vira Parte 1 e Parte 2 | `7` / `60` / `150` |
| `mm_por_ep_max` / `mm_teto_por_ep` | Na pré-seleção: até tantos momentos por episódio (`0` = o Studio calcula pelo tamanho do episódio) / no máximo esta fração do vídeo para um episódio só | `0` / `0.25` |
| `mm_abertura` / `mm_ordem_por_episodio` | `direto` (começa no 1º momento forte) ou `trailer` (as diretrizes dizem que vídeo longo não tem gancho) / episódios em ordem, um bloco por episódio | `direto` / `true` |
| `mm_cartela_duracao` / `mm_respiro` / `mm_jl_cut` | Segundos da cartela "EP 3 · título" / do respiro entre dois momentos / do som de um momento que continua por cima do próximo (L-cut) | `1.2` / `0.7` / `0.3` |
| `mm_teto_flash_min` / `mm_teto_camera_min` / `mm_teto_zoom_min` | Efeitos: 1 flash a cada tantos minutos (série de terror: livre) / câmera em destaque / zoom | `15` / `3` / `1` |
| `mm_texto_impacto` / `mm_top10` / `mm_shorts_nota` | Texto grande de impacto ("NOCAUTE!") / Top 10 da série (o perfil da série manda) / nota para um momento virar Short | `false` / `true` / `9` |
| `mm_musica_modo` / `mm_musica_fracao` | Trilha: `pontual` (cartela, clímax, montagem e ação sem fala), `cama` (o vídeo todo) ou `nenhuma` / quanto do vídeo tem música no modo pontual | `"pontual"` / `[0.10, 0.25]` |
| `mm_musica_db_fala` / `mm_musica_db_acao` | Volume da música em relação à voz: quando tem fala / na ação sem fala (mais negativo = mais baixa) | `-22` / `-12` |
| `mm_musica_min_faixa` / `mm_musica_crossfade` / `mm_musica_sem_repetir_min` | Modo cama: segundos mínimos de cada faixa / troca suave / minutos até a mesma faixa poder voltar | `28` / `2.0` / `20` |
| `episodio_normalizar` / `alvo_lufs` / `teto_tp` | Volume final dos vídeos longos no padrão do YouTube (sem achatar o som): liga ou desliga / volume (LUFS) / pico máximo (dBTP) | `true` / `-14` / `-1.5` |
| `mm_camera_destaque` / `mm_zoom` / `mm_camera_lenta` | Melhores momentos: câmera que cresce na grande reação / zoom leve / câmera lenta curta no clímax | `true` |
| `mm_texto_contexto` / `mm_legenda_queimada` | Texto pequeno ("5ª tentativa") / legenda gravada no vídeo (desligada: atrapalha a dublagem automática; o perfil da série também liga) | `true` / `false` |
| `mm_palavras_intro` / `mm_palavras_despedida` | Melhores momentos: palavras a mais que marcam a intro (começo do episódio) e a despedida (fim). Ex.: `["fala galera"]`. Somam com as do Studio e as do perfil da série | `[]` / `[]` |
| `mm_retro_min` / `mm_retro_max` | Retrospectiva do ano: duração mínima e máxima em minutos (a mínima só se houver material) | `30` / `60` |
| `mm_retro_fracao` / `mm_retro_teto_jogo` | Retrospectiva do ano: quanto do material bom entra no vídeo / no máximo esta fração do vídeo para um jogo só | `0.5` / `0.30` |
| `mm_agradecimento_seg` | Retrospectiva do ano: segundos da frase do fim | `2.5` |
| `conferir_antes` | O quadro “Pronto para publicar?” (`false` = publica sem conferir) | `true` |
| `conferir_olhar` | O Claude olha o começo e a thumb antes de publicar | `true` |
| `conferir_repetido_maximo` | % do vídeo que pode já ter saído no mesmo formato antes de pedir um motivo | `50` |
| `canal_contas` | Usar também as contas do Studio em cima dos números do YouTube (mediana, quedas, aprendizado). Melhor mudar em **Canal > Conta**; vazio = o Studio ainda vai perguntar | vazio |
| `publicar_limite_mbps` | Velocidade máxima do envio direto, em megabits por segundo, para não atrapalhar uma live. 0 = sem limite | `0` |
| `canal_atualizar_sozinho` | Com o canal ligado, buscar os números ao abrir o Studio, no máximo uma vez por dia | `true` |
| `compilacao_transicao` | Retrospectiva antiga: segundos de escurecer/clarear entre um clipe e outro (`0` = corte seco) | `0.5` |

---

## 12. Onde fica cada coisa

**Pasta de trabalho** (a que você escolheu). É descartável: só material de produção.

```
<pasta de trabalho>\
├─ videos\                     ← vídeos longos (juntados pelo Studio, se quiser)
├─ outro\                      ← o seu outro (final dos vídeos longos) + LEIA-ME.txt
├─ publicar\                   ← pacotes de postagem (vídeo, thumb, dados) e os pedidos ao Claude
├─ configuracoes\fila_publicacao.json  ← a fila de publicação
├─ configuracoes\lote.json    ← o lote de Shorts (para continuar de onde parou)
└─ shorts\
   └─ <nome do vídeo>\
      ├─ transcricao_para_claude.txt, legenda_video_completo.srt
      ├─ cortes.json           ← escrito pelo Claude (Shorts); cortes_anterior.json = o pedido anterior
      ├─ falantes.json         ← quem é cada voz, em cada Short
      ├─ edicao.json           ← a edição do vídeo longo (versão 3: o que o Claude escreveu + os cortes do editor)
      │                          edicao.bak.json = cópia do formato antigo; edicao.anterior.json = antes do editor mexer
      ├─ analise\              ← Auto-Edit: versão leve (proxy.mp4), som, imagem, miniaturas, mosaicos (pode apagar: refaz)
      ├─ legendas\             ← legenda original e revisada de cada Short
      ├─ edicao_shorts\        ← música, efeitos e montagem de cada Short; NN_autoedit.json = cortes de dentro do Short (Ajustar corte);
      │                          NN_conferido.json = o que o Studio viu no vídeo pronto
      ├─ prontos\              ← Shorts + textos_para_postar.txt
      └─ episodio\             ← episódio editado + textos_episodio.txt
         └─ ep1\, ep2\...      ← só quando a live foi separada em vários episódios (um por pasta)
```

**Configurações, pessoas, músicas e efeitos:** vêm junto com o programa (o vocabulário, as correções, o cadastro de pessoas, a marcação da câmera, as trilhas e os efeitos do canal). O que você mudar pelas *Configurações* fica neste PC, em `%LOCALAPPDATA%\FamosoZora Studio\configuracoes`, `\musicas` e `\efeitos`, e vale junto com o que veio no programa. Até a 1.2.0 elas ficavam na pasta de trabalho; na primeira abertura da 1.3.0 o Studio copia sozinho.

**Programa** (instalado pelo `.exe`): `%LOCALAPPDATA%\Programs\FamosoZora Studio`. Não precisa mexer lá.

**Registro de erros (log):** `%LOCALAPPDATA%\FamosoZora Studio\logs\studio.log`. Útil para mandar pro Claude quando algo der errado.

**Código no GitHub:** veja o `README.md` do repositório. Ele tem o mapa "quero mudar X → abra o arquivo Y" e o passo a passo para editar o código em outro PC.

---

## 13. Problemas comuns

| Problema | Solução |
|---|---|
| Um vídeo do lote ficou com ❌ | Na tela do lote, selecione o vídeo e leia o erro embaixo da lista (ele diz o que fazer). Depois clique em **Tentar de novo só este**. |
| O lote parece parado | Veja a coluna **Detalhe**: transcrever uma live longa no notebook demora. Se a barra não andar por muito tempo, clique em **Cancelar** e depois em **Gerar Shorts dos selecionados** de novo: o que já ficou pronto não é refeito. |
| Erro numa janela preta | Tire um print e mande pro Claude. Se precisar de mais detalhes, mande também o `studio.log` (seção 12). |
| Quero saber se a placa de vídeo está sendo usada | Nos detalhes da tarefa aparece **"Usando a PLACA DE VÍDEO"** (legenda) e **"Codificando na: PLACA DE VIDEO (NVENC)"** (vídeo). Sem NVIDIA aparece **"Carregando o modelo ... no processador (CPU, N threads, int8)"**. |
| Meu PC tem placa Intel (Iris) ou AMD e a transcrição não usa a placa | É esperado: o Whisper só acelera em placa NVIDIA (CUDA). O log avisa e usa o processador. |
| A transcrição usa só uns 50% do processador | Normal: o Studio usa uma thread por núcleo físico, e o Gerenciador de Tarefas conta também as do Hyper-Threading. Dá para mudar em *Configurações → Transcrição*. |
| Quero saber qual ajuste transcreve mais rápido neste PC | Rode a medição (não mexe em nenhum projeto). Instalado: abra o PowerShell na pasta `ferramentas` do app e rode `..\python\python.exe -m nucleo.medir_transcricao "C:\caminho\do\video.mp4"`. Modo desenvolvedor: na pasta `app`, `..\.venv\Scripts\python.exe -m nucleo.medir_transcricao "..."`. Para comparar modelos: `--modelos small,large-v3-turbo`. |
| Meu PC só tem placa Intel e quero gerar os vídeos mais rápido | *Configurações → Placa da Intel → Medir a placa da Intel*. Ele compara a imagem dos dois jeitos e só passa a usar a placa se ela ficar igual e for mais rápida. |
| Aparece "Achei uma placa NVIDIA, mas ela não aceitou montar o vídeo" | O driver da NVIDIA está antigo. Funciona assim mesmo, pelo processador; atualizar o driver deixa mais rápido. |
| Falta alguma coisa / deu erro estranho depois de atualizar | Instale de novo o `.exe` mais novo por cima (seus vídeos e projetos não são apagados). |
| A parte de cima do Short não mostra seu rosto | **Marcar câmera e gameplay** de novo, num vídeo em que o rosto apareça. |
| Uma palavra sempre sai errada | Corrija no editor de legendas e aceite gravar no `correcoes.txt`, ou coloque o nome no vocabulário. |
| A lista diz que o `cortes.json` está com erro | O arquivo veio quebrado. Peça pro Claude conferir e salvar de novo. |
| A emenda do episódio cortou uma fala | Mande manter o trecho na revisão (botão direito → Manter), ou peça pro Claude mudar o tempo dele. Use **Ouvir a emenda** pra conferir. |
| O episódio está demorando muito | Use **Gerar prévia** pra ver a estimativa. Pra ficar mais rápido, troque `episodio_preset` para `superfast` no `config.json`. |
| Quero mudar o começo ou o fim de um corte | Fale pro Claude, por exemplo: *"começa o corte 3 dois segundos antes"*. Depois gere de novo com **SIM**. |
| Excluí sem querer | Abra a **Lixeira** do Windows, clique com o botão direito no arquivo e em **Restaurar**. |
| Publicar deu erro / o Claude não respondeu | Veja a tela **Publicação** (o motivo aparece embaixo) e o `PUBLICAR.md`. |
| "Não achei o Claude Code neste computador" | Instale o Claude Code, ou mude para **Cowork** em *Configurações → Claude*. Os cortes e a edição caem no jeito antigo (copiar e colar). |
| O episódio saiu sem o outro | A pasta `outro\` está vazia ou "Incluir o outro no final" está desligado na revisão. |

---

### Reportar um bug pelo app
Clique com o **botão direito em qualquer lugar** do Studio (ou em "🐞 Reportar bug", embaixo na barra da esquerda) e escolha **"🐞 Reportar bug..."**. Conte o que aconteceu e clique em **Enviar**: o navegador abre com o relato pronto no GitHub. Confira e clique em **Create**.

O Studio junta sozinho o que ajuda a achar o problema (versão, tela, vídeos selecionados, últimos cliques, erros e o fim do registro). O GitHub é **público**, então ele esconde antes o seu nome de usuário, o nome do computador, e-mails e qualquer coisa com cara de senha. Uma cópia fica em `%LOCALAPPDATA%\FamosoZora Studio\bugs`. Antes de cada versão nova, os bugs reportados são revisados e corrigidos.

## 14. Usar em outro computador

- **Instalar:** no GitHub, em *Releases*, baixe o `FamosoZora-Studio-Setup-X.Y.Z.exe` e abra.
  - Se o Windows avisar que protegeu o computador: **Mais informações → Executar assim mesmo**.
- **Pasta de trabalho:** você escolhe na primeira vez. Para trocar: *Configurações → Mudar pasta de trabalho*. Ela pode ser diferente em cada PC.
- **Placa NVIDIA:** o app pergunta na primeira vez. Também dá para fazer depois em *Configurações → Ativar placa de vídeo NVIDIA*. Sem placa (no notebook, por exemplo), tudo funciona pelo processador, só mais devagar.
- **Vídeos e projetos não vão pro GitHub.** Para trabalhar num vídeo no outro computador, copie o vídeo para lá.
- **Para editar o código** no outro computador, siga a seção "Configurar em outro PC" do `README.md`.

---

## 15. A tela de edição do Short (desde a 1.9.1, estilo CapCut)
A janela **Revisar legendas** é uma tela de edição como a do CapCut. Ela já abre com tudo montado:

```
┌──────────┬────────────────────┬──────────────────────┐
│ SHORTS   │   VÍDEO DO SHORT   │ Legenda│Falantes│Áudio│
│ 01 ...   │   (vertical)       │ falas + caixa        │
│ 02 ...   │ ▶ 1x 1,5x 2x 4x    │ Salvar Renderizar    │
├──────────┴────────────────────┴──────────────────────┤
│ VÍDEO    miniaturas, som, cortes (fica / sai)         │
│ LEGENDA  [fala 1] [fala 2] [fala 3]                   │
│ MÚSICA   ~~~~~~~~ ♪ efeitos                           │
└───────────────────────────────────────────────────────┘
```

1. **Clique num Short** na lista da esquerda: o vídeo, as falas e a timeline dele já carregam.
2. **Clique numa fala** (na lista da direita ou num bloco da faixa LEGENDA): o vídeo vai até ela. **Espaço** toca o vídeo dali (e pausa). A fala que está tocando fica azul.
3. **1x · 1,5x · 2x · 4x** mudam a velocidade (a voz continua normal). **Prévia** toca o Short já sem os pedaços cortados. **Vertical** (no topo do vídeo) mostra o Short como ele vai sair: câmera em cima, jogo embaixo.
4. **Na timeline**, as **bordas claras** são o começo e o fim do Short: arraste para mudar. O que fica fora aparece escuro.
5. **Cortar dentro do Short:** clique na timeline (para o foco ir para ela) e use **I** (início), **O** (fim) e **X** (cortar). As **sugestões** (respiros e silêncios) aparecem coloridas: **◀ ▶** passam por elas, **✔** aceita, **✖** recusa, **Todas** aceita todas. **Sugerir** (em cima do vídeo) refaz as sugestões.
6. **Renderizar** gera o Short com os cortes. **A legenda acompanha:** as palavras de um pedaço cortado somem, e o resto entra no lugar certo (a cor de cada pessoa também).
- Tudo é salvo sozinho em `edicao_shorts\NN_autoedit.json`. Se o Claude refizer os cortes do vídeo (outro trecho), essa edição deixa de valer.
- Mudou o começo ou o fim? Uma legenda que você revisou a mão para o trecho antigo deixa de valer (como acontecia quando o corte mudava).
- Sem o player de vídeo, o meio mostra só a miniatura, e o Espaço toca o áudio da fala.

## 16. Atalhos do editor de vídeo
Aperte **?** dentro do editor para ver esta lista.

| Tecla | O que faz |
|---|---|
| **Espaço** ou **K** | tocar / pausar |
| **L** | mais rápido (1 → 1,5 → 2 → 3 → 4x) |
| **J** | mais devagar |
| **I** / **O** | marcar o início / o fim |
| **X** | cortar o trecho marcado (de I até O) |
| **C** | dividir o trecho no ponto atual |
| **Delete** | cortar o trecho selecionado |
| **R** | restaurar (o trecho volta a ficar) |
| **N** / **B** | próxima / anterior sugestão |
| **Enter** | aceitar a sugestão |
| **Backspace** | recusar a sugestão |
| **←** / **→** | um quadro |
| **Shift + ←** / **→** | 5 segundos |
| **Ctrl + ←** / **→** | troca de cena anterior / próxima |
| **M** | marcador (Short, capítulo, nota) |
| **Ctrl + Z** / **Ctrl + Shift + Z** | desfazer / refazer (sem limite) |
| **Ctrl + roda do mouse** | zoom na timeline |
| **Alt + arrastar a borda** | ajustar sem grudar em palavra ou troca de cena |
| **Ctrl + S** | salvar agora (ele já salva sozinho) |

Botão direito num trecho: **Manter · Cortar · Acelerar 2x · Ouvir só este trecho · Mandar para Shorts · Virar capítulo · Nota**.

## 17. Predefinições de corte
São as regras que o Auto-Edit usa. Ficam em **Configurações → Cortes automáticos**, uma aba para cada predefinição, com **Salvar** e **Voltar ao padrão**. **A mesma live com a mesma predefinição dá sempre o mesmo resultado.**

| Regra | Longo (TV) | Short (dinâmico) |
|---|---|---|
| Cortar silêncio a partir de | 3 s, e só se também sem ação | 0,6 s |
| Cortar "sem jogo" a partir de | 5 s | 1 s |
| Cortar "sem ação" a partir de | 6 s | 1,5 s |
| Margem antes de cada trecho que fica | 0,4 s | 0,15 s |
| Margem depois de cada trecho que fica | 0,8 s | 0,25 s |
| Trecho mantido mínimo (sem fala) | 2 s | 0,8 s |
| Juntar cortes separados por menos de | 1,5 s | 0,4 s |
| Nunca cortar no meio de palavra | sim | sim |
| Encaixar na troca de cena a menos de | 1 s | 0,3 s |
| Fade de áudio em cada corte | 60 ms | 30 ms |
| Corte grande (mais de 30 s) | fade curto de 0,2 s | corte seco |
| Papo fora do jogo e confiança baixa | só sugere (amarelo) | só sugere (amarelo) |

- **Longo (TV)** segue as diretrizes do canal: o YouTube é TV, sem cortes frenéticos. As pausas naturais durante o jogo **ficam**; só sai tempo morto de verdade.
- **"Acelerar em vez de cortar"** (desligado): o trecho sem ação passa em 2x em vez de sair.
- Mudou uma regra? No editor, **Analisar de novo com esta predefinição** refaz as sugestões na hora, sem perder os seus cortes. A versão da predefinição sobe a cada mudança e fica anotada na edição.
- Volume e movimento vão de 0 a 1. Se o Studio estiver achando "sem ação" demais num jogo calmo, abaixe o "Movimento que conta como sem ação".

---

## 18. Reels e TikTok (desde a 1.12.0)

A aba **Reels e TikTok** (`Ctrl+5`) posta o Short do dia no **TikTok** e no **Instagram (Reels)** com **um clique**,
com o mesmo título e a mesma descrição do YouTube. Passo a passo completo: **REDES SOCIAIS.md** (na pasta do app).

1. **Uma vez por PC:** ⚙ Contas → **Conectar** no TikTok e no Instagram (entre na janela do robô; pode ser pelo QR code
   do celular). Opcional: **Testar sem postar**.
2. **Todo dia:** quando o Short sai no YouTube (12:00), ele aparece na aba e um aviso aparece no canto. Clique em
   **▶ Postar "…" no TikTok e Reels**. Pronto.
3. **Situações:** `✓ postado` · `⚠ erro` (nada foi publicado; dá para tentar de novo) · `? conferir` (pode estar no ar:
   olhe no celular e escolha no botão direito "Já está lá" ou "Não está lá: postar de novo") · `entrar de novo` (o
   login venceu).
- O robô nunca posta duas vezes, respeita o limite do dia (3 por rede) e nunca tenta resolver captcha.
- Durante a live: ⚙ Contas → Janela do robô: **Minimizada**.
- Para desligar: `"redes_sociais_ativo": false` no `config.json`.

---

## 19. Qualidade: a versão nova ficou melhor? (desde a 1.21.0)

Em **Configurações > Qualidade**:

1. **Comparar com a versão anterior…** Escolha um projeto que já tenha cortes, episódio revisado ou roteiro de série. O Studio
   gera tudo **duas vezes** (com a versão anterior e com esta), então demora: acompanhe em *Rodando agora*. No fim abre uma
   página no navegador. Faça primeiro o **teste cego** (você escolhe o melhor sem saber qual é o novo) e depois veja lado a
   lado, com os números. Com poucos vídeos o resultado pode ser sorte, e a página avisa.
2. **Marcar Shorts bons e ruins (kit ouro)…** Aparece um Short por vez. Escreva por que é bom ou ruim, aperte Enter e depois
   **B** (bom) ou **R** (ruim). **P** pula e **Z** desfaz. Uns 20 de cada já servem.

- Nada muda nos seus projetos. As comparações ficam em `qualidade\` na pasta de trabalho; pode apagar quando não quiser mais.
- Fechou no meio? Peça a mesma comparação de novo: ela continua de onde parou.
- No modo desenvolvedor, o `Medir qualidade.bat` faz a mesma comparação. Com `--amostra`, usa vídeos de mentira, só para ver a
  ferramenta funcionando.

## 20. A tela Canal: o que segurou o público (desde a 1.24.0)

**Hoje** é a lista do que fazer: dia sem Short, série parada, Short sem o link do vídeo longo... A bolinha cheia é o mais urgente. O
botão ao lado leva para o lugar de resolver. Esta parte funciona mesmo sem ligar o canal.

### Enviar os vídeos direto pelo Studio
Opcional. Em **Canal > Conta**, passo 4: **Dar a permissão** (na página do Google, marque todas), **Fazer o envio de teste**, abrir o
link, conferir que está privado e clicar em **Usar o envio direto**. Depois disso, o Confirmar da revisão envia na hora: o vídeo sobe
privado, recebe a thumb e a playlist e só então ganha a data. Deixe o Studio aberto até terminar (se fechar, ele continua quando
abrir). Para voltar ao Claude, use o mesmo passo 4 ou Configurações.

### Pronto para publicar?
Em **Revisar antes de publicar**, o quadro mostra o que está errado, o que só você pode conferir e o que está certo. O vídeo é medido assim que
a janela abre: num episódio longo, leva alguns minutos. Item vermelho pede um “Publicar assim mesmo”.

### Que jogo gravar
**Canal > Que jogo gravar.** Crie uma ideia, escreva o jogo e responda as perguntas (as de pesquisa têm um botão que abre o lugar
certo). A nota vai de 0 a 100 e serve para comparar ideias. Decidiu? Clique em **Vou gravar**: a nota fica guardada. Quando o vídeo
sair, ponha o link e a data; 28 dias depois, diga como ele foi. Com 6 resultados, o Studio mostra se a nota está acertando.

### Preparar a live
**Canal > Preparar a live.** Escreva o jogo e o que vai acontecer ("zerar sem usar poção"). Vêm 5 títulos, a descrição e até 3 thumbs com
cenas antigas do mesmo jogo. Copie para o YouTube na hora de criar a live. O título só fala do que você escreveu.

### Acompanhar o chat das lives
Opcional: **Canal > Conta**, passo 5. Deixe o Studio aberto durante a live. Ele anota só a hora das mensagens e das risadas, sem nome nem
texto. Use o nome que o OBS dá ao vídeo ("2026-12-22 20-00-03"), porque é pela hora que o Studio junta o chat com a gravação.

### Arrumar as descrições dos vídeos antigos
Com o canal ligado, a lista de hoje avisa quando há descrição com erro ("Increvam-se"), sem o link do próximo episódio ou que fala mal do
próprio vídeo. Em **Ver a lista** aparece o que muda em cada uma. Marque as que quiser e clique em **Arrumar** (com a permissão do envio
direto) ou em **Pedir ao Claude**. Só a descrição muda, e **Desfazer** funciona por 30 dias.

### Ligar o canal
Em **Canal > Ligar o canal > Abrir o guia**. O guia abre no navegador e mostra, com desenhos, como criar a sua chave no Google (de
graça, uma vez só). É só leitura: nada muda no canal.

### Ler um vídeo
1. Clique num vídeo da lista. Em cima ficam os números; no meio, a curva: quanto do público ainda assistia em cada ponto.
2. Embaixo da curva ficam os **trechos do vídeo**. Passe o mouse para ver o que passava ali.
3. As bolinhas são os acontecimentos: **vermelha cheia** = saíram; **vermelha vazia** = pularam aquele pedaço e voltaram depois;
   **verde** = viram de novo ou foram direto para lá.
4. Clique na bolinha, na lista ou na curva: o vídeo toca naquele ponto. Se o arquivo não está mais no PC, abre no YouTube.

- **É pista, não sentença.** A curva mostra onde o público saiu, não por quê. Assista ao trecho antes de concluir, e só mude o jeito
  de editar quando a mesma coisa aparecer em vários vídeos.
- **Compare com calma:** “2,3x a mediana” é a comparação com os vídeos do mesmo tipo e da mesma idade. Precisa de pelo menos 5.
- Os números do YouTube chegam com 2 a 3 dias de atraso. Os períodos são de 3, 7 e 28 dias depois de o vídeo sair.
### O que o Studio aprendeu
O botão fica na tela Canal, em cima da lista de vídeos (só com as contas do Studio ligadas).

- **A nota dos Shorts:** quando 30 Shorts seus tiverem 7 dias no ar, o Studio confere qual critério da nota acerta mais. Se achar um,
  aparece uma sugestão em **Hoje**. **Aceitar** muda o peso dele em até 10%, para os próximos cortes. **Desfazer** volta ao de antes.
  Ele só confere de novo depois de mais 20 Shorts: quase sempre a resposta é “nada para mudar”, e isso é bom sinal.
- **Onde saem e onde voltam:** “32, esperado: 1,9” quer dizer que o público saiu ali muito mais do que o tempo do trecho explicaria.
  O selo **sai mais** ou **volta mais** só aparece quando passa do acaso e aconteceu em pelo menos 5 vídeos.
- **O começo dos vídeos:** clique num deles e assista aos primeiros segundos: o que os bons têm que os outros não têm?

### Dicas
- **Shorts:** copie do YouTube Studio o número “Assistiram em vez de deslizar”. Bom é 70% ou mais; abaixo de 60%, o começo não
  prendeu. Depois de 30 Shorts anotados, a régua vira a mediana do seu canal.

---

## 21. Editar sozinho (desde a 1.29.0)

1. Em **Início**, clique em **Editar sozinho** e escolha a pasta onde o OBS salva as gravações. É só na primeira vez.
2. Grave. Quando o arquivo termina de ser gravado, o Studio começa: transcreve, analisa, faz os Shorts e o episódio, confere e escolhe
   título e thumb. O PC precisa ficar ligado, com o Studio aberto (pode minimizar).
3. Quando uma gravação fica pronta, o Windows avisa. Abra **Prontos**, assista e clique em **Postar**. Abre a mesma revisão de sempre: só
   vai para o YouTube depois que você confirma.

- **O que ele faz com cada gravação:** 20 minutos ou mais, Shorts e episódio; de 2 a 20 minutos, só Shorts; menos de 2 minutos ou vídeo em pé
  já curto, nada. Está tudo no **diário**.
- **Pausar** segura o próximo passo. O que já começou termina.
- **Precisa de você** só aparece quando ele não consegue resolver, com o motivo e um botão.
- **Gravações que já estavam na pasta** não são editadas. Para pedir uma, vá em **Opções > Editar uma gravação antiga**.
- **Não gostou do que ele tirou?** Em **Mais opções**, use **Mexer na edição** ou **Desfazer as decisões** e gere de novo.
- **Papo sem graça** fica no vídeo até você responder, na própria tela, se ele pode sair sozinho.
- **Live em partes:** ele junta quando os nomes têm data e hora em sequência (ou números seguidos), o intervalo é menor que 15 minutos e o
  formato é igual. Depois da última parte, espera 20 minutos.
- **Conferir e consertar sozinho** (em **Opções**, desde a 1.30.0): antes de aparecer em Prontos, cada vídeo é conferido e consertado uma vez. Fica
  a melhor das duas versões. Gasta um pouco mais do plano do Claude e do tempo do PC.
- **Aprender com vídeos de referência** (em **Opções**, desde a 1.31.0): o Studio abre a pasta `aprender`. Ponha nela vídeos editados do
  jeito que você gosta. Ele estuda um por vez, quando não tem nada para editar, e guarda só números. Com 5 vídeos de um tipo ele começa a
  tirar conclusões, que aparecem na tela Prontos.
- **O que ele aprendeu** (desde a 1.32.0): abre a lista do que o Studio aprendeu, uma linha por coisa, com **Desfazer**. **Usar na edição** põe isso
  nos próximos vídeos. **Testar nos Shorts** deixa os números do canal decidirem o que fica; precisa do canal ligado e leva meses. O que você
  mexe num vídeo e o que você mudou nas configurações sempre mandam mais. Para ver a diferença com os seus olhos:
  `python -m qualidade.comparar --conhecimento --projeto "nome"`.
- O Studio nunca apaga nem move a gravação original.
