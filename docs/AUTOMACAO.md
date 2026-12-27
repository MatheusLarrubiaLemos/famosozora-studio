# Automação do FamosoZora Studio (manual para o Claude)

> Este arquivo é o manual para o **Claude** (Cowork, Claude Code ou outro) usar o Studio **sem clicar na tela**.
> O Studio grava uma cópia dele em `automacao/LEIA-ME PARA O CLAUDE.md`, dentro da pasta de trabalho, toda vez que abre.
> Para a pessoa: no Cowork, dê acesso à **pasta de trabalho** (normalmente `Documentos\FamosoZora`), deixe o Studio
> **aberto** e peça, por exemplo: *"Leia automacao/LEIA-ME PARA O CLAUDE.md e faça um episódio de melhores momentos da
> live que está em videos/Crash"*.

## Regra de ouro

**Não clique nas telas do Studio.** Quase tudo o que os botões fazem dá para pedir por arquivo, que é mais rápido e não
erra. O que não está na tabela "Todas as ações" é a pessoa que faz (lista no fim): não clique por ela sem ela pedir.

## Como funciona

Todos os caminhos são **a partir da pasta de trabalho** (a pasta onde este `automacao/` está).

| Arquivo | Quem escreve | Para quê |
|---|---|---|
| `automacao/estado.json` | o Studio, a cada 3 s | tudo o que existe: projetos, etapas, vídeos soltos, tarefas rodando |
| `automacao/pedidos/<nome>.json` | **você** | um pedido: `{"acao": "...", "dados": {...}}` |
| `automacao/respostas/<nome>.json` | o Studio | a resposta do pedido de mesmo nome (o pedido some quando é atendido) |
| `automacao/para_o_claude/` | o Studio | pedidos prontos para você ler (cortes, edição) |

1. **Antes de tudo, leia `automacao/estado.json`.** Confira `"studio_aberto": true` e que `"atualizado_em"` é de agora
   (menos de 1 minuto). Se não for, o Studio está fechado: peça para a pessoa abrir o FamosoZora Studio e espere.
2. **Para pedir algo**, crie um arquivo `.json` novo em `automacao/pedidos/` (um nome diferente a cada pedido, ex.:
   `001-juntar.json`, `002-versao.json`). Exemplo:
   ```json
   {"acao": "juntar", "dados": {"pasta": "videos/Crash Bandicoot", "transcrever": true}}
   ```
3. **A resposta** aparece em 1 ou 2 segundos em `automacao/respostas/<mesmo nome>.json`:
   - `"ok": true` = deu certo. Se veio `"tarefa": "<id>"`, o trabalho começou e roda sozinho.
   - `"ok": false` + `"aviso"` = não deu, e o aviso diz por quê, em português. Leia e corrija (ou conte à pessoa).
4. **Para esperar uma tarefa**, leia `estado.json` → `"tarefas"`, ache pelo `id` e olhe `"situacao"`:
   `rodando` (com `pct` e `falta`), `ok` (terminou), `erro` (veja `erro`) ou `parado`. Juntar, transcrever, analisar
   e gerar o episódio de uma live longa **demoram** (de minutos a horas): olhe de tempos em tempos (a cada 1 a 5 min),
   não fique lendo sem parar. Se a tarefa tiver `"pergunta"`, responda com a ação `responder`.
5. Uma tarefa terminou e o Studio fechou/reabriu? Os projetos continuam: o `estado.json` mostra a etapa de cada um.

Em `estado.json`, cada projeto (`shorts` e `videos_longos`) tem `nome` (use em `"p"`), `situacao`, `etapas`
(`[x]` feito, `[>]` a da vez, `[ ]` falta) e `acao_do_proximo_passo`. `videos_soltos` lista os vídeos da pasta
`videos/` (e subpastas), com `tem_projeto`.

## Os caminhos certos (passo a passo)

### Live em várias partes → episódio de melhores momentos
1. `juntar` com `"pasta"` (todos os vídeos da pasta, na ordem 01, 02, 03... pelo número do nome) ou `"partes"`
   (a lista, na ordem que você mandar). Deixe `"transcrever": true`: depois de juntar ele já transcreve e analisa.
   **Nunca** transcreva as partes separadas: vira um projeto por parte.
2. Espere a tarefa terminar (`ok`). A transcrição e a análise continuam em tarefas seguintes: espere o projeto aparecer
   em `videos_longos` com a análise feita (as tarefas rodando terminarem).
3. `escolher_versao` com `"versao": "melhores"` (ou `"resumao"`, ~15 min; `"padrao"`, `"enxuto"`, `"bem_enxuto"`).
4. `gerar_episodio` (ou `previa_episodio` para os 10 primeiros minutos) e espere.
5. Publicar: `publicar` com `"longo": true` (veja "Publicar").

### Playlist de episódios já publicados → melhores momentos da série (1.20.0)
**Nunca use `juntar` + `escolher_versao` "melhores" para uma playlist de episódios já editados**: cada episódio
publicado tem intro, despedida e outro, e o Studio não sabe onde um termina e o outro começa (sai tudo no meio do
vídeo).
1. `melhores_momentos_serie` com `{"pasta": "<pasta da playlist>", "serie": "<nome>", "fazer": "analisar"}`
   (opcional: `"perfil"` = o perfil de outra série para reaproveitar; `"top10": false`). A pasta é a que a skill de
   playlist cria: `01 - título.mp4`, `02 - ...` (o `(completa).mp4`, se existir, é ignorado).
2. Ele prepara cada episódio: transcreve (se falta), acha o outro do canal no fim, marca as frases que o Whisper
   inventou e as zonas proibidas (intro, despedida, outro) e pede ao Claude do PC os momentos de cada episódio
   (até 2 episódios ao mesmo tempo; sem o Claude Code, pelos picos de volume e de voz). Acompanhe a tarefa e
   `automacao/resultados/<projeto>.json` (`etapa`, `pct`, `avisos`, `episodios` com `momentos`, `fonte_momentos`,
   `nota_media` e `zonas`). No fim monta o roteiro (`roteiro.json` na pasta do projeto da série): o resultado traz
   `duracao_calculada` (segundos do vídeo final) e `roteiro` (`duracao` = "material bom: 1h12 · alvo: 58 min",
   `momentos`, `partes`, `titulo`, `arquivo`).
3. `"fazer": "gerar"` (mesma `pasta` e `serie`) renderiza o vídeo pelo roteiro. No fim, `melhores.json` na pasta do
   projeto da série traz `videos` (completo ou partes e Top 10: `arquivo`, `duracao`, `capitulos`), `thumbs`, `shorts` e
   `avisos`. Se parar no meio, mande de novo: ele continua de onde parou. `"so": "completo"` ou `"top10"` faz um só.
   Antes de renderizar ele confere um **checklist** (zonas proibidas, palavra cortada, 1º momento forte, efeitos,
   música, outro...). Se achar algo, responde `"ok": false` com a lista: conserte ou mande `"mesmo_assim": true`.
4. **Duas durações (1.21.0):** com `"comparar": true` sai também a versão curta. Quem escolhe é a **pessoa, assistindo**:
   `serie_duracoes` com `"p"` diz quais são e onde estão os arquivos, e `serie_escolher` com `"p"`, `"qual"`
   (`completo` ou `curta`) e `"sempre"` (vale para as próximas séries) grava a escolha dela. Nunca escolha por ela.
   Enquanto não houver escolha, `publicar` recusa a série.

**Revisar o roteiro** (o mesmo da tela): `serie_abrir` com `"p"` = nome do projeto da série devolve `momentos` (na
ordem do vídeo), `reservas`, `episodios` (com as zonas proibidas) e `resumo` (agora / alvo / material bom).
`serie_mudar` com `"p"`, `"op"`, `"id"` e `"valor"`:

| `op` | `id` | `valor` |
|---|---|---|
| `tirar` | momento | o motivo (opcional; o Studio aprende com ele) |
| `por` | reserva | — |
| `trocar` | momento | o `id` da reserva |
| `mover` | momento | a posição nova (0 = primeiro) |
| `ajustar` | momento | `[começo, fim]` em segundos para somar (ex.: `[-2, 0]` começa 2 s antes) |
| `efeito` | momento | `camera`, `zoom`, `flash` ou `lento` (liga e desliga) |
| `short` | momento | — (liga e desliga a sugestão de Short) |
| `cartela` / `clima` | número do episódio (na retrospectiva, o do bloco) | o texto / o clima da música |
| `agradecimento` | — | a frase do fim da retrospectiva (vazio = sem frase) |
| `titulo` / `desfazer` | — | o título / — |

**Várias séries de uma vez:** `serie_pasta` com `"pasta"` (uma pasta com várias playlists dentro) lista o que achou;
mande essa lista em `serie_nova`: `{"series": [{"pasta": "...", "serie": "..."}], "perfil": "", "top10": true}`.
Elas são analisadas uma depois da outra.

**Depois de publicada:** `serie_retencao` com `"p"` devolve o pedido (`texto`) para ler o gráfico de retenção no YouTube
Studio e gravar `retencao.json`; com ele gravado, `serie_aprender` descobre em qual momento caiu cada queda e guarda
no `aprendizado_melhores.json` (vai nos pedidos das próximas séries). Com o canal ligado e as contas aceitas, o Studio faz
isso sozinho: não precisa pedir.

### As lives do ano inteiro → retrospectiva (1.21.0)
1. `retrospectiva_do_ano` com `{"fazer": "lives", "ano": "2026"}` (opcional: `"pastas": ["D:/lives antigas"]` para
   procurar em outros lugares além da pasta de trabalho). Devolve cada live que está no PC: `arquivo`, `nome`, `projeto`,
   `jogo`, `data`, `data_certa`, `situacao`. `sem_video` = projetos cujo vídeo já foi apagado (não dá para usar).
2. **Confira as datas e os jogos com a pessoa.** `data_certa: false` é só a data do arquivo no Windows (pode ser o dia do
   download). Se você tiver o navegador dela, a data de cada live está no YouTube Studio (Conteúdo > Ao vivo). O jogo vira
   o bloco e o selo "Jogo · mês" do vídeo: errado, fica errado na tela.
3. `{"fazer": "criar", "ano": "2026", "lives": [{"arquivo": "...", "jogo": "...", "data": "2026-03-14"}]}` cria o projeto e
   começa a análise (escuta tudo e transcreve só o que promete: pode levar horas). Opcionais: `nome`, `duracao_min` (vazio
   = o Studio decide, de 30 a 60 min), `agradecimento` (a frase do fim; `""` = sem frase) e `top10`. Sem saber a data de
   uma live, mande `"data_certa": false`: ela entra sem o mês.
4. Acompanhe a tarefa e `automacao/resultados/<projeto>.json`. Depois, revise com `serie_abrir` / `serie_mudar`, igual à
   série (os momentos trazem `rotulo` = "Jogo · mês" e `bloco`; em `cartela` e `clima`, o `id` é o número do bloco; `op`
   `agradecimento` muda a frase do fim).
5. `{"fazer": "gerar", "p": "<projeto>"}` confere o checklist e gera o vídeo (`mesmo_assim` e `so`, como na série).

### Uma live só → Shorts
1. Vídeo ainda sem projeto: `transcrever_videos` com `"videos": ["videos/live.mp4"]`. Já tem projeto: `transcrever`
   com `"p"`.
2. `pedido_cortes` com `"p"`: o Studio grava em `automacao/para_o_claude/<nome> - cortes.txt` as regras, as diretrizes
   do canal e o formato. Leia esse arquivo **e** a transcrição (o caminho vem na resposta, em `"transcricao"`).
3. Escolha os cortes e entregue com `salvar_cortes`: `{"p": "...", "cortes": {"cortes": [...]}}` (o JSON no formato
   do pedido, versão 4). Mande os `pontos` de cada critério: quem soma a nota é o Studio. Ele recusa gancho que passa da
   `virada`, `texto_tela` fora de 3 a 7 palavras e Short grande demais. Ele **não** tira nota baixa nem confere a `prova`:
   isso é com você. Se vier `"ok": false`, o aviso lista os problemas: conserte e mande de novo. Shorts já gerados, editados,
   agendados ou publicados ficam no número deles.
   (Se o PC tiver o Claude Code, prefira a ação `cortes`: o Studio escolhe sozinho, com nota, prova conferida e juiz
   separado. `escolha_ver` mostra todos os trechos avaliados. Pode vir zero: **não insista para preencher o dia**.)
4. `gerar` e espere. Um Short só de novo: `renderizar` com `"n"`. Para mudar a montagem dele antes: `montagem_abrir` e `montagem_mudar`.
5. Publicar: `publicar` (veja abaixo).

### Vídeo longo editado pelo Claude (sem o Auto-Edit)
1. `transcrever_longo` (ou `juntar`, se forem partes).
2. `pedido_edicao` → leia `automacao/para_o_claude/<nome> - edicao.txt` e a transcrição → `salvar_edicao` com
   `{"p": "...", "edicao": {...}}`.
3. `gerar_episodio`.

### Revisar o episódio antes de gerar (1.23.0)
Antes de `gerar_episodio`, chame `episodio_revisar` com `"p"` (e `"episodio"`, se a live virou vários: 1 = o primeiro) e
**conte à pessoa quais conversas vão sair e quantos minutos elas somam** (`saem` e `saem_s`). Conversa boa fica no vídeo,
mesmo com o jogo parado: não tire nenhuma sem a pessoa pedir. A resposta traz também `podem` (papo que fica, mas é sugestão
de corte), `espera` (fala de menu, som e espera, que sai), `cortes` (todos os cortes do Claude), `cartoes`, `recapitulacao`,
`efeitos`, `avisos` e `duracao` (segundos do episódio, sem o outro). Os tempos são os da live original, em segundos.

Para mudar, `episodio_mudar` com `"p"`, `"episodio"`, `"o_que"` e os campos da tabela. A resposta é a revisão já refeita:

| `o_que` | campos | o que faz |
|---|---|---|
| `manter` / `tirar` | `inicio`, `fim` | a conversa fica / sai (as pontas vão para uma pausa: nunca corta palavra) |
| `corte` | `inicio`, `fim`, `ligado` | liga ou desliga um corte da lista `cortes` |
| `pausas` | `ligado` | tirar ou não as pausas sem fala e sem ação deste vídeo |
| `cartao` | `tempo`, `de`, `texto`, `ativo` (`tempo` e `de` como vieram na lista) | muda o texto do cartão ou desliga ele |
| `efeito` | `tempo`, `ligado` | liga ou desliga um efeito |
| `recapitulacao` | `quer` (`true`, `false` ou `null`) | põe, tira ou deixa o Studio decidir |
| `anterior` | `nome` | qual projeto é o episódio anterior (vazio = o Studio descobre pela série) |

### Medir a velocidade da transcrição neste PC
Para descobrir qual modelo e quantas threads transcrevem mais rápido aqui, sem mexer em nenhum projeto.
1. Escolha um vídeo em `videos_soltos` (de preferência uma live com bastante fala).
2. `medir_transcricao` com `{"video": "videos/....mp4"}`. Opcional: `"minutos"` (padrão `5`), `"modelos"` (padrão
   `"small,large-v3-turbo"`), `"threads"` (padrão `"logicos,fisicos"`; também aceita números, ex.: `"2,4,8"`).
   Cada combinação é uma rodada: o padrão faz 4 rodadas de 5 min de áudio (de 10 a 30 min no total; na 1ª vez ele
   ainda baixa o modelo `large-v3-turbo`, alguns GB).
3. Espere a tarefa (`ok`). Não rode outra transcrição enquanto isso: elas disputam o processador e a medição sai errada.
4. Leia `automacao/medicoes/<data mais nova>/resultado.json`: `rodadas` tem, para cada uma, `modelo`, `threads`,
   `transcrever_s` (segundos), `velocidade` (minutos de áudio por minuto) e `texto_igual_ao_primeiro` (0 a 1). Os
   textos de cada rodada estão nos `.txt` da mesma pasta: compare a qualidade lendo um trecho de cada.
5. Conte à pessoa numa tabela: o mais rápido, quanto levaria uma live de 9 h com cada um (9 × 60 ÷ velocidade
   minutos) e se o texto do modelo mais rápido ficou tão bom quanto o melhor. **Não mude configuração** (a ponte não
   deixa): diga à pessoa o que pôr em *Configurações → Transcrição* (threads) ou no `config.json` (`modelo_cpu`).

### Publicar
- **Só publique o que a pessoa pediu.** Se ela não disse exatamente quais vídeos, mostre a lista (título e horário) e espere o
  sim dela.
- `publicar` com `"p"` publica os Shorts prontos (todos, ou só `"numeros": [1, 3]`). Com `"longo": true` publica o
  episódio (`"com_shorts": true` põe os Shorts prontos junto, um por dia, depois do episódio).
- Sem mais nada, vai com o título, a descrição, as tags e os horários que o Studio sugere (Shorts às 12:00 de
  Brasília, um por dia). Para ver ou mudar antes: mande `"so_rascunho": true`, leia a `"revisao"` da resposta (cada
  item tem `id`, `titulo`, `horario` como `DD/MM/AAAA HH:MM`, `descricao`, `tags`, `playlist`) e confirme com
  `publicar_confirmar`: `{"id": "<id da revisão>", "campos": {"<id do item>": {"titulo": "..."}}}` (só o que mudar).
- **O Studio confere a imagem e o som antes.** Se faltar conferir, `publicar` devolve o rascunho e a `tarefa`: espere ela acabar, veja
  `conferir_ver` e peça `publicar_confirmar`. O que está errado volta como aviso; mostre à pessoa e só mande
  `"assim_mesmo": true` se ela disser. Ele só vale para os avisos que já voltaram: defeito novo volta como aviso outra vez.
- Confirmado, vira a tarefa "Publicar no YouTube". Quando ela terminar, o `"aviso"` dela diz onde está o **pedido de
  publicação** (em `publicar/pacotes/`): leia e faça o que ele pede no YouTube Studio pelo Chrome. O Studio **não**
  abre o app do Claude nem copia nada quando o pedido vem por aqui.
- **Com o envio direto ligado** (o `"modo"` da resposta de `fila` começa com "direto pelo Studio"), confirmar **envia o vídeo
  na hora**, sem pedido para você cumprir. Por isso `publicar` só devolve o rascunho: mostre o título e o horário de cada
  vídeo, espere o sim da pessoa e mande `publicar_confirmar` com `"confirmado_pela_pessoa": true`. Nunca ponha isso sem o
  sim dela, e não envie os mesmos vídeos pelo navegador. Acompanhe com `fila` (`"avisos"` = o que faltou).

### Vídeo relacionado dos Shorts (o link clicável do Short para o vídeo longo)
1. `relacionados`: a lista dos Shorts sem o vídeo relacionado, inclusive os antigos. `"pode": true` = o vídeo longo já está no
   ar; nos outros, `situacao` diz o que falta.
2. **Mostre a lista à pessoa e pergunte quais ela quer ligar.** Isso muda vídeo que já está no YouTube: só entra o que ela
   confirmar.
3. `relacionado_pedir` com `"chaves"` (só as confirmadas): o Studio grava o pedido em `publicar/pacotes/`. Leia e faça. Ele
   muda apenas esse campo e diz onde anotar o resultado.

### Olhar o canal (o que publicar hoje, o que segurou o público)
1. `canal`: `hoje` é a lista do que fazer, do mais urgente para o menos (`nivel`: `agora`, `logo` ou `bom`). Ela funciona mesmo
   sem o canal ligado. Com o canal ligado, `videos` traz todos, do mais novo para o mais velho.
2. `canal_video` com o `codigo`: os números, as `partes` (o que passava em cada trecho) e os `achados`: `queda` (saíram), `pulo`
   (pularam o pedaço e voltaram) e `pico` (viram de novo). `null` em `contas` = a pessoa ainda não escolheu se quer essas contas.
3. **É pista, não prova.** Um vídeo que explodiu não muda a regra: não mude o jeito de editar por causa de um vídeo só.
4. `canal_aprendido`: o que o Studio aprendeu (a sugestão para a nota dos Shorts, onde o público sai e volta nos vídeos longos).
   Só leia e conte para a pessoa: aceitar, recusar e desfazer é ela quem faz, na tela Canal.
5. Estes números são do canal da pessoa: não mande para outro serviço nem publique.

### Ajudar a escolher o próximo jogo
1. `jogos`: as `perguntas` (com as respostas possíveis), os pesos, as ideias já guardadas com a nota e as previsões.
2. Pesquise de verdade, no navegador da pessoa ou perguntando a ela, e só responda o que você viu. O que não achou fica vazio: a
   nota mostra a faixa possível. As de `encaixe` são da pessoa: pergunte.
3. `jogos_guardar` com `"jogo"`, `"ideia"` e `"respostas"` (`{"pequenos": "um", "amigos": "juntos"}`). Com `"id"`, muda a que existe.
4. Conte a nota **e o porquê**. Ela compara ideias, não promete views. Decidir gravar é a pessoa quem faz, na tela Canal.

## Todas as ações

`"p"` = o nome do projeto, igual ao `nome` do `estado.json`. Caminhos de vídeo: a partir da pasta de trabalho.

| Ação | Dados | O que faz |
|---|---|---|
| `estado` | — | devolve o mesmo que o `estado.json` (na hora) |
| `videos_da_pasta` | `pasta` (padrão `videos`) | os vídeos da pasta, na ordem das partes |
| `juntar` | `pasta` **ou** `partes`; `nome` (opcional: o Studio usa o trecho comum dos nomes + "(completa)"); `transcrever` (padrão `true`) | junta as partes num vídeo só |
| `transcrever_videos` | `videos` (lista), `longo` (true = vídeo longo: transcreve e analisa) | transcreve vídeos sem projeto (um depois do outro) |
| `transcrever` / `transcrever_longo` | `p` (ou `video`) | transcreve o projeto (Shorts / vídeo longo) |
| `transcrever_tudo` | — | transcreve todos os vídeos de `videos/` que faltam |
| `medir_transcricao` | `video`; `minutos`, `modelos`, `threads` (opcionais) | mede a velocidade da transcrição neste PC (veja acima); resultado em `automacao/medicoes/` |
| `analisar` | `p` | análise do Auto-Edit (precisa para as versões e os melhores momentos) |
| `pedido_cortes` / `salvar_cortes` | `p` / `p`, `cortes` | o pedido de cortes para você / grava os seus cortes |
| `cortes` | `p` | o Studio pede os cortes ao Claude Code do PC (se tiver) |
| `escolha_ver` | `p` | os trechos avaliados pela ação `cortes`: nota de 0 a 100, pontos, prova, motivo e o Short de cada um |
| `escolha_trocar` | `p`, `n`, `id` | troca o Short `n` pelo trecho `id` (`n` = 0: só faz mais um) e já gera o vídeo. Só se a pessoa pediu |
| `escolha_sugestoes` | `p` | dá a nota nos Shorts sugeridos pelos melhores momentos da série |
| `gerar` | `p`, `refazer` (opcional) | gera os Shorts |
| `renderizar` | `p`, `n` | gera de novo só o Short `n` |
| `renderizar_do_zero` | `p`, `n` | o mesmo, decidindo a montagem de novo (Short feito antes da 1.22.0) |
| `montagem_abrir` | `p`, `n` | como o Short `n` está montado: texto do começo, gancho, o que aparece na tela, efeitos e final |
| `montagem_mudar` | `p`, `n`, `mudancas` | muda a montagem (um ou mais de: `{"texto_tela": "3 a 7 palavras"}`, `{"enquadramento": "reacao" \| "jogo" \| ""}`, `{"abertura": false}`, `{"efeito": {"id", "ligado"}}`, `{"final": "inscreva" \| "seco" \| "alternar"}`). Depois, `renderizar` |
| `pedido_edicao` / `salvar_edicao` | `p` / `p`, `edicao` | o pedido de edição do longo para você / grava a sua edição |
| `melhores_momentos_serie` | `pasta`, `serie`, `fazer` (`analisar` ou `gerar`), `perfil`, `top10`, `so`, `mesmo_assim`, `comparar` (opcionais) | melhores momentos de uma série a partir da pasta da playlist (veja acima) |
| `retrospectiva_do_ano` | `fazer` (`lives`, `criar` ou `gerar`), `ano`, `pastas`, `lives`, `nome`, `duracao_min`, `agradecimento`, `top10`, `p`, `so`, `mesmo_assim` | a retrospectiva do ano (veja acima) |
| `serie_abrir` / `serie_mudar` / `serie_checklist` | `p` (+ `op`, `id`, `valor` no mudar) | ver, mudar e conferir o roteiro da série |
| `serie_pasta` / `serie_nova` / `serie_analisar` | `pasta` / `series`, `perfil`, `top10` / `p` | achar playlists, pôr na fila, analisar de novo. Se a pessoa já revisou o roteiro, `serie_analisar` não roda: responde `perguntar`. Conte a ela e, se ela quiser, mande com `mesmo_assim: true` (o roteiro dela continua no `desfazer`) |
| `serie_perfil` | `p` (+ `perfil` para mudar) | o jogo, a música e as frases de intro/despedida da série |
| `serie_duracoes` / `serie_escolher` | `p` (+ `qual`, `sempre` no escolher) | as duas durações da mesma série e a escolha da pessoa |
| `serie_retencao` / `serie_aprender` | `p` | pedido de leitura da retenção / aprender com ela |
| `escolher_versao` | `p`, `versao` (`padrao`, `enxuto`, `bem_enxuto`, `melhores`, `resumao`) | o mesmo que escolher a versão no editor e salvar |
| `gerar_episodio` / `previa_episodio` | `p`, `episodio` (opcional, numa live separada em vários: 1 = o primeiro) | gera o episódio (inteiro / 10 primeiros minutos) |
| `episodio_revisar` | `p`, `episodio` (opcional) | o que vai sair **antes de gerar**: conversas (com o total de segundos), papo que pode sair, cortes, cartões, recapitulação, efeitos e avisos |
| `episodio_mudar` | `p`, `episodio`, `o_que` + os campos da tabela de "Revisar o episódio antes de gerar" | muda uma dessas coisas e devolve a revisão de novo |
| `episodio_desfazer` / `episodio_recapitular` | `p`, `episodio` | desfaz a última mudança da revisão / o Claude do PC escolhe as falas do episódio anterior |
| `link` | `p`, `link` | o link do vídeo completo no YouTube (vai na descrição dos Shorts) |
| `publicar` / `publicar_confirmar` | veja "Publicar" | põe na fila e prepara o pedido de publicação |
| `fila` | — | a fila de publicação (situação de cada vídeo) |
| `relacionados` / `relacionado_pedir` | — / `chaves` | os Shorts sem o vídeo relacionado / o pedido para ligar os que a pessoa confirmou |
| `relacionado_alvo` | `chaves`, `link` | para qual vídeo longo estes Shorts devem levar |
| `relacionado_feito` / `relacionado_dispensar` | `chaves` | já estão ligados / não precisam (saem da lista) |
| `efeitos` / `efeito_ver` | — / `tipo` | os efeitos de vídeo e o que cada um faz / monta uma amostra com um vídeo da pessoa |
| `sons` | — | os sons criados pelo Studio e os da pasta, com a origem (aprovar e recusar, só a pessoa, na tela) |
| `estoque` | — | quantos Shorts estão prontos, até que dia dão e os dias sem Short |
| `canal` / `canal_video` | — / `codigo` | o que fazer hoje e os vídeos do canal / a retenção de um vídeo em cima dos cortes dele |
| `canal_aprendido` | — | o que os números ensinaram (só leitura; precisa das contas do Studio ligadas) |
| `aprender_tecnicas` | — | o que o Studio aprendeu sobre jeito de editar: uma linha por técnica, com a situação (só leitura; não precisa do canal) |
| `canal_atualizar` | — | busca os números do YouTube (só lê; precisa do canal ligado) |
| `embalagem_pedir` / `embalagem_ver` | `id` (da revisão), `item` | faz 5 títulos com prova, o resumo e 3 thumbs para um vídeo longo que está na revisão / mostra o que saiu |
| `embalagem_usar` | `id`, `item`, `qual` (`titulo`, `thumb` ou `resumo`), `n` (a partir de 0) | põe a sugestão **que a pessoa escolheu** no rascunho |
| `conferir_medir` / `conferir_ver` | `id` (da revisão), `de_novo` (opcional) / `id`, `item` | mede a imagem e o som dos vídeos da revisão e o Claude olha o começo e a thumb / mostra o quadro "Pronto para publicar?" de um vídeo |
| `live_pedir` / `live_ver` | `jogo`, `desafio`, `com` (opcional) / — | títulos, descrição e thumbs para uma live que ainda vai acontecer / mostra o que saiu |
| `jogos` | — | as ideias de jogo com nota, as perguntas e as previsões |
| `jogos_guardar` | `jogo`, `ideia`, `respostas`, `id` | cria ou muda uma ideia |
| `canal_correcoes` | — | as descrições de vídeos antigos com erro ou sem o link do próximo episódio (só leitura: quem muda é a pessoa, na tela) |
| `acabamento` | — | os vídeos no ar sem a tela final ou sem o teste de thumbs (só leitura) |
| `novo_video_opcoes` | `videos` (caminhos, opcional) | o que a janela “Novo vídeo” mostra: campos de cada tipo, séries que já existem e o que ela lembra da série (só leitura) |
| `novo_video_serie` | `serie` | o que o Studio lembra de uma série: categoria, próximo número e escolhas (só leitura) |
| `novo_video_preparar` | `videos`, `pedido` (`serie`, `episodio`, `categoria`, `shorts`, `observacao`...) | deixa um **episódio de série** na fila, preenchido. Ele só é transcrito e espera a pessoa conferir na tela |
| `automatico_estado` | — | a edição automática: ligada ou não, o que ela está fazendo, a fila, os vídeos prontos e o que precisa da pessoa (só leitura) |
| `automatico_diario` | `quantas` (opcional) | o que o Studio decidiu sozinho, e por quê (só leitura) |
| `automatico_pausar` / `automatico_continuar` | — | segura o próximo passo da edição automática / volta a trabalhar |
| `tarefa` | `id` | a tarefa com as últimas linhas que ela escreveu (para entender um erro) |
| `parar` / `responder` / `dispensar` | `id` (+ `texto` no responder) | para a tarefa / responde a pergunta dela / tira da lista |

**Só a pessoa faz, na tela.** O que não está na tabela acima a ponte recusa, porque abre janela do Windows, apaga coisas, muda
configuração ou posta nas redes: `adicionar_live`, `escolher_videos`, `escolher_pasta`, `retro_pasta`, `escolher_imagem`,
`excluir`, `fila_apagar_tudo`, `espaco_mandar`, `parar_todas`, `atualizar`, `studio_classico`, `assistir`, `pasta`, `copiar`,
`revisao_tirar`, `revisao_confirmar` (use `publicar_confirmar`), as de ligar o canal (`canal_ligar`, `canal_desligar`, `canal_credencial`,
`canal_contas`, `canal_anotar`, `canal_abrir`, `canal_peso`, `canal_final`, `canal_chat`), decidir em “Que jogo gravar”
(`jogos_prever`, `jogos_anotar`, `jogos_pesos`, `jogos_conferi`, `jogos_tirar`, `jogos_pesquisar`), as que mudam vídeo do canal (`canal_corrigir`,
`acabamento_fazer`), confirmar um vídeo novo (`novo_video_confirmar`), ligar, desligar e escolher na edição automática (`automatico_ligar`, `automatico_desligar`,
`automatico_papo`, `automatico_tentar`, `automatico_tirar`, `prontos_postar`, `prontos_descartar`...), as de configuração (`config_...`) e as do robô do Reels e do TikTok
(`redes_postar`, `redes_conectar`, `redes_apagar_login`, `redes_ajustes`...). Vídeo que já foi para a rede não volta: quem aperta o
botão de postar é a pessoa.

## Se algo der errado
- Pedido sem resposta depois de 1 minuto: o Studio está fechado (veja `studio_aberto` e `atualizado_em`).
- `"Projeto não encontrado"`: copie o `nome` exatamente como está no `estado.json`.
- Tarefa com `erro`: leia o `erro`; para mais detalhes, a ação `tarefa` com o `id`. Conte à pessoa o que aconteceu.
